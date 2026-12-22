"""Native Excel PDF export that preserves worksheet print layouts.

Each requested worksheet is exported separately through Excel's own renderer.
PyMuPDF then concatenates those exact PDF pages in the requested order. This
avoids the fragile COM Sheets(array).Select() operation that fails on some
Excel installations and avoids changing the source workbook or print settings.
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

import fitz


def _validate_pdf(path: Path, sheet_name: str) -> None:
    if not path.is_file() or path.stat().st_size < 100:
        raise RuntimeError(
            f'Excel did not create a usable PDF for sheet "{sheet_name}". '
            "Check its print area and the Windows account's output permissions."
        )
    try:
        with fitz.open(path) as document:
            if document.page_count < 1:
                raise RuntimeError(f'Excel produced an empty PDF for "{sheet_name}".')
            # Force page-tree parsing now, before any output is published.
            for page in document:
                _ = page.rect
    except Exception as exc:
        raise RuntimeError(
            f'Excel produced an invalid PDF for sheet "{sheet_name}": {exc}'
        ) from exc


def _excel_error_detail(exc: Exception) -> str:
    """Retain both COM dispatch HRESULT and Excel's underlying error detail."""
    parts = [str(exc)]
    hresult = getattr(exc, "hresult", None)
    if isinstance(hresult, int):
        parts.append(f"COM HRESULT: {hresult} (0x{hresult & 0xFFFFFFFF:08X})")
    excepinfo = getattr(exc, "excepinfo", None)
    if isinstance(excepinfo, tuple):
        description = next((str(value) for value in excepinfo if isinstance(value, str) and value.strip()), "")
        if description and description not in parts:
            parts.append("Excel detail: " + description)
    return " | ".join(parts)


def export_sheets_to_pdf(workbook_path: str | Path, sheet_names: list[str],
                         destination: str | Path) -> Path:
    """Export selected sheets in order and merge their native Excel PDF pages.

    Excel's saved print areas, page setup, scaling, page breaks, headers/footers,
    merged cells, shapes and images remain authoritative. The source workbook
    is opened read-only, and the final PDF is atomically published only after
    every sheet export and the merged document pass validation.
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

    excel = None
    workbook = None
    try:
        with tempfile.TemporaryDirectory(
            prefix=f".{target.stem}.aofdesk-", dir=target.parent
        ) as temporary_dir:
            temp_dir = Path(temporary_dir)
            excel = win32com.client.DispatchEx("Excel.Application")
            excel.Visible = False
            excel.DisplayAlerts = False
            excel.ScreenUpdating = False
            excel.EnableEvents = False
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

            # Export each sheet individually. Never call Worksheets(tuple).Select():
            # that Sheets collection COM call is the source of the reported
            # 0x800A03EC / -2146826284 failure on some Excel builds.
            pdf_parts: list[Path] = []
            for index, name in enumerate(names, start=1):
                try:
                    worksheet = workbook.Worksheets(name)
                    actual_name = str(worksheet.Name)
                except Exception as exc:
                    raise ValueError(
                        f'Selected form sheet "{name}" no longer exists in the workbook.'
                    ) from exc
                if actual_name != name:
                    raise ValueError(
                        f'Selected form sheet "{name}" no longer exists in the workbook.'
                    )
                part = temp_dir / f"sheet-{index:03d}.pdf"
                try:
                    worksheet.ExportAsFixedFormat(
                        Type=0,
                        Filename=str(part),
                        Quality=0,
                        IncludeDocProperties=True,
                        IgnorePrintAreas=False,
                        OpenAfterPublish=False,
                    )
                    _validate_pdf(part, name)
                except Exception as exc:
                    raise RuntimeError(
                        f'Excel could not export sheet "{name}". Check its saved '
                        "print area, page setup and print settings. The source "
                        "workbook was not changed. Technical detail: " + _excel_error_detail(exc)
                    ) from exc
                pdf_parts.append(part)

            merged_path = temp_dir / "merged.pdf"
            merged = fitz.open()
            try:
                for part in pdf_parts:
                    with fitz.open(part) as document:
                        merged.insert_pdf(document)
                if merged.page_count < 1:
                    raise RuntimeError("The selected forms produced no PDF pages.")
                merged.save(merged_path, garbage=3, deflate=True)
            finally:
                merged.close()
            _validate_pdf(merged_path, "combined selected forms")

            # Stage the final file beside the destination for atomic replacement.
            staged = target.parent / f".{target.name}.{os.getpid()}.tmp"
            try:
                with merged_path.open("rb") as source_pdf, staged.open("wb") as output_pdf:
                    while chunk := source_pdf.read(1024 * 1024):
                        output_pdf.write(chunk)
                    output_pdf.flush()
                    os.fsync(output_pdf.fileno())
                _validate_pdf(staged, "combined selected forms")
                os.replace(staged, target)
            finally:
                staged.unlink(missing_ok=True)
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
            "password-protected or blocked, each selected sheet has a valid print "
            "area, and the destination folder is writable. Technical detail: " +
            _excel_error_detail(exc)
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
