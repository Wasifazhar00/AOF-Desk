from aofdesk.services.learning import LabelLearningStore


def test_learning_rules_persist_and_previous_version_is_backed_up(tmp_path):
    store = LabelLearningStore(tmp_path / "label_rules.json")
    store.teach("Client Full Name", "Account Holder Name", form="AOF")
    store.teach("Customer Name", "Account Holder Name", form="AOF")
    backups = list((tmp_path / "rule_backups").glob("label_rules_*.json"))
    assert len(backups) == 1
    restored = LabelLearningStore(tmp_path / "label_rules.json")
    assert len(restored.rules) == 2
    assert restored.resolve("Client Full Name", form="AOF") is not None


def test_approved_region_anchor_is_persisted_without_customer_values(tmp_path):
    store = LabelLearningStore(tmp_path / "label_rules.json")
    anchor = {"page_index": 2, "rect": [0.1, 0.2, 0.6, 0.3], "page_size": [595.28, 841.89]}
    store.teach("Alternate CNIC label", "CNIC Number", form="KFS Current",
                target_sheet="Data", target_cell="E13", region_anchor=anchor)
    restored = LabelLearningStore(tmp_path / "label_rules.json")
    rule = restored.resolve("Alternate CNIC label", form="KFS Current", target_sheet="Data")
    assert rule["region_anchor"] == anchor
    assert "customer_value" not in rule
    assert "value" not in rule
