"""Хранение наблюдений и сигналов в SQLite."""
import json
import sqlite3
from pathlib import Path


class Storage:
    def __init__(self, db_path: str):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def connect(self):
        con = sqlite3.connect(self.db_path)
        con.row_factory = sqlite3.Row
        return con

    def _init_db(self):
        with self.connect() as con:
            con.executescript("""
            CREATE TABLE IF NOT EXISTS odds_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                captured_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                source TEXT NOT NULL,
                match_id TEXT NOT NULL,
                home_team TEXT,
                away_team TEXT,
                league TEXT,
                outsider_side TEXT,
                outsider_team TEXT,
                outsider_win_odds REAL,
                outsider_goal_odds REAL,
                raw_json TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_snapshots_match
                ON odds_snapshots(match_id, captured_at);
            CREATE TABLE IF NOT EXISTS signals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                match_id TEXT NOT NULL,
                outsider_team TEXT,
                initial_odds REAL,
                current_odds REAL,
                drop_percent REAL,
                goal_odds REAL,
                status TEXT NOT NULL DEFAULT 'candidate',
                reason TEXT
            );
            CREATE TABLE IF NOT EXISTS match_results (
                match_id TEXT PRIMARY KEY,
                final_score TEXT,
                outsider_scored INTEGER,
                result_source TEXT,
                confirmed_at TEXT
            );
            CREATE TABLE IF NOT EXISTS office_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                event_type TEXT NOT NULL,
                payload_json TEXT NOT NULL
            );
            """)

    def save_snapshot(self, item: dict):
        with self.connect() as con:
            cur = con.execute("""INSERT INTO odds_snapshots
                (source, match_id, home_team, away_team, league, outsider_side,
                 outsider_team, outsider_win_odds, outsider_goal_odds, raw_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (item.get("source", "unknown"), str(item["match_id"]),
                 item.get("home_team"), item.get("away_team"), item.get("league"),
                 item.get("outsider_side"), item.get("outsider_team"),
                 item.get("outsider_win_odds"), item.get("outsider_goal_odds"),
                 json.dumps(item.get("raw", {}), ensure_ascii=False)))
            return cur.lastrowid

    def recent_snapshots(self, match_id: str, limit: int = 2):
        with self.connect() as con:
            rows = con.execute("""SELECT * FROM odds_snapshots
                WHERE match_id=? ORDER BY id DESC LIMIT ?""", (str(match_id), limit)).fetchall()
            return [dict(r) for r in rows]

    def save_signal(self, item: dict):
        with self.connect() as con:
            cur = con.execute("""INSERT INTO signals
                (match_id, outsider_team, initial_odds, current_odds,
                 drop_percent, goal_odds, status, reason)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (str(item["match_id"]), item.get("outsider_team"),
                 item.get("initial_odds"), item.get("current_odds"),
                 item.get("drop_percent"), item.get("goal_odds"),
                 item.get("status", "candidate"), item.get("reason")))
            con.execute("INSERT INTO office_events(event_type,payload_json) VALUES(?,?)",
                        ("signal_created", json.dumps(item, ensure_ascii=False)))
            return cur.lastrowid
