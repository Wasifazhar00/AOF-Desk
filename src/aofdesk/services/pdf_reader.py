"""Native PDF text extraction; OCR is a fallback for image-only pages."""
from dataclasses import dataclass
from pathlib import Path
import fitz

@dataclass
class ExtractedPage:
    page_number: int
    text: str
    is_scanned: bool
    word_count: int

def extract_pdf(path: str | Path) -> list[ExtractedPage]:
    pages = []
    with fitz.open(path) as doc:
        for index, page in enumerate(doc):
            text = page.get_text("text", sort=True) or ""
            words = page.get_text("words")
            pages.append(ExtractedPage(index + 1, text, len(words) < 8, len(words)))
    return pages
