"""Bundled, fully offline Tesseract OCR for mixed Urdu/English PDF pages."""
from pathlib import Path
from functools import lru_cache
import csv
import io
import os
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
import sys

import fitz
import pytesseract
from PIL import Image, ImageEnhance, ImageFilter, ImageOps


def bundled_tesseract() -> Path | None:
    roots = [
        Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)),
        Path(sys.executable).parent,
        Path.cwd(),
    ]
    for root in roots:
        candidate = root / "tesseract" / "tesseract.exe"
        if candidate.exists():
            pytesseract.pytesseract.tesseract_cmd = str(candidate)
            return candidate
    return None


def _postprocess_ocr_text(text: str, mean_confidence: float) -> dict:
    """Apply local Urdu normalization, dictionary diagnostics and OCR calibration."""
    from aofdesk.services.urdu_quality import postprocess_urdu_ocr, calibrate_confidence

    processed = postprocess_urdu_ocr(text)
    has_urdu = any(
        0x0600 <= ord(char) <= 0x06FF
        or 0x0750 <= ord(char) <= 0x077F
        or 0xFB50 <= ord(char) <= 0xFDFF
        or 0xFE70 <= ord(char) <= 0xFEFF
        for char in processed["text"]
    )
    calibration = (
        calibrate_confidence(float(mean_confidence or 0) / 100.0, "urdu_label")
        if has_urdu else {"calibrated": None, "status": "not_applicable"}
    )
    return {
        "text": processed["text"],
        "raw_text": processed["raw_text"],
        "confusion_hits": processed["confusion_hits"],
        "wordlist_matches": processed["wordlist_matches"],
        "wordlist_suggestions": processed["wordlist_suggestions"],
        "calibrated_confidence": (
            calibration["calibrated"] * 100
            if calibration["calibrated"] is not None else None
        ),
        "calibration_status": calibration["status"],
        "auto_corrected": False,
    }


def _ocr_quality(data: dict, language: str, psm: int) -> float:
    words = [str(word).strip() for word in data.get("text", []) if str(word).strip()]
    confidences = []
    for raw in data.get("conf", []):
        try:
            value = float(raw)
            if value >= 0:
                confidences.append(value)
        except (TypeError, ValueError):
            pass
    confidence = sum(confidences) / len(confidences) if confidences else 0.0
    text = " ".join(words)
    bad = sum(1 for ch in text if ch == "\ufffd" or "\ue000" <= ch <= "\uf8ff"
              or (ord(ch) < 32 and ch not in "\n\r\t"))
    language_bonus = 0.0
    # Script count is not a quality signal: hallucinated Urdu glyphs on an
    # English-only page must not outrank a cleaner recognition pass.
    return (confidence + min(len(words), 80) * 0.15 + language_bonus
            + (1.0 if psm == 6 else 0.0) - bad / max(1, len(text)) * 100)


def _run_tesseract_image_to_data(image: Image.Image, binary: Path,
                                     language: str, psm: int, cancel_token=None) -> dict:
    """Run Tesseract with a per-child environment; never mutate process globals."""
    tessdata = binary.parent / "tessdata"
    if not tessdata.is_dir():
        raise RuntimeError(f"Bundled Tesseract data directory is missing: {tessdata}")
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as handle:
            temporary_path = Path(handle.name)
        image.save(temporary_path, format="PNG")
        # Pass the exact bundled tessdata directory to each child process.
        # TESSDATA_PREFIX has platform/version-specific prefix semantics and
        # can make a valid adjacent tessdata folder resolve incorrectly.
        command = [
            str(binary), str(temporary_path), "stdout",
            "--tessdata-dir", str(tessdata),
            "-l", language, "--oem", "1", "--psm", str(int(psm)), "tsv",
        ]
        if cancel_token and cancel_token.is_cancelled():
            raise InterruptedError("OCR cancelled before recognition started.")
        process = subprocess.Popen(
            command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace",
        )
        while True:
            try:
                # communicate(timeout=...) drains both pipes while polling;
                # poll() alone can deadlock if full-page TSV fills stdout.
                stdout, stderr = process.communicate(timeout=0.05)
                break
            except subprocess.TimeoutExpired:
                if cancel_token and cancel_token.is_cancelled():
                    try:
                        process.terminate()
                    except ProcessLookupError:
                        pass
                    try:
                        stdout, stderr = process.communicate(timeout=1.0)
                    except subprocess.TimeoutExpired:
                        try:
                            process.kill()
                        except ProcessLookupError:
                            pass
                        stdout, stderr = process.communicate()
                    raise InterruptedError("OCR cancelled during recognition.")
        if process.returncode:
            raise pytesseract.TesseractError(
                process.returncode,
                (stderr or stdout or "Tesseract failed").strip(),
            )
        reader = csv.DictReader(io.StringIO(stdout or ""), delimiter="\\t")
        data = {key: [] for key in (
            "level", "page_num", "block_num", "par_num", "line_num",
            "word_num", "left", "top", "width", "height", "conf", "text",
        )}
        for row in reader:
            for key in data:
                data[key].append(row.get(key, ""))
        return data
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def _run_pass(image: Image.Image, binary: Path, language: str, psm: int,
              cancel_token=None) -> dict:
    return _run_tesseract_image_to_data(
        image, binary, language, psm, cancel_token=cancel_token
    )




def ocr_word_boxes_data(image: Image.Image, languages: str = "eng+urd") -> list[dict]:
    """Return normalized OCR word boxes for click-to-select PDF text assistance.

    This is an optional UI aid: failures return an empty list so manual rectangle
    selection and ordinary extraction remain available.
    """
    binary = bundled_tesseract()
    if binary is None:
        return []
    gray = ImageOps.grayscale(image)
    enhanced = ImageEnhance.Contrast(gray).enhance(1.7).filter(ImageFilter.SHARPEN)
    try:
        data = _run_pass(enhanced, binary, languages or "eng+urd", 11)
    except (pytesseract.TesseractError, RuntimeError, OSError):
        return []
    width = max(1, int(image.width))
    height = max(1, int(image.height))
    words = []
    for index, raw in enumerate(data.get("text", [])):
        word = str(raw or "").strip()
        try:
            confidence = float(data.get("conf", [])[index])
            left = int(data.get("left", [])[index])
            top = int(data.get("top", [])[index])
            box_width = int(data.get("width", [])[index])
            box_height = int(data.get("height", [])[index])
        except (IndexError, TypeError, ValueError):
            continue
        if not word or confidence < 0 or box_width <= 0 or box_height <= 0:
            continue
        x0 = min(1.0, max(0.0, left / width))
        y0 = min(1.0, max(0.0, top / height))
        x1 = min(1.0, max(0.0, (left + box_width) / width))
        y1 = min(1.0, max(0.0, (top + box_height) / height))
        if x1 > x0 and y1 > y0:
            words.append({
                "text": word, "confidence": round(confidence, 1),
                "rect": [x0, y0, x1, y1],
            })
        if len(words) >= 1500:
            break
    return words



def _indra_second_opinion_enabled() -> bool:
    """Indra is an optional, heavier second pass; never launch it implicitly."""
    return os.environ.get("AOF_INDRA_SECOND_OPINION", "0").strip().casefold() in {
        "1", "true", "yes", "on",
    }


def _thorough_ocr_enabled() -> bool:
    """Allow an explicit full OCR fallback matrix for difficult scanned pages."""
    return os.environ.get("AOF_OCR_THOROUGH", "0").strip().casefold() in {
        "1", "true", "yes", "on",
    }


def _ocr_fallback_passes(*, thorough: bool, fast: bool = False) -> tuple[tuple[str, int], ...]:
    if fast or not thorough:
        return (("eng+urd", 6), ("eng", 6), ("urd", 6))
    return (
        ("eng+urd", 6), ("eng+urd", 11),
        ("eng", 6), ("eng", 11),
        ("urd", 6), ("urd", 11),
    )

def ocr_pdf_page(path: str | Path, page_index: int, languages: str = "eng+urd") -> str:
    return ocr_pdf_page_data(path, page_index, languages)["text"]


def _ocr_pdf_page_data_uncached(path: str | Path, page_index: int,
                                languages: str = "eng+urd",
                                thorough: bool = False,
                                indra_enabled: bool | None = None,
                                cancel_token=None) -> dict:
    """Use a fast three-pass OCR path, with an explicit thorough fallback option."""
    if cancel_token and cancel_token.is_cancelled():
        raise InterruptedError("PDF OCR cancelled before page rendering.")
    binary = bundled_tesseract()
    if binary is None:
        raise RuntimeError("The bundled OCR engine is missing. Reinstall AOF Desk.")
    with fitz.open(path) as doc:
        if page_index < 0 or page_index >= len(doc):
            raise IndexError("PDF page index is out of range.")
        dpi = 360 if thorough else 300
        pix = doc[page_index].get_pixmap(matrix=fitz.Matrix(dpi / 72, dpi / 72), alpha=False)
        image = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)

    gray = ImageOps.grayscale(image)
    enhanced = ImageEnhance.Contrast(gray).enhance(1.8).filter(ImageFilter.SHARPEN)
    # Fast path: one mixed-language pass. Use the heavier fallback matrix only
    # when the first pass is empty or its average word confidence is weak.
    attempts = []
    engine_errors: list[str] = []
    primary_language = languages or "eng+urd"
    try:
        primary = _run_pass(
            enhanced, binary, primary_language, 6, cancel_token=cancel_token
        )
        attempts.append((_ocr_quality(primary, primary_language, 6), primary, primary_language))
    except pytesseract.TesseractError as exc:
        engine_errors.append(str(exc))
        primary = {}
    primary_scores = []
    for raw in primary.get("conf", []):
        try:
            score = float(raw)
            if score >= 0:
                primary_scores.append(score)
        except (TypeError, ValueError):
            pass
    primary_words = [str(word).strip() for word in primary.get("text", []) if str(word).strip()]
    if not primary_words or not primary_scores or sum(primary_scores) / len(primary_scores) < 68:
        fallback_image = ImageOps.autocontrast(enhanced)
        for lang, psm in _ocr_fallback_passes(thorough=thorough):
            if cancel_token and cancel_token.is_cancelled():
                raise InterruptedError("PDF OCR cancelled between recognition passes.")
            try:
                data = _run_pass(
                    fallback_image, binary, lang, psm, cancel_token=cancel_token
                )
                attempts.append((_ocr_quality(data, lang, psm), data, lang))
            except pytesseract.TesseractError as exc:
                engine_errors.append(str(exc))
                continue
    if not attempts:
        detail = engine_errors[-1][:1200] if engine_errors else "No OCR pass returned a result."
        raise RuntimeError(
            "Offline Urdu/English OCR could not start. Check the bundled Tesseract "
            "runtime and language files. Engine diagnostic: " + detail
        )

    attempts.sort(key=lambda item: item[0], reverse=True)
    _, data, selected_language = attempts[0]
    words, scores = [], []
    lines: dict[tuple, list[str]] = {}
    for index, (raw_word, raw_conf) in enumerate(zip(data["text"], data["conf"], strict=True)):
        word = str(raw_word).strip()
        try:
            score = float(raw_conf)
        except (TypeError, ValueError):
            continue
        if word and score >= 0:
            words.append(word)
            scores.append(score)
            key = (data["page_num"][index], data["block_num"][index],
                   data["par_num"][index], data["line_num"][index])
            lines.setdefault(key, []).append(word)
    raw_text = "\n".join(" ".join(items) for items in lines.values())
    mean_confidence = round(sum(scores) / len(scores), 1) if scores else 0.0
    processed = _postprocess_ocr_text(raw_text, mean_confidence)
    second_opinion = None
    if cancel_token and cancel_token.is_cancelled():
        raise InterruptedError("PDF OCR cancelled before second-opinion processing.")
    use_indra = _indra_second_opinion_enabled() if indra_enabled is None else indra_enabled
    if mean_confidence < 68 and use_indra:
        from aofdesk.services.indra_runtime import run_indra_second_opinion
        second_opinion = run_indra_second_opinion(enhanced, raw_text)
    return {
        **processed,
        "mean_word_confidence": mean_confidence,
        "word_count": len(words),
        "engine": f"Tesseract {selected_language} (multi-pass offline OCR)",
        "low_confidence_words": sum(1 for score in scores if score < 55),
        "indra_second_opinion": second_opinion,
    }


def _ocr_pdf_region_data_uncached(path: str | Path, page_index: int,
                                  normalized_rect: tuple[float, float, float, float],
                                  languages: str = "eng+urd",
                                  fast: bool = False,
                                  indra_enabled: bool | None = None) -> dict:
    """OCR one page region; automatic image regions use a bounded fast pass."""
    binary = bundled_tesseract()
    if binary is None:
        raise RuntimeError("The bundled OCR engine is missing. Reinstall AOF Desk.")
    x0, y0, x1, y1 = (min(1.0, max(0.0, float(value))) for value in normalized_rect)
    if x1 <= x0 or y1 <= y0:
        raise ValueError("The selected PDF region is empty.")
    with fitz.open(path) as doc:
        if page_index < 0 or page_index >= len(doc):
            raise IndexError("PDF page index is out of range.")
        page = doc[page_index]
        bounds = page.rect
        clip = fitz.Rect(bounds.x0 + x0 * bounds.width,
                         bounds.y0 + y0 * bounds.height,
                         bounds.x0 + x1 * bounds.width,
                         bounds.y0 + y1 * bounds.height)
        dpi = 300 if fast else 360
        pix = page.get_pixmap(matrix=fitz.Matrix(dpi / 72, dpi / 72),
                              clip=clip, alpha=False)
        image = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)

    gray = ImageOps.grayscale(image)
    enhanced = ImageEnhance.Contrast(gray).enhance(1.8).filter(ImageFilter.SHARPEN)
    # Fast path: one mixed-language pass. Use the heavier fallback matrix only
    # when the first pass is empty or its average word confidence is weak.
    attempts = []
    primary_language = languages or "eng+urd"
    try:
        primary = _run_pass(enhanced, binary, primary_language, 6)
        attempts.append((_ocr_quality(primary, primary_language, 6), primary, primary_language))
    except pytesseract.TesseractError:
        primary = {}
    primary_scores = []
    for raw in primary.get("conf", []):
        try:
            score = float(raw)
            if score >= 0:
                primary_scores.append(score)
        except (TypeError, ValueError):
            pass
    primary_words = [str(word).strip() for word in primary.get("text", []) if str(word).strip()]
    if not primary_words or not primary_scores or sum(primary_scores) / len(primary_scores) < 68:
        fallback_image = ImageOps.autocontrast(enhanced)
        for lang, psm in _ocr_fallback_passes(thorough=not fast, fast=fast):
            try:
                data = _run_pass(fallback_image, binary, lang, psm)
                attempts.append((_ocr_quality(data, lang, psm), data, lang))
            except pytesseract.TesseractError:
                continue
    if not attempts:
        raise RuntimeError(
            "OCR could not read the selected area. Try a larger, sharper selection or another page."
        )
    attempts.sort(key=lambda item: item[0], reverse=True)
    _, data, selected_language = attempts[0]
    words, scores = [], []
    lines: dict[tuple, list[str]] = {}
    positioned_words = []
    scale = dpi / 72
    for index, (raw_word, raw_conf) in enumerate(zip(data["text"], data["conf"], strict=True)):
        word = str(raw_word).strip()
        try:
            score = float(raw_conf)
        except (TypeError, ValueError):
            continue
        if word and score >= 0:
            words.append(word)
            scores.append(score)
            key = (data["page_num"][index], data["block_num"][index],
                   data["par_num"][index], data["line_num"][index])
            lines.setdefault(key, []).append(word)
            left = float(data.get("left", [0] * len(data["text"]))[index])
            top = float(data.get("top", [0] * len(data["text"]))[index])
            width = float(data.get("width", [0] * len(data["text"]))[index])
            height = float(data.get("height", [0] * len(data["text"]))[index])
            normalized_word = _postprocess_ocr_text(word, score)
            positioned_words.append((
                round(clip.x0 + left / scale, 2),
                round(clip.y0 + top / scale, 2),
                round(clip.x0 + (left + width) / scale, 2),
                round(clip.y0 + (top + height) / scale, 2),
                normalized_word["text"],
                round(score, 1),
            ))
    raw_text = "\n".join(" ".join(items) for items in lines.values())
    mean_confidence = round(sum(scores) / len(scores), 1) if scores else 0.0
    processed = _postprocess_ocr_text(raw_text, mean_confidence)
    second_opinion = None
    use_indra = _indra_second_opinion_enabled() if indra_enabled is None else indra_enabled
    if mean_confidence < 68 and use_indra:
        from aofdesk.services.indra_runtime import run_indra_second_opinion
        second_opinion = run_indra_second_opinion(enhanced, raw_text)
    return {
        **processed,
        "mean_word_confidence": mean_confidence,
        "word_count": len(words),
        "word_boxes": positioned_words,
        "engine": f"Tesseract {selected_language} (selected-region OCR)",
        "low_confidence_words": sum(1 for score in scores if score < 55),
        "page_index": page_index,
        "normalized_rect": [x0, y0, x1, y1],
        "indra_second_opinion": second_opinion,
        "page_size": [round(bounds.width, 2), round(bounds.height, 2)],
    }


@lru_cache(maxsize=64)
def _cached_page_ocr(path: str, mtime_ns: int, ctime_ns: int, inode: int, size: int,
                     page_index: int, languages: str, thorough: bool,
                     indra_enabled: bool, indra_model_dir: str) -> tuple:
    result = _ocr_pdf_page_data_uncached(
        path, page_index, languages, thorough, indra_enabled
    )
    return tuple(result.items())


def ocr_pdf_page_data(path: str | Path, page_index: int,
                      languages: str = "eng+urd", *, cancel_token=None) -> dict:
    """Return cached OCR for an unchanged page, or run cancellable OCR."""
    source = Path(path).expanduser().resolve()
    if cancel_token is not None:
        return _ocr_pdf_page_data_uncached(
            source, int(page_index), languages,
            _thorough_ocr_enabled(), _indra_second_opinion_enabled(),
            cancel_token=cancel_token,
        )
    stat = source.stat()
    return dict(_cached_page_ocr(
        str(source), stat.st_mtime_ns, stat.st_ctime_ns, stat.st_ino,
        stat.st_size, int(page_index), languages,
        _thorough_ocr_enabled(), _indra_second_opinion_enabled(),
        os.environ.get("AOF_INDRA_MODEL_DIR", "").strip(),
    ))


@lru_cache(maxsize=128)
def _cached_region_ocr(path: str, mtime_ns: int, ctime_ns: int, inode: int,
                       size: int, page_index: int,
                       rect: tuple[float, float, float, float], languages: str,
                       fast: bool, indra_enabled: bool,
                       indra_model_dir: str) -> tuple:
    result = _ocr_pdf_region_data_uncached(
        path, page_index, rect, languages, fast, indra_enabled
    )
    return tuple(result.items())


def ocr_pdf_region_data(path: str | Path, page_index: int,
                        normalized_rect: tuple[float, float, float, float],
                        languages: str = "eng+urd", *, fast: bool = False) -> dict:
    """Return cached OCR for an unchanged PDF region."""
    source = Path(path).expanduser().resolve()
    stat = source.stat()
    rect = tuple(round(float(value), 6) for value in normalized_rect)
    return dict(_cached_region_ocr(
        str(source), stat.st_mtime_ns, stat.st_ctime_ns, stat.st_ino,
        stat.st_size, int(page_index), rect,
        languages, fast, _indra_second_opinion_enabled(),
        os.environ.get("AOF_INDRA_MODEL_DIR", "").strip(),
    ))


def validate_bundled_ocr_assets() -> list[str]:
    """Return startup warnings for missing bundled OCR files without blocking native PDF use."""
    binary = bundled_tesseract()
    if binary is None:
        return ["Bundled Tesseract executable is missing."]
    warnings = []
    for language in ("eng", "urd"):
        model = binary.parent / "tessdata" / f"{language}.traineddata"
        if not model.is_file() or model.stat().st_size < 1024:
            warnings.append(f"The bundled {language.upper()} OCR language model is missing or incomplete.")
    return warnings


def ocr_pdf_pages_data(path: str | Path, page_indices: list[int],
                       languages: str = "eng+urd", max_workers: int = 2,
                       progress_callback=None) -> tuple[dict, dict]:
    """OCR pages concurrently and optionally report each completed page.

    The callback runs on the orchestration thread (not OCR worker threads) and
    receives (completed_count, total_count, page_index, succeeded). Callers that
    use Qt must relay progress through worker signals rather than touch widgets.
    """
    indices = list(dict.fromkeys(int(index) for index in page_indices))
    if not indices:
        return {}, {}
    workers = max(1, min(int(max_workers), 2, len(indices)))
    results, errors = {}, {}
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="aofdesk-ocr") as pool:
        futures = {
            pool.submit(ocr_pdf_page_data, path, index, languages): index
            for index in indices
        }
        completed = 0
        for future in as_completed(futures):
            index = futures[future]
            succeeded = False
            try:
                results[index] = future.result()
                succeeded = True
            except Exception as exc:
                errors[index] = str(exc)
            completed += 1
            if progress_callback is not None:
                progress_callback(completed, len(indices), index, succeeded)
    return results, errors
