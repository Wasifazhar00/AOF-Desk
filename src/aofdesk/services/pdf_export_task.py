"""Background execution for native Excel PDF export."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from .excel_export import export_sheets_to_pdf


def make_native_pdf_export_task(
    source: str | Path,
    sheet_names: list[str],
    destination: str | Path,
    *,
    com_module: Any | None = None,
    exporter: Callable | None = None,
) -> Callable:
    """Create a worker task that owns COM initialization and Excel automation."""
    def task(progress, cancel_token):
        cancel_token.raise_if_cancelled()
        if com_module is None:
            try:
                import pythoncom as worker_com
            except ImportError:
                return {
                    "mode": "pdf_export",
                    "native_error": "pywin32 COM support is unavailable on this computer.",
                }
        else:
            worker_com = com_module
        export = exporter or export_sheets_to_pdf
        worker_com.CoInitialize()
        try:
            try:
                output = export(source, sheet_names, destination)
            except Exception as exc:
                return {"mode": "pdf_export", "native_error": str(exc)}
        finally:
            worker_com.CoUninitialize()
        progress("Native Excel PDF export", 1, 1, 0, "Excel created the PDF using native worksheet print settings.")
        return {"mode": "pdf_export", "path": str(output)}

    return task
