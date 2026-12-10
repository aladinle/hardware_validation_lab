"""Declared-duration Windows directory IO with bounded workers and measured resources."""
import argparse
import ctypes as c
from ctypes import wintypes as w
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent.process_tree import Extended, WindowsTree
from agent.runner import bounded_read, safe_path
from contracts.runner_v1 import Limits, strict_json
from scripts.storage_check import check_storage, initialize_directory, MIB
from scripts.storage_observe import probe_directory
from scripts.storage_protocol import package_digest

ROOT = Path(__file__).resolve().parents[1]
DISK_CAP = 32 * MIB


class Memory(c.Structure):
    _fields_ = [('size', w.DWORD), ('faults', w.DWORD)] + [(name, c.c_size_t) for name in
        ('peak_working', 'working', 'peak_paged', 'paged', 'peak_nonpaged', 'nonpaged', 'commit', 'peak_commit')]


def own_memory():
    api = c.WinDLL('psapi', use_last_error=True)
    api.GetProcessMemoryInfo.argtypes = [w.HANDLE, c.c_void_p, w.DWORD]
    info = Memory()
    info.size = c.sizeof(info)
    if not api.GetProcessMemoryInfo(w.HANDLE(-1), c.byref(info), c.sizeof(info)):
        raise c.WinError(c.get_last_error())
    return info


def limits(duration, interval):
    if (type(duration) not in (int, float) or not math.isfinite(duration) or not 1 <= duration <= 28800
            or type(interval) not in (int, float) or not math.isfinite(interval) or not 1 <= interval <= 60
            or math.ceil(duration / interval) > 600):
        raise ValueError('Use duration 1..28800 seconds, interval 1..60 seconds and at most 600 checks.')


def source_digest():
    return hashlib.sha256((package_digest() + hashlib.sha256(Path(__file__).read_bytes()).hexdigest()).encode()).hexdigest()


def disk_bytes(output):
    return sum(safe_path(path).stat().st_size for path in output.rglob('*') if path.is_file())


def one_check(output, identity, index):
    # Windows venv launcher plus its interpreter stay inside the same Job Object.
    tree = WindowsTree(Limits(cpu_seconds=20, memory_mb=128, processes=2).validate())
    process = None
    stopped = False
    started = time.monotonic()
    stdout_path, stderr_path = output / f'check-{index:04d}.json', output / f'check-{index:04d}.err'
    try:
        with stdout_path.open('xb') as stdout, stderr_path.open('xb') as stderr:
            process = subprocess.Popen([sys.executable, '-I', str(Path(__file__).resolve()), '--child'],
                stdin=subprocess.PIPE, stdout=stdout, stderr=stderr, **tree.spawn_options())
            tree.attach(process)
            tree.resume(process)
            process.stdin.write(json.dumps({'directory': str(output / 'storage'), 'identity': identity,
                                            'stop_file': str(output / 'STOP')}).encode() + b'\n')
            process.stdin.close()
            while process.poll() is None:
                if (time.monotonic() - started > 15 or stdout_path.stat().st_size > 65536
                        or stderr_path.stat().st_size > 8192):
                    raise RuntimeError('Worker deadline/output limit; cleanup requires review.')
                time.sleep(.02)
        if time.monotonic() - started > 15:
            raise RuntimeError('Worker observation deadline exceeded, including suspend/resume.')
        stopped = tree.wait_empty()
        if not stopped:
            raise RuntimeError('Worker termination unconfirmed; no further IO allowed.')
        peak = Extended()
        if not tree.api.QueryInformationJobObject(tree.handle, 9, c.byref(peak), c.sizeof(peak), None):
            raise OSError('Worker memory measurement unavailable.')
        report = strict_json(bounded_read(stdout_path, 65536))
        if report['outcome'] == 'CANCELLED' and report['cleanup_status'] == 'COMPLETE':
            raise InterruptedError('Worker acknowledged cancellation with complete cleanup.')
        if process.returncode != 0 or report['outcome'] != 'PASS' or report['cleanup_status'] != 'COMPLETE':
            raise RuntimeError('Non-PASS/unclean worker; preserve report and stop without retry.')
        if (report['written_bytes'] != MIB or report['read_bytes'] != MIB
                or report['sha256_written'] != report['sha256_read']
                or any(report[key] != value for key, value in identity.items())):
            raise RuntimeError('Worker comparison/identity mismatch.')
        return {'index': index, 'duration_seconds': time.monotonic() - started, 'outcome': 'PASS',
                'worker_peak_committed_bytes': peak.peak_job, 'process_basis': 'WINDOWS_JOB_EMPTY',
                'sha256': report['sha256_read'], 'written_bytes': MIB, 'read_bytes': MIB}
    finally:
        try:
            if process is not None and not stopped:
                tree.stop()
                if process.poll() is None:
                    process.kill()
                process.wait(timeout=5)
                tree.wait_empty()
        finally:
            tree.close()


def review(output, duration=28800, interval=60):
    limits(duration, interval)
    if os.name != 'nt' or sys.prefix == sys.base_prefix:
        raise ValueError('Use the Windows project virtual environment.')
    output = safe_path(output).resolve()
    if not output.is_relative_to(ROOT / '.local'):
        raise ValueError('Choose a new directory under the workspace .local folder.')
    output.mkdir(exist_ok=False)
    initialize_directory(output / 'storage')
    observed = probe_directory(output / 'storage')
    identity = {key: observed[key] for key in ('volume_id', 'directory_key', 'marker_sha256')}
    started = time.monotonic()
    utc_start = datetime.now(timezone.utc)
    source = source_digest()
    summary = {'schema_version': 1, 'state': 'RUNNING', 'scope': 'standalone bounded Windows filesystem IO; no portal allocation',
        'declared_duration_seconds': duration, 'interval_seconds': interval, 'started_at': utc_start.isoformat(),
        'expected_finish_at': (utc_start + timedelta(seconds=duration)).isoformat(), 'pid': os.getpid(),
        'python': sys.version, 'platform': platform.platform(), 'source_sha256': source, 'identity': identity,
        'checks_passed': 0, 'worker_peak_committed_bytes': 0, 'runner_peak_working_set_bytes': 0,
        'max_check_gap_seconds': 0, 'peak_retained_disk_bytes': 0, 'sensors': {'temperature': None, 'power': None},
        'overnight_gate_passed': False, 'cleanup_status': 'COMPLETE'}

    def save():
        summary['elapsed_seconds'] = time.monotonic() - started
        summary['updated_at'] = datetime.now(timezone.utc).isoformat()
        temporary = safe_path(output / 'status.tmp')
        temporary.write_text(json.dumps(summary, indent=2))
        os.replace(temporary, safe_path(output / 'status.json'))

    save()
    previous = started
    baseline = disk_bytes(output)
    summary['initial_retained_disk_bytes'] = baseline
    try:
        total = math.ceil(duration / interval)
        for index in range(total):
            due = started + index * interval
            while time.monotonic() < due:
                if safe_path(output / 'STOP').exists():
                    raise InterruptedError('Operator stop requested.')
                time.sleep(max(0, min(.5, due - time.monotonic())))
            if safe_path(output / 'STOP').exists():
                raise InterruptedError('Operator stop requested.')
            if time.monotonic() - due > 30:
                raise RuntimeError('Missed scheduled check; do not catch up or claim continuous coverage.')
            gap = time.monotonic() - previous
            summary['max_check_gap_seconds'] = max(summary['max_check_gap_seconds'], gap)
            if gap > interval + 30 or source_digest() != source:
                raise RuntimeError('Coverage gap or source changed; cannot establish declared-duration evidence.')
            if disk_bytes(output) > DISK_CAP:
                raise RuntimeError('Retained report disk cap exceeded.')
            sample = one_check(output, identity, index)
            previous = time.monotonic()
            memory = own_memory()
            summary['runner_peak_working_set_bytes'] = memory.peak_working
            summary['worker_peak_committed_bytes'] = max(summary['worker_peak_committed_bytes'], sample['worker_peak_committed_bytes'])
            if memory.peak_working > 128 * MIB:
                raise RuntimeError('Runner working-set cap exceeded.')
            summary['checks_passed'] += 1
            sample.update(elapsed_seconds=previous - started, runner_working_set_bytes=memory.working,
                          retained_disk_bytes=disk_bytes(output))
            summary['peak_retained_disk_bytes'] = max(summary['peak_retained_disk_bytes'], sample['retained_disk_bytes'])
            with safe_path(output / 'samples.jsonl').open('a') as stream:
                stream.write(json.dumps(sample) + '\n')
            save()
        # Preserve the declared observation duration, including the final idle interval.
        while time.monotonic() - started < duration:
            if safe_path(output / 'STOP').exists():
                raise InterruptedError('Operator stop requested.')
            time.sleep(max(0, min(.5, duration - (time.monotonic() - started))))
        if (time.monotonic() - previous > interval + 30 or source_digest() != source
                or time.monotonic() - started > duration + 30):
            raise RuntimeError('Final coverage gap/source mismatch.')
        summary.update(state='PASS', overnight_gate_passed=duration == 28800, checks_completed=total)
    except InterruptedError as error:
        summary.update(state='CANCELLED', reason=str(error), overnight_gate_passed=False)
    except KeyboardInterrupt:
        summary.update(state='CANCELLED', reason='Interrupted; verify worker cleanup before reuse.',
                       cleanup_status='REVIEW_REQUIRED', overnight_gate_passed=False)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        summary.update(state='ERROR', reason=str(error), cleanup_status='REVIEW_REQUIRED', overnight_gate_passed=False)
    finally:
        summary['final_retained_disk_bytes'] = disk_bytes(output)
        summary['retained_disk_growth_bytes'] = summary['final_retained_disk_bytes'] - baseline
        summary['peak_retained_disk_bytes'] = max(summary['peak_retained_disk_bytes'], summary['final_retained_disk_bytes'])
        summary['finished_at'] = datetime.now(timezone.utc).isoformat()
        save()
    return summary


def main():
    if sys.argv[1:] == ['--child']:
        config = strict_json(sys.stdin.buffer.readline(4097))
        if set(config) != {'directory', 'identity', 'stop_file'}:
            raise ValueError('Invalid fixed worker context.')
        report = check_storage(config['directory'], MIB, 10,
            cancel=lambda: Path(config['stop_file']).exists(), expected_identity=config['identity'])
        print(json.dumps(report))
        return 0 if report['outcome'] == 'PASS' and report['cleanup_status'] == 'COMPLETE' else 2
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--duration-seconds', type=float, default=28800)
    parser.add_argument('--interval-seconds', type=float, default=60)
    args = parser.parse_args()
    summary = review(args.output, args.duration_seconds, args.interval_seconds)
    print(json.dumps(summary, indent=2))
    return 0 if summary['state'] == 'PASS' else 2


if __name__ == '__main__':
    raise SystemExit(main())
