"""Actual Windows filesystem/contained-child/HTTP evidence in an isolated PostgreSQL DB."""
import hashlib
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time
from unittest import skipUnless
from unittest.mock import patch

from django.conf import settings
from django.db import connection
from django.test import LiveServerTestCase, override_settings, tag
from agent.client import save_new
from agent.process_tree import WindowsTree
from agent.transport import AgentError, Transport
from contracts.runner_v1 import Limits
from scripts.native_storage_agent import run_once
from scripts.native_storage_journal import NativeJournal
from scripts.storage_check import initialize_directory
from scripts.storage_observe import inspect_directory
from . import native_dispatch as native
from . import test_storage_directories as directories
from .models import Attempt, ExecutionResult, Job, Lease, NativeRelease, OutputArtifact, Role, StorageDirectory, TestGrant
from .native_storage import publish, submit
from .simulation import request_cancel
from .storage_directories import register_directory
from .storage_readiness import approve_policy
from scripts.storage_readiness import adapter_digest
from .submissions import Actor, approval


@skipUnless(os.name == 'nt' and connection.vendor == 'postgresql', 'Actual Windows contained storage requires PostgreSQL and native Win32.')
@override_settings(NATIVE_STORAGE_DISPATCH=True)
@tag('native_io')
class NativeLiveTests(directories.DirectoryFixture, LiveServerTestCase):
    host = '127.0.0.1'

    def setUp(self):
        self.prepare()
        self.temporary = tempfile.TemporaryDirectory(prefix='m5-native-live-', dir=settings.BASE_DIR.parent / '.local')
        self.root = Path(self.temporary.name)
        self.target, self.state, self.ledger = self.root / 'storage', self.root / 'agent.state', self.root / 'journal'
        initialize_directory(self.target)
        self.marker = (self.target / '.hvl-storage-root.json').read_bytes()
        self.device.capabilities = ['directory_storage']
        self.device.save(update_fields=['capabilities'])
        observed = inspect_directory(self.target)
        self.payload.update({key: observed[key] for key in ('volume_id', 'directory_key', 'marker_sha256')})
        self.registration, _ = register_directory(Actor(self.users[Role.ADMIN].pk), self.project.pk, self.payload)
        approve_policy(Actor(self.users[Role.ADMIN].pk), self.project.pk, self.registration.pk,
            {'enabled': True, 'adapter_sha256': adapter_digest(), 'max_size_bytes': 16 * 1024 * 1024, 'timeout_seconds': 10})
        self.version = publish(Actor(self.users[Role.ADMIN].pk), self.project.pk, self.registration.pk,
                               {'name': 'Actual isolated Windows directory check'}, executable=True)
        approval(Actor(self.users[Role.ADMIN].pk), self.project.pk, self.version.pk, True)
        TestGrant.objects.create(membership=self.members[Role.OPERATOR], test=self.version.definition, version=self.version)
        save_new(self.state, {**self.credential, 'server_url': self.live_server_url})

    def tearDown(self):
        self.temporary.cleanup()

    def agent_once(self):
        return run_once(self.target, self.state, self.ledger, str(self.registration.pk))

    def prepare_job(self, size=1048576, key='actual-native'):
        self.assertFalse(self.agent_once()['assignment_received'])
        batch, _ = submit(Actor(self.users[Role.OPERATOR].pk), self.project.pk, str(self.registration.pk), key,
            {'version_id': str(self.version.pk), 'parameters': {'size_bytes': size, 'timeout_seconds': 10}, 'queue_seconds': 300})
        execution_id = native.schedule_once()
        self.assertIsNotNone(execution_id)
        return batch.jobs.get(), Attempt.objects.get(pk=execution_id)

    def row(self):
        with closing(sqlite3.connect(self.ledger / 'native.sqlite3')) as db:
            db.row_factory = sqlite3.Row
            return db.execute('SELECT * FROM executions ORDER BY rowid DESC LIMIT 1').fetchone()

    def assert_clean(self):
        self.assertEqual([entry.name for entry in self.target.iterdir()], ['.hvl-storage-root.json'])
        self.assertEqual((self.target / '.hvl-storage-root.json').read_bytes(), self.marker)

    def record_proof(self, name, attempt):
        result = ExecutionResult.objects.get(attempt=attempt)
        path = settings.BASE_DIR.parent / '.local' / 'm5-native-actual-proofs-20261207.json'
        data = json.loads(path.read_text()) if path.exists() else []
        data.append({'case': name, 'execution_id': str(attempt.pk), 'outcome': result.outcome,
            'termination_confirmed': result.termination_confirmed, 'cleanup': result.cleanup_status,
            'completion_sha256': result.completion_sha256, 'release_recorded': NativeRelease.objects.filter(attempt=attempt).exists(),
            'source': 'actual isolated Windows filesystem + contained child + HTTP + PostgreSQL'})
        path.write_text(json.dumps(data, indent=2))

    def test_actual_one_and_sixteen_mib_verified_downloads_and_release(self):
        for size in (1048576, 16 * 1048576):
            with self.subTest(size=size):
                job, attempt = self.prepare_job(size, str(size))
                reply = self.agent_once()
                self.assertEqual(reply['outcome'], 'PASS')
                self.assertTrue(reply['leases_released'])
                result = ExecutionResult.objects.get(attempt=attempt)
                report = result.report['runner']['report']
                self.assertEqual(report['written_bytes'], size)
                self.assertEqual(report['sha256_written'], report['sha256_read'])
                self.assertTrue(result.termination_confirmed)
                self.assertEqual(result.report['environment']['platform'], 'Windows')
                self.assertEqual(result.report['environment']['python_version'], list(sys.version_info[:3]))
                self.assertEqual(self.row()['intents'], 1)
                self.client.force_login(self.users[Role.ADMIN])
                for output in OutputArtifact.objects.filter(attempt=attempt):
                    response = self.client.get(f'/api/v1/outputs/{output.pk}')
                    raw = b''.join(response.streaming_content) if response.streaming else response.content
                    self.assertEqual(hashlib.sha256(raw).hexdigest(), output.sha256)
                    self.assertNotIn(str(self.target).encode(), raw)
                self.assert_clean()
                self.record_proof(f'actual-{size}-bytes', attempt)

    def test_lost_result_and_release_replies_replay_without_another_launch(self):
        for endpoint in ('native-result', 'native-release'):
            with self.subTest(endpoint=endpoint):
                _, attempt = self.prepare_job(key=endpoint)
                original = Transport.post
                lost = []

                def drop_reply(transport, path, *args, **kwargs):
                    response = original(transport, path, *args, **kwargs)
                    if path.endswith('/' + endpoint) and not lost:
                        lost.append(True)
                        raise AgentError('Injected loss after real backend commit.')
                    return response

                with patch.object(Transport, 'post', drop_reply), self.assertRaises(AgentError):
                    self.agent_once()
                self.assertEqual(ExecutionResult.objects.filter(attempt=attempt).count(), 1)
                self.assertEqual(self.row()['intents'], 1)
                reply = self.agent_once()
                self.assertTrue(reply['leases_released'])
                self.assertEqual(self.row()['intents'], 1)
                self.assertEqual(OutputArtifact.objects.filter(attempt=attempt).count(), 3)
                self.assertEqual(NativeRelease.objects.filter(attempt=attempt).count(), 1)
                self.assert_clean()
                self.record_proof('lost-real-' + endpoint + '-reply', attempt)

    def test_actual_child_cooperative_cancellation_confirms_process_and_cleanup(self):
        job, attempt = self.prepare_job(16 * 1048576)
        original = Transport.post
        controls = []

        def cancel_after_spawn(transport, path, *args, **kwargs):
            if path.endswith('/native-control'):
                controls.append(True)
                if len(controls) == 2:
                    request_cancel(Actor(self.users[Role.OPERATOR].pk), job.pk)
            return original(transport, path, *args, **kwargs)

        with patch.object(Transport, 'post', cancel_after_spawn):
            reply = self.agent_once()
        self.assertEqual(reply['outcome'], 'CANCELLED')
        self.assertTrue(reply['leases_released'])
        self.assertEqual(self.row()['intents'], 1)
        self.assertEqual(ExecutionResult.objects.get(attempt=attempt).report['runner']['process_basis'], 'WINDOWS_JOB_EMPTY')
        self.assert_clean()
        self.record_proof('actual-contained-child-cancellation', attempt)

    def test_missing_directory_then_restoration_preserves_result_and_prevents_relaunch(self):
        _, attempt = self.prepare_job()
        original = Transport.post
        detached = self.root / 'temporarily-detached-storage'
        moved = []
        self.assertTrue(self.target.resolve().is_relative_to(self.root.resolve()))
        self.assertTrue(detached.resolve().is_relative_to(self.root.resolve()))

        def disappear_after_result(transport, path, *args, **kwargs):
            response = original(transport, path, *args, **kwargs)
            if path.endswith('/native-result') and not moved:
                self.target.rename(detached)
                moved.append(True)
            return response

        try:
            with patch.object(Transport, 'post', disappear_after_result), self.assertRaises(AgentError):
                self.agent_once()
            self.assertEqual(Lease.objects.filter(attempt=attempt, released_at=None).count(), 4)
            sha = ExecutionResult.objects.get(attempt=attempt).completion_sha256
        finally:
            if detached.exists():
                detached.rename(self.target)
        reply = self.agent_once()
        self.assertTrue(reply['leases_released'])
        self.assertEqual(ExecutionResult.objects.get(attempt=attempt).completion_sha256, sha)
        self.assertEqual(self.row()['intents'], 1)
        self.assertEqual(StorageDirectory.objects.count(), 1)
        self.assert_clean()
        self.record_proof('actual-directory-disappearance-restoration-not-hardware-unplug', attempt)

    def test_real_controller_death_before_completion_restart_quarantines_without_relaunch(self):
        _, attempt = self.prepare_job(16 * 1048576)
        original = native.receiver

        def hold_running_control(agent_id, raw, payload, **kwargs):
            result = original(agent_id, raw, payload, **kwargs)
            if 'acknowledge' in payload:
                row = self.row()
                if row and row['state'] == 'RUNNING':
                    time.sleep(2)
            return result

        tree = WindowsTree(Limits(cpu_seconds=30, memory_mb=512, processes=4).validate())
        with (self.root / 'controller-out.log').open('wb') as out, (self.root / 'controller-err.log').open('wb') as err:
            try:
                with patch.object(native, 'receiver', hold_running_control):
                    process = subprocess.Popen([sys.executable, '-I', str(settings.BASE_DIR.parent / 'scripts/native_storage_agent.py'),
                        '--directory', str(self.target), '--state-file', str(self.state), '--journal-root', str(self.ledger),
                        '--registration-id', str(self.registration.pk)], stdout=out, stderr=err, **tree.spawn_options())
                    tree.attach(process); tree.resume(process)
                    deadline = time.monotonic() + 15
                    while time.monotonic() < deadline:
                        row = self.row()
                        if row and row['state'] == 'RUNNING':
                            break
                        if process.poll() is not None:
                            self.fail('Controller exited before the recorded launch boundary.')
                        time.sleep(.01)
                    self.assertEqual(self.row()['state'], 'RUNNING')
                    tree.stop(); process.wait(timeout=5)
                    self.assertTrue(tree.wait_empty())
            finally:
                tree.close()
        reply = self.agent_once()
        self.assertEqual(reply['outcome'], 'ERROR')
        self.assertFalse(reply['leases_released'])
        self.assertEqual(self.row()['intents'], 1)
        result = ExecutionResult.objects.get(attempt=attempt)
        self.assertFalse(result.termination_confirmed)
        self.assertEqual(result.cleanup_status, 'UNKNOWN')
        self.assertEqual(Lease.objects.filter(attempt=attempt, released_at=None).count(), 4)
        self.assertIsNone(native.schedule_once())
        self.record_proof('actual-controller-death-restart-retained-quarantine', attempt)
