"""Render selected workbook sheets to printable HTML/PDF using their cell formatting.

This is a faithful cell-content preview, not a promise of pixel-identical Excel pagination.
The original workbook remains untouched.
"""
from __future__ import annotations

from html import escape
from pathlib import Path
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter


def _color(color) -> str | None:
    if not color:
        return None
    try:
        if color.type == "rgb" and color.rgb:
            value = str(color.rgb)[-6:]
            if len(value) == 6:
                return "#" + value
        if color.type == "indexed" and color.indexed in (0, 1):
            return "#000000" if color.indexed == 0 else "#FFFFFF"
    except (AttributeError, TypeError, ValueError):
        pass
    return None


def workbook_sheets_html(path: str | Path, sheet_names: list[str]) -> str:
    wb = load_workbook(path, data_only=False, read_only=False)
    try:
        parts = ["""<!doctype html><html><head><meta charset="utf-8"><style>
        body{font-family:Arial,sans-serif;color:#172033;background:#fff}
        .sheet{page-break-after:always;margin:12px}
        h2{font-size:16px;color:#243b63;border-bottom:1px solid #ccd5e3;padding-bottom:6px}
        table{border-collapse:collapse;table-layout:auto;width:100%;font-size:9pt}
        td{border:1px solid #9aa5b5;padding:4px;vertical-align:top;white-space:pre-wrap}
        @media screen{.sheet{margin:18px auto;max-width:1100px;box-shadow:0 1px 8px #ccd2dc;padding:16px}}
        </style></head><body>"""]
        for name in sheet_names:
            if name not in wb.sheetnames:
                continue
            ws = wb[name]
            parts.append(f'<section class="sheet"><h2>{escape(name)}</h2><table>')
            max_row, max_col = ws.max_row, ws.max_column
            for row in range(1, max_row + 1):
                parts.append("<tr>")
                for col in range(1, max_col + 1):
                    cell = ws.cell(row, col)
                    if any(cell.coordinate in merged for merged in ws.merged_cells.ranges
                           if cell.coordinate != merged.start_cell.coordinate):
                        continue
                    value = "" if cell.value is None else str(cell.value)
                    styles = []
                    fill = _color(cell.fill.fgColor) if cell.fill and cell.fill.fill_type else None
                    font_color = _color(cell.font.color) if cell.font else None
                    if fill: styles.append(f"background-color:{fill}")
                    if font_color: styles.append(f"color:{font_color}")
                    if cell.font and cell.font.bold: styles.append("font-weight:bold")
                    if cell.font and cell.font.italic: styles.append("font-style:italic")
                    if cell.alignment and cell.alignment.horizontal:
                        styles.append(f"text-align:{cell.alignment.horizontal}")
                    if cell.number_format and cell.number_format not in ("General", "@"):
                        styles.append("white-space:pre-wrap")
                    width = ws.column_dimensions[get_column_letter(col)].width
                    if width: styles.append(f"min-width:{max(30, int(width*6))}px")
                    style = f' style="{";".join(styles)}"' if styles else ""
                    parts.append(f"<td{style}>{escape(value)}</td>")
                parts.append("</tr>")
            parts.append("</table></section>")
        parts.append("</body></html>")
        return "".join(parts)
    finally:
        wb.close()
