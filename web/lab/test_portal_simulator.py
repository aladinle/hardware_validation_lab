from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import skipUnless

from django.db import connection
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from .models import Attempt, Cancellation, Device, DeviceGrant, Job, Resource
from .simulation import request_cancel
from .submissions import Actor, submit
from .test_dispatch import DispatchFixture


@skipUnless(connection.vendor == "postgresql", "Simulator dispatch requires PostgreSQL.")
@override_settings(SIMULATOR_DISPATCH=True)
class SimulatorPortalTests(DispatchFixture, TestCase):
    @classmethod
    def setUpClass(cls):
        cls.storage = TemporaryDirectory(prefix="b8-portal-")
        cls.addClassCleanup(cls.storage.cleanup)
        cls.enterClassContext(override_settings(ARTIFACT_ROOT=Path(cls.storage.name) / "inputs"))
        super().setUpClass()

    @classmethod
    def setUpTestData(cls):
        cls.prepare_dispatch()

    def setUp(self):
        self.client.force_login(self.operator)

    def test_version_queue_filters_and_rejects_forged_device(self):
        incompatible = Device.objects.create(project=self.project, name="Unconfigured station", source="simulated")
        DeviceGrant.objects.create(membership=self.member, device=incompatible)
        url = reverse("queue_simulator", args=[self.project.pk, self.version.pk])
        page = self.client.get(url)
        self.assertContains(page, self.device.name)
        self.assertNotContains(page, incompatible.name)
        form = {"version": self.version.pk, "device": incompatible.pk, "expected": self.input.pk,
                "actual": self.input.pk, "queue_seconds": 300, "idempotency_key": "browser-retry"}
        self.assertContains(self.client.post(url, form), "Select a valid choice")
        self.assertFalse(Job.objects.exists())
        form["device"] = self.device.pk
        first = self.client.post(url, form)
        repeat = self.client.post(url, form)
        self.assertEqual(first.status_code, 302)
        self.assertEqual(first.url, repeat.url)
        self.assertEqual(Job.objects.count(), 1)
        self.assertFalse(Attempt.objects.exists())

    def test_poll_and_cancel_enforce_scope_and_csrf(self):
        job = self.queue_job()
        status = reverse("job_page", args=[self.project.pk, job.pk]) + "?status=1"
        cancel = reverse("cancel_job", args=[self.project.pk, job.pk])
        browser = Client(enforce_csrf_checks=True)
        browser.force_login(self.operator)
        self.assertContains(browser.get(status), "Queued")
        self.assertEqual(browser.post(cancel).status_code, 403)
        self.assertFalse(Cancellation.objects.exists())
        browser.get(status.split("?")[0])
        token = browser.cookies["csrftoken"].value
        self.assertEqual(browser.post(cancel, {"csrfmiddlewaretoken": token}).status_code, 302)
        self.assertContains(browser.get(status), "Termination confirmed")
        self.assertFalse(Attempt.objects.exists())
        DeviceGrant.objects.filter(membership=self.member, device=self.device).delete()
        self.assertEqual(browser.get(status).status_code, 404)
        self.assertEqual(browser.post(cancel, {"csrfmiddlewaretoken": token}).status_code, 403)

    def test_disabled_simulator_form_and_unapproved_metadata(self):
        url = reverse("queue_simulator", args=[self.project.pk, self.version.pk])
        with override_settings(SIMULATOR_DISPATCH=False):
            self.assertContains(self.client.get(url), "Simulator dispatch is disabled")
            self.assertEqual(self.client.post(url).status_code, 409)
        legacy = reverse("queue_simulator", args=[self.project.pk, self.old_version.pk])
        self.assertEqual(self.client.get(legacy).status_code, 404)

    def test_station_inventory_retains_live_quarantine_label(self):
        Resource.objects.update_or_create(project=self.project, kind='device', key=str(self.device.pk),
                                         defaults={'quarantined': True})
        for section in ('overview', 'devices'):
            self.assertContains(self.client.get(reverse('section', args=[self.project.pk, section])),
                                'Simulator unavailable due to quarantine')

    def test_independent_batch_shows_partial_state_and_filters_revoked_items(self):
        second = Device.objects.create(project=self.project, name="Other station", source="simulated",
                                       capabilities=["can_payload_files"])
        grant = DeviceGrant.objects.create(membership=self.member, device=second)
        payload = deepcopy(self.payload)
        payload["items"].append({**payload["items"][0], "device_id": str(second.pk)})
        batch, _ = submit(Actor(self.operator.pk), "two-stations", payload)
        cancelled = batch.jobs.get(device=second)
        request_cancel(Actor(self.operator.pk), cancelled.pk)
        url = reverse("batch_page", args=[self.project.pk, batch.pk])
        api = f"/api/v1/projects/{self.project.pk}/batches/{batch.pk}"
        self.assertContains(self.client.get(url), "Other station")
        data = self.client.get(api).json()
        self.assertEqual({job["state"] for job in data["jobs"]}, {"queued", "cancelled"})
        grant.delete()
        self.assertNotContains(self.client.get(url), "Other station")
        self.assertEqual(len(self.client.get(api).json()["jobs"]), 1)
        self.client.force_login(self.engineer)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.get(api).status_code, 404)
