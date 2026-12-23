from openpyxl import Workbook, load_workbook

from aofdesk.services.workbook import save_cell_updates


def test_data_update_marks_linked_formulas_for_excel_recalculation(tmp_path):
    source = tmp_path / "source.xlsx"
    destination = tmp_path / "reviewed.xlsx"

    wb = Workbook()
    data = wb.active
    data.title = "Data"
    data["E6"] = "OLD-ACCOUNT"
    form = wb.create_sheet("KFS Current")
    form["A4"] = '= "Branch: " & Data!H6 & " (" & Data!H7 & ")"'
    form["B4"] = "=Data!E6"
    data["H6"] = "TEST BRANCH"
    data["H7"] = "0001"
    wb.save(source)
    wb.close()

    save_cell_updates(
        source,
        destination,
        [{"sheet": "Data", "cell": "E6", "decision": "update", "value": "NEW-ACCOUNT"}],
    )

    result = load_workbook(destination, data_only=False)
    try:
        assert result["Data"]["E6"].value == "NEW-ACCOUNT"
        assert result["KFS Current"]["A4"].value.startswith("=")
        assert result["KFS Current"]["B4"].value == "=Data!E6"
        assert result.calculation.calcMode == "auto"
        assert result.calculation.fullCalcOnLoad is True
        assert result.calculation.forceFullCalc is True
    finally:
        result.close()


def test_formula_like_extracted_text_is_saved_as_literal_string(tmp_path):
    source = tmp_path / "source.xlsx"
    destination = tmp_path / "reviewed.xlsx"
    wb = Workbook()
    wb.active.title = "Data"
    wb.active["A1"] = "original"
    wb.save(source)
    wb.close()

    values = [
        "=HYPERLINK(\"https://example.invalid\",\"open\")",
        "+SUM(1,2)",
        "-not-a-formula",
        "@mention",
        "  =1+1",
    ]
    save_cell_updates(
        source, destination,
        [
            {"sheet": "Data", "cell": f"A{index}", "decision": "update", "value": value}
            for index, value in enumerate(values, start=1)
        ],
    )

    result = load_workbook(destination, data_only=False)
    try:
        for index, expected in enumerate(values, start=1):
            cell = result["Data"][f"A{index}"]
            assert cell.value == expected
            assert cell.data_type == "s"
    finally:
        result.close()


def test_save_rejects_formula_cells_ranges_and_duplicate_destinations(tmp_path):
    import pytest

    source = tmp_path / "source.xlsx"
    wb = Workbook()
    wb.active.title = "Data"
    wb.active["A1"] = "=1+1"
    wb.active["A2"] = "plain"
    wb.save(source)
    wb.close()

    with pytest.raises(ValueError, match="only the Data master worksheet"):
        save_cell_updates(source, tmp_path / "other-sheet.xlsx", [
            {"sheet": "Form1", "cell": "A2", "decision": "update", "value": "replace"}
        ])
    with pytest.raises(ValueError, match="contains a formula"):
        save_cell_updates(source, tmp_path / "formula.xlsx", [
            {"sheet": "Data", "cell": "A1", "decision": "update", "value": "replace"}
        ])
    with pytest.raises(ValueError, match="single-cell"):
        save_cell_updates(source, tmp_path / "range.xlsx", [
            {"sheet": "Data", "cell": "A2:B3", "decision": "update", "value": "replace"}
        ])
    with pytest.raises(ValueError, match="outside the Excel worksheet"):
        save_cell_updates(source, tmp_path / "out-of-bounds.xlsx", [
            {"sheet": "Data", "cell": "XFE1", "decision": "update", "value": "replace"}
        ])
    with pytest.raises(ValueError, match="outside the Excel worksheet"):
        save_cell_updates(source, tmp_path / "out-of-bounds-row.xlsx", [
            {"sheet": "Data", "cell": "A1048577", "decision": "update", "value": "replace"}
        ])
    with pytest.raises(ValueError, match="Multiple approved changes"):
        save_cell_updates(source, tmp_path / "duplicate.xlsx", [
            {"sheet": "Data", "cell": "A2", "decision": "update", "value": "first"},
            {"sheet": "Data", "cell": "$A$2", "decision": "update", "value": "second"},
        ])
    assert not (tmp_path / "formula.xlsx").exists()
    assert not (tmp_path / "range.xlsx").exists()
    assert not (tmp_path / "duplicate.xlsx").exists()


def test_failed_save_keeps_existing_destination_unchanged(tmp_path):
    source = tmp_path / "source.xlsx"
    destination = tmp_path / "reviewed.xlsx"
    wb = Workbook()
    wb.active.title = "Data"
    wb.active["A1"] = "source"
    wb.save(source)
    wb.close()
    destination.write_bytes(b"existing-output")

    import pytest
    with pytest.raises(ValueError, match="Unknown decision"):
        save_cell_updates(source, destination, [
            {"sheet": "Data", "cell": "A1", "decision": "invalid"}
        ])
    assert destination.read_bytes() == b"existing-output"
    assert not list(tmp_path.glob(".reviewed.*.tmp.xlsx"))


def test_update_provenance_comment_uses_real_line_breaks(tmp_path):
    source = tmp_path / "source.xlsx"
    destination = tmp_path / "reviewed.xlsx"
    wb = Workbook()
    wb.active.title = "Data"
    wb.active["E6"] = "OLD"
    wb.save(source)
    wb.close()

    save_cell_updates(source, destination, [{
        "sheet": "Data", "cell": "E6", "decision": "update", "value": "NEW",
        "provenance": {"page": 2, "method": "Tesseract", "label": "Account Name"},
    }])

    result = load_workbook(destination, data_only=False)
    try:
        comment = result["Data"]["E6"].comment.text
        assert "Source PDF page: 2\nSource method: Tesseract" in comment
        assert "\\n" not in comment
    finally:
        result.close()


def test_partial_temp_write_is_removed_and_existing_destination_survives(tmp_path, monkeypatch):
    import pytest
    from pathlib import Path
    from aofdesk.services import workbook as workbook_service

    source = tmp_path / "source.xlsx"
    destination = tmp_path / "reviewed.xlsx"
    source.write_bytes(b"source placeholder")
    destination.write_bytes(b"existing-output")

    class BrokenWorkbook:
        sheetnames = ["Data"]
        calculation = None
        data_type = "s"

        def __getitem__(self, key):
            return self

        def __setitem__(self, key, value):
            pass

        def save(self, path):
            Path(path).write_bytes(b"partial-output")
            raise OSError("simulated interrupted save")

        def close(self):
            pass

    monkeypatch.setattr(workbook_service, "load_workbook", lambda *args, **kwargs: BrokenWorkbook())
    with pytest.raises(OSError, match="interrupted save"):
        save_cell_updates(
            source, destination,
            [{"sheet": "Data", "cell": "E6", "decision": "update", "value": "NEW"}],
            backup_dir=tmp_path / "Backups",
        )

    assert destination.read_bytes() == b"existing-output"
    assert not list(tmp_path.glob(".reviewed.*.tmp.xlsx"))


def test_formula_injection_detection_handles_unicode_leading_whitespace():
    from aofdesk.services.excel_safety import is_formula_like_text

    assert is_formula_like_text("\u00a0=HYPERLINK(\"https://example.invalid\")")
    assert is_formula_like_text("\ufeff=SUM(1,2)")
