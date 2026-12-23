from openpyxl import Workbook, load_workbook
import pytest

from aofdesk.services.workbook import prepare_working_copy, write_extraction_candidates, read_extraction_corrections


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

    candidate = {
        "field": "Customer Name", "target_sheet": "Data", "target_cell": "E7",
        "source_label": "Name as per CNIC", "value": "Example Person",
        "page": 1, "source": "Tesseract OCR", "confidence": 82.5,
    }
    write_extraction_candidates(working, [candidate])
    edit = load_workbook(working)
    edit["AOF_Extraction"]["J2"] = "Verified English Name"
    edit.save(working)
    edit.close()
    candidate["value"] = "Second OCR pass"
    write_extraction_candidates(working, [candidate])

    check = load_workbook(working, read_only=True, data_only=True)
    try:
        row = list(check["AOF_Extraction"].iter_rows(min_row=2, values_only=True))[0]
        assert row[0] == "Customer Name"
        assert row[4] == "Second OCR pass"
        assert row[7] == 82.5
        assert row[8] == "Needs review"
        assert row[9] == "Verified English Name"
    finally:
        check.close()
    assert source.read_bytes() == original_bytes


def test_verified_extraction_sheet_corrections_are_read_by_target_cell(tmp_path):
    source = tmp_path / "corrections.xlsx"
    wb = Workbook()
    wb.active.title = "Data"
    ws = wb.create_sheet("AOF_Extraction")
    ws.append(["Data Field", "Destination Sheet", "Destination Cell", "PDF Label", "Extracted Value", "PDF Page", "Source", "Confidence", "Status", "Verified Correction"])
    ws.append(["Customer Name", "Data", "E7", "Name", "OCR text", 1, "OCR", 72, "Needs review", "Correct English Name"])
    wb.save(source)
    wb.close()

    assert read_extraction_corrections(source) == {"data!E7": "Correct English Name"}


def test_ooxml_review_writer_preserves_corrections_for_each_sheet(tmp_path):
    source = tmp_path / "review-corrections.xlsx"
    wb = Workbook()
    wb.active.title = "Data"
    review = wb.create_sheet("AOF_Extraction")
    review.append([
        "Data Field", "Destination Sheet", "Destination Cell", "PDF Label",
        "Extracted Value", "PDF Page", "Source", "Confidence", "Status",
        "Verified Correction", "Source bbox", "Extraction method", "Section",
        "Holder index", "Occurrence role", "Primary page",
    ])
    review.append(["Primary name", "Data", "E7", "Name", "OCR", 1, "OCR", 80, "Needs review", "Primary verified"])
    review.append(["Joint name", "Other", "E7", "Name", "OCR", 1, "OCR", 80, "Needs review", "Joint verified"])
    wb.save(source)
    wb.close()
    write_extraction_candidates(source, [
        {"field": "Primary name", "target_sheet": "Data", "target_cell": "E7", "value": "new one"},
        {"field": "Joint name", "target_sheet": "Other", "target_cell": "E7", "value": "new two"},
    ])
    check = load_workbook(source, read_only=True, data_only=True)
    try:
        rows = list(check["AOF_Extraction"].iter_rows(min_row=2, values_only=True))
        assert rows[0][9] == "Primary verified"
        assert rows[1][9] == "Joint verified"
    finally:
        check.close()


def test_conflicting_verified_corrections_for_same_destination_are_rejected(tmp_path):
    source = tmp_path / "conflicting-corrections.xlsx"
    wb = Workbook()
    wb.active.title = "Data"
    review = wb.create_sheet("AOF_Extraction")
    review.append([
        "Data Field", "Destination Sheet", "Destination Cell", "PDF Label",
        "Extracted Value", "PDF Page", "Source", "Confidence", "Status", "Verified Correction",
    ])
    review.append(["Name", "Data", "E7", "Name", "OCR", 1, "OCR", 80, "Needs review", "First"])
    review.append(["Name duplicate", "Data", "E7", "Name", "OCR", 1, "OCR", 80, "Needs review", "Second"])
    wb.save(source)
    wb.close()
    with pytest.raises(ValueError, match="Conflicting verified corrections"):
        read_extraction_corrections(source)


def test_verified_corrections_are_scoped_by_destination_sheet(tmp_path):
    source = tmp_path / "scoped-corrections.xlsx"
    wb = Workbook()
    wb.active.title = "Data"
    review = wb.create_sheet("AOF_Extraction")
    review.append([
        "Data Field", "Destination Sheet", "Destination Cell", "PDF Label",
        "Extracted Value", "PDF Page", "Source", "Confidence", "Status",
        "Verified Correction", "Source bbox", "Extraction method", "Section",
        "Holder index", "Occurrence role", "Primary page",
    ])
    review.append(["Primary name", "Data", "E7", "Name", "OCR", 1, "OCR", 80, "Needs review", "Primary verified"])
    review.append(["Joint name", "Other", "E7", "Name", "OCR", 1, "OCR", 80, "Needs review", "Joint verified"])
    wb.save(source)
    wb.close()
    assert read_extraction_corrections(source) == {
        "data!E7": "Primary verified", "other!E7": "Joint verified",
    }


def test_missing_data_sheet_is_created_only_in_working_copy(tmp_path):
    source = tmp_path / "without_data.xlsx"
    wb = Workbook()
    wb.active.title = "KFS Current"
    wb.active["A1"] = "Customer form"
    wb.save(source)
    wb.close()
    original_bytes = source.read_bytes()

    working = prepare_working_copy(source)
    source_wb = load_workbook(source, read_only=True, data_only=True)
    working_wb = load_workbook(working, read_only=True, data_only=True)
    try:
        assert "Data" not in source_wb.sheetnames
        assert "Data" in working_wb.sheetnames
        assert "AOF Desk created" in working_wb["Data"]["A1"].value
        assert "KFS Current" in working_wb.sheetnames
    finally:
        source_wb.close()
        working_wb.close()
    assert source.read_bytes() == original_bytes


def test_ooxml_writer_rejects_mismatched_late_review_header(tmp_path):
    path = tmp_path / "wrong-layout.xlsx"
    workbook = Workbook()
    workbook.active.title = "Data"
    sheet = workbook.create_sheet("AOF_Extraction")
    headers = [
        "Data Field", "Destination Sheet", "Destination Cell", "PDF Label",
        "Extracted Value", "PDF Page", "Source", "Confidence", "Status",
        "Verified Correction", "Source bbox", "Extraction method", "Section",
        "Holder index", "Occurrence role", "Unexpected final column",
    ]
    sheet.append(headers)
    sheet.append(["Customer Name", "Data", "E7", "Name", "OCR", 1, "OCR", 80,
                  "Needs review", "Keep me"])
    workbook.save(path)
    workbook.close()

    with pytest.raises(ValueError, match="different layout"):
        write_extraction_candidates(path, [{"field": "Customer Name", "value": "Changed"}])

    check = load_workbook(path, read_only=True, data_only=True)
    try:
        assert check["AOF_Extraction"]["J2"].value == "Keep me"
        assert check["AOF_Extraction"]["P1"].value == "Unexpected final column"
    finally:
        check.close()


def test_existing_review_sheet_validates_all_sixteen_headers(tmp_path):
    from openpyxl import Workbook
    from aofdesk.services.workbook import prepare_working_copy

    source = tmp_path / "source.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    review = wb.create_sheet("AOF_Extraction")
    headers = [
        "Data Field", "Destination Sheet", "Destination Cell", "PDF Label",
        "Extracted Value", "PDF Page", "Source", "Confidence", "Status",
        "Verified Correction", "Source bbox", "Extraction method", "Section",
        "Holder index", "Occurrence role", "Wrong final header",
    ]
    for column, value in enumerate(headers, 1):
        review.cell(1, column).value = value
    wb.save(source)
    wb.close()

    with pytest.raises(ValueError, match="different layout"):
        prepare_working_copy(source, tmp_path / "working")
