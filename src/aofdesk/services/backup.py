"""Local backup and recovery helpers with bounded retention."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
import hashlib
import re
import zipfile
import os
import shutil
import uuid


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
                item.with_name(item.name + ".sha256").unlink(missing_ok=True)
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


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_checksum(path: Path, digest: str) -> None:
    sidecar = path.with_name(path.name + ".sha256")
    temporary = sidecar.with_name(f".{sidecar.name}.{uuid.uuid4().hex}.tmp")
    try:
        temporary.write_text(digest + "\n", encoding="ascii")
        os.replace(temporary, sidecar)
    finally:
        temporary.unlink(missing_ok=True)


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
    temporary = destination.with_name(f".{destination.name}.{uuid.uuid4().hex}.tmp")
    try:
        shutil.copy2(src, temporary)
        source_hash = _sha256(src)
        if _sha256(temporary) != source_hash:
            raise OSError("The workbook backup failed SHA-256 verification.")
        os.replace(temporary, destination)
        _write_checksum(destination, source_hash)
    except Exception:
        temporary.unlink(missing_ok=True)
        destination.unlink(missing_ok=True)
        destination.with_name(destination.name + ".sha256").unlink(missing_ok=True)
        raise
    prune_backups(folder, prefix=f"{src.stem}_")
    return destination


def _verify_excel_package(path: Path) -> None:
    """Reject truncated or structurally invalid XLSX/XLSM restore sources."""
    if path.suffix.casefold() not in {".xlsx", ".xlsm"}:
        raise OSError("The selected backup is not an Excel workbook.")
    try:
        with zipfile.ZipFile(path, "r") as archive:
            bad_member = archive.testzip()
            names = set(archive.namelist())
            if bad_member or "[Content_Types].xml" not in names or "xl/workbook.xml" not in names:
                raise OSError("Backup workbook package is damaged or incomplete.")
    except (zipfile.BadZipFile, OSError) as exc:
        raise OSError("Backup workbook package is damaged or incomplete.") from exc


def restore_backup(
    backup: str | Path, destination: str | Path, *, before_replace=None,
) -> Path:
    src, dst = Path(backup).expanduser().resolve(), Path(destination).expanduser().resolve()
    if not src.is_file():
        raise FileNotFoundError(src)
    if src == dst:
        raise ValueError("Restore destination must be different from the backup.")
    sidecar = src.with_name(src.name + ".sha256")
    if sidecar.is_file():
        expected = sidecar.read_text(encoding="ascii").strip()
        if not re.fullmatch(r"[0-9a-fA-F]{64}", expected):
            raise OSError("Backup checksum file is invalid; restore was not performed.")
        if _sha256(src) != expected.casefold():
            raise OSError("Backup integrity check failed; restore was not performed.")
    _verify_excel_package(src)
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        backup_file(dst)
    temporary = dst.with_name(f".{dst.stem}.{uuid.uuid4().hex}.restore{dst.suffix}")
    try:
        shutil.copy2(src, temporary)
        if _sha256(src) != _sha256(temporary):
            raise OSError("Restored workbook failed SHA-256 verification.")
        _verify_excel_package(temporary)
        if before_replace is not None:
            before_replace()
        os.replace(temporary, dst)
    finally:
        temporary.unlink(missing_ok=True)
    return dst

def list_backups(directory: str | Path) -> list[Path]:
    folder = Path(directory)
    if not folder.exists():
        return []
    return sorted((p for p in folder.iterdir() if p.is_file() and re_backup_name(p.name)),
                  key=lambda p: p.stat().st_mtime, reverse=True)
