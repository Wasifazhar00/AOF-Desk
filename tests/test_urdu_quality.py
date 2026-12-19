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


def test_urdu_bbox_ocr_pipeline_applies_postprocessing(monkeypatch):
    from aofdesk.services import urdu_bbox_ocr

    monkeypatch.setattr(
        urdu_bbox_ocr, "_run_urdu",
        lambda _image, psm: {
            "text": "اکاؤنٹـ نمبر", "confidence": 82.0,
            "word_confidences": [82.0], "psm": psm,
        },
    )
    result = urdu_bbox_ocr._run_best_urdu_pass(object())
    assert result["raw_text"] == "اکاؤنٹـ نمبر"
    assert result["text"] == "اکاؤنٹ نمبر"
    assert result["wordlist_matches"]
    assert result["auto_corrected"] is False
    assert result["calibration_status"] == "uncalibrated"


def test_shared_ocr_postprocessor_applies_urdu_rules_to_region_and_page_text():
    from aofdesk.services.ocr import _postprocess_ocr_text

    result = _postprocess_ocr_text("اکاؤنٹـ نمبر", 81.0)
    assert result["text"] == "اکاؤنٹ نمبر"
    assert result["raw_text"] == "اکاؤنٹـ نمبر"
    assert result["wordlist_matches"]
    assert result["calibrated_confidence"] == 81.0
    assert result["calibration_status"] == "uncalibrated"
    assert result["auto_corrected"] is False


def test_english_ocr_postprocessing_skips_urdu_dictionary_work(monkeypatch):
    monkeypatch.setattr(
        urdu_quality, "load_urdu_assets",
        lambda: {
            "calibration": {},
            "confusion": {"normalization": {}, "confusions": []},
            "wordlist": {"اکاؤنٹ نمبر"},
        },
    )
    result = urdu_quality.postprocess_urdu_ocr("Account Number 123456")
    assert result["text"] == "Account Number 123456"
    assert result["wordlist_matches"] == []
    assert result["wordlist_suggestions"] == []
    assert result["confusion_hits"] == []


def test_operator_calibration_overrides_bundled_default_from_portable_learning(monkeypatch, tmp_path):
    import json
    from pathlib import Path

    learning = tmp_path / "Learning"
    learning.mkdir()
    (learning / "ocr_calibration.json").write_text(json.dumps({
        "status": "calibrated",
        "calibration_points": [
            {"confidence_min": 80, "confidence_max": 100, "accuracy": 0.93},
        ],
        "field_thresholds": {"default": 0.9},
    }), encoding="utf-8")
    monkeypatch.setattr(urdu_quality, "portable_folder", lambda _name: learning)
    original_asset_path = urdu_quality._asset_path
    monkeypatch.setattr(
        urdu_quality, "_asset_path",
        lambda name: (
            (_ for _ in ()).throw(AssertionError("bundled calibration should not be used"))
            if name == "ocr_calibration.json" else original_asset_path(name)
        ),
    )
    urdu_quality.load_urdu_assets.cache_clear()
    try:
        result = urdu_quality.calibrate_confidence(0.9)
        assert result["calibrated"] == 0.93
        assert result["status"] == "calibrated"
    finally:
        urdu_quality.load_urdu_assets.cache_clear()
