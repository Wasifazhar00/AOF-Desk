"""Generate offline isotonic calibration points from operator-labelled OCR samples."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def fit_isotonic(samples: list[dict]) -> list[dict]:
    """Fit a monotone confidence→accuracy mapping using PAVA."""
    buckets = []
    for sample in samples:
        if not isinstance(sample, dict) or not isinstance(sample.get("correct"), bool):
            raise ValueError("Each calibration sample must contain a numeric confidence and boolean correct value.")
        confidence = float(sample["confidence"])
        correct = sample["correct"]
        if not 0 <= confidence <= 100:
            raise ValueError("confidence must be between 0 and 100")
        buckets.append([confidence, confidence, 1, int(correct)])
    buckets.sort(key=lambda item: item[0])
    blocks = []
    for low, high, count, positives in buckets:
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
    if not isinstance(samples, list) or len(samples) < 20:
        raise ValueError("At least 20 operator-labelled OCR samples are required.")
    points = fit_isotonic(samples)
    result = {
        "schema_version": 1,
        "method": "isotonic_regression_pava",
        "status": "calibrated",
        "sample_count": len(samples),
        "calibration_points": points,
        "field_thresholds": {
            "account_number": 0.98, "iban": 0.98, "cnic": 0.98,
            "date": 0.97, "amount": 0.98, "name": 0.90, "default": 0.90,
        },
        "note": "Calibration only changes confidence estimates; operator approval remains required.",
    }
    output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path, help="JSON list of confidence/correct samples")
    parser.add_argument("--output", type=Path, default=Path("assets/ocr_calibration.json"))
    args = parser.parse_args()
    result = calibrate(args.input, args.output)
    print(f"Wrote {len(result['calibration_points'])} isotonic bins from {result['sample_count']} samples.")
