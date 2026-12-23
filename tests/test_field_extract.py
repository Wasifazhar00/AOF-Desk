from aofdesk.services.field_extract import extract_labeled_candidates
from aofdesk.services.learning import LabelLearningStore
from aofdesk.services.pdf_reader import ExtractedPage


def test_extracts_same_line_and_next_line_values():
    page = ExtractedPage(1, "Account Number: 123456\nCIF No\n98765", False, 6)
    result = extract_labeled_candidates([page])
    values = {item["field"]: item["value"] for item in result}
    assert values["account_number"] == "123456"
    assert values["cif"] == "98765"


def test_learned_label_alias_is_used(tmp_path):
    store = LabelLearningStore(tmp_path / "rules.json")
    store.teach("Client's CNIC", "cnic", form="AOF")
    page = ExtractedPage(2, "Client's CNIC: 12345-1234567-1", False, 5)
    result = extract_labeled_candidates([page], store, form="AOF")
    assert result[0]["field"] == "cnic"
    assert result[0]["value"] == "12345-1234567-1"


def test_detects_joint_account_scope():
    from aofdesk.services.field_extract import detect_form_scope

    page = ExtractedPage(1, "Application for Joint Account", False, 4)
    assert detect_form_scope([page], ["Savings", "Joint Account", "Current"]) == "Joint Account"


def test_ambiguous_account_type_keeps_general_scope():
    from aofdesk.services.field_extract import detect_form_scope

    page = ExtractedPage(1, "Account Opening Form", False, 3)
    assert detect_form_scope([page], ["Savings", "Joint Account", "Current"]) == "*"



def test_readable_english_lines_survive_corrupted_urdu_native_text():
    page = ExtractedPage(
        1,
        "Account Number\nϡέΎϓϡέΎϓϡέΎϓ\n123456789\nCIF No\n67890",
        True,
        8,
        ocr_text="Account Number: 12345678S",
        ocr_confidence=70.0,
    )
    result = extract_labeled_candidates([page])
    account = next(item for item in result if item["field"] == "account_number")
    assert account["value"] == "123456789"
    assert account["source"] == "Native PDF text"


def test_garbled_native_pdf_text_is_ignored_when_ocr_is_available():
    from aofdesk.services.field_extract import extract_labeled_candidates

    page = ExtractedPage(
        1,
        "Account Number: ϡέΎϓϡέΎϓϡέΎϓ",
        True,
        20,
        ocr_text="Account Number: 123456789",
        ocr_confidence=88.0,
    )
    result = extract_labeled_candidates([page])
    assert any(item["field"] == "account_number" and item["value"] == "123456789"
               and item["source"] == "Tesseract OCR" for item in result)


def test_english_label_with_urdu_value_is_kept_as_unicode():
    page = ExtractedPage(1, "", True, 0,
                         ocr_text="Customer Name: محمد علی",
                         ocr_confidence=91.0)
    result = extract_labeled_candidates([page])
    assert result[0]["value"] == "محمد علی"



def test_joint_savings_form_scope_matches_combined_workbook_sheet():
    from aofdesk.services.field_extract import detect_form_scope

    page = ExtractedPage(1, "Application for Joint Savings Account", False, 6)
    assert detect_form_scope([page], ["Current", "Savings", "Joint Savings"]) == "Joint Savings"

 
 
def test_english_label_is_preferred_over_urdu_label():
    from aofdesk.services.field_extract import extract_from_workbook_schema

    page = ExtractedPage(1, "", True, 0,
                         ocr_text="اکاؤنٹ نمبر: 99999\nAccount Number: 12345",
                         ocr_confidence=90.0)
    schema = [{"field": "account_number", "target_cell": "E6",
               "pdf_label": "Account Number", "match_mode": "Exact",
               "occurrence": 1, "value_type": "Text"}]
    result = extract_from_workbook_schema(
        [page], schema, {"Account Number": ["Account Number", "اکاؤنٹ نمبر"]})
    assert result[0]["value"] == "12345"


def test_urdu_value_is_marked_for_english_manual_correction():
    from aofdesk.services.field_extract import extract_from_workbook_schema

    page = ExtractedPage(1, "", True, 0,
                         ocr_text="Customer Name: محمد علی",
                         ocr_confidence=92.0)
    schema = [{"field": "name", "target_cell": "E7",
               "pdf_label": "Customer Name", "match_mode": "Exact",
               "occurrence": 1, "value_type": "Text"}]
    result = extract_from_workbook_schema([page], schema)
    assert result[0]["requires_english"] is True


def test_corrected_field_mapping_is_reused_by_target_cell(tmp_path):
    from aofdesk.services.field_extract import extract_from_workbook_schema

    store = LabelLearningStore(tmp_path / "rules.json")
    store.teach("Customer Name", "Account Holder Name",
                form="AOF", target_sheet="Data", target_cell="E7")
    page = ExtractedPage(1, "Customer Name: Alice Example", False, 4)
    schema = [{"field": "name", "target_cell": "E7",
               "pdf_label": "Name", "match_mode": "Exact",
               "occurrence": 1, "value_type": "Text"}]
    result = extract_from_workbook_schema(
        [page], schema, {}, store, "AOF")
    assert result[0]["field"] == "Account Holder Name"
    assert result[0]["value"] == "Alice Example"


def test_learning_captures_label_without_customer_value():
    from aofdesk.services.field_extract import extract_from_workbook_schema

    page = ExtractedPage(1, "Customer Full Name: Alice Example", False, 5)
    schema = [{"field": "name", "target_cell": "E7",
               "pdf_label": "Customer Full Name", "match_mode": "Exact",
               "occurrence": 1, "value_type": "Text"}]
    result = extract_from_workbook_schema([page], schema)
    assert result[0]["source_label"] == "Customer Full Name"
    assert result[0]["source_line"] == "Customer Full Name: Alice Example"


def test_form_specific_learning_rule_overrides_global_rule(tmp_path):
    from aofdesk.services.field_extract import extract_from_workbook_schema

    store = LabelLearningStore(tmp_path / "rules.json")
    store.teach("Client Full Name", "Global Name", form="*",
                target_sheet="Data", target_cell="E7")
    store.teach("Client Full Name", "AOF Account Holder", form="AOF",
                target_sheet="Data", target_cell="E7")
    page = ExtractedPage(1, "Client Full Name: Alice Example", False, 5)
    schema = [{"field": "name", "target_cell": "E7",
               "pdf_label": "Name", "match_mode": "Exact",
               "occurrence": 1, "value_type": "Text"}]
    result = extract_from_workbook_schema(
        [page], schema, {}, store, "AOF")
    assert result[0]["field"] == "AOF Account Holder"


def test_simple_label_extractor_keeps_only_label_for_learning():
    page = ExtractedPage(1, "Customer Name: Alice Example", False, 5)
    result = extract_labeled_candidates([page])
    assert result[0]["value"] == "Alice Example"
    assert result[0]["source_label"] == "Customer Name"
    assert result[0]["source_line"] == "Customer Name: Alice Example"


def test_joint_current_form_scope_matches_combined_workbook_sheet():
    from aofdesk.services.field_extract import detect_form_scope

    page = ExtractedPage(1, "Application for Joint Current Account", False, 6)
    assert detect_form_scope([page], ["Current", "Savings", "Joint Current"]) == "Joint Current"



def test_repeated_identical_pdf_labels_are_never_assigned_by_appearance_order():
    from aofdesk.services.field_extract import extract_from_workbook_schema

    page = ExtractedPage(
        1,
        "Contact Number: 03001111111\nContact Number: 03002222222",
        False,
        6,
    )
    schema = [
        {"field": "Personal Contact", "target_cell": "E20",
         "pdf_label": "Contact Number", "match_mode": "Exact",
         "occurrence": 1, "value_type": "Text"},
        {"field": "Emergency Contact", "target_cell": "E21",
         "pdf_label": "Contact Number", "match_mode": "Exact",
         "occurrence": 1, "value_type": "Text"},
    ]

    results = extract_from_workbook_schema([page], schema)
    by_target = {item["target_cell"]: item for item in results}

    # Repeated occurrences can represent different customer fields. The app
    # must not silently pair the first and second appearance with destinations.
    assert by_target["E20"]["ambiguous"] is True
    assert by_target["E21"]["ambiguous"] is True
    assert by_target["E20"]["value"] == "03001111111"
    assert by_target["E21"]["value"] == "03001111111"



def test_target_specific_learned_alias_does_not_leak_to_duplicate_data_label(tmp_path):
    from aofdesk.services.field_extract import extract_from_workbook_schema

    store = LabelLearningStore(tmp_path / "rules.json")
    store.teach("Alternate Phone", "Phone Number", form="AOF",
                target_sheet="Data", target_cell="E20")
    page = ExtractedPage(1, "Alternate Phone: 03001234567", False, 3)
    schema = [
        {"field": "Phone Number", "target_cell": "E20", "pdf_label": "Primary Contact",
         "match_mode": "Exact", "occurrence": 1, "value_type": "Text"},
        {"field": "Phone Number", "target_cell": "E21", "pdf_label": "Emergency Contact",
         "match_mode": "Exact", "occurrence": 1, "value_type": "Text"},
    ]
    results = extract_from_workbook_schema([page], schema, {}, store, "AOF")
    by_target = {item["target_cell"]: item for item in results}
    assert by_target["E20"]["value"] == "03001234567"
    assert by_target["E21"]["not_found"] is True


def test_detects_minor_savings_form_scope():
    from aofdesk.services.field_extract import detect_form_scope
    from aofdesk.services.pdf_reader import ExtractedPage

    pages = [ExtractedPage(1, "Minor Savings Account opening form", False, 5)]
    assert detect_form_scope(pages, ["Individual Savings", "Minor Savings"]) == "Minor Savings"


def test_layout_extraction_keeps_side_by_side_fields_separate():
    from aofdesk.services.field_extract import extract_from_workbook_schema

    page = ExtractedPage(1, "", False, 8)
    page.word_boxes = [
        (35, 100, 65, 112, "Place"),
        (68, 100, 78, 112, "of"),
        (81, 100, 110, 112, "Birth"),
        (116, 100, 160, 112, "LAHORE"),
        (270, 100, 300, 112, "Date"),
        (303, 100, 315, 112, "of"),
        (318, 100, 345, 112, "Birth"),
        (352, 100, 400, 112, "2000-01-02"),
    ]
    schema = [
        {"field": "Place of Birth", "target_cell": "H10",
         "pdf_label": "Place of Birth", "match_mode": "Exact",
         "occurrence": 1, "value_type": "Text"},
        {"field": "Date of Birth", "target_cell": "H9",
         "pdf_label": "Date of Birth", "match_mode": "Exact",
         "occurrence": 1, "value_type": "Text"},
    ]

    results = extract_from_workbook_schema([page], schema)
    by_target = {item["target_cell"]: item for item in results}
    assert by_target["H10"]["value"] == "LAHORE"
    assert by_target["H9"]["value"] == "2000-01-02"
    assert by_target["H10"]["source"] == "Native PDF text + layout"
    assert by_target["H9"]["source"] == "Native PDF text + layout"


def test_disabled_target_specific_learning_alias_is_not_used(tmp_path):
    from aofdesk.services.field_extract import extract_from_workbook_schema

    store = LabelLearningStore(tmp_path / "rules.json")
    store.teach(
        "Alternate Client Name", "Customer Name", form="AOF",
        target_sheet="Data", target_cell="E7",
    )
    store.set_enabled(0, False)
    page = ExtractedPage(1, "Alternate Client Name: Alice Example", False, 4)
    schema = [{
        "field": "Customer Name", "target_cell": "E7",
        "pdf_label": "Official Name", "match_mode": "Exact",
        "occurrence": 1, "value_type": "Text",
    }]

    result = extract_from_workbook_schema([page], schema, {}, store, "AOF")
    candidate = next(item for item in result if item.get("target_cell") == "E7")
    assert candidate["not_found"] is True


def test_disabled_standalone_learning_rule_is_not_extracted(tmp_path):
    from aofdesk.services.field_extract import extract_from_workbook_schema

    store = LabelLearningStore(tmp_path / "rules.json")
    store.teach(
        "Legacy Extra Label", "Legacy Extra Field", form="AOF",
        target_sheet="Data", target_cell="Z99",
    )
    store.set_enabled(0, False)
    page = ExtractedPage(1, "Legacy Extra Label: Should Not Be Mapped", False, 6)

    result = extract_from_workbook_schema([page], [], {}, store, "AOF")
    assert result == []



def test_legacy_workbook_schema_invalid_occurrence_does_not_select_first_match():
    from aofdesk.services.field_extract import extract_from_workbook_schema

    page = ExtractedPage(1, "Account Number: 1234567890", False, 2)
    result = extract_from_workbook_schema([page], [{
        "field": "Account Number",
        "pdf_label": "Account Number",
        "target_cell": "E6",
        "target_sheet": "Data",
        "occurrence": 1,
        "configuration_warning": "Occurrence must be a positive whole number; verify the PDF_Extractor setting.",
    }])
    candidate = next(item for item in result if item["field"] == "Account Number")
    assert candidate["value"] == ""
    assert candidate["not_found"] is True
    assert "positive whole number" in candidate["validation_error"]


def test_legacy_workbook_schema_preserves_identity_context_and_existing_value():
    from aofdesk.services.field_extract import extract_from_workbook_schema

    page = ExtractedPage(1, "Remitter CNIC: 11111-1111111-1", False, 3)
    result = extract_from_workbook_schema([page], [{
        "field": "Remitter CNIC",
        "pdf_label": "Remitter CNIC",
        "target_cell": "K8",
        "target_sheet": "Data",
        "section_context": "E REMITTNACE ANEXURE 10",
        "data_value": "22222-2222222-2",
    }])
    candidate = next(item for item in result if item["field"] == "Remitter CNIC")
    assert candidate["section_context"] == "E REMITTNACE ANEXURE 10"
    assert candidate["existing_excel_value"] == "22222-2222222-2"
