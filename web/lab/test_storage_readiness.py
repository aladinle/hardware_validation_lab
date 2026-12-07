"""Read-only preconditions never bypass ownership, freshness or native approval."""
from datetime import timedelta
from unittest import skipUnless
from unittest.mock import patch
import uuid

from django.db import connection, DatabaseError, transaction
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone
from scripts.storage_readiness import adapter_digest, MIB, RESERVE_BYTES
from .models import (AgentCredential, AgentDevice, Artifact, Attempt, AuditEvent, Batch, Device, Job, Lease,
                     Resource, Role, ServicePrincipal, StorageReadiness, StorageReadinessPolicy, TestDefinition, TestVersion)
from .storage_directories import register_directory
from .storage_readiness import approve_policy, readiness_data
from .submissions import Actor, rotate_token
from . import test_storage_directories as directory_tests


class StorageReadinessTests(directory_tests.DirectoryFixture, TestCase):
    post = directory_tests.StorageDirectoryTests.post
    observe = directory_tests.StorageDirectoryTests.observe
    observation = directory_tests.StorageDirectoryTests.observation

    @classmethod
    def setUpTestData(cls):
        cls.prepare()
        cls.device.capabilities = ['directory_storage']
        cls.device.save(update_fields=['capabilities'])
        cls.registration, _ = register_directory(Actor(cls.users[Role.ADMIN].pk), cls.project.pk, cls.payload)

    def setUp(self):
        self.client.force_login(self.users[Role.ADMIN])
        self.detail = f'/api/v1/projects/{self.project.pk}/storage-directories/{self.registration.pk}'
        self.policy_url = self.detail + '/readiness-policy'
        self.agent_route = f'/api/v1/agents/{self.agent.pk}'
        self.policy_payload = {'enabled': True, 'adapter_sha256': adapter_digest(), 'max_size_bytes': MIB, 'timeout_seconds': 10}

    def approve(self):
        response = self.post(self.policy_url, self.policy_payload)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()['readiness']['policy']['id']

    def attest(self, payload, token=None):
        return self.post(self.agent_route + '/storage-readiness', payload,
                         HTTP_AUTHORIZATION='Bearer ' + (token or self.credential['token']))

    def packet(self, **changes):
        policy_id = self.approve()
        observation = self.observation()
        self.assertEqual(self.observe(observation).status_code, 200)
        return {'schema_version': 1, 'registration_id': str(self.registration.pk), 'policy_id': policy_id,
                'readiness_id': str(uuid.uuid4()), 'observation_id': observation['observation_id'],
                'adapter_sha256': adapter_digest(), 'platform': 'Windows', 'python_version': [3, 11, 4],
                'probe_status': 'OBSERVED', **changes}

    def state(self):
        return self.client.get(self.detail).json()['readiness']

    def test_default_blocks_and_approved_observation_never_enables_execution(self):
        self.assertIn('POLICY_REQUIRED', self.state()['reasons'])
        reply = self.attest(self.packet())
        self.assertEqual(reply.status_code, 200, reply.content)
        self.assertEqual(reply.json()['preflight_status'], 'PRECHECK_READY')
        self.assertIs(reply.json()['execution_available'], False)
        self.assertEqual(reply.json()['hardware_readiness'], 'NOT_EVALUATED')
        self.assertEqual((Job.objects.count(), Lease.objects.count()), (0, 0))

    def test_policy_requires_admin_csrf_and_actual_current_adapter(self):
        for role in (Role.ENGINEER, Role.OPERATOR, Role.VIEWER):
            self.client.force_login(self.users[role])
            self.assertEqual(self.post(self.policy_url, self.policy_payload).status_code, 403)
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.users[Role.ADMIN])
        self.assertEqual(self.post(self.policy_url, self.policy_payload, client).status_code, 403)
        client.get(reverse('storage_directories', args=[self.project.pk]))
        reply = self.post(self.policy_url, self.policy_payload, client, HTTP_X_CSRFTOKEN=client.cookies['csrftoken'].value)
        self.assertEqual(reply.status_code, 200)
        self.client.force_login(self.users[Role.ADMIN])
        self.assertEqual(self.post(self.policy_url, {**self.policy_payload, 'adapter_sha256': 'f' * 64}).status_code, 409)
        principal = ServicePrincipal.objects.create(project=self.project, owner=self.users[Role.OPERATOR], name='Preflight read scope')
        token, _ = rotate_token(Actor(self.users[Role.ADMIN].pk), self.project.pk, principal.pk)
        self.assertEqual(self.post(self.policy_url, self.policy_payload, HTTP_AUTHORIZATION='Bearer ' + token).status_code, 403)
        self.assertEqual(self.post(self.agent_route + '/storage-configuration', {'registration_id': str(self.registration.pk)},
                                   HTTP_AUTHORIZATION='Bearer ' + token).status_code, 401)
        foreign_url = self.policy_url.replace(str(self.project.pk), str(self.other.pk))
        self.assertEqual(self.post(foreign_url, self.policy_payload).status_code, 404)

    def test_policy_bounds_and_unknown_fields_rejected(self):
        for changes in ({'max_size_bytes': True}, {'max_size_bytes': 17 * MIB}, {'max_size_bytes': 4095},
                        {'timeout_seconds': 31}, {'timeout_seconds': 0}, {'timeout_seconds': 1.5},
                        {'path': 'D:/forbidden'}, {'enabled': 'true'}):
            self.assertEqual(self.post(self.policy_url, {**self.policy_payload, **changes}).status_code, 400)
        self.assertEqual(StorageReadinessPolicy.objects.count(), 0)

    def test_policy_replay_and_reapproval_require_new_evidence(self):
        packet = self.packet()
        self.assertEqual(self.attest(packet).status_code, 200)
        self.assertEqual(self.approve(), packet['policy_id'])
        self.assertEqual(StorageReadinessPolicy.objects.count(), 1)
        self.assertEqual(AuditEvent.objects.filter(action='storage.policy_approved').count(), 1)
        self.assertEqual(self.post(self.policy_url, {'enabled': False}).status_code, 200)
        self.assertEqual(self.attest(packet).status_code, 409)
        self.assertNotEqual(self.approve(), packet['policy_id'])
        self.assertIn('PREFLIGHT_REQUIRED', self.state()['reasons'])
        self.assertEqual(self.attest(packet).status_code, 409)

    def test_replay_keeps_original_receipt_and_never_refreshes_freshness(self):
        packet = self.packet()
        self.assertEqual(self.attest(packet).status_code, 200)
        received = StorageReadiness.objects.get().received_at
        later = timezone.now() + timedelta(seconds=31)
        with patch('lab.storage_readiness.timezone.now', return_value=later):
            reply = self.attest(packet)
        self.assertTrue(reply.json()['replayed'])
        self.assertIn('OBSERVATION_STALE', reply.json()['reasons'])
        self.assertEqual(StorageReadiness.objects.get().received_at, received)
        self.assertEqual(self.attest({**packet, 'platform': 'Linux'}).status_code, 409)
        self.assertEqual(StorageReadiness.objects.count(), 1)

    def test_new_observation_invalidates_prior_preflight_and_old_nonce_cannot_restore_it(self):
        packet = self.packet()
        self.assertEqual(self.attest(packet).status_code, 200)
        self.assertEqual(self.observe(self.observation()).status_code, 200)
        self.assertIn('OBSERVATION_CHANGED', self.state()['reasons'])
        self.assertTrue(self.attest(packet).json()['replayed'])
        self.assertIn('OBSERVATION_CHANGED', self.state()['reasons'])
        self.assertEqual(self.attest({**packet, 'readiness_id': str(uuid.uuid4())}).status_code, 409)

    def test_mismatch_low_space_and_platform_are_blocked(self):
        for changes, reason in (({'marker_sha256': 'd' * 64}, 'IDENTITY_MISMATCH'),
                                ({'available_bytes': RESERVE_BYTES + MIB - 1}, 'INSUFFICIENT_SPACE'),
                                ({'observed_at': (timezone.now() - timedelta(minutes=1)).isoformat()}, 'OBSERVATION_STALE'),
                                ({'observed_at': (timezone.now() + timedelta(minutes=1)).isoformat()}, 'OBSERVATION_STALE')):
            packet = self.packet()
            observation = self.observation(**changes)
            self.assertEqual(self.observe(observation).status_code, 200)
            packet.update(observation_id=observation['observation_id'])
            self.assertIn(reason, self.attest(packet).json()['reasons'])
        packet = self.packet(platform='Linux')
        self.assertIn('PLATFORM_UNSUPPORTED', self.attest(packet).json()['reasons'])

    def test_rotated_or_expired_credential_invalidates_preflight(self):
        packet = self.packet()
        self.assertEqual(self.attest(packet).status_code, 200)
        AgentCredential.objects.filter(agent=self.agent).update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertIn('CREDENTIAL_UNAVAILABLE', self.state()['reasons'])
        self.assertEqual(self.attest(packet).status_code, 401)

    def test_disable_and_scope_revocation_invalidate_prior_preflight(self):
        packet = self.packet()
        self.assertEqual(self.attest(packet).status_code, 200)
        AgentDevice.objects.filter(agent=self.agent, device=self.device).update(active=False)
        self.assertIn('AGENT_UNAVAILABLE', self.state()['reasons'])
        self.assertIn(self.attest(packet).status_code, (403, 404))
        AgentDevice.objects.filter(agent=self.agent, device=self.device).update(active=True)
        self.assertEqual(self.post(self.detail, {'enabled': False}).status_code, 200)
        self.assertEqual(self.post(self.detail, {'enabled': True}).status_code, 200)
        self.assertIn('PREFLIGHT_REQUIRED', self.state()['reasons'])
        self.assertTrue(self.attest(packet).json()['replayed'])
        self.assertIn('PREFLIGHT_REQUIRED', self.state()['reasons'])

    def test_failed_probe_blocks_without_fabricated_observation(self):
        packet = self.packet()
        self.assertEqual(self.attest(packet).status_code, 200)
        packet.update(readiness_id=str(uuid.uuid4()), observation_id=None, probe_status='ERROR')
        reply = self.attest(packet)
        self.assertEqual(reply.status_code, 200, reply.content)
        self.assertIn('LOCAL_PROBE_FAILED', reply.json()['reasons'])
        self.assertEqual(self.registration.observations.count(), 1)
        self.assertEqual(self.registration.readiness_reports.count(), 2)

    def test_adapter_change_blocks_without_silent_approval(self):
        packet = self.packet()
        self.assertEqual(self.attest(packet).status_code, 200)
        with patch('lab.storage_readiness.adapter_digest', return_value='f' * 64):
            self.assertIn('ADAPTER_CHANGED', self.state()['reasons'])
            self.assertEqual(self.attest(packet).status_code, 409)
        self.assertEqual(StorageReadinessPolicy.objects.count(), 1)

    def test_configuration_and_evidence_use_separate_native_authority(self):
        self.approve()
        self.assertEqual(self.post(self.agent_route + '/storage-configuration', {'registration_id': str(self.registration.pk)}).status_code, 401)
        config = self.post(self.agent_route + '/storage-configuration', {'registration_id': str(self.registration.pk)},
                           HTTP_AUTHORIZATION='Bearer ' + self.credential['token'])
        self.assertEqual(config.status_code, 200)
        self.assertFalse(config.json()['execution_available'])
        foreign = self.post(self.agent_route + '/storage-configuration', {'registration_id': str(uuid.uuid4())},
                            HTTP_AUTHORIZATION='Bearer ' + self.credential['token'])
        self.assertEqual(foreign.status_code, 404)
        packet = self.packet()
        self.assertEqual(self.post(self.agent_route + '/storage-readiness', packet).status_code, 401)
        for changes in ({'python_version': [True, 11, 4]}, {'observation_id': None}, {'path': 'D:/forbidden'}):
            self.assertEqual(self.attest({**packet, **changes}).status_code, 400)

    def test_portal_approval_has_csrf_and_shows_current_preconditions(self):
        page = reverse('storage_directories', args=[self.project.pk])
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.users[Role.ADMIN])
        client.get(page)
        response = client.post(page, {'action': 'approve_readiness', 'registration_id': str(self.registration.pk),
            'adapter_sha256': adapter_digest(), 'csrfmiddlewaretoken': client.cookies['csrftoken'].value})
        self.assertEqual(response.status_code, 302)
        self.assertContains(client.get(page), 'PREFLIGHT_REQUIRED')
        self.assertEqual(self.attest(self.packet()).status_code, 200)
        self.assertContains(client.get(page), 'PRECHECK_READY')

    def test_held_expired_lease_and_quarantine_are_never_released_by_preflight(self):
        packet = self.packet()
        self.assertEqual(self.attest(packet).status_code, 200)
        resource = self.registration.resource
        Resource.objects.filter(pk=resource.pk).update(quarantined=True)
        self.assertIn('RESOURCE_QUARANTINED', self.state()['reasons'])
        Resource.objects.filter(pk=resource.pk).update(quarantined=False)
        # SQL-only ownership fixture: no workload, fabricated result or hardware run.
        user = self.users[Role.ADMIN]
        definition = TestDefinition.objects.create(project=self.project, name='Lease fixture only', created_by=user)
        version = TestVersion.objects.create(definition=definition, number=1, manifest={}, manifest_sha256='a' * 64, created_by=user)
        artifact = Artifact.objects.create(project=self.project, owner=user, name='Unused fixture', sha256='a' * 64, size=0)
        batch = Batch.objects.create(project=self.project, requester=user, requester_key='test', idempotency_key='test', request_sha256='a' * 64)
        job = Job.objects.create(batch=batch, device=self.device, version=version, expected=artifact, actual=artifact,
                                 parameters={}, snapshot={}, queue_deadline=timezone.now())
        attempt = Attempt.objects.create(job=job, agent=self.agent, epoch=1, state='quarantined', assignment={},
                                         claim_digest='a' * 64, deadline=timezone.now())
        lease = Lease.objects.create(resource=resource, attempt=attempt, epoch=1, expires_at=timezone.now() - timedelta(days=1))
        self.assertIn('RESOURCE_HELD', self.state()['reasons'])
        self.assertIn('RESOURCE_HELD', self.attest(packet).json()['reasons'])
        lease.refresh_from_db()
        self.assertIsNone(lease.released_at)

    @skipUnless(connection.vendor == 'postgresql', 'Immutable SQL guards require PostgreSQL.')
    def test_postgres_freezes_policy_and_evidence_and_rejects_foreign_pointers(self):
        self.assertEqual(self.attest(self.packet()).status_code, 200)
        other_device = Device.objects.create(project=self.project, name='Second identity', source='actual')
        AgentDevice.objects.create(agent=self.agent, device=other_device, active=True)
        other, _ = register_directory(Actor(self.users[Role.ADMIN].pk), self.project.pk, {
            **self.payload, 'name': 'Second directory', 'device_id': str(other_device.pk), 'directory_key': 'e' * 64,
        })
        self.assertEqual(other.resource_id, self.registration.resource_id)
        self.registration.refresh_from_db()
        for mutation in (
            lambda: StorageReadinessPolicy.objects.update(max_size_bytes=17 * MIB),
            lambda: StorageReadiness.objects.update(data={}),
            lambda: type(other).objects.filter(pk=other.pk).update(readiness_policy_id=self.registration.readiness_policy_id),
            lambda: type(other).objects.filter(pk=other.pk).update(latest_readiness_id=self.registration.latest_readiness_id),
        ):
            with self.assertRaises(DatabaseError), transaction.atomic():
                mutation()
        with transaction.atomic():
            other = approve_policy(Actor(self.users[Role.ADMIN].pk), self.project.pk, other.pk, self.policy_payload)
        self.assertIn('PREFLIGHT_REQUIRED', readiness_data(other)['reasons'])
