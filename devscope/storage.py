from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Iterable, Tuple


SCHEMA_STATEMENTS: Tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS app_usage (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      app_name TEXT NOT NULL,
      start_ts INTEGER NOT NULL,
      end_ts INTEGER NOT NULL,
      duration_sec INTEGER NOT NULL,
      date TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS browser_domains (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      domain TEXT NOT NULL,
      start_ts INTEGER NOT NULL,
      end_ts INTEGER NOT NULL,
      duration_sec INTEGER NOT NULL,
      date TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS commands (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      base_command TEXT NOT NULL,
      full_command TEXT NOT NULL,
      flags TEXT,
      timestamp INTEGER NOT NULL,
      date TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS goals (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      goal_type TEXT CHECK(goal_type IN ('app','command','site')),
      target TEXT NOT NULL,
      target_value INTEGER NOT NULL,
      unit TEXT NOT NULL,
      period TEXT CHECK(period IN ('daily','weekly')),
      created_at INTEGER NOT NULL,
      active INTEGER DEFAULT 1
    );
    """,
)


def connect(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def ensure_schema(conn: sqlite3.Connection) -> None:
    cur = conn.cursor()
    for statement in SCHEMA_STATEMENTS:
        cur.execute(statement)
    conn.commit()


def bulk_insert(conn: sqlite3.Connection, sql: str, rows: Iterable[tuple]) -> int:
    cur = conn.cursor()
    cur.executemany(sql, rows)
    conn.commit()
    return cur.rowcount
