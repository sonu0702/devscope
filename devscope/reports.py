from __future__ import annotations

import sqlite3
from typing import List, Optional, Tuple

from rich.console import Group, RenderableType
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from devscope.utils import format_duration


def daily_report(
    conn: sqlite3.Connection,
    date: str,
    running_apps: Optional[List[Tuple[str, Optional[int]]]] = None,
    domain_visits: Optional[List[Tuple[str, int]]] = None,
) -> RenderableType:
    header = Panel(
        Text("Dev Activity Report (Today)", style="bold"),
        title="📊 DevScope",
        expand=False,
        border_style="cyan",
    )

    app_rows = conn.execute(
        """
        SELECT app_name, SUM(duration_sec) AS total
        FROM app_usage
        WHERE date = ?
        GROUP BY app_name
        ORDER BY total DESC
        LIMIT 5
        """,
        (date,),
    ).fetchall()
    has_app_rows = bool(app_rows)
    apps_table = Table(title="Apps", show_header=True, header_style="bold")
    apps_table.add_column("App", style="white")
    apps_table.add_column("Duration", justify="right", style="cyan")
    if running_apps:
        for app_name, uptime in running_apps:
            duration = "—" if uptime is None else format_duration(int(uptime))
            apps_table.add_row(app_name, duration)
    elif app_rows:
        for row in app_rows:
            apps_table.add_row(row["app_name"], format_duration(int(row["total"])))
    else:
        apps_table.add_row("No running apps detected", "")

    cmd_rows = conn.execute(
        """
        SELECT base_command, COUNT(*) AS count
        FROM commands
        WHERE date = ?
        GROUP BY base_command
        ORDER BY count DESC
        LIMIT 5
        """,
        (date,),
    ).fetchall()
    has_cmd_rows = bool(cmd_rows)
    commands_table = Table(title="Top Commands", show_header=True, header_style="bold")
    commands_table.add_column("Command", style="white")
    commands_table.add_column("Count", justify="right", style="magenta")
    if not cmd_rows:
        commands_table.add_row("No commands recorded", "")
    else:
        for row in cmd_rows:
            commands_table.add_row(row["base_command"], str(int(row["count"])))

    domain_rows = conn.execute(
        """
        SELECT domain, SUM(duration_sec) AS total
        FROM browser_domains
        WHERE date = ?
        GROUP BY domain
        ORDER BY total DESC
        LIMIT 5
        """,
        (date,),
    ).fetchall()
    has_domain_rows = bool(domain_rows)
    has_domain_visits = bool(domain_visits)
    domains_table = Table(title="Top Domains", show_header=True, header_style="bold")
    domains_table.add_column("Domain", style="white")
    if has_domain_visits:
        domains_table.add_column("Visits", justify="right", style="green")
        for domain, count in domain_visits or []:
            domains_table.add_row(domain, str(count))
    elif not domain_rows:
        domains_table.add_column("Duration", justify="right", style="green")
        domains_table.add_row("No domain activity recorded", "")
    else:
        domains_table.add_column("Duration", justify="right", style="green")
        for row in domain_rows:
            domains_table.add_row(row["domain"], format_duration(int(row["total"])))

    tip = None
    if not (has_app_rows or has_cmd_rows or has_domain_rows or has_domain_visits):
        tip = Text("Tip: run 'devscope collect' first to record activity.", style="dim")

    sections: List[RenderableType] = [header, apps_table, commands_table, domains_table]
    if tip:
        sections.append(tip)
    return Group(*sections)
