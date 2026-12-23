from aofdesk.services.reconcile import (
    compare_identity, candidates_to_identity, identity_conflicts_from_candidates,
    combine_identity_reconciliation, compare_identity_sources,
)


def test_conflicting_customer_identity_blocks_updates():
    result = compare_identity(
        {"account_number": "100", "cif": "200", "cnic": "300", "name": "Ali"},
        {"account_number": "101", "cif": "200", "cnic": "300", "name": "Ali"},
    )
    assert result["blocked"] is True
    assert "account_number" in result["conflicts"]


def test_missing_identifiers_are_reported():
    result = compare_identity(
        {"account_number": "100", "cif": "200"},
        {"account_number": "100"},
    )
    assert result["blocked"] is False
    assert "cif" in result["missing"]


def test_candidates_map_to_identity_fields():
    result = candidates_to_identity([
        {"field": "Account Number", "value": "123"},
        {"field": "CIF Number", "value": "456"},
        {"field": "CNIC Number", "value": "789"},
        {"field": "Account Holder Name (CNIC)", "value": "A Person"},
    ])
    assert result == {"account_number": "123", "cif": "456",
                      "cnic": "789", "name": "A Person"}



def test_identity_mapping_uses_semantic_labels_not_fixed_cells():
    result = candidates_to_identity([
        {"field": "Account No.", "value": "12345", "target_sheet": "Data", "target_cell": "X22"},
        {"field": "Customer ID", "value": "67890", "target_sheet": "Data", "target_cell": "G15"},
        {"field": "National Identity Number", "value": "12345-1234567-1", "target_sheet": "Data", "target_cell": "B40"},
        {"field": "Name as per CNIC", "value": "A Person", "target_sheet": "Data", "target_cell": "J7"},
    ])
    assert result == {"account_number": "12345", "cif": "67890",
                      "cnic": "12345-1234567-1", "name": "A Person"}


def test_identity_mapping_does_not_trust_legacy_cell_for_unrelated_label():
    assert candidates_to_identity([
        {"field": "Branch Code", "value": "12345", "target_sheet": "Data", "target_cell": "E6"},
        {"field": "Office Name", "value": "Main Branch", "target_sheet": "Data", "target_cell": "E7"},
    ]) == {}


def test_identity_mapping_ignores_review_only_and_non_data_candidates():
    assert candidates_to_identity([
        {"field": "CNIC", "value": "12345-1234567-1", "review_only": True},
        {"field": "Account Number", "value": "1234567890", "target_sheet": "Other", "target_cell": "A1"},
    ]) == {}



def test_existing_master_identity_conflict_blocks_first_pdf_in_session():
    # The first PDF must also be checked against populated Data values; waiting
    # for a second PDF would allow an old customer's workbook to be overwritten.
    result = compare_identity(
        {
            "account_number": "OLD-ACCOUNT",
            "cif": "OLD-CIF",
            "cnic": "11111-1111111-1",
            "name": "Previous Customer",
        },
        {
            "account_number": "NEW-ACCOUNT",
            "cif": "NEW-CIF",
            "cnic": "22222-2222222-2",
            "name": "Incoming Customer",
        },
    )
    assert result["blocked"] is True
    assert set(result["conflicts"]) == {"account_number", "cif", "cnic"}


def test_existing_master_identity_match_allows_review_not_auto_save():
    result = compare_identity(
        {"account_number": "1234567890", "cif": "25987018", "cnic": "32201-7630220-7"},
        {"account_number": "1234567890", "cif": "25987018", "cnic": "32201-7630220-7"},
    )
    assert result["blocked"] is False
    assert set(result["matches"]) == {"account_number", "cif", "cnic"}


def test_account_holder_name_with_cnic_qualifier_is_not_misclassified_as_cnic():
    assert candidates_to_identity([
        {"field": "Account Holder Name (CNIC)", "value": "A Person",
         "target_sheet": "Data", "target_cell": "K12"},
        {"field": "CNIC Number", "value": "12345-1234567-1",
         "target_sheet": "Data", "target_cell": "F22"},
    ]) == {"name": "A Person", "cnic": "12345-1234567-1"}



def test_conflicting_repeated_identity_readings_are_reported():
    result = identity_conflicts_from_candidates([
        {"field": "Account Number", "value": "123-456", "confidence": 99},
        {"field": "Account No.", "value": "123456", "confidence": 98},
        {"field": "Account Number", "value": "999-999", "confidence": 97},
        {"field": "CNIC", "value": "11111-1111111-1", "confidence": 99},
        {"field": "CNIC Number", "value": "11111 1111111 1", "confidence": 98},
    ])
    assert result == {"account_number": ["123-456", "999-999"]}


def test_identity_conflict_scan_ignores_review_only_and_non_data_rows():
    result = identity_conflicts_from_candidates([
        {"field": "CNIC", "value": "11111-1111111-1", "review_only": True},
        {"field": "CNIC", "value": "22222-2222222-2", "target_sheet": "Other"},
        {"field": "CNIC", "value": "33333-3333333-3", "not_found": True},
        {"field": "CNIC", "value": "44444-4444444-4", "ambiguous": True},
    ])
    assert result == {}


def test_identity_conflict_scan_ignores_empty_and_non_identity_values():
    result = identity_conflicts_from_candidates([
        {"field": "Account Number", "value": ""},
        {"field": "Branch Code", "value": "123"},
        {"field": "Account Number", "value": "---"},
    ])
    assert result == {}



def test_combined_identity_guard_blocks_and_preserves_baseline_details():
    baseline = {
        "blocked": False, "conflicts": [], "matches": ["cif"],
        "missing": ["cnic"], "reason": "At least one identifier matched.",
    }
    result = combine_identity_reconciliation(
        baseline, {"account_number": ["100", "200"]}
    )
    assert result["blocked"] is True
    assert result["conflicts"] == ["account_number"]
    assert result["matches"] == ["cif"]
    assert result["candidate_conflicts"] == {"account_number": ["100", "200"]}
    assert "At least one identifier matched." in result["reason"]


def test_combined_identity_guard_clears_only_pdf_conflicts_after_correction():
    baseline = {
        "blocked": False, "conflicts": [], "matches": ["account_number"],
        "missing": [], "reason": "At least one identifier matched.",
    }
    assert combine_identity_reconciliation(
        baseline, {}
    ) is baseline


def test_combined_identity_guard_keeps_cross_document_mismatch_blocked():
    baseline = {
        "blocked": True, "conflicts": ["cnic"], "matches": ["cif"],
        "missing": [], "reason": "Conflicting identity fields: cnic",
    }
    result = combine_identity_reconciliation(
        baseline, {"account_number": ["100", "200"]}
    )
    assert result["blocked"] is True
    assert set(result["conflicts"]) == {"account_number", "cnic"}
    assert "Conflicting identity fields: cnic" in result["reason"]



def test_name_variations_do_not_trigger_hard_identity_conflict():
    assert identity_conflicts_from_candidates([
        {"field": "Title of Account", "value": "MUHAMMAD ALI"},
        {"field": "Name as per CNIC", "value": "MUHAMMAD ALI KHAN"},
    ]) == {}



def test_secondary_holder_cnic_does_not_conflict_with_primary_holder():
    candidates = [
        {"field": "CNIC Number", "value": "11111-1111111-1", "holder_index": 1},
        {"field": "CNIC Number", "value": "22222-2222222-2", "holder_index": 2},
    ]
    assert identity_conflicts_from_candidates(candidates) == {}
    assert candidates_to_identity(candidates) == {
        "cnic": "11111-1111111-1",
    }


def test_explicit_joint_applicant_identity_is_not_used_as_primary_identity():
    candidates = [
        {"field": "Joint Applicant CNIC", "value": "22222-2222222-2"},
        {"field": "CNIC Number", "value": "11111-1111111-1"},
    ]
    assert candidates_to_identity(candidates) == {
        "cnic": "11111-1111111-1",
    }
    assert identity_conflicts_from_candidates(candidates) == {}



def test_joint_account_number_remains_a_primary_account_identifier():
    assert candidates_to_identity([
        {"field": "Joint Account Number", "value": "1234567890"},
    ]) == {"account_number": "1234567890"}



def test_verification_only_identity_evidence_can_block_conflicting_data_reading():
    result = identity_conflicts_from_candidates([
        {
            "field": "CNIC Number",
            "value": "11111-1111111-1",
            "target_sheet": "Data",
            "target_cell": "E6",
            "confidence": 99,
        },
        {
            "field": "CNIC Number",
            "value": "22222-2222222-2",
            "review_only": True,
            "confidence": 98,
        },
    ])
    assert result == {"cnic": ["11111-1111111-1", "22222-2222222-2"]}


def test_manually_verified_review_only_identity_still_blocks_if_values_differ():
    result = identity_conflicts_from_candidates([
        {
            "field": "CNIC Number",
            "value": "11111-1111111-1",
            "target_sheet": "Data",
            "target_cell": "E6",
            "confidence": 99,
        },
        {
            "field": "CNIC Number",
            "value": "22222-2222222-2",
            "review_only": True,
            "manual_verified": True,
            "confidence": 98,
        },
    ])
    assert result == {"cnic": ["11111-1111111-1", "22222-2222222-2"]}


def test_corrected_review_only_identity_evidence_resolves_ocr_conflict():
    result = identity_conflicts_from_candidates([
        {
            "field": "CNIC Number",
            "value": "11111-1111111-1",
            "target_sheet": "Data",
            "target_cell": "E6",
            "confidence": 99,
        },
        {
            "field": "CNIC Number",
            "value": "11111 1111111 1",
            "review_only": True,
            "manual_verified": True,
            "confidence": 98,
        },
    ])
    assert result == {}


def test_identity_normalization_supports_arabic_and_persian_digits():
    assert compare_identity(
        {"cnic": "12345-1234567-1"},
        {"cnic": "١٢٣٤٥-١٢٣٤٥٦٧-١"},
    )["matches"] == ["cnic"]
    assert compare_identity(
        {"account_number": "1234567890"},
        {"account_number": "۱۲۳۴۵۶۷۸۹۰"},
    )["matches"] == ["account_number"]



def test_existing_workbook_identity_mismatch_blocks_first_pdf():
    result = compare_identity_sources(
        {"account_number": "OLD-ACCOUNT", "cif": "OLD-CIF", "cnic": "11111-1111111-1"},
        {"account_number": "NEW-ACCOUNT", "cif": "NEW-CIF", "cnic": "22222-2222222-2"},
    )
    assert result is not None
    assert result["blocked"] is True
    assert set(result["conflicts"]) == {"account_number", "cif", "cnic"}


def test_existing_workbook_identity_match_allows_review():
    result = compare_identity_sources(
        {"account_number": "1234567890", "cif": "25987018"},
        {"account_number": "1234567890", "cif": "25987018"},
    )
    assert result is not None
    assert result["blocked"] is False
    assert set(result["matches"]) == {"account_number", "cif"}


def test_workbook_and_batch_identity_checks_both_block_when_either_conflicts():
    result = compare_identity_sources(
        {"account_number": "1234567890"},
        {"account_number": "1234567890", "cnic": "22222-2222222-2"},
        {"account_number": "1234567890", "cnic": "11111-1111111-1"},
    )
    assert result is not None
    assert result["blocked"] is True
    assert "cnic" in result["conflicts"]



def test_identity_normalization_handles_excel_integral_float_values():
    assert compare_identity(
        {"account_number": "1234567890"},
        {"account_number": 1234567890.0},
    )["matches"] == ["account_number"]


def test_identity_mapping_ignores_formula_text_in_master_cells():
    assert candidates_to_identity([
        {
            "field": "Account Number",
            "value": "=SUM(A1:A2)",
            "target_sheet": "Data",
            "target_cell": "E6",
        },
    ]) == {}



def test_third_party_cnic_labels_do_not_enter_primary_customer_identity():
    candidates = [
        {
            "field": "cnic",
            "value": "11111-1111111-1",
            "target_sheet": "Data",
            "target_cell": "K8",
            "section_context": "E REMITTNACE ANEXURE 10",
        },
        {
            "field": "CNIC",
            "value": "22222-2222222-2",
            "target_sheet": "Data",
            "target_cell": "E13",
        },
        {
            "field": "CNIC of Funds Provider",
            "value": "33333-3333333-3",
            "target_sheet": "Data",
            "target_cell": "E16",
        },
        {
            "field": "Next of Kin CNIC",
            "value": "44444-4444444-4",
            "target_sheet": "Data",
            "target_cell": "E20",
        },
        {
            "field": "Remitter CNIC",
            "value": "55555-5555555-5",
            "target_sheet": "Data",
            "target_cell": "K8",
        },
        {
            "field": "CNIC (declaration)",
            "value": "22222-2222222-2",
            "review_only": True,
            "confidence": 98,
        },
    ]
    assert candidates_to_identity(candidates) == {
        "cnic": "22222-2222222-2",
    }
    assert identity_conflicts_from_candidates(candidates) == {}


def test_additional_aof_section_does_not_exclude_primary_applicant_identity():
    assert candidates_to_identity([{
        "field": "CNIC",
        "value": "22222-2222222-2",
        "target_sheet": "Data",
        "target_cell": "E13",
        "section_context": "ADDITIONAL AOF / KYC DETAILS",
    }]) == {"cnic": "22222-2222222-2"}



def test_cnic_issue_and_expiry_dates_are_not_cnic_identifiers():
    assert candidates_to_identity([
        {
            "field": "CNIC Issue Date",
            "value": "08-10-2024",
            "target_sheet": "Data",
        },
        {
            "field": "CNIC Expiry Date",
            "value": "08-10-2034",
            "target_sheet": "Data",
        },
    ]) == {}



def test_manual_correction_can_reconcile_incoming_identity_to_workbook():
    result = compare_identity_sources(
        {"account_number": "1234567890", "cif": "25987018"},
        {"account_number": "1234567890", "cif": "25987018"},
    )
    assert result is not None
    assert result["blocked"] is False



def test_family_member_cnic_does_not_enter_primary_identity():
    assert candidates_to_identity([
        {
            "field": "Father CNIC",
            "value": "11111-1111111-1",
            "target_sheet": "Data",
        },
        {
            "field": "CNIC",
            "value": "22222-2222222-2",
            "target_sheet": "Data",
        },
    ]) == {"cnic": "22222-2222222-2"}



def test_combined_identity_sources_do_not_report_same_key_as_match_and_conflict():
    result = compare_identity_sources(
        {"account_number": "111111"},
        {"account_number": "111111", "cnic": "22222-2222222-2"},
        {"account_number": "999999", "cnic": "22222-2222222-2"},
    )
    assert result is not None
    assert result["blocked"] is True
    assert result["conflicts"] == ["account_number"]
    assert result["matches"] == ["cnic"]



def test_ambiguous_identity_candidate_is_not_used_for_customer_baseline():
    assert candidates_to_identity([
        {
            "field": "CNIC Number",
            "value": "11111-1111111-1",
            "target_sheet": "Data",
            "ambiguous": True,
        },
        {
            "field": "Account Number",
            "value": "1234567890",
            "target_sheet": "Data",
        },
    ]) == {"account_number": "1234567890"}
