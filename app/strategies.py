"""Outcome settlement helper for the isolated UNDERDOG GOAL workflow."""


def underdog_goal_outcome(home_goals, away_goals, selection):
    """Settle whether the selected full-time team scored at least once."""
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
