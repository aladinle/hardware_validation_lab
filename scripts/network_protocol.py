"""Versioned loopback network assignments and immutable bounded completion evidence."""
from dataclasses import dataclass
import hashlib
import math
from pathlib import Path
import re
from contracts.agents_v1 import timestamp
from contracts.v1 import ContractError, exact_keys, identifier
from scripts.network_check import policy
from scripts.storage_protocol import canonical, sha256

SOURCE = 'server_native_network_assignment'
PLUGIN = 'loopback_http_health'


def checksum(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def package_digest():
    from scripts.storage_protocol import package_digest as storage_digest
    names = ('network_check.py', 'network_protocol.py', 'native_network_agent.py')
    return checksum({'shared_native': storage_digest(), **{name: hashlib.sha256(
        (Path(__file__).parent / name).read_bytes()).hexdigest() for name in names}})


def manifest(configuration_sha256, runner_sha256):
    return {'schema_version': 1, 'plugin': PLUGIN, 'plugin_version': '1.0.0', 'source': 'actual',
        'execution_available': True, 'configuration_sha256': sha256(configuration_sha256),
        'runner_sha256': sha256(runner_sha256), 'required_capabilities': ['loopback_http'], 'input_roles': []}


def validate_manifest(value, *, executable=True):
    if not isinstance(value, dict) or value != manifest(value.get('configuration_sha256'), value.get('runner_sha256')):
        raise ContractError('Unsupported native network manifest.')
    return value


@dataclass(frozen=True)
class NetworkAssignment:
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
    configuration_sha256: str
    claim_token: str
    parameters: dict
    resource_ids: tuple[str, str, str]


@dataclass(frozen=True)
class NetworkExecutionAssignment:
    request: NetworkAssignment
    journal_id: str
    runner_sha256: str
    readiness_id: str
    version_id: str
    manifest_sha256: str
    worker_resource_id: str


def execution_assignment(value):
    identities = {'execution_id', 'job_id', 'run_id', 'agent_id', 'project_id', 'device_id', 'registration_id', 'policy_id'}
    extra = {'journal_id', 'runner_sha256', 'readiness_id', 'version_id', 'manifest_sha256', 'worker_resource_id'}
    exact_keys(value, identities | extra | {'schema_version', 'source', 'epoch', 'deadline', 'configuration_sha256',
        'claim_token', 'parameters', 'resources'})
    if type(value['schema_version']) is not int or value['schema_version'] != 3 or value['source'] != SOURCE:
        raise ContractError('Expected native network execution schema 3.')
    if type(value['epoch']) is not int or not 1 <= value['epoch'] < 2**63:
        raise ContractError('Expected a positive network fencing epoch.')
    if not isinstance(value['claim_token'], str) or not re.fullmatch(r'hvc_[A-Za-z0-9_-]{43}', value['claim_token']):
        raise ContractError('Expected an opaque native claim.')
    selected = policy(value['parameters'])
    if checksum(selected) != sha256(value['configuration_sha256']):
        raise ContractError('Network configuration digest mismatch.')
    exact_keys(value['resources'], {'agent', 'device', 'endpoint'})
    resources = tuple(identifier(value['resources'][key]) for key in ('agent', 'device', 'endpoint'))
    worker = identifier(value['worker_resource_id'])
    if len(set(resources + (worker,))) != 4:
        raise ContractError('Network ownership requires four distinct resources.')
    request = NetworkAssignment(**{key: identifier(value[key]) for key in identities}, epoch=value['epoch'],
        deadline=timestamp(value['deadline']), configuration_sha256=value['configuration_sha256'],
        claim_token=value['claim_token'], parameters=selected, resource_ids=resources)
    return NetworkExecutionAssignment(request=request, **{key: identifier(value[key]) for key in
        ('journal_id', 'readiness_id', 'version_id', 'worker_resource_id')},
        runner_sha256=sha256(value['runner_sha256']), manifest_sha256=sha256(value['manifest_sha256']))


def error_report(packet, outcome='ERROR', cleanup='UNKNOWN'):
    return {'schema_version': 1, 'source': 'actual_loopback_http', 'hardware_readiness': 'NOT_EVALUATED',
        'policy': packet['parameters'], 'policy_sha256': packet['configuration_sha256'],
        'outcome': outcome, 'evaluation_status': 'NOT_EVALUATED', 'cleanup_status': cleanup,
        'reason': 'NATIVE_CONTROL_OR_PROCESS_UNCERTAIN', 'requests_started': 0, 'requests_completed': 0,
        'sent_bytes': 0, 'received_bytes': 0, 'samples': [], 'duration_seconds': 0}


def completion(packet, report, basis):
    stopped = basis != 'UNCERTAIN'
    return {'schema_version': 1, **{key: packet[key] for key in ('execution_id', 'epoch', 'journal_id', 'runner_sha256')},
        'assignment_sha256': checksum(packet), **{key: report[key] for key in ('outcome', 'evaluation_status', 'cleanup_status')},
        'evidence_status': 'COMPLETE', 'termination_confirmed': stopped,
        'quarantine_required': not stopped or report['cleanup_status'] != 'COMPLETE', 'process_basis': basis,
        'duration_seconds': report['duration_seconds'], 'report': report}


def validate_completion(value, packet):
    execution_assignment(packet)
    exact_keys(value, {'schema_version', 'execution_id', 'epoch', 'journal_id', 'runner_sha256', 'assignment_sha256',
        'outcome', 'evaluation_status', 'cleanup_status', 'evidence_status', 'termination_confirmed',
        'quarantine_required', 'process_basis', 'duration_seconds', 'report'})
    if (type(value['schema_version']) is not int or value['schema_version'] != 1 or type(value['epoch']) is not int
            or any(value[key] != packet[key] for key in ('execution_id', 'epoch', 'journal_id', 'runner_sha256'))
            or value['assignment_sha256'] != checksum(packet) or len(canonical(value)) > 65536):
        raise ContractError('Network completion differs from its original assignment.')
    if (value['outcome'] not in ('PASS', 'FAIL', 'ERROR', 'CANCELLED', 'TIMEOUT')
            or value['cleanup_status'] not in ('COMPLETE', 'UNKNOWN') or value['evidence_status'] != 'COMPLETE'
            or type(value['termination_confirmed']) is not bool or type(value['quarantine_required']) is not bool
            or value['process_basis'] not in ('WINDOWS_JOB_EMPTY', 'NO_LAUNCH_INTENT', 'UNCERTAIN')
            or value['termination_confirmed'] != (value['process_basis'] != 'UNCERTAIN')
            or value['quarantine_required'] != (not value['termination_confirmed'] or value['cleanup_status'] != 'COMPLETE')):
        raise ContractError('Invalid network termination/cleanup evidence.')
    duration = value['duration_seconds']
    if type(duration) not in (int, float) or not math.isfinite(duration) or not 0 <= duration <= 120:
        raise ContractError('Invalid bounded network duration.')
    report = value['report']
    required = {'schema_version', 'source', 'hardware_readiness', 'policy', 'policy_sha256', 'outcome', 'evaluation_status',
        'cleanup_status', 'reason', 'requests_started', 'requests_completed', 'sent_bytes', 'received_bytes', 'samples', 'duration_seconds'}
    exact_keys(report, required, {'observed_at', 'platform', 'python_version'})
    selected = policy(report['policy'])
    if (type(report['schema_version']) is not int or report['schema_version'] != 1 or report['source'] != 'actual_loopback_http'
            or report['hardware_readiness'] != 'NOT_EVALUATED' or selected != packet['parameters']
            or report['policy_sha256'] != packet['configuration_sha256'] or checksum(selected) != report['policy_sha256']
            or any(report[key] != value[key] for key in ('outcome', 'evaluation_status', 'cleanup_status', 'duration_seconds'))):
        raise ContractError('Network report scope or status mismatch.')
    for key, maximum in (('requests_started', selected['requests']), ('requests_completed', selected['requests']),
                         ('sent_bytes', 512 * selected['requests']), ('received_bytes', selected['response_limit_bytes'] * selected['requests'])):
        if type(report[key]) is not int or not 0 <= report[key] <= maximum:
            raise ContractError('Network report exceeds approved traffic bounds.')
    if report['requests_completed'] > report['requests_started'] or not isinstance(report['samples'], list) or len(report['samples']) != report['requests_completed']:
        raise ContractError('Invalid network sample counts.')
    matches = []
    for sample in report['samples']:
        exact_keys(sample, {'status', 'body_bytes', 'body_sha256', 'duration_seconds'})
        if (type(sample['status']) is not int or not 200 <= sample['status'] <= 599
                or type(sample['body_bytes']) is not int or not 0 <= sample['body_bytes'] <= selected['response_limit_bytes']
                or type(sample['duration_seconds']) not in (int, float) or not math.isfinite(sample['duration_seconds'])
                or not 0 <= sample['duration_seconds'] <= duration):
            raise ContractError('Invalid network sample metrics.')
        sha256(sample['body_sha256'])
        matches.append(sample['status'] == selected['expected_status'] and sample['body_sha256'] == selected['expected_sha256'])
    if (sum(sample['body_bytes'] for sample in report['samples']) > report['received_bytes']
            or report['received_bytes'] > selected['response_limit_bytes'] * report['requests_started']
            or report['sent_bytes'] > 512 * report['requests_started']):
        raise ContractError('Network aggregate bytes contradict the recorded requests/samples.')
    reasons = ('RESPONSE_MATCH', 'RESPONSE_MISMATCH', 'CONNECTION_OR_IO_ERROR', 'CANCELLATION_REQUESTED',
        'NETWORK_TIMEOUT', 'RESPONSE_LIMIT_REACHED', 'UNSUPPORTED_OR_INCOMPLETE_HTTP', 'NATIVE_CONTROL_OR_PROCESS_UNCERTAIN')
    if report['reason'] not in reasons:
        raise ContractError('Unsupported network diagnostic.')
    evaluated = value['outcome'] in ('PASS', 'FAIL')
    if value['evaluation_status'] != ('EVALUATED' if evaluated else 'NOT_EVALUATED'):
        raise ContractError('Network assertion and infrastructure outcomes must remain separate.')
    if evaluated and (value['process_basis'] != 'WINDOWS_JOB_EMPTY' or not matches or report['sent_bytes'] == 0):
        raise ContractError('Network evaluation requires actual bounded IO and confirmed stopped child.')
    if value['outcome'] == 'PASS' and (len(matches) != selected['requests'] or not all(matches) or report['reason'] != 'RESPONSE_MATCH'):
        raise ContractError('PASS contradicts network samples.')
    if value['outcome'] == 'FAIL' and (all(matches) or report['reason'] != 'RESPONSE_MISMATCH'):
        raise ContractError('FAIL requires a measured assertion mismatch.')
    if value['process_basis'] == 'NO_LAUNCH_INTENT' and (report['sent_bytes'] or report['received_bytes'] or report['requests_started']):
        raise ContractError('Unstarted network work cannot report IO.')
    return value


def human_report(report):
    return ('Native loopback HTTP health\n' + f"Outcome: {report['outcome']}\nEvaluation: {report['evaluation_status']}\n"
        + f"Requests: {report['requests_completed']}/{report['policy']['requests']}\n"
        + f"Sent/received bytes: {report['sent_bytes']}/{report['received_bytes']}\n"
        + 'Hardware readiness: NOT_EVALUATED\n')
