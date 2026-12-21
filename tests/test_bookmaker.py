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
