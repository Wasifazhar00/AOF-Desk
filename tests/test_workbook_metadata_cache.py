from openpyxl import Workbook, load_workbook

from aofdesk.services.workbook_data import (
    clear_workbook_metadata_cache,
    read_extraction_schema,
    read_label_catalog,
    read_urdu_character_map,
)


def _make_workbook(path, label="Customer Name", alias="Full Name"):
    wb = Workbook()
    ws = wb.active
    ws.title = "PDF_Extractor"
    ws.cell(7, 3, "Account Holder")
    ws.cell(7, 6, "E7")
    ws.cell(7, 7, label)
    ws.cell(7, 8, "Exact")
    labels = wb.create_sheet("Labels")
    labels.cell(1, 1, "Canonical")
    labels.cell(1, 2, "Synonyms")
    labels.cell(2, 1, "Customer Name")
    labels.cell(2, 2, alias)
    urdu = wb.create_sheet("Urdu_Map")
    urdu.cell(1, 1, "Code")
    urdu.cell(1, 2, "Base")
    urdu.cell(2, 1, 0xFDF2)
    urdu.cell(2, 2, "ا")
    wb.save(path)
    wb.close()


def test_metadata_cache_returns_independent_copies(tmp_path):
    path = tmp_path / "metadata.xlsx"
    _make_workbook(path)
    clear_workbook_metadata_cache()

    first = read_extraction_schema(path)
    first[0]["pdf_label"] = "mutated"
    second = read_extraction_schema(path)
    assert second[0]["pdf_label"] == "Customer Name"

    catalog = read_label_catalog(path)
    catalog["Customer Name"].append("mutated")
    assert "mutated" not in read_label_catalog(path)["Customer Name"]
    assert read_urdu_character_map(path)[0xFDF2] == "ا"


def test_metadata_cache_invalidates_when_workbook_changes(tmp_path):
    path = tmp_path / "metadata.xlsx"
    _make_workbook(path, label="Customer Name")
    clear_workbook_metadata_cache()
    assert read_extraction_schema(path)[0]["pdf_label"] == "Customer Name"

    wb = load_workbook(path)
    wb["PDF_Extractor"].cell(7, 7, "Account Holder Name")
    wb.save(path)
    wb.close()

    assert read_extraction_schema(path)[0]["pdf_label"] == "Account Holder Name"
