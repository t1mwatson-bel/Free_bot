from app.telegram_bot import format_signal_card


def test_signal_card_shows_league_target_and_actual_drop_without_odds():
    card = format_signal_card({
        "status": "pending",
        "home_team": "Atromitos Patras",
        "away_team": "Lefkimmi",
        "target_team": "Lefkimmi",
        "league": "Gamma Ethniki - Group 6",
        "kickoff_text": "datet t1797174000-5-1-0-0",
        "previous_odds": 19.67,
        "current_odds": 8.67,
        "drop_percent": -56.0,
        "goal_probability": 70.7,
    })
    assert "Gamma Ethniki - Group 6" in card
    assert "Lefkimmi забьёт минимум 1 гол" in card
    assert "ПРОСАДКА КОЭФФИЦИЕНТА: −56.0%" in card
    assert "вероятности гола" not in card.lower()
    assert "19.67" not in card
    assert "8.67" not in card
