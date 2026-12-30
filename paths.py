"""Frozen-safe resource and unified writable user-data path resolution."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

IS_FROZEN = bool(getattr(sys, "frozen", False))

if IS_FROZEN:
    RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
else:
    RESOURCE_DIR = Path(__file__).resolve().parent

ASSETS_DIR = RESOURCE_DIR / "assets"

_CUSTOM_DATA_DIR = os.environ.get("MIYAKO_DATA_DIR", "").strip()
if _CUSTOM_DATA_DIR:
    DATA_DIR = Path(_CUSTOM_DATA_DIR)
else:
    DATA_DIR = Path(os.environ.get("APPDATA") or Path.home()) / "MiyakoTaskPet"

LEGACY_DEV_DATA_DIR: Path | None = None if IS_FROZEN else (RESOURCE_DIR / "data")
_MIGRATABLE_FILES = ("tasks.json", "settings.json", "reminders.json", "history.json")


def migrate_legacy_data_dir(
    src_dir: Path | None = None,
    dst_dir: Path | None = None,
) -> list[str]:
    """Copy missing user data files from legacy dev data/ dir to unified DATA_DIR.

    Never overwrites existing destination files and never deletes source files.
    """
    src = Path(src_dir) if src_dir is not None else LEGACY_DEV_DATA_DIR
    dst = Path(dst_dir) if dst_dir is not None else DATA_DIR
    if src is None or not src.exists():
        return []
    try:
        if src.resolve() == dst.resolve():
            return []
    except OSError:
        return []

    dst.mkdir(parents=True, exist_ok=True)
    copied: list[str] = []
    for fname in _MIGRATABLE_FILES:
        src_file = src / fname
        dst_file = dst / fname
        if src_file.exists() and not dst_file.exists():
            try:
                shutil.copy2(src_file, dst_file)
                copied.append(fname)
            except OSError:
                pass
    return copied


if not _CUSTOM_DATA_DIR and LEGACY_DEV_DATA_DIR is not None:
    migrate_legacy_data_dir()
