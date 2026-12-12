"""Onde o app guarda seus dados. Nunca dentro do repositório."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

APP_DIR_NAME = "JobRadar"


@dataclass(frozen=True)
class AppPaths:
    root: Path
    db: Path
    backups: Path
    logs: Path
    cache: Path

    def ensure(self) -> AppPaths:
        for d in (self.root, self.backups, self.logs, self.cache):
            d.mkdir(parents=True, exist_ok=True)
        return self


def default_root() -> Path:
    override = os.environ.get("JOBRADAR_DATA_DIR", "").strip()
    if override:
        return Path(override).expanduser()
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / APP_DIR_NAME


def get_paths(root: Path | None = None) -> AppPaths:
    r = Path(root) if root else default_root()
    return AppPaths(
        root=r,
        db=r / "jobradar.db",
        backups=r / "backups",
        logs=r / "logs",
        cache=r / "cache",
    ).ensure()


def is_frozen() -> bool:
    """True quando rodando como executável do PyInstaller."""
    return bool(getattr(sys, "frozen", False))


def bundle_dir() -> Path:
    """Pasta dos recursos empacotados (PyInstaller) ou a raiz do repositório em desenvolvimento."""
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    # engine/src/job_radar/core/paths.py -> raiz do repositório
    return Path(__file__).resolve().parents[4]


def ui_dist_dir() -> Path:
    if is_frozen():
        return bundle_dir() / "ui_dist"
    return bundle_dir() / "ui" / "dist"
