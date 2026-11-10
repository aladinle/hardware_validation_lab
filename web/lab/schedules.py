"""Daily local-time schedules with transactional, at-most-once batch creation."""
from dataclasses import asdict
from datetime import datetime, time, timedelta, timezone as utc_timezone
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.db import transaction
from django.http import Http404
from django.utils import timezone

from contracts.v1 import ContractError, exact_keys
from .models import Project, Role, Schedule, ScheduleOccurrence, User
from .services import audit
from .submissions import Actor, Rejected, locked_scope, prepare_submission, submit, validate_key


MAX_DUE_PER_TICK = 20
MAX_LATENESS = timedelta(hours=24)


def next_occurrence(zone, local_time, after):
    """Skip nonexistent local times and choose the first instant of a fold."""
    day = after.astimezone(zone).date()
    while True:
        local = datetime.combine(day, local_time)
        instant = local.replace(tzinfo=zone, fold=0).astimezone(utc_timezone.utc)
        if instant > after and instant.astimezone(zone).replace(tzinfo=None) == local:
            return instant
        day += timedelta(days=1)


def schedule_scope(actor, project_id):
    if actor.principal_id:
        raise Rejected('HUMAN_REQUIRED', 'Schedule management requires a signed-in project member.', 403)
    user, project, role, *_ = locked_scope(actor, project_id)
    if role not in (Role.ADMIN, Role.ENGINEER, Role.OPERATOR):
        raise Rejected('FORBIDDEN', 'Schedule management requires an execution role.', 403)
    query = Schedule.objects.filter(project=project)
    if role != Role.ADMIN:
        query = query.filter(owner=user)
    return user, project, query


@transaction.atomic
def create(actor, project_id, key, body):
    exact_keys(body, {'timezone', 'local_time', 'submission'})
    validate_key(key)
    if not isinstance(body['timezone'], str) or not 1 <= len(body['timezone']) <= 80:
        raise ContractError('Use a supported IANA timezone.')
    if not isinstance(body['local_time'], str) or not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]', body['local_time']):
        raise ContractError('Use a daily local time in HH:MM format.')
    try:
        zone = ZoneInfo(body['timezone'])
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ContractError('Use a supported IANA timezone.') from exc
    local_time = time.fromisoformat(body['local_time'])
    user, project, query = schedule_scope(actor, project_id)
    exact_keys(body['submission'], {'items'}, {'queue_seconds', 'software_commit'})
    request, *_ = prepare_submission(actor, {**body['submission'], 'project_id': str(project.pk)}, simulated_only=True)
    submission = asdict(request)
    submission['items'] = list(submission['items'])
    existing = query.filter(owner=user, idempotency_key=key).first()
    if existing:
        if (existing.zone, existing.local_time, existing.submission) != (zone.key, local_time, submission):
            raise Rejected('IDEMPOTENCY_CONFLICT', 'This key belongs to a different schedule.', 409)
        return existing, False
    schedule = Schedule.objects.create(
        project=project, owner=user, owner_epoch=user.session_epoch, idempotency_key=key,
        zone=zone.key, local_time=local_time, submission=submission, next_at=next_occurrence(zone, local_time, timezone.now()),
    )
    audit(user, project, 'schedule.created', schedule.pk)
    return schedule, True


@transaction.atomic
def disable(actor, project_id, schedule_id):
    user, project, query = schedule_scope(actor, project_id)
    schedule = query.select_for_update().filter(pk=schedule_id).first()
    if schedule is None:
        raise Http404
    if schedule.enabled:
        schedule.enabled = False
        schedule.save(update_fields=['enabled'])
        audit(user, project, 'schedule.disabled', schedule.pk)
    return schedule


def materialize_due(now=None):
    now = now or timezone.now()
    due = list(Schedule.objects.filter(enabled=True, next_at__lte=now).order_by('next_at', 'pk')
               .values_list('pk', 'owner_id', 'project_id')[:MAX_DUE_PER_TICK])
    for schedule_id, owner_id, project_id in due:
        with transaction.atomic():
            owner = User.objects.select_for_update().get(pk=owner_id)
            project = Project.objects.select_for_update().get(pk=project_id)
            schedule = Schedule.objects.select_for_update().get(pk=schedule_id)
            if not schedule.enabled or schedule.next_at > now:
                continue
            scheduled_at = schedule.next_at
            batch = None
            reason = ''
            try:
                if not owner.is_active or owner.session_epoch != schedule.owner_epoch:
                    raise Rejected('SCHEDULE_AUTHORITY_CHANGED', 'Schedule owner authority changed.', 403)
                if now - scheduled_at > MAX_LATENESS:
                    reason = 'MISSED_WINDOW'
                else:
                    key = f"schedule:{schedule.pk}:{int(scheduled_at.timestamp())}"
                    batch, _ = submit(Actor(owner.pk), key, schedule.submission, schedule_occurrence=True)
            except (Rejected, Http404, ContractError) as exc:
                reason = getattr(exc, 'code', 'SCHEDULE_UNAVAILABLE')
                schedule.enabled = False
            ScheduleOccurrence.objects.create(schedule=schedule, scheduled_at=scheduled_at, batch=batch, reason=reason)
            schedule.next_at = next_occurrence(ZoneInfo(schedule.zone), schedule.local_time, scheduled_at)
            schedule.save(update_fields=['enabled', 'next_at'])
            audit(None, project, 'schedule.occurrence_skipped' if reason else 'schedule.occurrence_queued', schedule.pk)
