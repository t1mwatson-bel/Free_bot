import unittest

from app.telegram_bot import format_signal_card


class TelegramCardTests(unittest.TestCase):
    def test_active_card_hides_odds_trend_and_internal_id(self):
        card = format_signal_card({
            "id": 7,
            "home_team": "Home FC",
            "away_team": "Away FC",
            "target_team": "Away FC",
            "league": "League",
            "kickoff_text": "20:00",
            "status": "pending",
            "previous_odds": 8.5,
            "current_odds": 2.1,
            "drop_percent": -75.0,
            "trend_values": [8.5, 2.1],
        })
        self.assertIn("НОВЫЙ ПРОГНОЗ", card)
        self.assertIn("Away FC забьёт минимум 1 гол", card)
        self.assertIn("Home FC", card)
        self.assertIn("Away FC", card)
        self.assertNotIn("8.5", card)
        self.assertNotIn("2.1", card)
        self.assertIn("ПРОСАДКА КОЭФФИЦИЕНТА: −75.0%", card)
        self.assertNotIn("🟩", card)
        self.assertNotIn("Индикатор", card)
        self.assertNotIn("Signal #", card)
        self.assertNotIn("signal #", card.lower())

    def test_card_escapes_external_html(self):
        card = format_signal_card({
            "id": 9,
            "home_team": "<b>Injected</b>",
            "away_team": "Away",
            "target_team": "Away",
            "status": "pending",
        })
        self.assertIn("&lt;b&gt;Injected&lt;/b&gt;", card)
        self.assertNotIn("<b>Injected</b>", card)

    def test_settled_card_shows_result_and_score(self):
        card = format_signal_card({
            "id": 8,
            "home_team": "Home",
            "away_team": "Away",
            "target_team": "Home",
            "status": "successful",
            "final_score": "2-0",
        })
        self.assertIn("ПРОГНОЗ СБЫЛСЯ", card)
        self.assertIn("Целевая команда забила", card)
        self.assertIn("2-0", card)
        self.assertNotIn("Signal #", card)


    def test_balanced_odds_override_uses_btts_in_existing_drop_card(self):
        card = format_signal_card({
            "home_team": "Gia Lai",
            "away_team": "Hong Linh Ha Tinh",
            "target_team": "Hong Linh Ha Tinh",
            "prediction_type": "btts_yes",
            "p1_odds": 2.70,
            "p2_odds": 2.70,
            "status": "pending",
            "drop_percent": -44.0,
        })
        self.assertIn("ОБЕ ЗАБЬЮТ — ДА", card)
        self.assertIn("П1: <b>2.70</b>", card)
        self.assertIn("П2: <b>2.70</b>", card)
        self.assertIn("ПРОСАДКА КОЭФФИЦИЕНТА: −44.0%", card)
        self.assertNotIn("забьёт минимум 1 гол", card)


if __name__ == "__main__":
    unittest.main()
