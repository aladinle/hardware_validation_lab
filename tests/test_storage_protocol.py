"""Native and simulator messages cannot substitute for each other."""
from copy import deepcopy
import unittest
import uuid
from contracts.v1 import ContractError
from scripts.storage_protocol import assignment, executable_manifest, execution_assignment, manifest, parameters, validate_manifest


class StorageProtocolTests(unittest.TestCase):
    def packet(self):
        return {**{key: str(uuid.uuid4()) for key in ('execution_id', 'job_id', 'run_id', 'agent_id', 'project_id', 'device_id', 'registration_id', 'policy_id')},
                'schema_version': 1, 'source': 'server_native_directory_assignment', 'epoch': 1,
                'deadline': '2030-01-01T00:00:00+00:00', 'adapter_sha256': 'a' * 64,
                'volume_id': 'win-volume-' + 'b' * 64, 'directory_key': 'c' * 64, 'marker_sha256': 'd' * 64,
                'claim_token': 'hvc_' + 'e' * 43, 'parameters': {'size_bytes': 4096, 'timeout_seconds': 10},
                'resources': {key: str(uuid.uuid4()) for key in ('agent', 'device', 'volume')}}

    def test_exact_native_assignment_is_typed_and_rejects_paths_sources_and_bad_fences(self):
        packet = self.packet()
        parsed = assignment(packet)
        self.assertEqual(parsed.parameters.size_bytes, 4096)
        for changes in ({'directory': 'D:/escape'}, {'source': 'server_simulated_assignment'}, {'simulation': {}},
                        {'epoch': True}, {'epoch': 0}, {'epoch': 2**63}, {'claim_token': 'not-a-claim'},
                        {'resources': {'agent': packet['agent_id'], 'device': packet['agent_id'], 'volume': packet['device_id']}}):
            with self.assertRaises(ContractError):
                assignment({**packet, **changes})

    def test_native_parameters_are_bounded_and_never_accept_commands_or_inputs(self):
        valid = {'size_bytes': 4096, 'timeout_seconds': 1}
        self.assertEqual(parameters(valid).timeout_seconds, 1)
        for changes in ({'size_bytes': True}, {'size_bytes': 17 * 1024 * 1024}, {'size_bytes': 4095},
                        {'timeout_seconds': 0}, {'timeout_seconds': 31}, {'timeout_seconds': 1.5},
                        {'command': 'ignored'}, {'expected_artifact_id': str(uuid.uuid4())}):
            with self.assertRaises(ContractError):
                parameters({**valid, **changes})

    def test_manifest_remains_non_executable_and_comparison_is_type_strict(self):
        content = manifest('a' * 64)
        self.assertEqual(validate_manifest(content), content)
        self.assertEqual(content['input_roles'], [])
        self.assertFalse(content['execution_available'])
        for changes in ({'execution_available': True}, {'execution_available': 0}, {'source': 'simulated'}, {'schema_version': True}):
            with self.assertRaises(ContractError):
                validate_manifest({**content, **changes})
        changed = deepcopy(content)
        changed['parameter_schema']['properties']['timeout_seconds']['minimum'] = True
        with self.assertRaises(ContractError):
            validate_manifest(changed)

    def test_native_execution_v2_pins_journal_release_version_and_worker_capacity(self):
        packet = {**self.packet(), 'schema_version': 2, 'journal_id': str(uuid.uuid4()),
                  'runner_sha256': 'f' * 64, 'readiness_id': str(uuid.uuid4()), 'version_id': str(uuid.uuid4()),
                  'manifest_sha256': 'e' * 64, 'worker_resource_id': str(uuid.uuid4())}
        parsed = execution_assignment(packet)
        self.assertEqual(parsed.journal_id, packet['journal_id'])
        for changes in ({'schema_version': True}, {'schema_version': 1}, {'schema_version': 3},
                        {'worker_resource_id': packet['resources']['agent']}, {'journal_id': None},
                        {'runner_sha256': 'unverified'}, {'source': 'server_simulated_assignment'}, {'directory': 'D:/escape'}):
            with self.assertRaises(ContractError):
                execution_assignment({**packet, **changes})

    def test_only_separately_versioned_executable_manifest_can_be_allocated(self):
        with self.assertRaises(ContractError):
            validate_manifest(manifest('a' * 64), executable=True)
        content = executable_manifest('a' * 64, 'b' * 64)
        self.assertEqual(validate_manifest(content, executable=True)['plugin_version'], '0.2.0')
        with self.assertRaises(ContractError):
            validate_manifest({**content, 'execution_available': 1}, executable=True)


if __name__ == '__main__':
    unittest.main()
