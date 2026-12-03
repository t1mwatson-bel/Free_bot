from .models import DropCandidate

ALLOWED_SELECTIONS = frozenset({"P1", "P2"})


def is_underdog(candidate: DropCandidate) -> bool:
    """The underdog is the selected team with the higher opening 1X2 price."""
    selected_opening = candidate.previous_odds
    opponent_opening = candidate.opponent_opening_odds
    return (
        selected_opening > 0
        and opponent_opening > 0
        and selected_opening > opponent_opening
    )


def keep_candidate(c: DropCandidate) -> bool:
    return (
        c.selection in ALLOWED_SELECTIONS
        and bool(c.home_team.strip()) and bool(c.away_team.strip())
        and c.previous_odds > 0 and c.current_odds > 0
        and c.current_odds < c.previous_odds
        and is_underdog(c)
    )
