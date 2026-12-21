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
    assert store.resolve("شناختی کارڈ نمبر", form="NBP AOF", target_sheet="Data")["field"] == "CNIC"
    rule = store.rules[0]
    assert rule["hit_count"] == 1
    assert rule["last_used_at"]
    store.set_enabled(0, False)
    assert store.resolve("CNIC Number", form="NBP AOF") is None
    store.set_enabled(0, True)
    assert store.resolve("CNIC Number", form="NBP AOF", target_sheet="Data")["field"] == "CNIC"
    assert store.rules[0]["enabled"] is True


def test_learning_backup_retention_is_bounded_to_twenty(tmp_path):
    store = LabelLearningStore(tmp_path / "rules.json")
    store.teach("First", "Field")
    for index in range(25):
        store.teach(f"Alias {index}", f"Field {index}")
    backups = list((tmp_path / "rule_backups").glob("label_rules_*.json"))
    assert len(backups) <= 20


def test_learning_dry_run_conflicts_import_preview_and_form_bundle(tmp_path):
    import json
    store = LabelLearningStore(tmp_path / "label_rules.json")
    store.teach("Phone Number", "Customer Phone", form="NBP", target_sheet="Data", target_cell="E20")
    store.teach("Phone Number", "Emergency Phone", form="NBP", target_sheet="Data", target_cell="E21")
    dry = store.test_mapping("Phone Number", form="NBP", target_sheet="Data")
    assert dry["status"] == "conflict"
    assert len(store.conflicts()) == 1
    before_hits = [rule["hit_count"] for rule in store.rules]
    assert store.test_mapping("Phone Number", form="NBP", target_cell="E20")["status"] == "matched"
    assert [rule["hit_count"] for rule in store.rules] == before_hits
    incoming = tmp_path / "incoming.json"
    incoming.write_text(json.dumps({"rules": [{"alias": "Phone Number", "field": "Customer Phone", "form": "NBP", "target_sheet": "Data", "target_cell": "E20"}, {"alias": "New label", "field": "New field", "form": "NBP"}]}), encoding="utf-8")
    preview = store.preview_import(incoming)
    assert {item["status"] for item in preview} == {"Unchanged", "New"}
    bundle = store.export_form_bundle(tmp_path / "nbp.bundle.json", "NBP")
    payload = json.loads(bundle.read_text(encoding="utf-8"))
    assert payload["schema_version"] == 1 and len(payload["sha256"]) == 64
    assert len(payload["rules"]) == 2


def test_learning_backup_restore_replaces_snapshot_safely(tmp_path):
    store = LabelLearningStore(tmp_path / "label_rules.json")
    store.teach("Old label", "Old field", form="NBP")
    store.teach("New label", "New field", form="NBP")
    backup = next((tmp_path / "rule_backups").glob("label_rules_*.json"))
    assert store.restore_snapshot(backup) == 1
    assert store.resolve("Old label", form="NBP")["field"] == "Old field"
    assert store.resolve("New label", form="NBP") is None

 

def test_rule_override_effectiveness_and_template_fingerprint(tmp_path):
    store = LabelLearningStore(tmp_path / "rules.json")
    store.teach("Name", "Customer Name", form="NBP", target_sheet="Data", target_cell="E5")
    for _ in range(3):
        store.resolve("Name", form="NBP", target_sheet="Data", target_cell="E5")
    assert store.record_override("Name", form="NBP", target_cell="E5") == 1
    assert store.record_override("Name", form="NBP", target_cell="E5") == 1
    warnings = store.effectiveness_warnings()
    assert len(warnings) == 1
    assert warnings[0]["override_rate"] >= 0.4
    first = store.page_template_fingerprint([595, 842], "AOF Account Name")
    same = store.page_template_fingerprint([595, 842], " AOF   Account Name ")
    changed = store.page_template_fingerprint([600, 842], "AOF Account Name")
    assert first == same and first != changed

 

def test_conflict_winner_disables_competing_mapping(tmp_path):
    store = LabelLearningStore(tmp_path / "rules.json")
    store.teach("Phone", "Primary phone", form="NBP", target_sheet="Data", target_cell="E20")
    store.teach("Phone", "Emergency phone", form="NBP", target_sheet="Data", target_cell="E21")
    assert store.choose_conflict_winner(0) == 1
    assert store.rules[0]["enabled"] is True
    assert store.rules[1]["enabled"] is False
    assert store.resolve("Phone", form="NBP", target_sheet="Data")["field"] == "Primary phone"


def test_form_bundle_import_rejects_tampered_hash(tmp_path):
    import json
    store = LabelLearningStore(tmp_path / "rules.json")
    store.teach("Name", "Customer Name", form="NBP")
    bundle = store.export_form_bundle(tmp_path / "bundle.json", "NBP")
    payload = json.loads(bundle.read_text(encoding="utf-8"))
    payload["rules"][0]["field"] = "Changed field"
    bundle.write_text(json.dumps(payload), encoding="utf-8")
    try:
        store.preview_import(bundle)
    except ValueError as exc:
        assert "integrity" in str(exc).casefold()
    else:
        raise AssertionError("Tampered form bundle was accepted")

 

def test_region_anchor_requires_matching_template_fingerprint(tmp_path):
    store = LabelLearningStore(tmp_path / "rules.json")
    fingerprint = store.page_template_fingerprint([595, 842], "Static NBP form headings")
    store.teach("CNIC", "CNIC Number", form="NBP", target_sheet="Data",
        target_cell="E13", region_anchor={
            "page_index": 0, "rect": [0.1, 0.2, 0.6, 0.3],
            "page_size": [595, 842], "template_fingerprint": fingerprint,
        })
    assert store.matching_region_anchor(
        "CNIC", form="NBP", template_fingerprint=fingerprint
    )["page_index"] == 0
    assert store.matching_region_anchor(
        "CNIC", form="NBP", template_fingerprint="0" * 64
    ) is None


def test_learning_audit_records_operator_without_customer_values(tmp_path):
    store = LabelLearningStore(tmp_path / "rules.json")
    store.teach("Account title", "Account Title", form="NBP", approved_by="Operator A")
    restored = LabelLearningStore(tmp_path / "rules.json")
    assert restored.audit[-1]["approved_by"] == "Operator A"
    assert "customer_value" not in restored.audit[-1]
    assert restored.audit[-1]["timestamp"]


def test_selective_import_preview_applies_only_checked_rows(tmp_path):
    import json
    store = LabelLearningStore(tmp_path / "rules.json")
    store.teach("Existing", "Old field", form="NBP", target_sheet="Data", target_cell="E5")
    incoming = tmp_path / "incoming.json"
    incoming.write_text(json.dumps({"rules": [
        {"alias": "Existing", "field": "Changed field", "form": "NBP", "target_sheet": "Data", "target_cell": "E5"},
        {"alias": "New", "field": "New field", "form": "NBP", "target_sheet": "Data", "target_cell": "E6"},
    ]}), encoding="utf-8")
    preview = store.preview_import(incoming)
    assert [item["status"] for item in preview] == ["Changed", "New"]
    assert store.apply_import_preview(preview, [1]) == 1
    assert store.resolve("Existing", form="NBP", target_sheet="Data", target_cell="E5")["field"] == "Old field"
    assert store.resolve("New", form="NBP", target_sheet="Data", target_cell="E6")["field"] == "New field"


def test_audit_and_region_fingerprint_are_local_metadata(tmp_path):
    store = LabelLearningStore(tmp_path / "rules.json")
    fingerprint = store.page_template_fingerprint([595, 842], "NBP account opening form")
    anchor = {"page_index": 0, "rect": [0.1, 0.2, 0.8, 0.3],
              "page_size": [595, 842], "template_fingerprint": fingerprint}
    store.teach("Account title", "Account Name", form="NBP", region_anchor=anchor,
                approved_by="Operator A", field_type="text")
    assert store.audit[-1]["approved_by"] == "Operator A"
    assert store.rules[0]["field_type"] == "text"
    assert len(store.matching_region_anchors(form="NBP", template_fingerprint=fingerprint)) == 1
    assert store.matching_region_anchors(form="NBP", template_fingerprint="different") == []
    restored = LabelLearningStore(tmp_path / "rules.json")
    assert restored.audit[-1]["alias"] == "Account title"



def test_region_anchor_match_ignores_target_sheet_default_filter(tmp_path):
    store = LabelLearningStore(tmp_path / "rules.json")
    fingerprint = store.page_template_fingerprint([595, 842], "Static NBP form headings")
    store.teach("CNIC", "CNIC Number", form="NBP", target_sheet="Data",
                target_cell="E13", region_anchor={
                    "page_index": 0, "rect": [0.1, 0.2, 0.6, 0.3],
                    "page_size": [595, 842], "template_fingerprint": fingerprint,
                })
    assert store.matching_region_anchor(
        "CNIC", form="NBP", template_fingerprint=fingerprint
    )["page_index"] == 0


def test_merge_rules_only_combines_identical_destinations(tmp_path):
    store = LabelLearningStore(tmp_path / "rules.json")
    store.teach("Client Name", "Account Name", form="NBP", target_sheet="Data",
                target_cell="E5", urdu_alias="کلائنٹ نام")
    store.teach("Applicant Name", "Account Name", form="NBP", target_sheet="Data",
                target_cell="E5")
    merged = store.merge_rules([0, 1], approved_by="Operator")
    assert merged["aliases"] == ["Client Name", "Applicant Name"]
    assert merged["urdu_aliases"] == ["کلائنٹ نام"]
    assert len(store.rules) == 1
    assert store.resolve("Applicant Name", form="NBP", target_sheet="Data", target_cell="E5")
    assert store.resolve("کلائنٹ نام", form="NBP", target_sheet="Data", target_cell="E5")
    assert store.rules[0]["hit_count"] == 2
    assert store.audit[-1]["action"] == "merge_rules"


def test_merge_rules_refuses_different_destinations(tmp_path):
    import pytest
    store = LabelLearningStore(tmp_path / "rules.json")
    store.teach("Phone", "Primary phone", form="NBP", target_sheet="Data", target_cell="E20")
    store.teach("Phone", "Emergency phone", form="NBP", target_sheet="Data", target_cell="E21")
    with pytest.raises(ValueError, match="different form profiles or Data destinations"):
        store.merge_rules([0, 1])
    assert len(store.rules) == 2


def test_rule_usage_is_persisted_once_after_batch(tmp_path, monkeypatch):
    store = LabelLearningStore(tmp_path / "rules.json")
    store.teach("Customer Name", "Name", form="AOF", target_sheet="Data", target_cell="E7")
    calls = []
    original_save = store.save

    def counted_save(*, backup=True):
        calls.append(backup)
        return original_save(backup=backup)

    monkeypatch.setattr(store, "save", counted_save)
    for _ in range(50):
        assert store.resolve(
            "Customer Name", form="AOF", target_sheet="Data", target_cell="E7"
        )["field"] == "Name"
    assert calls == []
    assert store.flush_usage_stats() is True
    assert calls == [False]
    assert store.flush_usage_stats() is False
    restored = LabelLearningStore(tmp_path / "rules.json")
    assert restored.rules[0]["hit_count"] == 50



def test_legacy_learning_rules_migrate_into_learning_folder(tmp_path, monkeypatch):
    import json
    from aofdesk.services.learning import default_rules_path

    root = tmp_path / "portable-data"
    root.mkdir()
    legacy = root / "label_rules.json"
    legacy.write_text(json.dumps({
        "version": 1,
        "rules": [{"alias": "Old CNIC label", "field": "CNIC", "form": "NBP"}],
        "audit": [],
    }), encoding="utf-8")
    backup_dir = root / "rule_backups"
    backup_dir.mkdir()
    (backup_dir / "label_rules_20260101-010101-000001.json").write_text(
        json.dumps({"rules": [{"alias": "older snapshot"}], "audit": []}),
        encoding="utf-8",
    )
    monkeypatch.setenv("AOF_DESK_PORTABLE_DIR", str(root))

    target = default_rules_path()
    assert target == root / "Learning" / "label_rules.json"
    assert json.loads(target.read_text(encoding="utf-8"))["rules"][0]["alias"] == "Old CNIC label"
    assert legacy.exists()
    assert len(list((target.parent / "rule_backups").glob("label_rules_*.json"))) == 1


def test_read_only_install_migrates_legacy_rules_to_localappdata(tmp_path, monkeypatch):
    import json
    import sys
    from pathlib import Path
    from aofdesk.services.learning import default_rules_path

    app_folder = tmp_path / "Program Files" / "AOF Desk"
    legacy_root = app_folder / "AOF-Desk-Data"
    legacy_root.mkdir(parents=True)
    legacy = legacy_root / "label_rules.json"
    legacy.write_text(json.dumps({
        "version": 1,
        "rules": [{"alias": "Legacy phone", "field": "Phone", "form": "NBP"}],
        "audit": [],
    }), encoding="utf-8")
    local_data = tmp_path / "LocalAppData"
    monkeypatch.delenv("AOF_DESK_PORTABLE_DIR", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(local_data))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(app_folder / "AOF-Desk.exe"))
    original_write_text = Path.write_text

    def deny_install_data_writes(path, *args, **kwargs):
        if path.parent == legacy_root:
            raise PermissionError("simulated Program Files access denied")
        return original_write_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", deny_install_data_writes)

    target = default_rules_path()
    assert target == local_data / "AOF Desk" / "Learning" / "label_rules.json"
    payload = json.loads(target.read_text(encoding="utf-8"))
    assert payload["rules"][0]["alias"] == "Legacy phone"
    assert legacy.exists()



def test_corrupt_learning_store_is_preserved_for_recovery(tmp_path):
    path = tmp_path / "label_rules.json"
    original = b'{"rules":[broken json'
    path.write_bytes(original)

    store = LabelLearningStore(path)

    assert store.rules == []
    assert store.audit == []
    assert store.recovered_corrupt_file is not None
    assert store.recovered_corrupt_file.read_bytes() == original
    assert not path.exists()

    store.teach("Client Name", "Account Holder Name", form="AOF")
    restored = LabelLearningStore(path)
    assert restored.resolve("Client Name", form="AOF")["field"] == "Account Holder Name"


def test_learning_save_uses_atomic_replace_and_leaves_no_temp_files(tmp_path):
    import json

    path = tmp_path / "label_rules.json"
    store = LabelLearningStore(path)
    store.teach("Old label", "Old field", form="NBP")
    before = path.read_bytes()

    store.teach("New label", "New field", form="NBP")

    payload = json.loads(path.read_text(encoding="utf-8"))
    assert len(payload["rules"]) == 2
    assert path.read_bytes() != before
    assert not list(tmp_path.glob(".label_rules.json.*.tmp"))


def test_workbook_save_event_is_persisted_without_customer_values_or_paths(tmp_path):
    import json

    path = tmp_path / "label_rules.json"
    store = LabelLearningStore(path)
    store.record_event(
        "Workbook Saved",
        approved_by="Operator",
        details={
            "update_count": 7, "clear_count": 1, "field_count": 8,
            "save_mode": "compatibility",
            "customer_name": "PRIVATE CUSTOMER",
            "output_path": "C:/Private/customer.xlsx",
        },
    )

    restored = LabelLearningStore(path)
    event = restored.audit[-1]
    assert event["action"] == "workbook_saved"
    assert event["approved_by"] == "Operator"
    assert event["update_count"] == 7
    assert event["clear_count"] == 1
    assert event["field_count"] == 8
    assert event["save_mode"] == "compatibility"
    serialized = json.dumps(event)
    assert "PRIVATE CUSTOMER" not in serialized
    assert "customer.xlsx" not in serialized
    assert "output_path" not in event


def test_workflow_audit_event_rolls_back_in_memory_when_persist_fails(tmp_path, monkeypatch):
    import pytest

    store = LabelLearningStore(tmp_path / "label_rules.json")
    store.teach("Name", "Customer Name", form="AOF")
    previous = list(store.audit)

    def fail_save(*, backup=True):
        raise OSError("simulated disk failure")

    monkeypatch.setattr(store, "save", fail_save)
    with pytest.raises(OSError, match="simulated disk failure"):
        store.record_event("workbook_saved", details={"update_count": 1})

    assert store.audit == previous
