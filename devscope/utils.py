from __future__ import annotations

import re
import subprocess
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Iterable, List, Optional


def now_ts() -> int:
    return int(time.time())


def date_from_ts(ts: int) -> str:
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d")


def format_duration(seconds: int) -> str:
    if seconds < 0:
        seconds = 0
    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    if hours and minutes:
        return f"{hours}h {minutes}m"
    if hours:
        return f"{hours}h"
    return f"{minutes}m"


def parse_duration(value: str) -> Optional[int]:
    value = value.strip().lower()
    match = re.fullmatch(r"(\d+)([hms])", value)
    if not match:
        return None
    amount = int(match.group(1))
    unit = match.group(2)
    if unit == "h":
        return amount * 3600
    if unit == "m":
        return amount * 60
    return amount


def run_osascript(script: str) -> Optional[str]:
    try:
        result = subprocess.run(
            ["osascript", "-e", script],
            check=True,
            capture_output=True,
            text=True,
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None
    output = result.stdout.strip()
    return output or None


def top_n(items: Iterable[tuple], limit: int) -> List[tuple]:
    return list(items)[:limit]


def start_of_week(date_str: str) -> str:
    date_obj = datetime.strptime(date_str, "%Y-%m-%d")
    start = date_obj - timedelta(days=date_obj.weekday())
    return start.strftime("%Y-%m-%d")


def list_installed_apps() -> List[str]:
    app_dirs = [
        Path("/Applications"),
        Path("/System/Applications"),
        Path("/System/Applications/Utilities"),
        Path("~/Applications").expanduser(),
    ]
    apps = set()
    for app_dir in app_dirs:
        if not app_dir.exists():
            continue
        for app_path in app_dir.glob("*.app"):
            apps.add(app_path.stem)
    return sorted(apps)


def parse_hours(value: str) -> Optional[int]:
    value = value.strip().lower()
    match = re.fullmatch(r"(\d+(?:\.\d+)?)h", value)
    if not match:
        return None
    hours = float(match.group(1))
    return int(hours * 3600)
