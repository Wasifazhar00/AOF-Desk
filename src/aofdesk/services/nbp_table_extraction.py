"""Offline NBP table extraction primitives for digitally generated PDFs.

English text remains sourced from the PDF text layer. Urdu OCR is delegated to
an injected crop reader so this module never performs page-wide OCR.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import re
import unicodedata
import time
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
                # Some NBP PDFs have a broken ToUnicode map: Urdu glyphs are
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


def _ocr_label(ocr_reader: Callable | None, page_number: int, bbox, hint: str = ""):
    if not ocr_reader or not bbox:
        return "", 0.0, False, []
    result = ocr_reader(page_number - 1, bbox, hint)
    if isinstance(result, dict):
        return (
            str(result.get("text", "")).strip(),
            float(result.get("confidence") or 0),
            bool(result.get("disagreement", False)),
            list(result.get("alternates") or []),
        )
    return str(result or "").strip(), 0.0, False, []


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
    parts = split_cell_scripts(page, bbox) if bbox else CellParts()
    if parts_cache is not None and key is not None:
        parts_cache[key] = parts
    return parts


def pair_table_row(page: fitz.Page, page_number: int, cells: list[tuple[str, tuple | None]],
                   row_bbox, *, ocr_reader: Callable | None = None,
                   parts_cache: dict | None = None) -> list[dict]:
    """Pair one detected row using NBP Patterns A-D; retain blank value cells."""
    cells = [(str(text or "").strip(), bbox) for text, bbox in cells if text or bbox]
    if not cells or not row_bbox:
        return []
    joined = " ".join(text for text, _ in cells).casefold()
    if any(token in joined for token in
           ("© nbp", "print date & time", "officer name", "branch manager")):
        return []
    if len(cells) == 1:
        text, _bbox = cells[0]
        match = INLINE_PATTERN.match(text)
        if not match:
            return []  # Pattern D / section heading, not a field.
        english, value, urdu = (match.group("eng").strip(), match.group("val").strip(),
                                match.group("urd").strip())
        if not english or english.casefold() in {"account opening form"}:
            return []
        parts = _cached_cell_parts(page, _bbox, parts_cache)
        ocr_conf = 0.0
        urdu_disagreement = False
        urdu_alternates = []
        source_urdu = "text" if urdu else "none"
        if parts.urdu_bbox and ocr_reader:
            urdu, ocr_conf, urdu_disagreement, urdu_alternates = _ocr_label(
                ocr_reader, page_number, parts.urdu_bbox, parts.urdu
            )
            source_urdu = "ocr" if urdu else "none"
        return [ExtractedField(
            english, urdu, value, "text", source_urdu, "text",
            page_number, row_bbox, 0.98,
            urdu_confidence=ocr_conf if source_urdu == "ocr" else None,
            urdu_disagreement=urdu_disagreement, urdu_alternates=urdu_alternates,
        ).to_dict()]
    if len(cells) == 2:
        pairs = [(0, 1)]
    elif len(cells) == 3:
        # A final label with no rendered value cell is still a real field.
        pairs = [(0, 1), (2, None)]
    elif len(cells) >= 4:
        pairs = [(0, 1), (2, 3)]
    else:
        pairs = []
    output = []
    for label_index, value_index in pairs:
        label_text, label_bbox = cells[label_index]
        value_text = cells[value_index][0] if value_index is not None else ""
        if not label_text:
            continue
        parts = _cached_cell_parts(page, label_bbox, parts_cache)
        english = parts.english or "".join(c for c in label_text if not is_urdu_char(c)).strip()
        if not english or not re.search(r"[A-Za-z]", english):
            continue
        if english.casefold().strip(" :") in {
            "section", "account opening form", "specimen signature card"
        }:
            continue
        urdu = parts.urdu or "".join(c for c in label_text if is_urdu_char(c)).strip()
        ocr_conf = 0.0
        urdu_disagreement = False
        urdu_alternates = []
        source_urdu = "text" if urdu else "none"
        if parts.urdu_bbox and ocr_reader:
            urdu, ocr_conf, urdu_disagreement, urdu_alternates = _ocr_label(
                ocr_reader, page_number, parts.urdu_bbox
            )
            source_urdu = "ocr" if urdu else "none"
        output.append(ExtractedField(
            english.strip(" :"), urdu, value_text.strip(), "text",
            source_urdu, "text", page_number, row_bbox, 0.95,
            urdu_confidence=ocr_conf if source_urdu == "ocr" else None,
            urdu_disagreement=urdu_disagreement, urdu_alternates=urdu_alternates,
        ).to_dict())
    return output


def extract_nbp_table_fields(pdf_path: str, *, ocr_reader: Callable | None = None,
                             ocr_urdu_labels: bool = False,
                             progress_cb: Callable | None = None,
                             cancel_token=None, diagnostics: dict | None = None) -> list[dict]:
    """Extract bilingual table fields without ever OCRing an entire page.

    Progress callback receives (stage, current, total, eta_seconds, message).
    Page 3 declaration prose and header/footer rows are excluded conservatively.
    """
    # English label/value extraction is native-PDF based. Urdu OCR is an
    # optional verification pass, not a prerequisite for mapping English
    # workbook fields. Running two or three Tesseract passes for every Urdu
    # label made an otherwise text-based PDF unnecessarily slow.
    if ocr_reader is None and ocr_urdu_labels:
        from aofdesk.services.urdu_bbox_ocr import ocr_urdu_bbox

        def ocr_reader(page_index, bbox, hint=""):
            return ocr_urdu_bbox(
                pdf_path, page_index, bbox, normalized_urdu_hint=hint
            )
    results = []
    with fitz.open(pdf_path) as document:
        total_pages = len(document)
        for page_index, page in enumerate(document):
            if cancel_token and cancel_token.is_cancelled():
                break
            page_no = page_index + 1
            page_started = time.perf_counter()
            # Structured native text is the source of truth; no full-page OCR.
            page_dict = page.get_text("dict")
            page_field_start = len(results)
            # This domain profile excludes the known NBP declaration page and
            # known running header/footer strings; page 4 remains eligible.
            if page_no == 3:
                if diagnostics is not None:
                    diagnostics.setdefault("pages", []).append({
                        "page": page_no,
                        "provenance": "text_layer",
                        "native_text_blocks": len(page_dict.get("blocks", [])),
                        "fields": 0,
                        "urdu_ocr_fields": 0,
                        "excluded": "NBP declaration page",
                    })
                if progress_cb:
                    progress_cb("text layer", page_no, total_pages, None,
                                f"Skipped declaration page {page_no}")
                continue
            rows = _table_rows(page)
            rows.extend(_inline_rows_from_page(page, page_dict, rows))
            # Cache per-cell character geometry. The old implementation split
            # every label cell once to count Urdu OCR work and then split it a
            # second time during pairing.
            parts_cache: dict = {}
            ocr_total = 0
            if ocr_reader is not None:
                for candidate_row in rows:
                    candidate_cells = [(text, bbox) for text, bbox in candidate_row if text or bbox]
                    if len(candidate_cells) == 2:
                        label_indexes = [0]
                    elif len(candidate_cells) >= 3:
                        label_indexes = [0, 2]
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
                        if _cached_cell_parts(page, label_bbox, parts_cache).urdu_bbox:
                            ocr_total += 1
            ocr_done = 0

            def page_ocr_reader(page_index, bbox, hint="", _ocr_total=ocr_total, _page_no=page_no):
                nonlocal ocr_done
                result = ocr_reader(page_index, bbox, hint)
                ocr_done += 1
                if progress_cb:
                    progress_cb(
                        "Urdu OCR", ocr_done, _ocr_total, None,
                        f"Urdu OCR: label {ocr_done} of {_ocr_total} on page {_page_no}",
                    )
                return result

            for row_index, row in enumerate(rows, start=1):
                if cancel_token and cancel_token.is_cancelled():
                    return results
                cells = [(text, bbox) for text, bbox in row
                         if text or bbox]
                if not cells:
                    continue
                row_bbox = _union(b for _, b in cells if b)
                if not row_bbox:
                    continue
                if row_bbox[1] < 24 or row_bbox[3] > page.rect.height - 24:
                    continue
                results.extend(pair_table_row(
                    page, page_no, cells, row_bbox,
                    ocr_reader=page_ocr_reader if ocr_reader is not None else None,
                    parts_cache=parts_cache,
                ))
                if progress_cb:
                    progress_cb("pairing", row_index, len(rows), None,
                                f"Pairing row {row_index} of {len(rows)} on page {page_no}")
            page_fields = results[page_field_start:]
            used_urdu_ocr = any(item["source_urdu"] == "ocr" for item in page_fields)
            if diagnostics is not None:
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


def map_nbp_fields_to_schema(fields: list[dict], schema: list[dict],
                             label_catalog: dict | None = None,
                             learning_store=None, form: str = "*") -> list[dict]:
    """Map paired English PDF labels to Data destinations without order guessing."""
    from aofdesk.services.learning import normalize_label
    from aofdesk.services.field_extract import is_suspicious_value

    catalog = label_catalog or {}
    prepared = []
    alias_owners: dict[str, set[str]] = {}
    context_text = " ".join(
        str(field.get("value", ""))
        for field in fields
        if normalize_label(field.get("english_label", "")) in {
            "consumersegment", "occupation", "workingas", "natureofbusiness"
        }
    ).casefold()
    business_context = any(token in context_text for token in (
        "business", "self employed", "self-employed", "sole proprietor",
        "soleproprietor", "trader", "merchant", "proprietor", "shop owner",
    ))
    for item in schema:
        target = str(item.get("target_cell", "")).strip().upper()
        value_type = str(item.get("value_type", "")).casefold()
        if value_type == "businessname" and not business_context:
            prepared.append((item, [], set(), True))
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
        for label in tuple(aliases):
            aliases.extend(catalog.get(label, []))
        if learning_store:
            for rule in learning_store.rules:
                rule_target = str(rule.get("target_cell", "")).strip().upper()
                if (rule_target == target and rule.get("form", "*") in ("*", form)
                        and rule.get("alias")):
                    aliases.append(str(rule["alias"]).strip())
        aliases = list(dict.fromkeys(alias for alias in aliases if alias))
        normalized = {normalize_label(alias) for alias in aliases if normalize_label(alias)}
        for alias in normalized:
            alias_owners.setdefault(alias, set()).add(target)
        prepared.append((item, aliases, normalized, False))

    results = []
    for item, aliases, normalized, not_applicable in prepared:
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
        matches = []
        for field in fields:
            label = normalize_label(field.get("english_label", ""))
            if label and label in normalized:
                matches.append(field)
        matches.sort(key=lambda field: (int(field.get("page", 0)), field.get("row_bbox", ())))
        occurrence = max(1, int(item.get("occurrence") or 1))
        selected = matches[occurrence - 1] if occurrence <= len(matches) else None
        target = str(item.get("target_cell", "")).strip().upper()
        target_sheet = item.get("target_sheet") or "Data"
        # Only the alias that actually matched this PDF field can make this
        # destination ambiguous. A shared generic alias (e.g. "Branch") must
        # not poison a more specific extracted label ("Branch Name").
        selected_label = normalize_label(selected.get("english_label", "")) if selected else ""
        selected_owners = [
            other for other, other_aliases, other_normalized, other_na in prepared
            if not other_na and selected_label and selected_label in other_normalized
        ]
        owner_occurrences = [
            max(1, int(other.get("occurrence") or 1))
            for other in selected_owners
        ]
        # Repeated generic labels are safe only when the workbook explicitly
        # assigns different occurrence numbers. Two destinations both asking
        # for occurrence 1 must never receive the same source field silently.
        ambiguous = (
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
                "confidence": None,
                "pairing_confidence": None,
                "needs_review": True,
                "not_found": True,
                "ambiguous": ambiguous,
                "value_type": item.get("value_type", "Text"),
                "suspicious_value": False,
            })
            continue
        value = str(selected.get("value", "") or "")
        semantic_error = _semantic_label_error(item, selected)
        value_error = _semantic_value_error(item, value) if value else ""
        validation_error = semantic_error or value_error
        if ambiguous:
            collision_error = "The same PDF label is assigned to multiple destinations without distinct occurrence rules."
            validation_error = f"{validation_error} {collision_error}".strip()
        # Keep the source evidence for correction, but do not prefill a value
        # when the label collision or banking-field validation is unsafe.
        if validation_error:
            value = ""
        pairing_confidence = float(selected.get("pairing_confidence") or 0)
        english_confidence = float(selected.get("english_confidence", 1.0))
        value_confidence = float(selected.get("value_confidence", 1.0))
        confidence = round(min(pairing_confidence, english_confidence, value_confidence) * 100, 1)
        field_key = normalize_label(item.get("field", ""))
        strict = any(token in field_key for token in ("account number", "iban", "cnic", "identity no", "date", "amount"))
        confidence_threshold = 98.0 if strict else 90.0
        results.append({
            "field": item.get("field", target),
            "value": value,
            "page": selected.get("page", "—"),
            "source": (
                "Ambiguous label mapping" if ambiguous else
                "Rejected field match" if validation_error else
                "AcroForm" if selected.get("source_value") == "acroform" else "Native PDF text"
            ),
            "source_label": selected.get("english_label", ""),
            "source_urdu_label": selected.get("urdu_label", ""),
            "source_line": f"{selected.get('english_label', '')}: {value}",
            "target_cell": target,
            "target_sheet": target_sheet,
            "confidence": confidence,
            "confidence_threshold": confidence_threshold,
            "pairing_confidence": pairing_confidence,
            "english_confidence": english_confidence,
            "value_confidence": value_confidence,
            "urdu_confidence": selected.get("urdu_confidence"),
            "urdu_disagreement": bool(selected.get("urdu_disagreement", False)),
            "urdu_alternates": selected.get("urdu_alternates") or [],
            "source_english": selected.get("source_english", "text"),
            "source_urdu": selected.get("source_urdu", "none"),
            "source_value": selected.get("source_value", "text"),
            "source_bbox": selected.get("row_bbox"),
            "source_occurrences": [
                {"page": field.get("page"), "value": field.get("value", "")}
                for field in matches
            ],
            "needs_review": True,
            "not_found": False,
            "ambiguous": ambiguous,
            "validation_error": validation_error,
            "value_type": item.get("value_type", "Text"),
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
