from pathlib import Path

import pytest

from aofdesk.services.excel_workbook import ExcelAutomationUnavailable
from aofdesk.services.reviewed_save import make_reviewed_save_task


PENDING = {
    "source": "source.xlsx", "output": "output.xlsx",
    "updates": [{"sheet": "Data", "cell": "B2", "decision": "update", "value": "verified"}],
    "backup_dir": "backups", "backup_reference": "working.xlsx",
}


class FakeCom:
    def __init__(self):
        self.initialized = 0
        self.uninitialized = 0

    def CoInitialize(self):
        self.initialized += 1

    def CoUninitialize(self):
        self.uninitialized += 1


class NoCancel:
    def raise_if_cancelled(self):
        pass


def test_native_save_initializes_and_uninitializes_com():
    com = FakeCom()
    progress = []
    task = make_reviewed_save_task(
        PENDING, native=True, com_module=com,
        native_saver=lambda *args, **kwargs: Path("backup.zip"),
    )
    result = task(lambda *args: progress.append(args), NoCancel())
    assert result == {"mode": "save", "backup": "backup.zip", "native": True}
    assert (com.initialized, com.uninitialized) == (1, 1)
    assert progress[0][0] == "Workbook save"


def test_native_excel_unavailable_returns_ui_confirmation_request():
    com = FakeCom()

    def unavailable(*args, **kwargs):
        raise ExcelAutomationUnavailable("Excel is not installed")

    task = make_reviewed_save_task(PENDING, native=True, com_module=com, native_saver=unavailable)
    result = task(lambda *_: None, NoCancel())
    assert result == {"mode": "save", "native_error": "Excel is not installed"}
    assert (com.initialized, com.uninitialized) == (1, 1)


def test_com_is_uninitialized_when_native_save_raises_unexpected_error():
    com = FakeCom()

    def broken(*args, **kwargs):
        raise OSError("disk full")

    task = make_reviewed_save_task(PENDING, native=True, com_module=com, native_saver=broken)
    with pytest.raises(OSError, match="disk full"):
        task(lambda *_: None, NoCancel())
    assert (com.initialized, com.uninitialized) == (1, 1)


def test_compatibility_save_runs_without_com():
    calls = []
    task = make_reviewed_save_task(
        PENDING, native=False,
        compatibility_saver=lambda *args, **kwargs: calls.append((args, kwargs)) or Path("backup.zip"),
    )
    result = task(lambda *_: None, NoCancel())
    assert result == {"mode": "save", "backup": "backup.zip", "native": False}
    assert len(calls) == 1
