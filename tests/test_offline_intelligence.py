from aofdesk.services.offline_intelligence import (
    normalize_label_text,
    rank_field_suggestions,
)


def test_offline_matcher_normalizes_unicode_and_urdu_synonyms():
    assert normalize_label_text(" Account—Number ") == "account number"
    fields = [
        {"field": "Account Number", "target_cell": "E6"},
        {"field": "Account Holder Name", "target_cell": "E7"},
        {"field": "Present Address", "target_cell": "E9"},
    ]
    suggestions = rank_field_suggestions("اکاؤنٹ نمبر", fields)
    assert suggestions
    assert suggestions[0]["field"] == "Account Number"
    assert suggestions[0]["score"] >= 0.5


def test_offline_matcher_ranks_related_english_labels_without_auto_approval():
    fields = [
        {"field": "Present Address", "target_cell": "E9"},
        {"field": "Account Number", "target_cell": "E6"},
    ]
    suggestions = rank_field_suggestions("Current Residence Address", fields)
    assert suggestions[0]["field"] == "Present Address"
    assert suggestions[0]["target"] == "Data!E9"
    assert "score" in suggestions[0]
    assert "approved" not in suggestions[0]


def test_offline_matcher_returns_no_suggestions_for_empty_label():
    assert rank_field_suggestions("   ", [{"field": "Account Number"}]) == []


def test_exact_label_reason_is_not_overwritten_by_a_weaker_alias():
    suggestions = rank_field_suggestions(
        "Account Number",
        [{
            "field": "Account Number",
            "pdf_label": "Account No",
            "target_cell": "E6",
        }],
    )
    assert suggestions[0]["score"] == 1.0
    assert suggestions[0]["reason"] == "exact normalized label"
