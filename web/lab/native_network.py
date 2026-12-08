"""Explicit endpoint policy and native network requests. No network IO in HTTP workers."""
from datetime import timedelta
from uuid import uuid4
from django.conf import settings
from django.db import transaction
from django.http import Http404
from django.utils import timezone
from contracts.agents_v1 import timestamp
from contracts.v1 import ContractError, exact_keys, identifier
from scripts import network_protocol as protocol
from scripts.network_check import policy as parse_policy
from .agent_services import authenticate_agent, device_scope
from .dispatch import resource
from .models import (Agent, AgentDevice, Batch, Device, DeviceGrant, Job, Lease, NetworkEndpoint, NetworkPolicy,
    NetworkReadiness, Role, Run, TestApproval, TestGrant, TestVersion)
from .services import audit
from .submissions import Actor, checksum, current_member, edit_draft, locked_scope, Rejected, validate_key


def endpoint_key(configuration):
    return 'network-loopback:' + checksum({key: configuration[key] for key in ('host', 'port', 'path')})


def visible(actor, project_id):
    _, project, role, member, principal = locked_scope(actor, project_id)
    query = NetworkEndpoint.objects.filter(project=project).select_related('agent', 'device', 'readiness_policy', 'latest_readiness__credential')
    if principal:
        query = query.filter(device__in=principal.devices.all())
    if role != Role.ADMIN or principal:
        query = query.filter(device__devicegrant__membership=member) if member else query.none()
    return query.order_by('name', 'pk')


@transaction.atomic
def register(actor, project_id, payload):
    user, project, *_ = locked_scope(actor, project_id, manager=True)
    exact_keys(payload, {'name', 'agent_id', 'device_id', 'configuration'})
    selected = parse_policy(payload['configuration'])
    name = payload['name']
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
        raise ContractError('Expected a bounded endpoint name.')
    agent = Agent.objects.filter(pk=identifier(payload['agent_id']), project=project, enabled=True).first()
    device = Device.objects.filter(pk=identifier(payload['device_id']), project=project, source='actual', enabled=True).first()
    if (agent is None or device is None or 'loopback_http' not in device.capabilities
            or not AgentDevice.objects.filter(agent=agent, device=device, active=True).exists()):
        raise Rejected('NETWORK_SCOPE_REQUIRED', 'Use an actual loopback endpoint device bound to this dedicated agent.', 409)
    previous = NetworkEndpoint.objects.filter(agent=agent, configuration_sha256=checksum(selected)).first()
    if previous:
        if previous.device_id != device.pk:
            raise Rejected('NETWORK_CONFLICT', 'The endpoint identity is already registered.', 409)
        return previous, False
    if NetworkEndpoint.objects.filter(device=device).exists():
        raise Rejected('NETWORK_CONFLICT', 'Use a new registration/device for changed endpoint configuration.', 409)
    record = NetworkEndpoint.objects.create(project=project, agent=agent, device=device, name=name.strip(),
        configuration=selected, configuration_sha256=checksum(selected), resource=resource('shared', endpoint_key(selected)), created_by=user)
    audit(user, project, 'network.endpoint_registered', record.pk)
    return record, True


@transaction.atomic
def set_enabled(actor, project_id, registration_id, enabled):
    user, project, *_ = locked_scope(actor, project_id, manager=True)
    if type(enabled) is not bool:
        raise ContractError('Expected enabled boolean.')
    record = NetworkEndpoint.objects.select_for_update().filter(pk=registration_id, project=project).first()
    if record is None:
        raise Http404
    record.enabled, record.latest_readiness = enabled, None
    record.save(update_fields=['enabled', 'latest_readiness'])
    audit(user, project, 'network.endpoint_enabled' if enabled else 'network.endpoint_disabled', record.pk)
    return record


@transaction.atomic
def approve_policy(actor, project_id, registration_id, payload):
    user, project, *_ = locked_scope(actor, project_id, manager=True)
    exact_keys(payload, {'enabled'}, {'runner_sha256', 'configuration_sha256'})
    if type(payload['enabled']) is not bool:
        raise ContractError('Expected enabled boolean.')
    record = NetworkEndpoint.objects.select_for_update().filter(pk=registration_id, project=project).first()
    if record is None:
        raise Http404
    if not payload['enabled']:
        exact_keys(payload, {'enabled'})
        record.readiness_policy, record.latest_readiness = None, None
        record.save(update_fields=['readiness_policy', 'latest_readiness'])
        audit(user, project, 'network.policy_revoked', record.pk)
        return record
    exact_keys(payload, {'enabled', 'runner_sha256', 'configuration_sha256'})
    if (not record.enabled or payload['runner_sha256'] != protocol.package_digest()
            or payload['configuration_sha256'] != record.configuration_sha256):
        raise Rejected('NETWORK_REVIEW_REQUIRED', 'Review the exact endpoint configuration and installed worker source.', 409)
    previous = record.readiness_policy
    if previous and previous.runner_sha256 == payload['runner_sha256']:
        return record
    record.readiness_policy = NetworkPolicy.objects.create(registration=record, runner_sha256=payload['runner_sha256'],
        configuration_sha256=record.configuration_sha256, approved_by=user)
    record.latest_readiness = None
    record.save(update_fields=['readiness_policy', 'latest_readiness'])
    audit(user, project, 'network.policy_approved', record.readiness_policy_id)
    return record


def scope(actor, project_id, registration_id, *, author=False):
    user, project, role, member, principal = locked_scope(actor, project_id)
    roles = (Role.ADMIN, Role.ENGINEER) if author else (Role.ADMIN, Role.ENGINEER, Role.OPERATOR)
    if role not in roles or (author and principal):
        raise Rejected('FORBIDDEN', 'This role cannot perform the native network action.', 403)
    record = visible(actor, project_id).filter(pk=identifier(str(registration_id))).first()
    if record is None:
        raise Http404
    member = current_member(user, project)
    if member is None or not DeviceGrant.objects.filter(membership=member, device_id=record.device_id).exists():
        raise Rejected('FORBIDDEN_DEVICE', 'An explicit device grant is required.', 403)
    if (not record.enabled or not record.agent.enabled or not record.device.enabled or record.agent.enrolled_at is None
            or 'loopback_http' not in record.device.capabilities or record.device.source != 'actual'
            or record.agent.project_id != project.pk or record.device.project_id != project.pk
            or not AgentDevice.objects.filter(agent_id=record.agent_id, device_id=record.device_id, active=True).exists()):
        raise Rejected('NETWORK_UNAVAILABLE', 'The registered native endpoint is unavailable.', 409)
    return user, project, member, principal, record


def reviewed(record):
    selected = parse_policy(record.configuration)
    approved = record.readiness_policy
    if (approved is None or checksum(selected) != record.configuration_sha256
            or approved.configuration_sha256 != record.configuration_sha256 or approved.runner_sha256 != protocol.package_digest()):
        raise Rejected('NETWORK_POLICY_REQUIRED', 'A matching current endpoint/worker approval is required.', 409)
    return approved


@transaction.atomic
def publish(actor, project_id, registration_id, payload):
    from .native_dispatch import enabled
    enabled(protocol.SOURCE)
    user, project, _, _, record = scope(actor, project_id, registration_id, author=True)
    exact_keys(payload, {'name'})
    approved = reviewed(record)
    definition = edit_draft(actor, project.pk, {'name': payload['name'], 'header_bytes': 0})
    content = protocol.manifest(record.configuration_sha256, approved.runner_sha256)
    version = TestVersion.objects.create(definition=definition, number=1, manifest=content,
        manifest_sha256=checksum(content), created_by=user)
    audit(user, project, 'network.version_published', version.pk)
    return version


@transaction.atomic
def submit(actor, project_id, registration_id, key, payload):
    validate_key(key)
    exact_keys(payload, {'version_id', 'queue_seconds'})
    duration = payload['queue_seconds']
    if type(duration) is not int or not 30 <= duration <= 86400:
        raise ContractError('Queue duration must be 30 to 86400 seconds.')
    user, project, member, principal, record = scope(actor, project_id, registration_id)
    approved = reviewed(record)
    version = TestVersion.objects.filter(pk=identifier(payload['version_id']), definition__project=project).first()
    if (version is None or not TestGrant.objects.filter(membership=member, test=version.definition, version=version).exists()
            or not TestApproval.objects.filter(version=version, revoked_at=None).exists()):
        raise Rejected('FORBIDDEN_TEST', 'An approved network version and explicit test grant are required.', 403)
    content = protocol.validate_manifest(version.manifest)
    if content != protocol.manifest(record.configuration_sha256, approved.runner_sha256) or checksum(content) != version.manifest_sha256:
        raise Rejected('NETWORK_VERSION_CHANGED', 'The version differs from the approved endpoint policy.', 409)
    if principal and (not principal.versions.filter(pk=version.pk).exists() or not principal.devices.filter(pk=record.device_id).exists()):
        raise Rejected('FORBIDDEN_SERVICE_SCOPE', 'Network request exceeds the service scope.', 403)
    request = {'project_id': str(project.pk), 'registration_id': str(record.pk), **payload}
    requester_key = f'service:{principal.pk}' if principal else f'user:{user.pk}'
    previous = Batch.objects.filter(requester_key=requester_key, idempotency_key=key).first()
    if previous:
        if previous.request_sha256 != checksum(request):
            raise Rejected('IDEMPOTENCY_CONFLICT', 'This key already identifies different request content.', 409)
        return previous, False
    batch = Batch.objects.create(project=project, requester=user, principal=principal, requester_key=requester_key,
        idempotency_key=key, request_sha256=checksum(request))
    snapshot = {'schema_version': 1, 'test_version_id': str(version.pk), 'test_name': version.definition.name,
        'manifest': content, 'manifest_sha256': version.manifest_sha256, 'device_id': str(record.device_id),
        'device_name': record.device.name, 'device_source': 'actual', 'device_capabilities': record.device.capabilities,
        'requester_id': user.pk, 'service_principal_id': str(principal.pk) if principal else None,
        'submission_token_id': str(actor.token_id) if actor.token_id else None, 'session_epoch': user.session_epoch,
        'firmware': None, 'hardware_revision': None, 'software_commit': None, 'environment': None, 'inputs': {},
        'parameters': record.configuration, 'native_network': {'registration_id': str(record.pk),
            'agent_id': str(record.agent_id), 'policy_id': str(approved.pk), 'resource_id': str(record.resource_id),
            'configuration_sha256': record.configuration_sha256}}
    Job.objects.create(batch=batch, version=version, device_id=record.device_id, parameters=record.configuration,
        snapshot=snapshot, queue_deadline=timezone.now() + timedelta(seconds=duration),
        dispatch_reason='NATIVE_AWAITING_ALLOCATION' if settings.NATIVE_NETWORK_DISPATCH else 'NATIVE_DISPATCH_DISABLED')
    Run.objects.create(job=batch.jobs.get())
    audit(user, project, 'network.request_queued', batch.jobs.get().pk)
    return batch, True


def authority(job):
    principal = job.batch.principal
    token_id = job.snapshot.get('submission_token_id')
    if principal and not token_id:
        raise Rejected('REQUESTER_REVOKED', 'Service credential context is unavailable.', 403)
    frozen = job.snapshot['native_network']
    user, _, member, principal, record = scope(Actor(job.batch.requester_id, principal.pk if principal else None, token_id),
        job.batch.project_id, frozen['registration_id'])
    approved = reviewed(record)
    content = protocol.validate_manifest(job.version.manifest)
    expected = {'registration_id': str(record.pk), 'agent_id': str(record.agent_id), 'policy_id': str(approved.pk),
        'resource_id': str(record.resource_id), 'configuration_sha256': record.configuration_sha256}
    if (user.session_epoch != job.snapshot.get('session_epoch') or frozen != expected or job.parameters != record.configuration
            or job.parameters != job.snapshot.get('parameters') or content != job.snapshot.get('manifest')
            or content != protocol.manifest(record.configuration_sha256, approved.runner_sha256)
            or job.version.manifest_sha256 != checksum(content) or job.snapshot.get('manifest_sha256') != checksum(content)
            or job.device_id != record.device_id or job.expected_id is not None or job.actual_id is not None
            or not TestGrant.objects.filter(membership=member, test=job.version.definition, version=job.version).exists()
            or not TestApproval.objects.filter(version=job.version, revoked_at=None).exists()
            or (principal and not principal.versions.filter(pk=job.version_id).exists())):
        raise Rejected('NETWORK_AUTHORITY_CHANGED', 'Network requester, policy, version or scope changed.', 409)
    return record


def readiness_data(record, *, owned_attempt=None, require_fresh=True):
    reasons = []
    now, latest, approved = timezone.now(), record.latest_readiness, record.readiness_policy
    if not record.enabled or not record.agent.enabled or not record.device.enabled:
        reasons.append('ENDPOINT_DISABLED')
    if (record.device.source != 'actual' or 'loopback_http' not in record.device.capabilities or record.agent.enrolled_at is None
            or not AgentDevice.objects.filter(agent=record.agent, device=record.device, active=True).exists()):
        reasons.append('AGENT_OR_CAPABILITY_UNAVAILABLE')
    if approved is None or approved.runner_sha256 != protocol.package_digest():
        reasons.append('POLICY_REQUIRED_OR_CHANGED')
    if latest is None:
        reasons.append('CONFIGURATION_ATTESTATION_REQUIRED')
    elif (latest.policy_id != record.readiness_policy_id or latest.data['configuration_sha256'] != record.configuration_sha256
            or latest.credential.revoked_at is not None or latest.credential.expires_at <= now
            or (require_fresh and latest.received_at + timedelta(seconds=30) <= now)):
        reasons.append('ATTESTATION_STALE_OR_CHANGED')
    held = Lease.objects.filter(resource_id__in=[record.resource_id, *list(record_resources(record))], released_at=None)
    if owned_attempt is not None:
        held = held.exclude(attempt=owned_attempt)
    if held.exists():
        reasons.append('RESOURCE_HELD')
    from .models import Resource
    if Resource.objects.filter(pk__in=[record.resource_id, *list(record_resources(record))], quarantined=True).exists():
        reasons.append('RESOURCE_QUARANTINED')
    return {'preflight_status': 'BLOCKED' if reasons else 'PRECHECK_READY', 'reasons': reasons,
        'hardware_readiness': 'NOT_EVALUATED', 'execution_available': False}


def record_resources(record):
    from django.db.models import Q
    from .models import Resource
    return Resource.objects.filter(project=record.project).filter(
        Q(kind='agent', key=str(record.agent_id)) | Q(kind='device', key=str(record.device_id))).values_list('pk', flat=True)


def agent_scope(agent_id, raw, registration_id):
    agent, credential = authenticate_agent(agent_id, raw)
    record = NetworkEndpoint.objects.select_for_update().filter(pk=identifier(registration_id), agent=agent, project=agent.project, enabled=True).first()
    if record is None or str(record.device_id) not in device_scope(agent) or not record.device.enabled:
        raise Http404
    return record, credential


@transaction.atomic
def configuration(agent_id, raw, payload):
    exact_keys(payload, {'registration_id'})
    record, _ = agent_scope(agent_id, raw, payload['registration_id'])
    approved = reviewed(record)
    return {'registration_id': str(record.pk), 'policy_id': str(approved.pk), 'configuration': record.configuration,
        'configuration_sha256': record.configuration_sha256, 'runner_sha256': approved.runner_sha256}


@transaction.atomic
def attest(agent_id, raw, payload):
    exact_keys(payload, {'registration_id', 'policy_id', 'readiness_id', 'configuration_sha256', 'runner_sha256',
        'observed_at', 'platform', 'python_version'})
    record, credential = agent_scope(agent_id, raw, payload['registration_id'])
    approved = reviewed(record)
    version = payload['python_version']
    observed = timezone.datetime.fromisoformat(timestamp(payload['observed_at']).replace('Z', '+00:00'))
    if (payload['policy_id'] != str(approved.pk) or payload['configuration_sha256'] != record.configuration_sha256
            or payload['runner_sha256'] != approved.runner_sha256 or payload['platform'] != 'Windows'
            or not isinstance(version, list) or len(version) != 3 or any(type(v) is not int or not 0 <= v <= 999 for v in version)
            or version[0] != 3 or version[1] < 11):
        raise Rejected('NETWORK_ATTESTATION_REJECTED', 'Use matching current local configuration and supported worker.', 409)
    readiness_id = identifier(payload['readiness_id'])
    previous = NetworkReadiness.objects.filter(registration=record, readiness_id=readiness_id).first()
    if previous:
        if previous.content_sha256 != checksum(payload):
            raise Rejected('READINESS_CONFLICT', 'Readiness identity has different content.', 409)
        return {'readiness_id': str(previous.readiness_id), 'recorded': True, 'replayed': True}
    if abs((timezone.now() - observed).total_seconds()) > 10:
        raise Rejected('NETWORK_ATTESTATION_STALE', 'Use a current local configuration attestation.', 409)
    latest = NetworkReadiness.objects.create(registration=record, policy=approved, credential=credential,
        readiness_id=readiness_id, data=payload, content_sha256=checksum(payload))
    record.latest_readiness = latest
    record.save(update_fields=['latest_readiness'])
    audit(None, record.project, 'network.configuration_attested', latest.pk)
    return {'readiness_id': str(latest.readiness_id), 'recorded': True, 'replayed': False}


def envelope(attempt, record, agent_resource, device_resource, worker):
    job = attempt.job
    return {'schema_version': 3, 'source': protocol.SOURCE, 'execution_id': str(attempt.pk), 'job_id': str(job.pk),
        'run_id': str(job.run.pk), 'project_id': str(record.project_id), 'agent_id': str(record.agent_id),
        'device_id': str(record.device_id), 'registration_id': str(record.pk), 'policy_id': str(record.readiness_policy_id),
        'epoch': attempt.epoch, 'deadline': attempt.deadline.isoformat(), 'configuration_sha256': record.configuration_sha256,
        'parameters': job.parameters, 'resources': {'agent': str(agent_resource.pk), 'device': str(device_resource.pk), 'endpoint': str(record.resource_id)},
        'worker_resource_id': str(worker.pk), 'journal_id': str(record.agent.journal_id),
        'runner_sha256': job.version.manifest['runner_sha256'], 'readiness_id': str(record.latest_readiness.readiness_id),
        'version_id': str(job.version_id), 'manifest_sha256': job.version.manifest_sha256}
