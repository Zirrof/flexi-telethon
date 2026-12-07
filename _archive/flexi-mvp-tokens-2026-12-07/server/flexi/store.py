"""SQLite persistence. One connection, guarded by the service's lock.

Tokens live in "lots": each purchase, bonus, gift or conversion is its own
lot with its own expiry and restriction. Spending draws from the eligible lot
that expires soonest, so bonus tokens (short expiry) are always used first.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from typing import Dict, Iterator, List, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS members (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    tagline     TEXT NOT NULL,
    plan_id     TEXT NOT NULL,
    cycle_start TEXT NOT NULL,
    cycle_days  INTEGER NOT NULL,
    signals     TEXT NOT NULL,
    sort        INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS allowances (
    member_id  TEXT NOT NULL REFERENCES members(id),
    feature_id TEXT NOT NULL,
    included   INTEGER NOT NULL DEFAULT 0,
    used       REAL    NOT NULL DEFAULT 0,
    added      INTEGER NOT NULL DEFAULT 0,
    converted  INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (member_id, feature_id)
);
CREATE TABLE IF NOT EXISTS lots (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id        TEXT NOT NULL REFERENCES members(id),
    source           TEXT NOT NULL,
    tokens_initial   INTEGER NOT NULL,
    tokens_remaining INTEGER NOT NULL CHECK (tokens_remaining >= 0),
    restricted       INTEGER NOT NULL DEFAULT 0,
    created_at       TEXT NOT NULL,
    expires_at       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS lots_member ON lots(member_id, expires_at);
CREATE TABLE IF NOT EXISTS transactions (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id  TEXT NOT NULL REFERENCES members(id),
    kind       TEXT NOT NULL,
    created_at TEXT NOT NULL,
    detail     TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS tx_member ON transactions(member_id, created_at);
"""


def iso(dt: datetime) -> str:
    return dt.replace(microsecond=0).isoformat()


class Store:
    def __init__(self, path: str):
        self.conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(SCHEMA)

    @contextmanager
    def transaction(self) -> Iterator[None]:
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise
        else:
            self.conn.execute("COMMIT")

    def wipe(self) -> None:
        for table in ("transactions", "lots", "allowances", "members", "settings"):
            self.conn.execute("DELETE FROM %s" % table)
        if self.conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'sqlite_sequence'").fetchone():
            self.conn.execute("DELETE FROM sqlite_sequence")

    # -- settings ------------------------------------------------------------
    def get_setting(self, key: str) -> Optional[dict]:
        row = self.conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return json.loads(row["value"]) if row else None

    def put_setting(self, key: str, value: dict) -> None:
        self.conn.execute(
            "INSERT INTO settings(key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, json.dumps(value, ensure_ascii=False)),
        )

    # -- members -------------------------------------------------------------
    def insert_member(self, m: dict) -> None:
        self.conn.execute(
            "INSERT INTO members(id, name, tagline, plan_id, cycle_start, cycle_days, signals, sort) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (m["id"], m["name"], m["tagline"], m["plan_id"], m["cycle_start"],
             m["cycle_days"], json.dumps(m["signals"], ensure_ascii=False), m["sort"]),
        )

    def members(self) -> List[dict]:
        rows = self.conn.execute("SELECT * FROM members ORDER BY sort").fetchall()
        return [self._member(r) for r in rows]

    def member(self, member_id: str) -> Optional[dict]:
        row = self.conn.execute("SELECT * FROM members WHERE id = ?", (member_id,)).fetchone()
        return self._member(row) if row else None

    @staticmethod
    def _member(row: sqlite3.Row) -> dict:
        d = dict(row)
        d["signals"] = json.loads(d["signals"])
        return d

    # -- allowances ------------------------------------------------------------
    def upsert_allowance(self, member_id: str, feature_id: str, included: int = 0, used: float = 0) -> None:
        self.conn.execute(
            "INSERT INTO allowances(member_id, feature_id, included, used) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(member_id, feature_id) DO UPDATE SET included = excluded.included, used = excluded.used",
            (member_id, feature_id, included, used),
        )

    def allowances(self, member_id: str) -> Dict[str, dict]:
        rows = self.conn.execute("SELECT * FROM allowances WHERE member_id = ?", (member_id,)).fetchall()
        return {r["feature_id"]: dict(r) for r in rows}

    def adjust_allowance(self, member_id: str, feature_id: str, added: int = 0, converted: int = 0) -> None:
        self.conn.execute(
            "INSERT INTO allowances(member_id, feature_id, added, converted) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(member_id, feature_id) DO UPDATE SET "
            "added = added + excluded.added, converted = converted + excluded.converted",
            (member_id, feature_id, added, converted),
        )

    # -- token lots ------------------------------------------------------------
    def add_lot(self, member_id: str, source: str, tokens: int, restricted: bool,
                created_at: datetime, expires_at: datetime) -> int:
        cur = self.conn.execute(
            "INSERT INTO lots(member_id, source, tokens_initial, tokens_remaining, restricted, created_at, expires_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (member_id, source, tokens, tokens, int(restricted), iso(created_at), iso(expires_at)),
        )
        return cur.lastrowid

    def live_lots(self, member_id: str, now: datetime) -> List[dict]:
        rows = self.conn.execute(
            "SELECT * FROM lots WHERE member_id = ? AND tokens_remaining > 0 AND expires_at > ? "
            "ORDER BY expires_at, id",
            (member_id, iso(now)),
        ).fetchall()
        return [dict(r) for r in rows]

    def draw_from_lot(self, lot_id: int, tokens: int) -> None:
        self.conn.execute(
            "UPDATE lots SET tokens_remaining = tokens_remaining - ? WHERE id = ?", (tokens, lot_id)
        )

    def all_live_lots(self, now: datetime) -> List[dict]:
        rows = self.conn.execute(
            "SELECT * FROM lots WHERE tokens_remaining > 0 AND expires_at > ?", (iso(now),)
        ).fetchall()
        return [dict(r) for r in rows]

    # -- ledger ----------------------------------------------------------------
    def add_transaction(self, member_id: str, kind: str, created_at: datetime, detail: dict) -> int:
        cur = self.conn.execute(
            "INSERT INTO transactions(member_id, kind, created_at, detail) VALUES (?, ?, ?, ?)",
            (member_id, kind, iso(created_at), json.dumps(detail, ensure_ascii=False)),
        )
        return cur.lastrowid

    def transactions(self, member_id: Optional[str] = None, since: Optional[str] = None,
                     limit: int = 200) -> List[dict]:
        sql = "SELECT * FROM transactions WHERE 1 = 1"
        args: list = []
        if member_id:
            sql += " AND member_id = ?"
            args.append(member_id)
        if since:
            sql += " AND created_at >= ?"
            args.append(since)
        sql += " ORDER BY created_at DESC, id DESC LIMIT ?"
        args.append(limit)
        out = []
        for r in self.conn.execute(sql, args).fetchall():
            d = dict(r)
            d["detail"] = json.loads(d["detail"])
            out.append(d)
        return out
