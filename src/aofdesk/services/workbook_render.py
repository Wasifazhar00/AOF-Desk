"""Render selected workbook sheets to printable HTML/PDF using their cell formatting.

This uses print areas, merged cells, dimensions and basic styles. It is not a full
Excel rendering engine; complex floating objects and exact pagination may differ.
"""
from __future__ import annotations

from datetime import date, datetime
from html import escape
from pathlib import Path
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from openpyxl.utils.cell import range_boundaries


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


def _contains_urdu(value: str) -> bool:
    return any(
        "\u0600" <= char <= "\u06ff"
        or "\u0750" <= char <= "\u077f"
        or "\ufb50" <= char <= "\ufdff"
        or "\ufe70" <= char <= "\ufeff"
        for char in str(value or "")
    )


def _cell_text(cell) -> str:
    value = cell.value
    if value is None:
        return ""
    if isinstance(value, (datetime, date)):
        fmt = str(cell.number_format or "")
        if "h" in fmt.lower():
            return value.strftime("%d-%m-%Y %H:%M")
        return value.strftime("%d-%m-%Y")
    return str(value)


def workbook_sheets_html(path: str | Path, sheet_names: list[str]) -> str:
    wb = load_workbook(path, data_only=False, read_only=False)
    values_wb = load_workbook(path, data_only=True, read_only=False)
    try:
        parts = ["""<!doctype html><html><head><meta charset="utf-8"><style>
        body{font-family:Arial,sans-serif;color:#172033;background:#fff}
        .sheet{page-break-after:always;break-after:page;margin:12px}
        h2{font-size:16px;color:#243b63;border-bottom:1px solid #ccd5e3;padding-bottom:6px}
        table{border-collapse:collapse;table-layout:auto;width:100%;font-size:9pt}
        td{border:1px solid #9aa5b5;padding:4px;vertical-align:top;white-space:pre-wrap;overflow-wrap:anywhere}
        @page{size:A4 landscape;margin:8mm}
        @media screen{.sheet{margin:18px auto;max-width:1100px;box-shadow:0 1px 8px #ccd2dc;padding:16px}}
        </style></head><body>"""]
        for name in sheet_names:
            if name not in wb.sheetnames:
                continue
            ws = wb[name]
            value_ws = values_wb[name]
            area = str(ws.print_area or "").split(",")[0]
            if "!" in area:
                area = area.split("!", 1)[1]
            area = area.replace("$", "").strip()
            bounds = range_boundaries(area) if area else None
            if bounds and all(bounds):
                min_col, min_row, max_col, max_row = bounds
            else:
                min_col, min_row, max_col, max_row = 1, 1, ws.max_column, ws.max_row
            merged_lookup = {}
            merged_skip = set()
            for merged in ws.merged_cells.ranges:
                if (merged.min_col >= min_col and merged.max_col <= max_col
                        and merged.min_row >= min_row and merged.max_row <= max_row):
                    merged_lookup[(merged.min_row, merged.min_col)] = (
                        merged.max_col - merged.min_col + 1,
                        merged.max_row - merged.min_row + 1,
                    )
                    for rr in range(merged.min_row, merged.max_row + 1):
                        for cc in range(merged.min_col, merged.max_col + 1):
                            if (rr, cc) != (merged.min_row, merged.min_col):
                                merged_skip.add((rr, cc))
            parts.append(f'<section class="sheet"><h2>{escape(name)}</h2><table>')
            for row in range(min_row, max_row + 1):
                height = ws.row_dimensions[row].height
                tr_style = f' style="height:{height}pt"' if height else ""
                parts.append(f"<tr{tr_style}>")
                for col in range(min_col, max_col + 1):
                    if (row, col) in merged_skip:
                        continue
                    cell = ws.cell(row, col)
                    value_cell = value_ws.cell(row, col)
                    value = _cell_text(value_cell)
                    # Formula cells are the dynamic values pulled from Data.
                    # Keep static bilingual form labels untouched, but never
                    # render an Urdu-script customer value into an output form.
                    if cell.data_type == "f" and _contains_urdu(value):
                        value = ""
                    styles = []
                    fill = _color(cell.fill.fgColor) if cell.fill and cell.fill.fill_type else None
                    font_color = _color(cell.font.color) if cell.font else None
                    if fill:
                        styles.append(f"background-color:{fill}")
                    if font_color:
                        styles.append(f"color:{font_color}")
                    if cell.font and cell.font.bold:
                        styles.append("font-weight:bold")
                    if cell.font and cell.font.italic:
                        styles.append("font-style:italic")
                    if cell.font and cell.font.sz:
                        styles.append(f"font-size:{cell.font.sz}pt")
                    if cell.alignment and cell.alignment.horizontal:
                        styles.append(f"text-align:{cell.alignment.horizontal}")
                    if cell.alignment and cell.alignment.vertical:
                        styles.append(f"vertical-align:{cell.alignment.vertical}")
                    if cell.alignment and cell.alignment.wrap_text:
                        styles.append("white-space:pre-wrap")
                    width = ws.column_dimensions[get_column_letter(col)].width
                    if width:
                        styles.append(f"min-width:{max(24, int(width*6))}px")
                    border = cell.border
                    for side_name in ("left", "right", "top", "bottom"):
                        side = getattr(border, side_name)
                        border_color = _color(side.color)
                        if side.style and border_color:
                            styles.append(f"border-{side_name}:1px solid {border_color}")
                    style = f' style="{";".join(styles)}"' if styles else ""
                    colspan, rowspan = merged_lookup.get((row, col), (1, 1))
                    span = (f' colspan="{colspan}"' if colspan > 1 else "")
                    span += (f' rowspan="{rowspan}"' if rowspan > 1 else "")
                    parts.append(f"<td{span}{style}>{escape(value)}</td>")
                parts.append("</tr>")
            parts.append("</table></section>")
        parts.append("</body></html>")
        return "".join(parts)
    finally:
        wb.close()
        values_wb.close()
