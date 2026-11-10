from copy import deepcopy
from unittest import skipUnless

from django.db import DatabaseError, connection, transaction
from django.test import TransactionTestCase, override_settings
from django.urls import reverse

from .dispatch import configure, schedule_once, token_for
from .models import AgentDevice, Attempt, Batch, Device, DeviceGrant, JobRequiredDevice, Lease, SimulatorState
from .simulation import set_state
from .submissions import Actor, submit
from . import test_dispatch
from .test_dispatch import DispatchFixture


@skipUnless(connection.vendor == "postgresql", "Coordinated allocation requires PostgreSQL.")
@override_settings(SIMULATOR_DISPATCH=True, SIMULATOR_WORKER_SLOTS=3)
class CoordinatedTests(DispatchFixture, TransactionTestCase):
    station_job = test_dispatch.AllocationConcurrencyTests.station_job
    scheduler_processes = test_dispatch.AllocationConcurrencyTests.scheduler_processes

    def setUp(self):
        test_dispatch.AllocationConcurrencyTests.setUp(self)
        self.extra = Device.objects.create(
            project=self.project, name="Coordinated secondary", source="simulated", capabilities=["can_payload_files"],
        )
        self.extra_grant = DeviceGrant.objects.create(membership=self.member, device=self.extra)
        AgentDevice.objects.create(agent=self.agent, device=self.extra, active=True)
        configure(Actor(self.admin.pk), self.project.pk, self.agent.pk, self.extra.pk, self.version.pk, self.wheel, "shared-b")
        SimulatorState.objects.filter(device=self.extra).update(attached=True)
        self.poll_payload["device_ids"] = sorted([str(self.device.pk), str(self.extra.pk)])
        self.ready()

    tearDown = test_dispatch.AllocationConcurrencyTests.tearDown

    def group_payload(self, *, reverse=False):
        payload = deepcopy(self.payload)
        payload["coordinated_device_ids"] = list(self.poll_payload["device_ids"])
        if reverse:
            payload["coordinated_device_ids"].reverse()
            payload["items"][0]["device_id"] = str(self.extra.pk)
        return payload

    def group_job(self, key="group", *, reverse=False):
        return submit(Actor(self.operator.pk), key, self.group_payload(reverse=reverse))[0].jobs.get()

    def test_competing_processes_reserve_entire_set_in_either_order(self):
        first = self.group_job()
        second = self.group_job("reversed", reverse=True)
        self.assertEqual(self.scheduler_processes(2), 1)
        attempt = Attempt.objects.get()
        self.assertEqual(attempt.job_id, first.pk)
        self.assertEqual(attempt.assignment["device_ids"], self.poll_payload["device_ids"])
        self.assertEqual(attempt.leases.filter(released_at=None).count(), 6)
        self.assertEqual(attempt.leases.filter(resource__kind="device").count(), 2)
        second.refresh_from_db()
        self.assertEqual(second.state, "queued")
        self.assertFalse(second.attempts.exists())

    def test_ready_older_group_protects_shared_resources_without_taking_leases(self):
        blocker = self.station_job("holds-secondary-shared", "shared-b")
        self.assertEqual(Attempt.objects.get(pk=schedule_once()).job_id, blocker.pk)
        group = self.group_job()
        younger = self.queue_job("younger-overlap")
        unrelated = self.station_job("unrelated", "shared-c")
        self.assertEqual(Attempt.objects.get(pk=schedule_once()).job_id, unrelated.pk)
        self.assertIsNone(schedule_once())
        self.assertFalse(Attempt.objects.filter(job__in=[group, younger]).exists())
        self.assertEqual(Lease.objects.filter(released_at=None).count(), 8)

    def test_partial_insert_failure_rolls_back_every_lease_and_the_attempt(self):
        job = self.group_job()
        with connection.cursor() as cursor:
            cursor.execute("""
                CREATE FUNCTION lab_m3c_test_lease_failure() RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN
                    IF (SELECT COUNT(*) FROM lab_lease WHERE attempt_id = NEW.attempt_id) = 2 THEN
                        RAISE EXCEPTION 'Injected coordinated reservation write failure';
                    END IF;
                    RETURN NEW;
                END;
                $$;
                CREATE TRIGGER lab_m3c_test_lease_failure AFTER INSERT ON lab_lease
                    FOR EACH ROW EXECUTE FUNCTION lab_m3c_test_lease_failure();
            """)
        try:
            with self.assertRaisesRegex(DatabaseError, "Injected coordinated reservation write failure"):
                schedule_once()
        finally:
            with connection.cursor() as cursor:
                cursor.execute("DROP TRIGGER lab_m3c_test_lease_failure ON lab_lease;")
                cursor.execute("DROP FUNCTION lab_m3c_test_lease_failure();")
        job.refresh_from_db()
        self.assertEqual(job.state, "queued")
        self.assertFalse(Attempt.objects.exists())
        self.assertFalse(Lease.objects.exists())
        self.assertEqual(Attempt.objects.get(pk=schedule_once()).leases.count(), 6)

    def test_submit_replay_and_secondary_grant_required_for_reads_and_dispatch(self):
        self.client.force_login(self.operator)
        payload = self.group_payload()
        first = self.client.post("/api/v1/jobs", payload, content_type="application/json", HTTP_IDEMPOTENCY_KEY="api")
        self.assertEqual(first.status_code, 201, first.content)
        payload["coordinated_device_ids"].reverse()
        replay = self.client.post("/api/v1/jobs", payload, content_type="application/json", HTTP_IDEMPOTENCY_KEY="api")
        self.assertEqual(replay.status_code, 200)
        self.assertEqual(first.json(), replay.json())
        job = Batch.objects.get().jobs.get()
        url = reverse("job_page", args=[self.project.pk, job.pk])
        self.assertContains(self.client.get(url), self.extra.name)
        with self.assertRaises(DatabaseError), transaction.atomic():
            JobRequiredDevice.objects.filter(job=job, device=self.extra).delete()
        self.extra_grant.delete()
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.get(f"/api/v1/jobs/{job.pk}").status_code, 404)
        denied = self.client.post("/api/v1/jobs", payload, content_type="application/json", HTTP_IDEMPOTENCY_KEY="denied")
        self.assertEqual(denied.status_code, 403)
        self.assertIsNone(schedule_once())
        job.refresh_from_db()
        self.assertEqual(job.dispatch_reason, "GRANT_REVOKED")
        self.assertFalse(Lease.objects.exists())

    def test_secondary_detach_requests_stop_and_keeps_all_leases(self):
        job = self.group_job()
        attempt = Attempt.objects.get(pk=schedule_once())
        identity = {"schema_version": 1, "execution_id": str(attempt.pk), "epoch": attempt.epoch,
                    "claim_token": token_for(attempt)}
        self.assertEqual(self.api("claim", identity).status_code, 200)
        set_state(Actor(self.admin.pk), self.project.pk, self.extra.pk, attached=False)
        self.assertEqual(job.cancellation.reason, "SIMULATOR_DETACHED")
        reply = self.api("control", {**identity, "acknowledge": True})
        self.assertEqual(reply.status_code, 200, reply.content)
        self.assertTrue(reply.json()["acknowledged"])
        self.assertFalse(reply.json()["termination_confirmed"])
        self.assertEqual(Lease.objects.filter(attempt=attempt, released_at=None).count(), 6)

    def test_portal_queues_explicit_set_through_csrf_protected_form(self):
        from django.test import Client
        browser = Client(enforce_csrf_checks=True)
        browser.force_login(self.operator)
        url = reverse("queue_simulator", args=[self.project.pk, self.version.pk])
        self.assertContains(browser.get(url), "Additional devices for a coordinated reservation")
        data = {"version": self.version.pk, "device": self.device.pk, "additional_devices": [self.extra.pk],
                "expected": self.input.pk, "actual": self.input.pk, "queue_seconds": 300, "idempotency_key": "portal"}
        self.assertEqual(browser.post(url, data).status_code, 403)
        data["csrfmiddlewaretoken"] = browser.cookies["csrftoken"].value
        response = browser.post(url, data)
        self.assertEqual(response.status_code, 302)
        self.assertContains(browser.get(response.url), "Waiting for the full reservation")
        self.assertEqual(JobRequiredDevice.objects.count(), 2)
        self.assertFalse(Lease.objects.exists())
