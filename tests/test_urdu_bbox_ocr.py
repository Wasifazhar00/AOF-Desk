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
