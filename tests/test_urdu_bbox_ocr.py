from aofdesk.services.urdu_bbox_ocr import _hint_key, _preprocess


def test_hint_key_normalizes_spacing_and_case():
    assert _hint_key("  اکاؤنٹ   نمبر ") == "اکاؤنٹ نمبر"


def test_preprocess_returns_two_times_binarized_image():
    from PIL import Image, ImageDraw
    image = Image.new("RGB", (40, 20), "white")
    ImageDraw.Draw(image).text((2, 2), "Urdu", fill="black")
    result = _preprocess(image)
    assert result.size == (80, 40)
    assert result.mode == "L"
    assert set(result.tobytes()).issubset({0, 255})


def test_raw_line_fallback_recovers_short_labels_when_psm6_and_7_are_empty(monkeypatch):
    from PIL import Image
    from aofdesk.services import urdu_bbox_ocr

    calls = []
    outputs = {
        7: {"text": "", "confidence": 0.0, "psm": 7},
        6: {"text": "", "confidence": 0.0, "psm": 6},
        13: {"text": "اکاؤنٹ نمبر", "confidence": 72.0, "psm": 13},
    }

    def fake_run(image, psm, cancel_token=None):
        calls.append(psm)
        return outputs[psm]

    monkeypatch.setattr(urdu_bbox_ocr, "_run_urdu", fake_run)
    result = urdu_bbox_ocr._run_best_urdu_pass(Image.new("L", (100, 30), 255))
    assert calls == [7, 6, 13]
    assert result["text"] == "اکاؤنٹ نمبر"
    assert result["psm"] == 13



def test_pdf_fingerprint_is_cached_until_file_metadata_changes(tmp_path, monkeypatch):
    import hashlib

    from aofdesk.services import urdu_bbox_ocr

    source = tmp_path / "sample.pdf"
    source.write_bytes(b"pdf bytes")
    urdu_bbox_ocr._FINGERPRINT_CACHE.clear()
    original = hashlib.sha256
    calls = []

    def counted_sha256(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(urdu_bbox_ocr.hashlib, "sha256", counted_sha256)
    first = urdu_bbox_ocr._pdf_fingerprint(source)
    second = urdu_bbox_ocr._pdf_fingerprint(source)
    assert first == second
    assert len(calls) == 1

    source.write_bytes(b"updated pdf bytes")
    third = urdu_bbox_ocr._pdf_fingerprint(source)
    assert third != first
    assert len(calls) == 2

    stat = source.stat()
    source.write_bytes(b"revised pdf bytes")
    import os
    os.utime(source, ns=(stat.st_atime_ns, stat.st_mtime_ns + 2_000_000_000))
    fourth = urdu_bbox_ocr._pdf_fingerprint(source)
    assert fourth != third
    assert len(calls) == 3


def test_independent_psm_pass_disagreement_is_exposed_for_review(monkeypatch):
    from PIL import Image
    from aofdesk.services import urdu_bbox_ocr

    outputs = {
        7: {"text": "اکاؤنٹ نمبر", "confidence": 70.0, "psm": 7},
        6: {"text": "اکاؤنٹ نام", "confidence": 84.0, "psm": 6},
    }
    calls = []

    def fake_run(image, psm, cancel_token=None):
        calls.append(psm)
        return outputs[psm]

    monkeypatch.setattr(urdu_bbox_ocr, "_run_urdu", fake_run)
    result = urdu_bbox_ocr._run_best_urdu_pass(Image.new("L", (100, 30), 255))
    assert calls == [7, 6]
    assert result["text"] == "اکاؤنٹ نام"
    assert result["disagreement"] is True
    assert result["alternates"] == ["اکاؤنٹ نمبر"]


def test_urdu_crop_cache_key_changes_when_indra_is_enabled(tmp_path, monkeypatch):
    import fitz
    from aofdesk.services import urdu_bbox_ocr

    path = tmp_path / "indra-cache.pdf"
    document = fitz.open()
    page = document.new_page()
    page.insert_text((20, 20), "sample")
    document.save(path)
    document.close()
    urdu_bbox_ocr._CACHE.clear()
    calls = []
    monkeypatch.setattr(
        urdu_bbox_ocr, "_run_best_urdu_pass",
        lambda image, cancel_token=None: calls.append("tesseract") or {
            "text": "اکاؤنٹ", "confidence": 20.0, "disagreement": True,
        },
    )
    from aofdesk.services import indra_runtime
    monkeypatch.setattr(
        indra_runtime, "run_indra_second_opinion",
        lambda image, source_text="": {"status": "candidate", "text": "اکاؤنٹ نمبر"},
    )

    monkeypatch.setenv("AOF_INDRA_SECOND_OPINION", "0")
    first = urdu_bbox_ocr.ocr_urdu_bbox(path, 0, (5, 5, 80, 40))
    monkeypatch.setenv("AOF_INDRA_SECOND_OPINION", "1")
    second = urdu_bbox_ocr.ocr_urdu_bbox(path, 0, (5, 5, 80, 40))

    assert "indra_second_opinion" not in first
    assert second["indra_second_opinion"]["status"] == "candidate"
    assert len(calls) == 2
    urdu_bbox_ocr._CACHE.clear()


def test_indra_second_opinion_is_not_called_when_not_opted_in(tmp_path, monkeypatch):
    import fitz
    from aofdesk.services import urdu_bbox_ocr

    monkeypatch.delenv("AOF_INDRA_SECOND_OPINION", raising=False)
    path = tmp_path / "small.pdf"
    document = fitz.open()
    page = document.new_page()
    page.insert_text((20, 20), "sample")
    document.save(path)
    document.close()
    monkeypatch.setattr(
        urdu_bbox_ocr, "_run_best_urdu_pass",
        lambda image, cancel_token=None: {"text": "اکاؤنٹ", "confidence": 20.0, "disagreement": True},
    )

    result = urdu_bbox_ocr.ocr_urdu_bbox(path, 0, (5, 5, 80, 40))

    assert "indra_second_opinion" not in result


def test_high_confidence_primary_urdu_pass_skips_redundant_fallback(monkeypatch):
    from PIL import Image
    from aofdesk.services import urdu_bbox_ocr

    calls = []
    def fake_run(image, psm, cancel_token=None):
        calls.append(psm)
        return {"text": "اکاؤنٹ نمبر", "confidence": 93.0, "psm": psm}

    monkeypatch.setattr(urdu_bbox_ocr, "_run_urdu", fake_run)
    result = urdu_bbox_ocr._run_best_urdu_pass(Image.new("L", (100, 30), 255))
    assert calls == [7]
    assert result["psm"] == 7


def test_urdu_crop_ocr_stops_before_render_when_cancelled():
    from PIL import Image
    import pytest
    from aofdesk.services.urdu_bbox_ocr import _run_best_urdu_pass

    class Cancelled:
        @staticmethod
        def is_cancelled():
            return True

    with pytest.raises(InterruptedError, match="cancelled"):
        _run_best_urdu_pass(Image.new("L", (100, 30), 255), cancel_token=Cancelled())
