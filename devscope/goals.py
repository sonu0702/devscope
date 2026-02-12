from __future__ import annotations

import sqlite3
from typing import List, Optional, Tuple

from devscope.utils import format_duration


def create_goal(
    conn: sqlite3.Connection,
    goal_type: str,
    target: str,
    target_value: int,
    unit: str,
    period: str,
    created_at: int,
) -> None:
    conn.execute(
        """
        INSERT INTO goals (goal_type, target, target_value, unit, period, created_at, active)
        VALUES (?, ?, ?, ?, ?, ?, 1)
        """,
        (goal_type, target, target_value, unit, period, created_at),
    )
    conn.commit()


def list_goals(conn: sqlite3.Connection) -> List[sqlite3.Row]:
    return conn.execute(
        """
        SELECT id, goal_type, target, target_value, unit, period
        FROM goals
        WHERE active = 1
        ORDER BY id DESC
        """
    ).fetchall()


def deactivate_goal(conn: sqlite3.Connection, goal_id: int) -> bool:
    cur = conn.execute(
        """
        UPDATE goals
        SET active = 0
        WHERE id = ? AND active = 1
        """,
        (goal_id,),
    )
    conn.commit()
    return cur.rowcount > 0


def format_goal_progress(goal: sqlite3.Row, progress: int) -> str:
    if goal["unit"] == "seconds":
        return f"{format_duration(progress)} / {format_duration(int(goal['target_value']))}"
    return f"{progress} / {int(goal['target_value'])}"
