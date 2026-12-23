import fitz
import pytest

from aofdesk.services.nbp_table_extraction import (
    INLINE_PATTERN, extract_acroform_fields, is_urdu_char, split_cell_scripts,
)


def test_urdu_unicode_ranges_are_recognized():
    assert is_urdu_char("ا")
    assert is_urdu_char("ﮐ")
    assert not is_urdu_char("A")


def test_geometry_gap_threshold_adapts_to_compact_table_columns():
    from aofdesk.services.nbp_table_extraction import _rows_from_word_boxes

    words = [
        (0, 10, 20, 20, "Account"),
        (22, 10, 40, 20, "Number"),
        (52, 10, 72, 20, "123456"),
        (84, 10, 104, 20, "Branch"),
        (106, 10, 126, 20, "Code"),
        (138, 10, 158, 20, "00123"),
    ]
    rows = _rows_from_word_boxes(words)
    assert len(rows) == 1
    assert [text for text, _bbox in rows[0]] == [
        "Account Number", "123456", "Branch Code", "00123",
    ]


def test_schema_label_tokenizer_preserves_urdu_aliases():
    from aofdesk.services.nbp_table_extraction import _schema_label_tokens

    assert _schema_label_tokens("رقم الحساب") == ["رقم", "الحساب"]
    assert _schema_label_tokens("CNIC نمبر") == ["cnic", "نمبر"]


def test_pattern_c_regex_and_section_pattern_d():
    match = INLINE_PATTERN.match("Account Type: Current(اکاؤنٹ کی قسم)")
    assert match
    assert match.group("eng") == "Account Type"
    assert match.group("val") == "Current"
    assert match.group("urd") == "اکاؤنٹ کی قسم"
    assert not INLINE_PATTERN.match("SPECIMEN SIGNATURE CARD(دستخط)")


def test_split_cell_uses_character_script_not_spaces():
    class ScriptPage:
        def get_text(self, mode, **kwargs):
            assert mode == "rawdict"
            text = "AccountNumberاکاؤنٹ نمبر"
            chars = [
                {"c": char, "bbox": (30 + index * 4, 27, 34 + index * 4, 44)}
                for index, char in enumerate(text)
            ]
            return {"blocks": [{"lines": [{"spans": [{"chars": chars}]}]}]}

    parts = split_cell_scripts(ScriptPage(), (20, 20, 260, 55))
    assert "AccountNumber" in parts.english
    assert "اکاؤنٹ" in parts.urdu
    assert parts.urdu_bbox is not None


def test_acroform_reader_returns_empty_for_pdf_without_widgets(tmp_path):
    path = tmp_path / "plain.pdf"
    doc = fitz.open()
    doc.new_page()
    doc.save(path)
    doc.close()
    assert extract_acroform_fields(str(path)) == []



class FakeTablePage:
    def get_text(self, mode, **kwargs):
        if mode != "rawdict":
            return ""
        text = "Account Numberاکاؤنٹ نمبر"
        chars = []
        for index, char in enumerate(text):
            chars.append({"c": char, "bbox": (10 + index, 10, 11 + index, 20)})
        return {"blocks": [{"lines": [{"spans": [{"chars": chars}]}]}]}


def test_pattern_a_keeps_empty_value_and_page_provenance():
    from aofdesk.services.nbp_table_extraction import pair_table_row
    fields = pair_table_row(
        FakeTablePage(), 4,
        [("Account Numberاکاؤنٹ نمبر", (0, 0, 100, 20)), ("", (100, 0, 300, 20))],
        (0, 0, 300, 20),
    )
    assert len(fields) == 1
    assert fields[0]["english_label"] == "Account Number"
    assert fields[0]["value"] == ""
    assert fields[0]["page"] == 4
    assert fields[0]["source_english"] == "text"
    assert fields[0]["row_bbox"] == (0, 0, 300, 20)


def test_pattern_b_pairs_both_label_value_pairs():
    from aofdesk.services.nbp_table_extraction import pair_table_row
    fields = pair_table_row(
        FakeTablePage(), 2,
        [
            ("Name نام", (0, 0, 80, 20)), ("Alice", (80, 0, 150, 20)),
            ("Mobile موبائل نمبر", (150, 0, 230, 20)), ("03001234567", (230, 0, 320, 20)),
        ],
        (0, 0, 320, 20),
    )
    assert [field["value"] for field in fields] == ["Alice", "03001234567"]
    assert [field["page"] for field in fields] == [2, 2]


def test_pattern_c_emits_inline_value_and_pattern_d_is_skipped():
    from aofdesk.services.nbp_table_extraction import pair_table_row
    page = FakeTablePage()
    field = pair_table_row(
        page, 1, [("Account Type: Current(اکاؤنٹ کی قسم)", (0, 0, 300, 20))],
        (0, 0, 300, 20),
    )
    section = pair_table_row(
        page, 4, [("SPECIMEN SIGNATURE CARD(دستخط)", (0, 0, 300, 20))],
        (0, 0, 300, 20),
    )
    assert field[0]["english_label"] == "Account Type"
    assert field[0]["value"] == "Current"
    assert field[0]["urdu_label"] == "اکاؤنٹ کی قسم"
    assert section == []



def test_schema_mapping_keeps_empty_values_and_repeated_page_provenance():
    from aofdesk.services.nbp_table_extraction import map_nbp_fields_to_schema

    schema = [
        {"field": "Title of Account", "pdf_label": "Title of Account",
         "target_cell": "E4", "occurrence": 1},
        {"field": "Account Number", "pdf_label": "Account Number",
         "target_cell": "E5", "occurrence": 1},
        {"field": "Email", "pdf_label": "Email", "target_cell": "E6"},
    ]
    fields = [
        {"english_label": "Title of Account", "urdu_label": "اکاؤنٹ ٹائٹل",
         "value": "Ali Khan", "page": 1, "pairing_confidence": 0.95,
         "source_english": "text", "source_urdu": "ocr", "source_value": "text",
         "row_bbox": (1, 1, 10, 10)},
        {"english_label": "Account Number", "urdu_label": "اکاؤنٹ نمبر",
         "value": "1234567890", "page": 1, "pairing_confidence": 0.95,
         "source_english": "text", "source_urdu": "ocr", "source_value": "text",
         "row_bbox": (1, 20, 10, 30)},
        {"english_label": "Email", "urdu_label": "ای میل",
         "value": "", "page": 2, "pairing_confidence": 0.95,
         "source_english": "text", "source_urdu": "ocr", "source_value": "text",
         "row_bbox": (1, 40, 10, 50)},
        {"english_label": "Title of Account", "urdu_label": "اکاؤنٹ ٹائٹل",
         "value": "Ali Khan", "page": 4, "pairing_confidence": 0.95,
         "source_english": "text", "source_urdu": "ocr", "source_value": "text",
         "row_bbox": (1, 60, 10, 70)},
    ]
    candidates = map_nbp_fields_to_schema(fields, schema)
    assert [candidate["page"] for candidate in candidates] == [1, 1, 2]
    assert candidates[2]["value"] == ""
    assert candidates[2]["not_found"] is False
    assert [item["page"] for item in candidates[0]["source_occurrences"]] == [1, 4]
    assert candidates[0]["source_urdu"] == "ocr"


def test_pairing_confidence_is_independent_from_urdu_ocr_score(monkeypatch):
    import aofdesk.services.nbp_table_extraction as extraction
    from aofdesk.services.nbp_table_extraction import CellParts, pair_table_row

    monkeypatch.setattr(
        extraction, "_cached_cell_parts",
        lambda *_args, **_kwargs: CellParts(
            english="Account Number", urdu="Ωβ",
            english_bbox=(0, 0, 35, 20), urdu_bbox=(40, 0, 60, 20),
        ),
    )
    fields = pair_table_row(
        None, 1,
        [("Account NumberΩβ", (0, 0, 100, 20)), ("1234567890", (100, 0, 200, 20))],
        (0, 0, 200, 20),
        ocr_reader=lambda *_: {"text": "اکاؤنٹ نمبر", "confidence": 32},
    )
    assert 0.0 < fields[0]["pairing_confidence"] <= 1.0
    assert fields[0]["pairing_confidence"] != 0.95
    assert fields[0]["urdu_confidence"] == 32
    assert fields[0]["source_urdu"] == "ocr"

def test_cell_parts_captures_inline_pattern_c_value(tmp_path):
    from scripts.generate_nbp_fixtures import generate_fixtures
    from aofdesk.services.nbp_table_extraction import split_cell_scripts

    fixture = generate_fixtures(tmp_path)[2]
    with fitz.open(fixture) as document:
        page = document[0]
        blocks = page.get_text("dict")["blocks"]
        line = next(
            line for block in blocks for line in block.get("lines", [])
            if "Account Type:" in "".join(span.get("text", "") for span in line.get("spans", []))
        )
        parts = split_cell_scripts(page, line["bbox"])
    assert parts.english == "Account Type"
    assert parts.value == "Current"


def test_three_column_row_keeps_unpaired_final_label_as_blank():
    from aofdesk.services.nbp_table_extraction import pair_table_row

    fields = pair_table_row(
        None, 2,
        [("Designation", None), ("AIRMAN", None), ("No. of years in Employment", None)],
        (1, 1, 20, 20),
    )
    assert len(fields) == 2
    assert fields[0]["value"] == "AIRMAN"
    assert fields[1]["english_label"] == "No. of years in Employment"
    assert fields[1]["value"] == ""
    assert fields[1]["page"] == 2


def test_garbled_urdu_font_run_isolated_even_without_arabic_unicode():
    from aofdesk.services.nbp_table_extraction import split_cell_scripts

    class FontRunPage:
        def get_text(self, mode, **kwargs):
            assert mode == "rawdict"
            def chars(text, x):
                return [
                    {"c": char, "bbox": (x + index * 4, 20, x + index * 4 + 4, 34)}
                    for index, char in enumerate(text)
                ]
            return {"blocks": [{"lines": [{"spans": [
                {"font": "Helvetica", "chars": chars("Account Number", 10)},
                {"font": "Arial", "chars": chars("έΑϣϧ", 90)},
            ]}]}]}

    parts = split_cell_scripts(FontRunPage(), (0, 0, 220, 40))
    assert parts.english == "Account Number"
    assert parts.urdu == "έΑϣϧ"
    assert parts.urdu_bbox is not None


def test_table_rows_collapses_repeated_colspan_geometry_without_losing_blank_value():
    from types import SimpleNamespace
    from aofdesk.services.nbp_table_extraction import _table_rows

    label = (10.0, 10.0, 100.0, 30.0)
    wide_value = (100.0, 10.0, 300.0, 30.0)

    class Table:
        rows = [SimpleNamespace(cells=[label, wide_value, wide_value, wide_value])]

        def extract(self):
            return [["Account Number", "", "", ""]]

    class Page:
        def find_tables(self):
            return SimpleNamespace(tables=[Table()])

    rows = _table_rows(Page())
    assert rows == [[("Account Number", label), ("", wide_value)]]


def test_table_rows_preserves_two_independent_label_value_pairs():
    from types import SimpleNamespace
    from aofdesk.services.nbp_table_extraction import _table_rows

    rects = [
        (0.0, 0.0, 50.0, 20.0),
        (50.0, 0.0, 100.0, 20.0),
        (100.0, 0.0, 150.0, 20.0),
        (150.0, 0.0, 200.0, 20.0),
    ]

    class Table:
        rows = [SimpleNamespace(cells=rects)]

        def extract(self):
            return [["Name", "Ali", "Mobile", "03001234567"]]

    class Page:
        def find_tables(self):
            return SimpleNamespace(tables=[Table()])

    rows = _table_rows(Page())
    assert [text for text, _ in rows[0]] == ["Name", "Ali", "Mobile", "03001234567"]
    assert [bbox for _, bbox in rows[0]] == rects



def test_specific_alias_wins_over_a_shared_generic_alias():
    from aofdesk.services.nbp_table_extraction import map_nbp_fields_to_schema

    schema = [
        {"field": "Branch Name", "pdf_label": "Branch", "target_cell": "H6"},
        {"field": "Branch Code", "pdf_label": "Branch", "target_cell": "H7"},
    ]
    fields = [
        {"english_label": "Branch Name", "value": "CHOWK AZAM", "page": 4,
         "pairing_confidence": 1.0, "source_value": "text"},
        {"english_label": "Branch Code", "value": "1894", "page": 4,
         "pairing_confidence": 1.0, "source_value": "text"},
    ]
    candidates = map_nbp_fields_to_schema(fields, schema)
    assert [item["value"] for item in candidates] == ["CHOWK AZAM", "1894"]
    assert not any(item["ambiguous"] for item in candidates)



def test_business_only_fields_do_not_inherit_employer_name_for_salaried_customer():
    from aofdesk.services.nbp_table_extraction import map_nbp_fields_to_schema

    fields = [
        {"english_label": "Occupation", "value": "Defence Forces Employee", "page": 1,
         "pairing_confidence": 0.95},
        {"english_label": "Consumer Segment",
         "value": "Consumer-SALARIED PERSON - GOVERNMENT", "page": 1,
         "pairing_confidence": 0.95},
        {"english_label": "Employer Name", "value": "PAK AIR FORCE", "page": 1,
         "pairing_confidence": 0.95},
    ]
    schema = [
        {"field": "Name of Customer's Business", "pdf_label": "Employer Name",
         "target_cell": "E8", "value_type": "BusinessName"},
        {"field": "Nature of Customer's Business", "pdf_label": "Employer Name",
         "target_cell": "E11", "value_type": "BusinessNature"},
    ]
    candidates = map_nbp_fields_to_schema(fields, schema)
    assert candidates[0]["not_applicable"] is False
    assert candidates[0]["applicability_hint"] == "suggested_not_applicable"
    assert candidates[0]["needs_review"] is True
    assert "Defence Forces Employee" in candidates[0]["applicability_evidence"]
    assert candidates[0]["value"] == ""
    assert candidates[1]["applicability_hint"] == "suggested_not_applicable"
    assert candidates[1]["needs_review"] is True
    assert candidates[1]["value"] == ""


def test_business_fields_without_any_customer_context_are_not_assumed_inapplicable():
    from aofdesk.services.nbp_table_extraction import map_nbp_fields_to_schema

    schema = [
        {"field": "Business Name", "pdf_label": "Employer Name",
         "target_cell": "E8", "value_type": "BusinessName"},
        {"field": "Nature of Business", "pdf_label": "Employer Name",
         "target_cell": "E11", "value_type": "BusinessNature"},
    ]
    candidates = map_nbp_fields_to_schema([], schema)
    assert all(item["not_found"] is True for item in candidates)
    assert all(item["not_applicable"] is False for item in candidates)
    assert all(item["needs_review"] is True for item in candidates)


def test_explicit_not_applicable_value_is_flagged_but_not_inferred():
    from aofdesk.services.nbp_table_extraction import map_nbp_fields_to_schema

    schema = [{"field": "Spouse Name", "pdf_label": "Spouse Name", "target_cell": "E18"}]
    fields = [{
        "english_label": "Spouse Name", "value": "Not Applicable", "page": 1,
        "pairing_confidence": 0.95, "source_value": "text",
    }]
    candidate = map_nbp_fields_to_schema(fields, schema)[0]
    assert candidate["not_applicable"] is True
    assert candidate["value"] == ""
    assert candidate["applicability_evidence"] == "Not Applicable"
    assert candidate["needs_review"] is True


def test_blank_field_is_not_inferred_to_be_not_applicable():
    from aofdesk.services.nbp_table_extraction import map_nbp_fields_to_schema

    schema = [{"field": "Spouse Name", "pdf_label": "Spouse Name", "target_cell": "E18"}]
    fields = [{
        "english_label": "Spouse Name", "value": "", "page": 1,
        "pairing_confidence": 0.95, "source_value": "text",
    }]
    candidate = map_nbp_fields_to_schema(fields, schema)[0]
    assert candidate["not_applicable"] is False
    assert candidate["not_found"] is False
    assert candidate["needs_review"] is True


def test_vertical_pairing_warning_is_retained_for_review(monkeypatch):
    import aofdesk.services.nbp_table_extraction as extraction
    from aofdesk.services.nbp_table_extraction import CellParts, pair_table_row

    monkeypatch.setattr(
        extraction, "_cached_cell_parts",
        lambda *_args, **_kwargs: CellParts(
            english="Account Number", english_bbox=(0, 0, 40, 10),
        ),
    )
    fields = pair_table_row(
        None, 1,
        [("Account Number", (0, 0, 40, 10)), ("1234567890", (45, 20, 100, 30))],
        (0, 0, 100, 30),
    )
    assert fields[0]["pairing_warning"]
    assert fields[0]["needs_review"] is True


def test_urdu_ocr_disagreement_is_carried_to_the_review_candidate():
    from aofdesk.services.nbp_table_extraction import map_nbp_fields_to_schema

    schema = [{"field": "Account Number", "pdf_label": "Account Number", "target_cell": "E5"}]
    fields = [{
        "english_label": "Account Number", "urdu_label": "اکاؤنٹ نمبر",
        "urdu_disagreement": True, "urdu_alternates": ["اکاؤنٹ نام"],
        "value": "1234567890", "page": 1, "pairing_confidence": 0.95,
        "source_english": "text", "source_urdu": "ocr", "source_value": "text",
        "row_bbox": (1, 1, 10, 10),
    }]
    candidate = map_nbp_fields_to_schema(fields, schema)[0]
    assert candidate["urdu_disagreement"] is True
    assert candidate["urdu_alternates"] == ["اکاؤنٹ نام"]


def test_shared_generic_name_label_is_not_copied_to_multiple_destinations():
    from aofdesk.services.nbp_table_extraction import map_nbp_fields_to_schema

    schema = [
        {"field": "Customer Name", "pdf_label": "Name", "target_cell": "E7"},
        {"field": "Debit Card Name", "pdf_label": "Name", "target_cell": "E22"},
    ]
    fields = [{
        "english_label": "Name", "value": "ALI KHAN", "page": 1,
        "pairing_confidence": 1.0, "source_value": "text",
    }]
    candidates = map_nbp_fields_to_schema(fields, schema)
    assert all(item["ambiguous"] for item in candidates)
    assert all(item["value"] == "" for item in candidates)
    assert all("occurrence" in item["validation_error"] for item in candidates)


def test_account_number_and_iban_are_kept_in_their_own_fields():
    from aofdesk.services.nbp_table_extraction import map_nbp_fields_to_schema

    schema = [
        {"field": "Account Number", "pdf_label": "Account Number", "target_cell": "E6"},
        {"field": "IBAN", "pdf_label": "IBAN", "target_cell": "E7"},
    ]
    fields = [
        {"english_label": "Account Number", "value": "4520105044", "page": 1,
         "pairing_confidence": 1.0, "source_value": "text"},
        {"english_label": "IBAN", "value": "PK83NBPA1894004520105044", "page": 2,
         "pairing_confidence": 1.0, "source_value": "text"},
    ]
    candidates = map_nbp_fields_to_schema(fields, schema)
    assert [item["value"] for item in candidates] == [
        "4520105044", "PK83NBPA1894004520105044"
    ]
    assert not any(item.get("validation_error") for item in candidates)


def test_cnic_relationship_and_debit_card_fields_reject_wrong_labels_and_values():
    from aofdesk.services.nbp_table_extraction import map_nbp_fields_to_schema

    schema = [
        {"field": "CNIC", "pdf_label": "Name", "target_cell": "E13"},
        {"field": "Relationship", "pdf_label": "Contact Name", "target_cell": "E20"},
        {"field": "Debit Card Name", "pdf_label": "Name", "target_cell": "E22"},
    ]
    fields = [
        {"english_label": "Name", "value": "ALI KHAN", "page": 1,
         "pairing_confidence": 1.0},
        {"english_label": "Contact Name", "value": "ALI KHAN", "page": 1,
         "pairing_confidence": 1.0},
    ]
    candidates = map_nbp_fields_to_schema(fields, schema)
    by_target = {item["target_cell"]: item for item in candidates}
    assert by_target["E13"]["value"] == ""
    assert "CNIC" in by_target["E13"]["validation_error"]
    assert by_target["E20"]["value"] == ""
    assert "relationship" in by_target["E20"]["validation_error"]
    assert by_target["E22"]["value"] == ""
    assert "card-specific" in by_target["E22"]["validation_error"]


def test_distinct_occurrence_rules_allow_repeated_generic_labels():
    from aofdesk.services.nbp_table_extraction import map_nbp_fields_to_schema

    schema = [
        {"field": "Primary Contact Name", "pdf_label": "Name",
         "target_cell": "E20", "occurrence": 1},
        {"field": "Emergency Contact Name", "pdf_label": "Name",
         "target_cell": "E21", "occurrence": 2},
    ]
    fields = [
        {"english_label": "Name", "value": "PRIMARY PERSON", "page": 1,
         "pairing_confidence": 1.0},
        {"english_label": "Name", "value": "EMERGENCY PERSON", "page": 2,
         "pairing_confidence": 1.0},
    ]
    candidates = map_nbp_fields_to_schema(fields, schema)
    assert [item["value"] for item in candidates] == [
        "PRIMARY PERSON", "EMERGENCY PERSON"
    ]
    assert not any(item["ambiguous"] for item in candidates)


def test_mandate_uses_account_operation_mode_not_customer_type():
    from aofdesk.services.nbp_table_extraction import map_nbp_fields_to_schema

    schema = [{
        "field": "Mandate of Account", "pdf_label": "Account Operation Mode",
        "target_cell": "H22",
    }]
    fields = [
        {"english_label": "Customer Type", "value": "Individual", "page": 1,
         "pairing_confidence": 1.0},
        {"english_label": "Account Operation Mode", "value": "Single", "page": 2,
         "pairing_confidence": 1.0},
    ]
    candidate = map_nbp_fields_to_schema(fields, schema)[0]
    assert candidate["value"] == "Single"
    assert candidate["source_label"] == "Account Operation Mode"


def test_alternate_contact_does_not_accept_next_of_kin_contact_no():
    from aofdesk.services.nbp_table_extraction import map_nbp_fields_to_schema

    schema = [{
        "field": "Contact No. (Other)", "pdf_label": "Contact No",
        "target_cell": "H14",
    }]
    fields = [{
        "english_label": "Contact No", "value": "03001234567", "page": 2,
        "pairing_confidence": 1.0,
    }]
    candidate = map_nbp_fields_to_schema(fields, schema)[0]
    assert candidate["value"] == ""
    assert "alternate-contact" in candidate["validation_error"]



def test_borderless_geometry_fallback_clusters_rows_and_pairs_columns():
    from aofdesk.services.nbp_table_extraction import _geometry_table_rows, pair_table_row

    class WordPage:
        def get_text(self, mode, **kwargs):
            assert mode == "words"
            return [
                (10, 10, 32, 20, "Name", 0, 0, 0),
                (90, 10, 110, 20, "Alice", 0, 0, 1),
                (170, 10, 205, 20, "Mobile", 0, 0, 2),
                (250, 10, 320, 20, "03001234567", 0, 0, 3),
            ]

    rows = _geometry_table_rows(WordPage())
    assert len(rows) == 1
    assert [text for text, _ in rows[0]] == ["Name", "Alice", "Mobile", "03001234567"]
    fields = pair_table_row(None, 1, rows[0], (10, 10, 320, 20))
    assert [item["value"] for item in fields] == ["Alice", "03001234567"]
    assert all(item["source_label_bbox"] for item in fields)
    assert all(item["source_value_bbox"] for item in fields)


def test_pairing_confidence_changes_with_geometry_not_constant_defaults():
    from aofdesk.services.nbp_table_extraction import pair_table_row

    close = pair_table_row(
        None, 1, [("Account Number", (10, 10, 90, 20)), ("123456", (110, 10, 160, 20))],
        (10, 10, 160, 20),
    )[0]["pairing_confidence"]
    far = pair_table_row(
        None, 1, [("Account Number", (10, 10, 90, 20)), ("123456", (220, 10, 270, 20))],
        (10, 10, 270, 20),
    )[0]["pairing_confidence"]
    assert close > far
    assert close != far


def test_ocr_word_boxes_are_converted_to_pdf_coordinates(monkeypatch, tmp_path):
    from aofdesk.services import ocr

    pdf_path = tmp_path / "region.pdf"
    document = fitz.open()
    document.new_page(width=200, height=200)
    document.save(pdf_path)
    document.close()

    class FakeImage:
        def filter(self, *_args):
            return self

    class FakePix:
        width = 500
        height = 500
        samples = bytes([255, 255, 255] * 500 * 500)

    class FakePage:
        rect = fitz.Rect(0, 0, 200, 200)

        def get_pixmap(self, **kwargs):
            return FakePix()

    class FakeDoc:
        def __enter__(self):
            return self
        def __exit__(self, *_args):
            return None
        def __len__(self):
            return 1
        def __getitem__(self, _index):
            return FakePage()

    monkeypatch.setattr(ocr.fitz, "open", lambda _path: FakeDoc())
    monkeypatch.setattr(ocr, "bundled_tesseract", lambda: tmp_path / "tesseract.exe")
    monkeypatch.setattr(ocr, "_run_pass", lambda *_args: {
        "text": ["Name"], "conf": ["90"], "page_num": [1], "block_num": [1],
        "par_num": [1], "line_num": [1], "left": [50], "top": [50],
        "width": [40], "height": [10],
    })
    monkeypatch.setattr(ocr.Image, "frombytes", lambda *_args: FakeImage())
    monkeypatch.setattr(ocr.ImageOps, "grayscale", lambda image: image)
    monkeypatch.setattr(ocr.ImageEnhance, "Contrast", lambda image: type("E", (), {"enhance": lambda self, *_: image})())
    monkeypatch.setattr(ocr.ImageFilter, "SHARPEN", object())
    result = ocr._ocr_pdf_region_data_uncached(
        pdf_path, 0, (0.1, 0.1, 0.9, 0.9), "eng"
    )
    assert result["word_boxes"][0][4] == "Name"
    assert result["word_boxes"][0][:4] == (30.0, 30.0, 38.0, 32.0)


def test_pairing_confidence_penalizes_intervening_text_blocks():
    from aofdesk.services.nbp_table_extraction import _pairing_confidence

    label = (10, 10, 60, 20)
    value = (110, 10, 160, 20)
    row = (10, 10, 160, 20)
    clear = _pairing_confidence(label, value, row)
    blocked = _pairing_confidence(
        label, value, row, intervening_bboxes=[(75, 10, 95, 20)]
    )
    assert blocked < clear


def test_extract_nbp_fields_uses_geometry_when_pdf_has_no_detectable_tables(tmp_path):
    from aofdesk.services.nbp_table_extraction import extract_nbp_table_fields

    path = tmp_path / "borderless.pdf"
    document = fitz.open()
    page = document.new_page(width=420, height=220)
    page.insert_text((20, 60), "Account Number", fontsize=11)
    page.insert_text((190, 60), "1234567890", fontsize=11)
    document.save(path)
    document.close()

    fields = extract_nbp_table_fields(str(path))
    account = next(item for item in fields if item["english_label"] == "Account Number")
    assert account["value"] == "1234567890"
    assert account["source_label_bbox"] is not None
    assert account["source_value_bbox"] is not None
    assert 0.0 < account["pairing_confidence"] <= 1.0


def test_mixed_page_ocr_processes_partial_image_regions_and_keeps_provenance(monkeypatch, tmp_path):
    from aofdesk.services import ocr
    from aofdesk.services.nbp_table_extraction import (
        _image_region_ocr_rows, pair_table_row,
    )

    document = fitz.open()
    page = document.new_page(width=200, height=200)
    monkeypatch.setattr(
        ocr, "ocr_pdf_region_data",
        lambda *_args, **_kwargs: {
            "text": "Account Number 12345",
            "raw_text": "Account Number 12345",
            "mean_word_confidence": 90.0,
            "word_count": 3,
            "word_boxes": [
                (30, 30, 50, 40, "Account", 90.0),
                (52, 30, 75, 40, "Number", 90.0),
                (110, 30, 150, 40, "12345", 90.0),
            ],
            "confusion_hits": [],
            "wordlist_matches": [],
            "wordlist_suggestions": [],
            "calibrated_confidence": None,
            "calibration_status": "not_applicable",
        },
    )
    diagnostics = {}
    regions = list(_image_region_ocr_rows(
        str(tmp_path / "mixed.pdf"), 0, page,
        {"blocks": [{"type": 1, "bbox": (20, 20, 180, 180)}]},
        diagnostics,
    ))
    assert len(regions) == 1
    rows, confidence, ocr_diagnostics = regions[0]
    fields = pair_table_row(
        None, 1, rows[0], (30, 30, 150, 40),
        source="ocr", source_confidence=confidence,
        ocr_diagnostics=ocr_diagnostics,
    )
    assert fields[0]["english_label"] == "Account Number"
    assert fields[0]["value"] == "12345"
    assert fields[0]["source_english"] == "ocr"
    assert fields[0]["source_value"] == "ocr"
    assert fields[0]["source_label_bbox"] is not None
    assert diagnostics["image_regions"][0]["row_count"] == 1
    document.close()


def test_word_geometry_rows_use_vertical_overlap_not_only_center_distance():
    from aofdesk.services.nbp_table_extraction import _rows_from_word_boxes

    rows = _rows_from_word_boxes([
        (10, 10, 30, 20, "Account"),
        (32, 16, 60, 26, "Number"),
        (110, 10, 160, 20, "123456"),
    ])
    assert len(rows) == 1
    assert [text for text, _ in rows[0]] == ["Account Number", "123456"]


def test_acroform_candidates_keep_widget_bbox_for_qa():
    from aofdesk.services.nbp_table_extraction import map_nbp_fields_to_schema

    fields = [{
        "english_label": "Name as per CNIC", "value": "TEST PERSON",
        "page": 1, "source_value": "acroform", "source_english": "acroform",
        "bbox": (10, 20, 100, 35), "pairing_confidence": 1.0,
    }]
    schema = [{
        "field": "Name as per CNIC", "pdf_label": "Name as per CNIC",
        "target_cell": "E5", "value_type": "Text",
    }]
    candidate = map_nbp_fields_to_schema(fields, schema)[0]
    assert candidate["source"] == "AcroForm"
    assert candidate["source_bbox"] == (10, 20, 100, 35)
    assert candidate["source_label_bbox"] == (10, 20, 100, 35)
    assert candidate["source_value_bbox"] == (10, 20, 100, 35)


def test_extractor_routes_by_supplied_page_roles_not_fixed_page_three(tmp_path):
    path = tmp_path / "variable-aof.pdf"
    doc = fitz.open()
    for value in ("Current", "Declaration text only", "Savings"):
        page = doc.new_page()
        page.insert_text((40, 60), f"Account Type: {value}(label)")
    doc.save(path)
    doc.close()

    from aofdesk.services.nbp_table_extraction import extract_nbp_table_fields
    fields = extract_nbp_table_fields(str(path), skip_pages={2})
    assert [item["page"] for item in fields] == [1, 3]
    assert [item["value"] for item in fields] == ["Current", "Savings"]

def test_pattern_d_prime_fatca_section_header_is_not_a_field():
    from aofdesk.services.nbp_table_extraction import pair_table_row

    cells = [
        ("A. FATCA Information Section", (10, 10, 260, 30)),
        ("", (260, 10, 300, 30)),
    ]
    assert pair_table_row(None, 2, cells, (10, 10, 300, 30)) == []


def test_pattern_e_urdu_only_alias_row_is_detected_by_cell_slot():
    from aofdesk.services.nbp_table_extraction import _urdu_only_subrow_aliases

    aliases = _urdu_only_subrow_aliases([
        ("ایف اے ٹی سی اے معلومات", (0, 20, 80, 40)),
        ("", (80, 20, 140, 40)),
        ("ٹیکس شناختی نمبر", (140, 20, 230, 40)),
        ("", (230, 20, 300, 40)),
    ])
    assert aliases == {0: "ایف اے ٹی سی اے معلومات", 2: "ٹیکس شناختی نمبر"}
    assert _urdu_only_subrow_aliases([
        ("ایف اے ٹی سی اے معلومات", None), ("some value", None),
        ("ٹیکس شناختی نمبر", None), ("", None),
    ]) == {}


def test_pattern_e_aliases_attach_to_previous_fields_during_page_extraction(tmp_path, monkeypatch):
    from aofdesk.services import nbp_table_extraction as extraction

    path = tmp_path / "pattern-e.pdf"
    document = fitz.open()
    page = document.new_page()
    page.insert_text((30, 40), "AOF")
    document.save(path)
    document.close()

    rows = [
        [
            ("FATCA Status", (10, 50, 80, 70)),
            ("Non U.S. Person", (80, 50, 140, 70)),
            ("Tax Identification No.", (140, 50, 230, 70)),
            ("", (230, 50, 300, 70)),
        ],
        [
            ("ایف اے ٹی سی اے معلومات", (10, 72, 80, 90)),
            ("", (80, 72, 140, 90)),
            ("ٹیکس شناختی نمبر", (140, 72, 230, 90)),
            ("", (230, 72, 300, 90)),
        ],
    ]
    monkeypatch.setattr(extraction, "_table_rows", lambda _page, found_tables=None: rows)
    monkeypatch.setattr(extraction, "_geometry_table_rows", lambda _page: [])

    fields = extraction.extract_nbp_table_fields(str(path), ocr_urdu_labels=False)
    assert [item["english_label"] for item in fields] == [
        "FATCA Status", "Tax Identification No."
    ]
    assert [item["value"] for item in fields] == ["Non U.S. Person", ""]
    assert [item["urdu_label"] for item in fields] == [
        "ایف اے ٹی سی اے معلومات", "ٹیکس شناختی نمبر"
    ]
    assert [item["source_urdu"] for item in fields] == ["text", "text"]



def test_monthly_debit_amount_is_not_accepted_as_monthly_turnover():
    from aofdesk.services.nbp_table_extraction import map_nbp_fields_to_schema

    schema = [{
        "field": "Expected Monthly Turnover (PKR)",
        "pdf_label": "Expected Monthly Debit Amount",
        "target_cell": "H16",
        "value_type": "Amount",
    }]
    fields = [{
        "english_label": "Expected Monthly Debit Amount",
        "value": "Up to 250 K",
        "page": 2,
        "pairing_confidence": 1.0,
        "source_value": "text",
    }]
    candidate = map_nbp_fields_to_schema(fields, schema)[0]
    assert candidate["value"] == "Up to 250 K"
    assert not candidate.get("validation_error")


def test_full_present_address_is_not_duplicated_into_address_line_two():
    from aofdesk.services.nbp_table_extraction import map_nbp_fields_to_schema

    schema = [{
        "field": "Address Line 2 (City / Tehsil)",
        "pdf_label": "Present Address",
        "target_cell": "E10",
        "value_type": "Addr2",
    }]
    fields = [{
        "english_label": "Present Address",
        "value": "WARD NO 4 FATEH PUR ROAD CHOWK AZAM",
        "page": 1,
        "pairing_confidence": 1.0,
        "source_value": "text",
    }]
    candidate = map_nbp_fields_to_schema(fields, schema)[0]
    assert candidate["value"] == ""
    assert "separate address-line-2 field" in candidate["validation_error"]


def test_city_value_can_fill_address_line_two_and_city_state_destinations():
    from aofdesk.services.nbp_table_extraction import map_nbp_fields_to_schema

    schema = [
        {"field": "Address Line 2 (City / Tehsil)", "pdf_label": "Present Address",
         "target_cell": "E10", "value_type": "Addr2"},
        {"field": "City / State", "pdf_label": "City",
         "target_cell": "H11", "value_type": "CityProv"},
    ]
    fields = [{
        "english_label": "City", "value": "LAYYAH", "page": 1,
        "pairing_confidence": 1.0, "source_value": "text",
    }]
    candidates = map_nbp_fields_to_schema(fields, schema)
    assert [item["value"] for item in candidates] == ["LAYYAH", "LAYYAH"]
    assert not any(item["ambiguous"] for item in candidates)
    assert not any(item.get("validation_error") for item in candidates)


def test_explicit_city_is_preferred_over_full_present_address_for_address_line_two():
    from aofdesk.services.nbp_table_extraction import map_nbp_fields_to_schema

    schema = [{
        "field": "Address Line 2 (City / Tehsil)",
        "pdf_label": "Present Address",
        "target_cell": "E10",
        "value_type": "Addr2",
    }]
    fields = [
        {"english_label": "Present Address",
         "value": "WARD NO 4 FATEH PUR ROAD CHOWK AZAM LAYYAH",
         "page": 1, "row_bbox": (0, 10, 300, 20),
         "pairing_confidence": 1.0, "source_value": "text"},
        {"english_label": "City", "value": "LAYYAH",
         "page": 1, "row_bbox": (0, 30, 300, 40),
         "pairing_confidence": 1.0, "source_value": "text"},
    ]
    candidate = map_nbp_fields_to_schema(fields, schema)[0]
    assert candidate["value"] == "LAYYAH"
    assert candidate["source_label"] == "City"
    assert not candidate.get("validation_error")


def test_city_label_never_fills_address_line_two_from_full_present_address():
    from aofdesk.services.nbp_table_extraction import map_nbp_fields_to_schema

    schema = [
        {"field": "Address Line 2 (City / Tehsil)", "pdf_label": "Present Address",
         "target_cell": "E10", "value_type": "Addr2"},
    ]
    fields = [{
        "english_label": "Present Address",
        "value": "WARD NO 4 FATEH PUR ROAD CHOWK AZAM",
        "page": 1, "pairing_confidence": 1.0, "source_value": "text",
    }]
    candidate = map_nbp_fields_to_schema(fields, schema)[0]
    assert candidate["value"] == ""
    assert "separate address-line-2 field" in candidate["validation_error"]


def test_schema_guided_recovery_splits_two_fields_on_same_visual_row(tmp_path):
    from aofdesk.services.nbp_table_extraction import extract_schema_guided_text_fields

    path = tmp_path / "two-column-form.pdf"
    document = fitz.open()
    page = document.new_page(width=612, height=792)
    page.insert_text((35, 120), "Country of Birth")
    page.insert_text((145, 120), "PAKISTAN")
    page.insert_text((250, 120), "Nationality")
    page.insert_text((320, 120), "PAKISTAN")
    page.insert_text((410, 120), "Date of Birth")
    page.insert_text((510, 120), "2006-04-07")
    document.save(path)
    document.close()

    schema = [
        {"field": "Country of Birth", "pdf_label": "Country of Birth",
         "target_cell": "E8", "value_type": "Text"},
        {"field": "Date of Birth", "pdf_label": "Date of Birth",
         "target_cell": "H9", "value_type": "Date"},
    ]
    fields = extract_schema_guided_text_fields(str(path), schema)
    assert [(item["english_label"], item["value"]) for item in fields] == [
        ("Country of Birth", "PAKISTAN"),
        ("Date of Birth", "2006-04-07"),
    ]
    assert all(item["source_english"] == "schema_guided_native_text" for item in fields)


def test_schema_guided_recovery_keeps_repeated_occurrences_and_stops_at_next_label(tmp_path):
    from aofdesk.services.nbp_table_extraction import extract_schema_guided_text_fields

    path = tmp_path / "repeated-form.pdf"
    document = fitz.open()
    first = document.new_page(width=612, height=792)
    first.insert_text((35, 120), "Account Number")
    first.insert_text((155, 120), "1234567890")
    second = document.new_page(width=612, height=792)
    second.insert_text((35, 120), "Account Number")
    second.insert_text((155, 120), "9876543210")
    document.save(path)
    document.close()

    fields = extract_schema_guided_text_fields(
        str(path),
        [{"field": "Account Number", "pdf_label": "Account Number",
          "target_cell": "E6", "value_type": "Number"}],
    )
    assert [(item["page"], item["value"]) for item in fields] == [
        (1, "1234567890"), (2, "9876543210")
    ]



def test_schema_guided_recovery_recognizes_single_word_labels_and_neighbour_boundary(tmp_path):
    from aofdesk.services.nbp_table_extraction import extract_schema_guided_text_fields

    path = tmp_path / "city-form.pdf"
    document = fitz.open()
    page = document.new_page(width=612, height=792)
    page.insert_text((35, 120), "City")
    page.insert_text((95, 120), "LAYYAH")
    page.insert_text((190, 120), "Country")
    page.insert_text((280, 120), "PAKISTAN")
    document.save(path)
    document.close()

    fields = extract_schema_guided_text_fields(
        str(path),
        [{"field": "City / State", "pdf_label": "City",
          "target_cell": "H11", "value_type": "Text"}],
    )
    assert [(item["english_label"], item["value"]) for item in fields] == [
        ("City", "LAYYAH")
    ]



def test_urdu_bbox_ocr_checks_clean_garbled_and_missing_native_urdu():
    from aofdesk.services.nbp_table_extraction import CellParts, _needs_urdu_ocr

    def reader(*_args):
        return {"text": "unused"}

    readable = CellParts(urdu="شناختی کارڈ", urdu_bbox=(1, 2, 30, 12))
    garbled = CellParts(urdu="αβγ", urdu_bbox=(1, 2, 30, 12))
    missing = CellParts(urdu="", urdu_bbox=(1, 2, 30, 12))

    assert _needs_urdu_ocr(readable, reader) is True
    assert _needs_urdu_ocr(garbled, reader) is True
    assert _needs_urdu_ocr(missing, reader) is True
    assert _needs_urdu_ocr(garbled, None) is False


def test_text_dictionary_keeps_image_rectangles_without_image_payloads():
    from io import BytesIO
    from PIL import Image
    from aofdesk.services.nbp_table_extraction import _page_text_dict_without_image_payload

    document = fitz.open()
    try:
        page = document.new_page(width=200, height=200)
        page.insert_text((10, 20), "Account Name")
        image_buffer = BytesIO()
        Image.new("RGB", (12, 12), "white").save(image_buffer, format="PNG")
        page.insert_image(
            fitz.Rect(50, 50, 150, 150), stream=image_buffer.getvalue()
        )
        page_dict = _page_text_dict_without_image_payload(page)
        image_blocks = [
            block for block in page_dict["blocks"] if block.get("type") == 1
        ]
        assert image_blocks
        assert image_blocks[0]["bbox"] == (50.0, 50.0, 150.0, 150.0)
        assert image_blocks[0]["xref"] > 0
        assert all("image" not in block for block in image_blocks)
    finally:
        document.close()


def test_small_image_reused_across_pages_is_not_ocr_processed(monkeypatch):
    from aofdesk.services import nbp_table_extraction as extraction

    document = fitz.open()
    try:
        page = document.new_page(width=200, height=200)
        diagnostics = {}
        from aofdesk.services import ocr
        monkeypatch.setattr(
            ocr, "ocr_pdf_region_data",
            lambda *_args, **_kwargs: pytest.fail("Repeated small image should be skipped"),
        )
        rows = list(extraction._image_region_ocr_rows(
            "unused.pdf", 0, page,
            {"blocks": [{
                "type": 1, "bbox": (50, 50, 90, 90), "xref": 7,
            }]},
            diagnostics,
            image_xref_counts={7: 4},
            seen_image_xrefs=set(),
        ))
        assert rows == []
        assert diagnostics["repeated_image_regions_skipped"][0]["reason"] == "small_repeated_image"
    finally:
        document.close()



def test_geometry_rows_preserve_more_than_four_spatial_groups():
    from aofdesk.services.nbp_table_extraction import _rows_from_word_boxes

    words = [
        (10, 10, 42, 20, "Name"),
        (80, 10, 112, 20, "Alice"),
        (150, 10, 190, 20, "Mobile"),
        (230, 10, 310, 20, "03001234567"),
        (350, 10, 390, 20, "City"),
        (430, 10, 470, 20, "Multan"),
    ]
    rows = _rows_from_word_boxes(words)
    assert len(rows) == 1
    assert [text for text, _bbox in rows[0]] == [
        "Name", "Alice", "Mobile", "03001234567", "City", "Multan"
    ]


def test_pair_table_row_handles_three_label_value_pairs():
    from aofdesk.services.nbp_table_extraction import pair_table_row

    cells = [
        ("Name", (10, 10, 45, 20)), ("Alice", (80, 10, 110, 20)),
        ("Mobile", (150, 10, 195, 20)), ("03001234567", (230, 10, 310, 20)),
        ("City", (350, 10, 380, 20)), ("Multan", (430, 10, 470, 20)),
    ]
    fields = pair_table_row(None, 1, cells, (10, 10, 470, 20))
    assert [(item["english_label"], item["value"]) for item in fields] == [
        ("Name", "Alice"), ("Mobile", "03001234567"), ("City", "Multan")
    ]


def test_pair_table_row_keeps_unmatched_final_label_blank():
    from aofdesk.services.nbp_table_extraction import pair_table_row

    cells = [
        ("Name", (10, 10, 45, 20)), ("Alice", (80, 10, 110, 20)),
        ("Mobile", (150, 10, 195, 20)), ("03001234567", (230, 10, 310, 20)),
        ("City", (350, 10, 380, 20)),
    ]
    fields = pair_table_row(None, 1, cells, (10, 10, 380, 20))
    assert [(item["english_label"], item["value"]) for item in fields] == [
        ("Name", "Alice"), ("Mobile", "03001234567"), ("City", "")
    ]



def test_urdu_ocr_trigger_detects_mixed_corrupted_font_mapping():
    from aofdesk.services.nbp_table_extraction import CellParts, _needs_urdu_ocr

    parts = CellParts(
        urdu="نام Greek Ω",
        urdu_bbox=(10, 10, 100, 24),
    )
    assert _needs_urdu_ocr(parts, lambda *_args: "")


def test_urdu_ocr_trigger_also_checks_clean_native_text_as_second_opinion():
    from aofdesk.services.nbp_table_extraction import CellParts, _needs_urdu_ocr

    parts = CellParts(
        urdu="نام والد",
        urdu_bbox=(10, 10, 100, 24),
    )
    assert _needs_urdu_ocr(parts, lambda *_args: "")


def test_urdu_ocr_trigger_requires_a_crop_and_reader():
    from aofdesk.services.nbp_table_extraction import CellParts, _needs_urdu_ocr

    assert not _needs_urdu_ocr(CellParts(urdu="نام"), lambda *_args: "")
    assert not _needs_urdu_ocr(
        CellParts(urdu="نام", urdu_bbox=(1, 1, 20, 10)), None
    )



def test_geometry_row_assignment_prefers_strongest_overlap_for_tall_glyph():
    from aofdesk.services.nbp_table_extraction import _rows_from_word_boxes

    words = [
        (10, 5, 40, 15, "First"),
        (10, 15, 40, 25, "Second"),
        (100, 10, 130, 40, "TallGlyph"),
    ]
    rows = _rows_from_word_boxes(words)
    assert len(rows) == 2
    assert [text for text, _bbox in rows[0]] == ["First"]
    assert [text for text, _bbox in rows[1]] == ["Second", "TallGlyph"]



def test_urdu_ocr_checks_clean_native_and_recovers_garbled_label(monkeypatch):
    from aofdesk.services.nbp_table_extraction import (
        CellParts, pair_table_row,
    )

    calls = []
    parts = CellParts(
        english="Account Number",
        urdu="اکاؤنٹ نمبر",
        urdu_bbox=(10, 0, 90, 20),
    )
    monkeypatch.setattr(
        "aofdesk.services.nbp_table_extraction._cached_cell_parts",
        lambda *_args, **_kwargs: parts,
    )
    clean = pair_table_row(
        None, 1,
        [("Account Number اکاؤنٹ نمبر", (0, 0, 100, 20)), ("1234567890", (100, 0, 200, 20))],
        (0, 0, 200, 20),
        ocr_reader=lambda *_args: calls.append("clean-check") or {"text": "اکاؤنٹ نمبر", "confidence": 90},
    )
    assert clean[0]["urdu_label"] == "اکاؤنٹ نمبر"
    assert calls == ["clean-check"]

    garbled = CellParts(
        english="Account Number",
        urdu="έΑϣϧ",
        urdu_bbox=(10, 0, 90, 20),
    )
    monkeypatch.setattr(
        "aofdesk.services.nbp_table_extraction._cached_cell_parts",
        lambda *_args, **_kwargs: garbled,
    )
    recovered = pair_table_row(
        None, 1,
        [("Account Number έΑϣϧ", (0, 0, 100, 20)), ("1234567890", (100, 0, 200, 20))],
        (0, 0, 200, 20),
        ocr_reader=lambda *_args: calls.append("retry") or {
            "text": "اکاؤنٹ نمبر", "confidence": 88, "disagreement": False,
        },
    )
    assert recovered[0]["urdu_label"] == "اکاؤنٹ نمبر"
    assert calls == ["clean-check", "retry"]



def test_urdu_only_label_is_preserved_for_schema_mapping(monkeypatch):
    from aofdesk.services.nbp_table_extraction import CellParts, pair_table_row

    parts = CellParts(
        english="", urdu="اکاؤنٹ نمبر",
        urdu_bbox=(10, 0, 90, 20),
    )
    monkeypatch.setattr(
        "aofdesk.services.nbp_table_extraction._cached_cell_parts",
        lambda *_args, **_kwargs: parts,
    )
    result = pair_table_row(
        None, 1,
        [("اکاؤنٹ نمبر", (0, 0, 100, 20)), ("1234567890", (100, 0, 200, 20))],
        (0, 0, 200, 20),
        ocr_reader=lambda *_args: {"text": "اکاؤنٹ نمبر", "confidence": 90},
    )
    assert len(result) == 1
    assert result[0]["english_label"] == ""
    assert result[0]["urdu_label"] == "اکاؤنٹ نمبر"
    assert result[0]["value"] == "1234567890"



def test_lynxtsr_metrics_compare_word_preservation_and_pairable_rows():
    from aofdesk.services.nbp_table_extraction import (
        _table_structure_metrics, _token_coverage,
    )

    native = [
        [("Account Number", None), ("123456", None)],
        [("CIF Number", None)],
    ]
    model = [
        [("Account Number", None), ("123456", None)],
        [("CIF Number", None)],
    ]
    native_metrics = _table_structure_metrics(native)
    model_metrics = _table_structure_metrics(model)
    assert native_metrics["paired_row_ratio"] == 0.5
    assert model_metrics["paired_row_ratio"] == 0.5
    assert _token_coverage(native_metrics["tokens"], model_metrics["tokens"]) == 1.0

    incomplete = _table_structure_metrics([
        [("Account Number", None), ("123456", None)],
    ])
    assert _token_coverage(native_metrics["tokens"], incomplete["tokens"]) < 1.0


def test_default_nbp_extraction_keeps_urdu_verification_opt_in():
    import inspect
    from aofdesk.services.nbp_pipeline import run_nbp_extraction

    assert inspect.signature(run_nbp_extraction).parameters["ocr_urdu_labels"].default is False



def test_address_lines_map_from_separate_pdf_labels_without_concatenation():
    from aofdesk.services.nbp_table_extraction import map_nbp_fields_to_schema

    schema = [
        {"field": "Address Line 1", "pdf_label": "Address Line 1",
         "target_cell": "E9", "value_type": "Text"},
        {"field": "Address Line 2", "pdf_label": "Address Line 2",
         "target_cell": "E10", "value_type": "Text"},
    ]
    fields = [
        {"english_label": "Present Address", "urdu_label": "موجودہ پتہ",
         "value": "House 12, Street 4, Model Town", "page": 1,
         "pairing_confidence": 0.98, "source_english": "text",
         "source_urdu": "ocr", "source_value": "text",
         "row_bbox": (10, 20, 300, 40)},
        {"english_label": "City", "urdu_label": "شہر",
         "value": "Layyah", "page": 1, "pairing_confidence": 0.98,
         "source_english": "text", "source_urdu": "ocr",
         "source_value": "text", "row_bbox": (10, 50, 200, 70)},
    ]
    mapped = map_nbp_fields_to_schema(fields, schema)
    assert mapped[0]["value"] == "House 12, Street 4, Model Town"
    assert mapped[1]["value"] == "Layyah"
    assert mapped[0]["target_cell"] == "E9"
    assert mapped[1]["target_cell"] == "E10"



def test_schema_guided_extractor_recovers_present_address_for_address_line_one(tmp_path):
    from aofdesk.services.nbp_table_extraction import extract_schema_guided_text_fields

    source = tmp_path / "address-schema.pdf"
    document = fitz.open()
    page = document.new_page()
    page.insert_text((45, 80), "Present Address")
    page.insert_text((170, 80), "House 12 Street 4 Model Town")
    page.insert_text((45, 112), "City")
    page.insert_text((170, 112), "Layyah")
    document.save(source)
    document.close()

    schema = [
        {"field": "Address Line 1", "pdf_label": "Address Line 1",
         "target_cell": "E9", "value_type": "Text"},
        {"field": "Address Line 2", "pdf_label": "Address Line 2",
         "target_cell": "E10", "value_type": "Text"},
    ]
    recovered = extract_schema_guided_text_fields(str(source), schema)
    assert any(
        item["english_label"] == "Present Address"
        and item["value"] == "House 12 Street 4 Model Town"
        for item in recovered
    )
    assert any(
        item["english_label"] == "City" and item["value"] == "Layyah"
        for item in recovered
    )



def test_invalid_occurrence_never_silently_selects_first_pdf_match():
    from aofdesk.services.nbp_table_extraction import map_nbp_fields_to_schema

    fields = [{
        "english_label": "Account Number",
        "urdu_label": "",
        "value": "1234567890",
        "page": 1,
        "row_bbox": (10, 10, 200, 30),
        "pairing_confidence": 1.0,
        "english_confidence": 1.0,
        "value_confidence": 1.0,
        "source_value": "text",
    }]
    schema = [{
        "field": "Account Number",
        "pdf_label": "Account Number",
        "target_cell": "E6",
        "occurrence": "second",
    }]

    result = map_nbp_fields_to_schema(fields, schema)
    assert result[0]["value"] == ""
    assert result[0]["configuration_warning"]
    assert "positive whole number" in result[0]["validation_error"]



def test_schema_mapping_preserves_existing_data_value_for_identity_guard():
    from aofdesk.services.nbp_table_extraction import map_nbp_fields_to_schema

    result = map_nbp_fields_to_schema(
        [{
            "english_label": "CNIC Number",
            "urdu_label": "شناختی کارڈ نمبر",
            "value": "22222-2222222-2",
            "page": 1,
            "pairing_confidence": 0.99,
            "english_confidence": 0.99,
            "value_confidence": 0.99,
            "source_english": "text",
            "source_urdu": "text",
            "source_value": "text",
            "row_bbox": (1, 1, 100, 20),
        }],
        [{
            "field": "CNIC Number",
            "pdf_label": "CNIC Number",
            "target_cell": "E6",
            "data_value": "11111-1111111-1",
        }],
    )
    assert result[0]["value"] == "22222-2222222-2"
    assert result[0]["existing_excel_value"] == "11111-1111111-1"



def test_remittance_section_context_survives_schema_mapping_for_identity_guard():
    from aofdesk.services.nbp_table_extraction import map_nbp_fields_to_schema
    from aofdesk.services.reconcile import identity_conflicts_from_candidates

    result = map_nbp_fields_to_schema(
        [{
            "english_label": "CNIC",
            "urdu_label": "شناختی کارڈ",
            "value": "11111-1111111-1",
            "page": 1,
            "pairing_confidence": 0.99,
            "english_confidence": 0.99,
            "value_confidence": 0.99,
            "source_english": "text",
            "source_urdu": "text",
            "source_value": "text",
            "row_bbox": (1, 1, 100, 20),
        }],
        [{
            "field": "cnic",
            "pdf_label": "CNIC",
            "target_cell": "K8",
            "section_context": "E REMITTNACE ANEXURE 10",
            "data_value": "22222-2222222-2",
        }],
    )
    assert result[0]["section_context"] == "E REMITTNACE ANEXURE 10"
    assert identity_conflicts_from_candidates(result) == {}


def test_urdu_only_fatca_subrow_is_recognized_as_alias_not_a_new_value_row():
    from aofdesk.services.nbp_table_extraction import _urdu_only_subrow_aliases

    aliases = _urdu_only_subrow_aliases([
        ("ایف اے ٹی سی اے معلومات", (10, 40, 150, 60)),
        ("", None),
        ("ٹیکس شناختی نمبر", (200, 40, 320, 60)),
        ("", None),
    ])
    assert aliases == {
        0: "ایف اے ٹی سی اے معلومات",
        2: "ٹیکس شناختی نمبر",
    }


def test_branch_manager_and_officer_name_values_are_not_discarded(monkeypatch):
    from aofdesk.services.nbp_table_extraction import CellParts, pair_table_row

    parts = CellParts(english="Occupation")
    monkeypatch.setattr(
        "aofdesk.services.nbp_table_extraction._cached_cell_parts",
        lambda *_args, **_kwargs: parts,
    )
    result = pair_table_row(
        None, 1,
        [("Occupation", (10, 10, 100, 30)), ("Branch Manager", (120, 10, 240, 30))],
        (10, 10, 240, 30),
    )
    assert result
    assert result[0]["english_label"] == "Occupation"
    assert result[0]["value"] == "Branch Manager"


def test_standalone_branch_furniture_is_still_filtered():
    from aofdesk.services.nbp_table_extraction import pair_table_row

    assert pair_table_row(
        None, 1, [("Branch Manager", (10, 10, 120, 30))],
        (10, 10, 120, 30),
    ) == []


def test_uppercase_cif_no_label_is_not_misclassified_as_section_heading():
    from aofdesk.services.nbp_table_extraction import _is_section_header_row

    assert _is_section_header_row([
        ("CIF NO", (10, 10, 100, 30)),
        ("", (100, 10, 180, 30)),
    ]) is False
    assert _is_section_header_row([
        ("CUSTOMER INFORMATION", (10, 40, 200, 60)),
        ("", (200, 40, 240, 60)),
    ]) is True


def test_user_workbook_data_labels_have_conservative_nbp_aliases():
    from aofdesk.services.field_semantics import semantic_aliases_for_field
    from aofdesk.services.learning import normalize_label

    cases = {
        "Account holder name": "Name as per CNIC",
        "Father Name": "Father/ Husband Name",
        "CNIC": "Identity No",
        "Contact No. (Pakistan)": "Mobile No",
        "Profession / Occupation": "Occupation",
        "Mandate of Account": "Account Operation Mode",
        "Account Type / Product Choosen": "Account Type",
        "source of fund": "Source of Income",
        "Title": "Title of Account",
    }
    for destination, expected in cases.items():
        aliases = {normalize_label(value) for value in semantic_aliases_for_field(destination)}
        assert normalize_label(expected) in aliases, (destination, expected, aliases)


def test_business_label_hints_are_not_bound_to_fixed_data_coordinates(tmp_path):
    from openpyxl import Workbook
    from aofdesk.services.workbook_data import read_data_extraction_schema

    path = tmp_path / "moved-business-fields.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    ws["D5"], ws["E5"] = "Name of Customer’s Business", "Example Shop"
    ws["D6"], ws["E6"] = "Nature of Customer’s Business", "Retail"
    wb.save(path)
    schema = read_data_extraction_schema(path)
    by_field = {item["field"]: item for item in schema}
    assert by_field["Name of Customer’s Business"]["pdf_label"] == "Business Name"
    assert by_field["Nature of Customer’s Business"]["pdf_label"] == "Nature of Business"


def test_realistic_nbp_data_schema_labels_map_to_printed_pdf_labels():
    from aofdesk.services.nbp_table_extraction import map_nbp_fields_to_schema

    pairs = [
        ("Title", "Title of Account", "MUHAMMAD FAHAD RAZA", "Text"),
        ("Account holder name", "Name as per CNIC", "MUHAMMAD FAHAD RAZA", "Text"),
        ("Father Name", "Father/ Husband Name", "MUHAMMAD AFZAAL", "Text"),
        ("CNIC", "Identity No", "32201-7630220-7", "CNIC"),
        ("CIF Number", "CIF No", "25987018", "Text"),
        ("Contact No. (Pakistan)", "Mobile No", "03294766024", "Phone"),
        ("Profession / Occupation", "Occupation", "Defence Forces Employee", "Text"),
        ("Account Type / Product Choosen", "Account Type",
         "4557 -- NBP Choice Current Account - INDIVIDUALS", "Product"),
        ("Mandate of Account", "Account Operation Mode", "Single", "Text"),
        ("source of fund", "Source of Income", "Salary", "Text"),
        ("City / State", "City", "LAYYAH", "Text"),
    ]
    schema = [
        {"field": field, "pdf_label": field, "target_cell": f"E{index + 1}",
         "value_type": value_type}
        for index, (field, _label, _value, value_type) in enumerate(pairs)
    ]
    fields = [
        {"english_label": label, "value": value, "page": 1,
         "pairing_confidence": 0.99, "english_confidence": 1.0,
         "value_confidence": 1.0, "source_english": "text",
         "source_value": "text", "row_bbox": (0, index * 20, 200, index * 20 + 12)}
        for index, (_field, label, value, _kind) in enumerate(pairs)
    ]
    candidates = map_nbp_fields_to_schema(fields, schema)
    assert len(candidates) == len(pairs)
    for candidate, (field, _label, expected, _kind) in zip(candidates, pairs, strict=True):
        assert candidate["field"] == field
        assert candidate["not_found"] is False, (field, candidate)
        assert candidate["value"] == expected, (field, candidate)
