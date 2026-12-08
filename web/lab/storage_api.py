"""Session/CI read scope, administrator registration and separate native authority."""
from django.http import Http404, JsonResponse
from contracts.v1 import exact_keys
from .api import api_view, body
from .storage_directories import directory_data, register_directory, set_enabled, visible_directories
from .storage_readiness import approve_policy
from . import native_storage
from .api import job_data


@api_view(['GET', 'POST'])
def directories(request, actor, project_id):
    if request.method == 'POST':
        registration, created = register_directory(actor, project_id, body(request))
        return JsonResponse(directory_data(registration), status=201 if created else 200)
    query = visible_directories(actor, project_id)
    return JsonResponse({'schema_version': 1, 'directories': [directory_data(row) for row in query[:100]], 'limit': 100})


@api_view(['GET', 'POST'])
def detail(request, actor, project_id, registration_id):
    if request.method == 'POST':
        payload = body(request)
        exact_keys(payload, {'enabled'})
        registration = set_enabled(actor, project_id, registration_id, payload['enabled'])
    else:
        registration = visible_directories(actor, project_id).filter(pk=registration_id).first()
        if registration is None:
            raise Http404
    return JsonResponse(directory_data(registration))


@api_view(['POST'])
def readiness_policy(request, actor, project_id, registration_id):
    registration = approve_policy(actor, project_id, registration_id, body(request))
    return JsonResponse(directory_data(registration))


@api_view(['POST'])
def native_versions(request, actor, project_id, registration_id):
    version = native_storage.publish(actor, project_id, registration_id, body(request))
    return JsonResponse({'id': str(version.pk), 'manifest': version.manifest,
                         'approval_required': True, 'execution_available': False}, status=201)


@api_view(['POST'])
def native_requests(request, actor, project_id, registration_id):
    batch, created = native_storage.submit(actor, project_id, registration_id, request.headers.get('Idempotency-Key'), body(request))
    return JsonResponse({'batch_id': str(batch.pk), 'jobs': [job_data(job) for job in batch.jobs.all()],
                         'execution_available': False}, status=201 if created else 200)


@api_view(['POST'])
def native_release(request, actor, job_id):
    from .native_evidence import administrator_release
    return JsonResponse(administrator_release(actor, job_id, body(request)))
