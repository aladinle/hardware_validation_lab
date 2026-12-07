"""Native preflight fails before probing unapproved code and reports local errors."""
import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock, patch
import uuid

from agent.transport import AgentError
from scripts import storage_readiness as native


class NativeReadinessTests(unittest.TestCase):
    def setUp(self):
        self.registration_id = str(uuid.uuid4())
        self.policy_id = str(uuid.uuid4())
        self.transport = Mock()
        self.configuration = {'registration_id': self.registration_id,
                              'policy': {'id': self.policy_id, 'adapter_sha256': native.adapter_digest()}}
        self.credential = {'agent_id': str(uuid.uuid4()), 'token': 'unlogged-test-token'}

    def run_preflight(self):
        with (patch.object(native, 'load_state', return_value=(self.credential, 'http://127.0.0.1:8765')),
              patch.object(native, 'Transport', return_value=self.transport)):
            return native.preflight('D:/unit-test-only', 'private-state', self.registration_id)

    def test_missing_or_changed_approval_prevents_probe(self):
        for policy in (None, {'adapter_sha256': 'f' * 64}):
            self.transport.post.return_value = {**self.configuration, 'policy': policy}
            self.transport.post.reset_mock()
            with patch.object(native, 'probe_directory') as probe, self.assertRaises(AgentError):
                self.run_preflight()
            probe.assert_not_called()
            self.assertEqual(self.transport.post.call_count, 1)

    def test_local_probe_failure_reports_negative_attestation_and_no_observation(self):
        self.transport.post.side_effect = [self.configuration, {'recorded': True}]
        with patch.object(native, 'probe_directory', side_effect=AgentError('Local probe failed.')), self.assertRaises(AgentError):
            self.run_preflight()
        route, payload, _ = self.transport.post.call_args.args
        self.assertTrue(route.endswith('/storage-readiness'))
        self.assertEqual(payload['probe_status'], 'ERROR')
        self.assertIsNone(payload['observation_id'])
        self.assertEqual(self.transport.post.call_count, 2)

    def test_lost_observation_ack_does_not_submit_positive_readiness(self):
        self.transport.post.side_effect = [self.configuration, {'registration_id': str(uuid.uuid4()), 'recorded': True}]
        with patch.object(native, 'probe_directory', return_value={'schema_version': 1}), self.assertRaises(AgentError):
            self.run_preflight()
        self.assertEqual(self.transport.post.call_count, 2)

    def test_adapter_digest_covers_all_fixed_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            for name in native.ADAPTER_FILES:
                (directory / name).write_bytes(b'Fixed test adapter')
            with patch.object(native, '__file__', str(directory / 'storage_readiness.py')):
                before = native.adapter_digest()
                (directory / 'windows_storage.py').write_bytes(b'Changed adapter revision')
                self.assertNotEqual(native.adapter_digest(), before)


if __name__ == '__main__':
    unittest.main()
