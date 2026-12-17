"""Native Excel PDF export for preserving the workbook's real print layout."""
from __future__ import annotations

from pathlib import Path


def export_sheets_to_pdf(workbook_path: str | Path, sheet_names: list[str],
                         destination: str | Path) -> Path:
    """Export selected sheets through installed desktop Excel.

    This uses Excel's own print engine so page setup, print areas, page breaks,
    headers/footers, shapes, images and formula rendering are not reconstructed
    by an HTML approximation. Excel must be installed on this Windows PC.
    """
    source = Path(workbook_path).expanduser().resolve()
    target = Path(destination).expanduser().resolve()
    names = [str(name).strip() for name in sheet_names if str(name).strip()]
    if not source.is_file():
        raise FileNotFoundError(f"Workbook not found: {source}")
    if source.suffix.casefold() not in (".xlsx", ".xlsm"):
        raise ValueError("Choose an .xlsx or .xlsm workbook for native Excel PDF export.")
    if not names:
        raise ValueError("Select at least one form sheet before exporting.")
    if target.suffix.casefold() != ".pdf":
        target = target.with_suffix(".pdf")
    target.parent.mkdir(parents=True, exist_ok=True)

    try:
        import win32com.client
    except ImportError as exc:
        raise RuntimeError(
            "Native Excel PDF export requires Microsoft Excel and its Windows automation component. "
            "Install/repair Microsoft Excel, or choose the clearly marked approximate PDF export."
        ) from exc

    excel = None
    workbook = None
    try:
        excel = win32com.client.DispatchEx("Excel.Application")
        excel.Visible = False
        excel.DisplayAlerts = False
        excel.ScreenUpdating = False
        # Do not run workbook macros while opening a customer document.
        try:
            excel.AutomationSecurity = 3  # msoAutomationSecurityForceDisable
        except Exception:
            pass
        workbook = excel.Workbooks.Open(
            str(source), UpdateLinks=0, ReadOnly=True,
            IgnoreReadOnlyRecommended=True, AddToMru=False,
        )
        # Recalculate linked Data-to-form formulas in Excel without saving
        # any changes back to the reviewed workbook.
        excel.CalculateFullRebuild()
        available = {str(workbook.Worksheets(index).Name)
                     for index in range(1, workbook.Worksheets.Count + 1)}
        missing = [name for name in names if name not in available]
        if missing:
            raise ValueError("Selected form sheet(s) no longer exist: " + ", ".join(missing))
        # Selecting a worksheet array makes Excel export the selected sheets
        # together while retaining each sheet's original page setup.
        workbook.Worksheets(tuple(names)).Select()
        workbook.ActiveSheet.ExportAsFixedFormat(
            Type=0, Filename=str(target), Quality=0,
            IncludeDocProperties=True, IgnorePrintAreas=False,
            OpenAfterPublish=False,
        )
        if not target.is_file() or target.stat().st_size < 100:
            raise RuntimeError("Excel did not create a valid PDF output file.")
        return target
    except Exception as exc:
        if isinstance(exc, (ValueError, FileNotFoundError, RuntimeError)):
            raise
        raise RuntimeError(
            "Microsoft Excel could not export the selected form sheets. "
            "Check that Excel is installed, the workbook is closed in other windows, "
            "and the selected sheets can be printed. Details: " + str(exc)
        ) from exc
    finally:
        if workbook is not None:
            try:
                workbook.Close(SaveChanges=False)
            except Exception:
                pass
        if excel is not None:
            try:
                excel.Quit()
            except Exception:
                pass
