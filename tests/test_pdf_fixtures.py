from scripts.generate_pdf_fixtures import generate_fixtures
from aofdesk.services.pdf_content_extraction import extract_pdf_table_fields


def test_four_synthetic_layout_pdfs_are_generated(tmp_path):
    paths = generate_fixtures(tmp_path)
    assert [path.name for path in paths] == [
        "document_pattern_A.pdf", "document_pattern_B.pdf",
        "document_pattern_C.pdf", "document_pattern_D.pdf",
        "document_pattern_E_four_column_real_layout.pdf",
    ]
    assert all(path.is_file() and path.stat().st_size > 0 for path in paths)


def test_pattern_c_and_d_native_text_rows_are_supported(tmp_path):
    paths = generate_fixtures(tmp_path)
    fields = extract_pdf_table_fields(str(paths[2]), ocr_reader=lambda *_: {
        "text": "اکاؤنٹ کی قسم", "confidence": 88
    })
    assert len(fields) == 1
    assert fields[0]["english_label"] == "Document Category"
    assert fields[0]["value"] == "Current"
    assert fields[0]["source_english"] == "text"
    assert fields[0]["source_value"] == "text"

    section = extract_pdf_table_fields(str(paths[3]), ocr_reader=lambda *_: {
        "text": "دستخط", "confidence": 88
    })
    assert section == []


def test_committed_pattern_fixtures_are_valid_pdfs():
    from pathlib import Path
    import fitz

    root = Path(__file__).resolve().parents[1] / "assets" / "pdf_layout_fixtures"
    names = [f"document_pattern_{pattern}.pdf" for pattern in "ABCD"]
    for name in names:
        fixture = root / name
        assert fixture.is_file()
        with fitz.open(fixture) as document:
            assert len(document) == 1
            assert document[0].get_text("text")


def test_pattern_a_and_b_spatial_pairs_keep_empty_values(tmp_path):
    paths = generate_fixtures(tmp_path)
    pattern_a = extract_pdf_table_fields(
        str(paths[0]), ocr_reader=lambda *_: {"text": "", "confidence": 0}
    )
    assert any(item["english_label"] == "Reference Number"
               and item["value"] == "REF-123456" for item in pattern_a)
    assert any(item["english_label"] == "Email Address" and item["value"] == ""
               for item in pattern_a)

    pattern_b = extract_pdf_table_fields(
        str(paths[1]), ocr_reader=lambda *_: {"text": "", "confidence": 0}
    )
    assert any(item["english_label"] == "Full Name" and item["value"] == "Alex Morgan"
               for item in pattern_b)
    assert any(item["english_label"] == "Phone" and item["value"] == "+1 202 555 0144"
               for item in pattern_b)
