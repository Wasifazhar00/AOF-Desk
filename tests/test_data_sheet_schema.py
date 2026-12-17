from openpyxl import Workbook

from aofdesk.services.workbook_data import read_data_extraction_schema


def test_data_sheet_labels_are_fallback_targets(tmp_path):
    path = tmp_path / "master.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    ws["A1"] = "Account Holder Name"
    ws["B1"] = "Example Person"
    ws["C1"] = "Mobile Number"
    ws["D1"] = "03000000000"
    wb.save(path)
    wb.close()

    schema = read_data_extraction_schema(path)

    assert [(item["field"], item["target_cell"]) for item in schema] == [
        ("Account Holder Name", "B1"),
        ("Mobile Number", "D1"),
    ]


def test_explicit_extractor_mapping_takes_priority(tmp_path):
    path = tmp_path / "master.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    ws["A1"] = "Account Holder Name"
    ws["B1"] = "Example"
    ws["C1"] = "Mobile Number"
    ws["D1"] = "03000000000"
    wb.save(path)
    wb.close()

    schema = read_data_extraction_schema(
        path, [{"field": "Name", "target_cell": "B1"}]
    )

    assert [(item["field"], item["target_cell"]) for item in schema] == [
        ("Mobile Number", "D1")
    ]
