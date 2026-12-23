"""Native Excel workbook editing to preserve shapes, drawings and print setup."""
from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

from .backup import backup_file
from .excel_safety import (
    excel_com_literal_value, normalize_single_cell_address,
    validate_unique_update_destinations,
)


class ExcelAutomationUnavailable(RuntimeError):
    """Microsoft Excel COM automation is unavailable on this computer."""


def save_cell_updates_with_excel(source: str | Path, destination: str | Path,
                                 updates: list[dict], backup_dir: str | Path | None = None,
                                 backup_reference: str | Path | None = None) -> Path:
    """Copy a workbook and apply approved cell changes through Microsoft Excel.

    Excel edits the copy in place, preserving workbook-native objects and VBA
    that a third-party spreadsheet writer may not fully round-trip.
    """
    source_path = Path(source).expanduser().resolve()
    target = Path(destination).expanduser().resolve()
    if source_path == target:
        raise ValueError("Output must be a new file; the source workbook is read-only.")
    if not source_path.is_file():
        raise FileNotFoundError(source_path)
    if source_path.suffix.casefold() not in (".xlsx", ".xlsm"):
        raise ValueError("Choose an .xlsx or .xlsm workbook.")
    if target.suffix.casefold() != source_path.suffix.casefold():
        raise ValueError("The output workbook must keep the same file extension as its source.")
    if not updates:
        raise ValueError("There are no approved changes to save.")
    validate_unique_update_destinations(updates)

    try:
        import win32com.client
    except ImportError as exc:
        raise ExcelAutomationUnavailable(
            "Microsoft Excel automation is not available. Install Microsoft Excel to preserve "
            "all workbook-native objects, or choose the clearly warned compatibility save."
        ) from exc

    try:
        excel = win32com.client.DispatchEx("Excel.Application")
    except Exception as exc:
        raise ExcelAutomationUnavailable(
            "Microsoft Excel could not be started for native workbook editing. "
            "Install or repair Excel, or choose the clearly warned compatibility save. Details: "
            + str(exc)
        ) from exc

    workbook = None
    temporary = None
    source_backup = None
    saved = False
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        source_backup = backup_file(backup_reference or source_path, backup_dir)
        temp_handle = tempfile.NamedTemporaryFile(
            prefix=target.stem + "_AOFDesk_",
            suffix=target.suffix,
            dir=target.parent,
            delete=False,
        )
        temporary = Path(temp_handle.name)
        temp_handle.close()
        shutil.copy2(source_path, temporary)
        excel.Visible = False
        excel.DisplayAlerts = False
        excel.ScreenUpdating = False
        try:
            excel.AutomationSecurity = 3  # msoAutomationSecurityForceDisable
        except Exception:
            pass
        workbook = excel.Workbooks.Open(
            str(temporary), UpdateLinks=0, ReadOnly=False,
            IgnoreReadOnlyRecommended=True, AddToMru=False,
        )
        if workbook.ReadOnly:
            raise RuntimeError("Excel opened the new output copy as read-only; close other Excel sessions and retry.")
        for item in updates:
            decision = str(item.get("decision") or "").casefold()
            sheet_name = str(item.get("sheet") or "Data")
            cell_address = normalize_single_cell_address(item.get("cell"))
            if sheet_name not in {
                str(workbook.Worksheets(index).Name)
                for index in range(1, workbook.Worksheets.Count + 1)
            }:
                raise ValueError("An approved update has an invalid worksheet or destination cell.")
            cell = workbook.Worksheets(sheet_name).Range(cell_address)
            if bool(getattr(cell, "HasFormula", False)):
                raise ValueError(
                    f"Destination {sheet_name}!{cell_address} contains a formula and cannot be overwritten."
                )
            if decision == "clear":
                cell.ClearContents()
                try:
                    cell.ClearComments()
                except Exception:
                    pass
            elif decision == "update":
                value = item.get("value")
                if value in (None, ""):
                    raise ValueError("Empty update rejected; choose Clear explicitly.")
                cell.Value = excel_com_literal_value(value)
                provenance = item.get("provenance") or {}
                if provenance:
                    details = [
                        f"Source PDF page: {provenance.get('page', 'unknown')}",
                        f"Source method: {provenance.get('method', 'unknown')}",
                        f"Source label: {provenance.get('label', '')}",
                        f"Source bounding box: {provenance.get('bbox', '')}",
                        f"Section: {provenance.get('section', '')}",
                        f"Holder: {provenance.get('holder_index', 1)}",
                        f"Occurrence: {provenance.get('occurrence_role', 'primary')}",
                    ]
                    try:
                        cell.ClearComments()
                    except Exception:
                        pass
                    cell.AddComment("\n".join(details))
            elif decision != "keep":
                raise ValueError("Unknown review decision: " + decision)
        workbook.ForceFullCalculation = True
        excel.CalculateFullRebuild()
        workbook.Save()
        workbook.Close(SaveChanges=False)
        workbook = None
        saved = True
        import zipfile
        with zipfile.ZipFile(temporary, "r") as package:
            bad_member = package.testzip()
            if bad_member:
                raise OSError(f"Excel output package is damaged at {bad_member}.")
        # Excel itself must be able to reopen the saved copy before publication.
        verify = excel.Workbooks.Open(
            str(temporary), UpdateLinks=0, ReadOnly=True,
            IgnoreReadOnlyRecommended=True, AddToMru=False,
        )
        try:
            sheet_names = {
                str(verify.Worksheets(index).Name)
                for index in range(1, verify.Worksheets.Count + 1)
            }
            if "Data" not in sheet_names:
                raise OSError("The saved workbook is missing its Data sheet.")
        finally:
            verify.Close(SaveChanges=False)
        if target.exists():
            backup_file(target, backup_dir)
        os.replace(temporary, target)
        return source_backup
    except (ValueError, FileNotFoundError, OSError):
        raise
    except Exception as exc:
        raise ExcelAutomationUnavailable(
            "Excel could not safely apply the approved changes to the new workbook copy. "
            "The original workbook remains unchanged. You can retry using the explicitly warned "
            "compatibility save. Technical cause: " + str(exc)
        ) from exc
    finally:
        if workbook is not None:
            try:
                workbook.Close(SaveChanges=saved)
            except Exception:
                pass
        if excel is not None:
            try:
                excel.Quit()
            except Exception:
                pass
        if temporary is not None and temporary.exists():
            try:
                temporary.unlink()
            except OSError:
                pass


_REVIEW_HEADERS = [
    "Data Field", "Destination Sheet", "Destination Cell", "PDF Label",
    "Extracted Value", "PDF Page", "Source", "Confidence", "Status",
    "Verified Correction", "Source bbox", "Extraction method", "Section",
    "Holder index", "Occurrence role", "Primary page",
]
_XL_UP = -4162


def _extraction_correction_key(sheet: str | None, cell: str | None) -> str:
    sheet_name = str(sheet or "Data").strip().casefold()
    cell_name = str(cell or "").strip().upper()
    return f"{sheet_name}!{cell_name}" if sheet_name and cell_name else ""


def _create_excel_application():
    try:
        import win32com.client
    except ImportError as exc:
        raise ExcelAutomationUnavailable(
            "Microsoft Excel automation is unavailable. Install Microsoft Excel, "
            "or choose the explicitly warned compatibility mode."
        ) from exc
    try:
        excel = win32com.client.DispatchEx("Excel.Application")
        excel.Visible = False
        excel.DisplayAlerts = False
        excel.ScreenUpdating = False
        try:
            excel.AutomationSecurity = 3
        except Exception:
            pass
        return excel
    except Exception as exc:
        raise ExcelAutomationUnavailable(
            "Microsoft Excel could not be started. Install or repair Excel, "
            "or choose the explicitly warned compatibility mode. Details: " + str(exc)
        ) from exc


def prepare_working_copy_with_excel(source: str | Path,
                                    working_dir: str | Path | None = None,
                                    progress_callback=None) -> Path:
    """Create the isolated copy and app-owned sheets through Excel itself."""
    source_path = Path(source).expanduser().resolve()
    if not source_path.is_file():
        raise FileNotFoundError(source_path)
    if source_path.suffix.casefold() not in (".xlsx", ".xlsm"):
        raise ValueError("Choose an Excel .xlsx or .xlsm workbook.")
    folder = Path(working_dir).expanduser().resolve() if working_dir else source_path.parent
    folder.mkdir(parents=True, exist_ok=True)
    from datetime import datetime
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    target = folder / f"{source_path.stem}_AOF-Desk_Working_{stamp}{source_path.suffix}"
    handle = tempfile.NamedTemporaryFile(
        prefix=target.stem + "_", suffix=target.suffix, dir=folder, delete=False
    )
    temporary = Path(handle.name)
    handle.close()
    excel = None
    workbook = None
    saved = False
    try:
        def report(stage, percent, message):
            if progress_callback:
                progress_callback(stage, max(0, min(100, int(percent))), message)

        report("Starting Excel", 5, "Starting an isolated Excel session…")
        excel = _create_excel_application()
        # Opening a workbook must not trigger a full dependency rebuild. This
        # setup operation only adds the review sheet; no customer values change.
        # Manual calculation prevents large formula-heavy templates from
        # recalculating while they are being copied and prepared.
        try:
            excel.Calculation = -4135  # xlCalculationManual
            excel.EnableEvents = False
            excel.AskToUpdateLinks = False
        except Exception:
            pass

        report("Copying workbook", 12, "Copying the original into the protected working area…")
        shutil.copy2(source_path, temporary)
        report("Opening workbook", 30, "Opening the isolated copy in Excel…")
        workbook = excel.Workbooks.Open(
            str(temporary), UpdateLinks=0, ReadOnly=False,
            IgnoreReadOnlyRecommended=True, AddToMru=False,
        )
        report("Reading sheets", 62, "Checking worksheet names and required helper sheets…")
        if workbook.ReadOnly:
            raise RuntimeError("Excel opened the isolated workbook copy as read-only.")
        names = {
            str(workbook.Worksheets(index).Name)
            for index in range(1, workbook.Worksheets.Count + 1)
        }
        if "Data" not in names:
            data_ws = workbook.Worksheets.Add(Before=workbook.Worksheets(1))
            data_ws.Name = "Data"
            data_ws.Range("A1:A3").Value = (
                ("AOF Desk created this blank Data sheet because the selected workbook had no Data master sheet.",),
                ("Setup required: add each required English field label immediately left of its destination value cell.",),
                ("Supported label/value pairs: D/E, G/H, and J/K. Existing form sheets are not used to invent the required field list.",),
            )
            data_ws.Columns("A").ColumnWidth = 110
            data_ws.Range("A1:A3").WrapText = True
        names = {
            str(workbook.Worksheets(index).Name)
            for index in range(1, workbook.Worksheets.Count + 1)
        }
        if "AOF_Extraction" not in names:
            review_ws = workbook.Worksheets.Add(
                After=workbook.Worksheets(workbook.Worksheets.Count)
            )
            review_ws.Name = "AOF_Extraction"
            review_ws.Range("A1:P1").Value = (tuple(_REVIEW_HEADERS),)
            review_ws.Range("A1:P1").Font.Bold = True
            review_ws.Range("A1:P1").AutoFilter()
            for column, width in {
                "A": 28, "B": 20, "C": 18, "D": 28, "E": 36,
                "F": 12, "G": 20, "H": 14, "I": 18, "J": 36,
                "K": 30, "L": 18, "M": 24, "N": 14, "O": 18, "P": 14,
            }.items():
                review_ws.Columns(column).ColumnWidth = width
        else:
            review_ws = workbook.Worksheets("AOF_Extraction")
            actual = tuple(review_ws.Range("A1:P1").Value[0])
            if actual != tuple(_REVIEW_HEADERS):
                raise ValueError(
                    "A sheet named AOF_Extraction already exists with a different layout. "
                    "Rename it in the working copy; AOF Desk will not overwrite it."
                )
        # Import only adds helper metadata; it does not change customer values.
        # Avoid a full dependency rebuild across every form sheet here. Excel
        # will calculate normally when the user opens the working copy.
        report("Saving working copy", 88, "Saving the prepared workbook…")
        workbook.Save()
        workbook.Close(SaveChanges=False)
        workbook = None
        saved = True
        os.replace(temporary, target)
        report("Finishing import", 100, "Working copy is ready.")
        return target
    except (ValueError, FileNotFoundError):
        raise
    except Exception as exc:
        raise ExcelAutomationUnavailable(
            "Microsoft Excel could not prepare the isolated working copy. This can happen when "
            "Excel COM automation is unavailable or misconfigured even when the workbook is not "
            "open elsewhere. You can continue with the explicitly warned compatibility mode. "
            "The source workbook remains unchanged. Technical cause: " + str(exc)
        ) from exc
    finally:
        if workbook is not None:
            try:
                workbook.Close(SaveChanges=saved)
            except Exception:
                pass
        try:
            excel.Quit()
        except Exception:
            pass
        if temporary.exists():
            try:
                temporary.unlink()
            except OSError:
                pass


def write_extraction_candidates_with_excel(path: str | Path,
                                           candidates: list[dict]) -> Path:
    """Refresh AOF_Extraction through Excel, retaining its styles and corrections."""
    target = Path(path).expanduser().resolve()
    if not target.is_file():
        raise FileNotFoundError(target)
    excel = _create_excel_application()
    workbook = None
    saved = False
    try:
        workbook = excel.Workbooks.Open(
            str(target), UpdateLinks=0, ReadOnly=False,
            IgnoreReadOnlyRecommended=True, AddToMru=False,
        )
        if workbook.ReadOnly:
            raise RuntimeError("Excel opened the working workbook as read-only.")
        names = {
            str(workbook.Worksheets(index).Name)
            for index in range(1, workbook.Worksheets.Count + 1)
        }
        if "AOF_Extraction" not in names:
            # The initial workbook import is intentionally copy-only and does
            # not start Excel. Create this optional review mirror lazily, only
            # when extraction actually has evidence to write.
            ws = workbook.Worksheets.Add(
                After=workbook.Worksheets(workbook.Worksheets.Count)
            )
            ws.Name = "AOF_Extraction"
            ws.Range("A1:P1").Value = (tuple(_REVIEW_HEADERS),)
            ws.Range("A1:P1").Font.Bold = True
            ws.Range("A1:P1").AutoFilter()
            for column, width in {
                "A": 28, "B": 20, "C": 18, "D": 28, "E": 36,
                "F": 12, "G": 20, "H": 14, "I": 18, "J": 36,
                "K": 30, "L": 18, "M": 24, "N": 14, "O": 18, "P": 14,
            }.items():
                ws.Columns(column).ColumnWidth = width
        else:
            ws = workbook.Worksheets("AOF_Extraction")
        actual = tuple(ws.Range("A1:P1").Value[0])
        if actual != tuple(_REVIEW_HEADERS):
            raise ValueError("The AOF_Extraction sheet has a different layout; it will not be overwritten.")
        last_row = int(ws.Cells(ws.Rows.Count, 3).End(_XL_UP).Row)
        corrections = {}
        for row in range(2, last_row + 1):
            sheet_name = str(ws.Cells(row, 2).Value or "Data").strip()
            cell = str(ws.Cells(row, 3).Value or "").strip().upper()
            correction = str(ws.Cells(row, 10).Value or "").strip()
            if cell and correction:
                key = _extraction_correction_key(sheet_name, cell)
                if key in corrections and corrections[key] != correction:
                    raise ValueError(f"Conflicting verified corrections exist for {key}; resolve them in AOF_Extraction.")
                corrections[key] = correction
        if last_row > 1:
            review_range = ws.Range(f"A2:P{last_row}")
            # Excel comments/notes survive ClearContents and would otherwise
            # describe a different candidate after the review rows are replaced.
            clear_comments = getattr(review_range, "ClearComments", None)
            if callable(clear_comments):
                clear_comments()
            review_range.ClearContents()

        rows = []
        for item in candidates:
            if item.get("review_only"):
                status = "Review only - no Data destination"
            elif item.get("validation_error"):
                status = "Rejected - verify field match"
            elif item.get("not_found"):
                status = "Not found"
            elif item.get("ambiguous"):
                status = "Ambiguous - review"
            elif item.get("suspicious_value"):
                status = "Suspicious - review"
            else:
                status = "Needs review"
            target_cell = str(item.get("target_cell", "")).strip().upper()
            row_values = (
                item.get("field", ""), item.get("target_sheet", "Data"),
                item.get("target_cell", ""), item.get("source_label", ""),
                item.get("value", ""), item.get("page", ""),
                item.get("source", ""), item.get("confidence", ""), status,
                corrections.get(
                    _extraction_correction_key(item.get("target_sheet") or "Data", target_cell), ""
                ),
                str(item.get("source_bbox") or item.get("row_bbox") or ""),
                item.get("source_method") or item.get("source", ""),
                item.get("section", "Unassigned"),
                item.get("holder_index", 1),
                item.get("occurrence_role", "primary"),
                item.get("primary_page", item.get("page", "")),
            )
            rows.append(tuple(excel_com_literal_value(value) for value in row_values))
        if rows:
            ws.Range(f"A2:P{len(rows) + 1}").Value = tuple(rows)
        workbook.ForceFullCalculation = True
        workbook.Save()
        workbook.Close(SaveChanges=False)
        workbook = None
        saved = True
        return target
    except (ValueError, FileNotFoundError):
        raise
    except Exception as exc:
        raise ExcelAutomationUnavailable(
            "Excel could not update the app-owned extraction review sheet. "
            "The original source workbook remains unchanged. AOF Desk can offer a compatibility "
            "write if you accept the possible loss of complex workbook objects. Technical cause: "
            + str(exc)
        ) from exc
    finally:
        if workbook is not None:
            try:
                workbook.Close(SaveChanges=saved)
            except Exception:
                pass
        try:
            excel.Quit()
        except Exception:
            pass


def clear_customer_values_with_excel(path: str | Path, cells: list[str]) -> Path:
    """Clear only Data destination cells in an app-owned working copy."""
    target = Path(path).expanduser().resolve()
    if not target.is_file():
        raise FileNotFoundError(target)
    unique_cells = list(dict.fromkeys(normalize_single_cell_address(cell) for cell in cells))
    excel = _create_excel_application()
    workbook = None
    try:
        workbook = excel.Workbooks.Open(
            str(target), UpdateLinks=0, ReadOnly=False,
            IgnoreReadOnlyRecommended=True, AddToMru=False,
        )
        if workbook.ReadOnly:
            raise RuntimeError("Excel opened the working copy as read-only.")
        names = {
            str(workbook.Worksheets(index).Name)
            for index in range(1, workbook.Worksheets.Count + 1)
        }
        if "Data" not in names:
            raise ValueError("The Data master sheet is missing; customer reset was not performed.")
        ws = workbook.Worksheets("Data")
        for address in unique_cells:
            cell = ws.Range(address)
            if bool(cell.HasFormula):
                raise ValueError(f"Data destination {address} contains a formula and cannot be reset as a customer value.")
        for address in unique_cells:
            ws.Range(address).ClearContents()
        workbook.ForceFullCalculation = True
        excel.CalculateFullRebuild()
        workbook.Save()
        workbook.Close(SaveChanges=False)
        workbook = None
        return target
    finally:
        if workbook is not None:
            try:
                workbook.Close(SaveChanges=False)
            except Exception:
                pass
        try:
            excel.Quit()
        except Exception:
            pass
