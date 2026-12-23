"""General-purpose PDF extraction orchestration with selective full-page OCR."""
from __future__ import annotations

from pathlib import Path
import re
import time
import unicodedata

import fitz

from aofdesk.services.pdf_reader import ExtractedPage
from aofdesk.services.pdf_content_extraction import (
    extract_acroform_fields, extract_pdf_table_fields, extract_schema_guided_text_fields,
    map_fields_to_schema,
)
from aofdesk.services.workbook_data import (
    read_data_extraction_schema, read_extraction_schema, read_label_catalog,
)


def _unrequested_pdf_fields(fields: list[dict], schema: list[dict],
                            catalog: dict[str, list[str]],
                            mapped_candidates: list[dict] | None = None) -> list[dict]:
    """Summarize extracted PDF labels that have no Data or verify-only destination."""
    from aofdesk.services.learning import normalize_label

    requested = set()
    for item in schema:
        labels = [
            str(item.get("field", "")).strip(),
            str(item.get("pdf_label", "")).strip(),
        ]
        for label in tuple(labels):
            labels.extend(catalog.get(label, []))
        requested.update(
            normalize_label(label) for label in labels if normalize_label(label)
        )
    for candidate in mapped_candidates or []:
        mapped_label = normalize_label(candidate.get("source_label", ""))
        if mapped_label:
            requested.add(mapped_label)

    found = {}
    for item in fields:
        label = str(item.get("english_label") or item.get("urdu_label") or "").strip()
        key = normalize_label(label)
        if not key or key in requested:
            continue
        page = item.get("page", "—")
        found.setdefault((key, str(page)), {
            "label": label,
            "page": page,
            "value_present": bool(str(item.get("value") or "").strip()),
        })
    return sorted(found.values(), key=lambda item: (str(item["page"]), item["label"].casefold()))


def _exclude_unrequested_fields(fields: list[dict], schema: list[dict] | None = None) -> list[dict]:
    """Drop known non-destination labels unless the workbook explicitly maps them."""
    from aofdesk.services.learning import normalize_label

    # Keep every detected field. Destination schemas control mapping, not
    # whether source content is retained for inspection or export.
    return list(fields)


def _split_address_line_candidates(candidates: list[dict]) -> None:
    """Preserve the PDF's full address, then divide it across two Data fields.

    If the PDF provides a separate City/Tehsil value, use it and remove only
    that exact separated suffix from line 1. Otherwise split the complete
    one-line address at a natural punctuation boundary near its midpoint;
    if there is no punctuation, split at a word boundary. No characters are
    discarded, and an existing independently extracted line 2 is never
    overwritten.
    """
    from aofdesk.services.learning import normalize_label

    address1 = next((item for item in candidates
                     if normalize_label(item.get("field", "")).startswith("address line 1")), None)
    address2 = next((item for item in candidates
                     if normalize_label(item.get("field", "")).startswith("address line 2")), None)
    if not address1 or not address2:
        return
    full_line = str(address1.get("value") or "").strip()
    if not full_line:
        return
    second_line = str(address2.get("value") or "").strip()

    # First choice: the PDF supplied a separately labelled City/Tehsil.
    if second_line:
        suffix = re.search(
            rf"(?i)(?:[\s,;:/\-]+){re.escape(second_line)}\s*$",
            full_line,
        )
        if suffix:
            address1["value"] = full_line[:suffix.start()].rstrip(" ,;:/-")
            address1["source_line"] = (
                f"{address1.get('source_label', '')}: {address1['value']}"
            )
        return

    # Second choice: the PDF has one complete address line but the workbook
    # expects two. Prefer a comma/semicolon close to the midpoint, retaining
    # the punctuation on line 1 so joining both lines reproduces the source.
    separators = list(re.finditer(r"[,;]", full_line))
    midpoint = len(full_line) / 2
    split_at = None
    if separators:
        usable = [match for match in separators
                  if match.start() >= 2 and match.start() < len(full_line) - 2]
        if usable:
            split_at = min(usable, key=lambda match: abs(match.start() - midpoint)).end()
    if split_at is None:
        boundaries = [match.end() for match in re.finditer(r"\s+", full_line)
                      if match.start() > 0 and match.end() < len(full_line)]
        if boundaries:
            split_at = min(boundaries, key=lambda point: abs(point - midpoint))
    if split_at is None:
        return

    first = full_line[:split_at].strip()
    second = full_line[split_at:].strip()
    if not first or not second:
        return
    address1["value"] = first
    address1["address_original_value"] = full_line
    address1["address_split_method"] = "punctuation" if separators else "balanced_words"
    address1["source_line"] = f"{address1.get('source_label', '')}: {full_line}"
    address1["needs_review"] = True
    address2["value"] = second
    address2["not_found"] = False
    address2["not_applicable"] = False
    address2["source"] = "Split from complete PDF address"
    address2["source_label"] = address1.get("source_label", "Address")
    address2["source_line"] = f"{address1.get('source_label', '')}: {full_line}"
    address2["page"] = address1.get("page", address2.get("page", "—"))
    address2["confidence"] = address1.get("confidence")
    address2["confidence_threshold"] = address1.get("confidence_threshold")
    address2["needs_review"] = True
    address2["address_original_value"] = full_line
    address2["address_split_method"] = address1["address_split_method"]
    address2["semantic_inference"] = True


def _is_review_only_rule(item: dict) -> bool:
    """Read an explicit workbook flag; support legacy target-cell markers on old files."""
    if item.get("review_only") is True:
        return True
    return "verify only" in str(item.get("target_cell", "")).casefold()


def _review_only_candidates(fields: list[dict], configured: list[dict],
                            catalog: dict[str, list[str]],
                            data_schema: list[dict] | None = None,
                            mapped_candidates: list[dict] | None = None) -> list[dict]:
    """Expose useful PDF fields that have no Data destination, without making them writable."""
    from aofdesk.services.learning import normalize_label
    from aofdesk.services.workbook_data import parse_occurrence
    from aofdesk.services.pdf_content_extraction import (
        _semantic_label_error, _semantic_value_error,
    )

    def source_key(source_field):
        return (
            int(source_field.get("page", 0)),
            normalize_label(source_field.get("english_label", "")),
            tuple(source_field.get("row_bbox") or ()),
        )

    # Normalize and sort source fields once. The previous implementation
    # repeatedly normalized and sorted the complete field list inside every
    # verify-only field and every Data destination (O(R*D*F log F)).
    from collections import defaultdict

    indexed_fields = [
        (field, normalize_label(field.get("english_label", "")), source_key(field))
        for field in fields
    ]
    indexed_fields.sort(key=lambda entry: (
        int(entry[0].get("page", 0)), tuple(entry[0].get("row_bbox") or ())
    ))
    fields_by_label = defaultdict(list)
    for entry in indexed_fields:
        if entry[1]:
            fields_by_label[entry[1]].append(entry)

    def matches_for(item):
        labels = [str(item.get("field", "")).strip(),
                  str(item.get("pdf_label", "")).strip()]
        for label in tuple(labels):
            labels.extend(catalog.get(label, []))
        aliases = {normalize_label(label) for label in labels if normalize_label(label)}
        matches = []
        seen_sources = set()
        for alias in aliases:
            for entry in fields_by_label.get(alias, ()):
                if entry[2] not in seen_sources:
                    seen_sources.add(entry[2])
                    matches.append(entry)
        return sorted(matches, key=lambda entry: (
            int(entry[0].get("page", 0)), tuple(entry[0].get("row_bbox") or ())
        ))

    # Compute writable source occurrences from both exact configured aliases
    # and the actual mapped candidates. Semantic aliases may map a source label
    # even when it is not present in the workbook's literal alias catalog.
    writable_source_keys = set()
    for candidate in mapped_candidates or []:
        if not candidate.get("target_cell") or not candidate.get("source_label"):
            continue
        try:
            candidate_page = int(candidate.get("page", 0))
        except (TypeError, ValueError, OverflowError):
            # Not-found schema rows can carry a display placeholder instead
            # of a numeric page; they have no concrete source occurrence.
            continue
        writable_source_keys.add((
            candidate_page,
            normalize_label(candidate.get("source_label", "")),
            tuple(candidate.get("source_bbox") or ()),
        ))
    for data_item in data_schema or []:
        matches = matches_for(data_item)
        occurrence, _warning = parse_occurrence(
            data_item.get("occurrence", 1)
        )
        if occurrence <= len(matches):
            writable_source_keys.add(matches[occurrence - 1][2])

    review_schema = [
        item for item in configured
        if _is_review_only_rule(item)
    ]
    output = []
    seen_fields = set()
    surfaced_source_keys = set()
    for item in review_schema:
        field_name = str(item.get("field", "")).strip()
        field_key = normalize_label(field_name)
        if not field_key or field_key in seen_fields:
            continue
        seen_fields.add(field_key)
        matches = matches_for(item)
        # A configured review-only rule already represents its source label,
        # including an invalid occurrence. Do not add a second generic row.
        surfaced_source_keys.update(found_key for _field, _label, found_key in matches)
        occurrence, occurrence_warning = parse_occurrence(
            item.get("occurrence", 1)
        )
        configuration_warning = (
            str(item.get("configuration_warning") or "").strip()
            or occurrence_warning
        )
        if configuration_warning or occurrence > len(matches):
            reason = configuration_warning or (
                f"Configured occurrence {occurrence} was not found in the PDF."
            )
            output.append({
                "field": field_name,
                "value": "",
                "page": "—",
                "source": "Review-only configuration error",
                "source_label": str(item.get("pdf_label") or field_name),
                "source_urdu_label": "",
                "source_line": "",
                "target_cell": "",
                "target_sheet": "",
                "confidence": None,
                "confidence_threshold": 90.0,
                "needs_review": True,
                "not_found": True,
                "not_applicable": False,
                "ambiguous": False,
                "review_only": True,
                "validation_error": reason,
                "configuration_warning": configuration_warning,
                "value_type": item.get("value_type", "Text"),
                "suspicious_value": False,
            })
            continue
        found, _normalized_label, found_key = matches[occurrence - 1]
        surfaced_source_keys.add(found_key)
        if found_key in writable_source_keys:
            continue

        label_error = _semantic_label_error(item, found)
        value = str(found.get("value", "") or "")
        value_error = _semantic_value_error(item, value) if value else ""
        validation_error = label_error or value_error
        if validation_error:
            value = ""
        pairing = float(found.get("pairing_confidence") or 0)
        english = float(found.get("english_confidence", 1.0))
        value_score = float(found.get("value_confidence", 1.0))
        output.append({
            "field": field_name,
            "value": value,
            "page": found.get("page", "—"),
            "source": "Review-only PDF field",
            "source_label": found.get("english_label", ""),
            "source_urdu_label": found.get("urdu_label", ""),
            "source_line": f"{found.get('english_label', '')}: {value}",
            "target_cell": "",
            "target_sheet": "",
            "confidence": round(min(pairing, english, value_score) * 100, 1),
            "confidence_threshold": 90.0,
            "pairing_confidence": pairing,
            "english_confidence": english,
            "value_confidence": value_score,
            "urdu_confidence": found.get("urdu_confidence"),
            "urdu_disagreement": bool(found.get("urdu_disagreement", False)),
            "urdu_alternates": found.get("urdu_alternates") or [],
            "source_english": found.get("source_english", "text"),
            "source_urdu": found.get("source_urdu", "none"),
            "source_value": found.get("source_value", "text"),
            "source_bbox": found.get("row_bbox"),
            "source_occurrences": [
                {"page": match[0].get("page"), "value": match[0].get("value", "")}
                for match in matches
            ],
            "needs_review": True,
            "not_found": False,
            "not_applicable": False,
            "ambiguous": False,
            "review_only": True,
            "validation_error": validation_error or configuration_warning,
            "configuration_warning": configuration_warning,
            "value_type": item.get("value_type", "Text"),
            "suspicious_value": False,
        })
    # Expose every remaining detected PDF field as read-only review content.
    # This keeps extraction useful even when no workbook schema or saved alias
    # exists, and prevents the mapping layer from hiding source evidence.
    for field, normalized_label, found_key in indexed_fields:
        if found_key in writable_source_keys or found_key in surfaced_source_keys:
            continue
        label = str(field.get("english_label") or field.get("urdu_label") or "").strip()
        if not label:
            continue
        value = str(field.get("value") or "")
        pairing = float(field.get("pairing_confidence") or 0)
        english = float(field.get("english_confidence", 1.0))
        value_score = float(field.get("value_confidence", 1.0))
        output.append({
            "field": label,
            "value": value,
            "page": field.get("page", "—"),
            "source": "Unmapped PDF content · review only",
            "source_label": label,
            "source_urdu_label": field.get("urdu_label", ""),
            "source_line": field.get("source_line") or f"{label}: {value}",
            "target_cell": "",
            "target_sheet": "",
            "confidence": round(min(pairing, english, value_score) * 100, 1),
            "confidence_threshold": 90.0,
            "pairing_confidence": pairing,
            "english_confidence": english,
            "value_confidence": value_score,
            "urdu_confidence": field.get("urdu_confidence"),
            "urdu_disagreement": bool(field.get("urdu_disagreement", False)),
            "urdu_alternates": field.get("urdu_alternates") or [],
            "source_english": field.get("source_english", "text"),
            "source_urdu": field.get("source_urdu", "none"),
            "source_value": field.get("source_value", "text"),
            "source_bbox": field.get("row_bbox"),
            "source_occurrences": [{"page": field.get("page"), "value": value}],
            "needs_review": True,
            "not_found": False,
            "not_applicable": False,
            "ambiguous": bool(field.get("ambiguous", False)),
            "review_only": True,
            "validation_error": str(field.get("validation_error") or (
                "No value was paired with this detected label." if not value.strip() else ""
            )),
            "configuration_warning": "",
            "value_type": "Text",
            "suspicious_value": bool(field.get("suspicious_value", False)),
        })
        surfaced_source_keys.add(found_key)
    return output


def _merge_recovered_fields(fields: list[dict], recovered_fields: list[dict]) -> list[dict]:
    """Merge independent schema recovery without hiding conflicting evidence."""
    from aofdesk.services.learning import normalize_label

    def value_key(value):
        # A bilingual PDF can append an Urdu translation in parentheses to
        # an otherwise English value (for example, "Current(جاری)"). Treat
        # that annotation as equivalent to the English value for conflict
        # detection, while preserving the original evidence in the field.
        normalized = unicodedata.normalize("NFKC", str(value or "")).strip()
        normalized = re.sub(
            r"\s*(?:\(|\[)\s*(?=[^)\]]*[^\x00-\x7F])[^)\]]*(?:\)|\])?\s*$",
            "",
            normalized,
        )
        return re.sub(r"\s+", " ", normalized).strip().casefold()

    def label_key(field):
        return (
            normalize_label(field.get("english_label", ""))
            or normalize_label(field.get("urdu_label", ""))
        )

    for recovered in recovered_fields:
        recovered_key = label_key(recovered)
        recovered_box = recovered.get("row_bbox") or ()
        recovered_y = (
            (float(recovered_box[1]) + float(recovered_box[3])) / 2
            if recovered_box else None
        )
        replacement_index = None
        for index, existing in enumerate(fields):
            if (
                int(existing.get("page") or 0) != int(recovered.get("page") or 0)
                or label_key(existing) != recovered_key
            ):
                continue
            existing_box = existing.get("row_bbox") or ()
            if not existing_box or recovered_y is None:
                continue
            existing_y = (float(existing_box[1]) + float(existing_box[3])) / 2
            if abs(existing_y - recovered_y) <= 12:
                replacement_index = index
                break
        if replacement_index is None:
            fields.append(recovered)
            continue

        existing = fields[replacement_index]
        existing_value = str(existing.get("value") or "").strip()
        recovered_value = str(recovered.get("value") or "").strip()
        if existing_value and recovered_value and value_key(existing_value) != value_key(recovered_value):
            alternates = list(existing.get("recovery_alternates") or [])
            evidence = {
                "value": recovered_value,
                "source": recovered.get("source_value", "schema_guided_native_text"),
                "page": recovered.get("page"),
                "row_bbox": recovered.get("row_bbox"),
            }
            if not any(value_key(item.get("value")) == value_key(recovered_value) for item in alternates):
                alternates.append(evidence)
            existing["recovery_alternates"] = alternates
            existing["recovery_conflict"] = True
            existing["needs_review"] = True
            continue

        if recovered_value and (
            not existing_value
            or float(recovered.get("value_confidence", 0) or 0)
            > float(existing.get("value_confidence", 0) or 0)
        ):
            fields[replacement_index] = recovered
    return fields


def _run_pdf_extraction_searchable(pdf_path: str | Path, workbook_path: str | Path, *,
                       form_scope: str = "*", learning_store=None,
                       progress_cb=None, cancel_token=None,
                       ocr_urdu_labels: bool = False) -> dict:
    """Coordinate native text, geometry, Urdu crop OCR, and schema recovery."""
    pdf_path = Path(pdf_path).expanduser().resolve()
    workbook_path = Path(workbook_path).expanduser().resolve()
    pipeline_started = time.perf_counter()
    stage_timings = {}
    pages = []
    content_blocks = []
    stage_started = time.perf_counter()
    with fitz.open(pdf_path) as document:
        total_pages = len(document)
        for index, page in enumerate(document):
            if cancel_token and cancel_token.is_cancelled():
                return {"cancelled": True}
            text = page.get_text("text", sort=True) or ""
            # Preserve complete page-level text blocks and geometry separately
            # from field candidates. This is the schema-independent content
            # layer used for review, search and future structured exports.
            for block in page.get_text("blocks", sort=True) or []:
                if len(block) < 5 or not isinstance(block[4], str):
                    continue
                if len(block) > 6 and int(block[6] or 0) != 0:
                    continue
                block_text = block[4].strip()
                if not block_text:
                    continue
                content_blocks.append({
                    "page": index + 1,
                    "bbox": tuple(float(value) for value in block[:4]),
                    "text": block_text,
                    "source": "pdf_text_layer",
                    "needs_review": False,
                })
            # The text layer has already been extracted; avoid asking MuPDF
            # to parse the same page a second time just to count words.
            word_count = len(text.split())
            pages.append(ExtractedPage(index + 1, text, False, word_count))
            if progress_cb:
                progress_cb("text layer", index + 1, total_pages, None,
                            f"Text layer: page {index + 1} of {total_pages}")

    stage_timings["native_text_seconds"] = round(time.perf_counter() - stage_started, 4)
    from aofdesk.services.aof_structure import (
        analyze_aof_structure, load_aof_structure_config, revision_status,
    )
    if progress_cb:
        progress_cb("document analysis", 0, 0, None,
                    "Classifying document pages and identifying data-bearing sections…")
    analysis_started = time.perf_counter()
    structure_config = load_aof_structure_config()
    page_texts = [page.text for page in pages]
    document_profile = {
        "document_type": "pdf",
        "page_count": len(page_texts),
        "pages_with_native_text": sum(bool(text.strip()) for text in page_texts),
        "pages_without_native_text": sum(not bool(text.strip()) for text in page_texts),
    }
    stage_timings["document_analysis_seconds"] = round(
        time.perf_counter() - analysis_started, 4
    )
    diagnostics = {
        "stage_timings": stage_timings,
        "document_profile": document_profile,
        "content_block_count": len(content_blocks),
        "native_text_characters": sum(len(page.text or "") for page in pages),
        "native_text_words": sum(page.word_count for page in pages),
    }

    # Load the workbook schema before pairing so a second, schema-guided pass can
    # recover values from native PDF words when visual cell grouping loses a label.
    if progress_cb:
        progress_cb("workbook schema", 0, 0, None,
                    "Reading the Data destinations and label aliases from the selected workbook…")
    schema_started = time.perf_counter()
    configured = read_extraction_schema(workbook_path)
    schema = read_data_extraction_schema(workbook_path, configured)
    # An empty destination schema is valid: the PDF is still parsed and all
    # detected fields are exposed as read-only review content.
    catalog = read_label_catalog(workbook_path)
    stage_timings["workbook_schema_seconds"] = round(
        time.perf_counter() - schema_started, 4
    )
    # General extraction must inspect every page. Page-role analysis remains
    # diagnostic/context metadata only; a document-specific role classifier
    # must never silently suppress content from an otherwise supported PDF.
    skipped_pages: set[int] = set()
    diagnostics["page_routing_policy"] = "all_pages_general_extraction"
    if progress_cb:
        progress_cb("table layout", 0, 0, None,
                    "Detecting table rows and pairing native PDF labels with nearby values…")
    stage_started = time.perf_counter()
    fields = extract_pdf_table_fields(
        str(pdf_path), progress_cb=progress_cb, cancel_token=cancel_token,
        diagnostics=diagnostics, ocr_urdu_labels=ocr_urdu_labels,
        skip_pages=skipped_pages,
    )
    # Add recognized Urdu label text to the full-document content layer as
    # separate reviewable blocks. Keep the original PDF text untouched.
    urdu_ocr_blocks = 0
    for field in fields:
        urdu_label = str(field.get("urdu_label") or "").strip()
        if not urdu_label or "ocr" not in str(field.get("source_urdu") or "").casefold():
            continue
        try:
            page_number = int(field.get("page") or 0)
        except (TypeError, ValueError, OverflowError):
            continue
        if page_number < 1:
            continue
        content_blocks.append({
            "page": page_number,
            "bbox": tuple(field.get("row_bbox") or (0, 0, 0, 0)),
            "text": f"[Urdu OCR] {urdu_label}",
            "source": "urdu_crop_ocr",
            "needs_review": True,
        })
        urdu_ocr_blocks += 1
    diagnostics["urdu_ocr_content_blocks"] = urdu_ocr_blocks
    diagnostics["content_block_count"] = len(content_blocks)
    stage_timings["table_pairing_and_urdu_ocr_seconds"] = round(
        time.perf_counter() - stage_started, 4
    )
    from aofdesk.services.urdu_bbox_ocr import cache_stats
    diagnostics["urdu_ocr_cache"] = cache_stats()
    diagnostics["urdu_ocr_enabled"] = bool(ocr_urdu_labels)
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
    fields = [item for item in fields if int(item.get("page") or 0) not in skipped_pages]
    # Preserve every detected source field. Schema matching only determines
    # writable destinations; unmatched evidence remains review-only.
    fields = _exclude_unrequested_fields(fields, schema)

    if progress_cb:
        progress_cb("schema recovery", 0, 0, None,
                    "Running the independent schema-guided recovery pass for missed fields…")
    stage_started = time.perf_counter()
    recovery_schema = schema + [
        item for item in configured
        if _is_review_only_rule(item)
    ]
    recovered_fields = extract_schema_guided_text_fields(
        str(pdf_path), recovery_schema, catalog, learning_store, form_scope,
        skip_pages=skipped_pages,
    )
    # Preserve disagreements between table pairing and independent schema recovery.
    fields = _merge_recovered_fields(fields, recovered_fields)
    diagnostics["schema_guided_recovery_fields"] = len(recovered_fields)
    diagnostics["paired_field_count_after_recovery"] = len(fields)
    review_schema = schema + [
        item for item in configured if _is_review_only_rule(item)
    ]
    fields = _exclude_unrequested_fields(fields, schema)
    stage_timings["schema_guided_recovery_seconds"] = round(
        time.perf_counter() - stage_started, 4
    )
    if progress_cb:
        progress_cb("field matching", 0, 0, None,
                    "Matching extracted evidence to each required Data-sheet destination…")
    mapping_started = time.perf_counter()
    candidates = map_fields_to_schema(
        fields, schema, catalog, learning_store, form_scope,
    )
    # Carry the actual Data-sheet baseline into each candidate. A missing key
    # means comparison is unavailable; an explicit None means the Excel cell
    # was read successfully and is blank.
    existing_values = {
        (str(item.get("target_sheet") or "Data"), str(item.get("target_cell") or "").upper()): item.get("data_value")
        for item in schema
        if item.get("target_cell")
    }
    for candidate in candidates:
        target = str(candidate.get("target_cell") or "").upper()
        sheet = str(candidate.get("target_sheet") or "Data")
        key = (sheet, target)
        if target and key in existing_values:
            candidate["existing_excel_value"] = existing_values[key]
    diagnostics["unrequested_pdf_fields"] = _unrequested_pdf_fields(
        fields, review_schema, catalog, candidates
    )
    # Tiny AI is part of the extraction run: it proposes likely destinations
    # for otherwise-unmapped PDF labels. Suggestions remain review-only and
    # cannot create learning rules, approve values, or write to Excel.
    from aofdesk.services.offline_intelligence import rank_field_suggestions
    for detection in diagnostics["unrequested_pdf_fields"]:
        detection["tiny_ai_suggestions"] = rank_field_suggestions(
            detection.get("label", ""), schema, limit=3,
        )
    diagnostics["tiny_ai_suggestion_count"] = sum(
        bool(item.get("tiny_ai_suggestions"))
        for item in diagnostics["unrequested_pdf_fields"]
    )
    _split_address_line_candidates(candidates)
    from aofdesk.services.field_semantics import enrich_business_nature
    diagnostics["semantic_inferences"] = {
        "business_nature_filled": enrich_business_nature(candidates),
        "mode": "offline_rules",
    }
    review_only = _review_only_candidates(
        fields, configured, catalog, schema, mapped_candidates=candidates,
    )
    candidates.extend(review_only)
    stage_timings["candidate_mapping_seconds"] = round(
        time.perf_counter() - mapping_started, 4
    )
    if progress_cb:
        progress_cb("structure analysis", 0, 0, None,
                    "Checking page roles, repeated holders, signatures and source evidence…")
    structure_started = time.perf_counter()
    structure = analyze_aof_structure(
        pdf_path, page_texts, fields, candidates,
        stitch_rules=structure_config.get("stitch_rules"),
        expected_specimen_echoes=structure_config.get("expected_specimen_echoes"),
        signature_ink_threshold=structure_config.get("signature_ink_threshold"),
        photo_ink_threshold=structure_config.get("photo_ink_threshold"),
    )
    stage_timings["structure_analysis_seconds"] = round(
        time.perf_counter() - structure_started, 4
    )
    # Keep joint-holder values visible as read-only rows until the operator
    # maps them to explicit, separate Data destinations.
    existing_holder_rows = {
        (str(item.get("source_label") or "").casefold().strip(),
         str(item.get("page")), int(item.get("holder_index") or 1))
        for item in candidates
    }
    for holder_field in structure.get("holder_fields", []):
        label = str(holder_field.get("label") or "").strip()
        page_number = holder_field.get("page")
        holder_index = int(holder_field.get("holder_index") or 1)
        key = (label.casefold(), str(page_number), holder_index)
        if not label or holder_index <= 1 or key in existing_holder_rows:
            continue
        raw = next((item for item in fields
                    if str(item.get("english_label") or "").strip() == label
                    and str(item.get("page")) == str(page_number)
                    and int(item.get("holder_index") or 1) == holder_index), {})
        candidates.append({
            "field": f"{label} (Holder {holder_index})",
            "value": holder_field.get("value", ""), "page": page_number,
            "source": "Joint-holder additional field · review only",
            "source_label": label, "source_urdu_label": raw.get("urdu_label", ""),
            "target_cell": "", "target_sheet": "",
            "confidence": round(float(raw.get("pairing_confidence") or 0) * 100, 1),
            "source_bbox": holder_field.get("source_bbox"), "source_page": page_number,
            "source_method": holder_field.get("source_method", "text"),
            "section": holder_field.get("section", "Unassigned"),
            "holder_index": holder_index, "occurrence_role": "holder-specific",
            "needs_review": True, "not_found": False, "not_applicable": False,
            "ambiguous": False, "review_only": True, "validation_error": "",
            "suspicious_value": False,
        })
        existing_holder_rows.add(key)
    for page_info in structure.get("pages", []):
        page_rows = [item for item in candidates
                     if str(item.get("page")) == str(page_info.get("page"))]
        page_info["candidate_count"] = len(page_rows)
        page_info["flagged_count"] = sum(
            1 for item in page_rows
            if item.get("validation_error") or item.get("ambiguous")
            or item.get("not_found") or item.get("suspicious_value") or item.get("review_only")
        )
        checks_total = page_info["candidate_count"]
        checks_passed = page_info["candidate_count"] - page_info["flagged_count"]
        for region in (page_info.get("signature") or {}, page_info.get("photo") or {}):
            if region.get("detected") and region.get("present") is not None:
                checks_total += 1
                checks_passed += int(region.get("present") is True)
        page_info["completion_percent"] = (
            round(100 * checks_passed / checks_total, 1) if checks_total else None
        )
        page_info["review_completion_percent"] = (
            round(100 * (page_info["candidate_count"] - page_info["flagged_count"])
                  / page_info["candidate_count"], 1)
            if page_info["candidate_count"] else None
        )

    # Keep the pre-extraction routing decisions visible and attach complete
    # per-page structure/provenance to diagnostics and review candidates.
    structure["skipped_pages"] = sorted(skipped_pages)
    labels = sorted({str(item.get("english_label") or "") for item in fields
                     if str(item.get("english_label") or "").strip()})
    revision = revision_status(structure["form_fingerprint"], len(pages), labels=labels)
    structure["revision_match"] = revision
    structure["new_revision_candidate"] = not bool(revision.get("known"))
    structure["revision_learning_required"] = revision.get("status") != "approved"
    diagnostics["aof_structure"] = structure
    stage_timings["schema_mapping_seconds"] = round(
        stage_timings.get("schema_guided_recovery_seconds", 0.0)
        + stage_timings.get("candidate_mapping_seconds", 0.0)
        + stage_timings.get("structure_analysis_seconds", 0.0), 4
    )
    stage_timings["total_seconds"] = round(time.perf_counter() - pipeline_started, 4)
    diagnostics["candidate_count"] = len(candidates)
    diagnostics["review_only_candidate_count"] = len(review_only)
    diagnostics["paired_field_count"] = len(fields)
    if progress_cb:
        progress_cb("validation", len(candidates), len(candidates), 0,
                    f"Prepared {len(candidates)} Data-sheet review candidates")
    return {
        "cancelled": False,
        "pages": pages,
        "content_blocks": content_blocks,
        "fields": fields,
        "schema": schema,
        "candidates": candidates,
        "diagnostics": diagnostics,
    }

def run_pdf_extraction(pdf_path: str | Path, workbook_path: str | Path, *,
                       form_scope: str = "*", learning_store=None,
                       progress_cb=None, cancel_token=None,
                       ocr_urdu_labels: bool = False) -> dict:
    """OCR image-only pages into a temporary searchable copy, then selectively retry weak Urdu labels.

    Native-text pages remain untouched. OCR-derived candidates are explicitly
    marked for operator review; the user's original PDF is never overwritten.
    """
    import shutil
    import tempfile

    from aofdesk.services.ocr_layer import make_searchable
    from aofdesk.services.ocr import bundled_tesseract
    from aofdesk.services.engine_coordinator import (
        collect_engine_inventory, summarize_page_runs,
    )

    source = Path(pdf_path).expanduser().resolve()
    workbook = Path(workbook_path).expanduser().resolve()
    coordinator_diagnostics = {
        "mode": "coordinated_local",
        "inventory": collect_engine_inventory(),
        "ocr_page_runs": [],
        "policies": {
            "native_pdf_text": "primary source whenever selectable text exists",
            "tesseract": "mixed Urdu/English OCR with quality-triggered alternate passes",
            "indra": "independent second opinion on every scanned page when enabled and available",
            "lynxtsr": "table geometry refinement only where native table structure needs it",
            "learning_and_tiny_ai": "mapping assistance only; never auto-approves values",
            "excel_write": "review and explicit approval remain mandatory",
        },
    }
    binary = bundled_tesseract()
    tesseract = str(binary) if binary else (shutil.which("tesseract") or "tesseract")

    with tempfile.TemporaryDirectory(prefix="aofdesk-ocr-") as temporary:
        searchable_copy = Path(temporary) / "searchable-copy.pdf"
        scanned_indexes = make_searchable(
            str(source), str(searchable_copy), tesseract,
            progress_cb=progress_cb, cancel_token=cancel_token,
            engine_diagnostics=coordinator_diagnostics,
        )
        if cancel_token and cancel_token.is_cancelled():
            return {"cancelled": True}
        extraction_source = searchable_copy if scanned_indexes else source
        result = _run_pdf_extraction_searchable(
            extraction_source,
            workbook,
            form_scope=form_scope,
            learning_store=learning_store,
            progress_cb=progress_cb,
            cancel_token=cancel_token,
            ocr_urdu_labels=ocr_urdu_labels,
        )
        if result.get("cancelled"):
            return result

        scanned_pages = {index + 1 for index in scanned_indexes}
        coordinator_diagnostics["ocr_summary"] = summarize_page_runs(
            coordinator_diagnostics["ocr_page_runs"]
        )
        coordinator_diagnostics["scanned_pages"] = sorted(scanned_pages)
        coordinator_diagnostics["engines_used"] = {
            "tesseract_pages": coordinator_diagnostics["ocr_summary"]["tesseract_pages"],
            "indra_pages": coordinator_diagnostics["ocr_summary"]["indra_pages"],
            "indra_unavailable_pages": coordinator_diagnostics["ocr_summary"]["indra_unavailable_pages"],
            "ocr_disagreement_pages": coordinator_diagnostics["ocr_summary"]["disagreement_pages"],
        }
        result_diagnostics = result.setdefault("diagnostics", {})
        coordinator_diagnostics["lynxtsr_run"] = {
            "status": result_diagnostics.get("lynxtsr_status", "not_invoked"),
            "comparisons": result_diagnostics.get("lynxtsr_comparisons", []),
            "accepted_model_comparisons": sum(
                bool(item.get("model_accepted"))
                for item in result_diagnostics.get("lynxtsr_comparisons", [])
            ),
            "skipped_strong_grid_pages": result_diagnostics.get(
                "lynxtsr_skipped_strong_grid_pages", []
            ),
        }
        coordinator_diagnostics["urdu_label_ocr"] = {
            "enabled": bool(result_diagnostics.get("urdu_ocr_enabled")),
            "cache": result_diagnostics.get("urdu_ocr_cache", {}),
        }
        coordinator_diagnostics["schema_recovery_fields"] = int(
            result_diagnostics.get("schema_guided_recovery_fields", 0)
        )
        coordinator_diagnostics["tiny_ai_suggestions"] = int(
            result_diagnostics.get("tiny_ai_suggestion_count", 0)
        )
        coordinator_diagnostics["learning_rules_loaded"] = len(
            getattr(learning_store, "rules", []) or []
        )
        result_diagnostics["engine_coordinator"] = coordinator_diagnostics
        if scanned_pages:
            for block in result.get("content_blocks", []):
                if int(block.get("page") or 0) in scanned_pages:
                    block["source"] = "full_page_ocr"
                    block["needs_review"] = True
            for page in result.get("pages", []):
                if page.page_number in scanned_pages:
                    page.is_scanned = True
                    page.native_source = "OCR text layer · needs review"
            for field in result.get("fields", []):
                if int(field.get("page") or 0) in scanned_pages:
                    field["source_english"] = "ocr_layer"
                    field["source_value"] = "ocr_layer"
                    field["ocr_provenance"] = "Full-page Tesseract OCR"
                    field["needs_review"] = True
            for candidate in result.get("candidates", []):
                if int(candidate.get("page") or 0) in scanned_pages:
                    candidate["source"] = "OCR text layer · needs review"
                    candidate["ocr_provenance"] = "Full-page Tesseract OCR"
                    candidate["needs_review"] = True
                    candidate["confidence"] = min(
                        float(candidate.get("confidence") or 0), 85.0
                    )
            result.setdefault("diagnostics", {})["full_page_ocr"] = {
                "pages": sorted(scanned_pages),
                "engine": "Tesseract",
                "review_required": True,
            }
        else:
            result.setdefault("diagnostics", {})["full_page_ocr"] = {
                "pages": [],
                "engine": "not required",
                "review_required": False,
            }
        return result

