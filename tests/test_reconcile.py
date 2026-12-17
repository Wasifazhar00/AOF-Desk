from aofdesk.services.reconcile import compare_identity

def test_conflicting_identifiers_block_bulk_update():
    result = compare_identity({"account_number": "4520110663", "cif": "25987561"}, {"account_number": "4520105044", "cif": "25987018"})
    assert result["blocked"] is True
    assert "account_number" in result["conflicts"]

def test_matching_identifier_only_allows_review():
    result = compare_identity({"account_number": "00123", "name": "ALICE"}, {"account_number": "00123", "name": "ALICE B"})
    assert result["blocked"] is False
    assert result["matches"] == ["account_number"]
