"""Offline NBP table extraction primitives for digitally generated PDFs.

English text remains sourced from the PDF text layer. Urdu OCR is delegated to
an injected crop reader so this module never performs page-wide OCR.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import re
import unicodedata
from typing import Callable, Iterable

import fitz

URDU_RANGES = ((0x0600, 0x06FF), (0x0750, 0x077F), (0xFB50, 0xFDFF), (0xFE70, 0xFEFF))
INLINE_PATTERN = re.compile(r"^(?P<eng>.*?):\\s*(?P<val>.*?)\\((?P<urd>[^)]*)\\)\\s*$")


def is_urdu_char(char: str) -> bool:
    code = ord(char)
    return any(start <= code <= end for start, end in URDU_RANGES)


@dataclass(frozen=True)
class CellParts:
    english: str = ""
    urdu: str = ""
    value: str = ""
    english_bbox: tuple[float, float, float, float] | None = None
    urdu_bbox: tuple[float, float, float, float] | None = None
    value_bbox: tuple[float, float, float, float] | None = None


@dataclass(frozen=True)
class ExtractedField:
    english_label: str
    urdu_label: str
    value: str
    source_english: str
    source_urdu: str
    source_value: str
    page: int
    row_bbox: tuple[float, float, float, float]
    pairing_confidence: float

    def to_dict(self) -> dict:
        return asdict(self)


def _union(rects: Iterable[tuple[float, float, float, float]]):
    items = list(rects)
    if not items:
        return None
    return (min(r[0] for r in items), min(r[1] for r in items),
            max(r[2] for r in items), max(r[3] for r in items))


def split_cell_scripts(page: fitz.Page, bbox) -> CellParts:
    """Split a cell using raw character boxes; works when scripts touch without spaces."""
    rect = fitz.Rect(bbox)
    raw = page.get_text("rawdict", clip=rect, sort=True)
    english_chars, urdu_chars = [], []
    english_boxes, urdu_boxes = [], []
    for block in raw.get("blocks", []):
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                for char in span.get("chars", []):
                    c = char.get("c", "")
                    box = tuple(float(v) for v in char.get("bbox", ()))
                    if not c:
                        continue
                    if is_urdu_char(c):
                        urdu_chars.append(c)
                        if len(box) == 4:
                            urdu_boxes.append(box)
                    else:
                        english_chars.append(c)
                        if len(box) == 4:
                            english_boxes.append(box)
    english = unicodedata.normalize("NFKC", "".join(english_chars)).strip()
    urdu = unicodedata.normalize("NFKC", "".join(urdu_chars)).strip()
    return CellParts(english=english, urdu=urdu,
                     english_bbox=_union(english_boxes), urdu_bbox=_union(urdu_boxes))


def _cell_text(page: fitz.Page, cell) -> str:
    if not cell:
        return ""
    return re.sub(r"\\s+", " ", page.get_text("text", clip=fitz.Rect(cell), sort=True)).strip()


def _table_rows(page: fitz.Page):
    finder = getattr(page, "find_tables", None)
    if not callable(finder):
        return []
    found = finder()
    tables = getattr(found, "tables", []) or []
    output = []
    for table in tables:
        matrix = table.extract() or []
        for row_index, values in enumerate(matrix):
            row_cells = table.rows[row_index].cells if row_index < len(table.rows) else []
            normalized = []
            for index, value in enumerate(values):
                rect = row_cells[index] if index < len(row_cells) else None
                normalized.append((str(value or "").strip(), tuple(rect) if rect else None))
            output.append(normalized)
    return output


def _ocr_label(ocr_reader: Callable | None, page_number: int, bbox):
    if not ocr_reader or not bbox:
        return "", 0.0
    result = ocr_reader(page_number - 1, bbox)
    if isinstance(result, dict):
        return str(result.get("text", "")).strip(), float(result.get("confidence") or 0)
    return str(result or "").strip(), 0.0


def _parts_from_text(text: str):
    match = INLINE_PATTERN.match(text)
    if match:
        return match.group("eng").strip(), match.group("urd").strip(), match.group("val").strip(), "C"
    chars = list(text)
    urd = "".join(c for c in chars if is_urdu_char(c)).strip()
    eng = "".join(c for c in chars if not is_urdu_char(c)).strip()
    return eng, urd, "", "A"


def extract_nbp_table_fields(pdf_path: str, *, ocr_reader: Callable | None = None,
                             progress_cb: Callable | None = None,
                             cancel_token=None) -> list[dict]:
    """Extract bilingual table fields without ever OCRing an entire page.

    Progress callback receives (stage, current, total, eta_seconds, message).
    Page 3 declaration prose and header/footer rows are excluded conservatively.
    """
    results = []
    with fitz.open(pdf_path) as document:
        total_pages = len(document)
        for page_index, page in enumerate(document):
            if cancel_token and cancel_token.is_cancelled():
                break
            page_no = page_index + 1
            page_text = page.get_text("text", sort=True)
            # This domain profile excludes the known NBP declaration page and
            # known running header/footer strings; page 4 remains eligible.
            if page_no == 3 and ("declaration" in page_text.casefold()
                                 or "declare" in page_text.casefold()):
                if progress_cb:
                    progress_cb("text layer", page_no, total_pages, None,
                                f"Skipped declaration page {page_no}")
                continue
            rows = _table_rows(page)
            for row in rows:
                if cancel_token and cancel_token.is_cancelled():
                    return results
                cells = [(text, bbox) for text, bbox in row
                         if text or bbox]
                if not cells:
                    continue
                row_bbox = _union(b for _, b in cells if b)
                if not row_bbox:
                    continue
                joined = " ".join(t for t, _ in cells).casefold()
                if any(token in joined for token in
                       ("© nbp", "print date & time", "officer name", "branch manager")):
                    continue
                # Pattern C: one wide cell containing English: value (Urdu).
                if len(cells) == 1:
                    text, bbox = cells[0]
                    match = INLINE_PATTERN.match(text)
                    if match:
                        english, value, urdu = (match.group("eng").strip(),
                                                match.group("val").strip(),
                                                match.group("urd").strip())
                        if not english or english.casefold() in {"account opening form"}:
                            continue
                        results.append(ExtractedField(
                            english, urdu, value, "text", "ocr" if urdu else "none",
                            "text", page_no, row_bbox, 0.98).to_dict())
                    # Pattern D: section title only; no colon/value.
                    continue
                # Pattern A: bilingual label cell followed by a colspan value cell.
                # Pattern B: four cells, paired (0,1) and (2,3).
                pairs = []
                if len(cells) == 2:
                    pairs.append((0, 1))
                elif len(cells) >= 4:
                    pairs.extend(((0, 1), (2, 3)))
                for label_index, value_index in pairs:
                    label_text, label_bbox = cells[label_index]
                    value_text, value_bbox = cells[value_index]
                    english, urdu, inline_value, pattern = _parts_from_text(label_text)
                    if not english or not re.search(r"[A-Za-z]", english):
                        continue
                    if english.casefold().strip(" :") in {
                        "section", "account opening form", "specimen signature card"
                    }:
                        continue
                    # For concatenated label cells, use the Urdu character bbox,
                    # then OCR that crop only. Empty value cells are valid results.
                    parts = split_cell_scripts(page, label_bbox) if label_bbox else CellParts()
                    if parts.english:
                        english = parts.english
                    if parts.urdu_bbox:
                        urdu, ocr_conf = _ocr_label(ocr_reader, page_no, parts.urdu_bbox)
                    else:
                        ocr_conf = 0.0
                    value = inline_value or value_text.strip()
                    results.append(ExtractedField(
                        english.strip(" :"), urdu, value, "text",
                        "ocr" if urdu else "none", "text", page_no,
                        row_bbox, min(0.99, 0.75 + ocr_conf / 400)).to_dict())
            if progress_cb:
                progress_cb("text layer", page_no, total_pages, None,
                            f"Read page {page_no} of {total_pages}")
    return results


def extract_acroform_fields(pdf_path: str) -> list[dict]:
    """Read AcroForm widget values directly; no OCR is involved."""
    output = []
    with fitz.open(pdf_path) as document:
        for page_index, page in enumerate(document):
            for widget in page.widgets() or []:
                output.append({
                    "name": widget.field_name or "",
                    "value": widget.field_value or "",
                    "field_type": widget.field_type_string or "",
                    "page": page_index + 1,
                    "bbox": tuple(widget.rect),
                    "source_value": "acroform",
                })
    return output
