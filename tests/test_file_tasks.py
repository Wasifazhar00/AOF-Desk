from pathlib import Path

from aofdesk.services.file_tasks import make_backup_task, make_restore_task


def test_backup_task_runs_and_returns_created_backup(tmp_path):
    source = tmp_path / "master.xlsx"
    from openpyxl import Workbook, load_workbook
    workbook = Workbook()
    workbook.active["A1"] = "master-data"
    workbook.save(source)
    workbook.close()

    result = make_backup_task(source)(lambda *args: None, _Token())

    backup = Path(result["path"])
    assert result["mode"] == "backup"
    check = load_workbook(backup, read_only=True, data_only=True)
    try:
        assert check.active["A1"].value == "master-data"
    finally:
        check.close()
    assert backup.parent.name == "AOF-Desk Backups"


def test_restore_task_protects_destination_before_replacing_it(tmp_path):
    source = tmp_path / "source.xlsx"
    destination = tmp_path / "working.xlsx"
    from openpyxl import Workbook, load_workbook
    workbook = Workbook()
    workbook.active["A1"] = "restored-data"
    workbook.save(source)
    workbook.close()
    workbook = Workbook()
    workbook.active["A1"] = "old-data"
    workbook.save(destination)
    workbook.close()

    result = make_restore_task(source, destination)(lambda *args: None, _Token())

    assert result["mode"] == "restore"
    check = load_workbook(destination, read_only=True, data_only=True)
    try:
        assert check.active["A1"].value == "restored-data"
    finally:
        check.close()
    backups = list((tmp_path / "AOF-Desk Backups").glob("working_*.xlsx"))
    assert len(backups) == 1
    check = load_workbook(backups[0], read_only=True, data_only=True)
    try:
        assert check.active["A1"].value == "old-data"
    finally:
        check.close()


class _Token:
    def raise_if_cancelled(self):
        return None



def test_restore_cancellation_after_safety_backup_keeps_destination_unchanged(tmp_path):
    from aofdesk.services.worker import OperationCancelled

    source = tmp_path / "source.xlsx"
    destination = tmp_path / "working.xlsx"
    from openpyxl import Workbook, load_workbook
    workbook = Workbook()
    workbook.active["A1"] = "new-data"
    workbook.save(source)
    workbook.close()
    workbook = Workbook()
    workbook.active["A1"] = "existing-data"
    workbook.save(destination)
    workbook.close()

    class CancelAtRestoreBoundary:
        calls = 0

        def raise_if_cancelled(self):
            self.calls += 1
            if self.calls == 2:
                raise OperationCancelled("cancelled")

    try:
        make_restore_task(source, destination)(lambda *args: None, CancelAtRestoreBoundary())
    except OperationCancelled:
        pass
    else:
        raise AssertionError("Expected cancellation before replacing the destination")

    check = load_workbook(destination, read_only=True, data_only=True)
    try:
        assert check.active["A1"].value == "existing-data"
    finally:
        check.close()
    backups = list((tmp_path / "AOF-Desk Backups").glob("working_*.xlsx"))
    assert len(backups) == 1
    check = load_workbook(backups[0], read_only=True, data_only=True)
    try:
        assert check.active["A1"].value == "existing-data"
    finally:
        check.close()
