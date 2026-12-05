import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from arctune.core import Sensors, combined_sample, discover, undetected_arc_pro


class CompatibilityTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.drm = self.root / "drm"
        self.pci = self.root / "pci"
        self.drm.mkdir()
        self.pci.mkdir()

    def board(self, key, device):
        path = self.pci / key
        path.mkdir()
        (path / "vendor").write_text("0x8086\n")
        (path / "device").write_text(device + "\n")
        return path

    def attach(self, board, index):
        path = self.drm / f"card{index}"
        path.mkdir()
        (path / "device").symlink_to(board)

    def sensor(self, board, index, **files):
        path = board / "hwmon" / f"hwmon{index}"
        path.mkdir(parents=True)
        for name, value in files.items():
            (path / name).write_text(str(value))
        return path

    def test_models_aliases_and_missing_drm(self):
        b65 = self.board("b65", "0xe222")
        b60 = self.board("b60", "0xe211")
        b50 = self.board("b50", "0xe212")
        (b50 / "driver").symlink_to("/sys/bus/pci/drivers/xe")
        self.attach(b65, 10)
        self.attach(b65, 11)  # One physical device even with duplicate DRM nodes.
        self.attach(b60, 2)
        self.assertEqual(
            discover(self.drm), [(b60, "Arc Pro B60"), (b65, "Arc Pro B65")]
        )
        self.assertEqual(
            undetected_arc_pro([b65, b60], self.pci),
            [
                {
                    "model": "Arc Pro B50",
                    "pci_id": "8086:e212",
                    "subsystem_id": None,
                    "board_brand": None,
                    "board_model": None,
                    "driver": "xe",
                }
            ],
        )

    def test_xe_hwmon_selection_package_power_and_older_sensors(self):
        board = self.board("b60", "0xe211")
        self.sensor(
            board, 0, name="auxiliary", energy1_input=990000000, temp2_input=99000
        )
        hw = self.sensor(
            board,
            1,
            name="xe",
            energy2_input=10000000,
            energy2_label="pkg",
            temp2_input=48000,
            temp3_input=60000,
            temp6_input=64000,
            temp6_label="vram_ch_0",
            fan2_input=900,
            power1_max=160000000,
        )
        freq = board / "tile0/gt0/freq0"
        freq.mkdir(parents=True)
        (freq / "act_freq").write_text("0")
        sensors = Sensors(board)
        with patch("arctune.core.time.monotonic", side_effect=(1, 2)):
            self.assertIsNone(sensors.sample()["package_power"])
            (hw / "energy2_input").write_text("60000000")
            sample = sensors.sample()
        self.assertEqual(
            sample,
            {
                "power": None,
                "package_power": 50,
                "core": 48,
                "memory": 64,
                "clock": 0,
                "fan": 900,
                "cap": 160,
            },
        )
        self.assertEqual(sensors.sources["cap"], "power1_max")
        self.assertIsNone(combined_sample([sample])["power"])

    def test_clock_can_work_without_hwmon(self):
        board = self.board("b65", "0xe222")
        freq = board / "tile0/gt1/freq0"
        freq.mkdir(parents=True)
        (freq / "act_freq").write_text("1200")
        self.assertEqual(Sensors(board).sample()["clock"], 1200)

    def test_b70_burst_cap_and_card_energy_stay_independent(self):
        board = self.board("b70", "0xe223")
        hw = self.sensor(
            board,
            2,
            name="xe",
            energy1_input=10000000,
            energy1_label="card",
            power1_cap=230000000,
            power1_max=275000000,
        )
        sensors = Sensors(board)
        with patch("arctune.core.time.monotonic", side_effect=(1, 2, 3)):
            self.assertIsNone(sensors.sample()["power"])
            (hw / "energy1_input").write_text("40000000")
            sample = sensors.sample()
            self.assertEqual(sample["power"], 30)
            self.assertEqual(sample["cap"], 230)
            (hw / "energy1_input").write_text("5000000")
            self.assertIsNone(sensors.sample()["power"])
