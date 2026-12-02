"""Persistent, atomic call reservations and summary history."""

import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path


class BudgetExceeded(RuntimeError):
    pass


def default_path() -> Path:
    checkout = Path(__file__).resolve().parents[2]
    if (checkout / "pyproject.toml").is_file():
        return checkout / ".goblin" / "ledger.sqlite3"
    root = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local" / "share"))
    return root / "token-goblin" / "ledger.sqlite3"


class Store:
    def __init__(self, path: Path | str | None = None):
        self.path = Path(path) if path else default_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS attempts (
                    id INTEGER PRIMARY KEY, created TEXT DEFAULT CURRENT_TIMESTAMP,
                    provider TEXT, model TEXT, status TEXT DEFAULT 'reserved');
                CREATE TABLE IF NOT EXISTS history (
                    id INTEGER PRIMARY KEY, created TEXT DEFAULT CURRENT_TIMESTAMP,
                    summary TEXT NOT NULL);
            """)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=30)
        try:
            with db:
                yield db
        finally:
            db.close()

    @property
    def used(self) -> int:
        with self.connect() as db:
            return db.execute("SELECT COUNT(*) FROM attempts").fetchone()[0]

    def reserve_pair(self, provider: str, model: str) -> list[int]:
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            used = db.execute("SELECT COUNT(*) FROM attempts").fetchone()[0]
            if used + 2 > 50:
                raise BudgetExceeded(f"{used}/50 calls reserved. A comparison needs two remaining calls.")
            ids = []
            for _ in range(2):
                cursor = db.execute("INSERT INTO attempts(provider, model) VALUES (?, ?)", (provider, model))
                ids.append(cursor.lastrowid)
            return ids

    def claim(self, attempt: int, provider: str, model: str):
        with self.connect() as db:
            changed = db.execute(
                "UPDATE attempts SET status='started' WHERE id=? AND provider=? AND model=? AND status='reserved'",
                (attempt, provider, model),
            ).rowcount
            if changed != 1:
                raise RuntimeError("Call reservation is missing or already consumed.")

    def finish(self, attempt: int, status: str):
        with self.connect() as db:
            db.execute("UPDATE attempts SET status=? WHERE id=?", (status, attempt))

    def save(self, summary: dict):
        with self.connect() as db:
            db.execute("INSERT INTO history(summary) VALUES (?)", (json.dumps(summary),))

    def history(self) -> list[dict]:
        with self.connect() as db:
            rows = db.execute("SELECT created, summary FROM history ORDER BY id DESC LIMIT 30").fetchall()
        return [{"created": created, **json.loads(summary)} for created, summary in rows]
