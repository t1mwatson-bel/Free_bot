"""Settlement for published forecasts only. Never log URLs with credentials."""
import logging
import os
import re
import unicodedata
from collections import defaultdict
from datetime import datetime, timezone, timedelta

import requests

from .mayscor import Archive, canonical

from .scheduling import MOSCOW, kickoff_moscow_datetime
from .telegram_bot import TelegramBot, format_signal_card

URL = "https://api-statistics.ruscore.ru/v1/events"
ALIASES = {"hoang anh gia lai": "gia lai"}


def normalize(value):
    name = unicodedata.normalize("NFKD", str(value or "").casefold())
    name = "".join(c for c in name if not unicodedata.combining(c))
    name = " ".join(re.findall(r"[a-z0-9а-я]+", name))
    name = re.sub(r"\bu (\d{1,2})\b", r"u\1", name)
    name = re.sub(r"\bunited\b", "utd", name)
    name = re.sub(r"^(?:fc|fk|f c|фк) | (?:fc|fk|f c|фк)$", "", name)
    return ALIASES.get(name, canonical(name))


def names(team):
    return {normalize(team.get(k)) for k in ("name", "slug", "name_en", "slug_en")} - {""}


def minute(dt):
    return dt.astimezone(MOSCOW).replace(second=0, microsecond=0)


def add_english(index, translated):
    # Only add names to the same event, kickoff and ordered pair of team IDs.
    for when, events in index.items():
        by_id = {m["id"]: m for m in translated.get(when, [])}
        for m in events:
            other = by_id.get(m["id"])
            if not other or not all(m[k].get("id") and m[k]["id"] == other[k].get("id")
                                    for k in ("home", "away")):
                continue
            for k in ("home", "away"):
                for field in ("name", "slug"):
                    m[k][field + "_en"] = other[k].get(field)


def fixtures(payload):
    index = defaultdict(list)
    for group in payload["data"]:
        if group.get("sport", {}).get("label") != "football":
            continue
        for match in group["events"]:
            if not all(isinstance(match.get(k), dict) for k in ("home", "away")):
                continue
            dt = datetime.fromisoformat(match["time"].replace("Z", "+00:00"))
            if dt.tzinfo and match.get("id"):
                index[minute(dt)].append(match)
    return index


def score(match):
    status = match["status"]
    if status.get("label") != "ended" or status.get("isLive") is not False:
        return None
    rows = match["score"]
    if any(r["type"] not in ("overall", "regular_period") for r in rows):
        return None
    def pairs(kind):
        result = []
        for r in rows:
            if r["type"] == kind:
                values = [str(r.get(side)) for side in ("home", "away")]
                if not all(re.fullmatch("[0-9]{1,2}", v) for v in values):
                    return []
                result.append(tuple(map(int, values)))
        return result
    total, halves = pairs("overall"), pairs("regular_period")
    if len(total) != 1:
        return None
    if len(rows) == 1 or (len(halves) == 2 and len(rows) == 3 and
                          tuple(map(sum, zip(*halves))) == total[0]):
        return total[0]
    return None


def candidates(signal, matches):
    home, away = (normalize(signal[key]) for key in ("home_team", "away_team"))
    if not home or not away or home == away:
        return []
    return [m for m in matches if home in names(m["home"]) and away in names(m["away"])]


def resolve(signal, matches):
    found = candidates(signal, matches)
    if len(found) != 1:
        return None
    result = score(found[0])
    if result is None:
        return None
    return outcome(signal, result, found[0]["id"])


def outcome(signal, result, event_id):
    home, away = (normalize(signal[key]) for key in ("home_team", "away_team"))
    if not home or not away or home == away:
        return None
    a, b = result
    if signal["prediction_type"] == "btts_yes":
        won = a > 0 and b > 0
    elif signal["prediction_type"] == "team_goal":
        target = normalize(signal["target_team"])
        if target not in (home, away):
            return None
        won = (a if target == home else b) > 0
    else:
        return None
    return ("successful" if won else "failed", f"{a}:{b}", event_id)


def access_diagnostic(response):
    """Only return fixed labels, never server text, headers or query strings."""
    mime = response.headers.get("Content-Type", "").lower()
    kind = "JSON" if "json" in mime else "HTML" if "html" in mime else "other"
    body = response.content[:4096].decode("utf-8", "ignore").casefold()
    markers = (
        ("ключ отклонён", ("invalid api key", "invalid api_key", "invalid_api_key",
                           "api key is invalid", "неверный ключ")),
        ("ключ отсутствует", ("missing api key", "api key is required")),
        ("ключ истёк", ("api key expired", "expired api key")),
        ("ограничение IP", ("ip not allowed", "ip is not allowed", "ip blocked")),
        ("ограничение источника", ("invalid origin", "invalid referer", "domain not allowed")),
        ("лимит запросов", ("rate limit exceeded", "too many requests")),
        ("проверка браузера", ("cf-chl-", "captcha", "just a moment...")),
    )
    reason = next((label for label, terms in markers if any(t in body for t in terms)),
                  "нет распознанной причины")
    return f"{kind}, {reason}"


def fetch(day, key, lang="ru"):
    response = requests.get(URL, params=dict(app_id="ruscore", api_key=key,
        lang=lang, tz="Europe/Moscow", sport=1, date=day.isoformat()),
        timeout=(5, 15), allow_redirects=False)
    if response.status_code in (401, 403, 429):
        logging.warning("Ruscore HTTP=%s (%s): %s", response.status_code, lang,
                        access_diagnostic(response))
    response.raise_for_status()
    return response.json()


def persist(db, sid, result):
    status, final, event = result
    with db.connect() as con:
        updated = con.execute("""UPDATE signals SET status=?, final_score=?, settled_at=?
          WHERE id=? AND status='pending' AND sent_at IS NOT NULL""",
          (status, final, datetime.now(timezone.utc).isoformat(), sid))
        if not updated.rowcount:
            return False
        con.execute("INSERT INTO ruscore_results(signal_id,event_id) VALUES(?,?)", (sid,event))
    return True


def deliver(db, bot, stop):
    with db.connect() as con:
        rows = con.execute("""SELECT s.* FROM signals s JOIN ruscore_results r
            ON s.id=r.signal_id WHERE r.edited=0 ORDER BY s.id""").fetchall()
    for row in rows:
        if stop.is_set():
            return
        try:
            bot.edit_message(row["telegram_chat_id"], row["telegram_message_id"],
                             format_signal_card(dict(row)))
        except Exception as exc:
            response = getattr(exc, "response", None)
            if response is None or "message is not modified" not in response.text.lower():
                logging.warning("Результаты: повтор редактирования карточки %s позже", row["id"])
                if getattr(response, "status_code", None) == 429:
                    break
                continue
        with db.connect() as con:
            con.execute("UPDATE ruscore_results SET edited=1 WHERE signal_id=?", (row["id"],))
        if stop.wait(1.1):
            break


RESULT_WINDOW = timedelta(hours=48)


def check(db, key, stop, now, last):
    by_day = defaultdict(list)
    with db.connect() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS ruscore_results(
          signal_id INTEGER PRIMARY KEY,event_id INTEGER NOT NULL,edited INTEGER DEFAULT 0)""")
        rows = con.execute("""SELECT * FROM signals WHERE status='pending'
            AND sent_at IS NOT NULL AND telegram_message_id IS NOT NULL
            AND telegram_chat_id IS NOT NULL""").fetchall()
    for row in rows:
        when = kickoff_moscow_datetime(row["kickoff_text"])
        if not when or now >= when + RESULT_WINDOW:
            reason = "invalid_kickoff" if not when else "expired"
            if persist(db, row["id"], ("unverified", None, reason)):
                logging.info("Результат #%s не подтверждён: %s", row["id"], reason)
        elif when <= now:
            when = minute(when)
            by_day[when.date()].append((when, row))
    logging.info("Результаты: ожидают=%d, дат для сверки=%d", len(rows), len(by_day))
    archive = Archive(now, stop)
    backup = bool(key)
    for day in sorted(by_day, reverse=True):
        if stop.is_set():
            break
        if day < now.date()-timedelta(days=1) and last.get(day) == now.date():
            continue
        pending = []
        for when, row in by_day[day]:
            match, reason = archive.lookup(when, row)
            if stop.is_set():
                return
            result = outcome(row, *match) if match else None
            if result and persist(db, row["id"], result):
                logging.info("Mayscor #%s: %s — %s | %s %s | %s", row["id"],
                             row["home_team"], row["away_team"], result[1], result[0], result[2])
            elif not result:
                logging.info("Mayscor #%s %s МСК %s — %s: %s", row["id"],
                             when.strftime("%d.%m %H:%M"), row["home_team"], row["away_team"],
                             reason if not match else "неизвестный прогноз")
                if reason == "нет совпадения":
                    pending.append((when, row))
        # A failed download must not suppress the next archive check for 24 hours.
        if day in archive.days and day not in archive.failed:
            last[day] = now.date()
        if not pending or not backup:
            continue
        try:
            index = fixtures(fetch(day, key))
        except Exception as exc:
            code = getattr(getattr(exc, "response", None), "status_code", None)
            logging.warning("Ruscore %s: %s HTTP=%s", day, type(exc).__name__, code)
            if code in (401, 403, 429):
                backup = False
            continue
        if any(index.get(t) and not candidates(r, index[t]) for t, r in pending):
            try:
                add_english(index, fixtures(fetch(day, key, "en")))
            except Exception as exc:
                logging.warning("Ruscore %s: английские названия недоступны (%s), использую slug",
                                day, type(exc).__name__)
        count = 0
        for when, row in pending:
            try:
                games = index.get(when, [])
                found = candidates(row, games)
                result = resolve(row, games)
                if not result:
                    if not games:
                        reason = "нет матчей в эту минуту"
                    elif not found:
                        pairs = ["%s / %s" % (m["home"].get("slug"), m["away"].get("slug"))
                                 for m in games[:5]]
                        reason = "названия не совпали, Ruscore: " + "; ".join(pairs)
                    elif len(found) > 1:
                        reason = "несколько совпадений"
                    else:
                        reason = "статус %s, расчёт отложен" % found[0]["status"].get("label")
                    logging.info("Ruscore #%s %s МСК %s — %s: %s", row["id"],
                                 when.strftime("%d.%m %H:%M"), row["home_team"], row["away_team"], reason)
            except (TypeError, KeyError, ValueError, AttributeError):
                result = None
            if result and persist(db, row["id"], result):
                logging.info("Ruscore #%s: %s — %s | ID=%s | %s %s", row["id"],
                             row["home_team"], row["away_team"], result[2], result[1], result[0])
                count += 1
        logging.info("Ruscore %s: проверено=%d, закрыто=%d", day, len(pending), count)
        stop.wait(1)


def run_results(db, token, stop):
    key = os.getenv("RUSCORE_API_KEY", "").strip()
    logging.info("Результаты: Mayscor основной, резерв Ruscore %s", "вкл" if key else "выкл")
    bot = TelegramBot(token)
    last = {}
    while not stop.is_set():
        try:
            check(db, key, stop, datetime.now(MOSCOW), last)
            deliver(db, bot, stop)
        except Exception as exc:
            logging.error("Результаты: ошибка проверки %s", type(exc).__name__)
        stop.wait(1800)
