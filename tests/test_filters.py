from app.models import DropCandidate
from app.filters import keep_candidate


def make(selection="P2", previous=8.0, current=4.5, opponent=1.2):
    return DropCandidate(
        "id", "Home", "Away", "League", "20:00", selection,
        previous, current, -43.75, "https://example.test/m",
        opponent_opening_odds=opponent,
    )


def test_accepts_dropping_clear_outsider_only():
    assert keep_candidate(make("P2", previous=8.0, current=4.5, opponent=1.2))
    assert not keep_candidate(make("P1", previous=1.2, current=1.1, opponent=8.0))


def test_rejects_near_even_match():
    assert not keep_candidate(make("P2", previous=2.1, current=1.8, opponent=1.9))


def test_rejects_match_without_strong_favorite():
    assert not keep_candidate(make("P2", previous=9.0, current=7.0, opponent=2.0))


def test_rejects_missing_opponent_price():
    assert not keep_candidate(make("P2", opponent=0.0))


def test_rejects_ratio_below_five():
    assert not keep_candidate(make("P2", previous=7.0, current=5.0, opponent=1.6))


def test_rejects_non_falling_odds():
    assert not keep_candidate(make("P2", previous=8.0, current=8.2, opponent=1.2))
