"""Isolated PostgreSQL fixtures for the M2B.7 native simulator failure matrix."""
import hashlib
import json
import os
from pathlib import Path
import re
import sys
root=Path(__file__).resolve().parent.parent
cases={'can','file','network','communication','cancel','timeout','malformed','worker_crash','cleanup_error','agent_crash','disconnect','lost_reply','upload_failure','detach','revocation'}
can_fixtures = {'can_substitution': 'actual-mismatch.hex', 'can_missing': 'actual-missing.hex',
                'can_extra': 'actual-extra.hex', 'can_insertion': 'actual-leading-insertion.hex',
                'can_invalid': 'actual-invalid.hex', 'can_empty': 'actual-empty.hex'}
database=os.environ.get('PGDATABASE','')
review_scope = re.fullmatch(r'hardware_lab_(b[78])_([a-z_]+)_review', database)
if not review_scope or os.environ.get('LAB_DB') != 'postgres':
    raise SystemExit('Use only named isolated simulator review databases.')
suite, case = review_scope.groups()
if case not in cases and (suite != 'b8' or case not in {*can_fixtures, 'portal'}):
    raise SystemExit('Unknown isolated simulator review case.')
prefix = f'{suite}-{case}'
sys.path.insert(0,str(root/'web'));os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings')
import django
django.setup()
from django.core.management import call_command
from django.db import transaction
from django.test import Client
from django.urls import reverse
from django.utils import timezone
from agent.journal import Journal,durable_write
from lab.agent_services import create_agent
from lab.models import (Agent,AgentCredential,AgentEnrollment,Attempt,Cancellation,Device,DeviceGrant,ExecutionResult,Job,Lease,
                        Membership,OutputArtifact,Project,Resource,Role,SimulationRelease,User)
from lab.services import audit
from lab.submissions import Actor,approval,edit_draft,publish,submit,upload,version_grant
meta=root/f'.local/{prefix}-meta.json'
mode=sys.argv[1]
if mode=='prepare':
    call_command('migrate',verbosity=0)
    if User.objects.exists():raise SystemExit('Review scope already exists; preserved without reset.')
    password = os.environ['LAB_B8_BROWSER_PASSWORD'] if case == 'portal' else None
    user=User.objects.create_user(username=prefix+'@localhost.test',email=prefix+'@localhost.test',password=password)
    project=Project.objects.create(name=f'{suite.upper()} isolated {case}')
    member=Membership.objects.create(user=user,project=project,role=Role.ADMIN)
    plugin={'file':'simulated_file_io','network':'simulated_network_trace','communication':'simulated_communication_trace'}.get(case,'can_payload_compare')
    capability='can_payload_files' if plugin=='can_payload_compare' else plugin
    device=Device.objects.create(project=project,name='Explicit synthetic '+case,source='simulated',capabilities=[capability])
    DeviceGrant.objects.create(membership=member,device=device)
    header=2 if plugin=='can_payload_compare' else 0
    draft=edit_draft(Actor(user.pk),project.pk,{'name':'Synthetic '+case,'header_bytes':header})
    version=publish(Actor(user.pk),project.pk,draft.pk,workload_wheel=sys.argv[2],plugin=plugin)
    approval(Actor(user.pk),project.pk,version.pk,True);version_grant(Actor(user.pk),project.pk,member.pk,version.pk,True)
    inputs={'expected':(root/'examples/can/expected-header.hex').read_bytes(),'actual':(root/'examples/can/actual-pass.hex').read_bytes()}
    if case in can_fixtures:
        inputs['actual'] = (root/'examples/can'/can_fixtures[case]).read_bytes()
        if case == 'can_empty':
            inputs['actual'] = b' \n'  # Nonempty upload with no normalized hex payload.
    if case=='file':inputs={'expected':b'simulated file transfer\n','actual':b'simulated file transfer\n'}
    if case=='network':inputs={'expected':b'{"sequences":[1,2],"max_latency_ms":10}','actual':b'{"packets":[{"sequence":1,"latency_ms":20}]}'}
    if case=='communication':inputs={'expected':b'{"messages":["aabb"]}','actual':b'{"frames":[{"payload":"aabb","checksum":17}]}'}
    artifacts={role:upload(Actor(user.pk),project.pk,role+'.txt',hashlib.sha256(raw).hexdigest(),raw)[0] for role,raw in inputs.items()}
    if case == 'portal':
        missing = (root/'examples/can/actual-missing.hex').read_bytes()
        upload(Actor(user.pk), project.pk, 'missing-byte.hex', hashlib.sha256(missing).hexdigest(), missing)
    payload={'project_id':str(project.pk),'items':[{'version_id':str(version.pk),'device_id':str(device.pk),
        'expected_artifact_id':str(artifacts['expected'].pk),'actual_artifact_id':str(artifacts['actual'].pk),'parameters':{'header_bytes':header}}]}
    job_id = None
    if case != 'portal':
        batch, _ = submit(Actor(user.pk), 'initial', payload)
        job_id = str(batch.jobs.get().pk)
    agent,ticket=create_agent(Actor(user.pk),project.pk,'Native '+case,[str(device.pk)])
    durable_write(root/f'.local/{prefix}-enrollment.json',json.dumps(ticket).encode())
    scenario=case if case in ('timeout','malformed','worker_crash','cleanup_error') else 'cooperative_wait' if case in ('cancel','detach','disconnect','agent_crash','revocation') else 'normal'
    durable_write(meta,json.dumps({'user':user.pk,'project':str(project.pk),'device':str(device.pk),'agent':str(agent.pk),
        'version':str(version.pk),'job':job_id,'scenario':scenario,'payload':payload}).encode())
    print('Prepared new isolated '+case+' scope; no execution yet.')
else:
    data=json.loads(meta.read_text())
    if mode=='configure':
        call_command('configure_simulator_dispatch','--project',data['project'],'--agent',data['agent'],'--device',data['device'],
            '--test-version',data['version'],'--administrator',prefix+'@localhost.test','--wheel',sys.argv[2],'--shared-resource','matrix-station','--confirm-simulated')
        call_command('simulator','attach','--actor',prefix+'@localhost.test','--project',data['project'],'--device',data['device'],
            '--scenario',data['scenario'],'--confirm-simulated')
    elif mode=='revoke':
        with transaction.atomic():
            DeviceGrant.objects.filter(membership__user_id=data['user'],device_id=data['device']).delete()
            audit(User.objects.get(pk=data['user']),Project.objects.get(pk=data['project']),'grant.review_revoked',data['device'])
        print('Revoked isolated execution grant; native control must request a safe stop.')
    elif mode in ('cancel','detach','release'):
        args=['simulator',mode,'--actor',prefix+'@localhost.test','--confirm-simulated']
        args+=['--project',data['project'],'--device',data['device']] if mode=='detach' else ['--job',data['job']]
        call_command(*args)
    elif mode=='upgrade-package':
        if Attempt.objects.exists():raise SystemExit('Existing assignment preserved; no package replacement.')
        from lab.models import TestVersion
        previous=TestVersion.objects.get(pk=data['version'])
        version=publish(Actor(data['user']),data['project'],previous.definition_id,workload_wheel=sys.argv[2],plugin=previous.manifest['plugin'])
        approval(Actor(data['user']),data['project'],version.pk,True)
        member=Membership.objects.get(user_id=data['user'],project_id=data['project'])
        version_grant(Actor(data['user']),data['project'],member.pk,version.pk,True)
        data['payload']['items'][0]['version_id']=str(version.pk)
        batch,_=submit(Actor(data['user']),'artifact-'+version.manifest['plugin_package_sha256'][:16],data['payload'])
        data['version']=str(version.pk);data['job']=str(batch.jobs.get().pk);meta.write_text(json.dumps(data))
        print('Published a new immutable artifact-bound version/job; prior queued history retained.')
    elif mode=='refresh-ticket':
        from lab.agent_services import manage_agent
        if Agent.objects.get(pk=data['agent']).enrolled_at is not None:raise SystemExit('Existing enrolled identity preserved.')
        ticket=manage_agent(Actor(data['user']),data['project'],data['agent'],'reenroll')
        path=root/f'.local/{prefix}-enrollment.json';path.unlink(missing_ok=True);durable_write(path,json.dumps(ticket).encode())
        print('Reissued only the isolated unused enrollment ticket; prior invitation revoked.')
    elif mode=='queue-again':
        batch,_=submit(Actor(data['user']),sys.argv[2] if len(sys.argv)>2 else 'second-after-safe-release',data['payload'])
        data['first_job']=data['job'];data['job']=str(batch.jobs.get().pk);meta.write_text(json.dumps(data))
        print('Queued a second logical run; first immutable execution/result retained.')
    elif mode=='expire-lease':
        from datetime import timedelta
        Lease.objects.filter(attempt__job_id=data['job'],released_at=None).update(expires_at=timezone.now()-timedelta(seconds=1))
        print('Test-only named review lease expiry injected; no resource release.')
    elif mode in ('pending','check'):
        attempt=Attempt.objects.get(job_id=data['job'])
        journal=Journal(root/f'.local/{prefix}-journal');status=journal.reconcile(str(attempt.pk))
        assert status['spawn_records']==1
        if mode=='pending':
            print(json.dumps({'execution_id':str(attempt.pk),'journal_state':status['state'],'outputs':attempt.outputs.count(),
                'sql_result_exists':ExecutionResult.objects.filter(attempt=attempt).exists(),'spawn_records':status['spawn_records']}))
        else:
            expected={'network':'FAIL','cancel':'CANCELLED','detach':'CANCELLED','revocation':'CANCELLED','timeout':'TIMEOUT','malformed':'ERROR','worker_crash':'ERROR','disconnect':'ERROR'}.get(case,'PASS')
            if case in can_fixtures:
                expected = 'ERROR' if case in ('can_invalid', 'can_empty') else 'FAIL'
            if case=='agent_crash':
                assert status['state']=='UNCERTAIN' and not ExecutionResult.objects.filter(attempt=attempt).exists()
                assert Job.objects.get(pk=data['job']).state=='quarantined'
            else:
                stored=ExecutionResult.objects.get(attempt=attempt)
                assert stored.outcome==expected,(stored.outcome,expected)
                assert status['state']=='ACKNOWLEDGED' and status['ack_source']=='authenticated_backend'
                for output in attempt.outputs.all():assert bytes(output.content)==(journal.spool/str(attempt.pk)/output.name).read_bytes()
                if case in ('cleanup_error','disconnect','detach'):assert attempt.state=='quarantined'
                else:assert attempt.state=='completed'
                cancellation=Cancellation.objects.filter(job=attempt.job).first()
                if case in ('cancel','detach','revocation'):assert cancellation and cancellation.acknowledged_at and cancellation.termination_confirmed_at
            assert attempt.leases.filter(released_at=None).count()==4
            assert Device.objects.count()==1 and Agent.objects.count()==1
            if 'first_job' in data:
                assert SimulationRelease.objects.filter(attempt__job_id=data['first_job']).exists()
                first=Attempt.objects.get(job_id=data['first_job']);assert first.epoch<attempt.epoch and first.pk!=attempt.pk
                assert ExecutionResult.objects.filter(attempt__job_id=data['first_job'],outcome=expected).exists()
            proof={'case':case,'execution_id':str(attempt.pk),'epoch':attempt.epoch,'journal_state':status['state'],
                'outcome':status['result']['outcome'] if status['result'] else None,'sql_state':attempt.state,'spawn_records':1,
                'held_leases':4,'device_records':Device.objects.count(),'agent_records':Agent.objects.count()}
            (root/f'.local/{prefix}-proof.json').write_text(json.dumps(proof));print(json.dumps(proof))
            client=Client(HTTP_HOST='127.0.0.1');client.force_login(User.objects.get(pk=data['user']))
            response=client.get(reverse('job_page',args=[data['project'],data['job']]))
            assert response.status_code==200
            folder=root/f'.local/{prefix}-preview';(folder/'static').mkdir(parents=True,exist_ok=True)
            import shutil
            shutil.copyfile(root/'web/static/lab.css',folder/'static/lab.css')
            html=response.content.decode().replace('<h1>Test request</h1>','<div class="notice">Read-only synthetic matrix snapshot</div><h1>Test request</h1>')
            html=re.sub(r'<input type="hidden" name="csrfmiddlewaretoken"[^>]*>','',html)
            html=re.sub(r'<form\b[^>]*>','<div>',html).replace('</form>','</div>').replace('<button ','<button disabled ')
            (folder/'job.html').write_text(html,encoding='utf-8')
    elif mode=='retire':
        with transaction.atomic():
            user=User.objects.select_for_update().get(pk=data['user']);user.is_active=False;user.session_epoch+=1;user.save(update_fields=['is_active','session_epoch'])
            Agent.objects.filter(pk=data['agent']).update(enabled=False,execution_enabled=False,execution_contact_at=None,readiness_at=None)
            AgentCredential.objects.filter(agent_id=data['agent'],revoked_at=None).update(revoked_at=timezone.now())
            AgentEnrollment.objects.filter(agent_id=data['agent'],revoked_at=None).update(revoked_at=timezone.now())
            Resource.objects.filter(lease__released_at=None).update(quarantined=True)
            audit(user,Project.objects.get(pk=data['project']),'review.scope_retired',data['agent'])
        for name in (f'{prefix}-meta.json',f'{prefix}-enrollment.json',f'{prefix}-state.json'):(root/'.local'/name).unlink(missing_ok=True)
        print('Retired '+case+' review credentials; immutable evidence/journal/held resources preserved.')
    else:raise SystemExit('Unsupported guarded review operation.')
