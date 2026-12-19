"""Validated, offline table-grid adapter boundary for optional LynxTSR predictions.

This module deliberately does not import or download LynxTSR. A pinned local
runtime supplies predicted cell rectangles; this adapter validates the grid,
assigns authoritative PyMuPDF words, and maps crop pixels back to PDF points.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Iterable, Sequence


@dataclass(frozen=True)
class GridCell:
    """One predicted cell in crop-image pixel coordinates."""
    bbox: tuple[float, float, float, float]
    row_span: int = 1
    col_span: int = 1
    row_index: int | None = None
    col_index: int | None = None


@dataclass(frozen=True)
class AssignedCell:
    """A validated cell with native PDF words and PDF-point geometry."""
    text: str
    bbox: tuple[float, float, float, float]
    row_span: int
    col_span: int
    word_count: int
    row_index: int = 0
    col_index: int = 0


@dataclass(frozen=True)
class GridResult:
    rows: tuple[tuple[AssignedCell, ...], ...]
    engine: str = "lynxtsr"
    engine_version: str = "external-local-adapter"
    model_sha256: str = ""


class GridValidationError(ValueError):
    """Raised when a model grid is unsafe to use for field pairing."""


def _rect(value: Sequence[float], *, name: str) -> tuple[float, float, float, float]:
    if len(value) != 4:
        raise GridValidationError(f"{name} must contain four coordinates")
    rect = tuple(float(item) for item in value)
    if not all(math.isfinite(item) for item in rect):
        raise GridValidationError(f"{name} contains non-finite coordinates")
    if rect[2] <= rect[0] or rect[3] <= rect[1]:
        raise GridValidationError(f"{name} has an empty or inverted rectangle")
    return rect


def _intersection_area(a, b) -> float:
    width = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    height = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    return width * height


def adapt_structure_grid(
    predicted_rows: Iterable[Iterable[GridCell | dict]],
    native_words: Iterable[Sequence],
    *,
    crop_size: tuple[int, int],
    pdf_crop_bbox: Sequence[float],
    engine_version: str = "external-local-adapter",
    model_sha256: str = "",
) -> GridResult:
    """Validate model cells and assign native words without performing OCR.

    Native words are PyMuPDF word tuples in PDF points:
    (x0, y0, x1, y1, text, ...). Predicted cells are in crop pixels.
    """
    width, height = crop_size
    if width <= 0 or height <= 0:
        raise GridValidationError("crop_size must be positive")
    crop = _rect(pdf_crop_bbox, name="pdf_crop_bbox")
    sx = (crop[2] - crop[0]) / float(width)
    sy = (crop[3] - crop[1]) / float(height)

    cells_by_row: list[list[GridCell]] = []
    for row_index, raw_row in enumerate(predicted_rows):
        row: list[GridCell] = []
        for raw in raw_row:
            if isinstance(raw, GridCell):
                cell = raw
            elif isinstance(raw, dict):
                cell = GridCell(
                    bbox=tuple(raw.get("bbox", ())),
                    row_span=int(raw.get("row_span", 1)),
                    col_span=int(raw.get("col_span", 1)),
                    row_index=raw.get("row_index"),
                    col_index=raw.get("col_index"),
                )
            else:
                raise GridValidationError("cell must be GridCell or mapping")
            box = _rect(cell.bbox, name=f"row {row_index} cell")
            if box[0] < 0 or box[1] < 0 or box[2] > width or box[3] > height:
                raise GridValidationError("cell lies outside the table crop")
            if cell.row_span < 1 or cell.col_span < 1:
                raise GridValidationError("cell spans must be positive")
            row.append(GridCell(
                box, cell.row_span, cell.col_span,
                cell.row_index if cell.row_index is not None else row_index,
                cell.col_index if cell.col_index is not None else len(row),
            ))
        if not row:
            raise GridValidationError("predicted grid contains an empty row")
        cells_by_row.append(row)
    if not cells_by_row:
        raise GridValidationError("predicted grid is empty")

    words = []
    for word in native_words:
        if len(word) < 5 or not str(word[4]).strip():
            continue
        box = _rect(word[:4], name="native word")
        pixel_box = (
            (box[0] - crop[0]) / sx, (box[1] - crop[1]) / sy,
            (box[2] - crop[0]) / sx, (box[3] - crop[1]) / sy,
        )
        words.append((pixel_box, str(word[4])))

    assigned = set()
    output_rows = []
    for row in cells_by_row:
        output_cells = []
        for cell in row:
            box = cell.bbox
            selected = []
            for word_index, (word_box, word_text) in enumerate(words):
                if word_index in assigned:
                    continue
                overlap = _intersection_area(box, word_box)
                word_area = max(1e-9, (word_box[2] - word_box[0]) *
                                (word_box[3] - word_box[1]))
                if overlap / word_area >= 0.5:
                    selected.append((word_index, word_box, word_text))
            selected.sort(key=lambda item: (
                (item[1][1] + item[1][3]) / 2, item[1][0]
            ))
            for word_index, _, _ in selected:
                assigned.add(word_index)
            text = " ".join(item[2] for item in selected).strip()
            pdf_box = (
                crop[0] + box[0] * sx, crop[1] + box[1] * sy,
                crop[0] + box[2] * sx, crop[1] + box[3] * sy,
            )
            output_cells.append(AssignedCell(
                text=text, bbox=pdf_box, row_span=cell.row_span,
                col_span=cell.col_span, word_count=len(selected),
                row_index=cell.row_index if cell.row_index is not None else len(output_rows),
                col_index=cell.col_index if cell.col_index is not None else len(output_cells),
            ))
        output_rows.append(tuple(output_cells))

    return GridResult(
        rows=tuple(output_rows), engine_version=engine_version,
        model_sha256=model_sha256,
    )


def to_aof_rows(result: GridResult) -> list[list[tuple[str, tuple[float, float, float, float]]]]:
    """Convert a validated grid into the existing AOF pairer input shape."""
    return [[(cell.text, cell.bbox) for cell in row] for row in result.rows]
