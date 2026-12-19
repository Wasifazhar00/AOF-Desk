"""Local Urdu OCR post-processing and confidence calibration.

Seed confusion rules are diagnostic only: ambiguous glyphs are never silently
substituted. Calibration remains disabled until a labeled validation set exists.
"""
from __future__ import annotations

from difflib import SequenceMatcher
from functools import lru_cache
import json
from pathlib import Path
import re
import sys

from aofdesk.services.portable_paths import portable_folder
import unicodedata


def _asset_path(name: str) -> Path:
    roots = [
        Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[3])),
        Path(__file__).resolve().parents[3],
    ]
    for root in roots:
        candidate = root / "assets" / name
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(f"Required local OCR asset is missing: {name}")


@lru_cache(maxsize=1)
def load_urdu_assets() -> dict:
    # Operator-trained calibration is mutable local app data, not a bundled
    # customer-specific asset. It can be installed without rebuilding the app.
    local_calibration = portable_folder("Learning") / "ocr_calibration.json"
    calibration_path = (
        local_calibration if local_calibration.is_file()
        else _asset_path("ocr_calibration.json")
    )
    calibration = json.loads(calibration_path.read_text(encoding="utf-8"))
    confusion = json.loads(_asset_path("urdu_confusion_matrix.json").read_text(encoding="utf-8"))
    words = {
        line.strip() for line in _asset_path("urdu_wordlist.txt").read_text(encoding="utf-8").splitlines()
        if line.strip()
    }
    return {"calibration": calibration, "confusion": confusion, "wordlist": words}


def _normalize(text: str, config: dict) -> str:
    value = unicodedata.normalize(str(config.get("normalize_unicode", "NFKC")), str(text or ""))
    if config.get("remove_tatweel", True):
        value = value.replace("\u0640", "")
    if not config.get("preserve_diacritics", False):
        value = "".join(char for char in value if unicodedata.category(char) != "Mn")
    return re.sub(r"\s+", " ", value).strip()


def postprocess_urdu_ocr(text: str) -> dict:
    """Normalize OCR and expose dictionary/confusion evidence without auto-correcting."""
    assets = load_urdu_assets()
    normalized = _normalize(text, assets["confusion"].get("normalization", {}))
    has_urdu = any(
        0x0600 <= ord(char) <= 0x06FF
        or 0x0750 <= ord(char) <= 0x077F
        or 0xFB50 <= ord(char) <= 0xFDFF
        or 0xFE70 <= ord(char) <= 0xFEFF
        for char in normalized
    )
    if not has_urdu:
        return {
            "text": normalized,
            "raw_text": str(text or ""),
            "confusion_hits": [],
            "wordlist_matches": [],
            "wordlist_suggestions": [],
            "auto_corrected": False,
        }
    confusion_rules = assets["confusion"].get("confusions", [])
    alternatives = {
        str(rule.get("expected", "")): set(map(str, rule.get("alternatives", [])))
        for rule in confusion_rules if rule.get("expected")
    }
    hits = []
    for index, char in enumerate(normalized):
        choices = alternatives.get(char)
        if choices:
            hits.append({"index": index, "character": char, "alternatives": sorted(choices)})
    wordlist = assets["wordlist"]
    tokens = [token for token in re.split(r"\s+", normalized) if token]
    exact = sorted(entry for entry in wordlist if entry and entry in normalized)
    word_tokens = {token for entry in wordlist for token in entry.split()}
    suggestions = []
    for token in tokens:
        if token in word_tokens or len(token) < 3 or not any(
            0x0600 <= ord(char) <= 0x06FF
            or 0x0750 <= ord(char) <= 0x077F
            or 0xFB50 <= ord(char) <= 0xFDFF
            or 0xFE70 <= ord(char) <= 0xFEFF
            for char in token
        ):
            continue
        best = max(word_tokens, key=lambda candidate: SequenceMatcher(None, token, candidate).ratio(),
                   default="")
        score = SequenceMatcher(None, token, best).ratio() if best else 0.0
        if score >= 0.78:
            suggestions.append({"observed": token, "suggestion": best, "similarity": round(score, 3)})
    return {
        "text": normalized,
        "raw_text": str(text or ""),
        "confusion_hits": hits,
        "wordlist_matches": exact,
        "wordlist_suggestions": suggestions,
        "auto_corrected": False,
    }


def calibrate_confidence(raw_score: float | None, field: str = "default") -> dict:
    """Apply isotonic points only when calibration metadata says it is trained."""
    if raw_score is None:
        return {"raw": None, "calibrated": None, "status": "unavailable"}
    raw = max(0.0, min(1.0, float(raw_score)))
    config = load_urdu_assets()["calibration"]
    points = config.get("calibration_points") or []
    if str(config.get("status", "")).casefold() != "calibrated" or not points:
        return {"raw": raw, "calibrated": raw, "status": "uncalibrated"}
    normalized_points = []
    bins = []
    for point in points:
        if isinstance(point, dict) and {"confidence_min", "confidence_max", "accuracy"} <= set(point):
            try:
                bins.append((
                    float(point["confidence_min"]), float(point["confidence_max"]),
                    float(point["accuracy"]),
                ))
            except (TypeError, ValueError):
                continue
            continue
        if isinstance(point, dict):
            x = point.get("raw", point.get("x"))
            y = point.get("calibrated", point.get("y"))
        elif isinstance(point, (list, tuple)) and len(point) >= 2:
            x, y = point[0], point[1]
        else:
            continue
        try:
            normalized_points.append((float(x), float(y)))
        except (TypeError, ValueError):
            continue
    if bins:
        raw_percent = raw * 100.0
        for low, high, accuracy in bins:
            if low <= raw_percent <= high:
                return {"raw": raw, "calibrated": max(0.0, min(1.0, accuracy)),
                        "status": "calibrated"}
        nearest = min(bins, key=lambda item: min(abs(raw_percent - item[0]),
                                                 abs(raw_percent - item[1])))
        return {"raw": raw, "calibrated": max(0.0, min(1.0, nearest[2])),
                "status": "calibrated_extrapolated"}
    normalized_points.sort()
    if not normalized_points:
        return {"raw": raw, "calibrated": raw, "status": "invalid_calibration"}
    if raw <= normalized_points[0][0]:
        value = normalized_points[0][1]
    elif raw >= normalized_points[-1][0]:
        value = normalized_points[-1][1]
    else:
        value = raw
        for (x0, y0), (x1, y1) in zip(normalized_points, normalized_points[1:], strict=False):
            if x0 <= raw <= x1:
                ratio = (raw - x0) / (x1 - x0) if x1 > x0 else 0.0
                value = y0 + ratio * (y1 - y0)
                break
    return {"raw": raw, "calibrated": max(0.0, min(1.0, value)), "status": "calibrated"}


def confidence_threshold(field: str = "default") -> float:
    thresholds = load_urdu_assets()["calibration"].get("field_thresholds", {})
    raw = re.sub(r"[^a-z0-9]+", "_", str(field or "").casefold()).strip("_")
    compact = raw.replace("_", "")
    if "accountnumber" in compact or "accountno" in compact:
        key = "account_number"
    elif "iban" in compact:
        key = "iban"
    elif "cnic" in compact or "identitynumber" in compact:
        key = "cnic"
    elif "date" in compact or compact == "dob":
        key = "date"
    elif "amount" in compact or "turnover" in compact:
        key = "amount"
    elif "name" in compact:
        key = "name"
    else:
        key = raw
    return float(thresholds.get(key, thresholds.get("default", 0.9)))
