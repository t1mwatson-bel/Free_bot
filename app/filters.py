from .models import DropCandidate

ALLOWED_SELECTIONS = frozenset({"P1", "P2"})

# Conservative starting point based on the user's examples:
# the favorite must be short-priced and the outsider at least 5x its price.
MAX_FAVORITE_ODDS = 1.60
MIN_FAVORITE_OUTSIDER_RATIO = 5.0


def has_clear_favorite(candidate: DropCandidate) -> bool:
    """Check opening 1X2 prices for a strong favorite vs clear outsider."""
    selected_opening = candidate.previous_odds
    opponent_opening = candidate.opponent_opening_odds
    if selected_opening <= 0 or opponent_opening <= 0:
        return False

    favorite_odds = min(selected_opening, opponent_opening)
    outsider_odds = max(selected_opening, opponent_opening)
    return (
        favorite_odds <= MAX_FAVORITE_ODDS
        and outsider_odds / favorite_odds >= MIN_FAVORITE_OUTSIDER_RATIO
    )


def keep_candidate(c: DropCandidate) -> bool:
    return (
        c.selection in ALLOWED_SELECTIONS
        and bool(c.home_team.strip()) and bool(c.away_team.strip())
        and c.previous_odds > 0 and c.current_odds > 0
        and c.current_odds < c.previous_odds
        and has_clear_favorite(c)
    )
