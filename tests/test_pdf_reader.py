from aofdesk.services.pdf_reader import looks_garbled


def test_normal_english_and_urdu_text_is_not_flagged():
    assert not looks_garbled("Account Number 123456")
    assert not looks_garbled("اکاؤنٹ نمبر ۱۲۳۴۵۶")


def test_private_use_glyphs_are_flagged_for_ocr():
    assert looks_garbled("Account " + chr(0xE001) * 5)


def test_greek_looking_embedded_font_garbage_is_flagged():
    assert looks_garbled("Account Number 12345 " + "ϡέΎϓ" * 8)
