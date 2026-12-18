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

    def fake_run(image, psm):
        calls.append(psm)
        return outputs[psm]

    monkeypatch.setattr(urdu_bbox_ocr, "_run_urdu", fake_run)
    result = urdu_bbox_ocr._run_best_urdu_pass(Image.new("L", (100, 30), 255))
    assert calls == [7, 6, 13]
    assert result["text"] == "اکاؤنٹ نمبر"
    assert result["psm"] == 13
