from app.strategies import (
    both_teams_to_score_outcome,
    evaluate_balanced_odds,
    underdog_goal_outcome,
)


def test_balanced_odds_accepts_close_current_prices():
    result = evaluate_balanced_odds(
        2.10, 2.15, max_relative_gap_percent=5, btts_yes_odds=1.72
    )
    assert result["eligible"] is True
    assert result["reason"] == "balanced_1x2_prices"
    assert result["btts_yes_odds"] == 1.72
    assert result["gap_percent"] < 5


def test_balanced_odds_rejects_prices_outside_configured_gap():
    result = evaluate_balanced_odds(
        1.55, 2.80, max_relative_gap_percent=10
    )
    assert result["eligible"] is False
    assert result["reason"] == "1x2_prices_not_close"


def test_balanced_odds_never_invents_btts_price_or_probability():
    result = evaluate_balanced_odds(
        2.0, 2.0, max_relative_gap_percent=0
    )
    assert result["eligible"] is True
    assert result["btts_yes_odds"] is None
    assert "probability" not in result


def test_balanced_odds_rejects_missing_and_invalid_prices():
    missing = evaluate_balanced_odds(None, 2.0, max_relative_gap_percent=5)
    invalid = evaluate_balanced_odds(1.0, 2.0, max_relative_gap_percent=5)
    assert missing["eligible"] is False
    assert missing["reason"] == "missing_or_non_numeric_odds"
    assert invalid["eligible"] is False
    assert invalid["reason"] == "invalid_1x2_odds"


def test_negative_threshold_is_configuration_error():
    try:
        evaluate_balanced_odds(2.0, 2.0, max_relative_gap_percent=-1)
    except ValueError as exc:
        assert "non-negative" in str(exc)
    else:
        raise AssertionError("negative threshold should be rejected")


def test_underdog_goal_settlement_uses_selected_side_not_winner():
    assert underdog_goal_outcome(1, 2, "P1") is True
    assert underdog_goal_outcome(0, 2, "P1") is False
    assert underdog_goal_outcome(2, 1, "P2") is True
    assert underdog_goal_outcome(2, 0, "P2") is False


def test_btts_settlement():
    assert both_teams_to_score_outcome(1, 1) is True
    assert both_teams_to_score_outcome(0, 2) is False
    assert both_teams_to_score_outcome(0, 0) is False
    assert both_teams_to_score_outcome("unknown", 1) is None
