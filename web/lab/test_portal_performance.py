"""Permission and query-budget regressions for real PostgreSQL portal reads."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import skipUnless

from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from .access import scope
from .api import visible_jobs
from .models import (Agent, Device, DeviceGrant, DispatchPolicy, JobRequiredDevice,
                     Membership, Resource, Role, StorageDirectory, TestGrant, User)
from .portal_jobs import station_rows
from .reporting import history_jobs
from .submissions import Actor, submit, upload, version_grant
from .test_m2a import Fixture


@skipUnless(connection.vendor == 'postgresql', 'Portal query authority requires PostgreSQL.')
@override_settings(SIMULATOR_DISPATCH=False)
class PortalReadPerformanceTests(Fixture, TestCase):
    @classmethod
    def setUpClass(cls):
        cls.storage = TemporaryDirectory(prefix='portal-read-tests-')
        cls.addClassCleanup(cls.storage.cleanup)
        cls.enterClassContext(override_settings(ARTIFACT_ROOT=Path(cls.storage.name)))
        super().setUpClass()

    @classmethod
    def setUpTestData(cls):
        cls.prepare()
        cls.manager = User.objects.create_user(username='project-manager@read.test')
        Membership.objects.create(project=cls.project, user=cls.manager, role=Role.ADMIN)
        engineer_member = Membership.objects.get(project=cls.project, user=cls.engineer)
        version_grant(Actor(cls.admin.pk), cls.project.pk, engineer_member.pk, cls.version.pk, True)
        DeviceGrant.objects.create(membership=engineer_member, device=cls.device)
        cls.operator_job = submit(Actor(cls.operator.pk), 'operator-read', cls.payload)[0].jobs.get()
        raw = b'00 01 AA FF\n'
        import hashlib
        artifact, _ = upload(Actor(cls.engineer.pk), cls.project.pk, 'engineer.hex', hashlib.sha256(raw).hexdigest(), raw)
        payload = deepcopy(cls.payload)
        payload['items'][0].update(expected_artifact_id=str(artifact.pk), actual_artifact_id=str(artifact.pk))
        cls.engineer_job = submit(Actor(cls.engineer.pk), 'engineer-read', payload)[0].jobs.get()

    def allowed(self, user):
        project, role, member = scope(user, self.project.pk)
        return visible_jobs(Actor(user.pk), user, project, role, member)

    def test_history_boundary_retains_all_roles_ownership_and_project_scope(self):
        for user, expected in ((self.manager, {self.operator_job.pk, self.engineer_job.pk}),
                               (self.operator, {self.operator_job.pk}), (self.engineer, {self.engineer_job.pk}),
                               (self.viewer, set())):
            with self.subTest(user=user.pk):
                allowed = self.allowed(user)
                self.assertEqual(set(history_jobs(allowed).values_list('pk', flat=True)), expected)
                self.client.force_login(user)
                response = self.client.get(reverse('section', args=[self.project.pk, 'runs']))
                self.assertEqual(response.status_code, 200)
                self.assertEqual({job.pk for job in response.context['jobs']}, expected)
                self.assertEqual(self.client.get(reverse('section', args=[self.other.pk, 'runs'])).status_code, 404)

    def test_history_rechecks_device_version_and_membership_revocation(self):
        self.client.force_login(self.operator)
        url = reverse('section', args=[self.project.pk, 'runs'])
        self.assertContains(self.client.get(url), str(self.operator_job.pk))
        grant = DeviceGrant.objects.get(membership=self.member, device=self.device)
        grant.delete()
        self.assertEqual(list(history_jobs(self.allowed(self.operator))), [])
        self.assertNotContains(self.client.get(url), str(self.operator_job.pk))
        DeviceGrant.objects.create(membership=self.member, device=self.device)
        TestGrant.objects.filter(membership=self.member, version=self.version).delete()
        self.assertNotContains(self.client.get(url), str(self.operator_job.pk))
        Membership.objects.filter(pk=self.member.pk).update(active=False)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_history_required_device_grant_is_not_lost_in_id_subquery(self):
        extra = Device.objects.create(project=self.project, name='Secondary required device', source='simulated')
        JobRequiredDevice.objects.create(job=self.operator_job, device=extra)
        self.assertFalse(history_jobs(self.allowed(self.operator)).exists())
        grant = DeviceGrant.objects.create(membership=self.member, device=extra)
        self.assertEqual(list(history_jobs(self.allowed(self.operator)).values_list('pk', flat=True)), [self.operator_job.pk])
        grant.delete()
        self.assertFalse(history_jobs(self.allowed(self.operator)).exists())

    def test_station_policy_fetch_budget_does_not_grow_with_devices(self):
        agent = Agent.objects.create(project=self.project, name='Inventory-only agent', created_by=self.admin)
        devices = []
        for i in range(12):
            device = Device.objects.create(project=self.project, name=f'Metadata station {i}', source='simulated')
            DispatchPolicy.objects.create(device=device, agent=agent, version=self.version, enabled=True)
            devices.append(device)
        budgets = []
        for subset in (devices[:1], devices):
            with CaptureQueriesContext(connection) as captured:
                rows = station_rows(subset)
            budgets.append(len(captured))
            self.assertEqual([r['device'].pk for r in rows], [d.pk for d in subset])
            self.assertEqual({r['label'] for r in rows}, {'Simulator dispatch disabled'})
        self.assertEqual(budgets[0], budgets[1])
        self.assertLessEqual(budgets[1], 4)

    def test_registered_directory_metadata_is_batched_without_claiming_readiness(self):
        agent = Agent.objects.create(project=self.project, name='Directory metadata agent', created_by=self.admin)
        resource = Resource.objects.create(project=self.project, kind='volume', key='metadata-only-volume')
        devices = [Device.objects.create(project=self.project, name=f'Actual inventory {i}', source='actual') for i in range(10)]
        for i, device in enumerate(devices[::2]):
            StorageDirectory.objects.create(project=self.project, device=device, agent=agent, resource=resource,
                name='Registered metadata', volume_id=f'inventory-volume-{i}', directory_key=f'{i:064x}',
                marker_sha256='a'*64, created_by=self.admin)
        with CaptureQueriesContext(connection) as captured:
            rows = station_rows(devices)
        self.assertLessEqual(len(captured), 4)
        self.assertEqual([row['device'].pk for row in rows], [device.pk for device in devices])
        self.assertEqual([row['label'] for row in rows], [
            'Directory registered · Readiness not evaluated' if i % 2 == 0 else 'Catalog inventory · Not registered'
            for i in range(10)])
