"""Bounds, containment and owned-file cleanup for the M5 directory adapter."""
from contextlib import redirect_stdout
from concurrent.futures import ThreadPoolExecutor
import ctypes
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts.storage_check import check_storage, initialize_directory, main, MARKER, MIB, validate_limits
from scripts.windows_storage import DIRECTORY, REPARSE_POINT, FileInfo, directory_path, StorageRejected, WindowsStorage


class StoragePolicyTests(unittest.TestCase):
    def test_remote_device_traversal_and_stream_paths_are_rejected(self):
        paths = ("relative", "D:\\", "D:\\test\\..\\outside", "D:\\test:stream", "D:\\NUL",
                 "D:\\test.\\directory", "\\\\server\\share\\test", "\\\\.\\PhysicalDrive0")
        for path in paths:
            with self.subTest(path=path), self.assertRaises(StorageRejected):
                directory_path(path)

    def test_limits_reject_unbounded_and_nonfinite_inputs(self):
        for size, timeout in ((0, 10), (17 * MIB, 10), (True, 10), (MIB, float("nan")),
                              (MIB, float("inf")), (MIB, 31), (MIB, None)):
            with self.subTest(size=size, timeout=timeout), self.assertRaises(StorageRejected):
                validate_limits(size, timeout)

    @patch("scripts.storage_check.platform.system", return_value="Linux")
    @patch("scripts.storage_check.WindowsStorage")
    def test_unsupported_platform_performs_no_storage_operations(self, storage, system):
        output = StringIO()
        with redirect_stdout(output):
            self.assertEqual(main(["--directory", "/tmp/test"]), 2)
        self.assertEqual(json.loads(output.getvalue())["status"], "UNSUPPORTED")
        storage.assert_not_called()

    @patch("scripts.storage_check.platform.system", return_value="Windows")
    @patch("scripts.storage_check.subprocess.CREATE_NO_WINDOW", 0, create=True)
    @patch("scripts.storage_check.subprocess.Popen")
    def test_supervisor_timeout_keeps_cleanup_and_hardware_readiness_unknown(self, popen, system):
        process = popen.return_value
        process.communicate.side_effect = subprocess.TimeoutExpired("worker", 15)
        output = StringIO()
        with redirect_stdout(output):
            self.assertEqual(main(["--directory", "D:\\dedicated-test"]), 2)
        result = json.loads(output.getvalue())
        self.assertEqual(result["outcome"], "TIMEOUT")
        self.assertEqual(result["cleanup_status"], "UNKNOWN")
        self.assertEqual(result["hardware_readiness"], "NOT_EVALUATED")
        process.kill.assert_called_once()


@unittest.skipUnless(os.name == "nt", "Native handle containment requires Windows.")
class NativeStorageTests(unittest.TestCase):
    def setUp(self):
        workspace = Path(__file__).resolve().parents[1]
        self.sandbox = tempfile.TemporaryDirectory(prefix="m5-storage-test-", dir=workspace / ".local")
        self.addCleanup(self.sandbox.cleanup)
        self.parent = Path(self.sandbox.name)
        self.root = self.parent / "dedicated"
        initialize_directory(str(self.root))
        self.sentinel = self.root / "existing-user-file.txt"
        self.sentinel.write_bytes(b"retain this file")

    def assert_clean(self):
        self.assertEqual(self.sentinel.read_bytes(), b"retain this file")
        self.assertEqual({file.name for file in self.root.iterdir()}, {MARKER, self.sentinel.name})

    def test_handle_attributes_still_fail_closed(self):
        storage = WindowsStorage()
        self.assertEqual(ctypes.sizeof(FileInfo), 52)
        with storage.file(str(self.sentinel)) as handle:
            for attributes in (REPARSE_POINT, DIRECTORY):
                def information(opened, output):
                    self.assertEqual(opened, handle)
                    ctypes.cast(output, ctypes.POINTER(FileInfo)).contents.attributes = attributes
                    return 1

                with self.subTest(attributes=attributes), patch.object(storage.api, 'GetFileInformationByHandle', information):
                    with self.assertRaises(StorageRejected):
                        storage.verify_handle(handle, str(self.sentinel), directory=False)
            ctypes.set_last_error(5)
            with patch.object(storage.api, 'GetFileInformationByHandle', return_value=0):
                with self.assertRaises(OSError):
                    storage.verify_handle(handle, str(self.sentinel), directory=False)
        self.assert_clean()

    def test_actual_checksum_and_cleanup_preserve_existing_files(self):
        result = check_storage(str(self.root))
        self.assertEqual(result["outcome"], "PASS", result)
        self.assertEqual(result["written_bytes"], MIB)
        self.assertEqual(result["read_bytes"], MIB)
        self.assertEqual(result["sha256_written"], result["sha256_read"])
        self.assertEqual(result["cleanup_status"], "COMPLETE")
        self.assert_clean()

    def test_initialization_cannot_replace_an_existing_directory(self):
        marker = (self.root / MARKER).read_bytes()
        with self.assertRaises(OSError):
            initialize_directory(str(self.root))
        self.assertEqual((self.root / MARKER).read_bytes(), marker)
        self.assert_clean()

    def test_unmarked_directory_is_rejected_before_file_creation(self):
        unmarked = self.parent / "unmarked"
        unmarked.mkdir()
        result = check_storage(str(unmarked))
        self.assertEqual(result["outcome"], "ERROR")
        self.assertEqual(result["written_bytes"], 0)
        self.assertEqual(list(unmarked.iterdir()), [])

    def test_collision_cannot_overwrite_or_delete_the_existing_file(self):
        collision = self.root / ("hvl-check-" + "0" * 32 + ".bin")
        collision.write_bytes(b"existing collision")
        with patch("scripts.storage_check.secrets.token_hex", return_value="0" * 32):
            result = check_storage(str(self.root))
        self.assertEqual(result["outcome"], "ERROR")
        self.assertEqual(result["written_bytes"], 0)
        self.assertEqual(collision.read_bytes(), b"existing collision")
        collision.unlink()
        self.assert_clean()

    def test_low_space_blocks_writes(self):
        original = WindowsStorage.volume
        with patch.object(WindowsStorage, "volume", lambda storage, root: {**original(storage, root), "available_bytes": 0}):
            result = check_storage(str(self.root))
        self.assertEqual(result["reason"], "STORAGE_REJECTED")
        self.assertEqual(result["written_bytes"], 0)
        self.assert_clean()

    def test_space_pressure_during_writing_stops_and_cleans_up(self):
        original = WindowsStorage.volume
        calls = []

        def pressure(storage, root):
            calls.append(True)
            volume = original(storage, root)
            if len(calls) >= 3:
                volume["available_bytes"] = 0
            return volume

        with patch.object(WindowsStorage, "volume", pressure):
            result = check_storage(str(self.root), size_bytes=2 * MIB)
        self.assertEqual(result["outcome"], "ERROR")
        self.assertEqual(result["written_bytes"], MIB)
        self.assertEqual(result["cleanup_status"], "COMPLETE")
        self.assert_clean()

    def test_copied_marker_cannot_authorize_another_directory(self):
        other = self.parent / "other"
        other.mkdir()
        (other / MARKER).write_bytes((self.root / MARKER).read_bytes())
        result = check_storage(str(other))
        self.assertEqual(result["outcome"], "ERROR")
        self.assertEqual(result["written_bytes"], 0)
        self.assertEqual({file.name for file in other.iterdir()}, {MARKER})
        self.assert_clean()

    def test_cancellation_during_writing_closes_and_removes_only_the_owned_file(self):
        observations = []

        def cancel():
            observations.append(True)
            return len(observations) >= 4

        result = check_storage(str(self.root), cancel=cancel)
        self.assertEqual(result["outcome"], "CANCELLED")
        self.assertGreater(result["written_bytes"], 0)
        self.assertLess(result["written_bytes"], MIB)
        self.assertEqual(result["cleanup_status"], "COMPLETE")
        self.assert_clean()

    def test_deadline_during_writing_cleans_up(self):
        with patch("scripts.storage_check.time.monotonic", side_effect=[0, 0, 0, 12, 12]):
            result = check_storage(str(self.root))
        self.assertEqual(result["outcome"], "TIMEOUT")
        self.assertGreater(result["written_bytes"], 0)
        self.assertEqual(result["cleanup_status"], "COMPLETE")
        self.assert_clean()

    def test_corrupt_read_is_an_evaluated_failure(self):
        original = WindowsStorage.read

        def corrupt_read(storage, handle, limit):
            data = original(storage, handle, limit)
            return bytes([data[0] ^ 1]) + data[1:] if data and limit == 65536 else data

        with patch.object(WindowsStorage, "read", corrupt_read):
            result = check_storage(str(self.root))
        self.assertEqual(result["outcome"], "FAIL")
        self.assertEqual(result["evaluation_status"], "EVALUATED")
        self.assertEqual(result["cleanup_status"], "COMPLETE")
        self.assert_clean()

    def test_pinned_directory_cannot_be_renamed_during_io(self):
        with WindowsStorage().pinned_directory(str(self.root)):
            with self.assertRaises(OSError):
                self.root.rename(self.parent / "replaced")
        self.assert_clean()

    def test_close_uncertainty_preserves_comparison_but_returns_error_exit(self):
        original = WindowsStorage.close

        def uncertain_close(storage, handle):
            try:
                size = storage.size(handle)
            except OSError:
                size = -1
            original(storage, handle)
            if size == MIB:
                raise OSError("Injected uncertainty after closing the owned test handle.")

        output = StringIO()
        with patch.object(WindowsStorage, "close", uncertain_close), redirect_stdout(output):
            exit_code = main(["--directory", str(self.root), "--worker"])
        result = json.loads(output.getvalue())
        self.assertEqual(result["outcome"], "PASS")
        self.assertEqual(result["cleanup_status"], "UNKNOWN")
        self.assertEqual(exit_code, 2)
        self.assert_clean()

    def test_junction_ancestor_is_rejected(self):
        junction = self.parent / "junction"
        subprocess.run(["cmd.exe", "/c", "mklink", "/J", "junction", "dedicated"], cwd=self.parent,
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        try:
            with self.assertRaises(StorageRejected):
                initialize_directory(str(junction / "escape"))
            self.assertFalse((self.root / "escape").exists())
            self.assert_clean()
        finally:
            os.rmdir(junction)

    def test_parallel_checks_keep_independent_files_and_clean_up(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: check_storage(str(self.root)), range(2)))
        self.assertEqual([result["outcome"] for result in results], ["PASS", "PASS"])
        self.assertEqual(len({result["temporary_file"] for result in results}), 2)
        self.assert_clean()

    def test_windows_removes_only_the_owned_file_after_worker_termination(self):
        code = """
from pathlib import Path
import sys
import time
from scripts.windows_storage import WindowsStorage
storage = WindowsStorage()
with storage.pinned_directory(sys.argv[1]) as root:
    with storage.file(str(Path(root) / 'crash-owned.bin'), create=True, temporary=True) as handle:
        storage.write(handle, b'owned crash fixture')
        print('OPENED', flush=True)
        time.sleep(30)
"""
        process = subprocess.Popen([sys.executable, "-c", code, str(self.root)],
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   cwd=Path(__file__).resolve().parents[1])
        try:
            with self.assertRaises(subprocess.TimeoutExpired):
                process.communicate(timeout=2)
        finally:
            if process.poll() is None:
                process.kill()
            stdout, stderr = process.communicate(timeout=5)
        self.assertEqual(stdout.strip(), b"OPENED", stderr)
        self.assert_clean()


if __name__ == "__main__":
    unittest.main()
