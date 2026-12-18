from pathlib import Path
import os

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QDialog, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QFileDialog, QTableWidget, QTableWidgetItem, QMessageBox,
    QStackedWidget, QListWidget, QSplitter, QLineEdit, QComboBox, QTextBrowser, QAbstractItemView, QSizePolicy, QScrollArea, QFrame
)

from aofdesk.services.pdf_reader import extract_pdf
from aofdesk.services.ocr import ocr_pdf_pages_data, ocr_pdf_region_data, validate_bundled_ocr_assets
from aofdesk.services.field_extract import extract_labeled_candidates, extract_from_workbook_schema, normalize_candidate_value, is_suspicious_value, contains_urdu, detect_form_scope
from aofdesk.services.workbook import (inspect_workbook, save_cell_updates, prepare_working_copy, write_extraction_candidates, read_extraction_corrections, clear_customer_values_compat)
from aofdesk.services.learning import LabelLearningStore, normalize_label
from aofdesk.services.backup import backup_file, list_backups, restore_backup, cleanup_working_copies
from aofdesk.services.error_guidance import explain_error
from aofdesk.services.workbook_data import (read_extraction_schema, read_label_catalog,
                                             read_urdu_character_map, normalize_urdu_text,
                                             read_data_extraction_schema)
from aofdesk.services.workbook_render import workbook_sheets_html
from aofdesk.services.form_field_discovery import find_data_fields_used_by_sheets
from aofdesk.services.excel_export import export_sheets_to_pdf
from aofdesk.services.excel_workbook import (save_cell_updates_with_excel, ExcelAutomationUnavailable,
                                                prepare_working_copy_with_excel,
                                                write_extraction_candidates_with_excel,
                                                clear_customer_values_with_excel)
from aofdesk.services.reconcile import compare_identity, candidates_to_identity
from aofdesk.services.applicants import review_applicant_structure
from aofdesk.services.validation import validate_candidate_value, confidence_requires_review
from aofdesk.services.practice import create_practice_files
from aofdesk.services.diagnostics import write_redacted_diagnostics
from aofdesk.ui.help_dialog import HelpCenterDialog
from aofdesk.ui.tour_dialog import GuidedTour
from aofdesk.ui.pdf_region_dialog import PDFRegionDialog
from aofdesk.ui.workflow_panel import WorkflowPanel
from PySide6.QtPrintSupport import QPrinter, QPrintDialog
from PySide6.QtGui import QTextDocument
from PySide6.QtCore import Qt, QSettings, QTimer


STYLE = """
QMainWindow, QWidget {
    background: #f4f7fb; color: #182338; font-family: "Segoe UI"; font-size: 10pt;
}
QLabel#brand { font-size: 19pt; font-weight: 700; color: #14233f; }
QLabel#muted { color: #66758c; }
QListWidget#workflowNav {
    background: #f8faff; border: 1px solid #e0e7f1;
    border-radius: 13px; padding: 8px; outline: 0;
}
QListWidget#workflowNav::item {
    color: #42536c; padding: 13px 11px; border-radius: 9px;
    margin: 3px 1px; font-weight: 600;
}
QListWidget#workflowNav::item:hover { background: #edf3fb; color: #1b3c6b; }
QListWidget#workflowNav::item:selected {
    background: #e6efff; color: #174783; font-weight: 700;
    border-left: 3px solid #3974c6; padding-left: 8px;
}
QLabel#muted { color: #66758c; }
QPushButton {
    background: #ffffff; color: #1d2b43; border: 1px solid #d8e0ec;
    border-radius: 9px; padding: 9px 15px; min-height: 18px; font-weight: 600;
}
QPushButton:disabled { color: #9aa7b8; background: #f0f3f7; border-color: #e3e8ef; }
QPushButton:hover { background: #edf4ff; border-color: #8aa9dc; }
QPushButton:pressed { background: #e2ecfb; }
QTableWidget {
    background: #ffffff; alternate-background-color: #f7f9fc;
    border: 1px solid #dfe6f0; border-radius: 12px;
    gridline-color: #edf1f6; selection-background-color: #e5efff;
    selection-color: #172b4d;
}
QHeaderView::section {
    background: #edf2f8; color: #34445f; padding: 10px 8px;
    border: 0; border-bottom: 1px solid #dfe6f0; font-weight: 700;
}
QListWidget {
    background: #ffffff; border: 1px solid #dfe6f0; border-radius: 12px;
    padding: 8px; outline: 0;
}
QListWidget::item { padding: 12px 10px; border-radius: 8px; margin: 2px 0; }
QListWidget::item:selected { background: #e8f0ff; color: #173d78; font-weight: 700; }
QLineEdit, QComboBox {
    background: #ffffff; border: 1px solid #d8e0ec; border-radius: 8px;
    padding: 9px 10px; selection-background-color: #cfe0ff;
}
QSplitter::handle { background: #e4eaf2; width: 1px; }
QFrame#heroCard {
    background: #ffffff; border: 1px solid #dce5f1; border-radius: 18px;
}
QFrame#actionCard {
    background: #ffffff; border: 1px solid #dce5f1; border-radius: 14px;
}
QLabel#heroTitle { font-size: 25pt; font-weight: 750; color: #14233f; }
QLabel#heroSubtitle { color: #63738c; font-size: 11pt; }
QLabel#sectionTitle { color: #182b49; font-size: 14pt; font-weight: 700; }
QLabel#stepNumber {
    background: #e9f1ff; color: #24549a; border-radius: 12px;
    padding: 5px 9px; font-weight: 700;
}
QPushButton#primaryButton {
    background: #2459a6; color: #ffffff; border: 1px solid #2459a6;
    border-radius: 10px; padding: 11px 17px; font-weight: 700;
}
QPushButton#primaryButton:hover { background: #194783; border-color: #194783; }
QPushButton#primaryButton:pressed { background: #123967; }
QPushButton#quietButton {
    background: #edf3fc; color: #23436f; border: 1px solid #d7e3f4;
}
QPushButton#quietButton:hover { background: #e1ebf9; }
QHeaderView::section { padding: 11px 9px; }
QLineEdit:focus, QComboBox:focus { border: 1px solid #5b8ed5; }
"""  # End of application stylesheet



class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("AOF Desk")
        self.resize(1360, 900)
        # Keep the window usable on smaller laptop displays; page content
        # scrolls inside the workspace instead of being clipped below the fold.
        self.setMinimumSize(900, 600)
        self.workbook_path = None
        self.output_workbook_path = None
        self.native_excel_mode = False
        self.pdf_path = None
        self.pages = []
        self.candidates = []
        self.schema = []
        self.form_field_discovery = None
        self.customer_identity_baseline = None
        self.identity_reconciliation = None
        self.applicant_review = {}
        self.batch_pdf_paths = []
        self.batch_pdf_index = -1
        self.learning = LabelLearningStore()
        self.settings = QSettings("AOFDesk", "AOFDesk")
        self.setStyleSheet(STYLE)

        root = QWidget()
        layout = QVBoxLayout(root)
        layout.setContentsMargins(16, 12, 16, 14)
        layout.setSpacing(10)
        header = QHBoxLayout()
        brand = QLabel("AOF Desk")
        brand.setObjectName("brand")
        subtitle = QLabel("Offline document intelligence")
        subtitle.setObjectName("muted")
        header.addWidget(brand)
        header.addWidget(subtitle)
        header.addStretch()
        header.addWidget(QLabel("Mode"))
        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["Beginner", "Advanced"])
        self.mode_combo.setCurrentText(self.settings.value("ui_mode", "Beginner"))
        self.mode_combo.currentTextChanged.connect(self.set_ui_mode)
        header.addWidget(self.mode_combo)
        tour_button = QPushButton("Guided tour")
        tour_button.clicked.connect(self.show_guided_tour)
        header.addWidget(tour_button)
        help_button = QPushButton("Help centre")
        help_button.clicked.connect(self.show_user_guide)
        header.addWidget(help_button)
        diagnostics_button = QPushButton("Diagnostics")
        diagnostics_button.clicked.connect(self.export_redacted_diagnostics)
        header.addWidget(diagnostics_button)
        self.status = QLabel("Ready · Windows 11")
        self.status.setObjectName("muted")
        header.addWidget(self.status)
        layout.addLayout(header)

        self.workflow_panel = WorkflowPanel()
        self.workflow_panel.help_requested.connect(self.show_user_guide)
        layout.addWidget(self.workflow_panel)

        guide = QLabel("1  Select Excel + PDF     →     2  Review detected fields     →     3  Choose Keep / Update / Clear     →     4  Save a NEW workbook")
        guide.setWordWrap(True)
        guide.setStyleSheet("QLabel { background:#e8effb; color:#20385f; border:1px solid #d2def2; border-radius:10px; padding:12px 16px; font-size:10pt; font-weight:600; }")
        layout.addWidget(guide)

        split = QSplitter()
        self.nav = QListWidget()
        self.nav.setObjectName("workflowNav")
        self.nav.addItems(["1  Import files", "2  Extract & review", "3  Approve updates",
                           "4  Select forms", "5  Preview & print", "6  Teach labels",
                           "7  Backups & restore"])
        self.nav.setFixedWidth(218)
        self.nav.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        self.stack = QStackedWidget()
        self.stack.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.stack.setMinimumHeight(0)
        self._add_page(self._import_page())
        self._add_page(self._extract_page())
        self._add_page(self._approval_page())
        self._add_page(self._forms_page())
        self._add_page(self._preview_page())
        self._add_page(self._learning_page())
        self._add_page(self._backup_page())
        self.nav.currentRowChanged.connect(self._on_workflow_step_changed)
        split.addWidget(self.nav)
        split.addWidget(self.stack)
        split.setChildrenCollapsible(False)
        split.setSizes([218, 1040])
        split.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        layout.addWidget(split, 1)

        step_footer = QHBoxLayout()
        self.step_hint = QLabel("STEP 1 · IMPORT FILES")
        self.step_hint.setObjectName("muted")
        self.step_hint.setStyleSheet("font-weight:700;")
        self.previous_step_button = QPushButton("← Back")
        self.previous_step_button.setObjectName("quietButton")
        self.previous_step_button.clicked.connect(self.go_to_previous_step)
        self.next_step_button = QPushButton("Continue →")
        self.next_step_button.setObjectName("primaryButton")
        self.next_step_button.clicked.connect(self.go_to_next_step)
        step_footer.addWidget(self.step_hint, 1)
        step_footer.addWidget(self.previous_step_button)
        step_footer.addWidget(self.next_step_button)
        layout.addLayout(step_footer)

        self.setCentralWidget(root)
        self.nav.setCurrentRow(0)
        self.set_ui_mode(self.mode_combo.currentText())
        QTimer.singleShot(650, self.offer_first_run_tour)


    def _on_workflow_step_changed(self, index):
        self.stack.setCurrentIndex(index)
        self._update_step_navigation(index)
        guidance = {
            0: ("STEP 1 OF 7 · IMPORT FILES",
                "Choose the Excel master workbook, then the completed customer PDF. AOF Desk creates a protected working copy; your originals stay unchanged."),
            1: ("STEP 2 OF 7 · EXTRACT & REVIEW",
                "Run extraction, check every proposed value against the PDF, and correct missing or uncertain fields. Urdu helps locate labels; approved Data values must be English."),
            2: ("STEP 3 OF 7 · APPROVE UPDATES",
                "Review the proposed changes. Keep leaves a value untouched, Update writes the verified value, and Clear is only for an intentional deletion."),
            3: ("STEP 4 OF 7 · SELECT FORMS",
                "Tick only the form sheets needed for this customer. This selection is separate from PDF field matching."),
            4: ("STEP 5 OF 7 · PREVIEW & EXPORT",
                "Preview the selected sheets. Prefer Microsoft Excel's native PDF export for the closest match to the original print layout."),
            5: ("STEP 6 OF 7 · TEACH LABELS",
                "Save a reusable mapping only after verifying the PDF label and exact Data destination. Learning stays on this PC."),
            6: ("STEP 7 OF 7 · BACKUPS & RESTORE",
                "Create a backup before recovery. Restore only the backup that belongs to the workbook you intend to recover."),
        }
        title, detail = guidance.get(index, ("AOF DESK", "Follow the steps in order."))
        self.workflow_panel.show_step(title, detail)

    def _update_step_navigation(self, index):
        visible_rows = [row for row in range(self.nav.count())
                        if not self.nav.isRowHidden(row)]
        if index < 0 or index >= self.nav.count():
            self.step_hint.setText("SELECT A WORKFLOW STEP")
            self.previous_step_button.setEnabled(False)
            self.next_step_button.setEnabled(False)
            return
        if index not in visible_rows:
            self.step_hint.setText("ADVANCED TOOL · " + self.nav.item(index).text().upper())
            self.previous_step_button.setEnabled(False)
            self.next_step_button.setEnabled(False)
            return
        position = visible_rows.index(index)
        self.step_hint.setText(
            f"STEP {position + 1} OF {len(visible_rows)} · {self.nav.item(index).text().split('  ', 1)[-1].upper()}"
        )
        self.previous_step_button.setEnabled(position > 0)
        has_next = position < len(visible_rows) - 1
        self.next_step_button.setEnabled(has_next)
        self.next_step_button.setText("Continue →" if has_next else "End of steps")

    def go_to_previous_step(self):
        visible_rows = [row for row in range(self.nav.count())
                        if not self.nav.isRowHidden(row)]
        current = self.nav.currentRow()
        if current not in visible_rows:
            return
        position = visible_rows.index(current)
        if position > 0:
            self.nav.setCurrentRow(visible_rows[position - 1])

    def go_to_next_step(self):
        visible_rows = [row for row in range(self.nav.count())
                        if not self.nav.isRowHidden(row)]
        current = self.nav.currentRow()
        if current not in visible_rows:
            return
        if current == 0 and (not self.workbook_path or not self.pdf_path):
            QMessageBox.information(
                self, "Files still needed",
                "Select both the Excel master workbook and the completed customer PDF before continuing. "
                "Your original files remain unchanged.",
            )
            return
        if current == 1:
            if not self.candidates:
                QMessageBox.information(
                    self, "Extraction needs attention",
                    "No review fields are available yet. Follow the recovery guidance above, correct the Data field layout or PDF selection, and run extraction again before continuing.",
                )
                return
            self.refresh_approval()
        if current == 3:
            # Refresh preview only when the operator actually moves to that step.
            self.refresh_preview()
            return
        position = visible_rows.index(current)
        if position < len(visible_rows) - 1:
            self.nav.setCurrentRow(visible_rows[position + 1])

    def _workflow_start(self, title, detail):
        self.workflow_panel.set_busy(title, detail)
        QApplication.processEvents()

    def _workflow_progress(self, title, detail, value):
        self.workflow_panel.update_progress(title, detail, value)
        QApplication.processEvents()

    def _workflow_complete(self, title, detail):
        self.workflow_panel.complete(title, detail)
        QApplication.processEvents()

    def _workflow_failed(self, title, exc, solution):
        self.workflow_panel.failed(title, explain_error(exc, title), solution)
        QApplication.processEvents()

    def set_ui_mode(self, mode):
        """Beginner mode keeps the core workflow visible; advanced tools remain available."""
        advanced = str(mode).casefold() == "advanced"
        for row in (5, 6):
            self.nav.setRowHidden(row, not advanced)
        if not advanced and self.nav.currentRow() in (5, 6):
            self.nav.setCurrentRow(0)
        self.settings.setValue("ui_mode", "Advanced" if advanced else "Beginner")
        self._update_step_navigation(self.nav.currentRow())

    def offer_first_run_tour(self):
        # A delayed first-run callback must never open a modal dialog after the
        # window has been closed or in headless UI tests where it was never shown.
        if not self.isVisible():
            return
        if self.settings.value("tour_completed", "false") == "true":
            return
        self.show_guided_tour()

    def show_guided_tour(self):
        tour = GuidedTour(self)
        if tour.exec() == QDialog.DialogCode.Accepted:
            self.settings.setValue("tour_completed", "true")

    def export_redacted_diagnostics(self):
        default = Path.home() / "Desktop" / "AOF-Desk-Diagnostics.json"
        path, _ = QFileDialog.getSaveFileName(
            self, "Save privacy-safe diagnostics", str(default), "JSON files (*.json)")
        if not path:
            return
        try:
            output = write_redacted_diagnostics(path)
            QMessageBox.information(
                self, "Diagnostics saved",
                "Technical diagnostics saved to:\n" + str(output)
                + "\n\nThis report does not include customer documents, extracted values, "
                "account identifiers, or personal file paths."
            )
        except Exception as exc:
            QMessageBox.critical(self, "Diagnostics error",
                                 explain_error(exc, "exporting redacted diagnostics"))

    def _add_page(self, page):
        """Place each workflow page in a resizable scroll viewport."""
        page.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setWidget(page)
        self.stack.addWidget(scroll)

    def _import_page(self):
        """Beginner-friendly dashboard and safe file intake entry point."""
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(18, 18, 18, 22)
        box.setSpacing(16)

        hero = QFrame()
        hero.setObjectName("heroCard")
        hero_layout = QVBoxLayout(hero)
        hero_layout.setContentsMargins(26, 24, 26, 24)
        hero_layout.setSpacing(9)

        eyebrow = QLabel("AOF DESK  /  WORKSPACE")
        eyebrow.setStyleSheet("color:#52739e; font-size:9pt; font-weight:700; letter-spacing:1px;")
        title = QLabel("Welcome. Let's get your forms ready.")
        title.setObjectName("heroTitle")
        title.setWordWrap(True)
        subtitle = QLabel(
            "Extract customer details from a filled PDF, review every value, "
            "then update a separate copy of your Excel workbook."
        )
        subtitle.setObjectName("heroSubtitle")
        subtitle.setWordWrap(True)
        safety = QLabel(
            "Your original PDF and Excel workbook are kept unchanged. "
            "Nothing is written to the master sheet until you approve it."
        )
        safety.setWordWrap(True)
        safety.setStyleSheet(
            "background:#edf6f1; color:#245c43; border:1px solid #d4e9dc; "
            "border-radius:9px; padding:10px 12px; font-weight:600;"
        )
        hero_layout.addWidget(eyebrow)
        hero_layout.addWidget(title)
        hero_layout.addWidget(subtitle)
        hero_layout.addSpacing(5)
        hero_layout.addWidget(safety)
        box.addWidget(hero)

        steps_title = QLabel("Your workflow")
        steps_title.setObjectName("sectionTitle")
        box.addWidget(steps_title)
        steps = QHBoxLayout()
        steps.setSpacing(10)
        for number, heading, detail in (
            ("01", "Select files", "Choose the workbook and filled PDF."),
            ("02", "Review values", "Check OCR results and correct anything missed."),
            ("03", "Approve & export", "Update a new workbook and export selected forms."),
        ):
            card = QFrame()
            card.setObjectName("actionCard")
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(15, 14, 15, 14)
            card_layout.setSpacing(6)
            badge = QLabel(number)
            badge.setObjectName("stepNumber")
            badge.setMaximumWidth(42)
            heading_label = QLabel(heading)
            heading_label.setStyleSheet("font-weight:700; color:#1d3150;")
            detail_label = QLabel(detail)
            detail_label.setObjectName("muted")
            detail_label.setWordWrap(True)
            card_layout.addWidget(badge)
            card_layout.addWidget(heading_label)
            card_layout.addWidget(detail_label)
            card_layout.addStretch()
            steps.addWidget(card, 1)
        box.addLayout(steps)

        files_title = QLabel("Start a task")
        files_title.setObjectName("sectionTitle")
        box.addWidget(files_title)
        files_row = QHBoxLayout()
        files_row.setSpacing(12)

        workbook_card = QFrame()
        workbook_card.setObjectName("actionCard")
        workbook_layout = QVBoxLayout(workbook_card)
        workbook_layout.setContentsMargins(17, 16, 17, 16)
        workbook_layout.setSpacing(9)
        workbook_heading = QLabel("1. Excel master workbook")
        workbook_heading.setStyleSheet("font-weight:700; color:#1d3150;")
        self.xlsx_label = QLabel("No Excel workbook selected")
        self.xlsx_label.setObjectName("muted")
        self.xlsx_label.setWordWrap(True)
        xbtn = QPushButton("Choose Excel workbook")
        xbtn.setObjectName("primaryButton")
        xbtn.clicked.connect(self.choose_workbook)
        workbook_layout.addWidget(workbook_heading)
        workbook_layout.addWidget(self.xlsx_label)
        workbook_layout.addWidget(xbtn)
        workbook_layout.addStretch()

        pdf_card = QFrame()
        pdf_card.setObjectName("actionCard")
        pdf_layout = QVBoxLayout(pdf_card)
        pdf_layout.setContentsMargins(17, 16, 17, 16)
        pdf_layout.setSpacing(9)
        pdf_heading = QLabel("2. Filled account-opening PDF")
        pdf_heading.setStyleSheet("font-weight:700; color:#1d3150;")
        self.pdf_label = QLabel("No PDF selected")
        self.pdf_label.setObjectName("muted")
        self.pdf_label.setWordWrap(True)
        pbtn = QPushButton("Choose filled PDF")
        pbtn.setObjectName("quietButton")
        pbtn.clicked.connect(self.choose_pdf)
        pdf_layout.addWidget(pdf_heading)
        pdf_layout.addWidget(self.pdf_label)
        pdf_layout.addWidget(pbtn)
        pdf_layout.addStretch()

        files_row.addWidget(workbook_card, 1)
        files_row.addWidget(pdf_card, 1)
        box.addLayout(files_row)

        reset_row = QHBoxLayout()
        self.new_customer_button = QPushButton("New customer · clear previous customer data")
        self.new_customer_button.setObjectName("quietButton")
        self.new_customer_button.clicked.connect(self.new_customer)
        reset_note = QLabel("Start a separate customer session from the original template.")
        reset_note.setObjectName("muted")
        reset_note.setWordWrap(True)
        reset_row.addWidget(reset_note, 1)
        reset_row.addWidget(self.new_customer_button)
        box.addLayout(reset_row)

        batch_row = QHBoxLayout()
        self.batch_status = QLabel("Batch mode: no PDFs queued.")
        self.batch_status.setObjectName("muted")
        self.batch_status.setWordWrap(True)
        batch_button = QPushButton("Choose multiple customer PDFs")
        batch_button.clicked.connect(self.choose_batch_pdfs)
        self.batch_continue_button = QPushButton("Continue batch")
        self.batch_continue_button.clicked.connect(self.continue_batch)
        self.batch_continue_button.setEnabled(False)
        batch_row.addWidget(self.batch_status, 1)
        batch_row.addWidget(batch_button)
        batch_row.addWidget(self.batch_continue_button)
        box.addLayout(batch_row)

        practice_row = QHBoxLayout()
        practice_note = QLabel("No sample files yet? Practice safely with fictional data.")
        practice_note.setObjectName("muted")
        practice_note.setWordWrap(True)
        practice_button = QPushButton("Try sample practice")
        practice_button.setObjectName("quietButton")
        practice_button.clicked.connect(self.start_practice_mode)
        practice_row.addWidget(practice_note, 1)
        practice_row.addWidget(practice_button)
        box.addLayout(practice_row)

        details_title = QLabel("Workbook and PDF status")
        details_title.setObjectName("sectionTitle")
        box.addWidget(details_title)
        self.summary = QTableWidget(0, 4)
        self.summary.setHorizontalHeaderLabels(["Sheet", "Rows", "Columns", "Merged cells"])
        self.summary.horizontalHeader().setStretchLastSection(True)
        self.summary.setAlternatingRowColors(True)
        self.summary.setMaximumHeight(180)
        box.addWidget(self.summary)
        self.pdf_summary = QLabel("PDF extraction summary will appear here.")
        self.pdf_summary.setWordWrap(True)
        self.pdf_summary.setObjectName("muted")
        box.addWidget(self.pdf_summary)
        box.addStretch()
        return page

    def _extract_page(self):
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(18, 16, 18, 18)
        box.setSpacing(12)

        heading = QLabel("Review extracted information")
        heading.setObjectName("brand")
        box.addWidget(heading)

        instruction = QFrame()
        instruction.setObjectName("actionCard")
        instruction_layout = QVBoxLayout(instruction)
        instruction_layout.setContentsMargins(15, 12, 15, 12)
        instruction_text = QLabel(
            "Check the detected values before they reach Excel. Select a row to correct a missed field "
            "with PDF-area OCR, or load a verified correction from the AOF_Extraction sheet. "
            "Nothing is saved to Data until you approve it."
        )
        instruction_text.setWordWrap(True)
        instruction_layout.addWidget(instruction_text)
        box.addWidget(instruction)

        scope_row = QHBoxLayout()
        scope_label = QLabel("PDF label profile")
        scope_label.setStyleSheet("font-weight:700;")
        scope_row.addWidget(scope_label)
        self.form_scope_combo = QComboBox()
        self.form_scope_combo.addItem("Auto-detect", "*")
        self.form_scope_combo.setMinimumWidth(190)
        scope_row.addWidget(self.form_scope_combo)
        scope_row.addStretch()
        box.addLayout(scope_row)

        scope_note = QLabel(
            "The profile helps match different PDF labels; it does not select the destination form. "
            "Approved values always update the Data master sheet. Choose output forms separately."
        )
        scope_note.setObjectName("muted")
        scope_note.setWordWrap(True)
        box.addWidget(scope_note)

        self.candidate_table = QTableWidget(0, 9)
        self.candidate_table.setHorizontalHeaderLabels(
            ["English field", "Candidate value", "PDF page", "Source",
             "OCR confidence", "Target", "Mapping", "PDF label (editable)", "Decision"])
        self.candidate_table.horizontalHeader().setStretchLastSection(True)
        self.candidate_table.setAlternatingRowColors(True)
        self.candidate_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.candidate_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.candidate_table.verticalHeader().setDefaultSectionSize(40)
        self.candidate_table.setColumnWidth(0, 180)
        self.candidate_table.setColumnWidth(1, 210)
        self.candidate_table.setColumnWidth(2, 68)
        self.candidate_table.setColumnWidth(3, 125)
        self.candidate_table.setColumnWidth(4, 92)
        self.candidate_table.setColumnWidth(5, 135)
        self.candidate_table.setColumnWidth(6, 115)
        self.candidate_table.setColumnWidth(7, 175)
        self.candidate_table.itemChanged.connect(self._candidate_item_changed)
        box.addWidget(self.candidate_table, 1)

        recovery_row = QHBoxLayout()
        rerun = QPushButton("Re-run extraction")
        rerun.setObjectName("primaryButton")
        rerun.clicked.connect(self.run_extraction)
        region = QPushButton("Read selected PDF area")
        region.clicked.connect(lambda: _select_pdf_region(self))
        corrections = QPushButton("Load verified corrections")
        corrections.clicked.connect(lambda: _load_sheet_corrections(self))
        for button in (rerun, region, corrections):
            recovery_row.addWidget(button)
        recovery_row.addStretch()
        box.addLayout(recovery_row)

        decision_row = QHBoxLayout()
        learning = QPushButton("Approve label learning")
        learning.clicked.connect(lambda: _approve_selected_learning(self))
        keep = QPushButton("Keep all")
        keep.clicked.connect(lambda: self.set_all_decisions("Keep"))
        update = QPushButton("Update all")
        update.clicked.connect(lambda: self.set_all_decisions("Update"))
        clear = QPushButton("Clear all")
        clear.clicked.connect(lambda: self.set_all_decisions("Clear"))
        forms = QPushButton("Choose output forms")
        forms.clicked.connect(lambda: self.nav.setCurrentRow(3))
        approval = QPushButton("Review proposed changes  →")
        approval.setObjectName("primaryButton")
        approval.clicked.connect(lambda: (self.refresh_approval(), self.nav.setCurrentRow(2)))
        for button in (learning, keep, update, clear, forms):
            decision_row.addWidget(button)
        decision_row.addStretch()
        decision_row.addWidget(approval)
        box.addLayout(decision_row)
        return page

    def _learning_page(self):
        page = QWidget()
        box = QVBoxLayout(page)
        heading = QLabel("Teach AOF Desk your labels")
        heading.setObjectName("brand")
        box.addWidget(heading)
        box.addWidget(QLabel("Map an alternate PDF label to the exact field label in Data. "
                             "Use form scope when the same wording means different things on different forms. "
                             "For a new field, add its label and destination to Data first; you can then teach its PDF label here."))
        self.alias_input = QLineEdit()
        self.alias_input.setPlaceholderText("Printed label, e.g. Customer's Full Name")
        self.field_input = QLineEdit()
        self.field_input.setPlaceholderText("Exact field label from Data sheet")
        self.form_input = QLineEdit()
        self.form_input.setPlaceholderText("Form scope (optional; * means all forms)")
        self.sheet_input = QLineEdit("Data")
        self.sheet_input.setPlaceholderText("Destination sheet (Data master)")
        self.sheet_input.setReadOnly(True)
        self.cell_input = QLineEdit()
        self.cell_input.setPlaceholderText("Data destination cell (optional, e.g. E6)")
        for widget in (self.alias_input, self.field_input, self.form_input,
                       self.sheet_input, self.cell_input):
            box.addWidget(widget)
        row = QHBoxLayout()
        teach = QPushButton("Save learning rule")
        teach.clicked.connect(self.teach_label)
        export = QPushButton("Export rules")
        export.clicked.connect(self.export_rules)
        imp = QPushButton("Import rules")
        imp.clicked.connect(self.import_rules)
        remove = QPushButton("Remove selected rule")
        remove.clicked.connect(self.remove_selected_rule)
        row.addWidget(teach)
        row.addWidget(export)
        row.addWidget(imp)
        row.addWidget(remove)
        box.addLayout(row)
        self.rules_summary = QLabel(
            f"{len(self.learning.rules)} saved local rules · storage: {self.learning.path}"
        )
        self.rules_summary.setWordWrap(True)
        box.addWidget(self.rules_summary)
        self.rules_list = QListWidget()
        box.addWidget(self.rules_list, 1)
        self.refresh_rules_list()
        return page

    def _backup_page(self):
        page = QWidget()
        box = QVBoxLayout(page)
        heading = QLabel("Backups and recovery")
        heading.setObjectName("brand")
        box.addWidget(heading)
        box.addWidget(QLabel("Create a timestamped copy of a workbook, or restore a previous copy. "
                             "Restoring over an existing file first backs up the current file."))
        row = QHBoxLayout()
        create = QPushButton("Back up workbook")
        create.clicked.connect(self.create_backup)
        restore = QPushButton("Restore selected backup")
        restore.clicked.connect(self.restore_selected_backup)
        row.addWidget(create)
        row.addWidget(restore)
        box.addLayout(row)
        self.backup_list = QListWidget()
        box.addWidget(self.backup_list, 1)
        self.refresh_backups()
        return page





    def show_user_guide(self):
        HelpCenterDialog(self).exec()

    def _install_decision_buttons(self, row, selected="Keep"):
        from PySide6.QtWidgets import QWidget, QHBoxLayout
        holder = QWidget()
        layout = QHBoxLayout(holder)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(4)
        buttons = {}
        for label in ("Keep", "Update", "Clear"):
            button = QPushButton(label)
            button.setMinimumWidth(62)
            button.clicked.connect(lambda checked=False, r=row, value=label: self._set_row_decision(r, value))
            buttons[label] = button
            layout.addWidget(button)
        holder._decision_buttons = buttons
        self.candidate_table.setCellWidget(row, 8, holder)
        self._set_row_decision(row, selected)

    def current_form_scope(self):
        """Return the stored matching scope, not its user-facing display label."""
        value = self.form_scope_combo.currentData()
        return str(value if value is not None else (self.form_scope_combo.currentText() or "*"))

    def _candidate_item_changed(self, item):
        """Keep review edits pending; learning requires a separate approval action."""
        if getattr(self, "_loading_candidates", False) or item is None:
            return
        row = item.row()
        if row >= len(self.candidates):
            return
        candidate = self.candidates[row]
        if item.column() == 7:
            candidate["source_label"] = item.text().strip()
            self.status.setText("Mapping edit is pending. Use Approve label learning to save it for future forms.")
        elif item.column() == 1:
            candidate["value"] = item.text().strip()
            candidate["manual_verified"] = True
            candidate["source"] = "Operator-entered correction"
            candidate["confidence"] = None
            candidate["low_confidence_words"] = 0
            self.candidate_table.item(row, 3).setText(candidate["source"])
            self.candidate_table.item(row, 4).setText("Manually verified")
            self.candidate_table.item(row, 6).setText("Manual correction · validate before Update")

    def _row_decision(self, row):
        holder = self.candidate_table.cellWidget(row, 8)
        return getattr(holder, "_selected_decision", "Keep") if holder else "Keep"

    def _set_row_decision(self, row, decision):
        holder = self.candidate_table.cellWidget(row, 8)
        if not holder:
            return
        holder._selected_decision = decision
        styles = {
            "Keep": "background:#e8eef7;border:1px solid #b8c7dc;",
            "Update": "background:#d9f3e5;border:1px solid #55a879;",
            "Clear": "background:#fde7e7;border:1px solid #d87979;"
        }
        for label, button in getattr(holder, "_decision_buttons", {}).items():
            button.setCheckable(True)
            button.setChecked(label == decision)
            button.setStyleSheet("QPushButton { " + styles[label] + " color:#172033; font-weight:700; }")

    def set_all_decisions(self, decision):
        if decision == "Clear":
            answer = QMessageBox.question(
                self, "Confirm bulk clear",
                "Set every extracted field to Clear? This will erase those target cells in the new output workbook.")
            if answer != QMessageBox.StandardButton.Yes:
                return
        for row in range(self.candidate_table.rowCount()):
            self._set_row_decision(row, decision)

    def _approval_page(self):
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(18, 16, 18, 18)
        box.setSpacing(13)

        heading = QLabel("Confirm changes before saving")
        heading.setObjectName("brand")
        box.addWidget(heading)

        status_card = QFrame()
        status_card.setObjectName("actionCard")
        status_layout = QVBoxLayout(status_card)
        status_layout.setContentsMargins(16, 13, 16, 13)
        self.approval_status = QLabel("Review candidate decisions before saving.")
        self.approval_status.setWordWrap(True)
        status_layout.addWidget(self.approval_status)
        box.addWidget(status_card)

        table_title = QLabel("Proposed changes")
        table_title.setObjectName("sectionTitle")
        box.addWidget(table_title)
        self.approval_table = QTableWidget(0, 4)
        self.approval_table.setHorizontalHeaderLabels(
            ["Data field", "Approved value", "Destination", "Decision"])
        self.approval_table.horizontalHeader().setStretchLastSection(True)
        self.approval_table.setAlternatingRowColors(True)
        self.approval_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.approval_table.verticalHeader().setDefaultSectionSize(38)
        box.addWidget(self.approval_table, 1)

        note = QLabel(
            "Keep = no change. Update = write the reviewed value. Clear = explicitly clear the destination. "
            "Saving creates a NEW workbook; your source workbook is not overwritten."
        )
        note.setObjectName("muted")
        note.setWordWrap(True)
        box.addWidget(note)

        row = QHBoxLayout()
        refresh = QPushButton("Refresh summary")
        refresh.clicked.connect(self.refresh_approval)
        back = QPushButton("Back to extraction")
        back.clicked.connect(lambda: self.nav.setCurrentRow(1))
        save = QPushButton("Save approved changes to a NEW workbook")
        save.setObjectName("primaryButton")
        save.clicked.connect(self.save_reviewed_workbook)
        row.addWidget(back)
        row.addWidget(refresh)
        row.addStretch()
        row.addWidget(save)
        box.addLayout(row)
        return page

    def refresh_approval(self):
        if not hasattr(self, "approval_table"):
            return
        self.approval_table.setRowCount(0)
        if not self.candidates:
            self.approval_status.setText("No extracted candidates yet. Import a workbook and PDF first.")
            return
        selected = []
        for row, candidate in enumerate(self.candidates):
            decision = self._row_decision(row)
            value_item = self.candidate_table.item(row, 1)
            value = value_item.text() if value_item else candidate.get("value", "")
            if decision != "Keep":
                selected.append((candidate, value, decision))
        self.approval_table.setRowCount(len(selected))
        for row, (candidate, value, decision) in enumerate(selected):
            destination = (candidate.get("target_sheet") or "Data") + "!" + str(candidate.get("target_cell") or "")
            for col, text_value in enumerate([candidate["field"], value, destination, decision]):
                self.approval_table.setItem(row, col, QTableWidgetItem(str(text_value)))
        self.approval_status.setText(
            str(len(selected)) + " proposed change(s). Keep means no change; Clear is explicit. "
            "The PDF is the source of customer values; existing Excel values are not compared. "
            "Approved updates are written to the Data master sheet. Choose form sheets separately for preview / export. "
            "The source workbook is never overwritten.")

    def _forms_page(self):
        page = QWidget()
        box = QVBoxLayout(page)
        heading = QLabel("Choose form sheets")
        heading.setObjectName("brand")
        box.addWidget(heading)
        box.addWidget(QLabel(
            "Choose which workbook forms to preview, print or export. Data is the single master destination; "
            "formulas and linked cells on each selected sheet read from Data. This selection does not change when extraction is re-run."
        ))
        self.forms_summary = QLabel("No output forms selected yet.")
        self.forms_summary.setObjectName("muted")
        box.addWidget(self.forms_summary)
        discovery_help = QLabel(
            "After selecting sheets, choose Find relevant fields. AOF Desk checks formulas for direct "
            "links to Data cells and shows the exact master fields used by those forms. If the template "
            "uses named ranges, VBA or fixed values, it safely keeps the complete Data field list."
        )
        discovery_help.setWordWrap(True)
        discovery_help.setObjectName("muted")
        box.addWidget(discovery_help)
        self.form_discovery_summary = QLabel("Relevant Data fields have not been scanned yet.")
        self.form_discovery_summary.setWordWrap(True)
        self.form_discovery_summary.setObjectName("muted")
        box.addWidget(self.form_discovery_summary)
        self.form_discovery_table = QTableWidget(0, 3)
        self.form_discovery_table.setHorizontalHeaderLabels(["Data field", "Destination", "PDF label hint"])
        self.form_discovery_table.horizontalHeader().setStretchLastSection(True)
        self.form_discovery_table.setAlternatingRowColors(True)
        self.form_discovery_table.setMaximumHeight(220)
        box.addWidget(self.form_discovery_table)
        self.forms_list = QListWidget()
        self.forms_list.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.forms_list.itemChanged.connect(self.update_forms_summary)
        box.addWidget(self.forms_list, 1)
        row = QHBoxLayout()
        all_btn = QPushButton("Select all")
        all_btn.clicked.connect(lambda: self.set_form_checks(True))
        none_btn = QPushButton("Select none")
        none_btn.clicked.connect(lambda: self.set_form_checks(False))
        find_btn = QPushButton("Find relevant fields")
        find_btn.setObjectName("primaryButton")
        find_btn.clicked.connect(self.discover_form_fields)
        preview_btn = QPushButton("Preview selected sheets")
        preview_btn.clicked.connect(self.refresh_preview)
        row.addWidget(all_btn)
        row.addWidget(none_btn)
        row.addStretch()
        row.addWidget(find_btn)
        row.addWidget(preview_btn)
        box.addLayout(row)
        return page

    def _preview_page(self):
        page = QWidget()
        box = QVBoxLayout(page)
        heading = QLabel("Preview, export and print")
        heading.setObjectName("brand")
        box.addWidget(heading)
        box.addWidget(QLabel("Preview uses workbook cell values and basic formatting. Excel pagination, shapes and VBA-driven layouts may differ."))
        self.preview = QTextBrowser()
        box.addWidget(self.preview, 1)
        row = QHBoxLayout()
        refresh = QPushButton("Refresh preview")
        refresh.clicked.connect(self.refresh_preview)
        export = QPushButton("Export selected sheets to PDF")
        export.clicked.connect(self.export_selected_pdf)
        print_btn = QPushButton("Print selected sheets")
        print_btn.clicked.connect(self.print_selected_sheets)
        row.addWidget(refresh)
        row.addWidget(export)
        row.addWidget(print_btn)
        box.addLayout(row)
        return page

    def active_workbook_path(self):
        if self.output_workbook_path and self.output_workbook_path.is_file():
            return self.output_workbook_path
        return self.workbook_path

    def selected_form_names(self):
        return [self.forms_list.item(i).text() for i in range(self.forms_list.count())
                if self.forms_list.item(i).checkState() == Qt.CheckState.Checked]

    def update_forms_summary(self, *_):
        if not hasattr(self, "forms_summary"):
            return
        selected = self.selected_form_names()
        preview = ", ".join(selected[:5])
        if len(selected) > 5:
            preview += f", and {len(selected) - 5} more"
        self.forms_summary.setText(
            f"{len(selected)} output form sheet(s) selected: {preview or 'none'}. "
            "This selection is separate from PDF matching and is retained when extraction is re-run."
        )

    def set_form_checks(self, checked):
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        for i in range(self.forms_list.count()):
            self.forms_list.item(i).setCheckState(state)
        self.update_forms_summary()

    def discover_form_fields(self):
        """Inspect selected output sheets and report their direct Data dependencies."""
        source = self.active_workbook_path()
        if not source or not source.is_file():
            QMessageBox.information(self, "Select workbook", "Choose an Excel workbook first.")
            return
        names = self.selected_form_names()
        if not names:
            QMessageBox.information(self, "Select form sheets", "Tick one or more output sheets first.")
            return
        try:
            schema = getattr(self, "schema", None) or read_data_extraction_schema(
                source, read_extraction_schema(source)
            )
            if not schema:
                raise ValueError("No required fields were detected on the Data master sheet.")
            result = find_data_fields_used_by_sheets(source, names, schema)
            self.form_field_discovery = result
            relevant_targets = {
                str(item.get("target_cell", "")).replace("$", "").upper()
                for item in (result["fields"] if result["has_direct_links"] else schema)
            }
            for row, candidate in enumerate(self.candidates):
                target = str(candidate.get("target_cell", "")).replace("$", "").upper()
                candidate["selected_form_relevant"] = bool(target and target in relevant_targets)
                if hasattr(self, "candidate_table") and row < self.candidate_table.rowCount():
                    status_item = self.candidate_table.item(row, 6)
                    if status_item:
                        suffix = " · selected-form linked" if candidate["selected_form_relevant"] else " · other Data field (kept)"
                        status_item.setText(status_item.text().split(" · selected-form", 1)[0]
                                             .split(" · other Data field", 1)[0] + suffix)
            shown_fields = result["fields"] if result["has_direct_links"] else schema
            self.form_discovery_table.setRowCount(len(shown_fields))
            for row, field in enumerate(shown_fields):
                destination = str(field.get("target_sheet") or "Data") + "!" + str(field.get("target_cell") or "")
                values = [field.get("field", ""), destination, field.get("pdf_label", "")]
                for column, value in enumerate(values):
                    self.form_discovery_table.setItem(row, column, QTableWidgetItem(str(value)))
            if result["has_direct_links"]:
                self.form_discovery_summary.setText(
                    f"Found {result['matched_fields']} of {result['all_fields']} Data fields directly "
                    f"referenced by {len(names)} selected sheet(s), across {result['formula_count']} formulas. "
                    "These are dependency hints; AOF Desk still keeps every Data field available for review "
                    "so indirect or manually entered fields are not silently missed."
                )
                if result["unmatched_data_references"]:
                    self.form_discovery_summary.setText(
                        self.form_discovery_summary.text() + "\nUnmapped Data references: "
                        + ", ".join(result["unmatched_data_references"][:20])
                    )
            else:
                self.form_discovery_summary.setText(
                    "No direct Data-cell formulas were found. " + result["unresolved_reason"]
                    + f" Showing all {len(schema)} authoritative Data fields; no fields have been excluded."
                )
            self._workflow_complete(
                "Form field scan complete",
                f"Inspected {len(names)} selected form sheet(s). {len(shown_fields)} relevant field row(s) are shown."
            )
        except Exception as exc:
            self._workflow_failed(
                "Find relevant form fields", exc,
                "Confirm the selected sheets still exist and that the working workbook is accessible. "
                "If the workbook uses macros or named ranges, continue with the complete Data field list."
            )
            QMessageBox.critical(self, "Form field scan error", explain_error(exc, "finding form fields"))

    def refresh_preview(self):
        source = self.active_workbook_path()
        if not source:
            QMessageBox.information(self, "Select workbook", "Choose an Excel workbook first.")
            return
        names = self.selected_form_names()
        if not names:
            QMessageBox.information(self, "Select sheets", "Tick at least one form sheet first.")
            return
        self.nav.setCurrentRow(4)
        self._workflow_start("Preview forms", "Rendering a preview of the selected output sheets.")
        try:
            self.preview.setHtml(workbook_sheets_html(source, names))
            self._workflow_complete("Preview ready", f"Previewed {len(names)} selected sheet(s). This is a guide; use native Excel PDF export for the closest print fidelity.")
        except Exception as exc:
            self._workflow_failed("Preview forms", exc, "Confirm the workbook is saved and at least one output sheet is selected. If Excel has the file locked, close it and refresh the preview.")
            QMessageBox.critical(self, "Preview error", explain_error(exc, "PDF preview"))

    def export_selected_pdf(self):
        source = self.active_workbook_path()
        if not source:
            QMessageBox.information(self, "Select workbook", "Choose an Excel workbook first.")
            return
        names = self.selected_form_names()
        if not names:
            QMessageBox.information(self, "Select sheets", "Tick at least one form sheet first.")
            return
        default = source.with_name(source.stem + "_selected_forms.pdf")
        path, _ = QFileDialog.getSaveFileName(self, "Export selected forms", str(default), "PDF files (*.pdf)")
        if not path:
            return
        self._workflow_start("PDF export", "Preparing the selected form sheets for PDF export. Native Excel layout is preferred.")
        try:
            self.workflow_panel.set_busy("PDF export", "Microsoft Excel is rendering the selected sheets with their native print settings.")
            QApplication.processEvents()
            try:
                export_sheets_to_pdf(source, names, path)
                self._workflow_complete("PDF exported", "Selected sheets were exported using Microsoft Excel native print settings.")
                self.status.setText("Selected sheets exported using Microsoft Excel print engine")
                QMessageBox.information(
                    self, "PDF exported",
                    "Saved " + str(len(names)) + " sheet(s) using Microsoft Excel's native print engine:\n"
                    + path + "\n\nOriginal worksheet print areas, page setup and pagination were used."
                )
                return
            except Exception as native_error:
                answer = QMessageBox.question(
                    self, "Native Excel export unavailable",
                    "AOF Desk could not use Microsoft Excel's native PDF export.\n\n"
                    + str(native_error) + "\n\n"
                    "Do you want to create an APPROXIMATE PDF instead? It may not preserve "
                    "complex objects, exact pagination or pixel-perfect layout.",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if answer != QMessageBox.StandardButton.Yes:
                    self.status.setText("PDF export cancelled · reviewed Excel workbook remains safe")
                    self.workflow_panel.show_step("PDF export cancelled", "No PDF was created. Your reviewed Excel workbook is still safe.")
                    return
            self.workflow_panel.set_busy("Approximate PDF export", "Reconstructing selected sheets. The final layout must be checked against Excel.")
            QApplication.processEvents()
            document = QTextDocument()
            document.setHtml(workbook_sheets_html(source, names))
            printer = QPrinter(QPrinter.PrinterMode.HighResolution)
            printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
            printer.setOutputFileName(path)
            document.print(printer)
            self._workflow_complete("Approximate PDF exported", "The reconstructed PDF was created. Check its page breaks and layout against Excel before using it for banking submission.")
            self.status.setText("Approximate PDF export completed")
            QMessageBox.warning(
                self, "Approximate PDF exported",
                "Saved an approximate PDF for " + str(len(names)) + " sheet(s):\n" + path
                + "\n\nThis PDF was reconstructed from workbook cells and is NOT guaranteed "
                "to match Excel's original print layout. For bank submission, use Excel's native PDF export."
            )
        except Exception as exc:
            self._workflow_failed("PDF export", exc, "Confirm the workbook opens in Excel, close any PDF with the same output name, and retry. If native Excel export is unavailable, review the explicit approximate-export warning before continuing.")
            QMessageBox.critical(self, "PDF export error", explain_error(exc, "PDF export"))

    def print_selected_sheets(self):
        source = self.active_workbook_path()
        if not source:
            QMessageBox.information(self, "Select workbook", "Choose an Excel workbook first.")
            return
        names = self.selected_form_names()
        if not names:
            QMessageBox.information(self, "Select sheets", "Tick at least one form sheet first.")
            return
        answer = QMessageBox.question(
            self, "Approximate print preview",
            "This direct print option reconstructs the selected sheets and may not preserve "
            "Excel's exact page layout. For the closest match, cancel and use "
            "'Export selected sheets to PDF' with Microsoft Excel's native print engine, "
            "then print that PDF.\n\nContinue with approximate printing?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            document = QTextDocument()
            document.setHtml(workbook_sheets_html(source, names))
            printer = QPrinter(QPrinter.PrinterMode.HighResolution)
            dialog = QPrintDialog(printer, self)
            if dialog.exec() == QPrintDialog.DialogCode.Accepted:
                self._workflow_start("Print selected sheets", "Sending the selected sheets to the Windows print system.")
                document.print(printer)
                self._workflow_complete("Print job sent", "The approximate print job was sent. Check the printed layout against the Excel workbook.")
                self.status.setText("Approximate print job sent")
        except Exception as exc:
            self._workflow_failed("Print selected sheets", exc, "Check that a printer is installed and online. For the closest layout match, export with Microsoft Excel's native PDF engine and print that PDF.")
            QMessageBox.critical(self, "Print error", explain_error(exc, "printing"))

    def _placeholder(self, heading, detail):
        page = QWidget()
        box = QVBoxLayout(page)
        h = QLabel(heading)
        h.setObjectName("brand")
        box.addWidget(h)
        d = QLabel(detail)
        d.setWordWrap(True)
        box.addWidget(d)
        box.addStretch()
        return page

    def choose_workbook(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Excel workbook", "", "Excel (*.xlsx *.xlsm)")
        if path:
            self.load_workbook_path(path)

    def load_workbook_path(self, path):
        self._workflow_start("Preparing workbook", "Creating a safety backup and an isolated working copy. This may take a moment.")
        try:
            source_path = Path(path)
            # Create and use a separate working copy immediately. The selected
            # source workbook is never opened for writing.
            backup = backup_file(source_path)
            self._workflow_progress("Preparing workbook", "Safety backup created. Preparing the protected working copy.", 25)
            self.workflow_panel.set_busy("Preparing workbook", "Excel is creating the protected working copy. Your original is not being edited.")
            QApplication.processEvents()
            working_dir = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "AOFDesk" / "Working"
            try:
                working_copy = prepare_working_copy_with_excel(source_path, working_dir=working_dir)
                self.native_excel_mode = True
            except Exception as native_error:
                answer = QMessageBox.question(
                    self, "Microsoft Excel automation unavailable",
                    str(native_error) + "\n\n"
                    "AOF Desk can continue in compatibility mode using a Python workbook library. "
                    "This can preserve common cells, formulas and formatting, but may remove complex "
                    "Excel shapes, drawings, ActiveX objects or workbook-specific features. "
                    "For strict form fidelity, install/repair Microsoft Excel and choose Cancel. "
                    "Continue in compatibility mode?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if answer != QMessageBox.StandardButton.Yes:
                    self.workflow_panel.show_step("Import cancelled", "No working copy was created. Your original workbook remains unchanged.")
                    return False
                self.workflow_panel.set_busy("Preparing workbook", "Creating a compatibility working copy. Complex Excel objects may not be preserved.")
                QApplication.processEvents()
                working_copy = prepare_working_copy(source_path, working_dir=working_dir)
                self.native_excel_mode = False
            cleanup_working_copies(working_dir, keep=working_copy)
            self.workflow_panel.set_busy("Inspecting workbook", "Reading sheet names, dimensions, and the Data master-field layout.")
            QApplication.processEvents()
            info = inspect_workbook(working_copy)
            self.workbook_path = source_path
            self.output_workbook_path = working_copy
            self.customer_identity_baseline = None
            self.identity_reconciliation = None
            self.xlsx_label.setText(source_path.name + "  ·  isolated working copy")
            self.summary.setRowCount(len(info["sheets"]))
            self.forms_list.clear()
            self.form_scope_combo.clear()
            self.form_scope_combo.addItem("Auto-detect", "*")
            helper_sheets = {"Data", "PDF_Extractor", "Labels", "Urdu_Map", "VBA_Setup", "AOF_Extraction"}
            from PySide6.QtWidgets import QListWidgetItem
            for sheet in info["sheets"]:
                if sheet["name"] not in helper_sheets:
                    self.form_scope_combo.addItem(sheet["name"])
                    item = QListWidgetItem(sheet["name"])
                    item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                    item.setCheckState(Qt.CheckState.Checked)
                    self.forms_list.addItem(item)
            for row, sheet in enumerate(info["sheets"]):
                for col, value in enumerate([sheet["name"], sheet["rows"],
                                             sheet["columns"], sheet["merged_ranges"]]):
                    self.summary.setItem(row, col, QTableWidgetItem(str(value)))
            self.update_forms_summary()
            self.status.setText("Source workbook protected · isolated working copy created")
            self._workflow_complete("Workbook ready", "Workbook inspected. Your source is protected and the working copy is ready. Next, choose the completed PDF.")
            QMessageBox.information(self, "Safe working copy ready",
                f"Original workbook (read-only):\n{source_path}\n\n"
                f"Working copy used by AOF Desk:\n{working_copy}\n\n"
                f"Safety backup of original:\n{backup}\n\n"
                "All app-generated sheets and changes stay in the working copy.")
            self.refresh_backups()
            if self.pdf_path:
                self.nav.setCurrentRow(1)
                self.run_extraction()
            return True
        except Exception as exc:
            self._workflow_failed("Workbook setup", exc, "Close the workbook in Excel, check that the file is not read-only or locked, confirm you have write access to its folder, then select it again.")
            QMessageBox.critical(self, "Workbook error", explain_error(exc, "workbook setup"))
            return False

    def new_customer(self, confirm=True, preserve_batch=False):
        """Start a clean customer session from the original workbook template."""
        if not self.workbook_path or not self.workbook_path.is_file():
            QMessageBox.information(self, "Select workbook", "Choose the original Excel template first.")
            return
        if confirm:
            answer = QMessageBox.question(
                self, "Start a new customer?",
                "AOF Desk will create a fresh working copy from the original selected workbook and "
                "clear only the Data destination cells. Formulas, labels, form sheets and the original "
                "workbook will remain unchanged. Current review values and the PDF selection will be reset. Continue?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return False
        self._workflow_start("Starting new customer", "Creating a clean working copy and clearing only customer value cells.")
        try:
            source = self.workbook_path
            schema = read_data_extraction_schema(source, read_extraction_schema(source))
            cells = list(dict.fromkeys(
                str(item.get("target_cell", "")).strip().upper()
                for item in schema if item.get("target_cell")
            ))
            if not cells:
                raise ValueError("No Data destination cells were found. The current customer session was not changed.")
            working_dir = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "AOFDesk" / "Working"
            if self.native_excel_mode:
                try:
                    working = prepare_working_copy_with_excel(source, working_dir=working_dir)
                    clear_customer_values_with_excel(working, cells)
                except Exception as native_error:
                    answer = QMessageBox.question(
                        self, "Excel-native reset unavailable",
                        str(native_error) + "\n\nContinue using compatibility mode? Complex workbook objects may not survive.",
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                        QMessageBox.StandardButton.No,
                    )
                    if answer != QMessageBox.StandardButton.Yes:
                        self.workflow_panel.show_step("New customer cancelled", "The previous customer session remains available.")
                        return
                    working = prepare_working_copy(source, working_dir=working_dir)
                    clear_customer_values_compat(working, cells)
                    self.native_excel_mode = False
            else:
                working = prepare_working_copy(source, working_dir=working_dir)
                clear_customer_values_compat(working, cells)
            cleanup_working_copies(working_dir, keep=working)
            self.output_workbook_path = working
            self.pdf_path = None
            self.pages = []
            self.candidates = []
            self.schema = schema
            self.form_field_discovery = None
            self.customer_identity_baseline = None
            self.identity_reconciliation = None
            self.applicant_review = {}
            self.candidate_table.setRowCount(0)
            self.approval_table.setRowCount(0)
            self.pdf_summary.setText("New customer session ready. Choose the new customer's completed PDF.")
            self.pdf_label.setText("No PDF selected")
            self.xlsx_label.setText(source.name + " · fresh customer working copy")
            if not preserve_batch:
                self.batch_pdf_paths = []
                self.batch_pdf_index = -1
                self.batch_status.setText("Batch mode: no PDFs queued.")
                self.batch_continue_button.setEnabled(False)
            self.form_discovery_table.setRowCount(0)
            self.form_discovery_summary.setText("Select output forms and scan their Data dependencies when ready.")
            self.status.setText("New customer session · previous customer values cleared from the working copy")
            self._workflow_complete("New customer ready", f"Cleared {len(cells)} Data value cell(s) in a fresh copy. The original workbook and form sheets were not changed.")
            self.nav.setCurrentRow(0)
            self.refresh_backups()
            return True
        except Exception as exc:
            self._workflow_failed("New customer reset", exc, "Confirm the original workbook is available and close it in Excel if compatibility mode cannot read it. No source workbook values are changed.")
            QMessageBox.critical(self, "New customer reset failed", explain_error(exc, "starting a new customer"))
            return False

    def write_candidates_to_workbook(self, workbook_path):
        if self.native_excel_mode:
            write_extraction_candidates_with_excel(workbook_path, self.candidates)
        else:
            write_extraction_candidates(workbook_path, self.candidates)

    def start_practice_mode(self):
        """Load a synthetic workbook/PDF pair so new users can practise immediately."""
        try:
            workbook_path, pdf_path = create_practice_files()
            previous_pdf_path = self.pdf_path
            self.pdf_path = None
            if not self.load_workbook_path(workbook_path):
                self.pdf_path = previous_pdf_path
                return
            self.pdf_path = pdf_path
            self.pdf_label.setText(pdf_path.name + "  ·  synthetic practice data")
            self.nav.setCurrentRow(1)
            self.run_extraction()
            QMessageBox.information(
                self, "Practice files ready",
                "AOF Desk loaded a synthetic sample workbook and PDF. No customer files were used.\n\n"
                "Try editing a value, using Keep or Update, and saving a new practice workbook. "
                "The original sample files are only training material."
            )
        except Exception as exc:
            QMessageBox.critical(self, "Practice mode error",
                                 explain_error(exc, "starting sample practice"))

    def choose_batch_pdfs(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Select customer PDFs for sequential review", "", "PDF files (*.pdf)"
        )
        if not paths:
            return
        self.batch_pdf_paths = [Path(path) for path in paths]
        self.batch_pdf_index = 0
        self.pdf_path = self.batch_pdf_paths[0]
        self.pdf_label.setText(f"{self.pdf_path.name} · batch 1 of {len(self.batch_pdf_paths)}")
        self.batch_status.setText(
            f"Batch queued: {len(self.batch_pdf_paths)} PDF(s). Each customer is reviewed and saved separately."
        )
        self.batch_continue_button.setEnabled(False)
        if self.workbook_path:
            self.nav.setCurrentRow(1)
            self.run_extraction()
        else:
            self.workflow_panel.show_step(
                "Batch PDFs selected",
                "Choose the original Excel template. AOF Desk will review the first PDF, then ask before moving to each next customer."
            )

    def continue_batch(self):
        """Prepare a clean workbook copy before loading the next queued customer PDF."""
        if not self.batch_pdf_paths:
            self.batch_status.setText("Batch mode: no PDFs queued.")
            self.batch_continue_button.setEnabled(False)
            return
        next_index = self.batch_pdf_index + 1
        if next_index >= len(self.batch_pdf_paths):
            completed = len(self.batch_pdf_paths)
            self.batch_pdf_paths = []
            self.batch_pdf_index = -1
            self.batch_status.setText(f"Batch complete: {completed} customer PDF(s) processed.")
            self.batch_continue_button.setEnabled(False)
            QMessageBox.information(self, "Batch complete", f"All {completed} customer PDF(s) have been processed and saved separately.")
            return
        if not self.new_customer(confirm=False, preserve_batch=True):
            return
        self.batch_pdf_index = next_index
        self.pdf_path = self.batch_pdf_paths[next_index]
        self.pdf_label.setText(
            f"{self.pdf_path.name} · batch {next_index + 1} of {len(self.batch_pdf_paths)}"
        )
        self.batch_status.setText(
            f"Batch progress: {next_index + 1} of {len(self.batch_pdf_paths)}. Review and save this customer separately."
        )
        self.batch_continue_button.setEnabled(False)
        self.nav.setCurrentRow(1)
        self.run_extraction()

    def choose_pdf(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select filled PDF", "", "PDF files (*.pdf)")
        if not path:
            return
        self.batch_pdf_paths = []
        self.batch_pdf_index = -1
        if hasattr(self, "batch_status"):
            self.batch_status.setText("Batch mode: no PDFs queued.")
            self.batch_continue_button.setEnabled(False)
        try:
            self.pdf_path = Path(path)
            self.pdf_label.setText(self.pdf_path.name)
            if not self.workbook_path:
                self.workflow_panel.show_step(
                    "PDF selected",
                    "Now choose the Excel master workbook. AOF Desk will start extraction automatically once both files are selected.",
                )
                self.status.setText("PDF selected · waiting for Excel workbook")
                return
            self.nav.setCurrentRow(1)
            self.run_extraction()
        except Exception as exc:
            QMessageBox.critical(self, "PDF error", explain_error(exc, "PDF selection"))

    def run_extraction(self):
        if not self.pdf_path:
            QMessageBox.information(self, "Select PDF", "Choose a PDF first.")
            return
        self._workflow_start("PDF extraction", "Reading PDF text and checking pages that need local English/Urdu OCR.")
        try:
            pages = extract_pdf(self.pdf_path)
            self._workflow_progress("PDF extraction", "PDF opened. Checking scanned pages and OCR requirements.", 20)
            ocr_pages = 0
            ocr_errors = []
            # OCR only scanned/garbled pages, with a hard cap of two workers.
            # Completion callbacks are delivered on this UI thread so progress
            # remains responsive without touching Qt widgets from worker threads.
            pending_ocr = [index for index, page in enumerate(pages) if page.is_scanned]
            self._workflow_progress(
                "PDF extraction",
                f"PDF opened · {len(pending_ocr)} scanned page(s) need offline OCR.",
                20,
            )
            if pending_ocr:
                self.workflow_panel.set_busy(
                    "Offline OCR",
                    f"Processing 0 of {len(pending_ocr)} scanned pages. Progress will update as each page finishes.",
                )
                QApplication.processEvents()

            def report_ocr_progress(done, total, page_index, succeeded):
                percent = 20 + round(50 * done / max(total, 1))
                state = "read" if succeeded else "needs manual review"
                self._workflow_progress(
                    "PDF extraction",
                    f"OCR page {page_index + 1} {state} · {done} of {total} scanned pages completed.",
                    percent,
                )

            ocr_results, ocr_failures = ocr_pdf_pages_data(
                self.pdf_path, pending_ocr, max_workers=2,
                progress_callback=report_ocr_progress,
            )
            if not pending_ocr:
                self._workflow_progress(
                    "PDF extraction", "No scanned pages found · native PDF text is ready.", 70
                )
            for index in pending_ocr:
                if index in ocr_results:
                    result = ocr_results[index]
                    pages[index].ocr_text = result["text"]
                    pages[index].ocr_confidence = result["mean_word_confidence"]
                    pages[index].low_confidence_words = result.get("low_confidence_words", 0)
                    ocr_pages += 1
                else:
                    ocr_errors.append("Page " + str(index + 1) + ": " + ocr_failures.get(index, "OCR failed"))
            self.pages = pages
            self._workflow_progress("PDF extraction", "PDF text and OCR are ready. Preparing the Data master-field matching rules.", 72)
            active_workbook = self.active_workbook_path()
            if active_workbook:
                scopes = [self.form_scope_combo.itemText(i)
                          for i in range(1, self.form_scope_combo.count())]
                selected_scope = self.current_form_scope().strip()
                detected_scope = detect_form_scope(pages, scopes)
                # Auto-detect only while the operator leaves the selector at "*".
                # Never overwrite an explicit selection when extraction is rerun.
                if selected_scope in ("", "*") and detected_scope != "*":
                    self.form_scope_combo.setCurrentText(detected_scope)
                char_map = read_urdu_character_map(active_workbook)
                for extracted_page in pages:
                    extracted_page.text = normalize_urdu_text(extracted_page.text, char_map)
                    extracted_page.ocr_text = normalize_urdu_text(extracted_page.ocr_text, char_map)
                configured_schema = read_extraction_schema(active_workbook)
                # Data is the authoritative field list. PDF_Extractor contributes
                # only the known printed label / type for the same target cell.
                schema = read_data_extraction_schema(active_workbook, configured_schema)
                # Data is mandatory and authoritative. Never silently switch to
                # PDF_Extractor's shorter list if Data layout detection fails.
                self.schema = schema
                if not schema:
                    self.candidates = []
                    self._loading_candidates = True
                    self.candidate_table.setRowCount(0)
                    self._loading_candidates = False
                    self.pdf_summary.setText(
                        "NO DATA FIELD LABELS WERE RECOGNISED. If AOF Desk created a blank Data setup sheet, add your required English labels and destination cells there. "
                        "Nothing has been changed. AOF Desk will not fall back to the shorter PDF_Extractor list. "
                        "Check that Data contains English field labels in cells immediately left of their destination values (D/E, G/H, or J/K), "
                        "then choose Re-run extraction."
                    )
                    self.status.setText("Data field layout not recognised · no updates allowed")
                    self.workflow_panel.failed(
                        "Data fields not recognised",
                        "AOF Desk could not identify the required fields in the Excel Data sheet. No customer values were written.",
                        "Open the Data sheet in the working copy. Put each English field label immediately beside its destination value cell in the supported D/E, G/H, or J/K blocks. Save the workbook, then re-run extraction. Do not use PDF_Extractor as a replacement for the Data field list.",
                    )
                    QApplication.processEvents()
                    return
                catalog = read_label_catalog(active_workbook)
                self.workflow_panel.set_busy("Matching PDF fields", f"Comparing PDF text with {len(schema)} authoritative Data fields.")
                QApplication.processEvents()
                self.candidates = extract_from_workbook_schema(
                    pages, schema, catalog, self.learning, self.current_form_scope())
            else:
                self.schema = []
                self.workflow_panel.set_busy("Matching PDF fields", "Matching extracted PDF labels against available field rules.")
                QApplication.processEvents()
                self.candidates = extract_labeled_candidates(pages, self.learning, self.current_form_scope())
            # Compare subsequent PDFs with the first identified customer in this
            # session. Existing Data values are intentionally not a baseline:
            # they may be stale values from a previous customer.
            incoming_identity = candidates_to_identity(self.candidates)
            identity_keys = ("account_number", "cif", "cnic")
            if self.customer_identity_baseline:
                self.identity_reconciliation = compare_identity(
                    self.customer_identity_baseline, incoming_identity
                )
            elif any(incoming_identity.get(key) for key in identity_keys):
                self.customer_identity_baseline = incoming_identity
                self.identity_reconciliation = None
            # Re-run operator-approved page-relative region rules for this form.
            active_scope = self.current_form_scope().strip()
            for rule in self.learning.rules:
                anchor = rule.get("region_anchor")
                if (not anchor or active_scope in ("", "*")
                        or rule.get("form", "*") != active_scope):
                    continue
                target_cell = str(rule.get("target_cell", "")).strip().upper()
                candidate = next((item for item in self.candidates
                                  if str(item.get("target_cell", "")).strip().upper() == target_cell
                                  and target_cell), None)
                if candidate is None:
                    continue
                try:
                    region_page = int(anchor.get("page_index", 0))
                    if region_page < 0 or region_page >= len(pages):
                        continue
                    expected_alias = normalize_label(rule.get("alias", ""))
                    page_evidence = normalize_label(pages[region_page].text + " " + pages[region_page].ocr_text)
                    if expected_alias and expected_alias not in page_evidence:
                        continue
                    region_rect = tuple(anchor.get("rect", []))
                    region_result = ocr_pdf_region_data(self.pdf_path, region_page, region_rect)
                    expected_size = anchor.get("page_size", [])
                    actual_size = region_result.get("page_size", [])
                    if expected_size and (len(expected_size) != 2 or len(actual_size) != 2
                        or any(abs(float(a) - float(b)) / max(float(a), 1.0) > 0.03
                               for a, b in zip(expected_size, actual_size))):
                        continue
                    region_value = " ".join(str(region_result.get("text", "")).split()).strip()
                    if region_value:
                        candidate["value"] = region_value
                        candidate["page"] = region_page + 1
                        candidate["source"] = "Learned region OCR"
                        candidate["confidence"] = region_result.get("mean_word_confidence")
                        candidate["not_found"] = False
                        candidate["suspicious_value"] = is_suspicious_value(region_value)
                        candidate["region_anchor"] = anchor
                except Exception as region_error:
                    self.status.setText("A saved PDF region needs review: " + str(region_error))
            self.applicant_review = review_applicant_structure(
                self.candidates, self.current_form_scope()
            )
            # Mirror extracted evidence into the app-owned sheet in the isolated copy.
            active_copy = self.active_workbook_path()
            if active_copy and active_copy.is_file():
                self.write_candidates_to_workbook(active_copy)
            self._workflow_progress("PDF extraction", "Field matching finished. Building the review table.", 82)
            self._loading_candidates = True
            self.candidate_table.setRowCount(len(self.candidates))
            total_candidates = max(len(self.candidates), 1)
            for row, item in enumerate(self.candidates):
                mapping = ("Identity mismatch" if self.identity_reconciliation and self.identity_reconciliation.get("blocked") else
                           "Not found" if item.get("not_found") else
                           "Suspicious value" if item.get("suspicious_value") else
                           "Low OCR confidence" if confidence_requires_review(item.get("source"), item.get("confidence"), item.get("low_confidence_words", 0)) else
                           "Ambiguous label" if item.get("ambiguous") else "Review")
                applicant_role = item.get("applicant_role", "Account-level")
                if applicant_role != "Account-level":
                    mapping = f"{applicant_role} · {mapping}"
                target_display = (item.get("target_sheet", "Data") + "!" + item.get("target_cell", "")
                                  if item.get("target_cell") else "")
                confidence = ("LOW · VERIFY" if confidence_requires_review(item.get("source"), item.get("confidence"), item.get("low_confidence_words", 0)) else
                              "Not scored" if item.get("confidence") is None else
                              str(round(item["confidence"], 1)) + "%")
                values = [item["field"], item["value"], str(item["page"]),
                          item["source"], confidence, target_display, mapping,
                          item.get("source_label", "")]
                for col, value in enumerate(values):
                    table_item = QTableWidgetItem(str(value))
                    if col not in (1, 7):
                        table_item.setFlags(table_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    self.candidate_table.setItem(row, col, table_item)
                    if col in (1, 4) and confidence_requires_review(item.get("source"), item.get("confidence"), item.get("low_confidence_words", 0)):
                        table_item.setBackground(Qt.GlobalColor.yellow)
                self._install_decision_buttons(row, "Keep")
                if row % 5 == 0 or row + 1 == len(self.candidates):
                    percent = 82 + round(16 * (row + 1) / total_candidates)
                    self._workflow_progress(
                        "PDF extraction",
                        f"Preparing review rows · {row + 1} of {len(self.candidates)} fields.",
                        percent,
                    )
            self._loading_candidates = False
            total_words = sum(p.word_count for p in pages)
            self.status.setText("PDF extraction complete · review extracted values before updating Data")
            found_count = sum(1 for item in self.candidates if not item.get("not_found"))
            not_found_fields = [item["field"] for item in self.candidates if item.get("not_found")]
            missing_note = (
                f" {len(not_found_fields)} Data field(s) were not found in this PDF: "
                + ", ".join(not_found_fields[:10])
                + ("…" if len(not_found_fields) > 10 else "")
                if not_found_fields else " Every Data field has a PDF match."
            )
            summary_text = (
                f"{len(pages)} pages · {total_words} extracted words · "
                f"{ocr_pages} pages OCR processed · {found_count} matched / "
                f"{len(self.schema)} Data fields searched. "
                "Review every match before approval. Existing Excel customer values are not used for identity matching." + missing_note
                + (" OCR warnings: " + "; ".join(ocr_errors) if ocr_errors else ""))
            if not self.candidates:
                summary_text += (
                    "\n\nNO FIELDS DETECTED — Nothing has been changed. "
                    "Check that the selected workbook belongs to this PDF, that Data contains "
                    "field labels beside their value cells, and that the PDF is readable. "
                    "If the PDF is a scan, check the OCR language pack and page quality. "
                    "You can still use How to use for a step-by-step guide.")
                self.status.setText("No fields detected · source files unchanged")
            if self.applicant_review.get("blocked"):
            QMessageBox.critical(
                self, "Applicant structure incomplete",
                "Saving is blocked because the selected joint/minor account template does not have "
                "separate required applicant fields. " + " ".join(self.applicant_review.get("issues", []))
            )
            return
        if self.identity_reconciliation and self.identity_reconciliation.get("blocked"):
                summary_text += "\n\nIDENTITY MISMATCH — " + self.identity_reconciliation.get("reason", "Customer identity could not be reconciled.") + " Start New customer before processing another customer."
            if self.applicant_review.get("issues"):
                summary_text += "\n\nAPPLICANT STRUCTURE NEEDS ATTENTION — " + " ".join(self.applicant_review["issues"])
            self.pdf_summary.setText(summary_text)
            if not self.candidates:
                self._workflow_failed(
                    "No fields detected",
                    f"PDF processing finished for {len(pages)} page(s), but no usable fields were matched. Nothing was approved or written to Data.",
                    "Confirm that this is the completed customer PDF for the selected workbook. Check that the Data sheet has English labels beside destination cells, then retry. For scanned or unclear text, select a field and use Read selected PDF area; compare the result with the PDF before approving it.",
                )
            else:
                completion_detail = (
                    f"Processed {len(pages)} page(s) and prepared {len(self.candidates)} review rows. "
                    "Check every value before approving changes."
                )
                if ocr_errors:
                    completion_detail += f" OCR could not read {len(ocr_errors)} page(s); manual review is required for affected fields."
                    self.workflow_panel.attention(
                        "OCR warnings",
                        completion_detail,
                        "Open each affected field, choose Read selected PDF area, select a larger clear value box, and verify the English result against the PDF. If OCR still fails, type the verified value manually. Do not approve an unreadable or uncertain value.",
                    )
                    QApplication.processEvents()
                else:
                    self._workflow_complete("Extraction ready", completion_detail)
        except Exception as exc:
            self._workflow_failed("PDF extraction", exc, "Confirm the PDF opens normally, select the matching Excel workbook first, keep the bundled OCR folder beside the app, and retry. If only one page fails, use the manual PDF-area reader for that field.")
            QMessageBox.critical(self, "Extraction error", explain_error(exc, "PDF extraction"))


    def save_reviewed_workbook(self):
        if not self.workbook_path or not self.candidates:
            QMessageBox.information(self, "Missing files", "Select a workbook and extract PDF candidates first.")
            return
        if self.identity_reconciliation and self.identity_reconciliation.get("blocked"):
            QMessageBox.critical(
                self, "Customer identity mismatch",
                self.identity_reconciliation.get("reason", "The incoming PDF does not match the active customer session.")
                + "\n\nNo values can be saved. Use New customer to start from a clean working copy."
            )
            return
        updates = []
        for row, candidate in enumerate(self.candidates):
            decision = self._row_decision(row).casefold()
            if decision == "keep":
                continue
            if decision == "update" and candidate.get("ambiguous"):
                QMessageBox.warning(
                    self, "Ambiguous label mapping",
                    f"{candidate['field']} shares a PDF label with another field. Keep it for now, then teach a form-specific label or target mapping before updating.")
                return
            target_cell = candidate.get("target_cell")
            if not target_cell:
                QMessageBox.warning(self, "Missing target",
                                    f"No Data-sheet target cell is defined for {candidate['field']}.")
                return
            value_item = self.candidate_table.item(row, 1)
            corrected_value = value_item.text() if value_item else candidate.get("value")
            if decision == "update" and not str(corrected_value or "").strip():
                QMessageBox.warning(
                    self, "No PDF value found",
                    f"{candidate['field']} was not found in the PDF. Keep it unchanged or enter a verified English value before Update.")
                return
            if decision == "update" and confidence_requires_review(candidate.get("source"), candidate.get("confidence"), candidate.get("low_confidence_words", 0)) and not candidate.get("manual_verified"):
                QMessageBox.warning(
                    self, "Low OCR confidence",
                    f"{candidate['field']} has low or missing OCR confidence. Verify the value visually in the PDF and type the corrected value into the Candidate value cell before choosing Update."
                )
                return
            if decision == "update":
                validation = validate_candidate_value(candidate.get("field", ""), corrected_value, candidate.get("value_type"))
                if not validation["valid"]:
                    QMessageBox.warning(
                        self, "Field validation failed",
                        f"{candidate['field']}: " + " ".join(validation["issues"])
                        + "\n\nCorrect the value and try Update again."
                    )
                    return
                corrected_value = validation["normalized"]
            if decision == "update" and contains_urdu(corrected_value):
                QMessageBox.warning(
                    self, "English value required",
                    "Urdu is used only to find fields. The master Data sheet and forms are English-only. "
                    "Replace this candidate with its English value before approving Update.")
                return
            if (decision == "update" and candidate.get("suspicious_value")
                    and is_suspicious_value(corrected_value)):
                QMessageBox.warning(
                    self, "Correct this value first",
                    "This extracted value contains corrupted-looking characters. Edit the candidate value manually before approving Update.")
                return
            corrected_value = normalize_candidate_value(
                corrected_value, candidate.get("value_type", "Text"))
            updates.append({"sheet": candidate.get("target_sheet") or "Data",
                            "cell": target_cell, "decision": decision, "value": corrected_value})
        if not updates:
            QMessageBox.information(self, "No changes", "No Update or Clear decisions were selected.")
            return
        source = self.active_workbook_path()
        suffix = source.suffix.lower()
        original = self.workbook_path or source
        path, _ = QFileDialog.getSaveFileName(
            self, "Save reviewed workbook as a new file",
            str(original.with_name(original.stem + "_" + (self.pdf_path.stem if self.pdf_path else "customer") + "_reviewed" + suffix)),
            "Excel workbook (*.xlsx *.xlsm)")
        if not path:
            return
        self._workflow_start("Saving approved changes", "Validating the output path and writing only the approved Update/Clear decisions to a new workbook.")
        try:
            selected_output = Path(path).resolve()
            protected_paths = {source.resolve()}
            if self.workbook_path:
                protected_paths.add(self.workbook_path.resolve())
            if selected_output in protected_paths:
                raise ValueError("Choose a new output filename. The original workbook and AOF Desk working copy are protected.")
            if selected_output.suffix.casefold() != suffix:
                raise ValueError("Keep the same workbook file type as the source (" + suffix + ").")
            self.workflow_panel.set_busy(
                "Saving approved changes",
                f"Applying {len(updates)} approved change(s) to a separate output file. This can take a little while.",
            )
            QApplication.processEvents()
            native_excel_save = self.native_excel_mode
            if native_excel_save:
                try:
                    backup = save_cell_updates_with_excel(source, path, updates)
                except ExcelAutomationUnavailable as native_error:
                    answer = QMessageBox.question(
                        self, "Excel-native workbook editing unavailable",
                        str(native_error) + "\n\n"
                        "Compatibility saving uses a Python workbook library. It preserves cell values, "
                        "formulas and common formatting, but may not preserve every Excel drawing, shape, "
                        "ActiveX object or workbook-specific feature. Continue with compatibility saving?",
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                        QMessageBox.StandardButton.No,
                    )
                    if answer != QMessageBox.StandardButton.Yes:
                        self.workflow_panel.show_step("Save cancelled", "No approved changes were written. Your source workbook remains unchanged.")
                        return
                    self.workflow_panel.set_busy("Saving workbook", "Writing the approved values to the new compatibility copy.")
                    QApplication.processEvents()
                    native_excel_save = False
                    self.native_excel_mode = False
                    backup = save_cell_updates(source, path, updates)
            else:
                backup = save_cell_updates(source, path, updates)
            self.output_workbook_path = Path(path)
            self._workflow_complete("Workbook saved", "Approved changes were saved to a new workbook. Your original workbook remains unchanged.")
            self.status.setText("Reviewed output workbook saved · preview now uses this copy")
            save_note = (
                "Microsoft Excel edited the copied workbook directly; original workbook objects and VBA were preserved."
                if native_excel_save else
                "Compatibility save was used because Microsoft Excel automation was unavailable. Complex drawings or objects may not be preserved; inspect the workbook carefully before using it."
            )
            QMessageBox.information(
                self, "Saved safely",
                f"New workbook:\n{path}\n\nSource backup:\n{backup}\n\n{save_note}"
            )
            if self.batch_pdf_paths:
                next_index = self.batch_pdf_index + 1
                if next_index < len(self.batch_pdf_paths):
                    self.batch_status.setText(
                        f"Customer {self.batch_pdf_index + 1} saved. {len(self.batch_pdf_paths) - next_index} PDF(s) remain."
                    )
                    self.batch_continue_button.setEnabled(True)
                    answer = QMessageBox.question(
                        self, "Continue batch?",
                        "This customer was saved. Start the next customer in a fresh working copy?",
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                        QMessageBox.StandardButton.Yes,
                    )
                    if answer == QMessageBox.StandardButton.Yes:
                        self.continue_batch()
                else:
                    self.continue_batch()
        except Exception as exc:
            self._workflow_failed("Save workbook", exc, "Choose a new filename in a folder where you have write permission. Close the destination workbook if it is open in Excel, and keep the original file extension.")
            QMessageBox.critical(self, "Save error", explain_error(exc, "saving the reviewed workbook"))


    def refresh_rules_list(self):
        if not hasattr(self, "rules_list"):
            return
        self.rules_list.clear()
        for rule in self.learning.rules:
            scope = rule.get("form", "*")
            target = (rule.get("target_sheet") or "Data") + "!" + (rule.get("target_cell") or "schema")
            self.rules_list.addItem(rule.get("alias", "") + "  ->  " +
                                    rule.get("field", "") + "  [" + scope + "; " + target + "]")
        self.rules_summary.setText(
            str(len(self.learning.rules)) + " saved local rules · storage: " + str(self.learning.path)
        )

    def remove_selected_rule(self):
        row = self.rules_list.currentRow()
        if row < 0:
            QMessageBox.information(self, "Select rule", "Choose a learning rule to remove.")
            return
        self._workflow_start("Remove learning rule", "Removing the selected local mapping rule.")
        try:
            self.learning.rules.pop(row)
            self.learning.save()
            self.refresh_rules_list()
            self._workflow_complete("Learning rule removed", "The selected mapping was removed from local learning.")
        except Exception as exc:
            self._workflow_failed("Remove learning rule", exc, "Close any program using the local AOF Desk data folder, then retry.")
            QMessageBox.critical(self, "Remove rule error", explain_error(exc, "removing a learning rule"))

    def teach_label(self):
        self._workflow_start("Save learning rule", "Validating and saving a reusable label mapping locally.")
        try:
            self.learning.teach(self.alias_input.text(), self.field_input.text(),
                                form=self.form_input.text() or "*",
                                target_sheet=self.sheet_input.text(),
                                target_cell=self.cell_input.text())
            self.refresh_rules_list()
            self._workflow_complete("Learning rule saved", "The verified label mapping is stored locally and can be reused offline.")
            QMessageBox.information(self, "Saved", "This label rule will be used in future extraction.")
        except Exception as exc:
            self._workflow_failed("Save learning rule", exc, "Enter both the printed PDF label and exact Data field. Choose a specific form profile and confirm the destination cell.")
            QMessageBox.warning(self, "Cannot save rule", str(exc))

    def export_rules(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export learning rules",
                                               "AOF-Desk-label-rules.json", "JSON (*.json)")
        if path:
            self._workflow_start("Export learning rules", "Saving approved label mappings to a JSON file. Customer values are not included.")
            try:
                self.learning.export_rules(path)
                self._workflow_complete("Learning rules exported", "The local mapping rules were exported without customer values.")
                QMessageBox.information(self, "Exported", "Learning rules exported.")
            except Exception as exc:
                self._workflow_failed("Export learning rules", exc, "Choose a writable folder and a .json filename, then retry.")
                QMessageBox.critical(self, "Export error", explain_error(exc, "exporting learning rules"))

    def import_rules(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import learning rules", "", "JSON (*.json)")
        if path:
            self._workflow_start("Import learning rules", "Checking the selected local rules file and merging valid mappings.")
            try:
                count = self.learning.import_rules(path)
                self.refresh_rules_list()
                self._workflow_complete("Learning rules imported", f"Imported {count} reusable mapping rule(s).")
                QMessageBox.information(self, "Imported", f"Imported {count} rules.")
            except Exception as exc:
                self._workflow_failed("Import learning rules", exc, "Select a valid AOF Desk rules JSON export. Do not import customer records or unrelated JSON files.")
                QMessageBox.critical(self, "Import error", explain_error(exc, "importing learning rules"))

    def create_backup(self):
        if not self.workbook_path:
            QMessageBox.information(self, "No workbook", "Choose a workbook first.")
            return
        self._workflow_start("Create backup", "Creating a timestamped backup of the selected working workbook.")
        try:
            target = backup_file(self.active_workbook_path())
            self.refresh_backups()
            self._workflow_complete("Backup created", "A timestamped workbook backup is ready.")
            QMessageBox.information(self, "Backup created", str(target))
        except Exception as exc:
            self._workflow_failed("Create backup", exc, "Check that the workbook is closed in Excel, the destination drive is connected, and enough free disk space is available.")
            QMessageBox.critical(self, "Backup error", explain_error(exc, "creating a backup"))

    def refresh_backups(self):
        if not hasattr(self, "backup_list") or not self.workbook_path:
            return
        self.backup_list.clear()
        targets = [self.workbook_path]
        if self.output_workbook_path:
            targets.append(self.output_workbook_path)
        self.backup_targets = {}
        backups = []
        seen = set()
        for target in targets:
            folder = target.parent / "AOF-Desk Backups"
            for backup in list_backups(folder):
                if not backup.name.startswith(target.stem + "_") or backup in seen:
                    continue
                seen.add(backup)
                backups.append(backup)
                self.backup_targets[str(backup)] = target
        backups.sort(key=lambda item: item.stat().st_mtime, reverse=True)
        self.backup_list.addItems([str(path) for path in backups])

    def restore_selected_backup(self):
        if not self.workbook_path:
            QMessageBox.information(self, "No workbook", "Choose the workbook to restore.")
            return
        selected = self.backup_list.currentItem()
        if not selected:
            QMessageBox.information(self, "Select backup", "Choose a backup from the list.")
            return
        answer = QMessageBox.question(self, "Confirm restore",
                                      "Restore this backup over its matching workbook? "
                                      "The current workbook will first be backed up.")
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._workflow_start("Restore backup", "Checking the selected backup and protecting the current workbook before restore.")
        try:
            destination = getattr(self, "backup_targets", {}).get(selected.text())
            if destination is None:
                raise ValueError("Could not determine which workbook this backup belongs to. Refresh the backup list and try again.")
            restore_backup(selected.text(), destination)
            if destination == self.output_workbook_path:
                self.output_workbook_path = destination
            self.status.setText("Workbook restored from backup")
            self._workflow_complete("Backup restored", "The selected backup was restored. The previous destination was backed up first.")
            QMessageBox.information(self, "Restored", "Workbook restored successfully.")
            self.refresh_backups()
        except Exception as exc:
            self._workflow_failed("Restore backup", exc, "Refresh the backup list, confirm the selected backup belongs to this workbook, and check that the destination file is not open in Excel.")
            QMessageBox.critical(self, "Restore error", explain_error(exc, "restoring a backup"))


def main():
    app = QApplication([])
    app.setApplicationName("AOF Desk")
    window = MainWindow()
    window.show()
    ocr_warnings = validate_bundled_ocr_assets()
    if ocr_warnings:
        QMessageBox.warning(
            window, "Offline OCR needs attention",
            "AOF Desk can still read native PDF text, but one or more OCR assets are unavailable. "
            "Scanned Urdu/English pages and manual PDF-region OCR may not work.\n\n"
            + "\n".join(ocr_warnings)
            + "\n\nKeep the complete portable AOF Desk folder together or re-extract the official package."
        )
    app.exec()


def _select_pdf_region(window):
    """Recover one field by OCRing a manually selected PDF region."""
    if not window.pdf_path:
        QMessageBox.information(window, "Select PDF", "Choose the filled PDF first.")
        return
    row = window.candidate_table.currentRow()
    if row < 0 or row >= len(window.candidates):
        QMessageBox.information(window, "Select a field", "First click the field row that was not detected or needs correction.")
        return
    candidate = window.candidates[row]
    try:
        page_hint = candidate.get("page")
        initial_page = int(page_hint) if str(page_hint or "").strip().isdigit() else 1
        dialog = PDFRegionDialog(str(window.pdf_path), initial_page, window)
        if dialog.exec() != QDialog.DialogCode.Accepted or not dialog.selection:
            window.workflow_panel.show_step("PDF area selection cancelled", "No field value was changed. Select a review row and try again when ready.")
            return
        selection = dialog.selection
        window._workflow_start("Manual PDF field reading", "Reading the selected value area with bundled offline English/Urdu OCR.")
        result = ocr_pdf_region_data(window.pdf_path, selection["page_index"], tuple(selection["rect"]))
        window._workflow_progress("Manual PDF field reading", "Selected region OCR finished. Checking the recognized value.", 80)
        value = " ".join(str(result.get("text", "")).split()).strip()
        if not value:
            window._workflow_failed(
                "Manual PDF field reading",
                "No readable text was found in the selected PDF area.",
                "Select a slightly larger box around the complete value, check page rotation and image clarity, or type the verified English value directly into the review table.",
            )
            QMessageBox.warning(window, "No text recognized", "OCR found no readable text. Select a larger, clearer area.")
            return
        candidate["value"] = value
        candidate["page"] = selection["page_index"] + 1
        candidate["source"] = "Manual region OCR"
        candidate["confidence"] = result.get("mean_word_confidence")
        candidate["low_confidence_words"] = result.get("low_confidence_words", 0)
        candidate["not_found"] = False
        candidate["suspicious_value"] = is_suspicious_value(value)
        # The operator selected this exact region for this exact Data target;
        # this explicit action resolves an otherwise ambiguous repeated label.
        candidate["ambiguous"] = False
        candidate["mapping_resolution"] = "Operator-selected PDF region"
        selection["page_size"] = result.get("page_size", [])
        candidate["region_anchor"] = selection
        window.candidate_table.item(row, 1).setText(value)
        window.candidate_table.item(row, 2).setText(str(candidate["page"]))
        window.candidate_table.item(row, 3).setText(candidate["source"])
        window.candidate_table.item(row, 4).setText(str(candidate["confidence"]) + "%" if candidate["confidence"] is not None else "Not scored")
        window.candidate_table.item(row, 6).setText("Suspicious value" if candidate["suspicious_value"] else "Manual selection")
        active_copy = window.active_workbook_path()
        if active_copy and active_copy.is_file():
            window.write_candidates_to_workbook(active_copy)
        form_scope = window.current_form_scope().strip()
        if form_scope in ("", "*"):
            QMessageBox.information(window, "Value recovered", "The value is ready for review. Choose a specific PDF label profile before saving a reusable location rule.")
        else:
            alias = str(candidate.get("source_label") or candidate["field"]).strip()
            destination = str(candidate.get("target_sheet") or "Data") + "!" + str(candidate.get("target_cell") or "")
            answer = QMessageBox.question(window, "Remember this field location?",
                f"Save this verified mapping for future '{form_scope}' PDFs?\n\n"
                f"PDF label: {alias}\nData field: {candidate['field']}\n"
                f"Destination: {destination}\nTemporary sample for confirmation: {value}\n\n"
                "Only the page-relative box and mapping are saved. The sample value, selected image and customer data are not stored.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
            if answer == QMessageBox.StandardButton.Yes:
                window.learning.teach(candidate.get("source_label") or candidate["field"], candidate["field"],
                    form=form_scope, target_sheet=candidate.get("target_sheet", "Data"),
                    target_cell=candidate.get("target_cell", ""),
                    note="Operator-approved page-relative PDF region", region_anchor=selection)
                window.status.setText("PDF value recovered · approved region rule saved locally")
            else:
                window.status.setText("PDF value recovered · no learning rule saved")
        window._workflow_complete(
            "Field value recovered",
            "The value is ready for review. Compare it with the PDF and choose Update only after verification.",
        )
        QMessageBox.information(window, "Value recovered",
            f"Recognized value for {candidate['field']}:\n{value}\n\nReview and approve it before writing to the Data sheet.")
    except Exception as exc:
        window._workflow_failed(
            "Manual PDF field reading", exc,
            "Select the full value area on a readable page. If OCR still fails, enter the verified English value manually and compare it with the source PDF.",
        )
        QMessageBox.critical(window, "PDF selection OCR failed",
            explain_error(exc, "manual PDF region OCR"))


def _load_sheet_corrections(window):
    """Import operator-verified AOF_Extraction column J values into review."""
    workbook = window.active_workbook_path()
    if not workbook or not workbook.is_file():
        QMessageBox.information(window, "No working workbook", "Select an Excel workbook first.")
        return
    window._workflow_start("Load verified corrections", "Reading operator-entered corrections from the AOF_Extraction sheet.")
    try:
        corrections = read_extraction_corrections(workbook)
        if not corrections:
            window._workflow_failed(
                "No verified corrections found",
                "The AOF_Extraction sheet contains no verified correction values in column J.",
                "Open the AOF_Extraction sheet in the working copy, enter a verified English value in column J beside the exact Data destination, save and close Excel, then retry.",
            )
            QMessageBox.information(window, "No corrections found",
                "Enter verified values in column J (Verified Correction) of the AOF_Extraction sheet, save the workbook, then click this button.")
            return
        changed = 0
        for row, candidate in enumerate(window.candidates):
            target = str(candidate.get("target_cell", "")).strip().upper()
            if target and target in corrections:
                candidate["value"] = corrections[target]
                candidate["source"] = "Verified AOF_Extraction correction"
                candidate["manual_verified"] = True
                candidate["low_confidence_words"] = 0
                candidate["not_found"] = False
                candidate["suspicious_value"] = is_suspicious_value(corrections[target])
                # The operator entered this value against the exact Data
                # destination in the correction sheet, resolving label ambiguity.
                candidate["ambiguous"] = False
                candidate["mapping_resolution"] = "Operator-verified AOF_Extraction correction"
                window.candidate_table.item(row, 1).setText(corrections[target])
                window.candidate_table.item(row, 3).setText(candidate["source"])
                window.candidate_table.item(row, 6).setText("Verified sheet correction")
                changed += 1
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
        QMessageBox.information(window, "Corrections loaded",
            f"Loaded {changed} verified correction(s). Review each value and choose Update before saving to Data.")
        window.status.setText(str(changed) + " verified sheet correction(s) loaded for review")
    except Exception as exc:
        window._workflow_failed(
            "Load verified corrections", exc,
            "Close the working workbook in Excel and confirm the AOF_Extraction sheet uses the current AOF Desk layout.",
        )
        QMessageBox.critical(window, "Could not read corrections",
            explain_error(exc, "loading verified extraction-sheet corrections"))


def _approve_selected_learning(window):
    """Persist one edited label mapping only after explicit operator approval."""
    row = window.candidate_table.currentRow()
    if row < 0 or row >= len(window.candidates):
        QMessageBox.information(window, "Select a field", "Select the field row whose label mapping you want to teach.")
        return
    candidate = window.candidates[row]
    alias = str(candidate.get("source_label", "")).strip()
    field = str(candidate.get("field", "")).strip()
    scope = window.current_form_scope().strip()
    if not alias or not field:
        QMessageBox.warning(window, "Mapping incomplete", "Both the PDF label and Data field are required.")
        return
    if scope in ("", "*"):
        QMessageBox.information(window, "Choose a form profile", "Select a specific PDF label profile before saving a reusable mapping.")
        return
    answer = QMessageBox.question(window, "Approve reusable label mapping?",
        f"Save this rule for future '{scope}' PDFs?\n\nPDF label: {alias}\nData field: {field}\nDestination: {candidate.get('target_sheet', 'Data')}!{candidate.get('target_cell', '')}\n\nTemporary sample for confirmation: {candidate.get('value', '')}\n\nOnly the mapping is saved, never the sample value or extracted customer data.",
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
    if answer != QMessageBox.StandardButton.Yes:
        return
    window._workflow_start("Approve label learning", "Saving the operator-approved label-to-Data-field mapping locally.")
    try:
        window.learning.teach(alias, field, form=scope,
            target_sheet=candidate.get("target_sheet") or "Data",
            target_cell=candidate.get("target_cell") or "",
            note="Operator-approved label mapping")
        window.refresh_rules_list()
        window.status.setText("Label mapping approved and saved locally for " + scope)
        window._workflow_complete("Learning saved", "The approved mapping is stored locally and can be reused offline for this form profile.")
        QMessageBox.information(window, "Learning saved", "This approved label mapping will be reused for matching forms.")
    except Exception as exc:
        window._workflow_failed("Approve label learning", exc, "Confirm the PDF label, exact Data field and form profile. Keep the mapping target-specific when identical labels mean different fields.")
        QMessageBox.critical(window, "Could not save learning rule", explain_error(exc, "saving a learning rule"))
