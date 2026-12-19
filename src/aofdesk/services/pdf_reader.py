"""Native PDF text and page geometry extraction; OCR is a fallback."""
from dataclasses import dataclass, field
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
    # Coordinates are in PyMuPDF page points: (x0, y0, x1, y1, text).
    word_boxes: list[tuple[float, float, float, float, str]] = field(default_factory=list)
    # Detected horizontal/vertical rules and rectangle borders.
    layout_lines: list[tuple[float, float, float, float]] = field(default_factory=list)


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
        or "\u0370" <= char <= "\u03ff"
        or "\u0400" <= char <= "\u04ff"
    )
    return suspicious / len(meaningful) > 0.02


def _page_layout(page: fitz.Page):
    """Capture text positions and drawn rules without changing the source PDF."""
    words = []
    for word in page.get_text("words", sort=True):
        x0, y0, x1, y1, text = word[:5]
        if str(text).strip():
            words.append((float(x0), float(y0), float(x1), float(y1), str(text)))

    rules = []
    for drawing in getattr(page, "get_drawings", lambda: [])():
        for item in drawing.get("items", []):
            kind = item[0]
            if kind == "l":
                start, end = item[1], item[2]
                x0, y0, x1, y1 = float(start.x), float(start.y), float(end.x), float(end.y)
                if abs(y1 - y0) <= 1.5 or abs(x1 - x0) <= 1.5:
                    rules.append((x0, y0, x1, y1))
            elif kind == "re":
                rect = item[1]
                rules.extend((
                    (float(rect.x0), float(rect.y0), float(rect.x1), float(rect.y0)),
                    (float(rect.x0), float(rect.y1), float(rect.x1), float(rect.y1)),
                    (float(rect.x0), float(rect.y0), float(rect.x0), float(rect.y1)),
                    (float(rect.x1), float(rect.y0), float(rect.x1), float(rect.y1)),
                ))
    # Remove near-identical duplicate rules from overlapping PDF drawing paths.
    unique = {}
    for line in rules:
        key = tuple(round(value, 1) for value in line)
        unique[key] = line
    return words, list(unique.values())


def extract_pdf(path: str | Path) -> list[ExtractedPage]:
    """Read native text and preserve its geometry for layout-aware field matching."""
    pages = []
    with fitz.open(path) as doc:
        for index, page in enumerate(doc):
            text = page.get_text("text", sort=True) or ""
            words, lines = _page_layout(page)
            needs_ocr = len(words) < 8 or looks_garbled(text)
            pages.append(ExtractedPage(
                index + 1, text, needs_ocr, len(words),
                word_boxes=words, layout_lines=lines,
            ))
    return pages
