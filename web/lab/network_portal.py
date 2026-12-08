"""Minimal endpoint-policy, version and queue forms with existing project authority."""
from uuid import uuid4
from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from contracts.runner_v1 import strict_json
from contracts.v1 import ContractError, identifier
from scripts import network_protocol
from scripts.network_check import policy
from . import native_network as network
from .models import Agent, Device, Role, TestVersion
from .submissions import Actor, Rejected, approval
from .views import context


class EndpointForm(forms.Form):
    name = forms.CharField(max_length=80)
    agent = forms.ModelChoiceField(queryset=Agent.objects.none())
    device = forms.ModelChoiceField(queryset=Device.objects.none())
    configuration = forms.CharField(max_length=8192, widget=forms.Textarea(attrs={'rows': 9}))

    def __init__(self, *args, project, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['agent'].queryset = Agent.objects.filter(project=project, enabled=True)
        devices = Device.objects.filter(project=project, enabled=True, source='actual')
        self.fields['device'].queryset = devices.filter(pk__in=[device.pk for device in devices if 'loopback_http' in device.capabilities])

    def clean_configuration(self):
        try:
            return policy(strict_json(self.cleaned_data['configuration']))
        except (ContractError, ValueError):
            raise forms.ValidationError('Use a valid bounded literal-loopback endpoint configuration.') from None


class RequestForm(forms.Form):
    version_id = forms.ModelChoiceField(queryset=TestVersion.objects.none(), label='Approved network version')
    queue_seconds = forms.IntegerField(min_value=30, max_value=86400, initial=300)
    idempotency_key = forms.CharField(max_length=128, widget=forms.HiddenInput)

    def __init__(self, *args, user, project, record, **kwargs):
        super().__init__(*args, **kwargs)
        from .submissions import current_member
        member = current_member(user, project)
        self.fields['version_id'].queryset = TestVersion.objects.filter(definition__project=project,
            manifest__plugin=network_protocol.PLUGIN, manifest__configuration_sha256=record.configuration_sha256,
            testgrant__membership=member, approvals__revoked_at=None, approvals__isnull=False).distinct()


@login_required
@transaction.atomic
def endpoints(request, project_id):
    if request.method not in ('GET', 'POST'):
        return HttpResponse('Use GET or POST.', status=405)
    ctx = context(request, project_id, 'Devices')
    actor = Actor(request.user.pk)
    action = request.POST.get('action') if request.method == 'POST' else None
    form = EndpointForm(request.POST if action == 'register' else None, project=ctx['project'])
    if action:
        try:
            registration_id = request.POST.get('registration_id')
            if action == 'register':
                if not ctx['is_manager']:
                    raise Http404
                if form.is_valid():
                    values = form.cleaned_data
                    network.register(actor, project_id, {'name': values['name'], 'agent_id': str(values['agent'].pk),
                        'device_id': str(values['device'].pk), 'configuration': values['configuration']})
                    return redirect('network_endpoints', project_id=project_id)
            elif action in ('enable', 'disable'):
                network.set_enabled(actor, project_id, identifier(registration_id), action == 'enable')
                return redirect('network_endpoints', project_id=project_id)
            elif action in ('approve_policy', 'revoke_policy'):
                payload = {'enabled': action == 'approve_policy'}
                if payload['enabled']:
                    payload.update(runner_sha256=request.POST.get('runner_sha256'), configuration_sha256=request.POST.get('configuration_sha256'))
                network.approve_policy(actor, project_id, identifier(registration_id), payload)
                return redirect('network_endpoints', project_id=project_id)
            elif action == 'publish':
                version = network.publish(actor, project_id, registration_id, {'name': request.POST.get('name')})
                messages.success(request, f'Network version {version.pk} published; separate version approval and grants are required.')
                return redirect('network_endpoints', project_id=project_id)
            elif action == 'approve_version':
                version = TestVersion.objects.filter(pk=identifier(request.POST.get('version_id')), definition__project=ctx['project'], manifest__plugin=network_protocol.PLUGIN).first()
                if version is None:
                    raise Http404
                approval(actor, project_id, version.pk, True)
                return redirect('network_endpoints', project_id=project_id)
            elif action == 'request':
                record = network.visible(actor, project_id).filter(pk=identifier(registration_id)).first()
                if record is None:
                    raise Http404
                queue = RequestForm(request.POST, user=request.user, project=ctx['project'], record=record, prefix=str(record.pk))
                if queue.is_valid():
                    values = queue.cleaned_data
                    batch, _ = network.submit(actor, project_id, registration_id, values['idempotency_key'],
                        {'version_id': str(values['version_id'].pk), 'queue_seconds': values['queue_seconds']})
                    return redirect('job_page', project_id=project_id, job_id=batch.jobs.get().pk)
                messages.error(request, 'Choose an approved granted version and valid queue deadline.')
            else:
                raise ContractError('Unsupported action.')
        except (Rejected, ContractError, ValueError) as error:
            messages.error(request, error.message if isinstance(error, Rejected) else 'Network action rejected.')
    rows = [(record, network.readiness_data(record), RequestForm(user=request.user, project=ctx['project'], record=record,
        prefix=str(record.pk), initial={'idempotency_key': str(uuid4())})) for record in network.visible(actor, project_id)[:100]]
    return render(request, 'network_endpoints.html', {**ctx, 'form': form, 'endpoints': rows,
        'network_dispatch_enabled': settings.NATIVE_NETWORK_DISPATCH,
        'can_author': ctx['role'] in (Role.ADMIN, Role.ENGINEER),
        'can_request': ctx['role'] in (Role.ADMIN, Role.ENGINEER, Role.OPERATOR),
        'runner_sha256': network_protocol.package_digest() if ctx['is_manager'] else None,
        'network_versions': TestVersion.objects.filter(definition__project=ctx['project'], manifest__plugin=network_protocol.PLUGIN)[:100] if ctx['is_manager'] else []})
