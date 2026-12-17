from openpyxl import Workbook, load_workbook

from aofdesk.services.workbook import prepare_working_copy


def test_prepare_working_copy_never_changes_source_and_adds_private_sheet(tmp_path):
    source = tmp_path / "customer_template.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    ws["D7"] = "Customer Name"
    ws["E7"] = "Old customer"
    form = wb.create_sheet("KFS Current")
    form["A1"] = "=Data!E7"
    form.print_area = "A1:F40"
    wb.save(source)
    wb.close()

    original_bytes = source.read_bytes()
    working = prepare_working_copy(source)

    assert working != source
    assert working.is_file()
    assert source.read_bytes() == original_bytes
    source_wb = load_workbook(source, data_only=False)
    working_wb = load_workbook(working, data_only=False)
    try:
        assert "AOF_Extraction" not in source_wb.sheetnames
        assert "AOF_Extraction" in working_wb.sheetnames
        assert working_wb["Data"]["E7"].value == "Old customer"
        assert working_wb["KFS Current"]["A1"].value == "=Data!E7"
        assert str(working_wb["KFS Current"].print_area) == "'KFS Current'!$A$1:$F$40"
        assert working_wb["AOF_Extraction"]["A1"].value == "Data Field"
    finally:
        source_wb.close()
        working_wb.close()
