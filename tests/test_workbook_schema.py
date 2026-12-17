from aofdesk.services.field_extract import extract_from_workbook_schema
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


def test_same_label_for_two_fields_is_flagged_ambiguous():
    pages = [ExtractedPage(1, "Branch: Main Branch", False, 3)]
    schema = [
        {"field": "Branch Name", "target_cell": "H6", "pdf_label": "Branch",
         "match_mode": "Exact", "occurrence": 1},
        {"field": "Branch Code", "target_cell": "H7", "pdf_label": "Branch",
         "match_mode": "Exact", "occurrence": 1},
    ]
    result = extract_from_workbook_schema(pages, schema)
    assert len(result) == 2
    assert all(item["ambiguous"] for item in result)


def test_urdu_map_replaces_mapped_codepoints():
    assert normalize_urdu_text(chr(0xFDF2), {0xFDF2: "ا"}) == "ا"
