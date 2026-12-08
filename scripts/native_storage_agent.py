"""Native one-shot agent: durable intent, contained child, immutable result replay."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent.client import load_state
from agent.transport import AgentError, Transport
from agent.process_tree import WindowsTree
from agent.runner import safe_path, bounded_read
from contracts.runner_v1 import Limits, strict_json
from contracts.v1 import ContractError
from scripts.native_storage_journal import NativeJournal
from scripts.storage_check import check_storage
from scripts.storage_readiness import preflight
from scripts.storage_protocol import canonical, execution_assignment, package_digest, validate_completion
from scripts.windows_storage import directory_path


def completion(packet, report, basis):
    report = dict(report)
    report.pop('directory', None)
    stopped = basis != 'UNCERTAIN'
    return {'schema_version': 1, 'execution_id': packet['execution_id'], 'epoch': packet['epoch'],
        'journal_id': packet['journal_id'], 'runner_sha256': packet['runner_sha256'],
        'assignment_sha256': hashlib.sha256(canonical(packet)).hexdigest(),
        **{key: report[key] for key in ('outcome', 'evaluation_status', 'cleanup_status')},
        'evidence_status': 'COMPLETE', 'termination_confirmed': stopped,
        'quarantine_required': not stopped or report['cleanup_status'] != 'COMPLETE', 'process_basis': basis,
        'duration_seconds': report.get('duration_seconds', 0), 'report': report}


def error_report(packet, outcome='ERROR', cleanup='UNKNOWN'):
    return {'schema_version': 1, 'source': 'windows_directory_storage', 'outcome': outcome,
        'evaluation_status': 'NOT_EVALUATED', 'cleanup_status': cleanup, 'hardware_readiness': 'NOT_EVALUATED',
        'requested_bytes': packet['parameters']['size_bytes'], 'written_bytes': 0, 'read_bytes': 0,
        'timeout_seconds': packet['parameters']['timeout_seconds'], 'reason': 'NATIVE_CONTROL_OR_PROCESS_UNCERTAIN'}


def execute(journal, packet, directory, control, *, protocol=None, child_script=None, child_context=None):
    parse = protocol.execution_assignment if protocol else execution_assignment
    release_digest = protocol.package_digest if protocol else package_digest
    finish = protocol.completion if protocol else completion
    failed = protocol.error_report if protocol else error_report
    validate = protocol.validate_completion if protocol else validate_completion
    parse(packet)
    execution_id = packet['execution_id']
    if packet['runner_sha256'] != release_digest():
        raise ContractError('The installed release differs from the original assignment.')
    stopped_before = control(False)['cancel_requested']
    if stopped_before:
        control(True)
        return finish(packet, failed(packet, 'CANCELLED', 'COMPLETE'), 'NO_LAUNCH_INTENT')
    work = safe_path(journal.root / execution_id)
    work.mkdir(exist_ok=True, mode=0o700)
    cancel_file = safe_path(work / 'cancel')
    stdout_path, stderr_path = safe_path(work / 'stdout.json'), safe_path(work / 'stderr.bin')
    timeout = packet['parameters']['timeout_seconds']
    tree = WindowsTree(Limits(cpu_seconds=timeout + 10, memory_mb=128, processes=2).validate())
    process = None
    basis, forced, stop_reason, attached = 'UNCERTAIN', False, 'ERROR', False
    started = time.monotonic()
    try:
        journal.intent(execution_id)
        with stdout_path.open('xb') as stdout, stderr_path.open('xb') as stderr:
            process = subprocess.Popen([sys.executable, '-I', str(child_script or Path(__file__).resolve()), '--child'],
                stdin=subprocess.PIPE, stdout=stdout, stderr=stderr, **tree.spawn_options())
            tree.attach(process)
            attached = True
            journal.spawned(execution_id, process)
            tree.resume(process)
            # The child is contained but waits on stdin: recheck the server fence
            # at this final IO gate, after the durable spawn record exists.
            if control(False)['cancel_requested']:
                control(True)
                with cancel_file.open('xb') as signal:
                    signal.write(b'cancel'); signal.flush(); os.fsync(signal.fileno())
            context = child_context if child_context is not None else {'directory': directory}
            process.stdin.write(canonical({'packet': packet, **context, 'cancel_file': str(cancel_file)}) + b'\n')
            process.stdin.close()
            next_check, requested_at = 0, None
            while process.poll() is None:
                now = time.monotonic()
                if now >= next_check and requested_at is None:
                    try:
                        requested = control(False)['cancel_requested']
                        if requested:
                            control(True)
                    except (AgentError, OSError, ValueError, ContractError):
                        requested = True
                    if requested:
                        requested_at, stop_reason = now, 'CANCELLED'
                    next_check = now + .2
                if now - started > timeout + 5 and requested_at is None:
                    requested_at, stop_reason = now, 'TIMEOUT'
                if stdout_path.stat().st_size > 65536 or stderr_path.stat().st_size > 8192:
                    requested_at, stop_reason = requested_at or now, 'ERROR'
                if requested_at is not None:
                    if not cancel_file.exists():
                        with cancel_file.open('xb') as signal:
                            signal.write(b'cancel'); signal.flush(); os.fsync(signal.fileno())
                    if now - requested_at > .5:
                        tree.stop(); forced = True
                        break
                time.sleep(.02)
            process.wait(timeout=5)
        if tree.wait_empty():
            basis = 'WINDOWS_JOB_EMPTY'
        if not forced and basis == 'WINDOWS_JOB_EMPTY' and process.returncode in (0, 1, 2):
            report = strict_json(bounded_read(stdout_path, 65536))
            value = finish(packet, report, basis)
            validate(value, packet)
            return value
    except (OSError, ValueError, subprocess.SubprocessError, KeyboardInterrupt):
        if process is not None:
            try:
                tree.stop()
                if process.poll() is None:
                    process.kill()
                process.wait(timeout=5)
                if attached and tree.wait_empty():
                    basis = 'WINDOWS_JOB_EMPTY'
            except (OSError, subprocess.SubprocessError):
                pass
    finally:
        tree.close()
    report = failed(packet, stop_reason)
    report['duration_seconds'] = min(120, round(time.monotonic() - started, 6))
    return finish(packet, report, basis)


def run_once(directory, state_file, journal_root, registration_id):
    if platform.system() != 'Windows':
        raise AgentError('Native storage execution requires Windows.')
    directory = directory_path(directory)
    credential, origin = load_state(state_file)
    journal = NativeJournal(journal_root, {'origin': origin, 'agent_id': credential['agent_id'], 'project_id': credential['project_id'],
        'registration_id': registration_id, 'directory': directory})
    transport = Transport(origin)
    route = f"/api/v1/agents/{credential['agent_id']}"
    with journal.locked():
        row = journal.pending()
        if row is None:
            preflight(directory, state_file, registration_id)
            reply = transport.post(route + '/native-poll', {'schema_version': 2, 'journal_id': journal.journal_id,
                'runner_sha256': package_digest(), 'platform': 'Windows'}, credential['token'])
            packet = reply.get('assignment') or reply.get('reconciliation')
            if packet is None:
                return {'assignment_received': False, 'journal_id': journal.journal_id}
            parsed = execution_assignment(packet)
            if (parsed.request.agent_id != credential['agent_id'] or parsed.request.project_id != credential['project_id']
                    or parsed.request.registration_id != registration_id):
                raise AgentError('Assignment differs from the configured native scope.')
            row = journal.accept(packet)
            if reply.get('ever_claimed') is True or reply.get('state') in ('running', 'completed'):
                # A durable ACCEPTED record would exist before any prior claim.
                # A backend claim with no local record is ledger loss, not a retry.
                journal.complete(packet, completion(packet, error_report(packet), 'UNCERTAIN'))
                row = journal.pending()
        packet = strict_json(row['packet'])
        identity = {key: packet[key] for key in ('execution_id', 'epoch', 'claim_token')}
        state = journal.take(packet['execution_id'])

        def control(ack):
            reply = transport.post(route + '/native-control', {**identity, 'acknowledge': ack}, credential['token'])
            if (reply.get('execution_id'), reply.get('epoch')) != (packet['execution_id'], packet['epoch']) or type(reply.get('cancel_requested')) is not bool:
                raise AgentError('Native control identity mismatch.')
            return reply

        if state == 'UNCERTAIN':
            value = journal.complete(packet, completion(packet, error_report(packet), 'UNCERTAIN'))
        elif state == 'ACCEPTED':
            claimed = transport.post(route + '/native-claim', identity, credential['token'])
            if (claimed.get('execution_id'), claimed.get('epoch')) != (packet['execution_id'], packet['epoch']) or type(claimed.get('launch_allowed')) is not bool:
                raise AgentError('Native claim acknowledgement mismatch.')
            if claimed['launch_allowed']:
                value = execute(journal, packet, directory, control)
            else:
                value = completion(packet, error_report(packet, 'CANCELLED', 'COMPLETE'), 'NO_LAUNCH_INTENT')
            value = journal.complete(packet, value)
        else:
            value = strict_json(row['completion'])
        sha = hashlib.sha256(canonical(value)).hexdigest()
        reply = transport.post(route + '/native-result', {**identity, 'completion': value, 'completion_sha256': sha}, credential['token'])
        if (reply.get('execution_id'), reply.get('completion_sha256'), reply.get('evidence_acknowledged')) != (packet['execution_id'], sha, True):
            raise AgentError('Native evidence acknowledgement mismatch; preserve journal for retry.')
        journal.acknowledge(packet['execution_id'], sha)
        released = False
        if value['termination_confirmed'] and value['cleanup_status'] == 'COMPLETE':
            fresh = preflight(directory, state_file, registration_id)
            reply = transport.post(route + '/native-release', {**identity, 'completion_sha256': sha, 'readiness_id': fresh['readiness_id']}, credential['token'])
            if (reply.get('execution_id'), reply.get('completion_sha256'), reply.get('leases_released')) != (packet['execution_id'], sha, True):
                raise AgentError('Release acknowledgement mismatch; retain original journal.')
            journal.acknowledge(packet['execution_id'], sha, released=True)
            released = True
        return {'execution_id': packet['execution_id'], 'outcome': value['outcome'], 'evidence_acknowledged': True, 'leases_released': released}


def main(argv=None):
    parser = argparse.ArgumentParser(description='One bounded native storage agent poll/replay; never accepts a server-supplied host path.')
    parser.add_argument('--directory'); parser.add_argument('--state-file'); parser.add_argument('--journal-root'); parser.add_argument('--registration-id')
    parser.add_argument('--child', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    try:
        if args.child:
            request = strict_json(sys.stdin.buffer.readline(65537))
            packet = request['packet']; parsed = execution_assignment(packet)
            report = check_storage(request['directory'], parsed.request.parameters.size_bytes, parsed.request.parameters.timeout_seconds,
                cancel=lambda: Path(request['cancel_file']).exists(),
                expected_identity={key: packet[key] for key in ('volume_id', 'directory_key', 'marker_sha256')})
            print(json.dumps(report))
            return {'PASS': 0, 'FAIL': 1}.get(report['outcome'], 2)
        if not all((args.directory, args.state_file, args.journal_root, args.registration_id)):
            parser.error('Provide directory, state file, journal root and registration ID.')
        result = run_once(args.directory, args.state_file, args.journal_root, args.registration_id)
        print(json.dumps(result, indent=2))
        if result.get('assignment_received') is False:
            return 0
        if not result.get('leases_released'):
            return 2
        return {'PASS': 0, 'FAIL': 1}.get(result.get('outcome'), 2)
    except (OSError, ValueError, AgentError, ContractError):
        print('Native agent stopped or awaiting reconciliation. Preserve its journal and retry with the same configuration.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
