from copy import copy

from openpyxl import Workbook
from aofdesk.services.workbook_render import workbook_sheets_html


def test_selected_sheet_render_includes_values_and_basic_formatting(tmp_path):
    path = tmp_path / "forms.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "AOF"
    ws["A1"] = "Customer Name"
    ws["B1"] = "Sample Person"
    font = copy(ws["A1"].font)
    font.bold = True
    ws["A1"].font = font
    wb.create_sheet("Data")["A1"] = "Private helper"
    wb.save(path)
    wb.close()

    html = workbook_sheets_html(path, ["AOF"])
    assert "Customer Name" in html
    assert "Sample Person" in html
    assert "Private helper" not in html
    assert "font-weight:bold" in html


def test_render_respects_print_area_and_merged_cells(tmp_path):
    path = tmp_path / "print-area.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Form"
    ws["A1"] = "Merged heading"
    ws.merge_cells("A1:B1")
    ws["A2"] = "Inside print area"
    ws["A8"] = "Outside print area"
    ws.print_area = "A1:B3"
    wb.save(path)
    wb.close()

    html = workbook_sheets_html(path, ["Form"])
    assert 'colspan="2"' in html
    assert "Inside print area" in html
    assert "Outside print area" not in html


def test_urdu_script_in_formula_output_is_suppressed_but_static_label_remains(tmp_path, monkeypatch):
    from aofdesk.services import workbook_render

    path = tmp_path / "language.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Form"
    ws["A1"] = "اردو لیبل / English Label"
    ws["B1"] = "=Data!B2"
    wb.save(path)
    wb.close()

    original_load = workbook_render.load_workbook

    def fake_load(filename, data_only=False, **kwargs):
        book = original_load(filename, data_only=data_only, **kwargs)
        if data_only:
            book["Form"]["B1"] = "محمد علی"
        return book

    monkeypatch.setattr(workbook_render, "load_workbook", fake_load)
    html = workbook_render.workbook_sheets_html(path, ["Form"])
    assert "اردو لیبل / English Label" in html
    assert "محمد علی" not in html


def test_extended_arabic_script_in_formula_output_is_suppressed(tmp_path, monkeypatch):
    from openpyxl import Workbook
    from aofdesk.services import workbook_render

    path = tmp_path / "extended-urdu.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Form"
    ws["A1"] = "English Label"
    ws["B1"] = "=Data!B2"
    wb.save(path)
    wb.close()

    original_load = workbook_render.load_workbook

    def fake_load(filename, data_only=False, **kwargs):
        book = original_load(filename, data_only=data_only, **kwargs)
        if data_only:
            book["Form"]["B1"] = chr(0x0750)
        return book

    monkeypatch.setattr(workbook_render, "load_workbook", fake_load)
    html = workbook_render.workbook_sheets_html(path, ["Form"])
    assert "English Label" in html
    assert chr(0x0750) not in html
