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
    native_source: str = "Native PDF text"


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



def _docx_element_text(element) -> str:
    """Extract visible Word paragraph text while preserving tabs and line breaks."""
    word_ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    pieces = []
    for node in element.iter():
        if node.tag == word_ns + "t":
            pieces.append(node.text or "")
        elif node.tag == word_ns + "tab":
            pieces.append("\\t")
        elif node.tag in (word_ns + "br", word_ns + "cr"):
            pieces.append("\\n")
    return "".join(pieces).strip()


def _extract_docx_text(path: Path) -> str:
    """Read DOCX body paragraphs and tables directly from OOXML, offline."""
    import zipfile
    import xml.etree.ElementTree as ET

    main_ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    with zipfile.ZipFile(path, "r") as archive:
        root = ET.fromstring(archive.read("word/document.xml"))
    body = root.find(main_ns + "body")
    if body is None:
        return ""
    blocks = []
    for child in list(body):
        if child.tag == main_ns + "p":
            text = _docx_element_text(child)
            if text:
                blocks.append(text)
        elif child.tag == main_ns + "tbl":
            for row in child.findall(main_ns + "tr"):
                cells = []
                for cell in row.findall(main_ns + "tc"):
                    paragraphs = [
                        _docx_element_text(paragraph)
                        for paragraph in cell.findall(main_ns + "p")
                    ]
                    cell_text = " ".join(value for value in paragraphs if value).strip()
                    cells.append(cell_text)
                cells = [value for value in cells if value]
                if not cells:
                    continue
                if len(cells) >= 2:
                    pairs = [
                        f"{cells[index]}: {cells[index + 1]}"
                        for index in range(0, len(cells) - 1, 2)
                    ]
                    if len(cells) % 2:
                        pairs.append(cells[-1])
                    blocks.append(" | ".join(pairs))
                else:
                    blocks.append(cells[0])
    return "\\n".join(blocks)


def extract_pdf(path: str | Path) -> list[ExtractedPage]:
    """Extract PDF, DOCX, TXT, or raster-image content into a common page model.

    PDF/image geometry is retained where available. DOCX/TXT are normalized to
    one logical page and use the workbook schema's label/value matching path.
    """
    source = Path(path).expanduser().resolve()
    suffix = source.suffix.casefold()
    if suffix == ".docx":
        text = _extract_docx_text(source)
        return [ExtractedPage(
            1, text, False, len(text.split()), native_source="Native DOCX text"
        )]
    if suffix in {".txt", ".text"}:
        text = source.read_text(encoding="utf-8-sig", errors="replace")
        return [ExtractedPage(
            1, text, False, len(text.split()), native_source="Native text file"
        )]
    if suffix == ".doc":
        raise ValueError(
            "Legacy .doc files need Microsoft Word conversion. Save this document as .docx "
            "and select it again; the original file will not be changed."
        )
    pages = []
    with fitz.open(source) as doc:
        for index, page in enumerate(doc):
            text = page.get_text("text", sort=True) or ""
            words, lines = _page_layout(page)
            needs_ocr = len(words) < 8 or looks_garbled(text)
            pages.append(ExtractedPage(
                index + 1, text, needs_ocr, len(words),
                word_boxes=words, layout_lines=lines,
                native_source="Native PDF text" if suffix == ".pdf" else "Native image text",
            ))
    return pages
