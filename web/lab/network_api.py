"""Project-scoped human/CI API and separate native network credential routes."""
from django.http import Http404, JsonResponse
from contracts.v1 import exact_keys
from .api import api_view, body, job_data
from . import native_network as network, native_dispatch, native_evidence
from scripts.network_protocol import SOURCE


def data(record):
    return {'id': str(record.pk), 'name': record.name, 'agent_id': str(record.agent_id), 'device_id': str(record.device_id),
        'configuration': record.configuration, 'configuration_sha256': record.configuration_sha256, 'enabled': record.enabled,
        'policy_id': str(record.readiness_policy_id) if record.readiness_policy_id else None, **network.readiness_data(record)}


@api_view(['GET', 'POST'])
def endpoints(request, actor, project_id):
    if request.method == 'POST':
        record, created = network.register(actor, project_id, body(request))
        return JsonResponse(data(record), status=201 if created else 200)
    return JsonResponse({'schema_version': 1, 'endpoints': [data(row) for row in network.visible(actor, project_id)[:100]], 'limit': 100})


@api_view(['GET', 'POST'])
def detail(request, actor, project_id, registration_id):
    if request.method == 'POST':
        payload = body(request)
        exact_keys(payload, {'enabled'})
        record = network.set_enabled(actor, project_id, registration_id, payload['enabled'])
    else:
        record = network.visible(actor, project_id).filter(pk=registration_id).first()
        if record is None:
            raise Http404
    return JsonResponse(data(record))


@api_view(['POST'])
def policy(request, actor, project_id, registration_id):
    return JsonResponse(data(network.approve_policy(actor, project_id, registration_id, body(request))))


@api_view(['POST'])
def versions(request, actor, project_id, registration_id):
    version = network.publish(actor, project_id, registration_id, body(request))
    return JsonResponse({'id': str(version.pk), 'manifest': version.manifest, 'approval_required': True}, status=201)


@api_view(['POST'])
def requests(request, actor, project_id, registration_id):
    batch, created = network.submit(actor, project_id, registration_id, request.headers.get('Idempotency-Key'), body(request))
    return JsonResponse({'batch_id': str(batch.pk), 'jobs': [job_data(job) for job in batch.jobs.all()]}, status=201 if created else 200)


def poll(agent_id, raw, payload):
    return native_dispatch.poll(agent_id, raw, payload, source=SOURCE)


def claim(agent_id, raw, payload):
    return native_dispatch.claim(agent_id, raw, payload, source=SOURCE)


def control(agent_id, raw, payload):
    return native_dispatch.control(agent_id, raw, payload, source=SOURCE)


def finish(agent_id, raw, payload):
    return native_evidence.finish(agent_id, raw, payload, source=SOURCE)


def release(agent_id, raw, payload):
    return native_evidence.release(agent_id, raw, payload, source=SOURCE)
