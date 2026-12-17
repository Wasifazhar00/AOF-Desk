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
