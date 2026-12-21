"""Give scanned pages an invisible text layer so the native extractor can read them."""
from __future__ import annotations

import os
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

import pymupdf

from aofdesk.services.ocr import bundled_tesseract

_DPI = 300


def _is_scan(page) -> bool:
    area = abs(page.rect)
    return (len(page.get_text("words")) < 30 and any(
        abs(pymupdf.Rect(image["bbox"]) & page.rect) / area > 0.8
        for image in page.get_image_info()))


def _ocr_page(job) -> tuple[int, tuple, float]:
    """Return (page_index, word boxes in page points, mean confidence)."""
    path, index, tesseract = job
    with pymupdf.open(path) as document:
        png = document[index].get_pixmap(dpi=_DPI, colorspace=pymupdf.csGRAY).tobytes("png")
    env = {**os.environ, "OMP_THREAD_LIMIT": "1"}  # pages already run in parallel
    tessdata = Path(tesseract).parent / "tessdata"
    if tessdata.is_dir():
        env["TESSDATA_PREFIX"] = str(tessdata)
    # --psm 4 keeps table rows; --psm 6 dropped them on a synthetic form.
    tsv = subprocess.run(
        [tesseract, "stdin", "stdout", "-l", "eng", "--psm", "4", "--dpi", str(_DPI), "tsv"],
        input=png, capture_output=True, check=True, env=env, timeout=120,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ).stdout.decode("utf-8", errors="replace")
    words, scores = [], []
    for line in tsv.splitlines()[1:]:
        fields = line.split("\t")
        if len(fields) == 12 and fields[11].strip() and float(fields[10]) >= 0:
            x, y, width, height = (int(value) * 72 / _DPI for value in fields[6:10])
            words.append((x, y, x + width, y + height, fields[11]))
            scores.append(float(fields[10]))
    return index, tuple(words), sum(scores) / len(scores) if scores else 0.0


@lru_cache(maxsize=2)
def _ocr_scans(path: str, mtime_ns: int, size: int, tesseract: str) -> tuple:
    with pymupdf.open(path) as document:
        jobs = [(path, i, tesseract) for i, page in enumerate(document) if _is_scan(page)]
    if not jobs:
        return ()
    workers = min(len(jobs), os.cpu_count() or 2, 4)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return tuple(pool.map(_ocr_page, jobs))


def ocr_scanned_pages(path: str | Path) -> tuple:
    """OCR image-only pages once per unchanged file; () if none or no Tesseract."""
    tesseract = bundled_tesseract() or shutil.which("tesseract")
    if not tesseract:
        return ()
    source = Path(path).resolve()
    stat = source.stat()
    return _ocr_scans(str(source), stat.st_mtime_ns, stat.st_size, str(tesseract))


def write_searchable_copy(source: str | Path, target: str | Path, results: tuple) -> None:
    with pymupdf.open(source) as document:
        for index, words, _confidence in results:
            page = document[index]
            for x0, y0, x1, y1, word in words:
                natural = pymupdf.get_text_length(word, fontsize=1) or 1
                size = max(1.0, min((x1 - x0) / natural, (y1 - y0) * 1.4))
                point = pymupdf.Point(x0, y1) * page.derotation_matrix
                page.insert_text(point, word, fontsize=size,
                                 rotate=page.rotation, render_mode=3)
        document.save(target, garbage=3, deflate=True)
