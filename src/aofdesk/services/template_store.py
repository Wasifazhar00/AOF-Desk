"""Persistent local template storage for AOF Desk.

The imported template is a complete workbook copy (all sheets, forms, formulas,
and workbook-native content). It is never used as a customer output file.
"""
from __future__ import annotations

import os
import shutil
import zipfile
from pathlib import Path

from openpyxl import load_workbook

from .backup import backup_file
from .portable_paths import portable_folder


def template_directory() -> Path:
    """Return the template folder inside the extracted portable application."""
    return portable_folder("Template")


def _validate_workbook_package(path: Path, *, workbook_suffix: str | None = None) -> None:
    """Validate the Excel ZIP package and make sure a workbook can be opened."""
    suffix = (workbook_suffix or path.suffix).casefold()
    if suffix not in {".xlsx", ".xlsm"}:
        raise ValueError("Choose an Excel .xlsx or .xlsm workbook.")
    try:
        with zipfile.ZipFile(path, "r") as archive:
            bad_member = archive.testzip()
            names = set(archive.namelist())
            if bad_member or "[Content_Types].xml" not in names or "xl/workbook.xml" not in names:
                raise OSError("The selected workbook package is damaged or incomplete.")
        workbook = load_workbook(
            path, read_only=True, data_only=False, keep_vba=suffix == ".xlsm"
        )
        try:
            if not workbook.sheetnames:
                raise OSError("The selected workbook does not contain any worksheets.")
        finally:
            workbook.close()
    except (zipfile.BadZipFile, KeyError, ValueError, OSError) as exc:
        raise OSError(
            "The selected Excel template is damaged or cannot be opened. "
            "The existing managed template has been left unchanged."
        ) from exc


def install_template(source: str | Path, destination_dir: str | Path | None = None) -> Path:
    """Copy a selected workbook into app storage and ensure the copy is writable.

    The source is never modified. Replacing an existing managed template first
    creates a timestamped backup. Copying through a temporary file avoids leaving
    a partial template if Windows interrupts the operation.
    """
    src = Path(source).expanduser().resolve()
    if not src.is_file():
        raise FileNotFoundError(src)
    if src.suffix.casefold() not in {".xlsx", ".xlsm"}:
        raise ValueError("Choose an Excel .xlsx or .xlsm workbook.")
    _validate_workbook_package(src)

    folder = Path(destination_dir).expanduser().resolve() if destination_dir else template_directory()
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"AOF_Master_Template{src.suffix.lower()}"

    if src == target.resolve():
        os.chmod(target, target.stat().st_mode | 0o600)
        return target

    if target.exists():
        backup_file(target, folder / "Backups")
    # Prepare and atomically install the new template before touching the
    # opposite extension. A failed copy must leave the currently active
    # template available.
    other_suffix = ".xlsm" if target.suffix.casefold() == ".xlsx" else ".xlsx"
    other = folder / f"AOF_Master_Template{other_suffix}"
    temporary = target.with_name(f".{target.stem}.importing{target.suffix}")
    try:
        shutil.copy2(src, temporary)
        if temporary.stat().st_size != src.stat().st_size:
            raise OSError("The managed template copy failed size verification.")
        _validate_workbook_package(temporary, workbook_suffix=src.suffix)
        # Windows maps the write bit to the read-only file attribute.
        os.chmod(temporary, temporary.stat().st_mode | 0o600)
        os.replace(temporary, target)
        os.chmod(target, target.stat().st_mode | 0o600)
        # Prefer the newly installed template even when copy2 preserved an old timestamp.
        os.utime(target, None)
        if other.exists():
            backup_file(other, folder / "Backups")
            other.unlink()
    finally:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass
    return target


def get_saved_template() -> Path | None:
    """Return the installed template when it is present and writable."""
    folder = template_directory()
    candidates = [
        folder / f"AOF_Master_Template{suffix}"
        for suffix in (".xlsx", ".xlsm")
        if (folder / f"AOF_Master_Template{suffix}").is_file()
    ]
    # If a crash occurs after installation but before stale-extension cleanup,
    # prefer the newest committed template.
    candidates.sort(key=lambda item: item.stat().st_mtime_ns, reverse=True)
    for candidate in candidates:
        try:
            os.chmod(candidate, candidate.stat().st_mode | 0o600)
            with candidate.open("r+b"):
                pass
            return candidate
        except OSError:
            continue
    return None
