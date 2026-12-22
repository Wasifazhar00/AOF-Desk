import sys
import types
from pathlib import Path

import fitz
import pytest

from aofdesk.services.excel_export import export_sheets_to_pdf


def test_native_export_validates_input_before_excel_automation(tmp_path):
    missing = tmp_path / "missing.xlsx"
    with pytest.raises(FileNotFoundError):
        export_sheets_to_pdf(missing, ["KFS Current"], tmp_path / "out.pdf")

    source = tmp_path / "sample.txt"
    source.write_text("not a workbook", encoding="utf-8")
    with pytest.raises(ValueError, match="\\.xlsx or \\.xlsm"):
        export_sheets_to_pdf(source, ["KFS Current"], tmp_path / "out.pdf")

    workbook = tmp_path / "sample.xlsx"
    workbook.write_bytes(b"placeholder")
    with pytest.raises(ValueError, match="at least one form sheet"):
        export_sheets_to_pdf(workbook, [], tmp_path / "out.pdf")


def test_native_export_reports_missing_excel_automation(tmp_path, monkeypatch):
    import builtins

    workbook = tmp_path / "sample.xlsx"
    workbook.write_bytes(b"placeholder")
    original_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        if name == "win32com.client":
            raise ImportError("not installed in this test environment")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded_import)
    with pytest.raises(RuntimeError, match="needs desktop Microsoft Excel"):
        export_sheets_to_pdf(workbook, ["KFS Current"], tmp_path / "out.pdf")


class FakeSheet:
    def __init__(self, name, fail=False):
        self.Name = name
        self.fail = fail
        self.export_args = None

    def ExportAsFixedFormat(self, **kwargs):
        self.export_args = kwargs
        if self.fail:
            raise OSError("Excel printer / page setup error")
        document = fitz.open()
        page = document.new_page()
        page.insert_text((40, 40), self.Name)
        document.save(kwargs["Filename"])
        document.close()


class FakeSheets:
    def __init__(self, names, fail_names=()):
        self.items = {
            name: FakeSheet(name, fail=name in set(fail_names)) for name in names
        }
        self.Count = len(self.items)

    def __call__(self, key):
        return self.items[key]


class FakeWorkbook:
    ReadOnly = True

    def __init__(self, names, fail_names=()):
        self.Worksheets = FakeSheets(names, fail_names)
        self.closed = False

    def Close(self, SaveChanges=False):
        self.closed = True


class FakeExcel:
    def __init__(self, workbook):
        self.Workbooks = types.SimpleNamespace(Open=lambda *a, **k: workbook)
        self.workbook = workbook
        self.quit = False

    def Quit(self):
        self.quit = True


def install_fake_excel(monkeypatch, excel):
    client = types.ModuleType("win32com.client")
    client.DispatchEx = lambda _: excel
    package = types.ModuleType("win32com")
    package.client = client
    monkeypatch.setitem(sys.modules, "win32com", package)
    monkeypatch.setitem(sys.modules, "win32com.client", client)


def test_native_export_exports_each_selected_sheet_and_merges_in_order(
    tmp_path, monkeypatch
):
    source = tmp_path / "sample.xlsx"
    source.write_bytes(b"placeholder")
    output = tmp_path / "forms.pdf"
    workbook = FakeWorkbook(["Data", "Application Form", "KFS Current"])
    excel = FakeExcel(workbook)
    install_fake_excel(monkeypatch, excel)

    result = export_sheets_to_pdf(
        source, ["Application Form", "KFS Current", "Application Form"], output
    )

    assert result == output
    with fitz.open(output) as document:
        assert document.page_count == 2
        assert document[0].get_text().strip() == "Application Form"
        assert document[1].get_text().strip() == "KFS Current"
    for name in ("Application Form", "KFS Current"):
        assert workbook.Worksheets(name).export_args["IgnorePrintAreas"] is False
        assert workbook.Worksheets(name).export_args["OpenAfterPublish"] is False
    assert excel.Calculation == -4135
    assert excel.CalculateBeforeSave is False
    assert excel.AskToUpdateLinks is False
    assert workbook.closed and excel.quit


def test_failed_sheet_export_preserves_existing_output_and_closes_excel(
    tmp_path, monkeypatch
):
    source = tmp_path / "sample.xlsx"
    source.write_bytes(b"placeholder")
    output = tmp_path / "forms.pdf"
    output.write_bytes(b"previous-good-pdf")
    workbook = FakeWorkbook(["Application Form", "KFS Current"], fail_names={"KFS Current"})
    excel = FakeExcel(workbook)
    install_fake_excel(monkeypatch, excel)

    with pytest.raises(RuntimeError, match='could not export sheet "KFS Current"'):
        export_sheets_to_pdf(source, ["Application Form", "KFS Current"], output)

    assert output.read_bytes() == b"previous-good-pdf"
    assert workbook.closed and excel.quit


def test_missing_selected_sheet_is_reported_without_partial_output(tmp_path, monkeypatch):
    source = tmp_path / "sample.xlsx"
    source.write_bytes(b"placeholder")
    output = tmp_path / "forms.pdf"
    workbook = FakeWorkbook(["Application Form"])
    excel = FakeExcel(workbook)
    install_fake_excel(monkeypatch, excel)

    with pytest.raises(ValueError, match="no longer exists"):
        export_sheets_to_pdf(source, ["Missing Form"], output)

    assert not output.exists()
    assert workbook.closed and excel.quit
