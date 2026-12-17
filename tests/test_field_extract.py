from aofdesk.services.field_extract import extract_labeled_candidates
from aofdesk.services.learning import LabelLearningStore
from aofdesk.services.pdf_reader import ExtractedPage


def test_extracts_same_line_and_next_line_values():
    page = ExtractedPage(1, "Account Number: 123456\nCIF No\n98765", False, 6)
    result = extract_labeled_candidates([page])
    values = {item["field"]: item["value"] for item in result}
    assert values["account_number"] == "123456"
    assert values["cif"] == "98765"


def test_learned_label_alias_is_used(tmp_path):
    store = LabelLearningStore(tmp_path / "rules.json")
    store.teach("Client's CNIC", "cnic", form="AOF")
    page = ExtractedPage(2, "Client's CNIC: 12345-1234567-1", False, 5)
    result = extract_labeled_candidates([page], store, form="AOF")
    assert result[0]["field"] == "cnic"
    assert result[0]["value"] == "12345-1234567-1"


def test_detects_joint_account_scope():
    from aofdesk.services.field_extract import detect_form_scope

    page = ExtractedPage(1, "Application for Joint Account", False, 4)
    assert detect_form_scope([page], ["Savings", "Joint Account", "Current"]) == "Joint Account"


def test_ambiguous_account_type_keeps_general_scope():
    from aofdesk.services.field_extract import detect_form_scope

    page = ExtractedPage(1, "Account Opening Form", False, 3)
    assert detect_form_scope([page], ["Savings", "Joint Account", "Current"]) == "*"
