from aofdesk.services.pdf_reader import looks_garbled


def test_normal_english_and_urdu_text_is_not_flagged():
    assert not looks_garbled("Account Number 123456")
    assert not looks_garbled("اکاؤنٹ نمبر ۱۲۳۴۵۶")


def test_private_use_glyphs_are_flagged_for_ocr():
    assert looks_garbled("Account " + chr(0xE001) * 5)


def test_greek_looking_embedded_font_garbage_is_flagged():
    assert looks_garbled("Account Number 12345 " + "ϡέΎϓ" * 8)


def test_pages_with_mixed_english_and_broken_urdu_font_are_marked_for_ocr(monkeypatch):
    from unittest.mock import patch
    from aofdesk.services.pdf_reader import extract_pdf

    class FakePage:
        def get_text(self, mode, **kwargs):
            if mode == "text":
                return "Account Number 1234567890 " + "ϡέΎϓ" * 12
            return [(0, 0, 10, 10, "word", 0, 0, 0)] * 12

    class FakeDocument:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def __iter__(self):
            return iter([FakePage()])

    with patch("aofdesk.services.pdf_reader.fitz.open", return_value=FakeDocument()):
        pages = extract_pdf("synthetic-mixed-font.pdf")

    assert len(pages) == 1
    assert pages[0].is_scanned is True
    assert "Account Number" in pages[0].text


def test_full_page_ocr_is_cached_for_unchanged_pdf_and_invalidated_on_change(tmp_path, monkeypatch):
    from aofdesk.services import ocr

    pdf = tmp_path / "sample.pdf"
    pdf.write_bytes(b"first")
    monkeypatch.setenv("AOF_OCR_THOROUGH", "0")
    calls = []

    def fake_ocr(path, page_index, languages="eng+urd", thorough=False, indra_enabled=False):
        calls.append((str(path), page_index, languages, thorough))
        return {"text": "Account Number: 123", "mean_word_confidence": 90.0}

    monkeypatch.setattr(ocr, "_ocr_pdf_page_data_uncached", fake_ocr)
    ocr._cached_page_ocr.cache_clear()
    first = ocr.ocr_pdf_page_data(pdf, 0)
    second = ocr.ocr_pdf_page_data(pdf, 0)
    assert first == second
    assert len(calls) == 1

    pdf.write_bytes(b"second content changed")
    pdf.touch()
    ocr.ocr_pdf_page_data(pdf, 0)
    assert len(calls) == 2
    monkeypatch.setenv("AOF_OCR_THOROUGH", "1")
    ocr.ocr_pdf_page_data(pdf, 0)
    assert len(calls) == 3
    assert calls[-1][-1] is True


def test_region_ocr_cache_uses_selection_and_pdf_version(tmp_path, monkeypatch):
    from aofdesk.services import ocr

    pdf = tmp_path / "sample.pdf"
    pdf.write_bytes(b"first")
    calls = []

    def fake_ocr(path, page_index, rect, languages="eng+urd", fast=False, indra_enabled=False):
        calls.append((page_index, rect, fast))
        return {"text": "Verified value", "page_index": page_index,
                "normalized_rect": list(rect)}

    monkeypatch.setattr(ocr, "_ocr_pdf_region_data_uncached", fake_ocr)
    ocr._cached_region_ocr.cache_clear()
    rect = (0.1, 0.2, 0.6, 0.3)
    assert ocr.ocr_pdf_region_data(pdf, 0, rect) == ocr.ocr_pdf_region_data(pdf, 0, rect)
    assert len(calls) == 1
    ocr.ocr_pdf_region_data(pdf, 0, (0.1, 0.2, 0.7, 0.3))
    assert len(calls) == 2
    ocr.ocr_pdf_region_data(pdf, 0, rect, fast=True)
    assert len(calls) == 3
    assert calls[-1][-1] is True


def test_startup_ocr_asset_check_reports_missing_language_files(tmp_path, monkeypatch):
    import sys
    from aofdesk.services.ocr import validate_bundled_ocr_assets

    root = tmp_path / "app"
    tess = root / "tesseract"
    (tess / "tessdata").mkdir(parents=True)
    (tess / "tesseract.exe").write_bytes(b"placeholder")
    monkeypatch.setattr(sys, "_MEIPASS", str(root), raising=False)
    warnings = validate_bundled_ocr_assets()
    assert len(warnings) == 2
    assert any("ENG" in warning for warning in warnings)
    assert any("URD" in warning for warning in warnings)


def test_startup_ocr_asset_check_passes_when_both_models_exist(tmp_path, monkeypatch):
    import sys
    from aofdesk.services.ocr import validate_bundled_ocr_assets

    root = tmp_path / "app"
    tess = root / "tesseract"
    (tess / "tessdata").mkdir(parents=True)
    (tess / "tesseract.exe").write_bytes(b"placeholder")
    (tess / "tessdata" / "eng.traineddata").write_bytes(b"x" * 2048)
    (tess / "tessdata" / "urd.traineddata").write_bytes(b"x" * 2048)
    monkeypatch.setattr(sys, "_MEIPASS", str(root), raising=False)
    assert validate_bundled_ocr_assets() == []


def test_multi_page_ocr_is_bounded_to_two_workers(monkeypatch):
    import threading
    import time
    from aofdesk.services import ocr

    lock = threading.Lock()
    active = 0
    peak = 0

    def fake_page_ocr(path, page_index, languages="eng+urd"):
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        time.sleep(0.02)
        with lock:
            active -= 1
        return {"text": f"page {page_index}", "mean_word_confidence": 90.0}

    monkeypatch.setattr(ocr, "ocr_pdf_page_data", fake_page_ocr)
    results, errors = ocr.ocr_pdf_pages_data("unused.pdf", list(range(8)), max_workers=12)
    assert not errors
    assert len(results) == 8
    assert peak == 2


def test_docx_paragraphs_and_label_value_tables_use_workbook_schema(tmp_path):
    import zipfile
    from aofdesk.services.pdf_reader import extract_pdf
    from aofdesk.services.field_extract import extract_from_workbook_schema

    source = tmp_path / "source.docx"
    document_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
    <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
      <w:body>
        <w:p><w:r><w:t>Account opening supporting document</w:t></w:r></w:p>
        <w:tbl><w:tr>
          <w:tc><w:p><w:r><w:t>Customer Name</w:t></w:r></w:p></w:tc>
          <w:tc><w:p><w:r><w:t>Sample Person</w:t></w:r></w:p></w:tc>
        </w:tr></w:tbl>
      </w:body>
    </w:document>"""
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("word/document.xml", document_xml)

    pages = extract_pdf(source)
    assert len(pages) == 1
    assert pages[0].native_source == "Native DOCX text"
    schema = [{
        "field": "Customer Name", "pdf_label": "Customer Name",
        "target_cell": "E5", "target_sheet": "Data",
        "match_mode": "Exact", "occurrence": 1, "value_type": "Text",
    }]
    candidates = extract_from_workbook_schema(pages, schema, {})
    assert candidates[0]["value"] == "Sample Person"
    assert candidates[0]["source"] == "Native DOCX text"
