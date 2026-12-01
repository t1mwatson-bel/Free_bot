from .models import DropCandidate

ALLOWED_SELECTIONS = frozenset({"P1", "P2"})

def keep_candidate(c: DropCandidate) -> bool:
    return (
        c.selection in ALLOWED_SELECTIONS
        and bool(c.home_team.strip()) and bool(c.away_team.strip())
        and c.previous_odds > 0 and c.current_odds > 0
        and c.current_odds < c.previous_odds
    )
