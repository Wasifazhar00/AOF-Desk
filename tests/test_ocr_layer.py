from pathlib import Path

import fitz
from PIL import Image

from aofdesk.services import ocr_layer


def _image_pdf(path: Path, *, with_header: bool = False) -> None:
    image_path = path.with_suffix(".png")
    Image.new("RGB", (1200, 1600), "white").save(image_path)
    document = fitz.open()
    page = document.new_page(width=612, height=792)
    page.insert_image(page.rect, filename=str(image_path))
    if with_header:
        page.insert_text((30, 24), "Account Opening Form")
    document.save(path)
    document.close()


def test_scan_detection_uses_image_coverage_not_only_empty_text(tmp_path):
    path = tmp_path / "scan.pdf"
    _image_pdf(path, with_header=True)
    with fitz.open(path) as document:
        assert len(document[0].get_text("words")) < 30
        assert ocr_layer._is_scan(document[0])


def test_make_searchable_adds_invisible_text_to_copy_and_preserves_source(
    tmp_path, monkeypatch
):
    source = tmp_path / "scan.pdf"
    destination = tmp_path / "searchable.pdf"
    _image_pdf(source)
    original_bytes = source.read_bytes()

    def fake_ocr(job):
        return job[1], [(50.0, 50.0, 110.0, 68.0, "Customer")]

    monkeypatch.setattr(ocr_layer, "_ocr_one", fake_ocr)
    pages = ocr_layer.make_searchable(str(source), str(destination), "tesseract")

    assert pages == [0]
    assert destination.is_file()
    assert source.read_bytes() == original_bytes
    with fitz.open(destination) as document:
        assert "Customer" in document[0].get_text("text")


def test_text_pdf_does_not_create_ocr_copy(tmp_path):
    source = tmp_path / "native.pdf"
    destination = tmp_path / "should-not-exist.pdf"
    document = fitz.open()
    page = document.new_page()
    page.insert_text((40, 40), "This is a native searchable PDF with enough words.")
    document.save(source)
    document.close()

    assert ocr_layer.make_searchable(str(source), str(destination)) == []
    assert not destination.exists()



def test_scan_detection_handles_multiple_image_tiles(tmp_path):
    image_path = tmp_path / "tiles.png"
    Image.new("RGB", (1200, 1600), "white").save(image_path)
    document = fitz.open()
    page = document.new_page(width=612, height=792)
    # Two adjacent image rectangles cover the whole page; neither is >80%.
    page.insert_image(
        fitz.Rect(0, 0, 306, 792), filename=str(image_path), keep_proportion=False
    )
    page.insert_image(
        fitz.Rect(306, 0, 612, 792), filename=str(image_path), keep_proportion=False
    )
    path = tmp_path / "tiled.pdf"
    document.save(path)
    document.close()
    with fitz.open(path) as opened:
        assert ocr_layer._is_scan(opened[0])


def test_make_searchable_reports_progress_and_honors_cancel(tmp_path, monkeypatch):
    source = tmp_path / "scan.pdf"
    destination = tmp_path / "searchable.pdf"
    _image_pdf(source)
    monkeypatch.setattr(
        ocr_layer, "_ocr_one",
        lambda job: (job[1], [(50.0, 50.0, 110.0, 68.0, "Customer")]),
    )
    updates = []
    pages = ocr_layer.make_searchable(
        str(source), str(destination), progress_cb=lambda *args: updates.append(args),
    )
    assert pages == [0]
    assert len(updates) == 2
    assert updates[-1][1:3] == (1, 1)

    class Cancelled:
        @staticmethod
        def is_cancelled():
            return True

    cancelled_destination = tmp_path / "cancelled.pdf"
    assert ocr_layer.make_searchable(
        str(source), str(cancelled_destination), cancel_token=Cancelled(),
    ) == []
    assert not cancelled_destination.exists()


def test_word_box_ocr_returns_normalized_boxes_and_skips_invalid_words(monkeypatch):
    from PIL import Image
    from aofdesk.services import ocr

    monkeypatch.setattr(ocr, "bundled_tesseract", lambda: Path("tesseract.exe"))
    monkeypatch.setattr(ocr, "_run_pass", lambda *args: {
        "text": ["Name", "", "Value"],
        "conf": ["91", "-1", "80"],
        "left": [10, 0, 50], "top": [20, 0, 40],
        "width": [30, 0, 40], "height": [10, 0, 12],
    })
    words = ocr.ocr_word_boxes_data(Image.new("RGB", (100, 100), "white"))
    assert [item["text"] for item in words] == ["Name", "Value"]
    assert words[0]["rect"] == [0.1, 0.2, 0.4, 0.3]
    assert words[0]["confidence"] == 91.0


def test_selection_label_click_selects_an_ocr_word(qapp, qtbot):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtGui import QPixmap
    from PySide6.QtTest import QTest
    from aofdesk.ui.pdf_region_dialog import SelectionLabel

    label = SelectionLabel()
    qtbot.addWidget(label)
    pixmap = QPixmap(200, 100)
    pixmap.fill(Qt.GlobalColor.white)
    label.set_page_pixmap(pixmap, [{"text": "Name", "rect": [0.2, 0.2, 0.5, 0.4]}])
    QTest.mouseClick(label, Qt.MouseButton.LeftButton, pos=QPoint(60, 30))
    rect = label.normalized_selection()
    assert rect is not None
    assert rect[0] == 0.2
    assert rect[1] == 0.2
    assert rect[2] == 0.5
    assert rect[3] == 0.4
