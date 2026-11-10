from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import skipUnless
from zoneinfo import ZoneInfo

from django.db import DatabaseError, connection, transaction
from django.test import Client, SimpleTestCase, TestCase, override_settings

from .models import Batch, DeviceGrant, Job, Schedule, ScheduleOccurrence
from .schedules import materialize_due, next_occurrence
from .test_dispatch import DispatchFixture


class LocalTimeTests(SimpleTestCase):
    def test_spring_gap_is_skipped_and_fall_fold_runs_at_first_instant(self):
        zone = ZoneInfo("America/Los_Angeles")
        utc = timezone.utc
        after = datetime(2026, 3, 8, 8, tzinfo=utc)
        self.assertEqual(next_occurrence(zone, time(2, 30), after), datetime(2026, 3, 9, 9, 30, tzinfo=utc))
        after = datetime(2026, 11, 1, 7, tzinfo=utc)
        first = next_occurrence(zone, time(1, 30), after)
        self.assertEqual(first, datetime(2026, 11, 1, 8, 30, tzinfo=utc))
        self.assertEqual(next_occurrence(zone, time(1, 30), first), datetime(2026, 11, 2, 9, 30, tzinfo=utc))


@skipUnless(connection.vendor == "postgresql", "Scheduled execution review uses PostgreSQL.")
class ScheduleTests(DispatchFixture, TestCase):
    @classmethod
    def setUpClass(cls):
        cls.storage = TemporaryDirectory(prefix="m3-schedules-")
        cls.addClassCleanup(cls.storage.cleanup)
        cls.enterClassContext(override_settings(ARTIFACT_ROOT=Path(cls.storage.name) / "inputs"))
        super().setUpClass()

    @classmethod
    def setUpTestData(cls):
        cls.prepare_dispatch()

    def setUp(self):
        self.client.force_login(self.operator)
        self.url = f"/api/v1/projects/{self.project.pk}/schedules"
        self.data = {"timezone": "America/Los_Angeles", "local_time": "01:30",
                     "submission": {"items": self.payload["items"], "queue_seconds": 300}}

    def post_schedule(self, data=None, key="daily"):
        return self.client.post(self.url, data or self.data, content_type="application/json", HTTP_IDEMPOTENCY_KEY=key)

    def test_schedule_request_and_due_occurrence_are_idempotent(self):
        first = self.post_schedule()
        self.assertEqual(first.status_code, 201, first.content)
        retry = self.post_schedule()
        self.assertEqual(retry.status_code, 200)
        self.assertEqual(first.json()["id"], retry.json()["id"])
        self.assertEqual(self.post_schedule({**self.data, "local_time": "03:30"}).status_code, 409)
        schedule = Schedule.objects.get()
        due = schedule.next_at
        materialize_due(due)
        materialize_due(due)
        self.assertEqual(Batch.objects.count(), 1)
        occurrence = ScheduleOccurrence.objects.get()
        self.assertEqual(occurrence.scheduled_at, due)
        self.assertEqual(occurrence.batch.jobs.count(), 1)
        with self.assertRaises(DatabaseError), transaction.atomic():
            ScheduleOccurrence.objects.filter(pk=occurrence.pk).update(batch=None)
        with self.assertRaises(DatabaseError), transaction.atomic():
            Job.objects.filter(batch=occurrence.batch).update(snapshot={})
        url = f"{self.url}/{schedule.pk}"
        self.assertEqual(self.client.get(url).json()["occurrences"][0]["batch_id"], str(occurrence.batch_id))
        self.client.force_login(self.engineer)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_revocation_disables_schedule_without_queueing(self):
        self.assertEqual(self.post_schedule().status_code, 201)
        schedule = Schedule.objects.get()
        DeviceGrant.objects.filter(membership=self.member, device=self.device).delete()
        materialize_due(schedule.next_at)
        schedule.refresh_from_db()
        self.assertFalse(schedule.enabled)
        self.assertFalse(Batch.objects.exists())
        self.assertEqual(schedule.occurrences.get().reason, "FORBIDDEN_DEVICE")

    def test_missed_window_and_explicit_disable(self):
        self.assertEqual(self.post_schedule().status_code, 201)
        schedule = Schedule.objects.get()
        materialize_due(schedule.next_at + timedelta(hours=25))
        self.assertEqual(schedule.occurrences.get().reason, "MISSED_WINDOW")
        browser = Client(enforce_csrf_checks=True)
        browser.force_login(self.operator)
        url = f"{self.url}/{schedule.pk}"
        self.assertEqual(browser.post(url, {"enabled": False}, content_type="application/json").status_code, 403)
        self.assertFalse(self.client.post(url, {"enabled": False}, content_type="application/json").json()["enabled"])
        schedule.refresh_from_db()
        materialize_due(schedule.next_at)
        self.assertFalse(Batch.objects.exists())
