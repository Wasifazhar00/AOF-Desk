"""Background tasks for potentially slow local workbook file operations."""
from __future__ import annotations

from pathlib import Path

from .backup import backup_file, restore_backup


def make_backup_task(source: str | Path):
    """Create a worker task for a protected workbook backup."""
    source_path = Path(source)

    def task(progress, cancel_token):
        cancel_token.raise_if_cancelled()
        progress("Create backup", 0, 0, None, "Preparing a safe workbook backup…")
        target = backup_file(source_path)
        progress("Create backup", 1, 1, 0, "Backup file created and verified.")
        return {"mode": "backup", "path": str(target)}

    return task


def make_restore_task(source: str | Path, destination: str | Path):
    """Restore through the shared checksum-verifying atomic recovery path."""
    source_path = Path(source)
    destination_path = Path(destination)

    def task(progress, cancel_token):
        cancel_token.raise_if_cancelled()
        progress("Restore backup", 0, 0, None,
                 "Verifying the selected backup and protecting the current workbook…")
        destination = restore_backup(
            source_path, destination_path,
            before_replace=cancel_token.raise_if_cancelled,
        )
        progress("Restore backup", 1, 1, 0,
                 "Backup integrity verified and workbook restored successfully.")
        return {"mode": "restore", "path": str(destination)}

    return task
