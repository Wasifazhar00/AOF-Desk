"""Urdu-only bounding-box OCR with a session-only in-memory LRU cache."""
from __future__ import annotations

from collections import OrderedDict
import hashlib
import os
from pathlib import Path
import re
import threading
import unicodedata

import fitz
from PIL import Image, ImageOps

from aofdesk.services.ocr import bundled_tesseract
from aofdesk.services.urdu_quality import postprocess_urdu_ocr, calibrate_confidence

_LOCK = threading.RLock()
_CACHE = OrderedDict()
_CACHE_LIMIT = 512
_CACHE_HITS = 0
_CACHE_MISSES = 0
_FINGERPRINT_CACHE: dict[tuple[str, int, int, int, int], str] = {}


def _hint_key(hint: str) -> str:
    return re.sub(r"\s+", " ", str(hint or "")).strip().casefold()


def _pdf_fingerprint(path: Path) -> str:
    stat = path.stat()
    cache_key = (
        str(path.resolve()), stat.st_size, stat.st_mtime_ns,
        stat.st_ctime_ns, getattr(stat, "st_ino", 0),
    )
    with _LOCK:
        cached = _FINGERPRINT_CACHE.get(cache_key)
        if cached:
            return cached
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    fingerprint = digest.hexdigest()
    with _LOCK:
        _FINGERPRINT_CACHE[cache_key] = fingerprint
        while len(_FINGERPRINT_CACHE) > 32:
            _FINGERPRINT_CACHE.pop(next(iter(_FINGERPRINT_CACHE)))
    return fingerprint


def _preprocess(image: Image.Image) -> Image.Image:
    gray = ImageOps.grayscale(image)
    # Otsu threshold: choose the threshold with maximum between-class variance.
    histogram = gray.histogram()
    total = sum(histogram)
    weighted_total = sum(i * count for i, count in enumerate(histogram))
    background_weight = background_sum = best_variance = 0.0
    threshold = 127
    for level, count in enumerate(histogram):
        background_weight += count
        if not background_weight:
            continue
        foreground_weight = total - background_weight
        if not foreground_weight:
            break
        background_sum += level * count
        mean_background = background_sum / background_weight
        mean_foreground = (weighted_total - background_sum) / foreground_weight
        variance = background_weight * foreground_weight * (mean_background - mean_foreground) ** 2
        if variance > best_variance:
            best_variance, threshold = variance, level
    binary = gray.point(lambda value: 255 if value > threshold else 0)
    return binary.resize((binary.width * 2, binary.height * 2), Image.Resampling.NEAREST)


def _run_urdu(image: Image.Image, psm: int, cancel_token=None) -> dict:
    binary = bundled_tesseract()
    if binary is None:
        raise RuntimeError("Bundled Tesseract executable is missing.")
    tessdata = binary.parent / "tessdata"
    model = tessdata / "urd.traineddata"
    if not model.is_file():
        raise RuntimeError("Bundled Urdu traineddata is missing.")
    from aofdesk.services.ocr import _run_tesseract_image_to_data
    data = _run_tesseract_image_to_data(
        image, binary, "urd", psm, cancel_token=cancel_token
    )
    words, scores = [], []
    for word, raw in zip(data.get("text", []), data.get("conf", []), strict=True):
        word = str(word).strip()
        try:
            score = float(raw)
        except (TypeError, ValueError):
            continue
        if word and score >= 0:
            words.append(word)
            scores.append(score)
    return {
        "text": " ".join(words),
        "confidence": round(sum(scores) / len(scores), 1) if scores else 0.0,
        "word_confidences": scores,
        "psm": psm,
    }


def _run_best_urdu_pass(image: Image.Image, cancel_token=None) -> dict:
    """Run a primary Urdu pass and spend extra passes only on weak evidence."""
    if cancel_token and cancel_token.is_cancelled():
        raise InterruptedError("Urdu OCR cancelled before recognition started.")
    primary = _run_urdu(image, 7, cancel_token=cancel_token)
    results = [primary]
    # Most label crops are short, single-line regions. PSM 7 is the cheapest
    # appropriate first pass; PSM 6 is reserved for weak/empty recognition.
    if not primary.get("text") or float(primary.get("confidence") or 0) < 85:
        if cancel_token and cancel_token.is_cancelled():
            raise InterruptedError("Urdu OCR cancelled between recognition passes.")
        results.append(_run_urdu(image, 6, cancel_token=cancel_token))
    if not any(item.get("text") and float(item.get("confidence") or 0) >= 45
               for item in results):
        # PSM 13 can recover isolated labels that the normal layouts discard.
        if cancel_token and cancel_token.is_cancelled():
            raise InterruptedError("Urdu OCR cancelled between recognition passes.")
        results.append(_run_urdu(image, 13, cancel_token=cancel_token))
    best = max(
        results,
        key=lambda item: (bool(item["text"]), float(item["confidence"])),
    )

    def normalized(text):
        return re.sub(r"\s+", "", unicodedata.normalize("NFKC", str(text or ""))).casefold()

    unique_texts = []
    seen = set()
    for item in results:
        candidate = str(item.get("text", "")).strip()
        key = normalized(candidate)
        if candidate and key not in seen:
            seen.add(key)
            unique_texts.append(candidate)
    best_key = normalized(best.get("text", ""))
    alternates = [value for value in unique_texts if normalized(value) != best_key]
    processed = postprocess_urdu_ocr(best.get("text", ""))
    calibration = calibrate_confidence(
        float(best.get("confidence") or 0) / 100.0, "urdu_label"
    )
    return {
        **best,
        "text": processed["text"],
        "raw_text": processed["raw_text"],
        "confusion_hits": processed["confusion_hits"],
        "wordlist_matches": processed["wordlist_matches"],
        "wordlist_suggestions": processed["wordlist_suggestions"],
        "auto_corrected": False,
        "calibrated_confidence": (
            calibration["calibrated"] * 100
            if calibration["calibrated"] is not None else None
        ),
        "calibration_status": calibration["status"],
        "disagreement": bool(alternates),
        "alternates": alternates,
        "pass_results": [
            {"psm": item.get("psm"), "text": item.get("text", ""),
             "confidence": item.get("confidence", 0)}
            for item in results
        ],
    }


def ocr_urdu_bbox(pdf_path: str | Path, page_index: int, bbox,
                  normalized_urdu_hint: str = "", cancel_token=None) -> dict:
    """Render and OCR one Urdu label crop only (300 DPI); never render a full page."""
    if cancel_token and cancel_token.is_cancelled():
        raise InterruptedError("Urdu OCR cancelled before crop rendering.")
    path = Path(pdf_path).expanduser().resolve()
    rect = tuple(round(float(value), 1) for value in bbox)
    if len(rect) != 4 or rect[2] <= rect[0] or rect[3] <= rect[1]:
        raise ValueError("Urdu OCR bounding box is invalid.")
    from aofdesk.services.ocr import _indra_second_opinion_enabled
    indra_enabled = _indra_second_opinion_enabled()
    indra_model_dir = os.environ.get("AOF_INDRA_MODEL_DIR", "").strip()
    key_data = (
        _pdf_fingerprint(path), int(page_index), rect,
        _hint_key(normalized_urdu_hint), indra_enabled, indra_model_dir,
    )
    key = hashlib.sha256(repr(key_data).encode("utf-8")).hexdigest()
    global _CACHE_HITS, _CACHE_MISSES
    with _LOCK:
        if key in _CACHE:
            _CACHE_HITS += 1
            _CACHE.move_to_end(key)
            return {**_CACHE[key], "cache_hit": True}
    with _LOCK:
        _CACHE_MISSES += 1

    with fitz.open(path) as document:
        page = document[int(page_index)]
        clip = fitz.Rect(rect) & page.rect
        if clip.is_empty or clip.width <= 0 or clip.height <= 0:
            raise ValueError("Urdu OCR crop is outside the PDF page.")
        pixmap = page.get_pixmap(clip=clip, dpi=300, alpha=False)
        image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
    prepared = _preprocess(image)
    result = _run_best_urdu_pass(prepared, cancel_token=cancel_token)
    # Indra is a heavier second opinion and runs only when enabled and the
    # primary Urdu reading is weak or disagrees across layout passes.
    if (indra_enabled
            and (float(result.get("confidence") or 0) < 68 or result.get("disagreement"))):
        try:
            from aofdesk.services.indra_runtime import run_indra_second_opinion
            second = run_indra_second_opinion(prepared, str(result.get("text") or ""))
            result["indra_second_opinion"] = second
            if second.get("status") == "candidate" and second.get("text"):
                alternate = str(second["text"]).strip()
                current = str(result.get("text") or "").strip()
                if alternate and alternate != current:
                    result["disagreement"] = True
                    result["alternates"] = list(dict.fromkeys(
                        list(result.get("alternates") or []) + [alternate]
                    ))
        except Exception as exc:
            result["indra_second_opinion"] = {
                "status": "error", "reason": f"{type(exc).__name__}: {str(exc)[:200]}"
            }
    result["cache_hit"] = False
    with _LOCK:
        _CACHE[key] = result
        while len(_CACHE) > _CACHE_LIMIT:
            _CACHE.popitem(last=False)
    return result


def cache_stats() -> dict:
    with _LOCK:
        total = _CACHE_HITS + _CACHE_MISSES
        return {
            "memory_entries": len(_CACHE),
            "memory_limit": _CACHE_LIMIT,
            "hits": _CACHE_HITS,
            "misses": _CACHE_MISSES,
            "hit_rate": round(_CACHE_HITS / total, 4) if total else None,
        }
