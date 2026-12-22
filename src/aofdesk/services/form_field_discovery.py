"""Discover direct Data-cell dependencies used by selected form sheets."""

import re
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter


_CELL_REF = re.compile(r"(?:'Data'|Data)!\$?([A-Z]{1,3})\$?(\d+)", re.IGNORECASE)
_RANGE_REF = re.compile(
    r"(?:'Data'|Data)!\$?([A-Z]{1,3})\$?(\d+):\$?([A-Z]{1,3})\$?(\d+)",
    re.IGNORECASE,
)


def _column_number(column: str) -> int:
    result = 0
    for char in column.upper():
        result = result * 26 + ord(char) - ord("A") + 1
    return result


def find_data_fields_used_by_sheets(
    workbook_path: str | Path,
    selected_sheets: list[str],
    schema: list[dict],
) -> dict:
    """Return direct Data dependencies; retain the full schema if a range is too large."""
    if not selected_sheets:
        raise ValueError("Select at least one form sheet before finding its fields.")

    keep_vba = Path(workbook_path).suffix.casefold() in {".xlsm", ".xltm"}
    workbook = load_workbook(
        workbook_path, read_only=True, data_only=False, keep_vba=keep_vba
    )
    try:
        missing = [name for name in selected_sheets if name not in workbook.sheetnames]
        if missing:
            raise ValueError(
                "Selected form sheet(s) no longer exist: " + ", ".join(missing)
            )

        targets: set[str] = set()
        unresolved_ranges: list[str] = []
        formula_count = 0

        for sheet_name in selected_sheets:
            for row in workbook[sheet_name].iter_rows():
                for cell in row:
                    formula = cell.value
                    if not isinstance(formula, str) or not formula.startswith("="):
                        continue

                    formula_count += 1
                    ranges = list(_RANGE_REF.finditer(formula))
                    for match in ranges:
                        col1, row1, col2, row2 = match.groups()
                        min_col, max_col = sorted(
                            (_column_number(col1), _column_number(col2))
                        )
                        min_row, max_row = sorted((int(row1), int(row2)))
                        area = (max_col - min_col + 1) * (max_row - min_row + 1)
                        if area > 10_000:
                            unresolved_ranges.append(match.group(0))
                            continue

                        for row_index in range(min_row, max_row + 1):
                            for col_index in range(min_col, max_col + 1):
                                targets.add(
                                    f"{get_column_letter(col_index)}{row_index}"
                                )

                    # A range expression also contains a cell-shaped prefix.
                    # Do not count only its first cell as the full dependency.
                    for match in _CELL_REF.finditer(formula):
                        if any(
                            item.start() <= match.start() < item.end()
                            for item in ranges
                        ):
                            continue
                        targets.add(
                            f"{match.group(1).upper()}{int(match.group(2))}"
                        )

        fields = []
        matched = set()
        for item in schema:
            target = str(item.get("target_cell", "")).replace("$", "").upper()
            if target and target in targets:
                fields.append(dict(item))
                matched.add(target)

        full_schema_fallback = bool(unresolved_ranges)
        if full_schema_fallback:
            # Never silently narrow the Data schema from a truncated range scan.
            fields = [dict(item) for item in schema]
            matched = {
                str(item.get("target_cell", "")).replace("$", "").upper()
                for item in fields
                if item.get("target_cell")
            }

        if full_schema_fallback:
            unresolved_reason = (
                "A formula references a range larger than the safe expansion limit; "
                "the complete Data schema is retained."
            )
        elif targets:
            unresolved_reason = ""
        else:
            unresolved_reason = (
                "No direct Data cell formulas were found. This template may use named "
                "ranges, VBA, external links, or fixed values; keep the complete Data field list."
            )

        return {
            "selected_sheets": list(selected_sheets),
            "fields": fields,
            "all_fields": len(schema),
            "matched_fields": len(fields),
            "unmatched_data_references": sorted(targets - matched),
            "unresolved_ranges": sorted(set(unresolved_ranges)),
            "used_full_schema_fallback": full_schema_fallback,
            "formula_count": formula_count,
            "has_direct_links": bool(targets or unresolved_ranges),
            "unresolved_reason": unresolved_reason,
        }
    finally:
        workbook.close()
