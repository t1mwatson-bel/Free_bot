"""HTTP-only OddsPortal reader for Bothost (no browser runtime)."""
import hashlib
import json
import logging
import re
from collections import defaultdict
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from .filters import keep_candidate
from .models import DropCandidate

BASE = "https://www.oddsportal.com"
TIMEOUT_SECONDS = 30
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/x-component, text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "RSC": "1",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": BASE + "/",
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-origin",
}
NUMBER = re.compile(r"(?<![\w])\d+(?:[.,]\d+)?(?![\w])")
DROP = re.compile(r"[-−]\s*(\d+(?:[.,]\d+)?)\s*%")
RSC_ROW_END = re.compile(r'\["\$","div","0-0",')
LEAGUE_KEYS = ("leagueName", "tournamentName", "competitionName", "categoryName")


def _numbers(text):
    return [
        float(value.replace(",", "."))
        for value in NUMBER.findall((text or "").replace("\xa0", " "))
    ]


def _decode_rsc_string(value):
    try:
        return json.loads('"' + value + '"')
    except (ValueError, TypeError):
        return value.replace(r"\u0026", "&").replace(r"\u002F", "/").replace(r"\/", "/")


def _rsc_text_values(block):
    return [_decode_rsc_string(v) for v in re.findall(r'"children"\s*:\s*"((?:\\.|[^"\\])*)"', block)]


def _extract_league(block, source, row_start):
    for key in LEAGUE_KEYS:
        match = re.search(r'"' + key + r'"\s*:\s*"((?:\\.|[^"\\])*)"', block, re.I)
        if match:
            return _decode_rsc_string(match.group(1)).strip()
    # League headings are serialized before the event rows. Select the nearest
    # preceding heading-like text node, not arbitrary team/odds labels.
    prefix = source[max(0, row_start - 16000):row_start]
    values = _rsc_text_values(prefix)
    markers = (
        "league", "division", "group", "cup", "premier", "liga", "serie",
        "ethniki", "national", "super", "bundesliga", "championship",
        "mfl", "conference", "champions",
    )
    for value in reversed(values):
        cleaned = " ".join(value.split())
        lower = cleaned.casefold()
        if 3 <= len(cleaned) <= 100 and any(marker in lower for marker in markers):
            if not DROP.search(cleaned) and not re.search(r"\d{1,2}:\d{2}", cleaned):
                return cleaned
    return ""


def event_key_for_url(url):
    """Stable event identity shared by outcome rows with different URL fragments."""
    return hashlib.sha256(url.split("#", 1)[0].encode("utf-8")).hexdigest()


def _is_non_full_time_market(block):
    return bool(re.search(r"(?:1st|2nd)\s+Half|first\s+half|second\s+half", block, re.I))


def parse_rsc_page(payload, page_url=BASE):
    """Parse RSC rows, pair both 1X2 prices, then retain only the dropping outsider."""
    source = payload or ""
    row_starts = [match.start() for match in RSC_ROW_END.finditer(source)]
    grouped = defaultdict(dict)
    meta = {}
    skipped_half = 0
    malformed = 0

    for index, row_start in enumerate(row_starts):
        row_end = row_starts[index + 1] if index + 1 < len(row_starts) else len(source)
        block = source[row_start:row_end]
        if _is_non_full_time_market(block):
            skipped_half += 1
            continue

        href_match = re.search(r'"href"\s*:\s*"([^"]*?/football/h2h/[^"]*)"', block)
        home_match = re.search(r'"homeParticipant"\s*:\s*"((?:\\.|[^"\\])*)"', block)
        away_match = re.search(r'"awayParticipant"\s*:\s*"((?:\\.|[^"\\])*)"', block)
        if not (href_match and home_match and away_match):
            malformed += 1
            continue

        href = _decode_rsc_string(href_match.group(1))
        match_url = urljoin(page_url, href)
        event_key = event_key_for_url(match_url)
        kickoff_match = re.search(r'"date"\s*:\s*"((?:\\.|[^"\\])*)"', block)
        league = _extract_league(block, source, row_start)
        home = _decode_rsc_string(home_match.group(1)).strip()
        away = _decode_rsc_string(away_match.group(1)).strip()

        # Each OddsPortal RSC outcome is a separate <li> (1 or 2).
        for outcome_match in re.finditer(r'\["\$","li","([12])",\{', block):
            start = outcome_match.start()
            next_outcomes = [
                m.start() for m in re.finditer(r'\["\$","li","(?:[12]|bookies)",', block[start + 1:])
            ]
            end = start + 1 + min(next_outcomes) if next_outcomes else len(block)
            outcome = block[start:end]
            drop_match = DROP.search(outcome)
            values = []
            for value in _rsc_text_values(outcome):
                if not DROP.fullmatch(value.strip()):
                    values.extend(_numbers(value))
            # Keep both sides' opening prices, even when only one side has a
            # dropping marker. The opposite price is required to identify the outsider.
            if len(values) < 2:
                continue
            selection = "P1" if outcome_match.group(1) == "1" else "P2"
            grouped[event_key][selection] = {
                "previous": values[0],
                "current": values[-1],
                "drop": (
                    -float(drop_match.group(1).replace(",", "."))
                    if drop_match else 0.0
                ),
                "url": match_url,
            }
            meta[event_key] = {
                "home": home,
                "away": away,
                "league": league,
                "kickoff": _decode_rsc_string(kickoff_match.group(1)) if kickoff_match else "",
                "url": match_url,
            }

    result = []
    rejected_unpaired = 0
    rejected_filter = 0
    for event_key, outcomes in grouped.items():
        if "P1" not in outcomes or "P2" not in outcomes:
            rejected_unpaired += 1
            continue
        info = meta[event_key]
        for selection in ("P1", "P2"):
            item = outcomes[selection]
            if item["drop"] == 0:
                continue
            opponent = outcomes["P2" if selection == "P1" else "P1"]
            candidate = DropCandidate(
                event_key=event_key,
                home_team=info["home"],
                away_team=info["away"],
                league=info["league"],
                kickoff_text=info["kickoff"],
                selection=selection,
                previous_odds=item["previous"],
                current_odds=item["current"],
                drop_percent=item["drop"],
                match_url=item["url"],
                opponent_opening_odds=opponent["previous"],
            )
            if keep_candidate(candidate):
                result.append(candidate)
            elif MIN_DROP_OR_OUTSIDER_REJECT(candidate):
                rejected_filter += 1

    logging.info(
        "OddsPortal RSC parse: row-blocks=%d, events=%d, accepted-outsiders=%d, "
        "unpaired-events=%d, rejected-by-selection-filter=%d, skipped-half=%d, malformed=%d",
        len(row_starts), len(grouped), len(result), rejected_unpaired,
        rejected_filter, skipped_half, malformed,
    )
    return result


def MIN_DROP_OR_OUTSIDER_REJECT(candidate):
    """Used only for diagnostics; never changes the filtering decision."""
    from .filters import MIN_DROP_PERCENT, MAX_DROP_PERCENT, MIN_OUTSIDER_FAVORITE_RATIO
    drop = abs(candidate.drop_percent)
    return (
        not (MIN_DROP_PERCENT <= drop <= MAX_DROP_PERCENT)
        or candidate.opponent_opening_odds <= 1
        or candidate.previous_odds / max(candidate.opponent_opening_odds, 0.0001)
            < MIN_OUTSIDER_FAVORITE_RATIO
    )


def parse_page(html, page_url=BASE):
    """HTML fallback for table-based OddsPortal responses."""
    soup = BeautifulSoup(html, "html.parser")
    result = []
    league = ""
    for link in soup.select('a[href*="/football/h2h/"]'):
        row = link
        for parent in link.parents:
            if getattr(parent, "name", None) in ("tr", "article", "li"):
                row = parent
                break
        cells = row.select("td, [role=cell]")
        if len(cells) < 6:
            continue
        team_text = link.get_text(" ", strip=True)
        if " - " not in team_text:
            continue
        home, away = (part.strip() for part in team_text.split(" - ", 1))
        drop_match = DROP.search(row.get_text(" ", strip=True))
        if not drop_match:
            continue
        values_by_side = {}
        for selection, cell_index in (("P1", 3), ("P2", 5)):
            values = _numbers(cells[cell_index].get_text(" ", strip=True))
            if len(values) >= 2:
                values_by_side[selection] = values
        href = urljoin(page_url, link.get("href", ""))
        event_key = event_key_for_url(href)
        kickoff = cells[0].get_text(" ", strip=True)
        for selection, values in values_by_side.items():
            opponent = values_by_side.get("P2" if selection == "P1" else "P1")
            if not opponent:
                continue
            candidate = DropCandidate(
                event_key, home, away, league, kickoff, selection,
                values[0], values[-1],
                -float(drop_match.group(1).replace(",", ".")), href,
                opponent_opening_odds=opponent[0],
            )
            if keep_candidate(candidate):
                result.append(candidate)
    return result


def _full_page_url(url):
    return url


def fetch_candidates(url):
    """Fetch OddsPortal's Next.js RSC endpoint and parse full-time 1X2 drops."""
    session = requests.Session()
    session.headers.update(HEADERS)
    try:
        warmup = session.get(BASE + "/", timeout=TIMEOUT_SECONDS)
        logging.info(
            "OddsPortal warm-up: HTTP %s, content-type=%s, cookies=%s",
            warmup.status_code, warmup.headers.get("Content-Type", "unknown"),
            len(session.cookies),
        )
    except requests.RequestException as exc:
        logging.warning("OddsPortal warm-up failed: %s", exc)

    response = session.get(_full_page_url(url), timeout=TIMEOUT_SECONDS)
    logging.info(
        "OddsPortal HTTP status: %s; content-type=%s; final-url=%s",
        response.status_code, response.headers.get("Content-Type", "unknown"), response.url,
    )
    response.raise_for_status()
    content_type = response.headers.get("Content-Type", "").lower()
    is_rsc = "text/x-component" in content_type
    is_html = "html" in content_type or response.text.lstrip().startswith("<")
    if not is_rsc and not is_html:
        raise RuntimeError(f"OddsPortal returned unsupported content type: {content_type or 'unknown'}")
    if is_html and any(marker in response.text.lower() for marker in (
        "captcha", "verify you are human", "access denied", "cloudflare ray id"
    )):
        raise RuntimeError("OddsPortal anti-bot HTML page received after cookie warm-up")
    candidates = parse_rsc_page(response.text, response.url) if is_rsc else parse_page(response.text, response.url)
    if not candidates:
        logging.warning(
            "OddsPortal returned %s bytes but no eligible outsider 1X2 candidates; "
            "inspect raw RSC structure and league metadata before changing filters",
            len(response.text),
        )
    return candidates
