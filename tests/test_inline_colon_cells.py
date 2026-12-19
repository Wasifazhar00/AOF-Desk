import fitz

from aofdesk.services.nbp_table_extraction import pair_table_row


def test_inline_date_inside_single_merged_cell_is_split_into_label_and_value():
    document = fitz.open()
    page = document.new_page()
    text = "() Account Opening Date: 09-12-2026"
    page.insert_text((40, 50), text, fontsize=10)
    bbox = tuple(page.search_for(text)[0])
    try:
        fields = pair_table_row(page, 1, [(text, bbox)], bbox)
    finally:
        document.close()

    assert len(fields) == 1
    assert fields[0]["english_label"] == "Account Opening Date"
    assert fields[0]["value"] == "09-12-2026"
    assert fields[0]["page"] == 1


def test_inline_date_with_trailing_empty_colspan_cell_is_split():
    document = fitz.open()
    page = document.new_page()
    text = "() Account Opening Date: 09-12-2026"
    page.insert_text((40, 50), text, fontsize=10)
    bbox = tuple(page.search_for(text)[0])
    blank_bbox = (bbox[2], bbox[1], bbox[2] + 20, bbox[3])
    try:
        fields = pair_table_row(
            page, 1, [(text, bbox), ("", blank_bbox)],
            (bbox[0], bbox[1], blank_bbox[2], bbox[3]),
        )
    finally:
        document.close()

    assert len(fields) == 1
    assert fields[0]["english_label"] == "Account Opening Date"
    assert fields[0]["value"] == "09-12-2026"


def test_regular_two_cell_pattern_a_keeps_an_empty_value_cell():
    document = fitz.open()
    page = document.new_page()
    label = "Next of Kin CNIC"
    page.insert_text((40, 50), label, fontsize=10)
    label_bbox = tuple(page.search_for(label)[0])
    value_bbox = (200, 45, 300, 65)
    try:
        fields = pair_table_row(
            page, 2, [(label, label_bbox), ("", value_bbox)],
            (label_bbox[0], label_bbox[1], value_bbox[2], value_bbox[3]),
        )
    finally:
        document.close()

    assert len(fields) == 1
    assert fields[0]["english_label"] == label
    assert fields[0]["value"] == ""
