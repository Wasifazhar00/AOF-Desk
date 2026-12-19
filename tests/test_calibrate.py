import json

import pytest

from scripts.calibrate import fit_isotonic


def samples(count=60):
    return [
        {"confidence": float(index % 10 * 10 + 5),
         "correct": index % 10 >= 3}
        for index in range(count)
    ]


def test_isotonic_calibration_is_monotonic_and_bins_have_support():
    points = fit_isotonic(samples())
    accuracies = [point["accuracy"] for point in points]
    assert accuracies == sorted(accuracies)
    assert all(point["samples"] >= 5 for point in points)
    assert sum(point["samples"] for point in points) == 60


def test_calibration_requires_sufficient_labeled_samples(tmp_path):
    from scripts.calibrate import calibrate

    source = tmp_path / "samples.json"
    source.write_text(json.dumps(samples(20)), encoding="utf-8")
    with pytest.raises(ValueError, match="At least 50"):
        calibrate(source, tmp_path / "calibration.json")


def test_calibration_output_is_valid_json_with_trailing_newline(tmp_path):
    from scripts.calibrate import calibrate

    source = tmp_path / "samples.json"
    source.write_text(json.dumps(samples()), encoding="utf-8")
    output = tmp_path / "nested" / "calibration.json"
    result = calibrate(source, output)
    raw = output.read_bytes()
    assert raw.endswith(b"\n")
    assert json.loads(raw.decode("utf-8"))["sample_count"] == 60
    assert result["status"] == "calibrated"


def test_calibration_rejects_string_boolean_values():
    with pytest.raises(ValueError, match="boolean correct"):
        fit_isotonic([{"confidence": 90, "correct": "false"}] * 50)


def test_calibration_requires_both_correct_and_incorrect_examples():
    data = [{"confidence": index * 2, "correct": True} for index in range(50)]
    with pytest.raises(ValueError, match="correct and"):
        fit_isotonic(data)


def test_calibration_requires_confidence_range_coverage():
    data = [{"confidence": 90 + index % 10, "correct": index % 2 == 0}
            for index in range(50)]
    with pytest.raises(ValueError, match="three confidence bands"):
        fit_isotonic(data)
