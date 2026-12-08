"""Immutable native evidence/release protocol. SQL fixtures do not run storage IO."""
from copy import deepcopy
from datetime import timedelta
from unittest import skipUnless
import uuid
from unittest.mock import patch

from django.db import connection, DatabaseError, transaction
from django.test import TestCase, override_settings
from django.utils import timezone
from scripts.native_storage_agent import completion, error_report
from scripts.storage_protocol import canonical
import hashlib
from . import native_dispatch as native
from . import test_native_dispatch as allocation
from .models import ExecutionResult, Lease, NativeRelease, OutputArtifact, Role, TestGrant


@skipUnless(connection.vendor == 'postgresql', 'Native evidence authority requires PostgreSQL.')
@override_settings(NATIVE_STORAGE_DISPATCH=True)
class NativeEvidenceTests(allocation.AllocationFixture, TestCase):
    post = allocation.NativeDispatchTests.post
    api = allocation.NativeDispatchTests.api

    @classmethod
    def setUpTestData(cls):
        cls.initialize_allocation()

    def setUp(self):
        self.client.force_login(self.users[Role.ADMIN])
        self.route = f'/api/v1/agents/{self.agent.pk}'

    def finish_packet(self, uncertain=False):
        job, attempt, identity = self.allocation()
        packet = native.packet(attempt)
        report = error_report(packet) if uncertain else error_report(packet, 'CANCELLED', 'COMPLETE')
        value = completion(packet, report, 'UNCERTAIN' if uncertain else 'NO_LAUNCH_INTENT')
        payload = {**identity, 'completion': value, 'completion_sha256': hashlib.sha256(canonical(value)).hexdigest()}
        return job, attempt, payload

    def release_packet(self, attempt, payload):
        self.ready_directory()
        self.registration.refresh_from_db()
        return {key: payload[key] for key in ('execution_id', 'epoch', 'claim_token', 'completion_sha256')} | {
            'readiness_id': str(self.registration.latest_readiness.readiness_id)}

    def test_atomic_result_replay_downloads_and_conflict(self):
        job, attempt, payload = self.finish_packet()
        self.assertEqual(self.api('result', payload).status_code, 200)
        self.assertEqual(self.api('result', payload).status_code, 200)
        self.assertEqual((ExecutionResult.objects.count(), OutputArtifact.objects.count()), (1, 3))
        self.assertEqual(ExecutionResult.objects.get().report['environment']['platform'], 'Windows')
        self.assertEqual(attempt.leases.filter(released_at=None).count(), 4)
        for output in OutputArtifact.objects.all():
            response = self.client.get(f'/api/v1/outputs/{output.pk}')
            raw = b''.join(response.streaming_content) if response.streaming else response.content
            self.assertEqual(hashlib.sha256(raw).hexdigest(), output.sha256)
        changed = deepcopy(payload)
        changed['completion']['report']['reason'] = 'A conflicting retry'
        changed['completion_sha256'] = hashlib.sha256(canonical(changed['completion'])).hexdigest()
        self.assertEqual(self.api('result', changed).status_code, 409)
        self.assertEqual(ExecutionResult.objects.get().outcome, 'CANCELLED')

    def test_post_result_freshness_release_replay_and_sql_immutability(self):
        _, attempt, payload = self.finish_packet()
        self.assertEqual(self.api('result', payload).status_code, 200)
        self.registration.refresh_from_db()
        release = {key: payload[key] for key in ('execution_id', 'epoch', 'claim_token', 'completion_sha256')}
        self.assertEqual(self.api('release', {**release, 'readiness_id': str(self.registration.latest_readiness.readiness_id)}).status_code, 409)
        release = self.release_packet(attempt, payload)
        reply = self.api('release', release)
        self.assertEqual(reply.status_code, 200, reply.content)
        self.assertTrue(reply.json()['leases_released'])
        self.assertEqual(self.api('release', release).status_code, 200)
        self.assertEqual(self.api('result', payload).status_code, 200)
        self.assertEqual(NativeRelease.objects.count(), 1)
        self.assertEqual(Lease.objects.filter(released_at=None).count(), 0)
        for mutation in (lambda: NativeRelease.objects.update(proof={}), lambda: ExecutionResult.objects.update(outcome='PASS')):
            with self.assertRaises(DatabaseError), transaction.atomic():
                mutation()

    def test_uncertain_restart_completion_never_releases(self):
        _, attempt, payload = self.finish_packet(uncertain=True)
        reply = self.api('result', payload)
        self.assertEqual(reply.status_code, 200, reply.content)
        result = ExecutionResult.objects.get()
        self.assertFalse(result.termination_confirmed)
        self.assertTrue(result.quarantine_required)
        release = self.release_packet(attempt, payload)
        self.assertEqual(self.api('release', release).status_code, 409)
        self.assertEqual(Lease.objects.filter(released_at=None).count(), 4)

    def test_equal_clock_ticks_still_require_a_new_post_result_observation(self):
        tick = timezone.now() + timedelta(seconds=1)
        with patch('lab.native_evidence.timezone.now', return_value=tick):
            _, attempt, payload = self.finish_packet()
            self.assertEqual(self.api('result', payload).status_code, 200)
            self.registration.refresh_from_db()
            old = {key: payload[key] for key in ('execution_id', 'epoch', 'claim_token', 'completion_sha256')}
            old['readiness_id'] = str(self.registration.latest_readiness.readiness_id)
            self.assertEqual(self.api('release', old).status_code, 409)
            fresh = self.release_packet(attempt, payload)
            self.assertEqual(self.api('release', fresh).status_code, 200)

    def test_false_pass_paths_cookie_and_forged_stop_proof_are_rejected(self):
        _, _, payload = self.finish_packet()
        self.assertEqual(self.post(self.route + '/native-result', payload).status_code, 401)
        for changes in ({'outcome': 'PASS'}, {'termination_confirmed': True, 'process_basis': 'UNCERTAIN'},
                        {'directory': 'D:/forbidden'}):
            changed = deepcopy(payload)
            changed['completion'].update(changes)
            changed['completion_sha256'] = hashlib.sha256(canonical(changed['completion'])).hexdigest()
            self.assertEqual(self.api('result', changed).status_code, 400)
        self.assertEqual(ExecutionResult.objects.count(), 0)

    def test_revocation_requires_explicit_admin_reconciliation(self):
        job, attempt, payload = self.finish_packet()
        self.assertEqual(self.api('result', payload).status_code, 200)
        TestGrant.objects.filter(membership=self.members[Role.OPERATOR], version=self.version).delete()
        release = self.release_packet(attempt, payload)
        self.assertEqual(self.api('release', release).status_code, 403)
        admin_payload = {key: release[key] for key in ('execution_id', 'completion_sha256', 'readiness_id')}
        self.client.force_login(self.users[Role.VIEWER])
        self.assertEqual(self.post(f'/api/v1/jobs/{job.pk}/native-release', admin_payload).status_code, 403)
        self.client.force_login(self.users[Role.ADMIN])
        response = self.post(f'/api/v1/jobs/{job.pk}/native-release', admin_payload)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(response.json()['leases_released'])
