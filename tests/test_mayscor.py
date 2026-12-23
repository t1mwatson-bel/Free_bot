from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

import requests

from app.database import Database
from app.mayscor import Archive, final, kickoff
from app.ruscore import check, deliver, outcome
from app.scheduling import MOSCOW

GAME = dict(id="ILuziVSF", time="1797858000", endTime="1797865067", status="3",
            commandA_name="Умм-Салаль", commandB_name="Шамаль",
            commandA_score="0", commandB_score="0", blockType="match")
SIGNAL = dict(home_team="Umm-Salal", away_team="Shamal", target_team="Shamal",
              prediction_type="team_goal")
WHEN = datetime(2026, 12, 21, 16, tzinfo=MOSCOW)
NOW = WHEN + timedelta(days=1)


class TestMayscor(TestCase):
    def setUp(self):
        self.stop = Mock()
        self.stop.wait.return_value = self.stop.is_set.return_value = False

    @patch("app.mayscor.fetch", return_value=[GAME])
    def test_qatar(self, fetch):
        archive = Archive(NOW, self.stop)
        self.assertEqual(kickoff(GAME), WHEN)
        match, _ = archive.lookup(WHEN, SIGNAL)
        self.assertEqual(outcome(SIGNAL, *match), ("failed", "0:0", "mayscor:ILuziVSF"))
        self.assertEqual(outcome(dict(SIGNAL, prediction_type="btts_yes"), (2, 1), "x")[0],
                         "successful")
        for team in ("Shamal U21", "Shamal B", "Shamal W", "Other"):
            self.assertIsNone(archive.lookup(WHEN, dict(SIGNAL, away_team=team))[0])
        self.assertIsNone(archive.lookup(WHEN + timedelta(minutes=1), SIGNAL)[0])
        fetch.assert_called_once_with(-1)
        archive.days[WHEN.date()].append(dict(GAME, id="another"))
        self.assertIsNone(archive.lookup(WHEN, SIGNAL)[0])

    def test_ignore_unconfirmed(self):
        for status in ("4", "11", "12", "13"):
            self.assertIsNone(final(dict(GAME, status=status), NOW))
        self.assertIsNone(final(dict(GAME, commandB_score=""), NOW))
        self.assertIsNone(final(GAME, WHEN))

    @patch("app.ruscore.fetch")
    @patch("app.mayscor.fetch")
    def test_history(self, primary, backup):
        primary.side_effect = lambda n: [GAME] if n == -1 else []
        response = requests.Response()
        response.status_code = 403
        backup.side_effect = requests.HTTPError(response=response)
        with TemporaryDirectory() as tmp:
            db = Database(Path(tmp)/"db")
            db.initialize()
            with db.connect() as con:
                for i, t in enumerate([NOW, WHEN], 1):
                    con.execute("""INSERT INTO signals(event_key,home_team,away_team,
                      selection,target_team,kickoff_text,created_at,sent_at,
                      telegram_chat_id,telegram_message_id)
                      VALUES(?, 'Umm-Salal','Shamal','P2','Shamal',?,'x','x','channel',?)""",
                      (str(i), 't'+str(int(t.timestamp())), i))
            bot = Mock()
            for key in ("test", ""):
                check(db, key, self.stop, NOW, {})
                deliver(db, bot, self.stop)
            self.assertEqual(db.get_signal(1)["status"], "pending")
            self.assertEqual(db.get_signal(2)["status"], "failed")
            backup.assert_called_once()
            bot.edit_message.assert_called_once()
            self.assertIn("0:0", bot.edit_message.call_args.args[2])

    def test_ghana_variants(self):
        from app.ruscore import resolve
        when = datetime(2026, 12, 20, 18, tzinfo=MOSCOW)
        signal = dict(SIGNAL, home_team="Heart of Lions", away_team="Debibi", target_team="Debibi")
        game = dict(GAME, id="example", time=str(int(when.timestamp())), endTime="",
                    commandA_name="Харт оф Лайонс", commandB_name="Дебиби Юнайтед",
                    commandA_score="2", commandB_score="1")
        archive = Archive(NOW, self.stop)
        archive.days[when.date()] = [game]
        match, _ = archive.lookup(when, signal)
        self.assertEqual(outcome(signal, *match)[:2], ("successful", "2:1"))
        self.assertIsNone(archive.lookup(when, dict(signal, away_team="Debibi U21"))[0])
        self.assertIsNone(archive.lookup(when, dict(signal, home_team="Hearts of Oak"))[0])
        self.assertIsNone(archive.lookup(when + timedelta(hours=1), signal)[0])
        event = dict(id=1, home=dict(slug="heart-of-lions"), away=dict(name="Debibi United FC"),
                     status=dict(label="ended", isLive=False), score=[dict(type="overall",home=2,away=1)])
        self.assertEqual(resolve(signal, [event])[0], "successful")

    @patch("app.mayscor.fetch", side_effect=requests.Timeout())
    def test_archive_timeout(self, fetch):
        archive = Archive(NOW, self.stop)
        self.assertIsNone(archive.lookup(WHEN, SIGNAL)[0])
        self.assertIn(WHEN.date(), archive.failed)

    @patch("app.ruscore.fetch")
    @patch("app.mayscor.fetch")
    def test_expired_result_is_neutral_and_stays_closed_after_restart(self, primary, backup):
        with TemporaryDirectory() as tmp:
            db = Database(Path(tmp)/"db")
            db.initialize()
            with db.connect() as con:
                con.execute("""INSERT INTO signals(event_key,home_team,away_team,
                    selection,target_team,kickoff_text,created_at,sent_at,
                    telegram_chat_id,telegram_message_id)
                    VALUES('a','Umm-Salal','Shamal','P2','Shamal','t1797858000','x','x','channel',1)""")
            bot = Mock()
            for hours in (48, 49):
                check(db, "test", self.stop, WHEN + timedelta(hours=hours), {})
                deliver(db, bot, self.stop)
            primary.assert_not_called()
            backup.assert_not_called()
            bot.edit_message.assert_called_once()
            self.assertIn("НЕ ПОДТВЕРЖДЁН", bot.edit_message.call_args.args[2])
            stats = db.get_stats()
            self.assertEqual(stats["unverified"], 1)
            self.assertEqual(stats["successful"] + stats["failed"] + stats["pending"], 0)
            self.assertIsNone(db.get_signal(1)["final_score"])
            self.assertTrue(db.settle_signal(1, "failed", "0:0", "manual"))

    def test_redditch_worcester_with_short_away_name(self):
        when = datetime(2026, 12, 21, 22, 45, tzinfo=MOSCOW)
        archive = Archive(NOW, self.stop)
        archive.days[when.date()] = [
            dict(GAME, id="example", time=str(int(when.timestamp())), endTime="",
                 commandA_name="Рэддитч", commandB_name="Уорчестер")]
        archive.days[NOW.date()] = []
        signal = dict(home_team="Redditch", away_team="Worcester")
        self.assertIsNotNone(archive.lookup(when, signal)[0])
        self.assertIsNone(archive.lookup(when, dict(signal, away_team="Worcester U21"))[0])
        self.assertIsNone(archive.lookup(when + timedelta(minutes=1), signal)[0])
