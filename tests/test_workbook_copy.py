from openpyxl import Workbook, load_workbook

from aofdesk.services.workbook import prepare_working_copy, write_extraction_candidates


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
        assert working_wb["KFS Current"].print_area is not None
        assert working_wb["AOF_Extraction"]["A1"].value == "Data Field"
    finally:
        source_wb.close()
        working_wb.close()


def test_extraction_candidates_are_written_only_to_working_copy(tmp_path):
    source = tmp_path / "template.xlsx"
    wb = Workbook()
    wb.active.title = "Data"
    wb.save(source)
    wb.close()
    working = prepare_working_copy(source)
    original_bytes = source.read_bytes()

    write_extraction_candidates(working, [{
        "field": "Customer Name", "target_sheet": "Data", "target_cell": "E7",
        "source_label": "Name as per CNIC", "value": "Example Person",
        "page": 1, "source": "Tesseract OCR", "confidence": 82.5,
    }])

    check = load_workbook(working, read_only=True, data_only=True)
    try:
        row = list(check["AOF_Extraction"].iter_rows(min_row=2, values_only=True))[0]
        assert row[0] == "Customer Name"
        assert row[4] == "Example Person"
        assert row[7] == 82.5
        assert row[8] == "Needs review"
    finally:
        check.close()
    assert source.read_bytes() == original_bytes
