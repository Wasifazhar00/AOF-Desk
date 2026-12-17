"""Bundled, fully offline Tesseract OCR for mixed Urdu/English PDF pages."""
from pathlib import Path
import sys

import fitz
import pytesseract
from pytesseract import Output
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
    language_bonus = 5.0 if language == "eng+urd" else 0.0
    urdu_chars = sum(1 for ch in text if "\\u0600" <= ch <= "\\u06ff"
                     or "\\u0750" <= ch <= "\\u077f"
                     or "\\ufb50" <= ch <= "\\ufdff"
                     or "\\ufe70" <= ch <= "\\ufeff")
    return (confidence + min(len(words), 80) * 0.15 + language_bonus
            + min(urdu_chars, 100) * 0.5
            + (1.0 if psm == 6 else 0.0) - bad / max(1, len(text)) * 100)


def _run_pass(image: Image.Image, binary: Path, language: str, psm: int) -> dict:
    config = f'--oem 1 --psm {psm} --tessdata-dir "{binary.parent / "tessdata"}"'
    return pytesseract.image_to_data(
        image, lang=language, config=config, output_type=Output.DICT
    )


def ocr_pdf_page(path: str | Path, page_index: int, languages: str = "eng+urd") -> str:
    return ocr_pdf_page_data(path, page_index, languages)["text"]


def ocr_pdf_page_data(path: str | Path, page_index: int,
                      languages: str = "eng+urd") -> dict:
    """Try mixed, English-only and Urdu-only OCR at two page segmentation modes."""
    binary = bundled_tesseract()
    if binary is None:
        raise RuntimeError("The bundled OCR engine is missing. Reinstall AOF Desk.")
    with fitz.open(path) as doc:
        if page_index < 0 or page_index >= len(doc):
            raise IndexError("PDF page index is out of range.")
        pix = doc[page_index].get_pixmap(matrix=fitz.Matrix(360 / 72, 360 / 72), alpha=False)
        image = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)

    gray = ImageOps.grayscale(image)
    enhanced = ImageEnhance.Contrast(gray).enhance(1.8).filter(ImageFilter.SHARPEN)
    variants = [enhanced, ImageOps.autocontrast(enhanced)]
    language_passes = []
    for lang in (languages or "eng+urd", "eng+urd", "eng", "urd"):
        if lang not in language_passes:
            language_passes.append(lang)

    attempts = []
    for variant in variants:
        for lang in language_passes:
            for psm in (6, 11):
                try:
                    data = _run_pass(variant, binary, lang, psm)
                    attempts.append((_ocr_quality(data, lang, psm), data, lang))
                except pytesseract.TesseractError:
                    continue
    if not attempts:
        raise RuntimeError(
            "Offline Urdu/English OCR could not start. Reinstall AOF Desk to restore "
            "the bundled Tesseract engine and English/Urdu language files."
        )

    attempts.sort(key=lambda item: item[0], reverse=True)
    _, data, selected_language = attempts[0]
    words, scores = [], []
    lines: dict[tuple, list[str]] = {}
    for index, (raw_word, raw_conf) in enumerate(zip(data["text"], data["conf"])):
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
    return {
        "text": "\n".join(" ".join(items) for items in lines.values()),
        "mean_word_confidence": round(sum(scores) / len(scores), 1) if scores else 0.0,
        "word_count": len(words),
        "engine": f"Tesseract {selected_language} (multi-pass offline OCR)",
        "low_confidence_words": sum(1 for score in scores if score < 55),
    }
