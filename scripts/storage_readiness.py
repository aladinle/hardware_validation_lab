"""Fixed read-only readiness preflight; never launches storage writes or releases leases."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import sys
import uuid

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent.client import load_state
from agent.transport import AgentError, Transport
from scripts.storage_observe import probe_directory

ADAPTER_FILES = ('storage_readiness.py', 'storage_observe.py', 'storage_check.py', 'windows_storage.py', 'windows_inventory.py')
MIB = 1024 * 1024
RESERVE_BYTES = 64 * MIB
FRESHNESS_SECONDS = 30


def adapter_digest():
    """Content identity of the fixed native adapter, separate from the simulator wheel."""
    entries = {name: hashlib.sha256((Path(__file__).parent / name).read_bytes()).hexdigest() for name in ADAPTER_FILES}
    return hashlib.sha256(json.dumps(entries, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def preflight(directory, state_file, registration_id):
    credential, origin = load_state(state_file)
    transport = Transport(origin)
    route = f"/api/v1/agents/{credential['agent_id']}"
    registration_id = str(uuid.UUID(registration_id))
    config = transport.post(route + '/storage-configuration', {'registration_id': registration_id}, credential['token'])
    policy = config.get('policy')
    if (config.get('registration_id') != registration_id or not isinstance(policy, dict)
            or policy.get('adapter_sha256') != adapter_digest()):
        raise AgentError('No matching administrator-approved native adapter policy.')
    identity = {'schema_version': 1, 'registration_id': registration_id, 'policy_id': policy['id'],
                'adapter_sha256': adapter_digest(), 'platform': platform.system(),
                'python_version': list(sys.version_info[:3]), 'readiness_id': str(uuid.uuid4())}
    try:
        data = probe_directory(directory)
    except (AgentError, OSError, ValueError):
        # Report explicit local failure when contact is still possible. An outage
        # instead expires the prior preflight; neither path changes held leases.
        transport.post(route + '/storage-readiness', {**identity, 'probe_status': 'ERROR', 'observation_id': None}, credential['token'])
        raise AgentError('Local probe failed; readiness invalidated.') from None
    observation_id = str(uuid.uuid4())
    observed = transport.post(route + '/storage-observations', {
        **data, 'registration_id': registration_id, 'observation_id': observation_id,
    }, credential['token'])
    if observed.get('recorded') is not True or observed.get('registration_id') != registration_id:
        raise AgentError('Observation acknowledgement did not match this directory.')
    reply = transport.post(route + '/storage-readiness', {
        **identity, 'probe_status': 'OBSERVED', 'observation_id': observation_id,
    }, credential['token'])
    if reply.get('registration_id') != registration_id or reply.get('recorded') is not True:
        raise AgentError('Readiness acknowledgement did not match this directory.')
    return reply


def main(argv=None):
    parser = argparse.ArgumentParser(description='Send an approved read-only directory readiness preflight.')
    parser.add_argument('--directory', required=True)
    parser.add_argument('--state-file', required=True)
    parser.add_argument('--registration-id', required=True)
    args = parser.parse_args(argv)
    try:
        reply = preflight(args.directory, args.state_file, args.registration_id)
        print(json.dumps(reply, indent=2))
        return 0 if reply.get('preflight_status') == 'PRECHECK_READY' else 2
    except (AgentError, OSError, ValueError, KeyError, TypeError):
        print('Readiness preflight rejected; verify local identity, adapter approval and agent scope.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
