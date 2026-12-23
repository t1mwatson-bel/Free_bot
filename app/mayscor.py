"""Mayscor football results. Match ordered names at the actual Moscow kickoff."""
import logging
import re
import unicodedata
from datetime import datetime, timedelta

import requests

from .scheduling import MOSCOW

URL = "https://mayscor.ru/api/matches.php"
LETTERS = str.maketrans(dict(zip(
    "абвгдеёжзийклмнопрстуфхцчшщыэюя",
    "a b v g d e e zh z i y k l m n o p r s t u f kh ts ch sh shch y e yu ya".split()
)))
# Whole names only. Do not remove youth, reserve or women's identifiers.
ALIASES = {
    "khart of layons": "heart of lions", "khart of layonz": "heart of lions",
    "khart of lions": "heart of lions", "khart of lionz": "heart of lions",
    "debibi utd": "debibi",
    "al shamal": "shamal", "umm salal sc": "umm salal",
    "redditch utd": "redditch",
    "uorchester": "worcester city", "worcester": "worcester city",
    "khoangan zyalay": "gia lai", "hoang anh gia lai": "gia lai",
    "khonlin khatin": "hong linh ha tinh", "khonglin khatin": "hong linh ha tinh",
}


def canonical(value):
    name = str(value or "").casefold().replace("ь", "").replace("ъ", "")
    name = name.translate(LETTERS)
    name = unicodedata.normalize("NFKD", name)
    name = "".join(c for c in name if not unicodedata.combining(c))
    name = " ".join(re.findall(r"[a-z0-9]+", name))
    name = re.sub(r"^(?:fc|fk|f c) | (?:fc|fk|f c)$", "", name)
    name = re.sub(r"\bu (\d{1,2})\b", r"u\1", name)
    name = re.sub(r"\b(united|yunayted)\b", "utd", name)
    return ALIASES.get(name, name)


def fetch(offset):
    response = requests.get(URL, params={"sport": "football", "date": offset},
                            timeout=(5, 25), allow_redirects=False)
    response.raise_for_status()
    rows = response.json()
    if not isinstance(rows, list):
        raise ValueError("Unexpected Mayscor body")
    return [r for r in rows if isinstance(r, dict) and r.get("blockType") == "match"]


def kickoff(game):
    try:
        return datetime.fromtimestamp(int(game["time"]), MOSCOW).replace(second=0, microsecond=0)
    except (ValueError, KeyError, TypeError, OSError, OverflowError):
        return None


def final(game, now):
    if str(game.get("status")) != "3" or not game.get("id"):
        return None
    values = [str(game.get("command"+side+"_score", "")) for side in "AB"]
    if not all(re.fullmatch("[0-9]{1,2}", n) for n in values):
        return None
    try:
        end = int(game.get("endTime") or 0)
        if end and not int(game["time"]) < end <= now.timestamp():
            return None
    except (ValueError, KeyError, TypeError):
        return None
    return tuple(map(int, values))


class Archive:
    """One cache per check. Never interpret a missing game as a loss."""
    def __init__(self, now, stop):
        self.now, self.stop = now, stop
        self.days = {}
        self.blocked = False
        self.failed = set()

    def load(self, day):
        if day in self.days or self.blocked or self.stop.is_set():
            return
        if self.days and self.stop.wait(1):
            return
        offset = (day - self.now.date()).days
        try:
            games = fetch(offset)
            self.days[day] = list(games)
            if not any(kickoff(game) and kickoff(game).date() == day for game in games):
                self.failed.add(day)
                logging.warning("Mayscor date=%s: нет игр за %s МСК", offset, day)
            logging.info("Mayscor date=%s: матчей=%d", offset, len(games))
        except (requests.RequestException, ValueError) as exc:
            code = getattr(getattr(exc, "response", None), "status_code", None)
            self.blocked = code in (401, 403, 429)
            self.failed.add(day)
            self.days[day] = []
            logging.warning("Mayscor date=%s: %s HTTP=%s", offset, type(exc).__name__, code)

    def lookup(self, when, row):
        day = when.date()
        self.load(day)
        if when.hour < 3:
            self.load(day - timedelta(days=1))
        if when.hour >= 21 and day < self.now.date():
            self.load(day + timedelta(days=1))
        pair = tuple(canonical(row[k]) for k in ("home_team", "away_team"))
        if not all(pair) or pair[0] == pair[1]:
            return None, "некорректная пара"
        found = {}
        at_time = set()
        similar = set()
        for games in self.days.values():
            for game in games:
                dt = kickoff(game)
                if dt is None or dt.date() != day:
                    continue
                names = tuple(canonical(game.get("command"+s+"_name")) for s in "AB")
                if dt == when:
                    at_time.add(game.get("id"))
                if pair[0] == names[0] or pair[1] == names[1]:
                    similar.add(f"{dt:%H:%M} {game.get('commandA_name')} — {game.get('commandB_name')}")
                if dt != when or names != pair:
                    continue
                event = game.get("id")
                result = final(game, self.now)
                if event in found and result != found[event]:
                    return None, "разные результаты"
                found[event] = result
        if not found:
            if day in self.failed or day not in self.days:
                reason = "архив за дату недоступен"
            elif not at_time:
                reason = "нет игр в эту минуту"
            else:
                reason = f"игр в эту минуту: {len(at_time)}, названия не совпали"
            if similar:
                reason += ", варианты: " + "; ".join(sorted(similar)[:3])
            logging.info("Mayscor %s / %s: %s", *pair, reason)
            return None, "нет совпадения"
        if len(found) != 1:
            return None, "несколько совпадений"
        event, result = next(iter(found.items()))
        if result is None:
            return None, "нет подтверждённого счёта"
        return (result, "mayscor:" + str(event)), "ok"
