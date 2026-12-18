"""Urdu-only bounding-box OCR with offline LRU and SQLite persistence."""
from __future__ import annotations

from collections import OrderedDict
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import threading
import unicodedata

import fitz
from PIL import Image, ImageOps
import pytesseract
from pytesseract import Output

from aofdesk.services.ocr import bundled_tesseract

_LOCK = threading.RLock()
_CACHE = OrderedDict()
_CACHE_LIMIT = 512
_CACHE_HITS = 0
_CACHE_MISSES = 0
_CACHE_PERSISTENT_HITS = 0
_FINGERPRINT_CACHE: dict[tuple[str, int, int], str] = {}


def _cache_path() -> Path:
    root = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "AOFDesk" / "Cache"
    root.mkdir(parents=True, exist_ok=True)
    return root / "urdu_bbox_ocr.sqlite3"


def _hint_key(hint: str) -> str:
    return re.sub(r"\s+", " ", str(hint or "")).strip().casefold()


def _persistent_get(key: str):
    try:
        with sqlite3.connect(_cache_path(), timeout=2) as db:
            db.execute("CREATE TABLE IF NOT EXISTS urdu_ocr (cache_key TEXT PRIMARY KEY, payload TEXT NOT NULL)")
            row = db.execute("SELECT payload FROM urdu_ocr WHERE cache_key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else None
    except (OSError, sqlite3.Error, ValueError):
        return None


def _persistent_put(key: str, value: dict):
    try:
        with sqlite3.connect(_cache_path(), timeout=2) as db:
            db.execute("CREATE TABLE IF NOT EXISTS urdu_ocr (cache_key TEXT PRIMARY KEY, payload TEXT NOT NULL)")
            db.execute("INSERT OR REPLACE INTO urdu_ocr(cache_key,payload) VALUES(?,?)",
                       (key, json.dumps(value, ensure_ascii=False)))
    except (OSError, sqlite3.Error):
        # OCR remains functional if the optional local cache is unavailable.
        return


def _pdf_fingerprint(path: Path) -> str:
    stat = path.stat()
    cache_key = (str(path.resolve()), stat.st_size, stat.st_mtime_ns)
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


def _run_urdu(image: Image.Image, psm: int) -> dict:
    binary = bundled_tesseract()
    if binary is None:
        raise RuntimeError("Bundled Tesseract executable is missing.")
    tessdata = binary.parent / "tessdata"
    model = tessdata / "urd.traineddata"
    if not model.is_file():
        raise RuntimeError("Bundled Urdu traineddata is missing.")
    os.environ["TESSDATA_PREFIX"] = str(tessdata)
    data = pytesseract.image_to_data(
        image, lang="urd", config=f"--oem 1 --psm {psm}",
        output_type=Output.DICT,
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


def _run_best_urdu_pass(image: Image.Image) -> dict:
    """Run two independent layout passes and expose disagreements for human review."""
    results = [_run_urdu(image, 7), _run_urdu(image, 6)]
    if not any(item["text"] and item["confidence"] >= 45 for item in results):
        # PSM 13 can recover short isolated Urdu labels that PSM 6/7 discard.
        results.append(_run_urdu(image, 13))
    best = max(
        results,
        key=lambda item: (bool(item["text"]), float(item["confidence"])),
    )

    def normalized(text):
        return re.sub(r"\\s+", "", unicodedata.normalize("NFKC", str(text or ""))).casefold()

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
    return {
        **best,
        "disagreement": bool(alternates),
        "alternates": alternates,
        "pass_results": [
            {"psm": item.get("psm"), "text": item.get("text", ""),
             "confidence": item.get("confidence", 0)}
            for item in results
        ],
    }


def ocr_urdu_bbox(pdf_path: str | Path, page_index: int, bbox,
                  normalized_urdu_hint: str = "") -> dict:
    """Render and OCR one Urdu label crop only (300 DPI); never render a full page."""
    path = Path(pdf_path).expanduser().resolve()
    rect = tuple(round(float(value), 1) for value in bbox)
    if len(rect) != 4 or rect[2] <= rect[0] or rect[3] <= rect[1]:
        raise ValueError("Urdu OCR bounding box is invalid.")
    key_data = (_pdf_fingerprint(path), int(page_index), rect, _hint_key(normalized_urdu_hint))
    key = hashlib.sha256(repr(key_data).encode("utf-8")).hexdigest()
    global _CACHE_HITS, _CACHE_MISSES, _CACHE_PERSISTENT_HITS
    with _LOCK:
        if key in _CACHE:
            _CACHE_HITS += 1
            _CACHE.move_to_end(key)
            return {**_CACHE[key], "cache_hit": True}
    cached = _persistent_get(key)
    if cached is not None:
        with _LOCK:
            _CACHE_HITS += 1
            _CACHE_PERSISTENT_HITS += 1
            _CACHE[key] = cached
            _CACHE.move_to_end(key)
        return {**cached, "cache_hit": True}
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
    result = _run_best_urdu_pass(prepared)
    result["cache_hit"] = False
    with _LOCK:
        _CACHE[key] = result
        while len(_CACHE) > _CACHE_LIMIT:
            _CACHE.popitem(last=False)
    _persistent_put(key, result)
    return result


def cache_stats() -> dict:
    with _LOCK:
        total = _CACHE_HITS + _CACHE_MISSES
        return {
            "memory_entries": len(_CACHE),
            "memory_limit": _CACHE_LIMIT,
            "hits": _CACHE_HITS,
            "misses": _CACHE_MISSES,
            "persistent_hits": _CACHE_PERSISTENT_HITS,
            "hit_rate": round(_CACHE_HITS / total, 4) if total else None,
        }
