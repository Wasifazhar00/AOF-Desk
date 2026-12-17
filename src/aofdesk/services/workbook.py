"""Safe workbook inspection, backups, and explicit selective updates."""
from pathlib import Path
from openpyxl import load_workbook
from .backup import backup_file


def inspect_workbook(path: str | Path) -> dict:
    wb = load_workbook(path, data_only=False, read_only=False)
    try:
        return {"sheet_names": list(wb.sheetnames), "sheets": [
            {"name": ws.title, "rows": ws.max_row, "columns": ws.max_column,
             "state": ws.sheet_state, "merged_ranges": len(ws.merged_cells.ranges)}
            for ws in wb.worksheets]}
    finally:
        wb.close()


def save_cell_updates(source: str | Path, destination: str | Path,
                      updates: list[dict], backup_dir: str | Path | None = None) -> Path:
    source, destination = Path(source), Path(destination)
    if source.resolve() == destination.resolve():
        raise ValueError("Output must be a new file; source workbook is read-only.")
    if not source.is_file():
        raise FileNotFoundError(source)
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Preserve both the source and any existing destination before writing.
    backup = backup_file(source, backup_dir)
    if destination.exists():
        backup_file(destination, backup_dir)
    wb = load_workbook(source, keep_vba=source.suffix.lower() == ".xlsm")
    try:
        for item in updates:
            decision = item.get("decision")
            if decision == "keep":
                continue
            if decision == "clear":
                value = None
            elif decision == "update":
                value = item.get("value")
                if value in (None, ""):
                    raise ValueError("Empty update rejected; choose Clear explicitly.")
            else:
                raise ValueError(f"Unknown decision: {decision}")
            sheet, cell = item.get("sheet"), item.get("cell")
            if sheet not in wb.sheetnames or not cell:
                raise ValueError("Update target sheet or cell is invalid.")
            wb[sheet][cell] = value
        # openpyxl preserves formulas but does not calculate them. Mark the
        # workbook for a full Excel recalculation so linked form sheets refresh
        # from the updated Data master sheet when the output is opened.
        if getattr(wb, "calculation", None) is not None:
            wb.calculation.calcMode = "auto"
            wb.calculation.fullCalcOnLoad = True
            wb.calculation.forceFullCalc = True
        wb.save(destination)
    finally:
        wb.close()
    return backup
