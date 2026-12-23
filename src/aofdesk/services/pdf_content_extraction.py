"""Offline PDF table extraction primitives for digitally generated PDFs.

English text remains sourced from the PDF text layer. Urdu OCR is delegated to
an injected crop reader so this module never performs page-wide OCR.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import re
import unicodedata
import time
import math
import os
from typing import Callable, Iterable

import fitz

URDU_RANGES = ((0x0600, 0x06FF), (0x0750, 0x077F), (0xFB50, 0xFDFF), (0xFE70, 0xFEFF))
INLINE_PATTERN = re.compile(r"^(?P<eng>.*?):\s*(?P<val>.*?)\((?P<urd>[^)]*)\)\s*$")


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
    english_confidence: float = 1.0
    value_confidence: float = 1.0
    urdu_confidence: float | None = None
    urdu_disagreement: bool = False
    urdu_alternates: list[str] | None = None
    source_label_bbox: tuple[float, float, float, float] | None = None
    source_value_bbox: tuple[float, float, float, float] | None = None
    urdu_ocr_diagnostics: dict | None = None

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
    english_chars, urdu_chars, raw_chars = [], [], []
    english_boxes, urdu_boxes = [], []
    for block in raw.get("blocks", []):
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                chars = span.get("chars", [])
                font_name = str(span.get("font", "")).casefold()
                span_text = "".join(item.get("c", "") for item in chars)
                # Some PDF PDFs have a broken ToUnicode map: Urdu glyphs are
                # emitted as Greek/Latin symbols even though their visual font
                # is the separate Arial Urdu run. Use that font boundary only
                # as a fallback when non-ASCII glyphs occur.
                urdu_font_run = (
                    "arial" in font_name
                    and any(ord(value) > 127 for value in span_text)
                )
                for char in chars:
                    c = char.get("c", "")
                    box = tuple(float(v) for v in char.get("bbox", ()))
                    if not c:
                        continue
                    raw_chars.append(c)
                    if is_urdu_char(c) or urdu_font_run:
                        urdu_chars.append(c)
                        if len(box) == 4:
                            urdu_boxes.append(box)
                    else:
                        english_chars.append(c)
                        if len(box) == 4:
                            english_boxes.append(box)
    english = unicodedata.normalize("NFKC", "".join(english_chars)).strip()
    urdu = unicodedata.normalize("NFKC", "".join(urdu_chars)).strip()
    value = ""
    inline = INLINE_PATTERN.match(unicodedata.normalize("NFKC", "".join(raw_chars)).strip())
    if inline:
        english = inline.group("eng").strip()
        value = inline.group("val").strip()
        urdu = urdu or inline.group("urd").strip()
    return CellParts(english=english, urdu=urdu, value=value,
                     english_bbox=_union(english_boxes), urdu_bbox=_union(urdu_boxes))


def _cell_text(page: fitz.Page, cell) -> str:
    if not cell:
        return ""
    return re.sub(r"\s+", " ", page.get_text("text", clip=fitz.Rect(cell), sort=True)).strip()


def _table_rows(page: fitz.Page, found_tables=None):
    finder = getattr(page, "find_tables", None)
    if found_tables is None:
        if not callable(finder):
            return []
        try:
            found_tables = finder()
        except Exception:
            return []
    tables = getattr(found_tables, "tables", []) or []
    output = []
    for table in tables:
        matrix = table.extract() or []
        for row_index, values in enumerate(matrix):
            row_cells = table.rows[row_index].cells if row_index < len(table.rows) else []
            normalized = []
            for index, value in enumerate(values):
                rect = row_cells[index] if index < len(row_cells) else None
                normalized_rect = tuple(round(float(v), 1) for v in rect) if rect else None
                # PyMuPDF can repeat a merged colspan rectangle for each
                # logical column. Collapse adjacent duplicates so a wide
                # value cell is treated as one spatial neighbour.
                if (normalized and normalized_rect is not None
                        and normalized[-1][1] == normalized_rect):
                    previous_text, previous_rect = normalized[-1]
                    if not previous_text and value:
                        normalized[-1] = (str(value).strip(), previous_rect)
                    continue
                normalized.append((str(value or "").strip(), normalized_rect))
            output.append(normalized)
    return output


def _needs_lynxtsr_refinement(rows: list[list[tuple]]) -> bool:
    """Identify weak native grids that justify the optional model second opinion."""
    populated = [row for row in rows if row]
    if not populated:
        return False
    multi_cell_rows = sum(1 for row in populated if len(row) >= 2)
    return multi_cell_rows == 0 or multi_cell_rows / len(populated) < 0.25


def _table_structure_metrics(rows: list[list[tuple]]) -> dict:
    populated = [row for row in rows if row]
    cells = [cell for row in populated for cell in row]
    tokens = []
    for row in populated:
        for text, _bbox in row:
            tokens.extend(re.findall(r"[\w]+", str(text or "").casefold(), re.UNICODE))
    return {
        "rows": len(populated),
        "cells": len(cells),
        "paired_row_ratio": (
            sum(1 for row in populated if len(row) >= 2) / len(populated)
            if populated else 0.0
        ),
        "tokens": tokens,
    }


def _token_coverage(reference: list[str], candidate: list[str]) -> float:
    from collections import Counter
    expected, observed = Counter(reference), Counter(candidate)
    total = sum(expected.values())
    return (
        sum((expected & observed).values()) / total
        if total else 0.0
    )


def _lynxtsr_table_rows(
    page: fitz.Page, diagnostics: dict | None = None, found_tables=None
):
    """Structure-only second opinion for every native table.

    The main pipeline compares its layout with PyMuPDF and accepts it only when
    it preserves native words and improves pairable row structure. Set AOF_LYNXTSR_ENABLED=0 to disable refinement;
    AOF_LYNXTSR_WEIGHTS can override the bundled model directory. Any issue
    returns the already extracted native rows or established geometry fallback.
    """
    if os.environ.get("AOF_LYNXTSR_ENABLED", "0").strip().lower() in {"0", "false", "no", "off"}:
        if diagnostics is not None:
            diagnostics["lynxtsr_status"] = "disabled"
        return None
    from aofdesk.services.lynxtsr_runtime import default_weights_dir
    weights_dir = os.environ.get("AOF_LYNXTSR_WEIGHTS", "").strip() or str(default_weights_dir())
    if int(getattr(page, "rotation", 0) or 0) % 360:
        if diagnostics is not None:
            diagnostics["lynxtsr_status"] = "fallback"
            diagnostics["lynxtsr_reason"] = "rotated pages use the established extractor"
        return None
    finder = getattr(page, "find_tables", None)
    if found_tables is None:
        if not callable(finder):
            return None
        try:
            found_tables = finder()
        except Exception as exc:
            if diagnostics is not None:
                diagnostics["lynxtsr_status"] = "fallback"
                diagnostics["lynxtsr_reason"] = f"{type(exc).__name__}: {str(exc)[:240]}"
            return None
    try:
        tables = getattr(found_tables, "tables", []) or []
        if not tables:
            return None
        from PIL import Image
        from aofdesk.services.lynxtsr_runtime import recognize_table_grid
        from aofdesk.services.lynxtsr_adapter import to_aof_rows

        extracted = []
        model_hashes = set()
        for table in tables:
            bounds = getattr(table, "bbox", None)
            if not bounds or len(bounds) != 4:
                raise ValueError("table detector returned no usable crop bounds")
            crop = fitz.Rect(bounds) & page.rect
            if crop.is_empty or crop.width <= 1 or crop.height <= 1:
                raise ValueError("table crop is empty")
            pixmap = page.get_pixmap(
                matrix=fitz.Matrix(2, 2), clip=crop, alpha=False
            )
            if pixmap.width <= 1 or pixmap.height <= 1:
                raise ValueError("rendered table crop is empty")
            image = Image.frombytes(
                "RGB", (pixmap.width, pixmap.height), pixmap.samples
            )
            native_words = page.get_text("words", clip=crop, sort=True) or []
            grid = recognize_table_grid(
                image,
                native_words,
                crop_size=(pixmap.width, pixmap.height),
                pdf_crop_bbox=tuple(crop),
                weights_dir=weights_dir,
            )
            table_rows = to_aof_rows(grid)
            if not table_rows or not any(text for row in table_rows for text, _ in row):
                raise ValueError("table grid did not assign any native PDF words")
            extracted.extend(table_rows)
            if getattr(grid, "model_sha256", ""):
                model_hashes.add(grid.model_sha256)
        if not extracted:
            raise ValueError("no usable table rows were produced")
        if diagnostics is not None:
            diagnostics["lynxtsr_status"] = "used"
            diagnostics["lynxtsr_tables"] = len(tables)
            diagnostics["lynxtsr_rows"] = len(extracted)
            diagnostics["lynxtsr_model_sha256"] = sorted(model_hashes)
        return extracted
    except Exception as exc:
        # Fail closed: never let an optional model failure hide the legacy
        # table, geometry, or inline extraction paths.
        if diagnostics is not None:
            diagnostics["lynxtsr_status"] = "fallback"
            diagnostics["lynxtsr_reason"] = (
                f"{type(exc).__name__}: {str(exc)[:240]}"
            )
        return None


def _rows_from_word_boxes(words: list[tuple]) -> list[list[tuple[str, tuple]]]:
    """Cluster positioned words using page-adaptive overlap and spacing thresholds."""
    heights = sorted(
        max(1.0, float(word[3]) - float(word[1]))
        for word in words if len(word) >= 5
    )
    if heights:
        median_height = heights[len(heights) // 2]
        deviations = sorted(abs(value - median_height) for value in heights)
        height_mad = deviations[len(deviations) // 2]
        variation = min(1.0, height_mad / max(1.0, median_height))
    else:
        variation = 0.0
    overlap_threshold = max(0.30, min(0.46, 0.38 - 0.08 * variation))
    center_tolerance_factor = max(0.62, min(0.70, 0.62 + 0.08 * variation))
    visual_rows: list[list[tuple]] = []
    for word in sorted(words, key=lambda item: ((item[1] + item[3]) / 2, item[0])):
        _x0, y0, _x1, y1, _text = word[:5]
        height = max(1.0, float(y1) - float(y0))
        # A tall glyph can overlap two neighboring baselines. Choose the
        # row with the strongest normalized vertical overlap rather than the
        # first row that happens to pass the threshold.
        candidates = []
        for row_index, row in enumerate(visual_rows):
            best_overlap = 0.0
            best_center_delta = float("inf")
            best_center_tolerance = 0.0
            for item in row:
                item_height = max(1.0, float(item[3]) - float(item[1]))
                overlap = max(
                    0.0,
                    min(float(y1), float(item[3])) - max(float(y0), float(item[1])),
                )
                ratio = overlap / min(height, item_height)
                center_delta = abs(
                    (float(y0) + float(y1)) / 2
                    - (float(item[1]) + float(item[3])) / 2
                )
                if ratio > best_overlap:
                    best_overlap = ratio
                    best_center_delta = center_delta
                    # A tall glyph may legitimately span a neighboring
                    # baseline; use the larger glyph height for its tolerance.
                    best_center_tolerance = max(height, item_height) * center_tolerance_factor
            if best_overlap >= overlap_threshold and best_center_delta <= max(
                3.0, best_center_tolerance
            ):
                candidates.append((best_overlap, -best_center_delta, row_index))
        target = (
            visual_rows[max(candidates)[2]] if candidates else None
        )
        if target is None:
            visual_rows.append([word])
        else:
            target.append(word)

    output = []
    for row in visual_rows:
        row.sort(key=lambda item: item[0])
        heights = [max(1.0, float(item[3]) - float(item[1])) for item in row]
        median_height = sorted(heights)[len(heights) // 2]
        gap_limit = max(16.0, median_height * 1.8)
        # Adapt the word-to-cell boundary to the page's own typography. On
        # rows with enough words, ordinary within-label gaps form a baseline;
        # unusually large gaps then separate adjacent label/value cells even
        # when the PDF uses compact spacing below the old 16pt floor.
        horizontal_gaps = [
            max(0.0, float(row[index][0]) - float(row[index - 1][2]))
            for index in range(1, len(row))
        ]
        positive_gaps = sorted(gap for gap in horizontal_gaps if gap > 0)
        if len(positive_gaps) >= 3:
            middle = len(positive_gaps) // 2
            typical_gap = (
                positive_gaps[middle] if len(positive_gaps) % 2
                else (positive_gaps[middle - 1] + positive_gaps[middle]) / 2
            )
            deviations = sorted(abs(gap - typical_gap) for gap in positive_gaps)
            mad = deviations[len(deviations) // 2]
            adaptive_limit = max(8.0, typical_gap * 3.0, typical_gap + 3.0 * mad)
            # Compact AOF rows often have two clear gap populations: small
            # intra-label word spaces and larger label/value boundaries. A
            # median-only threshold merges both when the boundary gaps are
            # the majority. Split at the largest statistically meaningful gap.
            splits = [
                (positive_gaps[index], positive_gaps[index + 1])
                for index in range(len(positive_gaps) - 1)
            ]
            if splits:
                lower, upper = max(splits, key=lambda pair: pair[1] - pair[0])
                if upper - lower >= max(2.0, lower * 0.75) and upper >= lower * 2.0:
                    adaptive_limit = min(adaptive_limit, (lower + upper) / 2)
            gap_limit = min(gap_limit, adaptive_limit)
        groups: list[list[tuple]] = []
        for word in row:
            if not groups or float(word[0]) - float(groups[-1][-1][2]) > gap_limit:
                groups.append([word])
            else:
                groups[-1].append(word)
        # Preserve every spatial group. Pairing decides which groups form
        # label/value candidates; merging extra groups here can concatenate a
        # third field into the second value and silently lose its label.
        cells = []
        for group in groups:
            group.sort(key=lambda item: item[0])
            bbox = (
                min(float(item[0]) for item in group),
                min(float(item[1]) for item in group),
                max(float(item[2]) for item in group),
                max(float(item[3]) for item in group),
            )
            cells.append((" ".join(str(item[4]) for item in group).strip(), bbox))
        if cells:
            output.append(cells)
    return output


def _geometry_table_rows(page: fitz.Page) -> list[list[tuple[str, tuple]]]:
    """Borderless-table fallback using native PDF word coordinates."""
    words = page.get_text("words", sort=True) or []
    usable = [tuple(word[:5]) for word in words if len(word) >= 5 and str(word[4]).strip()]
    return _rows_from_word_boxes(usable)


def _pairing_confidence(label_bbox, value_bbox, row_bbox, *, inline=False,
                        intervening_bboxes=()) -> float:
    """Estimate label/value pairing quality from alignment and spatial proximity."""
    if not label_bbox or not row_bbox:
        return 0.0
    lx0, ly0, lx1, ly1 = map(float, label_bbox)
    label_height = max(1.0, ly1 - ly0)
    if inline:
        row_height = max(1.0, float(row_bbox[3]) - float(row_bbox[1]))
        vertical_alignment = max(            0.0, 1.0 - abs((ly0 + ly1) / 2 - (row_bbox[1] + row_bbox[3]) / 2)
            / (row_height * 0.8)
        )
        line_compactness = min(1.0, label_height / max(1.0, row_height))
        return round(max(0.0, min(1.0, 0.7 * vertical_alignment + 0.3 * line_compactness)), 3)
    if not value_bbox:
        row_height = max(1.0, float(row_bbox[3]) - float(row_bbox[1]))
        row_center = (float(row_bbox[1]) + float(row_bbox[3])) / 2
        label_center = (ly0 + ly1) / 2
        alignment = max(0.0, 1.0 - abs(label_center - row_center) / row_height)
        occupancy = min(1.0, label_height / row_height)
        return round(max(0.0, min(1.0, 0.65 * alignment + 0.35 * occupancy)), 3)
    vx0, vy0, vx1, vy1 = map(float, value_bbox)
    value_height = max(1.0, vy1 - vy0)
    center_delta = abs((ly0 + ly1) / 2 - (vy0 + vy1) / 2)
    vertical_alignment = max(0.0, 1.0 - center_delta / (max(label_height, value_height) * 1.25))
    gap = vx0 - lx1
    normalized_gap = max(0.0, gap) / max(label_height, value_height)
    gap_quality = math.exp(-abs(math.log((normalized_gap + 0.08) / 1.25)))
    has_intervening_block = any(
        float(other[0]) < vx0 and float(other[2]) > lx1
        and min(float(other[3]), vy1) - max(float(other[1]), ly0)
        >= min(label_height, value_height) * 0.45
        for other in intervening_bboxes if other and len(other) == 4
    )
    intervening_quality = 0.25 if has_intervening_block else 1.0
    if gap > max(label_height, value_height) * 4:
        intervening_quality *= 0.75
    score = 0.45 * vertical_alignment + 0.35 * gap_quality + 0.20 * intervening_quality
    if gap < -max(label_height, value_height) * 0.25:
        score *= 0.7
    return round(max(0.0, min(1.0, score)), 3)


def _inline_rows_from_page(page: fitz.Page, page_dict: dict, existing_rows: list) -> list:
    """Find wide single-cell Pattern C/D lines missed by grid table detection."""
    existing = {" ".join(text for text, _ in row).strip()
                for row in existing_rows}
    discovered = []
    for block in page_dict.get("blocks", []):
        for line in block.get("lines", []):
            spans = line.get("spans", [])
            text = "".join(span.get("text", "") for span in spans).strip()
            if not text or text in existing:
                continue
            is_inline = INLINE_PATTERN.match(text) is not None
            is_section = re.match(r"^[A-Z0-9 /&-]{3,}\s*\([^)]*\)\s*$", text) is not None
            if not (is_inline or is_section):
                continue
            bbox = tuple(float(value) for value in line.get("bbox", ()))
            if len(bbox) != 4:
                bbox = None
            if bbox:
                discovered.append([(text, bbox)])
                existing.add(text)
    return discovered


def _image_region_ocr_rows(
    pdf_path: str, page_index: int, page: fitz.Page, page_dict: dict,
    diagnostics: dict | None = None, *,
    image_xref_counts: dict[int, int] | None = None,
    seen_image_xrefs: set[int] | None = None,
):
    """OCR only embedded image regions on otherwise text-bearing pages."""
    from aofdesk.services.ocr import ocr_pdf_region_data

    page_area = max(1.0, float(page.rect.width) * float(page.rect.height))
    for block in page_dict.get("blocks", []):
        if block.get("type") != 1:
            continue
        bbox = block.get("bbox")
        if not bbox or len(bbox) != 4:
            continue
        rect = fitz.Rect(bbox) & page.rect
        area_ratio = (rect.width * rect.height) / page_area
        # A near-full-page image belongs to the scanned-page workflow, not
        # this mixed-page fallback. Tiny logos and signatures are not tables.
        if area_ratio < 0.003 or area_ratio > 0.82:
            continue
        xref = int(block.get("xref") or 0)
        repeat_count = (image_xref_counts or {}).get(xref, 1) if xref else 1
        if xref and repeat_count >= 3 and area_ratio < 0.05:
            if diagnostics is not None:
                diagnostics.setdefault("repeated_image_regions_skipped", []).append({
                    "page": page_index + 1, "xref": xref, "reason": "small_repeated_image",
                })
            continue
        if xref and seen_image_xrefs is not None:
            if xref in seen_image_xrefs:
                if diagnostics is not None:
                    diagnostics.setdefault("repeated_image_regions_skipped", []).append({
                        "page": page_index + 1, "xref": xref, "reason": "already_processed",
                    })
                continue
            seen_image_xrefs.add(xref)
        normalized = (
            rect.x0 / page.rect.width, rect.y0 / page.rect.height,
            rect.x1 / page.rect.width, rect.y1 / page.rect.height,
        )
        try:
            result = ocr_pdf_region_data(
                pdf_path, page_index, normalized, fast=True
            )
        except Exception as exc:
            if diagnostics is not None:
                diagnostics.setdefault("region_ocr_warnings", []).append({
                    "page": page_index + 1, "bbox": tuple(bbox), "error": str(exc),
                })
            continue
        rows = _rows_from_word_boxes(result.get("word_boxes") or [])
        confidence = float(result.get("mean_word_confidence") or 0) / 100.0
        if diagnostics is not None:
            diagnostics.setdefault("image_regions", []).append({
                "page": page_index + 1, "bbox": tuple(round(float(v), 2) for v in bbox),
                "word_count": int(result.get("word_count") or 0),
                "row_count": len(rows), "mean_word_confidence": round(confidence * 100, 1),
            })
        if rows:
            yield rows, confidence, {
                "raw_text": result.get("raw_text"),
                "confusion_hits": result.get("confusion_hits") or [],
                "wordlist_matches": result.get("wordlist_matches") or [],
                "wordlist_suggestions": result.get("wordlist_suggestions") or [],
                "calibrated_confidence": result.get("calibrated_confidence"),
                "calibration_status": result.get("calibration_status"),
                "auto_corrected": False,
            }


def _ocr_label(ocr_reader: Callable | None, page_number: int, bbox, hint: str = ""):
    if not ocr_reader or not bbox:
        return "", 0.0, False, [], {}
    result = ocr_reader(page_number - 1, bbox, hint)
    if isinstance(result, dict):
        return (
            str(result.get("text", "")).strip(),
            float(result.get("confidence") or 0),
            bool(result.get("disagreement", False)),
            list(result.get("alternates") or []),
            {key: result.get(key) for key in (
                "raw_text", "confusion_hits", "wordlist_matches",
                "wordlist_suggestions", "calibrated_confidence",
                "calibration_status", "auto_corrected", "indra_second_opinion"
            )},
        )
    return str(result or "").strip(), 0.0, False, [], {}


def _parts_from_text(text: str):
    match = INLINE_PATTERN.match(text)
    if match:
        return match.group("eng").strip(), match.group("urd").strip(), match.group("val").strip(), "C"
    chars = list(text)
    urd = "".join(c for c in chars if is_urdu_char(c)).strip()
    eng = "".join(c for c in chars if not is_urdu_char(c)).strip()
    return eng, urd, "", "A"


def _cached_cell_parts(page: fitz.Page, bbox, parts_cache: dict | None = None) -> CellParts:
    key = tuple(round(float(value), 1) for value in bbox) if bbox else None
    if parts_cache is not None and key in parts_cache:
        return parts_cache[key]
    parts = split_cell_scripts(page, bbox) if page is not None and bbox else CellParts()
    if parts_cache is not None and key is not None:
        parts_cache[key] = parts
    return parts


def _needs_urdu_ocr(parts: CellParts, ocr_reader: Callable | None) -> bool:
    """Run a cached Urdu crop pass for every label with a usable Urdu region.

    OCR is a second opinion, not an authority over readable native text. The
    pairing layer preserves native Urdu when it is valid and records OCR
    disagreement for review. This deliberately favours completeness over the
    old speed-first skip of clean-looking Urdu glyph runs.
    """
    return bool(ocr_reader and parts.urdu_bbox)



def _is_section_header_row(cells: list[tuple[str, tuple | None]]) -> bool:
    """Recognize full-width D/D' section headings without treating them as fields."""
    visible = [str(text or "").strip() for text, _bbox in cells]
    nonempty = [value for value in visible if value]
    if not nonempty or len(nonempty) > 1:
        return False
    heading = nonempty[0]
    if re.match(
        r"^(?:[A-Z]\.\s*)?[A-Za-z][A-Za-z0-9 /&(),.'-]{2,}\b"
        r"(?:\s+information)?\s+section\s*$",
        heading, re.I,
    ):
        return True
    # Do not classify arbitrary uppercase labels such as "CIF NO" as
    # section headings. The fallback is restricted to known standalone AOF
    # section titles; unknown uppercase text remains eligible as a field.
    known_headings = {
        "customer information", "account information", "customer details",
        "account details", "next of kin", "specimen signature card",
        "terms and conditions", "declaration", "undertaking",
        "branch use", "for office use", "fatca", "fatca information",
        "crs", "annexure kyc", "tax residency", "beneficial owner",
        "source of funds",
    }
    heading_key = re.sub(r"\\s+", " ", heading.casefold()).strip(" :-")
    return len(cells) > 1 and heading_key in known_headings


def _urdu_only_subrow_aliases(cells: list[tuple[str, tuple | None]]) -> dict[int, str]:
    """Return Urdu-only label aliases keyed by the preceding row's label slot."""
    visible = [(str(text or "").strip(), bbox) for text, bbox in cells]
    if len(visible) not in (2, 4):
        return {}
    label_slots = (0,) if len(visible) == 2 else (0, 2)
    value_slots = (1,) if len(visible) == 2 else (1, 3)
    if any(visible[index][0] for index in value_slots):
        return {}
    aliases = {}
    for index in label_slots:
        label = visible[index][0]
        if not label or re.search(r"[A-Za-z]", label):
            return {}
        if not any(is_urdu_char(char) for char in label):
            return {}
        aliases[index] = label
    return aliases


def pair_table_row(page: fitz.Page, page_number: int, cells: list[tuple[str, tuple | None]],
                   row_bbox, *, ocr_reader: Callable | None = None,
                   parts_cache: dict | None = None, source: str = "text",
                   source_confidence: float = 1.0,
                   ocr_diagnostics: dict | None = None) -> list[dict]:
    """Pair one detected row using PDF Patterns A-F; retain blank value cells."""
    cells = [(str(text or "").strip(), bbox) for text, bbox in cells if text or bbox]
    if not cells or not row_bbox:
        return []
    # Suppress only standalone page furniture. These phrases can be valid
    # field labels or values (for example, Occupation = Branch Manager).
    nonempty = [text.strip().casefold() for text, _ in cells if text.strip()]
    furniture = {"© pdf", "print date & time", "officer name", "branch manager"}
    if len(nonempty) == 1 and nonempty[0] in furniture:
        return []
    if _is_section_header_row(cells):
        return []

    def inline_colon_result(text: str, bbox):
        # Some PDF versions print a bilingual label followed by its value
        # inside one merged cell, e.g. Urdu + "Account Opening Date: 09-12-2026".
        # The regular Pattern C parser expects Urdu after the value, so parse
        # the English font run as a conservative fallback.
        parts = _cached_cell_parts(page, bbox, parts_cache)
        english_text = parts.english or "".join(
            char for char in text if not is_urdu_char(char)
        ).strip()
        # Urdu is sometimes wrapped in parentheses whose glyphs are mapped
        # to the English font run; after script separation this leaves "()".
        english_text = re.sub(r"^\s*(?:\(\s*\)\s*)+", "", english_text).strip()
        match = re.match(
            r"^\s*(?P<eng>[A-Za-z][A-Za-z0-9 /().,'&-]{1,78}?)"
            r"\s*[:：]\s*(?P<val>.+?)\s*$",
            english_text,
        )
        if not match:
            return None
        english = match.group("eng").strip()
        value = match.group("val").strip()
        # Urdu parentheses may remain as empty punctuation after separating
        # the English and Urdu font runs. They are not part of the field value.
        value = re.sub(r"\s*\(\s*\)\s*$", "", value).strip()
        if not english or not value:
            return None
        urdu = parts.urdu
        source_urdu = (
            source if source != "text" and urdu else ("text" if urdu else "none")
        )
        return [ExtractedField(
            english, urdu, value, source, source_urdu, source,
            page_number, row_bbox,
            _pairing_confidence(bbox, bbox, row_bbox, inline=True),
            english_confidence=source_confidence,
            value_confidence=source_confidence,
            source_label_bbox=parts.english_bbox or bbox,
            source_value_bbox=parts.english_bbox or bbox,
            urdu_ocr_diagnostics=dict(ocr_diagnostics or {}),
        ).to_dict()]

    # Handle both a single merged cell and a table row whose trailing
    # logical cells are empty because the PDF renderer exposed a colspan.
    if cells and cells[0][0] and (
        len(cells) == 1 or not any(text for text, _bbox in cells[1:])
    ) and not INLINE_PATTERN.match(cells[0][0]):
        inline = inline_colon_result(cells[0][0], cells[0][1])
        if inline:
            return inline

    if len(cells) == 1:
        text, _bbox = cells[0]
        match = INLINE_PATTERN.match(text)
        if match:
            english, value, urdu = (
                match.group("eng").strip(), match.group("val").strip(),
                match.group("urd").strip(),
            )
        elif source == "ocr":
            simple = re.match(
                r"^\s*(?P<eng>[A-Za-z][A-Za-z0-9 /().,'-]{1,65}?)\s*[:：]\s*(?P<val>.*?)\s*$",
                text,
            )
            if not simple:
                return []
            english, value, urdu = simple.group("eng").strip(), simple.group("val").strip(), ""
        else:
            return []  # Pattern D / section heading, not a field.
        if not english or english.casefold() in {"account opening form"}:
            return []
        parts = _cached_cell_parts(page, _bbox, parts_cache)
        ocr_conf = 0.0
        urdu_disagreement = False
        urdu_alternates = []
        urdu_diagnostics = dict(ocr_diagnostics or {})
        source_urdu = source if source != "text" and urdu else ("text" if urdu else "none")
        if _needs_urdu_ocr(parts, ocr_reader):
            ocr_text, ocr_conf, ocr_disagreement, ocr_alternates, urdu_diagnostics = _ocr_label(
                ocr_reader, page_number, parts.urdu_bbox, parts.urdu
            )
            native_valid = any(is_urdu_char(char) for char in str(urdu or ""))
            if ocr_text and native_valid:
                def normalize(value):
                    return re.sub(
                        r"\s+", "", unicodedata.normalize("NFKC", str(value or ""))
                    )
                if normalize(ocr_text) != normalize(urdu):
                    urdu_disagreement = True
                    urdu_alternates = list(dict.fromkeys(
                        list(ocr_alternates or []) + [ocr_text]
                    ))
                source_urdu = "text+ocr"
            elif ocr_text:
                urdu = ocr_text
                urdu_disagreement = bool(ocr_disagreement)
                urdu_alternates = list(ocr_alternates or [])
                source_urdu = "ocr"
            else:
                source_urdu = source if source != "text" and urdu else ("text" if urdu else "none")
        return [ExtractedField(
            english, urdu, value, source, source_urdu, source,
            page_number, row_bbox,
            _pairing_confidence(_bbox, _bbox, row_bbox, inline=True),
            urdu_confidence=(
                source_confidence * 100 if source == "ocr" and source_urdu == "ocr"
                else ocr_conf if source_urdu == "ocr" else None
            ),
            urdu_disagreement=urdu_disagreement, urdu_alternates=urdu_alternates,
            source_label_bbox=parts.english_bbox or _bbox,
            source_value_bbox=_bbox,
            urdu_ocr_diagnostics=urdu_diagnostics,
            english_confidence=source_confidence,
            value_confidence=source_confidence,
        ).to_dict()]
    # PDF pages can place several label/value pairs on one visual row.
    # Keep the left-to-right pairing model but do not discard groups after
    # the second pair. An unmatched final label remains a blank candidate.
    pairs = [
        (index, index + 1 if index + 1 < len(cells) else None)
        for index in range(0, len(cells), 2)
    ]
    output = []
    for label_index, value_index in pairs:
        label_text, label_bbox = cells[label_index]
        value_text = cells[value_index][0] if value_index is not None else ""
        if not label_text:
            continue
        parts = _cached_cell_parts(page, label_bbox, parts_cache)
        english = parts.english or "".join(c for c in label_text if not is_urdu_char(c)).strip()
        urdu = parts.urdu or "".join(c for c in label_text if is_urdu_char(c)).strip()
        if not english and not urdu:
            continue
        if english and not re.search(r"[A-Za-z]", english):
            english = ""
        if english.casefold().strip(" :") in {
            "section", "account opening form", "specimen signature card"
        }:
            continue
        ocr_conf = 0.0
        urdu_disagreement = False
        urdu_alternates = []
        urdu_diagnostics = {}
        source_urdu = source if source != "text" and urdu else ("text" if urdu else "none")
        # Verify every Urdu label crop. Native text remains primary when valid;
        # OCR fills missing glyphs and exposes disagreement as review evidence.
        if _needs_urdu_ocr(parts, ocr_reader):
            ocr_text, ocr_conf, ocr_disagreement, ocr_alternates, urdu_diagnostics = _ocr_label(
                ocr_reader, page_number, parts.urdu_bbox, parts.urdu
            )
            native_valid = any(is_urdu_char(char) for char in str(urdu or ""))
            if ocr_text and native_valid:
                def normalize(value):
                    return re.sub(
                        r"\s+", "", unicodedata.normalize("NFKC", str(value or ""))
                    )
                if normalize(ocr_text) != normalize(urdu):
                    urdu_disagreement = True
                    urdu_alternates = list(dict.fromkeys(
                        list(ocr_alternates or []) + [ocr_text]
                    ))
                source_urdu = "text+ocr"
            elif ocr_text:
                urdu = ocr_text
                urdu_disagreement = bool(ocr_disagreement)
                urdu_alternates = list(ocr_alternates or [])
                source_urdu = "ocr"
            else:
                source_urdu = source if source != "text" and urdu else ("text" if urdu else "none")
        value_bbox = cells[value_index][1] if value_index is not None else None
        vertical_pair_warning = False
        if label_bbox and value_bbox:
            label_height = max(1.0, float(label_bbox[3]) - float(label_bbox[1]))
            value_height = max(1.0, float(value_bbox[3]) - float(value_bbox[1]))
            label_center = (float(label_bbox[1]) + float(label_bbox[3])) / 2
            value_center = (float(value_bbox[1]) + float(value_bbox[3])) / 2
            vertical_pair_warning = abs(label_center - value_center) > max(label_height, value_height) * 0.45
        output.append(ExtractedField(
            english.strip(" :"), urdu, value_text.strip(), source,
            source_urdu, source, page_number, row_bbox,
            _pairing_confidence(
                label_bbox, value_bbox, row_bbox,
                intervening_bboxes=[
                    bbox for index, (_text, bbox) in enumerate(cells)
                    if index not in (label_index, value_index) and bbox
                ],
            ),
            urdu_confidence=ocr_conf if source_urdu == "ocr" else None,
            urdu_disagreement=urdu_disagreement, urdu_alternates=urdu_alternates,
            source_label_bbox=parts.english_bbox or label_bbox,
            source_value_bbox=value_bbox,
            urdu_ocr_diagnostics=urdu_diagnostics,
            english_confidence=source_confidence,
            value_confidence=source_confidence,
        ).to_dict())
        if vertical_pair_warning:
            output[-1]["pairing_warning"] = (
                "Possible vertically stacked or non-alternating label/value layout; "
                "verify this pairing before approval."
            )
            output[-1]["needs_review"] = True
    return output


def _page_text_dict_without_image_payload(page: fitz.Page) -> dict:
    """Return text spans plus image rectangles, without copying image bytes."""
    page_dict = page.get_text(
        "dict", flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES
    )
    try:
        # BLOCKS output carries only image metadata even when the image flag is
        # enabled. Map each rectangle to its reusable PDF image xref so repeated
        # logos and watermarks are not OCRed on every page.
        image_refs = {}
        for image_info in page.get_images(full=True):
            xref = int(image_info[0])
            if not xref:
                continue
            for rect in page.get_image_rects(xref):
                key = tuple(round(float(value), 1) for value in rect)
                image_refs[key] = xref
        blocks = page.get_text(
            "blocks", flags=fitz.TEXTFLAGS_BLOCKS | fitz.TEXT_PRESERVE_IMAGES
        ) or []
        for block in blocks:
            if len(block) >= 7 and int(block[6]) == 1:
                bbox = tuple(float(value) for value in block[:4])
                image_block = {"type": 1, "bbox": bbox, "lines": []}
                xref = image_refs.get(tuple(round(value, 1) for value in bbox))
                if xref:
                    image_block["xref"] = xref
                page_dict.setdefault("blocks", []).append(image_block)
    except Exception:
        # Text extraction remains useful even if optional image metadata fails.
        pass
    return page_dict


def extract_pdf_table_fields(pdf_path: str, *, ocr_reader: Callable | None = None,
                             ocr_urdu_labels: bool = False,
                             progress_cb: Callable | None = None,
                             cancel_token=None, diagnostics: dict | None = None,
                             skip_pages: set[int] | None = None) -> list[dict]:
    """Extract bilingual table fields without ever OCRing an entire page.

    Progress callback receives (stage, current, total, eta_seconds, message).
    Page-role routing is supplied by the AOF pipeline; page indices are never hard-coded.
    """
    # English label/value extraction is native-PDF based. Urdu OCR is an
    # optional verification pass, not a prerequisite for mapping English
    # workbook fields. Running two or three Tesseract passes for every Urdu
    # label made an otherwise text-based PDF unnecessarily slow.
    if ocr_reader is None and ocr_urdu_labels:
        from aofdesk.services.urdu_bbox_ocr import ocr_urdu_bbox

        def ocr_reader(page_index, bbox, hint=""):
            return ocr_urdu_bbox(
                pdf_path, page_index, bbox, normalized_urdu_hint=hint,
                cancel_token=cancel_token,
            )
    results = []
    skip_pages = {int(value) for value in (skip_pages or set())}
    with fitz.open(pdf_path) as document:
        from collections import Counter

        total_pages = len(document)
        image_xref_counts = Counter()
        for image_page in document:
            image_xref_counts.update({
                int(info[0]) for info in image_page.get_images(full=True) if info[0]
            })
        seen_image_xrefs: set[int] = set()
        for page_index, page in enumerate(document):
            if cancel_token and cancel_token.is_cancelled():
                break
            page_no = page_index + 1
            page_started = time.perf_counter()
            if progress_cb:
                progress_cb("table layout", page_no, total_pages, None,
                            f"Analyzing table layout and text on page {page_no} of {total_pages}…")
            page_field_start = len(results)
            if page_no in skip_pages:
                # Do not parse or render excluded pages merely to populate
                # diagnostic block counts; page-role routing already decided
                # they contain no fields for this extraction pass.
                if diagnostics is not None:
                    diagnostics.setdefault("pages", []).append({
                        "page": page_no, "provenance": "text_layer",
                        "native_text_blocks": 0,
                        "fields": 0, "urdu_ocr_fields": 0,
                        "excluded": "AOF page-role routing",
                    })
                if progress_cb:
                    progress_cb("text layer", page_no, total_pages, None,
                                f"Skipped page {page_no} by AOF page-role routing")
                continue
            # Avoid embedding image bytes in the detailed text dictionary.
            # Text blocks and their coordinates are sufficient for pairing.
            page_dict = _page_text_dict_without_image_payload(page)
            table_finder = getattr(page, "find_tables", None)
            try:
                found_tables = table_finder() if callable(table_finder) else []
                if found_tables is None:
                    found_tables = []
            except Exception as exc:
                found_tables = []
                if diagnostics is not None:
                    diagnostics.setdefault("table_detection_warnings", []).append({
                        "page": page_no, "error": f"{type(exc).__name__}: {str(exc)[:240]}",
                    })
            rows = _table_rows(page, found_tables=found_tables)
            if rows:
                page_table_engine = "pymupdf_find_tables"
                native_metrics = _table_structure_metrics(rows)
                # Run the optional model only when the native grid is weak.
                # This keeps strong digital forms fast even when LynxTSR is enabled.
                if _needs_lynxtsr_refinement(rows):
                    model_rows = _lynxtsr_table_rows(
                        page, diagnostics, found_tables=found_tables
                    )
                    if model_rows:
                        model_metrics = _table_structure_metrics(model_rows)
                        coverage = _token_coverage(
                            native_metrics["tokens"], model_metrics["tokens"]
                        )
                        native_score = (
                            native_metrics["paired_row_ratio"]
                            + min(4, native_metrics["cells"] / max(1, native_metrics["rows"])) * 0.025
                        )
                        model_score = (
                            model_metrics["paired_row_ratio"]
                            + min(4, model_metrics["cells"] / max(1, model_metrics["rows"])) * 0.025
                        )
                        contains_inline_fields = any(
                            INLINE_PATTERN.match(str(text or ""))
                            for row in rows for text, _bbox in row
                        )
                        accepted = (
                            coverage >= 0.98
                            and model_score > native_score + 0.005
                            and not contains_inline_fields
                        )
                        if accepted:
                            rows = model_rows
                            page_table_engine = "lynxtsr_structure_native_text"
                        if diagnostics is not None:
                            diagnostics.setdefault("lynxtsr_comparisons", []).append({
                                "page": page_no,
                                "native_rows": native_metrics["rows"],
                                "model_rows": model_metrics["rows"],
                                "native_paired_row_ratio": round(native_metrics["paired_row_ratio"], 4),
                                "model_paired_row_ratio": round(model_metrics["paired_row_ratio"], 4),
                                "native_token_coverage": round(coverage, 4),
                                "model_accepted": accepted,
                            })
                    elif diagnostics is not None and "lynxtsr_status" not in diagnostics:
                        diagnostics["lynxtsr_status"] = "attempted_fallback_to_native"
                elif diagnostics is not None:
                    diagnostics.setdefault("lynxtsr_skipped_strong_grid_pages", []).append(page_no)
                    diagnostics.setdefault("lynxtsr_status", "skipped_strong_native_grid")
            else:
                rows = _geometry_table_rows(page)
                page_table_engine = "geometry_fallback" if rows else "native_inline_blocks"
                if diagnostics is not None:
                    diagnostics.setdefault("lynxtsr_status", "not_applicable_no_native_table")
                if diagnostics is not None:
                    diagnostics.setdefault("geometry_fallback_pages", []).append({
                        "page": page_no, "rows": len(rows),
                        "native_word_count": len(page.get_text("words", sort=True) or []),
                    })
            structured_row_count = len(rows)
            rows.extend(_inline_rows_from_page(page, page_dict, rows))
            # Cache per-cell character geometry. The old implementation split
            # every label cell once to count Urdu OCR work and then split it a
            # second time during pairing.
            parts_cache: dict = {}
            ocr_total = 0
            ocr_candidate_count = 0
            if ocr_reader is not None:
                for candidate_row in rows:
                    candidate_cells = [(text, bbox) for text, bbox in candidate_row if text or bbox]
                    if len(candidate_cells) >= 2:
                        # Every alternating pair starts with a label, including
                        # third/fourth/etc. pairs in wide PDF rows.
                        label_indexes = list(range(0, len(candidate_cells), 2))
                    elif len(candidate_cells) == 1 and INLINE_PATTERN.match(candidate_cells[0][0]):
                        label_indexes = [0]
                    else:
                        label_indexes = []
                    for label_index in label_indexes:
                        label_text, label_bbox = candidate_cells[label_index]
                        if not label_text or not label_bbox:
                            continue
                        if re.match(r"^(?:CUSTOMER INFORMATION|ACCOUNT INFORMATION|"
                                    r"ACCOUNTHOLDER DECLARATION|SPECIMEN SIGNATURE CARD)",
                                    label_text, re.I):
                            continue
                        ocr_candidate_count += 1
                        if _needs_urdu_ocr(_cached_cell_parts(page, label_bbox, parts_cache), ocr_reader):
                            ocr_total += 1
            ocr_done = 0
            ocr_disabled = False
            ocr_failed = False

            def page_ocr_reader(page_index, bbox, hint="", _ocr_total=ocr_total, _page_no=page_no):
                nonlocal ocr_done, ocr_disabled, ocr_failed
                if ocr_disabled:
                    return {"text": "", "confidence": 0, "disagreement": False}
                try:
                    result = ocr_reader(page_index, bbox, hint)
                except Exception as exc:
                    if cancel_token and cancel_token.is_cancelled():
                        return {"text": "", "confidence": 0, "disagreement": False}
                    # Native text extraction must remain usable when a
                    # portable OCR runtime/model is missing or damaged.
                    ocr_disabled = True
                    ocr_failed = True
                    if diagnostics is not None:
                        diagnostics["urdu_ocr_warning"] = str(exc)
                    return {"text": "", "confidence": 0, "disagreement": False}
                ocr_done += 1
                if progress_cb:
                    progress_cb(
                        "Urdu OCR", ocr_done, _ocr_total, None,
                        f"Urdu OCR: label {ocr_done} of {_ocr_total} on page {_page_no}",
                    )
                return result

            previous_row_fields: list[dict] = []
            for row_index, row in enumerate(rows, start=1):
                if cancel_token and cancel_token.is_cancelled():
                    return results
                cells = [(text, bbox) for text, bbox in row if text or bbox]
                if not cells:
                    previous_row_fields = []
                    continue
                row_bbox = _union(b for _, b in cells if b)
                if not row_bbox:
                    previous_row_fields = []
                    continue
                if row_bbox[1] < 24 or row_bbox[3] > page.rect.height - 24:
                    previous_row_fields = []
                    continue
                aliases = _urdu_only_subrow_aliases(cells)
                if aliases and previous_row_fields:
                    # Pattern E is a continuation row: Urdu aliases map by
                    # corresponding label slot, never by fuzzy text/order.
                    for slot, alias in aliases.items():
                        field_index = 0 if slot == 0 else 1
                        if field_index < len(previous_row_fields):
                            target = previous_row_fields[field_index]
                            if not target.get("urdu_label"):
                                target["urdu_label"] = alias
                                target["source_urdu"] = "text"
                            else:
                                alternates = list(target.get("urdu_alternates") or [])
                                if alias not in alternates and alias != target["urdu_label"]:
                                    alternates.append(alias)
                                target["urdu_alternates"] = alternates
                    previous_row_fields = []
                    if progress_cb:
                        progress_cb("pairing", row_index, len(rows), None,
                                    f"Attached Urdu aliases from row {row_index} on page {page_no}")
                    continue
                if _is_section_header_row(cells):
                    previous_row_fields = []
                    if progress_cb:
                        progress_cb("pairing", row_index, len(rows), None,
                                    f"Recognized section heading on page {page_no}")
                    continue
                paired = pair_table_row(
                    page, page_no, cells, row_bbox,
                    ocr_reader=page_ocr_reader if ocr_reader is not None else None,
                    parts_cache=parts_cache,
                )
                row_table_engine = (
                    page_table_engine if row_index <= structured_row_count
                    else "native_inline_blocks"
                )
                for field in paired:
                    field["layout_engine"] = "pymupdf_native_text"
                    field["table_engine"] = row_table_engine
                    field["pairing_engine"] = "aof_row_pairing"
                    field["stage_provenance"] = {
                        "native_text": "pymupdf",
                        "layout": "pymupdf_native_blocks",
                        "table_structure": row_table_engine,
                        "pairing": "aof_row_pairing",
                        "urdu_recognition": (
                            "tesseract_urdu_bbox" if field.get("source_urdu") == "ocr"
                            else "native_text" if field.get("urdu_label") else "not_used"
                        ),
                        "second_opinion": "not_run",
                    }
                results.extend(paired)
                previous_row_fields = paired
                if progress_cb:
                    progress_cb("pairing", row_index, len(rows), None,
                                f"Pairing row {row_index} of {len(rows)} on page {page_no}")
            # Mixed pages may contain a rasterized form block beside a
            # searchable text layer. OCR each partial image block only.
            for region_rows, region_confidence, region_ocr_diagnostics in _image_region_ocr_rows(
                pdf_path, page_index, page, page_dict, diagnostics,
                image_xref_counts=image_xref_counts,
                seen_image_xrefs=seen_image_xrefs,
            ):
                for region_row in region_rows:
                    if cancel_token and cancel_token.is_cancelled():
                        return results
                    region_bbox = _union(bbox for _, bbox in region_row if bbox)
                    if not region_bbox:
                        continue
                    region_fields = pair_table_row(
                        None, page_no, region_row, region_bbox,
                        source="ocr", source_confidence=region_confidence,
                        ocr_diagnostics=region_ocr_diagnostics,
                    )
                    for field in region_fields:
                        field["layout_engine"] = "tesseract_image_region"
                        field["table_engine"] = "tesseract_word_boxes"
                        field["pairing_engine"] = "aof_row_pairing"
                        field["stage_provenance"] = {
                            "native_text": "unavailable_image_region",
                            "layout": "tesseract_image_region",
                            "table_structure": "tesseract_word_boxes",
                            "pairing": "aof_row_pairing",
                            "urdu_recognition": "tesseract_image_region",
                            "second_opinion": "not_run",
                        }
                    results.extend(region_fields)
            page_fields = results[page_field_start:]
            # Prefer native text when OCR finds the same label/value pair.
            deduplicated = []
            seen_page_fields = set()
            for item in page_fields:
                # Identical values may legitimately occur for different
                # holders or repeated rows. Deduplicate only records from the
                # same physical row, not merely matching label/value strings.
                bbox = item.get("row_bbox") or ()
                row_position = (
                    round((float(bbox[1]) + float(bbox[3])) / 2, 1),
                    round((float(bbox[0]) + float(bbox[2])) / 2, 1),
                ) if len(bbox) >= 4 else None
                key = (
                    re.sub(r"[^a-z0-9]+", "", str(item.get("english_label", "")).casefold()),
                    re.sub(r"\s+", " ", str(item.get("value", "")).casefold()).strip(),
                    row_position,
                )
                if key in seen_page_fields:
                    continue
                seen_page_fields.add(key)
                deduplicated.append(item)
            results[page_field_start:] = deduplicated
            page_fields = results[page_field_start:]
            used_urdu_ocr = any(item["source_urdu"] == "ocr" for item in page_fields)
            if diagnostics is not None:
                diagnostics.setdefault("urdu_ocr_pages", []).append({
                    "page": page_no,
                    "eligible_label_slots": ocr_candidate_count,
                    "planned_retries": ocr_total,
                    "attempted_retries": ocr_done,
                    "clean_native_skips": max(0, ocr_candidate_count - ocr_total),
                    "runtime_failed": ocr_failed,
                })
                diagnostics.setdefault("pages", []).append({
                    "page": page_no,
                    "provenance": "mixed" if used_urdu_ocr else "text_layer",
                    "native_text_blocks": len(page_dict.get("blocks", [])),
                    "fields": len(page_fields),
                    "urdu_ocr_fields": sum(item["source_urdu"] == "ocr" for item in page_fields),
                    "duration_seconds": round(time.perf_counter() - page_started, 4),
                })
            if progress_cb:
                progress_cb("text layer", page_no, total_pages, None,
                            f"Read page {page_no} of {total_pages}")
    if diagnostics is not None:
        scores = [float(item.get("pairing_confidence") or 0) for item in results]
        diagnostics["stage_provenance_counts"] = {
            stage: {
                engine: sum(
                    1 for item in results
                    if (item.get("stage_provenance") or {}).get(stage) == engine
                )
                for engine in sorted({
                    str((item.get("stage_provenance") or {}).get(stage))
                    for item in results
                    if (item.get("stage_provenance") or {}).get(stage)
                })
            }
            for stage in ("native_text", "layout", "table_structure", "pairing",
                          "urdu_recognition", "second_opinion")
        }
        diagnostics["pairing_confidence"] = {
            "count": len(scores),
            "minimum": min(scores) if scores else None,
            "mean": round(sum(scores) / len(scores), 4) if scores else None,
            "maximum": max(scores) if scores else None,
        }
    return results


def _semantic_label_error(item: dict, extracted: dict) -> str:
    """Reject cross-field matches where a generic/incorrect label is unsafe."""
    from aofdesk.services.learning import normalize_label

    target = normalize_label(item.get("field", ""))
    source = normalize_label(extracted.get("english_label", ""))
    if not target or not source:
        return "The source label is missing."

    if "iban" in target and "iban" not in source:
        return "IBAN fields require an explicit IBAN label."
    if ("cnic" in target or "national identity" in target) and not any(
        token in target for token in ("name", "issue date", "expiry date", "date")
    ):
        if not any(token in source for token in ("cnic", "identity", "national identity")):
            return "CNIC fields require a CNIC/identity-number label."
    if "account number" in target or "account no" in target:
        if "iban" in source:
            return "An IBAN label cannot populate an account-number field."
    if "relationship" in target or target == "relation":
        if not any(token in source for token in ("relationship", "relation", "relative", "next of kin")):
            return "A contact/person-name label cannot populate a relationship field."
    # The operator explicitly approved using the expected monthly
    # debit/credit amount as the workbook's practical turnover proxy.
    if target.startswith("address line 2") and source in ("present address", "permanent address"):
        return (
            "A complete present/permanent address cannot be copied into the "
            "separate address-line-2 field; use a separately labelled city/tehsil value."
        )
    if "contact" in target and "other" in target:
        if not any(token in source for token in ("other", "alternate", "secondary", "additional")):
            return "An alternate-contact field requires an explicit other/alternate contact label."
    if "debit card" in target or "card name" in target or "name on card" in target:
        if "card" not in source:
            return "A debit-card name requires a card-specific PDF label."
    return ""


def _semantic_value_error(item: dict, value: str) -> str:
    """Reject values whose shape contradicts the destination's banking field."""
    from aofdesk.services.learning import normalize_label

    target = normalize_label(item.get("field", ""))
    kind = normalize_label(item.get("value_type", ""))
    text = str(value or "").strip()
    compact = re.sub(r"[^A-Z0-9]", "", text.upper())
    digits = re.sub(r"\D", "", text)
    is_iban = bool(re.fullmatch(r"PK[A-Z0-9]{22}", compact))
    is_cnic = bool(re.fullmatch(r"\d{5}-?\d{7}-?\d", text))
    cnic_target = (
        ("cnic" in target or "national identity" in target)
        and not any(token in target for token in ("name", "issue date", "expiry date"))
    ) or kind == "cnic"
    iban_target = "iban" in target or kind == "iban"
    phone_target = any(token in target for token in ("mobile number", "phone number", "contact number", "telephone")) or kind in ("phone", "mobile")
    name_target = "name" in target and not any(
        token in target for token in ("business nature", "nature of business")
    )

    if iban_target and not is_iban:
        return "The extracted value is not a valid Pakistan IBAN format."
    if cnic_target and not is_cnic:
        return "The extracted value is not a 13-digit CNIC."
    if phone_target and not (10 <= len(digits) <= 13):
        return "The extracted value does not look like a phone number."
    if ("account number" in target or "account no" in target) and is_iban:
        return "The extracted value is an IBAN, not an account number."
    if name_target and (is_iban or is_cnic or len(digits) >= 8):
        return "An identifier/number cannot be accepted as a person's name."
    return ""




def _schema_label_tokens(value: str) -> list[str]:
    """Tokenize English and Urdu labels without dropping Arabic-script words."""
    normalized = unicodedata.normalize("NFKC", str(value or "")).casefold()
    return re.findall(
        r"[a-z0-9]+|[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]+",
        normalized,
    )


def extract_schema_guided_text_fields(
    pdf_path: str,
    schema: list[dict],
    label_catalog: dict | None = None,
    learning_store=None,
    form: str = "*",
    skip_pages: set[int] | None = None,
) -> list[dict]:
    """Recover labelled values directly from positioned PDF words.

    This is an independent recovery pass for forms where visual table grouping
    merges a value with the next label. It uses only local PDF text and geometry;
    no customer data leaves the machine and no whole-page OCR is required.
    """
    catalog = label_catalog or {}
    alias_map: dict[tuple[str, ...], tuple[str, bool]] = {}
    for item in schema:
        target = str(item.get("target_cell", "")).strip().upper()
        field_name = str(item.get("field", "")).strip()
        pdf_label = str(item.get("pdf_label", "")).strip()
        # Branch headers have a dedicated parser that safely splits code/name.
        if pdf_label.casefold() == "branch":
            continue
        choices = [pdf_label, field_name]
        field_key = re.sub(r"[^a-z0-9]+", "", field_name.casefold())
        value_type = re.sub(r"[^a-z0-9]+", "", str(item.get("value_type", "")).casefold())
        if field_key.startswith("addressline1") or value_type == "addr1":
            choices.extend([
                "Present Address", "Permanent Address", "Current Address",
                "Residential Address",
            ])
        if field_key.startswith("addressline2") or value_type == "addr2":
            choices.extend(["City", "Tehsil", "City / Tehsil"])
        for label in tuple(choices):
            choices.extend(catalog.get(label, []))
        if learning_store:
            for rule in learning_store.rules:
                if (rule.get("enabled", True)
                        and str(rule.get("target_cell", "")).strip().upper() == target
                        and rule.get("form", "*") in ("*", form)):
                    choices.extend([
                        str(rule.get("alias") or ""),
                        str(rule.get("urdu_alias") or ""),
                    ])
        for alias in choices:
            parts = tuple(_schema_label_tokens(alias))
            has_urdu = any(is_urdu_char(char) for char in alias)
            if len(parts) >= 2 or has_urdu or (
                len(parts) == 1 and parts[0] in {
                    "city", "iban", "cnic", "gender", "email", "mobile",
                    "currency", "nationality", "religion", "occupation",
                    "department", "designation", "country", "relationship",
                }
            ):
                alias_map[parts] = (alias, True)

    # These labels are useful row boundaries even when the workbook does not
    # send them to Data. Without them, neighbouring columns get glued together.
    boundary_labels = (
        "Place of Birth", "Nationality", "Marital Status", "Residence Status",
        "Religion", "Gender", "Primary ID Document Type", "Country of Issue",
        "Designation", "No. of years in Employment", "IBAN", "Currency",
        "Referral Type", "Account Operation Mode", "Mode of Transactions",
        "Zakat Exempted", "Zakat Exemption Type", "Purpose of Account",
        "Estimated Annual Income", "Beneficial Ownership",
        "Expected Monthly Credit Amount", "Expected Monthly Credit",
        "Expected No Of Debit Transactions",
        "Expected No of Credit Transactions", "Next of Kin Name", "Next of Kin CNIC",
        "Next of Kin Contact No", "Next of Kin Relationship", "Consumer Segment",
        "City", "Tehsil", "Permanent Address", "Present Address",
        "Paste passport size picture in", "case Account of Personal Withdrawal",
        "case of Personal Withdrawal", "CNIC", "Branch", "Date",
        "Monthly Income", "Employer Group", "Employer Sub-Group",
        "Employer Country", "Relationship", "Name on Debit Card", "Country",
    )
    for label in boundary_labels:
        parts = tuple(_schema_label_tokens(label))
        if len(parts) >= 1 and parts not in alias_map:
            alias_map[parts] = (label, False)

    aliases = [
        (list(parts), label, is_target)
        for parts, (label, is_target) in alias_map.items()
    ]
    aliases.sort(key=lambda entry: (-len(entry[0]), -sum(map(len, entry[0]))))
    if not aliases:
        return []

    # Longest phrases win when labels share a prefix (e.g. CNIC / CNIC Issue Date).
    aliases.sort(key=lambda entry: (-len(entry[0]), -sum(map(len, entry[0]))))
    skipped = {int(value) for value in (skip_pages or set())}
    recovered: list[dict] = []

    with fitz.open(pdf_path) as document:
        for page_index, page in enumerate(document):
            page_number = page_index + 1
            if page_number in skipped:
                continue
            words = [
                tuple(word[:5]) for word in (page.get_text("words", sort=True) or [])
                if len(word) >= 5 and str(word[4]).strip()
            ]
            if not words:
                continue

            # Words are sorted by vertical center, so the closest preceding
            # baseline is always the last row. Keep running row statistics
            # instead of rescanning and sorting every earlier row for each word.
            # This changes row clustering from quadratic/cubic repeated work to
            # a single linear pass over the page's words.
            visual_rows: list[list[tuple]] = []
            row_centers: list[float] = []
            row_heights: list[float] = []
            row_counts: list[int] = []
            ordered_words = sorted(
                words, key=lambda value: ((value[1] + value[3]) / 2, value[0])
            )
            page_heights = sorted(
                max(1.0, float(word[3]) - float(word[1])) for word in ordered_words
            )
            median_page_height = page_heights[len(page_heights) // 2]
            page_height_mad = sorted(
                abs(value - median_page_height) for value in page_heights
            )[len(page_heights) // 2]
            page_height_variation = min(
                1.0, page_height_mad / max(1.0, median_page_height)
            )
            row_center_factor = max(0.50, min(0.68, 0.55 + 0.13 * page_height_variation))
            for word in ordered_words:
                height = max(1.0, float(word[3]) - float(word[1]))
                center = (float(word[1]) + float(word[3])) / 2
                if visual_rows and abs(center - row_centers[-1]) <= max(
                    3.0, min(height, row_heights[-1]) * row_center_factor
                ):
                    row = visual_rows[-1]
                    count = row_counts[-1]
                    row_centers[-1] += (center - row_centers[-1]) / (count + 1)
                    row_heights[-1] += (height - row_heights[-1]) / (count + 1)
                    row_counts[-1] = count + 1
                    row.append(word)
                else:
                    visual_rows.append([word])
                    row_centers.append(center)
                    row_heights.append(height)
                    row_counts.append(1)

            for row in visual_rows:
                row.sort(key=lambda value: value[0])
                flat_tokens: list[str] = []
                token_word_indexes: list[int] = []
                for word_index, word in enumerate(row):
                    parts = _schema_label_tokens(str(word[4]))
                    for part in parts:
                        flat_tokens.append(part)
                        token_word_indexes.append(word_index)
                if not flat_tokens:
                    continue

                matches: list[tuple[int, int, str, list[str], bool]] = []
                for alias_tokens, alias_text, is_target in aliases:
                    width = len(alias_tokens)
                    for start in range(0, len(flat_tokens) - width + 1):
                        if flat_tokens[start:start + width] == alias_tokens:
                            end = start + width
                            # Ignore an alias embedded inside a longer matched label.
                            if any(
                                other_start <= start and other_end >= end
                                and (other_start < start or other_end > end)
                                for other_start, other_end, _name, _parts, _target in matches
                            ):
                                continue
                            matches.append((start, end, alias_text, alias_tokens, is_target))
                if not matches:
                    continue
                matches.sort(key=lambda value: (value[0], -(value[1] - value[0])))

                # Collapse same-start prefix collisions to the longest label.
                selected_matches = []
                for match in matches:
                    if selected_matches and selected_matches[-1][0] == match[0]:
                        if match[1] > selected_matches[-1][1]:
                            selected_matches[-1] = match
                        elif match[1] == selected_matches[-1][1] and match[4]:
                            selected_matches[-1] = match
                    else:
                        selected_matches.append(match)

                for match_index, (start, end, alias_text, _alias_tokens, is_target) in enumerate(selected_matches):
                    if not is_target:
                        continue
                    label_first = token_word_indexes[start]
                    label_last = token_word_indexes[end - 1]
                    next_label_word = (
                        token_word_indexes[selected_matches[match_index + 1][0]]
                        if match_index + 1 < len(selected_matches) else len(row)
                    )
                    value_words = row[label_last + 1:next_label_word]
                    # A same-line value must be to the right of the label. Avoid
                    # treating trailing punctuation or Urdu fragments as a value.
                    value_words = [
                        word for word in value_words
                        if float(word[0]) >= float(row[label_last][2]) - 1.0
                        and re.search(r"[A-Za-z0-9]", str(word[4]))
                    ]
                    cleaned_value_words = []
                    for word in value_words:
                        cleaned = re.sub(
                            r"[\u0600-\u06ff\u0750-\u077f\ufb50-\ufdff\ufe70-\ufeff]",
                            "", str(word[4]),
                        ).strip(" ()")
                        if re.search(r"[A-Za-z0-9]", cleaned):
                            cleaned_value_words.append((word, cleaned))
                    if not cleaned_value_words:
                        continue
                    value_words = [word for word, _cleaned in cleaned_value_words]
                    value = " ".join(cleaned for _word, cleaned in cleaned_value_words).strip(" :.-")
                    if not value:
                        continue
                    label_words = row[label_first:label_last + 1]
                    label_bbox = (
                        min(float(word[0]) for word in label_words),
                        min(float(word[1]) for word in label_words),
                        max(float(word[2]) for word in label_words),
                        max(float(word[3]) for word in label_words),
                    )
                    value_bbox = (
                        min(float(word[0]) for word in value_words),
                        min(float(word[1]) for word in value_words),
                        max(float(word[2]) for word in value_words),
                        max(float(word[3]) for word in value_words),
                    )
                    row_bbox = (
                        min(label_bbox[0], value_bbox[0]),
                        min(label_bbox[1], value_bbox[1]),
                        max(label_bbox[2], value_bbox[2]),
                        max(label_bbox[3], value_bbox[3]),
                    )
                    alias_is_urdu = any(is_urdu_char(char) for char in alias_text)
                    recovered.append({
                        "english_label": "" if alias_is_urdu else alias_text,
                        "urdu_label": alias_text if alias_is_urdu else "",
                        "value": value,
                        "source_english": "schema_guided_native_text",
                        "source_urdu": "not_used",
                        "source_value": "native_text_geometry",
                        "page": page_number,
                        "row_bbox": row_bbox,
                        "pairing_confidence": 0.94,
                        "english_confidence": 0.99,
                        "value_confidence": 0.94,
                        "urdu_confidence": None,
                        "source_label_bbox": label_bbox,
                        "source_value_bbox": value_bbox,
                    })
    return recovered


def map_fields_to_schema(fields: list[dict], schema: list[dict],
                             label_catalog: dict | None = None,
                             learning_store=None, form: str = "*") -> list[dict]:
    """Map paired English PDF labels to Data destinations without order guessing."""
    from aofdesk.services.learning import normalize_label
    from aofdesk.services.field_extract import is_suspicious_value
    from aofdesk.services.urdu_quality import confidence_threshold
    from aofdesk.services.workbook_data import parse_occurrence

    catalog = label_catalog or {}
    prepared = []
    alias_owners: dict[str, set[str]] = {}
    learned_types: dict[str, str] = {}
    context_text = " ".join(
        str(field.get("value", ""))
        for field in fields
        if normalize_label(field.get("english_label", "")).replace(" ", "") in {
            "consumersegment", "occupation", "workingas", "natureofbusiness"
        }
    ).casefold()
    business_context = any(token in context_text for token in (
        "business", "self employed", "self-employed", "sole proprietor",
        "soleproprietor", "trader", "merchant", "proprietor", "shop owner",
    ))
    employment_context = any(token in context_text for token in (
        "employee", "salaried", "salary", "employed", "government service",
        "armed forces", "defence forces", "defense forces",
    ))
    applicability_evidence = " | ".join(
        str(field.get("english_label", "")).strip() + ": " + str(field.get("value", "")).strip()
        for field in fields
        if normalize_label(field.get("english_label", "")).replace(" ", "")
        in {"consumersegment", "occupation", "workingas", "sourceofincome"}
        and str(field.get("value", "")).strip()
    )
    for item in schema:
        target = str(item.get("target_cell", "")).strip().upper()
        value_type = str(item.get("value_type", "")).casefold()
        if value_type in {"businessname", "businessnature"} and not business_context and employment_context:
            prepared.append((item, [], set(), False, applicability_evidence))
            continue
        if value_type == "businessnature":
            # The workbook's current "Employer Name" hint is only a guess;
            # never copy an employer/business name into a nature-of-business
            # field. Require an explicit printed Nature of Business label.
            aliases = [
                str(item.get("field", "")).strip(),
                "Nature of Business",
                "Business Nature",
            ]
        else:
            aliases = [str(item.get("field", "")).strip(),
                       str(item.get("pdf_label", "")).strip()]
            # Keep the two workbook address destinations independent. Address
            # Line 1 is the street/house portion from the PDF's full address
            # label; Address Line 2 is the separately labelled locality portion.
            # Never copy a complete address into both destinations.
            field_key = normalize_label(item.get("field", "")).replace(" ", "")
            if value_type.replace(" ", "") == "addr1" or field_key.startswith("addressline1"):
                aliases.extend([
                    "Present Address", "Permanent Address", "Current Address",
                    "Residential Address", "Address",
                ])
            if value_type.replace(" ", "") == "addr2" or field_key.startswith("addressline2"):
                aliases.extend(["City", "Tehsil", "City / Tehsil"])
        from aofdesk.services.field_semantics import semantic_aliases_for_field
        aliases.extend(semantic_aliases_for_field(item.get("field", ""), item.get("value_type", "")))
        for label in tuple(aliases):
            aliases.extend(catalog.get(label, []))
        if learning_store:
            for rule in learning_store.rules:
                rule_target = str(rule.get("target_cell", "")).strip().upper()
                if (rule.get("enabled", True) and rule_target == target
                        and rule.get("form", "*") in ("*", form)):
                    if rule.get("alias"):
                        aliases.append(str(rule["alias"]).strip())
                    if rule.get("urdu_alias"):
                        aliases.append(str(rule["urdu_alias"]).strip())
                    if rule.get("field_type"):
                        learned_types[target] = str(rule["field_type"]).strip()
        aliases = list(dict.fromkeys(alias for alias in aliases if alias))
        normalized = {normalize_label(alias) for alias in aliases if normalize_label(alias)}
        for alias in normalized:
            alias_owners.setdefault(alias, set()).add(target)
        prepared.append((item, aliases, normalized, False, ""))

    results = []
    for item, aliases, normalized, not_applicable, applicability_hint in prepared:
        if not_applicable:
            target = str(item.get("target_cell", "")).strip().upper()
            results.append({
                "field": item.get("field", target),
                "value": "",
                "page": "—",
                "source": "Not applicable for this customer",
                "source_label": item.get("pdf_label", item.get("field", "")),
                "source_urdu_label": "",
                "source_line": "",
                "target_cell": target,
                "target_sheet": item.get("target_sheet") or "Data",
                "confidence": None,
                "pairing_confidence": None,
                "needs_review": False,
                "not_found": False,
                "not_applicable": True,
                "ambiguous": False,
                "value_type": item.get("value_type", "Text"),
                "suspicious_value": False,
            })
            continue
        if applicability_hint:
            target = str(item.get("target_cell", "")).strip().upper()
            results.append({
                "field": item.get("field", target),
                "value": "",
                "page": "—",
                "source": "Likely not applicable — verify",
                "source_label": item.get("pdf_label", item.get("field", "")),
                "source_urdu_label": "",
                "source_line": "",
                "target_cell": target,
                "target_sheet": item.get("target_sheet") or "Data",
                "confidence": None,
                "pairing_confidence": None,
                "needs_review": True,
                "not_found": False,
                "not_applicable": False,
                "applicability_hint": "suggested_not_applicable",
                "applicability_evidence": applicability_hint,
                "ambiguous": False,
                "value_type": item.get("value_type", "Text"),
                "suspicious_value": False,
            })
            continue
        matches = []
        for field in fields:
            label = normalize_label(field.get("english_label", ""))
            urdu_label = normalize_label(field.get("urdu_label", ""))
            if (label and label in normalized) or (urdu_label and urdu_label in normalized):
                matches.append(field)
        # Address Line 2 is a separate city/tehsil line. If the PDF has
        # both a full Present/Permanent Address and a distinct City/Tehsil
        # label, prefer the explicit short value rather than the full address.
        if normalize_label(item.get("value_type", "")) == "addr2":
            city_matches = [
                field for field in matches
                if normalize_label(field.get("english_label", ""))
                in {"city", "tehsil", "city tehsil"}
            ]
            if city_matches:
                matches = city_matches
        matches.sort(key=lambda field: (int(field.get("page", 0)), field.get("row_bbox", ())))
        occurrence, occurrence_warning = parse_occurrence(
            item.get("occurrence", 1)
        )
        configuration_warning = (
            str(item.get("configuration_warning") or "").strip()
            or occurrence_warning
        )
        selected = matches[occurrence - 1] if occurrence <= len(matches) else None
        target = str(item.get("target_cell", "")).strip().upper()
        target_sheet = item.get("target_sheet") or "Data"
        # Only the alias that actually matched this PDF field can make this
        # destination ambiguous. A shared generic alias (e.g. "Branch") must
        # not poison a more specific extracted label ("Branch Name").
        selected_label = normalize_label(selected.get("english_label", "")) if selected else ""
        selected_urdu_label = normalize_label(selected.get("urdu_label", "")) if selected else ""
        selected_match_labels = {selected_label, selected_urdu_label} - {""}
        selected_owners = [
            other for other, other_aliases, other_normalized, other_na, _hint in prepared
            if not other_na and selected_match_labels.intersection(other_normalized)
        ]
        owner_occurrences = [
            parse_occurrence(other.get("occurrence", 1))[0]
            for other in selected_owners
        ]
        # Repeated generic labels are safe only when the workbook explicitly
        # assigns different occurrence numbers. Two destinations both asking
        # for occurrence 1 must never receive the same source field silently.
        # One explicit workbook mapping intentionally duplicates the PDF's
        # City value into both Address Line 2 (City / Tehsil) and City / State.
        owner_fields = [normalize_label(owner.get("field", "")) for owner in selected_owners]
        allowed_city_duplicate = (
            selected_label == "city"
            and any(name.startswith("address line 2") for name in owner_fields)
            and any(name.startswith("city") for name in owner_fields)
            and all(name.startswith(("address line 2", "city")) for name in owner_fields)
        )
        ambiguous = False if allowed_city_duplicate else (
            len(selected_owners) > 1
            and len(set(owner_occurrences)) != len(owner_occurrences)
            if selected_label else any(
                len(alias_owners.get(normalize_label(alias), set())) > 1
                for alias in aliases if normalize_label(alias)
            )
        )
        if selected is None:
            results.append({
                "field": item.get("field", target),
                "value": "",
                "page": "—",
                "source": "Not found in PDF",
                "source_label": item.get("pdf_label", item.get("field", "")),
                "source_urdu_label": "",
                "source_line": "",
                "target_cell": target,
                "target_sheet": target_sheet,
                "section_context": item.get("section_context", ""),
                "existing_excel_value": item.get("data_value"),
                "confidence": None,
                "pairing_confidence": None,
                "needs_review": True,
                "not_found": True,
                "not_applicable": False,
                "ambiguous": ambiguous,
                "configuration_warning": configuration_warning,
                "validation_error": configuration_warning,
                "value_type": item.get("value_type", "Text"),
                "suspicious_value": False,
            })
            continue
        raw_value = str(selected.get("value", "") or "").strip()
        explicit_not_applicable = normalize_label(raw_value) in {
            "n a", "not applicable", "not applicable for this customer",
        }
        # Only explicit printed N/A wording is treated as an applicability
        # signal. Blank or absent fields are never inferred to be not applicable.
        value = "" if explicit_not_applicable else raw_value
        validation_item = dict(item)
        if learned_types.get(target):
            validation_item["value_type"] = learned_types[target]
        semantic_error = _semantic_label_error(validation_item, selected)
        value_error = _semantic_value_error(validation_item, value) if value else ""
        validation_error = semantic_error or value_error
        recovery_conflict = bool(selected.get("recovery_conflict"))
        if recovery_conflict:
            validation_error = (
                f"{validation_error} Extraction methods disagree; inspect the source and recovery alternatives."
            ).strip()
            value = ""
        if ambiguous:
            collision_error = "The same PDF label is assigned to multiple destinations without distinct occurrence rules."
            validation_error = f"{validation_error} {collision_error}".strip()
        if configuration_warning:
            validation_error = f"{validation_error} {configuration_warning}".strip()
        # Keep the source evidence for correction, but do not prefill a value
        # when the label collision or banking-field validation is unsafe.
        if validation_error:
            value = ""
        pairing_confidence = float(selected.get("pairing_confidence") or 0)
        english_confidence = float(selected.get("english_confidence", 1.0))
        value_confidence = float(selected.get("value_confidence", 1.0))
        raw_confidence = min(pairing_confidence, english_confidence, value_confidence)
        # This score measures native label/value geometry and text evidence.
        # OCR calibration is applied separately to Urdu OCR confidence only.
        confidence = round(raw_confidence * 100, 1)
        field_confidence_threshold = round(
            confidence_threshold(str(item.get("field", "default"))) * 100, 1
        )
        urdu_diagnostics = selected.get("urdu_ocr_diagnostics") or {}
        results.append({
            "field": item.get("field", target),
            "value": value,
            "page": selected.get("page", "—"),
            "source": (
                "Ambiguous label mapping" if ambiguous else
                "Rejected field match" if validation_error else
                "AcroForm" if selected.get("source_value") == "acroform" else
                "Image-region OCR" if selected.get("source_value") == "ocr" else
                "Native PDF text"
            ),
            "source_label": selected.get("english_label", ""),
            "source_urdu_label": selected.get("urdu_label", ""),
            "source_line": f"{selected.get('english_label', '')}: {value}",
            "target_cell": target,
            "target_sheet": target_sheet,
            "section_context": item.get("section_context", ""),
            "existing_excel_value": item.get("data_value"),
            "confidence": confidence,
            "confidence_raw": round(raw_confidence * 100, 1),
            "confidence_calibration_status": "geometry_raw",
            "confidence_threshold": field_confidence_threshold,
            "pairing_confidence": pairing_confidence,
            "english_confidence": english_confidence,
            "value_confidence": value_confidence,
            "urdu_confidence": selected.get("urdu_confidence"),
            "urdu_calibrated_confidence": urdu_diagnostics.get("calibrated_confidence"),
            "urdu_calibration_status": urdu_diagnostics.get("calibration_status"),
            "urdu_disagreement": bool(selected.get("urdu_disagreement", False)),
            "urdu_alternates": selected.get("urdu_alternates") or [],
            "recovery_conflict": recovery_conflict,
            "recovery_alternates": selected.get("recovery_alternates") or [],
            "source_english": selected.get("source_english", "text"),
            "source_urdu": selected.get("source_urdu", "none"),
            "source_value": selected.get("source_value", "text"),
            "layout_engine": selected.get("layout_engine", "legacy_unattributed"),
            "table_engine": selected.get("table_engine", "legacy_unattributed"),
            "pairing_engine": selected.get("pairing_engine", "aof_row_pairing"),
            "stage_provenance": selected.get("stage_provenance") or {
                "native_text": selected.get("source_value", "text"),
                "layout": selected.get("layout_engine", "legacy_unattributed"),
                "table_structure": selected.get("table_engine", "legacy_unattributed"),
                "pairing": selected.get("pairing_engine", "aof_row_pairing"),
                "urdu_recognition": selected.get("source_urdu", "not_used"),
                "second_opinion": "not_run",
            },
            "source_bbox": selected.get("row_bbox") or selected.get("bbox"),
            "source_label_bbox": selected.get("source_label_bbox") or selected.get("bbox"),
            "source_value_bbox": selected.get("source_value_bbox") or selected.get("bbox"),
            "urdu_ocr_diagnostics": selected.get("urdu_ocr_diagnostics") or {},
            "pairing_warning": selected.get("pairing_warning", ""),
            "applicability_evidence": raw_value if explicit_not_applicable else "",
            "source_occurrences": [
                {"page": field.get("page"), "value": field.get("value", "")}
                for field in matches
            ],
            "needs_review": True,
            "not_found": False,
            "not_applicable": explicit_not_applicable,
            "ambiguous": ambiguous,
            "validation_error": validation_error,
            "configuration_warning": configuration_warning,
            "value_type": validation_item.get("value_type", "Text"),
            "suspicious_value": is_suspicious_value(str(selected.get("value", "") or "")),
        })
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
