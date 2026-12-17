from pathlib import Path
import json

from aofdesk.services.learning import LabelLearningStore, normalize_label
from aofdesk.services.backup import backup_file, restore_backup, list_backups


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
    original.write_bytes(b"original")
    backup = backup_file(original, tmp_path / "backups")
    original.write_bytes(b"changed")
    restore_backup(backup, original)
    assert original.read_bytes() == b"original"
    assert len(list_backups(tmp_path / "backups")) == 1
