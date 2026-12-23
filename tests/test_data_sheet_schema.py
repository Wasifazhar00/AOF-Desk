from openpyxl import Workbook

from aofdesk.services.workbook_data import read_data_extraction_schema, read_master_data



def test_master_data_reads_dynamic_label_value_blocks(tmp_path):
    path = tmp_path / "generic-master.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    from openpyxl.styles import PatternFill

    label_fill = PatternFill(fill_type="solid", fgColor="FFC6EFCE")
    for label_cell, value_cell, label, value in [
        ("B1", "C1", "Reference Number", "REF-2048-A"),
        ("B2", "C2", "Customer Name", "EXAMPLE PERSON"),
        ("E1", "F1", "Project Code", "PRJ-001"),
        ("E2", "F2", "Region", "North"),
        ("H1", "I1", "Start Date", "01/12/2026"),
        ("H2", "I2", "Email Address", "person@example.test"),
    ]:
        ws[label_cell] = label
        ws[label_cell].fill = label_fill
        ws[value_cell] = value
    wb.save(path)
    wb.close()

    values = read_master_data(path)

    assert values == {
        "Reference Number": "REF-2048-A",
        "Customer Name": "EXAMPLE PERSON",
        "Project Code": "PRJ-001",
        "Region": "North",
        "Start Date": "01/12/2026",
        "Email Address": "person@example.test",
    }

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
    assert schema[0]["pdf_label"] == "Present Address"
    assert schema[0]["occurrence"] == 1
    assert schema[1]["occurrence"] == 1


def test_configured_pdf_label_hints_are_preserved_without_form_overrides(tmp_path):
    path = tmp_path / "label-hints.xlsx"
    wb = Workbook()
    data = wb.active
    data.title = "Data"
    data["D1"] = "Mandate of Account"
    data["D2"] = "Account Number"
    data["G1"] = "Contact No. (Other)"
    data["G2"] = "City / State"
    from openpyxl.styles import PatternFill
    for cell in ("D1", "D2", "G1", "G2", "E1", "E2", "H1", "H2"):
        data[cell].fill = PatternFill(fill_type="solid", fgColor="FFC6EFCE")
    ext = wb.create_sheet("PDF_Extractor")
    ext.cell(7, 3, "Mandate of Account")
    ext.cell(7, 6, "E1")
    ext.cell(7, 7, "Customer Type")
    ext.cell(8, 3, "Contact No. (Other)")
    ext.cell(8, 6, "H1")
    ext.cell(8, 7, "Contact No")
    wb.save(path)
    wb.close()

    schema = read_data_extraction_schema(path, [
        {"field": "Mandate of Account", "target_cell": "E1", "pdf_label": "Customer Type"},
        {"field": "Contact No. (Other)", "target_cell": "H1", "pdf_label": "Contact No"},
    ])
    by_target = {item["target_cell"]: item for item in schema}
    assert by_target["E1"]["pdf_label"] == "Customer Type"
    assert by_target["H1"]["pdf_label"] == "Contact No"


def test_iban_label_catalog_uses_only_workbook_supplied_aliases(tmp_path):
    from aofdesk.services.workbook_data import read_label_catalog

    path = tmp_path / "labels.xlsx"
    wb = Workbook()
    wb.active.title = "Data"
    labels = wb.create_sheet("Labels")
    labels.cell(1, 1, "Canonical")
    labels.cell(1, 2, "Synonyms")
    labels.cell(2, 1, "IBAN")
    labels.cell(2, 2, "IBAN Number")
    wb.save(path)
    wb.close()

    catalog = read_label_catalog(path)
    assert catalog["IBAN"] == ["IBAN", "IBAN Number"]


def test_generic_schema_does_not_drop_valid_fields_containing_heading_words(tmp_path):
    from openpyxl.styles import PatternFill

    path = tmp_path / "section-words.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    label_fill = PatternFill(fill_type="solid", fgColor="D9EAF7")
    for label_cell, value_cell, label, value, style_value in [
        ("B1", "C1", "Tax Information", None, True),
        ("B2", "C2", "Policy Number", "POL-100", True),
        ("E1", "F1", "Section Number", "SEC-4", True),
        ("E2", "F2", "Reference Number", "REF-9", True),
        ("H1", "I1", "CUSTOMER INFORMATION", None, False),
        ("H2", "I2", "Full Name", "Alex Morgan", True),
    ]:
        ws[label_cell] = label
        ws[label_cell].fill = label_fill
        if value is not None:
            ws[value_cell] = value
        if style_value:
            ws[value_cell].fill = PatternFill(fill_type="solid", fgColor="FFFFFF")
    wb.save(path)
    wb.close()

    fields = {item["field"] for item in read_data_extraction_schema(path)}
    assert {"Tax Information", "Policy Number", "Section Number",
            "Reference Number", "Full Name"} <= fields
    assert "CUSTOMER INFORMATION" not in fields
