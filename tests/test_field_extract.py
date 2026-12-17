from aofdesk.services.pdf_reader import ExtractedPage
from aofdesk.services.field_extract import extract_labeled_candidates


def test_extracts_account_number_and_name_as_review_candidates():
    page = ExtractedPage(1, "Account Number\n4520105044\nTitle of Account\nMUHAMMAD FAHAD RAZA", False, 8)
    rows = extract_labeled_candidates([page])
    by_field = {row["field"]: row["value"] for row in rows}
    assert by_field["account_number"] == "4520105044"
    assert by_field["name"] == "MUHAMMAD FAHAD RAZA"
    assert all(row["needs_review"] for row in rows)
