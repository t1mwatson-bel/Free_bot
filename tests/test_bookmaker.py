from app.bookmaker import (
    extract_p1_p2,
    find_balanced_candidates,
    is_balanced_odds,
)


def sample_game(p1=1.75, p2=2.10):
    return {
        "id": 12345,
        "opponent1": {"fullName": "Home FC"},
        "opponent2": {"fullName": "Away FC"},
        "liga": {"name": "Premier League"},
        "startTime": "2026-12-23T19:00:00",
        "eventGroups": [{
            "groupId": 1,
            "events": [
                [{"type": 1, "cf": p1, "cfView": str(p1)}],
                [{"type": 2, "cf": 3.40, "cfView": "3.40"}],
                [{"type": 3, "cf": p2, "cfView": str(p2)}],
            ],
        }],
    }


def test_extract_p1_p2_from_bookmaker_full_match_group():
    assert extract_p1_p2(sample_game()) == (1.75, 2.10)


def test_balanced_odds_accepts_user_example_175_and_210():
    assert is_balanced_odds(1.75, 2.10)


def test_balanced_odds_accepts_reversed_order():
    assert is_balanced_odds(2.10, 1.75)


def test_balanced_odds_rejects_materially_different_prices():
    assert not is_balanced_odds(1.75, 2.25)


def test_missing_or_invalid_prices_are_rejected():
    assert not is_balanced_odds(None, 2.10)
    assert not is_balanced_odds(1.0, 2.10)


def test_candidate_includes_actual_bookmaker_prices_and_names():
    matches = find_balanced_candidates([sample_game()])
    assert len(matches) == 1
    candidate = matches[0]
    assert candidate.home_team == "Home FC"
    assert candidate.away_team == "Away FC"
    assert candidate.league == "Premier League"
    assert candidate.p1_odds == 1.75
    assert candidate.p2_odds == 2.10


def test_candidate_is_not_created_for_unequal_prices():
    assert find_balanced_candidates([sample_game(1.50, 2.40)]) == []


def test_flat_event_list_shape_is_supported():
    game = sample_game()
    game.pop("eventGroups")
    game["events"] = [
        {"groupId": 1, "type": 1, "cf": 1.80},
        {"groupId": 1, "type": 2, "cf": 3.50},
        {"groupId": 1, "type": 3, "cf": 2.10},
    ]
    assert extract_p1_p2(game) == (1.80, 2.10)



def test_fetch_uses_bookmaker_prematch_endpoint_and_football_parameters():
    from app.bookmaker import FEED_PATH, FEED_PARAMS, fetch_prematch_games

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
    assert session.call[1]["params"]["gr"] == 2336
    assert "main-line-feed" in session.call[0]
    assert "main-live-feed" not in session.call[0]


def test_telegram_card_shows_actual_p1_and_p2_prices():
    from app.bookmaker import format_balanced_signal

    candidate = find_balanced_candidates([sample_game()])[0]
    message = format_balanced_signal(candidate)

    assert "ОБЕ ЗАБЬЮТ — ДА" in message
    assert "П1: <b>1.75</b>" in message
    assert "П2: <b>2.10</b>" in message
