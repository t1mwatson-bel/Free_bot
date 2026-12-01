""""Browser-rendered OddsPortal reader; no undocumented API assumed."""
import hashlib
import re
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright
from .models import DropCandidate
from .filters import keep_candidate

BASE = "https://www.oddsportal.com"
NUM = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s*$")
DROP = re.compile(r"[-−]\s*(\d+(?:[.,]\d+)?)\s*%")

def number(value):
    m = NUM.match((value or "").replace("\xa0", " "))
    return float(m.group(1).replace(",", ".")) if m else None

def parse_page(html: str):
    soup = BeautifulSoup(html, "html.parser")
    result, league = [], ""
    for row in soup.select("tr"):
        classes = " ".join(row.get("class", []))
        if "dark" in classes:
            league = " ".join(row.stripped_strings)
            continue
        link = row.select_one('a[href*="/football/"]')
        if not link:
            continue
        href = link.get("href", "")
        fragment = href.split("#", 1)[1] if "#" in href else ""
        if not fragment.upper().startswith("1X2"):
            continue
        cells = row.find_all("td", recursive=False)
        if len(cells) < 6:
            continue
        teams = " ".join(link.stripped_strings)
        if " - " not in teams:
            continue
        home, away = (x.strip() for x in teams.split(" - ", 1))
        dm = DROP.search(cells[2].get_text(" ", strip=True))
        if not dm:
            continue
        drop_pct = -float(dm.group(1).replace(",", "."))
        for selection, idx in (("P1", 3), ("P2", 5)):
            cell = cells[idx]
            cls = " ".join(cell.get("class", [])).lower()
            if "hdown" not in cls and "high" not in cls:
                continue
            odds = [number(x.get_text(" ", strip=True)) for x in cell.select("span")]
            odds = [x for x in odds if x is not None]
            if len(odds) < 2 or odds[0] <= odds[-1]:
                continue
            url = urljoin(BASE, href)
            key = hashlib.sha256(url.split("#", 1)[0].encode()).hexdigest()
            c = DropCandidate(key, home, away, league, cells[0].get_text(" ", strip=True),
                              selection, odds[0], odds[-1], drop_pct, url)
            if keep_candidate(c):
                result.append(c)
    return result

async def fetch_candidates(url: str, headless: bool = True):
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=headless)
        page = await browser.new_page(locale="en-US")
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=60000)
            await page.wait_for_timeout(2500)
            return parse_page(await page.content())
        finally:
            await browser.close()
