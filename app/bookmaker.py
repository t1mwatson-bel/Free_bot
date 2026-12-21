"""Read prematch 1X2 odds directly from the 1xLite bookmaker feed."""
import hashlib
import logging
import os
from dataclasses import dataclass
from html import escape
from urllib.parse import urljoin

import requests

TIMEOUT_SECONDS = 20
MAX_BALANCED_ODDS_RATIO = 1.20
FEED_PATH = "/service-api/main-line-feed/v3/games1x2"
FEED_PARAMS = {
    "cfView": 3,
    "count": 40,
    "fcountry": 1,
    "gr": 2336,
    "grMode": 4,
    "lng": "ru",
    "ref": 1,
    "selectedMs": "2.2",
}


@dataclass(frozen=True)
class BalancedOddsCandidate:
    event_key: str
    home_team: str
    away_team: str
    league: str
    kickoff_text: str
    p1_odds: float
    p2_odds: float


def _number(value):
    try:
        result = float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        return None
    return result if result > 1.0 else None


def _team_name(value):
    if isinstance(value, dict):
        return str(value.get("fullName") or value.get("name") or "").strip()
    return str(value or "").strip()


def _group_one_x_two(game):
    """Return the full-match groupId=1 event rows; ignore subgame periods."""
    groups = game.get("eventGroups") or []
    for group in groups:
        if not isinstance(group, dict) or group.get("groupId") != 1:
            continue
        rows = group.get("events") or []
        flattened = []
        for row in rows:
            if isinstance(row, list):
                flattened.extend(row)
            elif isinstance(row, dict):
                flattened.append(row)
        return flattened

    # Some feed responses expose the same full-match outcomes as a flat list.
    rows = game.get("events") or []
    return [
        row for row in rows
        if isinstance(row, dict) and row.get("groupId") == 1
    ]


def extract_p1_p2(game):
    """Extract actual bookmaker prices for P1 (type=1) and P2 (type=3)."""
    odds = {}
    for event in _group_one_x_two(game):
        try:
            outcome_type = int(event.get("type", event.get("T")))
        except (TypeError, ValueError):
            continue
        if outcome_type not in (1, 3):
            continue
        price = _number(event.get("cf", event.get("C", event.get("cfView"))))
        if price is not None:
            odds[outcome_type] = price
    if 1 not in odds or 3 not in odds:
        return None, None
    return odds[1], odds[3]


def is_balanced_odds(p1_odds, p2_odds, max_ratio=MAX_BALANCED_ODDS_RATIO):
    """Both 1X2 win prices are close; 1.75 / 2.10 is exactly within 20%."""
    p1 = _number(p1_odds)
    p2 = _number(p2_odds)
    if p1 is None or p2 is None:
        return False
    return max(p1, p2) / min(p1, p2) <= float(max_ratio)


def find_balanced_candidates(games, max_ratio=MAX_BALANCED_ODDS_RATIO):
    candidates = []
    for game in games or []:
        if not isinstance(game, dict):
            continue
        p1, p2 = extract_p1_p2(game)
        if not is_balanced_odds(p1, p2, max_ratio):
            continue

        home = _team_name(game.get("opponent1"))
        away = _team_name(game.get("opponent2"))
        if not home or not away:
            continue

        league_data = game.get("liga") or game.get("league") or {}
        league = _team_name(league_data)
        kickoff = str(
            game.get("startTime")
            or game.get("startTs")
            or game.get("date")
            or ""
        )
        event_id = (
            game.get("id")
            or game.get("gameId")
            or game.get("eventId")
        )
        identity = str(event_id) if event_id is not None else "|".join(
            (home, away, kickoff)
        )
        event_key = hashlib.sha256(identity.encode("utf-8")).hexdigest()

        candidates.append(BalancedOddsCandidate(
            event_key=event_key,
            home_team=home,
            away_team=away,
            league=league,
            kickoff_text=kickoff,
            p1_odds=p1,
            p2_odds=p2,
        ))
    return candidates


def fetch_prematch_games(base_url=None, session=None):
    """Fetch upcoming football matches and their bookmaker 1X2 prices."""
    base = (base_url or os.getenv(
        "BOOKMAKER_BASE_URL", "https://bqb2ujb4wu14.top"
    )).rstrip("/") + "/"
    url = urljoin(base, FEED_PATH.lstrip("/"))
    client = session or requests.Session()
    response = client.get(
        url,
        params=FEED_PARAMS,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36"
            ),
            "Accept": "application/json, text/plain, */*",
            "Referer": base,
        },
        timeout=TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, list):
        raise ValueError(
            f"Bookmaker prematch feed returned {type(payload).__name__}, expected list"
        )
    return [game for game in payload if isinstance(game, dict)]


def fetch_balanced_candidates(base_url=None, session=None):
    games = fetch_prematch_games(base_url=base_url, session=session)
    candidates = find_balanced_candidates(games)
    logging.info(
        "BALANCED ODDS: bookmaker feed matches=%d, balanced P1/P2=%d",
        len(games), len(candidates),
    )
    return candidates


def format_balanced_signal(candidate):
    """Format the independent BALANCED ODDS prediction for Telegram."""
    return "\n".join([
        "⚽ <b>FOOTBALL INTELLIGENCE</b>",
        "🟢 <b>BALANCED ODDS</b>",
        "",
        f"🏟 <b>{escape(candidate.home_team)}</b>",
        "      <i>против</i>",
        f"🏟 <b>{escape(candidate.away_team)}</b>",
        *([f"🏆 {escape(candidate.league)}"] if candidate.league else []),
        "",
        f"П1: <b>{candidate.p1_odds:.2f}</b>",
        f"П2: <b>{candidate.p2_odds:.2f}</b>",
        "",
        "🎯 <b>ПРОГНОЗ: ОБЕ ЗАБЬЮТ — ДА</b>",
    ])
