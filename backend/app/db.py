"""SQLite access. All money is stored as integer paise to avoid float drift."""
import os
import sqlite3
from contextlib import contextmanager

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
  business_name TEXT NOT NULL DEFAULT '', password_hash TEXT NOT NULL,
  opening_balance INTEGER NOT NULL DEFAULT 0, opening_date TEXT NOT NULL,
  alert_threshold INTEGER NOT NULL DEFAULT 0, daily_sales_override INTEGER);
CREATE TABLE IF NOT EXISTS sessions(
  token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  expires_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS parties(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('customer','supplier')),
  phone TEXT NOT NULL DEFAULT '', email TEXT NOT NULL DEFAULT '', is_demo INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS invoices(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  party_id INTEGER NOT NULL REFERENCES parties(id), kind TEXT NOT NULL CHECK(kind IN ('receivable','payable')),
  number TEXT NOT NULL, issue_date TEXT NOT NULL, due_date TEXT NOT NULL, expected_date TEXT,
  amount INTEGER NOT NULL CHECK(amount>0), notes TEXT NOT NULL DEFAULT '', is_demo INTEGER NOT NULL DEFAULT 0,
  UNIQUE(user_id, kind, party_id, number));
CREATE TABLE IF NOT EXISTS transactions(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  date TEXT NOT NULL, type TEXT NOT NULL CHECK(type IN ('income','expense')),
  amount INTEGER NOT NULL CHECK(amount>0), category TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
  invoice_id INTEGER REFERENCES invoices(id) ON DELETE CASCADE,
  from_schedule INTEGER NOT NULL DEFAULT 0, is_demo INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS ix_tx ON transactions(user_id, date);
CREATE TABLE IF NOT EXISTS scheduled(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name TEXT NOT NULL, type TEXT NOT NULL CHECK(type IN ('income','expense')),
  amount INTEGER NOT NULL CHECK(amount>0), category TEXT NOT NULL,
  frequency TEXT NOT NULL CHECK(frequency IN ('once','weekly','monthly')),
  next_date TEXT NOT NULL, anchor_day INTEGER NOT NULL, is_demo INTEGER NOT NULL DEFAULT 0);
"""


def db_path() -> str:
    return os.getenv("DATABASE_PATH", "cashpilot.db")


@contextmanager
def connect():
    con = sqlite3.connect(db_path(), timeout=10, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    try:
        with con:  # commit on success, roll back on error
            yield con
    finally:
        con.close()


def init_db() -> None:
    with connect() as con:
        con.executescript(SCHEMA)
