"""Project-scoped directory identity registration and observation review."""
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from contracts.runner_v1 import strict_json
from contracts.v1 import ContractError, exact_keys, identifier
from .models import Agent, Device
from .storage_directories import directory_data, identities, register_directory, set_enabled, visible_directories
from .storage_readiness import approve_policy
from scripts.storage_readiness import adapter_digest, MIB
from .submissions import Actor, Rejected
from .views import context


class DirectoryForm(forms.Form):
    name = forms.CharField(max_length=80)
    device = forms.ModelChoiceField(queryset=Device.objects.none())
    agent = forms.ModelChoiceField(queryset=Agent.objects.none())
    identity = forms.CharField(max_length=4096, widget=forms.Textarea(attrs={'rows': 7}), label='Local directory identity JSON')

    def __init__(self, *args, project, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['device'].queryset = Device.objects.filter(project=project, source='actual', enabled=True).order_by('name')
        self.fields['agent'].queryset = Agent.objects.filter(project=project, enabled=True).order_by('name')
        self.fields['agent'].label_from_instance = lambda agent: agent.name

    def clean_identity(self):
        try:
            data = strict_json(self.cleaned_data['identity'])
            exact_keys(data, {'schema_version', 'volume_id', 'directory_key', 'marker_sha256'})
            if type(data['schema_version']) is not int or data['schema_version'] != 1:
                raise ContractError('Unsupported schema.')
            identities(data)
        except (ContractError, ValueError, TypeError):
            raise forms.ValidationError('Paste valid JSON from the local storage observation tool.') from None
        return data


@login_required
@transaction.atomic
def directories(request, project_id):
    if request.method not in {'GET', 'POST'}:
        return HttpResponse('Use GET or POST.', status=405)
    ctx = context(request, project_id, 'Devices')
    actor = Actor(request.user.pk)
    form = DirectoryForm(request.POST if request.method == 'POST' and request.POST.get('action') == 'register' else None,
                         project=ctx['project'])
    if request.method == 'POST':
        if not ctx['is_manager']:
            raise Http404
        try:
            if request.POST.get('action') == 'register':
                if form.is_valid():
                    identity = form.cleaned_data['identity']
                    registration, created = register_directory(actor, project_id, {
                        'name': form.cleaned_data['name'], 'agent_id': str(form.cleaned_data['agent'].pk),
                        'device_id': str(form.cleaned_data['device'].pk),
                        **{key: identity[key] for key in ('volume_id', 'directory_key', 'marker_sha256')},
                    })
                    messages.success(request, 'Directory registered.' if created else 'Directory already registered.')
                    return redirect('storage_directories', project_id=project_id)
            elif request.POST.get('action') in {'enable', 'disable'}:
                set_enabled(actor, project_id, identifier(request.POST.get('registration_id')), request.POST['action'] == 'enable')
                return redirect('storage_directories', project_id=project_id)
            elif request.POST.get('action') in {'approve_readiness', 'disable_readiness'}:
                payload = {'enabled': request.POST['action'] == 'approve_readiness'}
                if payload['enabled']:
                    payload.update(adapter_sha256=request.POST.get('adapter_sha256'), max_size_bytes=MIB, timeout_seconds=10)
                approve_policy(actor, project_id, identifier(request.POST.get('registration_id')), payload)
                return redirect('storage_directories', project_id=project_id)
            else:
                raise ContractError('Unsupported action.')
        except (Rejected, ContractError, ValueError) as exc:
            messages.error(request, exc.message if isinstance(exc, Rejected) else 'Directory registration rejected.')
    rows = visible_directories(actor, project_id)
    return render(request, 'storage_directories.html', {**ctx, 'form': form,
        'directories': [(row, directory_data(row)) for row in rows[:100]],
        'adapter_sha256': adapter_digest() if ctx['is_manager'] else None})
