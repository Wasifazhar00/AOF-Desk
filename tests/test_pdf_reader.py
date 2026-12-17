from aofdesk.services.pdf_reader import looks_garbled


def test_normal_english_and_urdu_text_is_not_flagged():
    assert not looks_garbled("Account Number 123456")
    assert not looks_garbled("اکاؤنٹ نمبر ۱۲۳۴۵۶")


def test_private_use_glyphs_are_flagged_for_ocr():
    assert looks_garbled("Account " + chr(0xE001) * 5)


def test_greek_looking_embedded_font_garbage_is_flagged():
    assert looks_garbled("Account Number 12345 " + "ϡέΎϓ" * 8)


def test_pages_with_mixed_english_and_broken_urdu_font_are_marked_for_ocr(tmp_path):
    import fitz
    from aofdesk.services.pdf_reader import extract_pdf

    path = tmp_path / "mixed-embedded-font.pdf"
    document = fitz.open()
    page = document.new_page()
    page.insert_text((40, 60), "Account Number 1234567890 " + "ϡέΎϓ" * 12)
    document.save(path)
    document.close()

    pages = extract_pdf(path)
    assert len(pages) == 1
    assert pages[0].is_scanned is True
    assert "Account Number" in pages[0].text
