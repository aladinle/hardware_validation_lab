"""Read a configured local directory identity and optionally attest it to its agent scope."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import ntpath
from pathlib import Path
import platform
import subprocess
import sys
import uuid

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent.client import load_state
from agent.transport import AgentError, Transport
from scripts.storage_check import validated_marker
from scripts.windows_storage import directory_path, WindowsStorage


def inspect_directory(directory):
    storage = WindowsStorage()
    with storage.pinned_directory(directory) as root:
        volume = storage.volume(root)
        with validated_marker(storage, root, volume) as raw:
            return {'schema_version': 1, **volume,
                    'directory_key': hashlib.sha256(ntpath.normcase(root).encode()).hexdigest(),
                    'marker_sha256': hashlib.sha256(raw).hexdigest(),
                    'observed_at': datetime.now(timezone.utc).isoformat()}


def probe_directory(directory):
    if platform.system() != 'Windows':
        raise AgentError('Directory observation requires Windows.')
    directory = directory_path(directory)
    try:
        process = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--directory', directory, '--probe'],
                                 capture_output=True, timeout=10, creationflags=subprocess.CREATE_NO_WINDOW)
    except subprocess.TimeoutExpired:
        raise AgentError('The directory observation exceeded its deadline.') from None
    if process.returncode != 0 or len(process.stdout) > 65536:
        raise AgentError('The local directory identity could not be verified.')
    data = json.loads(process.stdout)
    if not isinstance(data, dict) or set(data) != {'schema_version', 'volume_id', 'directory_key', 'marker_sha256',
                                                'total_bytes', 'available_bytes', 'observed_at'}:
        raise AgentError('The local observation returned an invalid schema.')
    return data


def main(argv=None):
    parser = argparse.ArgumentParser(description='Inspect a local storage directory or send a scoped read-only agent observation.')
    parser.add_argument('--directory', required=True)
    parser.add_argument('--state-file')
    parser.add_argument('--registration-id')
    parser.add_argument('--probe', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if bool(args.state_file) != bool(args.registration_id):
        parser.error('Provide --state-file and --registration-id together.')
    try:
        if platform.system() != 'Windows':
            print(json.dumps({'schema_version': 1, 'status': 'UNSUPPORTED', 'hardware_readiness': 'NOT_EVALUATED'}))
            return 2
        if args.probe:
            print(json.dumps(inspect_directory(directory_path(args.directory))))
            return 0
        if args.state_file:
            credential, origin = load_state(args.state_file)
            registration_id = str(uuid.UUID(args.registration_id))
        data = probe_directory(args.directory)
        if args.state_file:
            reply = Transport(origin).post(f"/api/v1/agents/{credential['agent_id']}/storage-observations",
                {**data, 'registration_id': registration_id, 'observation_id': str(uuid.uuid4())}, credential['token'])
            if reply.get('registration_id') != registration_id or reply.get('recorded') is not True:
                raise AgentError('The observation acknowledgement did not match this registration.')
            print(json.dumps(reply, indent=2))
        else:
            print(json.dumps({key: data[key] for key in ('schema_version', 'volume_id', 'directory_key', 'marker_sha256')}, indent=2))
        return 0
    except (OSError, ValueError, AgentError):
        print('Directory observation was rejected. Verify the local identity, credential and project registration.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
