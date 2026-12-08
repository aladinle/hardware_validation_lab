"""SQL/protocol fixtures only: no native journal, process or storage IO is launched."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import timedelta
from io import StringIO
from pathlib import Path
import tempfile
from threading import Barrier
from unittest import skipUnless
from unittest.mock import patch
import uuid

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import close_old_connections, connection, connections
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from contracts.v1 import ContractError
from scripts.storage_protocol import executable_manifest, execution_assignment, package_digest
from scripts.storage_readiness import adapter_digest
from . import native_dispatch as native
from . import test_native_storage as requests
from . import test_storage_directories as directories
from .agent_services import create_agent, enroll
from .models import (Attempt, AuditEvent, Cancellation, Device, DeviceGrant, Job, Lease,
                     Resource, Role, ServicePrincipal, TestGrant, TestVersion)
from .native_storage import submit
from .simulation import request_cancel
from .storage_directories import observe_directory, register_directory
from .storage_readiness import approve_policy, attest
from .submissions import Actor, approval, checksum, Rejected, rotate_token


class AllocationFixture(requests.NativeFixture):
    @classmethod
    def initialize_allocation(cls):
        cls.initialize()
        cls.preview = cls.version
        content = executable_manifest(adapter_digest(), package_digest())
        # Explicit executable-version metadata exists only inside this isolated
        # test database. Production publication still makes non-executable v0.1.
        cls.version = TestVersion.objects.create(definition=cls.preview.definition, number=2, manifest=content,
            manifest_sha256=checksum(content), created_by=cls.users[Role.ENGINEER])
        for member in cls.members.values():
            TestGrant.objects.create(membership=member, version=cls.version, test=cls.version.definition)
        approval(Actor(cls.users[Role.ADMIN].pk), cls.project.pk, cls.version.pk, True)
        cls.request_payload['version_id'] = str(cls.version.pk)
        cls.registration.refresh_from_db()

    def ready_directory(self, registration=None, credential=None):
        registration = registration or self.registration
        credential = credential or self.credential
        observed = {'schema_version': 1, 'registration_id': str(registration.pk), 'observation_id': str(uuid.uuid4()),
            'observed_at': timezone.now().isoformat(), 'volume_id': registration.volume_id,
            'directory_key': registration.directory_key, 'marker_sha256': registration.marker_sha256,
            'total_bytes': 1000000000, 'available_bytes': 800000000}
        observe_directory(registration.agent_id, credential['token'], observed)
        attest(registration.agent_id, credential['token'], {'schema_version': 1, 'registration_id': str(registration.pk),
            'observation_id': observed['observation_id'], 'policy_id': str(registration.readiness_policy_id),
            'readiness_id': str(uuid.uuid4()), 'adapter_sha256': adapter_digest(), 'platform': 'Windows',
            'python_version': [3, 11, 4], 'probe_status': 'OBSERVED'})

    def queue_job(self, key='native-allocation', registration=None):
        batch, _ = submit(Actor(self.users[Role.OPERATOR].pk), self.project.pk,
            str((registration or self.registration).pk), key, self.request_payload)
        return batch.jobs.get()

    def poll_payload(self, journal=None):
        return {'schema_version': 2, 'journal_id': str(journal or self.journal_id), 'runner_sha256': package_digest(), 'platform': 'Windows'}

    def bind(self):
        self.journal_id = uuid.uuid4()
        reply = native.poll(self.agent.pk, self.credential['token'], self.poll_payload())
        self.assertIsNone(reply['assignment'])
        self.ready_directory()

    def allocation(self):
        self.bind()
        job = self.queue_job()
        execution_id = native.schedule_once()
        self.assertIsNotNone(execution_id)
        attempt = Attempt.objects.get(pk=execution_id)
        identity = {'execution_id': str(attempt.pk), 'epoch': attempt.epoch, 'claim_token': native.claim_token(attempt)}
        return job, attempt, identity


@skipUnless(connection.vendor == 'postgresql', 'Native ownership requires PostgreSQL.')
@override_settings(NATIVE_STORAGE_DISPATCH=True)
class NativeDispatchTests(AllocationFixture, TestCase):
    post = directories.StorageDirectoryTests.post

    @classmethod
    def setUpTestData(cls):
        cls.initialize_allocation()

    def setUp(self):
        self.client.force_login(self.users[Role.ADMIN])
        self.route = f'/api/v1/agents/{self.agent.pk}'

    def api(self, action, payload, token=None):
        return self.post(self.route + '/native-' + action, payload,
                         HTTP_AUTHORIZATION='Bearer ' + (token or self.credential['token']))

    def test_default_gate_and_command_allocate_nothing(self):
        self.journal_id = uuid.uuid4()
        with override_settings(NATIVE_STORAGE_DISPATCH=False):
            self.assertEqual(self.api('poll', self.poll_payload()).status_code, 409)
            with self.assertRaises(Rejected):
                native.schedule_once()
            with self.assertRaises(CommandError):
                call_command('native_storage_scheduler', '--confirm-native', stdout=StringIO())
        self.assertEqual((Attempt.objects.count(), Lease.objects.count()), (0, 0))
        self.agent.refresh_from_db()
        self.assertIsNone(self.agent.journal_id)

    def test_atomic_allocation_redelivery_and_claim_replay_preserve_identity(self):
        job, attempt, identity = self.allocation()
        self.assertEqual(attempt.leases.count(), 4)
        self.assertNotIn('claim_token', attempt.assignment)
        first = self.api('poll', self.poll_payload())
        self.assertEqual(first.status_code, 200, first.content)
        packet = first.json()['assignment']
        parsed = execution_assignment(packet)
        self.assertEqual(parsed.journal_id, str(self.journal_id))
        self.assertEqual(parsed.request.execution_id, str(attempt.pk))
        self.assertEqual(parsed.request.run_id, str(job.run.pk))
        self.assertEqual(self.api('poll', self.poll_payload()).json()['assignment'], packet)
        for _ in range(2):
            claimed = self.api('claim', identity)
            self.assertEqual(claimed.status_code, 200, claimed.content)
            self.assertTrue(claimed.json()['launch_allowed'])
        self.assertEqual(AuditEvent.objects.filter(action='storage.claim_accepted').count(), 1)
        self.assertEqual((Attempt.objects.count(), Lease.objects.count()), (1, 4))
        self.assertFalse(hasattr(attempt, 'execution_result'))

    def test_preview_version_never_becomes_executable_on_enabling_gate(self):
        self.bind()
        approval(Actor(self.users[Role.ADMIN].pk), self.project.pk, self.preview.pk, True)
        preview_payload = {**self.request_payload, 'version_id': str(self.preview.pk)}
        batch, _ = submit(Actor(self.users[Role.OPERATOR].pk), self.project.pk, str(self.registration.pk), 'preview', preview_payload)
        self.assertIsNone(native.schedule_once())
        with self.assertRaises(ContractError):
            native.allocate(batch.jobs.get().pk, 1)
        self.assertEqual((Attempt.objects.count(), Lease.objects.count()), (0, 0))

    def test_stale_preflight_and_contact_cannot_reserve(self):
        self.bind()
        self.queue_job()
        later = timezone.now() + timedelta(seconds=31)
        with patch('lab.native_dispatch.timezone.now', return_value=later):
            # Refresh contact only; old observation must stay stale.
            self.assertEqual(self.api('poll', self.poll_payload()).status_code, 200)
            self.assertIsNone(native.schedule_once())
        self.assertEqual((Attempt.objects.count(), Lease.objects.count()), (0, 0))

    def test_partial_lease_write_rolls_back_every_fence_and_attempt(self):
        self.bind()
        job = self.queue_job()
        create = Lease.objects.create
        calls = []

        def fail_third(**kwargs):
            calls.append(kwargs)
            if len(calls) == 3:
                raise RuntimeError('Injected third-lease write failure')
            return create(**kwargs)

        with patch.object(Lease.objects, 'create', side_effect=fail_third), self.assertRaises(RuntimeError):
            native.allocate(job.pk, 1)
        self.assertEqual((Attempt.objects.count(), Lease.objects.count()), (0, 0))
        self.assertFalse(Resource.objects.exclude(fencing_epoch=0).exists())
        job.refresh_from_db()
        self.assertEqual(job.state, 'queued')

    def test_cookie_ci_wrong_fence_and_wrong_agent_are_denied(self):
        _, attempt, identity = self.allocation()
        self.assertEqual(self.post(self.route + '/native-claim', identity).status_code, 401)
        principal = ServicePrincipal.objects.create(project=self.project, owner=self.users[Role.OPERATOR], name='Not an agent')
        token, _ = rotate_token(Actor(self.users[Role.ADMIN].pk), self.project.pk, principal.pk)
        self.assertEqual(self.api('claim', identity, token=token).status_code, 401)
        for changes in ({'epoch': True}, {'epoch': attempt.epoch + 1}, {'claim_token': 'hvc_' + 'z' * 43}):
            self.assertEqual(self.api('claim', {**identity, **changes}).status_code, 409)
        self.assertEqual(self.api('claim', {**identity, 'directory': 'D:/escape'}).status_code, 400)
        foreign = self.post(f'/api/v1/agents/{uuid.uuid4()}/native-claim', identity, HTTP_AUTHORIZATION='Bearer ' + self.credential['token'])
        self.assertEqual(foreign.status_code, 401)
        self.assertEqual(attempt.leases.filter(released_at=None).count(), 4)

    def test_journal_or_package_cannot_be_replaced(self):
        _, attempt, identity = self.allocation()
        self.assertEqual(self.api('poll', self.poll_payload(uuid.uuid4())).status_code, 409)
        self.assertEqual(self.api('poll', {**self.poll_payload(), 'runner_sha256': 'e' * 64}).status_code, 409)
        self.agent.refresh_from_db()
        self.assertEqual(str(self.agent.journal_id), str(self.journal_id))
        self.assertEqual(self.api('claim', identity).status_code, 200)
        self.assertEqual(attempt.leases.filter(released_at=None).count(), 4)

    def test_claim_receipt_survives_quarantine_for_missing_ledger_detection(self):
        _, _, identity = self.allocation()
        self.assertTrue(self.api('claim', identity).json()['launch_allowed'])
        later = timezone.now() + timedelta(seconds=31)
        with patch('lab.native_dispatch.timezone.now', return_value=later):
            reply = self.api('poll', self.poll_payload())
        self.assertIsNone(reply.json()['assignment'])
        self.assertTrue(reply.json()['ever_claimed'])
        self.assertEqual(reply.json()['reconciliation']['execution_id'], identity['execution_id'])

    def test_unclaimed_cancellation_can_be_reconciled_without_execution(self):
        job, _, identity = self.allocation()
        request_cancel(Actor(self.users[Role.OPERATOR].pk), job.pk)
        reply = self.api('poll', self.poll_payload())
        self.assertIsNone(reply.json()['assignment'])
        self.assertFalse(reply.json()['ever_claimed'])
        self.assertEqual(reply.json()['reconciliation']['execution_id'], identity['execution_id'])

    def test_revoked_requester_stops_claim_and_commits_quarantine(self):
        job, attempt, identity = self.allocation()
        TestGrant.objects.filter(membership=self.members[Role.OPERATOR], version=self.version).delete()
        reply = self.api('claim', identity)
        self.assertEqual(reply.status_code, 200, reply.content)
        self.assertFalse(reply.json()['launch_allowed'])
        self.assertTrue(reply.json()['cancel_requested'])
        attempt.refresh_from_db()
        self.assertEqual(attempt.state, 'quarantined')
        self.assertEqual(attempt.leases.filter(released_at=None).count(), 4)
        self.assertIsNone(self.api('poll', self.poll_payload()).json()['assignment'])

    def test_cancel_ack_is_not_termination_or_release(self):
        job, attempt, identity = self.allocation()
        self.assertTrue(self.api('claim', identity).json()['launch_allowed'])
        request_cancel(Actor(self.users[Role.OPERATOR].pk), job.pk)
        reply = self.api('control', {**identity, 'acknowledge': True})
        self.assertEqual(reply.status_code, 200, reply.content)
        self.assertTrue(reply.json()['acknowledged'])
        self.assertFalse(reply.json()['termination_confirmed'])
        self.assertFalse(reply.json()['leases_released'])
        self.assertIsNone(Cancellation.objects.get(job=job).termination_confirmed_at)
        self.assertFalse(self.api('claim', identity).json()['launch_allowed'])
        self.assertEqual(attempt.leases.filter(released_at=None).count(), 4)

    def test_lease_or_contact_timeout_never_releases_or_resurrects(self):
        _, attempt, identity = self.allocation()
        later = timezone.now() + timedelta(seconds=91)
        with patch('lab.native_dispatch.timezone.now', return_value=later):
            reply = self.api('control', {**identity, 'acknowledge': True})
            self.assertEqual(reply.json()['state'], 'quarantined')
            self.assertFalse(reply.json()['termination_confirmed'])
            self.assertIsNone(self.api('poll', self.poll_payload()).json()['assignment'])
        self.assertEqual(attempt.leases.filter(released_at=None).count(), 4)
        self.assertIsNone(native.schedule_once())

    def test_resource_fence_change_cannot_clear_old_leases(self):
        _, attempt, identity = self.allocation()
        owned = attempt.leases.first().resource
        Resource.objects.filter(pk=owned.pk).update(fencing_epoch=attempt.epoch + 1)
        self.assertEqual(self.api('control', {**identity, 'acknowledge': False}).status_code, 409)
        self.assertEqual(attempt.leases.filter(released_at=None).count(), 4)

    def test_new_epoch_is_above_existing_native_and_simulator_fences(self):
        self.bind()
        Resource.objects.create(kind='shared', key='higher-fixture-fence', fencing_epoch=500)
        self.queue_job()
        execution_id = native.schedule_once()
        self.assertEqual(Attempt.objects.get(pk=execution_id).epoch, 501)

    def test_simulator_reservation_consumes_same_worker_capacity(self):
        from . import test_dispatch as simulated_tests
        from . import dispatch
        from .submissions import submit as submit_simulated

        self.bind()
        native_job = self.queue_job()

        class SimulatorFixture(simulated_tests.DispatchFixture):
            pass

        with tempfile.TemporaryDirectory() as storage:
            SimulatorFixture.storage = type('Storage', (), {'name': storage})()
            with override_settings(ARTIFACT_ROOT=Path(storage) / 'inputs', SIMULATOR_DISPATCH=True):
                SimulatorFixture.prepare_dispatch()
                sim = SimulatorFixture
                dispatch.poll(sim.agent.pk, sim.credential['token'], sim.poll_payload)
                batch, _ = submit_simulated(Actor(sim.operator.pk), 'sim-shared-capacity', sim.payload)
                execution_id = dispatch.schedule_once()
                self.assertIsNotNone(execution_id)
                self.assertEqual(Attempt.objects.get(pk=execution_id).job_id, batch.jobs.get().pk)
                self.assertIsNone(native.schedule_once())
        self.assertEqual(native_job.attempts.count(), 0)
        self.assertEqual(Lease.objects.filter(resource__kind='global', released_at=None).count(), 1)

    def test_policy_revocation_blocks_running_control_and_requests_stop(self):
        _, attempt, identity = self.allocation()
        self.assertTrue(self.api('claim', identity).json()['launch_allowed'])
        approve_policy(Actor(self.users[Role.ADMIN].pk), self.project.pk, self.registration.pk, {'enabled': False})
        reply = self.api('control', {**identity, 'acknowledge': True})
        self.assertEqual(reply.json()['state'], 'quarantined')
        self.assertTrue(reply.json()['cancel_requested'])
        self.assertEqual(attempt.leases.filter(released_at=None).count(), 4)

    @override_settings(NATIVE_STORAGE_WORKER_SLOTS=2)
    def test_two_native_agents_on_one_volume_cannot_overlap(self):
        self.allocation()
        device = Device.objects.create(project=self.project, name='Second directory fixture', source='actual', capabilities=['directory_storage'])
        DeviceGrant.objects.create(membership=self.members[Role.OPERATOR], device=device)
        agent, invitation = create_agent(Actor(self.users[Role.ADMIN].pk), self.project.pk, 'Second native fixture', [str(device.pk)])
        credential = enroll(agent.pk, invitation['token'], {'schema_version': 1, 'agent_version': '0.2.0', 'platform': 'Windows', 'device_ids': invitation['device_ids']})
        registration, _ = register_directory(Actor(self.users[Role.ADMIN].pk), self.project.pk, {
            **self.payload, 'name': 'Second native fixture', 'device_id': str(device.pk), 'agent_id': str(agent.pk), 'directory_key': 'e' * 64})
        approve_policy(Actor(self.users[Role.ADMIN].pk), self.project.pk, registration.pk, {
            'enabled': True, 'adapter_sha256': adapter_digest(), 'max_size_bytes': 1048576, 'timeout_seconds': 10})
        registration.refresh_from_db()
        native.poll(agent.pk, credential['token'], self.poll_payload(uuid.uuid4()))
        self.ready_directory(registration, credential)
        job = self.queue_job('second-agent', registration)
        self.assertEqual(registration.resource_id, self.registration.resource_id)
        self.assertIsNone(native.schedule_once())
        self.assertEqual((Attempt.objects.count(), Lease.objects.count()), (1, 4))
        self.assertFalse(Lease.objects.filter(attempt__job=job).exists())


@skipUnless(connection.vendor == 'postgresql', 'Concurrent native ownership requires PostgreSQL.')
@override_settings(NATIVE_STORAGE_DISPATCH=True)
class NativeDispatchConcurrencyTests(AllocationFixture, TransactionTestCase):
    def setUp(self):
        self.initialize_allocation()

    def test_two_allocators_reserve_one_attempt_and_four_leases(self):
        self.bind()
        job = self.queue_job()
        barrier = Barrier(2)

        def allocate_once(_):
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                return native.schedule_once()
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            replies = list(pool.map(allocate_once, range(2)))
        self.assertEqual(len([reply for reply in replies if reply is not None]), 1)
        self.assertEqual(job.attempts.count(), 1)
        self.assertEqual(Lease.objects.filter(released_at=None).count(), 4)
