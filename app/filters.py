from .models import DropCandidate

ALLOWED_SELECTIONS = frozenset({"P1", "P2"})
MIN_DROP_PERCENT = 35.0
MAX_DROP_PERCENT = 90.0

WOMEN_MARKERS = (
    "women", "woman", "ladies", "female", "girls", "womens", "women's",
    "femen", "feminin", "femmin", "damen", "frauen", "kvinner",
    "női", "жен", "женщин", "девуш", "feminino", "feminina",
)


def is_womens_competition(*values: str) -> bool:
    text = " ".join(str(value or "") for value in values).casefold()
    return any(marker in text for marker in WOMEN_MARKERS)


def keep_candidate(c: DropCandidate) -> bool:
    """Keep the OddsPortal dropping side without inferring favorite/underdog."""
    drop = abs(float(c.drop_percent or 0.0))
    return (
        c.selection in ALLOWED_SELECTIONS
        and bool(c.home_team.strip())
        and bool(c.away_team.strip())
        and not is_womens_competition(c.league, c.home_team, c.away_team, c.match_url)
        and MIN_DROP_PERCENT <= drop <= MAX_DROP_PERCENT
        and c.previous_odds > 0
        and c.current_odds > 0
        and c.current_odds < c.previous_odds
    )
