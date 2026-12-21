from datetime import datetime, timedelta
from openpyxl import Workbook, load_workbook
import pytest

from aofdesk.services.backup import backup_file, cleanup_working_copies, delete_working_copy
from aofdesk.services.workbook import (\n    clear_customer_values_compat, clear_customer_values_ooxml, save_cell_updates,\n)


def test_customer_reset_clears_only_data_destination_cells(tmp_path):
    path = tmp_path / "working.xlsx"
    wb = Workbook()
    data = wb.active
    data.title = "Data"
    data["D6"] = "CNIC"
    data["E6"] = "3520212345671"
    data["D7"] = "Mobile"
    data["E7"] = "03001234567"
    form = wb.create_sheet("Form")
    form["A1"] = "=Data!E6"
    wb.save(path)
    wb.close()

    clear_customer_values_compat(path, ["E6", "E7"])

    check = load_workbook(path, data_only=False)
    assert check["Data"]["D6"].value == "CNIC"
    assert check["Data"]["E6"].value is None
    assert check["Data"]["E7"].value is None
    assert check["Form"]["A1"].value == "=Data!E6"
    check.close()


def test_customer_reset_refuses_formula_destinations(tmp_path):
    path = tmp_path / "working.xlsx"
    wb = Workbook()
    wb.active.title = "Data"
    wb["Data"]["E6"] = "=1+1"
    wb.save(path)
    wb.close()

    with pytest.raises(ValueError, match="contains a formula"):
        clear_customer_values_compat(path, ["E6"])


def test_backup_retention_keeps_latest_ten(tmp_path):
    folder = tmp_path / "AOF-Desk Backups"
    folder.mkdir()
    source = tmp_path / "source.xlsx"
    source.write_bytes(b"same workbook")
    for _ in range(12):
        backup_file(source, folder)
    assert len(list(folder.glob("*.xlsx"))) == 10


def test_working_copy_cleanup_only_removes_old_app_working_files(tmp_path):
    old = tmp_path / "template_AOF-Desk_Working_old.xlsx"
    recent = tmp_path / "template_AOF-Desk_Working_recent.xlsx"
    unrelated = tmp_path / "customer_output.xlsx"
    for item in (old, recent, unrelated):
        item.write_bytes(b"data")
    old_time = (datetime.now() - timedelta(days=45)).timestamp()
    import os
    os.utime(old, (old_time, old_time))

    removed = cleanup_working_copies(tmp_path, keep=recent)

    assert removed == [old]
    assert recent.exists()
    assert unrelated.exists()


def test_delete_working_copy_refuses_user_output_and_source_files(tmp_path):
    folder = tmp_path / "Working"
    folder.mkdir()
    owned = folder / "template_AOF-Desk_Working_20261218-100000.xlsx"
    user_output = folder / "customer_reviewed.xlsx"
    outside = tmp_path / "source_AOF-Desk_Working_20261218-100000.xlsx"
    for item in (owned, user_output, outside):
        item.write_bytes(b"data")

    assert delete_working_copy(owned, folder)
    assert not owned.exists()
    assert not delete_working_copy(user_output, folder)
    assert not delete_working_copy(outside, folder)
    assert user_output.exists()
    assert outside.exists()


def test_customer_save_backs_up_original_template_not_transient_working_copy(tmp_path):
    original = tmp_path / "bank_template.xlsx"
    working = tmp_path / "bank_template_AOF-Desk_Working_20261218-100000.xlsx"
    output = tmp_path / "customer_one_reviewed.xlsx"
    wb = Workbook()
    wb.active.title = "Data"
    wb["Data"]["E6"] = "old"
    wb.save(original)
    wb.close()
    original.replace(working)
    # Keep an independent original-template file for the backup reference.
    wb = Workbook()
    wb.active.title = "Data"
    wb["Data"]["E6"] = "template"
    wb.save(original)
    wb.close()

    backup_dir = tmp_path / "AOF-Desk Backups"
    backup = save_cell_updates(
        working, output,
        [{"sheet": "Data", "cell": "E6", "decision": "update", "value": "new"}],
        backup_dir=backup_dir,
        backup_reference=original,
    )

    assert backup.name.startswith("bank_template_")
    assert backup.parent == backup_dir


def test_ooxml_customer_reset_preserves_form_sheet_package_part(tmp_path):
    import zipfile

    path = tmp_path / "working.xlsx"
    wb = Workbook()
    data = wb.active
    data.title = "Data"
    data["E6"] = "3520212345671"
    data["E7"] = "03001234567"
    form = wb.create_sheet("Form")
    form["A1"] = "=Data!E6"
    form["B1"] = "Keep this form text"
    wb.save(path)
    wb.close()

    with zipfile.ZipFile(path) as archive:
        original_form_xml = archive.read("xl/worksheets/sheet2.xml")
        original_data_xml = archive.read("xl/worksheets/sheet1.xml")

    clear_customer_values_ooxml(path, ["E6", "E7"])

    with zipfile.ZipFile(path) as archive:
        assert archive.read("xl/worksheets/sheet2.xml") == original_form_xml
        assert archive.read("xl/worksheets/sheet1.xml") != original_data_xml
    check = load_workbook(path, data_only=False)
    assert check["Data"]["E6"].value is None
    assert check["Data"]["E7"].value is None
    assert check["Form"]["A1"].value == "=Data!E6"
    assert check["Form"]["B1"].value == "Keep this form text"
    check.close()


def test_ooxml_customer_reset_refuses_formula_destinations(tmp_path):
    path = tmp_path / "working.xlsx"
    wb = Workbook()
    wb.active.title = "Data"
    wb["Data"]["E6"] = "=1+1"
    wb.save(path)
    wb.close()

    with pytest.raises(ValueError, match="contains a formula"):
        clear_customer_values_ooxml(path, ["E6"])
