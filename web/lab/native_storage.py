"""Native publication and durable requests only; no allocation or physical execution."""
from dataclasses import asdict
from datetime import timedelta
import re
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.utils import timezone
from contracts.v1 import ContractError, exact_keys, identifier
from scripts.storage_protocol import manifest, parameters, validate_manifest
from scripts.storage_readiness import adapter_digest
from .models import AgentDevice, Batch, DeviceGrant, Job, Project, Role, Run, TestApproval, TestGrant, TestVersion, User
from .services import audit
from .storage_directories import visible_directories
from .submissions import (checksum, current_member, edit_draft, locked_scope, Rejected, validate_key)


def registration_scope(actor, project_id, registration_id, *, author=False):
    user, project, role, member, principal = locked_scope(actor, project_id)
    allowed_roles = (Role.ADMIN, Role.ENGINEER) if author else (Role.ADMIN, Role.ENGINEER, Role.OPERATOR)
    if role not in allowed_roles or (author and principal):
        raise Rejected('FORBIDDEN', 'This role cannot perform the requested native storage action.', 403)
    registration = visible_directories(actor, project_id).filter(pk=identifier(str(registration_id))).first()
    if registration is None:
        raise Http404
    member = current_member(user, project)
    if member is None or member.role not in allowed_roles or not DeviceGrant.objects.filter(membership=member, device_id=registration.device_id).exists():
        raise Rejected('FORBIDDEN_DEVICE', 'An active membership and explicit device grant are required.', 403)
    if (not registration.enabled or not registration.device.enabled or not registration.agent.enabled
            or registration.agent.project_id != project.pk or registration.device.project_id != project.pk
            or registration.agent.enrolled_at is None
            or not AgentDevice.objects.filter(agent_id=registration.agent_id, device_id=registration.device_id, active=True).exists()
            or registration.device.source != 'actual' or 'directory_storage' not in registration.device.capabilities):
        raise Rejected('DIRECTORY_UNAVAILABLE', 'The registered native directory is unavailable.', 409)
    return user, project, member, principal, registration


@transaction.atomic
def publish(actor, project_id, registration_id, payload, *, executable=False):
    user, project, _, _, registration = registration_scope(actor, project_id, registration_id, author=True)
    exact_keys(payload, {'name'})
    policy = registration.readiness_policy
    if policy is None or policy.adapter_sha256 != adapter_digest():
        raise Rejected('POLICY_REQUIRED', 'Review the current native adapter before publication.', 409)
    definition = edit_draft(actor, project.pk, {'name': payload['name'], 'header_bytes': 0})
    content = manifest(policy.adapter_sha256)
    if executable:
        from .native_dispatch import enabled
        from scripts.storage_protocol import executable_manifest, package_digest
        enabled()
        content = executable_manifest(policy.adapter_sha256, package_digest())
    version = TestVersion.objects.create(definition=definition, number=1, manifest=content,
        manifest_sha256=checksum(content), created_by=user)
    # Approval and execution grants use the existing independent administrator services.
    audit(user, project, 'storage.version_published', version.pk)
    return version


def permitted_versions(user, project, *, principal=None):
    member = current_member(user, project)
    if member is None:
        return TestVersion.objects.none()
    query = TestVersion.objects.filter(definition__project=project, manifest__plugin='windows_directory_storage',
        testgrant__membership=member, approvals__revoked_at=None, approvals__isnull=False)
    if principal:
        query = query.filter(pk__in=principal.versions.values('pk'))
    return query.select_related('definition').distinct().order_by('definition__name', 'number')


@transaction.atomic
def submit(actor, project_id, registration_id, key, payload):
    validate_key(key)
    exact_keys(payload, {'version_id', 'parameters', 'queue_seconds'}, {'software_commit'})
    selected = parameters(payload['parameters'])
    duration = payload['queue_seconds']
    commit = payload.get('software_commit')
    if type(duration) is not int or not 30 <= duration <= 86400:
        raise ContractError('Queue duration must be 30 to 86400 seconds.')
    if commit is not None and (not isinstance(commit, str) or not re.fullmatch('[0-9a-f]{7,64}', commit)):
        raise ContractError('Expected a software revision or null.')
    user, project, member, principal, registration = registration_scope(actor, project_id, registration_id)
    version = TestVersion.objects.filter(pk=identifier(payload['version_id']), definition__project=project).first()
    if version is None or not TestGrant.objects.filter(membership=member, version=version, test=version.definition).exists():
        raise Rejected('FORBIDDEN_TEST', 'An explicit native version grant is required.', 403)
    if not TestApproval.objects.filter(version=version, revoked_at=None).exists():
        raise Rejected('UNAPPROVED_VERSION', 'Current version approval is required.', 403)
    if principal and (not principal.versions.filter(pk=version.pk).exists() or not principal.devices.filter(pk=registration.device_id).exists()):
        raise Rejected('FORBIDDEN_SERVICE_SCOPE', 'Native request is outside this service scope.', 403)
    content = validate_manifest(version.manifest)
    if checksum(content) != version.manifest_sha256:
        raise Rejected('VERSION_CONFLICT', 'The version digest differs from its stored content.', 409)
    policy = registration.readiness_policy
    if policy is None or policy.adapter_sha256 != content['adapter_sha256'] or policy.adapter_sha256 != adapter_digest():
        raise Rejected('POLICY_REQUIRED', 'A matching current adapter policy is required.', 409)
    if selected.size_bytes > policy.max_size_bytes or selected.timeout_seconds > policy.timeout_seconds:
        raise Rejected('POLICY_LIMIT', 'Requested size or duration exceeds the approved directory policy.', 409)
    request = {'project_id': str(project.pk), 'registration_id': str(registration.pk), 'version_id': str(version.pk),
               'parameters': asdict(selected), 'queue_seconds': duration, 'software_commit': commit}
    request_sha = checksum(request)
    requester_key = f'service:{principal.pk}' if principal else f'user:{user.pk}'
    previous = Batch.objects.filter(requester_key=requester_key, idempotency_key=key).first()
    if previous:
        if previous.request_sha256 != request_sha:
            raise Rejected('IDEMPOTENCY_CONFLICT', 'This key already identifies different request content.', 409)
        return previous, False
    batch = Batch.objects.create(project=project, requester=user, principal=principal, requester_key=requester_key,
        idempotency_key=key, request_sha256=request_sha)
    snapshot = {'schema_version': 1, 'test_version_id': str(version.pk), 'test_name': version.definition.name,
        'manifest': content, 'manifest_sha256': version.manifest_sha256, 'device_id': str(registration.device_id),
        'device_name': registration.device.name, 'device_source': 'actual', 'device_capabilities': registration.device.capabilities,
        'firmware': None, 'hardware_revision': None, 'software_commit': commit, 'agent_version': None, 'environment': None,
        'parameters': asdict(selected), 'inputs': {}, 'requester_id': user.pk,
        'service_principal_id': str(principal.pk) if principal else None, 'submission_token_id': str(actor.token_id) if actor.token_id else None,
        'session_epoch': user.session_epoch, 'native_storage': {
            'registration_id': str(registration.pk), 'agent_id': str(registration.agent_id), 'policy_id': str(policy.pk),
            'volume_id': registration.volume_id, 'directory_key': registration.directory_key, 'marker_sha256': registration.marker_sha256,
            'resource_id': str(registration.resource_id), 'policy_max_size_bytes': policy.max_size_bytes,
            'policy_timeout_seconds': policy.timeout_seconds}}
    reason = 'NATIVE_AWAITING_ALLOCATION' if settings.NATIVE_STORAGE_DISPATCH and content['execution_available'] else 'NATIVE_DISPATCH_DISABLED'
    job = Job.objects.create(batch=batch, version=version, device_id=registration.device_id, parameters=asdict(selected),
        snapshot=snapshot, queue_deadline=timezone.now() + timedelta(seconds=duration), dispatch_reason=reason)
    Run.objects.create(job=job)
    audit(user, project, 'storage.request_queued', job.pk)
    return batch, True


def expire_pending():
    now = timezone.now()
    candidates = Job.objects.filter(Q(snapshot__has_key='native_storage') | Q(snapshot__has_key='native_network'), state='queued', queue_deadline__lte=now).values_list(
        'pk', 'batch__requester_id', 'batch__project_id')
    for job_id, requester_id, project_id in list(candidates):
        with transaction.atomic():
            User.objects.select_for_update().get(pk=requester_id)
            Project.objects.select_for_update().get(pk=project_id)
            job = Job.objects.select_for_update().get(pk=job_id)
            if job.state == 'queued' and job.queue_deadline <= now:
                job.state, job.dispatch_reason = 'expired', 'QUEUE_DEADLINE_ELAPSED'
                job.save(update_fields=['state', 'dispatch_reason'])
                audit(None, job.batch.project, 'network.request_expired' if 'native_network' in job.snapshot else 'storage.request_expired', job.pk)
