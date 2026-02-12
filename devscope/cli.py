from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import List, Optional

import typer

from devscope.agent import AgentTask, CopilotAgent
from devscope.collectors.app_usage import (
    get_frontmost_app,
    get_running_apps_with_uptime,
)
from devscope.collectors.chrome import (
    extract_domain,
    get_active_tab_url,
    get_top_domains_last_24h,
    normalize_domain_target,
)
from devscope.collectors.commands import normalize_command, parse_history
from devscope.config import (
    DevScopePaths,
    ensure_dirs,
    get_paths,
    load_state,
    save_state,
)
from devscope.goals import (
    deactivate_goal,
    create_goal,
    format_goal_progress,
    list_goals,
)
from devscope.reports import daily_report
from devscope.snapshot import build_snapshot, write_snapshot
from devscope.storage import bulk_insert, connect, ensure_schema
from devscope.ui import (
    console,
    prompt_app_with_autocomplete,
    prompt_choice,
    prompt_intro,
    prompt_multi_select,
    prompt_text,
)
from devscope.utils import date_from_ts, list_installed_apps, now_ts, parse_hours

app = typer.Typer(help="DevScope - a deterministic developer activity analyzer.")

goals_app = typer.Typer(help="Manage goals.")
app.add_typer(goals_app, name="goals")


@goals_app.callback(invoke_without_command=True)
def goals_root(ctx: typer.Context) -> None:
    """Manage goals."""
    if ctx.invoked_subcommand is None:
        setgoal()


@app.command()
def init() -> None:
    """Initialize DevScope storage."""
    paths = get_paths()
    ensure_dirs(paths)

    conn = connect(paths.db_path)
    ensure_schema(conn)

    shell = os.environ.get("SHELL", "unknown")
    chrome_path = Path("/Applications/Google Chrome.app")
    chrome_available = chrome_path.exists()

    typer.echo("DevScope initialized.")
    typer.echo(f"- Storage: {paths.home}")
    typer.echo(f"- Shell: {shell}")
    typer.echo(f"- Chrome available: {'yes' if chrome_available else 'no'}")
    typer.echo(
        "- Note: macOS screen recording permission may be required for app usage."
    )
    typer.echo("- AI insights: coming soon")


@app.command()
def collect() -> None:
    """Collect deterministic activity data for the current session."""
    paths = get_paths()
    ensure_dirs(paths)

    conn = connect(paths.db_path)
    ensure_schema(conn)

    state = load_state(paths)
    now = now_ts()
    last_collect_ts = state.get("last_collect_ts")
    last_app_name = state.get("last_app_name")
    last_domain = state.get("last_domain")

    current_app = get_frontmost_app()
    current_domain = None
    if current_app == "Google Chrome":
        current_domain = extract_domain(get_active_tab_url() or "")

    max_gap_sec = 12 * 60 * 60
    if last_collect_ts and last_app_name:
        duration = max(0, now - int(last_collect_ts))
        if duration > max_gap_sec:
            typer.echo(
                "Large collection gap detected; skipping app/domain attribution."
            )
        elif duration > 0:
            conn.execute(
                """
                INSERT INTO app_usage (app_name, start_ts, end_ts, duration_sec, date)
                VALUES (?, ?, ?, ?, ?)
                """,
                (last_app_name, last_collect_ts, now, duration, date_from_ts(now)),
            )
            conn.commit()

            if last_app_name == "Google Chrome" and last_domain:
                conn.execute(
                    """
                    INSERT INTO browser_domains (domain, start_ts, end_ts, duration_sec, date)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (last_domain, last_collect_ts, now, duration, date_from_ts(now)),
                )
                conn.commit()
    else:
        typer.echo("No previous collection point; initializing collection window.")

    history_path = _get_history_path()
    last_command_ts = state.get("last_command_ts")
    last_command_line = state.get("last_command_line")
    command_rows, latest_ts, latest_line = ([], None, None)
    if history_path is not None:
        command_rows, latest_ts, latest_line = parse_history(
            history_path, last_command_ts, last_command_line
        )
    else:
        typer.echo("No supported shell history file found; commands not collected.")
    if command_rows:
        bulk_insert(
            conn,
            """
            INSERT INTO commands (base_command, full_command, flags, timestamp, date)
            VALUES (?, ?, ?, ?, ?)
            """,
            command_rows,
        )

    state["last_collect_ts"] = now
    if latest_ts:
        state["last_command_ts"] = latest_ts
    if latest_line:
        state["last_command_line"] = latest_line
    if current_app:
        state["last_app_name"] = current_app
        state["last_domain"] = current_domain
    save_state(paths, state)

    typer.echo("Collection complete.")


def _get_history_path() -> Optional[Path]:
    histfile = os.environ.get("HISTFILE")
    if histfile:
        path = Path(histfile).expanduser()
        if path.exists():
            return path

    shell = Path(os.environ.get("SHELL", "")).name
    candidates = []
    if shell == "zsh":
        candidates = ["~/.zsh_history"]
    elif shell == "bash":
        candidates = ["~/.bash_history"]

    for candidate in candidates:
        path = Path(candidate).expanduser()
        if path.exists():
            return path
    return None


@app.command()
def report(ai: bool = typer.Option(False, "--ai", help="Use Copilot agent")) -> None:
    """Show daily report."""
    paths = get_paths()
    ensure_dirs(paths)
    conn = connect(paths.db_path)
    ensure_schema(conn)

    today = datetime.now().strftime("%Y-%m-%d")
    if ai:
        snapshot = build_snapshot(conn, today)
        snapshot_path = paths.snapshots_dir / f"{today}.json"
        write_snapshot(snapshot, snapshot_path)
        agent = CopilotAgent()
        typer.echo(agent.run(AgentTask.DAILY_REPORT, snapshot))
        return

    running_apps = get_running_apps_with_uptime()
    domain_visits = get_top_domains_last_24h()
    console.print(
        daily_report(
            conn,
            today,
            running_apps=running_apps,
            domain_visits=domain_visits,
        )
    )


@app.command()
def setgoal(
    goal_type: Optional[str] = typer.Argument(None),
    target: Optional[str] = typer.Argument(None),
    value: Optional[str] = typer.Argument(None),
) -> None:
    """Create a goal interactively or via arguments."""
    paths = get_paths()
    ensure_dirs(paths)
    conn = connect(paths.db_path)
    ensure_schema(conn)

    prompt_intro("🎯 Set a Goal", "Track apps, commands, or sites with clear targets.")

    if not goal_type:
        goal_type = prompt_choice(
            "What do you want to track?", ["app", "command", "site"], default="app"
        )
    goal_type = goal_type.lower()

    if not target:
        if goal_type == "app":
            running_apps = get_running_apps_with_uptime()
            apps = [name for name, _ in running_apps]
            if not apps:
                apps = list_installed_apps()
            app_lookup = {app.lower(): app for app in apps}
            while True:
                target = prompt_app_with_autocomplete("Enter target app", apps).strip()
                if not target:
                    console.print("Expected an app name. Try again.")
                    continue
                normalized = target.lower()
                if normalized in app_lookup:
                    target = app_lookup[normalized]
                    break
                import difflib

                matches = difflib.get_close_matches(
                    normalized, app_lookup.keys(), n=5, cutoff=0.4
                )
                if matches:
                    console.print("App not found. Did you mean:")
                    for match in matches:
                        console.print(f"- {app_lookup[match]}")
                console.print("Try again.")
        elif goal_type == "command":
            while True:
                if not target:
                    target = prompt_text("Enter target command").strip()
                base_command, _ = normalize_command(target)
                if base_command.strip():
                    target = base_command
                    break
                console.print("Expected a command. Try again.")
                target = None
        else:
            while True:
                if not target:
                    target = prompt_text("Enter target domain").strip()
                normalized = normalize_domain_target(target)
                if normalized:
                    target = normalized
                    break
                console.print("Expected a domain like example.com. Try again.")
                target = None
    elif goal_type == "command":
        base_command, _ = normalize_command(target)
        target = base_command
    elif goal_type == "site":
        normalized = normalize_domain_target(target)
        if not normalized:
            console.print("Expected a domain like example.com.")
            raise typer.Exit(code=1)
        target = normalized

    if goal_type in {"app", "site"}:
        while True:
            if not value:
                value = prompt_text("Target hours (e.g. 3h)").strip()
            parsed = parse_hours(value)
            if parsed is not None:
                target_value = parsed
                unit = "seconds"
                break
            console.print("Expected hours like 3h or 1.5h. Try again.")
            value = None
    else:
        while True:
            if not value:
                value = prompt_text("Target count (e.g. 10)").strip()
            try:
                target_value = int(value)
                unit = "count"
                break
            except ValueError:
                console.print("Expected numeric count. Try again.")
                value = None

    period = prompt_choice("Period", ["daily", "weekly"], default="daily").lower()

    create_goal(conn, goal_type, target, target_value, unit, period, now_ts())
    console.print("✅ Goal created.")


@goals_app.command("delete")
def delete_goal(goal_ids: Optional[List[int]] = typer.Argument(None)) -> None:
    """Deactivate one or more active goals."""
    paths = get_paths()
    ensure_dirs(paths)
    conn = connect(paths.db_path)
    ensure_schema(conn)

    goals = list_goals(conn)
    if not goals:
        typer.echo("No active goals to delete.")
        return

    prompt_intro("🧹 Delete Goals", "Select one or more goals to deactivate.")

    selected_ids: List[int] = []
    if goal_ids:
        selected_ids = [int(goal_id) for goal_id in goal_ids]
    else:
        choices = [
            (
                str(goal["id"]),
                f"{goal['id']}: {goal['target']} ({goal['goal_type']}, {goal['period']})",
            )
            for goal in goals
        ]
        selected = prompt_multi_select("Select goals to delete", choices)
        selected_ids = [int(goal_id) for goal_id in selected]

    if not selected_ids:
        typer.echo("No goals selected.")
        return

    deleted = 0
    for goal_id in selected_ids:
        if deactivate_goal(conn, int(goal_id)):
            deleted += 1

    if deleted == 0:
        typer.echo("Goal not found or already inactive.")
        return
    typer.echo(f"✅ Deleted {deleted} goal(s).")


@goals_app.command("status")
def goals_status(
    ai: bool = typer.Option(False, "--ai", help="Use Copilot agent"),
) -> None:
    """Show goal progress."""
    paths = get_paths()
    ensure_dirs(paths)
    conn = connect(paths.db_path)
    ensure_schema(conn)

    today = datetime.now().strftime("%Y-%m-%d")
    snapshot = build_snapshot(conn, today)
    snapshot_path = paths.snapshots_dir / f"{today}.json"
    write_snapshot(snapshot, snapshot_path)

    if ai:
        agent = CopilotAgent()
        typer.echo(agent.run(AgentTask.GOAL_COACHING, snapshot))
        return

    goals = list_goals(conn)
    if not goals:
        typer.echo("🎯 Goals (Today)\n- No active goals")
        return

    typer.echo("🎯 Goals (Today)")
    for goal in goals:
        progress = 0
        for entry in snapshot.get("goals", []):
            if entry["type"] == goal["goal_type"] and entry["target"] == goal["target"]:
                progress = entry["progress"]
                break
        typer.echo(f"- {goal['target']}: {format_goal_progress(goal, progress)}")


@app.command("commands")
def commands_cmd(
    command_parts: List[str] = typer.Argument(None),
    verbose: bool = typer.Option(False, "-v", "--verbose"),
    ai: bool = typer.Option(False, "--ai", help="Use Copilot agent"),
) -> None:
    """Show command usage or details."""
    paths = get_paths()
    ensure_dirs(paths)
    conn = connect(paths.db_path)
    ensure_schema(conn)

    today = datetime.now().strftime("%Y-%m-%d")
    command = " ".join(command_parts) if command_parts else None

    if command:
        if ai:
            snapshot = build_snapshot(conn, today)
            snapshot_path = paths.snapshots_dir / f"{today}.json"
            write_snapshot(snapshot, snapshot_path)
            filtered = dict(snapshot)
            filtered["commands"] = {
                command: snapshot.get("commands", {}).get(
                    command, {"count": 0, "variants": []}
                )
            }
            agent = CopilotAgent()
            typer.echo(
                agent.run(AgentTask.COMMAND_ANALYSIS, filtered, user_input=command)
            )
            return

        if verbose:
            rows = conn.execute(
                """
                SELECT DISTINCT full_command
                FROM commands
                WHERE date = ? AND base_command = ?
                ORDER BY timestamp DESC
                LIMIT 10
                """,
                (today, command),
            ).fetchall()
            if not rows:
                typer.echo("No command usage recorded.")
                return
            for row in rows:
                typer.echo(row["full_command"])
            return

        row = conn.execute(
            """
            SELECT COUNT(*) AS count
            FROM commands
            WHERE date = ? AND base_command = ?
            """,
            (today, command),
        ).fetchone()
        count = int(row["count"]) if row else 0
        typer.echo(f"{command}: {count}")
        return

    categories = {
        "git": "VCS",
        "hg": "VCS",
        "svn": "VCS",
        "docker": "Containers",
        "kubectl": "Containers",
        "helm": "Containers",
        "npm": "Frontend",
        "yarn": "Frontend",
        "pnpm": "Frontend",
        "python": "Python",
        "pip": "Python",
        "pytest": "Python",
        "go": "Go",
        "cargo": "Rust",
        "rustc": "Rust",
        "make": "Build",
        "cmake": "Build",
    }

    rows = conn.execute(
        """
        SELECT base_command, COUNT(*) AS count
        FROM commands
        WHERE date = ?
        GROUP BY base_command
        ORDER BY count DESC
        """,
        (today,),
    ).fetchall()

    grouped = {}
    for row in rows:
        base = row["base_command"]
        key = base.split()[0]
        category = categories.get(key, "Other")
        grouped.setdefault(category, []).append((base, int(row["count"])))

    if not grouped:
        typer.echo("No commands recorded.")
        return

    for category, items in grouped.items():
        typer.echo(f"{category}:")
        for base, count in items:
            typer.echo(f"- {base} ({count})")
        typer.echo("")


@app.command()
def ask(question: str) -> None:
    """Ask Copilot about today's activity."""
    paths = get_paths()
    ensure_dirs(paths)
    conn = connect(paths.db_path)
    ensure_schema(conn)

    today = datetime.now().strftime("%Y-%m-%d")
    snapshot = build_snapshot(conn, today)
    snapshot_path = paths.snapshots_dir / f"{today}.json"
    write_snapshot(snapshot, snapshot_path)

    agent = CopilotAgent()
    typer.echo(agent.run(AgentTask.QNA, snapshot, user_input=question))


@app.command()
def export(
    json_export: bool = typer.Option(False, "--json"),
    csv_export: bool = typer.Option(False, "--csv"),
    output: Optional[Path] = typer.Option(
        None, "--output", help="Output file or directory"
    ),
) -> None:
    """Export raw data."""
    if json_export and csv_export:
        typer.echo("Choose either --json or --csv.")
        raise typer.Exit(code=1)

    paths = get_paths()
    ensure_dirs(paths)
    conn = connect(paths.db_path)
    ensure_schema(conn)

    tables = ["app_usage", "browser_domains", "commands", "goals"]

    if csv_export:
        if output is None:
            typer.echo("--csv requires --output directory.")
            raise typer.Exit(code=1)
        output.mkdir(parents=True, exist_ok=True)
        for table in tables:
            rows = conn.execute(f"SELECT * FROM {table}").fetchall()
            if not rows:
                continue
            header = rows[0].keys()
            csv_path = output / f"{table}.csv"
            with csv_path.open("w", encoding="utf-8") as handle:
                handle.write(",".join(header) + "\n")
                for row in rows:
                    handle.write(",".join(str(row[col]) for col in header) + "\n")
        typer.echo(f"CSV export written to {output}")
        return

    data = {}
    for table in tables:
        rows = conn.execute(f"SELECT * FROM {table}").fetchall()
        data[table] = [dict(row) for row in rows]

    output_json = json.dumps(data, indent=2)
    if output:
        output.write_text(output_json)
        typer.echo(f"JSON export written to {output}")
    else:
        typer.echo(output_json)


@app.command()
def doctor() -> None:
    """Run environment checks."""
    checks = []

    frontmost = get_frontmost_app()
    checks.append(("Screen access", frontmost is not None))

    chrome_available = Path("/Applications/Google Chrome.app").exists()
    checks.append(("Chrome installed", chrome_available))

    history_path = Path("~/.zsh_history").expanduser()
    checks.append(("Shell history", history_path.exists()))

    for name, ok in checks:
        status = "ok" if ok else "missing"
        typer.echo(f"- {name}: {status}")


if __name__ == "__main__":
    app()
