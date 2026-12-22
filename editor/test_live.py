import unittest
from editor.live import snapshots, commentary, new_first_half_goal


def sample(n, seconds, pause=False):
    return next(snapshots([{"id": 1, "sport": {"id": 1},
        "opponent1": {"fullName": "A"}, "opponent2": {"fullName": "B"},
        "scores": {"fullScore": f"0-{n}", "currentPeriod": 2 if pause else 1,
                   "isBreak": pause, "timer": {"timeSec": seconds, "timeRun": not pause},
                   "periodScores": [{"period": 1, "scoreOpp1": 0, "scoreOpp2": n}]}}]))


class LiveTest(unittest.TestCase):
    def test_break(self):
        self.assertIn("Перерыв", commentary(sample(1, 2700, True)))

    def test_goal(self):
        a, b = sample(0, 2701), sample(1, 2720)
        self.assertTrue(new_first_half_goal(a, b, "P2"))
        self.assertFalse(new_first_half_goal(a, b, "P1"))
        self.assertFalse(new_first_half_goal(b, b, "P2"))
        self.assertFalse(new_first_half_goal(None, b, "P2"))
        self.assertFalse(new_first_half_goal(b, a, "P2"))
        self.assertFalse(new_first_half_goal(a, dict(b, id="2"), "P2"))
