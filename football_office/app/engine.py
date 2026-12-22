"""Обработка наблюдений. Порог сигнала пока намеренно не активирован."""
from app.odds_math import drop_percent


def evaluate_match(storage, match_id: str, minimum_drop_percent=None):
    rows = storage.recent_snapshots(match_id, 2)
    if len(rows) < 2:
        return {"status": "insufficient_history", "match_id": str(match_id)}

    older, latest = rows[1], rows[0]
    first = older.get("outsider_win_odds")
    current = latest.get("outsider_win_odds")
    if not first or not current:
        return {"status": "missing_odds", "match_id": str(match_id)}

    drop = drop_percent(float(first), float(current))
    result = {
        "status": "candidate_unconfirmed",
        "match_id": str(match_id),
        "outsider_team": latest.get("outsider_team"),
        "initial_odds": float(first),
        "current_odds": float(current),
        "drop_percent": round(drop, 2),
        "goal_odds": latest.get("outsider_goal_odds"),
        "reason": "Просадка рассчитана; правила допуска ещё не подтверждены.",
    }
    if minimum_drop_percent is not None:
        result["status"] = "candidate" if drop >= float(minimum_drop_percent) else "filtered_out"
    return result
