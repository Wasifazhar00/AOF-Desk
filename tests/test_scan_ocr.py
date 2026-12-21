import shutil

import pymupdf
import pytest
from openpyxl import Workbook
from openpyxl.styles import PatternFill

from aofdesk.services.nbp_pipeline import is_nbp_aof_pdf, run_nbp_extraction
from aofdesk.services.validation import confidence_requires_review

pytestmark = pytest.mark.skipif(not shutil.which("tesseract"), reason="needs Tesseract")

ROWS = [("Account Number", "1234567890"), ("Account Title", "ALI RAZA"),
        ("CNIC", "32203-1234567-1"), ("Mobile Number", "03001234567")]


def _workbook(path):
    book = Workbook()
    sheet = book.active
    sheet.title = "Data"
    for row, (label, _value) in enumerate(ROWS, 1):
        sheet.cell(row, 1, label).fill = PatternFill("solid", fgColor="DDDDDD")
        sheet.cell(row, 2).number_format = "@"
    book.save(path)


def _scan(path, header):
    form = pymupdf.open()
    for number in range(4):
        page = form.new_page(width=595, height=842)
        page.insert_text((40, 50), "Account Opening Form", fontsize=12)
        for row, (label, value) in enumerate(ROWS if number == 0 else []):
            y = 80 + row * 30
            page.draw_rect((40, y, 220, y + 30))
            page.draw_rect((220, y, 555, y + 30))
            page.insert_text((45, y + 19), label, fontsize=9)
            page.insert_text((225, y + 19), value, fontsize=9)
    scan = pymupdf.open()
    for number, page in enumerate(form):
        target = scan.new_page(width=595, height=842)
        target.insert_image(target.rect, pixmap=page.get_pixmap(dpi=200))
        if header and number == 0:
            target.insert_text((40, 30), "Account Opening Form", fontsize=12)
    scan.save(path)


@pytest.mark.parametrize("header", [True, False])
def test_scanned_form_is_extracted_and_flagged_for_review(tmp_path, header, monkeypatch):
    monkeypatch.delenv("TESSDATA_PREFIX", raising=False)  # leaked by other tests
    pdf, book = tmp_path / "scan.pdf", tmp_path / "data.xlsx"
    _scan(pdf, header)
    _workbook(book)
    assert is_nbp_aof_pdf(pdf)
    result = run_nbp_extraction(pdf, book)
    values = {item["field"]: item["value"] for item in result["candidates"]}
    assert values == dict(ROWS)
    for item in result["candidates"]:
        assert confidence_requires_review(
            item["source"], item["confidence"], item["low_confidence_words"])
