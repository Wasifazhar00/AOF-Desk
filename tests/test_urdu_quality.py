from aofdesk.services import urdu_quality


def test_urdu_postprocessing_uses_normalization_confusion_and_wordlist():
    result = urdu_quality.postprocess_urdu_ocr("  اکاؤنٹـ نمبر  ")
    assert result["text"] == "اکاؤنٹ نمبر"
    assert result["wordlist_matches"]
    assert result["auto_corrected"] is False
    assert isinstance(result["confusion_hits"], list)


def test_seed_calibration_is_explicitly_uncalibrated():
    result = urdu_quality.calibrate_confidence(0.73, "account_number")
    assert result == {"raw": 0.73, "calibrated": 0.73, "status": "uncalibrated"}
    assert urdu_quality.confidence_threshold("account_number") == 0.98


def test_missing_score_is_not_fabricated():
    assert urdu_quality.calibrate_confidence(None)["calibrated"] is None
