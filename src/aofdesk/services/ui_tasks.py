"""Background tasks for workbook setup, extraction and review support.

The task factories in this module contain no Qt widget access. They return plain
Python data so the GUI thread can apply results safely after completion.
"""
from __future__ import annotations

from pathlib import Path
from math import isfinite


def _com_initialize():
    try:
        import pythoncom
    except ImportError as exc:
        from .excel_workbook import ExcelAutomationUnavailable
        raise ExcelAutomationUnavailable(
            "Microsoft Excel automation is unavailable. Install pywin32 and Microsoft Excel, "
            "or choose the explicitly warned compatibility mode."
        ) from exc
    pythoncom.CoInitialize()
    return pythoncom


def _working_directory():
    from .portable_paths import portable_folder
    return portable_folder("Working")


def make_workbook_setup_task(source, *, native=True, working_dir=None, backup_path=None):
    """Back up, copy and inspect a workbook away from the GUI thread."""
    source_path = Path(source).expanduser().resolve()
    folder = Path(working_dir) if working_dir else _working_directory()

    def task(progress, cancel_token):
        from .backup import backup_file, cleanup_working_copies
        from .workbook import inspect_workbook
        from .template_store import install_template, template_directory
        from .portable_paths import portable_folder

        cancel_token.raise_if_cancelled()
        progress("Workbook setup", 0, 100, None, "Preparing the portable workbook template…")
        managed_folder = template_directory().resolve()
        already_managed = source_path.parent == managed_folder
        backup = Path(backup_path) if backup_path else (
            source_path if already_managed else backup_file(source_path, portable_folder("Backups"))
        )
        cancel_token.raise_if_cancelled()
        progress("Workbook setup", 8, 100, None, "Source backup is ready; copying the complete Excel workbook…")
        template_path = install_template(source_path, destination_dir=managed_folder)
        cancel_token.raise_if_cancelled()
        progress("Workbook setup", 18, 100, None, "Portable template installed; creating a separate customer working copy…")
        # Import must not launch Excel or recalculate a large workbook. A
        # byte-for-byte copy preserves every workbook feature and is immediately
        # ready for schema reading. Excel is reserved for explicit write/reset
        # operations, not file selection.
        from .workbook import prepare_working_copy_snapshot
        working = prepare_working_copy_snapshot(template_path, working_dir=folder)
        progress("Workbook setup", 82, 100, None,
                 "Exact workbook copy created without opening Excel; checking sheet metadata…")
        try:
            cancel_token.raise_if_cancelled()
            progress("Workbook inspection", 90, 100, None,
                     "Reading worksheet dimensions and form structure…")
            info = inspect_workbook(working)
            cancel_token.raise_if_cancelled()
        except Exception:
            from .backup import delete_working_copy
            delete_working_copy(working, folder)
            raise
        cleanup_working_copies(folder, keep=working)
        progress("Workbook setup", 100, 100, 0, "Protected working copy is ready.")
        return {"mode": "workbook_setup", "source": str(source_path),
                "template_path": str(template_path), "working_copy": str(working), "backup": str(backup),
                "info": info, "native": bool(native)}

    return task


def make_new_customer_task(source, previous_copy=None, *, native=True, working_dir=None):
    """Create a fresh customer copy and clear only Data destination cells."""
    source_path = Path(source).expanduser().resolve()
    previous = Path(previous_copy).expanduser().resolve() if previous_copy else None
    folder = Path(working_dir) if working_dir else _working_directory()

    def task(progress, cancel_token):
        from .backup import cleanup_working_copies, delete_working_copy
        from .workbook import (
            prepare_working_copy_snapshot, clear_customer_values_ooxml,
        )
        from .workbook_data import read_data_extraction_schema, read_extraction_schema

        cancel_token.raise_if_cancelled()
        progress("New customer setup", 0, 0, None, "Reading the Data master-field destinations…")
        schema = read_data_extraction_schema(
            source_path, read_extraction_schema(source_path)
        )
        cells = list(dict.fromkeys(
            str(item.get("target_cell", "")).strip().upper()
            for item in schema if item.get("target_cell")
        ))
        if not cells:
            raise ValueError(
                "No Data destination cells were found. The current customer session was not changed."
            )
        cancel_token.raise_if_cancelled()
        working = None
        try:
            # Reset only the Data worksheet cells in the isolated copy. This
            # preserves every form sheet and avoids launching Excel just to
            # create a clean customer session.
            working = prepare_working_copy_snapshot(source_path, working_dir=folder)
            clear_customer_values_ooxml(working, cells)
        except Exception:
            if working:
                delete_working_copy(working, folder)
            raise
        try:
            cancel_token.raise_if_cancelled()
        except Exception:
            delete_working_copy(working, folder)
            raise
        cleanup_working_copies(folder, keep=working)
        if previous and previous != working.resolve():
            delete_working_copy(previous, folder)
        progress("New customer setup", 1, 1, 0,
                 f"Fresh working copy ready; cleared {len(cells)} Data value cell(s).")
        return {"mode": "new_customer", "source": str(source_path),
                "working_copy": str(working), "schema": schema,
                "cells": cells, "native": bool(native)}

    return task


def make_form_discovery_task(workbook_path, selected_sheets, schema):
    """Inspect workbook formula dependencies away from the GUI thread."""
    source = str(Path(workbook_path).expanduser().resolve())
    names = list(selected_sheets)
    fields = [dict(item) for item in (schema or [])]

    def task(progress, cancel_token):
        from .form_field_discovery import find_data_fields_used_by_sheets
        from .workbook_data import read_data_extraction_schema, read_extraction_schema
        cancel_token.raise_if_cancelled()
        progress("Form dependency scan", 0, 0, None,
                 f"Loading Data fields and scanning {len(names)} selected form sheet(s)…")
        if not fields:
            fields.extend(read_data_extraction_schema(
                source, read_extraction_schema(source)
            ))
        if not fields:
            raise ValueError("No required fields were detected on the Data master sheet.")
        result = find_data_fields_used_by_sheets(source, names, fields)
        cancel_token.raise_if_cancelled()
        progress("Form dependency scan", 1, 1, 0,
                 f"Inspected {result['formula_count']} formulas.")
        return {"mode": "form_discovery", "result": result, "schema": fields}

    return task


def make_candidate_write_task(workbook_path, candidates, *, native=True):
    """Mirror extracted candidates into the app-owned review sheet in a worker."""
    source = str(Path(workbook_path).expanduser().resolve())
    snapshot = [dict(item) for item in candidates]

    def task(progress, cancel_token):
        cancel_token.raise_if_cancelled()
        progress("Review workbook sync", 0, 0, None,
                 "Updating only the review worksheet; Excel will not be launched…")
        from .workbook import write_extraction_candidates
        write_extraction_candidates(source, snapshot)
        progress("Review workbook sync", 1, 1, 0,
                 "Review evidence sheet updated; Data values remain unchanged.")
        return {"mode": "candidate_write", "saved": True}

    return task


def make_legacy_extraction_task(pdf_path, workbook_path, form_scope, scopes,
                                learning_store, identity_baseline, *,
                                native_workbook=True):
    """Run the legacy PDF/OCR/mapping path and review-sheet sync in a worker."""
    pdf = str(Path(pdf_path).expanduser().resolve())
    workbook = str(Path(workbook_path).expanduser().resolve()) if workbook_path else None
    selected_scope = str(form_scope or "*").strip()
    available_scopes = list(scopes)
    baseline = dict(identity_baseline or {})

    def task(progress, cancel_token):
        from .pdf_reader import extract_pdf
        from .ocr import ocr_pdf_pages_data, ocr_pdf_region_data
        from .field_extract import (
            extract_labeled_candidates, extract_from_workbook_schema,
            is_suspicious_value, detect_form_scope,
        )
        from .workbook_data import (
            read_urdu_character_map, normalize_urdu_text, read_extraction_schema,
            read_data_extraction_schema, read_label_catalog,
        )
        from .learning import normalize_label
        from .reconcile import candidates_to_identity, compare_identity_sources
        from .applicants import review_applicant_structure
        from .validation import confidence_requires_review

        cancel_token.raise_if_cancelled()
        progress("Document text extraction", 0, 0, None, "Reading native document text and checking scanned pages…")
        pages = extract_pdf(pdf)
        cancel_token.raise_if_cancelled()
        pending_ocr = [index for index, page in enumerate(pages) if page.is_scanned]
        ocr_errors = []

        def report_ocr_progress(done, total, page_index, succeeded):
            cancel_token.raise_if_cancelled()
            state = "read" if succeeded else "needs manual review"
            progress("Offline page OCR", done, total, None,
                     f"Page {page_index + 1} {state} · {done} of {total} scanned pages.")

        ocr_results, ocr_failures = ocr_pdf_pages_data(
            pdf, pending_ocr, max_workers=2, progress_callback=report_ocr_progress,
        )
        ocr_pages = 0
        for index in pending_ocr:
            cancel_token.raise_if_cancelled()
            if index in ocr_results:
                result = ocr_results[index]
                pages[index].ocr_text = result["text"]
                pages[index].ocr_confidence = result["mean_word_confidence"]
                pages[index].low_confidence_words = result.get("low_confidence_words", 0)
                ocr_pages += 1
            else:
                ocr_errors.append(
                    "Page " + str(index + 1) + ": " + ocr_failures.get(index, "OCR failed")
                )

        detected_scope = "*"
        schema = []
        if workbook:
            progress("Workbook schema matching", 0, 0, None,
                     "Loading the authoritative Data fields and label catalogue…")
            detected_scope = detect_form_scope(pages, available_scopes)
            effective_scope = (
                detected_scope if selected_scope in ("", "*") and detected_scope != "*"
                else selected_scope
            )
            char_map = read_urdu_character_map(workbook)
            for page in pages:
                page.text = normalize_urdu_text(page.text, char_map)
                page.ocr_text = normalize_urdu_text(page.ocr_text, char_map)
            schema = read_data_extraction_schema(
                workbook, read_extraction_schema(workbook)
            )
            if not schema:
                return {"mode": "legacy_result", "result": {
                    "pages": pages, "schema": [], "candidates": [], "fields": [],
                    "master_identity": {}, "ocr_pages": ocr_pages,
                    "ocr_errors": ocr_errors, "no_schema": True,
                    "detected_scope": detected_scope,
                }}
            catalog = read_label_catalog(workbook)
            candidates = extract_from_workbook_schema(
                pages, schema, catalog, learning_store, effective_scope
            )
            # Snapshot the existing Data values before review. The comparison is
            # read-only and later updates still require explicit operator approval.
            existing_by_target = {
                (str(item.get("target_sheet") or "Data").casefold(),
                 str(item.get("target_cell") or "").replace("$", "").upper()): item.get("data_value")
                for item in schema if item.get("target_cell")
            }
            for candidate in candidates:
                key = (
                    str(candidate.get("target_sheet") or "Data").casefold(),
                    str(candidate.get("target_cell") or "").replace("$", "").upper(),
                )
                candidate["existing_excel_value"] = existing_by_target.get(key)
        else:
            effective_scope = selected_scope
            candidates = extract_labeled_candidates(pages, learning_store, effective_scope)

        # Rule matches only update in-memory hit counters; persist them once
        # after all pages and fields have been processed.
        flush_usage = getattr(learning_store, "flush_usage_stats", None)
        if callable(flush_usage):
            flush_usage()

        cancel_token.raise_if_cancelled()
        incoming = candidates_to_identity([
            item for item in candidates
            if not confidence_requires_review(
                item.get("source"), item.get("confidence"),
                item.get("low_confidence_words", 0),
            )
        ])
        identity_keys = ("account_number", "cif", "cnic")
        master_identity = candidates_to_identity([
            {
                **item,
                "value": item.get("existing_excel_value"),
                "not_found": False,
                "ambiguous": False,
            }
            for item in candidates
            if not item.get("review_only")
        ])
        reconciliation = compare_identity_sources(
            master_identity, incoming, baseline
        )
        new_baseline = baseline
        if (
            (not reconciliation or not reconciliation.get("blocked"))
            and any(incoming.get(key) for key in identity_keys)
        ):
            new_baseline = incoming

        active_scope = effective_scope
        rule_warnings = []
        for rule in list(getattr(learning_store, "rules", [])):
            cancel_token.raise_if_cancelled()
            anchor = rule.get("region_anchor")
            if (not anchor or active_scope in ("", "*")
                    or rule.get("form", "*") != active_scope):
                continue
            target_cell = str(rule.get("target_cell", "")).strip().upper()
            candidate = next((item for item in candidates
                              if str(item.get("target_cell", "")).strip().upper() == target_cell
                              and target_cell), None)
            if candidate is None:
                continue
            try:
                region_page = int(anchor.get("page_index", 0))
                if region_page < 0 or region_page >= len(pages):
                    continue
                expected_alias = normalize_label(rule.get("alias", ""))
                page_evidence = normalize_label(
                    pages[region_page].text + " " + pages[region_page].ocr_text
                )
                if expected_alias and expected_alias not in page_evidence:
                    continue
                region_rect = tuple(anchor.get("rect", []))
                region_result = ocr_pdf_region_data(pdf, region_page, region_rect)
                expected_size = anchor.get("page_size", [])
                actual_size = region_result.get("page_size", [])
                if expected_size and (
                    len(expected_size) != 2 or len(actual_size) != 2
                    or any(
                        abs(float(a) - float(b)) / max(float(a), 1.0) > 0.03
                        for a, b in zip(expected_size, actual_size, strict=True)
                    )
                ):
                    continue
                value = " ".join(str(region_result.get("text", "")).split()).strip()
                if value:
                    candidate["value"] = value
                    candidate["page"] = region_page + 1
                    candidate["source"] = "Learned region OCR"
                    candidate["confidence"] = region_result.get("mean_word_confidence")
                    candidate["not_found"] = False
                    candidate["suspicious_value"] = is_suspicious_value(value)
                    candidate["region_anchor"] = anchor
            except Exception as exc:
                rule_warnings.append(str(exc))

        applicant_review = review_applicant_structure(candidates, effective_scope)
        cancel_token.raise_if_cancelled()
        write_warning = ""
        if workbook:
            try:
                from .workbook import write_extraction_candidates
                write_extraction_candidates(workbook, candidates)
            except Exception as exc:
                write_warning = "Could not update the AOF_Extraction sheet: " + str(exc)

        progress("Review preparation", len(candidates), max(len(candidates), 1), 0,
                 f"Prepared {len(candidates)} candidate field(s) for operator review.")
        return {"mode": "legacy_result", "result": {
            "pages": pages, "schema": schema, "candidates": candidates,
            "fields": [], "master_identity": {}, "ocr_pages": ocr_pages,
            "ocr_errors": ocr_errors, "detected_scope": detected_scope,
            "effective_scope": effective_scope,
            "identity_reconciliation": reconciliation,
            "customer_identity_baseline": new_baseline,
            "applicant_review": applicant_review,
            "rule_warnings": rule_warnings, "write_warning": write_warning,
            "no_schema": False,
        }}

    return task


def make_approximate_pdf_render_task(html, destination, sheet_count):
    """Render the explicitly approximate HTML preview to PDF away from the UI."""
    output = Path(destination).expanduser().resolve()
    markup = str(html)

    def task(progress, cancel_token):
        from PySide6.QtGui import QTextDocument
        from PySide6.QtPrintSupport import QPrinter

        cancel_token.raise_if_cancelled()
        progress("Approximate PDF rendering", 0, 0, None,
                 "Rendering the reconstructed workbook pages…")
        temporary = output.with_name(output.stem + ".aofdesk-tmp" + output.suffix)
        try:
            temporary.unlink(missing_ok=True)
            document = QTextDocument()
            document.setHtml(markup)
            printer = QPrinter(QPrinter.PrinterMode.HighResolution)
            printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
            printer.setOutputFileName(str(temporary))
            print_document = getattr(document, "print_", None) or getattr(document, "print", None)
            if print_document is None:
                raise RuntimeError("This PySide6 build does not expose QTextDocument's print method.")
            print_document(printer)
            if not temporary.is_file() or temporary.stat().st_size < 100:
                raise RuntimeError("The approximate PDF renderer did not create a valid output file.")
            import os
            os.replace(temporary, output)
        except Exception:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
            raise
        progress("Approximate PDF rendering", 1, 1, 0,
                 f"Rendered {int(sheet_count)} selected sheet(s).")
        return {"mode": "pdf_export_approx", "path": str(output)}

    return task



def make_read_corrections_task(workbook_path):
    """Read operator-entered correction cells without blocking the review window."""
    source = str(Path(workbook_path).expanduser().resolve())

    def task(progress, cancel_token):
        from .workbook import read_extraction_corrections
        cancel_token.raise_if_cancelled()
        progress("Read verified corrections", 0, 0, None,
                 "Reading operator-entered values from AOF_Extraction…")
        corrections = read_extraction_corrections(source)
        cancel_token.raise_if_cancelled()
        progress("Read verified corrections", 1, 1, 0,
                 f"Found {len(corrections)} verified correction(s).")
        return {"mode": "load_corrections", "corrections": corrections}

    return task


def make_print_render_task(html, printer):
    """Render prepared print markup off the UI thread after the native dialog closes."""
    markup = str(html)

    def task(progress, cancel_token):
        from PySide6.QtGui import QTextDocument
        cancel_token.raise_if_cancelled()
        progress("Print rendering", 0, 0, None,
                 "Preparing the selected pages for the Windows print system…")
        document = QTextDocument()
        document.setHtml(markup)
        print_document = getattr(document, "print_", None) or getattr(document, "print", None)
        if print_document is None:
            raise RuntimeError("This PySide6 build does not expose QTextDocument's print method.")
        print_document(printer)
        progress("Print rendering", 1, 1, 0,
                 "The print job was sent to the Windows print system.")
        return {"mode": "print_render"}

    return task



def _validated_region_rect(rect, page_size):
    """Return a finite, positive rectangle fully inside its PDF page, or None."""
    try:
        values = [float(value) for value in rect]
        width, height = (float(value) for value in page_size)
    except (TypeError, ValueError, OverflowError):
        return None
    if len(values) != 4 or not all(isfinite(value) for value in values):
        return None
    if not isfinite(width) or not isfinite(height) or width <= 0 or height <= 0:
        return None
    x0, y0, x1, y1 = values
    if x0 < 0 or y0 < 0 or x1 <= x0 or y1 <= y0:
        return None
    if x1 > width or y1 > height:
        return None
    return values


def make_region_anchor_preview_task(pdf_path, form, rules):
    """Find exact page-layout matches for saved region rules off the GUI thread."""
    source = str(Path(pdf_path).expanduser().resolve())
    selected_form = str(form or "*")
    rule_snapshot = [dict(rule) for rule in (rules or []) if isinstance(rule, dict)]

    def task(progress, cancel_token):
        import fitz
        from .learning import LabelLearningStore

        cancel_token.raise_if_cancelled()
        rules_by_fingerprint = {}
        for rule in rule_snapshot:
            anchor = rule.get("region_anchor") or {}
            fingerprint = str(anchor.get("template_fingerprint") or "")
            if (not fingerprint or not rule.get("enabled", True)
                    or rule.get("form", "*") not in ("*", selected_form)):
                continue
            rules_by_fingerprint.setdefault(fingerprint, []).append(rule)

        matches = []
        with fitz.open(source) as document:
            total = max(len(document), 1)
            for page_index, page in enumerate(document):
                cancel_token.raise_if_cancelled()
                page_size = [float(page.rect.width), float(page.rect.height)]
                fingerprint = LabelLearningStore.page_template_fingerprint(
                    page_size, page.get_text("text")
                )
                for rule in rules_by_fingerprint.get(fingerprint, ()):
                    cancel_token.raise_if_cancelled()
                    anchor = rule.get("region_anchor") or {}
                    normalized_rect = _validated_region_rect(
                        anchor.get("rect") or [], page_size
                    )
                    if normalized_rect is None:
                        continue
                    matches.append({
                        "page_index": page_index, "rect": normalized_rect,
                        "page_size": page_size, "template_fingerprint": fingerprint,
                        "alias": str(rule.get("alias", "")),
                        "field": str(rule.get("field", "")),
                        "target_sheet": str(rule.get("target_sheet") or "Data"),
                        "target_cell": str(rule.get("target_cell", "")),
                        "form": str(rule.get("form") or "*"),
                    })
                progress(
                    "Saved region scan", page_index + 1, total, None,
                    f"Checked page {page_index + 1} of {len(document)} for exact saved-layout matches.",
                )
        cancel_token.raise_if_cancelled()
        return {"mode": "region_anchor_preview", "source": source,
                "form": selected_form, "matches": matches}

    return task


def make_startup_asset_check_task(*, frozen=False):
    """Verify bundled assets and offline OCR readiness without blocking startup."""
    check_manifest = bool(frozen)

    def task(progress, cancel_token):
        from .asset_integrity import verify_asset_manifest
        from .ocr import validate_bundled_ocr_assets

        cancel_token.raise_if_cancelled()
        progress("Package integrity", 0, 0, None,
                 "Checking bundled application files and their integrity…")
        asset_errors = verify_asset_manifest() if check_manifest else []
        cancel_token.raise_if_cancelled()
        progress("Offline OCR resources", 0, 0, None,
                 "Checking bundled Tesseract and English/Urdu language resources…")
        ocr_warnings = validate_bundled_ocr_assets()
        cancel_token.raise_if_cancelled()
        progress("Startup checks", 1, 1, 0, "Offline resource checks completed.")
        return {
            "mode": "startup_assets",
            "asset_errors": asset_errors,
            "ocr_warnings": ocr_warnings,
        }

    return task
