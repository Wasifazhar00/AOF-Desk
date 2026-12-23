import os

from aofdesk.services import ocr


def test_tesseract_data_directory_is_child_process_only_for_paths_with_spaces(monkeypatch, tmp_path):
    from PIL import Image
    tessdata = tmp_path / "AOF Desk Portable" / "tesseract" / "tessdata"
    tessdata.mkdir(parents=True)
    binary = tessdata.parent / "tesseract.exe"
    captured = {}
    monkeypatch.delenv("TESSDATA_PREFIX", raising=False)

    class FakeProcess:
        returncode = 0

        @staticmethod
        def communicate(timeout=None):
            return (
                "level\\tpage_num\\tblock_num\\tpar_num\\tline_num\\tword_num\\tleft\\ttop\\twidth\\theight\\tconf\\ttext\\n",
                "",
            )

    def fake_popen(command, **kwargs):
        captured.update(command=command, **kwargs)
        return FakeProcess()

    monkeypatch.setattr(ocr.subprocess, "Popen", fake_popen)
    ocr._run_pass(Image.new("RGB", (8, 8), "white"), binary, "eng+urd", 6)

    command = captured["command"]
    tessdata_index = command.index("--tessdata-dir")
    assert command[tessdata_index + 1] == str(tessdata)
    assert os.environ.get("TESSDATA_PREFIX") is None
    assert command[-1] == "tsv"
    assert "eng+urd" in command


def test_tesseract_data_directory_missing_is_actionable(tmp_path):
    binary = tmp_path / "tesseract" / "tesseract.exe"
    try:
        ocr._run_pass(object(), binary, "eng", 6)
    except RuntimeError as exc:
        assert "data directory is missing" in str(exc)
    else:
        raise AssertionError("Missing tessdata directory must stop OCR clearly.")


def test_indra_second_opinion_is_disabled_by_default(monkeypatch):
    monkeypatch.delenv("AOF_INDRA_SECOND_OPINION", raising=False)
    assert ocr._indra_second_opinion_enabled() is False
    monkeypatch.setenv("AOF_INDRA_SECOND_OPINION", "1")
    assert ocr._indra_second_opinion_enabled() is True


def test_page_and_region_ocr_caches_include_indra_setting(tmp_path, monkeypatch):
    source = tmp_path / "cache-key.pdf"
    source.write_bytes(b"unchanged source bytes")
    page_calls = []
    region_calls = []

    def fake_page(path, page_index, languages, thorough, indra_enabled):
        page_calls.append(indra_enabled)
        return {"text": "page", "indra_enabled": indra_enabled}

    def fake_region(path, page_index, rect, languages, fast, indra_enabled):
        region_calls.append(indra_enabled)
        return {"text": "region", "indra_enabled": indra_enabled}

    monkeypatch.setattr(ocr, "_ocr_pdf_page_data_uncached", fake_page)
    monkeypatch.setattr(ocr, "_ocr_pdf_region_data_uncached", fake_region)
    ocr._cached_page_ocr.cache_clear()
    ocr._cached_region_ocr.cache_clear()
    monkeypatch.setenv("AOF_INDRA_SECOND_OPINION", "0")
    first_page = ocr.ocr_pdf_page_data(source, 0)
    first_region = ocr.ocr_pdf_region_data(source, 0, (0.1, 0.1, 0.9, 0.9))
    monkeypatch.setenv("AOF_INDRA_SECOND_OPINION", "1")
    second_page = ocr.ocr_pdf_page_data(source, 0)
    second_region = ocr.ocr_pdf_region_data(source, 0, (0.1, 0.1, 0.9, 0.9))
    monkeypatch.setenv("AOF_INDRA_MODEL_DIR", str(tmp_path / "model-a"))
    third_page = ocr.ocr_pdf_page_data(source, 0)
    third_region = ocr.ocr_pdf_region_data(source, 0, (0.1, 0.1, 0.9, 0.9))
    monkeypatch.setenv("AOF_INDRA_MODEL_DIR", str(tmp_path / "model-b"))
    fourth_page = ocr.ocr_pdf_page_data(source, 0)
    fourth_region = ocr.ocr_pdf_region_data(source, 0, (0.1, 0.1, 0.9, 0.9))

    assert first_page["indra_enabled"] is False
    assert second_page["indra_enabled"] is True
    assert third_page["indra_enabled"] is True
    assert fourth_page["indra_enabled"] is True
    assert first_region["indra_enabled"] is False
    assert second_region["indra_enabled"] is True
    assert third_region["indra_enabled"] is True
    assert fourth_region["indra_enabled"] is True
    assert page_calls == [False, True, True, True]
    assert region_calls == [False, True, True, True]
    ocr._cached_page_ocr.cache_clear()
    ocr._cached_region_ocr.cache_clear()


def test_default_ocr_fallback_is_fast_and_opt_in(monkeypatch):
    monkeypatch.delenv("AOF_OCR_THOROUGH", raising=False)
    assert ocr._thorough_ocr_enabled() is False
    assert ocr._ocr_fallback_passes(thorough=False) == (("eng+urd", 6), ("eng", 6), ("urd", 6))

    monkeypatch.setenv("AOF_OCR_THOROUGH", "1")
    assert ocr._thorough_ocr_enabled() is True
    assert len(ocr._ocr_fallback_passes(thorough=True)) == 6
    assert ocr._ocr_fallback_passes(thorough=True, fast=True) == (
        ("eng+urd", 6), ("eng", 6), ("urd", 6),
    )


def test_ocr_quality_does_not_reward_hallucinated_urdu_glyphs():
    from aofdesk.services.ocr import _ocr_quality

    english = {"text": ["Account", "Number"], "conf": ["90", "90"]}
    hallucinated = {"text": ["Account", "اااااا"], "conf": ["90", "90"]}
    assert _ocr_quality(english, "eng", 6) == _ocr_quality(hallucinated, "eng", 6)


def test_fast_fallback_keeps_mixed_language_pass_before_single_language_passes():
    assert ocr._ocr_fallback_passes(thorough=False)[0] == ("eng+urd", 6)
    assert set(language for language, _psm in ocr._ocr_fallback_passes(thorough=False)) == {
        "eng+urd", "eng", "urd",
    }
