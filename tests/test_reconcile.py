from aofdesk.services.reconcile import compare_identity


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
