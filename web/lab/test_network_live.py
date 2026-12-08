"""Real Windows contained network child + human/agent HTTP + isolated PostgreSQL."""
from contextlib import closing
import hashlib
import http.cookiejar
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from unittest import skipUnless
from unittest.mock import patch
import urllib.parse
import urllib.request
from django.conf import settings
from django.db import connection
from django.test import LiveServerTestCase, override_settings, tag
from agent.client import save_new
from agent.process_tree import WindowsTree
from agent.transport import AgentError, Transport
from contracts.runner_v1 import Limits
from scripts import network_protocol as protocol
from scripts.native_network_agent import run_once
from . import native_dispatch as native
from .models import Attempt, ExecutionResult, Job, Lease, NativeRelease, OutputArtifact, Role, TestVersion
from .test_storage_directories import DirectoryFixture


@skipUnless(os.name == 'nt' and connection.vendor == 'postgresql', 'Actual network worker requires Windows and PostgreSQL.')
@override_settings(NATIVE_NETWORK_DISPATCH=True, NATIVE_STORAGE_DISPATCH=False)
@tag('native_io')
class NetworkLiveTests(DirectoryFixture, LiveServerTestCase):
    host = '127.0.0.1'

    def setUp(self):
        self.prepare()
        self.device.capabilities = ['loopback_http']
        self.device.save(update_fields=['capabilities'])
        self.temporary = tempfile.TemporaryDirectory(prefix='m5-network-live-', dir=settings.BASE_DIR.parent / '.local')
        self.root = Path(self.temporary.name)
        self.config, self.state, self.ledger = self.root / 'endpoint.json', self.root / 'agent.state', self.root / 'journal'
        save_new(self.state, {**self.credential, 'server_url': self.live_server_url})
        self.body, self.stall, self.requests_seen = b'actual isolated network health', False, 0
        self.network_started, self.peer_closed = threading.Event(), threading.Event()
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                owner.requests_seen += 1
                owner.network_started.set()
                if owner.stall:
                    self.connection.settimeout(5)
                    try:
                        if self.connection.recv(1) == b'':
                            owner.peer_closed.set()
                    except OSError:
                        pass
                    return
                self.send_response(200)
                self.send_header('Content-Length', str(len(owner.body)))
                self.send_header('Connection', 'close')
                self.end_headers()
                self.wfile.write(owner.body)

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.server.daemon_threads = True
        self.server_thread = threading.Thread(target=self.server.serve_forever, kwargs={'poll_interval': .02}, daemon=True)
        self.server_thread.start()
        self.selected = {'schema_version': 1, 'endpoint_id': 'actual-isolated-health', 'host': '127.0.0.1',
            'port': self.server.server_port, 'path': '/health/', 'expected_status': 200,
            'expected_sha256': hashlib.sha256(self.body).hexdigest(), 'requests': 1, 'timeout_seconds': 5, 'response_limit_bytes': 4096}
        self.config.write_text(json.dumps(self.selected))
        self.cookies = http.cookiejar.CookieJar()
        self.browser = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(self.cookies))
        password = secrets.token_urlsafe(24)
        self.users[Role.ADMIN].set_password(password)
        self.users[Role.ADMIN].save(update_fields=['password'])
        self.http('/login/')
        _, logged = self.http('/login/', {'username': self.users[Role.ADMIN].email, 'password': password,
            'csrfmiddlewaretoken': self.csrf()}, form=True)
        self.assertNotIn('/login/', logged)
        self.page = f'/projects/{self.project.pk}/network-endpoints/'
        raw, _ = self.http(f'/api/v1/projects/{self.project.pk}/network-endpoints',
            {'name': 'Actual isolated loopback endpoint', 'device_id': str(self.device.pk), 'agent_id': str(self.agent.pk),
             'configuration': self.selected}, expected=201)
        self.registration_id = json.loads(raw)['id']
        self.http(self.page, {'action': 'approve_policy', 'registration_id': self.registration_id,
            'runner_sha256': protocol.package_digest(), 'configuration_sha256': protocol.checksum(self.selected), 'csrfmiddlewaretoken': self.csrf()}, form=True)
        self.http(self.page, {'action': 'publish', 'registration_id': self.registration_id,
            'name': 'Actual bounded network check', 'csrfmiddlewaretoken': self.csrf()}, form=True)
        self.version = TestVersion.objects.get(manifest__plugin=protocol.PLUGIN)
        self.http(self.page, {'action': 'approve_version', 'version_id': str(self.version.pk), 'csrfmiddlewaretoken': self.csrf()}, form=True)
        self.http(f'/api/v1/projects/{self.project.pk}/members/{self.members[Role.ADMIN].pk}/versions',
            {'version_id': str(self.version.pk), 'granted': True})

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.server_thread.join(timeout=2)
        self.temporary.cleanup()

    def csrf(self):
        return next(cookie.value for cookie in self.cookies if cookie.name == 'csrftoken')

    def http(self, path, payload=None, *, form=False, expected=200):
        headers = {'Origin': self.live_server_url, 'Referer': self.live_server_url + path}
        raw = None
        if payload is not None:
            headers.update({'X-CSRFToken': self.csrf(), 'Content-Type': 'application/x-www-form-urlencoded' if form else 'application/json'})
            raw = (urllib.parse.urlencode(payload) if form else json.dumps(payload)).encode()
        with self.browser.open(urllib.request.Request(self.live_server_url + path, data=raw, headers=headers), timeout=20) as response:
            self.assertEqual(response.status, expected)
            return response.read(), response.url

    def once(self):
        return run_once(self.config, self.state, self.ledger, self.registration_id)

    def queued(self, key):
        self.assertFalse(self.once()['assignment_received'])
        prefix = self.registration_id
        _, url = self.http(self.page, {'action': 'request', 'registration_id': prefix,
            prefix + '-version_id': str(self.version.pk), prefix + '-queue_seconds': 300,
            prefix + '-idempotency_key': key, 'csrfmiddlewaretoken': self.csrf()}, form=True)
        job = Job.objects.get(pk=url.rstrip('/').split('/')[-1])
        execution = native.schedule_once(protocol.SOURCE)
        self.assertIsNotNone(execution)
        return job, Attempt.objects.get(pk=execution)

    def row(self, attempt):
        with closing(sqlite3.connect(self.ledger / 'native.sqlite3')) as db:
            db.row_factory = sqlite3.Row
            return db.execute('SELECT * FROM executions WHERE id=?', (str(attempt.pk),)).fetchone()

    def verify(self, case, job, attempt, outcome, released=True):
        result = ExecutionResult.objects.get(attempt=attempt)
        self.assertEqual(result.outcome, outcome)
        self.assertEqual(self.row(attempt)['intents'], 1)
        self.assertEqual(NativeRelease.objects.filter(attempt=attempt).exists(), released)
        self.assertEqual(Lease.objects.filter(attempt=attempt, released_at=None).count(), 0 if released else 4)
        self.assertEqual(OutputArtifact.objects.filter(attempt=attempt).count(), 3)
        evidence = settings.BASE_DIR.parent / '.local/m5-task3-evidence-20261208' / str(attempt.pk)
        evidence.mkdir(parents=True, exist_ok=False)
        downloaded = []
        for output in OutputArtifact.objects.filter(attempt=attempt):
            raw, _ = self.http(f'/api/v1/outputs/{output.pk}')
            self.assertEqual(hashlib.sha256(raw).hexdigest(), output.sha256)
            self.assertNotIn(str(self.root).encode(), raw)
            destination = evidence / output.name
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(raw)
            downloaded.append({'name': output.name, 'sha256': output.sha256, 'size': len(raw)})
        raw, _ = self.http(f'/api/v1/jobs/{job.pk}/attempts/{attempt.pk}/result')
        self.assertEqual(json.loads(raw)['leases_released'], released)
        (evidence / 'versioned-result.json').write_bytes(raw)
        html, _ = self.http(f'/projects/{self.project.pk}/jobs/{job.pk}/')
        self.assertIn(b'Native loopback HTTP check', html)
        proof = settings.BASE_DIR.parent / '.local/m5-task3-network-live-proofs-20261208.json'
        rows = json.loads(proof.read_text()) if proof.exists() else []
        rows.append({'case': case, 'source': 'actual isolated Windows network child + human/agent HTTP + PostgreSQL',
            'job_id': str(job.pk), 'execution_id': str(attempt.pk), 'outcome': outcome,
            'termination_confirmed': result.termination_confirmed, 'cleanup': result.cleanup_status,
            'released': released, 'launch_intents': self.row(attempt)['intents'], 'completion_sha256': result.completion_sha256,
            'runner_sha256': attempt.assignment['runner_sha256'], 'evidence_directory': str(evidence), 'outputs': downloaded})
        proof.write_text(json.dumps(rows, indent=2))

    def test_real_portal_pass_assertion_fail_and_verified_downloads(self):
        for key, body, outcome in (('actual-pass', self.body, 'PASS'), ('actual-fail', b'actual mismatch', 'FAIL')):
            with self.subTest(outcome=outcome):
                job, attempt = self.queued(key)
                self.body = body
                reply = self.once()
                self.assertEqual(reply['outcome'], outcome)
                self.assertTrue(reply['leases_released'])
                self.verify(key, job, attempt, outcome)

    def test_real_lost_result_and_release_response_replay_without_second_network_request(self):
        original = Transport.post
        for suffix in ('network-result', 'network-release'):
            job, attempt = self.queued(suffix)
            before = self.requests_seen
            dropped = []

            def drop(transport, path, *args, **kwargs):
                reply = original(transport, path, *args, **kwargs)
                if path.endswith('/' + suffix) and not dropped:
                    dropped.append(True)
                    raise AgentError('Injected loss after actual committed HTTP reply.')
                return reply

            with patch.object(Transport, 'post', drop), self.assertRaises(AgentError):
                self.once()
            self.assertTrue(self.once()['leases_released'])
            self.assertEqual(self.requests_seen - before, 1)
            self.verify('lost-' + suffix, job, attempt, 'PASS')

    def test_real_inflight_portal_cancellation_confirms_socket_and_child_termination(self):
        job, attempt = self.queued('inflight-cancel')
        self.stall = True
        errors = []

        def cancel():
            try:
                self.assertTrue(self.network_started.wait(10))
                self.http(f'/projects/{self.project.pk}/jobs/{job.pk}/cancel/', {'csrfmiddlewaretoken': self.csrf()}, form=True)
            except BaseException as error:
                errors.append(error)
        thread = threading.Thread(target=cancel, daemon=True)
        thread.start()
        reply = self.once()
        thread.join(timeout=10)
        self.assertFalse(errors)
        self.assertFalse(thread.is_alive())
        self.assertEqual(reply['outcome'], 'CANCELLED')
        self.assertTrue(self.peer_closed.wait(1))
        self.assertTrue(ExecutionResult.objects.get(attempt=attempt).termination_confirmed)
        self.verify('actual-inflight-cancel', job, attempt, 'CANCELLED')

    def test_local_configuration_drift_blocks_poll_without_endpoint_traffic(self):
        self.config.write_text(json.dumps({**self.selected, 'port': self.server.server_port + 1}))
        with self.assertRaises(AgentError):
            self.once()
        self.assertEqual(self.requests_seen, 0)
        self.assertEqual(Attempt.objects.count(), 0)

    def test_real_controller_death_recovery_holds_four_leases_and_never_relaunches(self):
        job, attempt = self.queued('controller-death')
        original = native.receiver

        def delay_control(agent_id, raw, payload, **kwargs):
            value = original(agent_id, raw, payload, **kwargs)
            if 'acknowledge' in payload and self.row(attempt)['state'] == 'RUNNING':
                time.sleep(2)
            return value

        tree = WindowsTree(Limits(cpu_seconds=30, memory_mb=512, processes=4).validate())
        with (self.root / 'controller.log').open('wb') as out, (self.root / 'controller.err').open('wb') as err:
            try:
                with patch.object(native, 'receiver', delay_control):
                    process = subprocess.Popen([sys.executable, '-I', str(settings.BASE_DIR.parent / 'scripts/native_network_agent.py'),
                        '--config', str(self.config), '--state-file', str(self.state), '--journal-root', str(self.ledger),
                        '--registration-id', self.registration_id], stdout=out, stderr=err, **tree.spawn_options())
                    tree.attach(process); tree.resume(process)
                    deadline = time.monotonic() + 15
                    while time.monotonic() < deadline:
                        row = self.row(attempt)
                        if row and row['state'] == 'RUNNING':
                            break
                        self.assertIsNone(process.poll())
                        time.sleep(.01)
                    self.assertEqual(self.row(attempt)['state'], 'RUNNING')
                    tree.stop(); process.wait(timeout=5)
                    self.assertTrue(tree.wait_empty())
            finally:
                tree.close()
        before = self.requests_seen
        reply = self.once()
        self.assertEqual(reply['outcome'], 'ERROR')
        self.assertFalse(reply['leases_released'])
        self.assertEqual(self.requests_seen, before)
        result = ExecutionResult.objects.get(attempt=attempt)
        self.assertFalse(result.termination_confirmed)
        self.assertEqual(result.cleanup_status, 'UNKNOWN')
        self.assertIsNone(native.schedule_once(protocol.SOURCE))
        self.verify('actual-controller-death-recovery', job, attempt, 'ERROR', released=False)
