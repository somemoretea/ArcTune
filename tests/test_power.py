from pathlib import Path
import tempfile
import unittest

from arctune.core import device_identity
from arctune.power import board_limits, lower, native_limits


class NativePowerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.device = Path(temp.name)
        (self.device / "vendor").write_text("0x8086")
        (self.device / "device").write_text("0xe223")
        (self.device / "subsystem_vendor").write_text("0x1849")
        (self.device / "subsystem_device").write_text("0x6025")
        (self.device / "driver").symlink_to("/sys/bus/pci/drivers/xe")
        self.hw = self.device / "hwmon/hwmon0"
        self.hw.mkdir(parents=True)
        (self.hw / "name").write_text("xe")
        (self.hw / "power1_cap").write_text("275000000")
        (self.hw / "power1_max").write_text("230000000")

    def test_reads_distinct_board_limits_and_identity(self):
        self.assertEqual(
            device_identity(self.device)["board_model"], "Arc Pro B70 Creator 32GB"
        )
        self.assertEqual(board_limits(self.device), {"sustained": 230, "burst": 275})
        self.assertEqual(lower(self.device, "burst", 275000000, 214), 214)
        self.assertEqual((self.hw / "power1_max").read_text(), "230000000")
        (self.device / "subsystem_device").write_text("0xaaaa")
        self.assertEqual(device_identity(self.device)["board_brand"], "ASRock")
        self.assertIsNone(device_identity(self.device)["board_model"])

    def test_only_reduce_current_cap_and_respect_reported_minimum(self):
        (self.hw / "power1_cap_min").write_text("55000000")
        for expected, watts in (
            (275000000, 280),
            (250000000, 210),
            (275000000, 54),
            (275000000, 0),
        ):
            with self.assertRaises(ValueError):
                lower(self.device, "burst", expected, watts)
        self.assertEqual(board_limits(self.device)["burst"], 275)

    def test_patched_driver_keeps_ownership(self):
        (self.device / "tile0/gt0/arctune").mkdir(parents=True)
        self.assertEqual(native_limits(self.device), [])
        with self.assertRaises(ValueError):
            lower(self.device, "burst", 275000000, 225)

    def test_missing_or_read_only_limit(self):
        cap = self.hw / "power1_cap"
        cap.chmod(0o444)
        (self.hw / "power1_max").unlink()
        self.assertEqual(native_limits(self.device), [])
        self.assertEqual(board_limits(self.device)["burst"], 275)
