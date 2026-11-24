"""Run the M4 simulator gate against an isolated local PostgreSQL database."""
import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.request import ProxyHandler, build_opener

import secrets

parser = argparse.ArgumentParser(description="Isolated PostgreSQL M4 HTTP and installed-wheel verification.")
parser.add_argument("--wheel", required=True, type=Path)
parser.add_argument("--output", required=True, type=Path)
args = parser.parse_args()
root = Path(__file__).resolve().parents[1]
private = root / ".local" / ("m4-ci-" + secrets.token_hex(8))
private.mkdir(parents=True, exist_ok=False)
output = args.output.resolve()
output.mkdir(parents=True, exist_ok=False)
wheel = args.wheel.resolve()
database = "hardware_lab_m4_ci_" + secrets.token_hex(8)
if os.environ.get("LAB_DB") != "postgres" or os.environ.get("PGHOST") != "127.0.0.1":
    raise SystemExit("Use a dedicated PostgreSQL instance on loopback.")
os.environ.update(PGDATABASE=database, LAB_SIMULATOR_DISPATCH="1", LAB_LOCAL_DEV="1",
                  LAB_SIMULATOR_WORKER_SLOTS="1", LAB_SIMULATOR_MAX_RETRIES="0")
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
from lab.models import Device, DeviceGrant, Job, Lease, Membership, Project, Role, User
from lab.simulation import release, set_state
from lab.submissions import Actor, approval, edit_draft, publish, version_grant
from agent.client import save_new

call_command("migrate", verbosity=0)
call_command("check")
call_command("makemigrations", check=True, dry_run=True, verbosity=0)
call_command("migrate", check=True, verbosity=0)
native = Path(sys.executable)
native_env = {**os.environ, "PYTHONPATH": ""}
with socket.socket() as free_socket:
    free_socket.bind(("127.0.0.1", 0))
    port = free_socket.getsockname()[1]
addr = f"127.0.0.1:{port}"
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
        assert sock.connect_ex(("127.0.0.1", port)) != 0
    process = subprocess.Popen([sys.executable, "web/manage.py", "runserver", addr, "--noreload"],
                               cwd=root, stdout=log, stderr=log, creationflags=flags)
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
    return subprocess.run([sys.executable, "web/manage.py", "scheduler", "--confirm-simulated"],
                          cwd=root, capture_output=True, text=True, check=True, timeout=25).stdout.strip()

user = User.objects.create_user(username="m4-review@localhost.test", email="m4-review@localhost.test")
actor = Actor(user.pk)
project = Project.objects.create(name="M4 isolated CI review")
member = Membership.objects.create(user=user, project=project, role=Role.ADMIN)
draft = edit_draft(actor, project.pk, {"name": "M4 CAN", "header_bytes": 2})
version = publish(actor, project.pk, draft.pk, workload_wheel=wheel)
approval(actor, project.pk, version.pk, True)
version_grant(actor, project.pk, member.pk, version.pk, True)
from http.client import RemoteDisconnected
from lab.models import ServicePrincipal
from lab.submissions import rotate_token
from lab_ci.client import Client, ClientError
from xml.etree import ElementTree

identities = {}
principals = []

def make_service(name):
    service = ServicePrincipal.objects.create(project=project, owner=user, name=name)
    service.versions.add(version)
    service.devices.add(device)
    principals.append(service)
    return service, rotate_token(actor, project.pk, service.pk)[0]

def launch_ci(arguments, service_key, url=origin):
    environment = {**os.environ, "PYTHONPATH": "", "LAB_CI_TOKEN": service_key, "LAB_CI_URL": url}
    process = subprocess.Popen([str(native), "-m", "lab_ci", *arguments], cwd=private, env=environment, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=flags)
    processes.append(process)
    return process

def finish(process, expected):
    out, err = process.communicate(timeout=40)
    assert process.returncode == expected, (process.returncode, out, err)
    return json.loads(out)

def run_pipeline(key, fixture, expected_exit, revision, previous=None):
    folder = output / key
    args = ["run", "--project", str(project.pk), "--version", str(version.pk), "--device", str(device.pk),
            "--key", key, "--expected", str(root / "examples/can/expected-header.hex"),
            "--actual", str(root / "examples/can" / fixture), "--header-bytes", "2", "--timeout", "30",
            "--interval", "1", "--pipeline-id", pipeline_id + ":" + key,
            "--software-commit", revision, "--output", str(folder)]
    if previous:
        args.extend(["--rerun-of", str(previous.pk)])
    process = launch_ci(args, token)
    for _ in range(120):
        job = Job.objects.filter(batch__principal=principal, batch__idempotency_key=key).first()
        if job or process.poll() is not None:
            break
        time.sleep(0.1)
    assert job is not None
    run_native(["-m", "agent.poller", *poll_args("a")])
    assert schedule().startswith("Assigned ")
    agent_reply = json.loads(run_native(["-m", "agent.poller", *poll_args("a")]))
    result = finish(process, expected_exit)
    assert result["collection_complete"] and result["execution_id"] == agent_reply["execution_id"]
    assert ElementTree.parse(folder / "junit.xml").getroot().get("failures") == str(expected_exit)
    assert (folder / "execution.json").exists() and (folder / "run-report.json").exists()
    assert release(actor, job.pk)["released"]
    return job, folder

try:
    installed = run_native(["-c", "import agent; print(agent.__file__)"]).strip()
    if "site-packages" not in installed:
        raise RuntimeError("Install the built wheel in this virtual environment first.")
    api = server()
    device = Device.objects.create(project=project, name="M4 CAN simulator", source="simulated", capabilities=["can_payload_files"])
    DeviceGrant.objects.create(membership=member, device=device)
    agent, invitation = create_agent(actor, project.pk, "M4 native reviewer", [str(device.pk)])
    identities["a"] = agent
    invite_path = private / "a.ticket"
    save_new(invite_path, invitation)
    run_native(["-m", "agent", "enroll", "--server", origin, "--invitation-file", str(invite_path),
                "--state-file", str(private / "a.state")])
    configure(actor, project.pk, agent.pk, device.pk, version.pk, wheel, "review-station")
    set_state(actor, project.pk, device.pk, attached=True, scenario="normal")
    run_native(["-m", "agent.poller", *poll_args("a"), "--init-journal"])
    principal, token = make_service("M4 product CI")
    other, other_key = make_service("M4 isolated other CI")
    revision = os.environ.get("GITHUB_SHA") or subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=root, text=True,
    ).strip()
    pipeline_id = "github:" + os.environ["GITHUB_RUN_ID"] if os.environ.get("GITHUB_RUN_ID") else database
    failed, failed_dir = run_pipeline("missing", "actual-missing.hex", 1, revision)
    report = json.loads((failed_dir / "run-report.json").read_bytes())
    assert report["summary"]["missing_bytes"] == 1 and report["details"][0]["offset"] == 3
    fixed, fixed_dir = run_pipeline("fixed", "actual-pass.hex", 0, revision, failed)
    assert fixed.snapshot["rerun_of"] == str(failed.pk)
    assert fixed.snapshot["pipeline_id"] == pipeline_id + ":fixed"
    assert failed.snapshot["software_commit"] == revision
    client = Client(origin, token)
    history = client.request(f"/api/v1/projects/{project.pk}/history?left={failed.pk}&right={fixed.pk}&firmware=unknown")
    assert history["counts"] == {"total": 2, "passed": 1, "failed": 1, "infrastructure": 0, "cancelled": 0}, history
    assert [entry["latest_outcome"] for entry in history["comparison"]] == ["FAIL", "PASS"]
    assert len(client.request(f"/api/v1/projects/{project.pk}/history?lineage=rerun&commit={revision}")["jobs"]) == 1
    print("Installed CLI produced missing-byte FAIL/1 at offset 3 then linked PASS/0, verified evidence/JUnit and history", flush=True)

    exact = fixed.attempts.get().execution_result
    artifact = exact.report["outputs"][0]
    outsider = Client(origin, other_key)
    for path in (f"/api/v1/jobs/{fixed.pk}", f"/api/v1/outputs/{artifact['id']}"):
        try:
            outsider.request(path)
            raise AssertionError("Cross-service scope accepted")
        except ClientError as exc:
            assert "404" in str(exc), str(exc)
    assert outsider.request(f"/api/v1/projects/{project.pk}/history")["counts"]["total"] == 0

    class LostReply:
        def __init__(self, original):
            self.original = original
            self.dropped = False
        def open(self, request, *args, **kwargs):
            response = self.original.open(request, *args, **kwargs)
            if request.get_method() == "POST" and not self.dropped:
                assert response.status == 201
                response.close()
                self.dropped = True
                raise RemoteDisconnected()
            return response
    client.transport.opener = LostReply(client.transport.opener)
    request = {"project_id": str(project.pk), "items": [{"version_id": str(version.pk), "device_id": str(device.pk),
        "expected_artifact_id": str(fixed.expected_id), "actual_artifact_id": str(fixed.actual_id), "parameters": {"header_bytes": 2}}]}
    reserved_id = client.submit(request, "lost-submit-reply")["jobs"][0]["id"]
    assert Job.objects.filter(batch__principal=principal, batch__idempotency_key="lost-submit-reply").count() == 1
    assert client.submit(request, "lost-submit-reply")["jobs"][0]["id"] == reserved_id
    run_native(["-m", "agent.poller", *poll_args("a")])
    assert schedule().startswith("Assigned ")
    timeout = finish(launch_ci(["wait", "--job", reserved_id, "--timeout", "1", "--interval", "1"], token), 2)
    assert timeout["reason"] == "WAIT_TIMEOUT" and timeout["cancellation"]["requested"]
    assert not timeout["cancellation"]["termination_confirmed"]
    assert Lease.objects.filter(attempt__job_id=reserved_id, released_at=None).count() == 4
    print("Lost real submit response replayed one job; wait deadline requested cancellation and retained four leases", flush=True)

    rotated = rotate_token(actor, project.pk, principal.pk)[0]
    revoked = finish(launch_ci(["outcome", "--job", str(fixed.pk)], token), 2)
    assert revoked["outcome"] == "ERROR"
    assert finish(launch_ci(["outcome", "--job", str(fixed.pk)], rotated), 0)["outcome"] == "PASS"
    stop(api)
    assert finish(launch_ci(["outcome", "--job", str(fixed.pk)], rotated), 2)["outcome"] == "ERROR"
    print("Different service denied history/output, old rotated token denied, API outage returned ERROR/2", flush=True)
    (output / "verification.json").write_text(json.dumps({
        "schema_version": 1, "failed_job": str(failed.pk), "passed_job": str(fixed.pk),
        "missing_offset": 3, "failed_cli_exit": 1, "fixed_cli_exit": 0,
        "lost_reply_job_count": 1, "deadline_held_leases": 4,
        "scope_denial": True, "rotation_denial": True, "outage_exit": 2,
        "platform": sys.platform, "pipeline": pipeline_id, "commit": revision,
    }, indent=2), encoding="utf-8")
finally:
    from lab.models import ServiceToken
    for process in reversed(processes):
        stop(process)
    ServiceToken.objects.filter(principal__in=principals, revoked_at=None).update(revoked_at=timezone.now())
    for key, agent in identities.items():
        manage_agent(actor, project.pk, agent.pk, "disable")
        for path in (private / f"{key}.ticket", private / f"{key}.state"):
            path.unlink(missing_ok=True)
    log.close()
    # Credentials, journals and API logs stay in .local. Only reports enter output.
    print("Private runtime retained in " + str(private), flush=True)
