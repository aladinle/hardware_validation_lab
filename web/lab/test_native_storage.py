"""Native queue contracts use existing authority/history without fake CAN inputs."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import timedelta
from threading import Barrier
from unittest import skipUnless
from unittest.mock import patch

from django.db import close_old_connections, connection, connections, DatabaseError, transaction
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from scripts.storage_readiness import adapter_digest, MIB
from . import test_storage_directories as directories
from .models import (AgentDevice, Artifact, Attempt, AuditEvent, Batch, DeviceGrant, Job, Lease, Role, Run,
                     ServicePrincipal, TestApproval, TestGrant, TestVersion)
from .native_storage import publish, submit
from .storage_directories import register_directory
from .storage_readiness import approve_policy
from .submissions import Actor, approval, rotate_token


class NativeFixture(directories.DirectoryFixture):
    @classmethod
    def initialize(cls):
        cls.prepare()
        cls.device.capabilities = ['directory_storage']
        cls.device.save(update_fields=['capabilities'])
        cls.registration, _ = register_directory(Actor(cls.users[Role.ADMIN].pk), cls.project.pk, cls.payload)
        approve_policy(Actor(cls.users[Role.ADMIN].pk), cls.project.pk, cls.registration.pk, {
            'enabled': True, 'adapter_sha256': adapter_digest(), 'max_size_bytes': MIB, 'timeout_seconds': 10})
        cls.version = publish(Actor(cls.users[Role.ENGINEER].pk), cls.project.pk, cls.registration.pk, {'name': 'Native request test'})
        for member in cls.members.values():
            TestGrant.objects.create(membership=member, version=cls.version, test=cls.version.definition)
        cls.request_payload = {'version_id': str(cls.version.pk), 'parameters': {'size_bytes': MIB, 'timeout_seconds': 10}, 'queue_seconds': 300}


class NativeStorageTests(NativeFixture, TestCase):
    post = directories.StorageDirectoryTests.post

    @classmethod
    def setUpTestData(cls):
        cls.initialize()

    def setUp(self):
        self.client.force_login(self.users[Role.ADMIN])
        self.base = f'/api/v1/projects/{self.project.pk}/storage-directories/{self.registration.pk}'
        self.url = self.base + '/requests'

    def approve(self):
        approval(Actor(self.users[Role.ADMIN].pk), self.project.pk, self.version.pk, True)

    def queue(self, payload=None, key='native-test', **headers):
        return self.post(self.url, self.request_payload if payload is None else payload, HTTP_IDEMPOTENCY_KEY=key, **headers)

    def test_publication_is_real_immutable_metadata_with_separate_approval(self):
        self.assertEqual(self.version.manifest['source'], 'actual')
        self.assertEqual(self.version.manifest['input_roles'], [])
        self.assertFalse(self.version.manifest['execution_available'])
        self.assertEqual(TestApproval.objects.count(), 0)
        self.assertEqual(self.queue().status_code, 403)
        for role in (Role.OPERATOR, Role.VIEWER):
            self.client.force_login(self.users[role])
            self.assertEqual(self.post(self.base + '/versions', {'name': 'Unauthorized'}).status_code, 403)
        self.client.force_login(self.users[Role.ENGINEER])
        response = self.post(self.base + '/versions', {'name': 'Published by engineer'})
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(TestApproval.objects.count(), 0)
        self.assertEqual(AuditEvent.objects.filter(action='storage.version_published').count(), 2)

    def test_queue_replay_has_one_job_and_run_and_no_artifacts_attempts_or_leases(self):
        self.approve()
        self.client.force_login(self.users[Role.OPERATOR])
        self.assertEqual(self.queue().status_code, 201)
        self.assertEqual(self.queue().status_code, 200)
        self.assertEqual(self.queue({**self.request_payload, 'parameters': {'size_bytes': 4096, 'timeout_seconds': 10}}).status_code, 409)
        self.assertEqual((Job.objects.count(), Run.objects.count(), Batch.objects.count()), (1, 1, 1))
        self.assertEqual((Artifact.objects.count(), Attempt.objects.count(), Lease.objects.count()), (0, 0, 0))
        job = Job.objects.get()
        self.assertIsNone(job.expected_id)
        self.assertIsNone(job.actual_id)
        self.assertEqual(job.snapshot['native_storage']['registration_id'], str(self.registration.pk))
        self.assertEqual(job.dispatch_reason, 'NATIVE_DISPATCH_DISABLED')
        self.assertEqual(AuditEvent.objects.filter(action='storage.request_queued').count(), 1)

    def test_current_grants_approval_and_roles_are_rechecked_even_on_replay(self):
        self.approve()
        self.client.force_login(self.users[Role.VIEWER])
        self.assertEqual(self.queue().status_code, 403)
        self.client.force_login(self.users[Role.OPERATOR])
        self.assertEqual(self.queue().status_code, 201)
        TestGrant.objects.filter(membership=self.members[Role.OPERATOR]).delete()
        self.assertEqual(self.queue().status_code, 403)
        self.client.force_login(self.users[Role.ADMIN])
        DeviceGrant.objects.filter(membership=self.members[Role.ADMIN]).delete()
        self.assertEqual(self.queue().status_code, 403)

    def test_service_needs_current_owner_and_service_grants_and_cannot_publish(self):
        self.approve()
        principal = ServicePrincipal.objects.create(project=self.project, owner=self.users[Role.OPERATOR], name='Native request CI')
        token, _ = rotate_token(Actor(self.users[Role.ADMIN].pk), self.project.pk, principal.pk)
        headers = {'HTTP_AUTHORIZATION': 'Bearer ' + token}
        self.assertEqual(self.queue(**headers).status_code, 404)
        principal.devices.add(self.device)
        self.assertEqual(self.queue(**headers).status_code, 403)
        principal.versions.add(self.version)
        response = self.queue(**headers)
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(self.post(self.base + '/versions', {'name': 'CI cannot author'}, **headers).status_code, 403)
        DeviceGrant.objects.filter(membership=self.members[Role.OPERATOR]).delete()
        self.assertEqual(self.queue(**headers).status_code, 404)

    def test_bad_paths_artifacts_bounds_foreign_versions_and_policy_revocation_are_rejected(self):
        self.approve()
        for changes in ({'parameters': {'size_bytes': True, 'timeout_seconds': 10}}, {'queue_seconds': True},
                        {'queue_seconds': 29}, {'directory': 'D:/escape'}, {'expected_artifact_id': str(self.registration.pk)}):
            self.assertEqual(self.queue({**self.request_payload, **changes}).status_code, 400)
        self.assertEqual(self.queue({**self.request_payload, 'parameters': {'size_bytes': 2 * MIB, 'timeout_seconds': 10}}).status_code, 409)
        AgentDevice.objects.filter(agent=self.agent, device=self.device).update(active=False)
        self.assertEqual(self.queue().status_code, 409)
        AgentDevice.objects.filter(agent=self.agent, device=self.device).update(active=True)
        approve_policy(Actor(self.users[Role.ADMIN].pk), self.project.pk, self.registration.pk, {'enabled': False})
        self.assertEqual(self.queue().status_code, 409)
        self.assertEqual(Job.objects.count(), 0)

    def test_portal_csrf_queued_state_and_standard_cancellation(self):
        self.approve()
        browser = Client(enforce_csrf_checks=True)
        browser.force_login(self.users[Role.OPERATOR])
        self.assertEqual(self.post(self.url, self.request_payload, browser, HTTP_IDEMPOTENCY_KEY='csrf').status_code, 403)
        page = reverse('storage_directories', args=[self.project.pk])
        self.assertContains(browser.get(page), 'Create a pending storage request')
        prefix = str(self.registration.pk)
        response = browser.post(page, {'action': 'request_native', 'registration_id': prefix,
            prefix + '-version_id': str(self.version.pk), prefix + '-size_bytes': MIB, prefix + '-timeout_seconds': 10,
            prefix + '-queue_seconds': 300, prefix + '-idempotency_key': 'portal-native', 'csrfmiddlewaretoken': browser.cookies['csrftoken'].value})
        self.assertEqual(response.status_code, 302, response.content)
        job = Job.objects.get()
        self.assertContains(browser.get(response.url), 'Native storage request')
        self.assertNotContains(browser.get(response.url), 'Reference header:')
        cancel = browser.post(reverse('cancel_job', args=[self.project.pk, job.pk]), {'csrfmiddlewaretoken': browser.cookies['csrftoken'].value})
        self.assertEqual(cancel.status_code, 302)
        job.refresh_from_db()
        self.assertEqual(job.state, 'cancelled')
        self.assertEqual(Attempt.objects.count(), 0)

    @override_settings(NATIVE_STORAGE_DISPATCH=True)
    def test_enabled_portal_labels_dispatch_without_enabling_metadata_versions(self):
        page = reverse('storage_directories', args=[self.project.pk])
        self.assertContains(self.client.get(page), 'Native directory dispatch is enabled.')
        self.assertContains(self.client.get(page), 'Queue a bounded storage check')
        self.assertFalse(self.version.manifest['execution_available'])
        self.approve()
        self.assertEqual(self.queue().status_code, 201)
        self.assertEqual(Job.objects.get().dispatch_reason, 'NATIVE_DISPATCH_DISABLED')
        self.assertEqual(Attempt.objects.count(), 0)

    def test_simulator_scheduler_does_not_allocate_native_pending_requests(self):
        self.approve()
        self.assertEqual(self.queue().status_code, 201)
        from .dispatch import schedule_once
        with override_settings(SIMULATOR_DISPATCH=True):
            self.assertIsNone(schedule_once())
        self.assertEqual(Attempt.objects.count(), 0)
        self.assertEqual(Lease.objects.count(), 0)
        self.assertEqual(Job.objects.get().state, 'queued')
        with override_settings(SIMULATOR_DISPATCH=True), patch('lab.native_storage.timezone.now', return_value=timezone.now() + timedelta(seconds=301)):
            self.assertIsNone(schedule_once())
        self.assertEqual(Job.objects.get().state, 'expired')
        self.assertEqual(Attempt.objects.count(), 0)
        self.assertEqual(Lease.objects.count(), 0)
        self.assertEqual(AuditEvent.objects.filter(action='storage.request_expired').count(), 1)

    @skipUnless(connection.vendor == 'postgresql', 'SQL context and input guards require PostgreSQL.')
    def test_postgres_input_constraint_and_snapshot_freeze(self):
        self.approve()
        self.assertEqual(self.queue().status_code, 201)
        job = Job.objects.get()
        for snapshot in ({}, {'native_storage': {}}, {'native_storage': {}, 'device_source': 'simulated'}):
            with self.assertRaises(DatabaseError), transaction.atomic():
                Job.objects.create(batch=job.batch, version=job.version, device=job.device, parameters={}, snapshot=snapshot,
                                   queue_deadline=job.queue_deadline)
        with self.assertRaises(DatabaseError), transaction.atomic():
            Job.objects.filter(pk=job.pk).update(snapshot={})
        with self.assertRaises(DatabaseError), transaction.atomic():
            TestVersion.objects.filter(pk=self.version.pk).update(manifest={})


@skipUnless(connection.vendor == 'postgresql', 'Concurrency authority requires PostgreSQL.')
class NativeStorageConcurrencyTests(NativeFixture, TransactionTestCase):
    def setUp(self):
        self.initialize()
        approval(Actor(self.users[Role.ADMIN].pk), self.project.pk, self.version.pk, True)

    def test_two_connections_replay_one_durable_request(self):
        barrier = Barrier(2)

        def queue_once(_):
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                batch, created = submit(Actor(self.users[Role.OPERATOR].pk), self.project.pk, str(self.registration.pk), 'parallel-native', deepcopy(self.request_payload))
                return batch.pk, created
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            replies = list(pool.map(queue_once, range(2)))
        self.assertEqual(len({reply[0] for reply in replies}), 1)
        self.assertEqual(sum(reply[1] for reply in replies), 1)
        self.assertEqual((Batch.objects.count(), Job.objects.count(), Run.objects.count()), (1, 1, 1))
