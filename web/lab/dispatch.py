"""Opt-in PostgreSQL synthetic allocation. No results or automatic lease release."""
import base64
from dataclasses import asdict
from datetime import timedelta
import hashlib
import hmac
import re
from uuid import uuid4
from django.conf import settings
from django.db import connection, transaction
from django.db.models import F, Q
from django.http import Http404, HttpResponse
from django.utils import timezone
from contracts.agents_v1 import ids, schema
from contracts.journal_v1 import parse_delivery, sha
from contracts.plugins import validate_manifest, validate_parameters
from contracts.runner_v1 import Limits
from contracts.v1 import ContractError, identifier
from .agent_services import authenticate_agent, device_scope
from .models import (Agent, AgentCredential, AgentDevice, Attempt, Device, DeviceGrant, DispatchPolicy, Job, Lease,
                     Membership, Project, Resource, Role, TestApproval, TestGrant, TestVersion, User)
from .services import audit, digest
from .submissions import Actor, Rejected, artifact_visible, checksum, current_member, locked_scope, read_input


def enabled():
    if connection.vendor != 'postgresql' or not settings.SIMULATOR_DISPATCH:
        raise Rejected('DISPATCH_DISABLED','Explicit PostgreSQL simulator dispatch opt-in required.',409)


def token_for(attempt):
    body=f'm2b5:{attempt.pk}:{attempt.agent_id}:{attempt.epoch}'.encode()
    return 'hvc_'+base64.urlsafe_b64encode(hmac.new(settings.SECRET_KEY.encode(),body,hashlib.sha256).digest()).decode().rstrip('=')


CONTACT_WINDOW = timedelta(seconds=30)
CLAIM_WINDOW = timedelta(seconds=30)
ASSIGNMENT_WINDOW = timedelta(seconds=90)
MAX_WORKER_SLOTS = 16
RECOVERABLE_REASONS = frozenset({'AGENT_CONTACT_STALE', 'CLAIM_EXPIRED', 'LEASE_EXPIRED'})
WAITING_REASONS = {'AGENT_CONTACT_STALE', 'SIMULATOR_NOT_READY', 'AGENT_UNAVAILABLE'}


def slot_keys(count):
    return ['single_worker', *(f'worker_slot_{index}' for index in range(2, count + 1))]


def resource(kind,key,project=None):
    return Resource.objects.get_or_create(kind=kind,key=key,project=project)[0]


@transaction.atomic
def configure(actor,project_id,agent_id,device_id,version_id,wheel,shared_key):
    user,project,*_=locked_scope(actor,project_id,manager=True)
    agent=Agent.objects.select_for_update().filter(pk=agent_id,project=project,enabled=True,enrolled_at__isnull=False).first()
    device=Device.objects.filter(pk=device_id,project=project,enabled=True,source='simulated').first()
    version=TestVersion.objects.filter(pk=version_id,definition__project=project).first()
    if agent is None or device is None or version is None or not AgentDevice.objects.filter(agent=agent,device=device,active=True).exists():
        raise Rejected('SCOPE_UNAVAILABLE','Use an enrolled agent and its enabled simulated inventory.',403)
    if Attempt.objects.filter(agent=agent,leases__released_at=None).exists() or Lease.objects.filter(resource__project=project,released_at=None,resource__kind='device',resource__key=str(device.pk)).exists():
        raise Rejected('ALLOCATION_HELD','Existing allocation requires reconciliation, not reconfiguration.',409)
    spec,_=validate_manifest(version.manifest,executable=True)
    from workloads.registry import verify_wheel
    package=verify_wheel(wheel)
    if version.manifest['plugin_package_sha256'] != package or not set(spec.capabilities)<=set(device.capabilities):
        raise Rejected('PACKAGE_UNAVAILABLE','Approved installed package/capability mismatch.',409)
    if not TestApproval.objects.filter(version=version,revoked_at=None).exists():
        raise Rejected('UNAPPROVED_VERSION','Separate current version approval required.',403)
    if not isinstance(shared_key,str) or not re.fullmatch('[A-Za-z0-9._:-]{1,80}',shared_key):
        raise ContractError('Use an explicit simple shared station key.')
    shared=resource('shared',shared_key,project)
    if shared.quarantined:
        raise Rejected('RESOURCE_QUARANTINED','Shared resource is unavailable.',409)
    policy,_=DispatchPolicy.objects.update_or_create(device=device,defaults={'agent':agent,'version':version,'enabled':True})
    from .models import SimulatorState
    SimulatorState.objects.get_or_create(device=device)
    policy.shared_resources.set([shared])
    agent.execution_enabled=True
    agent.execution_package_sha256=package
    agent.execution_contact_at=None
    agent.readiness_at=None
    agent.save(update_fields=['execution_enabled','execution_package_sha256','execution_contact_at','readiness_at'])
    audit(user,project,'dispatch.simulator_configured',device.pk)
    return policy


def authority(job):
    principal=job.batch.principal
    token_id=job.snapshot.get('submission_token_id')
    if principal and not token_id:
        raise Rejected('LEGACY_CONTEXT','Resubmit with immutable credential identity.',409)
    actor=Actor(job.batch.requester_id,principal.pk if principal else None,token_id)
    user,project,role,_,current_principal=locked_scope(actor,job.batch.project_id)
    member=current_member(user,project)
    if member is None or member.role not in {Role.ADMIN,Role.ENGINEER,Role.OPERATOR} or job.snapshot.get('session_epoch') != user.session_epoch:
        raise Rejected('REQUESTER_REVOKED','Requester authority is unavailable.',403)
    version = job.version
    devices = job_devices(job)
    device_ids = [device.pk for device in devices]
    if version.definition.project_id != project.pk or any(
        not device.enabled or device.source != 'simulated' or device.project_id != project.pk for device in devices
    ):
        raise Rejected('FORBIDDEN_DEVICE','Only enabled same-project synthetic inventory can dispatch.',403)
    if not TestGrant.objects.filter(membership=member,version=version,test=version.definition).exists() or (
        DeviceGrant.objects.filter(membership=member,device_id__in=device_ids).count() != len(devices)
    ):
        raise Rejected('GRANT_REVOKED','Current explicit version/device grants required.',403)
    if not TestApproval.objects.filter(version=version,revoked_at=None).exists():
        raise Rejected('APPROVAL_REVOKED','Current approval is unavailable.',403)
    if principal and (not current_principal.versions.filter(pk=version.pk).exists() or
                      current_principal.devices.filter(pk__in=device_ids).count() != len(devices)):
        raise Rejected('SERVICE_SCOPE_REVOKED','Service scope is unavailable.',403)
    spec,header=validate_manifest(version.manifest,executable=True)
    if version.manifest!=job.snapshot['manifest'] or checksum(version.manifest)!=job.snapshot['manifest_sha256'] or any(
        not set(spec.capabilities) <= set(device.capabilities) for device in devices
    ):
        raise Rejected('IMMUTABLE_CONTEXT_CONFLICT','Version snapshot/capability mismatch.',409)
    validate_parameters(spec.name,job.parameters,declared_header=header)
    for role,artifact in (('expected',job.expected),('actual',job.actual)):
        if artifact.project_id!=project.pk or not artifact_visible(actor,artifact,user,role=Role.ADMIN if user.is_superuser else member.role) or artifact.sha256!=job.snapshot['inputs'][role]:
            raise Rejected('INPUT_REVOKED','Input authority or accepted checksum is unavailable.',403)
        read_input(artifact)
    return project


def job_devices(job):
    if 'coordinated_devices' not in job.snapshot:
        return [job.device]
    recorded = {entry['id'] for entry in job.snapshot['coordinated_devices']}
    devices = list(Device.objects.filter(pk__in=job.required_devices.values('device_id')).order_by('pk'))
    if {str(device.pk) for device in devices} != recorded or str(job.device_id) not in recorded or len(devices) < 2:
        raise Rejected('IMMUTABLE_CONTEXT_CONFLICT', 'The coordinated device set differs from the accepted request.', 409)
    return devices


def bindings_match(agent, devices):
    return AgentDevice.objects.filter(agent=agent, device__in=devices, active=True).count() == len(devices)


def agent_ready(agent,*,fresh=True):
    if not agent.enabled or agent.enrolled_at is None or not agent.execution_enabled or not AgentCredential.objects.filter(agent=agent,revoked_at=None,expires_at__gt=timezone.now()).exists():
        raise Rejected('AGENT_UNAVAILABLE','Agent execution identity is unavailable.',409)
    device_scope(agent)
    if fresh and (agent.execution_contact_at is None or agent.execution_contact_at<timezone.now()-CONTACT_WINDOW):
        raise Rejected('AGENT_CONTACT_STALE','No recent authenticated execution poll.',409)


def receiver(agent_id,raw,*,execution_id=None):
    # Existing assignments follow requester-user -> project -> agent -> attempt,
    # matching submission/security/scheduler locks. Invalid keys lock no user.
    if AgentCredential.objects.filter(agent_id=agent_id,digest=digest(raw),revoked_at=None,expires_at__gt=timezone.now()).exists():
        attempts=Attempt.objects.filter(agent_id=agent_id)
        attempts=attempts.filter(pk=identifier(execution_id)) if execution_id is not None else attempts.filter(leases__released_at=None,leases__isnull=False)
        requester=attempts.values_list('job__batch__requester_id',flat=True).first()
        if requester is not None:User.objects.select_for_update().get(pk=requester)
    return authenticate_agent(agent_id,raw)


def schedule_once():
    enabled()
    from .native_storage import expire_pending
    expire_pending()
    from .recovery import sweep
    from .schedules import materialize_due
    sweep()
    materialize_due()
    count = settings.SIMULATOR_WORKER_SLOTS
    if not 1 <= count <= MAX_WORKER_SLOTS:
        raise Rejected('INVALID_CAPACITY', 'Use between 1 and 16 simulator worker slots.', 409)

    candidates = Job.objects.filter(state='queued').filter(
        Q(device__dispatch_policy__enabled=True, version_id=F('device__dispatch_policy__version_id'))
        | Q(required_devices__isnull=False)
    ).filter(Q(retry_not_before__isnull=True) | Q(retry_not_before__lte=timezone.now())
             | Q(queue_deadline__lte=timezone.now())).order_by('created_at', 'pk').values_list('pk', flat=True).distinct()
    waiting_resources = set()
    for job_id in candidates.iterator(chunk_size=20):
        execution, capacity_available = try_assignment(job_id, count, waiting_resources)
        if execution or not capacity_available:
            return execution
    return None


@transaction.atomic
def try_assignment(job_id, count, waiting_resources):
    # Only allocator transactions take this clock. Each candidate releases its
    # locks before the next one, so it never accumulates requester/project locks.
    clock = resource('global', 'allocation_clock')
    clock = Resource.objects.select_for_update().get(pk=clock.pk)
    candidate = Job.objects.select_related('batch').get(pk=job_id)
    if candidate.state != 'queued':
        return None, True

    User.objects.select_for_update().get(pk=candidate.batch.requester_id)
    Project.objects.select_for_update().get(pk=candidate.batch.project_id)
    job = Job.objects.select_for_update().get(pk=job_id)
    if job.state != 'queued':
        return None, True
    if job.queue_deadline <= timezone.now():
        Job.objects.filter(pk=job.pk).update(state='expired', dispatch_reason='QUEUE_EXPIRED', retry_not_before=None)
        audit(None, candidate.batch.project, 'queue.expired', job.pk)
        return None, True
    if job.retry_not_before and job.retry_not_before > timezone.now():
        return None, True
    if Lease.objects.filter(attempt__job=job, released_at=None).exists() or job.attempts.exclude(state='completed').exists():
        return None, True

    slots = [resource('global', key) for key in slot_keys(count)]
    # A reduced capacity must also count allocations still held in higher slots.
    held = Lease.objects.filter(resource__kind='global', resource__project=None, released_at=None)
    if held.count() >= count:
        return None, False
    occupied = set(held.values_list('resource_id', flat=True))
    slot = next((row for row in slots if row.pk not in occupied and not row.quarantined), None)
    if slot is None:
        return None, False

    try:
        project = authority(job)
        devices = job_devices(job)
        policies = list(DispatchPolicy.objects.filter(device__in=devices, version=job.version, enabled=True))
        if len(policies) != len(devices) or len({policy.agent_id for policy in policies}) != 1:
            return None, True
        agent = Agent.objects.select_for_update().get(pk=policies[0].agent_id)
        agent_ready(agent)
        if agent.project_id != project.pk or not bindings_match(agent, devices):
            raise Rejected('AGENT_SCOPE_REVOKED', 'Current agent/device binding required.', 403)
        if agent.execution_package_sha256 != job.version.manifest['plugin_package_sha256']:
            raise Rejected('PACKAGE_MISMATCH', 'Installed package differs from approved version.', 409)
        from .simulation import require_ready
        scenarios = {require_ready(agent, device).scenario for device in devices}
        if len(scenarios) != 1:
            return None, True
        scenario = scenarios.pop()
        resource_ids = {resource('agent', str(agent.pk), project).pk}
        resource_ids.update(resource('device', str(device.pk), project).pk for device in devices)
        for policy in policies:
            shared = list(policy.shared_resources.all())
            if not shared or any(row.project_id != project.pk or row.kind != 'shared' for row in shared):
                raise Rejected('SHARED_SCOPE_INVALID', 'Explicit same-project shared resources required.', 409)
            resource_ids.update(row.pk for row in shared)
        locked = list(Resource.objects.select_for_update().filter(pk__in=resource_ids | {slot.pk}).order_by('pk'))
        if any(row.quarantined for row in locked):
            return None, True
        if resource_ids & waiting_resources or Lease.objects.filter(resource__in=locked, released_at=None).exists():
            if len(devices) > 1:
                # Protect an older eligible group against younger overlapping
                # work in this scan without holding any of its leases.
                waiting_resources.update(resource_ids)
            return None, True
        # Keep new epochs above every existing fence, including pre-M3 leases.
        if clock.fencing_epoch == 0:
            clock.fencing_epoch = Resource.objects.order_by('-fencing_epoch').values_list('fencing_epoch', flat=True).first() or 0
        epoch = clock.fencing_epoch + 1
        clock.fencing_epoch = epoch
        clock.save(update_fields=['fencing_epoch'])
        deadline=timezone.now()+ASSIGNMENT_WINDOW
        assignment=parse_delivery({'schema_version':1,'source':'server_simulated_assignment','agent_id':str(agent.pk),
            'project_id':str(project.pk),'execution_id':str(uuid4()),'job_id':str(job.pk),
            'device_ids':[str(device.pk) for device in devices],'epoch':epoch,'deadline':deadline.isoformat(),'manifest':job.version.manifest,
            'simulation':{'scenario':scenario,'journal_id':str(agent.journal_id)},
            'parameters':job.parameters,'limits':asdict(Limits(cpu_percent=100 if agent.execution_platform=='Linux' else 50,
                wall_seconds=1 if scenario=='timeout' else 30 if scenario=='cooperative_wait' else 10)),
            'inputs':[{'role':role,'artifact_id':str(artifact.pk),'size':artifact.size,'sha256':artifact.sha256}
                      for role,artifact in (('expected',job.expected),('actual',job.actual))]},source='server_simulated_assignment')
        attempt=Attempt(id=assignment['execution_id'],job=job,agent=agent,epoch=epoch,state='reserved',assignment=assignment,deadline=deadline)
        attempt.claim_digest=digest(token_for(attempt))
        attempt.save(force_insert=True)
        for r in locked:
            r.fencing_epoch=epoch;r.save(update_fields=['fencing_epoch'])
            Lease.objects.create(resource=r,attempt=attempt,epoch=epoch,expires_at=deadline)
        job.state='reserved';job.dispatch_reason='';job.retry_not_before=None
        job.save(update_fields=['state','dispatch_reason','retry_not_before'])
        audit(None,project,'attempt.assigned',attempt.pk)
        return str(attempt.pk), True
    except (Rejected, ContractError, Http404) as exc:
        reason = getattr(exc, 'code', 'INVALID_VERSION')
        if reason not in WAITING_REASONS:
            Job.objects.filter(pk=job.pk).update(state='blocked', dispatch_reason=reason, retry_not_before=None)
            audit(None, candidate.batch.project, 'dispatch.blocked', job.pk)
    return None, True


def held_leases(attempt, *, lock=False):
    """Verify the entire original lease set before acting on an assignment."""
    leases = list(attempt.leases.select_related('resource'))
    if lock:
        locked = Resource.objects.select_for_update().filter(pk__in=[lease.resource_id for lease in leases]).order_by('pk')
        by_id = {row.pk: row for row in locked}
        for lease in leases:
            lease.resource = by_id[lease.resource_id]
    project_id = attempt.job.batch.project_id
    resources = {(lease.resource.kind, lease.resource.project_id, lease.resource.key) for lease in leases}
    device_ids = {str(device.pk) for device in job_devices(attempt.job)}
    expected = {('device', project_id, device_id) for device_id in device_ids}
    expected.add(('agent', project_id, str(attempt.agent_id)))
    slots = resources & {('global', None, key) for key in slot_keys(MAX_WORKER_SLOTS)}
    shared = {row for row in resources if row[0] == 'shared' and row[1] == project_id}
    if set(attempt.assignment.get('device_ids', ())) != device_ids or len(slots) != 1 or not shared or resources != expected | slots | shared or any(
        lease.released_at is not None or lease.epoch != attempt.epoch or lease.resource.fencing_epoch != attempt.epoch
        for lease in leases
    ):
        raise Rejected('STALE_FENCE', 'Resource fencing mismatch; ownership remains held.', 409)
    return leases


def guard(agent,execution_id,epoch,claim,*,allow_finalized=False,for_evidence=False,allow_recovery=False):
    attempt=Attempt.objects.select_for_update().filter(pk=identifier(execution_id),agent=agent).first()
    if attempt is None or type(epoch) is not int or epoch!=attempt.epoch or not isinstance(claim,str) or not hmac.compare_digest(digest(claim),attempt.claim_digest):
        raise Rejected('STALE_CLAIM','Assignment identity/epoch/token mismatch.',409)
    finalized=allow_finalized and hasattr(attempt,'execution_result')
    from .models import Cancellation
    stopping=for_evidence and Cancellation.objects.filter(job=attempt.job,acknowledged_at__isnull=False).exists()
    from .recovery import allocation_failure, sealed_recovery
    recovering = (allow_recovery or for_evidence) and sealed_recovery(agent, attempt)
    leases = held_leases(attempt)
    if not (finalized or stopping or recovering) and (
        attempt.state == 'quarantined' or allocation_failure(attempt, agent, leases)
        or any(lease.resource.quarantined for lease in leases)
    ):
        raise Rejected('ALLOCATION_UNAVAILABLE','Allocation expired or quarantined; ownership remains held.',409)
    if not (stopping or recovering):authority(attempt.job)
    agent_ready(agent,fresh=False)
    if agent.execution_package_sha256!=attempt.assignment['manifest']['plugin_package_sha256']:
        raise Rejected('PACKAGE_MISMATCH','Package changed; allocation remains held.',409)
    if not bindings_match(agent, job_devices(attempt.job)):
        raise Rejected('AGENT_SCOPE_REVOKED','Agent device binding changed.',403)
    if for_evidence and attempt.state != 'quarantined' and not finalized:
        failure = allocation_failure(attempt, agent, leases)
        if failure:
            from .recovery import quarantine
            quarantine(attempt, failure)
        else:
            agent.execution_contact_at = timezone.now()
            agent.save(update_fields=['execution_contact_at'])
    return attempt


def poll(agent_id,raw,payload):
    enabled();schema(payload,{'package_sha256','device_ids','platform'})
    package=sha(payload['package_sha256'])
    # Capture the assignment before acquiring project/agent locks. A new
    # assignment that commits while this poll waits is delivered on the next poll.
    attempt = Attempt.objects.filter(agent_id=agent_id, leases__released_at=None, leases__isnull=False).first()
    agent,_=receiver(agent_id,raw,execution_id=str(attempt.pk) if attempt else None)
    agent_ready(agent,fresh=False)
    if ids(payload['device_ids'])!=device_scope(agent) or payload['platform'] not in ('Windows','Linux') or package!=agent.execution_package_sha256:
        raise Rejected('PACKAGE_OR_SCOPE_MISMATCH','Execution package/scope is not approved.',403)
    reply = {'schema_version':1,'assignment':None,'claim_token':None,'hardware_ready':False}
    if attempt is not None and attempt.leases.filter(released_at=None).exists():
        claim = token_for(attempt)
        guard(agent,str(attempt.pk),attempt.epoch,claim,allow_finalized=True,allow_recovery=True)
        reply.update(assignment=attempt.assignment, claim_token=claim)
    agent.execution_contact_at=timezone.now();agent.execution_platform=payload['platform']
    agent.last_contact_at=agent.execution_contact_at
    agent.save(update_fields=['execution_contact_at','execution_platform','last_contact_at'])
    return reply


def claim(agent_id,raw,payload):
    enabled();schema(payload,{'execution_id','epoch','claim_token'})
    agent,_=receiver(agent_id,raw,execution_id=payload['execution_id'])
    attempt=guard(agent,payload['execution_id'],payload['epoch'],payload['claim_token'],allow_finalized=True,allow_recovery=True)
    if attempt.state=='reserved':
        attempt.state='running';attempt.save(update_fields=['state'])
        Job.objects.filter(pk=attempt.job_id).update(state='running')
        audit(None,agent.project,'attempt.claimed',attempt.pk)
    return {'schema_version':1,'execution_id':str(attempt.pk),'epoch':attempt.epoch,'state':attempt.state}


def input_bytes(agent_id,raw,payload):
    enabled();schema(payload,{'execution_id','epoch','claim_token','role'})
    agent,_=receiver(agent_id,raw,execution_id=payload['execution_id'])
    attempt=guard(agent,payload['execution_id'],payload['epoch'],payload['claim_token'])
    if payload['role'] not in ('expected','actual'):
        raise ContractError('Unknown input role.')
    artifact=attempt.job.expected if payload['role']=='expected' else attempt.job.actual
    response=HttpResponse(read_input(artifact),content_type='application/octet-stream')
    response['X-Content-SHA256']=artifact.sha256
    return response


def receipt(agent_id,raw,payload):
    enabled();schema(payload,{'execution_id','epoch','claim_token','completion_sha256'})
    agent,_=receiver(agent_id,raw,execution_id=payload['execution_id'])
    attempt=guard(agent,payload['execution_id'],payload['epoch'],payload['claim_token'],allow_finalized=True,for_evidence=True)
    value=sha(payload['completion_sha256'])
    from .recovery import sealed_recovery
    if sealed_recovery(agent, attempt) and value != agent.readiness['completion_sha256']:
        raise Rejected('RECEIPT_CONFLICT','Completion differs from the observed recovery seal.',409)
    if hasattr(attempt,'execution_result'):
        if attempt.receipt_sha256!=value:raise Rejected('RECEIPT_CONFLICT','Receipt conflicts with stored result.',409)
        return {'schema_version':1,'execution_id':str(attempt.pk),'epoch':attempt.epoch,'state':'awaiting_evidence','evidence_acknowledged':False,'leases_released':False}
    if attempt.state not in ('running','awaiting_evidence','quarantined') or (attempt.receipt_sha256 and attempt.receipt_sha256!=value):
        raise Rejected('RECEIPT_CONFLICT','Receipt conflicts with current claim.',409)
    if not attempt.receipt_sha256:
        attempt.receipt_sha256=value
        if attempt.state!='quarantined':attempt.state='awaiting_evidence'
        attempt.save(update_fields=['receipt_sha256','state'])
        audit(None,agent.project,'attempt.local_receipt_recorded',attempt.pk)
    return {'schema_version':1,'execution_id':str(attempt.pk),'epoch':attempt.epoch,'state':'awaiting_evidence','evidence_acknowledged':False,'leases_released':False}
