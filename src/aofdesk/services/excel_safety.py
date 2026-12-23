"""Safe literal values for workbook cells populated from untrusted PDF text."""

from __future__ import annotations

import re

from openpyxl.utils.cell import column_index_from_string


_FORMULA_PREFIXES = ("=", "+", "-", "@")


def is_formula_like_text(value: object) -> bool:
    """Detect spreadsheet formula-injection prefixes after leading whitespace."""
    if not isinstance(value, str):
        return False
    stripped = value.lstrip().lstrip("\ufeff").lstrip()
    return bool(stripped and stripped[0] in _FORMULA_PREFIXES)


def set_openpyxl_literal_value(cell, value: object) -> None:
    """Write extracted text as text, never as an executable Excel formula."""
    cell.value = value
    if isinstance(value, str):
        # openpyxl otherwise treats strings beginning with '=' as formulas.
        cell.data_type = "s"


def excel_com_literal_value(value: object) -> object:
    """Prefix formula-like strings with Excel's text marker for COM assignment."""
    if is_formula_like_text(value):
        return "'" + value
    return value


def csv_safe_value(value: object) -> object:
    """Prevent spreadsheet formula execution when a CSV is opened in Excel."""
    if is_formula_like_text(value):
        return "'" + value
    return value


def normalize_single_cell_address(value: object) -> str:
    """Accept one bounded A1 cell only; reject ranges, names and malformed targets."""
    address = str(value or "").strip().replace("$", "").upper()
    match = re.fullmatch(r"([A-Z]{1,3})([1-9][0-9]{0,6})", address)
    if not match:
        raise ValueError(f"Invalid single-cell destination: {value!r}")
    column, row_text = match.groups()
    row = int(row_text)
    column_number = column_index_from_string(column)
    if column_number > 16384 or row > 1048576:
        raise ValueError(f"Destination is outside the Excel worksheet: {value!r}")
    return f"{column}{row}"


def validate_unique_update_destinations(updates: list[dict]) -> None:
    """Reject duplicate approved writes to the same sheet and cell."""
    seen = set()
    for item in updates:
        sheet = str(item.get("sheet") or "Data").strip().casefold()
        if sheet != "data":
            raise ValueError(
                "AOF extraction may update only the Data master worksheet; form and source sheets are read-only."
            )
        cell = normalize_single_cell_address(item.get("cell"))
        key = (sheet, cell)
        if key in seen:
            raise ValueError(
                f"Multiple approved changes target {sheet}!{cell}; resolve the duplicate before saving."
            )
        seen.add(key)
