"""Create a new isolated PostgreSQL fixture; never touches the normal lab database."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import sys
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'web'))
sys.path.insert(0, str(ROOT))


def prepare():
    if sys.prefix == sys.base_prefix:
        raise RuntimeError('Use the app project virtual environment.')
    pointer = ROOT / '.local/load-review-current.json'
    if pointer.exists():
        raise RuntimeError('An existing load review is preserved; use its serve/ui actions.')
    run_id = secrets.token_hex(6)
    database = 'hvl_load_' + run_id
    runtime = ROOT / '.local' / ('load-review-' + run_id)
    runtime.mkdir(exist_ok=False)
    secret = secrets.token_urlsafe(50)
    (runtime / 'secret.txt').write_text(secret)
    password = (ROOT / '.local/pg-password.txt').read_text().strip()
    import psycopg
    from psycopg import sql
    with psycopg.connect(host='127.0.0.1', port=55449, dbname='postgres', user='lab_local', password=password,
                        autocommit=True, connect_timeout=5) as db:
        db.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(database)))
    os.environ.update(LAB_DB='postgres', LAB_LOCAL_DEV='1', LAB_LOAD_TEST='1', LAB_LOAD_RUN=run_id,
        LAB_LOAD_RUNTIME=str(runtime), LAB_SECRET_KEY=secret, PGHOST='127.0.0.1', PGPORT='55449',
        PGDATABASE=database, PGUSER='lab_local', PGPASSWORD=password, DJANGO_SETTINGS_MODULE='config.load_settings')
    import django
    django.setup()
    from django.core.management import call_command
    from django.db import transaction
    from django.test import Client
    from lab.models import Device, DeviceGrant, Job, Lease, Membership, Project, Role, TestGrant, User
    from lab.services import accept_invite, audit, invite
    from lab.submissions import Actor, approval, edit_draft, publish, submit, upload
    call_command('migrate', interactive=False, verbosity=0)
    sessions = []
    with transaction.atomic():
        project = Project.objects.create(name='Isolated portal load review ' + run_id)
        owner = User.objects.create_user(username='load-owner@fixture.test', email='load-owner@fixture.test', password=secrets.token_urlsafe(20))
        Membership.objects.create(project=project, user=owner, role=Role.ADMIN)
        audit(owner, project, 'load_fixture.bootstrap', project.pk)
        devices = [Device.objects.create(project=project, name=f'Synthetic offline inventory {i}', source='simulated', capabilities=['can_payload_files']) for i in range(10)]
        draft = edit_draft(Actor(owner.pk), project.pk, {'name':'Synthetic queued workload metadata', 'header_bytes':2})
        version = publish(Actor(owner.pk), project.pk, draft.pk)
        approval(Actor(owner.pk), project.pk, version.pk, True)
        for index in range(50):
            role = Role.values[index % 4]
            email = f'load-{index:02d}@fixture.test'
            password = secrets.token_urlsafe(20)
            user = accept_invite(invite(owner, project, email, role), password)
            member = Membership.objects.get(project=project, user=user)
            DeviceGrant.objects.bulk_create([DeviceGrant(membership=member, device=d) for d in devices])
            TestGrant.objects.create(membership=member, test=version.definition, version=version)
            audit(owner, project, 'load_fixture.grants_created', user.pk)
            if role != Role.VIEWER:
                inputs=[]
                for name in ('expected-header.hex','actual-pass.hex'):
                    raw=(ROOT/'examples/can'/name).read_bytes()
                    artifact,_=upload(Actor(user.pk), project.pk, name, hashlib.sha256(raw).hexdigest(), raw)
                    inputs.append(str(artifact.pk))
                for n in range(5):
                    submit(Actor(user.pk),f'fixture-{index}-{n}',{'project_id':str(project.pk),'queue_seconds':86400,'items':[{
                        'version_id':str(version.pk),'device_id':str(devices[0].pk),'expected_artifact_id':inputs[0],
                        'actual_artifact_id':inputs[1],'parameters':{'header_bytes':2}}]})
            client=Client()
            assert client.login(username=email,password=password)
            sessions.append({'user_id':user.pk,'role':role,'session':client.cookies['hvl_load_session'].value})
        assert len({x['session'] for x in sessions})==50 and not Lease.objects.exists()
        metadata={'run_id':run_id,'database':database,'runtime':str(runtime),'project_id':str(project.pk),
            'origin':'http://127.0.0.1:8766','users':50,'queued_jobs':Job.objects.count(),'devices':10,
            'scenario':'preauthenticated read-only; no completed result/download/submit benchmark',
            'session_ttl_seconds':7200,'prepared_at':datetime.now(timezone.utc).isoformat()}
    (runtime/'sessions.json').write_text(json.dumps(sessions))
    (runtime/'study.json').write_text(json.dumps(metadata,indent=2))
    pointer.write_text(json.dumps(metadata,indent=2))
    print(json.dumps({k:v for k,v in metadata.items() if k!='session'},indent=2))


if __name__ == '__main__':
    prepare()
