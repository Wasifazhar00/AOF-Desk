from pathlib import Path

from aofdesk.services.pdf_export_task import make_native_pdf_export_task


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


def test_native_pdf_export_runs_on_worker_with_com_lifecycle():
    com = FakeCom()
    progress = []
    task = make_native_pdf_export_task(
        "source.xlsx", ["Form A"], "output.pdf",
        com_module=com,
        exporter=lambda source, names, output: Path(output),
    )
    result = task(lambda *args: progress.append(args), NoCancel())
    assert result == {"mode": "pdf_export", "path": "output.pdf"}
    assert (com.initialized, com.uninitialized) == (1, 1)
    assert progress[0][0] == "Native Excel PDF export"


def test_com_is_uninitialized_when_native_pdf_export_fails():
    com = FakeCom()

    def broken(*args):
        raise OSError("Excel automation failed")

    task = make_native_pdf_export_task(
        "source.xlsx", ["Form A"], "output.pdf",
        com_module=com, exporter=broken,
    )
    result = task(lambda *_: None, NoCancel())
    assert result == {"mode": "pdf_export", "native_error": "Excel automation failed"}
    assert (com.initialized, com.uninitialized) == (1, 1)


def test_cancelled_pdf_export_does_not_initialize_com():
    com = FakeCom()

    class Cancelled:
        def raise_if_cancelled(self):
            raise RuntimeError("cancelled")

    task = make_native_pdf_export_task("source.xlsx", ["Form A"], "output.pdf", com_module=com)
    try:
        task(lambda *_: None, Cancelled())
    except RuntimeError as exc:
        assert str(exc) == "cancelled"
    else:
        raise AssertionError("Expected cancellation")
    assert (com.initialized, com.uninitialized) == (0, 0)
