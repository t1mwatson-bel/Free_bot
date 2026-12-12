from .models import DropCandidate

ALLOWED_SELECTIONS = frozenset({"P1", "P2"})
MIN_DROP_PERCENT = 35.0
MAX_DROP_PERCENT = 90.0
# A 1.5x opening-odds gap is used as a conservative "clear outsider" threshold.
MIN_OUTSIDER_FAVORITE_RATIO = 1.5

WOMEN_MARKERS = (
    "women", "woman", "ladies", "female", "girls", "womens", "women's",
    "femen", "feminin", "femmin", "damen", "frauen", "kvinner",
    "női", "жен", "женщин", "девуш", "feminino", "feminina",
)


def is_womens_competition(*values: str) -> bool:
    text = " ".join(str(value or "") for value in values).casefold()
    return any(marker in text for marker in WOMEN_MARKERS)


def keep_candidate(c: DropCandidate) -> bool:
    """Keep only full-time 1X2 drops on a clearly priced outsider."""
    drop = abs(float(c.drop_percent or 0.0))
    if c.selection not in ALLOWED_SELECTIONS:
        return False
    if not c.home_team.strip() or not c.away_team.strip():
        return False
    if is_womens_competition(c.league, c.home_team, c.away_team, c.match_url):
        return False
    if not (MIN_DROP_PERCENT <= drop <= MAX_DROP_PERCENT):
        return False
    if c.previous_odds <= 1.0 or c.current_odds <= 1.0:
        return False
    if c.current_odds >= c.previous_odds:
        return False
    # The dropped side must be the underdog at opening, not the favourite.
    if c.opponent_opening_odds <= 1.0:
        return False
    if c.previous_odds / c.opponent_opening_odds < MIN_OUTSIDER_FAVORITE_RATIO:
        return False
    return True
