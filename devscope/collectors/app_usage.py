from __future__ import annotations

from typing import List, Optional, Tuple

from datetime import datetime
import time
import subprocess

from devscope.utils import run_osascript


def get_frontmost_app() -> Optional[str]:
    script = (
        'tell application "System Events" to get name of first application process '
        "whose frontmost is true"
    )
    return run_osascript(script)


def get_running_apps() -> List[str]:
    apps = get_running_apps_with_uptime()
    return [name for name, _ in apps]


def get_running_apps_with_uptime() -> List[Tuple[str, Optional[int]]]:
    script = (
        'tell application "System Events"\n'
        'set out to ""\n'
        "repeat with p in (application processes where visible is true)\n"
        'set out to out & (name of p) & "|" & (unix id of p) & linefeed\n'
        "end repeat\n"
        "return out\n"
        "end tell"
    )
    output = run_osascript(script)
    entries = _parse_app_pid_lines(output)
    now = int(time.time())
    results: List[Tuple[str, Optional[int]]] = []
    for name, pid in entries:
        if pid is None:
            results.append((name, None))
            continue
        start_ts = _pid_start_ts(pid)
        if start_ts is None:
            results.append((name, None))
            continue
        results.append((name, max(0, now - start_ts)))
    return results


def _parse_app_list(output: Optional[str]) -> List[str]:
    if not output:
        return []
    cleaned = output.strip()
    if cleaned.startswith("{") and cleaned.endswith("}"):
        cleaned = cleaned[1:-1]
    parts = [part.strip().strip('"') for part in cleaned.split(",")]
    apps = [part for part in parts if part]
    return sorted(dict.fromkeys(apps))


def _parse_app_pid_lines(output: Optional[str]) -> List[Tuple[str, Optional[int]]]:
    if not output:
        return []
    entries: List[Tuple[str, Optional[int]]] = []
    for line in output.splitlines():
        if "|" not in line:
            continue
        name, pid_text = line.split("|", 1)
        name = name.strip()
        if not name:
            continue
        entries.append((name, _parse_pid(pid_text)))
    return entries


def _parse_pid(value: str) -> Optional[int]:
    try:
        return int(value.strip())
    except ValueError:
        return None


def _pid_start_ts(pid: int) -> Optional[int]:
    try:
        result = subprocess.run(
            ["ps", "-p", str(pid), "-o", "lstart="],
            check=True,
            capture_output=True,
            text=True,
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None
    output = result.stdout.strip()
    if not output:
        return None
    try:
        start_time = datetime.strptime(output, "%a %b %d %H:%M:%S %Y")
    except ValueError:
        return None
    return int(start_time.timestamp())
