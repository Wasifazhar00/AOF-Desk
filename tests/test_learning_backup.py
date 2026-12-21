from aofdesk.services.backup import backup_file, list_backups, restore_backup
from aofdesk.services.learning import LabelLearningStore


def test_label_alias_learning_is_persisted_and_scoped(tmp_path):
    store = LabelLearningStore(tmp_path / "rules.json")
    store.teach("Customer's Full Name", "customer_name", form="AOF")
    assert store.resolve("CUSTOMER S FULL NAME", form="AOF")["field"] == "customer_name"
    assert store.resolve("Customer's Full Name", form="KYC") is None
    reloaded = LabelLearningStore(tmp_path / "rules.json")
    assert reloaded.resolve("Customer's Full Name", form="AOF")["field"] == "customer_name"


def test_label_learning_can_export_and_import(tmp_path):
    first = LabelLearningStore(tmp_path / "a.json")
    first.teach("CNIC No.", "cnic")
    exported = first.export_rules(tmp_path / "export.json")
    second = LabelLearningStore(tmp_path / "b.json")
    assert second.import_rules(exported) == 1
    assert second.resolve("CNIC No.")["field"] == "cnic"


def test_backup_and_restore_preserves_previous_version(tmp_path):
    original = tmp_path / "master.xlsx"
    from openpyxl import Workbook, load_workbook
    workbook = Workbook()
    workbook.active["A1"] = "original"
    workbook.save(original)
    workbook.close()
    backup = backup_file(original, tmp_path / "backups")
    workbook = Workbook()
    workbook.active["A1"] = "changed"
    workbook.save(original)
    workbook.close()
    restore_backup(backup, original)
    check = load_workbook(original, read_only=True, data_only=True)
    try:
        assert check.active["A1"].value == "original"
    finally:
        check.close()
    assert len(list_backups(tmp_path / "backups")) == 1


def test_import_discards_customer_values_and_unrecognized_rule_fields(tmp_path):
    import json

    source = tmp_path / "unsafe-rules.json"
    source.write_text(json.dumps({"version": 1, "rules": [{
        "alias": "Client Name", "field": "Customer Name", "form": "AOF",
        "target_sheet": "Data", "target_cell": "E7",
        "customer_value": "Real Customer", "value": "Private Value",
        "source_text": "Sensitive PDF text", "note": "Real Customer CNIC 12345-1234567-1",
    }]}), encoding="utf-8")
    store = LabelLearningStore(tmp_path / "active.json")
    assert store.import_rules(source) == 1
    saved = json.loads((tmp_path / "active.json").read_text(encoding="utf-8"))
    rule = saved["rules"][0]
    assert rule["alias"] == "Client Name"
    assert rule["target_cell"] == "E7"
    assert "customer_value" not in rule
    assert "value" not in rule
    assert "source_text" not in rule
    assert "12345" not in json.dumps(rule)


def test_import_rejects_invalid_region_anchor_without_partial_changes(tmp_path):
    import json
    import pytest

    source = tmp_path / "invalid-anchor.json"
    source.write_text(json.dumps({"rules": [{
        "alias": "Phone", "field": "Phone Number", "form": "AOF",
        "target_sheet": "Data", "target_cell": "E20",
        "region_anchor": {"page_index": 0, "rect": [0.8, 0.2, 0.1, 0.3],
                          "page_size": [595, 842]},
    }]}), encoding="utf-8")
    store = LabelLearningStore(tmp_path / "active.json")
    store.teach("Existing label", "Existing field", form="AOF")
    before = list(store.rules)
    with pytest.raises(ValueError, match="no valid label mappings"):
        store.import_rules(source)
    assert store.rules == before


def test_restore_rejects_corrupted_backup_without_touching_destination(tmp_path):
    import pytest

    source = tmp_path / "master.xlsx"
    from openpyxl import Workbook
    workbook = Workbook()
    workbook.active["A1"] = "original backup bytes"
    workbook.save(source)
    workbook.close()
    backup = backup_file(source, tmp_path / "backups")
    destination = tmp_path / "destination.xlsx"
    destination.write_bytes(b"keep this destination")
    backup.write_bytes(b"corrupted backup bytes")

    with pytest.raises(OSError, match="integrity check failed"):
        restore_backup(backup, destination)
    assert destination.read_bytes() == b"keep this destination"


def test_backup_sidecar_contains_sha256_and_restore_is_verified(tmp_path):
    import hashlib

    source = tmp_path / "master.xlsx"
    from openpyxl import Workbook, load_workbook
    workbook = Workbook()
    workbook.active["A1"] = "verified bytes"
    workbook.save(source)
    workbook.close()
    backup = backup_file(source, tmp_path / "backups")
    expected = hashlib.sha256(source.read_bytes()).hexdigest()
    assert backup.with_name(backup.name + ".sha256").read_text().strip() == expected
    workbook = Workbook()
    workbook.active["A1"] = "changed"
    workbook.save(source)
    workbook.close()
    restore_backup(backup, source)
    check = load_workbook(source, read_only=True, data_only=True)
    try:
        assert check.active["A1"].value == "verified bytes"
    finally:
        check.close()
