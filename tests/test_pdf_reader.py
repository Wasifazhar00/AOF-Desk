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
