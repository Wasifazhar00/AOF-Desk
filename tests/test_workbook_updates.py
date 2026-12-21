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


def test_failed_save_keeps_existing_destination_unchanged(tmp_path):
    source = tmp_path / "source.xlsx"
    destination = tmp_path / "reviewed.xlsx"
    wb = Workbook()
    wb.active["A1"] = "source"
    wb.save(source)
    wb.close()
    destination.write_bytes(b"existing-output")

    import pytest
    with pytest.raises(ValueError, match="Unknown decision"):
        save_cell_updates(source, destination, [
            {"sheet": "Sheet", "cell": "A1", "decision": "invalid"}
        ])
    assert destination.read_bytes() == b"existing-output"
    assert not list(tmp_path.glob(".reviewed.*.tmp.xlsx"))
