"""HTTP-only OddsPortal reader for Bothost (no browser runtime)."""
import hashlib
import logging
import re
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


def _selection_from_href(href):
    """Read the selected 1X2 side from OddsPortal's ;1 / ;2 URL marker."""
    match = re.search(r";([12])(?:$|[;?&#])", href or "")
    if not match:
        return None
    return "P1" if match.group(1) == "1" else "P2"


def _numbers(text):
    return [
        float(value.replace(",", "."))
        for value in NUMBER.findall((text or "").replace("\xa0", " "))
    ]


def _row_for(link):
    """Locate a compact event row in table- or div-based page layouts."""
    fallback = link.parent
    for parent in link.parents:
        name = getattr(parent, "name", None)
        if name in ("tr", "article", "li"):
            return parent
        if name == "div":
            classes = " ".join(parent.get("class", [])).lower()
            text = parent.get_text(" ", strip=True)
            if any(token in classes for token in ("eventrow", "event-row", "odds-row")):
                return parent
            if DROP.search(text) and len(NUMBER.findall(text)) >= 5:
                return parent
    return fallback


def _cells(row):
    cells = row.select("td, [role=cell]")
    if cells:
        return cells
    direct = row.find_all(["div", "span"], recursive=False)
    if len(direct) >= 6:
        return direct
    marked = row.select(
        '[class*="cell"], [class*="Cell"], [class*="odds"], [class*="Odds"]'
    )
    return marked if len(marked) >= 6 else direct



# Next.js Flight serializes the visible dropping-odds rows as component arrays.
# Each event row starts with a keyed div ("0-0") and contains its own event link,
# participant names, and outcome <li> blocks ("1", "2", or "X").
RSC_ROW_START = '["$","div","0-0",'
RSC_ROW_END = re.compile(r'\["\$","div","0-0",')


def _rsc_text_values(block):
    """Return user-visible string children from one serialized RSC component."""
    return re.findall(r'"children"\s*:\s*"([^"]*)"', block)


def _extract_league(block, source, row_start):
    """Read the competition label from RSC metadata or its nearest heading."""
    for key in ("leagueName", "tournamentName", "competitionName", "categoryName"):
        match = re.search(r'"' + key + r'"\s*:\s*"([^"]+)"', block, re.I)
        if match:
            return match.group(1).strip()
    prefix = source[max(0, row_start - 12000):row_start]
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


def parse_rsc_page(payload, page_url=BASE):
    """Parse dropping outcomes and retain the opposite side's opening price."""
    source = payload or ""
    row_starts = [match.start() for match in RSC_ROW_END.finditer(source)]
    events = {}
    rows_with_href = 0
    rows_with_teams = 0
    outcomes_with_odds = 0
    outcomes_with_drop = 0

    for row_index, row_start in enumerate(row_starts):
        row_end = row_starts[row_index + 1] if row_index + 1 < len(row_starts) else len(source)
        block = source[row_start:row_end]
        if re.search(r"(?:1st|2nd)\s+Half|first\s+half|second\s+half", block, re.I):
            continue

        href_match = re.search(
            r'"href"\s*:\s*"([^"]*?/football/h2h/[^"]*)"', block
        )
        if not href_match:
            continue
        rows_with_href += 1

        href = (
            href_match.group(1)
            .replace(r"\u0026", "&")
            .replace(r"\u002F", "/")
            .replace(r"\/", "/")
        )
        selection = _selection_from_href(href)
        if selection is None:
            continue
        match_url = urljoin(page_url, href)
        event_key = hashlib.sha256(
            match_url.split("#", 1)[0].encode("utf-8")
        ).hexdigest()

        home_match = re.search(r'"homeParticipant"\s*:\s*"([^"]+)"', block)
        away_match = re.search(r'"awayParticipant"\s*:\s*"([^"]+)"', block)
        if not (home_match and away_match):
            continue
        rows_with_teams += 1

        event = events.setdefault(event_key, {
            "home": home_match.group(1).strip(),
            "away": away_match.group(1).strip(),
            "kickoff": "",
            "league": _extract_league(block, source, row_start),
            "url": match_url,
            "outcomes": {},
        })
        kickoff_match = re.search(r'"date"\s*:\s*"([^"]+)"', block)
        if kickoff_match and not event["kickoff"]:
            event["kickoff"] = kickoff_match.group(1)
        if not event["league"]:
            event["league"] = _extract_league(block, source, row_start)

        outcome_matches = list(re.finditer(r'\["\$","li","([12])",\{', block))
        for outcome_index, outcome_match in enumerate(outcome_matches):
            outcome_start = outcome_match.start()
            possible_ends = [
                item.start() for item in outcome_matches[outcome_index + 1:]
            ]
            bookies_pos = block.find('["$","li","bookies"', outcome_start)
            if bookies_pos >= 0:
                possible_ends.append(bookies_pos)
            outcome_end = min(possible_ends) if possible_ends else len(block)
            outcome = block[outcome_start:outcome_end]

            visible_values = _rsc_text_values(outcome)
            odds_values = []
            for value in visible_values:
                if not DROP.fullmatch(value.strip()):
                    odds_values.extend(_numbers(value))
            if len(odds_values) < 2:
                continue

            outcomes_with_odds += 1
            drop_match = DROP.search(outcome)
            # The URL fragment is the source of truth for the selected team.
            if outcome_match.group(1) != ("1" if selection == "P1" else "2"):
                continue
            parsed = {
                "previous": odds_values[0],
                "current": odds_values[1],
                "drop": (
                    -float(drop_match.group(1).replace(",", "."))
                    if drop_match else None
                ),
            }
            existing = event["outcomes"].get(selection)
            # Prefer the actual dropping row if the same side appears more than once.
            if existing is None or (
                existing["drop"] is None and parsed["drop"] is not None
            ):
                event["outcomes"][selection] = parsed
            if drop_match:
                outcomes_with_drop += 1

    result = []
    events_with_both_sides = 0
    events_missing_opponent = 0
    filter_rejections = 0

    for event in events.values():
        outcomes = event["outcomes"]
        if outcomes.get("P1") and outcomes.get("P2"):
            events_with_both_sides += 1

        for selection in ("P1", "P2"):
            selected = outcomes.get(selection)
            if not selected or selected["drop"] is None:
                continue
            opponent = outcomes.get("P2" if selection == "P1" else "P1")
            opponent_opening = opponent["previous"] if opponent else 0.0
            if opponent_opening <= 0:
                events_missing_opponent += 1

            candidate = DropCandidate(
                event_key=event_key_for_url(event["url"]),
                home_team=event["home"],
                away_team=event["away"],
                league=event["league"],
                kickoff_text=event["kickoff"],
                selection=selection,
                previous_odds=selected["previous"],
                current_odds=selected["current"],
                drop_percent=selected["drop"],
                match_url=event["url"],
                opponent_opening_odds=opponent_opening,
            )
            if keep_candidate(candidate):
                result.append(candidate)
            else:
                filter_rejections += 1

    if not result:
        logging.info(
            "OddsPortal RSC parser diagnostics: row-blocks=%d, rows-with-href=%d, "
            "rows-with-teams=%d, outcomes-with-odds=%d, dropped-outcomes=%d, "
            "unique-events=%d, events-with-both-sides=%d, "
            "dropped-sides-missing-opponent=%d, filter-rejections=%d",
            len(row_starts), rows_with_href, rows_with_teams, outcomes_with_odds,
            outcomes_with_drop, len(events), events_with_both_sides,
            events_missing_opponent, filter_rejections,
        )
    return result


def event_key_for_url(url):
    """Stable event identity shared by outcome rows with different URL fragments."""
    return hashlib.sha256(url.split("#", 1)[0].encode("utf-8")).hexdigest()


def parse_page(html, page_url=BASE):
    """Parse only football 1X2 rows; extract Home (P1) and Away (P2)."""
    soup = BeautifulSoup(html, "html.parser")
    result = []
    league = ""
    seen = set()

    for link in soup.select('a[href*="/football/"]'):
        row = _row_for(link)
        row_text = row.get_text(" ", strip=True)
        classes = " ".join(row.get("class", [])).lower()
        if "league" in classes or "header" in classes or "dark" in classes:
            league = row_text
            continue
        for previous in row.find_all_previous("tr"):
            previous_classes = " ".join(previous.get("class", [])).lower()
            if (
                "league" in previous_classes
                or "header" in previous_classes
                or "dark" in previous_classes
                or previous.select_one("[colspan]")
            ):
                league = previous.get_text(" ", strip=True)
                break

        cells = _cells(row)
        if len(cells) < 6:
            continue

        teams = link.get_text(" ", strip=True)
        if " - " not in teams:
            continue
        home, away = (part.strip() for part in teams.split(" - ", 1))

        drop_match = DROP.search(cells[2].get_text(" ", strip=True))
        if not drop_match:
            continue
        drop_percent = -float(drop_match.group(1).replace(",", "."))

        href = link.get("href", "")
        match_url = urljoin(page_url, href)
        selection = _selection_from_href(href)
        if selection is None:
            continue
        event_key = hashlib.sha256(
            match_url.split("#", 1)[0].encode("utf-8")
        ).hexdigest()
        signal_key = (event_key, selection)
        if signal_key in seen:
            continue
        seen.add(signal_key)

        side_index = 3 if selection == "P1" else 5
        for selected_side, index in ((selection, side_index),):
            values = _numbers(cells[index].get_text(" ", strip=True))
            if len(values) < 2:
                values = []
                for node in cells[index].find_all(["span", "div"]):
                    values.extend(_numbers(node.get_text(" ", strip=True)))
                values = list(dict.fromkeys(values))
            if len(values) < 2:
                continue

            previous_odds, current_odds = values[0], values[-1]
            candidate = DropCandidate(
                event_key=event_key,
                home_team=home,
                away_team=away,
                league=league,
                kickoff_text=cells[0].get_text(" ", strip=True),
                selection=selection,
                previous_odds=previous_odds,
                current_odds=current_odds,
                drop_percent=drop_percent,
                match_url=match_url,
                opponent_opening_odds=0.0,
            )
            if keep_candidate(candidate):
                result.append(candidate)

    return result


def _full_page_url(url):
    """Keep the supplied URL intact: _rsc identifies the requested Next.js RSC payload."""
    return url


def fetch_candidates(url):
    """Fetch the OddsPortal Next.js RSC endpoint using its transport header."""
    page_url = _full_page_url(url)
    session = requests.Session()
    session.headers.update(HEADERS)

    try:
        warmup = session.get(BASE + "/", timeout=TIMEOUT_SECONDS)
        logging.info(
            "OddsPortal warm-up: HTTP %s, content-type=%s, cookies=%s",
            warmup.status_code,
            warmup.headers.get("Content-Type", "unknown"),
            len(session.cookies),
        )
    except requests.RequestException as exc:
        logging.warning("OddsPortal warm-up failed: %s", exc)

    response = session.get(page_url, timeout=TIMEOUT_SECONDS)
    logging.info(
        "OddsPortal HTTP status: %s; content-type=%s; final-url=%s",
        response.status_code,
        response.headers.get("Content-Type", "unknown"),
        response.url,
    )
    response.raise_for_status()

    content_type = response.headers.get("Content-Type", "").lower()
    is_rsc = "text/x-component" in content_type
    is_html = "html" in content_type or response.text.lstrip().startswith("<")
    if not is_rsc and not is_html:
        preview = response.text[:240].replace("\\n", " ")
        raise RuntimeError(
            f"OddsPortal returned an unsupported response "
            f"(content type: {content_type or 'unknown'}; preview: {preview!r})"
        )

    html = response.text
    lowered = html.lower()

    # Challenge words can legitimately occur inside Next.js Flight/RSC data
    # (for example in serialized page modules or content). Only inspect an
    # HTML document for these markers; a valid text/x-component response is
    # not a challenge merely because one marker string appears somewhere.
    challenge_markers = (
        "captcha",
        "verify you are human",
        "access denied",
        "cloudflare ray id",
    )
    if is_html and any(marker in lowered for marker in challenge_markers):
        preview = " ".join(html[:1000].split())
        logging.error(
            "OddsPortal challenge details: content-type=%s, bytes=%d, "
            "server=%s, cf-ray=%s, preview=%s",
            content_type or "unknown",
            len(html),
            response.headers.get("Server", "unknown"),
            response.headers.get("CF-Ray", "none"),
            preview,
        )
        raise RuntimeError(
            "OddsPortal anti-bot HTML page received even after cookie warm-up; "
            "see 'challenge details' immediately above"
        )

    candidates = parse_rsc_page(html, response.url) if is_rsc else parse_page(html, response.url)
    if not candidates:
        # RSC contains the site's global navigation before the actual page
        # payload. Log unique football hrefs and data-key contexts rather than
        # only the first "/football/" strings, which are usually menu entries.
        href_values = re.findall(
            r'"href"\s*:\s*"([^"]*?/football/[^"]*)"', html
        )
        football_hrefs = list(dict.fromkeys(href_values))
        matchish_hrefs = [
            href for href in football_hrefs
            if len([part for part in href.split("/") if part]) >= 4
        ][:30]

        key_patterns = (
            r'"(?:odds|drop|percentage|movement|previous|opening|initial|current)[^"]*"',
            r'"(?:home|away|homeTeam|awayTeam|participant)[^"]*"',
        )
        data_samples = []
        for pattern in key_patterns:
            for match in list(re.finditer(pattern, html, re.IGNORECASE))[:8]:
                pos = match.start()
                data_samples.append(
                    " ".join(html[max(0, pos - 180):pos + 520].split())
                )

        # Capture the actual event records and odds widgets. The first
        # generic /football/ hits belong to navigation; these contexts are
        # anchored to real h2h event URLs and negative percentage values.
        event_contexts = []
        for href in matchish_hrefs[:5]:
            pos = html.find(href)
            if pos >= 0:
                event_contexts.append(
                    " ".join(html[max(0, pos - 500):pos + 1800].split())
                )

        drop_contexts = []
        for match in list(DROP.finditer(html))[:12]:
            pos = match.start()
            drop_contexts.append(
                " ".join(html[max(0, pos - 900):pos + 700].split())
            )

        tail = " ".join(html[-2200:].split())
        logging.warning(
            "OddsPortal %s response received (%d bytes), but no valid P1/P2 rows "
            "were parsed. football-hrefs=%d matchish-hrefs=%r "
            "drop-markers=%d event-contexts=%r drop-contexts=%r "
            "data-samples=%r payload-tail=%r",
            "RSC" if is_rsc else "HTML",
            len(html),
            len(football_hrefs),
            matchish_hrefs,
            len(DROP.findall(html)),
            event_contexts,
            drop_contexts,
            data_samples[:12],
            tail,
        )
    return candidates


def parse_balanced_odds_rsc_page(payload, page_url=BASE):
    """Extract same-event current P1/P2 prices for the separate BTTS research path.

    This is observation-only: it does not apply a threshold, predict BTTS, or
    alter the existing dropping-odds candidate parser.
    """
    source = payload or ""
    row_starts = [match.start() for match in RSC_ROW_END.finditer(source)]
    events = {}

    for row_index, row_start in enumerate(row_starts):
        row_end = row_starts[row_index + 1] if row_index + 1 < len(row_starts) else len(source)
        block = source[row_start:row_end]
        if re.search(r"(?:1st|2nd)\s+Half|first\s+half|second\s+half", block, re.I):
            continue

        href_match = re.search(
            r'"href"\s*:\s*"([^"]*?/football/h2h/[^"]*)"', block
        )
        if not href_match:
            continue
        href = (
            href_match.group(1)
            .replace(r"\u0026", "&")
            .replace(r"\u002F", "/")
            .replace(r"\/", "/")
        )
        selection = _selection_from_href(href)
        if selection is None:
            continue

        match_url = urljoin(page_url, href)
        event_key = event_key_for_url(match_url)
        home_match = re.search(r'"homeParticipant"\s*:\s*"([^"]+)"', block)
        away_match = re.search(r'"awayParticipant"\s*:\s*"([^"]+)"', block)
        if not (home_match and away_match):
            continue

        event = events.setdefault(event_key, {
            "event_key": event_key,
            "home_team": home_match.group(1).strip(),
            "away_team": away_match.group(1).strip(),
            "kickoff_text": "",
            "league": _extract_league(block, source, row_start),
            "match_url": match_url,
            "p1_current_odds": None,
            "p2_current_odds": None,
            "ambiguous": False,
        })
        date_match = re.search(r'"date"\s*:\s*"([^"]+)"', block)
        if date_match and not event["kickoff_text"]:
            event["kickoff_text"] = date_match.group(1)

        side_tag = "1" if selection == "P1" else "2"
        for outcome_match in re.finditer(r'\["\$","li","([12])",\{', block):
            if outcome_match.group(1) != side_tag:
                continue
            start = outcome_match.start()
            end_match = re.search(r'\["\$","li","(?:[12]|bookies)",\{', block[start + 1:])
            end = start + 1 + end_match.start() if end_match else len(block)
            outcome = block[start:end]
            values = []
            for value in _rsc_text_values(outcome):
                if not DROP.fullmatch(value.strip()):
                    values.extend(_numbers(value))
            if len(values) < 2:
                continue
            current = values[-1]
            if current <= 1.0:
                continue
            key = "p1_current_odds" if selection == "P1" else "p2_current_odds"
            existing = event[key]
            if existing is not None and abs(existing - current) > 0.0001:
                event["ambiguous"] = True
            else:
                event[key] = current

    # Incomplete or conflicting observations are not eligible for comparison.
    return [
        event for event in events.values()
        if not event["ambiguous"]
        and event["p1_current_odds"] is not None
        and event["p2_current_odds"] is not None
    ]
