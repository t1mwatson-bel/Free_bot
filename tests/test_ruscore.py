import tempfile
import unittest
from unittest.mock import Mock, patch
from pathlib import Path
from datetime import datetime

from app.database import Database
from app.ruscore import check, deliver, resolve, score

TIME = "2026-12-22T13:00:00+03:00"
GAME = dict(id=640605, time=TIME, status=dict(label="ended", isLive=False),
            home=dict(slug="hoang-anh-gia-lai"), away=dict(slug="hong-linh-ha-tinh-fc"),
            score=[dict(type="overall", home="1", away="0")])
SIGNAL = dict(home_team="Gia Lai", away_team="Hong Linh Ha Tinh",
              target_team="Hong Linh Ha Tinh", prediction_type="team_goal")


class TestResults(unittest.TestCase):
    def test_outcomes(self):
        self.assertEqual(resolve(SIGNAL, [GAME]), ("failed", "1:0", 640605))
        self.assertEqual(resolve(dict(SIGNAL, target_team="Gia Lai"), [GAME])[0], "successful")
        both = dict(SIGNAL, prediction_type="btts_yes")
        self.assertEqual(resolve(both, [GAME])[0], "failed")
        draw = dict(GAME, score=[dict(type="overall", home="1", away="1")])
        self.assertEqual(resolve(both, [draw])[0], "successful")

    def test_no_guessing(self):
        for label in ("halftime", "2nd_half", "postponed", "ntl", "delayed", "not_started"):
            self.assertIsNone(score(dict(GAME, status=dict(label=label, isLive=False))))
        self.assertIsNone(resolve(SIGNAL, [GAME, GAME]))
        self.assertIsNone(resolve(dict(SIGNAL, home_team="Other"), [GAME]))
        self.assertIsNone(score(dict(GAME, score=GAME["score"]+[dict(type="penalties")])))
        self.assertIsNone(score(dict(GAME, score=[dict(type="overall", home="", away="")])))

    @patch("app.mayscor.fetch", return_value=[])
    @patch("app.ruscore.fetch")
    def test_retry(self, fetch, primary):
        fetch.return_value = {"data": [{"sport": {"label": "football"}, "events": [GAME]}]}
        now = datetime.fromisoformat(TIME)
        stop = Mock()
        stop.is_set.return_value = stop.wait.return_value = False
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp)/"test.db")
            db.initialize()
            with db.connect() as con:
                con.execute("""INSERT INTO signals(event_key,home_team,away_team,
                    selection,target_team,kickoff_text,created_at,sent_at,
                    telegram_chat_id,telegram_message_id)
                    VALUES('a','Gia Lai','Hong Linh Ha Tinh','P2','Hong Linh Ha Tinh',
                    ?, 'x','x','channel',7)""", ("t"+str(int(now.timestamp())),))
            check(db, "test", stop, now, {})
            self.assertEqual(db.get_signal(1)["status"], "failed")
            bot = Mock()
            bot.edit_message.side_effect = [TimeoutError(), True]
            deliver(db, bot, stop)
            check(db, "test", stop, now, {})
            deliver(db, bot, stop)
            deliver(db, bot, stop)
            fetch.assert_called_once()
            self.assertEqual(bot.edit_message.call_count, 2)
            self.assertIn("1:0", bot.edit_message.call_args.args[2])


class TestTeamNames(unittest.TestCase):
    def test_translation(self):
        from app.ruscore import add_english, fixtures
        def feed(home, away, first=42):
            event = dict(GAME, home=dict(id=first, name=home), away=dict(id=43, name=away))
            return fixtures({"data": [{"sport": {"label": "football"}, "events": [event]}]})
        index = feed("Хозяева", "Гости")
        row = dict(SIGNAL, home_team="North Utd U21", away_team="West", target_team="West")
        games = next(iter(index.values()))
        add_english(index, feed("North United U-21", "West FC", 99))
        self.assertIsNone(resolve(row, games))
        add_english(index, feed("North United U-21", "West FC"))
        self.assertEqual(resolve(row, games)[0], "failed")
        self.assertIsNone(resolve(dict(row, home_team="North Utd"), games))

    def test_same_minute(self):
        from app.ruscore import minute
        t = datetime.fromisoformat(TIME)
        self.assertEqual(minute(t), minute(t.replace(second=46)))
        self.assertNotEqual(minute(t), minute(t.replace(minute=1)))


class TestAccess(unittest.TestCase):
    def test_denial_is_safe(self):
        from app.ruscore import access_diagnostic
        response = Mock(headers={"Content-Type": "application/json"},
                        content=b'{"error":"Invalid API key: SECRET"}')
        self.assertEqual(access_diagnostic(response), "JSON, ключ отклонён")
        response.headers = {"Content-Type": "text/html"}
        response.content = b"<html>Forbidden SECRET</html>"
        self.assertEqual(access_diagnostic(response), "HTML, нет распознанной причины")

    @patch("app.ruscore.requests.get")
    def test_refused(self, get):
        import requests
        from app.ruscore import fetch
        response = requests.Response()
        response.status_code = 403
        response._content = b"invalid api_key: SECRET"
        get.return_value = response
        with self.assertLogs(level="WARNING") as logs:
            with self.assertRaises(requests.HTTPError):
                fetch(datetime.fromisoformat(TIME).date(), "SECRET")
        self.assertNotIn("SECRET", str(logs.output))
        get.assert_called_once()

