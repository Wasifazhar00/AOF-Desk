import sys
import types
from pathlib import Path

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
    def __init__(self, name):
        self.Name = name
        self.export_args = None

    def Select(self):
        return None

    def ExportAsFixedFormat(self, **kwargs):
        self.export_args = kwargs
        Path(kwargs["Filename"]).write_bytes(b"%PDF-" + b"x" * 120)


class FakeSheets:
    def __init__(self, names):
        self.items = {name: FakeSheet(name) for name in names}
        self.Count = len(names)
        self.selection = None

    def __call__(self, key):
        if isinstance(key, int):
            return list(self.items.values())[key - 1]
        self.selection = key
        if isinstance(key, tuple):
            return FakeSheetGroup([self.items[name] for name in key])
        return self.items[key]


class FakeSheetGroup:
    def __init__(self, sheets):
        self.sheets = sheets

    def Select(self):
        return None


class FakeWorkbook:
    ReadOnly = True

    def __init__(self, names):
        self.Worksheets = FakeSheets(names)
        self.ActiveSheet = FakeSheet("Selected")
        self.closed = False

    def Close(self, SaveChanges=False):
        self.closed = True


class FakeExcel:
    def __init__(self, workbook):
        self.Workbooks = types.SimpleNamespace(Open=lambda *a, **k: workbook)
        self.workbook = workbook
        self.quit = False

    def CalculateFullRebuild(self):
        pass

    def Quit(self):
        self.quit = True


def install_fake_excel(monkeypatch, excel):
    client = types.ModuleType("win32com.client")
    client.DispatchEx = lambda _: excel
    package = types.ModuleType("win32com")
    package.client = client
    monkeypatch.setitem(sys.modules, "win32com", package)
    monkeypatch.setitem(sys.modules, "win32com.client", client)


def test_native_export_uses_selected_sheet_and_keeps_print_area(tmp_path, monkeypatch):
    source = tmp_path / "sample.xlsx"
    source.write_bytes(b"placeholder")
    output = tmp_path / "forms.pdf"
    workbook = FakeWorkbook(["Data", "Application Form"])
    excel = FakeExcel(workbook)
    install_fake_excel(monkeypatch, excel)

    # The active worksheet is the selected one in Excel after Select().
    workbook.ActiveSheet = FakeSheet("Application Form")
    result = export_sheets_to_pdf(source, ["Application Form"], output)

    assert result == output
    assert output.read_bytes().startswith(b"%PDF-")
    assert workbook.Worksheets.selection == "Application Form"
    assert workbook.ActiveSheet.export_args["IgnorePrintAreas"] is False
    assert excel.Calculation == -4135
    assert excel.CalculateBeforeSave is False
    assert excel.AskToUpdateLinks is False
    assert workbook.closed and excel.quit


def test_failed_pdf_export_preserves_existing_output(tmp_path, monkeypatch):
    source = tmp_path / "sample.xlsx"
    source.write_bytes(b"placeholder")
    output = tmp_path / "forms.pdf"
    output.write_bytes(b"previous-good-pdf")
    workbook = FakeWorkbook(["Application Form"])
    excel = FakeExcel(workbook)
    workbook.ActiveSheet = types.SimpleNamespace(
        ExportAsFixedFormat=lambda **kwargs: (_ for _ in ()).throw(OSError("Excel printer error"))
    )
    install_fake_excel(monkeypatch, excel)

    with pytest.raises(RuntimeError, match="could not export"):
        export_sheets_to_pdf(source, ["Application Form"], output)

    assert output.read_bytes() == b"previous-good-pdf"
    assert workbook.closed and excel.quit
