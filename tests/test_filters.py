from app.models import DropCandidate
from app.filters import keep_candidate


def make(selection="P2", previous=8.0, current=4.5, opponent=0.0, drop=-43.75):
    return DropCandidate(
        "id", "Home", "Away", "League", "20:00", selection,
        previous, current, drop, "https://example.test/m",
        opponent_opening_odds=opponent,
    )


def test_accepts_oddsportal_drop_without_opponent_price_or_favorite_test():
    assert keep_candidate(make("P2", previous=8.0, current=4.5))
    assert keep_candidate(make("P1", previous=21.5, current=11.45))


def test_rejects_non_falling_or_invalid_odds():
    assert not keep_candidate(make("P2", previous=8.0, current=8.2))
    assert not keep_candidate(make("P2", previous=0.0, current=0.0))
    assert not keep_candidate(make("P2", previous=8.0, current=4.5, drop=0.0))
