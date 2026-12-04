import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from arctune.core import Settings
from arctune.setup import provision, recover, hint_path, next_step
import json


class Setup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        node = Path(tmp.name)
        (node / "session_test").write_text("enrolled=0 attempted=0 ready=0 faulted=0")
        self.board = Mock(node=node, path=node / "card.json", state={})
        self.board.raw.return_value = list(range(600, 686))
        self.board.limits.return_value = Settings(watts=275)
        self.auth = Mock()
        provision(self.board, "first", self.auth)
        self.auth.assert_not_called()
        self.assertFalse(self.board.path.exists())

    def test_two_boot_enrollment(self):
        provision(self.board, "next", self.auth)
        self.auth.assert_called_once()
        state = json.loads(self.board.path.read_text())
        self.assertEqual(state["saved"], state["factory"])
        self.assertFalse(state["saved"]["boot"] or state["saved"]["wake"])
        with self.assertRaises(ValueError):
            provision(self.board, "third", self.auth)

    def test_same_boot(self):
        with self.assertRaises(ValueError):
            provision(self.board, "first", self.auth)
        self.auth.assert_not_called()

    def test_mismatch(self):
        self.board.raw.return_value = list(range(610, 696))
        with self.assertRaises(ValueError):
            provision(self.board, "next", self.auth)
        self.auth.assert_not_called()

    def test_fault(self):
        (self.board.node / "session_test").write_text(
            "enrolled=0 attempted=0 ready=0 faulted=1"
        )
        with self.assertRaises(ValueError):
            provision(self.board, "next", self.auth)

    def test_denied(self):
        self.auth.side_effect = PermissionError()
        with self.assertRaises(PermissionError):
            provision(self.board, "next", self.auth)
        self.assertFalse(self.board.path.exists())

    def test_recovery_requires_original_curve(self):
        provision(self.board, "next", self.auth)
        self.board.state = json.loads(self.board.path.read_text())
        self.board.state.update(blocked=True, saved={"boot": True})
        self.board.raw.return_value = list(range(610, 696))
        with self.assertRaises(ValueError):
            recover(self.board)
        self.board.save.assert_not_called()
        self.board.raw.return_value = list(range(600, 686))
        recover(self.board)
        self.board.save.assert_called_once()
        self.assertFalse(self.board.state["blocked"])
        self.assertFalse(self.board.state["saved"]["boot"])

    def test_enrollment_guidance_across_boot(self):
        current = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
        with patch("arctune.setup.SETUP_STATE", self.board.path.parent):
            self.assertEqual(next_step("A"), "first")
            for phase, boot, expected in [
                ("reference", current, "shutdown"),
                ("reference", "earlier", "verify"),
                ("configured", current, "restart"),
                ("configured", "earlier", "configured"),
            ]:
                hint_path("A").write_text(phase + " " + boot)
                self.assertEqual(next_step("A"), expected)
                self.assertEqual(next_step("B"), "first")
