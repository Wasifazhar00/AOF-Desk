"""Safe literal values for workbook cells populated from untrusted PDF text."""

from __future__ import annotations


_FORMULA_PREFIXES = ("=", "+", "-", "@")


def is_formula_like_text(value: object) -> bool:
    """Detect spreadsheet formula-injection prefixes after leading whitespace."""
    if not isinstance(value, str):
        return False
    stripped = value.lstrip(" \t\r\n")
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
