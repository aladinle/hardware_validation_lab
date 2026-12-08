"""One-shot, journaled Windows loopback worker using reviewed native containment."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import sys
import uuid

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent.client import load_state
from agent.runner import bounded_read, safe_path
from agent.transport import AgentError, Transport
from contracts.runner_v1 import strict_json
from contracts.v1 import ContractError
from scripts import network_protocol as protocol
from scripts.native_storage_agent import execute
from scripts.native_storage_journal import NativeJournal
from scripts.network_check import check_network, policy


def local_policy(path):
    return policy(strict_json(bounded_read(path, 8192)))


def preflight(config_file, state_file, registration_id):
    selected = local_policy(config_file)
    credential, origin = load_state(state_file)
    transport = Transport(origin)
    route = f"/api/v1/agents/{credential['agent_id']}"
    reply = transport.post(route + '/network-configuration', {'registration_id': registration_id}, credential['token'])
    if (reply.get('registration_id') != registration_id or reply.get('configuration') != selected
            or reply.get('configuration_sha256') != protocol.checksum(selected) or reply.get('runner_sha256') != protocol.package_digest()):
        raise AgentError('Preserve the locally configured endpoint and reviewed native release.')
    return transport.post(route + '/network-readiness', {'registration_id': registration_id, 'policy_id': reply['policy_id'],
        'configuration_sha256': protocol.checksum(selected), 'runner_sha256': protocol.package_digest(),
        'readiness_id': str(uuid.uuid4()), 'observed_at': datetime.now(timezone.utc).isoformat(),
        'platform': platform.system(), 'python_version': list(sys.version_info[:3])}, credential['token'])


def run_once(config_file, state_file, journal_root, registration_id):
    if platform.system() != 'Windows':
        raise AgentError('Network process containment requires the reviewed Windows worker.')
    config_file = str(safe_path(config_file))
    credential, origin = load_state(state_file)
    transport = Transport(origin)
    route = f"/api/v1/agents/{credential['agent_id']}"
    journal = NativeJournal(journal_root, {'origin': origin, 'agent_id': credential['agent_id'],
        'project_id': credential['project_id'], 'registration_id': registration_id, 'configuration_file': config_file},
        parse_assignment=protocol.execution_assignment, check_completion=protocol.validate_completion)
    with journal.locked():
        row = journal.pending()
        if row is None:
            preflight(config_file, state_file, registration_id)
            reply = transport.post(route + '/network-poll', {'schema_version': 2, 'journal_id': journal.journal_id,
                'runner_sha256': protocol.package_digest(), 'platform': 'Windows'}, credential['token'])
            packet = reply.get('assignment') or reply.get('reconciliation')
            if packet is None:
                return {'assignment_received': False, 'journal_id': journal.journal_id}
            parsed = protocol.execution_assignment(packet)
            if (parsed.request.agent_id != credential['agent_id'] or parsed.request.project_id != credential['project_id']
                    or parsed.request.registration_id != registration_id):
                raise AgentError('Network assignment differs from the configured native scope.')
            row = journal.accept(packet)
            if reply.get('ever_claimed') is True or reply.get('state') in ('running', 'completed'):
                journal.complete(packet, protocol.completion(packet, protocol.error_report(packet), 'UNCERTAIN'))
                row = journal.pending()
        packet = strict_json(row['packet'])
        identity = {key: packet[key] for key in ('execution_id', 'epoch', 'claim_token')}
        state = journal.take(packet['execution_id'])

        def control(ack):
            reply = transport.post(route + '/network-control', {**identity, 'acknowledge': ack}, credential['token'])
            if (reply.get('execution_id'), reply.get('epoch')) != (packet['execution_id'], packet['epoch']) or type(reply.get('cancel_requested')) is not bool:
                raise AgentError('Network control identity mismatch.')
            return reply

        if state == 'UNCERTAIN':
            value = journal.complete(packet, protocol.completion(packet, protocol.error_report(packet), 'UNCERTAIN'))
        elif state == 'ACCEPTED':
            claimed = transport.post(route + '/network-claim', identity, credential['token'])
            if (claimed.get('execution_id'), claimed.get('epoch')) != (packet['execution_id'], packet['epoch']) or type(claimed.get('launch_allowed')) is not bool:
                raise AgentError('Network claim identity mismatch.')
            if claimed['launch_allowed']:
                value = execute(journal, packet, None, control, protocol=protocol, child_script=Path(__file__).resolve(),
                    child_context={'config_file': config_file})
            else:
                value = protocol.completion(packet, protocol.error_report(packet, 'CANCELLED', 'COMPLETE'), 'NO_LAUNCH_INTENT')
            value = journal.complete(packet, value)
        else:
            value = strict_json(row['completion'])
        sha = protocol.checksum(value)
        reply = transport.post(route + '/network-result', {**identity, 'completion': value, 'completion_sha256': sha}, credential['token'])
        if (reply.get('execution_id'), reply.get('completion_sha256'), reply.get('evidence_acknowledged')) != (packet['execution_id'], sha, True):
            raise AgentError('Preserve the original network journal for result reconciliation.')
        journal.acknowledge(packet['execution_id'], sha)
        released = False
        if value['termination_confirmed'] and value['cleanup_status'] == 'COMPLETE':
            fresh = preflight(config_file, state_file, registration_id)
            reply = transport.post(route + '/network-release', {**identity, 'completion_sha256': sha,
                'readiness_id': fresh['readiness_id']}, credential['token'])
            if (reply.get('execution_id'), reply.get('completion_sha256'), reply.get('leases_released')) != (packet['execution_id'], sha, True):
                raise AgentError('Preserve the original network journal for release reconciliation.')
            journal.acknowledge(packet['execution_id'], sha, released=True)
            released = True
        return {'execution_id': packet['execution_id'], 'outcome': value['outcome'], 'evidence_acknowledged': True, 'leases_released': released}


def main(argv=None):
    parser = argparse.ArgumentParser(description='One bounded network poll/replay using an independently configured local endpoint.')
    parser.add_argument('--config'); parser.add_argument('--state-file'); parser.add_argument('--journal-root'); parser.add_argument('--registration-id')
    parser.add_argument('--child', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    try:
        if args.child:
            request = strict_json(sys.stdin.buffer.readline(65537))
            packet = request['packet']
            protocol.execution_assignment(packet)
            selected = local_policy(request['config_file'])
            if selected != packet['parameters'] or protocol.checksum(selected) != packet['configuration_sha256']:
                raise AgentError('Local endpoint differs from the original approved assignment.')
            result = check_network(selected, cancel=lambda: Path(request['cancel_file']).exists())
        else:
            if not all((args.config, args.state_file, args.journal_root, args.registration_id)):
                parser.error('Provide local config, state, original journal and registration ID.')
            result = run_once(args.config, args.state_file, args.journal_root, args.registration_id)
        print(json.dumps(result, indent=2))
        if result.get('assignment_received') is False:
            return 0
        if not args.child and not result.get('leases_released'):
            return 2
        return {'PASS': 0, 'FAIL': 1}.get(result.get('outcome'), 2)
    except (OSError, ValueError, ContractError, AgentError):
        print('Network agent stopped or awaiting reconciliation; preserve its original journal and configuration.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
