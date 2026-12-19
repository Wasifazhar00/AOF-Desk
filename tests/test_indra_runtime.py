from types import SimpleNamespace
import sys

from PIL import Image

from aofdesk.services import indra_runtime


def test_indra_multilingual_accepts_urdu_and_returns_review_only_candidate(monkeypatch, tmp_path):
    for name in indra_runtime.MODEL_FILES:
        (tmp_path / name).write_bytes(b"test-model")
    line = SimpleNamespace(text="اکاؤنٹ نمبر ACCOUNT NUMBER", conf=0.92, box=(1, 2, 80, 20))
    page = SimpleNamespace(text="اکاؤنٹ نمبر ACCOUNT NUMBER", lines=[line])

    class FakeConverter:
        def ocr(self, image):
            assert str(image.dtype) == "uint8"
            return page

    fake_numpy = SimpleNamespace(
        uint8="uint8",
        asarray=lambda image, dtype=None: SimpleNamespace(dtype="uint8"),
        ascontiguousarray=lambda value: value,
    )
    monkeypatch.setitem(sys.modules, "numpy", fake_numpy)
    monkeypatch.setattr(indra_runtime, "indra_model_dir", lambda: tmp_path)
    monkeypatch.setattr(indra_runtime, "_load_converter", lambda _folder: FakeConverter())
    result = indra_runtime.run_indra_second_opinion(
        Image.new("RGB", (100, 40)), "نام کسٹمر"
    )
    assert result["status"] == "candidate"
    assert "اکاؤنٹ نمبر" in result["text"]
    assert result["review_required"] is True
    assert result["replaces_primary_ocr"] is False
    assert result["lines"][0]["bbox_pixels"] == [1, 2, 80, 20]


def test_indra_can_run_when_primary_ocr_is_empty(monkeypatch, tmp_path):
    for name in indra_runtime.MODEL_FILES:
        (tmp_path / name).write_bytes(b"test-model")
    page = SimpleNamespace(text="ACCOUNT NUMBER 123", lines=[])

    class FakeConverter:
        def ocr(self, image):
            return page

    fake_numpy = SimpleNamespace(
        uint8="uint8",
        asarray=lambda image, dtype=None: SimpleNamespace(dtype="uint8"),
        ascontiguousarray=lambda value: value,
    )
    monkeypatch.setitem(sys.modules, "numpy", fake_numpy)
    monkeypatch.setattr(indra_runtime, "indra_model_dir", lambda: tmp_path)
    monkeypatch.setattr(indra_runtime, "_load_converter", lambda _folder: FakeConverter())
    result = indra_runtime.run_indra_second_opinion(Image.new("RGB", (100, 40)), "")
    assert result["status"] == "candidate"
    assert result["source_text_was_empty"] is True


def test_indra_missing_model_fails_closed(monkeypatch, tmp_path):
    monkeypatch.setattr(indra_runtime, "indra_model_dir", lambda: tmp_path)
    result = indra_runtime.run_indra_second_opinion(object(), "ACCOUNT")
    assert result["status"] == "unavailable"
