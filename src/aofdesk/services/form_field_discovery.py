"""Discover direct Data-cell dependencies used by selected form sheets."""

import re
from pathlib import Path
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

_CELL_REF = re.compile(r"(?:'Data'|Data)!\$?([A-Z]{1,3})\$?(\d+)", re.IGNORECASE)
_RANGE_REF = re.compile(r"(?:'Data'|Data)!\$?([A-Z]{1,3})\$?(\d+):\$?([A-Z]{1,3})\$?(\d+)", re.IGNORECASE)


def _column_number(column: str) -> int:
    result = 0
    for char in column.upper():
        result = result * 26 + ord(char) - ord('A') + 1
    return result


def find_data_fields_used_by_sheets(workbook_path: str | Path, selected_sheets: list[str], schema: list[dict]) -> dict:
    """Return fields referenced by formulas. No direct links means use the full schema."""
    if not selected_sheets:
        raise ValueError("Select at least one form sheet before finding its fields.")
    keep_vba = Path(workbook_path).suffix.casefold() in {".xlsm", ".xltm"}
    wb = load_workbook(workbook_path, read_only=False, data_only=False, keep_vba=keep_vba)
    try:
        missing = [name for name in selected_sheets if name not in wb.sheetnames]
        if missing:
            raise ValueError("Selected form sheet(s) no longer exist: " + ", ".join(missing))
        targets: set[str] = set()
        formula_count = 0
        for sheet_name in selected_sheets:
            for row in wb[sheet_name].iter_rows():
                for cell in row:
                    formula = cell.value
                    if not isinstance(formula, str) or not formula.startswith('='):
                        continue
                    formula_count += 1
                    for match in _RANGE_REF.finditer(formula):
                        c1, r1, c2, r2 = match.groups()
                        min_col, max_col = sorted((_column_number(c1), _column_number(c2)))
                        min_row, max_row = sorted((int(r1), int(r2)))
                        if (max_col - min_col + 1) * (max_row - min_row + 1) <= 10000:
                            for row_index in range(min_row, max_row + 1):
                                for col_index in range(min_col, max_col + 1):
                                    targets.add(f'{get_column_letter(col_index)}{row_index}')
                    for match in _CELL_REF.finditer(formula):
                        targets.add(f'{match.group(1).upper()}{int(match.group(2))}')
        fields = []
        matched = set()
        for item in schema:
            target = str(item.get('target_cell', '')).replace('$', '').upper()
            if target and target in targets:
                fields.append(dict(item))
                matched.add(target)
        return {
            'selected_sheets': list(selected_sheets), 'fields': fields,
            'all_fields': len(schema), 'matched_fields': len(fields),
            'unmatched_data_references': sorted(targets - matched),
            'formula_count': formula_count, 'has_direct_links': bool(targets),
            'unresolved_reason': '' if targets else (
                'No direct Data cell formulas were found. This template may use named ranges, VBA, '
                'external links, or fixed values; keep the complete Data field list.'),
        }
    finally:
        wb.close()
