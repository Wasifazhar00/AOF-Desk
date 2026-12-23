import fitz

from aofdesk.services.nbp_pipeline import is_nbp_aof_pdf


def test_nbp_profile_requires_four_pages_and_nbp_identity(tmp_path):
    path = tmp_path / "nbp.pdf"
    document = fitz.open()
    for index in range(4):
        page = document.new_page()
        if index == 0:
            page.insert_text((40, 40), "National Bank of Pakistan - Account Opening Form")
    document.save(path)
    document.close()
    assert is_nbp_aof_pdf(path)



def test_nbp_title_routes_two_to_six_page_variants(tmp_path):
    for page_count in (2, 6):
        path = tmp_path / f"nbp-{page_count}.pdf"
        document = fitz.open()
        for index in range(page_count):
            page = document.new_page()
            if index == 0:
                page.insert_text((40, 40), "National Bank of Pakistan - Account Opening Form")
        document.save(path)
        document.close()
        assert is_nbp_aof_pdf(path)

def test_other_four_page_pdf_does_not_enter_nbp_pipeline(tmp_path):
    path = tmp_path / "other.pdf"
    document = fitz.open()
    for _ in range(4):
        document.new_page()
    document.save(path)
    document.close()
    assert not is_nbp_aof_pdf(path)




def test_four_column_nbp_layout_maps_both_pairs_and_city_alias(tmp_path):
    from openpyxl import Workbook
    from openpyxl.styles import PatternFill
    from scripts.generate_nbp_fixtures import generate_fixtures
    from aofdesk.services.nbp_pipeline import run_nbp_extraction

    fixture = generate_fixtures(tmp_path / "pdfs")[-1]
    workbook_path = tmp_path / "master.xlsx"
    workbook = Workbook()
    data = workbook.active
    data.title = "Data"
    labels = ("Account Number", "CIF Number", "Mandate of Account",
              "Gender", "Address Line 1", "Address Line 2")
    for row, label in enumerate(labels, start=1):
        data.cell(row, 4, label).fill = PatternFill(fill_type="solid", fgColor="D9EAF7")
        data.cell(row, 5).fill = PatternFill(fill_type="solid", fgColor="FFFFFF")
    catalog = workbook.create_sheet("Labels")
    catalog.append(["Canonical", "Aliases", "Signature", "Urdu"])
    catalog.append(["CIF Number", "CIF No", "", ""])
    catalog.append(["Mandate of Account", "Account Operation Mode", "", ""])
    catalog.append(["Address Line 1", "Present Address", "", ""])
    catalog.append(["Address Line 2", "City", "", ""])
    workbook.save(workbook_path)
    workbook.close()

    result = run_nbp_extraction(fixture, workbook_path)
    candidates = {item["field"]: item for item in result["candidates"]}
    assert candidates["Account Number"]["value"] == "1234567890"
    assert candidates["CIF Number"]["value"] == "98765432"
    assert candidates["Mandate of Account"]["value"] == "Single"
    assert candidates["Gender"]["value"] == "FEMALE"
    assert candidates["Address Line 1"]["value"] == "HOUSE 12 MODEL TOWN"
    assert candidates["Address Line 2"]["value"] == "LAYYAH"
    assert all(item["needs_review"] for item in candidates.values())



def test_schema_recovery_conflict_is_retained_and_not_prefilled():
    from aofdesk.services.nbp_pipeline import _merge_recovered_fields
    from aofdesk.services.nbp_table_extraction import map_nbp_fields_to_schema

    fields = [{
        "english_label": "Account Number", "urdu_label": "اکاؤنٹ نمبر",
        "value": "1234567890", "page": 1, "row_bbox": (10, 10, 200, 30),
        "pairing_confidence": 0.98, "value_confidence": 0.98,
        "source_value": "native_text",
    }]
    recovered = [{
        "english_label": "Account Number", "urdu_label": "",
        "value": "1234567899", "page": 1, "row_bbox": (10, 11, 200, 31),
        "pairing_confidence": 0.94, "value_confidence": 0.94,
        "source_value": "schema_guided_native_text",
    }]
    _merge_recovered_fields(fields, recovered)
    candidate = map_nbp_fields_to_schema(fields, [{
        "field": "Account Number", "pdf_label": "Account Number", "target_cell": "E5",
    }])[0]
    assert fields[0]["recovery_conflict"] is True
    assert candidate["value"] == ""
    assert candidate["recovery_conflict"] is True
    assert candidate["recovery_alternates"][0]["value"] == "1234567899"
    assert "Extraction methods disagree" in candidate["validation_error"]


def test_bilingual_urdu_parenthetical_does_not_create_false_recovery_conflict():
    from aofdesk.services.nbp_pipeline import _merge_recovered_fields

    fields = [{
        "english_label": "Account Type", "urdu_label": "",
        "value": "Current(جاری)", "page": 1,
        "row_bbox": (10, 10, 200, 30), "pairing_confidence": 0.98,
        "value_confidence": 0.98, "source_value": "native_text",
    }]
    recovered = [{
        "english_label": "Account Type", "urdu_label": "",
        "value": "Current", "page": 1,
        "row_bbox": (10, 11, 200, 31), "pairing_confidence": 0.94,
        "value_confidence": 0.94, "source_value": "schema_guided_native_text",
    }]
    _merge_recovered_fields(fields, recovered)
    assert not fields[0].get("recovery_conflict", False)
    assert fields[0]["value"] == "Current(جاری)"



def test_mojibake_urdu_parenthetical_does_not_create_false_recovery_conflict():
    from aofdesk.services.nbp_pipeline import _merge_recovered_fields

    fields = [{
        "english_label": "Account Type", "urdu_label": "",
        "value": "Current(\ufffd\ufffd \ufffd)", "page": 1,
        "row_bbox": (10, 10, 200, 30), "pairing_confidence": 0.98,
        "value_confidence": 0.98, "source_value": "native_text",
    }]
    recovered = [{
        "english_label": "Account Type", "urdu_label": "",
        "value": "Current", "page": 1,
        "row_bbox": (10, 11, 200, 31), "pairing_confidence": 0.94,
        "value_confidence": 0.94, "source_value": "schema_guided_native_text",
    }]
    _merge_recovered_fields(fields, recovered)
    assert not fields[0].get("recovery_conflict", False)
    assert fields[0]["value"] == "Current(\ufffd\ufffd \ufffd)"



def test_unrequested_pdf_fields_are_reported_without_customer_values():
    from aofdesk.services.nbp_pipeline import _unrequested_pdf_fields

    fields = [
        {"english_label": "Account Type", "value": "Current", "page": 1},
        {"english_label": "Branch Code", "value": "1234", "page": 2},
        {"english_label": "Branch Name", "value": "", "page": 2},
    ]
    schema = [{"field": "Account Type", "pdf_label": "Account Type"}]
    found = _unrequested_pdf_fields(fields, schema, {})

    assert [item["label"] for item in found] == ["Branch Code", "Branch Name"]
    assert [item["value_present"] for item in found] == [True, False]
    assert all("value" not in item for item in found)


def test_pipeline_maps_native_english_into_data_schema(tmp_path):
    from openpyxl import Workbook
    from openpyxl.styles import PatternFill
    from scripts.generate_nbp_fixtures import generate_fixtures
    from aofdesk.services.nbp_pipeline import run_nbp_extraction

    fixture = generate_fixtures(tmp_path / "pdfs")[2]
    workbook_path = tmp_path / "master.xlsx"
    workbook = Workbook()
    data = workbook.active
    data.title = "Data"
    label_fill = PatternFill(fill_type="solid", fgColor="D9EAF7")
    value_fill = PatternFill(fill_type="solid", fgColor="FFFFFF")
    for row, label in enumerate(("Account Type", "Account Number", "Email"), start=1):
        data.cell(row, 4, label).fill = label_fill
        data.cell(row, 5).fill = value_fill
    workbook.save(workbook_path)
    workbook.close()

    result = run_nbp_extraction(fixture, workbook_path)
    account_type = next(item for item in result["candidates"]
                        if item["field"] == "Account Type")
    assert account_type["value"] == "Current", "candidate=%r fields=%r schema=%r" % (account_type, result["fields"], result["schema"])
    assert account_type["source"] == "Native PDF text"
    assert account_type["page"] == 1



def test_pipeline_does_not_read_or_return_stale_data_identity(tmp_path, monkeypatch):
    from openpyxl import Workbook
    from openpyxl.styles import PatternFill
    from scripts.generate_nbp_fixtures import generate_fixtures
    from aofdesk.services import workbook_data
    from aofdesk.services.nbp_pipeline import run_nbp_extraction

    fixture = generate_fixtures(tmp_path / "pdfs")[2]
    workbook_path = tmp_path / "master.xlsx"
    workbook = Workbook()
    data = workbook.active
    data.title = "Data"
    data["E6"] = "OLD-ACCOUNT"
    data["E7"] = "Previous Customer"
    data["H8"] = "OLD-CIF"
    data["E13"] = "11111-1111111-1"
    for row, label in enumerate(("Account Type", "Account Number", "Email"), start=1):
        data.cell(row, 4, label).fill = PatternFill(fill_type="solid", fgColor="D9EAF7")
        data.cell(row, 5).fill = PatternFill(fill_type="solid", fgColor="FFFFFF")
    workbook.save(workbook_path)
    workbook.close()

    def fail_if_stale_identity_is_read(_path):
        raise AssertionError("Reusable Data values must not be loaded as an identity baseline.")

    monkeypatch.setattr(workbook_data, "read_master_identity", fail_if_stale_identity_is_read)
    result = run_nbp_extraction(fixture, workbook_path)
    assert "master_identity" not in result


def test_branch_header_splits_code_and_name_without_ambiguity():
    from aofdesk.services.nbp_pipeline import _branch_header_fields
    from aofdesk.services.nbp_table_extraction import map_nbp_fields_to_schema

    fields = _branch_header_fields(
        "SPECIMEN SIGNATURE CARD\n\nBranch: 1894 - CHOWK AZAM-LAYYAH ROAD     Date: 09-12-2026",
        4,
    )
    assert [(item["english_label"], item["value"]) for item in fields] == [
        ("Branch Code", "1894"),
        ("Branch Name", "CHOWK AZAM"),
    ]
    schema = [
        {"field": "Branch Name", "pdf_label": "Branch", "target_cell": "H6"},
        {"field": "Branch Code", "pdf_label": "Branch", "target_cell": "H7"},
    ]
    candidates = map_nbp_fields_to_schema(fields, schema)
    assert [item["value"] for item in candidates] == [
        "CHOWK AZAM", "1894"
    ]
    assert not any(item["ambiguous"] for item in candidates)


def test_only_workbook_configured_verify_only_fields_are_shown():
    from aofdesk.services.nbp_pipeline import _review_only_candidates

    fields = [
        {"english_label": "Account Operation Mode", "value": "Single", "page": 2,
         "pairing_confidence": 1.0},
        {"english_label": "Next of Kin Name", "value": "SAMPLE PERSON", "page": 2,
         "pairing_confidence": 1.0},
        {"english_label": "Next of Kin CNIC", "value": "12345-1234567-1", "page": 2,
         "pairing_confidence": 1.0},
        {"english_label": "Name on Debit Card", "value": "SAMPLE PERSON", "page": 2,
         "pairing_confidence": 1.0},
        {"english_label": "IBAN", "value": "PK00TEST0000000000000000", "page": 2,
         "pairing_confidence": 1.0},
    ]
    configured = [
        {"field": "Account Operation Mode", "pdf_label": "Account Operation Mode",
         "target_cell": "(verify only)", "occurrence": 1, "value_type": "Text"},
        {"field": "Next of Kin Name", "pdf_label": "Next of Kin Name",
         "target_cell": "(verify only)", "occurrence": 1, "value_type": "Text"},
    ]
    candidates = _review_only_candidates(fields, configured, {"IBAN": ["IBAN"]})
    assert [item["field"] for item in candidates] == [
        "Account Operation Mode", "Next of Kin Name"
    ]
    assert [item["value"] for item in candidates] == ["Single", "SAMPLE PERSON"]
    assert all(item["review_only"] for item in candidates)
    assert all(item["target_cell"] == "" for item in candidates)


def test_review_only_skips_same_source_already_assigned_to_data_but_keeps_other_occurrence():
    from aofdesk.services.nbp_pipeline import _review_only_candidates

    fields = [
        {"english_label": "Account Operation Mode", "value": "Single", "page": 2,
         "row_bbox": (10, 10, 80, 20), "pairing_confidence": 1.0},
        {"english_label": "Title of Account", "value": "TITLE", "page": 1,
         "row_bbox": (10, 30, 80, 40), "pairing_confidence": 1.0},
        {"english_label": "Title of Account", "value": "TITLE", "page": 4,
         "row_bbox": (10, 50, 80, 60), "pairing_confidence": 1.0},
    ]
    configured = [
        {"field": "Account Operation Mode", "pdf_label": "Account Operation Mode",
         "target_cell": "(verify only)", "occurrence": 1, "value_type": "Text"},
        {"field": "Title of Account (page 4 copy)", "pdf_label": "Title of Account",
         "target_cell": "(verify only)", "occurrence": 2, "value_type": "Text"},
    ]
    data_schema = [
        {"field": "Mandate of Account", "pdf_label": "Account Operation Mode",
         "target_cell": "H22", "occurrence": 1},
        {"field": "Title of Account", "pdf_label": "Title of Account",
         "target_cell": "E5", "occurrence": 1},
    ]
    candidates = _review_only_candidates(fields, configured, {}, data_schema)
    assert [item["field"] for item in candidates] == ["Title of Account (page 4 copy)"]
    assert candidates[0]["page"] == 4


def test_learning_urdu_alias_and_field_type_hint_are_used_for_mapping_and_validation(tmp_path):
    from aofdesk.services.learning import LabelLearningStore
    from aofdesk.services.nbp_table_extraction import map_nbp_fields_to_schema

    store = LabelLearningStore(tmp_path / "rules.json")
    store.teach("Printed CNIC", "National ID", form="NBP", target_sheet="Data",
                target_cell="E13", urdu_alias="شناختی نمبر", field_type="CNIC")
    fields = [{
        "english_label": "Unknown printed heading",
        "urdu_label": "شناختی نمبر",
        "value": "not-a-cnic",
        "page": 1,
        "row_bbox": (10, 10, 100, 20),
        "pairing_confidence": 1.0,
        "english_confidence": 1.0,
        "value_confidence": 1.0,
    }]
    schema = [{
        "field": "National ID",
        "pdf_label": "ID",
        "target_cell": "E13",
        "target_sheet": "Data",
        "value_type": "Text",
        "occurrence": 1,
    }]
    candidates = map_nbp_fields_to_schema(fields, schema, learning_store=store, form="NBP")
    assert candidates[0]["value"] == ""
    assert candidates[0]["value_type"] == "CNIC"
    assert candidates[0]["validation_error"]


def test_unrequested_account_opening_date_is_removed_before_mapping():
    from aofdesk.services.nbp_pipeline import _exclude_unrequested_fields

    fields = [
        {"english_label": "Account Opening Date", "value": "09-12-2026", "page": 1},
        {"english_label": "Date of Account Opening", "value": "09-12-2026", "page": 1},
        {"english_label": "Account Number", "value": "1234567890", "page": 1},
        {"english_label": "Branch Date", "value": "09-12-2026", "page": 4},
    ]
    result = _exclude_unrequested_fields(fields)
    assert [item["english_label"] for item in result] == [
        "Account Number", "Branch Date"
    ]


def test_branch_name_is_normalized_to_chowk_azam():
    from aofdesk.services.nbp_pipeline import _branch_header_fields

    fields = _branch_header_fields("Branch: 1894 - CHOWK AZAM-LAYYAH ROAD", 4)
    assert [(item["english_label"], item["value"]) for item in fields] == [
        ("Branch Code", "1894"),
        ("Branch Name", "CHOWK AZAM"),
    ]


def test_address_line_one_is_trimmed_when_city_is_separately_mapped():
    from aofdesk.services.nbp_pipeline import _split_address_line_candidates

    candidates = [
        {"field": "Address Line 1", "value": "WARD NO 4 FATEH PUR ROAD CHOWK AZAM LAYYAH",
         "source_label": "Present Address"},
        {"field": "Address Line 2 (City / Tehsil)", "value": "LAYYAH"},
    ]
    _split_address_line_candidates(candidates)
    assert candidates[0]["value"] == "WARD NO 4 FATEH PUR ROAD CHOWK AZAM"
    assert candidates[1]["value"] == "LAYYAH"


def test_prepopulated_data_identity_is_not_an_extraction_blocker():
    # Existing Data values are replaced for a new customer after candidate
    # review; identity reconciliation is reserved for mixing PDFs in-session.
    from aofdesk.services.reconcile import compare_identity

    incoming = {
        "account_number": "NEW-ACCOUNT",
        "cif": "NEW-CIF",
        "cnic": "22222-2222222-2",
    }
    # This confirms that a real conflict can still be detected when comparing
    # two PDFs in one session; the UI no longer compares against workbook data.
    result = compare_identity(
        {"account_number": "OLDER-ACCOUNT", "cif": "OLDER-CIF",
         "cnic": "11111-1111111-1"},
        incoming,
    )
    assert result["blocked"] is True
    assert set(result["conflicts"]) == {"account_number", "cif", "cnic"}

def test_address_city_suffix_requires_a_token_separator():
    from aofdesk.services.nbp_pipeline import _split_address_line_candidates

    candidates = [
        {"field": "Address Line 1", "value": "MALAYYAH STREET"},
        {"field": "Address Line 2 (City / Tehsil)", "value": "LAYYAH"},
    ]
    _split_address_line_candidates(candidates)
    assert candidates[0]["value"] == "MALAYYAH STREET"

    candidates = [
        {"field": "Address Line 1", "value": "WARD 4, LAYYAH"},
        {"field": "Address Line 2 (City / Tehsil)", "value": "LAYYAH"},
    ]
    _split_address_line_candidates(candidates)
    assert candidates[0]["value"] == "WARD 4"

def test_image_only_nbp_pdf_uses_matching_data_schema(monkeypatch, tmp_path):
    import aofdesk.services.nbp_pipeline as pipeline

    path = tmp_path / "scanned-aof.pdf"
    document = fitz.open()
    for _ in range(4):
        document.new_page()
    document.save(path)
    document.close()
    monkeypatch.setattr(pipeline, "read_data_extraction_schema", lambda _path: [
        {"field": "Account Number", "pdf_label": "Account Number"},
        {"field": "CNIC", "pdf_label": "CNIC"},
        {"field": "Branch Code", "pdf_label": "Branch"},
    ])
    assert pipeline.is_nbp_aof_pdf(path, tmp_path / "nbp.xlsx")


def test_image_only_unrelated_pdf_does_not_use_nbp_pipeline(monkeypatch, tmp_path):
    import aofdesk.services.nbp_pipeline as pipeline

    path = tmp_path / "scanned-other.pdf"
    document = fitz.open()
    for _ in range(4):
        document.new_page()
    document.save(path)
    document.close()
    monkeypatch.setattr(pipeline, "read_data_extraction_schema", lambda _path: [
        {"field": "Customer Name", "pdf_label": "Name"},
        {"field": "Address", "pdf_label": "Address"},
    ])
    assert not pipeline.is_nbp_aof_pdf(path, tmp_path / "other.xlsx")


def test_scanned_aof_routing_accepts_sparse_native_text_and_schema_aliases(monkeypatch, tmp_path):
    import aofdesk.services.nbp_pipeline as pipeline

    path = tmp_path / "scanned-aof-with-stamps.pdf"
    document = fitz.open()
    for index in range(4):
        page = document.new_page()
        if index in (0, 2):
            page.insert_text((30, 30), f"Page {index + 1}")
    document.save(path)
    document.close()
    monkeypatch.setattr(pipeline, "read_data_extraction_schema", lambda _path: [
        {"field": "Account No", "pdf_label": "Acct No"},
        {"field": "Customer Name", "pdf_label": "Applicant Name"},
        {"field": "Mobile No", "pdf_label": "Cell No"},
    ])
    assert pipeline.is_nbp_aof_pdf(path, tmp_path / "nbp.xlsx")


def test_scanned_aof_routing_rejects_substantial_unrelated_native_text(monkeypatch, tmp_path):
    import aofdesk.services.nbp_pipeline as pipeline

    path = tmp_path / "native-unrelated.pdf"
    document = fitz.open()
    for index in range(4):
        page = document.new_page()
        page.insert_text((30, 30), ("General customer application information " * 8) + str(index))
    document.save(path)
    document.close()
    monkeypatch.setattr(pipeline, "read_data_extraction_schema", lambda _path: [
        {"field": "Account No", "pdf_label": "Account No"},
        {"field": "Customer Name", "pdf_label": "Customer Name"},
        {"field": "Mobile No", "pdf_label": "Mobile No"},
    ])
    assert not pipeline.is_nbp_aof_pdf(path, tmp_path / "nbp.xlsx")


def test_complete_one_line_address_is_split_across_two_data_fields_without_loss():
    from aofdesk.services.nbp_pipeline import _split_address_line_candidates

    candidates = [
        {"field": "Address Line 1", "value": "HOUSE 12, MODEL TOWN, LAYYAH",
         "source_label": "Present Address", "page": 1, "confidence": 98},
        {"field": "Address Line 2", "value": "", "not_found": True},
    ]
    _split_address_line_candidates(candidates)

    assert candidates[0]["value"] == "HOUSE 12,"
    assert candidates[1]["value"] == "MODEL TOWN, LAYYAH"
    assert candidates[0]["address_original_value"] == "HOUSE 12, MODEL TOWN, LAYYAH"
    assert candidates[1]["address_original_value"] == "HOUSE 12, MODEL TOWN, LAYYAH"
    assert candidates[1]["not_found"] is False
    assert candidates[1]["source"] == "Split from complete PDF address"
    assert (candidates[0]["value"] + " " + candidates[1]["value"]).replace(" ", " ") == "HOUSE 12, MODEL TOWN, LAYYAH"


def test_one_line_address_without_punctuation_splits_at_word_boundary():
    from aofdesk.services.nbp_pipeline import _split_address_line_candidates

    candidates = [
        {"field": "Address Line 1", "value": "HOUSE 12 MODEL TOWN NEAR MAIN ROAD"},
        {"field": "Address Line 2", "value": "", "not_found": True},
    ]
    _split_address_line_candidates(candidates)
    assert candidates[0]["value"] and candidates[1]["value"]
    assert " ".join((candidates[0]["value"] + " " + candidates[1]["value"]).split()) == (
        "HOUSE 12 MODEL TOWN NEAR MAIN ROAD"
    )


def test_address_split_does_not_overwrite_an_existing_separate_city():
    from aofdesk.services.nbp_pipeline import _split_address_line_candidates

    candidates = [
        {"field": "Address Line 1", "value": "HOUSE 12, MODEL TOWN, LAYYAH"},
        {"field": "Address Line 2", "value": "LAYYAH"},
    ]
    _split_address_line_candidates(candidates)
    assert candidates[0]["value"] == "HOUSE 12, MODEL TOWN"
    assert candidates[1]["value"] == "LAYYAH"



def test_invalid_verify_only_occurrence_is_visible_as_review_warning():
    from aofdesk.services.nbp_pipeline import _review_only_candidates

    fields = [{
        "english_label": "CNIC Number",
        "urdu_label": "شناختی کارڈ نمبر",
        "value": "12345-1234567-1",
        "page": 1,
        "row_bbox": (1, 1, 100, 20),
        "pairing_confidence": 0.99,
        "english_confidence": 0.99,
        "value_confidence": 0.99,
    }]
    configured = [{
        "field": "CNIC Number",
        "pdf_label": "CNIC Number",
        "target_cell": "Verify Only",
        "occurrence": "second",
    }]
    result = _review_only_candidates(fields, configured, {})

    assert len(result) == 1
    assert result[0]["review_only"] is True
    assert result[0]["not_found"] is True
    assert result[0]["value"] == ""
    assert "positive whole number" in result[0]["validation_error"]


def test_account_opening_date_is_retained_when_workbook_schema_maps_it():
    from aofdesk.services.nbp_pipeline import _exclude_unrequested_fields

    fields = [
        {"english_label": "Account Opening Date", "value": "2026-12-01"},
        {"english_label": "Date of Account Opening", "value": "2026-12-02"},
    ]
    schema = [{"field": "Account Opening Date", "target_cell": "E20"}]
    result = _exclude_unrequested_fields(fields, schema)
    assert [item["english_label"] for item in result] == ["Account Opening Date"]


def test_account_opening_date_remains_excluded_without_workbook_destination():
    from aofdesk.services.nbp_pipeline import _exclude_unrequested_fields

    fields = [{"english_label": "Account Opening Date", "value": "2026-12-01"}]
    assert _exclude_unrequested_fields(fields, []) == []
