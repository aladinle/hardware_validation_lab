"""Opt-in native M3 review in a new loopback PostgreSQL scope."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time
from datetime import timedelta
from urllib.request import ProxyHandler, build_opener
from concurrent.futures import ThreadPoolExecutor
from statistics import median

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--scope", required=True, help="Fresh review suffix, such as final.")
parser.add_argument("--python", required=True, help="Installed Windows agent virtual environment Python.")
parser.add_argument("--wheel", required=True, help="Exact workload wheel installed in the agent environment.")
parser.add_argument("--confirm-simulated", required=True, action="store_true")
args = parser.parse_args()
if not re.fullmatch(r"[a-z][a-z0-9_]{0,20}", args.scope):
    parser.error("Use a fresh scope suffix with letters, digits or underscores.")
if os.environ.get("PGHOST") != "127.0.0.1" or os.environ.get("LAB_DB") != "postgres":
    parser.error("Use the configured local PostgreSQL review environment.")
if os.name != "nt":
    parser.error("This native review uses the Windows runner.")
root = Path(__file__).resolve().parents[1]
wheel = Path(args.wheel).resolve(strict=True)
native = Path(args.python).resolve(strict=True)
os.chdir(root)
private = root / ".local" / f"m3-stress-{args.scope}"
database = f"hardware_lab_m3_stress_{args.scope}"
os.environ.update(PGDATABASE=database, LAB_SIMULATOR_DISPATCH="1",
                  LAB_SIMULATOR_WORKER_SLOTS="2", LAB_SIMULATOR_MAX_RETRIES="1")
private.mkdir(exist_ok=False)
import psycopg
from psycopg import sql
with psycopg.connect(dbname="postgres", autocommit=True) as conn:
    conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
sys.path.insert(0, str(root / "web"))
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
import django
django.setup()
from django.core.management import call_command
from django.utils import timezone
from lab.agent_services import create_agent, manage_agent
from lab.dispatch import configure
from lab.models import (Attempt, AuditEvent, Device, DeviceGrant, ExecutionResult, Lease,
                        Membership, Project, Role, ScheduleOccurrence, User)
from lab.simulation import release, request_cancel, set_state
from lab.schedules import create
from lab.submissions import Actor, approval, edit_draft, publish, submit, upload, version_grant
from agent.client import save_new
from agent.journal import Journal

call_command("migrate", verbosity=0)
call_command("check")
call_command("makemigrations", check=True, dry_run=True, verbosity=0)
call_command("migrate", check=True, verbosity=0)
native_env = {**os.environ, "PYTHONPATH": ""}
addr = "127.0.0.1:8784"
origin = "http://" + addr
http = build_opener(ProxyHandler({}))
processes = []
log = (private / "api.txt").open("ab")
flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0

def stop(process):
    if process.poll() is None:
        if os.name == "nt":
            subprocess.run(["taskkill.exe", "/PID", str(process.pid), "/T", "/F"], capture_output=True, check=True, timeout=8)
        else:
            process.terminate()
        process.wait(timeout=8)

def server():
    with socket.socket() as sock:
        assert sock.connect_ex(("127.0.0.1", 8784)) != 0
    process = subprocess.Popen([sys.executable, "web/manage.py", "runserver", addr, "--noreload"], stdout=log, stderr=log, creationflags=flags)
    processes.append(process)
    for _ in range(80):
        if process.poll() is not None:
            break
        try:
            with http.open(origin + "/ready/", timeout=0.5) as response:
                if response.status == 200:
                    return process
        except OSError:
            time.sleep(0.1)
    raise RuntimeError("Isolated API did not become ready")

def poll_args(key):
    return ["--state-file", str(private / f"{key}.state"), "--journal-root", str(private / f"{key}-journal"), "--wheel", str(wheel)]

def run_native(args, expected=0):
    proc = subprocess.run([str(native), *args], env=native_env, cwd=private, capture_output=True, text=True, timeout=35, creationflags=flags)
    assert proc.returncode == expected, (proc.returncode, proc.stderr, proc.stdout)
    return proc.stdout

def schedule():
    return subprocess.run([sys.executable, "web/manage.py", "scheduler", "--confirm-simulated"], capture_output=True, text=True, check=True, timeout=25).stdout.strip()

user = User.objects.create_user(username="m3-review@localhost.test", email="m3-review@localhost.test")
actor = Actor(user.pk)
project = Project.objects.create(name="M3 isolated native review")
member = Membership.objects.create(user=user, project=project, role=Role.ADMIN)
draft = edit_draft(actor, project.pk, {"name": "M3 CAN", "header_bytes": 2})
version = publish(actor, project.pk, draft.pk, workload_wheel=wheel)
approval(actor, project.pk, version.pk, True)
version_grant(actor, project.pk, member.pk, version.pk, True)
inputs = []
for name in ("expected-header.hex", "actual-pass.hex"):
    data = (root / "examples/can" / name).read_bytes()
    inputs.append(upload(actor, project.pk, name, hashlib.sha256(data).hexdigest(), data)[0])
identities = {}
def payload(devices, actual=None):
    return {"project_id": str(project.pk), "items": [{"version_id": str(version.pk), "device_id": str(device.pk),
        "expected_artifact_id": str(inputs[0].pk), "actual_artifact_id": str((actual or inputs[1]).pk), "parameters": {"header_bytes": 2}} for device in devices]}

def pair_schedule():
    start = time.monotonic()
    with ThreadPoolExecutor(max_workers=2) as pool:
        tasks = [pool.submit(schedule) for _ in range(2)]
        output = [task.result() for task in tasks]
    return output, time.monotonic() - start

wrapper = """
import os
import sys
from agent import poller
from agent.transport import Transport
fault = sys.argv.pop(1)
class ReviewTransport(Transport):
    repeated = False
    def post_binary(self, path, *args, **kwargs):
        reply = super().post_binary(path, *args, **kwargs)
        if fault == 'replay' and not self.repeated:
            assert super().post_binary(path, *args, **kwargs) == reply
            self.repeated = True
        return reply
    def post(self, path, *args, **kwargs):
        reply = super().post(path, *args, **kwargs)
        if fault == 'lost-result' and path.endswith('/result'):
            os._exit(87)
        if fault == 'lost-assignment' and path.endswith('/poll') and reply.get('assignment'):
            os._exit(89)
        return reply
poller.Transport = ReviewTransport
raise SystemExit(poller.main())
"""
try:
    api = server()
    devices = {}
    for key in ('a', 'b'):
        device = Device.objects.create(project=project, name=f'Stress station {key}', source='simulated', capabilities=['can_payload_files'])
        devices[key] = device
        DeviceGrant.objects.create(membership=member, device=device)
        agent, ticket = create_agent(actor, project.pk, f'Stress agent {key}', [str(device.pk)])
        identities[key] = agent
        invitation = private / f'{key}.ticket'
        save_new(invitation, ticket)
        run_native(['-m', 'agent', 'enroll', '--server', origin, '--invitation-file', str(invitation), '--state-file', str(private / f'{key}.state')])
        configure(actor, project.pk, agent.pk, device.pk, version.pk, wheel, f'station-{key}')
        set_state(actor, project.pk, device.pk, attached=True, scenario='normal')
        run_native(['-m', 'agent.poller', *poll_args(key), '--init-journal'])
    data = (root / 'examples/can/actual-missing.hex').read_bytes()
    missing = upload(actor, project.pk, 'missing.hex', hashlib.sha256(data).hexdigest(), data)[0]
    order = [devices[key] for key in ('a', 'b') for _ in range(10)]
    stress_batches = []
    for index in range(5):
        batch, _ = submit(actor, f'stress-{index}', payload(order, actual=missing if index == 4 else None))
        stress_batches.append(batch.pk)
    windows = []
    known = set()
    fault_counts = {'replay': 0, 'lost-result': 0, 'lost-assignment': 0, 'api_restart': 0}
    for index in range(50):
        output, elapsed = pair_schedule()
        assert all(line.startswith('Assigned ') for line in output), (index, output)
        windows.append(elapsed)
        ids = [line.split()[-1] for line in output]
        assert len(set(ids)) == 2 and not (set(ids) & known)
        known.update(ids)
        active = list(Lease.objects.filter(released_at=None).values_list('resource_id', flat=True))
        assert len(active) == len(set(active)) == 8
        fault = {2: 'lost-result', 12: 'lost-assignment', 22: 'replay', 32: 'replay', 42: 'replay'}.get(index)
        if fault:
            fault_counts[fault] += 1
        with ThreadPoolExecutor(max_workers=2) as pool:
            workers = {}
            for key in ('a', 'b'):
                if key == 'b' and fault:
                    expected = {'lost-result': 87, 'lost-assignment': 89, 'replay': 0}[fault]
                    workers[key] = pool.submit(run_native, ['-c', wrapper, fault, *poll_args(key)], expected)
                else:
                    workers[key] = pool.submit(run_native, ['-m', 'agent.poller', *poll_args(key)])
            replies = {key: task.result() for key, task in workers.items()}
        if fault in ('lost-result', 'lost-assignment'):
            stop(api)
            api = server()
            fault_counts['api_restart'] += 1
            replies['b'] = run_native(['-m', 'agent.poller', *poll_args('b')])
        for key, raw in replies.items():
            reply = json.loads(raw)
            attempt = Attempt.objects.get(pk=reply['execution_id'], agent=identities[key])
            assert reply['evidence_acknowledged'] and reply['execution_id'] in ids
            assert Journal(private / f'{key}-journal').reconcile(str(attempt.pk))['spawn_records'] == 1
            assert release(actor, attempt.job_id)['released']
        if index % 5 == 4:
            print(f'{len(known)} of 100 logical jobs verified', flush=True)
    attempts = Attempt.objects.filter(job__batch_id__in=stress_batches)
    assert attempts.count() == attempts.values('job_id').distinct().count() == 100
    assert ExecutionResult.objects.filter(attempt__in=attempts, outcome='PASS').count() == 80
    assert ExecutionResult.objects.filter(attempt__in=attempts, outcome='FAIL').count() == 20
    assert not Lease.objects.filter(attempt__in=attempts, released_at=None).exists()
    ordered = sorted(windows)
    metrics = {'jobs':100, 'attempts':len(known), 'native_launches':100, 'duplicate_launches':0,
        'overlapping_resource_leases':0, 'peak_queued':100, 'peak_held_leases':8, 'pass':80, 'fail':20,
        'pair_assignment_seconds': {'median':median(windows), 'p95':ordered[47], 'max':max(windows)}, **fault_counts}
    (private / 'metrics.json').write_text(json.dumps(metrics, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(metrics), flush=True)

    # Two real scheduler processes compete for one daily occurrence.
    schedule_body = {'timezone':'America/Los_Angeles','local_time':'01:30','submission':{'items':payload([devices['a']])['items']}}
    recurrence, _ = create(actor, project.pk, 'stress-daily', schedule_body)
    due = timezone.now() - timedelta(seconds=1)
    type(recurrence).objects.filter(pk=recurrence.pk).update(next_at=due)
    pair_schedule()
    assert ScheduleOccurrence.objects.filter(schedule=recurrence, scheduled_at=due, batch__isnull=False).count() == 1
    stop(api)
    api = server()
    pair_schedule()
    assert ScheduleOccurrence.objects.filter(schedule=recurrence).count() == 1
    occurrence_job = ScheduleOccurrence.objects.get(schedule=recurrence).batch.jobs.get()
    if occurrence_job.attempts.exists():
        raw = run_native(['-m','agent.poller', *poll_args('a')])
        assert json.loads(raw)['local_outcome'] == 'PASS'
        assert release(actor, occurrence_job.pk)['released']
    else:
        request_cancel(actor, occurrence_job.pk)
    print('M3.6 one scheduled occurrence and one batch across competing scheduler processes and restart', flush=True)

    # A real worker crash gives an eligible clean error. A verified release
    # schedules the retry; change only the simulator fault profile for attempt 2.
    device = devices['a']
    set_state(actor, project.pk, device.pk, attached=True, scenario='worker_crash')
    run_native(['-m', 'agent.poller', *poll_args('a')])
    batch, _ = submit(actor, 'bounded-retry', payload([device]))
    job = batch.jobs.get()
    assert schedule().startswith('Assigned ')
    first = json.loads(run_native(['-m', 'agent.poller', *poll_args('a')]))
    assert first['local_outcome'] == 'ERROR'
    assert release(actor, job.pk, execution_id=first['execution_id'])['released']
    job.refresh_from_db()
    assert job.state == 'queued' and job.retry_not_before > timezone.now()
    set_state(actor, project.pk, device.pk, attached=True, scenario='normal')
    run_native(['-m', 'agent.poller', *poll_args('a')])
    time.sleep(max(0, (job.retry_not_before - timezone.now()).total_seconds()) + 0.15)
    assert schedule().startswith('Assigned ')
    second = json.loads(run_native(['-m', 'agent.poller', *poll_args('a')]))
    assert second['local_outcome'] == 'PASS' and second['execution_id'] != first['execution_id']
    assert release(actor, job.pk, execution_id=first['execution_id'])['released']
    assert Lease.objects.filter(attempt_id=second['execution_id'], released_at=None).count() == 4
    assert release(actor, job.pk, execution_id=second['execution_id'])['released']
    assert list(ExecutionResult.objects.filter(attempt__job=job).order_by('attempt__epoch').values_list('outcome',flat=True)) == ['ERROR','PASS']
    assert AuditEvent.objects.filter(action='attempt.retry_queued',target=first['execution_id']).exists()
    print('M3.4 verified worker crash ERROR, safe release, backoff, new PASS attempt, preserved ERROR and fenced old release', flush=True)
finally:
    for process in reversed(processes):
        stop(process)
    for key, agent in identities.items():
        manage_agent(actor, project.pk, agent.pk, 'disable')
        for path in (private / f'{key}.ticket', private / f'{key}.state'):
            path.unlink(missing_ok=True)
    log.close()
