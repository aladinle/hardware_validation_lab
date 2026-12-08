"""Durable reopen, conflict and crash-boundary checks without launching any worker."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
from pathlib import PureWindowsPath
import tempfile
import unittest
import uuid
from unittest.mock import Mock, patch
from contracts.v1 import ContractError
from scripts.native_storage_journal import NativeJournal
from scripts.native_storage_agent import completion, error_report
from scripts.storage_protocol import canonical
from scripts import native_storage_agent as native_agent


class NativeJournalTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.binding = {'origin': 'http://127.0.0.1:8765', 'agent_id': str(uuid.uuid4()), 'directory': 'D:/local-fixture'}
        self.journal = NativeJournal(self.temporary.name, self.binding)
        self.packet = {**{key: str(uuid.uuid4()) for key in ('execution_id', 'job_id', 'run_id', 'agent_id', 'project_id', 'device_id', 'registration_id', 'policy_id')},
            'schema_version': 2, 'source': 'server_native_directory_assignment', 'epoch': 1,
            'deadline': '2030-01-01T00:00:00+00:00', 'adapter_sha256': 'a' * 64, 'runner_sha256': 'f' * 64,
            'volume_id': 'win-volume-' + 'b' * 64, 'directory_key': 'c' * 64, 'marker_sha256': 'd' * 64,
            'claim_token': 'hvc_' + 'e' * 43, 'parameters': {'size_bytes': 4096, 'timeout_seconds': 10},
            'resources': {key: str(uuid.uuid4()) for key in ('agent', 'device', 'volume')},
            'journal_id': self.journal.journal_id, 'readiness_id': str(uuid.uuid4()), 'version_id': str(uuid.uuid4()),
            'manifest_sha256': 'e' * 64, 'worker_resource_id': str(uuid.uuid4())}

    def reopen(self):
        return NativeJournal(self.temporary.name, self.binding)

    def test_reopen_preserves_identity_and_exact_packet_replay(self):
        self.journal.accept(self.packet)
        other = self.reopen()
        self.assertEqual(other.journal_id, self.journal.journal_id)
        self.assertEqual(other.accept(self.packet)['id'], self.packet['execution_id'])
        changed = deepcopy(self.packet)
        changed['parameters']['size_bytes'] = 8192
        with self.assertRaises(ContractError):
            other.accept(changed)

    def test_intent_before_unknown_restart_never_allows_another_launch(self):
        self.journal.accept(self.packet)
        self.assertEqual(self.journal.take(self.packet['execution_id']), 'ACCEPTED')
        self.journal.intent(self.packet['execution_id'])
        other = self.reopen()
        self.assertEqual(other.take(self.packet['execution_id']), 'UNCERTAIN')
        with self.assertRaises(ContractError):
            other.intent(self.packet['execution_id'])
        self.assertEqual(other.pending()['intents'], 1)

    def test_sealed_completion_survives_lost_reply_without_relaunch(self):
        self.journal.accept(self.packet)
        value = completion(self.packet, error_report(self.packet, 'CANCELLED', 'COMPLETE'), 'NO_LAUNCH_INTENT')
        self.journal.complete(self.packet, value)
        other = self.reopen()
        self.assertEqual(other.take(self.packet['execution_id']), 'COMPLETE')
        self.assertEqual(json.loads(other.pending()['completion']), value)
        with self.assertRaises(ContractError):
            other.acknowledge(self.packet['execution_id'], 'e' * 64)
        sha = hashlib.sha256(canonical(value)).hexdigest()
        other.acknowledge(self.packet['execution_id'], sha, released=True)
        self.assertIsNone(self.reopen().pending())

    def test_wrong_binding_and_overlapping_controller_are_rejected(self):
        with self.assertRaises(ContractError):
            NativeJournal(self.temporary.name, {**self.binding, 'origin': 'http://127.0.0.1:9999'})
        other = self.reopen()
        with self.journal.locked(), self.assertRaises(OSError):
            with other.locked():
                self.fail('Two controllers acquired the same journal.')

    def test_corrupt_or_second_unresolved_packet_blocks_launch(self):
        self.journal.accept(self.packet)
        other = {**self.packet, 'execution_id': str(uuid.uuid4())}
        with self.assertRaises(ContractError):
            self.journal.accept(other)
        with self.journal.connect() as db:
            db.execute('UPDATE executions SET packet=?', ('{}',))
        with self.assertRaises(ContractError):
            self.reopen().pending()

    def test_backend_claim_with_missing_local_record_cannot_launch_again(self):
        directory = str(PureWindowsPath('D:/local-fixture'))
        origin = 'http://127.0.0.1:8765'
        credential = {'agent_id': self.packet['agent_id'], 'project_id': self.packet['project_id'], 'token': 'unit-test-only'}
        root = Path(self.temporary.name) / 'missing-ledger'
        journal = NativeJournal(root, {'origin': origin, 'agent_id': credential['agent_id'], 'project_id': credential['project_id'],
            'registration_id': self.packet['registration_id'], 'directory': directory})
        packet = {**self.packet, 'journal_id': journal.journal_id}
        transport = Mock()

        def reply(path, payload, token):
            if path.endswith('/native-poll'):
                return {'assignment': packet, 'ever_claimed': True, 'state': 'running'}
            if path.endswith('/native-result'):
                return {'execution_id': packet['execution_id'], 'completion_sha256': payload['completion_sha256'], 'evidence_acknowledged': True}
            self.fail('Lost journal attempted to claim, control or release an unknown execution.')

        transport.post.side_effect = reply
        with (patch.object(native_agent, 'load_state', return_value=(credential, origin)),
              patch.object(native_agent, 'Transport', return_value=transport), patch.object(native_agent, 'preflight'),
              patch.object(native_agent.platform, 'system', return_value='Windows'), patch.object(native_agent, 'execute') as execute):
            result = native_agent.run_once(directory, 'unused-state', root, packet['registration_id'])
        execute.assert_not_called()
        self.assertEqual(result['outcome'], 'ERROR')
        self.assertFalse(result['leases_released'])
        self.assertEqual(journal.pending()['intents'], 0)


if __name__ == '__main__':
    unittest.main()
