"""Safe workbook inspection and explicit selective updates."""
from pathlib import Path
from openpyxl import load_workbook

def inspect_workbook(path: str | Path) -> dict:
    wb = load_workbook(path, data_only=False, read_only=False)
    try:
        return {"sheet_names": list(wb.sheetnames), "sheets": [{"name": ws.title, "rows": ws.max_row, "columns": ws.max_column, "state": ws.sheet_state, "merged_ranges": len(ws.merged_cells.ranges)} for ws in wb.worksheets]}
    finally:
        wb.close()

def save_cell_updates(source: str | Path, destination: str | Path, updates: list[dict]) -> None:
    source, destination = Path(source), Path(destination)
    if source.resolve() == destination.resolve():
        raise ValueError("Output must be a new file; source workbook is read-only.")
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
            wb[item["sheet"]][item["cell"]] = value
        wb.save(destination)
    finally:
        wb.close()
