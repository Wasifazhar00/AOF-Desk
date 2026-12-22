"""Native Excel PDF export that preserves each worksheet's configured print layout."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path


def export_sheets_to_pdf(workbook_path: str | Path, sheet_names: list[str],
                         destination: str | Path) -> Path:
    """Export one or more selected worksheets with Excel's own PDF print engine.

    The workbook is opened read-only with macros and external-link updates
    disabled. Excel's saved print areas, page setup, scaling, page breaks,
    headers/footers, merged cells, shapes and images remain authoritative.
    The PDF is written to a temporary file and published only after validation.
    """
    source = Path(workbook_path).expanduser().resolve()
    target = Path(destination).expanduser().resolve()
    names = list(dict.fromkeys(
        str(name).strip() for name in sheet_names if str(name).strip()
    ))
    if not source.is_file():
        raise FileNotFoundError(f"Workbook not found: {source}")
    if source.suffix.casefold() not in (".xlsx", ".xlsm"):
        raise ValueError("Choose an .xlsx or .xlsm workbook for native Excel PDF export.")
    if not names:
        raise ValueError("Select at least one form sheet before exporting.")
    if target.suffix.casefold() != ".pdf":
        target = target.with_suffix(".pdf")
    if target == source:
        raise ValueError("The PDF destination cannot overwrite the Excel workbook.")
    target.parent.mkdir(parents=True, exist_ok=True)

    try:
        import win32com.client
    except ImportError as exc:
        raise RuntimeError(
            "Native Excel PDF export needs desktop Microsoft Excel and pywin32. "
            "Install or repair Excel, then retry. The approximate preview is not "
            "a pixel-faithful substitute."
        ) from exc

    handle = tempfile.NamedTemporaryFile(
        prefix=f".{target.stem}.aofdesk-",
        suffix=".pdf",
        dir=target.parent,
        delete=False,
    )
    temporary = Path(handle.name)
    handle.close()
    temporary.unlink(missing_ok=True)

    excel = None
    workbook = None
    try:
        excel = win32com.client.DispatchEx("Excel.Application")
        excel.Visible = False
        excel.DisplayAlerts = False
        excel.ScreenUpdating = False
        excel.EnableEvents = False
        # A read-only PDF job must not recalculate a large workbook or refresh links.
        # Excel still uses the saved print areas, scaling and page setup.
        try:
            excel.Calculation = -4135  # xlCalculationManual
            excel.CalculateBeforeSave = False
            excel.AskToUpdateLinks = False
            excel.DisplayStatusBar = False
        except Exception:
            pass
        try:
            excel.AutomationSecurity = 3  # msoAutomationSecurityForceDisable
        except Exception:
            pass
        workbook = excel.Workbooks.Open(
            str(source), UpdateLinks=0, ReadOnly=True,
            IgnoreReadOnlyRecommended=True, AddToMru=False,
        )
        if not workbook.ReadOnly:
            raise RuntimeError("Excel did not open the source workbook read-only.")

        # Validate only requested sheets. Enumerating every worksheet via COM
        # adds avoidable round trips in large templates with many hidden sheets.
        missing = []
        for name in names:
            try:
                actual_name = str(workbook.Worksheets(name).Name)
            except Exception:
                missing.append(name)
                continue
            if actual_name != name:
                missing.append(name)
        if missing:
            raise ValueError("Selected form sheet(s) no longer exist: " + ", ".join(missing))

        # Excel's multi-sheet export requires the selected sheet group to be
        # active. Pass a scalar for one sheet and a tuple for a group.
        selection = names[0] if len(names) == 1 else tuple(names)
        workbook.Worksheets(selection).Select()
        workbook.ActiveSheet.ExportAsFixedFormat(
            Type=0,
            Filename=str(temporary),
            Quality=0,
            IncludeDocProperties=True,
            IgnorePrintAreas=False,
            OpenAfterPublish=False,
        )
        if not temporary.is_file() or temporary.stat().st_size < 100:
            raise RuntimeError(
                "Excel returned without creating a usable PDF. Check the selected "
                "sheets' print settings and that the Windows account can write to "
                "the chosen output folder."
            )
        with temporary.open("rb") as pdf_file:
            if pdf_file.read(5) != b"%PDF-":
                raise RuntimeError("Excel created a file, but it is not a valid PDF.")
        # Do not destroy a previous export unless the replacement is complete.
        os.replace(temporary, target)
        return target
    except (ValueError, FileNotFoundError):
        raise
    except Exception as exc:
        hresult = getattr(exc, "hresult", None)
        code = f" (Excel error 0x{hresult & 0xFFFFFFFF:08X})" if isinstance(hresult, int) else ""
        raise RuntimeError(
            "Microsoft Excel could not export the selected form sheet(s)" + code +
            ". AOF Desk kept the source workbook unchanged and did not publish a "
            "partial PDF. Check that Excel is installed, the workbook is not "
            "password-protected or blocked, the selected sheets have valid print "
            "areas, and the destination folder is writable. Technical detail: " +
            str(exc)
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
        temporary.unlink(missing_ok=True)
