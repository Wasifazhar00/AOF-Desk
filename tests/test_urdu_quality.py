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


def test_calibrator_bins_are_applied_to_ocr_confidence(monkeypatch):
    monkeypatch.setattr(
        urdu_quality, "load_urdu_assets",
        lambda: {
            "calibration": {
                "status": "calibrated",
                "calibration_points": [
                    {"confidence_min": 60, "confidence_max": 79.9, "accuracy": 0.72},
                    {"confidence_min": 80, "confidence_max": 100, "accuracy": 0.94},
                ],
            },
            "confusion": {},
            "wordlist": set(),
        },
    )
    result = urdu_quality.calibrate_confidence(0.85, "urdu_label")
    assert result["calibrated"] == 0.94
    assert result["status"] == "calibrated"


def test_threshold_aliases_apply_strict_banking_field_thresholds():
    assert urdu_quality.confidence_threshold("CNIC Number") == 0.98
    assert urdu_quality.confidence_threshold("Date of Birth") == 0.97
    assert urdu_quality.confidence_threshold("Account Number") == 0.98
