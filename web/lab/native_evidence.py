"""Native evidence/release: atomic immutable receipts; no physical IO in HTTP."""
import hashlib
from django.db import transaction
from django.http import Http404, JsonResponse
from django.utils import timezone
from contracts.v1 import ContractError, exact_keys, identifier
from scripts.storage_protocol import canonical
from .models import (Attempt, Cancellation, ExecutionResult, Job, NativeRelease, OutputArtifact, StorageDirectory, StorageReadiness)
from .native_dispatch import enabled, ownership, packet, receiver, protocol, SOURCE, NETWORK, action, source_of
from .services import audit
from .storage_readiness import readiness_data
from .submissions import checksum, locked_scope, Rejected


def acknowledgement(result):
    return {'execution_id': str(result.attempt_id), 'completion_sha256': result.completion_sha256,
            'evidence_acknowledged': True, 'leases_released': NativeRelease.objects.filter(attempt=result.attempt).exists()}


@transaction.atomic
def finish(agent_id, raw, payload, *, source=SOURCE):
    exact_keys(payload, {'execution_id', 'epoch', 'claim_token', 'completion', 'completion_sha256'})
    attempt, leases = receiver(agent_id, raw, payload, allow_released=True, source=source)
    value = payload['completion']
    sha = checksum(value)
    if sha != payload['completion_sha256']:
        raise ContractError('Completion checksum mismatch.')
    existing = ExecutionResult.objects.filter(attempt=attempt).first()
    if existing:
        if existing.completion_sha256 != sha:
            raise Rejected('RESULT_CONFLICT', 'The original native result is immutable.', 409)
        return acknowledgement(existing)
    value = protocol(source).validate_completion(value, packet(attempt))
    report = value['report']
    if value['process_basis'] == 'NO_LAUNCH_INTENT' and value['outcome'] not in ('ERROR', 'CANCELLED'):
        raise ContractError('Unstarted work cannot have an IO result.')
    outputs = []
    for name, content in (('run/report.json', canonical(report)), ('run/report.txt', protocol(source).human_report(report).encode()), ('run/run.json', canonical(value))):
        output = OutputArtifact.objects.create(attempt=attempt, name=name, content=content, size=len(content), sha256=hashlib.sha256(content).hexdigest())
        outputs.append({'id': str(output.pk), 'name': name, 'sha256': output.sha256, 'size': output.size})
    unsafe = value['quarantine_required'] or any(lease.resource.quarantined for lease in leases)
    state = 'quarantined' if unsafe or attempt.state == 'quarantined' else 'completed'
    network = source == NETWORK
    if network:
        from .models import NetworkEndpoint, NetworkReadiness
        preflight = NetworkReadiness.objects.filter(registration_id=attempt.assignment['registration_id'], readiness_id=attempt.assignment['readiness_id']).first()
        registration = NetworkEndpoint.objects.get(pk=attempt.assignment['registration_id'])
    else:
        preflight = StorageReadiness.objects.filter(registration_id=attempt.assignment['registration_id'], readiness_id=attempt.assignment['readiness_id']).first()
        registration = StorageDirectory.objects.get(pk=attempt.assignment['registration_id'])
    environment = ({'platform': preflight.data['platform'], 'python_version': preflight.data['python_version'],
                    'source': 'immutable agent preflight bound at allocation', 'readiness_id': str(preflight.readiness_id)} if preflight else None)
    envelope = {'schema_version': 1, 'source': 'actual', 'execution_id': str(attempt.pk), 'epoch': attempt.epoch,
        'job_id': str(attempt.job_id), 'run_id': str(attempt.job.run.pk), 'agent_id': str(attempt.agent_id),
        'project_id': str(attempt.job.batch.project_id), 'snapshot': attempt.job.snapshot, 'assignment': attempt.assignment,
        'runner': value, 'completion_sha256': sha, 'outputs': outputs, 'hardware_readiness': 'NOT_EVALUATED',
        'release_barrier_observation_id': None if network else registration.latest_observation_id,
        'release_barrier_readiness_pk': registration.latest_readiness_id if network else None,
        'measurements': {'duration': {'value': value['duration_seconds'], 'unit': 'seconds'}}, 'environment': environment, 'firmware': None, 'sensors': None}
    result = ExecutionResult.objects.create(attempt=attempt, completion_sha256=sha, outcome=value['outcome'],
        evaluation_status=value['evaluation_status'], cleanup_status=value['cleanup_status'], evidence_status='COMPLETE',
        termination_confirmed=value['termination_confirmed'], quarantine_required=unsafe, report=envelope)
    attempt.state = state
    attempt.save(update_fields=['state'])
    job_state = 'cancelled' if state == 'completed' and value['outcome'] == 'CANCELLED' else state
    Job.objects.filter(pk=attempt.job_id).update(state=job_state)
    if value['termination_confirmed']:
        Cancellation.objects.filter(job_id=attempt.job_id, termination_confirmed_at=None).update(termination_confirmed_at=timezone.now())
    if unsafe:
        from .models import Resource
        Resource.objects.filter(lease__attempt=attempt, lease__released_at=None).update(quarantined=True)
    audit(None, attempt.job.batch.project, action(source, 'result_recorded'), attempt.pk)
    return acknowledgement(result)


def release_owned(attempt, leases, readiness_id, completion_sha256, *, administrator=None):
    result = ExecutionResult.objects.filter(attempt=attempt).first()
    if result is None or result.completion_sha256 != completion_sha256:
        raise Rejected('NATIVE_EVIDENCE_REQUIRED', 'The acknowledged immutable result is required.', 409)
    if hasattr(attempt, 'native_release'):
        return acknowledgement(result)
    network = attempt.assignment['source'] == NETWORK
    if network:
        from .models import NetworkEndpoint
    model = NetworkEndpoint if network else StorageDirectory
    registration = model.objects.select_for_update().filter(pk=attempt.assignment['registration_id'], agent_id=attempt.agent_id).first()
    if registration is None:
        raise Http404
    if (not result.termination_confirmed or result.cleanup_status != 'COMPLETE' or result.quarantine_required
            or result.evidence_status != 'COMPLETE' or any(lease.resource.quarantined for lease in leases)):
        raise Rejected('NATIVE_RELEASE_UNSAFE', 'Uncertain termination or cleanup keeps ownership quarantined.', 409)
    latest = registration.latest_readiness
    if network:
        from .native_network import readiness_data as network_readiness
        barrier = result.report.get('release_barrier_readiness_pk')
        if (latest is None or barrier is None or latest.pk <= barrier
                or str(latest.readiness_id) != identifier(readiness_id) or latest.received_at < result.received_at
                or str(registration.readiness_policy_id) != attempt.assignment['policy_id']
                or registration.configuration_sha256 != attempt.assignment['configuration_sha256']
                or network_readiness(registration, owned_attempt=attempt)['preflight_status'] != 'PRECHECK_READY'):
            raise Rejected('NATIVE_READINESS_REQUIRED', 'A fresh post-result matching network configuration attestation is required.', 409)
    else:
        barrier = result.report.get('release_barrier_observation_id')
        # Project locking serializes result storage with observations. A strictly
        # newer observation ID proves post-result ordering even on a coarse clock.
        if (latest is None or str(latest.readiness_id) != identifier(readiness_id) or latest.received_at < result.received_at
                or latest.observation is None or barrier is None or latest.observation_id <= barrier or latest.observation.observed_at < result.received_at
                or str(registration.readiness_policy_id) != attempt.assignment['policy_id']
                or readiness_data(registration, owned_attempt=attempt)['preflight_status'] != 'PRECHECK_READY'):
            raise Rejected('NATIVE_READINESS_REQUIRED', 'A fresh post-result native identity preflight is required.', 409)
        for key in ('volume_id', 'directory_key', 'marker_sha256'):
            if getattr(registration, key) != attempt.assignment[key]:
                raise Rejected('NATIVE_IDENTITY_CHANGED', 'Original directory identity is required.', 409)
    NativeRelease.objects.create(attempt=attempt, proof={'completion_sha256': completion_sha256,
        'readiness_id': str(latest.readiness_id), 'journal_id': attempt.assignment['journal_id'], 'epoch': attempt.epoch,
        'administrator_id': administrator.pk if administrator else None})
    for lease in leases:
        lease.released_at = timezone.now()
        lease.save(update_fields=['released_at'])
    if attempt.state == 'quarantined':
        attempt.state = 'completed'
        attempt.save(update_fields=['state'])
        Job.objects.filter(pk=attempt.job_id).update(state='cancelled' if result.outcome == 'CANCELLED' else 'completed', dispatch_reason='')
    audit(administrator, attempt.job.batch.project, action(attempt.assignment['source'], 'allocation_released'), attempt.pk)
    return acknowledgement(result)


@transaction.atomic
def release(agent_id, raw, payload, *, source=SOURCE):
    exact_keys(payload, {'execution_id', 'epoch', 'claim_token', 'completion_sha256', 'readiness_id'})
    attempt, leases = receiver(agent_id, raw, payload, allow_released=True, source=source)
    if not hasattr(attempt, 'native_release'):
        from .native_dispatch import authority
        authority(attempt.job)
    return release_owned(attempt, leases, payload['readiness_id'], payload['completion_sha256'])


def administrator_release(actor, job_id, payload):
    exact_keys(payload, {'execution_id', 'completion_sha256', 'readiness_id'})
    job = Job.objects.filter(pk=job_id).first()
    if job is None:
        raise Http404
    if not ('native_storage' in job.snapshot or 'native_network' in job.snapshot):
        raise Http404
    enabled(source_of(job))
    user, project, *_ = locked_scope(actor, job.batch.project_id, manager=True)
    from .models import Agent
    context = job.snapshot.get('native_network') or job.snapshot['native_storage']
    Agent.objects.select_for_update().get(pk=context['agent_id'])
    attempt = Attempt.objects.select_for_update().filter(pk=identifier(payload['execution_id']), job=job).first()
    if attempt is None:
        raise Http404
    return release_owned(attempt, [] if hasattr(attempt, 'native_release') else ownership(attempt), payload['readiness_id'], payload['completion_sha256'], administrator=user)
