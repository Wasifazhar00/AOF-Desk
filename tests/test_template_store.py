from pathlib import Path

from openpyxl import Workbook, load_workbook

from aofdesk.services.template_store import get_saved_template, install_template


def _make_workbook(path: Path, marker: str) -> None:
    workbook = Workbook()
    workbook.active.title = "Data"
    workbook["Data"]["A1"] = marker
    workbook.create_sheet("Customer Form")["A1"] = "Keep this form"
    workbook.save(path)
    workbook.close()


def test_install_template_copies_all_sheets_and_makes_copy_writable(tmp_path, monkeypatch):
    source = tmp_path / "source.xlsx"
    managed = tmp_path / "managed"
    _make_workbook(source, "source-data")
    original_bytes = source.read_bytes()
    source.chmod(0o444)

    target = install_template(source, managed)

    assert target == managed / "AOF_Master_Template.xlsx"
    assert target.is_file()
    assert target.stat().st_mode & 0o200
    assert source.read_bytes() == original_bytes
    workbook = load_workbook(target, read_only=True, data_only=True)
    try:
        assert workbook.sheetnames == ["Data", "Customer Form"]
        assert workbook["Data"]["A1"].value == "source-data"
        assert workbook["Customer Form"]["A1"].value == "Keep this form"
    finally:
        workbook.close()


def test_replacing_template_keeps_backup_and_updates_content(tmp_path):
    source_a = tmp_path / "first.xlsx"
    source_b = tmp_path / "second.xlsx"
    managed = tmp_path / "managed"
    _make_workbook(source_a, "old-template")
    _make_workbook(source_b, "new-template")

    target = install_template(source_a, managed)
    install_template(source_b, managed)

    workbook = load_workbook(target, read_only=True, data_only=True)
    try:
        assert workbook["Data"]["A1"].value == "new-template"
    finally:
        workbook.close()
    backups = list((managed / "Backups").glob("*.xlsx"))
    assert backups


def test_saved_template_uses_local_appdata_and_returns_writable_copy(tmp_path, monkeypatch):
    monkeypatch.setenv("AOF_DESK_PORTABLE_DIR", str(tmp_path / "portable"))
    source = tmp_path / "source.xlsx"
    _make_workbook(source, "saved")
    expected = install_template(source)

    saved = get_saved_template()

    assert saved == expected
    with saved.open("r+b"):
        pass

def test_failed_extension_switch_keeps_previous_template(tmp_path, monkeypatch):
    from aofdesk.services import template_store

    old_source = tmp_path / "old.xlsx"
    new_source = tmp_path / "new.xlsm"
    managed = tmp_path / "managed"
    _make_workbook(old_source, "previous")
    _make_workbook(new_source, "replacement")
    old_target = install_template(old_source, managed)
    old_bytes = old_target.read_bytes()

    def interrupted_copy(*args, **kwargs):
        raise OSError("simulated interrupted copy")

    monkeypatch.setattr(template_store.shutil, "copy2", interrupted_copy)
    try:
        install_template(new_source, managed)
    except OSError as exc:
        assert "interrupted" in str(exc)
    else:
        raise AssertionError("Interrupted copy must fail")

    assert old_target.is_file()
    assert old_target.read_bytes() == old_bytes
    assert not (managed / "AOF_Master_Template.xlsm").exists()



def test_corrupt_template_is_rejected_without_replacing_installed_template(tmp_path):
    import pytest

    managed = tmp_path / "managed"
    good = tmp_path / "good.xlsx"
    bad = tmp_path / "broken.xlsx"
    _make_workbook(good, "known-good")
    target = install_template(good, managed)
    original = target.read_bytes()
    bad.write_bytes(b"not an Excel package")

    with pytest.raises(OSError, match="damaged or cannot be opened"):
        install_template(bad, managed)

    assert target.read_bytes() == original
    workbook = load_workbook(target, read_only=True)
    try:
        assert workbook["Data"]["A1"].value == "known-good"
    finally:
        workbook.close()


def test_corrupt_template_copy_is_not_committed(tmp_path, monkeypatch):
    import pytest
    from aofdesk.services import template_store

    source = tmp_path / "source.xlsx"
    managed = tmp_path / "managed"
    _make_workbook(source, "source")
    target = install_template(source, managed)
    original = target.read_bytes()

    real_copy = template_store.shutil.copy2

    def corrupt_copy(src, dst, *args, **kwargs):
        result = real_copy(src, dst, *args, **kwargs)
        if ".importing" in Path(dst).name:
            Path(dst).write_bytes(b"corrupted during copy")
        return result

    monkeypatch.setattr(template_store.shutil, "copy2", corrupt_copy)
    with pytest.raises(OSError, match="size verification|damaged or cannot be opened"):
        install_template(source, managed)

    assert target.read_bytes() == original
