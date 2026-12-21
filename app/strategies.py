"""Independent, conservative screening rules for football strategies.

These helpers do not predict probabilities and do not place bets.
They only validate supplied odds snapshots and classify candidates.
"""


def evaluate_balanced_odds(
    home_current_odds,
    away_current_odds,
    *,
    max_relative_gap_percent,
    btts_yes_odds=None,
):
    """Check whether current full-time P1/P2 prices are sufficiently close.

    The caller must supply prices from the same bookmaker/source and the same
    observation timestamp. This function deliberately does not infer BTTS
    probability from balanced 1X2 prices.
    """
    try:
        home = float(home_current_odds)
        away = float(away_current_odds)
        threshold = float(max_relative_gap_percent)
    except (TypeError, ValueError):
        return {
            "eligible": False,
            "gap_percent": None,
            "btts_yes_odds": None,
            "reason": "missing_or_non_numeric_odds",
        }

    if home <= 1.0 or away <= 1.0:
        return {
            "eligible": False,
            "gap_percent": None,
            "btts_yes_odds": None,
            "reason": "invalid_1x2_odds",
        }

    if threshold < 0:
        raise ValueError("max_relative_gap_percent must be non-negative")

    gap = abs(home - away) / ((home + away) / 2.0) * 100.0
    valid_btts = None
    if btts_yes_odds is not None:
        try:
            candidate_btts = float(btts_yes_odds)
            if candidate_btts > 1.0:
                valid_btts = candidate_btts
        except (TypeError, ValueError):
            pass

    eligible = gap <= threshold
    return {
        "eligible": eligible,
        "gap_percent": round(gap, 3),
        "btts_yes_odds": valid_btts,
        "reason": "balanced_1x2_prices" if eligible else "1x2_prices_not_close",
    }


def underdog_goal_outcome(home_goals, away_goals, selection):
    """Settle the 'selected side scores at least once' event for full time."""
    if selection not in {"P1", "P2"}:
        raise ValueError("selection must be P1 or P2")
    try:
        home = int(home_goals)
        away = int(away_goals)
    except (TypeError, ValueError):
        return None
    if home < 0 or away < 0:
        return None
    return (home > 0) if selection == "P1" else (away > 0)


def both_teams_to_score_outcome(home_goals, away_goals):
    """Settle BTTS Yes for full-time goals; invalid scores return None."""
    try:
        home = int(home_goals)
        away = int(away_goals)
    except (TypeError, ValueError):
        return None
    if home < 0 or away < 0:
        return None
    return home > 0 and away > 0
