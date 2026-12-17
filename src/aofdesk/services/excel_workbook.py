"""Native Excel workbook editing to preserve shapes, drawings and print setup."""
from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

from .backup import backup_file


class ExcelAutomationUnavailable(RuntimeError):
    """Microsoft Excel COM automation is unavailable on this computer."""


def save_cell_updates_with_excel(source: str | Path, destination: str | Path,
                                 updates: list[dict]) -> Path:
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

    target.parent.mkdir(parents=True, exist_ok=True)
    source_backup = backup_file(source_path)
    temp_handle = tempfile.NamedTemporaryFile(
        prefix=target.stem + "_AOFDesk_",
        suffix=target.suffix,
        dir=target.parent,
        delete=False,
    )
    temporary = Path(temp_handle.name)
    temp_handle.close()

    workbook = None
    saved = False
    try:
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
            cell_address = str(item.get("cell") or "").strip().upper()
            if not cell_address or sheet_name not in {
                str(workbook.Worksheets(index).Name)
                for index in range(1, workbook.Worksheets.Count + 1)
            }:
                raise ValueError("An approved update has an invalid worksheet or destination cell.")
            cell = workbook.Worksheets(sheet_name).Range(cell_address)
            if decision == "clear":
                cell.ClearContents()
            elif decision == "update":
                value = item.get("value")
                if value in (None, ""):
                    raise ValueError("Empty update rejected; choose Clear explicitly.")
                cell.Value = value
            elif decision != "keep":
                raise ValueError("Unknown review decision: " + decision)
        workbook.ForceFullCalculation = True
        excel.CalculateFullRebuild()
        workbook.Save()
        workbook.Close(SaveChanges=False)
        workbook = None
        saved = True
        if target.exists():
            backup_file(target)
        os.replace(temporary, target)
        return source_backup
    except Exception as exc:
        raise RuntimeError(
            "Excel could not safely apply the approved changes to the new workbook copy. "
            "The original workbook remains unchanged. Details: " + str(exc)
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
