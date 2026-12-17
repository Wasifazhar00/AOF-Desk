"""Create synthetic practice files without requiring a customer's workbook or PDF."""
from __future__ import annotations

import os
from pathlib import Path

import fitz
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.page import PageMargins


def practice_directory() -> Path:
    root = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    folder = root / "AOF-Desk" / "Practice"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def create_practice_files() -> tuple[Path, Path]:
    """Create a small, clearly synthetic workbook and searchable PDF."""
    folder = practice_directory()
    workbook_path = folder / "AOF-Desk-Practice.xlsx"
    pdf_path = folder / "AOF-Desk-Practice.pdf"

    wb = Workbook()
    data = wb.active
    data.title = "Data"
    label_fill = PatternFill("solid", fgColor="DCE6F1")
    value_fill = PatternFill("solid", fgColor="FFFFFF")
    border_side = Side(style="thin", color="7F8C9A")
    labels = [
        ("Account Holder Name", "Amina Sample"),
        ("Account Number", "001234567890"),
        ("CNIC Number", "35202-1234567-8"),
        ("Contact Number", "0300-1234567"),
    ]
    for row, (label, _sample_value) in enumerate(labels, start=4):
        label_cell = data.cell(row, 4, label)
        value_cell = data.cell(row, 5)
        label_cell.fill = label_fill
        label_cell.font = Font(bold=True)
        label_cell.alignment = Alignment(vertical="center", wrap_text=True)
        value_cell.fill = value_fill
        value_cell.border = Border(
            left=border_side, right=border_side, top=border_side, bottom=border_side
        )
        data.row_dimensions[row].height = 24
    data.column_dimensions["D"].width = 28
    data.column_dimensions["E"].width = 30
    data["A1"] = "SAMPLE PRACTICE WORKBOOK — SYNTHETIC DATA ONLY"
    data["A1"].font = Font(bold=True, color="C00000")
    form = wb.create_sheet("Practice Form")
    form["A1"] = "SAMPLE ACCOUNT OPENING FORM"
    form["A1"].font = Font(bold=True, size=16)
    for row, (label, _) in enumerate(labels, start=3):
        form.cell(row, 1, label)
        form.cell(row, 2, f"=Data!E{row + 1}")
        form.cell(row, 1).font = Font(bold=True)
        form.cell(row, 2).border = Border(
            left=border_side, right=border_side, top=border_side, bottom=border_side
        )
    form.column_dimensions["A"].width = 30
    form.column_dimensions["B"].width = 34
    form.sheet_view.showGridLines = False
    form.print_area = "A1:B8"
    form.page_setup.paperSize = form.PAPERSIZE_A4
    form.page_setup.orientation = "portrait"
    form.page_setup.fitToWidth = 1
    form.page_setup.fitToHeight = 1
    form.sheet_properties.pageSetUpPr.fitToPage = True
    form.page_margins = PageMargins(left=0.35, right=0.35, top=0.5, bottom=0.5)
    wb.calculation.fullCalcOnLoad = True
    wb.calculation.forceFullCalc = True
    wb.save(workbook_path)
    wb.close()

    document = fitz.open()
    page = document.new_page(width=595, height=842)
    page.insert_text((55, 55), "SAMPLE ACCOUNT OPENING FORM", fontsize=18)
    page.insert_text((55, 82), "TRAINING DOCUMENT — NOT A REAL CUSTOMER", fontsize=10)
    y = 145
    for label, value in labels:
        page.insert_text((55, y), f"{label}: {value}", fontsize=13)
        y += 48
    page.insert_text((55, y + 20), "Use this file to practise review and correction.", fontsize=10)
    document.save(pdf_path, garbage=4, deflate=True)
    document.close()
    return workbook_path, pdf_path
