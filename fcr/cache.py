"""SQLite response cache keyed by the sha256 of the full request. Only successful calls are cached."""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path


class Cache:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, timeout=60)  # several runs may share the cache
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS responses (key TEXT PRIMARY KEY, backend TEXT, model TEXT, "
            "request TEXT, text TEXT, meta TEXT, created REAL)")
        self.db.commit()

    def get(self, key: str) -> dict | None:
        row = self.db.execute("SELECT text, meta, created FROM responses WHERE key=?", (key,)).fetchone()
        if row is None:
            return None
        return {"text": row[0], "meta": json.loads(row[1] or "{}"), "created": row[2]}

    def put(self, key: str, backend: str, model: str, request: dict, text: str, meta: dict) -> None:
        self.db.execute("INSERT OR REPLACE INTO responses VALUES (?,?,?,?,?,?,?)",
                        (key, backend, model, json.dumps(request, ensure_ascii=False), text,
                         json.dumps(meta, default=str), time.time()))
        self.db.commit()

    def __len__(self) -> int:
        return self.db.execute("SELECT COUNT(*) FROM responses").fetchone()[0]
