import os
from pathlib import Path

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QFrame, QPushButton, QFileDialog, QAbstractItemView, QMenu

from aofdesk.ui.help_dialog import HelpCenterDialog
from aofdesk.ui.main_window import MainWindow
from aofdesk.ui.tour_dialog import GuidedTour
from aofdesk.ui.workflow_panel import WorkflowPanel


@pytest.fixture(scope="module")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    yield app


def test_main_window_beginner_and_advanced_navigation(qapp):
    QSettings("AOFDesk", "AOFDesk").remove("ui_mode")
    window = MainWindow()
    assert window.nav.count() == 7
    assert not window.nav.isRowHidden(5)
    assert not window.nav.isRowHidden(6)

    window.mode_combo.setCurrentText("Advanced")
    assert not window.nav.isRowHidden(5)
    assert not window.nav.isRowHidden(6)

    window.mode_combo.setCurrentText("Beginner")
    assert window.workbook_button.text() == "Choose Excel workbook"
    assert window.extract_button.text() == "Extract data"
    assert not window.nav.isRowHidden(5)
    assert all(widget.isHidden() for widget in window.advanced_import_widgets)
    assert not window.nav.isRowHidden(6)
    window.close()


def test_help_centre_search_and_no_results(qapp):
    dialog = HelpCenterDialog()
    dialog.search.setText("repeated")
    assert dialog.topics.count() == 1
    assert dialog.topics.item(0).text() == "Repeated or similar labels"

    dialog.search.setText("this topic does not exist")
    assert dialog.topics.count() == 0
    assert "No matching help topic" in dialog.viewer.toPlainText()
    dialog.close()


def test_guided_tour_has_four_workflow_steps(qapp):
    tour = GuidedTour()
    assert tour.pageIds()
    assert len(tour.pageIds()) == 4
    tour.close()

def test_dashboard_has_clear_workflow_and_safe_file_actions(qapp):
    window = MainWindow()
    dashboard = window.stack.widget(0).widget()
    assert dashboard.findChild(QFrame, "heroCard") is not None
    assert dashboard.findChild(QFrame, "actionCard") is not None
    assert dashboard.findChild(QPushButton, "primaryButton") is not None
    assert "No saved template yet" in window.xlsx_label.text()
    assert "No PDF selected" in window.pdf_label.text()
    window.close()

def test_extraction_and_approval_workspaces_have_clear_actions(qapp):
    window = MainWindow()
    assert window.candidate_table.columnCount() == 13
    assert window.candidate_table.horizontalHeaderItem(12).text() == "Excel comparison"
    assert window.candidate_table.horizontalHeaderItem(0).text() == "English field"
    assert window.candidate_table.horizontalHeaderItem(8).text() == "Source bbox"
    assert window.view_document_text_button.text() == "View full PDF text"
    assert callable(window.show_extracted_document_text)
    assert any(
        action.text() == "Retry extraction with slower Urdu OCR"
        for menu in window.findChildren(QMenu) for action in menu.actions()
    )
    assert window.run_extraction.__kwdefaults__["ocr_urdu_labels"] is False
    assert window.approval_table.columnCount() == 4
    assert window.approval_table.horizontalHeaderItem(0).text() == "Data field"
    window.close()


def test_review_exposes_direct_correction_and_ai_urdu_controls(qapp):
    window = MainWindow()
    buttons = {button.text(): button for button in window.findChildren(QPushButton)}
    assert "Correct selected field…" in buttons
    assert "Select PDF text / area for field" in buttons
    assert "AI models & OCR status" in buttons
    assert not buttons["Correct selected field…"].isHidden()
    assert not buttons["AI models & OCR status"].isHidden()

    window.open_ai_tools()
    assert window.nav.currentRow() == 5
    assert window.learning_tabs.tabText(window.learning_tabs.currentIndex()) == "OCR & Engines"
    assert window.engine_status_label.text()
    window.close()


def test_direct_correction_dialog_updates_selected_review_value(qapp, monkeypatch):
    from PySide6.QtWidgets import QInputDialog, QTableWidgetItem

    window = MainWindow()
    window.candidates = [{
        "field": "Account Name", "value": "Old Name", "source_label": "Account Name",
        "target_sheet": "Data", "target_cell": "E5", "existing_excel_value": "",
    }]
    window.candidate_table.setRowCount(1)
    window.candidate_table.setItem(0, 1, QTableWidgetItem("Old Name"))
    window.candidate_table.setCurrentCell(0, 1)
    monkeypatch.setattr(QInputDialog, "getMultiLineText", lambda *args, **kwargs: ("Corrected Name", True))

    window.correct_selected_candidate()

    assert window.candidates[0]["value"] == "Corrected Name"
    assert window.candidates[0]["manual_verified"] is True
    assert window.candidate_table.item(0, 1).text() == "Corrected Name"
    window.close()

def test_first_run_tour_is_not_opened_for_hidden_window(qapp, monkeypatch):
    window = MainWindow()
    calls = []
    monkeypatch.setattr(window, "show_guided_tour", lambda: calls.append("shown"))

    window.offer_first_run_tour()

    assert calls == []
    window.close()



def test_workflow_panel_shows_percentage_completion_and_recovery(qapp):
    panel = WorkflowPanel()
    panel.show_step("STEP 1", "Choose the Excel workbook.")
    assert panel.progress.value() == 0
    panel.set_busy("Import", "Preparing the workbook.")
    assert panel.progress.minimum() == 0
    assert panel.progress.maximum() == 0
    assert panel.percent.text() == "Working…"
    panel.update_progress("Import", "Inspecting workbook.", 45)
    assert panel.progress.maximum() == 100
    assert panel.progress.value() == 45
    assert "45%" in panel.percent.text()
    panel.attention("OCR warnings", "One page needs manual review.", "Select a larger PDF area.")
    assert panel.progress.value() == 100
    assert "Complete" in panel.percent.text()
    assert "Select a larger PDF area" in panel.error.text()
    panel.failed("Import", "Workbook is locked.", "Close it in Excel and retry.")
    assert panel.progress.maximum() == 100
    assert panel.progress.value() == 0
    assert not panel.error.isHidden()
    assert "Close it in Excel" in panel.error.text()
    panel.complete("Import", "Workbook ready.")
    assert panel.progress.value() == 100
    assert panel.error.isHidden()
    panel.close()


def test_navigation_updates_per_step_usage_guide(qapp):
    window = MainWindow()
    window.nav.setCurrentRow(1)
    assert "EXTRACT & REVIEW" in window.workflow_panel.title.text()
    assert "correct" in window.workflow_panel.detail.text().casefold()
    window.nav.setCurrentRow(6)
    assert "BACKUPS & RESTORE" in window.workflow_panel.title.text()
    window.close()



def test_workflow_footer_tracks_beginner_and_advanced_steps(qapp):
    QSettings("AOFDesk", "AOFDesk").setValue("ui_mode", "Beginner")
    window = MainWindow()
    assert not window.previous_step_button.isEnabled()
    assert window.next_step_button.isEnabled()
    assert "STEP 1 OF 7" in window.step_hint.text()

    window.nav.setCurrentRow(1)
    assert window.previous_step_button.isEnabled()
    assert "STEP 2 OF 7" in window.step_hint.text()

    window.mode_combo.setCurrentText("Advanced")
    assert "OF 7" in window.step_hint.text()
    window.nav.setCurrentRow(5)
    assert "STEP 6 OF 7" in window.step_hint.text()
    window.close()



def test_pdf_can_be_selected_before_workbook_without_running_extraction(qapp, monkeypatch):
    QSettings("AOFDesk", "AOFDesk").setValue("ui_mode", "Beginner")
    window = MainWindow()
    monkeypatch.setattr(
        QFileDialog, "getOpenFileName",
        lambda *args, **kwargs: ("/tmp/completed-customer.pdf", "PDF files (*.pdf)"),
    )
    calls = []
    monkeypatch.setattr(window, "run_extraction", lambda: calls.append("extract"))

    window.choose_pdf()

    assert window.pdf_path.name == "completed-customer.pdf"
    assert calls == []
    assert window.nav.currentRow() == 0
    assert "Excel master workbook" in window.workflow_panel.detail.text()
    window.close()


def test_help_centre_includes_progress_guidance(qapp):
    dialog = HelpCenterDialog()
    dialog.search.setText("percentage advances")
    assert dialog.topics.count() == 1
    assert dialog.topics.item(0).text() == "Progress and step navigation"
    assert "not that customer values are verified" in dialog.viewer.toPlainText()
    dialog.close()


def test_batch_mode_queues_multiple_pdfs_for_separate_customer_reviews(qapp, monkeypatch):
    window = MainWindow()
    monkeypatch.setattr(
        QFileDialog,
        "getOpenFileNames",
        lambda *args, **kwargs: (["first_customer.pdf", "second_customer.pdf"], "PDF files (*.pdf)"),
    )
    window.choose_batch_pdfs()
    assert len(window.batch_pdf_paths) == 2
    assert window.batch_pdf_index == 0
    assert window.pdf_path.name == "first_customer.pdf"
    assert "1 of 2" in window.pdf_label.text()
    assert not window.batch_continue_button.isEnabled()
    window.close()


def test_cancelled_single_pdf_picker_does_not_discard_batch_queue(qapp, monkeypatch):
    window = MainWindow()
    window.batch_pdf_paths = [Path("queued.pdf")]
    window.batch_pdf_index = 0
    monkeypatch.setattr(
        QFileDialog,
        "getOpenFileName",
        lambda *args, **kwargs: ("", "PDF files (*.pdf)"),
    )
    window.choose_pdf()
    assert len(window.batch_pdf_paths) == 1
    window.close()



def test_background_progress_shows_stage_estimate_when_total_is_unknown(qapp):
    from aofdesk.services.worker import ProgressEvent

    window = MainWindow()
    window._show_background_progress()
    window._on_background_progress(
        ProgressEvent("OCR setup", 0, 0, None, "Checking OCR resources…")
    )

    assert window.progress_bar.minimum() == 0
    assert window.progress_bar.maximum() == 100
    assert window.progress_bar.value() > 0
    assert "Stage estimate" in window.progress_eta.text()
    window.close()



def test_candidate_decisions_do_not_allocate_three_buttons_per_row(qapp):
    window = MainWindow()
    table = window.candidate_table
    table.setRowCount(1)
    window._install_decision_buttons(0, "Keep")

    assert table.cellWidget(0, 8) is None
    assert table.item(0, 9).text() == "Keep"
    window._set_row_decision(0, "Update")
    assert window._row_decision(0) == "Update"
    window._set_row_decision(0, "Clear")
    assert window._row_decision(0) == "Clear"
    window.close()



def test_manual_region_ocr_is_submitted_to_background_worker(qapp, monkeypatch, tmp_path):
    import fitz
    from PySide6.QtWidgets import QDialog
    import aofdesk.ui.extraction_actions as actions

    pdf_path = tmp_path / "sample.pdf"
    document = fitz.open()
    page = document.new_page(width=600, height=800)
    page.insert_text((30, 30), "Sample account opening form")
    document.save(pdf_path)
    document.close()

    window = MainWindow()
    window.pdf_path = pdf_path
    window.candidates = [{"page": 1}]
    window.candidate_table.setRowCount(1)
    window.candidate_table.setCurrentCell(0, 0)

    class RegionDialog:
        def __init__(self, *args, **kwargs):
            self.selection = {"page_index": 0, "rect": [1, 2, 30, 40]}

        def exec(self):
            return QDialog.DialogCode.Accepted

    monkeypatch.setattr(actions, "PDFRegionDialog", RegionDialog)
    ocr_calls = []
    monkeypatch.setattr(
        actions, "ocr_pdf_region_data",
        lambda *args: ocr_calls.append(args) or {
            "text": "Verified value", "mean_word_confidence": 95,
            "low_confidence_words": 0, "page_size": [600, 800],
        },
    )
    submitted = []
    monkeypatch.setattr(window.progress_controller, "start", submitted.append)

    actions.select_pdf_region(window)

    assert len(submitted) == 1
    assert ocr_calls == []
    assert window._background_mode == "manual_region_ocr"

    class Token:
        def raise_if_cancelled(self):
            return None

    payload = submitted[0](lambda *args: None, Token())
    assert payload["mode"] == "manual_region_ocr"
    assert payload["result"]["text"] == "Verified value"
    assert len(ocr_calls) == 1
    assert payload["selection"]["template_fingerprint"]
    assert payload["selection"]["page_size"] == [600.0, 800.0]
    window.close()



def test_review_table_handles_large_candidate_batch_without_row_widgets(qapp):
    from types import SimpleNamespace

    window = MainWindow()
    candidates = [
        {
            "field": f"Field {index}", "value": f"Value {index}", "page": 1,
            "source": "Native text", "confidence": 99, "target_sheet": "Data",
            "target_cell": f"E{index + 1}", "source_label": f"Label {index}",
        }
        for index in range(500)
    ]
    window._apply_nbp_extraction_result({
        "pages": [SimpleNamespace(word_count=100)],
        "schema": candidates, "candidates": candidates, "fields": [],
        "master_identity": {},
    })

    assert window.candidate_table.rowCount() == 500
    assert window.candidate_table.cellWidget(0, 8) is None
    assert window.candidate_table.cellWidget(499, 8) is None
    assert window._row_decision(499) == "Keep"
    window.close()



def test_manual_region_ocr_result_is_not_mistaken_for_typed_verification(qapp, tmp_path, monkeypatch):
    import fitz
    from PySide6.QtWidgets import QMessageBox, QTableWidgetItem
    from aofdesk.ui.extraction_actions import complete_manual_region_ocr

    source = tmp_path / "manual-region-review.pdf"
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), "Customer Name: Example Person")
    document.save(source)
    document.close()

    window = MainWindow()
    window.pdf_path = source
    window.candidates = [{
        "field": "Customer Name", "value": "", "page": 1,
        "source": "OCR text layer", "confidence": 35,
        "low_confidence_words": 2, "target_sheet": "Data",
        "target_cell": "E5", "source_label": "Customer Name",
    }]
    window.candidate_table.setRowCount(1)
    window._loading_candidates = True
    try:
        for column, value in ((1, ""), (2, "1"), (3, "OCR text layer"),
                              (4, "35%"), (6, "Needs review")):
            window.candidate_table.setItem(0, column, QTableWidgetItem(value))
    finally:
        window._loading_candidates = False
    window.active_workbook_path = lambda: None
    monkeypatch.setattr(QMessageBox, "information", lambda *args: None)
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: None)

    complete_manual_region_ocr(window, {
        "mode": "manual_region_ocr", "row": 0,
        "selection": {"page_index": 0, "rect": [50, 50, 300, 100]},
        "result": {
            "text": "Example Person", "mean_word_confidence": 42,
            "low_confidence_words": 1, "page_size": [595, 842],
        },
    })

    candidate = window.candidates[0]
    assert candidate["value"] == "Example Person"
    assert candidate["source"] == "Manual region OCR"
    assert candidate["confidence"] == 42
    assert candidate["manual_verified"] is False
    assert window.candidate_table.item(0, 1).text() == "Example Person"
    window.close()


def test_workbook_import_is_submitted_to_worker(qapp, tmp_path, monkeypatch):
    source = tmp_path / "master.xlsx"
    source.write_bytes(b"placeholder workbook")
    window = MainWindow()
    submitted = []
    monkeypatch.setattr(window.progress_controller, "start", submitted.append)

    assert window.load_workbook_path(source) is True
    assert len(submitted) == 1
    assert window._background_mode == "workbook_setup"
    window.close()


def test_form_dependency_scan_is_submitted_to_worker(qapp, tmp_path, monkeypatch):
    source = tmp_path / "working.xlsx"
    source.write_bytes(b"placeholder workbook")
    window = MainWindow()
    monkeypatch.setattr(window, "active_workbook_path", lambda: source)
    monkeypatch.setattr(window, "selected_form_names", lambda: ["Account Form"])
    submitted = []
    monkeypatch.setattr(window.progress_controller, "start", submitted.append)

    window.discover_form_fields()

    assert len(submitted) == 1
    assert window._background_mode == "form_discovery"
    window.close()


def test_approximate_pdf_render_task_produces_pdf(qapp, tmp_path):
    from aofdesk.services.ui_tasks import make_approximate_pdf_render_task

    output = tmp_path / "approximate.pdf"
    result = make_approximate_pdf_render_task(
        "<html><body><h1>AOF Desk test</h1><p>Rendered off the UI thread.</p></body></html>",
        output, 1,
    )(lambda *args: None, type("Token", (), {"raise_if_cancelled": lambda self: None})())

    assert result["mode"] == "pdf_export_approx"
    assert output.is_file()
    assert output.read_bytes().startswith(b"%PDF")



def test_manual_pdf_region_preview_renders_without_blocking_dialog(qapp, qtbot, tmp_path):
    import fitz
    from aofdesk.ui.pdf_region_dialog import PDFRegionDialog

    source = tmp_path / "region-preview.pdf"
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), "Customer Name: Example")
    document.save(source)
    document.close()

    dialog = PDFRegionDialog(str(source), 1)
    qtbot.addWidget(dialog)
    qtbot.waitUntil(
        lambda: dialog.page_count == 1
        and dialog.image_label.pixmap() is not None
        and not dialog.image_label.pixmap().isNull(),
        timeout=10000,
    )
    assert "Page 1 of 1 ready" in dialog.status_label.text()
    dialog.reject()


def test_manual_pdf_region_preview_ignores_stale_page_render(qapp, qtbot, tmp_path):
    import fitz
    from aofdesk.ui.pdf_region_dialog import PDFRegionDialog

    source = tmp_path / "multi-page-preview.pdf"
    document = fitz.open()
    for index in range(3):
        page = document.new_page()
        page.insert_text((72, 72), f"Page {index + 1}")
    document.save(source)
    document.close()

    dialog = PDFRegionDialog(str(source), 1)
    qtbot.addWidget(dialog)
    dialog.page_spin.setValue(2)
    qtbot.waitUntil(
        lambda: dialog.page_count == 3
        and "Page 2 of 3 ready" in dialog.status_label.text(),
        timeout=10000,
    )
    assert dialog.page_spin.value() == 2
    dialog.reject()

 

def test_learning_workspace_has_editable_rule_table_and_dry_run(qapp):
    window = MainWindow()
    assert window.rules_table.columnCount() == 11
    assert window.rules_table.horizontalHeaderItem(0).text() == "Alias"
    assert window.rules_table.horizontalHeaderItem(1).text() == "Urdu alias"
    assert window.learning_test_result.text().startswith("Dry-run")
    assert window.learning_history_list is not None
    window.close()


def test_learning_workspace_has_visible_subtabs_and_editable_rule_table(qapp):
    QSettings("AOFDesk", "AOFDesk").remove("ui_mode")
    window = MainWindow()
    assert not window.nav.isRowHidden(5)
    assert window.learning_tabs.count() == 7
    assert [window.learning_tabs.tabText(i) for i in range(window.learning_tabs.count())] == [
        "Rules", "Suggestions", "Conflicts", "Region anchors", "Import / Export",
        "OCR & Engines", "History / Backups"
    ]
    assert window.rules_table.columnCount() == 11
    assert window.rules_table.selectionMode() == QAbstractItemView.SelectionMode.ExtendedSelection
    window.close()



def test_ocr_engine_controls_are_available_and_persisted(qapp, monkeypatch):
    monkeypatch.delenv("AOF_OCR_THOROUGH", raising=False)
    monkeypatch.delenv("AOF_URDU_LABEL_OCR", raising=False)
    monkeypatch.delenv("AOF_INDRA_SECOND_OPINION", raising=False)
    monkeypatch.delenv("AOF_LYNXTSR_ENABLED", raising=False)
    window = MainWindow()
    # Use the same portable INI settings store as the application window.
    settings = window.settings
    keys = (
        "engine/thorough_ocr", "engine/indra_second_opinion",
        "engine/full_toolset_defaults_v1",
        "engine/urdu_label_ocr", "engine/lynxtsr_enabled",
        "engine/indra_model_dir", "engine/lynxtsr_weights",
    )
    for key in keys:
        settings.remove(key)
    window.thorough_ocr_checkbox.setChecked(False)
    window.urdu_label_ocr_checkbox.setChecked(False)
    window.indra_second_opinion_checkbox.setChecked(False)
    window.lynxtsr_enabled_checkbox.setChecked(False)
    window.thorough_ocr_checkbox.setChecked(True)
    window.urdu_label_ocr_checkbox.setChecked(True)
    window.indra_second_opinion_checkbox.setChecked(True)
    window.lynxtsr_enabled_checkbox.setChecked(True)
    assert window.apply_engine_settings(show_confirmation=False) is True
    assert settings.value("engine/thorough_ocr", False, type=bool) is True
    assert settings.value("engine/urdu_label_ocr", False, type=bool) is True
    assert settings.value("engine/indra_second_opinion", False, type=bool) is True
    assert settings.value("engine/lynxtsr_enabled", False, type=bool) is True
    assert os.environ["AOF_OCR_THOROUGH"] == "1"
    assert os.environ["AOF_URDU_LABEL_OCR"] == "1"
    assert os.environ["AOF_INDRA_SECOND_OPINION"] == "1"
    assert os.environ["AOF_LYNXTSR_ENABLED"] == "1"
    window.close()
    for key in keys:
        settings.remove(key)


def test_full_toolset_defaults_on_once_and_remains_user_configurable(qapp, monkeypatch):
    for name in (
        "AOF_OCR_THOROUGH", "AOF_URDU_LABEL_OCR",
        "AOF_INDRA_SECOND_OPINION", "AOF_LYNXTSR_ENABLED",
    ):
        monkeypatch.delenv(name, raising=False)
    window = MainWindow()
    settings = window.settings
    keys = (
        "engine/full_toolset_defaults_v1",
        "engine/thorough_ocr", "engine/urdu_label_ocr",
        "engine/indra_second_opinion", "engine/lynxtsr_enabled",
    )
    # Reset the one-time migration marker so this test is independent of the
    # other UI tests and proves the first-upgrade defaults explicitly.
    for key in keys:
        settings.remove(key)
    window._enable_full_toolset_defaults()
    window._apply_saved_engine_settings()
    window.thorough_ocr_checkbox.setChecked(settings.value("engine/thorough_ocr", False, type=bool))
    window.urdu_label_ocr_checkbox.setChecked(settings.value("engine/urdu_label_ocr", False, type=bool))
    window.indra_second_opinion_checkbox.setChecked(settings.value("engine/indra_second_opinion", False, type=bool))
    window.lynxtsr_enabled_checkbox.setChecked(settings.value("engine/lynxtsr_enabled", False, type=bool))
    assert all(settings.value(key, False, type=bool) for key in keys)
    assert window.thorough_ocr_checkbox.isChecked()
    assert window.urdu_label_ocr_checkbox.isChecked()
    assert window.indra_second_opinion_checkbox.isChecked()
    assert window.lynxtsr_enabled_checkbox.isChecked()

    settings.setValue("engine/indra_second_opinion", False)
    window._apply_saved_engine_settings()
    assert os.environ["AOF_INDRA_SECOND_OPINION"] == "0"
    window.close()
    for key in keys:
        settings.remove(key)


def test_urdu_label_ocr_is_automatic_for_all_pdf_profiles_or_explicit_retry(qapp):
    window = MainWindow()
    settings = window.settings
    settings.setValue("engine/urdu_label_ocr", True)
    assert window._should_ocr_urdu_labels(is_nbp_aof=True) is True
    assert window._should_ocr_urdu_labels(is_nbp_aof=False) is True
    assert window._should_ocr_urdu_labels(
        is_nbp_aof=False, manually_requested=True
    ) is True
    settings.setValue("engine/urdu_label_ocr", False)
    assert window._should_ocr_urdu_labels(is_nbp_aof=True) is False
    window.close()


def test_review_edits_and_row_decisions_support_undo_redo(qapp):
    from PySide6.QtWidgets import QTableWidgetItem

    window = MainWindow()
    window._loading_candidates = True
    window.candidates = [{
        "field": "Customer Name", "value": "Original Name",
        "source": "Native PDF text", "confidence": 99,
        "low_confidence_words": 0, "source_label": "",
        "manual_verified": False, "target_cell": "E5",
    }]
    window.candidate_table.setRowCount(1)
    for column in range(window.candidate_table.columnCount()):
        window.candidate_table.setItem(0, column, QTableWidgetItem(""))
    window.candidate_table.item(0, 1).setText("Original Name")
    window.candidate_table.item(0, 3).setText("Native PDF text")
    window.candidate_table.item(0, 4).setText("99%")
    window._install_decision_buttons(0, "Keep")
    window._loading_candidates = False
    window._reset_review_history()

    window.candidate_table.item(0, 1).setText("Corrected Name")
    assert window.candidates[0]["value"] == "Corrected Name"
    assert window.candidates[0]["manual_verified"] is True
    assert len(window._review_history) == 1
    assert window._review_history[0]["before"]["candidate"]["value"] == "Original Name"
    assert window.undo_review_button.isEnabled()

    assert window.undo_review_change()
    assert window.candidates[0]["value"] == "Original Name"
    assert window.candidates[0]["manual_verified"] is False
    assert window.candidate_table.item(0, 1).text() == "Original Name"

    assert window.redo_review_change()
    assert window.candidates[0]["value"] == "Corrected Name"
    assert window.candidates[0]["manual_verified"] is True

    window._set_row_decision(0, "Update")
    assert window._row_decision(0) == "Update"
    assert window.undo_review_change()
    assert window._row_decision(0) == "Keep"
    assert window.redo_review_change()
    assert window._row_decision(0) == "Update"
    window.close()


def test_learning_advanced_region_preview_and_merge_controls_exist(qapp):
    window = MainWindow()
    assert window.learning_region_preview_table.columnCount() == 5
    buttons = [button.text() for button in window.findChildren(QPushButton)]
    assert "Merge selected · same destination only" in buttons
    assert "Scan current PDF for matching anchors" in buttons
    assert "Apply selected anchor to selected review field" in buttons
    assert callable(window.apply_selected_region_anchor)
    window.close()


def test_beginner_extraction_hides_advanced_buttons_and_columns(qapp):
    QSettings("AOFDesk", "AOFDesk").setValue("ui_mode", "Beginner")
    window = MainWindow()
    window.mode_combo.setCurrentText("Beginner")
    assert not window.nav.isRowHidden(5)
    assert not window.nav.isRowHidden(6)
    for column in (3, 5, 6, 7, 8, 10, 11):
        assert window.candidate_table.isColumnHidden(column)
    assert not any(
        not button.isHidden()
        for button in window.findChildren(QPushButton)
        if button.text() in {
            "OCR Urdu labels", "Read selected PDF area", "Export CSV",
            "Export JSON", "Reconciliation report", "Append to batch register",
            "Export audit CSV", "Set field auto-accept threshold",
            "Apply eligible auto-accept", "Confirm AOF revision",
            "Remember selected mapping", "Keep all", "Update all", "Clear all",
            "Choose output forms",
        }
    )
    window.mode_combo.setCurrentText("Advanced")
    assert not window.nav.isRowHidden(5)
    assert not window.candidate_table.isColumnHidden(3)
    window.close()



def test_progress_is_monotonic_across_stage_local_percentages(qapp):
    from aofdesk.services.worker import ProgressEvent

    window = MainWindow()
    window.progress_bar.setValue(58)
    window._on_background_progress(
        ProgressEvent("text layer", 1, 4, None, "Reading page one")
    )
    assert window.progress_bar.value() == 58
    window._on_background_progress(
        ProgressEvent("schema recovery", 0, 0, None, "Recovering missing fields")
    )
    assert window.progress_bar.value() >= 70



def test_review_decision_is_a_tri_state_checkbox(qapp):
    from PySide6.QtCore import Qt

    window = MainWindow()
    window.candidate_table.setRowCount(1)
    window._install_decision_buttons(0, "Keep")
    item = window.candidate_table.item(0, 9)
    assert item.flags() & Qt.ItemFlag.ItemIsUserCheckable
    assert item.checkState() == Qt.CheckState.Unchecked
    window._set_row_decision(0, "Update")
    assert item.checkState() == Qt.CheckState.Checked
    assert window._row_decision(0) == "Update"
    window._set_row_decision(0, "Clear")
    assert item.checkState() == Qt.CheckState.PartiallyChecked
    assert window._row_decision(0) == "Clear"
    window.close()


def test_optional_pdf_detections_are_hidden_from_default_review(qapp):
    window = MainWindow()
    window.candidates = [
        {"field": "Account Number", "value": "123", "review_only": False},
        {"field": "Unmapped PDF label", "value": "Other", "review_only": True},
    ]
    window.candidate_table.setRowCount(2)
    window.candidate_view_combo.setCurrentText("Required Excel fields")
    window.filter_review_candidates()
    assert not window.candidate_table.isRowHidden(0)
    assert window.candidate_table.isRowHidden(1)
    window.candidate_view_combo.setCurrentText("Extra PDF detections")
    window.filter_review_candidates()
    assert window.candidate_table.isRowHidden(0)
    assert not window.candidate_table.isRowHidden(1)
    window.close()



def test_form_relevance_filter_shows_only_fields_used_by_selected_forms(qapp):
    window = MainWindow()
    window.candidates = [
        {"field": "Account Number", "selected_form_relevant": True},
        {"field": "Email", "selected_form_relevant": False},
    ]
    window.candidate_table.setRowCount(2)
    window.candidate_view_combo.setCurrentText("Fields used by selected forms")
    window.filter_review_candidates()
    assert not window.candidate_table.isRowHidden(0)
    assert window.candidate_table.isRowHidden(1)
    window.close()


def test_extra_pdf_detections_can_be_ignored_and_restored(qapp):
    window = MainWindow()
    window.candidates = [
        {"field": "Unmapped label", "review_only": True},
    ]
    window.candidate_table.setRowCount(1)
    window.candidate_table.selectRow(0)
    window.candidate_view_combo.setCurrentText("Extra PDF detections")
    window.ignore_selected_extra_detections()
    assert window.candidates[0]["ignored_by_operator"] is True
    assert window.candidate_table.isRowHidden(0)
    window.restore_ignored_extra_detections()
    assert "ignored_by_operator" not in window.candidates[0]
    assert not window.candidate_table.isRowHidden(0)
    window.close()


def test_learning_page_explains_simple_training_and_each_action(qapp):
    from PySide6.QtWidgets import QLabel
    window = MainWindow()
    learning_page = window.stack.widget(5).widget()
    buttons = {b.text(): b for b in learning_page.findChildren(QPushButton)}
    assert "not saved until you verify" in buttons["Tiny AI · suggest field meaning"].toolTip()
    assert "verified" in buttons["Save learning rule"].toolTip()
    assert any(
        "THE SIMPLE WAY TO TEACH AOF DESK" in label.text()
        for label in learning_page.findChildren(QLabel)
    )
    window.close()


def test_help_centre_explains_all_learning_methods(qapp):
    dialog = HelpCenterDialog()
    dialog.search.setText("dry-run")
    assert any(
        dialog.topics.item(i).text() == "What each learning tool does"
        for i in range(dialog.topics.count())
    )
    dialog.close()


def test_tiny_ai_extraction_button_and_selected_mapping_flow(qapp, monkeypatch):
    from PySide6.QtWidgets import QInputDialog, QMessageBox

    window = MainWindow()
    buttons = {button.text(): button for button in window.findChildren(QPushButton)}
    assert "Tiny AI · suggest field mapping" in buttons
    assert "AI models & OCR status" in buttons
    assert callable(window.tiny_ai_suggest_selected_mapping)

    window.schema = [
        {"field": "Present Address", "target_sheet": "Data", "target_cell": "E9"},
        {"field": "Account Number", "target_sheet": "Data", "target_cell": "E6"},
    ]
    window.candidates = [{
        "field": "Unmapped label",
        "source_label": "Current Residence Address",
        "source_urdu_label": "موجودہ پتہ",
    }]
    window.candidate_table.setRowCount(1)
    window.candidate_table.selectRow(0)
    monkeypatch.setattr(
        QInputDialog, "getItem",
        staticmethod(lambda *args, **kwargs: (args[3][0], True)),
    )
    monkeypatch.setattr(QMessageBox, "information", lambda *args, **kwargs: None)
    assert window.tiny_ai_suggest_selected_mapping() is True
    assert window.field_input.text() == "Present Address"
    assert window.sheet_input.text() == "Data"
    assert window.cell_input.text() == "E9"
    assert window.alias_input.text() == "Current Residence Address"
    assert window.urdu_alias_input.text() == "موجودہ پتہ"
    assert window.nav.currentRow() == 5
    assert window.candidates[0]["field"] == "Unmapped label"
    window.close()


def test_tiny_ai_batch_mapping_requires_explicit_checked_approval(qapp, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QDialog, QMessageBox, QTableWidget, QTableWidgetItem

    window = MainWindow()
    window.schema = [
        {"field": "Present Address", "target_sheet": "Data", "target_cell": "E9"},
        {"field": "Account Number", "target_sheet": "Data", "target_cell": "E6"},
    ]
    window.candidates = [{
        "field": "Unmapped label", "value": "Unverified sample",
        "source_label": "Current Residence Address", "source_urdu_label": "موجودہ پتہ",
        "review_only": True, "manual_verified": False, "not_found": False,
    }]
    # Populate the fixture without emitting user-edit signals. In particular,
    # setting the value cell after insertion would correctly mark it as a
    # manual correction and invalidate the test's initial-state assumption.
    window.candidate_table.blockSignals(True)
    try:
        window.candidate_table.setRowCount(1)
        for column in range(window.candidate_table.columnCount()):
            window.candidate_table.setItem(0, column, QTableWidgetItem(""))
        window.candidate_table.item(0, 0).setText("Unmapped label")
        window.candidate_table.item(0, 1).setText("Unverified sample")
    finally:
        window.candidate_table.blockSignals(False)
    window._reset_review_history()

    def accept_with_first_mapping(dialog):
        table = dialog.findChild(QTableWidget)
        assert table is not None and table.rowCount() == 1
        table.item(0, 0).setCheckState(Qt.CheckState.Checked)
        table.cellWidget(0, 3).setCurrentIndex(1)
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(QDialog, "exec", accept_with_first_mapping)
    monkeypatch.setattr(QMessageBox, "information", lambda *args, **kwargs: None)
    assert window.tiny_ai_batch_review_mappings() == 1
    candidate = window.candidates[0]
    assert candidate["field"] == "Present Address"
    assert candidate["target_cell"] == "E9"
    assert candidate["value"] == "Unverified sample"
    assert candidate["manual_verified"] is False
    assert candidate["not_found"] is False
    assert candidate["review_only"] is False
    assert candidate["mapping_source"] == "Built-in offline bilingual matcher"
    assert window.undo_review_change()
    assert window.candidates[0]["field"] == "Unmapped label"
    window.close()
