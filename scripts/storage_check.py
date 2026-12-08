"""Bounded Windows directory storage verification with owned-handle cleanup."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import math
import ntpath
from pathlib import Path
import platform
import secrets
import subprocess
import sys
import time

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.windows_storage import directory_path, StorageRejected, WindowsStorage

MIB = 1024 * 1024
CHUNK_BYTES = 65536
MIN_FREE_BYTES = 64 * MIB
MARKER = ".hvl-storage-root.json"


def validate_limits(size_bytes, timeout):
    if type(size_bytes) is not int or not 4096 <= size_bytes <= 16 * MIB:
        raise StorageRejected("File size must be between 4096 bytes and 16 MiB.")
    if type(timeout) not in (int, float) or not math.isfinite(timeout) or not 1 <= timeout <= 30:
        raise StorageRejected("The deadline must be between one and thirty seconds.")


def initialize_directory(directory):
    storage = WindowsStorage()
    with storage.pinned_directory(directory, create=True) as root:
        volume = storage.volume(root)
        marker = {"schema_version": 1, "directory": root, "volume_id": volume["volume_id"]}
        with storage.file(str(Path(root) / MARKER), create=True) as handle:
            storage.write(handle, json.dumps(marker, sort_keys=True).encode())
            storage.flush(handle)
        return {"schema_version": 1, "status": "INITIALIZED", "directory": root,
                "volume_id": volume["volume_id"], "hardware_readiness": "NOT_EVALUATED"}


@contextmanager
def validated_marker(storage, root, volume):
    with storage.file(str(Path(root) / MARKER)) as handle:
        if not 0 < storage.size(handle) <= 4096:
            raise StorageRejected("The dedicated-directory marker is invalid.")
        raw = storage.read(handle, 4096)
        marker = json.loads(raw)
        if (not isinstance(marker, dict) or marker.get("schema_version") != 1
                or not isinstance(marker.get("directory"), str)
                or ntpath.normcase(marker["directory"]) != ntpath.normcase(root)
                or marker.get("volume_id") != volume["volume_id"]):
            raise StorageRejected("Directory or volume identity differs from initialization.")
        yield raw


def check_storage(directory, size_bytes=MIB, timeout=10, cancel=None, expected_identity=None):
    validate_limits(size_bytes, timeout)
    directory = directory_path(directory)
    started = time.monotonic()
    report = {
        "schema_version": 1, "source": "windows_directory_storage",
        "observed_at": datetime.now(timezone.utc).isoformat(), "directory": directory,
        "outcome": "ERROR", "evaluation_status": "NOT_EVALUATED", "cleanup_status": "COMPLETE",
        "hardware_readiness": "NOT_EVALUATED", "requested_bytes": size_bytes,
        "written_bytes": 0, "read_bytes": 0, "timeout_seconds": timeout,
        "sha256_written": None, "sha256_read": None,
    }

    def interrupted():
        if cancel is not None and cancel():
            raise InterruptedError("CANCELLED")
        if time.monotonic() - started > timeout:
            raise TimeoutError("TIMEOUT")

    storage = WindowsStorage()
    temporary = None
    owned_file_created = False
    file_closed = []
    try:
        with storage.pinned_directory(directory) as root:
            volume = storage.volume(root)
            report.update(volume)
            report["capacity_scope"] = "filesystem_space_available_to_caller"
            with validated_marker(storage, root, volume) as marker_raw:
                observed_identity = {'volume_id': volume['volume_id'],
                    'directory_key': hashlib.sha256(ntpath.normcase(root).encode()).hexdigest(),
                    'marker_sha256': hashlib.sha256(marker_raw).hexdigest()}
                report.update(observed_identity)
                if expected_identity is not None and observed_identity != expected_identity:
                    raise StorageRejected('The pinned directory differs from the assigned identity.')
                if volume["available_bytes"] < MIN_FREE_BYTES + size_bytes:
                    raise StorageRejected("Insufficient free space for the bounded test and reserve.")
                interrupted()
                temporary = str(Path(root) / ("hvl-check-" + secrets.token_hex(16) + ".bin"))
                report["temporary_file"] = Path(temporary).name
                written_hash, read_hash = hashlib.sha256(), hashlib.sha256()
                with storage.file(temporary, create=True, temporary=True, closed=file_closed) as handle:
                    owned_file_created = True
                    while report["written_bytes"] < size_bytes:
                        interrupted()
                        if report["written_bytes"] % MIB == 0 and storage.volume(root)["available_bytes"] < (
                            MIN_FREE_BYTES + size_bytes - report["written_bytes"]
                        ):
                            raise StorageRejected("Free space fell below the test reserve.")
                        data = secrets.token_bytes(min(CHUNK_BYTES, size_bytes - report["written_bytes"]))
                        storage.write(handle, data)
                        written_hash.update(data)
                        report["written_bytes"] += len(data)
                    storage.flush(handle)
                    interrupted()
                    storage.rewind(handle)
                    while report["read_bytes"] < size_bytes:
                        interrupted()
                        data = storage.read(handle, min(CHUNK_BYTES, size_bytes - report["read_bytes"]))
                        if not data:
                            break
                        read_hash.update(data)
                        report["read_bytes"] += len(data)
                    report["sha256_written"], report["sha256_read"] = written_hash.hexdigest(), read_hash.hexdigest()
                    matches = (report["read_bytes"] == size_bytes and storage.size(handle) == size_bytes
                               and report["sha256_written"] == report["sha256_read"])
                    report.update(outcome="PASS" if matches else "FAIL", evaluation_status="EVALUATED",
                                  reason="MATCH" if matches else "CONTENT_MISMATCH")
            interrupted()
    except (InterruptedError, TimeoutError) as exc:
        report.update(outcome="CANCELLED" if isinstance(exc, InterruptedError) else "TIMEOUT",
                      evaluation_status="NOT_EVALUATED", reason=str(exc))
    except (OSError, ValueError) as exc:
        report["reason"] = "STORAGE_REJECTED" if isinstance(exc, StorageRejected) else "IO_OR_CONFIGURATION_ERROR"
        if isinstance(exc, OSError):
            report["winerror"] = getattr(exc, "winerror", None)
    if owned_file_created:
        report["cleanup_status"] = "UNKNOWN"
        if file_closed:
            try:
                with storage.pinned_directory(directory) as cleanup_root:
                    cleanup_volume = storage.volume(cleanup_root)
                    with validated_marker(storage, cleanup_root, cleanup_volume) as cleanup_marker:
                        same_identity = (cleanup_volume['volume_id'] == report.get('volume_id')
                            and hashlib.sha256(cleanup_marker).hexdigest() == report.get('marker_sha256'))
                        if same_identity and not Path(temporary).exists():
                            report["cleanup_status"] = "COMPLETE"
            except (OSError, ValueError):
                pass
    report["duration_seconds"] = round(time.monotonic() - started, 6)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description="Verify a bounded owned file in a dedicated Windows test directory.")
    parser.add_argument("--directory", required=True)
    parser.add_argument("--initialize", action="store_true", help="Create a new dedicated test directory and marker.")
    parser.add_argument("--size-mib", type=int, default=1)
    parser.add_argument("--timeout", type=float, default=10)
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if platform.system() != "Windows":
        print(json.dumps({"schema_version": 1, "status": "UNSUPPORTED", "hardware_readiness": "NOT_EVALUATED"}))
        return 2
    try:
        directory = directory_path(args.directory)
        validate_limits(args.size_mib * MIB, args.timeout)
        if args.worker:
            result = initialize_directory(directory) if args.initialize else check_storage(directory, args.size_mib * MIB, args.timeout)
        else:
            command = [sys.executable, str(Path(__file__).resolve()), "--directory", directory,
                       "--size-mib", str(args.size_mib), "--timeout", str(args.timeout), "--worker"]
            if args.initialize:
                command.append("--initialize")
            process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW)
            try:
                stdout, stderr = process.communicate(timeout=args.timeout + 5)
                if process.returncode not in (0, 1, 2) or len(stdout) > 65536:
                    raise StorageRejected("Storage worker failed to return a bounded report.")
                result = json.loads(stdout)
            except (subprocess.TimeoutExpired, KeyboardInterrupt) as exc:
                process.kill()
                stopped = False
                try:
                    process.wait(timeout=5)
                    stopped = True
                except subprocess.TimeoutExpired:
                    pass
                result = {"schema_version": 1, "outcome": "CANCELLED" if isinstance(exc, KeyboardInterrupt) else "TIMEOUT",
                          "evaluation_status": "NOT_EVALUATED", "cleanup_status": "UNKNOWN",
                          "software_process_stopped": stopped, "hardware_readiness": "NOT_EVALUATED"}
        print(json.dumps(result, indent=2))
        if result.get("status") == "INITIALIZED":
            return 0
        if result.get("cleanup_status") != "COMPLETE":
            return 2
        return {"PASS": 0, "FAIL": 1}.get(result.get("outcome"), 2)
    except (OSError, ValueError) as exc:
        print(json.dumps({"schema_version": 1, "outcome": "ERROR", "reason": "CONFIGURATION_REJECTED",
                          "winerror": getattr(exc, "winerror", None), "hardware_readiness": "NOT_EVALUATED"}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
