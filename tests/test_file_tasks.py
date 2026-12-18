from pathlib import Path

from aofdesk.services.file_tasks import make_backup_task, make_restore_task


def test_backup_task_runs_and_returns_created_backup(tmp_path):
    source = tmp_path / "master.xlsx"
    source.write_bytes(b"master-data")

    result = make_backup_task(source)(lambda *args: None, _Token())

    backup = Path(result["path"])
    assert result["mode"] == "backup"
    assert backup.read_bytes() == b"master-data"
    assert backup.parent.name == "AOF-Desk Backups"


def test_restore_task_protects_destination_before_replacing_it(tmp_path):
    source = tmp_path / "source.xlsx"
    destination = tmp_path / "working.xlsx"
    source.write_bytes(b"restored-data")
    destination.write_bytes(b"old-data")

    result = make_restore_task(source, destination)(lambda *args: None, _Token())

    assert result["mode"] == "restore"
    assert destination.read_bytes() == b"restored-data"
    backups = list((tmp_path / "AOF-Desk Backups").glob("working_*.xlsx"))
    assert len(backups) == 1
    assert backups[0].read_bytes() == b"old-data"


class _Token:
    def raise_if_cancelled(self):
        return None



def test_restore_cancellation_after_safety_backup_keeps_destination_unchanged(tmp_path):
    from aofdesk.services.worker import OperationCancelled

    source = tmp_path / "source.xlsx"
    destination = tmp_path / "working.xlsx"
    source.write_bytes(b"new-data")
    destination.write_bytes(b"existing-data")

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

    assert destination.read_bytes() == b"existing-data"
    backups = list((tmp_path / "AOF-Desk Backups").glob("working_*.xlsx"))
    assert len(backups) == 1
    assert backups[0].read_bytes() == b"existing-data"
