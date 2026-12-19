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
