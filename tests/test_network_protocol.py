"""Contract vectors and durable journal tests; no physical execution/results claimed."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib
import tempfile
import unittest
import uuid
from contracts.v1 import ContractError
from scripts import network_protocol as protocol
from scripts.native_storage_journal import NativeJournal


def packet():
    selected = {'schema_version': 1, 'endpoint_id': 'contract-vector', 'host': '127.0.0.1', 'port': 8765,
        'path': '/ready/', 'expected_status': 200, 'expected_sha256': hashlib.sha256(b'ready').hexdigest(),
        'requests': 1, 'timeout_seconds': 5, 'response_limit_bytes': 4096}
    names = ('execution_id', 'job_id', 'run_id', 'agent_id', 'project_id', 'device_id', 'registration_id', 'policy_id',
        'journal_id', 'readiness_id', 'version_id', 'worker_resource_id')
    return {**{name: str(uuid.uuid4()) for name in names}, 'schema_version': 3, 'source': protocol.SOURCE,
        'epoch': 1, 'deadline': (datetime.now(timezone.utc) + timedelta(seconds=60)).isoformat(),
        'configuration_sha256': protocol.checksum(selected), 'parameters': selected, 'claim_token': 'hvc_' + 'a' * 43,
        'runner_sha256': 'b' * 64, 'manifest_sha256': 'c' * 64,
        'resources': {key: str(uuid.uuid4()) for key in ('agent', 'device', 'endpoint')}}


class NetworkContractTests(unittest.TestCase):
    def test_network_assignment_rejects_storage_schema_remote_target_mutable_digest_and_overlap(self):
        original = packet()
        self.assertEqual(protocol.execution_assignment(original).request.parameters['host'], '127.0.0.1')
        invalid = []
        for changes in ({'schema_version': 2}, {'epoch': True}, {'configuration_sha256': 'd' * 64},
                        {'worker_resource_id': original['resources']['endpoint']}, {'host': '8.8.8.8'}):
            invalid.append({**original, **changes})
        remote = deepcopy(original)
        remote['parameters']['host'] = '8.8.8.8'
        remote['configuration_sha256'] = protocol.checksum(remote['parameters'])
        invalid.append(remote)
        for value in invalid:
            with self.subTest(value=value.get('epoch')), self.assertRaises(ContractError):
                protocol.execution_assignment(value)

    def evaluated(self):
        assignment = packet()
        report = protocol.error_report(assignment, 'PASS', 'COMPLETE')
        report.update(evaluation_status='EVALUATED', reason='RESPONSE_MATCH', requests_started=1, requests_completed=1,
            sent_bytes=140, received_bytes=100, duration_seconds=.02,
            samples=[{'status': 200, 'body_bytes': 5, 'body_sha256': assignment['parameters']['expected_sha256'], 'duration_seconds': .01}])
        return assignment, protocol.completion(assignment, report, 'WINDOWS_JOB_EMPTY')

    def test_pass_contract_requires_matching_samples_real_io_and_confirmed_containment(self):
        assignment, value = self.evaluated()
        protocol.validate_completion(value, assignment)
        for field, changed in (('body_sha256', 'e' * 64), ('status', 302)):
            wrong = deepcopy(value)
            wrong['report']['samples'][0][field] = changed
            with self.assertRaises(ContractError):
                protocol.validate_completion(wrong, assignment)
        for field, changed in (('epoch', 2), ('assignment_sha256', 'e' * 64), ('termination_confirmed', False)):
            with self.assertRaises(ContractError):
                protocol.validate_completion({**value, field: changed}, assignment)

    def test_completion_rejects_impossible_or_unbounded_traffic_and_raw_extra_fields(self):
        assignment, value = self.evaluated()
        for changes in ({'received_bytes': 0}, {'sent_bytes': 0}, {'requests_started': 0},
                        {'received_bytes': 4097}, {'samples': []}, {'raw_body': 'never log response bodies'}):
            wrong = deepcopy(value)
            wrong['report'].update(changes)
            with self.subTest(changes=changes), self.assertRaises(ContractError):
                protocol.validate_completion(wrong, assignment)

    def test_journal_reopens_and_replays_network_completion_without_another_intent(self):
        assignment = packet()
        with tempfile.TemporaryDirectory() as root:
            binding = {'origin': 'http://127.0.0.1:8765', 'agent_id': assignment['agent_id']}
            options = {'parse_assignment': protocol.execution_assignment, 'check_completion': protocol.validate_completion}
            journal = NativeJournal(root, binding, **options)
            assignment['journal_id'] = journal.journal_id
            journal.accept(assignment)
            journal.intent(assignment['execution_id'])
            value = protocol.completion(assignment, protocol.error_report(assignment), 'UNCERTAIN')
            journal.complete(assignment, value)
            reopened = NativeJournal(root, binding, **options)
            self.assertEqual(reopened.take(assignment['execution_id']), 'COMPLETE')
            self.assertEqual(reopened.pending()['intents'], 1)
            self.assertEqual(reopened.complete(assignment, value), value)
            with self.assertRaises(ContractError):
                reopened.intent(assignment['execution_id'])


if __name__ == '__main__':
    unittest.main()
