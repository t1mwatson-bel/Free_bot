from app.models import DropCandidate
from app.filters import keep_candidate, is_womens_competition


def make(selection="P2", previous=8.0, current=4.5, opponent=1.2):
    return DropCandidate(
        "id", "Home", "Away", "League", "20:00", selection,
        previous, current, -43.75, "https://example.test/m",
        opponent_opening_odds=opponent,
    )


def test_accepts_selected_side_with_higher_opening_odds():
    assert keep_candidate(make("P2", previous=8.0, current=4.5, opponent=1.2))
    assert not keep_candidate(make("P1", previous=1.2, current=1.1, opponent=8.0))


def test_accepts_large_opening_underdog_without_extra_thresholds():
    # Synthetic opponent price: the real China W opening price was not supplied.
    candidate = make("P2", previous=10.21, current=3.82, opponent=2.0)
    assert keep_candidate(candidate)


def test_does_not_apply_arbitrary_ratio_or_favorite_price_cutoffs():
    assert keep_candidate(make("P2", previous=2.1, current=1.8, opponent=1.9))
    assert keep_candidate(make("P2", previous=9.0, current=7.0, opponent=2.0))


def test_rejects_equal_opening_prices():
    assert not keep_candidate(make("P2", previous=2.0, current=1.8, opponent=2.0))


def test_rejects_missing_opponent_price():
    assert not keep_candidate(make("P2", opponent=0.0))


def test_rejects_non_falling_odds():
    assert not keep_candidate(make("P2", previous=8.0, current=8.2, opponent=1.2))



def test_drop_range_is_35_to_90_percent():
    assert keep_candidate(make("P2", previous=8.0, current=4.5, opponent=1.2))
    from dataclasses import replace
    candidate = make("P2", previous=8.0, current=4.5, opponent=1.2)
    assert not keep_candidate(replace(candidate, drop_percent=-34.9))
    assert keep_candidate(replace(candidate, drop_percent=-35.0))
    assert keep_candidate(replace(candidate, drop_percent=-90.0))
    assert not keep_candidate(replace(candidate, drop_percent=-90.1))


def test_excludes_womens_competitions():
    from dataclasses import replace
    candidate = make("P2", previous=8.0, current=4.5, opponent=1.2)
    assert is_womens_competition("Women's Super League")
    assert not keep_candidate(replace(candidate, league="Women's Super League"))
    assert not keep_candidate(replace(candidate, league="Frauen Bundesliga"))
