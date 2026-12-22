from aofdesk.services.review_status import classify_candidate, normalize_comparison_value


def test_normalization_ignores_case_and_extra_whitespace_only():
    assert normalize_comparison_value("  ABIDA   PARVEEN ") == "abida parveen"


def test_unicode_urdu_and_arabic_indic_digits_compare_with_ascii_digits():
    assert normalize_comparison_value("۳۵۲۰۲-۱۲۳۴۵۶۷-۱") == "35202-1234567-1"
    assert normalize_comparison_value("٠٣٠٠١٢٣٤٥٦٧") == "03001234567"


def test_numeric_zero_is_not_treated_as_an_empty_extraction_or_excel_cell():
    assert classify_candidate(
        {"value": 0, "confidence": 99, "confidence_threshold": 90,
         "existing_excel_value": 0}, 0
    ) == ("Same", "PDF and Excel values match")
    assert classify_candidate(
        {"value": 0, "confidence": 99, "confidence_threshold": 90,
         "existing_excel_value": None}, None
    )[0] == "Updated"


def test_different_pdf_value_is_marked_updated():
    status, detail = classify_candidate(
        {"value": "New Name", "confidence": 99, "confidence_threshold": 90},
        "Old Name",
    )
    assert status == "Updated"
    assert "differs" in detail


def test_same_value_is_marked_same():
    status, _ = classify_candidate(
        {"value": "ABIDA  PARVEEN", "confidence": 99, "confidence_threshold": 90},
        "Abida Parveen",
    )
    assert status == "Same"


def test_blank_and_low_confidence_values_are_not_auto_updated():
    assert classify_candidate({"value": "", "not_found": True}, "Old")[0] == "Not found"
    assert classify_candidate(
        {"value": "Unclear", "confidence": 55, "confidence_threshold": 90}, "Old"
    )[0] == "Needs correction"


def test_conflicts_and_unmapped_extras_are_never_auto_updated():
    assert classify_candidate(
        {"value": "Value", "confidence": 99, "recovery_conflict": True}, "Old"
    )[0] == "Needs correction"
    assert classify_candidate(
        {"value": "Extra", "review_only": True}, None
    )[0] == "Extra field"


def test_manual_verified_correction_can_be_compared():
    assert classify_candidate(
        {"value": "Corrected", "manual_verified": True}, "Previous"
    )[0] == "Updated"


def test_changed_values_are_safe_to_preselect_but_not_same_or_extra():
    changed = classify_candidate(
        {"value": "New", "confidence": 99, "confidence_threshold": 90}, "Old"
    )
    same = classify_candidate(
        {"value": "Same", "confidence": 99, "confidence_threshold": 90}, "Same"
    )
    extra = classify_candidate({"value": "Extra", "review_only": True}, None)
    assert changed[0] == "Updated"
    assert same[0] == "Same"
    assert extra[0] == "Extra field"


def test_unknown_excel_baseline_is_not_mistaken_for_a_blank_cell():
    status, detail = classify_candidate(
        {"value": "New", "confidence": 99, "confidence_threshold": 90}, None
    )
    assert status == "Needs correction"
    assert "not loaded" in detail


def test_explicitly_loaded_blank_excel_cell_is_marked_updated():
    status, _ = classify_candidate(
        {"value": "New", "confidence": 99, "confidence_threshold": 90,
         "existing_excel_value": None}, None
    )
    assert status == "Updated"
