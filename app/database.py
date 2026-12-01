import sqlite3
from pathlib import Path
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
 UNIQUE(event_key, selection)
);
"""

class Database:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def connect(self):
        con = sqlite3.connect(self.path)
        con.row_factory = sqlite3.Row
        return con

    def initialize(self):
        with self.connect() as con:
            con.executescript(SCHEMA)

    def save_snapshot(self, c: DropCandidate, stamp: str):
        with self.connect() as con:
            con.execute(
                "INSERT OR IGNORE INTO odds_snapshots "
                "(event_key,selection,previous_odds,current_odds,drop_percent,observed_at) "
                "VALUES (?,?,?,?,?,?)",
                (c.event_key,c.selection,c.previous_odds,c.current_odds,c.drop_percent,stamp)
            )
