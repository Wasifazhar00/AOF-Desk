"""Persistent local template storage for AOF Desk.

The imported template is a complete workbook copy (all sheets, forms, formulas,
and workbook-native content). It is never used as a customer output file.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

from .backup import backup_file


def template_directory() -> Path:
    """Return the per-user, persistent template directory."""
    root = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))
    return root / "AOFDesk" / "Template"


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

    folder = Path(destination_dir).expanduser().resolve() if destination_dir else template_directory()
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"AOF_Master_Template{src.suffix.lower()}"

    if src == target.resolve():
        os.chmod(target, target.stat().st_mode | 0o600)
        return target

    if target.exists():
        backup_file(target, folder / "Backups")
    # Keep exactly one active template extension so startup cannot reopen an
    # older .xlsx after the operator replaces it with an .xlsm, or vice versa.
    other_suffix = ".xlsm" if target.suffix.casefold() == ".xlsx" else ".xlsx"
    other = folder / f"AOF_Master_Template{other_suffix}"
    if other.exists():
        backup_file(other, folder / "Backups")
        other.unlink()

    temporary = target.with_name(target.name + ".importing")
    try:
        shutil.copy2(src, temporary)
        if temporary.stat().st_size != src.stat().st_size:
            raise OSError("The managed template copy failed size verification.")
        # Windows maps the write bit to the read-only file attribute.
        os.chmod(temporary, temporary.stat().st_mode | 0o600)
        os.replace(temporary, target)
        os.chmod(target, target.stat().st_mode | 0o600)
    finally:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass
    return target


def get_saved_template() -> Path | None:
    """Return the installed template when it is present and writable."""
    folder = template_directory()
    for suffix in (".xlsx", ".xlsm"):
        candidate = folder / f"AOF_Master_Template{suffix}"
        if candidate.is_file():
            try:
                os.chmod(candidate, candidate.stat().st_mode | 0o600)
                with candidate.open("r+b"):
                    pass
                return candidate
            except OSError:
                continue
    return None
