"""Versioned native storage contracts, separate from the approved simulator wheel."""
from dataclasses import dataclass
import json
import hashlib
from pathlib import Path
import re
from contracts.agents_v1 import timestamp
from contracts.v1 import ContractError, exact_keys, identifier

PLUGIN = 'windows_directory_storage'
MIB = 1024 * 1024
RESERVE_BYTES = 64 * MIB


def sha256(value):
    if not isinstance(value, str) or not re.fullmatch('[0-9a-f]{64}', value):
        raise ContractError('Expected a lowercase SHA-256.')
    return value


@dataclass(frozen=True)
class StorageParameters:
    size_bytes: int
    timeout_seconds: int


def parameters(value):
    exact_keys(value, {'size_bytes', 'timeout_seconds'})
    size, timeout = value['size_bytes'], value['timeout_seconds']
    if type(size) is not int or not 4096 <= size <= 16 * MIB:
        raise ContractError('Storage size must be 4096 bytes to 16 MiB.')
    if type(timeout) is not int or not 1 <= timeout <= 30:
        raise ContractError('Storage timeout must be one to thirty seconds.')
    return StorageParameters(size, timeout)


def manifest(adapter_sha256):
    return {'schema_version': 1, 'plugin': PLUGIN, 'plugin_version': '0.1.0', 'source': 'actual',
            'adapter_sha256': sha256(adapter_sha256), 'required_capabilities': ['directory_storage'],
            'input_roles': [], 'execution_available': False,
            'parameter_schema': {'type': 'object', 'properties': {
                'size_bytes': {'type': 'integer', 'minimum': 4096, 'maximum': 16 * MIB},
                'timeout_seconds': {'type': 'integer', 'minimum': 1, 'maximum': 30}},
                'required': ['size_bytes', 'timeout_seconds'], 'additionalProperties': False},
            'reserve_bytes': RESERVE_BYTES,
            'note': 'Native directory storage request; physical dispatch is disabled pending worker integration.'}


def package_digest():
    from scripts.storage_readiness import ADAPTER_FILES
    files = (*ADAPTER_FILES, 'storage_protocol.py')
    content = {name: hashlib.sha256((Path(__file__).parent / name).read_bytes()).hexdigest() for name in files}
    return hashlib.sha256(json.dumps(content, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def executable_manifest(adapter_sha256, runner_sha256):
    content = manifest(adapter_sha256)
    content.update(plugin_version='0.2.0', execution_available=True, runner_sha256=sha256(runner_sha256),
                   note='Native adapter release; dispatch requires the separately enabled journal/worker pipeline.')
    return content


def validate_manifest(value, *, executable=False):
    if not isinstance(value, dict):
        raise ContractError('Unsupported native storage manifest.')
    expected = (executable_manifest(value.get('adapter_sha256'), value.get('runner_sha256'))
                if value.get('execution_available') is True else manifest(value.get('adapter_sha256')))
    if json.dumps(value, sort_keys=True, allow_nan=False) != json.dumps(expected, sort_keys=True) or (executable and not value['execution_available']):
        raise ContractError('Unsupported native storage manifest.')
    return value


@dataclass(frozen=True)
class StorageAssignment:
    execution_id: str
    job_id: str
    run_id: str
    agent_id: str
    project_id: str
    device_id: str
    registration_id: str
    policy_id: str
    epoch: int
    deadline: str
    adapter_sha256: str
    volume_id: str
    directory_key: str
    marker_sha256: str
    claim_token: str
    parameters: StorageParameters
    # Canonical order: agent, device, volume. No host path may cross this boundary.
    resource_ids: tuple[str, str, str]


def assignment(value):
    identifiers = {'execution_id', 'job_id', 'run_id', 'agent_id', 'project_id', 'device_id', 'registration_id', 'policy_id'}
    exact_keys(value, identifiers | {'schema_version', 'source', 'epoch', 'deadline', 'adapter_sha256', 'volume_id',
        'directory_key', 'marker_sha256', 'claim_token', 'parameters', 'resources'})
    if type(value['schema_version']) is not int or value['schema_version'] != 1 or value['source'] != 'server_native_directory_assignment':
        raise ContractError('Expected a versioned native server assignment.')
    if type(value['epoch']) is not int or not 1 <= value['epoch'] < 2**63:
        raise ContractError('Expected a positive fencing epoch.')
    if not isinstance(value['claim_token'], str) or not re.fullmatch(r'hvc_[A-Za-z0-9_-]{43}', value['claim_token']):
        raise ContractError('Expected an opaque claim token.')
    if not isinstance(value['volume_id'], str) or not re.fullmatch(r'win-volume-[0-9a-f]{64}', value['volume_id']):
        raise ContractError('Expected a native volume identity.')
    exact_keys(value['resources'], {'agent', 'device', 'volume'})
    resources = tuple(identifier(value['resources'][name]) for name in ('agent', 'device', 'volume'))
    if len(set(resources)) != 3:
        raise ContractError('Require three distinct resource identities.')
    return StorageAssignment(**{key: identifier(value[key]) for key in identifiers}, epoch=value['epoch'],
        deadline=timestamp(value['deadline']), adapter_sha256=sha256(value['adapter_sha256']), volume_id=value['volume_id'],
        directory_key=sha256(value['directory_key']), marker_sha256=sha256(value['marker_sha256']),
        claim_token=value['claim_token'], parameters=parameters(value['parameters']), resource_ids=resources)


@dataclass(frozen=True)
class NativeExecutionAssignment:
    request: StorageAssignment
    journal_id: str
    runner_sha256: str
    readiness_id: str
    version_id: str
    manifest_sha256: str
    worker_resource_id: str


def execution_assignment(value):
    if not isinstance(value, dict):
        raise ContractError('Expected a native execution envelope.')
    extra = {'journal_id', 'runner_sha256', 'readiness_id', 'version_id', 'manifest_sha256', 'worker_resource_id'}
    if not extra <= value.keys() or type(value.get('schema_version')) is not int or value['schema_version'] != 2:
        raise ContractError('Expected native execution schema version 2.')
    packet = {key: value[key] for key in value if key not in extra}
    packet['schema_version'] = 1
    request = assignment(packet)
    worker = identifier(value['worker_resource_id'])
    if worker in request.resource_ids:
        raise ContractError('Worker capacity must be a distinct resource.')
    return NativeExecutionAssignment(request=request, journal_id=identifier(value['journal_id']),
        runner_sha256=sha256(value['runner_sha256']), readiness_id=identifier(value['readiness_id']),
        version_id=identifier(value['version_id']), manifest_sha256=sha256(value['manifest_sha256']), worker_resource_id=worker)
