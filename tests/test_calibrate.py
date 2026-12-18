import pytest

from scripts.calibrate import fit_isotonic


def test_isotonic_calibration_is_monotonic():
    points = fit_isotonic([
        {"confidence": 10, "correct": True},
        {"confidence": 20, "correct": False},
        {"confidence": 30, "correct": True},
        {"confidence": 40, "correct": True},
    ])
    accuracies = [point["accuracy"] for point in points]
    assert accuracies == sorted(accuracies)


def test_calibration_requires_sufficient_labeled_samples(tmp_path):
    from scripts.calibrate import calibrate

    source = tmp_path / "samples.json"
    source.write_text('[{"confidence": 90, "correct": true}]', encoding="utf-8")
    with pytest.raises(ValueError, match="At least 20"):
        calibrate(source, tmp_path / "calibration.json")



def test_calibration_output_is_valid_json_with_real_trailing_newline(tmp_path):
    import json
    from scripts.calibrate import calibrate

    source = tmp_path / "samples.json"
    source.write_text(json.dumps([
        {"confidence": index * 5, "correct": index >= 10}
        for index in range(20)
    ]), encoding="utf-8")
    output = tmp_path / "calibration.json"
    result = calibrate(source, output)
    raw = output.read_bytes()
    assert raw.endswith(b"\n")
    assert json.loads(raw.decode("utf-8"))["sample_count"] == 20
    assert result["status"] == "calibrated"



def test_calibration_rejects_string_boolean_values():
    import pytest

    from scripts.calibrate import fit_isotonic

    with pytest.raises(ValueError, match="boolean correct"):
        fit_isotonic([{"confidence": 90, "correct": "false"}])
