from openpyxl import Workbook

from aofdesk.services.form_field_discovery import find_data_fields_used_by_sheets


def test_selected_forms_discover_direct_data_cell_dependencies(tmp_path):
    path = tmp_path / "forms.xlsx"
    wb = Workbook()
    data = wb.active
    data.title = "Data"
    data["E6"] = "Account Number"
    data["E7"] = "Customer Name"
    form = wb.create_sheet("Account Form")
    form["B2"] = "='Data'!$E$6"
    form["B3"] = "=Data!E7"
    wb.save(path)
    wb.close()

    schema = [
        {"field": "Account Number", "target_cell": "E6", "target_sheet": "Data"},
        {"field": "Customer Name", "target_cell": "E7", "target_sheet": "Data"},
        {"field": "Branch Name", "target_cell": "H6", "target_sheet": "Data"},
    ]
    result = find_data_fields_used_by_sheets(path, ["Account Form"], schema)

    assert result["has_direct_links"] is True
    assert result["matched_fields"] == 2
    assert {field["field"] for field in result["fields"]} == {"Account Number", "Customer Name"}
    assert result["all_fields"] == 3


def test_selected_forms_expand_data_ranges_and_report_unmatched_targets(tmp_path):
    path = tmp_path / "range.xlsx"
    wb = Workbook()
    wb.active.title = "Data"
    form = wb.create_sheet("Selected")
    form["A1"] = "=SUM(Data!E6:E8)"
    wb.save(path)
    wb.close()

    schema = [{"field": "Account Number", "target_cell": "E6"}]
    result = find_data_fields_used_by_sheets(path, ["Selected"], schema)
    assert result["matched_fields"] == 1
    assert result["unmatched_data_references"] == ["E7", "E8"]


def test_no_direct_formulas_falls_back_to_complete_data_schema(tmp_path):
    path = tmp_path / "no-links.xlsx"
    wb = Workbook()
    wb.active.title = "Data"
    wb.create_sheet("Fixed layout")["A1"] = "Printed text"
    wb.save(path)
    wb.close()

    schema = [{"field": "Name", "target_cell": "E7"}]
    result = find_data_fields_used_by_sheets(path, ["Fixed layout"], schema)
    assert result["has_direct_links"] is False
    assert result["fields"] == []
    assert "named ranges" in result["unresolved_reason"]


def test_discovery_requires_a_selected_form_sheet(tmp_path):
    import pytest
    path = tmp_path / "empty.xlsx"
    wb = Workbook()
    wb.save(path)
    wb.close()
    with pytest.raises(ValueError, match="Select at least one"):
        find_data_fields_used_by_sheets(path, [], [])


def test_large_data_range_uses_full_schema_instead_of_partial_first_cell(tmp_path):
    path = tmp_path / "large-range.xlsx"
    wb = Workbook()
    wb.active.title = "Data"
    form = wb.create_sheet("Selected")
    form["A1"] = "=SUM(Data!E6:E10007)"
    wb.save(path)
    wb.close()

    schema = [
        {"field": "Account Number", "target_cell": "E6"},
        {"field": "Customer Name", "target_cell": "E7"},
        {"field": "Branch Name", "target_cell": "H6"},
    ]
    result = find_data_fields_used_by_sheets(path, ["Selected"], schema)
    assert result["used_full_schema_fallback"] is True
    assert result["matched_fields"] == 3
    assert result["fields"] == schema
    assert result["unresolved_ranges"] == ["Data!E6:E10007"]
