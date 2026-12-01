import tempfile
import unittest
from pathlib import Path

from app.database import Database
from app.models import DropCandidate


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.temp.name) / "test.sqlite3")
        self.db.initialize()
        self.candidate = DropCandidate(
            "event-1", "Home", "Away", "League", "20:00",
            "P1", 4.0, 2.0, -50.0, "https://example.test/match"
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_signal_is_created_only_once(self):
        self.assertEqual(self.db.create_signal(self.candidate, "2026-12-01T10:00:00+00:00"), 1)
        self.assertIsNone(self.db.create_signal(self.candidate, "2026-12-01T10:03:00+00:00"))
        self.assertEqual(len(self.db.get_unsent_signals()), 1)
        self.db.save_snapshot(self.candidate, "2026-12-01T10:00:00+00:00")
        self.db.save_snapshot(self.candidate, "2026-12-01T10:05:00+00:00")
        self.assertEqual(self.db.get_trend("event-1", "P1"), [2.0, 2.0])

    def test_settlement_and_stats(self):
        signal_id = self.db.create_signal(self.candidate, "2026-12-01T10:00:00+00:00")
        settled = self.db.settle_signal(
            signal_id, "successful", "2-1", "2026-12-01T12:00:00+00:00"
        )
        self.assertEqual(settled["status"], "successful")
        self.assertEqual(settled["final_score"], "2-1")
        stats = self.db.get_stats()
        self.assertEqual(stats["total"], 1)
        self.assertEqual(stats["successful"], 1)
        self.assertEqual(stats["success_rate"], 100.0)


if __name__ == "__main__":
    unittest.main()
