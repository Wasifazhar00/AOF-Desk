"""Background tasks for potentially slow local workbook file operations."""
from __future__ import annotations

from pathlib import Path
import os
import shutil

from .backup import backup_file


def make_backup_task(source: str | Path):
    """Create a worker task for a protected workbook backup."""
    source_path = Path(source)

    def task(progress, cancel_token):
        cancel_token.raise_if_cancelled()
        progress("Create backup", 0, 0, None, "Preparing a safe workbook backup…")
        target = backup_file(source_path)
        cancel_token.raise_if_cancelled()
        progress("Create backup", 1, 1, 0, "Backup file created and verified.")
        return {"mode": "backup", "path": str(target)}

    return task


def make_restore_task(source: str | Path, destination: str | Path):
    """Create a worker task that backs up the destination before restoring."""
    source_path = Path(source)
    destination_path = Path(destination)

    def task(progress, cancel_token):
        cancel_token.raise_if_cancelled()
        source = source_path.expanduser().resolve()
        destination = destination_path.expanduser().resolve()
        if not source.is_file():
            raise FileNotFoundError(source)
        if source == destination:
            raise ValueError("Restore destination must be different from the backup.")
        progress("Restore backup", 0, 0, None, "Protecting the current workbook before restore…")
        if destination.exists():
            backup_file(destination)
        # Cancellation is honored at the safe boundary after the current file
        # has been backed up but before the destination is replaced.
        cancel_token.raise_if_cancelled()
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(destination.name + ".aofdesk-restore.tmp")
        try:
            shutil.copy2(source, temporary)
            if temporary.stat().st_size != source.stat().st_size:
                raise OSError("The temporary restored workbook failed its size verification.")
            cancel_token.raise_if_cancelled()
            # Atomic replacement prevents a failed copy from leaving a partial
            # workbook at the destination. The old destination is already backed up.
            os.replace(temporary, destination)
        finally:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
        progress("Restore backup", 1, 1, 0, "Backup restored successfully.")
        return {"mode": "restore", "path": str(destination)}

    return task
