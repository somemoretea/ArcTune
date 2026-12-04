import json
import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

from arctune.core import Recording, Settings, curve, discover
from arctune.service import Board


class Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_every_offset_preserves_distinct_floors(self):
        for floor in (580,620):
            baseline=[floor+5*i for i in range(86)]
            for offset in range(-100,1):
                values=curve(baseline,offset)
                self.assertEqual(values[0],floor)
                self.assertEqual(values,sorted(values))
                self.assertEqual(values[-1],baseline[-1]+offset)

    def test_ranges(self):
        for offset in (-101, 1, -2.5, True):
            with self.assertRaises(ValueError):
                Settings(offset, 200).validate(Settings(), True)
        with self.assertRaises(ValueError):
            Settings(-51, 200).validate(Settings())
        with self.assertRaises(ValueError):
            Settings(-80, 250).validate(Settings(), True)
        Settings(-100, 200).validate(Settings(), True)

    def test_missing_samples(self):
        r = Recording()
        r.samples = [(0, {"power": 100}), (1, {"power": 200}), (40, {"power": 200})]
        self.assertEqual(r.summary()["measured_seconds"], 1)
        self.assertAlmostEqual(r.summary()["energy_wh"], 150 / 3600, places=4)

    def test_discovery_filters_connectors(self):
        for name in ("card5", "card5-DP-1", "card7"):
            d = self.root / name / "device"
            d.mkdir(parents=True)
            (d / "vendor").write_text("0x8086" if name != "card7" else "0x0000")
            (d / "device").write_text("0x0001")
        self.assertEqual(len(discover(self.root)), 1)


class ControllerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.board = Board.__new__(Board)
        b = self.board
        b.path = self.root / "state.json"
        b.trial = None
        b.state = {
            "saved": asdict(Settings()),
            "factory": asdict(Settings()),
            "blocked": False,
            "baseline": list(range(600, 686)),
        }
        b.save()
        b.node = b.freq = b.hw = self.root
        for key, value in {
            "offset_mv": 0,
            "power1_cap": 250000000,
            "min_freq": 800,
            "max_freq": 2600,
            "rp0_freq": 2600,
            "session_test": "enrolled=1 ready=1 faulted=0",
        }.items():
            (self.root / key).write_text(str(value))
        b.raw = lambda: curve(
            b.state["baseline"], int((b.node / "offset_mv").read_text())
        )
        b.idle = lambda: None

    def test_verified_trial_reverts_without_client(self):
        b = self.board
        with patch("arctune.service.time.monotonic", return_value=10):
            b.dispatch("trial", {"settings": asdict(Settings(-27, 210, boot=True))})
        self.assertTrue(json.loads(b.path.read_text())["blocked"])
        self.assertEqual(b.verify().offset, -27)
        with patch("arctune.service.time.monotonic", return_value=71):
            b.tick()
        self.assertEqual(b.verify(), Settings())
        self.assertFalse(b.state["blocked"])

    def test_restore_choices(self):
        b = self.board
        b.dispatch("apply", {"settings": asdict(Settings(-27, 215, wake=True))})
        b.prepare = lambda: None
        (b.node / "offset_mv").write_text("0")
        (b.hw / "power1_cap").write_text("0")
        b.restore("boot")
        self.assertEqual(b.limits().offset, 0)
        b.restore("wake")
        self.assertEqual((b.limits().offset, b.limits().watts), (-27, 215))

    def test_mismatch_blocks_save(self):
        b = self.board
        b.raw = lambda: b.state["baseline"]
        with self.assertRaises(ValueError):
            b.dispatch("apply", {"settings": asdict(Settings(-30, 200))})
        self.assertTrue(json.loads(b.path.read_text())["blocked"])
        self.assertEqual(b.state["saved"]["offset"], 0)

    def test_reject_busy_and_unsupported(self):
        b = self.board

        def busy():
            raise ValueError("busy")

        b.idle = busy
        for action in ("apply", "trial", "other"):
            with self.assertRaises(ValueError):
                b.dispatch(action, {"settings": asdict(Settings(-27, 200))})
        self.assertEqual(b.limits(), Settings())
