from app.bookmaker import (
    FEED_PARAMS,
    FEED_PATH,
    choose_prediction,
    extract_p1_p2,
    find_match_odds,
    is_balanced_odds,
)
from app.models import DropCandidate


def sample_game(p1=2.70, p2=2.70):
    return {
        "id": 12345,
        "opponent1": {
            "fullNameEng": "Gia Lai",
            "fullName": "Зя Лай",
        },
        "opponent2": {
            "fullNameEng": "Hong Linh Ha Tinh",
            "fullName": "Хонг Линь Ха Тинь",
        },
        "eventGroups": [{
            "groupId": 1,
            "events": [
                [{"type": 1, "cf": p1, "cfView": str(p1)}],
                [{"type": 2, "cf": 3.20, "cfView": "3.20"}],
                [{"type": 3, "cf": p2, "cfView": str(p2)}],
            ],
        }],
    }


def sample_candidate():
    return DropCandidate(
        event_key="oddsportal-event",
        home_team="Gia Lai",
        away_team="Hong Linh Ha Tinh",
        league="Vietnam",
        kickoff_text="22.12.2026 · 13:00",
        selection="P2",
        previous_odds=8.5,
        current_odds=4.76,
        drop_percent=-44.0,
        match_url="https://www.oddsportal.com/match/example",
    )


def test_extracts_full_match_p1_and_p2_not_draw():
    assert extract_p1_p2(sample_game()) == (2.70, 2.70)


def test_equal_270_changes_original_drop_forecast_to_btts_yes():
    result = choose_prediction(sample_candidate(), [sample_game()])
    assert result == ("btts_yes", 2.70, 2.70)


def test_different_p1_p2_keeps_original_team_goal_forecast():
    result = choose_prediction(sample_candidate(), [sample_game(1.55, 2.70)])
    assert result == ("team_goal", 1.55, 2.70)


def test_example_175_and_210_counts_as_approximately_equal():
    assert is_balanced_odds(1.75, 2.10)


def test_missing_bookmaker_match_keeps_original_forecast():
    result = choose_prediction(sample_candidate(), [])
    assert result == ("team_goal", None, None)


def test_team_matching_uses_english_names_and_ignores_home_away_order():
    game = sample_game()
    game["opponent1"], game["opponent2"] = game["opponent2"], game["opponent1"]
    assert find_match_odds(sample_candidate(), [game]) is not None


def test_fetch_uses_prematch_feed_and_expected_football_parameters():
    from app.bookmaker import fetch_prematch_games

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return [sample_game()]

    class FakeSession:
        def __init__(self):
            self.call = None

        def get(self, url, **kwargs):
            self.call = (url, kwargs)
            return FakeResponse()

    session = FakeSession()
    games = fetch_prematch_games("https://book.example/", session=session)
    assert len(games) == 1
    assert session.call[0] == "https://book.example" + FEED_PATH
    assert session.call[1]["params"] == FEED_PARAMS
    assert "main-line-feed" in session.call[0]
    assert "main-live-feed" not in session.call[0]
