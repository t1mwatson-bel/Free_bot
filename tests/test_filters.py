from app.models import DropCandidate
from app.filters import keep_candidate, is_womens_competition


def make(selection="P2", previous=8.0, current=4.5, opponent=1.5, drop=-43.75,
         league="Men's Premier League", home="Home", away="Away"):
    return DropCandidate(
        "id", home, away, league, "20:00", selection,
        previous, current, drop, "https://example.test/m",
        opponent_opening_odds=opponent,
    )


def test_accepts_only_dropping_clear_underdog():
    assert keep_candidate(make("P2", previous=8.0, current=4.5, opponent=1.5))
    assert keep_candidate(make("P1", previous=21.5, current=11.45, opponent=1.4))


def test_rejects_favourite_even_when_its_odds_drop():
    assert not keep_candidate(make("P1", previous=1.8, current=1.4, opponent=4.5))


def test_rejects_near_equal_odds():
    assert not keep_candidate(make("P2", previous=2.5, current=1.9, opponent=2.0))


def test_rejects_drop_outside_35_to_90_percent():
    assert not keep_candidate(make(drop=-34.99))
    assert keep_candidate(make(drop=-35.0))
    assert keep_candidate(make(drop=-90.0))
    assert not keep_candidate(make(drop=-90.01))


def test_rejects_womens_competitions():
    assert is_womens_competition("UEFA Women's Champions League")
    assert not keep_candidate(make(league="UEFA Women's Champions League"))
    assert not keep_candidate(make(league="Frauen Bundesliga"))


def test_rejects_missing_opponent_price_and_invalid_odds():
    assert not keep_candidate(make(opponent=0.0))
    assert not keep_candidate(make(previous=0.0, current=0.0))
    assert not keep_candidate(make(previous=8.0, current=8.2))
