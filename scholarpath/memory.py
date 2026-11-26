"""Long-term memory: what we remember about a student across sessions (SQLite, one small key-value table)."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from scholarpath.schemas import StudentProfile


class MemoryStore:
    def __init__(self, path: Optional[str | Path] = None):
        """path=None keeps everything in memory (tests); a file path keeps it between runs."""
        self.conn = sqlite3.connect(str(path) if path else ":memory:", check_same_thread=False, timeout=30)
        self.conn.execute("PRAGMA journal_mode=WAL")   # several programs (notebook, chat, evaluation) may share the file
        self.conn.execute("""CREATE TABLE IF NOT EXISTS kv (
            user_id TEXT NOT NULL, key TEXT NOT NULL, value TEXT NOT NULL, updated TEXT NOT NULL,
            PRIMARY KEY (user_id, key))""")
        self.conn.commit()

    def get(self, user_id: str, key: str, default: Any = None) -> Any:
        row = self.conn.execute("SELECT value FROM kv WHERE user_id=? AND key=?", (user_id, key)).fetchone()
        return json.loads(row[0]) if row else default

    def put(self, user_id: str, key: str, value: Any) -> None:
        self.conn.execute("INSERT OR REPLACE INTO kv VALUES (?,?,?,?)",
                          (user_id, key, json.dumps(value), datetime.now(timezone.utc).isoformat()))
        self.conn.commit()

    def append(self, user_id: str, key: str, item: Any, keep: int = 50) -> None:
        items = self.get(user_id, key, [])
        items.append(item)
        self.put(user_id, key, items[-keep:])

    def forget(self, user_id: str) -> None:
        self.conn.execute("DELETE FROM kv WHERE user_id=?", (user_id,))
        self.conn.commit()

    # ---- helpers for the things we actually keep
    def load_profile(self, user_id: str) -> Optional[StudentProfile]:
        data = self.get(user_id, "profile")
        return StudentProfile(**data) if data else None

    def save_profile(self, user_id: str, profile: StudentProfile) -> None:
        self.put(user_id, "profile", profile.model_dump())

    def shortlist(self, user_id: str) -> list[str]:
        return self.get(user_id, "shortlist", [])

    def add_to_shortlist(self, user_id: str, programme_ids: list[str]) -> None:
        current = self.shortlist(user_id)
        self.put(user_id, "shortlist", current + [p for p in programme_ids if p not in current])

    def log_email(self, user_id: str, entry: dict) -> None:
        self.append(user_id, "emails", entry)
