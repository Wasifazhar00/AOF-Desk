"""Local backup and recovery helpers. Backups are never written into the source file."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
import shutil


def backup_file(source: str | Path, backup_dir: str | Path | None = None) -> Path:
    src = Path(source)
    if not src.is_file():
        raise FileNotFoundError(src)
    folder = Path(backup_dir) if backup_dir else src.parent / "AOF-Desk Backups"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    destination = folder / f"{src.stem}_{stamp}{src.suffix}"
    shutil.copy2(src, destination)
    return destination


def restore_backup(backup: str | Path, destination: str | Path) -> Path:
    src, dst = Path(backup), Path(destination)
    if not src.is_file():
        raise FileNotFoundError(src)
    if src.resolve() == dst.resolve():
        raise ValueError("Restore destination must be different from the backup.")
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        backup_file(dst)
    shutil.copy2(src, dst)
    return dst


def list_backups(directory: str | Path) -> list[Path]:
    folder = Path(directory)
    if not folder.exists():
        return []
    return sorted((p for p in folder.iterdir() if p.is_file()),
                  key=lambda p: p.stat().st_mtime, reverse=True)
