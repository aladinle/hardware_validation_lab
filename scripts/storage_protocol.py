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
    files = (*ADAPTER_FILES, 'storage_protocol.py', 'native_storage_journal.py', 'native_storage_agent.py')
    content = {name: hashlib.sha256((Path(__file__).parent / name).read_bytes()).hexdigest() for name in files}
    root = Path(__file__).resolve().parent.parent
    # The native release reuses the already-reviewed containment/transport
    # primitives. Pin their shipped source too, without modifying the simulator wheel.
    content.update({str(path.relative_to(root)).replace('\\', '/'): hashlib.sha256(path.read_bytes()).hexdigest()
                    for package in ('agent', 'contracts', 'workloads') for path in (root / package).glob('*.py')})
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


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def human_report(report):
    return ('Native Windows directory storage\n'
            f"Outcome: {report['outcome']}\nEvaluation: {report['evaluation_status']}\nCleanup: {report['cleanup_status']}\n"
            f"Written/read bytes: {report.get('written_bytes', 0)}/{report.get('read_bytes', 0)}\n"
            f"SHA-256 written: {report.get('sha256_written')}\nSHA-256 read: {report.get('sha256_read')}\n"
            'Hardware readiness: NOT_EVALUATED\n')


def validate_completion(value, packet):
    parsed = execution_assignment(packet)
    exact_keys(value, {'schema_version', 'execution_id', 'epoch', 'journal_id', 'runner_sha256', 'assignment_sha256',
        'outcome', 'evaluation_status', 'cleanup_status', 'evidence_status', 'termination_confirmed',
        'quarantine_required', 'process_basis', 'duration_seconds', 'report'})
    if (type(value['schema_version']) is not int or value['schema_version'] != 1
            or value['execution_id'] != parsed.request.execution_id or type(value['epoch']) is not int or value['epoch'] != parsed.request.epoch
            or value['journal_id'] != parsed.journal_id or value['runner_sha256'] != parsed.runner_sha256
            or value['assignment_sha256'] != hashlib.sha256(canonical(packet)).hexdigest()):
        raise ContractError('Completion identity differs from its original assignment.')
    if (value['outcome'] not in ('PASS', 'FAIL', 'ERROR', 'CANCELLED', 'TIMEOUT')
            or value['evaluation_status'] not in ('EVALUATED', 'NOT_EVALUATED')
            or value['cleanup_status'] not in ('COMPLETE', 'UNKNOWN') or value['evidence_status'] != 'COMPLETE'
            or type(value['termination_confirmed']) is not bool or type(value['quarantine_required']) is not bool):
        raise ContractError('Invalid native result status.')
    import math
    if type(value['duration_seconds']) not in (int, float) or not math.isfinite(value['duration_seconds']) or not 0 <= value['duration_seconds'] <= 120:
        raise ContractError('Invalid native measured duration.')
    if value['process_basis'] not in ('WINDOWS_JOB_EMPTY', 'NO_LAUNCH_INTENT', 'UNCERTAIN'):
        raise ContractError('Unknown process termination basis.')
    if value['termination_confirmed'] != (value['process_basis'] != 'UNCERTAIN'):
        raise ContractError('Termination requires confirmed process containment or no launch intent.')
    unsafe = not value['termination_confirmed'] or value['cleanup_status'] != 'COMPLETE'
    if value['quarantine_required'] is not unsafe:
        raise ContractError('Uncertain process or cleanup requires quarantine.')
    report = value['report']
    allowed = {'schema_version', 'source', 'observed_at', 'outcome', 'evaluation_status', 'cleanup_status', 'hardware_readiness',
        'requested_bytes', 'written_bytes', 'read_bytes', 'timeout_seconds', 'sha256_written', 'sha256_read', 'reason',
        'winerror', 'duration_seconds', 'volume_id', 'directory_key', 'marker_sha256', 'total_bytes', 'available_bytes',
        'capacity_scope', 'temporary_file'}
    if (not isinstance(report, dict) or set(report) - allowed or len(canonical(value)) > 65536
            or report.get('source') != 'windows_directory_storage' or report.get('hardware_readiness') != 'NOT_EVALUATED'
            or any(report.get(key) != value[key] for key in ('outcome', 'evaluation_status', 'cleanup_status'))):
        raise ContractError('Invalid bounded native evidence schema.')
    if type(report.get('schema_version')) is not int or report['schema_version'] != 1:
        raise ContractError('Invalid native report version.')
    if report.get('requested_bytes') != parsed.request.parameters.size_bytes or report.get('timeout_seconds') != parsed.request.parameters.timeout_seconds:
        raise ContractError('Report bounds differ from the approved request.')
    for key in ('written_bytes', 'read_bytes'):
        if type(report.get(key)) is not int or not 0 <= report[key] <= parsed.request.parameters.size_bytes:
            raise ContractError('Invalid native report byte counts.')
    if report.get('reason') not in ('MATCH', 'CONTENT_MISMATCH', 'CANCELLED', 'TIMEOUT', 'STORAGE_REJECTED',
                                   'IO_OR_CONFIGURATION_ERROR', 'NATIVE_CONTROL_OR_PROCESS_UNCERTAIN'):
        raise ContractError('Invalid native diagnostic reason.')
    if 'temporary_file' in report and (not isinstance(report['temporary_file'], str) or not re.fullmatch(r'hvl-check-[0-9a-f]{32}\.bin', report['temporary_file'])):
        raise ContractError('Evidence may name only the owned temporary file, never a host path.')
    if value['process_basis'] == 'NO_LAUNCH_INTENT' and (report['written_bytes'] or report['read_bytes']):
        raise ContractError('Unstarted work cannot report storage IO.')
    if value['outcome'] in ('PASS', 'FAIL'):
        if value['evaluation_status'] != 'EVALUATED' or value['process_basis'] != 'WINDOWS_JOB_EMPTY':
            raise ContractError('Evaluated IO requires confirmed native process completion.')
        if report.get('requested_bytes') != parsed.request.parameters.size_bytes:
            raise ContractError('Report size differs from the approved request.')
        for key in ('written_bytes', 'read_bytes'):
            if type(report.get(key)) is not int or not 0 <= report[key] <= report['requested_bytes']:
                raise ContractError('Invalid bounded byte count.')
        for key in ('sha256_written', 'sha256_read'):
            sha256(report.get(key))
        for key in ('volume_id', 'directory_key', 'marker_sha256'):
            if report.get(key) != getattr(parsed.request, key):
                raise ContractError('Evaluated IO used a different directory identity.')
        if value['outcome'] == 'PASS' and (report['written_bytes'] != report['requested_bytes'] or report['read_bytes'] != report['requested_bytes']
                or report['sha256_written'] != report['sha256_read']):
            raise ContractError('PASS contradicts checksum or byte counts.')
    elif value['evaluation_status'] != 'NOT_EVALUATED':
        raise ContractError('Infrastructure outcomes are not evaluated assertions.')
    return value
