import os

from aofdesk.services import ocr


def test_tesseract_data_directory_uses_environment_for_paths_with_spaces(monkeypatch, tmp_path):
    tessdata = tmp_path / "AOF Desk Portable" / "tesseract" / "tessdata"
    tessdata.mkdir(parents=True)
    binary = tessdata.parent / "tesseract.exe"
    captured = {}

    def fake_image_to_data(image, *, lang, config, output_type):
        captured.update(lang=lang, config=config, output_type=output_type)
        return {"text": [], "conf": []}

    monkeypatch.setattr(ocr.pytesseract, "image_to_data", fake_image_to_data)
    monkeypatch.delenv("TESSDATA_PREFIX", raising=False)

    ocr._run_pass(object(), binary, "eng+urd", 6)

    assert os.environ["TESSDATA_PREFIX"] == str(tessdata)
    assert "--tessdata-dir" not in captured["config"]
    assert '"' not in captured["config"]
    assert captured["lang"] == "eng+urd"


def test_tesseract_data_directory_missing_is_actionable(tmp_path):
    binary = tmp_path / "tesseract" / "tesseract.exe"
    try:
        ocr._run_pass(object(), binary, "eng", 6)
    except RuntimeError as exc:
        assert "data directory is missing" in str(exc)
    else:
        raise AssertionError("Missing tessdata directory must stop OCR clearly.")


def test_indra_second_opinion_is_opt_in(monkeypatch):
    monkeypatch.delenv("AOF_INDRA_SECOND_OPINION", raising=False)
    assert ocr._indra_second_opinion_enabled() is False
    monkeypatch.setenv("AOF_INDRA_SECOND_OPINION", "1")
    assert ocr._indra_second_opinion_enabled() is True


def test_default_ocr_fallback_is_bounded_and_thorough_mode_is_explicit(monkeypatch):
    monkeypatch.delenv("AOF_OCR_THOROUGH", raising=False)
    assert ocr._thorough_ocr_enabled() is False
    assert ocr._ocr_fallback_passes(thorough=False) == (("eng", 6), ("urd", 6))

    monkeypatch.setenv("AOF_OCR_THOROUGH", "1")
    assert ocr._thorough_ocr_enabled() is True
    assert len(ocr._ocr_fallback_passes(thorough=True)) == 6
    assert ocr._ocr_fallback_passes(thorough=True, fast=True) == (
        ("eng", 6), ("urd", 6),
    )
