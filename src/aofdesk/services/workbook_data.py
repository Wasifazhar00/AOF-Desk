"""Read label/value pairs from the Data sheet without changing the workbook."""
from __future__ import annotations

from pathlib import Path
from openpyxl import load_workbook


def read_master_data(path: str | Path, sheet_name: str = "Data") -> dict[str, str]:
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        if sheet_name not in wb.sheetnames:
            raise ValueError(f"Workbook has no '{sheet_name}' sheet.")
        ws = wb[sheet_name]
        values: dict[str, str] = {}
        # Existing workbook stores independent label/value pairs across columns.
        for row in ws.iter_rows():
            for col in range(0, len(row) - 1, 2):
                label = row[col].value
                value = row[col + 1].value
                if label is None or str(label).strip() == "":
                    continue
                key = str(label).strip()
                if value is not None and str(value).strip() != "":
                    values[key] = str(value).strip()
        return values
    finally:
        wb.close()
