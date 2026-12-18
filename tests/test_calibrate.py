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
