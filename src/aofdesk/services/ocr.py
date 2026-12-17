"""Bundled Tesseract OCR fallback for image-only PDF pages."""
from pathlib import Path
import sys
import fitz
import pytesseract
from PIL import Image


def bundled_tesseract() -> Path | None:
    roots = [Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)),
             Path(sys.executable).parent, Path.cwd()]
    for root in roots:
        candidate = root / "tesseract" / "tesseract.exe"
        if candidate.exists():
            pytesseract.pytesseract.tesseract_cmd = str(candidate)
            return candidate
    return None


def ocr_pdf_page(path: str | Path, page_index: int, languages: str = "eng+urd") -> str:
    """OCR a page at 300 DPI. Requires the packaged Tesseract binary and language data."""
    binary = bundled_tesseract()
    if binary is None:
        raise RuntimeError("The bundled OCR engine is missing. Reinstall AOF Desk.")
    with fitz.open(path) as doc:
        page = doc[page_index]
        pix = page.get_pixmap(matrix=fitz.Matrix(300 / 72, 300 / 72), alpha=False)
        image = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    try:
        return pytesseract.image_to_string(image, lang=languages, config="--oem 1 --psm 6")
    except pytesseract.TesseractError as exc:
        raise RuntimeError("Urdu/English OCR language data is unavailable in this installation.") from exc
