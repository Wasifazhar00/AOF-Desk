from aofdesk.services.field_extract import extract_from_workbook_schema, normalize_candidate_value, is_suspicious_value
from aofdesk.services.pdf_reader import ExtractedPage
from aofdesk.services.workbook_data import normalize_urdu_text


def test_workbook_schema_uses_label_aliases_and_target_cell():
    pages = [ExtractedPage(1, "Account No: 1234567890", False, 3)]
    schema = [{"field": "Account Number", "target_cell": "E6",
               "pdf_label": "Account Number", "match_mode": "Exact",
               "occurrence": 1, "value_type": "Number"}]
    labels = {"Account Number": ["Account Number", "Account No"]}
    result = extract_from_workbook_schema(pages, schema, labels)
    assert result[0]["value"] == "1234567890"
    assert result[0]["target_cell"] == "E6"


def test_branch_name_and_code_split_from_one_shared_pdf_label():
    pages = [ExtractedPage(1, "Branch: 1894 - CHOWK AZAM-LAYYAH ROAD", False, 6)]
    schema = [
        {"field": "Branch Name", "target_cell": "H6", "pdf_label": "Branch",
         "match_mode": "Exact", "occurrence": 1},
        {"field": "Branch Code", "target_cell": "H7", "pdf_label": "Branch",
         "match_mode": "Exact", "occurrence": 1},
    ]
    result = extract_from_workbook_schema(pages, schema)
    assert len(result) == 2
    assert {item["field"]: item["value"] for item in result} == {
        "Branch Name": "CHOWK AZAM-LAYYAH ROAD",
        "Branch Code": "1894",
    }
    assert not any(item["ambiguous"] for item in result)


def test_urdu_map_replaces_mapped_codepoints():
    assert normalize_urdu_text(chr(0xFDF2), {0xFDF2: "ا"}) == "ا"


def test_user_learning_rule_can_add_missing_field(tmp_path):
    from aofdesk.services.learning import LabelLearningStore

    store = LabelLearningStore(tmp_path / "rules.json")
    store.teach("Emergency Contact", "Emergency Contact", target_sheet="Data",
                target_cell="H30")
    pages = [ExtractedPage(1, "Emergency Contact: 03001234567", False, 3)]
    result = extract_from_workbook_schema(pages, [], learning_store=store)
    assert len(result) == 1
    assert result[0]["value"] == "03001234567"
    assert result[0]["target_cell"] == "H30"
    assert result[0]["target_sheet"] == "Data"


def test_urdu_label_is_supported_as_an_alias():
    pages = [ExtractedPage(1, "اکاؤنٹ نمبر: 12345", False, 3)]
    schema = [{"field": "Account Number", "target_cell": "E6",
               "pdf_label": "Account Number", "match_mode": "Exact",
               "occurrence": 1, "value_type": "Number"}]
    result = extract_from_workbook_schema(
        pages, schema, {"Account Number": ["Account Number", "اکاؤنٹ نمبر"]})
    assert result[0]["value"] == "12345"


def test_same_line_two_fields_are_split_at_next_label():
    pages = [ExtractedPage(1, "Account Number 12345 CIF No 67890", False, 6)]
    schema = [
        {"field": "Account Number", "target_cell": "E6", "pdf_label": "Account Number",
         "match_mode": "Exact", "occurrence": 1},
        {"field": "CIF Number", "target_cell": "H8", "pdf_label": "CIF No",
         "match_mode": "Exact", "occurrence": 1},
    ]
    result = extract_from_workbook_schema(pages, schema)
    assert result[0]["value"] == "12345"
    assert result[1]["value"] == "67890"


def test_type_hints_preserve_identifiers_and_apply_uppercase():
    assert normalize_candidate_value("000123", "Number") == "000123"
    assert normalize_candidate_value("123", "Number") == 123
    assert normalize_candidate_value("ab-123", "CNIC") == "ab-123"
    assert normalize_candidate_value("sample name", "Upper") == "SAMPLE NAME"


def test_exact_label_can_appear_midway_through_a_two_column_pdf_line():
    pages = [ExtractedPage(1, "Customer Type INDIVIDUAL CIF No 25987018", False, 6)]
    schema = [{"field": "CIF Number", "target_cell": "H8", "pdf_label": "CIF No",
               "match_mode": "Exact", "occurrence": 1}]
    result = extract_from_workbook_schema(
        pages, schema, {"Customer Type": ["Customer Type"], "CIF No": ["CIF No"]})
    assert result[0]["value"] == "25987018"


def test_native_text_is_preferred_and_ocr_is_used_as_fallback():
    page = ExtractedPage(1, "Account Number: 12345", False, 3,
                         ocr_confidence=82.0, ocr_text="Account Number: 1234S")
    schema = [{"field": "Account Number", "target_cell": "E6",
               "pdf_label": "Account Number", "match_mode": "Exact",
               "occurrence": 1}]
    result = extract_from_workbook_schema([page], schema)
    assert result[0]["value"] == "12345"
    assert result[0]["source"] == "Native PDF text"
    assert result[0]["confidence"] is None


def test_generic_word_in_prose_is_not_treated_as_a_field_label():
    pages = [ExtractedPage(1, "FOR BRANCH USE", False, 3)]
    schema = [{"field": "Branch Name", "target_cell": "H6", "pdf_label": "Branch",
               "match_mode": "Exact", "occurrence": 1}]
    result = extract_from_workbook_schema(
        pages, schema, {"Branch": ["Branch"], "Customer Type": ["Customer Type"]})
    assert len(result) == 1
    assert result[0]["not_found"] is True


def test_mojibake_values_are_flagged_but_normal_values_are_not():
    assert is_suspicious_value("ϡέΎϓ")
    assert not is_suspicious_value("MUHAMMAD FAHAD RAZA")
    assert not is_suspicious_value("اکاؤنٹ نمبر")



def test_data_fallback_detects_multiple_adjacent_label_value_blocks(tmp_path):
    from openpyxl import Workbook
    from openpyxl.styles import PatternFill
    from aofdesk.services.workbook_data import read_data_extraction_schema

    path = tmp_path / "multi-block-data.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    # The same row contains three separate label/value blocks.
    for label_cell, value_cell, label, value in [
        ("D5", "E5", "Account Number", "12345"),
        ("D6", "E6", "Customer Name", "Alice Example"),
        ("G5", "H5", "Branch Name", "Main"),
        ("G6", "H6", "Branch Code", "001"),
        ("J5", "K5", "Remitter Name", "Bob Smith"),
        ("J6", "K6", "Remitter CNIC", "12345"),
        ("J7", "K7", "Asaan Account", "Yes"),
    ]:
        ws[label_cell] = label
        ws[value_cell] = value
        ws[label_cell].fill = PatternFill(fill_type="solid", fgColor="FFC6EFCE")
    # Even if a value cell has fill styling, do not mistake it for a label.
    ws["K5"].fill = PatternFill(fill_type="solid", fgColor="FFC6EFCE")
    ws["G4"] = "ADDITIONAL AOF / KYC DETAILS"
    ws["J4"] = "E REMITTANCE ANEXURE 10"
    wb.save(path)
    wb.close()

    schema = read_data_extraction_schema(path, [{"target_cell": "E5"}])
    mappings = {(item["field"], item["target_cell"]) for item in schema}
    assert ("Branch Name", "H5") in mappings
    assert ("Branch Code", "H6") in mappings
    assert ("Remitter Name", "K5") in mappings
    assert ("Remitter CNIC", "K6") in mappings
    assert ("Asaan Account", "K7") in mappings
    assert ("Account Number", "E5") in mappings
    assert not any("ADDITIONAL" in item["field"] for item in schema)
    assert not any("ANNEXURE" in item["field"] for item in schema)


def test_data_fallback_keeps_repeated_labels_for_different_targets(tmp_path):
    from openpyxl import Workbook
    from openpyxl.styles import PatternFill
    from aofdesk.services.workbook_data import read_data_extraction_schema

    path = tmp_path / "repeated-labels.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    for cell, value in {
        "D1": "Contact Number", "E1": "03000000001",
        "D2": "Contact Number", "E2": "03000000002",
        "D3": "Account Number", "E3": "12345",
    }.items():
        ws[cell] = value
    for cell in ("D1", "D2", "D3"):
        ws[cell].fill = PatternFill(fill_type="solid", fgColor="FFC6EFCE")
    wb.save(path)
    wb.close()

    schema = read_data_extraction_schema(path)
    contacts = [item for item in schema if item["field"] == "Contact Number"]
    assert {item["target_cell"] for item in contacts} == {"E1", "E2"}



def test_repeated_data_label_maps_to_distinct_pdf_occurrences():
    pages = [ExtractedPage(1, "City\nLAYYAH\nCity\nMULTAN", False, 4)]
    schema = [
        {"field": "Address line 2", "target_cell": "E10", "pdf_label": "City",
         "match_mode": "Exact", "occurrence": 1},
        {"field": "City / State", "target_cell": "H11", "pdf_label": "City",
         "match_mode": "Exact", "occurrence": 2},
    ]
    result = extract_from_workbook_schema(pages, schema)
    assert {item["field"]: item["value"] for item in result} == {
        "Address line 2": "LAYYAH",
        "City / State": "MULTAN",
    }
    assert not any(item["ambiguous"] for item in result)



def test_branch_manager_label_does_not_override_actual_branch_value():
    pages = [ExtractedPage(
        1,
        "Account Opening Officer Branch Manager\nWASIF AZHAR\n"
        "Branch: 1894 - MAIN BRANCH",
        False,
        9,
    )]
    schema = [
        {"field": "Branch Name", "target_cell": "H6", "pdf_label": "Branch",
         "match_mode": "Exact", "occurrence": 1},
        {"field": "Branch Code", "target_cell": "H7", "pdf_label": "Branch",
         "match_mode": "Exact", "occurrence": 1},
    ]
    labels = {
        "Branch": ["Branch"],
        "Account Opening Officer": ["Account Opening Officer"],
    }
    result = extract_from_workbook_schema(pages, schema, labels)
    assert {item["field"]: item["value"] for item in result} == {
        "Branch Name": "MAIN BRANCH",
        "Branch Code": "1894",
    }



def test_data_short_label_does_not_match_prefix_of_pdf_label():
    pages = [ExtractedPage(1, "Title of Account: Mr", False, 5)]
    schema = [{
        "field": "Title",
        "target_cell": "E5",
        "pdf_label": "Title of Account",
        "match_mode": "Exact",
        "occurrence": 1,
    }]
    result = extract_from_workbook_schema(pages, schema)
    assert len(result) == 1
    assert result[0]["value"] == "Mr"
    assert result[0]["source_label"] == "Title of Account"


def test_missing_data_sheet_is_not_silently_replaced_by_pdf_extractor(tmp_path):
    import pytest
    from openpyxl import Workbook
    from aofdesk.services.workbook_data import read_data_extraction_schema

    path = tmp_path / "no-data-sheet.xlsx"
    wb = Workbook()
    wb.active.title = "PDF_Extractor"
    wb.save(path)
    wb.close()

    with pytest.raises(ValueError, match="requires the Data master sheet"):
        read_data_extraction_schema(path, [{"field": "Wrong short list", "target_cell": "E6"}])


def test_real_aof_data_layout_detects_all_46_label_destinations(tmp_path):
    from openpyxl import Workbook
    from openpyxl.styles import PatternFill
    from aofdesk.services.workbook_data import read_data_extraction_schema

    path = tmp_path / "aof-data-layout.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    blocks = {
        "D": [
            "Title", "Account Number", "Account holder name", "Name of Customer's business",
            "Address line 1", "Address line 2", "Nature of customer's Business",
            "Father Name", "CNIC", "Business address", "source of fund",
            "cnic of Funds Provider", "Name of Funds Provider", "funds from",
            "in capacity of", "adress of funds provider", "Father Name of Funds Provider",
            "relation",
        ],
        "G": [
            "ADDITIONAL AOF / KYC DETAILS", "Branch Name", "Branch Code", "CIF Number",
            "Date of Birth", "Country of Birth", "City / State", "Country of Residence",
            "Contact No. (Pakistan)", "Contact No. (Other)", "Profession / Occupation",
            "Expected Monthly Turnover (PKR)", "Public Servant BS Grade",
            "CMC / Employee No.", "Parent Department", "Present Dept / Posting",
            "Account Type / Product Choosen", "Mandate of Account", "Email Address",
            "CNIC Issue Date", "CNIC Expiry Date",
        ],
        "J": [
            "E REMITTNACE ANEXURE 10", "REMITTER NAME", "cnic", "address",
            "relationship", "country", "name", "Assan Account", "working as",
        ],
    }
    green = PatternFill(fill_type="solid", fgColor="FFC6EFCE")
    for column, labels in blocks.items():
        col = ord(column) - ord("A") + 1
        for row, label in enumerate(labels, start=5):
            ws.cell(row, col, label).fill = green
            # Leave all value cells empty, just like a clean master template.
            ws.cell(row, col + 1).value = None
    wb.save(path)
    wb.close()

    schema = read_data_extraction_schema(path, configured_schema=[])
    assert len(schema) == 46
    assert all(item["target_sheet"] == "Data" for item in schema)
    assert {item["target_cell"] for item in schema} >= {"E5", "E6", "H6", "H7", "K7", "K13"}
    assert not any("ADDITIONAL" in item["field"] or "ANEXURE" in item["field"] for item in schema)


def test_read_master_data_does_not_mistake_legacy_value_columns_for_aof_labels(tmp_path):
    from openpyxl import Workbook
    from aofdesk.services.workbook_data import read_master_data

    path = tmp_path / "legacy-master.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    # Legacy alternating pairs: D/G/J are values, not AOF label columns.
    for cell, value in {
        "A1": "Customer Name", "B1": "Alice Example",
        "C1": "Father Name", "D1": "Robert Example",
        "E1": "Address", "F1": "House 12, Main Road",
        "G1": "City", "H1": "Lahore",
        "I1": "Employer", "J1": "Example Services Ltd",
    }.items():
        ws[cell] = value
    wb.save(path)
    wb.close()

    values = read_master_data(path)
    assert values == {
        "Customer Name": "Alice Example",
        "Father Name": "Robert Example",
        "Address": "House 12, Main Road",
        "City": "Lahore",
        "Employer": "Example Services Ltd",
    }


def test_read_master_data_reads_all_three_aof_blocks(tmp_path):
    from openpyxl import Workbook
    from openpyxl.styles import PatternFill
    from aofdesk.services.workbook_data import read_master_data

    path = tmp_path / "aof-master.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    fill = PatternFill(fill_type="solid", fgColor="FFC6EFCE")
    for label_cell, value_cell, label, value in [
        ("D5", "E5", "Title", "Mr"),
        ("G5", "H5", "Branch Name", "CHOWK AZAM"),
        ("J5", "K5", "Remitter Name", "Example Remitter"),
        ("D6", "E6", "Account Number", "12345"),
        ("G6", "H6", "Branch Code", "001"),
        ("J6", "K6", "Remitter CNIC", "12345"),
    ]:
        ws[label_cell] = label
        ws[label_cell].fill = fill
        ws[value_cell] = value
    wb.save(path)
    wb.close()

    values = read_master_data(path)
    assert values == {
        "Title": "Mr",
        "Account Number": "12345",
        "Branch Name": "CHOWK AZAM",
        "Branch Code": "001",
        "Remitter Name": "Example Remitter",
        "Remitter CNIC": "12345",
    }


def test_read_master_data_warns_when_aof_blocks_have_no_style_cues(tmp_path, caplog):
    import logging
    from openpyxl import Workbook
    from aofdesk.services.workbook_data import read_master_data

    path = tmp_path / "unformatted-aof.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Data"
    for row, label in enumerate(("Account Type", "Account Number"), start=1):
        sheet.cell(row, 4, label)
        sheet.cell(row, 5, "Sample value")
        sheet.cell(row, 7, label)
        sheet.cell(row, 8, "Sample value")
        sheet.cell(row, 10, label)
        sheet.cell(row, 11, "Sample value")
    workbook.save(path)
    workbook.close()

    with caplog.at_level(logging.WARNING):
        read_master_data(path)

    assert "style cues did not pass detection" in caplog.text
    assert "alternating-pair fallback" in caplog.text




def test_invalid_occurrence_configuration_is_reported_without_aborting(tmp_path):
    from openpyxl import Workbook
    from aofdesk.services.workbook_data import read_extraction_schema, read_data_extraction_schema

    path = tmp_path / "invalid-occurrence.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "PDF_Extractor"
    ws["C7"] = "Account Number"
    ws["F7"] = "E6"
    ws["G7"] = "Account Number"
    ws["I7"] = "second"
    data = wb.create_sheet("Data")
    data["D6"] = "Account Number"
    data["E6"] = ""
    from openpyxl.styles import PatternFill
    data["D6"].fill = PatternFill(fill_type="solid", fgColor="FFC6EFCE")
    data["E6"].fill = PatternFill(fill_type="solid", fgColor="FFFFFFFF")
    wb.save(path)
    wb.close()

    configured = read_extraction_schema(path)
    assert configured[0]["occurrence"] == 1
    assert "positive whole number" in configured[0]["configuration_warning"]
    schema = read_data_extraction_schema(path, configured)
    assert schema[0]["occurrence"] == 1
    assert "positive whole number" in schema[0]["configuration_warning"]


def test_occurrence_parser_accepts_only_positive_whole_numbers():
    from aofdesk.services.workbook_data import parse_occurrence

    assert parse_occurrence(None) == (1, "")
    assert parse_occurrence("2") == (2, "")
    assert parse_occurrence("٢") == (2, "")
    assert parse_occurrence(3.0) == (3, "")
    for invalid in ("second", "1.5", "0", -1, True):
        occurrence, warning = parse_occurrence(invalid)
        assert occurrence == 1
        assert "positive whole number" in warning



def test_data_target_normalization_handles_absolute_and_sheet_qualified_refs():
    from aofdesk.services.workbook_data import normalize_data_target

    assert normalize_data_target("$E$6") == "E6"
    assert normalize_data_target("'Data'!$E$6") == "E6"
    assert normalize_data_target("Data!$E$6") == "E6"
    assert normalize_data_target('"Data"!E6') == "E6"
    assert normalize_data_target("Other!$E$6") == ""



def test_absolute_configured_target_still_joins_to_data_schema(tmp_path):
    from openpyxl import Workbook
    from openpyxl.styles import PatternFill
    from aofdesk.services.workbook_data import read_data_extraction_schema

    path = tmp_path / "absolute-target.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    ws["D6"] = "Account Number"
    ws["E6"] = ""
    ws["D6"].fill = PatternFill(fill_type="solid", fgColor="FFC6EFCE")
    ws["E6"].fill = PatternFill(fill_type="solid", fgColor="FFFFFFFF")
    wb.save(path)
    wb.close()

    schema = read_data_extraction_schema(path, [{
        "field": "Account Number",
        "target_cell": "'Data'!$E$6",
        "pdf_label": "Account No",
        "occurrence": 2,
    }])
    assert len(schema) == 1
    assert schema[0]["target_cell"] == "E6"
    assert schema[0]["pdf_label"] == "Account No"
    assert schema[0]["occurrence"] == 2



def test_data_schema_retains_section_context_for_third_party_identity_fields(tmp_path):
    from openpyxl import Workbook
    from openpyxl.styles import PatternFill
    from aofdesk.services.workbook_data import read_data_extraction_schema

    path = tmp_path / "section-context.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    label_fill = PatternFill(fill_type="solid", fgColor="FFC6EFCE")
    rows = [
        (6, 4, "Account Number", "111111", "E6"),
        (7, 7, "CIF Number", "222222", "H7"),
        (6, 10, "E REMITTNACE ANEXURE 10", None, None),
        (7, 10, "REMITTER NAME", "Example", "K7"),
        (8, 10, "cnic", "33333-3333333-3", "K8"),
        (8, 4, "CNIC", "44444-4444444-4", "E8"),
    ]
    for row, col, label, value, _target in rows:
        ws.cell(row, col, label).fill = label_fill
        if value is not None:
            ws.cell(row, col + 1, value)
    wb.save(path)
    wb.close()

    schema = read_data_extraction_schema(path)
    remitter = next(item for item in schema if item["target_cell"] == "K8")
    applicant = next(item for item in schema if item["target_cell"] == "E8")
    assert "REMITTNACE" in remitter["section_context"]
    assert applicant["section_context"] == ""


def test_pdf_extractor_supports_explicit_review_only_flag(tmp_path):
    from openpyxl import Workbook
    from aofdesk.services.workbook_data import read_extraction_schema

    source = tmp_path / "review-flag.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "PDF_Extractor"
    ws.cell(6, 3).value = "Data Field"
    ws.cell(6, 6).value = "Destination Cell"
    ws.cell(6, 7).value = "PDF Label"
    ws.cell(6, 11).value = "Review Only"
    ws.cell(7, 3).value = "Declaration"
    ws.cell(7, 6).value = "A1"
    ws.cell(7, 7).value = "Declaration"
    ws.cell(7, 11).value = "Yes"
    wb.save(source)
    wb.close()

    schema = read_extraction_schema(source)
    assert schema[0]["review_only"] is True
