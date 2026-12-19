"""Generate offline isotonic calibration points from operator-labelled OCR samples.

Input contains only OCR confidence (0..100) and operator-confirmed correctness.
Do not include OCR text, account data, names, CNICs, or PDF paths.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


MIN_SAMPLES = 50
MIN_PER_CLASS = 5
MIN_PER_BIN = 5
BIN_WIDTH = 10


def _validated_samples(samples: list[dict]) -> list[tuple[float, bool]]:
    if not isinstance(samples, list) or len(samples) < MIN_SAMPLES:
        raise ValueError(f"At least {MIN_SAMPLES} operator-labelled OCR samples are required.")
    validated = []
    for sample in samples:
        if not isinstance(sample, dict) or not isinstance(sample.get("correct"), bool):
            raise ValueError("Each calibration sample must contain a numeric confidence and boolean correct value.")
        try:
            confidence = float(sample["confidence"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("Each calibration sample must contain a numeric confidence.") from exc
        if not 0 <= confidence <= 100:
            raise ValueError("confidence must be between 0 and 100")
        validated.append((confidence, sample["correct"]))
    correct = sum(is_correct for _, is_correct in validated)
    if correct < MIN_PER_CLASS or len(validated) - correct < MIN_PER_CLASS:
        raise ValueError(
            f"Calibration needs at least {MIN_PER_CLASS} correct and "
            f"{MIN_PER_CLASS} incorrect labelled samples."
        )
    populated_bands = {min(9, int(confidence // BIN_WIDTH)) for confidence, _ in validated}
    if len(populated_bands) < 3:
        raise ValueError("Calibration samples must cover at least three confidence bands.")
    return validated


def fit_isotonic(samples: list[dict]) -> list[dict]:
    """Fit a stable monotone confidence→accuracy mapping using weighted PAVA."""
    validated = _validated_samples(samples)
    grouped = {}
    for confidence, correct in validated:
        band = min(9, int(confidence // BIN_WIDTH))
        grouped.setdefault(band, [0, 0])
        grouped[band][0] += 1
        grouped[band][1] += int(correct)

    # Merge sparse adjacent confidence bands before fitting. This avoids
    # publishing one-example calibration bins that would overfit noise.
    bands = []
    for band in sorted(grouped):
        count, positives = grouped[band]
        bands.append([band * BIN_WIDTH, min(100, (band + 1) * BIN_WIDTH),
                      count, positives])
    while len(bands) > 1:
        sparse = next((i for i, item in enumerate(bands) if item[2] < MIN_PER_BIN), None)
        if sparse is None:
            break
        neighbor = 1 if sparse == 0 else sparse - 1 if sparse == len(bands) - 1 else (
            sparse - 1 if bands[sparse - 1][2] <= bands[sparse + 1][2] else sparse + 1
        )
        left, right = sorted((sparse, neighbor))
        a, b = bands[left], bands[right]
        bands[left:right + 1] = [[a[0], b[1], a[2] + b[2], a[3] + b[3]]]

    blocks = []
    for low, high, count, positives in bands:
        blocks.append([low, high, count, positives])
        while len(blocks) >= 2:
            left, right = blocks[-2], blocks[-1]
            if left[3] / left[2] <= right[3] / right[2]:
                break
            blocks[-2:] = [[left[0], right[1], left[2] + right[2],
                            left[3] + right[3]]]
    return [
        {"confidence_min": low, "confidence_max": high,
         "accuracy": round(positives / count, 6), "samples": count}
        for low, high, count, positives in blocks
    ]


def calibrate(input_path: Path, output_path: Path) -> dict:
    samples = json.loads(input_path.read_text(encoding="utf-8"))
    points = fit_isotonic(samples)
    result = {
        "schema_version": 1,
        "method": "isotonic_regression_pava",
        "status": "calibrated",
        "sample_count": len(samples),
        "minimum_samples": MIN_SAMPLES,
        "calibration_points": points,
        "field_thresholds": {
            "account_number": 0.98, "iban": 0.98, "cnic": 0.98,
            "date": 0.97, "amount": 0.98, "name": 0.90, "default": 0.90,
        },
        "note": "Calibration changes confidence estimates only; operator approval remains required.",
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Private JSON list of confidence/correct samples")
    parser.add_argument("--output", type=Path, default=Path("assets/ocr_calibration.json"))
    args = parser.parse_args()
    result = calibrate(args.input, args.output)
    print(f"Wrote {len(result['calibration_points'])} stable bins from {result['sample_count']} labelled samples.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
