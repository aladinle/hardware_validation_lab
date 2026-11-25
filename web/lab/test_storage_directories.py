"""Directory registration permissions, native scope, replay and PostgreSQL evidence guards."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import timedelta
from io import StringIO
import json
from pathlib import Path
import tempfile
from threading import Barrier
from unittest import skipUnless
from unittest.mock import patch
import uuid

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import close_old_connections, connection, connections, DatabaseError, transaction
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone
from agent.transport import AgentError
from .agent_services import create_agent, enroll
from .models import (Agent, AuditEvent, Device, DeviceGrant, Job, Lease, Membership, Project, Resource, Role,
                     ServicePrincipal, StorageDirectory, StorageDirectoryObservation, User)
from .storage_directories import register_directory
from .submissions import Actor, rotate_token


class DirectoryFixture:
    @classmethod
    def prepare(cls):
        cls.project = Project.objects.create(name='Directory registration test')
        cls.other = Project.objects.create(name='Foreign directory project')
        cls.users, cls.members = {}, {}
        for role in Role.values:
            user = User.objects.create_user(username=role + '@storage.test', email=role + '@storage.test')
            cls.users[role] = user
            cls.members[role] = Membership.objects.create(project=cls.project, user=user, role=role)
        cls.device = Device.objects.create(project=cls.project, name='Actual directory catalog record', source='actual')
        cls.agent, ticket = create_agent(Actor(cls.users[Role.ADMIN].pk), cls.project.pk, 'Directory agent', [str(cls.device.pk)])
        cls.credential = enroll(cls.agent.pk, ticket['token'], {
            'schema_version': 1, 'agent_version': '0.2.0', 'platform': 'Windows', 'device_ids': ticket['device_ids'],
        })
        for role in Role.values:
            DeviceGrant.objects.create(membership=cls.members[role], device=cls.device)
        cls.payload = {'name': 'Approved directory identity', 'device_id': str(cls.device.pk), 'agent_id': str(cls.agent.pk),
                       'volume_id': 'win-volume-' + 'a' * 64, 'directory_key': 'b' * 64, 'marker_sha256': 'c' * 64}


class StorageDirectoryTests(DirectoryFixture, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.prepare()
        cls.registration, _ = register_directory(Actor(cls.users[Role.ADMIN].pk), cls.project.pk, cls.payload)

    def setUp(self):
        self.client.force_login(self.users[Role.ADMIN])
        self.list_url = f'/api/v1/projects/{self.project.pk}/storage-directories'
        self.detail_url = self.list_url + '/' + str(self.registration.pk)

    def post(self, path, payload, client=None, **headers):
        return (client or self.client).post(path, json.dumps(payload), content_type='application/json', **headers)

    def observation(self, **changes):
        return {'schema_version': 1, 'registration_id': str(self.registration.pk), 'observation_id': str(uuid.uuid4()),
                'observed_at': timezone.now().isoformat(), **{key: self.payload[key] for key in ('volume_id', 'directory_key', 'marker_sha256')},
                'total_bytes': 1000000000, 'available_bytes': 800000000, **changes}

    def observe(self, payload, token=None, agent=None):
        return self.post(f'/api/v1/agents/{(agent or self.agent).pk}/storage-observations', payload,
                         HTTP_AUTHORIZATION='Bearer ' + (token or self.credential['token']))

    def test_registration_replay_returns_same_identity_and_one_audit_event(self):
        from .portal_jobs import station_rows
        self.assertEqual(station_rows([self.device])[0]['label'], 'Directory registered · Readiness not evaluated')
        response = self.post(self.list_url, self.payload)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['id'], str(self.registration.pk))
        self.assertEqual(StorageDirectory.objects.count(), 1)
        self.assertEqual(AuditEvent.objects.filter(action='storage.directory_registered').count(), 1)
        self.assertEqual(self.post(self.list_url, {**self.payload, 'marker_sha256': 'd' * 64}).status_code, 409)
        self.assertEqual(Job.objects.count(), 0)
        self.assertEqual(Lease.objects.count(), 0)

    def test_nonadministrators_and_service_principals_cannot_register(self):
        for role in (Role.ENGINEER, Role.OPERATOR, Role.VIEWER):
            self.client.force_login(self.users[role])
            self.assertEqual(self.post(self.list_url, self.payload).status_code, 403)
        principal = ServicePrincipal.objects.create(project=self.project, owner=self.users[Role.OPERATOR], name='Scoped CI')
        token, _ = rotate_token(Actor(self.users[Role.ADMIN].pk), self.project.pk, principal.pk)
        self.assertEqual(self.post(self.list_url, self.payload, HTTP_AUTHORIZATION='Bearer ' + token).status_code, 403)
        self.assertEqual(self.observe(self.observation(), token=token).status_code, 401)

    def test_list_and_direct_access_follow_current_grants(self):
        self.client.force_login(self.users[Role.VIEWER])
        self.assertEqual(self.client.get(self.detail_url).status_code, 200)
        DeviceGrant.objects.filter(membership=self.members[Role.VIEWER], device=self.device).delete()
        self.assertEqual(self.client.get(self.list_url).json()['directories'], [])
        self.assertEqual(self.client.get(self.detail_url).status_code, 404)
        self.assertNotContains(self.client.get(reverse('storage_directories', args=[self.project.pk])), self.registration.name)
        self.client.force_login(self.users[Role.ADMIN])
        self.assertEqual(self.client.get(f'/api/v1/projects/{self.other.pk}/storage-directories/{self.registration.pk}').status_code, 404)

    def test_service_reads_need_both_service_scope_and_owner_grants(self):
        principal = ServicePrincipal.objects.create(project=self.project, owner=self.users[Role.OPERATOR], name='Directory reader')
        token, _ = rotate_token(Actor(self.users[Role.ADMIN].pk), self.project.pk, principal.pk)
        headers = {'HTTP_AUTHORIZATION': 'Bearer ' + token}
        self.assertEqual(self.client.get(self.detail_url, **headers).status_code, 404)
        principal.devices.add(self.device)
        self.assertEqual(self.client.get(self.detail_url, **headers).status_code, 200)
        DeviceGrant.objects.filter(membership=self.members[Role.OPERATOR], device=self.device).delete()
        self.assertEqual(self.client.get(self.detail_url, **headers).status_code, 404)

    def test_registration_rejects_foreign_binding_simulators_and_paths(self):
        simulated = Device.objects.create(project=self.project, name='Simulator', source='simulated')
        self.assertEqual(self.post(self.list_url, {**self.payload, 'device_id': str(simulated.pk)}).status_code, 404)
        foreign = Device.objects.create(project=self.other, name='Foreign actual', source='actual')
        self.assertEqual(self.post(self.list_url, {**self.payload, 'device_id': str(foreign.pk)}).status_code, 404)
        self.assertEqual(self.post(self.list_url, {**self.payload, 'directory': 'C:/arbitrary'}).status_code, 400)
        self.assertEqual(self.post(self.list_url, {**self.payload, 'directory_key': True}).status_code, 400)

    def test_observation_replay_does_not_refresh_or_duplicate_evidence(self):
        payload = self.observation()
        first = self.observe(payload)
        self.assertEqual(first.status_code, 200, first.content)
        self.assertTrue(first.json()['identity_matches'])
        self.registration.refresh_from_db()
        received = self.registration.latest_observation.received_at
        self.assertTrue(self.observe(payload).json()['replayed'])
        self.registration.refresh_from_db()
        self.assertEqual(self.registration.latest_observation.received_at, received)
        self.assertEqual(StorageDirectoryObservation.objects.count(), 1)
        self.assertEqual(self.observe({**payload, 'available_bytes': 2}).status_code, 409)
        report = self.client.get(self.detail_url).json()
        self.assertEqual(report['status'], 'OBSERVED')
        self.assertFalse(report['execution_available'])
        self.assertEqual(report['hardware_readiness'], 'NOT_EVALUATED')

    def test_mismatch_and_stale_or_invalid_observations(self):
        for changes in ({'available_bytes': True}, {'available_bytes': 2000000000}, {'ready': True},
                        {'observed_at': (timezone.now() - timedelta(hours=1)).isoformat()}):
            self.assertEqual(self.observe(self.observation(**changes)).status_code, 400)
        self.assertEqual(self.observe(self.observation(marker_sha256='d' * 64)).status_code, 200)
        self.assertEqual(self.client.get(self.detail_url).json()['status'], 'IDENTITY_MISMATCH')
        self.assertTrue(AuditEvent.objects.filter(action='storage.identity_mismatch').exists())

    def test_other_agent_cookies_and_revoked_credentials_cannot_attest(self):
        self.assertEqual(self.post(f'/api/v1/agents/{self.agent.pk}/storage-observations', self.observation()).status_code, 401)
        other_device = Device.objects.create(project=self.project, name='Other actual', source='actual')
        other_agent, ticket = create_agent(Actor(self.users[Role.ADMIN].pk), self.project.pk, 'Other agent', [str(other_device.pk)])
        other_credential = enroll(other_agent.pk, ticket['token'], {
            'schema_version': 1, 'agent_version': '0.2.0', 'platform': 'Windows', 'device_ids': ticket['device_ids'],
        })
        self.assertEqual(self.observe(self.observation(), token=other_credential['token'], agent=other_agent).status_code, 404)
        from .agent_services import manage_agent
        manage_agent(Actor(self.users[Role.ADMIN].pk), self.project.pk, self.agent.pk, 'rotate')
        self.assertEqual(self.observe(self.observation()).status_code, 401)

    def test_disable_and_reenable_require_a_new_observation(self):
        payload = self.observation()
        self.assertEqual(self.observe(payload).status_code, 200)
        self.assertEqual(self.post(self.detail_url, {'enabled': False}).status_code, 200)
        self.assertEqual(self.observe(self.observation()).status_code, 404)
        self.assertEqual(self.post(self.detail_url, {'enabled': True}).json()['status'], 'REGISTERED')
        self.assertTrue(self.observe(payload).json()['replayed'])
        self.assertEqual(self.client.get(self.detail_url).json()['status'], 'REGISTERED')
        self.assertEqual(self.observe(self.observation()).status_code, 200)
        self.assertEqual(StorageDirectoryObservation.objects.count(), 2)
        self.assertEqual(AuditEvent.objects.filter(action__in=['storage.directory_disabled', 'storage.directory_enabled']).count(), 2)

    def test_browser_and_session_api_mutations_require_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.users[Role.ADMIN])
        page = reverse('storage_directories', args=[self.project.pk])
        self.assertEqual(client.post(page, {'action': 'disable', 'registration_id': str(self.registration.pk)}).status_code, 403)
        self.assertEqual(self.post(self.detail_url, {'enabled': False}, client=client).status_code, 403)
        self.assertContains(client.get(page), self.registration.name)
        token = client.cookies['csrftoken'].value
        response = client.post(page, {'action': 'disable', 'registration_id': str(self.registration.pk), 'csrfmiddlewaretoken': token})
        self.assertEqual(response.status_code, 302)
        self.registration.refresh_from_db()
        self.assertFalse(self.registration.enabled)

    def test_portal_handles_invalid_actions_and_registers_identity_with_csrf(self):
        page = reverse('storage_directories', args=[self.project.pk])
        self.assertEqual(self.client.post(page, {'action': 'unknown'}).status_code, 200)
        self.assertEqual(self.client.post(page, {'action': 'disable', 'registration_id': 'invalid'}).status_code, 200)
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.users[Role.ADMIN])
        client.get(page)
        identity = {'schema_version': 1, **{key: self.payload[key] for key in ('volume_id', 'directory_key', 'marker_sha256')}}
        response = client.post(page, {'action': 'register', 'name': self.payload['name'], 'device': str(self.device.pk),
            'agent': str(self.agent.pk), 'identity': json.dumps(identity), 'csrfmiddlewaretoken': client.cookies['csrftoken'].value})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(StorageDirectory.objects.count(), 1)

    def test_failed_private_export_rolls_back_registration_and_catalog_changes(self):
        counts = (StorageDirectory.objects.count(), Device.objects.count(), Agent.objects.count())
        with tempfile.TemporaryDirectory(dir=settings.BASE_DIR.parent / '.local') as temporary:
            output = Path(temporary) / 'new-output'
            with patch('lab.management.commands.register_local_storage.probe_directory', return_value={
                **self.payload, 'directory_key': 'd' * 64,
            }), patch('lab.management.commands.register_local_storage.save_new', side_effect=AgentError('Injected export failure.')):
                with self.assertRaises(CommandError):
                    call_command('register_local_storage', '--project', str(self.project.pk), '--administrator', self.users[Role.ADMIN].email,
                        '--directory', 'D:/synthetic-test', '--name', 'New directory', '--output-directory', str(output),
                        '--confirm-local-directory', stdout=StringIO())
            self.assertFalse(output.exists())
        self.assertEqual((StorageDirectory.objects.count(), Device.objects.count(), Agent.objects.count()), counts)

    @skipUnless(connection.vendor == 'postgresql', 'SQL identity guards require PostgreSQL.')
    def test_postgres_preserves_registration_and_observation_identity(self):
        self.assertEqual(self.observe(self.observation()).status_code, 200)

        def delete_registration():
            with connection.cursor() as cursor:
                cursor.execute('DELETE FROM lab_storagedirectory WHERE id = %s', [self.registration.pk])

        for mutation in (
            lambda: StorageDirectory.objects.filter(pk=self.registration.pk).update(directory_key='d' * 64),
            delete_registration,
            lambda: StorageDirectoryObservation.objects.update(identity_matches=False),
        ):
            with self.assertRaises(DatabaseError), transaction.atomic():
                mutation()


@skipUnless(connection.vendor == 'postgresql', 'Concurrent registration authority requires PostgreSQL.')
class DirectoryConcurrencyTests(DirectoryFixture, TransactionTestCase):
    def setUp(self):
        self.prepare()

    def test_two_database_connections_register_one_identity(self):
        barrier = Barrier(2)

        def register_once(_):
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                registration, created = register_directory(Actor(self.users[Role.ADMIN].pk), self.project.pk, deepcopy(self.payload))
                return registration.pk, created
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            replies = list(pool.map(register_once, range(2)))
        self.assertEqual(len({reply[0] for reply in replies}), 1)
        self.assertEqual(sum(reply[1] for reply in replies), 1)
        self.assertEqual(Resource.objects.filter(key__startswith='storage-volume:').count(), 1)
        self.assertEqual(StorageDirectory.objects.count(), 1)
