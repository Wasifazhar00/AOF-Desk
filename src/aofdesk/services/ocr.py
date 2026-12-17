"""Bundled Tesseract OCR fallback for image-only PDF pages."""
from pathlib import Path
import sys
import fitz
import pytesseract
from pytesseract import Output
from PIL import Image, ImageOps, ImageEnhance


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
    return ocr_pdf_page_data(path, page_index, languages)["text"]


def ocr_pdf_page_data(path: str | Path, page_index: int,
                      languages: str = "eng+urd") -> dict:
    """Return text and word-level OCR confidence; confidence is not a correctness guarantee."""
    binary = bundled_tesseract()
    if binary is None:
        raise RuntimeError("The bundled OCR engine is missing. Reinstall AOF Desk.")
    with fitz.open(path) as doc:
        if page_index < 0 or page_index >= len(doc):
            raise IndexError("PDF page index is out of range.")
        page = doc[page_index]
        pix = page.get_pixmap(matrix=fitz.Matrix(300 / 72, 300 / 72), alpha=False)
        image = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    image = ImageOps.grayscale(image)
    image = ImageEnhance.Contrast(image).enhance(1.5)
    try:
        data = pytesseract.image_to_data(image, lang=languages,
                                         config=f'--oem 1 --psm 6 --tessdata-dir "{binary.parent / "tessdata"}"', output_type=Output.DICT)
    except pytesseract.TesseractError as exc:
        raise RuntimeError("Urdu/English OCR language data is unavailable in this installation.") from exc
    words = []
    scores = []
    lines: dict[tuple, list[str]] = {}
    for index, (word, raw) in enumerate(zip(data["text"], data["conf"])):
        word = word.strip()
        try:
            score = float(raw)
        except (TypeError, ValueError):
            continue
        if word and score >= 0:
            words.append(word)
            scores.append(score)
            key = (data["page_num"][index], data["block_num"][index],
                   data["par_num"][index], data["line_num"][index])
            lines.setdefault(key, []).append(word)
    line_text = "\n".join(" ".join(items) for items in lines.values())
    return {"text": line_text, "mean_word_confidence": (
        round(sum(scores) / len(scores), 1) if scores else 0.0),
        "word_count": len(words), "engine": "Tesseract eng+urd",
        "low_confidence_words": sum(1 for score in scores if score < 55)}
