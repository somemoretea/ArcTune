import unittest
from unittest.mock import patch

from arctune.core import LiveStats, combined_sample, session_efficiency
from arctune.service import Board, Server


class MeasurementTests(unittest.TestCase):
    def test_live_stats_skip_missing_power_and_sleep_gaps(self):
        stats = LiveStats()
        stats.add(0, {"core": 30})
        stats.add(1, {"power": 100, "core": 50})
        stats.add(31, {"power": 200, "core": 40})
        stats.add(32, {"core": 42})
        self.assertEqual(stats.values("core"), (30, 40.5, 50))
        self.assertEqual(stats.values("power"), (100, 150, 200))
        self.assertAlmostEqual(stats.energy_wh, 100 / 3600)
        self.assertEqual(stats.covered, 1)

    def test_combined_sample_requires_power_from_each_board(self):
        self.assertIsNone(combined_sample([])["power"])
        self.assertEqual(
            combined_sample([{"power": 100, "core": 40}, {"power": 120, "core": 38}]),
            {"power": 220, "core": 40, "memory": None},
        )
        self.assertIsNone(combined_sample([{"power": 100}, {}])["power"])

    def test_efficiency_supports_old_recordings_and_checks_coverage(self):
        run = {"summary": {"seconds": 10, "measured_seconds": 10, "energy_wh": 0.5}}
        self.assertIsNone(session_efficiency(run))
        run["generated_tokens"] = 1000
        self.assertEqual(session_efficiency(run), 2000)
        run["summary"]["measured_seconds"] = 8
        self.assertIsNone(session_efficiency(run))

    def test_restore_failure_visible_even_when_tuning_blocked(self):
        board = Board.__new__(Board)
        board.trial = None
        board.restore_notice = None
        board.state = {"saved": {"boot": True, "wake": False}, "blocked": True}
        server = Server.__new__(Server)
        server.boards = {"board": board}
        with patch.object(
            board, "restore", side_effect=ValueError("Recovery required")
        ):
            server.restore("boot")
            notice = board.dispatch("restore_status", {})["notice"]
            self.assertEqual(notice["title"], "Startup restore failed")
            self.assertEqual(notice["detail"], "Recovery required")
            server.restore("wake")
            self.assertEqual(board.dispatch("restore_status", {})["notice"], notice)
        with patch.object(board, "restore"):
            server.restore("boot")
        self.assertIsNone(board.dispatch("restore_status", {})["notice"])
