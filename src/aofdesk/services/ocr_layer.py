"""Create an invisible OCR text layer on image-only PDF pages.

The source PDF is never modified. OCR uses the application's bundled mixed-language
engine; Latin tokens are embedded as invisible searchable text. Urdu label OCR remains
handled by the dedicated Urdu-region pipeline, which has the correct shaping/font path.
"""
from __future__ import annotations

from pathlib import Path
import os

import pymupdf


def _is_scan(page: pymupdf.Page) -> bool:
    """Detect image-dominated pages, including scans assembled from image tiles."""
    area = abs(page.rect)
    if area <= 0:
        return False
    rects = []
    for item in page.get_image_info():
        clipped = pymupdf.Rect(item["bbox"]) & page.rect
        if not clipped.is_empty and clipped.get_area() > 0:
            rects.append(clipped)
    if not rects:
        return False
    # Sample the page on a coarse grid to estimate the union, avoiding double
    # counting overlapping images and detecting multi-tile scans.
    columns = rows = 40
    covered = 0
    for row in range(rows):
        y = page.rect.y0 + (row + 0.5) * page.rect.height / rows
        for column in range(columns):
            x = page.rect.x0 + (column + 0.5) * page.rect.width / columns
            # Use inclusive scalar bounds rather than Rect.contains:
            # adjacent image tiles can share an edge, and PDF floating-point
            # rounding at that edge must not create uncovered sampling columns.
            if any(
                rect.x0 - 1e-3 <= x <= rect.x1 + 1e-3
                and rect.y0 - 1e-3 <= y <= rect.y1 + 1e-3
                for rect in rects
            ):
                covered += 1
    coverage = covered / (columns * rows)
    return coverage > 0.80 and len(page.get_text("words")) < 30


def _ocr_one(job):
    """Run primary OCR plus an independent Indra pass on every scanned page."""
    path, index, _tesseract, cancel_token = job
    from aofdesk.services.ocr import ocr_pdf_page_data

    try:
        data = ocr_pdf_page_data(
            path, index, languages="eng+urd", cancel_token=cancel_token
        )
    except InterruptedError:
        if cancel_token and cancel_token.is_cancelled():
            return index, [], {
                "page": index + 1,
                "tesseract": {"status": "cancelled"},
                "indra": {"status": "not_run", "reason": "Cancelled by user."},
            }
        raise
    if cancel_token and cancel_token.is_cancelled():
        return index, [], {
            "page": index + 1,
            "tesseract": {"status": "cancelled"},
            "indra": {"status": "not_run", "reason": "Cancelled by user."},
        }
    indra = data.get("indra_second_opinion")
    indra_enabled = os.environ.get("AOF_INDRA_SECOND_OPINION", "0").strip().casefold() not in {
        "0", "false", "no", "off",
    }
    # Low-confidence OCR already invokes Indra. Strong Tesseract output still
    # receives an independent pass so primary confidence cannot hide errors.
    if indra is None and indra_enabled and not (
        cancel_token and cancel_token.is_cancelled()
    ):
        try:
            from PIL import Image
            from aofdesk.services.indra_runtime import run_indra_second_opinion
            with pymupdf.open(path) as source_document:
                page = source_document[index]
                pixmap = page.get_pixmap(
                    matrix=pymupdf.Matrix(300 / 72, 300 / 72), alpha=False
                )
                image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
            indra = run_indra_second_opinion(image, str(data.get("text") or ""))
        except Exception as exc:
            indra = {
                "status": "error", "engine": "Indra multilingual OCR",
                "reason": f"{type(exc).__name__}: {str(exc)[:240]}",
            }
    words = []
    for box in data.get("word_boxes", []):
        x0, y0, x1, y1, word, confidence = box
        # PyMuPDF's built-in fonts cannot safely encode Urdu shaping. Keep
        # Latin/number tokens in the invisible layer; Urdu labels are separately
        # recognized by the app's Urdu OCR pipeline.
        if not word or not all(ord(char) < 256 for char in word):
            continue
        if float(confidence or 0) < 25:
            continue
        words.append((float(x0), float(y0), float(x1), float(y1), word))
    from aofdesk.services.engine_coordinator import compare_ocr_text
    primary_text = str(data.get("text") or "")
    indra_text = str((indra or {}).get("text") or "")
    page_run = {
        "page": index + 1,
        "tesseract": {
            "status": "candidate" if primary_text.strip() else "empty",
            "word_count": int(data.get("word_count") or len(words)),
            "mean_confidence": data.get("mean_word_confidence"),
            "engine": data.get("engine", "Tesseract"),
        },
        "indra": {
            "status": (indra or {}).get("status", "not_run"),
            "engine": (indra or {}).get("engine", "Indra multilingual OCR"),
            "reason": (indra or {}).get("reason", ""),
            "line_count": len((indra or {}).get("lines") or []),
            "mean_confidence_raw": (indra or {}).get("mean_confidence_raw"),
        },
    }
    if (indra or {}).get("status") == "candidate":
        page_run["comparison"] = compare_ocr_text(primary_text, indra_text)
    return index, words, page_run


def make_searchable(src: str, dst: str, tesseract: str = "tesseract",
                   progress_cb=None, cancel_token=None,
                   engine_diagnostics: dict | None = None) -> list[int]:
    """Write a searchable copy and report OCR progress; never modify the source."""
    source = Path(src).expanduser().resolve()
    destination = Path(dst).expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(source)

    with pymupdf.open(source) as document:
        scans = [i for i, page in enumerate(document) if _is_scan(page)]
        if not scans:
            return []
        for completed, index in enumerate(scans, 1):
            if cancel_token and cancel_token.is_cancelled():
                return []
            if progress_cb:
                progress_cb("full-page OCR", completed - 1, len(scans), None,
                            f"Recognizing scanned page {index + 1} ({completed} of {len(scans)})…")
            ocr_result = _ocr_one((str(source), index, tesseract, cancel_token))
            if cancel_token and cancel_token.is_cancelled():
                return []
            # Preserve compatibility with integrations/tests that provide the
            # historical two-item OCR worker result.
            if len(ocr_result) == 2:
                _, words = ocr_result
                page_run = {
                    "page": index + 1,
                    "tesseract": {"status": "candidate" if words else "empty"},
                    "indra": {"status": "not_run", "reason": "No independent-engine report was supplied."},
                }
            else:
                _, words, page_run = ocr_result
            if engine_diagnostics is not None:
                engine_diagnostics.setdefault("ocr_page_runs", []).append(page_run)
            page = document[index]
            for x0, y0, x1, y1, word in words:
                natural_width = pymupdf.get_text_length(word, fontsize=1) or 1
                font_size = min((x1 - x0) / natural_width, (y1 - y0) * 1.4)
                if font_size <= 0:
                    continue
                baseline = pymupdf.Point(x0, y1) * page.derotation_matrix
                page.insert_text(
                    baseline, word, fontsize=font_size,
                    rotate=page.rotation, render_mode=3,
                )
            if progress_cb:
                progress_cb("full-page OCR", completed, len(scans), None,
                            f"Scanned page {index + 1} recognized")
        destination.parent.mkdir(parents=True, exist_ok=True)
        document.save(destination, garbage=3, deflate=True)
    return scans
