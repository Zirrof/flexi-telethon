"""SQLite persistence. One connection, guarded by the service's lock.

members        personas with their 3-month history and daily usage pace
subscriptions  one live plan per member: this cycle's spec, usage, top-ups,
               and the spec chosen for the next cycle
invoices       every charge (subscription, renewal, top-up), immutable
settings       rate card and the demo clock offset
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from typing import Iterator, List, Optional

from .conversion import INITIAL_VERSION

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS members (
    id      TEXT PRIMARY KEY,
    name    TEXT NOT NULL,
    tagline TEXT NOT NULL,
    phone   TEXT NOT NULL,
    profile TEXT NOT NULL,
    sort    INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS subscriptions (
    member_id   TEXT PRIMARY KEY REFERENCES members(id),
    spec        TEXT NOT NULL,
    next_spec   TEXT,
    cycle_no    INTEGER NOT NULL,
    cycle_start TEXT NOT NULL,
    cycle_days  INTEGER NOT NULL,
    used        TEXT NOT NULL,
    added       TEXT NOT NULL,
    started_at  TEXT NOT NULL,
    conversion_tariff TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS invoices (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    number    TEXT NOT NULL UNIQUE,
    member_id TEXT NOT NULL REFERENCES members(id),
    kind      TEXT NOT NULL,
    cycle_no  INTEGER NOT NULL,
    issued_at TEXT NOT NULL,
    data      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS invoices_member ON invoices(member_id, issued_at);
CREATE TABLE IF NOT EXISTS conversion_quotes (
    id        TEXT PRIMARY KEY,
    member_id TEXT NOT NULL REFERENCES members(id),
    cycle_no  INTEGER NOT NULL,
    data      TEXT NOT NULL,
    confirmed INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS conversion_cycle ON conversion_quotes(member_id, cycle_no, confirmed);
"""

JSON_COLS = {"profile", "spec", "next_spec", "used", "added", "data"}


class Store:
    def __init__(self, path: str):
        self.conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._migrate()
        self.conn.executescript(SCHEMA)

    def _migrate(self) -> None:
        """Drop tables left by the token-based version of the demo."""
        old = {r[0] for r in self.conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        if "lots" in old or "allowances" in old or "transactions" in old:
            for t in ("transactions", "lots", "allowances", "invoices", "subscriptions", "members", "settings"):
                self.conn.execute("DROP TABLE IF EXISTS %s" % t)
        elif "subscriptions" in old:
            columns = {row["name"] for row in self.conn.execute("PRAGMA table_info(subscriptions)")}
            if "conversion_tariff" not in columns:
                with self.transaction():
                    self.conn.execute("ALTER TABLE subscriptions ADD COLUMN conversion_tariff TEXT NOT NULL DEFAULT ''")
                    # Existing prototype cycles predate the first conversion tariff.
                    self.conn.execute("UPDATE subscriptions SET conversion_tariff = ?", (INITIAL_VERSION,))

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
        for table in ("conversion_quotes", "invoices", "subscriptions", "members", "settings"):
            self.conn.execute("DELETE FROM %s" % table)
        if self.conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'sqlite_sequence'").fetchone():
            self.conn.execute("DELETE FROM sqlite_sequence")

    @staticmethod
    def _row(row: Optional[sqlite3.Row]) -> Optional[dict]:
        if row is None:
            return None
        d = dict(row)
        for k in JSON_COLS & d.keys():
            d[k] = json.loads(d[k]) if d[k] is not None else None
        return d

    # -- settings ----------------------------------------------------------------
    def get_setting(self, key: str, default=None):
        row = self.conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return json.loads(row["value"]) if row else default

    def put_setting(self, key: str, value) -> None:
        self.conn.execute(
            "INSERT INTO settings(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, json.dumps(value, ensure_ascii=False)))

    # -- members -------------------------------------------------------------------
    def insert_member(self, m: dict) -> None:
        self.conn.execute("INSERT INTO members(id, name, tagline, phone, profile, sort) VALUES (?, ?, ?, ?, ?, ?)",
                          (m["id"], m["name"], m["tagline"], m["phone"],
                           json.dumps(m["profile"], ensure_ascii=False), m["sort"]))

    def members(self) -> List[dict]:
        return [self._row(r) for r in self.conn.execute("SELECT * FROM members ORDER BY sort")]

    def member(self, member_id: str) -> Optional[dict]:
        return self._row(self.conn.execute("SELECT * FROM members WHERE id = ?", (member_id,)).fetchone())

    # -- subscriptions -------------------------------------------------------------
    def subscription(self, member_id: str) -> Optional[dict]:
        return self._row(self.conn.execute("SELECT * FROM subscriptions WHERE member_id = ?",
                                           (member_id,)).fetchone())

    def subscriptions(self) -> List[dict]:
        return [self._row(r) for r in self.conn.execute("SELECT * FROM subscriptions")]

    def put_subscription(self, s: dict) -> None:
        self.conn.execute(
            "INSERT INTO subscriptions(member_id, spec, next_spec, cycle_no, cycle_start, cycle_days, used, added, "
            "started_at, conversion_tariff) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(member_id) DO UPDATE SET "
            "spec = excluded.spec, next_spec = excluded.next_spec, cycle_no = excluded.cycle_no, "
            "cycle_start = excluded.cycle_start, cycle_days = excluded.cycle_days, used = excluded.used, "
            "added = excluded.added, conversion_tariff = excluded.conversion_tariff",
            (s["member_id"], json.dumps(s["spec"]), json.dumps(s["next_spec"]) if s.get("next_spec") else None,
             s["cycle_no"], s["cycle_start"], s["cycle_days"], json.dumps(s["used"]), json.dumps(s["added"]),
             s["started_at"], s["conversion_tariff"]))

    def add_conversion_quote(self, quote_id, member_id, cycle_no, quote):
        self.conn.execute("INSERT INTO conversion_quotes(id, member_id, cycle_no, data) VALUES (?, ?, ?, ?)",
                          (quote_id, member_id, cycle_no, json.dumps(quote, ensure_ascii=False)))

    def conversion_quote(self, quote_id, member_id):
        return self._row(self.conn.execute("SELECT * FROM conversion_quotes WHERE id = ? AND member_id = ?",
                                           (quote_id, member_id)).fetchone())

    def confirm_conversion(self, quote_id):
        self.conn.execute("UPDATE conversion_quotes SET confirmed = 1 WHERE id = ?", (quote_id,))

    def conversions(self, member_id, cycle_no):
        rows = self.conn.execute("SELECT data FROM conversion_quotes WHERE member_id = ? AND cycle_no = ? AND confirmed = 1",
                                 (member_id, cycle_no))
        return [json.loads(row["data"]) for row in rows]

    def has_cycle_payment(self, member_id, cycle_no):
        return bool(self.conn.execute(
            "SELECT 1 FROM invoices WHERE member_id = ? AND cycle_no = ? AND kind IN ('subscription', 'renewal')",
            (member_id, cycle_no)).fetchone())

    # -- invoices --------------------------------------------------------------------
    def next_invoice_id(self) -> int:
        row = self.conn.execute("SELECT COALESCE(MAX(id), 0) + 1 AS n FROM invoices").fetchone()
        return row["n"]

    def add_invoice(self, inv: dict, member_id: str) -> int:
        cur = self.conn.execute(
            "INSERT INTO invoices(number, member_id, kind, cycle_no, issued_at, data) VALUES (?, ?, ?, ?, ?, ?)",
            (inv["number"], member_id, inv["kind"], inv["cycle_no"], inv["issued_at"],
             json.dumps(inv, ensure_ascii=False)))
        return cur.lastrowid

    def invoices(self, member_id: Optional[str] = None, limit: int = 200) -> List[dict]:
        if member_id:
            rows = self.conn.execute("SELECT data FROM invoices WHERE member_id = ? ORDER BY issued_at DESC, id DESC "
                                     "LIMIT ?", (member_id, limit))
        else:
            rows = self.conn.execute("SELECT data FROM invoices ORDER BY issued_at DESC, id DESC LIMIT ?", (limit,))
        return [json.loads(r["data"]) for r in rows]

    def invoice(self, number: str) -> Optional[dict]:
        row = self.conn.execute("SELECT data FROM invoices WHERE number = ?", (number,)).fetchone()
        return json.loads(row["data"]) if row else None
