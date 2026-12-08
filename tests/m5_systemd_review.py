"""Opt-in real user-systemd review; loopback protocol fixture, no hardware/backend claims."""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import threading
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from contracts.agents_v1 import parse_heartbeat


def run(*args, check=True):
    return subprocess.run(args, check=check, capture_output=True, text=True, timeout=15)


def wait_for(predicate):
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(.1)
    raise AssertionError('Timed out waiting for actual service state.')


def unit_value(value):
    return str(value).replace('\\', '\\\\').replace('"', '\\"').replace('%', '%%')


def review(output):
    assert sys.platform == 'linux' and sys.prefix != sys.base_prefix, 'Use the Linux project virtual environment.'
    run('systemctl', '--user', 'show-environment')
    output.mkdir(parents=True, exist_ok=False)
    unit = 'hvl-review-' + uuid.uuid4().hex[:12] + '.service'
    credential = {'schema_version': 1, 'agent_id': str(uuid.uuid4()), 'project_id': str(uuid.uuid4()),
        'device_ids': [str(uuid.uuid4())], 'token': 'hva_' + secrets.token_urlsafe(32), 'credential_kind': 'agent',
        'expires_at': (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()}
    ready = threading.Event()
    contacts = []
    attempts = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            raw = self.rfile.read(min(int(self.headers.get('Content-Length', '0')), 65537))
            valid = (self.path == f"/api/v1/agents/{credential['agent_id']}/heartbeat"
                     and self.headers.get('Authorization') == 'Bearer ' + credential['token'])
            if not valid:
                self.send_error(403)
                return
            heartbeat = parse_heartbeat(json.loads(raw))
            assert heartbeat.platform == 'Linux' and list(heartbeat.device_ids) == credential['device_ids']
            attempts.append(heartbeat.heartbeat_id)
            if not ready.is_set():
                self.send_error(503)
                return
            contacts.append(heartbeat.heartbeat_id)
            now = datetime.now(timezone.utc).isoformat()
            body = json.dumps({'schema_version': 1, 'agent_id': credential['agent_id'],
                'heartbeat_id': heartbeat.heartbeat_id, 'server_time': now, 'last_contact_at': now,
                'replayed': False, 'assignment': None, 'execution_available': False,
                'devices_connected': [], 'ready': False}).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = HTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    runtime = tempfile.TemporaryDirectory(prefix='hvl-service-review-')
    private = Path(runtime.name)
    state = private / 'fixture.state'
    descriptor = os.open(state, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, 'w') as stream:
        json.dump({**credential, 'server_url': f'http://127.0.0.1:{server.server_port}'}, stream)
    original_sha = hashlib.sha256(state.read_bytes()).hexdigest()
    template = (ROOT / 'deploy/systemd/hvl-heartbeat.service.in').read_text()
    for name, value in {'ROOT': ROOT, 'PYTHON': sys.executable, 'STATE': state}.items():
        template = template.replace('@' + name + '@', unit_value(value))
    unit_file = private / unit
    unit_file.write_text(template)
    (output / unit).write_text(template)
    proof = {'outcome': 'ERROR', 'scope': 'actual Ubuntu user systemd + existing idle heartbeat + loopback protocol fixture',
             'unit': unit, 'python': sys.version, 'agent_id': credential['agent_id'], 'hardware_execution': False}

    def status():
        result = run('systemctl', '--user', 'show', unit, '--property=MainPID,NRestarts,ActiveState,SubState,Result')
        return dict(line.split('=', 1) for line in result.stdout.splitlines())

    linked = False
    try:
        run('systemd-analyze', '--user', 'verify', str(unit_file))
        run('systemctl', '--user', 'link', '--runtime', str(unit_file))
        linked = True
        run('systemctl', '--user', 'daemon-reload')
        run('systemctl', '--user', 'start', unit)
        wait_for(lambda: attempts)
        ready.set()
        wait_for(lambda: contacts and int(status()['NRestarts']) >= 1)
        recovered = status()
        proof['outage_recovery'] = recovered
        previous_contacts = len(contacts)
        run('systemctl', '--user', 'kill', '--kill-whom=main', '--signal=KILL', unit)
        wait_for(lambda: len(contacts) > previous_contacts and int(status()['NRestarts']) >= 2)
        restarted = status()
        assert int(restarted['MainPID']) > 0 and restarted['MainPID'] != recovered['MainPID']
        assert hashlib.sha256(state.read_bytes()).hexdigest() == original_sha
        proof['killed_process_recovery'] = restarted
        run('systemctl', '--user', 'stop', unit)
        stopped = status()
        assert stopped['MainPID'] == '0' and stopped['ActiveState'] == 'inactive'
        count = len(contacts)
        time.sleep(2)
        assert len(contacts) == count and status()['MainPID'] == '0'
        logs = run('journalctl', '--user', '--unit=' + unit, '--no-pager', '--output=short-iso', '-n', '100').stdout
        assert '"contact_received": true' in logs and credential['token'] not in logs
        (output / 'journal.log').write_text(logs)
        assert 'Backend rejected the agent request.' in logs
        proof.update(clean_stop=stopped, state_sha256=original_sha,
                     successful_contacts=count, same_identity=True, secret_absent_from_journal=True)
    finally:
        if linked:
            run('systemctl', '--user', 'stop', unit, check=False)
            run('systemctl', '--user', 'disable', '--runtime', unit, check=False)
            run('systemctl', '--user', 'reset-failed', unit, check=False)
            run('systemctl', '--user', 'daemon-reload')
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
        proof['unit_unloaded'] = run('systemctl', '--user', 'show', unit, '--property=LoadState', '--value', check=False).stdout.strip() == 'not-found'
        (output / 'proof.json').write_text(json.dumps(proof, indent=2))
        runtime.cleanup()
    assert proof['unit_unloaded']
    proof['outcome'] = 'PASS'
    (output / 'proof.json').write_text(json.dumps(proof, indent=2))
    print('PASS: actual systemd outage/crash recovery, same idle identity, journal logs and clean stop; unit unloaded.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    review(parser.parse_args().output.resolve())
