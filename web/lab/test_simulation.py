"""Cancellation, readiness and explicit simulator release on real PostgreSQL."""
from copy import deepcopy
import json
from unittest import skipUnless
from uuid import uuid4
from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from django.db import connection,transaction,close_old_connections,connections
from django.test import SimpleTestCase,TestCase,TransactionTestCase,override_settings
from django.utils import timezone
from .models import Agent,Attempt,Cancellation,DeviceGrant,ExecutionResult,Job,Lease,SimulatorState
from .simulation import request_cancel,set_state,release
from .submissions import Actor,Rejected
from .test_dispatch import DispatchFixture
from . import test_evidence as evidence_tests
from contracts.plugins import executable_manifest,validate_manifest
from contracts.v1 import ContractError
from workloads.simulated_io import compare


@skipUnless(connection.vendor=='postgresql','Simulator safety authority requires PostgreSQL.')
@override_settings(SIMULATOR_DISPATCH=True)
class CancellationTests(DispatchFixture,TestCase):
    @classmethod
    def setUpClass(cls):
        import tempfile
        from pathlib import Path
        cls.storage=tempfile.TemporaryDirectory(prefix='b7-cancel-')
        cls.config=override_settings(ARTIFACT_ROOT=Path(cls.storage.name)/'inputs');cls.config.enable()
        super().setUpClass();cls.prepare_dispatch()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass();cls.config.disable();cls.storage.cleanup()

    def test_queued_cancel_idempotent_no_attempt_or_lease(self):
        job=self.queue_job()
        first=request_cancel(Actor(self.operator.pk),job.pk)
        self.assertEqual(first,request_cancel(Actor(self.operator.pk),job.pk))
        self.assertTrue(first['termination_confirmed']);job.refresh_from_db();self.assertEqual(job.state,'cancelled')
        self.ready()
        from .dispatch import schedule_once
        self.assertIsNone(schedule_once());self.assertFalse(Attempt.objects.exists());self.assertFalse(Lease.objects.exists())

    def test_running_request_acknowledgement_is_not_termination(self):
        job,attempt,identity=self.allocate()
        self.api('claim',identity)
        request_cancel(Actor(self.operator.pk),job.pk)
        response=self.api('control',{**identity,'acknowledge':True})
        self.assertEqual(response.status_code,200,response.content)
        self.assertTrue(response.json()['acknowledged']);self.assertFalse(response.json()['termination_confirmed'])
        with self.assertRaises(Rejected):release(Actor(self.admin.pk),job.pk)
        self.assertEqual(Lease.objects.filter(released_at=None).count(),4)

    def test_wrong_owner_viewer_service_and_missing_csrf_are_denied(self):
        job=self.queue_job()
        with self.assertRaises(Rejected):request_cancel(Actor(self.viewer.pk),job.pk)
        with self.assertRaises(Rejected):request_cancel(Actor(self.engineer.pk),job.pk)
        from django.test import Client
        browser=Client(enforce_csrf_checks=True);browser.force_login(self.operator)
        self.assertEqual(browser.post(f'/api/v1/jobs/{job.pk}/cancel','{}',content_type='application/json').status_code,403)
        self.assertFalse(Cancellation.objects.exists())

    def test_detach_holds_resources_and_reattach_does_not_clear_quarantine(self):
        job,attempt,identity=self.allocate()
        set_state(Actor(self.admin.pk),self.project.pk,self.device.pk,attached=False)
        response=self.api('control',{**identity,'acknowledge':True})
        self.assertTrue(response.json()['cancel_requested']);self.assertFalse(response.json()['termination_confirmed'])
        from .models import Resource
        self.assertTrue(Resource.objects.get(kind='device',key=str(self.device.pk)).quarantined)
        with self.assertRaises(Rejected):set_state(Actor(self.admin.pk),self.project.pk,self.device.pk,attached=True)
        self.assertEqual(Lease.objects.filter(released_at=None).count(),4)

    def test_revocation_control_requests_stop_but_cannot_read_input(self):
        job,attempt,identity=self.allocate();self.api('claim',identity)
        DeviceGrant.objects.filter(membership=self.member,device=self.device).delete()
        self.assertEqual(self.api('input',{**identity,'role':'actual'}).status_code,403)
        reply=self.api('control',{**identity,'acknowledge':True})
        self.assertEqual(reply.status_code,200);self.assertTrue(reply.json()['cancel_requested'])
        self.assertEqual(Cancellation.objects.get(job=job).reason,'AUTHORITY_REVOKED')
        self.assertFalse(reply.json()['termination_confirmed'])

    def test_readiness_identity_and_permissions_reject_untrusted_or_stale(self):
        payload={'schema_version':1,'journal_id':str(self.agent.journal_id),'package_sha256':self.poll_payload['package_sha256'],
            'platform':'Windows','python_version':'3.11.4','free_bytes':128*1024*1024,'dependencies_ready':True,'idle_safe':True,
            'completed_execution_id':None,'completion_sha256':None,'acknowledged':False}
        self.assertEqual(self.api('readiness',payload).status_code,200)
        self.assertEqual(self.api('readiness',{**payload,'journal_id':str(uuid4())}).status_code,409)
        self.assertEqual(self.api('readiness',{**payload,'free_bytes':True}).status_code,400)
        self.client.force_login(self.viewer)
        self.assertEqual(self.client.get(f'/api/v1/devices/{self.device.pk}/readiness').status_code,404)

    def test_device_readiness_does_not_reveal_other_job_or_journal_identity(self):
        DeviceGrant.objects.create(membership=self.viewer_member,device=self.device)
        self.client.force_login(self.viewer)
        reply=self.client.get(f'/api/v1/devices/{self.device.pk}/readiness')
        self.assertEqual(reply.status_code,200)
        observations=reply.json()['host_observations']
        self.assertNotIn('journal_id',observations);self.assertNotIn('completed_execution_id',observations)
        self.assertNotIn('completion_sha256',observations);self.assertFalse(reply.json()['hardware_ready'])

    def test_installed_model_publication_command_needs_separate_approval(self):
        from django.core.management import call_command
        from io import StringIO
        from .models import TestApproval
        output=StringIO()
        call_command('publish_simulated_workload',str(self.project.pk),str(self.definition.pk),self.admin.email,
            '--plugin','simulated_file_io','--wheel',str(self.wheel),stdout=output)
        published=self.definition.versions.order_by('-number').first()
        self.assertEqual(published.manifest['plugin'],'simulated_file_io')
        self.assertIn(str(published.pk),output.getvalue())
        self.assertFalse(TestApproval.objects.filter(version=published).exists())


# Reuse the complete real native evidence fixture without duplicating its tests.
@skipUnless(connection.vendor=='postgresql','Simulator release requires PostgreSQL.')
@override_settings(SIMULATOR_DISPATCH=True)
class ReleaseTests(DispatchFixture,TestCase):
    @classmethod
    def setUpClass(cls):
        import tempfile
        from pathlib import Path
        from agent.runner import run_can
        from contracts.runner_v1 import Limits
        cls.storage=tempfile.TemporaryDirectory(prefix='b7-release-')
        cls.config=override_settings(ARTIFACT_ROOT=Path(cls.storage.name)/'inputs');cls.config.enable()
        super().setUpClass();cls.prepare_dispatch()
        root=Path(cls.storage.name)
        for name in ('expected','actual'):(root/(name+'.hex')).write_bytes(b'00 01 AA FF\n')
        cls.native=run_can(cls.version.manifest,root/'expected.hex',root/'actual.hex',cls.wheel,root/'run',parameters={'header_bytes':0},limits=Limits())
        if cls.native['outcome']!='PASS':raise AssertionError(cls.native)
        cls.output_bytes={'run/'+p.name:p.read_bytes() for p in (root/'run').iterdir() if p.is_file()}

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass();cls.config.disable();cls.storage.cleanup()
    setup_result=evidence_tests.EvidenceTests.setup_result
    event=evidence_tests.EvidenceTests.event
    upload_output=evidence_tests.EvidenceTests.upload_output
    stage=evidence_tests.EvidenceTests.stage
    finalize=evidence_tests.EvidenceTests.finalize

    def ready_to_release(self):
        self.agent.refresh_from_db()
        self.agent.readiness={**self.agent.readiness,'completed_execution_id':str(self.attempt.pk),
            'completion_sha256':self.value,'acknowledged':True}
        self.agent.readiness_at=timezone.now();self.agent.save(update_fields=['readiness','readiness_at'])

    def test_stored_result_alone_cannot_release_then_exact_readiness_can(self):
        self.setup_result();self.stage();self.assertEqual(self.finalize().status_code,200)
        with self.assertRaises(Rejected):release(Actor(self.admin.pk),self.job.pk)
        self.ready_to_release()
        with self.assertRaises(Rejected):release(Actor(self.operator.pk),self.job.pk)
        first=release(Actor(self.admin.pk),self.job.pk)
        self.assertTrue(first['released']);self.assertEqual(first,release(Actor(self.admin.pk),self.job.pk))
        self.assertEqual(Lease.objects.filter(released_at=None).count(),0)
        self.assertEqual(self.api('result',{**self.identity,'completion':self.seal,'completion_sha256':self.value}).status_code,409)
        self.assertEqual(ExecutionResult.objects.get().outcome,'PASS')

    @override_settings(SIMULATOR_MAX_RETRIES=1)
    def test_retry_waits_for_release_and_backoff_and_cancellation_tracks_current_attempt(self):
        from pathlib import Path
        from agent.runner import run_can
        from .dispatch import schedule_once
        from .models import SimulationRelease

        root = Path(self.storage.name)
        folder = root / 'retry-crash'
        SimulatorState.objects.filter(device=self.device).update(scenario='worker_crash')
        self.native = run_can(self.version.manifest, root / 'expected.hex', root / 'actual.hex',
                              self.wheel, folder, parameters={'header_bytes': 0},
                              simulation={'scenario': 'worker_crash', 'journal_id': str(self.agent.journal_id)})
        self.assertEqual((self.native['outcome'], self.native['reason']), ('ERROR', 'CHILD_EXIT'))
        self.output_bytes = {'run/' + file.name: file.read_bytes() for file in folder.iterdir() if file.is_file()}
        self.setup_result()
        self.stage()
        self.assertEqual(self.finalize().status_code, 200)
        self.assertIsNone(schedule_once())
        self.ready_to_release()
        release(Actor(self.admin.pk), self.job.pk, execution_id=self.attempt.pk)
        self.job.refresh_from_db()
        self.assertEqual(self.job.state, 'queued')
        self.assertIsNotNone(self.job.retry_not_before)
        self.assertIsNone(schedule_once())
        Job.objects.filter(pk=self.job.pk).update(retry_not_before=timezone.now() - timedelta(seconds=1))
        self.ready()
        second = Attempt.objects.get(pk=schedule_once())
        self.assertGreater(second.epoch, self.attempt.epoch)
        self.assertEqual(second.job_id, self.job.pk)
        with self.assertRaises(Rejected):
            release(Actor(self.admin.pk), self.job.pk)
        release(Actor(self.admin.pk), self.job.pk, execution_id=self.attempt.pk)
        self.assertFalse(SimulationRelease.objects.filter(attempt=second).exists())
        cancel = request_cancel(Actor(self.operator.pk), self.job.pk)
        self.assertFalse(cancel['termination_confirmed'])
        self.assertEqual(self.finalize().status_code, 409)
        self.client.force_login(self.operator)
        report_url = f'/api/v1/jobs/{self.job.pk}/attempts/{self.attempt.pk}/result'
        self.assertEqual(self.client.get(report_url).json()['runner']['outcome'], 'ERROR')

    def test_sealed_completion_recovers_after_expired_lease_without_restarting(self):
        from .dispatch import schedule_once
        self.setup_result()
        self.assertEqual(self.event(1).status_code, 200)
        Lease.objects.filter(attempt=self.attempt).update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertIsNone(schedule_once())
        self.assertEqual(self.api('poll', self.poll_payload).status_code, 409)
        self.assertEqual(self.api('claim', self.identity).status_code, 409)
        with self.assertRaises(Rejected):
            release(Actor(self.admin.pk), self.job.pk)
        self.agent.refresh_from_db()
        observed = {
            **self.agent.readiness, 'schema_version': 1, 'platform': 'Windows', 'python_version': '3.11.4',
            'completed_execution_id': str(self.attempt.pk), 'completion_sha256': self.value, 'acknowledged': False,
        }
        self.assertEqual(self.api('readiness', observed).status_code, 200)
        self.assertEqual(self.api('poll', self.poll_payload).json()['assignment'], self.attempt.assignment)
        self.assertEqual(self.api('claim', self.identity).json()['state'], 'quarantined')
        self.assertEqual(self.api('input', {**self.identity, 'role': 'actual'}).status_code, 409)
        self.assertEqual(self.api('control', {**self.identity, 'acknowledge': True}).status_code, 200)
        self.assertEqual(self.api('receipt', {**self.identity, 'completion_sha256': '0' * 64}).status_code, 409)
        self.stage()
        self.assertEqual(self.finalize().status_code, 200)
        self.job.refresh_from_db()
        self.assertEqual(self.job.dispatch_reason, 'LEASE_EXPIRED')
        self.assertEqual(self.attempt.leases.filter(released_at=None).count(), 4)
        with self.assertRaises(Rejected):
            release(Actor(self.admin.pk), self.job.pk)
        self.assertEqual(self.api('readiness', {**observed, 'acknowledged': True}).status_code, 200)
        self.assertTrue(release(Actor(self.admin.pk), self.job.pk)['released'])
        self.assertEqual(Attempt.objects.count(), 1)
        self.assertEqual(ExecutionResult.objects.get().outcome, 'PASS')
        self.assertFalse(self.attempt.leases.filter(released_at=None).exists())
        self.assertEqual(self.finalize().status_code, 409)

    def test_after_release_new_job_gets_new_id_and_epoch(self):
        self.setup_result();self.stage();self.finalize();self.ready_to_release();release(Actor(self.admin.pk),self.job.pk)
        second=self.queue_job('second-after-safe-release');self.ready()
        from .dispatch import schedule_once
        next_id=schedule_once();self.assertIsNotNone(next_id)
        next_attempt=Attempt.objects.get(pk=next_id)
        self.assertEqual(next_attempt.job_id,second.pk);self.assertNotEqual(next_id,str(self.attempt.pk));self.assertGreater(next_attempt.epoch,self.attempt.epoch)
        self.assertEqual(Lease.objects.filter(released_at=None).count(),4)
        self.assertEqual(self.api('control',{**self.identity,'acknowledge':True}).status_code,409)

    def test_stale_or_mismatched_readiness_never_releases(self):
        self.setup_result();self.stage();self.finalize();self.ready_to_release()
        self.agent.readiness_at=timezone.now()-timedelta(seconds=31);self.agent.save(update_fields=['readiness_at'])
        with self.assertRaises(Rejected):release(Actor(self.admin.pk),self.job.pk)
        self.ready_to_release();self.agent.readiness['completion_sha256']='0'*64;self.agent.save(update_fields=['readiness'])
        with self.assertRaises(Rejected):release(Actor(self.admin.pk),self.job.pk)
        self.assertEqual(Lease.objects.filter(released_at=None).count(),4)

    def test_cancel_confirmed_only_after_valid_stopped_evidence(self):
        self.setup_result();request_cancel(Actor(self.operator.pk),self.job.pk)
        self.api('control',{**self.identity,'acknowledge':True})
        DeviceGrant.objects.filter(membership=self.member,device=self.device).delete()
        self.stage();reply=self.finalize();self.assertEqual(reply.status_code,200,reply.content)
        record=Cancellation.objects.get(job=self.job)
        self.assertIsNotNone(record.termination_confirmed_at)
        self.assertEqual(ExecutionResult.objects.get().outcome,'PASS')


class SyntheticPluginTests(SimpleTestCase):
    def test_independent_file_network_and_framing_models(self):
        cases=[('simulated_file_io',b'file data',b'file data','PASS'),
            ('simulated_file_io',b'file data',b'file datx','FAIL'),
            ('simulated_network_trace',b'{"sequences":[1,2],"max_latency_ms":10}',b'{"packets":[{"sequence":1,"latency_ms":2},{"sequence":2,"latency_ms":3}]}','PASS'),
            ('simulated_network_trace',b'{"sequences":[1,2],"max_latency_ms":10}',b'{"packets":[{"sequence":1,"latency_ms":20}]}','FAIL'),
            ('simulated_communication_trace',b'{"messages":["aabb"]}',b'{"frames":[{"payload":"aabb","checksum":17}]}','PASS'),
            ('simulated_communication_trace',b'{"messages":["aabb"]}',b'{"frames":[{"payload":"aabb","checksum":0}]}','FAIL')]
        for plugin,expected,actual,outcome in cases:
            with self.subTest(plugin=plugin,outcome=outcome):
                manifest=executable_manifest(0,'a'*64,plugin=plugin)
                self.assertEqual(validate_manifest(manifest,executable=True)[0].name,plugin)
                result=compare(plugin,{'expected':expected,'actual':actual},{'header_bytes':0})
                self.assertEqual(result['outcome'],outcome);self.assertEqual(result['source'],'simulated')

    def test_trace_bounds_and_invalid_content_are_error_without_network_access(self):
        for plugin in ('simulated_network_trace','simulated_communication_trace'):
            result=compare(plugin,{'expected':b'not JSON','actual':b'{}'},{'header_bytes':0})
            self.assertEqual(result['outcome'],'ERROR');self.assertEqual(result['evaluation_status'],'NOT_EVALUATED')
            with self.assertRaises(ContractError):executable_manifest(2,'a'*64,plugin=plugin)


@skipUnless(connection.vendor=='postgresql','Release concurrency requires PostgreSQL.')
@override_settings(SIMULATOR_DISPATCH=True)
class ReleaseConcurrencyTests(DispatchFixture,TransactionTestCase):
    setup_result=evidence_tests.EvidenceTests.setup_result
    event=evidence_tests.EvidenceTests.event
    upload_output=evidence_tests.EvidenceTests.upload_output
    stage=evidence_tests.EvidenceTests.stage
    finalize=evidence_tests.EvidenceTests.finalize

    def setUp(self):
        import tempfile
        from pathlib import Path
        from agent.runner import run_can
        from contracts.runner_v1 import Limits
        self.storage=tempfile.TemporaryDirectory(prefix='b7-release-concurrent-');type(self).storage=self.storage
        self.config=override_settings(ARTIFACT_ROOT=Path(self.storage.name)/'inputs');self.config.enable();self.prepare_dispatch()
        root=Path(self.storage.name)
        for name in ('expected','actual'):(root/(name+'.hex')).write_bytes(b'00 01 AA FF\n')
        self.native=run_can(self.version.manifest,root/'expected.hex',root/'actual.hex',self.wheel,root/'run',parameters={'header_bytes':0},limits=Limits())
        self.assertEqual(self.native['outcome'],'PASS')
        self.output_bytes={'run/'+p.name:p.read_bytes() for p in (root/'run').iterdir() if p.is_file()}

    def tearDown(self):
        self.config.disable();self.storage.cleanup()

    def test_two_connections_release_once_with_same_proof(self):
        self.setup_result();self.stage();self.assertEqual(self.finalize().status_code,200)
        self.agent.refresh_from_db()
        self.agent.readiness.update(completed_execution_id=str(self.attempt.pk),completion_sha256=self.value,acknowledged=True)
        self.agent.readiness_at=timezone.now();self.agent.save(update_fields=['readiness','readiness_at'])
        barrier=Barrier(2)
        def call(_):
            close_old_connections();barrier.wait()
            try:return release(Actor(self.admin.pk),self.job.pk)
            finally:connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as pool:replies=list(pool.map(call,range(2)))
        self.assertEqual(replies[0],replies[1]);self.assertTrue(replies[0]['released'])
        from .models import SimulationRelease
        self.assertEqual(SimulationRelease.objects.count(),1);self.assertFalse(Lease.objects.filter(released_at=None).exists())
