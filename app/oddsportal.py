"""HTTP-only OddsPortal reader for Bothost (no browser runtime)."""
import hashlib
import logging
import re
from urllib.parse import urljoin, urlsplit, urlunsplit, parse_qsl, urlencode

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
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": BASE + "/",
}

NUMBER = re.compile(r"(?<![\w])\d+(?:[.,]\d+)?(?![\w])")
DROP = re.compile(r"[-−]\s*(\d+(?:[.,]\d+)?)\s*%")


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
    # Some OddsPortal layouts use div-based rows and CSS grid cells.
    direct = row.find_all(["div", "span"], recursive=False)
    if len(direct) >= 6:
        return direct
    marked = row.select(
        '[class*="cell"], [class*="Cell"], [class*="odds"], [class*="Odds"]'
    )
    return marked if len(marked) >= 6 else direct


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
        event_key = hashlib.sha256(
            match_url.split("#", 1)[0].encode("utf-8")
        ).hexdigest()
        if event_key in seen:
            continue
        seen.add(event_key)

        for selection, index in (("P1", 3), ("P2", 5)):
            values = _numbers(cells[index].get_text(" ", strip=True))
            if len(values) < 2:
                # The odds may be split across nested spans with hidden labels.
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
            )
            if keep_candidate(candidate):
                result.append(candidate)

    return result


def _full_page_url(url):
    """Remove Next.js RSC transport marker so the request returns a full HTML page."""
    parts = urlsplit(url)
    query = [(key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True)
             if key != "_rsc"]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))



CHALLENGE_MARKERS = (
    "verify you are human",
    "cloudflare ray id",
    "cf-chl-",
    "challenge-platform",
    "just a moment...",
    "attention required! | cloudflare",
    "incapsula incident id",
    "perimeterx",
)


def _challenge_marker(html):
    """Return a strong challenge signature; generic words are not sufficient."""
    lowered = (html or "").lower()
    for marker in CHALLENGE_MARKERS:
        if marker in lowered:
            return marker

    soup = BeautifulSoup(html or "", "html.parser")
    title = soup.title.get_text(" ", strip=True).lower() if soup.title else ""
    if "access denied" in title or "captcha" in title:
        return title[:100]
    for heading in soup.select("h1, h2"):
        heading_text = heading.get_text(" ", strip=True).lower()
        if heading_text in ("access denied", "verify you are human"):
            return heading_text
    return None


def _page_diagnostics(html):
    """Return short, non-secret page metadata for actionable logs."""
    soup = BeautifulSoup(html or "", "html.parser")
    title = soup.title.get_text(" ", strip=True) if soup.title else "(no title)"
    for node in soup.select("script, style, noscript"):
        node.decompose()
    preview = re.sub(r"\\s+", " ", soup.get_text(" ", strip=True))[:240]
    return title[:120], preview

def fetch_candidates(url):
    """Fetch the public page as HTML; _rsc is an internal Next.js transport parameter."""
    page_url = _full_page_url(url)
    response = requests.get(page_url, headers=HEADERS, timeout=TIMEOUT_SECONDS)
    logging.info("OddsPortal HTTP status: %s", response.status_code)
    response.raise_for_status()

    content_type = response.headers.get("Content-Type", "").lower()
    if "html" not in content_type and not response.text.lstrip().startswith("<"):
        raise RuntimeError(
            f"OddsPortal did not return a full HTML page (content type: "
            f"{content_type or 'unknown'}). The response cannot be parsed as a page."
        )

    html = response.text
    title, preview = _page_diagnostics(html)
    marker = _challenge_marker(html)
    if marker:
        logging.error(
            "OddsPortal challenge signature detected: marker=%r title=%r "
            "url=%s bytes=%d preview=%r",
            marker, title, response.url, len(html), preview,
        )
        raise RuntimeError(
            f"OddsPortal returned a challenge page (signature: {marker!r}; "
            f"title: {title!r}; response bytes: {len(html)})"
        )

    logging.info(
        "OddsPortal page received: title=%r url=%s content_type=%r bytes=%d",
        title, response.url, content_type, len(html),
    )
    candidates = parse_page(html, response.url)
    if not candidates:
        logging.warning(
            "OddsPortal returned HTML but parser found no valid P1/P2 rows: "
            "title=%r url=%s bytes=%d preview=%r. This is not classified as a challenge.",
            title, response.url, len(html), preview,
        )
    return candidates
