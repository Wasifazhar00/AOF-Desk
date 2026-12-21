from openpyxl import Workbook, load_workbook

from aofdesk.services.workbook import save_cell_updates, write_extraction_candidates


def test_approved_data_cell_keeps_source_provenance_comment(tmp_path):
    source = tmp_path / "source.xlsx"
    output = tmp_path / "output.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    ws["E7"] = "Old value"
    wb.save(source)
    wb.close()

    save_cell_updates(
        source, output,
        [{
            "sheet": "Data", "cell": "E7", "decision": "update",
            "value": "New value",
            "provenance": {
                "page": 4, "method": "OCR", "label": "Customer Name",
                "bbox": [10, 20, 100, 40], "section": "Customer Information",
                "holder_index": 2, "occurrence_role": "echo",
            },
        }],
    )
    wb = load_workbook(output, data_only=False)
    try:
        cell = wb["Data"]["E7"]
        assert cell.value == "New value"
        assert "Source PDF page: 4" in cell.comment.text
        assert "Holder: 2" in cell.comment.text
        assert "Source bounding box" in cell.comment.text
    finally:
        wb.close()


def test_extraction_review_sheet_exports_page_provenance_columns(tmp_path):
    path = tmp_path / "review.xlsx"
    wb = Workbook()
    wb.active.title = "Data"
    ws = wb.create_sheet("AOF_Extraction")
    ws.append([
        "Data Field", "Destination Sheet", "Destination Cell", "PDF Label",
        "Extracted Value", "PDF Page", "Source", "Confidence", "Status",
        "Verified Correction", "Source bbox", "Extraction method", "Section",
        "Holder index", "Occurrence role", "Primary page",
    ])
    wb.save(path)
    wb.close()

    write_extraction_candidates(path, [{
        "field": "Customer Name", "target_sheet": "Data", "target_cell": "E7",
        "source_label": "Name as per CNIC", "value": "Sample", "page": 4,
        "source": "Native PDF text", "confidence": 98, "source_bbox": [1, 2, 3, 4],
        "source_method": "Text", "section": "Customer Information",
        "holder_index": 2, "occurrence_role": "echo", "primary_page": 1,
    }])
    wb = load_workbook(path, data_only=True)
    try:
        ws = wb["AOF_Extraction"]
        assert ws["K1"].value == "Source bbox"
        assert ws["L1"].value == "Extraction method"
        assert ws["N2"].value == 2
        assert ws["O2"].value == "echo"
        assert ws["P2"].value == 1
    finally:
        wb.close()
