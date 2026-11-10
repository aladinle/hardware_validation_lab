from django.http import Http404, JsonResponse

from contracts.v1 import ContractError, exact_keys
from .api import api_view, body, visible_jobs
from .schedules import create, disable, schedule_scope
from .submissions import locked_scope


def schedule_data(schedule):
    return {
        'id': str(schedule.pk), 'timezone': schedule.zone, 'local_time': schedule.local_time.strftime('%H:%M'),
        'enabled': schedule.enabled, 'next_at': schedule.next_at.isoformat() if schedule.enabled else None,
    }


@api_view(['GET', 'POST'])
def schedules(request, actor, project_id):
    if request.method == 'POST':
        schedule, created = create(actor, project_id, request.headers.get('Idempotency-Key'), body(request))
        return JsonResponse({'schema_version': 1, **schedule_data(schedule)}, status=201 if created else 200)
    _, _, query = schedule_scope(actor, project_id)
    return JsonResponse({'schema_version': 1, 'schedules': [
        schedule_data(schedule) for schedule in query.order_by('next_at', 'pk')[:50]
    ], 'limit': 50})


@api_view(['GET', 'POST'])
def schedule_detail(request, actor, project_id, schedule_id):
    if request.method == 'POST':
        payload = body(request)
        exact_keys(payload, {'enabled'})
        if payload['enabled'] is not False:
            raise ContractError('Use enabled=false to disable a schedule.')
        schedule = disable(actor, project_id, schedule_id)
    else:
        _, _, query = schedule_scope(actor, project_id)
        schedule = query.filter(pk=schedule_id).first()
        if schedule is None:
            raise Http404
    # Show a batch ID only while at least one of its jobs remains visible.
    user, project, role, member, _ = locked_scope(actor, project_id)
    jobs = visible_jobs(actor, user, project, role, member)
    rows = list(schedule.occurrences.order_by('-scheduled_at')[:50])
    permitted = set(jobs.filter(batch_id__in=[row.batch_id for row in rows]).values_list('batch_id', flat=True))
    return JsonResponse({
        'schema_version': 1, **schedule_data(schedule),
        'occurrences': [{'scheduled_at': row.scheduled_at.isoformat(),
                         'batch_id': str(row.batch_id) if row.batch_id in permitted else None,
                         'reason': row.reason or None} for row in rows],
    })
