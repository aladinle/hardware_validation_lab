"""Renew only the preserved isolated fixture's preauthenticated session pool."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'web'))
sys.path.insert(0, str(ROOT))


def refresh():
    metadata = json.loads((ROOT / '.local/load-review-current.json').read_text())
    runtime = Path(metadata['runtime']).resolve()
    if not re.fullmatch(r'hvl_load_[0-9a-f]{12}', metadata['database']) or not runtime.is_relative_to(ROOT / '.local'):
        raise ValueError('Only the existing isolated fixture may be renewed.')
    old = json.loads((runtime / 'sessions.json').read_text())
    assert len(old) == len({x['user_id'] for x in old}) == 50
    os.environ.update(LAB_DB='postgres', LAB_LOCAL_DEV='1', LAB_LOAD_TEST='1', LAB_LOAD_RUN=metadata['run_id'],
        LAB_LOAD_RUNTIME=str(runtime), LAB_SECRET_KEY=(runtime/'secret.txt').read_text().strip(),
        PGHOST='127.0.0.1', PGPORT='55449', PGDATABASE=metadata['database'], PGUSER='lab_local',
        PGPASSWORD=(ROOT/'.local/pg-password.txt').read_text().strip(), DJANGO_SETTINGS_MODULE='config.load_settings')
    import django
    django.setup()
    from django.contrib.sessions.models import Session
    from django.db import transaction
    from django.test import Client
    from lab.models import Attempt, Job, Lease, Membership, Project, Role, User
    from lab.services import audit
    owner = User.objects.get(email='load-owner@fixture.test', is_active=True)
    project = Project.objects.get(pk=metadata['project_id'])
    assert Membership.objects.filter(user=owner, project_id=metadata['project_id'], role=Role.ADMIN).exists()
    before = {'jobs': Job.objects.count(), 'attempts': Attempt.objects.count(), 'leases': Lease.objects.count()}
    assert before == {'jobs': metadata['queued_jobs'], 'attempts': 0, 'leases': 0}
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    (runtime / f'sessions-before-{stamp}.json').write_bytes((runtime/'sessions.json').read_bytes())
    fresh = []
    with transaction.atomic():
        for account in old:
            user = User.objects.get(pk=account['user_id'], is_active=True, is_superuser=False)
            assert user.email.endswith('@fixture.test')
            assert Membership.objects.filter(user=user, project_id=metadata['project_id'], role=account['role']).exists()
            client = Client()
            client.force_login(user)
            fresh.append({'user_id': user.pk, 'role': account['role'], 'session': client.cookies['hvl_load_session'].value})
            audit(owner, project, 'load_fixture.session_refreshed', user.pk)
        Session.objects.filter(session_key__in=[x['session'] for x in old]).delete()
        assert Job.objects.count() == before['jobs'] and not Attempt.objects.exists() and not Lease.objects.exists()
    temporary = runtime/'sessions-refreshed.tmp'
    temporary.write_text(json.dumps(fresh))
    os.replace(temporary, runtime/'sessions.json')
    receipt = {'at': datetime.now(timezone.utc).isoformat(), 'users': 50, 'same_database': metadata['database'],
        'method': 'trusted local fixture force_login; not HTTP login/password benchmark', 'data_counts': before}
    (runtime/f'session-refresh-{stamp}.json').write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt, indent=2))


if __name__ == '__main__':
    refresh()
