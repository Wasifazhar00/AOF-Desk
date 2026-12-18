import fitz

from aofdesk.services.nbp_table_extraction import (
    INLINE_PATTERN, extract_acroform_fields, is_urdu_char, split_cell_scripts,
)


def test_urdu_unicode_ranges_are_recognized():
    assert is_urdu_char("ا")
    assert is_urdu_char("ﮐ")
    assert not is_urdu_char("A")


def test_pattern_c_regex_and_section_pattern_d():
    match = INLINE_PATTERN.match("Account Type: Current(اکاؤنٹ کی قسم)")
    assert match
    assert match.group("eng") == "Account Type"
    assert match.group("val") == "Current"
    assert match.group("urd") == "اکاؤنٹ کی قسم"
    assert not INLINE_PATTERN.match("SPECIMEN SIGNATURE CARD(دستخط)")


def test_split_cell_uses_character_script_not_spaces():
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((30, 40), "AccountNumberاکاؤنٹ نمبر", fontsize=12)
    parts = split_cell_scripts(page, (20, 20, 260, 55))
    assert "AccountNumber" in parts.english
    assert "اکاؤنٹ" in parts.urdu
    assert parts.urdu_bbox is not None
    doc.close()


def test_acroform_reader_returns_empty_for_pdf_without_widgets(tmp_path):
    path = tmp_path / "plain.pdf"
    doc = fitz.open()
    doc.new_page()
    doc.save(path)
    doc.close()
    assert extract_acroform_fields(str(path)) == []
