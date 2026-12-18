"""Offline integrity verification for the packaged AOF Desk asset set."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path


def bundled_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    return Path(__file__).resolve().parents[3]


def verify_asset_manifest(root: Path | None = None) -> list[str]:
    """Return fatal asset/hash errors; an empty list means every asset verified."""
    base = root or bundled_root()
    manifest_path = base / "asset_manifest.json"
    if not manifest_path.is_file():
        return ["Bundled asset hash manifest is missing."]
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"Bundled asset hash manifest cannot be read: {type(exc).__name__}"]
    errors = []
    entries = manifest.get("files", [])
    if not entries:
        return ["Bundled asset hash manifest contains no files."]
    for entry in entries:
        relative = Path(entry.get("path", ""))
        if relative.is_absolute() or ".." in relative.parts:
            # Tesseract lives beside the PyInstaller _internal directory.
            if relative.is_absolute() or relative.parts.count("..") > 1:
                errors.append(f"Unsafe asset path in manifest: {relative}")
                continue
        path = (base / relative).resolve()
        if not path.is_file():
            errors.append(f"Required bundled asset is missing: {relative.as_posix()}")
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest.casefold() != str(entry.get("sha256", "")).casefold():
            errors.append(f"Bundled asset hash mismatch: {relative.as_posix()}")
    return errors
