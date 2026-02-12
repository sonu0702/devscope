from __future__ import annotations

from typing import Iterable, List, Optional, Tuple
from urllib.parse import urlparse

import shutil
import sqlite3
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from devscope.utils import run_osascript


def get_active_tab_url() -> Optional[str]:
    script = (
        'tell application "System Events" to set chromeRunning to (name of processes) contains "Google Chrome"\n'
        'if chromeRunning is false then return ""\n'
        'tell application "Google Chrome"\n'
        'if (count of windows) is 0 then return ""\n'
        "set theUrl to URL of active tab of front window\n"
        "end tell\n"
        "return theUrl"
    )
    return run_osascript(script)


def extract_domain(url: str) -> Optional[str]:
    if not url:
        return None
    parsed = urlparse(url)
    if parsed.scheme in {"chrome", "about"}:
        return None
    if not parsed.netloc:
        return None
    return parsed.netloc.lower()


def normalize_domain_target(value: str) -> Optional[str]:
    cleaned = value.strip()
    if not cleaned:
        return None
    if "://" not in cleaned:
        cleaned = f"https://{cleaned}"
    domain = extract_domain(cleaned)
    if not domain:
        return None
    return _root_domain(domain)


def get_top_domains_last_24h(limit: int = 5) -> List[Tuple[str, int]]:
    history_path = _chrome_history_path()
    if history_path is None or not history_path.exists():
        return []

    threshold = datetime.utcnow() - timedelta(hours=24)
    threshold_ts = _chrome_time_from_datetime(threshold)

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir) / "History"
        try:
            shutil.copy2(history_path, tmp_path)
        except OSError:
            return []

        try:
            conn = sqlite3.connect(str(tmp_path))
        except sqlite3.Error:
            return []
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute(
                """
                SELECT url
                FROM urls
                WHERE last_visit_time >= ?
                """,
                (threshold_ts,),
            ).fetchall()
        except sqlite3.Error:
            return []
        finally:
            conn.close()

    return _count_domains(row["url"] for row in rows)[0:limit]


def _count_domains(urls: Iterable[str]) -> List[Tuple[str, int]]:
    counts: dict[str, int] = {}
    for url in urls:
        domain = extract_domain(url)
        if not domain:
            continue
        root = _root_domain(domain)
        counts[root] = counts.get(root, 0) + 1
    return sorted(counts.items(), key=lambda item: item[1], reverse=True)


def _root_domain(domain: str) -> str:
    host = domain.split(":", 1)[0]
    if host.startswith("www."):
        host = host[4:]
    parts = host.split(".")
    if len(parts) <= 2:
        return host
    suffix = ".".join(parts[-2:])
    multi_suffixes = {
        "co.uk",
        "org.uk",
        "gov.uk",
        "ac.uk",
        "com.au",
        "net.au",
        "org.au",
        "co.in",
        "com.br",
        "com.cn",
        "co.jp",
        "com.mx",
    }
    if suffix in multi_suffixes and len(parts) >= 3:
        return ".".join(parts[-3:])
    return suffix


def _chrome_history_path() -> Optional[Path]:
    candidates = [
        Path(
            "~/Library/Application Support/Google/Chrome/Default/History"
        ).expanduser(),
        Path(
            "~/Library/Application Support/Google/Chrome/Profile 1/History"
        ).expanduser(),
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def _chrome_time_from_datetime(value: datetime) -> int:
    base = datetime(1601, 1, 1)
    delta = value - base
    return int(delta.total_seconds() * 1_000_000)
