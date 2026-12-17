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
    with pytest.raises(RuntimeError, match="requires Microsoft Excel"):
        export_sheets_to_pdf(workbook, ["KFS Current"], tmp_path / "out.pdf")
