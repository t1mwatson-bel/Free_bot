"""Read football snapshots. A paused clock or a missing game never settles a bet."""
import re


def parse_game(game):
    sport = game.get("sport") or {}
    if sport.get("id") != 1 or not game.get("id"):
        return None
    scores = game.get("scores") or {}
    timer = scores.get("timer") or {}
    seconds = timer.get("timeSec")
    match = re.fullmatch(r"(\d+)\s*[-:]\s*(\d+)", str(scores.get("fullScore")))
    if not match or type(seconds) is not int or seconds < 0:
        return None
    teams = [game.get(k) or {} for k in ("opponent1", "opponent2")]
    names = [x.get("fullName") or x.get("fullNameEng") for x in teams]
    if not all(names):
        return None
    stats = {row["name"]: (str(row["s1"]), str(row["s2"]))
             for row in (scores.get("tabloStats") or {}).get("0", [])
             if isinstance(row, dict) and row.get("name")
             and row.get("s1") is not None and row.get("s2") is not None}
    half = next((p for p in scores.get("periodScores") or []
                 if isinstance(p, dict) and p.get("period") == 1), {})
    return dict(id=str(game["id"]), teams=names, seconds=seconds,
                score=tuple(map(int, match.groups())), stats=stats,
                first_half=(half.get("scoreOpp1"), half.get("scoreOpp2")),
                period=scores.get("currentPeriod"),
                state="break" if scores.get("isBreak") else
                "running" if timer.get("timeRun") is True else "paused")


def snapshots(games):
    for game in games:
        if isinstance(game, dict):
            try:
                row = parse_game(game)
            except (TypeError, AttributeError, ValueError):
                continue
            if row:
                yield row


def commentary(row):
    m, s = divmod(row["seconds"], 60)
    clock = f"{m:02}:{s:02}"
    if row["state"] == "break":
        clock = "Перерыв"
    elif row["state"] == "paused":
        clock += " · часы остановлены"
    home, away = row["teams"]
    a, b = row["score"]
    lines = [f"⚽ {clock} · {home} {a}:{b} {away}"]
    for key in ("Удары в створ", "xG", "Угловые"):
        if key in row["stats"]:
            x, y = row["stats"][key]
            lines.append(f"{key}  {x} — {y}")
    return "\n".join(lines)


def new_first_half_goal(previous, current, selection):
    """Candidate only. Requires a known target side and consecutive observations."""
    if not previous or selection not in ("P1", "P2"):
        return False
    if any(previous[k] != current[k] for k in ("id", "teams")):
        return False
    if previous["period"] != 1 or previous["state"] != "running":
        return False
    if current["period"] != 1 or current["state"] != "running":
        return False
    if current["seconds"] < previous["seconds"]:
        return False
    i = 0 if selection == "P1" else 1
    return (current["score"][i] > previous["score"][i]
            and current["first_half"] == current["score"]
            and previous["first_half"] == previous["score"])
