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


def test_configured_mapping_enriches_but_does_not_remove_data_field(tmp_path):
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
        path, [{"field": "Name", "target_cell": "B1", "pdf_label": "Name as per CNIC"}]
    )

    assert [(item["field"], item["target_cell"]) for item in schema] == [
        ("Account Holder Name", "B1"),
        ("Mobile Number", "D1"),
    ]
    assert schema[0]["pdf_label"] == "Name as per CNIC"


def test_blank_data_value_cells_are_still_extraction_targets(tmp_path):
    from openpyxl.styles import PatternFill

    path = tmp_path / "blank-targets.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    for cell, value in {"D1": "Account Number", "D2": "CNIC"}.items():
        ws[cell] = value
        ws[cell].fill = PatternFill(fill_type="solid", fgColor="FFC6EFCE")
    wb.save(path)
    wb.close()

    schema = read_data_extraction_schema(path)
    assert [(item["field"], item["target_cell"]) for item in schema] == [
        ("Account Number", "E1"),
        ("CNIC", "E2"),
    ]


def test_repeated_data_label_uses_second_pdf_occurrence(tmp_path):
    from openpyxl.styles import PatternFill

    path = tmp_path / "repeated-labels.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    ws["D1"] = "Address line 2"
    ws["E1"] = ""
    ws["D2"] = "Address line 1"
    ws["E2"] = ""
    ws["G1"] = "City / State"
    ws["H1"] = ""
    ws["G2"] = "Country"
    ws["H2"] = ""
    for cell in ("D1", "D2", "G1", "G2"):
        ws[cell].fill = PatternFill(fill_type="solid", fgColor="FFC6EFCE")
    wb.save(path)
    wb.close()

    schema = read_data_extraction_schema(path, [
        {"target_cell": "E1", "pdf_label": "Present Address", "value_type": "Addr2"},
        {"target_cell": "H1", "pdf_label": "City", "value_type": "CityProv"},
    ])
    assert schema[0]["pdf_label"] == "City"
    assert schema[0]["occurrence"] == 1
    assert schema[1]["occurrence"] == 1
