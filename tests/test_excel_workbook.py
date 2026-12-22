import builtins
import sys
import types

import pytest

from aofdesk.services.excel_workbook import (
    ExcelAutomationUnavailable,
    save_cell_updates_with_excel,
)


def test_native_save_validates_source_destination_and_updates(tmp_path):
    source = tmp_path / "source.xlsx"
    source.write_bytes(b"source workbook")
    with pytest.raises(ValueError, match="same file extension"):
        save_cell_updates_with_excel(source, tmp_path / "output.xlsm", [{"decision": "update"}])
    with pytest.raises(ValueError, match="no approved changes"):
        save_cell_updates_with_excel(source, tmp_path / "output.xlsx", [])


def test_native_save_prefixes_formula_like_text_before_excel_com_assignment():
    from aofdesk.services.excel_safety import excel_com_literal_value

    assert excel_com_literal_value("=1+1") == "'=1+1"
    assert excel_com_literal_value("  =1+1") == "'  =1+1"
    assert excel_com_literal_value("+1") == "'+1"
    assert excel_com_literal_value("-1") == "'-1"
    assert excel_com_literal_value("@name") == "'@name"
    assert excel_com_literal_value("001234") == "001234"
    assert excel_com_literal_value("Muhammad Example") == "Muhammad Example"


def test_native_save_rejects_ranges_and_duplicate_destinations_before_com_start(tmp_path):
    source = tmp_path / "source.xlsx"
    source.write_bytes(b"source")
    with pytest.raises(ValueError, match="only the Data master worksheet"):
        save_cell_updates_with_excel(source, tmp_path / "other-sheet.xlsx", [
            {"sheet": "Form1", "cell": "A1", "decision": "update", "value": "x"}
        ])
    with pytest.raises(ValueError, match="single-cell"):
        save_cell_updates_with_excel(source, tmp_path / "range.xlsx", [
            {"sheet": "Data", "cell": "A1:B2", "decision": "update", "value": "x"}
        ])
    with pytest.raises(ValueError, match="Multiple approved changes"):
        save_cell_updates_with_excel(source, tmp_path / "duplicate.xlsx", [
            {"sheet": "Data", "cell": "A1", "decision": "update", "value": "x"},
            {"sheet": "Data", "cell": "$A$1", "decision": "clear"},
        ])


def test_native_save_reports_missing_excel_automation(tmp_path, monkeypatch):
    source = tmp_path / "source.xlsx"
    source.write_bytes(b"source workbook")
    original_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        if name == "win32com.client":
            raise ImportError("not installed")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded_import)
    with pytest.raises(ExcelAutomationUnavailable, match="Microsoft Excel automation"):
        save_cell_updates_with_excel(
            source, tmp_path / "output.xlsx",
            [{"sheet": "Data", "cell": "E6", "decision": "update", "value": "123"}],
        )
    assert source.read_bytes() == b"source workbook"


def test_native_save_edits_a_copy_and_preserves_source(tmp_path, monkeypatch):
    source = tmp_path / "source.xlsx"
    source.write_bytes(b"original workbook bytes")
    cells = {}

    class FakeCell:
        def __init__(self, key):
            self.key = key
            self.Value = None
            self.HasFormula = False

        def ClearContents(self):
            self.Value = None

    class FakeSheet:
        Name = "Data"

        def Range(self, address):
            return cells.setdefault(address, FakeCell(address))

    class FakeSheets:
        Count = 1

        def __call__(self, key):
            if key in (1, "Data"):
                return sheet
            raise KeyError(key)

    sheet = FakeSheet()
    sheets = FakeSheets()

    class FakeWorkbook:
        ReadOnly = False
        Worksheets = sheets
        path = None

        def Save(self):
            from openpyxl import Workbook
            saved = Workbook()
            saved.active.title = "Data"
            saved.active["E6"] = cells.get("E6", FakeCell("E6")).Value
            saved.active["E7"] = cells.get("E7", FakeCell("E7")).Value
            saved.save(self.path)
            saved.close()
            self.saved = True

        def Close(self, SaveChanges=False):
            self.closed = True

    workbook = FakeWorkbook()

    class FakeWorkbooks:
        def Open(self, path, *args, **kwargs):
            workbook.path = path
            return workbook

    class FakeExcel:
        Workbooks = FakeWorkbooks()

        def CalculateFullRebuild(self):
            self.recalculated = True

        def Quit(self):
            self.quit = True

    excel = FakeExcel()
    client_module = types.ModuleType("win32com.client")
    client_module.DispatchEx = lambda name: excel
    package_module = types.ModuleType("win32com")
    package_module.client = client_module
    monkeypatch.setitem(sys.modules, "win32com", package_module)
    monkeypatch.setitem(sys.modules, "win32com.client", client_module)

    output = tmp_path / "reviewed.xlsx"
    backup = save_cell_updates_with_excel(
        source,
        output,
        [
            {"sheet": "Data", "cell": "E6", "decision": "update", "value": "001234"},
            {"sheet": "Data", "cell": "E7", "decision": "clear"},
        ],
    )

    assert output.is_file()
    assert source.read_bytes() == b"original workbook bytes"
    assert cells["E6"].Value == "001234"
    assert cells["E7"].Value is None
    assert backup.is_file()
    assert workbook.saved is True
    assert workbook.closed is True
    assert excel.recalculated is True
    assert excel.quit is True
