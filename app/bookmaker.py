"""Read the 1xLite prematch 1X2 line for OddsPortal drop candidates."""
import logging
import os
import re
import unicodedata
from dataclasses import dataclass
from urllib.parse import urljoin

import requests

TIMEOUT_SECONDS = 20
MAX_BALANCED_ODDS_RATIO = 1.20
FEED_PATH = "/service-api/main-line-feed/v3/games1x2"
FEED_PARAMS = {
    "cfView": 3,
    "count": 500,
    "fcountry": 1,
    "gr": 2336,
    "grMode": 4,
    "lng": "ru",
    "ref": 1,
}


@dataclass(frozen=True)
class BookmakerOdds:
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
        return str(
            value.get("fullNameEng")
            or value.get("nameEng")
            or value.get("fullName")
            or value.get("name")
            or ""
        ).strip()
    return str(value or "").strip()


def _normalize_team(value):
    value = unicodedata.normalize("NFKD", str(value or "")).casefold()
    value = "".join(char for char in value if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9а-яё]+", "", value)


def _group_one_x_two(game):
    """Return full-match 1X2 rows only; ignore half-time and other submarkets."""
    groups = game.get("eventGroups") or []
    for group in groups:
        if not isinstance(group, dict) or group.get("groupId") != 1:
            continue
        flattened = []
        for row in group.get("events") or []:
            if isinstance(row, list):
                flattened.extend(item for item in row if isinstance(item, dict))
            elif isinstance(row, dict):
                flattened.append(row)
        return flattened

    rows = game.get("events") or []
    return [
        row for row in rows
        if isinstance(row, dict) and row.get("groupId") == 1
    ]


def extract_p1_p2(game):
    """Extract P1 (type=1) and P2 (type=3) from full-match groupId=1."""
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
    """Treat P1/P2 as approximately equal when their ratio is at most 1.20."""
    p1 = _number(p1_odds)
    p2 = _number(p2_odds)
    if p1 is None or p2 is None:
        return False
    return max(p1, p2) / min(p1, p2) <= float(max_ratio)


def fetch_prematch_games(base_url=None, session=None):
    """Fetch upcoming football matches and their prematch 1X2 prices."""
    base = (base_url or os.getenv(
        "BOOKMAKER_BASE_URL", "https://bqb2ujb4wu14.top"
    )).rstrip("/") + "/"
    url = urljoin(base, FEED_PATH.lstrip("/"))
    client = session or requests.Session()
    try:
        games = _request_games(client, url, base, FEED_PARAMS)
    except (requests.RequestException, ValueError) as exc:
        logging.warning("БК: запрос 500 матчей не удался (%s)", type(exc).__name__)
        games = []
    limit = FEED_PARAMS["count"]
    if not games:
        limit = 40
        logging.warning("БК: повторяю запрос с лимитом 40")
        games = _request_games(client, url, base, dict(FEED_PARAMS, count=limit))
    logging.info("БК: лимит=%d, получено матчей=%d", limit, len(games))
    return games


def _request_games(client, url, base, params):
    response = client.get(
        url,
        params=params,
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


def find_match_odds(candidate, games):
    """Find the same fixture by both team names, independent of home/away order."""
    wanted = {
        _normalize_team(candidate.home_team),
        _normalize_team(candidate.away_team),
    }
    if "" in wanted or len(wanted) != 2:
        return None

    found = 0
    matches = []
    for game in games or []:
        if not isinstance(game, dict):
            continue
        teams = {
            _normalize_team(_team_name(game.get("opponent1"))),
            _normalize_team(_team_name(game.get("opponent2"))),
        }
        if teams != wanted:
            continue
        found += 1
        p1, p2 = extract_p1_p2(game)
        if p1 is not None and p2 is not None:
            matches.append(BookmakerOdds(p1, p2))

    # Do not guess if the same pair appears more than once in the feed.
    if len(matches) == 1:
        return matches[0]
    reason = ("линия пуста или недоступна" if not games else
              "нет совпадения по названиям" if not found else
              "нет пары П1/П2" if not matches else "несколько совпадений с П1/П2")
    logging.info("БК: %s — %s | %s | оставлен прогноз на гол команды",
                 candidate.home_team, candidate.away_team, reason)
    return None


def choose_prediction(candidate, games, max_ratio=MAX_BALANCED_ODDS_RATIO):
    """
    Default to the original selected-team goal forecast.
    Switch it to BTTS Yes only when the matched bookmaker P1/P2 are balanced.
    """
    odds = find_match_odds(candidate, games)
    if odds and is_balanced_odds(odds.p1_odds, odds.p2_odds, max_ratio):
        return "btts_yes", odds.p1_odds, odds.p2_odds
    if odds:
        logging.info("БК: %s — %s | П1=%.2f П2=%.2f | оставлен прогноз на гол команды",
                     candidate.home_team, candidate.away_team, odds.p1_odds, odds.p2_odds)
        return "team_goal", odds.p1_odds, odds.p2_odds
    return "team_goal", None, None
