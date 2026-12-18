"""Background-safe NBP AOF extraction orchestration; never performs page-wide OCR."""
from __future__ import annotations

from pathlib import Path
import re
import time

import fitz

from aofdesk.services.pdf_reader import ExtractedPage
from aofdesk.services.nbp_table_extraction import (
    extract_acroform_fields, extract_nbp_table_fields, map_nbp_fields_to_schema,
)
from aofdesk.services.workbook_data import (
    read_data_extraction_schema, read_extraction_schema, read_label_catalog,
    read_master_identity,
)


def is_nbp_aof_pdf(pdf_path: str | Path) -> bool:
    """Identify the known four-page digitally generated NBP AOF profile."""
    with fitz.open(pdf_path) as document:
        if len(document) != 4:
            return False
        first_page = document[0].get_text("text", sort=True)
        return bool(re.search(r"\bNBP\b|National Bank of Pakistan", first_page, re.I))


def _branch_header_fields(page_text: str, page_number: int) -> list[dict]:
    """Split the printed Branch: code/name header into its two Data destinations."""
    match = re.search(
        r"(?im)^\\s*Branch\\s*:\\s*(?P<code>\\d{2,8})\\s*[-–—]\\s*(?P<name>[^\\r\\n]+?)\\s*(?=\\s{2,}|$)",
        page_text or "",
    )
    if not match:
        return []
    common = {
        "urdu_label": "",
        "source_english": "text",
        "source_urdu": "none",
        "source_value": "text",
        "page": page_number,
        "row_bbox": None,
        "pairing_confidence": 1.0,
        "english_confidence": 1.0,
        "value_confidence": 1.0,
        "urdu_confidence": None,
    }
    return [
        {**common, "english_label": "Branch Code", "value": match.group("code").strip()},
        {**common, "english_label": "Branch Name", "value": match.group("name").strip()},
    ]


def run_nbp_extraction(pdf_path: str | Path, workbook_path: str | Path, *,
                       form_scope: str = "*", learning_store=None,
                       progress_cb=None, cancel_token=None) -> dict:
    """Read exact English PDF text, OCR only Urdu label crops, and map to Data."""
    pdf_path = Path(pdf_path).expanduser().resolve()
    workbook_path = Path(workbook_path).expanduser().resolve()
    stage_timings = {}
    pages = []
    stage_started = time.perf_counter()
    with fitz.open(pdf_path) as document:
        total_pages = len(document)
        for index, page in enumerate(document):
            if cancel_token and cancel_token.is_cancelled():
                return {"cancelled": True}
            text = page.get_text("text", sort=True) or ""
            word_count = len(page.get_text("words"))
            pages.append(ExtractedPage(index + 1, text, False, word_count))
            if progress_cb:
                progress_cb("text layer", index + 1, total_pages, None,
                            f"Text layer: page {index + 1} of {total_pages}")

    stage_timings["native_text_seconds"] = round(time.perf_counter() - stage_started, 4)
    diagnostics = {"stage_timings": stage_timings}
    stage_started = time.perf_counter()
    fields = extract_nbp_table_fields(
        str(pdf_path), progress_cb=progress_cb, cancel_token=cancel_token,
        diagnostics=diagnostics,
    )
    for extracted_page in pages:
        fields.extend(_branch_header_fields(extracted_page.text, extracted_page.page_number))
    stage_timings["table_pairing_and_urdu_ocr_seconds"] = round(
        time.perf_counter() - stage_started, 4
    )
    from aofdesk.services.urdu_bbox_ocr import cache_stats
    diagnostics["urdu_ocr_cache"] = cache_stats()
    if cancel_token and cancel_token.is_cancelled():
        return {"cancelled": True}

    # AcroForm widgets are authoritative when present; read them directly and
    # merge by widget name without OCR or page rendering.
    widgets = extract_acroform_fields(str(pdf_path))
    for widget in widgets:
        widget_name = str(widget.get("name", "")).strip()
        widget_value = str(widget.get("value", "") or "")
        if not widget_name:
            continue
        fields.append({
            "english_label": widget_name,
            "urdu_label": "",
            "value": widget_value,
            "source_english": "acroform",
            "source_urdu": "none",
            "source_value": "acroform",
            "page": widget.get("page", 1),
            "row_bbox": widget.get("bbox"),
            "pairing_confidence": 1.0,
            "english_confidence": 1.0,
            "value_confidence": 1.0,
            "urdu_confidence": None,
        })
    if widgets:
        diagnostics["acroform_fields"] = len(widgets)

    stage_started = time.perf_counter()
    configured = read_extraction_schema(workbook_path)
    schema = read_data_extraction_schema(workbook_path, configured)
    if not schema:
        raise ValueError(
            "The Data sheet contains no recognized field labels and destination cells. "
            "AOF Desk will not use PDF_Extractor as a substitute."
        )
    catalog = read_label_catalog(workbook_path)
    master_identity = read_master_identity(workbook_path)
    candidates = map_nbp_fields_to_schema(
        fields, schema, catalog, learning_store, form_scope,
    )
    stage_timings["schema_mapping_seconds"] = round(time.perf_counter() - stage_started, 4)
    diagnostics["candidate_count"] = len(candidates)
    diagnostics["paired_field_count"] = len(fields)
    if progress_cb:
        progress_cb("validation", len(candidates), len(candidates), 0,
                    f"Prepared {len(candidates)} Data-sheet review candidates")
    return {
        "cancelled": False,
        "pages": pages,
        "fields": fields,
        "schema": schema,
        "candidates": candidates,
        "master_identity": master_identity,
        "diagnostics": diagnostics,
    }
