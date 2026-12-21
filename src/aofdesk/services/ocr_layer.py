"""Create an invisible OCR text layer on image-only PDF pages.

The source PDF is never modified. OCR coordinates are converted from 300-DPI
pixels to PDF points and inserted as invisible text in a temporary copy.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import subprocess

import pymupdf


def _is_scan(page: pymupdf.Page) -> bool:
    """Treat a page dominated by a raster image and lacking usable text as a scan."""
    page_area = abs(page.rect)
    if page_area <= 0:
        return False
    image_dominates_page = any(
        abs(pymupdf.Rect(item["bbox"]) & page.rect) / page_area > 0.80
        for item in page.get_image_info()
    )
    return image_dominates_page and len(page.get_text("words")) < 30


def _ocr_one(job):
    """Return (page_index, [(x0, y0, x1, y1, word)]) in PDF points."""
    path, index, tesseract = job
    with pymupdf.open(path) as document:
        pixmap = document[index].get_pixmap(
            dpi=300, colorspace=pymupdf.csGRAY, alpha=False
        )
        png = pixmap.tobytes("png")

    env = {**os.environ, "OMP_THREAD_LIMIT": "1"}
    tessdata = Path(tesseract).parent / "tessdata"
    if tessdata.is_dir():
        env["TESSDATA_PREFIX"] = str(tessdata)

    result = subprocess.run(
        [
            str(tesseract), "stdin", "stdout", "-l", "eng",
            "--psm", "4", "--dpi", "300", "tsv",
        ],
        input=png,
        capture_output=True,
        check=True,
        env=env,
        timeout=120,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    words = []
    for line in result.stdout.decode("utf-8", errors="replace").splitlines()[1:]:
        fields = line.split("\t")
        if len(fields) != 12 or not fields[11].strip():
            continue
        try:
            confidence = float(fields[10])
            x, y, width, height = (
                int(value) * 72 / 300 for value in fields[6:10]
            )
        except (TypeError, ValueError):
            continue
        if confidence < 0 or width <= 0 or height <= 0:
            continue
        words.append((x, y, x + width, y + height, fields[11]))
    return index, words


def make_searchable(src: str, dst: str, tesseract: str = "tesseract") -> list[int]:
    """Write a searchable copy with invisible OCR text on scanned pages.

    Returns zero-based page indexes that received OCR. If no pages need OCR,
    no destination file is written and an empty list is returned.
    """
    source = Path(src).expanduser().resolve()
    destination = Path(dst).expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(source)
    binary = Path(tesseract).expanduser()
    if not binary.is_file() and os.path.sep in str(tesseract):
        raise FileNotFoundError(f"Tesseract executable not found: {tesseract}")

    with pymupdf.open(source) as document:
        scans = [index for index, page in enumerate(document) if _is_scan(page)]
        if not scans:
            return []

        jobs = [(str(source), index, str(binary if binary.is_file() else tesseract))
                for index in scans]
        # Bound concurrency: Tesseract is the CPU-heavy subprocess.
        workers = min(len(jobs), max(1, min(2, os.cpu_count() or 1)))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for index, words in pool.map(_ocr_one, jobs):
                page = document[index]
                for x0, y0, x1, y1, word in words:
                    natural_width = pymupdf.get_text_length(word, fontsize=1) or 1
                    font_size = min(
                        (x1 - x0) / natural_width,
                        (y1 - y0) * 1.4,
                    )
                    if font_size <= 0:
                        continue
                    baseline = pymupdf.Point(x0, y1) * page.derotation_matrix
                    page.insert_text(
                        baseline,
                        word,
                        fontsize=font_size,
                        rotate=page.rotation,
                        render_mode=3,
                    )

        destination.parent.mkdir(parents=True, exist_ok=True)
        document.save(destination, garbage=3, deflate=True)
    return scans
