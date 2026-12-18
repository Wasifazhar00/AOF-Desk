"""Background task factory for safely saving reviewed workbook changes."""
from __future__ import annotations

from typing import Any, Callable

from .excel_workbook import ExcelAutomationUnavailable, save_cell_updates_with_excel
from .workbook import save_cell_updates


def make_reviewed_save_task(
    pending: dict[str, Any], *, native: bool,
    com_module: Any | None = None,
    native_saver: Callable | None = None,
    compatibility_saver: Callable | None = None,
) -> Callable:
    """Build a worker callable; all file/COM work happens on the worker thread."""
    def task(progress, cancel_token):
        cancel_token.raise_if_cancelled()
        if native:
            if com_module is None:
                try:
                    import pythoncom as worker_com
                except ImportError:
                    return {"mode": "save", "native_error":
                            "pywin32 COM support is unavailable on this computer."}
            else:
                worker_com = com_module
            saver = native_saver or save_cell_updates_with_excel
            worker_com.CoInitialize()
            try:
                try:
                    backup = saver(
                        pending["source"], pending["output"], pending["updates"],
                        backup_dir=pending["backup_dir"],
                        backup_reference=pending["backup_reference"],
                    )
                except ExcelAutomationUnavailable as exc:
                    return {"mode": "save", "native_error": str(exc)}
            finally:
                worker_com.CoUninitialize()
        else:
            saver = compatibility_saver or save_cell_updates
            backup = saver(
                pending["source"], pending["output"], pending["updates"],
                backup_dir=pending["backup_dir"],
                backup_reference=pending["backup_reference"],
            )
        progress("Workbook save", 1, 1, 0, "Verified output file has been written.")
        return {"mode": "save", "backup": str(backup), "native": native}
    return task
