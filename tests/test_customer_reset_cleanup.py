from datetime import datetime, timedelta
from pathlib import Path

from openpyxl import Workbook, load_workbook
import pytest

from aofdesk.services.backup import backup_file, cleanup_working_copies, prune_backups
from aofdesk.services.workbook import clear_customer_values_compat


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
    for index in range(12):
        source = tmp_path / f"source{index}.xlsx"
        source.write_bytes(str(index).encode())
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
