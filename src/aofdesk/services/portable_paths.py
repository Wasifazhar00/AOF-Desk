"""All mutable AOF Desk data lives beside the portable application."""
from __future__ import annotations

import os
import sys
from pathlib import Path


def portable_root() -> Path:
    """Return the app-local data root; never fall back to AppData or home folders."""
    override = os.environ.get("AOF_DESK_PORTABLE_DIR")
    if override:
        root = Path(override).expanduser().resolve()
    elif getattr(sys, "frozen", False):
        root = Path(sys.executable).resolve().parent / "AOF-Desk-Data"
    else:
        # Development mode keeps test/runtime data inside the checked-out project.
        root = Path(__file__).resolve().parents[3] / ".aofdesk-data"
    root.mkdir(parents=True, exist_ok=True)
    probe = root / ".write-test"
    try:
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except OSError as exc:
        raise OSError(
            "AOF Desk cannot write beside the application. Move the extracted "
            "AOF Desk folder to a writable location (for example, Documents or a USB drive)."
        ) from exc
    return root


def portable_folder(name: str) -> Path:
    folder = portable_root() / name
    folder.mkdir(parents=True, exist_ok=True)
    return folder
