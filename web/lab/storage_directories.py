"""Scoped directory registration and authenticated read-only observations."""
from datetime import datetime, timedelta
import hashlib
import re

from django.db import IntegrityError, transaction
from django.http import Http404
from django.utils import timezone
from contracts.agents_v1 import timestamp
from contracts.v1 import ContractError, exact_keys, identifier
from .agent_services import authenticate_agent, device_scope
from .models import Agent, AgentDevice, Device, DeviceGrant, Membership, Resource, Role, StorageDirectory, StorageDirectoryObservation
from .services import audit
from .submissions import checksum, locked_scope, Rejected


def digest(value):
    if not isinstance(value, str) or not re.fullmatch(r'[0-9a-f]{64}', value):
        raise ContractError('Expected a lowercase SHA-256 digest.')
    return value


def identities(payload):
    volume = payload['volume_id']
    if not isinstance(volume, str) or not re.fullmatch(r'win-volume-[0-9a-f]{64}', volume):
        raise ContractError('Expected a native Windows volume identity.')
    return volume, digest(payload['directory_key']), digest(payload['marker_sha256'])


def visible_directories(actor, project_id):
    user, project, role, member, principal = locked_scope(actor, project_id)
    query = StorageDirectory.objects.filter(project=project).select_related(
        'device', 'agent', 'latest_observation', 'readiness_policy', 'latest_readiness__credential')
    if role != Role.ADMIN or principal:
        member = Membership.objects.filter(project=project, user=user, active=True).first()
        if member is None:
            return query.none()
        query = query.filter(device_id__in=DeviceGrant.objects.filter(membership=member).values('device_id'))
        if principal:
            query = query.filter(device_id__in=principal.devices.values('pk'))
    return query.order_by('created_at', 'pk')


@transaction.atomic
def register_directory(actor, project_id, payload):
    user, project, *_ = locked_scope(actor, project_id, manager=True)
    exact_keys(payload, {'name', 'device_id', 'agent_id', 'volume_id', 'directory_key', 'marker_sha256'})
    name = payload['name']
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80 or any(ord(char) < 32 for char in name):
        raise ContractError('Expected a bounded directory name.')
    volume, directory_key, marker = identities(payload)
    device = Device.objects.filter(pk=identifier(payload['device_id']), project=project, source='actual', enabled=True).first()
    agent = Agent.objects.select_for_update().filter(pk=identifier(payload['agent_id']), project=project, enabled=True).first()
    if not device or not agent or not AgentDevice.objects.filter(agent=agent, device=device, active=True).exists():
        raise Http404
    existing = StorageDirectory.objects.filter(volume_id=volume, directory_key=directory_key).first()
    if existing:
        if (existing.project_id, existing.device_id, existing.agent_id, existing.marker_sha256, existing.name) != (
            project.pk, device.pk, agent.pk, marker, name.strip(),
        ):
            raise Rejected('REGISTRATION_CONFLICT', 'This identity already has a different registration.', 409)
        return existing, False
    resource_key = 'storage-volume:' + hashlib.sha256(volume.encode()).hexdigest()
    resource, _ = Resource.objects.get_or_create(project=None, kind='shared', key=resource_key)
    try:
        with transaction.atomic():
            registration = StorageDirectory.objects.create(project=project, device=device, agent=agent, resource=resource,
                name=name.strip(), volume_id=volume, directory_key=directory_key, marker_sha256=marker, created_by=user)
    except IntegrityError:
        raise Rejected('REGISTRATION_CONFLICT', 'Device or directory identity is already registered.', 409) from None
    audit(user, project, 'storage.directory_registered', registration.pk)
    return registration, True


@transaction.atomic
def set_enabled(actor, project_id, registration_id, enabled):
    user, project, *_ = locked_scope(actor, project_id, manager=True)
    if type(enabled) is not bool:
        raise ContractError('Expected an enabled boolean.')
    registration = StorageDirectory.objects.select_for_update().filter(pk=registration_id, project=project).first()
    if registration is None:
        raise Http404
    if registration.enabled != enabled:
        registration.enabled = enabled
        # A prior observation does not authorize a re-enabled directory.
        registration.latest_observation = None
        registration.latest_readiness = None
        registration.save(update_fields=['enabled', 'latest_observation', 'latest_readiness'])
        audit(user, project, 'storage.directory_enabled' if enabled else 'storage.directory_disabled', registration.pk)
    return registration


def directory_data(registration):
    from .storage_readiness import readiness_data
    observation = registration.latest_observation
    status = 'DISABLED' if not registration.enabled else 'REGISTERED'
    if registration.enabled and observation:
        status = 'OBSERVED' if observation.identity_matches else 'IDENTITY_MISMATCH'
    return {'schema_version': 1, 'id': str(registration.pk), 'name': registration.name,
            'device_id': str(registration.device_id), 'agent_id': str(registration.agent_id),
            'volume_id': registration.volume_id, 'directory_key': registration.directory_key,
            'marker_sha256': registration.marker_sha256, 'resource_id': str(registration.resource_id),
            'enabled': registration.enabled, 'status': status, 'execution_available': False,
            'hardware_readiness': 'NOT_EVALUATED',
            'last_received_at': observation.received_at.isoformat() if observation else None,
            'observation': observation.data if observation else None,
            'readiness': readiness_data(registration)}


@transaction.atomic
def observe_directory(agent_id, raw, payload):
    exact_keys(payload, {'schema_version', 'registration_id', 'observation_id', 'observed_at',
                        'volume_id', 'directory_key', 'marker_sha256', 'total_bytes', 'available_bytes'})
    if type(payload['schema_version']) is not int or payload['schema_version'] != 1:
        raise ContractError('Unsupported observation schema.')
    agent, _ = authenticate_agent(agent_id, raw)
    registration = StorageDirectory.objects.select_for_update().filter(
        pk=identifier(payload['registration_id']), agent=agent, project=agent.project, enabled=True,
        device__enabled=True, device__source='actual',
    ).first()
    if registration is None or str(registration.device_id) not in device_scope(agent):
        raise Http404
    volume, key, marker = identities(payload)
    for field in ('total_bytes', 'available_bytes'):
        if type(payload[field]) is not int or not 0 <= payload[field] < 2**63:
            raise ContractError('Expected bounded filesystem byte counts.')
    if payload['available_bytes'] > payload['total_bytes']:
        raise ContractError('Free space exceeds the reported capacity.')
    observation_id = identifier(payload['observation_id'])
    content_sha = checksum(payload)
    previous = StorageDirectoryObservation.objects.filter(registration=registration, observation_id=observation_id).first()
    if previous:
        if previous.content_sha256 != content_sha:
            raise Rejected('OBSERVATION_CONFLICT', 'Observation ID already has different content.', 409)
        return {'registration_id': str(registration.pk), 'recorded': True, 'replayed': True,
                'identity_matches': previous.identity_matches, 'hardware_readiness': 'NOT_EVALUATED'}
    observed_at = datetime.fromisoformat(timestamp(payload['observed_at']).replace('Z', '+00:00'))
    if abs(timezone.now() - observed_at) > timedelta(minutes=5):
        raise ContractError('A fresh observation timestamp is required.')
    matches = (volume, key, marker) == (registration.volume_id, registration.directory_key, registration.marker_sha256)
    observation = StorageDirectoryObservation.objects.create(registration=registration, observation_id=observation_id,
        observed_at=observed_at, identity_matches=matches, content_sha256=content_sha, data=payload)
    old = registration.latest_observation
    registration.latest_observation = observation
    registration.save(update_fields=['latest_observation'])
    if old is None or old.identity_matches != matches:
        audit(None, agent.project, 'storage.identity_observed' if matches else 'storage.identity_mismatch', registration.pk)
    return {'registration_id': str(registration.pk), 'recorded': True, 'replayed': False,
            'identity_matches': matches, 'hardware_readiness': 'NOT_EVALUATED'}
