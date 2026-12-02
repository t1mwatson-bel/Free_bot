from app.models import DropCandidate
from app.filters import keep_candidate


def make(selection, previous=1.2, current=1.1, opponent=8.0):
    return DropCandidate(
        "id", "Home", "Away", "League", "20:00", selection,
        previous, current, -8.3, "https://example.test/m",
        opponent_opening_odds=opponent,
    )


def test_only_p1_p2_with_clear_favorite_and_outsider():
    assert keep_candidate(make("P1"))
    assert keep_candidate(make("P2", previous=8.0, current=7.0, opponent=1.2))
    assert not keep_candidate(make("X"))


def test_rejects_near_even_match():
    assert not keep_candidate(make("P1", previous=1.9, current=1.7, opponent=2.1))


def test_rejects_large_outsider_price_without_strong_favorite():
    assert not keep_candidate(make("P1", previous=2.0, current=1.8, opponent=9.0))


def test_rejects_missing_opponent_price():
    assert not keep_candidate(make("P1", opponent=0.0))


def test_rejects_ratio_below_threshold():
    assert not keep_candidate(make("P1", previous=1.6, current=1.4, opponent=7.0))
