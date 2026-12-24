"""SQLite-backed mock order system (think Shopify or an order-management API).

Why SQLite: returns, tickets and emails survive a server restart, and the
database itself enforces "one return per item" with a UNIQUE constraint, so a
double click, a retried request or a confused model can't create a duplicate.
Swap this class for a real OMS client behind the same methods in production.
"""
from __future__ import annotations

import json
import os
import secrets
import sqlite3
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .memory import Customer

SEED = Path(__file__).parent / "data" / "orders.json"

SCHEMA_VERSION = 3
SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS customers (
  customer_id TEXT PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
  address TEXT NOT NULL DEFAULT '', member_since TEXT NOT NULL DEFAULT '', favorite_genres TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS orders (
  order_id TEXT PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customers(customer_id),
  status TEXT NOT NULL, placed_date TEXT NOT NULL, delivered_date TEXT, estimated_delivery TEXT,
  carrier TEXT, tracking_number TEXT, last_scan TEXT, payment_method TEXT NOT NULL,
  ship_to TEXT NOT NULL DEFAULT '', gift_note TEXT);
CREATE TABLE IF NOT EXISTS items (
  order_id TEXT NOT NULL REFERENCES orders(order_id), item_id TEXT NOT NULL,
  title TEXT NOT NULL, format TEXT NOT NULL, price REAL NOT NULL, qty INTEGER NOT NULL,
  downloaded INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (order_id, item_id));
CREATE TABLE IF NOT EXISTS returns (
  rma TEXT NOT NULL, order_id TEXT NOT NULL, item_id TEXT NOT NULL, reason TEXT NOT NULL,
  refund_amount REAL NOT NULL, created_at TEXT NOT NULL,
  UNIQUE (order_id, item_id));
CREATE TABLE IF NOT EXISTS tickets (
  ticket_id TEXT PRIMARY KEY, customer TEXT NOT NULL, reason TEXT NOT NULL, summary TEXT NOT NULL,
  created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS outbox (
  id INTEGER PRIMARY KEY AUTOINCREMENT, to_addr TEXT NOT NULL, subject TEXT NOT NULL, created_at TEXT NOT NULL);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class OrderDB:
    def __init__(self, path: str | None = None, today: date | None = None) -> None:
        self.path = path or os.getenv("BOOKLY_DB_PATH", ":memory:")
        self.today = today or date.today()
        self._lock = threading.Lock()
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._migrate()
        self.conn.executescript(SCHEMA)
        if not self.conn.execute("SELECT 1 FROM orders LIMIT 1").fetchone():
            self._seed()
        self.customers = {r["customer_id"]: Customer(r["customer_id"], r["name"], r["email"], r["address"],
                                                     r["member_since"], r["favorite_genres"])
                          for r in self.conn.execute("SELECT * FROM customers")}

    def _migrate(self) -> None:
        """Demo data only: an older database file is rebuilt from the seed instead of migrated."""
        try:
            row = self.conn.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()
            current = int(row[0]) if row else 0
        except sqlite3.OperationalError:
            current = 0
        if current != SCHEMA_VERSION:
            with self.conn:
                for t in ("outbox", "tickets", "returns", "items", "orders", "customers", "meta"):
                    self.conn.execute(f"DROP TABLE IF EXISTS {t}")
            self.conn.executescript(SCHEMA)
            with self.conn:
                self.conn.execute("INSERT INTO meta VALUES ('schema_version', ?)", (str(SCHEMA_VERSION),))

    # ------------------------------------------------------------------ seed
    def _ago(self, days: int) -> str:
        return (self.today - timedelta(days=days)).isoformat()

    def _seed(self) -> None:
        raw = json.loads(SEED.read_text())
        with self._lock, self.conn:
            for c in raw["customers"]:
                self.conn.execute("INSERT INTO customers VALUES (?,?,?,?,?,?)",
                                  (c["customer_id"], c["name"], c["email"], c.get("address", ""),
                                   c.get("member_since", ""), c.get("favorite_genres", "")))
            for o in raw["orders"]:
                self.conn.execute(
                    "INSERT INTO orders VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (o["order_id"], o["customer_id"], o["status"], self._ago(o["placed_days_ago"]),
                     self._ago(o["delivered_days_ago"]) if "delivered_days_ago" in o else None,
                     self._ago(-o["eta_days_from_now"]) if "eta_days_from_now" in o else None,
                     o.get("carrier"), o.get("tracking_number"), o.get("last_scan"), o["payment_method"],
                     o.get("ship_to", ""), o.get("gift_note")))
                for i in o["items"]:
                    self.conn.execute("INSERT INTO items VALUES (?,?,?,?,?,?,?)",
                                      (o["order_id"], i["item_id"], i["title"], i["format"], i["price"],
                                       i["qty"], int(i.get("downloaded", False))))

    # ------------------------------------------------------------------ reads
    def get_order(self, order_id: str) -> dict | None:
        row = self.conn.execute("SELECT * FROM orders WHERE order_id = ?", (order_id,)).fetchone()
        if not row:
            return None
        order = {k: row[k] for k in row.keys() if row[k] is not None}
        returned = {r["item_id"]: r["rma"] for r in
                    self.conn.execute("SELECT item_id, rma FROM returns WHERE order_id = ?", (order_id,))}
        order["items"] = []
        for i in self.conn.execute("SELECT * FROM items WHERE order_id = ? ORDER BY item_id", (order_id,)):
            item = {k: i[k] for k in ("item_id", "title", "format", "price", "qty")}
            item["downloaded"] = bool(i["downloaded"])
            if i["item_id"] in returned:
                item["return_rma"] = returned[i["item_id"]]
            order["items"].append(item)
        return order

    def orders_for(self, customer_id: str) -> list[dict]:
        ids = [r["order_id"] for r in self.conn.execute(
            "SELECT order_id FROM orders WHERE customer_id = ? ORDER BY placed_date DESC, order_id DESC",
            (customer_id,))]
        return [self.get_order(i) for i in ids]

    def customer_by_email(self, email: str) -> Customer | None:
        email = email.strip().lower()
        return next((c for c in self.customers.values() if c.email == email), None)

    @property
    def tickets(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute("SELECT * FROM tickets ORDER BY created_at")]

    @property
    def outbox(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute("SELECT to_addr AS 'to', subject FROM outbox ORDER BY id")]

    # ------------------------------------------------------------------ writes
    def create_return(self, order_id: str, items: list[dict], reason: str) -> tuple[str, bool]:
        """Insert one return row per item in a single transaction.

        Returns (rma, created). If any item already has a return, nothing is written and
        the existing RMA comes back with created=False, so retries are safe.
        """
        with self._lock:
            ids = [i["item_id"] for i in items]
            q = f"SELECT rma FROM returns WHERE order_id = ? AND item_id IN ({','.join('?' * len(ids))})"
            existing = self.conn.execute(q, (order_id, *ids)).fetchone()
            if existing:
                return existing["rma"], False
            rma = "RMA-" + secrets.token_hex(3).upper()
            try:
                with self.conn:
                    for i in items:
                        self.conn.execute("INSERT INTO returns VALUES (?,?,?,?,?,?)",
                                          (rma, order_id, i["item_id"], reason, i["refund"], _now()))
            except sqlite3.IntegrityError:  # lost a race: someone else just created it
                row = self.conn.execute(q, (order_id, *ids)).fetchone()
                return row["rma"], False
            return rma, True

    def add_ticket(self, customer: str, reason: str, summary: str) -> str:
        with self._lock, self.conn:
            n = self.conn.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]
            tid = f"T-{4801 + n}"
            self.conn.execute("INSERT INTO tickets VALUES (?,?,?,?,?)", (tid, customer, reason, summary, _now()))
            return tid

    def send_email(self, to: str, subject: str) -> None:
        with self._lock, self.conn:
            self.conn.execute("INSERT INTO outbox (to_addr, subject, created_at) VALUES (?,?,?)", (to, subject, _now()))
