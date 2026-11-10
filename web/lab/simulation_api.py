from django.http import Http404, JsonResponse
from contracts.v1 import exact_keys
from .api import api_view, body
from .access import records
from .models import AgentDevice, Device, SimulatorState
from .simulation import cancel_data, release, request_cancel, set_state
from .submissions import locked_scope


@api_view(['POST'])
def cancel(request,actor,job_id):
    exact_keys(body(request),set())
    return JsonResponse(request_cancel(actor,job_id))


@api_view(['POST'])
def release_allocation(request,actor,job_id):
    from contracts.v1 import ContractError, identifier
    data=body(request);exact_keys(data,{'confirm_simulated'},{'execution_id'})
    if data['confirm_simulated'] is not True:raise ContractError('Explicit simulation release confirmation required.')
    execution_id = identifier(data['execution_id']) if 'execution_id' in data else None
    return JsonResponse(release(actor,job_id,execution_id=execution_id))


@api_view(['POST'])
def state(request,actor,project_id,device_id):
    data=body(request);exact_keys(data,{'attached','scenario'})
    value=set_state(actor,project_id,device_id,**data)
    return JsonResponse({'attached':value.attached,'scenario':value.scenario,'source':'simulated','hardware_ready':False})


@api_view(['GET'])
def device_readiness(request,actor,device_id):
    device=Device.objects.filter(pk=device_id).first()
    if device is None:raise Http404
    user,project,role,member,principal=locked_scope(actor,device.project_id)
    devices,_=records(user,project,role,member)
    if not devices.filter(pk=device.pk).exists() or (principal and not principal.devices.filter(pk=device.pk).exists()):raise Http404
    state=SimulatorState.objects.filter(device=device).first()
    link=AgentDevice.objects.select_related('agent').filter(device=device,active=True).first()
    agent=link.agent if link else None
    observations={key:agent.readiness.get(key) for key in ('platform','python_version','free_bytes','dependencies_ready','idle_safe')} if agent else None
    ready=False
    if agent:
        from .dispatch import agent_ready
        from .simulation import require_ready
        from .submissions import Rejected
        try:agent_ready(agent,fresh=False);require_ready(agent,device);ready=True
        except Rejected:pass
    return JsonResponse({'schema_version':1,'device_id':str(device.pk),'source':'simulated' if device.source=='simulated' else 'catalog',
        'simulator_attached':bool(state and state.attached),'simulator_ready':ready,'hardware_ready':False,'physical_hardware_connected':'UNKNOWN',
        'host_observations':observations,'observed_at':agent.readiness_at.isoformat() if agent and agent.readiness_at else None,
        'observation_is_self_reported':True})
