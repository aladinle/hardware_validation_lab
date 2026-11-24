"""Read-only, bounded Windows volume discovery for the first M5 review."""
import argparse
import ctypes
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import re
import subprocess
import sys
import uuid


class InventoryError(Exception):
    """A fixed diagnostic that can be displayed without disclosing OS responses."""


def volume_identity(guid_path):
    """Use the volume GUID, independently of its current drive letter."""
    match = re.fullmatch(r"\\\\\?\\Volume\{([0-9a-fA-F-]{36})\}\\", guid_path, re.IGNORECASE)
    if match is None:
        raise ValueError("Invalid Windows volume GUID path.")
    value = uuid.UUID(match.group(1))
    return "win-volume-" + hashlib.sha256(value.bytes).hexdigest()


def windows_volumes():
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetLogicalDrives.argtypes = []
    kernel.GetLogicalDrives.restype = wintypes.DWORD
    kernel.GetDriveTypeW.argtypes = [wintypes.LPCWSTR]
    kernel.GetDriveTypeW.restype = wintypes.UINT
    kernel.GetVolumeNameForVolumeMountPointW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD]
    kernel.GetVolumeNameForVolumeMountPointW.restype = wintypes.BOOL
    count_pointer = ctypes.POINTER(ctypes.c_ulonglong)
    kernel.GetDiskFreeSpaceExW.argtypes = [wintypes.LPCWSTR, count_pointer, count_pointer, count_pointer]
    kernel.GetDiskFreeSpaceExW.restype = wintypes.BOOL
    kernel.SetErrorMode.argtypes = [wintypes.UINT]
    kernel.SetErrorMode.restype = wintypes.UINT
    # Suppress device error dialogs in this disposable probe process.
    kernel.SetErrorMode(0x0001 | 0x8000)
    mask = kernel.GetLogicalDrives()
    if not mask:
        raise InventoryError("Windows drive enumeration failed.")

    volumes = {}
    skipped = {}
    for index in range(26):
        if not mask & (1 << index):
            continue
        mount = chr(ord("A") + index) + ":\\"
        drive_type = kernel.GetDriveTypeW(mount)
        if drive_type not in (2, 3):
            kind = {0: "unknown", 1: "unavailable", 4: "network", 5: "optical", 6: "ram"}.get(drive_type, "other")
            skipped[kind] = skipped.get(kind, 0) + 1
            continue
        errors = []
        guid = ctypes.create_unicode_buffer(64)
        identity = None
        if kernel.GetVolumeNameForVolumeMountPointW(mount, guid, len(guid)):
            identity = volume_identity(guid.value)
        else:
            errors.append({"operation": "volume_identity", "winerror": ctypes.get_last_error()})
        available, total, free = (ctypes.c_ulonglong() for _ in range(3))
        space_observed = bool(kernel.GetDiskFreeSpaceExW(mount, ctypes.byref(available), ctypes.byref(total), ctypes.byref(free)))
        if not space_observed:
            errors.append({"operation": "filesystem_space", "winerror": ctypes.get_last_error()})
        key = identity or mount
        if key in volumes:
            volumes[key]["mount_points"].append(mount)
            continue
        volumes[key] = {
            "volume_id": identity,
            "identity_scope": "windows_volume_guid_on_this_host",
            "mount_points": [mount],
            "drive_type": "removable" if drive_type == 2 else "fixed",
            "status": "PARTIAL" if errors else "OBSERVED",
            "total_bytes": total.value if space_observed else None,
            "available_bytes": available.value if space_observed else None,
            "capacity_scope": "filesystem_space_available_to_caller",
            "hardware_readiness": "NOT_EVALUATED",
            "errors": errors,
        }
    return {"volumes": list(volumes.values()), "skipped_drive_types": skipped}


def collect_inventory():
    system = platform.system()
    document = {
        "schema_version": 1,
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "platform": system,
        "source": "native_read_only",
        "status": "UNSUPPORTED",
        "hardware_readiness": "NOT_EVALUATED",
        "volumes": [],
        "skipped_drive_types": {},
    }
    if system != "Windows":
        return document
    try:
        process = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), "--probe"],
            capture_output=True, timeout=10, check=False,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except subprocess.TimeoutExpired:
        raise InventoryError("Windows volume inventory exceeded its ten-second deadline.") from None
    if process.returncode != 0 or len(process.stdout) > 65536:
        raise InventoryError("Windows volume inventory was unavailable.")
    try:
        result = json.loads(process.stdout)
    except (ValueError, UnicodeError):
        raise InventoryError("Windows volume inventory returned invalid data.") from None
    if not isinstance(result, dict) or set(result) != {"volumes", "skipped_drive_types"}:
        raise InventoryError("Windows volume inventory returned an invalid schema.")
    document.update(result, status="OBSERVED")
    return document


def main(argv=None):
    parser = argparse.ArgumentParser(description="Observe Windows fixed and removable volumes through read-only Win32 APIs.")
    parser.add_argument("--probe", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    try:
        if args.probe and platform.system() != "Windows":
            raise InventoryError("The native volume probe requires Windows.")
        document = windows_volumes() if args.probe else collect_inventory()
        print(json.dumps(document, indent=2))
        return 0
    except (InventoryError, OSError, ValueError):
        print("Windows volume inventory failed. Check local device availability and try again.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
