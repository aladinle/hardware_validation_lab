"""PostgreSQL network policy/ownership fixtures; no actual network execution in these tests."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import timedelta
import hashlib
import json
from io import StringIO
from pathlib import Path
import tempfile
from threading import Barrier
from unittest import skipUnless
import uuid
from django.db import connection, close_old_connections, DatabaseError, transaction
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from scripts import network_protocol as protocol
from . import native_dispatch as native, native_network as network, network_api
from .test_storage_directories import DirectoryFixture
from .models import (Attempt, Batch, DeviceGrant, ExecutionResult, Job, Lease, NetworkEndpoint, NetworkPolicy,
    NetworkReadiness, Role, ServicePrincipal, TestGrant)
from .submissions import Actor, approval, Rejected, rotate_token


class NetworkFixture(DirectoryFixture):
    @classmethod
    def prepare_network(cls):
        cls.prepare()
        cls.device.capabilities = ['loopback_http']
        cls.device.save(update_fields=['capabilities'])
        cls.selected = {'schema_version': 1, 'endpoint_id': 'isolated-health', 'host': '127.0.0.1', 'port': 8765,
            'path': '/health/', 'expected_status': 200, 'expected_sha256': hashlib.sha256(b'healthy').hexdigest(),
            'requests': 1, 'timeout_seconds': 5, 'response_limit_bytes': 4096}
        cls.registration, _ = network.register(Actor(cls.users[Role.ADMIN].pk), cls.project.pk,
            {'name': 'Configured loopback fixture', 'device_id': str(cls.device.pk), 'agent_id': str(cls.agent.pk), 'configuration': cls.selected})
        network.approve_policy(Actor(cls.users[Role.ADMIN].pk), cls.project.pk, cls.registration.pk,
            {'enabled': True, 'runner_sha256': protocol.package_digest(), 'configuration_sha256': protocol.checksum(cls.selected)})
        cls.registration.refresh_from_db()
        cls.version = network.publish(Actor(cls.users[Role.ENGINEER].pk), cls.project.pk, cls.registration.pk, {'name': 'Native network fixture'})
        approval(Actor(cls.users[Role.ADMIN].pk), cls.project.pk, cls.version.pk, True)
        for member in cls.members.values():
            TestGrant.objects.create(membership=member, test=cls.version.definition, version=cls.version)
        cls.request_payload = {'version_id': str(cls.version.pk), 'queue_seconds': 300}

    def ready(self):
        payload = {'registration_id': str(self.registration.pk), 'policy_id': str(self.registration.readiness_policy_id),
            'readiness_id': str(uuid.uuid4()), 'configuration_sha256': protocol.checksum(self.selected),
            'runner_sha256': protocol.package_digest(), 'observed_at': timezone.now().isoformat(),
            'platform': 'Windows', 'python_version': [3, 11, 4]}
        return network.attest(self.agent.pk, self.credential['token'], payload), payload

    def bind(self):
        self.journal_id = str(uuid.uuid4())
        native.poll(self.agent.pk, self.credential['token'], {'schema_version': 2, 'journal_id': self.journal_id,
            'runner_sha256': protocol.package_digest(), 'platform': 'Windows'}, source=protocol.SOURCE)
        self.ready()

    def queued(self, key='network-fixture'):
        batch, _ = network.submit(Actor(self.users[Role.OPERATOR].pk), self.project.pk, str(self.registration.pk), key, self.request_payload)
        return batch.jobs.get()

    def allocated(self):
        self.bind()
        job = self.queued()
        execution = native.schedule_once(protocol.SOURCE)
        self.assertIsNotNone(execution)
        attempt = Attempt.objects.get(pk=execution)
        return job, attempt, {'execution_id': str(attempt.pk), 'epoch': attempt.epoch, 'claim_token': native.claim_token(attempt)}


@skipUnless(connection.vendor == 'postgresql', 'Native network ownership requires PostgreSQL.')
@override_settings(NATIVE_NETWORK_DISPATCH=True, NATIVE_STORAGE_DISPATCH=False)
class NativeNetworkTests(NetworkFixture, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.prepare_network()

    def setUp(self):
        self.client.force_login(self.users[Role.ADMIN])
        self.base = f'/api/v1/projects/{self.project.pk}/network-endpoints/{self.registration.pk}'

    def post(self, path, payload, client=None, **headers):
        return (client or self.client).post(path, json.dumps(payload), content_type='application/json', **headers)

    def test_roles_project_list_direct_and_cookie_agent_denial(self):
        for role in (Role.OPERATOR, Role.VIEWER, Role.ENGINEER):
            self.client.force_login(self.users[role])
            self.assertEqual(self.post(self.base + '/policy', {'enabled': False}).status_code, 403)
            self.assertEqual(self.client.get(self.base).status_code, 200)
        self.client.force_login(self.users[Role.VIEWER])
        self.assertEqual(self.post(self.base + '/requests', self.request_payload, HTTP_IDEMPOTENCY_KEY='viewer').status_code, 403)
        DeviceGrant.objects.filter(membership=self.members[Role.OPERATOR]).delete()
        self.client.force_login(self.users[Role.OPERATOR])
        self.assertEqual(self.client.get(self.base).status_code, 404)
        self.assertEqual(self.client.get(self.base.rsplit('/', 1)[0]).json()['endpoints'], [])
        foreign = self.base.replace(str(self.project.pk), str(self.other.pk))
        self.assertEqual(self.client.get(foreign).status_code, 404)
        self.assertEqual(self.post(f'/api/v1/agents/{self.agent.pk}/network-poll', {}).status_code, 401)

    def test_submit_replay_conflict_no_fake_inputs_and_new_target_rejected(self):
        job = self.queued()
        again, created = network.submit(Actor(self.users[Role.OPERATOR].pk), self.project.pk, str(self.registration.pk), 'network-fixture', self.request_payload)
        self.assertFalse(created)
        self.assertEqual(again.jobs.get().pk, job.pk)
        with self.assertRaises(Rejected):
            network.submit(Actor(self.users[Role.OPERATOR].pk), self.project.pk, str(self.registration.pk), 'network-fixture', {**self.request_payload, 'queue_seconds': 301})
        self.assertEqual((Batch.objects.count(), Job.objects.count(), Attempt.objects.count()), (1, 1, 0))
        self.assertIsNone(job.expected_id)
        self.assertEqual(job.snapshot['inputs'], {})
        self.assertEqual(job.parameters, self.selected)
        self.assertEqual(self.post(self.base + '/requests', {**self.request_payload, 'host': '8.8.8.8'}, HTTP_IDEMPOTENCY_KEY='changed-target').status_code, 400)

    def test_service_requires_owner_device_and_version_scopes(self):
        service = ServicePrincipal.objects.create(project=self.project, owner=self.users[Role.OPERATOR], name='Network CI fixture')
        raw, _ = rotate_token(Actor(self.users[Role.ADMIN].pk), self.project.pk, service.pk)
        headers = {'HTTP_AUTHORIZATION': 'Bearer ' + raw, 'HTTP_IDEMPOTENCY_KEY': 'network-ci'}
        self.assertEqual(self.post(self.base + '/requests', self.request_payload, **headers).status_code, 404)
        service.devices.add(self.device)
        self.assertEqual(self.post(self.base + '/requests', self.request_payload, **headers).status_code, 403)
        service.versions.add(self.version)
        self.assertEqual(self.post(self.base + '/requests', self.request_payload, **headers).status_code, 201)
        self.assertEqual(self.post(self.base + '/versions', {'name': 'CI cannot publish'}, **headers).status_code, 403)
        DeviceGrant.objects.filter(membership=self.members[Role.OPERATOR]).delete()
        self.assertEqual(self.post(self.base + '/requests', self.request_payload, **headers).status_code, 404)

    def test_portal_csrf_form_queue_and_cancel(self):
        browser = Client(enforce_csrf_checks=True)
        browser.force_login(self.users[Role.OPERATOR])
        page = reverse('network_endpoints', args=[self.project.pk])
        self.assertContains(browser.get(page), 'Queue a bounded network check')
        prefix = str(self.registration.pk)
        payload = {'action': 'request', 'registration_id': prefix, prefix + '-version_id': str(self.version.pk),
            prefix + '-queue_seconds': 300, prefix + '-idempotency_key': 'network-portal'}
        self.assertEqual(browser.post(page, payload).status_code, 403)
        payload['csrfmiddlewaretoken'] = browser.cookies['csrftoken'].value
        response = browser.post(page, payload)
        self.assertEqual(response.status_code, 302)
        self.assertContains(browser.get(response.url), 'Native loopback HTTP check')
        self.assertNotContains(browser.get(response.url), 'Reference header:')
        job = Job.objects.get()
        self.assertEqual(browser.post(reverse('cancel_job', args=[self.project.pk, job.pk]),
            {'csrfmiddlewaretoken': browser.cookies['csrftoken'].value}).status_code, 302)
        self.assertEqual(Job.objects.get().state, 'cancelled')
        self.assertEqual(Attempt.objects.count(), 0)

    def test_four_fenced_resources_claim_replay_and_cross_protocol_denial(self):
        _, attempt, identity = self.allocated()
        self.assertEqual(attempt.leases.count(), 4)
        packet = native.packet(attempt)
        self.assertEqual(packet['schema_version'], 3)
        self.assertEqual(protocol.execution_assignment(packet).journal_id, self.journal_id)
        self.assertEqual(network_api.claim(self.agent.pk, self.credential['token'], identity)['state'], 'running')
        network_api.claim(self.agent.pk, self.credential['token'], identity)
        self.assertEqual(attempt.events.count(), 1)
        with self.assertRaises(Rejected):
            native.claim(self.agent.pk, self.credential['token'], identity)  # Storage route must reject network claim.
        with self.assertRaises(Rejected):
            network_api.claim(self.agent.pk, self.credential['token'], {**identity, 'epoch': attempt.epoch + 1})

    def test_policy_revocation_stale_attestation_and_unknown_release_retain_leases(self):
        job, attempt, identity = self.allocated()
        network_api.claim(self.agent.pk, self.credential['token'], identity)
        network.approve_policy(Actor(self.users[Role.ADMIN].pk), self.project.pk, self.registration.pk, {'enabled': False})
        self.assertTrue(network_api.control(self.agent.pk, self.credential['token'], {**identity, 'acknowledge': False})['cancel_requested'])
        self.assertEqual(Attempt.objects.get(pk=attempt.pk).state, 'quarantined')
        value = protocol.completion(native.packet(attempt), protocol.error_report(native.packet(attempt)), 'UNCERTAIN')
        payload = {**identity, 'completion': value, 'completion_sha256': protocol.checksum(value)}
        self.assertTrue(network_api.finish(self.agent.pk, self.credential['token'], payload)['evidence_acknowledged'])
        self.assertTrue(network_api.finish(self.agent.pk, self.credential['token'], payload)['evidence_acknowledged'])
        self.assertEqual(ExecutionResult.objects.count(), 1)
        self.assertEqual(Lease.objects.filter(released_at=None).count(), 4)
        self.assertIsNone(native.schedule_once(protocol.SOURCE))
        with self.assertRaises(Rejected):
            network_api.release(self.agent.pk, self.credential['token'], {**identity, 'completion_sha256': protocol.checksum(value), 'readiness_id': str(uuid.uuid4())})
        from .native_evidence import administrator_release
        with self.assertRaises(Rejected) as rejected:
            administrator_release(Actor(self.users[Role.ADMIN].pk), job.pk, {'execution_id': str(attempt.pk),
                'completion_sha256': protocol.checksum(value), 'readiness_id': str(uuid.uuid4())})
        self.assertEqual(rejected.exception.code, 'NATIVE_RELEASE_UNSAFE')

    def test_post_result_configuration_attestation_barrier_and_exact_release_replay(self):
        _, attempt, identity = self.allocated()
        packet = native.packet(attempt)
        old_id = str(NetworkEndpoint.objects.get(pk=self.registration.pk).latest_readiness.readiness_id)
        # Truthful unstarted cancellation fixture; no evaluated network PASS is fabricated.
        value = protocol.completion(packet, protocol.error_report(packet, 'CANCELLED', 'COMPLETE'), 'NO_LAUNCH_INTENT')
        digest = protocol.checksum(value)
        network_api.finish(self.agent.pk, self.credential['token'], {**identity, 'completion': value, 'completion_sha256': digest})
        with self.assertRaises(Rejected):
            network_api.release(self.agent.pk, self.credential['token'], {**identity, 'completion_sha256': digest, 'readiness_id': old_id})
        fresh, _ = self.ready()
        reply = network_api.release(self.agent.pk, self.credential['token'], {**identity, 'completion_sha256': digest, 'readiness_id': fresh['readiness_id']})
        self.assertTrue(reply['leases_released'])
        self.assertTrue(network_api.release(self.agent.pk, self.credential['token'], {**identity, 'completion_sha256': digest, 'readiness_id': fresh['readiness_id']})['leases_released'])
        self.assertEqual(Lease.objects.filter(released_at=None).count(), 0)

    def test_readiness_replay_does_not_renew_freshness_and_default_disabled(self):
        receipt, payload = self.ready()
        self.assertTrue(network.attest(self.agent.pk, self.credential['token'], payload)['replayed'])
        self.assertEqual(NetworkReadiness.objects.count(), 1)
        self.bind()
        self.queued()
        with override_settings(NATIVE_NETWORK_DISPATCH=False):
            with self.assertRaises(Rejected):
                native.schedule_once(protocol.SOURCE)
        self.assertEqual(Attempt.objects.count(), 0)
        self.assertEqual(receipt['readiness_id'], payload['readiness_id'])

    def test_old_receipt_replay_does_not_refresh_and_new_stale_or_wrong_python_receipt_is_denied(self):
        receipt, payload = self.ready()
        from unittest.mock import patch
        with patch('lab.native_network.timezone.now', return_value=timezone.now() + timedelta(seconds=31)):
            self.assertTrue(network.attest(self.agent.pk, self.credential['token'], payload)['replayed'])
            with self.assertRaises(Rejected):
                network.attest(self.agent.pk, self.credential['token'], {**payload, 'readiness_id': str(uuid.uuid4())})
        with self.assertRaises(Rejected):
            network.attest(self.agent.pk, self.credential['token'], {**payload, 'readiness_id': str(uuid.uuid4()), 'python_version': [4, 0, 0]})
        self.assertEqual(NetworkReadiness.objects.count(), 1)
        self.assertEqual(str(NetworkEndpoint.objects.get(pk=self.registration.pk).latest_readiness.readiness_id), receipt['readiness_id'])

    def test_database_immutability_and_pointer_scope(self):
        receipt, _ = self.ready()
        for model, changes in ((NetworkEndpoint, {'configuration': {}}), (NetworkPolicy, {'runner_sha256': 'a' * 64}),
                               (NetworkReadiness, {'received_at': timezone.now() - timedelta(days=1)})):
            with self.subTest(model=model), self.assertRaises(DatabaseError), transaction.atomic():
                model.objects.all().update(**changes)
        self.assertEqual(str(NetworkReadiness.objects.get().readiness_id), receipt['readiness_id'])
        job = self.queued()
        for snapshot in ({'native_network': {}}, {'native_network': {}, 'device_source': 'simulated'},
                         {'native_network': {}, 'native_storage': {}, 'device_source': 'actual'}):
            with self.subTest(snapshot=snapshot), self.assertRaises(DatabaseError), transaction.atomic():
                Job.objects.create(batch=job.batch, version=job.version, device=job.device, parameters={}, snapshot=snapshot,
                    queue_deadline=job.queue_deadline)

    def test_stale_attestation_blocks_allocation(self):
        self.bind()
        self.queued()
        with override_settings(NATIVE_NETWORK_DISPATCH=True):
            from unittest.mock import patch
            with patch('lab.native_network.timezone.now', return_value=timezone.now() + timedelta(seconds=31)):
                self.assertIsNone(native.schedule_once(protocol.SOURCE))
        self.assertEqual(Lease.objects.count(), 0)

    def test_local_bootstrap_is_scoped_private_idempotent_and_creates_no_execution_permission(self):
        with tempfile.TemporaryDirectory(prefix='network-bootstrap-', dir=settings.BASE_DIR.parent / '.local') as temporary:
            root = Path(temporary)
            config = root / 'endpoint.json'
            config.write_text(json.dumps(self.selected))
            options = {'project': str(self.project.pk), 'administrator': self.users[Role.ADMIN].email,
                'config': str(config), 'name': 'Local bootstrap review', 'output_directory': str(root / 'enrollment'),
                'confirm_local_endpoint': True, 'stdout': StringIO()}
            call_command('register_local_network', **options)
            metadata = json.loads((root / 'enrollment/registration.json').read_text())
            record = NetworkEndpoint.objects.get(pk=metadata['registration_id'])
            self.assertIsNone(record.readiness_policy_id)
            self.assertIsNone(record.agent.enrolled_at)
            self.assertFalse(DeviceGrant.objects.filter(device=record.device).exists())
            self.assertTrue((root / 'enrollment/enrollment.json').exists())
            before = NetworkEndpoint.objects.count()
            call_command('register_local_network', **options)
            self.assertEqual(NetworkEndpoint.objects.count(), before)
            self.assertEqual((Job.objects.count(), Attempt.objects.count(), Lease.objects.count()), (0, 0, 0))
            config.write_text(json.dumps({**self.selected, 'host': '8.8.8.8'}))
            with self.assertRaises(CommandError):
                call_command('register_local_network', **{**options, 'name': 'Forbidden remote', 'output_directory': str(root / 'denied')})
            self.assertFalse((root / 'denied').exists())
            config.write_text(json.dumps(self.selected))
            with self.assertRaises(CommandError):
                call_command('register_local_network', **{**options, 'name': 'x' * 81, 'output_directory': str(root / 'bad-name')})
            self.assertFalse((root / 'bad-name').exists())


@skipUnless(connection.vendor == 'postgresql', 'PostgreSQL allocator concurrency.')
@override_settings(NATIVE_NETWORK_DISPATCH=True)
class NativeNetworkConcurrencyTests(NetworkFixture, TransactionTestCase):
    def setUp(self):
        self.prepare_network()

    def test_two_allocators_create_one_attempt_and_four_leases(self):
        self.bind()
        self.queued()
        barrier = Barrier(2)

        def schedule():
            close_old_connections()
            try:
                barrier.wait(timeout=5)
                return native.schedule_once(protocol.SOURCE)
            finally:
                close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as pool:
            values = list(pool.map(lambda _: schedule(), range(2)))
        self.assertEqual(len([value for value in values if value]), 1)
        self.assertEqual((Attempt.objects.count(), Lease.objects.count()), (1, 4))
