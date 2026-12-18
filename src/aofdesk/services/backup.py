"""Local backup and recovery helpers with bounded retention."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
import shutil


def prune_backups(directory: str | Path, keep: int = 10, max_age_days: int = 90,
                  prefix: str | None = None) -> list[Path]:
    """Remove only AOF Desk-created backup files beyond age/count retention."""
    folder = Path(directory)
    if not folder.exists():
        return []
    candidates = sorted(
        (item for item in folder.iterdir()
         if item.is_file() and item.suffix.casefold() in {".xlsx", ".xlsm"}
         and re_backup_name(item.name)
         and (prefix is None or item.name.startswith(prefix))),
        key=lambda item: item.stat().st_mtime,
        reverse=True,
    )
    cutoff = datetime.now().timestamp() - max(1, int(max_age_days)) * 86400
    removed = []
    for index, item in enumerate(candidates):
        expired = item.stat().st_mtime < cutoff
        over_limit = index >= max(1, int(keep))
        if expired or over_limit:
            try:
                item.unlink()
                removed.append(item)
            except OSError:
                continue
    return removed


def re_backup_name(name: str) -> bool:
    """Match timestamped backups produced by this module, not arbitrary files."""
    import re
    return bool(re.fullmatch(r".+_\d{8}-\d{6}-\d{6}(?:-\d+)?\.(?:xlsx|xlsm)", name, re.IGNORECASE))


def delete_working_copy(path: str | Path, directory: str | Path) -> bool:
    """Delete one app-owned working copy, never a source or user-named output file."""
    target = Path(path).expanduser().resolve()
    folder = Path(directory).expanduser().resolve()
    if (target.parent != folder or target.suffix.casefold() not in {".xlsx", ".xlsm"}
            or "_AOF-Desk_Working_" not in target.name or not target.is_file()):
        return False
    try:
        target.unlink()
        return True
    except OSError:
        return False


def cleanup_working_copies(directory: str | Path, older_than_days: int = 30,
                           keep: str | Path | None = None) -> list[Path]:
    """Delete only stale AOF Desk working copies from its dedicated private folder."""
    folder = Path(directory)
    if not folder.exists():
        return []
    protected = Path(keep).resolve() if keep else None
    cutoff = datetime.now().timestamp() - max(1, int(older_than_days)) * 86400
    removed = []
    for item in folder.iterdir():
        if (not item.is_file() or item.suffix.casefold() not in {".xlsx", ".xlsm"}
                or "_AOF-Desk_Working_" not in item.name):
            continue
        if protected and item.resolve() == protected:
            continue
        try:
            if item.stat().st_mtime < cutoff:
                item.unlink()
                removed.append(item)
        except OSError:
            continue
    return removed


def backup_file(source: str | Path, backup_dir: str | Path | None = None) -> Path:
    src = Path(source).expanduser().resolve()
    if not src.is_file():
        raise FileNotFoundError(src)
    folder = Path(backup_dir).expanduser().resolve() if backup_dir else src.parent / "AOF-Desk Backups"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    destination = folder / f"{src.stem}_{stamp}{src.suffix}"
    collision = 1
    while destination.exists():
        destination = folder / f"{src.stem}_{stamp}-{collision}{src.suffix}"
        collision += 1
    shutil.copy2(src, destination)
    if destination.stat().st_size != src.stat().st_size:
        destination.unlink(missing_ok=True)
        raise OSError("The workbook backup failed its size verification.")
    prune_backups(folder, prefix=f"{src.stem}_")
    return destination


def restore_backup(backup: str | Path, destination: str | Path) -> Path:
    src, dst = Path(backup).expanduser().resolve(), Path(destination).expanduser().resolve()
    if not src.is_file():
        raise FileNotFoundError(src)
    if src == dst:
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
    return sorted((p for p in folder.iterdir() if p.is_file() and re_backup_name(p.name)),
                  key=lambda p: p.stat().st_mtime, reverse=True)
