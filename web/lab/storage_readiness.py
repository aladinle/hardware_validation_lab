"""Explicit adapter approval and expiring read-only preconditions. No physical dispatch."""
from datetime import timedelta
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.utils import timezone
from contracts.v1 import ContractError, exact_keys, identifier
from scripts.storage_readiness import adapter_digest, FRESHNESS_SECONDS, MIB, RESERVE_BYTES
from .agent_services import authenticate_agent, device_scope
from .models import AgentDevice, Lease, Resource, StorageDirectory, StorageReadiness, StorageReadinessPolicy
from .services import audit
from .storage_directories import digest
from .submissions import checksum, locked_scope, Rejected


def policy_data(policy):
    if policy is None:
        return None
    return {'id': str(policy.pk), 'adapter_sha256': policy.adapter_sha256,
            'max_size_bytes': policy.max_size_bytes, 'timeout_seconds': policy.timeout_seconds,
            'reserve_bytes': RESERVE_BYTES, 'freshness_seconds': FRESHNESS_SECONDS}


@transaction.atomic
def approve_policy(actor, project_id, registration_id, payload):
    user, project, *_ = locked_scope(actor, project_id, manager=True)
    exact_keys(payload, {'enabled'}, {'adapter_sha256', 'max_size_bytes', 'timeout_seconds'})
    if type(payload['enabled']) is not bool:
        raise ContractError('Expected an enabled boolean.')
    registration = StorageDirectory.objects.select_for_update().filter(pk=registration_id, project=project).first()
    if registration is None:
        raise Http404
    if not payload['enabled']:
        if set(payload) != {'enabled'}:
            raise ContractError('Disable accepts only enabled.')
        if registration.readiness_policy_id is not None:
            registration.readiness_policy = None
            registration.latest_readiness = None
            registration.save(update_fields=['readiness_policy', 'latest_readiness'])
            audit(user, project, 'storage.policy_disabled', registration.pk)
        return registration
    exact_keys(payload, {'enabled', 'adapter_sha256', 'max_size_bytes', 'timeout_seconds'})
    size, timeout = payload['max_size_bytes'], payload['timeout_seconds']
    sha = digest(payload['adapter_sha256'])
    if type(size) is not int or not 4096 <= size <= 16 * MIB or type(timeout) is not int or not 1 <= timeout <= 30:
        raise ContractError('Use bounded size and duration.')
    if not registration.enabled or sha != adapter_digest():
        raise Rejected('ADAPTER_UNAVAILABLE', 'Enable the registration and review the current native adapter revision.', 409)
    previous = registration.readiness_policy
    if previous and (previous.adapter_sha256, previous.max_size_bytes, previous.timeout_seconds) == (sha, size, timeout):
        return registration
    registration.readiness_policy = StorageReadinessPolicy.objects.create(registration=registration, adapter_sha256=sha,
        max_size_bytes=size, timeout_seconds=timeout, approved_by=user)
    registration.latest_readiness = None
    registration.save(update_fields=['readiness_policy', 'latest_readiness'])
    audit(user, project, 'storage.policy_approved', registration.readiness_policy_id)
    return registration


def resources(registration):
    return Resource.objects.filter(
        Q(pk=registration.resource_id)
        | Q(project_id=registration.project_id, kind='device', key=str(registration.device_id))
        | Q(project_id=registration.project_id, kind='agent', key=str(registration.agent_id))
    )


def readiness_data(registration, *, owned_attempt=None, require_fresh=True):
    """Re-evaluate current facts; never cache PRECHECK_READY as execution authority."""
    policy, report, observation = registration.readiness_policy, registration.latest_readiness, registration.latest_observation
    reasons = []
    now = timezone.now()
    expires_at = None
    if not registration.enabled or not registration.device.enabled:
        reasons.append('DIRECTORY_DISABLED')
    if registration.device.source != 'actual' or 'directory_storage' not in registration.device.capabilities:
        reasons.append('CAPABILITY_UNAVAILABLE')
    agent = registration.agent
    if not agent.enabled or agent.enrolled_at is None or not AgentDevice.objects.filter(
            agent=agent, device_id=registration.device_id, active=True).exists():
        reasons.append('AGENT_UNAVAILABLE')
    if policy is None:
        reasons.append('POLICY_REQUIRED')
    elif policy.adapter_sha256 != adapter_digest():
        reasons.append('ADAPTER_CHANGED')
    if report is None:
        reasons.append('PREFLIGHT_REQUIRED')
    else:
        if report.policy_id != registration.readiness_policy_id:
            reasons.append('POLICY_CHANGED')
        if report.credential.revoked_at is not None or report.credential.expires_at <= now:
            reasons.append('CREDENTIAL_UNAVAILABLE')
        version = report.data['python_version']
        if report.data['platform'] != 'Windows' or version[0] != 3 or version[1] < 11:
            reasons.append('PLATFORM_UNSUPPORTED')
        if report.data['probe_status'] != 'OBSERVED':
            reasons.append('LOCAL_PROBE_FAILED')
        if observation is None or report.observation_id != registration.latest_observation_id:
            reasons.append('OBSERVATION_CHANGED')
        elif policy:
            expires_at = min(observation.observed_at, observation.received_at, report.received_at) + timedelta(seconds=FRESHNESS_SECONDS)
            if (require_fresh and expires_at <= now) or observation.observed_at > now + timedelta(seconds=5):
                reasons.append('OBSERVATION_STALE')
            if observation.observed_at < policy.created_at:
                reasons.append('OBSERVATION_BEFORE_APPROVAL')
            if not observation.identity_matches:
                reasons.append('IDENTITY_MISMATCH')
            if observation.data['available_bytes'] < RESERVE_BYTES + policy.max_size_bytes:
                reasons.append('INSUFFICIENT_SPACE')
    owned_resources = resources(registration)
    if owned_resources.filter(quarantined=True).exists():
        reasons.append('RESOURCE_QUARANTINED')
    # An expired lease remains held until stopped/readiness/evidence are reconciled.
    held = Lease.objects.filter(resource__in=owned_resources, released_at=None)
    # Internal callers must first validate the complete original fence set.
    if owned_attempt is not None:
        held = held.exclude(attempt=owned_attempt)
    if held.exists():
        reasons.append('RESOURCE_HELD')
    return {'preflight_status': 'BLOCKED' if reasons else 'PRECHECK_READY', 'reasons': reasons,
            'expires_at': expires_at.isoformat() if expires_at else None,
            'execution_available': False, 'hardware_readiness': 'NOT_EVALUATED', 'policy': policy_data(policy)}


def scoped_registration(agent_id, raw, registration_id):
    agent, credential = authenticate_agent(agent_id, raw)
    registration = StorageDirectory.objects.select_for_update().filter(
        pk=identifier(registration_id), agent=agent, project=agent.project, enabled=True,
        device__enabled=True, device__source='actual',
    ).first()
    if registration is None or str(registration.device_id) not in device_scope(agent):
        raise Http404
    return registration, credential


@transaction.atomic
def configuration(agent_id, raw, payload):
    exact_keys(payload, {'registration_id'})
    registration, _ = scoped_registration(agent_id, raw, payload['registration_id'])
    return {'registration_id': str(registration.pk), 'policy': policy_data(registration.readiness_policy),
            'execution_available': False}


@transaction.atomic
def attest(agent_id, raw, payload):
    exact_keys(payload, {'schema_version', 'registration_id', 'policy_id', 'readiness_id', 'observation_id',
                         'adapter_sha256', 'platform', 'python_version', 'probe_status'})
    if type(payload['schema_version']) is not int or payload['schema_version'] != 1:
        raise ContractError('Unsupported readiness schema.')
    registration, credential = scoped_registration(agent_id, raw, payload['registration_id'])
    policy = registration.readiness_policy
    if policy is None or str(policy.pk) != identifier(payload['policy_id']):
        raise Rejected('POLICY_CHANGED', 'A current administrator approval is required.', 409)
    sha = digest(payload['adapter_sha256'])
    if sha != policy.adapter_sha256 or sha != adapter_digest():
        raise Rejected('ADAPTER_CHANGED', 'The approved adapter differs from this report.', 409)
    version = payload['python_version']
    if (payload['platform'] not in ('Windows', 'Linux', 'Darwin') or not isinstance(version, list) or len(version) != 3
            or any(type(value) is not int or not 0 <= value <= 999 for value in version)
            or payload['probe_status'] not in ('OBSERVED', 'ERROR')):
        raise ContractError('Expected explicit bounded platform and probe metadata.')
    readiness_id = identifier(payload['readiness_id'])
    content_sha = checksum(payload)
    previous = StorageReadiness.objects.filter(registration=registration, readiness_id=readiness_id).first()
    if previous:
        if previous.content_sha256 != content_sha:
            raise Rejected('READINESS_CONFLICT', 'Readiness ID already has different content.', 409)
        return {'registration_id': str(registration.pk), 'readiness_id': str(previous.readiness_id),
                'recorded': True, 'replayed': True, **readiness_data(registration)}
    observation = None
    if payload['probe_status'] == 'OBSERVED':
        observation = registration.observations.filter(observation_id=identifier(payload['observation_id'])).first()
        if observation is None or observation.pk != registration.latest_observation_id:
            raise Rejected('OBSERVATION_CHANGED', 'Use the latest native directory observation.', 409)
    elif payload['observation_id'] is not None:
        raise ContractError('A failed probe has no observation.')
    report = StorageReadiness.objects.create(registration=registration, readiness_id=readiness_id, policy=policy,
        observation=observation, credential=credential, content_sha256=content_sha, data=payload)
    registration.latest_readiness = report
    registration.save(update_fields=['latest_readiness'])
    audit(None, registration.project, 'storage.preflight_observed' if observation else 'storage.preflight_failed', report.pk)
    return {'registration_id': str(registration.pk), 'readiness_id': str(report.readiness_id),
            'recorded': True, 'replayed': False, **readiness_data(registration)}
