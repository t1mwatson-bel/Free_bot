import sqlite3
from pathlib import Path
from typing import Optional

from .models import DropCandidate

SCHEMA = """
CREATE TABLE IF NOT EXISTS odds_snapshots (
    id INTEGER PRIMARY KEY,
    event_key TEXT NOT NULL,
    selection TEXT NOT NULL CHECK(selection IN ('P1','P2')),
    previous_odds REAL NOT NULL,
    current_odds REAL NOT NULL,
    drop_percent REAL NOT NULL,
    observed_at TEXT NOT NULL,
    UNIQUE(event_key, selection, observed_at)
);
CREATE INDEX IF NOT EXISTS idx_snapshots_event
    ON odds_snapshots(event_key, selection, observed_at);

CREATE TABLE IF NOT EXISTS signals (
    id INTEGER PRIMARY KEY,
    event_key TEXT NOT NULL,
    home_team TEXT NOT NULL,
    away_team TEXT NOT NULL,
    selection TEXT NOT NULL CHECK(selection IN ('P1','P2')),
    target_team TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT NOT NULL,
    settled_at TEXT,
    final_score TEXT,
    league TEXT NOT NULL DEFAULT '',
    kickoff_text TEXT NOT NULL DEFAULT '',
    match_url TEXT NOT NULL DEFAULT '',
    previous_odds REAL NOT NULL DEFAULT 0,
    current_odds REAL NOT NULL DEFAULT 0,
    drop_percent REAL NOT NULL DEFAULT 0,
    opponent_opening_odds REAL NOT NULL DEFAULT 0,
    goal_probability REAL NOT NULL DEFAULT 0,
    favorite_team TEXT NOT NULL DEFAULT '',
    prediction_type TEXT NOT NULL DEFAULT 'team_goal',
    p1_odds REAL,
    p2_odds REAL,
    sent_at TEXT,
    telegram_chat_id TEXT,
    telegram_message_id INTEGER,
    UNIQUE(event_key, selection)
);
CREATE INDEX IF NOT EXISTS idx_signals_created ON signals(created_at);
CREATE INDEX IF NOT EXISTS idx_signals_status ON signals(status, sent_at);
"""


class Database:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def connect(self):
        con = sqlite3.connect(str(self.path), timeout=30)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA busy_timeout=30000")
        con.execute("PRAGMA journal_mode=WAL")
        return con

    def initialize(self):
        with self.connect() as con:
            con.executescript(SCHEMA)
            # Safe additive migration for databases created by earlier project builds.
            existing = {
                row["name"] for row in con.execute("PRAGMA table_info(signals)")
            }
            migrations = {
                "league": "TEXT NOT NULL DEFAULT ''",
                "kickoff_text": "TEXT NOT NULL DEFAULT ''",
                "match_url": "TEXT NOT NULL DEFAULT ''",
                "previous_odds": "REAL NOT NULL DEFAULT 0",
                "current_odds": "REAL NOT NULL DEFAULT 0",
                "drop_percent": "REAL NOT NULL DEFAULT 0",
                "opponent_opening_odds": "REAL NOT NULL DEFAULT 0",
                "goal_probability": "REAL NOT NULL DEFAULT 0",
                "favorite_team": "TEXT NOT NULL DEFAULT ''",
                "prediction_type": "TEXT NOT NULL DEFAULT 'team_goal'",
                "p1_odds": "REAL",
                "p2_odds": "REAL",
                "sent_at": "TEXT",
                "telegram_chat_id": "TEXT",
                "telegram_message_id": "INTEGER",
            }
            for name, declaration in migrations.items():
                if name not in existing:
                    con.execute(f"ALTER TABLE signals ADD COLUMN {name} {declaration}")

    def save_snapshot(self, candidate: DropCandidate, stamp: str):
        with self.connect() as con:
            con.execute(
                """
                INSERT OR IGNORE INTO odds_snapshots
                    (event_key, selection, previous_odds, current_odds,
                     drop_percent, observed_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    candidate.event_key,
                    candidate.selection,
                    candidate.previous_odds,
                    candidate.current_odds,
                    candidate.drop_percent,
                    stamp,
                ),
            )

    def create_signal(
        self, candidate: DropCandidate, stamp: str,
        prediction_type: str = "team_goal", p1_odds=None, p2_odds=None,
    ) -> Optional[int]:
        """Create one signal per match and outcome; return its ID only when new."""
        with self.connect() as con:
            cursor = con.execute(
                """
                INSERT OR IGNORE INTO signals
                    (event_key, home_team, away_team, selection, target_team,
                     status, created_at, league, kickoff_text, match_url,
                     previous_odds, current_odds, drop_percent,
                     opponent_opening_odds, goal_probability, favorite_team,
                     prediction_type, p1_odds, p2_odds)
                VALUES (?, ?, ?, ?, ?, 'pending', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    candidate.event_key,
                    candidate.home_team,
                    candidate.away_team,
                    candidate.selection,
                    candidate.target_team,
                    stamp,
                    candidate.league,
                    candidate.kickoff_text,
                    candidate.match_url,
                    candidate.previous_odds,
                    candidate.current_odds,
                    candidate.drop_percent,
                    candidate.opponent_opening_odds,
                    candidate.goal_probability,
                    candidate.favorite_team,
                    prediction_type,
                    p1_odds,
                    p2_odds,
                ),
            )
            if cursor.rowcount == 1:
                return cursor.lastrowid
            # Refresh only an unsent pending signal; preserve published history.
            con.execute(
                """
                UPDATE signals SET
                    home_team=?, away_team=?, target_team=?, league=?, kickoff_text=?,
                    match_url=?, previous_odds=?, current_odds=?, drop_percent=?,
                    opponent_opening_odds=?, goal_probability=?, favorite_team=?,
                    prediction_type=?, p1_odds=?, p2_odds=?
                WHERE event_key=? AND selection=? AND sent_at IS NULL AND status='pending'
                """,
                (
                    candidate.home_team, candidate.away_team, candidate.target_team,
                    candidate.league, candidate.kickoff_text, candidate.match_url,
                    candidate.previous_odds, candidate.current_odds, candidate.drop_percent,
                    candidate.opponent_opening_odds, candidate.goal_probability,
                    candidate.favorite_team, prediction_type, p1_odds, p2_odds,
                    candidate.event_key, candidate.selection,
                ),
            )
            return None

    def suppress_unsent_signals_not_in(self, eligible_pairs, target_date):
        """Keep old unsent history but prevent stale, ineligible signals being published."""
        from .scheduling import kickoff_moscow_date

        eligible = set(eligible_pairs)
        suppressed = 0
        with self.connect() as con:
            rows = con.execute(
                """
                SELECT id, event_key, selection, kickoff_text
                FROM signals
                WHERE sent_at IS NULL AND status = 'pending'
                """
            ).fetchall()
            for row in rows:
                if kickoff_moscow_date(row["kickoff_text"]) != target_date:
                    continue
                if (row["event_key"], row["selection"]) in eligible:
                    continue
                cursor = con.execute(
                    """
                    UPDATE signals SET status = 'suppressed'
                    WHERE id = ? AND sent_at IS NULL AND status = 'pending'
                    """,
                    (row["id"],),
                )
                suppressed += cursor.rowcount
        return suppressed

    def get_unsent_signals(self, limit: int = 100):
        with self.connect() as con:
            rows = con.execute(
                """
                SELECT * FROM signals
                WHERE sent_at IS NULL AND status = 'pending'
                ORDER BY id ASC LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(row) for row in rows]

    def mark_signal_sent(self, signal_id: int, chat_id, message_id: int, stamp: str):
        with self.connect() as con:
            con.execute(
                """
                UPDATE signals
                SET sent_at = ?, telegram_chat_id = ?, telegram_message_id = ?
                WHERE id = ? AND sent_at IS NULL
                """,
                (stamp, str(chat_id), int(message_id), signal_id),
            )

    def get_trend(self, event_key: str, selection: str, limit: int = 8):
        with self.connect() as con:
            rows = con.execute(
                """
                SELECT current_odds FROM odds_snapshots
                WHERE event_key = ? AND selection = ?
                ORDER BY observed_at DESC, id DESC LIMIT ?
                """,
                (event_key, selection, limit),
            ).fetchall()
        return [float(row["current_odds"]) for row in reversed(rows)]

    def get_signal(self, signal_id: int):
        with self.connect() as con:
            row = con.execute(
                "SELECT * FROM signals WHERE id = ?", (signal_id,)
            ).fetchone()
            return dict(row) if row else None

    def settle_signal(self, signal_id: int, status: str, final_score: str, stamp: str):
        if status not in {"successful", "failed"}:
            raise ValueError("status must be successful or failed")
        with self.connect() as con:
            cursor = con.execute(
                """
                UPDATE signals
                SET status = ?, final_score = ?, settled_at = ?
                WHERE id = ? AND status IN ('pending', 'unverified')
                """,
                (status, final_score, stamp, signal_id),
            )
            if cursor.rowcount != 1:
                return None
            row = con.execute(
                "SELECT * FROM signals WHERE id = ?", (signal_id,)
            ).fetchone()
            return dict(row) if row else None

    def get_stats(self, days: Optional[int] = None):
        where = ""
        params = ()
        if days is not None:
            where = "WHERE created_at >= datetime('now', ?)"
            params = (f"-{int(days)} days",)
        with self.connect() as con:
            row = con.execute(
                f"""
                SELECT
                    COUNT(*) AS total,
                    SUM(CASE WHEN status = 'successful' THEN 1 ELSE 0 END) AS successful,
                    SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END) AS failed,
                    SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END) AS pending,
                    SUM(CASE WHEN status = 'unverified' THEN 1 ELSE 0 END) AS unverified,
                    SUM(CASE WHEN status = 'suppressed' THEN 1 ELSE 0 END) AS suppressed
                FROM signals {where}
                """,
                params,
            ).fetchone()
        data = dict(row)
        for key in ("successful", "failed", "pending", "unverified", "suppressed"):
            data[key] = int(data[key] or 0)
        data["total"] = int(data["total"] or 0)
        completed = data["successful"] + data["failed"]
        data["success_rate"] = (
            round(data["successful"] * 100 / completed, 1) if completed else 0.0
        )
        return data
