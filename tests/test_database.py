import tempfile
import unittest
from pathlib import Path
from datetime import date, datetime
from zoneinfo import ZoneInfo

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


    def test_stale_unsent_signals_are_suppressed_without_deleting_history(self):
        kickoff = int(datetime(
            2026, 12, 13, 16, 0, tzinfo=ZoneInfo("Europe/Moscow")
        ).timestamp())
        stale = DropCandidate(
            "stale-event", "Favourite", "Outsider", "League",
            f"datet t{kickoff}-5-1-0-0", "P1", 1.4, 1.2, -45.0,
            "https://example.test/stale", opponent_opening_odds=6.0,
        )
        valid = DropCandidate(
            "valid-event", "Favourite", "Outsider", "League",
            f"datet t{kickoff}-5-1-0-0", "P2", 6.0, 3.0, -50.0,
            "https://example.test/valid", opponent_opening_odds=1.4,
        )
        stale_id = self.db.create_signal(stale, "2026-12-13T08:00:00+00:00")
        valid_id = self.db.create_signal(valid, "2026-12-13T08:00:00+00:00")

        suppressed = self.db.suppress_unsent_signals_not_in(
            {("valid-event", "P2")}, date(2026, 12, 13)
        )

        self.assertEqual(suppressed, 1)
        self.assertEqual(self.db.get_signal(stale_id)["status"], "suppressed")
        self.assertEqual(self.db.get_signal(valid_id)["status"], "pending")
        self.assertEqual(
            [signal["id"] for signal in self.db.get_unsent_signals()],
            [valid_id],
        )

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


    def test_signal_persists_btts_override_and_bookmaker_odds(self):
        signal_id = self.db.create_signal(
            self.candidate,
            "2026-12-01T10:00:00+00:00",
            prediction_type="btts_yes",
            p1_odds=2.70,
            p2_odds=2.70,
        )
        signal = self.db.get_signal(signal_id)
        self.assertEqual(signal["prediction_type"], "btts_yes")
        self.assertEqual(signal["p1_odds"], 2.70)
        self.assertEqual(signal["p2_odds"], 2.70)


if __name__ == "__main__":
    unittest.main()
