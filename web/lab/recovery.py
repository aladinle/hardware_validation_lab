"""Quarantine and reconcile existing simulator ownership without taking it over."""
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from .dispatch import CLAIM_WINDOW, CONTACT_WINDOW, RECOVERABLE_REASONS
from .models import Agent, Attempt, Cancellation, Job, Project, User
from .services import audit


def allocation_failure(attempt, agent, leases, *, now=None):
    now = now or timezone.now()
    if attempt.deadline <= now or any(lease.released_at is None and lease.expires_at <= now for lease in leases):
        return 'LEASE_EXPIRED'
    if attempt.state == 'reserved' and attempt.created_at + CLAIM_WINDOW <= now:
        return 'CLAIM_EXPIRED'
    if agent.execution_contact_at is None or agent.execution_contact_at + CONTACT_WINDOW <= now:
        return 'AGENT_CONTACT_STALE'
    return None


def quarantine(attempt, reason):
    if attempt.state == 'quarantined':
        return
    attempt.state = 'quarantined'
    attempt.save(update_fields=['state'])
    Job.objects.filter(pk=attempt.job_id).update(state='quarantined', dispatch_reason=reason)
    # Active leases make the complete resource set unavailable. Keep resource
    # flags independent so reconciliation cannot clear detach/cleanup quarantine.
    Cancellation.objects.get_or_create(job_id=attempt.job_id, defaults={'reason': reason})
    audit(None, attempt.job.batch.project, 'allocation.quarantined', attempt.pk)


def sweep():
    now = timezone.now()
    candidates = Attempt.objects.filter(
        state__in=['reserved', 'running', 'awaiting_evidence'],
        execution_result__isnull=True,
    ).filter(
        Q(deadline__lte=now) | Q(leases__expires_at__lte=now, leases__released_at__isnull=True)
        | Q(state='reserved', created_at__lte=now - CLAIM_WINDOW)
        | Q(agent__execution_contact_at__isnull=True)
        | Q(agent__execution_contact_at__lte=now - CONTACT_WINDOW)
    ).values_list('pk', 'job__batch__requester_id', 'job__batch__project_id', 'agent_id').distinct()
    for attempt_id, requester_id, project_id, agent_id in list(candidates):
        with transaction.atomic():
            User.objects.select_for_update().get(pk=requester_id)
            Project.objects.select_for_update().get(pk=project_id)
            agent = Agent.objects.select_for_update().get(pk=agent_id)
            attempt = Attempt.objects.select_for_update().get(pk=attempt_id)
            if attempt.state not in ('reserved', 'running', 'awaiting_evidence') or hasattr(attempt, 'execution_result'):
                continue
            reason = allocation_failure(attempt, agent, list(attempt.leases.all()))
            if reason:
                quarantine(attempt, reason)


def sealed_recovery(agent, attempt):
    observed = agent.readiness
    return (
        attempt.state == 'quarantined'
        and attempt.job.dispatch_reason in RECOVERABLE_REASONS
        and agent.readiness_at is not None
        and agent.readiness_at + CONTACT_WINDOW > timezone.now()
        and observed.get('idle_safe') is True
        and observed.get('journal_id') == str(agent.journal_id) == attempt.assignment.get('simulation', {}).get('journal_id')
        and observed.get('completed_execution_id') == str(attempt.pk)
        and bool(observed.get('completion_sha256'))
        and attempt.receipt_sha256 in ('', observed['completion_sha256'])
    )
