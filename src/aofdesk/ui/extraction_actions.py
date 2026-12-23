"""Extraction review actions separated from the main desktop window."""
from pathlib import Path
from PySide6.QtWidgets import QDialog, QMessageBox
from PySide6.QtCore import Qt

from aofdesk.ui.pdf_region_dialog import PDFRegionDialog

from aofdesk.services.ocr import ocr_pdf_region_data
from aofdesk.services.field_extract import is_suspicious_value
from aofdesk.services.error_guidance import explain_error
from aofdesk.services.learning import LabelLearningStore


def select_pdf_region(window):
    """Select a PDF region on the UI thread, then perform OCR in a worker."""
    if not window.pdf_path:
        QMessageBox.information(window, "Select document", "Choose the source document first.")
        return
    if Path(window.pdf_path).suffix.casefold() not in {
        ".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp",
    }:
        QMessageBox.information(
            window, "Area OCR unavailable",
            "Area selection is available for PDFs and images. For Word documents, "
            "correct the extracted value directly in the review table.",
        )
        return
    row = window.candidate_table.currentRow()
    if row < 0 or row >= len(window.candidates):
        QMessageBox.information(window, "Select a field", "First click the field row that was not detected or needs correction.")
        return
    candidate = window.candidates[row]
    page_hint = candidate.get("page")
    initial_page = int(page_hint) if str(page_hint or "").strip().isdigit() else 1
    dialog = PDFRegionDialog(str(window.pdf_path), initial_page, window)
    if dialog.exec() != QDialog.DialogCode.Accepted or not dialog.selection:
        window.workflow_panel.show_step(
            "PDF area selection cancelled",
            "No field value was changed. Select a review row and try again when ready.",
        )
        return

    selection = dict(dialog.selection)
    pdf_path = str(window.pdf_path)
    window._workflow_start(
        "Manual PDF field reading",
        "Reading the selected value area with bundled offline English/Urdu OCR.",
    )
    window._show_background_progress()
    window._background_mode = "manual_region_ocr"

    def task(progress, cancel_token):
        import fitz

        cancel_token.raise_if_cancelled()
        progress("Manual region OCR", 0, 0, None, "Checking the selected PDF page layout…")
        page_index = int(selection["page_index"])
        from aofdesk.services.learning import LabelLearningStore
        with fitz.open(pdf_path) as document:
            if page_index < 0 or page_index >= len(document):
                raise IndexError("The selected PDF page is no longer available.")
            page = document[page_index]
            worker_selection = dict(selection)
            worker_selection["page_size"] = [
                float(page.rect.width), float(page.rect.height)
            ]
            worker_selection["template_fingerprint"] = (
                LabelLearningStore.page_template_fingerprint(
                    worker_selection["page_size"], page.get_text("text")
                )
            )
        cancel_token.raise_if_cancelled()
        progress("Manual region OCR", 0, 0, None, "Recognizing the selected value area…")
        result = ocr_pdf_region_data(
            pdf_path, page_index, tuple(selection["rect"])
        )
        cancel_token.raise_if_cancelled()
        progress("Manual region OCR", 1, 1, 0, "Selected region OCR finished.")
        return {
            "mode": "manual_region_ocr",
            "row": row,
            "selection": worker_selection,
            "result": result,
        }

    try:
        window.progress_controller.start(task)
    except RuntimeError as exc:
        window._hide_background_progress()
        window._background_mode = None
        QMessageBox.information(window, "Operation already running", str(exc))


def apply_saved_region_anchor(window):
    """OCR a selected review field using an exact-fingerprint saved region."""
    if not window.pdf_path or Path(window.pdf_path).suffix.casefold() not in {
        ".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp",
    }:
        QMessageBox.information(
            window, "Area OCR unavailable",
            "Saved page regions apply only to PDFs and images. Word documents use text-based matching.",
        )
        return
    table = getattr(window, "learning_region_preview_table", None)
    if table is None or table.currentRow() < 0:
        QMessageBox.information(window, "Select a saved region",
            "Scan the current PDF, then select one exact-match region in the preview table.")
        return
    row = window.candidate_table.currentRow()
    if row < 0 or row >= len(window.candidates):
        QMessageBox.information(window, "Select a review field",
            "Select the field row that should receive the saved region's OCR result.")
        return
    candidate = window.candidates[row]
    metadata_item = table.item(table.currentRow(), 0)
    metadata = metadata_item.data(Qt.ItemDataRole.UserRole) if metadata_item else None
    if not isinstance(metadata, dict):
        QMessageBox.warning(window, "Region data unavailable",
            "Rescan the current PDF and select a valid region preview row.")
        return
    if (str(candidate.get("field", "")).strip() != str(metadata.get("field", "")).strip()
            or str(candidate.get("target_cell", "")).strip().upper()
            != str(metadata.get("target_cell", "")).strip().upper()
            or str(candidate.get("target_sheet", "Data")).strip()
            != str(metadata.get("target_sheet", "Data")).strip()):
        QMessageBox.warning(window, "Destination does not match",
            "The selected saved anchor belongs to a different canonical field or Data destination. "
            "Select the corresponding review row; no OCR was run.")
        return
    if str(metadata.get("form", "*")) not in ("*", window.current_form_scope()):
        QMessageBox.warning(window, "Form profile does not match",
            "This saved anchor belongs to a different form profile.")
        return
    answer = QMessageBox.question(
        window, "Apply saved region?",
        f"Run offline OCR for '{candidate.get('field')}' using the saved box on page "
        f"{int(metadata['page_index']) + 1}?\n\n"
        "The page layout fingerprint matched exactly. The current PDF and Data sheet will not be modified. "
        "The result will be placed in the review table for operator verification.",
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.No,
    )
    if answer != QMessageBox.StandardButton.Yes:
        return
    selection = {
        "page_index": int(metadata["page_index"]),
        "rect": [float(value) for value in metadata["rect"]],
        "page_size": list(metadata["page_size"]),
        "template_fingerprint": str(metadata["template_fingerprint"]),
    }
    pdf_path = str(window.pdf_path)
    window._workflow_start("Saved region OCR",
        "Reading the exact-match saved region. Nothing is written to Data automatically.")
    window._show_background_progress()
    window._background_mode = "manual_region_ocr"

    def task(progress, cancel_token):
        cancel_token.raise_if_cancelled()
        progress("Saved region OCR", 0, 0, None, "Rechecking the current PDF layout…")
        # The preview can become stale if the operator changes the selected PDF
        # after scanning. Revalidate the page fingerprint immediately before OCR.
        import fitz
        with fitz.open(pdf_path) as document:
            page_index = selection["page_index"]
            if page_index < 0 or page_index >= len(document):
                raise RuntimeError("The saved region page is no longer present in this PDF. Scan again.")
            page = document[page_index]
            current_fingerprint = LabelLearningStore.page_template_fingerprint(
                [float(page.rect.width), float(page.rect.height)], page.get_text("text")
            )
        if current_fingerprint != selection["template_fingerprint"]:
            raise RuntimeError(
                "The PDF page changed after the region scan. No OCR was applied. "
                "Scan the current PDF again and select a fresh exact-match region."
            )
        cancel_token.raise_if_cancelled()
        progress("Saved region OCR", 0, 0, None, "Reading the verified saved region…")
        result = ocr_pdf_region_data(pdf_path, selection["page_index"], tuple(selection["rect"]))
        cancel_token.raise_if_cancelled()
        progress("Saved region OCR", 1, 1, 0, "Saved region OCR finished.")
        return {"mode": "manual_region_ocr", "row": row,
                "selection": selection, "result": result}

    try:
        window.progress_controller.start(task)
    except RuntimeError as exc:
        window._hide_background_progress()
        window._background_mode = None
        QMessageBox.information(window, "Operation already running", str(exc))


def complete_manual_region_ocr(window, payload):
    """Apply worker OCR results and keep the value pending operator approval."""
    window._hide_background_progress()
    window._background_mode = None
    window.cancel_operation_button.show()
    row = int(payload["row"])
    if row < 0 or row >= len(window.candidates):
        raise IndexError("The selected review row is no longer available.")
    candidate = window.candidates[row]
    result = payload["result"]
    selection = dict(payload["selection"])
    value = " ".join(str(result.get("text", "")).split()).strip()
    if not value:
        window._workflow_failed(
            "Manual PDF field reading",
            "No readable text was found in the selected PDF area.",
            "Select a slightly larger box around the complete value, check page rotation and image clarity, or type the verified English value directly into the review table.",
        )
        QMessageBox.warning(
            window, "No text recognized",
            "OCR found no readable text. Select a larger, clearer area.",
        )
        return

    candidate["value"] = value
    # A region OCR result is still machine output. Never let the programmatic
    # table refresh mark it as manually verified or erase its OCR provenance.
    candidate["manual_verified"] = False
    second_opinion = result.get("indra_second_opinion") or {}
    candidate["page"] = selection["page_index"] + 1
    candidate["source"] = "Manual region OCR"
    candidate["confidence"] = result.get("mean_word_confidence")
    candidate["low_confidence_words"] = result.get("low_confidence_words", 0)
    candidate["not_found"] = False
    candidate["suspicious_value"] = is_suspicious_value(value)
    candidate["ambiguous"] = False
    candidate["validation_error"] = ""
    candidate["mapping_resolution"] = "Operator-selected PDF region"
    selection["page_size"] = result.get(
        "page_size", selection.get("page_size", [])
    )
    # The worker already captured the exact page fingerprint before OCR. Avoid
    # reopening and reparsing a potentially large PDF in the GUI completion slot.
    selection["template_fingerprint"] = str(
        selection.get("template_fingerprint") or ""
    )
    candidate["region_anchor"] = selection
    was_loading = getattr(window, "_loading_candidates", False)
    window._loading_candidates = True
    try:
        window.candidate_table.item(row, 1).setText(value)
        window.candidate_table.item(row, 2).setText(str(candidate["page"]))
        window.candidate_table.item(row, 3).setText(candidate["source"])
        window.candidate_table.item(row, 4).setText(
            str(candidate["confidence"]) + "%"
            if candidate["confidence"] is not None else "Not scored"
        )
        window.candidate_table.item(row, 6).setText(
            "Suspicious value" if candidate["suspicious_value"] else "Manual selection"
        )
    finally:
        window._loading_candidates = was_loading
    active_copy = window.active_workbook_path()

    form_scope = window.current_form_scope().strip()
    if form_scope in ("", "*"):
        QMessageBox.information(
            window, "Value recovered",
            "The value is ready for review. Choose a specific PDF label profile before saving a reusable location rule.",
        )
    else:
        alias = str(candidate.get("source_label") or candidate["field"]).strip()
        destination = str(candidate.get("target_sheet") or "Data") + "!" + str(candidate.get("target_cell") or "")
        answer = QMessageBox.question(
            window, "Remember this field location?",
            f"Save this verified mapping for future '{form_scope}' PDFs?\n\n"
            f"PDF label: {alias}\nData field: {candidate['field']}\n"
            f"Destination: {destination}\nTemporary sample for confirmation: {value}\n\n"
            "Only the page-relative box and mapping are saved. The sample value, selected image and customer data are not stored.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            window.learning.teach(
                candidate.get("source_label") or candidate["field"],
                candidate["field"], form=form_scope,
                target_sheet=candidate.get("target_sheet", "Data"),
                target_cell=candidate.get("target_cell", ""),
                note="Operator-approved page-relative PDF region",
                region_anchor=selection,
                approved_by=(window.operator_input.text() if hasattr(window, "operator_input") else ""),
            )
            window.status.setText("PDF value recovered · approved region rule saved locally")
        else:
            window.status.setText("PDF value recovered · no learning rule saved")

    window._workflow_complete(
        "Field value recovered",
        "The value is ready for review. Compare it with the PDF and choose Update only after verification.",
    )
    if active_copy and active_copy.is_file():
        window.write_candidates_to_workbook(active_copy)
    review_message = (
        f"Recognized value for {candidate['field']}:\\n{value}\\n\\n"
        "Review and approve it before writing to the Data sheet."
    )
    if second_opinion.get("status") == "candidate" and second_opinion.get("text"):
        review_message += (
            "\\n\\nIndependent Indra multilingual suggestion (Urdu/English; not applied):\\n"
            + str(second_opinion["text"])
            + "\\n\\nCompare this multilingual suggestion with the PDF. It never replaces the primary OCR automatically."
        )
    QMessageBox.information(window, "Value recovered", review_message)

def load_sheet_corrections(window):
    """Read operator-verified corrections in a worker; apply them after completion."""
    workbook = window.active_workbook_path()
    if not workbook or not workbook.is_file():
        QMessageBox.information(window, "No working workbook", "Select an Excel workbook first.")
        return
    if not window.candidates:
        QMessageBox.information(
            window, "No extraction review",
            "Run PDF extraction before loading verified corrections.",
        )
        return
    from aofdesk.services.ui_tasks import make_read_corrections_task
    window._workflow_start(
        "Load verified corrections",
        "Reading operator-entered corrections from AOF_Extraction in the background.",
    )
    window._show_background_progress()
    window._background_mode = "load_corrections"
    try:
        window.progress_controller.start(make_read_corrections_task(workbook))
    except RuntimeError as exc:
        window._hide_background_progress()
        window._background_mode = None
        QMessageBox.information(window, "Operation already running", str(exc))


def complete_sheet_corrections(window, payload):
    """Apply verified correction values to the in-memory review table only."""
    window._hide_background_progress()
    window._background_mode = None
    window.cancel_operation_button.show()
    corrections = payload.get("corrections", {})
    if not corrections:
        window._workflow_failed(
            "No verified corrections found",
            "The AOF_Extraction sheet contains no verified correction values in column J.",
            "Open the AOF_Extraction sheet in the working copy, enter a verified English value in column J beside the exact Data destination, save and close Excel, then retry.",
        )
        QMessageBox.information(
            window, "No corrections found",
            "Enter verified values in column J (Verified Correction) of the AOF_Extraction sheet, save the workbook, then click this button.",
        )
        return
    changed = 0
    window.candidate_table.setUpdatesEnabled(False)
    try:
        for row, candidate in enumerate(window.candidates):
            target = str(candidate.get("target_cell", "")).strip().upper()
            sheet = str(candidate.get("target_sheet") or "Data").strip().casefold()
            correction_key = f"{sheet}!{target}" if sheet and target else ""
            if correction_key and correction_key in corrections:
                candidate["value"] = corrections[correction_key]
                candidate["source"] = "Verified AOF_Extraction correction"
                candidate["manual_verified"] = True
                candidate["low_confidence_words"] = 0
                candidate["not_found"] = False
                candidate["suspicious_value"] = is_suspicious_value(corrections[target])
                candidate["ambiguous"] = False
                candidate["validation_error"] = ""
                candidate["mapping_resolution"] = "Operator-verified AOF_Extraction correction"
                window.candidate_table.item(row, 1).setText(corrections[target])
                window.candidate_table.item(row, 3).setText(candidate["source"])
                window.candidate_table.item(row, 6).setText("Verified sheet correction")
                changed += 1
    finally:
        window.candidate_table.setUpdatesEnabled(True)
        window.candidate_table.viewport().update()
    if changed:
        window._workflow_complete(
            "Corrections loaded",
            f"Loaded {changed} verified correction(s). Review every value and choose Update before saving to Data.",
        )
    else:
        window._workflow_failed(
            "No matching corrections",
            "No correction destination matched a field in the current extraction review.",
            "Check that the correction sheet uses the exact Data destination cell and that extraction has been run for the current workbook.",
        )
    QMessageBox.information(
        window, "Corrections loaded",
        f"Loaded {changed} verified correction(s). Review each value and choose Update before saving to Data.",
    )
    window.status.setText(str(changed) + " verified sheet correction(s) loaded for review")


def approve_selected_learning(window):
    """Persist selected corrected label mappings after one explicit confirmation."""
    rows = sorted({index.row() for index in window.candidate_table.selectionModel().selectedRows()})
    if not rows:
        current = window.candidate_table.currentRow()
        rows = [current] if current >= 0 else []
    rows = [row for row in rows if 0 <= row < len(window.candidates)]
    if not rows:
        QMessageBox.information(window, "Select a field", "Select one or more corrected review rows first.")
        return
    scope = window.current_form_scope().strip()
    if scope in ("", "*"):
        QMessageBox.information(window, "Choose a form profile",
            "Select the detected PDF profile in Extract & Review before saving a reusable mapping.")
        return
    mappings = []
    for row in rows:
        candidate = window.candidates[row]
        alias = str(candidate.get("source_label", "")).strip()
        field = str(candidate.get("field", "")).strip()
        if alias and field:
            target = (candidate.get("target_sheet") or "Data") + "!" + (candidate.get("target_cell") or "schema")
            mappings.append((alias, field, target, candidate))
    if not mappings:
        QMessageBox.warning(window, "Mapping incomplete", "Selected rows need both a PDF label and a Data field.")
        return
    summary = "\\n".join(f"{alias} → {field} ({target})" for alias, field, target, _ in mappings)
    answer = QMessageBox.question(window, "Remember selected mappings?",
        f"Save {len(mappings)} mapping(s) for future '{scope}' PDFs?\\n\\n{summary}\\n\\n"
        "Only labels and destinations are saved. Extracted customer values are never stored.",
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.No)
    if answer != QMessageBox.StandardButton.Yes:
        return
    window._workflow_start("Save label learning", "Saving operator-approved mappings locally.")
    try:
        for alias, field, _, candidate in mappings:
            window.learning.teach(alias, field, form=scope,
                target_sheet=candidate.get("target_sheet") or "Data",
                target_cell=candidate.get("target_cell") or "",
                note="Operator-approved label mapping",
                approved_by=(window.operator_input.text() if hasattr(window, "operator_input") else ""))
        window.refresh_rules_list()
        window.status.setText(f"{len(mappings)} label mapping(s) approved for {scope}")
        window._workflow_complete("Learning saved",
            f"Saved {len(mappings)} approved mapping(s). They can be reused offline.")
        QMessageBox.information(window, "Learning saved",
            f"Saved {len(mappings)} mapping(s) for future {scope} forms.")
    except Exception as exc:
        window._workflow_failed("Save label learning", exc,
            "Confirm the PDF labels, exact Data fields and form profile.")
        QMessageBox.critical(window, "Could not save learning rule",
            explain_error(exc, "saving label learning"))
