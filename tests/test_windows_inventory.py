"""Identity and bounded failure behavior for the read-only M5 inventory tool."""
import subprocess
import unittest
from unittest.mock import patch

from scripts.windows_inventory import collect_inventory, InventoryError, volume_identity


class WindowsInventoryTests(unittest.TestCase):
    def test_volume_identity_uses_guid_and_normalizes_case(self):
        path = "\\\\?\\Volume{12345678-1234-5678-9abc-123456789abc}\\"
        self.assertEqual(volume_identity(path), volume_identity(path.upper()))
        self.assertNotEqual(volume_identity(path), volume_identity(path.replace("789abc}", "789abd}")))

    def test_mount_paths_cannot_be_used_as_stable_volume_identity(self):
        for path in ("D:\\", "\\\\server\\share\\", "invalid"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                volume_identity(path)

    @patch("scripts.windows_inventory.platform.system", return_value="Linux")
    @patch("scripts.windows_inventory.subprocess.run")
    def test_unsupported_platform_does_not_probe_windows_or_claim_readiness(self, process, system):
        document = collect_inventory()
        self.assertEqual(document["status"], "UNSUPPORTED")
        self.assertEqual(document["hardware_readiness"], "NOT_EVALUATED")
        self.assertEqual(document["volumes"], [])
        process.assert_not_called()

    @patch("scripts.windows_inventory.platform.system", return_value="Windows")
    @patch("scripts.windows_inventory.subprocess.CREATE_NO_WINDOW", 0, create=True)
    @patch("scripts.windows_inventory.subprocess.run", side_effect=subprocess.TimeoutExpired("probe", 10))
    def test_unresponsive_probe_fails_with_a_deadline(self, process, system):
        with self.assertRaises(InventoryError):
            collect_inventory()


if __name__ == "__main__":
    unittest.main()
