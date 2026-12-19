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


def test_frozen_portable_build_stores_learning_beside_executable(tmp_path, monkeypatch):
    import sys
    from aofdesk.services.learning import default_rules_path

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "AOF-Desk.exe"))
    path = default_rules_path()
    assert path == tmp_path / "AOF-Desk-Data" / "Learning" / "label_rules.json"
    assert path.parent.is_dir()


def test_same_pdf_label_can_be_learned_for_two_distinct_destinations(tmp_path):
    store = LabelLearningStore(tmp_path / "label_rules.json")
    store.teach("Phone Number", "Customer Contact Number", form="AOF",
                target_sheet="Data", target_cell="E20")
    store.teach("Phone Number", "Emergency Contact Number", form="AOF",
                target_sheet="Data", target_cell="E21")
    matching = [rule for rule in store.rules if rule["normalized_alias"] == "phone number"]
    assert len(matching) == 2
    assert {rule["target_cell"] for rule in matching} == {"E20", "E21"}
    assert store.resolve("Phone Number", form="AOF", target_sheet="Data") is None
    assert store.resolve("Phone Number", form="AOF", target_sheet="Data",
                         target_cell="E20")["field"] == "Customer Contact Number"



def test_urdu_alias_and_enabled_toggle_are_first_class(tmp_path):
    store = LabelLearningStore(tmp_path / "rules.json")
    store.teach("CNIC Number", "CNIC", form="NBP AOF",
                target_sheet="Data", target_cell="E13",
                urdu_alias="شناختی کارڈ نمبر")
    assert store.resolve("شناختی کارڈ نمبر", form="NBP AOF")["field"] == "CNIC"
    rule = store.rules[0]
    assert rule["hit_count"] == 1
    assert rule["last_used_at"]
    store.set_enabled(0, False)
    assert store.resolve("CNIC Number", form="NBP AOF") is None
    store.set_enabled(0, True)
    assert store.resolve("CNIC Number", form="NBP AOF")["field"] == "CNIC"
    assert store.rules[0]["enabled"] is True


def test_learning_backup_retention_is_bounded_to_twenty(tmp_path):
    store = LabelLearningStore(tmp_path / "rules.json")
    store.teach("First", "Field")
    for index in range(25):
        store.teach(f"Alias {index}", f"Field {index}")
    backups = list((tmp_path / "rule_backups").glob("label_rules_*.json"))
    assert len(backups) <= 20
