from aofdesk.services.field_extract import extract_from_workbook_schema
from aofdesk.services.pdf_reader import extract_pdf
from aofdesk.services.practice import create_practice_files
from aofdesk.services.workbook_data import read_data_extraction_schema


def test_sample_practice_files_run_through_data_first_extraction(tmp_path, monkeypatch):
    monkeypatch.setenv("AOF_DESK_PORTABLE_DIR", str(tmp_path / "practice-data"))
    workbook_path, pdf_path = create_practice_files()

    schema = read_data_extraction_schema(workbook_path, [])
    assert len(schema) == 4
    pages = extract_pdf(pdf_path)
    results = extract_from_workbook_schema(pages, schema)

    values = {item["field"]: item["value"] for item in results}
    assert values["Account Holder Name"] == "Amina Sample"
    assert values["Account Number"] == "001234567890"
    assert values["CNIC Number"] == "35202-1234567-8"
    assert values["Contact Number"] == "0300-1234567"
    assert all(not item.get("ambiguous") for item in results)
