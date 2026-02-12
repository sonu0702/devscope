from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Dict, List, Optional

from devscope.utils import date_from_ts


def build_snapshot(conn: sqlite3.Connection, date: str) -> Dict:
    apps = _aggregate_apps(conn, date)
    domains = _aggregate_domains(conn, date)
    commands = _aggregate_commands(conn, date)
    goals = _aggregate_goals(conn, date)
    return {
        "date": date,
        "apps": apps,
        "domains": domains,
        "commands": commands,
        "goals": goals,
    }


def write_snapshot(snapshot: Dict, path: Path) -> None:
    path.write_text(json.dumps(snapshot, indent=2, sort_keys=True))


def _aggregate_apps(conn: sqlite3.Connection, date: str) -> Dict[str, int]:
    rows = conn.execute(
        """
        SELECT app_name, SUM(duration_sec) AS total
        FROM app_usage
        WHERE date = ?
        GROUP BY app_name
        ORDER BY total DESC
        """,
        (date,),
    ).fetchall()
    return {row["app_name"]: int(row["total"]) for row in rows}


def _aggregate_domains(conn: sqlite3.Connection, date: str) -> Dict[str, int]:
    rows = conn.execute(
        """
        SELECT domain, SUM(duration_sec) AS total
        FROM browser_domains
        WHERE date = ?
        GROUP BY domain
        ORDER BY total DESC
        """,
        (date,),
    ).fetchall()
    return {row["domain"]: int(row["total"]) for row in rows}


def _aggregate_commands(conn: sqlite3.Connection, date: str) -> Dict[str, Dict]:
    rows = conn.execute(
        """
        SELECT base_command, COUNT(*) AS count
        FROM commands
        WHERE date = ?
        GROUP BY base_command
        ORDER BY count DESC
        """,
        (date,),
    ).fetchall()

    result: Dict[str, Dict] = {}
    for row in rows:
        base = row["base_command"]
        variants = conn.execute(
            """
            SELECT DISTINCT full_command
            FROM commands
            WHERE date = ? AND base_command = ?
            ORDER BY timestamp DESC
            LIMIT 5
            """,
            (date, base),
        ).fetchall()
        result[base] = {
            "count": int(row["count"]),
            "variants": [variant["full_command"] for variant in variants],
        }
    return result


def _aggregate_goals(conn: sqlite3.Connection, date: str) -> List[Dict]:
    goals = conn.execute(
        """
        SELECT id, goal_type, target, target_value, unit, period
        FROM goals
        WHERE active = 1
        """
    ).fetchall()

    entries: List[Dict] = []
    for goal in goals:
        progress = _goal_progress(conn, goal["goal_type"], goal["target"], date, goal["period"])
        entries.append(
            {
                "type": goal["goal_type"],
                "target": goal["target"],
                "progress": progress,
                "target_value": int(goal["target_value"]),
                "unit": goal["unit"],
            }
        )
    return entries


def _goal_progress(conn: sqlite3.Connection, goal_type: str, target: str, date: str, period: str) -> int:
    if period == "weekly":
        start_date = conn.execute(
            "SELECT date(?, '-6 days') AS start_date",
            (date,),
        ).fetchone()["start_date"]
        date_filter = "date BETWEEN ? AND ?"
        params = (start_date, date)
    else:
        date_filter = "date = ?"
        params = (date,)

    if goal_type == "app":
        query = f"SELECT COALESCE(SUM(duration_sec), 0) AS total FROM app_usage WHERE app_name = ? AND {date_filter}"
        row = conn.execute(query, (target, *params)).fetchone()
        return int(row["total"])
    if goal_type == "site":
        query = f"SELECT COALESCE(SUM(duration_sec), 0) AS total FROM browser_domains WHERE domain = ? AND {date_filter}"
        row = conn.execute(query, (target, *params)).fetchone()
        return int(row["total"])
    query = f"SELECT COALESCE(COUNT(*), 0) AS total FROM commands WHERE base_command = ? AND {date_filter}"
    row = conn.execute(query, (target, *params)).fetchone()
    return int(row["total"])
