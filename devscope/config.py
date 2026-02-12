from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict


@dataclass(frozen=True)
class DevScopePaths:
    home: Path
    db_path: Path
    snapshots_dir: Path
    state_path: Path
    config_path: Path


def get_paths() -> DevScopePaths:
    home = Path(os.environ.get("DEVSCOPE_HOME", "~/.devscope")).expanduser()
    return DevScopePaths(
        home=home,
        db_path=home / "devscope.db",
        snapshots_dir=home / "snapshots",
        state_path=home / "state.json",
        config_path=home / "config.json",
    )


def ensure_dirs(paths: DevScopePaths) -> None:
    paths.home.mkdir(parents=True, exist_ok=True)
    paths.snapshots_dir.mkdir(parents=True, exist_ok=True)


def load_state(paths: DevScopePaths) -> Dict[str, Any]:
    if not paths.state_path.exists():
        return {}
    try:
        return json.loads(paths.state_path.read_text())
    except json.JSONDecodeError:
        return {}


def save_state(paths: DevScopePaths, state: Dict[str, Any]) -> None:
    paths.state_path.write_text(json.dumps(state, indent=2, sort_keys=True))


def load_config(paths: DevScopePaths) -> Dict[str, Any]:
    if not paths.config_path.exists():
        return {}
    try:
        return json.loads(paths.config_path.read_text())
    except json.JSONDecodeError:
        return {}


def save_config(paths: DevScopePaths, config: Dict[str, Any]) -> None:
    paths.config_path.write_text(json.dumps(config, indent=2, sort_keys=True))
