"""Document extraction quality checks, operator exports and append-only batch register helpers."""
from __future__ import annotations

import csv
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from xml.sax.saxutils import escape

from .excel_safety import csv_safe_value, set_openpyxl_literal_value


AOF_PAGE_COUNTS = frozenset(range(2, 7))
DEFAULT_REQUIRED_FIELDS: tuple[str, ...] = ()


def _key(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").casefold()).strip()


def classify_aof_document(page_texts: list[str]) -> dict:
    """Classify supported AOF PDFs and describe their likely content sections."""
    count = len(page_texts)
    joined = "\n".join(page_texts).casefold()
    markers = ("account opening form", "account opening")
    matched = [marker for marker in markers if marker in joined]
    has_aof_heading = bool(re.search(r"account\s+opening(?:\s+form)?", joined))
    if count not in AOF_PAGE_COUNTS or not has_aof_heading:
        return {"document_type": "unsupported", "page_count": count,
                "confidence": 0.0, "matched_markers": matched, "sections": []}
    sections = []
    for index, text in enumerate(page_texts, start=1):
        lower = text.casefold()
        tags = []
        if any(term in lower for term in ("customer information", "account information",
                                           "next of kin", "nok", "cnic", "date of birth")):
            tags.append("customer/account information")
        if any(term in lower for term in ("terms and conditions", "terms & conditions",
                                           "declaration", "undertaking")):
            tags.append("terms and declarations")
        if any(term in lower for term in ("specimen signature", "signature card",
                                           "specimen sign")):
            tags.append("specimen/signature")
        sections.append({"page": index, "sections": tags or ["other AOF content"]})
    return {"document_type": "AOF", "page_count": count,
            "confidence": min(1.0, 0.75 + 0.05 * len(matched)),
            "matched_markers": matched, "sections": sections}


def analyze_aof_candidates(candidates: list[dict], schema: list[dict] | None = None,
                           required_fields: list[str] | None = None) -> dict:
    """Find cross-page duplicate destinations and required-field omissions."""
    if required_fields is None:
        required = {
            _key(item.get("field"))
            for item in (schema or [])
            if item.get("required") is True and str(item.get("field") or "").strip()
        }
    else:
        required = {_key(value) for value in required_fields}
    by_field: dict[tuple[str, int], list[dict]] = {}
    for item in candidates:
        if item.get("review_only"):
            continue
        key = _key(item.get("field"))
        holder = int(item.get("holder_index") or 1)
        if key:
            by_field.setdefault((key, holder), []).append(item)
    duplicates = []
    for (field, holder), rows in by_field.items():
        occurrences = []
        for row in rows:
            if str(row.get("value") or "").strip():
                occurrences.append({"page": row.get("page", "?"), "value": row.get("value")})
            for source in row.get("source_occurrences") or []:
                if int(source.get("holder_index") or holder) != holder:
                    continue
                if str(source.get("value") or "").strip():
                    occurrences.append({"page": source.get("page", "?"), "value": source.get("value")})
        unique = {(str(item["page"]), _key(item["value"])): item for item in occurrences}
        populated = list(unique.values())
        distinct_pages = {str(item["page"]) for item in populated}
        if len(populated) > 1 and len(distinct_pages) > 1:
            values = {_key(item["value"]) for item in populated}
            pages = sorted(distinct_pages)
            details = {"field": field, "holder_index": holder, "pages": pages}
            if len(values) > 1:
                duplicates.append({**details, "values": [str(item["value"]) for item in populated],
                                   "type": "conflicting duplicate"})
            else:
                duplicates.append({**details, "values": [str(populated[0]["value"])],
                                   "type": "repeated value"})
    completeness = []
    schema = schema or []
    for item in schema:
        name = str(item.get("field") or "").strip()
        if not name or _key(name) not in required:
            continue
        rows = by_field.get((_key(name), 1), [])
        if not rows or not any(
            row.get("not_applicable")
            or (str(row.get("value") or "").strip() and not row.get("not_found"))
            for row in rows
        ):
            completeness.append(name)
    def unresolved(item: dict) -> bool:
        missing_value = (
            not item.get("review_only") and not item.get("not_applicable")
            and not str(item.get("value") or "").strip()
        )
        return bool(
            item.get("validation_error") or item.get("ambiguous")
            or item.get("suspicious_value") or item.get("not_found")
            or item.get("value_missing") or missing_value
        )

    flagged = [item for item in candidates if unresolved(item)]
    # N/A and review-only detections are resolved/ignored, not successful extractions.
    passed_count = sum(
        1 for item in candidates
        if not item.get("review_only") and not item.get("not_applicable")
        and not unresolved(item)
    )
    conflicting_duplicates = [
        item for item in duplicates if item.get("type") == "conflicting duplicate"
    ]
    repeated_fields = [
        item for item in duplicates if item.get("type") == "repeated value"
    ]
    return {
        "duplicate_fields": duplicates,
        "conflicting_duplicates": conflicting_duplicates,
        "repeated_fields": repeated_fields,
        "missing_required": completeness,
        # Preserve the legacy key, but count only genuinely unflagged candidates.
        "passed_count": passed_count,
        "validated_count": passed_count,
        "conflicting_duplicate_count": len(conflicting_duplicates),
        "repeated_field_count": len(repeated_fields),
        "flagged_count": len(flagged),
        "candidate_count": len(candidates),
        "extracted_count": sum(1 for r in candidates if str(r.get("value") or "").strip()),
        "flagged": [{"field": r.get("field", ""), "page": r.get("page", ""),
                     "issues": r.get("validation_error") or
                     ("Ambiguous match" if r.get("ambiguous") else
                      "Not found" if r.get("not_found") else
                      "Value not recognized" if r.get("value_missing") or not str(r.get("value") or "").strip()
                      else "Suspicious value")}
                    for r in flagged],
    }


def auto_accept_eligible(candidate: dict, threshold: float) -> bool:
    """Only opt-in native text can auto-accept; OCR never auto-accepts."""
    source = str(candidate.get("source") or "").casefold()
    try:
        score = float(candidate.get("confidence"))
        limit = float(threshold)
    except (TypeError, ValueError):
        return False
    return bool("native pdf text" in source or source == "text") and score >= limit and not any(
        (candidate.get("validation_error"), candidate.get("ambiguous"),
         candidate.get("not_found"), candidate.get("suspicious_value"),
         candidate.get("review_only"), candidate.get("urdu_disagreement"))
    )


def export_candidates(path: str | Path, candidates: list[dict], *, format_name: str | None = None) -> Path:
    target = Path(path)
    kind = (format_name or target.suffix.lstrip(".")).casefold()
    fields = ("field", "value", "page", "source", "source_label", "confidence",
              "target_sheet", "target_cell", "validation_error", "needs_review")
    records = [{key: item.get(key, "") for key in fields} for item in candidates]
    target.parent.mkdir(parents=True, exist_ok=True)
    if kind == "json":
        target.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    elif kind == "csv":
        with target.open("w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows([
                {key: csv_safe_value(value) for key, value in record.items()}
                for record in records
            ])
    else:
        raise ValueError("Export format must be CSV or JSON.")
    return target


def write_reconciliation_report(path: str | Path, analysis: dict,
                                document_name: str = "AOF PDF") -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(target), pagesize=A4, rightMargin=36,
                            leftMargin=36, topMargin=36, bottomMargin=36)
    styles = getSampleStyleSheet()
    story = [Paragraph("AOF Desk — Reconciliation Report", styles["Title"]),
             Paragraph(escape(str(document_name)), styles["Heading2"]),
             Paragraph("Generated locally: " + datetime.now().astimezone().isoformat(timespec="minutes"),
                       styles["Normal"]), Spacer(1, 12)]
    summary = [["Measure", "Count"],
               ["Fields considered", str(analysis.get("candidate_count", 0))],
               ["Values extracted", str(analysis.get("extracted_count", 0))],
               ["Candidates without flags", str(analysis.get("passed_count", analysis.get("validated_count", 0)))],
               ["Flagged candidates", str(analysis.get("flagged_count", 0))],
               ["Missing required", str(len(analysis.get("missing_required", [])))],
               ["Conflicting duplicate fields", str(analysis.get("conflicting_duplicate_count", sum(
                   1 for item in analysis.get("duplicate_fields", [])
                   if item.get("type") == "conflicting duplicate"
               )))],
               ["Consistent repeated fields", str(analysis.get("repeated_field_count", sum(
                   1 for item in analysis.get("duplicate_fields", [])
                   if item.get("type") == "repeated value"
               )))]]
    table = Table(summary, colWidths=[300, 150])
    table.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef7")),
                               ("GRID", (0, 0), (-1, -1), .4, colors.grey),
                               ("PADDING", (0, 0), (-1, -1), 7)]))
    story.extend([table, Spacer(1, 12), Paragraph("Items requiring attention", styles["Heading2"])])
    rows = [["Field", "Page", "Issue"]]
    rows.extend([[str(x.get("field", "")), str(x.get("page", "")),
                  str(x.get("issues", ""))] for x in analysis.get("flagged", [])[:10]])
    rows.extend([[x, "—", "Required field missing"] for x in analysis.get("missing_required", [])])
    conflicts = analysis.get("conflicting_duplicates")
    if conflicts is None:
        conflicts = [item for item in analysis.get("duplicate_fields", [])
                     if item.get("type") == "conflicting duplicate"]
    rows.extend([[x.get("field", ""), ", ".join(x.get("pages", [])),
                  "Conflicting values across pages"] for x in conflicts[:6]])
    if len(rows) == 1:
        rows.append(["None", "—", "No flagged items"])
    detail = Table(rows, colWidths=[150, 60, 240], repeatRows=1)
    detail.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef7")),
                                ("GRID", (0, 0), (-1, -1), .4, colors.grey),
                                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                ("PADDING", (0, 0), (-1, -1), 5)]))
    story.append(detail)
    repeated = analysis.get("repeated_fields") or []
    if repeated:
        story.extend([Spacer(1, 12),
                      Paragraph("Consistent repeated values (informational)", styles["Heading2"])])
        repeated_rows = [["Field", "Pages", "Status"]]
        repeated_rows.extend([
            [item.get("field", ""), ", ".join(item.get("pages", [])),
             "Same value repeated; no conflict detected"]
            for item in repeated[:10]
        ])
        repeated_table = Table(repeated_rows, colWidths=[150, 60, 240], repeatRows=1)
        repeated_table.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef7")),
                                            ("GRID", (0, 0), (-1, -1), .4, colors.grey),
                                            ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                            ("PADDING", (0, 0), (-1, -1), 5)]))
        story.append(repeated_table)
    doc.build(story)
    return target


def _batch_field_header(item: dict, *, duplicate: bool, ordinal: int) -> str:
    field = str(item.get("field") or "").strip()
    if not duplicate:
        return field
    role = str(item.get("applicant_role") or item.get("occurrence_role") or "Applicant").strip()
    sheet = str(item.get("target_sheet") or "Data").strip()
    cell = str(item.get("target_cell") or "").strip().upper()
    holder = item.get("holder_index") or 1
    suffix = f"{role} · {sheet}!{cell} · holder {holder}"
    if ordinal > 1:
        suffix += f" · occurrence {ordinal}"
    return f"{field} [{suffix}]"


def append_batch_register(workbook_path: str | Path, candidates: list[dict],
                          source_pdf: str | Path, *, timestamp: str | None = None) -> Path:
    """Append only explicitly approved candidates, preserving repeated applicant fields."""
    import os
    import uuid
    import zipfile

    path = Path(workbook_path).expanduser().resolve()
    if not candidates:
        raise ValueError("There are no approved candidates to append.")
    from .field_extract import contains_urdu, is_suspicious_value
    from .validation import confidence_requires_review, validate_candidate_value

    for item in candidates:
        if item.get("_operator_approved") is not True:
            raise ValueError("Batch register rejected a candidate without explicit operator approval.")
        manual_verified = bool(item.get("manual_verified"))
        value = str(item.get("value") or "").strip()
        if (item.get("review_only") or item.get("ambiguous") or item.get("not_applicable")
                or (item.get("recovery_conflict") or item.get("urdu_disagreement")
                    or item.get("pairing_warning") or item.get("applicability_hint")
                    or item.get("validation_error") or item.get("not_found"))
                and not manual_verified
                or not value or contains_urdu(value) or is_suspicious_value(value)):
            raise ValueError("Batch register rejected an unresolved, unsafe, or empty candidate.")
        if confidence_requires_review(item.get("source"), item.get("confidence"),
                item.get("low_confidence_words", 0)) and not manual_verified:
            raise ValueError("Batch register rejected an unverified OCR candidate.")
        threshold = item.get("confidence_threshold")
        if threshold is not None and not manual_verified:
            try:
                if float(item.get("confidence")) < float(threshold):
                    raise ValueError("Batch register rejected a candidate below its pairing threshold.")
            except (TypeError, ValueError) as exc:
                if isinstance(exc, ValueError) and "pairing threshold" in str(exc):
                    raise
                raise ValueError("Batch register rejected an unscored candidate below its pairing threshold.") from exc
        if not str(item.get("field") or "").strip() or not str(item.get("target_cell") or "").strip():
            raise ValueError("Batch register candidate is missing its Data field or destination.")
        validation = validate_candidate_value(
            item.get("field", ""), value, item.get("value_type")
        )
        if not validation["valid"]:
            raise ValueError("Batch register rejected an invalid candidate: " + " ".join(validation["issues"]))
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        wb = load_workbook(path, keep_vba=path.suffix.casefold() == ".xlsm")
    else:
        wb = Workbook()
    temporary = path.with_name(f".{path.stem}.{uuid.uuid4().hex}.tmp{path.suffix}")
    try:
        sheet_name = "AOF_Batch_Register"
        if sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
        elif (len(wb.sheetnames) == 1 and wb.active.max_row == 1
              and wb.active.max_column == 1 and wb.active["A1"].value is None):
            ws = wb.active
            ws.title = sheet_name
        else:
            ws = wb.create_sheet(sheet_name)
        ws.sheet_state = "visible"
        record = {"Processed At": timestamp or datetime.now(timezone.utc).isoformat(),
                  "Source PDF": Path(source_pdf).name}
        counts, seen = {}, {}
        for item in candidates:
            field = str(item.get("field") or "").strip()
            counts[field] = counts.get(field, 0) + 1
        for item in candidates:
            field = str(item.get("field") or "").strip()
            seen[field] = seen.get(field, 0) + 1
            header = _batch_field_header(item, duplicate=counts[field] > 1, ordinal=seen[field])
            if header in record:
                raise ValueError(f"Duplicate batch-register column could not be disambiguated: {header}")
            record[header] = str(item.get("value") or "")
        headers = [ws.cell(1, col).value for col in range(1, ws.max_column + 1)]
        if not headers or all(value is None for value in headers):
            headers = list(record)
            for col, name in enumerate(headers, start=1):
                set_openpyxl_literal_value(ws.cell(1, col), name)
        else:
            headers = [str(value) for value in headers if value is not None]
            for name in record:
                if name not in headers:
                    headers.append(name)
                    set_openpyxl_literal_value(ws.cell(1, len(headers)), name)
        row = ws.max_row + 1
        for col, name in enumerate(headers, start=1):
            set_openpyxl_literal_value(ws.cell(row, col), record.get(name, ""))
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        wb.save(temporary)
    finally:
        wb.close()
    try:
        with zipfile.ZipFile(temporary, "r") as archive:
            bad_member = archive.testzip()
            if bad_member:
                raise OSError(f"Batch register package verification failed at {bad_member}.")
        check = load_workbook(temporary, read_only=True, data_only=True,
                              keep_vba=temporary.suffix.casefold() == ".xlsm")
        try:
            if "AOF_Batch_Register" not in check.sheetnames:
                raise OSError("Batch register worksheet was not saved.")
        finally:
            check.close()
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
    return path


def export_learning_audit(path: str | Path, audit: list[dict],
                          candidates: list[dict] | None = None) -> Path:
    """Export learning events and extraction provenance without PDF contents."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    columns = ["record_type", "timestamp", "action", "approved_by", "alias", "field",
               "form", "target_cell", "source", "page", "confidence", "validation_error",
               "update_count", "clear_count", "field_count", "save_mode"]
    with target.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for event in audit:
            row = {key: event.get(key, "") for key in columns}
            row["record_type"] = "learning_audit"
            writer.writerow({key: csv_safe_value(value) for key, value in row.items()})
        for item in candidates or []:
            writer.writerow({"record_type": "extraction_provenance",
                             "field": item.get("field", ""),
                             "source": item.get("source", ""),
                             "page": item.get("page", ""),
                             "confidence": item.get("confidence", ""),
                             "validation_error": item.get("validation_error", "")})
    return target
