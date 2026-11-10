"""Explicit simulator controls. No physical readiness or timeout-based takeover."""
import hmac
from datetime import timedelta
from django.conf import settings
from django.db import transaction
from django.http import Http404
from django.utils import timezone
from contracts.agents_v1 import schema, text, version
from contracts.journal_v1 import sha
from contracts.simulation_v1 import SCENARIOS
from contracts.v1 import ContractError, identifier
from .dispatch import RECOVERABLE_REASONS, authority, bindings_match, enabled, held_leases, job_devices, receiver
from .models import (Agent, AgentDevice, Attempt, Cancellation, Device, Job, Lease, Membership, Resource,
                     Role, SimulationRelease, SimulatorState, User)
from .services import audit, digest
from .submissions import Rejected, locked_scope


def active_attempts(agent_id):
    return Attempt.objects.filter(agent_id=agent_id,leases__released_at=None,leases__isnull=False).distinct()


@transaction.atomic
def set_state(actor,project_id,device_id,*,attached,scenario='normal'):
    user,project,*_=locked_scope(actor,project_id,manager=True)
    device=Device.objects.filter(pk=device_id,project=project,source='simulated',enabled=True).first()
    if device is None:raise Http404
    if type(attached) is not bool or scenario not in SCENARIOS:raise ContractError('Use fixed simulator state/profile.')
    link=AgentDevice.objects.filter(device=device,active=True).first()
    agent=Agent.objects.select_for_update().get(pk=link.agent_id) if link else None
    device_attempts = Attempt.objects.filter(
        leases__resource__project=project, leases__resource__kind='device',
        leases__resource__key=str(device.pk), leases__released_at__isnull=True,
    ).distinct()
    if attached and (device_attempts.filter(execution_result__isnull=True).exists() or (
        agent and active_attempts(agent.pk).filter(execution_result__isnull=True).exists()
    )):
        raise Rejected('ALLOCATION_HELD','Cannot reattach/reprofile active execution.',409)
    state,_=SimulatorState.objects.update_or_create(device=device,defaults={'attached':attached,'scenario':scenario})
    if agent:
        agent.readiness_at=None;agent.save(update_fields=['readiness_at'])
    if not attached:
        Resource.objects.filter(project=project, kind='device', key=str(device.pk),
                                lease__released_at=None, lease__isnull=False).update(quarantined=True)
        for attempt in device_attempts:
            Cancellation.objects.get_or_create(job=attempt.job,defaults={'reason':'SIMULATOR_DETACHED','requested_by':user})
    audit(user,project,'simulator.attached' if attached else 'simulator.detached',device.pk)
    return state


def readiness(agent_id,raw,payload):
    enabled();schema(payload,{'journal_id','package_sha256','platform','python_version','free_bytes','dependencies_ready','idle_safe',
                             'completed_execution_id','completion_sha256','acknowledged'})
    agent,_=receiver(agent_id,raw)
    journal_id=identifier(payload['journal_id']);package=sha(payload['package_sha256'])
    if package!=agent.execution_package_sha256 or payload['platform'] not in ('Windows','Linux'):
        raise Rejected('PACKAGE_UNAVAILABLE','Configured package/platform required.',409)
    version(payload['python_version'])
    if type(payload['free_bytes']) is not int or not 0<=payload['free_bytes']<2**63 or any(type(payload[k]) is not bool for k in ('dependencies_ready','idle_safe','acknowledged')):
        raise ContractError('Invalid observed readiness fields.')
    completed=payload['completed_execution_id']
    if completed is not None:identifier(completed);sha(payload['completion_sha256'])
    elif payload['completion_sha256'] is not None or payload['acknowledged']:raise ContractError('Invalid completion readiness reference.')
    if agent.journal_id is not None and str(agent.journal_id)!=journal_id:
        raise Rejected('JOURNAL_CONFLICT','Another journal identity is already bound; reconcile instead of replacing.',409)
    if agent.journal_id is None:audit(None,agent.project,'agent.journal_bound',agent.pk)
    agent.journal_id=journal_id;agent.readiness=payload;agent.readiness_at=timezone.now()
    agent.save(update_fields=['journal_id','readiness','readiness_at'])
    return {'schema_version':1,'agent_id':str(agent.pk),'journal_id':journal_id,'recorded':True,'hardware_ready':False}


def require_ready(agent,device):
    state=SimulatorState.objects.filter(device=device,attached=True).first()
    ready=agent.readiness
    if state is None or agent.journal_id is None or agent.readiness_at is None or agent.readiness_at<timezone.now()-timedelta(seconds=30) or ready.get('dependencies_ready') is not True or ready.get('idle_safe') is not True or ready.get('free_bytes',0)<64*1024*1024 or ready.get('package_sha256')!=agent.execution_package_sha256 or ready.get('journal_id')!=str(agent.journal_id):
        raise Rejected('SIMULATOR_NOT_READY','Explicit attachment and fresh safe host/journal observation required.',409)
    return state


@transaction.atomic
def request_cancel(actor,job_id):
    job=Job.objects.select_related('batch').filter(pk=job_id).first()
    if job is None:raise Http404
    user,project,role,member,principal=locked_scope(actor,job.batch.project_id)
    from .api import visible_jobs
    if role not in (Role.ADMIN,Role.ENGINEER,Role.OPERATOR) or not visible_jobs(actor,user,project,role,member).filter(pk=job.pk).exists():
        raise Rejected('FORBIDDEN','Cancellation requires current permitted ownership or project administration.',403)
    job=Job.objects.select_for_update().get(pk=job.pk)
    cancellation,created=Cancellation.objects.get_or_create(job=job,defaults={'requested_by':user,'reason':'USER_REQUEST'})
    if created:
        if job.state == 'queued' or not job.attempts.exists():
            if job.state != 'expired':
                job.state = 'cancelled'
                job.retry_not_before = None
                job.dispatch_reason = ''
                job.save(update_fields=['state', 'retry_not_before', 'dispatch_reason'])
            cancellation.termination_confirmed_at=timezone.now();cancellation.save(update_fields=['termination_confirmed_at'])
        else:
            current = job.attempts.order_by('-epoch').first()
            if hasattr(current, 'execution_result') and current.execution_result.termination_confirmed:
                cancellation.termination_confirmed_at=timezone.now();cancellation.save(update_fields=['termination_confirmed_at'])
        audit(user,project,'cancellation.requested',job.pk)
    return cancel_data(cancellation)


def cancel_data(cancellation):
    if cancellation is None:return None
    return {'requested':True,'reason':cancellation.reason,'requested_at':cancellation.requested_at.isoformat(),
            'acknowledged':cancellation.acknowledged_at is not None,'termination_confirmed':cancellation.termination_confirmed_at is not None}


def control(agent_id,raw,payload):
    enabled();schema(payload,{'execution_id','epoch','claim_token','acknowledge'})
    agent,_=receiver(agent_id,raw,execution_id=payload['execution_id'])
    attempt=Attempt.objects.select_for_update().filter(pk=identifier(payload['execution_id']),agent=agent).first()
    if attempt is None or type(payload['epoch']) is not int or payload['epoch']!=attempt.epoch or not isinstance(payload['claim_token'],str) or not hmac.compare_digest(digest(payload['claim_token']),attempt.claim_digest):
        raise Rejected('STALE_CLAIM','Stop/control receiver identity mismatch.',409)
    if type(payload['acknowledge']) is not bool:raise ContractError('Use boolean cancellation acknowledgement.')
    leases = held_leases(attempt)
    reason=None
    if not hasattr(attempt,'execution_result'):
        from .recovery import allocation_failure, quarantine
        failure = allocation_failure(attempt, agent, leases)
        if failure:
            quarantine(attempt, failure)
        agent.execution_contact_at = timezone.now()
        agent.save(update_fields=['execution_contact_at'])
        devices = job_devices(attempt.job)
        if SimulatorState.objects.filter(device__in=devices, attached=True).count() != len(devices):
            reason = 'SIMULATOR_DETACHED'
        try:authority(attempt.job)
        except (Rejected,Http404,ContractError):reason='AUTHORITY_REVOKED'
    if reason:
        _,created=Cancellation.objects.get_or_create(job=attempt.job,defaults={'reason':reason})
        if created:audit(None,agent.project,'cancellation.safety_requested',attempt.pk)
    cancellation=Cancellation.objects.filter(job=attempt.job).first()
    if cancellation and payload['acknowledge'] and cancellation.acknowledged_at is None:
        cancellation.acknowledged_at=timezone.now();cancellation.save(update_fields=['acknowledged_at'])
        audit(None,agent.project,'cancellation.acknowledged',attempt.pk)
    return {'schema_version':1,'execution_id':str(attempt.pk),'epoch':attempt.epoch,
            'cancel_requested':cancellation is not None,'acknowledged':bool(cancellation and cancellation.acknowledged_at),
            'termination_confirmed':bool(cancellation and cancellation.termination_confirmed_at),'hardware_ready':False}


@transaction.atomic
def release(actor,job_id,*,execution_id=None):
    enabled()
    # Match the allocator's requester -> project -> agent -> attempt/resource order.
    job=Job.objects.select_related('batch').filter(pk=job_id).first()
    if job is None:raise Http404
    list(User.objects.select_for_update().filter(pk__in=[actor.user_id,job.batch.requester_id]).order_by('pk'))
    user,project,*_=locked_scope(actor,job.batch.project_id,manager=True)
    attempts = job.attempts.order_by('-epoch')
    if execution_id is None and attempts.count() > 1:
        raise Rejected('EXECUTION_REQUIRED','Select the execution ID when a job has retries.',409)
    attempt = attempts.filter(pk=execution_id).first() if execution_id else attempts.first()
    if attempt is None:raise Rejected('NO_EXECUTION','No allocation exists.',409)
    agent=Agent.objects.select_for_update().get(pk=attempt.agent_id)
    attempt=Attempt.objects.select_for_update().get(pk=attempt.pk)
    job.refresh_from_db(fields=['state', 'dispatch_reason'])
    existing=SimulationRelease.objects.filter(attempt=attempt).first()
    if existing:return {'released':True,'execution_id':str(attempt.pk),'hardware_ready':False}
    devices = job_devices(job)
    if any(device.source != 'simulated' or not device.enabled or device.project_id != project.pk for device in devices) or (
        not agent.enabled or not hasattr(attempt,'execution_result')
    ):
        raise Rejected('UNSAFE_RELEASE','Stored stopped result and enabled simulator required.',409)
    from .dispatch import agent_ready
    agent_ready(agent,fresh=False)
    if (agent.execution_package_sha256 != attempt.assignment['manifest']['plugin_package_sha256']
            or not bindings_match(agent, devices)):
        raise Rejected('UNSAFE_RELEASE','Original simulator scope and package are required.',409)
    for device in devices:
        require_ready(agent, device)
    result=attempt.execution_result;observed=agent.readiness
    leases = held_leases(attempt, lock=True)
    recovered = attempt.state == 'quarantined' and job.dispatch_reason in RECOVERABLE_REASONS
    if (attempt.state != 'completed' and not recovered) or result.quarantine_required or not result.termination_confirmed or result.cleanup_status!='COMPLETE' or result.evidence_status!='COMPLETE' or any(l.resource.quarantined for l in leases):
        raise Rejected('UNSAFE_RELEASE','Uncertain/quarantined/incomplete resources remain held.',409)
    if observed.get('completed_execution_id')!=str(attempt.pk) or observed.get('completion_sha256')!=result.completion_sha256 or observed.get('acknowledged') is not True or str(agent.journal_id)!=attempt.assignment.get('simulation',{}).get('journal_id'):
        raise Rejected('READINESS_CONFLICT','Fresh readiness must match the acknowledged completion and original journal.',409)
    cancellation=Cancellation.objects.filter(job=job).first()
    if cancellation and cancellation.termination_confirmed_at is None:raise Rejected('STOP_UNCONFIRMED','Cancellation is not confirmed termination.',409)
    proof = {**observed, 'recovery_reason': job.dispatch_reason} if recovered else observed
    record=SimulationRelease.objects.create(attempt=attempt,administrator=user,proof=proof)
    Lease.objects.filter(pk__in=[l.pk for l in leases],released_at=None).update(released_at=record.released_at)
    if recovered:
        attempt.state = 'completed'
        attempt.save(update_fields=['state'])
        Job.objects.filter(pk=job.pk).update(state='completed', dispatch_reason='')
    audit(user,project,'simulator.allocation_reconciled' if recovered else 'simulator.allocation_released',attempt.pk)
    if not recovered and cancellation is None and result.outcome == 'ERROR' and result.report['runner'].get('reason') in {
        'CHILD_EXIT', 'RUNNER_ERROR',
    }:
        count = attempts.count()
        retry_at = timezone.now() + timedelta(seconds=2 ** count)
        if count <= settings.SIMULATOR_MAX_RETRIES and retry_at < job.queue_deadline:
            Job.objects.filter(pk=job.pk).update(state='queued', dispatch_reason='RETRY_BACKOFF', retry_not_before=retry_at)
            audit(user, project, 'attempt.retry_queued', attempt.pk)
    return {'released':True,'execution_id':str(attempt.pk),'hardware_ready':False}
