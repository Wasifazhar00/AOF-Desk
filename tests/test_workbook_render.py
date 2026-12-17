from openpyxl import Workbook
from aofdesk.services.workbook_render import workbook_sheets_html


def test_selected_sheet_render_includes_values_and_basic_formatting(tmp_path):
    path = tmp_path / "forms.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "AOF"
    ws["A1"] = "Customer Name"
    ws["B1"] = "Sample Person"
    ws["A1"].font = ws["A1"].font.copy(bold=True)
    wb.create_sheet("Data")["A1"] = "Private helper"
    wb.save(path)

    html = workbook_sheets_html(path, ["AOF"])
    assert "Customer Name" in html
    assert "Sample Person" in html
    assert "Private helper" not in html
    assert "font-weight:bold" in html
