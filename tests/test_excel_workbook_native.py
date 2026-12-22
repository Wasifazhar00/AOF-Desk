import sys
import types

import pytest

from aofdesk.services.excel_workbook import (
    prepare_working_copy_with_excel,
    write_extraction_candidates_with_excel,
    ExcelAutomationUnavailable,
)


HEADERS = (
    "Data Field", "Destination Sheet", "Destination Cell", "PDF Label",
    "Extracted Value", "PDF Page", "Source", "Confidence", "Status",
    "Verified Correction", "Source bbox", "Extraction method", "Section",
    "Holder index", "Occurrence role", "Primary page",
)


class FakeRange:
    def __init__(self, value=None):
        self.Value = value
        self.cleared = False

    def ClearContents(self):
        self.Value = None
        self.cleared = True


class FakeCell:
    def __init__(self, value=None):
        self.Value = value

    def End(self, direction):
        return types.SimpleNamespace(Row=2)


class FakeSheet:
    def __init__(self, name, header_values=None):
        self.Name = name
        self.Rows = types.SimpleNamespace(Count=1048576)
        self.header_range = FakeRange(header_values)
        self.data_range = FakeRange()
        self.cells = {
            (2, 3): FakeCell("E6"),
            (2, 10): FakeCell("Operator verified"),
        }

    def Range(self, address):
        if address == "A1:P1":
            return self.header_range
        return self.data_range

    def Cells(self, row, column):
        if row == self.Rows.Count:
            return FakeCell()
        return self.cells.setdefault((row, column), FakeCell())


class FakeSheets:
    def __init__(self, sheets):
        self.sheets = sheets
        self.Count = len(sheets)

    def __call__(self, key):
        if isinstance(key, int):
            return list(self.sheets.values())[key - 1]
        return self.sheets[key]


class FakeWorkbook:
    ReadOnly = False

    def __init__(self, sheets):
        self.Worksheets = FakeSheets(sheets)
        self.saved = False
        self.closed = False

    def Save(self):
        self.saved = True

    def Close(self, SaveChanges=False):
        self.closed = True


class FakeExcel:
    def __init__(self, workbook):
        self.Workbooks = types.SimpleNamespace(Open=lambda *args, **kwargs: workbook)
        self.recalculated = False
        self.quit = False

    def CalculateFullRebuild(self):
        self.recalculated = True

    def Quit(self):
        self.quit = True


def install_fake_excel(monkeypatch, excel):
    client = types.ModuleType("win32com.client")
    client.DispatchEx = lambda name: excel
    package = types.ModuleType("win32com")
    package.client = client
    monkeypatch.setitem(sys.modules, "win32com", package)
    monkeypatch.setitem(sys.modules, "win32com.client", client)


def test_native_prepare_preserves_source_and_validates_review_sheet(tmp_path, monkeypatch):
    source = tmp_path / "source.xlsx"
    source.write_bytes(b"original workbook")
    data_sheet = FakeSheet("Data")
    review_sheet = FakeSheet("AOF_Extraction", (HEADERS,))
    workbook = FakeWorkbook({"Data": data_sheet, "AOF_Extraction": review_sheet})
    excel = FakeExcel(workbook)
    install_fake_excel(monkeypatch, excel)

    output = prepare_working_copy_with_excel(source, tmp_path / "working")

    assert output.is_file()
    assert source.read_bytes() == b"original workbook"
    assert workbook.saved and workbook.closed
    assert not excel.recalculated and excel.quit


def test_native_review_sheet_writer_prefixes_formula_like_extracted_text(tmp_path, monkeypatch):
    source = tmp_path / "working.xlsx"
    source.write_bytes(b"working workbook")
    review_sheet = FakeSheet("AOF_Extraction", (HEADERS,))
    workbook = FakeWorkbook({"Data": FakeSheet("Data"), "AOF_Extraction": review_sheet})
    install_fake_excel(monkeypatch, FakeExcel(workbook))

    write_extraction_candidates_with_excel(source, [{
        "field": "Test field", "target_sheet": "Data", "target_cell": "E6",
        "source_label": "=FORMULA", "value": "=HYPERLINK(\"https://example.invalid\",\"open\")",
        "page": 1, "source": "Native PDF text", "confidence": 99.0,
    }])

    row = review_sheet.data_range.Value[0]
    assert row[3] == "'=FORMULA"
    assert row[4] == "'=HYPERLINK(\"https://example.invalid\",\"open\")"
    assert workbook.saved and workbook.closed


def test_native_review_sheet_write_preserves_operator_corrections(tmp_path, monkeypatch):
    source = tmp_path / "working.xlsx"
    source.write_bytes(b"working workbook")
    data_sheet = FakeSheet("Data")
    review_sheet = FakeSheet("AOF_Extraction", (HEADERS,))
    workbook = FakeWorkbook({"Data": data_sheet, "AOF_Extraction": review_sheet})
    excel = FakeExcel(workbook)
    install_fake_excel(monkeypatch, excel)

    write_extraction_candidates_with_excel(
        source,
        [{
            "field": "Personal Contact",
            "target_sheet": "Data",
            "target_cell": "E6",
            "source_label": "Contact Number",
            "value": "03001234567",
            "page": 1,
            "source": "Native PDF text",
            "confidence": 99.0,
        }],
    )

    assert review_sheet.data_range.Value[0][0] == "Personal Contact"
    assert review_sheet.data_range.Value[0][2] == "E6"
    assert review_sheet.data_range.Value[0][9] == "Operator verified"
    assert len(review_sheet.data_range.Value[0]) == 16
    assert review_sheet.data_range.Value[0][11] == "Native PDF text"
    assert review_sheet.data_range.Value[0][13] == 1
    assert review_sheet.data_range.Value[0][14] == "primary"
    assert review_sheet.data_range.Value[0][15] == 1
    assert review_sheet.data_range.cleared
    assert workbook.saved and workbook.closed
    assert excel.quit


def test_native_excel_com_open_failure_is_classified_for_compatibility_fallback(tmp_path, monkeypatch):
    source = tmp_path / "source.xlsx"
    source.write_bytes(b"source")

    class BrokenExcel:
        Workbooks = types.SimpleNamespace(
            Open=lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("COM automation failed"))
        )

        def Quit(self):
            pass

    install_fake_excel(monkeypatch, BrokenExcel())

    with pytest.raises(ExcelAutomationUnavailable, match="compatibility mode"):
        prepare_working_copy_with_excel(source, tmp_path / "working")


def test_excel_com_startup_failure_removes_temporary_copy(tmp_path, monkeypatch):
    source = tmp_path / "source.xlsx"
    source.write_bytes(b"source")
    client = types.ModuleType("win32com.client")

    def fail_dispatch(_):
        raise RuntimeError("Excel COM unavailable")

    client.DispatchEx = fail_dispatch
    package = types.ModuleType("win32com")
    package.client = client
    monkeypatch.setitem(sys.modules, "win32com", package)
    monkeypatch.setitem(sys.modules, "win32com.client", client)

    import pytest
    with pytest.raises(ExcelAutomationUnavailable):
        prepare_working_copy_with_excel(source, tmp_path / "working")
    assert list((tmp_path / "working").glob("*")) == []


def test_native_review_sheet_rejects_mismatched_late_header(tmp_path, monkeypatch):
    source = tmp_path / "working.xlsx"
    source.write_bytes(b"working workbook")
    wrong_headers = HEADERS[:-1] + ("Unexpected column",)
    review_sheet = FakeSheet("AOF_Extraction", (wrong_headers,))
    workbook = FakeWorkbook({"Data": FakeSheet("Data"), "AOF_Extraction": review_sheet})
    install_fake_excel(monkeypatch, FakeExcel(workbook))

    with pytest.raises(ValueError, match="different layout"):
        write_extraction_candidates_with_excel(source, [{"field": "Customer Name"}])

    assert review_sheet.data_range.cleared is False
    assert workbook.saved is False
