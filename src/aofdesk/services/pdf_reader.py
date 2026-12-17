"""Native PDF text extraction; OCR is a fallback for image-only or garbled pages."""
from dataclasses import dataclass
from pathlib import Path
import fitz


@dataclass
class ExtractedPage:
    page_number: int
    text: str
    is_scanned: bool
    word_count: int
    ocr_confidence: float | None = None
    low_confidence_words: int = 0
    ocr_text: str = ""


def looks_garbled(text: str) -> bool:
    """Flag common broken embedded-font extraction without rejecting normal Urdu."""
    if not text.strip():
        return True
    meaningful = [char for char in text if not char.isspace()]
    if not meaningful:
        return True
    suspicious = sum(
        1 for char in meaningful
        if char == "\ufffd" or "\ue000" <= char <= "\uf8ff"
        or (ord(char) < 32 and char not in "\n\r\t")
        # This bank PDF's broken embedded Urdu font maps into Greek-looking glyphs.
        or "\u0370" <= char <= "\u03ff"
        or "\u0400" <= char <= "\u04ff"
    )
    return suspicious / len(meaningful) > 0.02


def extract_pdf(path: str | Path) -> list[ExtractedPage]:
    pages = []
    with fitz.open(path) as doc:
        for index, page in enumerate(doc):
            text = page.get_text("text", sort=True) or ""
            words = page.get_text("words")
            # Broken embedded-font text can have many apparent words but no useful glyph mapping.
            needs_ocr = len(words) < 8 or looks_garbled(text)
            pages.append(ExtractedPage(index + 1, text, needs_ocr, len(words)))
    return pages
