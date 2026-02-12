from __future__ import annotations

import re
import shlex
from pathlib import Path
from typing import Iterable, List, Optional, Tuple

from devscope.utils import date_from_ts, now_ts


HISTORY_RE = re.compile(r"^: (\d+):\d+;(.*)$")
BASH_TS_RE = re.compile(r"^# (\d+)$")
ENV_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=.+")


def parse_history(
    history_path: Path,
    since_ts: Optional[int],
    since_line: Optional[str],
) -> Tuple[List[tuple], Optional[int], Optional[str]]:
    rows: List[tuple] = []
    latest_ts: Optional[int] = None
    latest_line: Optional[str] = None

    if not history_path.exists():
        return rows, latest_ts, latest_line

    lines = history_path.read_text(errors="ignore").splitlines()
    if any(HISTORY_RE.match(line) for line in lines):
        rows, latest_ts, latest_line = _parse_zsh_extended(lines, since_ts)
        return rows, latest_ts, latest_line

    if any(BASH_TS_RE.match(line) for line in lines):
        rows, latest_ts, latest_line = _parse_bash_timestamps(lines, since_ts)
        return rows, latest_ts, latest_line

    rows, latest_line = _parse_plain(lines, since_line)
    return rows, None, latest_line


def _parse_zsh_extended(
    lines: List[str],
    since_ts: Optional[int],
) -> Tuple[List[tuple], Optional[int], Optional[str]]:
    rows: List[tuple] = []
    latest_ts: Optional[int] = None
    latest_line: Optional[str] = None
    for line in lines:
        match = HISTORY_RE.match(line)
        if not match:
            continue
        ts = int(match.group(1))
        command = match.group(2).strip()
        if since_ts and ts <= since_ts:
            continue
        if not _looks_like_command(command):
            continue
        base_command, flags = normalize_command(command)
        rows.append(
            (
                base_command,
                command,
                flags,
                ts,
                date_from_ts(ts),
            )
        )
        latest_line = command
        if latest_ts is None or ts > latest_ts:
            latest_ts = ts
    return rows, latest_ts, latest_line


def _parse_bash_timestamps(
    lines: List[str],
    since_ts: Optional[int],
) -> Tuple[List[tuple], Optional[int], Optional[str]]:
    rows: List[tuple] = []
    latest_ts: Optional[int] = None
    latest_line: Optional[str] = None
    idx = 0
    while idx < len(lines):
        match = BASH_TS_RE.match(lines[idx])
        if match and idx + 1 < len(lines):
            ts = int(match.group(1))
            command = lines[idx + 1].strip()
            idx += 2
            if not command or not _looks_like_command(command):
                continue
            if since_ts and ts <= since_ts:
                continue
            base_command, flags = normalize_command(command)
            rows.append(
                (
                    base_command,
                    command,
                    flags,
                    ts,
                    date_from_ts(ts),
                )
            )
            latest_line = command
            if latest_ts is None or ts > latest_ts:
                latest_ts = ts
            continue
        idx += 1
    return rows, latest_ts, latest_line


def _parse_plain(
    lines: List[str], since_line: Optional[str]
) -> Tuple[List[tuple], Optional[str]]:
    rows: List[tuple] = []
    latest_line: Optional[str] = None
    start_index = 0
    if since_line:
        for idx in range(len(lines) - 1, -1, -1):
            if lines[idx].strip() == since_line:
                start_index = idx + 1
                break

    base_ts = now_ts()
    for offset, line in enumerate(lines[start_index:]):
        command = line.strip()
        if not command or not _looks_like_command(command):
            continue
        ts = base_ts + offset
        base_command, flags = normalize_command(command)
        rows.append(
            (
                base_command,
                command,
                flags,
                ts,
                date_from_ts(ts),
            )
        )
        latest_line = command
    return rows, latest_line


def normalize_command(command: str) -> Tuple[str, Optional[str]]:
    try:
        tokens = shlex.split(command)
    except ValueError:
        tokens = command.split()

    if not tokens:
        return command, None

    tokens = _strip_env_assignments(tokens)
    if not tokens:
        return command, None

    base_command = tokens[0]
    if base_command == "git" and len(tokens) >= 2:
        base_command = f"git {tokens[1]}"

    flags = [token for token in tokens[1:] if token.startswith("-")]
    return base_command, " ".join(flags) if flags else None


def _strip_env_assignments(tokens: List[str]) -> List[str]:
    index = 0
    while index < len(tokens) and ENV_ASSIGN_RE.match(tokens[index]):
        index += 1
    return tokens[index:]


def _looks_like_command(command: str) -> bool:
    if command.startswith(":") or command.startswith("#"):
        return False
    if command in {"\\", "\\\\"}:
        return False

    try:
        tokens = shlex.split(command)
    except ValueError:
        tokens = command.split()

    if not tokens:
        return False

    tokens = _strip_env_assignments(tokens)
    if not tokens:
        return False

    head = tokens[0]
    if head.startswith(("./", "../", "/")):
        return True
    return head[0].isalnum()
