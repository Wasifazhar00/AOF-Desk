from aofdesk.services.reconcile import compare_identity, candidates_to_identity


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



def test_candidates_use_data_target_cells_even_when_labels_are_custom():
    result = candidates_to_identity([
        {"field": "Account Number", "value": "12345", "target_sheet": "Data",
         "target_cell": "E6"},
        {"field": "CIF Number", "value": "67890", "target_sheet": "Data",
         "target_cell": "H8"},
        {"field": "CNIC", "value": "12345-1234567-1", "target_sheet": "Data",
         "target_cell": "E13"},
        {"field": "Account holder name", "value": "A Person", "target_sheet": "Data",
         "target_cell": "E7"},
    ])
    assert result == {
        "account_number": "12345",
        "cif": "67890",
        "cnic": "12345-1234567-1",
        "name": "A Person",
    }
