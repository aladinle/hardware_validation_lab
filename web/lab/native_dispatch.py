"""Gated native ownership protocol. Never executes IO or releases a lease."""
import base64
from datetime import timedelta
import hashlib
import hmac
from uuid import uuid4

from django.conf import settings
from django.db import connection, transaction
from django.http import Http404
from django.utils import timezone
from contracts.v1 import ContractError, exact_keys, identifier
from scripts.storage_protocol import parameters, validate_manifest
from scripts import storage_protocol, network_protocol
from scripts.storage_readiness import adapter_digest
from .agent_services import authenticate_agent
from .dispatch import ASSIGNMENT_WINDOW, CONTACT_WINDOW, MAX_WORKER_SLOTS, resource, slot_keys
from .models import (Agent, AgentCredential, Attempt, Cancellation, DispatchPolicy, ExecutionEvent, Job, Lease, Project,
                     Resource, StorageDirectory, TestApproval, TestGrant, User)
from .native_storage import expire_pending, registration_scope
from .recovery import allocation_failure, quarantine
from .services import audit, digest
from .storage_readiness import readiness_data as storage_readiness_data
from .submissions import Actor, checksum, Rejected

SOURCE = 'server_native_directory_assignment'
NETWORK = network_protocol.SOURCE


def protocol(source):
    if source not in (SOURCE, NETWORK):
        raise ContractError('Unknown native workload source.')
    return network_protocol if source == NETWORK else storage_protocol


def execution_assignment(value):
    return protocol(value.get('source')).execution_assignment(value)


def source_of(job):
    return NETWORK if 'native_network' in job.snapshot else SOURCE


def readiness_data(record, **kwargs):
    from .models import NetworkEndpoint
    if isinstance(record, NetworkEndpoint):
        from .native_network import readiness_data as network_readiness
        return network_readiness(record, **kwargs)
    return storage_readiness_data(record, **kwargs)


def action(source, suffix):
    return ('network.' if source == NETWORK else 'storage.') + suffix


def enabled(source=SOURCE):
    flag = settings.NATIVE_NETWORK_DISPATCH if source == NETWORK else settings.NATIVE_STORAGE_DISPATCH
    protocol(source)
    if connection.vendor != 'postgresql' or not flag:
        raise Rejected('NATIVE_DISPATCH_DISABLED', 'Native worker/evidence integration is not enabled.', 409)


def claim_token(attempt):
    domain = 'native-network-v1' if 'native_network' in attempt.job.snapshot else 'native-storage-v2'
    body = f'{domain}:{attempt.pk}:{attempt.agent_id}:{attempt.epoch}'.encode()
    return 'hvc_' + base64.urlsafe_b64encode(hmac.new(settings.SECRET_KEY.encode(), body, hashlib.sha256).digest()).decode().rstrip('=')


def packet(attempt):
    return {**attempt.assignment, 'claim_token': claim_token(attempt)}


def authority(job):
    if 'native_network' in job.snapshot:
        from .native_network import authority as network_authority
        return network_authority(job)
    principal = job.batch.principal
    token_id = job.snapshot.get('submission_token_id')
    if principal and not token_id:
        raise Rejected('REQUESTER_REVOKED', 'Service credential context is unavailable.', 403)
    native = job.snapshot.get('native_storage')
    if not isinstance(native, dict):
        raise Rejected('CONTEXT_CONFLICT', 'Native request context is unavailable.', 409)
    actor = Actor(job.batch.requester_id, principal.pk if principal else None, token_id)
    user, project, member, _, registration = registration_scope(actor, job.batch.project_id, native['registration_id'])
    version = job.version
    manifest = validate_manifest(version.manifest, executable=True)
    selected = parameters(job.parameters)
    policy = registration.readiness_policy
    if (user.session_epoch != job.snapshot.get('session_epoch') or version.definition.project_id != project.pk
            or not TestGrant.objects.filter(membership=member, version=version, test=version.definition).exists()
            or not TestApproval.objects.filter(version=version, revoked_at=None).exists()
            or (principal and not principal.versions.filter(pk=version.pk).exists())):
        raise Rejected('REQUESTER_REVOKED', 'Current requester, version approval and grants are required.', 403)
    if (manifest != job.snapshot.get('manifest') or checksum(manifest) != version.manifest_sha256
            or version.manifest_sha256 != job.snapshot.get('manifest_sha256')
            or job.parameters != job.snapshot.get('parameters') or job.expected_id is not None or job.actual_id is not None
            or job.device_id != registration.device_id or policy is None):
        raise Rejected('CONTEXT_CONFLICT', 'Accepted native request context changed.', 409)
    expected = {'registration_id': str(registration.pk), 'agent_id': str(registration.agent_id), 'policy_id': str(policy.pk),
        'volume_id': registration.volume_id, 'directory_key': registration.directory_key, 'marker_sha256': registration.marker_sha256,
        'resource_id': str(registration.resource_id), 'policy_max_size_bytes': policy.max_size_bytes, 'policy_timeout_seconds': policy.timeout_seconds}
    if native != expected or policy.adapter_sha256 != adapter_digest() or policy.adapter_sha256 != manifest['adapter_sha256']:
        raise Rejected('POLICY_CHANGED', 'Registration or approved adapter policy changed.', 409)
    if selected.size_bytes > policy.max_size_bytes or selected.timeout_seconds > policy.timeout_seconds or manifest['runner_sha256'] != storage_protocol.package_digest():
        raise Rejected('PACKAGE_CHANGED', 'Reviewed native package or limits changed.', 409)
    return registration


def agent_available(agent, runner_sha256):
    if (not agent.enabled or agent.enrolled_at is None or agent.journal_id is None
            or agent.execution_platform != 'Windows' or agent.execution_package_sha256 != runner_sha256
            or agent.execution_contact_at is None or agent.execution_contact_at + CONTACT_WINDOW <= timezone.now()
            or not AgentCredential.objects.filter(agent=agent, revoked_at=None, expires_at__gt=timezone.now()).exists()):
        raise Rejected('NATIVE_AGENT_UNAVAILABLE', 'A recent authenticated native journal/package poll is required.', 409)


def schedule_once(source=SOURCE):
    enabled(source)
    expire_pending()
    from .recovery import sweep
    sweep()
    count = settings.NATIVE_STORAGE_WORKER_SLOTS
    if type(count) is not int or not 1 <= count <= MAX_WORKER_SLOTS:
        raise ContractError('Native capacity must be between one and sixteen.')
    candidates = Job.objects.filter(state='queued', snapshot__has_key='native_network' if source == NETWORK else 'native_storage',
        version__manifest__execution_available=True).order_by('created_at', 'pk').values_list('pk', flat=True)
    for job_id in list(candidates):
        try:
            execution_id = allocate(job_id, count)
        except (Rejected, ContractError, Http404):
            # Recheck pending work on the next scan; an unavailable requester or
            # stale agent must not prevent later independent jobs being considered.
            continue
        if execution_id:
            return execution_id
    return None


@transaction.atomic
def allocate(job_id, count):
    if type(count) is not int or not 1 <= count <= MAX_WORKER_SLOTS:
        raise ContractError('Native capacity must be between one and sixteen.')
    clock = resource('global', 'allocation_clock')
    clock = Resource.objects.select_for_update().get(pk=clock.pk)
    candidate = Job.objects.select_related('batch').get(pk=job_id)
    source = source_of(candidate)
    enabled(source)
    User.objects.select_for_update().get(pk=candidate.batch.requester_id)
    Project.objects.select_for_update().get(pk=candidate.batch.project_id)
    job = Job.objects.select_for_update().get(pk=job_id)
    if job.state != 'queued' or job.queue_deadline <= timezone.now() or job.attempts.exists() or Cancellation.objects.filter(job=job).exists():
        return None
    registration = authority(job)
    agent = Agent.objects.select_for_update().get(pk=registration.agent_id)
    registration = type(registration).objects.select_for_update().get(pk=registration.pk)
    agent_available(agent, job.version.manifest['runner_sha256'])
    if readiness_data(registration)['preflight_status'] != 'PRECHECK_READY':
        return None
    slots = [resource('global', key) for key in slot_keys(count)]
    held = Lease.objects.filter(resource__kind='global', resource__project=None, released_at=None)
    if held.count() >= count:
        return None
    occupied = set(held.values_list('resource_id', flat=True))
    worker = next((row for row in slots if row.pk not in occupied and not row.quarantined), None)
    if worker is None:
        return None
    agent_resource = resource('agent', str(agent.pk), registration.project)
    device_resource = resource('device', str(registration.device_id), registration.project)
    resource_ids = {agent_resource.pk, device_resource.pk, registration.resource_id, worker.pk}
    locked = list(Resource.objects.select_for_update().filter(pk__in=resource_ids).order_by('pk'))
    if len(locked) != 4 or any(row.quarantined for row in locked) or Lease.objects.filter(resource__in=locked, released_at=None).exists():
        return None
    # Same allocation clock and worker pool as simulation; neither path can
    # reserve overlapping native/simulated capacity in separate transactions.
    epoch = max(clock.fencing_epoch, Resource.objects.order_by('-fencing_epoch').values_list('fencing_epoch', flat=True).first() or 0) + 1
    deadline = timezone.now() + ASSIGNMENT_WINDOW
    attempt = Attempt(id=uuid4(), job=job, agent=agent, epoch=epoch, state='reserved', deadline=deadline)
    if source == NETWORK:
        from .native_network import envelope as network_envelope
        envelope = network_envelope(attempt, registration, agent_resource, device_resource, worker)
        envelope['claim_token'] = claim_token(attempt)
    else:
        envelope = {'schema_version': 2, 'source': SOURCE, 'execution_id': str(attempt.pk), 'job_id': str(job.pk), 'run_id': str(job.run.pk),
            'project_id': str(registration.project_id), 'agent_id': str(agent.pk), 'device_id': str(registration.device_id),
            'registration_id': str(registration.pk), 'policy_id': str(registration.readiness_policy_id),
            'epoch': epoch, 'deadline': deadline.isoformat(), 'adapter_sha256': job.version.manifest['adapter_sha256'],
            'volume_id': registration.volume_id, 'directory_key': registration.directory_key, 'marker_sha256': registration.marker_sha256,
            'claim_token': claim_token(attempt), 'parameters': job.parameters,
            'resources': {'agent': str(agent_resource.pk), 'device': str(device_resource.pk), 'volume': str(registration.resource_id)},
            'worker_resource_id': str(worker.pk), 'journal_id': str(agent.journal_id), 'runner_sha256': job.version.manifest['runner_sha256'],
            'readiness_id': str(registration.latest_readiness.readiness_id), 'version_id': str(job.version_id), 'manifest_sha256': job.version.manifest_sha256}
    execution_assignment(envelope)
    attempt.claim_digest = digest(envelope.pop('claim_token'))
    attempt.assignment = envelope
    attempt.save(force_insert=True)
    clock.fencing_epoch = epoch
    clock.save(update_fields=['fencing_epoch'])
    for owned in locked:
        owned.fencing_epoch = epoch
        owned.save(update_fields=['fencing_epoch'])
        Lease.objects.create(resource=owned, attempt=attempt, epoch=epoch, expires_at=deadline)
    job.state, job.dispatch_reason = 'reserved', ''
    job.save(update_fields=['state', 'dispatch_reason'])
    audit(None, registration.project, action(source, 'attempt_assigned'), attempt.pk)
    return str(attempt.pk)


def ownership(attempt):
    parsed = execution_assignment(packet(attempt))
    request = parsed.request
    job = attempt.job
    if (request.execution_id != str(attempt.pk) or request.job_id != str(job.pk) or request.run_id != str(job.run.pk)
            or request.agent_id != str(attempt.agent_id) or request.project_id != str(job.batch.project_id)
            or attempt.agent.project_id != job.batch.project_id
            or request.device_id != str(job.device_id) or parsed.version_id != str(job.version_id)
            or parsed.manifest_sha256 != job.snapshot['manifest_sha256'] or request.epoch != attempt.epoch
            or parsed.journal_id != str(attempt.agent.journal_id) or parsed.runner_sha256 != attempt.agent.execution_package_sha256):
        raise Rejected('NATIVE_CONTEXT_CONFLICT', 'Native attempt context changed; leases remain held.', 409)
    leases = list(attempt.leases.select_related('resource'))
    ids = set(request.resource_ids) | {parsed.worker_resource_id}
    locked = {str(row.pk): row for row in Resource.objects.select_for_update().filter(pk__in=ids).order_by('pk')}
    if len(leases) != 4 or set(str(lease.resource_id) for lease in leases) != ids or set(locked) != ids:
        raise Rejected('STALE_FENCE', 'The original native resource set is required.', 409)
    network = attempt.assignment['source'] == NETWORK
    roles = dict(zip(('agent', 'device', 'endpoint' if network else 'volume'), request.resource_ids))
    expected = {'agent': ('agent', job.batch.project_id, str(attempt.agent_id)),
                'device': ('device', job.batch.project_id, str(job.device_id)),
                }
    if network:
        from .native_network import endpoint_key
        expected['endpoint'] = ('shared', None, endpoint_key(request.parameters))
    else:
        expected['volume'] = ('shared', None, 'storage-volume:' + hashlib.sha256(request.volume_id.encode()).hexdigest())
    for role, resource_id in roles.items():
        row = locked[resource_id]
        if (row.kind, row.project_id, row.key) != expected[role]:
            raise Rejected('STALE_FENCE', 'Native resource role mismatch.', 409)
    worker = locked[parsed.worker_resource_id]
    if worker.kind != 'global' or worker.project_id is not None or worker.key not in slot_keys(MAX_WORKER_SLOTS):
        raise Rejected('STALE_FENCE', 'Original worker capacity identity is required.', 409)
    for lease in leases:
        lease.resource = locked[str(lease.resource_id)]
        if lease.released_at is not None or lease.epoch != attempt.epoch or lease.resource.fencing_epoch != attempt.epoch:
            raise Rejected('STALE_FENCE', 'Native resource fencing changed; leases remain held.', 409)
    return leases


def safety_reason(attempt, leases):
    if attempt.state == 'quarantined':
        return 'NATIVE_QUARANTINED'
    failure = allocation_failure(attempt, attempt.agent, leases)
    if failure:
        return failure
    if any(lease.resource.quarantined for lease in leases):
        return 'RESOURCE_QUARANTINED'
    try:
        registration = authority(attempt.job)
        status = readiness_data(registration, owned_attempt=attempt, require_fresh=attempt.state == 'reserved')
        if status['preflight_status'] != 'PRECHECK_READY':
            return 'NATIVE_PREFLIGHT_UNAVAILABLE'
    except (Rejected, ContractError, Http404):
        return 'NATIVE_AUTHORITY_REVOKED'
    return None


def receiver(agent_id, raw, payload, *, allow_released=False, source=SOURCE):
    execution_id = identifier(payload['execution_id'])
    # Match requester -> project -> agent -> attempt, like cancellation/security.
    valid = AgentCredential.objects.filter(agent_id=agent_id, digest=digest(raw), revoked_at=None, expires_at__gt=timezone.now()).exists()
    requester = Attempt.objects.filter(pk=execution_id, agent_id=agent_id, assignment__source=source).values_list('job__batch__requester_id', flat=True).first() if valid else None
    if requester is not None:
        User.objects.select_for_update().get(pk=requester)
    agent, _ = authenticate_agent(agent_id, raw)
    enabled(source)
    attempt = Attempt.objects.select_for_update().filter(pk=execution_id, agent=agent, assignment__source=source).first()
    if (attempt is None or type(payload['epoch']) is not int or payload['epoch'] != attempt.epoch
            or not isinstance(payload['claim_token'], str) or not hmac.compare_digest(digest(payload['claim_token']), attempt.claim_digest)):
        raise Rejected('STALE_CLAIM', 'Native claim identity mismatch.', 409)
    if allow_released and hasattr(attempt, 'native_release'):
        return attempt, []
    leases = ownership(attempt)
    return attempt, leases


@transaction.atomic
def poll(agent_id, raw, payload, *, source=SOURCE):
    exact_keys(payload, {'schema_version', 'journal_id', 'runner_sha256', 'platform'})
    if type(payload['schema_version']) is not int or payload['schema_version'] != 2 or payload['platform'] != 'Windows':
        raise ContractError('Native journal protocol requires Windows schema 2.')
    # Lock any owning requester before authentication acquires the project lock.
    valid = AgentCredential.objects.filter(agent_id=agent_id, digest=digest(raw), revoked_at=None, expires_at__gt=timezone.now()).exists()
    current = Attempt.objects.filter(agent_id=agent_id, assignment__source=source, leases__isnull=False, leases__released_at=None).order_by('epoch').first() if valid else None
    if current:
        User.objects.select_for_update().get(pk=current.job.batch.requester_id)
    agent, _ = authenticate_agent(agent_id, raw)
    enabled(source)
    journal_id = identifier(payload['journal_id'])
    if (payload['runner_sha256'] != protocol(source).package_digest() or DispatchPolicy.objects.filter(agent=agent).exists()
            or agent.execution_enabled or agent.agentdevice_set.filter(active=True).exclude(device__source='actual').exists()):
        raise Rejected('NATIVE_PACKAGE_REQUIRED', 'Use a dedicated native identity and reviewed package.', 409)
    if ((agent.journal_id is not None and str(agent.journal_id) != journal_id)
            or agent.execution_package_sha256 not in ('', payload['runner_sha256'])):
        raise Rejected('NATIVE_JOURNAL_CONFLICT', 'Preserve the original journal/package identity.', 409)
    response = {'schema_version': 2, 'assignment': None, 'cancel_requested': False, 'execution_available': False}
    if current:
        current = Attempt.objects.select_for_update().get(pk=current.pk)
        reason = safety_reason(current, ownership(current))
        if reason:
            quarantine(current, reason)
        cancellation = Cancellation.objects.filter(job=current.job).exists()
        response.update(execution_id=str(current.pk), state=current.state, cancel_requested=cancellation)
        response['ever_claimed'] = current.events.filter(sequence=1, kind='native_claim_accepted').exists()
        if not reason and not cancellation:
            response.update(assignment=packet(current), redelivered=True)
        else:
            response['reconciliation'] = packet(current)
    first = agent.journal_id is None
    agent.journal_id, agent.execution_package_sha256 = journal_id, payload['runner_sha256']
    agent.execution_platform, agent.execution_contact_at = 'Windows', timezone.now()
    agent.save(update_fields=['journal_id', 'execution_package_sha256', 'execution_platform', 'execution_contact_at'])
    if first:
        audit(None, agent.project, action(source, 'journal_bound'), agent.pk)
    return response


@transaction.atomic
def claim(agent_id, raw, payload, *, source=SOURCE):
    exact_keys(payload, {'execution_id', 'epoch', 'claim_token'})
    attempt, leases = receiver(agent_id, raw, payload, source=source)
    reason = safety_reason(attempt, leases)
    if reason:
        quarantine(attempt, reason)
    cancelled = Cancellation.objects.filter(job=attempt.job).exists()
    allowed = not reason and not cancelled and attempt.state in ('reserved', 'running')
    if allowed and attempt.state == 'reserved':
        attempt.state = 'running'
        attempt.save(update_fields=['state'])
        Job.objects.filter(pk=attempt.job_id).update(state='running')
        ExecutionEvent.objects.create(attempt=attempt, sequence=1, kind='native_claim_accepted',
            body_sha256=checksum({'execution_id': str(attempt.pk), 'epoch': attempt.epoch, 'journal_id': attempt.assignment['journal_id']}))
        audit(None, attempt.job.batch.project, action(source, 'claim_accepted'), attempt.pk)
    attempt.agent.execution_contact_at = timezone.now()
    attempt.agent.save(update_fields=['execution_contact_at'])
    return {'execution_id': str(attempt.pk), 'epoch': attempt.epoch, 'state': attempt.state,
            'launch_allowed': allowed, 'cancel_requested': cancelled, 'leases_released': False}


@transaction.atomic
def control(agent_id, raw, payload, *, source=SOURCE):
    exact_keys(payload, {'execution_id', 'epoch', 'claim_token', 'acknowledge'})
    if type(payload['acknowledge']) is not bool:
        raise ContractError('Expected boolean acknowledgement.')
    attempt, leases = receiver(agent_id, raw, payload, source=source)
    reason = safety_reason(attempt, leases)
    if reason:
        quarantine(attempt, reason)
    cancellation = Cancellation.objects.filter(job=attempt.job).first()
    if cancellation and payload['acknowledge'] and cancellation.acknowledged_at is None:
        cancellation.acknowledged_at = timezone.now()
        cancellation.save(update_fields=['acknowledged_at'])
        audit(None, attempt.job.batch.project, action(source, 'cancellation_acknowledged'), attempt.pk)
    attempt.agent.execution_contact_at = timezone.now()
    attempt.agent.save(update_fields=['execution_contact_at'])
    return {'execution_id': str(attempt.pk), 'epoch': attempt.epoch, 'state': attempt.state,
            'cancel_requested': cancellation is not None, 'acknowledged': bool(cancellation and cancellation.acknowledged_at),
            'termination_confirmed': False, 'leases_released': False, 'hardware_readiness': 'NOT_EVALUATED'}
