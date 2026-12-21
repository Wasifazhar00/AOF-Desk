"""Store mutable data beside the app when writable, otherwise in local app data."""
from __future__ import annotations

import os
import sys
from pathlib import Path


def _is_writable_directory(root: Path) -> bool:
    """Check directory write access without leaving a probe file behind."""
    probe = root / ".write-test"
    try:
        root.mkdir(parents=True, exist_ok=True)
        probe.write_text("ok", encoding="utf-8")
        return True
    except OSError:
        return False
    finally:
        try:
            probe.unlink(missing_ok=True)
        except OSError:
            pass


def _local_app_data_root() -> Path:
    """Return the platform's per-user local application-data directory."""
    local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
    if local_app_data:
        return Path(local_app_data).expanduser().resolve() / "AOF Desk"
    if os.name == "nt":
        raise OSError(
            "AOF Desk cannot write beside the application and Windows LOCALAPPDATA "
            "is unavailable. Choose a writable application folder and restart."
        )
    return Path.home() / ".local" / "share" / "AOF Desk"


def portable_root() -> Path:
    """Use app-local storage when writable, with a LOCALAPPDATA fallback on locked installs."""
    override = os.environ.get("AOF_DESK_PORTABLE_DIR", "").strip()
    if override:
        root = Path(override).expanduser().resolve()
        if not _is_writable_directory(root):
            raise OSError("The explicitly configured AOF Desk data directory is not writable.")
        return root

    if getattr(sys, "frozen", False):
        root = Path(sys.executable).resolve().parent / "AOF-Desk-Data"
    else:
        # Development mode keeps test/runtime data inside the checked-out project.
        root = Path(__file__).resolve().parents[3] / ".aofdesk-data"

    if _is_writable_directory(root):
        return root

    fallback = _local_app_data_root()
    if not _is_writable_directory(fallback):
        raise OSError(
            "AOF Desk cannot write to its application folder or LOCALAPPDATA. "
            "Choose a writable location and restart."
        )
    return fallback


def portable_folder(name: str) -> Path:
    folder = portable_root() / name
    folder.mkdir(parents=True, exist_ok=True)
    return folder
