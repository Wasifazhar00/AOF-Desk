from pathlib import Path
from functools import wraps
import copy
import os
import sys

from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QDialog, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QInputDialog,
    QPushButton, QFileDialog, QTableWidget, QTableWidgetItem, QMessageBox, QStackedWidget,
    QSplitter, QComboBox, QSizePolicy, QScrollArea, QFrame, QProgressBar, QMenu
)

from aofdesk.services.field_extract import (
    normalize_candidate_value, is_suspicious_value, contains_urdu,
)
from aofdesk.services.learning import LabelLearningStore
from aofdesk.services.backup import list_backups, delete_working_copy
from aofdesk.services.error_guidance import explain_error
from aofdesk.services.workbook_render import workbook_sheets_html
from aofdesk.services.pdf_export_task import make_native_pdf_export_task
from aofdesk.services.reconcile import (
    candidates_to_identity, identity_conflicts_from_candidates,
    combine_identity_reconciliation, compare_identity_sources,
)
from aofdesk.services.applicants import review_applicant_structure
from aofdesk.services.validation import (validate_candidate_value, validate_related_values, confidence_requires_review)
from aofdesk.services.practice import create_practice_files
from aofdesk.services.worker import ProgressController
from aofdesk.services.reviewed_save import make_reviewed_save_task
from aofdesk.services.file_tasks import make_backup_task, make_restore_task
from aofdesk.services.ui_tasks import (
    make_workbook_setup_task, make_new_customer_task,
    make_form_discovery_task, make_candidate_write_task,
    make_legacy_extraction_task, make_approximate_pdf_render_task,
    make_print_render_task, make_startup_asset_check_task,
)
from aofdesk.services.pdf_pipeline import run_pdf_extraction
from aofdesk.services.aof_workflow import (
    analyze_aof_candidates, auto_accept_eligible, export_candidates,
    write_reconciliation_report, append_batch_register, export_learning_audit,
)
from aofdesk.services.diagnostics import write_redacted_diagnostics
from aofdesk.services.aof_structure import approve_aof_revision
from aofdesk.ui.help_dialog import HelpCenterDialog
from aofdesk.ui.tour_dialog import GuidedTour
from aofdesk.ui.workflow_panel import WorkflowPanel
from aofdesk.ui.pages import MainWindowPages
from aofdesk.ui.extraction_actions import complete_manual_region_ocr, complete_sheet_corrections, approve_selected_learning, apply_saved_region_anchor
from aofdesk.ui.decision_delegate import DecisionDelegate
from PySide6.QtPrintSupport import QPrinter, QPrintDialog
from PySide6.QtCore import Qt, QSettings, QTimer, Signal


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




def _batch_candidate_table_updates(method):
    """Avoid repeated Qt repaints and sorting while rebuilding a large review table."""
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        table = getattr(self, "candidate_table", None)
        if table is None:
            return method(self, *args, **kwargs)
        sorting_enabled = table.isSortingEnabled()
        table.setUpdatesEnabled(False)
        table.setSortingEnabled(False)
        try:
            return method(self, *args, **kwargs)
        finally:
            table.setSortingEnabled(sorting_enabled)
            table.setUpdatesEnabled(True)
            table.viewport().update()

    return wrapped

class WorkflowButtonNavigation(QWidget):
    """Accessible workflow navigation built from large explanatory buttons."""
    currentRowChanged = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._buttons = []
        self._hidden_rows = set()
        self._current = -1
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(7)

    def addItems(self, labels):
        for index, label in enumerate(labels):
            button = QPushButton(str(label), self)
            button.setCheckable(True)
            button.setMinimumHeight(48)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setStyleSheet(
                "QPushButton{text-align:left;padding:11px 13px;border-radius:10px;}"
                "QPushButton:checked{background:#e6efff;color:#174783;border:2px solid #3974c6;}"
            )
            button.clicked.connect(lambda checked=False, row=index: self.setCurrentRow(row))
            self._buttons.append(button)
            self._layout.addWidget(button)

    def count(self):
        return len(self._buttons)

    def currentRow(self):
        return self._current

    def setCurrentRow(self, row):
        if not 0 <= int(row) < len(self._buttons):
            return
        row = int(row)
        if row == self._current:
            return
        self._current = row
        for index, button in enumerate(self._buttons):
            button.setChecked(index == row)
        self.currentRowChanged.emit(row)

    def setRowHidden(self, row, hidden):
        row = int(row)
        if 0 <= row < len(self._buttons):
            if hidden:
                self._hidden_rows.add(row)
            else:
                self._hidden_rows.discard(row)
            self._buttons[row].setVisible(not hidden)

    def isRowHidden(self, row):
        return int(row) in self._hidden_rows

    def item(self, row):
        return self._buttons[int(row)]

    def set_button_tooltip(self, row, explanation):
        if 0 <= int(row) < len(self._buttons):
            self._buttons[int(row)].setToolTip(explanation)


class MainWindow(MainWindowPages, QMainWindow):
    def __init__(self):
        super().__init__()
        self.progress_controller = ProgressController(self)
        self.progress_controller.progress_changed.connect(self._on_background_progress)
        self.progress_controller.operation_finished.connect(self._on_background_finished)
        self.progress_controller.operation_failed.connect(self._on_background_failed)
        self.progress_controller.operation_cancelled.connect(self._on_background_cancelled)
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
        self._review_history = []
        self._review_history_index = 0
        self._review_history_snapshot = []
        self._review_history_replaying = False
        self.schema = []
        self.form_field_discovery = None
        self._single_form_generation = None
        self.customer_identity_baseline = None
        self.identity_reconciliation = None
        self.identity_baseline_reconciliation = None
        self.identity_candidate_conflicts = {}
        self.applicant_review = {}
        self.batch_pdf_paths = []
        self.batch_pdf_index = -1
        self.batch_consolidated_path = None
        self.learning = LabelLearningStore()
        from aofdesk.services.portable_paths import portable_root
        settings_root = portable_root()
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(settings_root))
        self.settings = QSettings(QSettings.Format.IniFormat, QSettings.Scope.UserScope, "AOFDesk", "AOFDesk")
        self._learning_suppressed_fields = set(self.settings.value("learning/suppressed_fields", [], type=list))
        self._enable_full_toolset_defaults()
        self._apply_saved_engine_settings()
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
        self.diagnostics_button = QPushButton("Diagnostics")
        self.diagnostics_button.clicked.connect(self.export_redacted_diagnostics)
        header.addWidget(self.diagnostics_button)
        self.status = QLabel("Ready · Windows 11")
        self.status.setObjectName("muted")
        header.addWidget(self.status)
        self.progress_stage = QLabel("")
        self.progress_stage.setMinimumWidth(125)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setFixedWidth(150)
        self.progress_eta = QLabel("")
        self.cancel_operation_button = QPushButton("Cancel")
        self.cancel_operation_button.clicked.connect(self.progress_controller.cancel)
        for widget in (self.progress_stage, self.progress_bar, self.progress_eta, self.cancel_operation_button):
            widget.hide()
            header.addWidget(widget)
        layout.addLayout(header)

        self.workflow_panel = WorkflowPanel()
        self.workflow_panel.help_requested.connect(self.show_user_guide)
        layout.addWidget(self.workflow_panel)

        guide = QLabel("1  Select Excel + PDF     →     2  Review detected fields     →     3  Choose Keep / Update / Clear     →     4  Save a NEW workbook")
        guide.setWordWrap(True)
        guide.setStyleSheet("QLabel { background:#e8effb; color:#20385f; border:1px solid #d2def2; border-radius:10px; padding:12px 16px; font-size:10pt; font-weight:600; }")
        layout.addWidget(guide)

        split = QSplitter()
        self.nav = WorkflowButtonNavigation()
        self.nav.setObjectName("workflowNav")
        self.nav.addItems(["1  Import files", "2  Extract & review", "3  Approve updates",
                           "4  Select forms", "5  Preview & print", "6  Learning",
                           "7  Backups & restore"])
        for row, tip in enumerate((
            "Choose your saved Excel template and the filled customer PDF.",
            "Read PDF text and OCR, then check and correct extracted fields.",
            "Approve exactly which verified values should be written to the customer copy.",
            "Choose which printable form sheets to export for this customer.",
            "Preview forms and create printable PDF output.",
            "Manage reusable label mappings, suggestions and rule history.",
            "Create or restore a backup of your workbook.",
        )):
            self.nav.set_button_tooltip(row, tip)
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
        self.candidate_table.setItemDelegateForColumn(9, DecisionDelegate(self.candidate_table))
        self.candidate_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.candidate_table.customContextMenuRequested.connect(self._show_candidate_learning_menu)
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

        # Add hover explanations to all action buttons that do not have a
        # more specific tooltip supplied by their page.
        button_help = {
            "Import / Update Excel Template": "Copy the complete Excel workbook into this portable app folder. Use again only when you add or change forms.",
            "Choose Excel workbook": "Choose the Excel workbook that contains your Data master sheet and printable forms.",
            "Extract data": "Read the selected account-opening PDF and prepare values for your review. Nothing is saved to Excel yet.",
            "Start new customer": "Create a fresh customer copy from your saved template so previous customer values are not carried forward.",
            "Choose filled PDF": "Select the completed customer PDF to read. The original PDF is not modified.",
            "New customer · clear previous customer data": "Create a fresh working copy from the saved template so customer details cannot carry over.",
            "Choose multiple customer PDFs": "Queue several PDFs for separate customer sessions. Each customer gets a fresh workbook copy.",
            "Continue batch": "Move to the next queued customer only after the current customer's output has been saved.",
            "Try sample practice": "Open fictional sample files so you can learn the workflow without using real customer information.",
            "Re-run extraction": "Read the PDF again using native text first, then OCR for unresolved content.",
            "Read selected PDF area": "Draw a box around a missed value and run OCR only on that selected region.",
            "Load verified corrections": "Load values that were manually checked and saved on the workbook's extraction sheet.",
            "Approve label learning": "Save a verified alternate PDF label so future forms can recognize it.",
            "Keep all": "Leave all existing Data-sheet values unchanged.",
            "Update all": "Approve every eligible detected value. Review carefully before saving.",
            "Clear all": "Mark all eligible destination values for deletion. Use only when intentionally clearing them.",
            "Choose output forms": "Select which printable form sheets should be generated for this customer.",
            "Find relevant fields": "Inspect selected form formulas to identify which Data-sheet fields they use.",
            "Preview selected sheets": "Preview the selected forms before exporting or printing.",
            "Export selected sheets to PDF": "Create a PDF from the selected form sheets.",
            "Print selected sheets": "Send the selected form sheets to the printer.",
            "Save learning rule": "Store the verified relationship between an alternate PDF label and its Data destination.",
            "Export rules": "Save reusable label mappings to a separate JSON file; customer values are not included.",
            "Import rules": "Load previously exported label mappings into this portable app.",
            "Back up workbook": "Create a timestamped safety copy before making recovery changes.",
            "Restore selected backup": "Restore the selected backup after confirmation. The current workbook is backed up first.",
            "Guided tour": "Open a visual walkthrough explaining the main workflow.",
            "Help centre": "Read explanations and recovery instructions for each app feature.",
            "Diagnostics": "Save a technical report without customer values or document contents.",
            "Continue →": "Move to the next workflow step after required items are ready.",
            "← Back": "Return to the previous workflow step.",
            "Cancel": "Request cancellation at the next safe processing checkpoint.",
            "Select all": "Mark every available form sheet for preview, printing and PDF export.",
            "Select none": "Clear the form selection without deleting any workbook sheets.",
            "Save approved changes": "Write only the values you reviewed and approved into a separate output workbook.",
            "Refresh preview": "Rebuild the preview using the latest selected workbook and form sheets.",
            "Remove selected rule": "Delete the selected reusable label mapping from this portable app.",
            "Restore backup": "Restore the chosen backup after making a safety copy of the current workbook.",
            "Apply engine settings": "Save local OCR and optional recognition-engine choices for the next extraction.",
            "Refresh engine status": "Check bundled Tesseract, Indra and LynxTSR files without opening customer documents.",
        }
        for button in root.findChildren(QPushButton):
            if not button.toolTip().strip():
                label = button.text().replace("&", "").strip()
                button.setToolTip(button_help.get(
                    label, f"Click to {label.rstrip('…→ ')}."
                ))
        self.setCentralWidget(root)
        self.nav.setCurrentRow(0)
        self.set_ui_mode(self.mode_combo.currentText())
        QTimer.singleShot(0, self.refresh_engine_status)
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
            5: ("LEARNING · LABEL MAPPINGS",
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

    def _workflow_progress(self, title, detail, value):
        self.workflow_panel.update_progress(title, detail, value)

    def _workflow_complete(self, title, detail):
        self.workflow_panel.complete(title, detail)

    def _workflow_failed(self, title, exc, solution):
        self.workflow_panel.failed(title, explain_error(exc, title), solution)

    def set_ui_mode(self, mode):
        """Beginner mode keeps the core workflow visible; advanced tools remain available."""
        advanced = str(mode).casefold() == "advanced"
        # Keep the everyday workflow focused. Learning, diagnostics and recovery
        # tools remain available in Advanced mode instead of crowding the main UI.
        self.nav.setRowHidden(5, False)
        self.nav.setRowHidden(6, False)
        self.diagnostics_button.setVisible(advanced)
        self.settings.setValue("ui_mode", "Advanced" if advanced else "Beginner")
        for widget in getattr(self, "advanced_import_widgets", []):
            widget.setVisible(advanced)
        for widget in getattr(self, "advanced_extraction_widgets", []):
            widget.setVisible(advanced)
        if hasattr(self, "workbook_button"):
            self.workbook_button.setText(
                "Import / Update Excel Template" if advanced else "Choose Excel workbook"
            )
        if hasattr(self, "extract_button"):
            self.extract_button.setText("Re-run extraction" if advanced else "Extract data")
        if hasattr(self, "candidate_table"):
            for column in (3, 5, 6, 7, 8, 10, 11):
                self.candidate_table.setColumnHidden(column, not advanced)
        self._update_step_navigation(self.nav.currentRow())

    def _enable_full_toolset_defaults(self):
        """Enable every bundled recognition engine once for this upgraded install.

        The one-time migration honours the user's explicit request for the full
        local toolset while preserving the ability to turn individual engines
        off later in the OCR & Engines settings page.
        """
        marker = "engine/full_toolset_defaults_v1"
        if self.settings.value(marker, False, type=bool):
            return
        for key in (
            "engine/thorough_ocr",
            "engine/urdu_label_ocr",
            "engine/indra_second_opinion",
            "engine/lynxtsr_enabled",
        ):
            self.settings.setValue(key, True)
        self.settings.setValue(marker, True)
        self.settings.sync()

    @staticmethod
    def _environment_flag(name: str) -> bool:
        return os.environ.get(name, "0").strip().casefold() in {"1", "true", "yes", "on"}

    def _engine_setting_bool(self, key: str, environment_name: str) -> bool:
        return bool(self.settings.value(key, self._environment_flag(environment_name), type=bool))

    def _apply_saved_engine_settings(self):
        """Apply persisted local engine preferences before any worker can start."""
        options = {
            "AOF_OCR_THOROUGH": self._engine_setting_bool("engine/thorough_ocr", "AOF_OCR_THOROUGH"),
            "AOF_URDU_LABEL_OCR": self._engine_setting_bool("engine/urdu_label_ocr", "AOF_URDU_LABEL_OCR"),
            "AOF_INDRA_SECOND_OPINION": self._engine_setting_bool("engine/indra_second_opinion", "AOF_INDRA_SECOND_OPINION"),
            "AOF_LYNXTSR_ENABLED": self._engine_setting_bool("engine/lynxtsr_enabled", "AOF_LYNXTSR_ENABLED"),
        }
        for name, enabled in options.items():
            os.environ[name] = "1" if enabled else "0"
        for key, environment_name in (
            ("engine/indra_model_dir", "AOF_INDRA_MODEL_DIR"),
            ("engine/lynxtsr_weights", "AOF_LYNXTSR_WEIGHTS"),
        ):
            configured = str(self.settings.value(key, os.environ.get(environment_name, "")) or "").strip()
            if configured:
                os.environ[environment_name] = str(Path(configured).expanduser())
            else:
                os.environ.pop(environment_name, None)

    def _should_ocr_urdu_labels(self, *, is_pdf_document: bool, manually_requested: bool = False) -> bool:
        """Use Urdu label OCR for every PDF profile when enabled, or on explicit retry."""
        if manually_requested:
            return True
        return self._engine_setting_bool("engine/urdu_label_ocr", "AOF_URDU_LABEL_OCR")

    def apply_engine_settings(self, *, show_confirmation: bool = True):
        """Persist the engine controls and apply them to future extraction workers."""
        if self.progress_controller.is_running:
            QMessageBox.information(
                self, "Extraction is running",
                "Finish or cancel the current operation before applying engine settings. "
                "Your current settings will remain active for that operation.",
            )
            return False
        indra_dir = self.indra_model_dir_input.text().strip()
        lynx_dir = self.lynxtsr_weights_input.text().strip()
        for label, value in (("Indra model", indra_dir), ("LynxTSR weights", lynx_dir)):
            if value and not Path(value).expanduser().is_dir():
                QMessageBox.warning(
                    self, "Model folder not found",
                    f"The selected {label} folder does not exist. Choose a local folder or leave it blank to use the bundled assets.",
                )
                return False

        self.settings.setValue("engine/thorough_ocr", self.thorough_ocr_checkbox.isChecked())
        self.settings.setValue("engine/urdu_label_ocr", self.urdu_label_ocr_checkbox.isChecked())
        self.settings.setValue("engine/indra_second_opinion", self.indra_second_opinion_checkbox.isChecked())
        self.settings.setValue("engine/lynxtsr_enabled", self.lynxtsr_enabled_checkbox.isChecked())
        self.settings.setValue("engine/indra_model_dir", indra_dir)
        self.settings.setValue("engine/lynxtsr_weights", lynx_dir)
        self.settings.sync()
        self._apply_saved_engine_settings()
        self.refresh_engine_status()
        if show_confirmation:
            QMessageBox.information(
                self, "Engine settings saved",
                "Your local engine preferences have been saved. They apply to the next extraction. "
                "The current PDF, workbook and customer data are not changed by this setting.",
            )
        return True

    def browse_indra_model_dir(self):
        selected = QFileDialog.getExistingDirectory(
            self, "Select local Indra model folder", self.indra_model_dir_input.text().strip()
        )
        if selected:
            self.indra_model_dir_input.setText(selected)

    def browse_lynxtsr_weights(self):
        selected = QFileDialog.getExistingDirectory(
            self, "Select local LynxTSR weights folder", self.lynxtsr_weights_input.text().strip()
        )
        if selected:
            self.lynxtsr_weights_input.setText(selected)

    def refresh_engine_status(self):
        """Show every local extraction module and its truthful availability state."""
        if not hasattr(self, "engine_status_label"):
            return
        try:
            from aofdesk.services.engine_coordinator import collect_engine_inventory

            inventory = collect_engine_inventory()
            lines = [
                "COORDINATED LOCAL EXTRACTION · live module inventory",
                "Thorough OCR: " + ("enabled" if self._environment_flag("AOF_OCR_THOROUGH") else "disabled"),
            ]
            for engine in inventory:
                state = str(engine.get("state") or "unknown").replace("_", " ").upper()
                enabled = "enabled" if engine.get("enabled") else "disabled"
                lines.append(
                    f"{engine['name']}: {state} · {enabled}\n  {engine.get('role', '')}"
                )
                reason = str(engine.get("reason") or "").strip()
                if reason:
                    lines.append("  Attention: " + reason)
            lines.append(
                "All processing is local. Independent model output is evidence only; "
                "no uncertain value is auto-approved or written to Excel."
            )
            self.engine_status_label.setText("\n".join(lines))
        except Exception as exc:
            self.engine_status_label.setText(
                f"Engine status check failed: {type(exc).__name__}: {str(exc)[:240]}"
            )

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
        from aofdesk.services.portable_paths import portable_folder
        default = portable_folder("Diagnostics") / "AOF-Desk-Diagnostics.json"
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

    def show_user_guide(self):
        HelpCenterDialog(self).exec()

    def _install_decision_buttons(self, row, selected="Keep"):
        """Install a compact tri-state checkbox instead of a hard-to-edit text cell."""
        self._set_row_decision(row, selected)

    def correct_selected_candidate(self):
        """Open an obvious, beginner-friendly editor for the selected review value."""
        row = self.candidate_table.currentRow()
        if row < 0 or row >= len(self.candidates):
            QMessageBox.information(
                self, "Select a field",
                "Click the row of the field you want to correct, then choose Correct selected field.",
            )
            return
        candidate = self.candidates[row]
        current = str(candidate.get("value") or "")
        value, accepted = QInputDialog.getMultiLineText(
            self, "Correct extracted field",
            f"Field: {candidate.get('field', 'Unknown')}\n"
            f"Destination: {candidate.get('target_sheet', 'Data')}!{candidate.get('target_cell', '—')}\n"
            "Enter the verified value exactly as it appears in the source document:",
            current,
        )
        if not accepted:
            return
        item = self.candidate_table.item(row, 1)
        if item is None:
            from PySide6.QtWidgets import QTableWidgetItem
            item = QTableWidgetItem("")
            self.candidate_table.setItem(row, 1, item)
        item.setText(value.strip())
        # itemChanged is connected to _candidate_item_changed, which updates
        # the candidate model, validation status, and undo/redo history.
        self.status.setText(
            "Manual correction is pending review. Verify the source and approve Update to write it."
        )

    def tiny_ai_suggest_selected_mapping(self):
        """Use the built-in offline bilingual matcher to propose a mapping for one PDF row.

        Suggestions only populate the learning editor. They never alter the current
        candidate destination, approve a value, or write to the workbook.
        """
        row = self.candidate_table.currentRow()
        if row < 0 or row >= len(self.candidates):
            QMessageBox.information(
                self, "Select a PDF field",
                "Select a row in Extract & Review first, then run Tiny AI.",
            )
            return False
        candidate = self.candidates[row]
        english_label = str(
            candidate.get("source_label") or candidate.get("pdf_label") or ""
        ).strip()
        urdu_label = str(candidate.get("source_urdu_label") or "").strip()
        query = " ".join(part for part in (english_label, urdu_label) if part).strip()
        if not query:
            QMessageBox.information(
                self, "No PDF label available",
                "This row has no recognized English or Urdu label. Use Select PDF text / area for field, "
                "correct the label, or enter it in Learning before asking Tiny AI.",
            )
            return False
        try:
            from aofdesk.services.offline_intelligence import rank_field_suggestions
            suggestions = rank_field_suggestions(query, self.schema or [], limit=8)
        except Exception as exc:
            QMessageBox.warning(
                self, "Tiny AI unavailable",
                explain_error(exc, "suggesting a PDF field mapping"),
            )
            return False
        if not suggestions:
            QMessageBox.information(
                self, "No useful Tiny AI match",
                "The local matcher found no sufficiently similar Data field. Keep the current mapping unchanged "
                "and enter or teach the correct destination manually.",
            )
            return False
        options = [
            f"{item['field']}  ·  {item['target']}  ·  {item['score']:.0%} similarity  ·  {item['reason']}"
            for item in suggestions
        ]
        from PySide6.QtWidgets import QInputDialog
        choice, accepted = QInputDialog.getItem(
            self, "Tiny AI · offline field suggestions",
            "Choose the meaning that matches the printed PDF label. Similarity is a hint, not proof:",
            options, 0, False,
        )
        if not accepted or not choice:
            return False
        selected = suggestions[options.index(choice)]
        target_sheet, _, target_cell = selected["target"].partition("!")
        self.alias_input.setText(english_label or urdu_label)
        self.urdu_alias_input.setText(urdu_label)
        self.field_input.setText(selected["field"])
        self.sheet_input.setText(target_sheet or "Data")
        self.cell_input.setText(target_cell)
        self.form_input.setText(
            self.current_form_scope() if self.current_form_scope() not in ("", "*") else ""
        )
        self.allow_global_rule.setChecked(False)
        self.nav.setCurrentRow(5)
        if hasattr(self, "learning_tabs"):
            self.learning_tabs.setCurrentIndex(0)
        self.status.setText(
            f"Tiny AI suggested {selected['field']} ({selected['score']:.0%} similarity). "
            "Verify the destination, then explicitly save the learning rule."
        )
        QMessageBox.information(
            self, "Suggestion ready for verification",
            f"Tiny AI suggests: {selected['field']} → {selected['target']} "
            f"({selected['score']:.0%} similarity).\n\n"
            "The suggestion has only filled the Learning editor. It has not changed the extraction row, "
            "saved a rule, approved a value, or written to Excel. Verify it and click Save learning rule.",
        )
        return True

    def tiny_ai_batch_review_mappings(self):
        """Review local Tiny AI suggestions for multiple unresolved labels at once.

        Applying a mapping changes only candidate destination metadata. It never
        approves the extracted value, changes its decision, or writes to Excel.
        """
        from PySide6.QtWidgets import (
            QDialogButtonBox, QHeaderView, QTableWidgetItem, QVBoxLayout,
        )
        from aofdesk.services.offline_intelligence import rank_field_suggestions

        unresolved = []
        for index, candidate in enumerate(self.candidates):
            if candidate.get("ignored_by_operator"):
                continue
            if not (
                candidate.get("review_only") or candidate.get("ambiguous")
                or not str(candidate.get("target_cell") or "").strip()
            ):
                continue
            label = str(candidate.get("source_label") or candidate.get("pdf_label") or "").strip()
            urdu = str(candidate.get("source_urdu_label") or "").strip()
            query = " ".join(part for part in (label, urdu) if part).strip()
            if not query:
                continue
            suggestions = rank_field_suggestions(query, self.schema or [], limit=5)
            suggestions = [
                item for item in suggestions
                if item.get("field") and "!" in str(item.get("target") or "")
                and str(item.get("target", "").split("!", 1)[1]).strip()
            ]
            if suggestions:
                unresolved.append((index, label or urdu, urdu, suggestions))

        if not unresolved:
            QMessageBox.information(
                self, "Tiny AI · batch review",
                "No unresolved PDF labels with usable local suggestions were found. "
                "Load the correct workbook schema or teach the label manually.",
            )
            return 0

        dialog = QDialog(self)
        dialog.setWindowTitle("Tiny AI · review several field mappings")
        dialog.resize(980, min(760, 190 + len(unresolved) * 62))
        layout = QVBoxLayout(dialog)
        explanation = QLabel(
            "Choose a destination for each label and tick Apply only when it is correct. "
            "Similarity is a hint, not proof. Applying a mapping does not approve its extracted "
            "value or write anything to Excel."
        )
        explanation.setWordWrap(True)
        layout.addWidget(explanation)
        table = QTableWidget(len(unresolved), 4, dialog)
        table.setHorizontalHeaderLabels(["Apply", "PDF label", "Page", "Suggested Data destination"])
        table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        table.setColumnWidth(0, 62)
        table.setColumnWidth(2, 60)
        choices = []
        for row, (candidate_index, label, urdu, suggestions) in enumerate(unresolved):
            candidate = self.candidates[candidate_index]
            apply_item = QTableWidgetItem("")
            apply_item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            apply_item.setCheckState(Qt.CheckState.Unchecked)
            table.setItem(row, 0, apply_item)
            label_item = QTableWidgetItem(label or urdu)
            label_item.setToolTip(("Urdu: " + urdu) if urdu else label)
            label_item.setFlags(label_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            table.setItem(row, 1, label_item)
            page_item = QTableWidgetItem(str(candidate.get("page") or "—"))
            page_item.setFlags(page_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            table.setItem(row, 2, page_item)
            combo = QComboBox(table)
            combo.addItem("— leave unchanged —", None)
            for suggestion in suggestions:
                combo.addItem(
                    f"{suggestion['field']} · {suggestion['target']} · {suggestion['score']:.0%}",
                    suggestion,
                )
            table.setCellWidget(row, 3, combo)
            choices.append((candidate_index, combo))
        table.resizeRowsToContents()
        layout.addWidget(table, 1)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            parent=dialog,
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return 0

        unresolved_indices = {index for index, _, _, _ in unresolved}
        occupied = {
            (str(item.get("target_sheet") or "Data").casefold(),
             str(item.get("target_cell") or "").replace("$", "").upper())
            for index, item in enumerate(self.candidates)
            if index not in unresolved_indices and str(item.get("target_cell") or "").strip()
        }
        applied, conflicts = 0, []
        for row, (candidate_index, combo) in enumerate(choices):
            apply_item = table.item(row, 0)
            suggestion = combo.currentData()
            if (apply_item is None or apply_item.checkState() != Qt.CheckState.Checked
                    or not isinstance(suggestion, dict)):
                continue
            candidate = self.candidates[candidate_index]
            sheet, cell = suggestion["target"].split("!", 1)
            destination = (sheet.casefold(), cell.replace("$", "").upper())
            if destination in occupied:
                conflicts.append(
                    f"{candidate.get('source_label') or candidate.get('field')}: {sheet}!{cell}"
                )
                continue
            before = (
                self._capture_review_row(candidate_index)
                if candidate_index < self.candidate_table.rowCount()
                and candidate_index < len(getattr(self, "_review_history_snapshot", []))
                else None
            )
            candidate["field"] = suggestion["field"]
            candidate["target_sheet"] = sheet or "Data"
            candidate["target_cell"] = cell
            candidate["review_only"] = False
            candidate["ambiguous"] = False
            candidate["mapping_resolution"] = "Operator-approved Tiny AI mapping"
            candidate["mapping_confidence"] = suggestion["score"]
            candidate["mapping_source"] = "Built-in offline bilingual matcher"
            # Preserve value, not_found, decision and manual_verified unchanged.
            if candidate_index < self.candidate_table.rowCount():
                item = self.candidate_table.item(candidate_index, 0)
                if item is None:
                    item = QTableWidgetItem()
                    self.candidate_table.setItem(candidate_index, 0, item)
                was_loading = getattr(self, "_loading_candidates", False)
                self._loading_candidates = True
                try:
                    item.setText(str(suggestion["field"]))
                finally:
                    self._loading_candidates = was_loading
                if before is not None:
                    self._record_review_change(candidate_index, before)
            occupied.add(destination)
            applied += 1
        self.filter_review_candidates()
        details = (
            f"Applied {applied} mapping(s). Extracted values remain unverified; "
            "no Excel cells were changed."
        )
        if conflicts:
            details += "\n\nSkipped duplicate destinations:\n" + "\n".join(conflicts[:12])
        if applied or conflicts:
            QMessageBox.information(self, "Tiny AI · batch review result", details)
        return applied

    def open_ai_tools(self):
        """Take the operator directly to local AI/OCR controls and their health report."""
        self.nav.setCurrentRow(5)
        tabs = getattr(self, "learning_tabs", None)
        if tabs is not None:
            for index in range(tabs.count()):
                if tabs.tabText(index) == "OCR & Engines":
                    tabs.setCurrentIndex(index)
                    break
        if hasattr(self, "engine_status_label"):
            self.refresh_engine_status()

    def _show_candidate_learning_menu(self, position):
        row = self.candidate_table.rowAt(position.y())
        if row < 0 or row >= len(self.candidates):
            return
        self.candidate_table.selectRow(row)
        menu = QMenu(self)
        action = menu.addAction("Remember this mapping for future forms…")
        action.triggered.connect(lambda: approve_selected_learning(self))
        menu.exec(self.candidate_table.viewport().mapToGlobal(position))

    def _offer_learning_suggestion(self, row):
        if not hasattr(self, "learning_suggestion") or row < 0 or row >= len(self.candidates):
            return
        candidate = self.candidates[row]
        field = str(candidate.get("field", ""))
        if field in getattr(self, "_learning_suppressed_fields", set()):
            return
        scope = self.current_form_scope()
        alias = str(candidate.get("source_label") or "").strip()
        if scope in ("", "*") or not alias or not field:
            return
        self._suggested_learning_row = row
        self.learning_suggestion.setText(
            f"Save this mapping for future {scope} forms? {alias} → {field}. "
            "Only the label and destination are saved; the extracted value is not."
        )
        self.learning_suggestion.show()
        self.remember_suggestion_button.show()
        self.dismiss_suggestion_button.show()

    def remember_suggested_mapping(self):
        row = getattr(self, "_suggested_learning_row", -1)
        if 0 <= row < len(self.candidates):
            self.candidate_table.selectRow(row)
            approve_selected_learning(self)
        self.dismiss_learning_suggestion()

    def dismiss_learning_suggestion(self):
        row = getattr(self, "_suggested_learning_row", -1)
        if 0 <= row < len(self.candidates):
            fields = getattr(self, "_learning_suppressed_fields", set())
            fields.add(str(self.candidates[row].get("field", "")))
            self._learning_suppressed_fields = fields
            self.settings.setValue("learning/suppressed_fields", sorted(fields))
        for name in ("learning_suggestion", "remember_suggestion_button", "dismiss_suggestion_button"):
            widget = getattr(self, name, None)
            if widget is not None:
                widget.hide()
    def current_form_scope(self):
        """Return the selected profile, scoped to an approved AOF revision when available."""
        value = str(self.form_scope_combo.currentData()
                    if self.form_scope_combo.currentData() is not None
                    else (self.form_scope_combo.currentText() or "*"))
        structure = getattr(self, "aof_structure", {}) or {}
        revision = structure.get("revision_match") or {}
        fingerprint = str(structure.get("form_fingerprint") or "")
        if fingerprint and revision.get("status") == "approved":
            return value + "::AOFREV:" + fingerprint[:16]
        return value
    def _candidate_item_changed(self, item):
        """Keep review edits pending; learning requires a separate approval action."""
        if (getattr(self, "_loading_candidates", False)
                or getattr(self, "_review_history_replaying", False) or item is None):
            return
        row = item.row()
        previous_replaying = getattr(self, "_review_history_replaying", False)
        manual_value_edit = item.column() == 1
        if manual_value_edit:
            # Suppress nested itemChanged signals caused by updating status,
            # provenance and decision cells for this same manual correction.
            self._review_history_replaying = True
        # Capture the pre-edit snapshot before any dependent status/decision
        # updates can emit additional table signals.
        manual_edit_before = None
        if item.column() == 1 and 0 <= row < len(self.candidates) and row < self.candidate_table.rowCount():
            manual_edit_before = self._capture_review_row(row)
            # Qt has already changed the visible cell before itemChanged fires;
            # the candidate model still holds the true pre-edit value.
            manual_edit_before["cells"][1] = str(self.candidates[row].get("value") or "")
        if item.column() == 9:
            state_to_decision = {
                Qt.CheckState.Unchecked: "Keep",
                Qt.CheckState.Checked: "Update",
                Qt.CheckState.PartiallyChecked: "Clear",
            }
            decision = state_to_decision.get(item.checkState(), "Keep")
            self.candidate_table.blockSignals(True)
            item.setText(decision)
            self._style_decision_item(item, decision)
            self.candidate_table.blockSignals(False)
        if row < 0 or row >= len(self.candidates):
            return
        candidate = self.candidates[row]
        if item.column() == 7:
            candidate["source_label"] = item.text().strip()
            self.status.setText("Mapping edit is pending. Review it, then use Remember mapping to save it for future forms.")
            self._offer_learning_suggestion(row)
        elif item.column() == 1:
            candidate["value"] = item.text().strip()
            candidate["manual_verified"] = True
            candidate["manual_correction"] = True
            candidate["validation_error"] = ""
            alias = str(candidate.get("source_label") or "").strip()
            if alias:
                self.learning.record_override(alias, form=self.current_form_scope(),
                    target_cell=str(candidate.get("target_cell") or ""))
                warnings = self.learning.effectiveness_warnings()
                if warnings:
                    self.status.setText(
                        f"Learning quality notice: {len(warnings)} rule(s) have a high override rate. Review the Learning tab."
                    )
            candidate["source"] = "Operator-entered correction"
            candidate["confidence"] = None
            candidate["low_confidence_words"] = 0
            from aofdesk.services.review_status import classify_candidate
            status, explanation = classify_candidate(
                candidate, candidate.get("existing_excel_value")
            )
            if (self.identity_reconciliation and self.identity_reconciliation.get("blocked")) or self.applicant_review.get("blocked"):
                status = "Needs correction"
                explanation = "Resolve the customer identity or applicant-structure warning before updating any values"
            candidate["review_status"] = status
            candidate["review_status_detail"] = explanation
            previous_decision_replaying = getattr(self, "_review_history_replaying", False)
            self._review_history_replaying = True
            try:
                self._set_row_decision(row, "Update" if status == "Updated" else "Keep")
            finally:
                self._review_history_replaying = previous_decision_replaying
            status_item = self.candidate_table.item(row, 12)
            if status_item is not None:
                status_item.setText(status)
                status_item.setToolTip(explanation)
            for column in range(self.candidate_table.columnCount()):
                cell = self.candidate_table.item(row, column)
                if cell is not None:
                    cell.setBackground({
                        "Updated": QColor("#e2f3e8"), "Same": QColor("#edf1f6"),
                        "Not found": QColor("#fff2d9"), "Needs correction": QColor("#fbe7e7"),
                        "Extra field": QColor("#eee9f8"),
                    }.get(status, QColor("#ffffff")))
            for column, display in (
                (3, candidate["source"]),
                (4, "Manually verified"),
                (6, "Manual correction · validate before Update"),
            ):
                table_item = self.candidate_table.item(row, column)
                if table_item is not None:
                    table_item.setText(display)
            self._offer_learning_suggestion(row)
        if item.column() in (1, 7, 9):
            if manual_value_edit:
                self._review_history_replaying = previous_replaying
            self._record_review_change(row, before_state=manual_edit_before)

    def _capture_review_row(self, row):
        candidate = copy.deepcopy(self.candidates[row])
        cells = []
        for column in range(self.candidate_table.columnCount()):
            item = self.candidate_table.item(row, column)
            cells.append(item.text() if item is not None else None)
        return {
            "candidate": candidate,
            "cells": cells,
            "decision": self._row_decision(row),
        }

    def _reset_review_history(self):
        self._review_history = []
        self._review_history_index = 0
        self._review_history_snapshot = [
            self._capture_review_row(row)
            for row in range(min(len(self.candidates), self.candidate_table.rowCount()))
        ]
        self._update_review_history_controls()

    def _record_review_change(self, row, before_state=None):
        if (
            getattr(self, "_review_history_replaying", False)
            or getattr(self, "_loading_candidates", False)
            or row < 0
            or row >= len(self._review_history_snapshot)
            or row >= len(self.candidates)
        ):
            return
        before = (
            before_state if before_state is not None
            else self._review_history_snapshot[row]
        )
        after = self._capture_review_row(row)
        if before == after:
            return
        del self._review_history[self._review_history_index:]
        self._review_history.append({
            "row": row,
            "before": copy.deepcopy(before),
            "after": copy.deepcopy(after),
        })
        if len(self._review_history) > 250:
            self._review_history.pop(0)
        self._review_history_index = len(self._review_history)
        self._review_history_snapshot[row] = copy.deepcopy(after)
        self._update_review_history_controls()

    def _apply_review_history_state(self, row, state):
        if row < 0 or row >= len(self.candidates) or row >= self.candidate_table.rowCount():
            return False
        previous_loading = getattr(self, "_loading_candidates", False)
        self._loading_candidates = True
        self._review_history_replaying = True
        self.candidate_table.setUpdatesEnabled(False)
        try:
            self.candidates[row] = copy.deepcopy(state["candidate"])
            for column, value in enumerate(state["cells"]):
                if column >= self.candidate_table.columnCount():
                    break
                item = self.candidate_table.item(row, column)
                if value is None:
                    if item is not None:
                        self.candidate_table.takeItem(row, column)
                    continue
                if item is None:
                    item = QTableWidgetItem(str(value))
                    if column not in (1, 7, 9):
                        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    self.candidate_table.setItem(row, column, item)
                else:
                    item.setText(str(value))
            # Restore the checkbox state as well as its visible label.
            self._set_row_decision(row, state.get("decision", "Keep"))
            self._review_history_snapshot[row] = copy.deepcopy(state)
        finally:
            self._review_history_replaying = False
            self._loading_candidates = previous_loading
            self.candidate_table.setUpdatesEnabled(True)
            self.candidate_table.viewport().update()
        if hasattr(self, "approval_table"):
            self.refresh_approval()
        return True

    def _update_review_history_controls(self):
        undo = getattr(self, "undo_review_button", None)
        redo = getattr(self, "redo_review_button", None)
        if undo is not None:
            undo.setEnabled(self._review_history_index > 0)
        if redo is not None:
            redo.setEnabled(self._review_history_index < len(self._review_history))

    def undo_review_change(self):
        if self._review_history_index <= 0:
            return False
        command = self._review_history[self._review_history_index - 1]
        if not self._apply_review_history_state(command["row"], command["before"]):
            return False
        self._review_history_index -= 1
        self._update_review_history_controls()
        self.status.setText("Last review change undone. The source PDF and workbook remain unchanged.")
        return True

    def redo_review_change(self):
        if self._review_history_index >= len(self._review_history):
            return False
        command = self._review_history[self._review_history_index]
        if not self._apply_review_history_state(command["row"], command["after"]):
            return False
        self._review_history_index += 1
        self._update_review_history_controls()
        self.status.setText("Review change restored. The source PDF and workbook remain unchanged.")
        return True

    @staticmethod
    def _style_decision_item(item, decision):
        """Use a clear, non-colour-only checkbox label and subtle state tint."""
        backgrounds = {
            "Keep": "#edf1f6",
            "Update": "#e2f3e8",
            "Clear": "#fbe7e7",
        }
        item.setBackground(QColor(backgrounds.get(decision, "#edf1f6")))

    def _row_decision(self, row):
        item = self.candidate_table.item(row, 9)
        value = item.text().strip() if item else "Keep"
        return value if value in ("Keep", "Update", "Clear") else "Keep"

    def _set_row_decision(self, row, decision):
        if decision not in ("Keep", "Update", "Clear"):
            raise ValueError("Decision must be Keep, Update or Clear.")
        item = self.candidate_table.item(row, 9)
        if item is None:
            item = QTableWidgetItem()
            self.candidate_table.setItem(row, 9, item)
        item.setFlags(
            (item.flags() | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsUserTristate)
            & ~Qt.ItemFlag.ItemIsEditable
        )
        states = {
            "Keep": Qt.CheckState.Unchecked,
            "Update": Qt.CheckState.Checked,
            "Clear": Qt.CheckState.PartiallyChecked,
        }
        self.candidate_table.blockSignals(True)
        item.setText(decision)
        item.setCheckState(states[decision])
        self._style_decision_item(item, decision)
        self.candidate_table.blockSignals(False)
        self._record_review_change(row)

    def set_all_decisions(self, decision):
        if decision == "Clear":
            answer = QMessageBox.question(
                self, "Confirm bulk clear",
                "Set every extracted field to Clear? This will erase those target cells in the new output workbook.")
            if answer != QMessageBox.StandardButton.Yes:
                return
        for row in range(self.candidate_table.rowCount()):
            if row < len(self.candidates) and self.candidates[row].get("review_only"):
                self._set_row_decision(row, "Keep")
                continue
            self._set_row_decision(row, decision)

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
            destination = (
                "Review only · no Data destination" if candidate.get("review_only")
                else (candidate.get("target_sheet") or "Data") + "!" + str(candidate.get("target_cell") or "")
            )
            for col, text_value in enumerate([candidate["field"], value, destination, decision]):
                self.approval_table.setItem(row, col, QTableWidgetItem(str(text_value)))
        self.approval_status.setText(
            str(len(selected)) + " proposed change(s). Keep means no change; Clear is explicit. "
            "The PDF is the source of customer values; existing Excel values are not compared. "
            "Approved updates are written to the Data master sheet. Choose form sheets separately for preview / export. "
            "The source workbook is never overwritten.")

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
        """Inspect selected form dependencies in a worker and apply results on the UI thread."""
        source = self.active_workbook_path()
        if not source or not source.is_file():
            QMessageBox.information(self, "Select workbook", "Choose an Excel workbook first.")
            return
        names = self.selected_form_names()
        if not names:
            QMessageBox.information(self, "Select form sheets", "Tick one or more output sheets first.")
            return
        schema = getattr(self, "schema", None) or []
        self._workflow_start(
            "Find relevant form fields",
            "Scanning selected form sheets in the background. You can keep using the app.",
        )
        self._show_background_progress()
        self._background_mode = "form_discovery"
        try:
            self.progress_controller.start(
                make_form_discovery_task(source, names, schema)
            )
        except RuntimeError as exc:
            self._hide_background_progress()
            self._background_mode = None
            QMessageBox.information(self, "Operation already running", str(exc))

    def _apply_form_discovery_result(self, payload):
        result = payload["result"]
        schema = payload["schema"]
        self.form_field_discovery = result
        self.candidate_table.setUpdatesEnabled(False)
        self.form_discovery_table.setUpdatesEnabled(False)
        try:
            relevant_targets = {
                str(item.get("target_cell", "")).replace("$", "").upper()
                for item in (result["fields"] if result["has_direct_links"] else schema)
            }
            for row, candidate in enumerate(self.candidates):
                target = str(candidate.get("target_cell", "")).replace("$", "").upper()
                candidate["selected_form_relevant"] = bool(target and target in relevant_targets)
                if row < self.candidate_table.rowCount():
                    status_item = self.candidate_table.item(row, 6)
                    if status_item:
                        suffix = (
                            " · selected-form linked" if candidate["selected_form_relevant"]
                            else " · other Data field (kept)"
                        )
                        status_item.setText(
                            status_item.text().split(" · selected-form", 1)[0]
                            .split(" · other Data field", 1)[0] + suffix
                        )
            shown_fields = result["fields"] if result["has_direct_links"] else schema
            self.form_discovery_table.setRowCount(len(shown_fields))
            for row, field in enumerate(shown_fields):
                destination = str(field.get("target_sheet") or "Data") + "!" + str(field.get("target_cell") or "")
                for column, value in enumerate([
                    field.get("field", ""), destination, field.get("pdf_label", "")
                ]):
                    self.form_discovery_table.setItem(row, column, QTableWidgetItem(str(value)))
        finally:
            self.candidate_table.setUpdatesEnabled(True)
            self.form_discovery_table.setUpdatesEnabled(True)
            self.candidate_table.viewport().update()
            self.form_discovery_table.viewport().update()
        # Refresh the review filter now that form-linked Data destinations are known.
        self.filter_review_candidates()
        if result["has_direct_links"]:
            detail = (
                f"Found {result['matched_fields']} of {result['all_fields']} Data fields directly "
                f"referenced by {len(result['selected_sheets'])} selected sheet(s), across "
                f"{result['formula_count']} formulas. All Data fields remain available for review."
            )
            if result["unmatched_data_references"]:
                detail += "\nUnmapped Data references: " + ", ".join(
                    result["unmatched_data_references"][:20]
                )
        else:
            detail = (
                "No direct Data-cell formulas were found. " + result["unresolved_reason"]
                + f" Showing all {len(schema)} authoritative Data fields; no fields were excluded."
            )
        self.form_discovery_summary.setText(detail)
        self._background_mode = None
        self._hide_background_progress()
        self.cancel_operation_button.show()
        self._workflow_complete(
            "Form field scan complete",
            f"Inspected {len(result['selected_sheets'])} selected form sheet(s). "
            f"{len(shown_fields)} relevant field row(s) are shown.",
        )


    def generate_selected_form_from_pdf(self):
        """Apply reviewed PDF values to one form's Data dependencies and export it."""
        source = self.active_workbook_path()
        if not source or not source.is_file() or not self.pdf_path or not self.candidates:
            QMessageBox.information(self, "Choose files first", "Choose the Excel template and filled PDF, then run extraction.")
            return
        names = self.selected_form_names()
        if len(names) != 1:
            QMessageBox.information(self, "Choose one form", "Select exactly one form sheet for one-form generation.")
            return
        form_name = names[0]
        discovery = self.form_field_discovery or {}
        if discovery.get("selected_sheets") != [form_name]:
            QMessageBox.information(
                self, "Scan this form first",
                "Select only this form sheet, click 'Find relevant fields', then use Generate again. "
                "This prevents values belonging to other forms from being overwritten."
            )
            return
        if not discovery.get("has_direct_links"):
            QMessageBox.warning(
                self, "Form fields could not be verified",
                "AOF Desk could not prove which Data cells this form uses. It may use named ranges, "
                "VBA or fixed values. One-form generation is paused rather than risking unrelated Data fields. "
                "Use the normal review/save workflow or teach the form's exact field links first."
            )
            return
        targets = {
            str(item.get("target_cell") or "").replace("$", "").upper()
            for item in discovery.get("fields", []) if item.get("target_cell")
        }
        if not targets:
            QMessageBox.warning(self, "No linked fields", "No Data fields were found for this form.")
            return
        active_labels = None
        if hasattr(self, "pdf_label_list") and self.pdf_label_list.count():
            active_labels = {
                str(self.pdf_label_list.item(index).data(Qt.ItemDataRole.UserRole) or "")
                for index in range(self.pdf_label_list.count())
                if self.pdf_label_list.item(index).checkState() == Qt.CheckState.Checked
            }
        rows_to_update = []
        for row, candidate in enumerate(self.candidates):
            target = str(candidate.get("target_cell") or "").replace("$", "").upper()
            label = str(candidate.get("source_label") or candidate.get("source_urdu_label") or "").strip()
            label_key = " ".join(label.casefold().split())
            label_enabled = active_labels is None or not label_key or label_key in active_labels
            eligible_scope = (
                target in targets and str(candidate.get("target_sheet") or "Data").casefold() == "data"
                and not candidate.get("review_only") and not candidate.get("not_found")
                and label_enabled and str(candidate.get("value") or "").strip()
            )
            self._set_row_decision(row, "Update" if eligible_scope else "Keep")
            if eligible_scope:
                rows_to_update.append(candidate)
        if not rows_to_update:
            QMessageBox.information(self, "No usable PDF values", "No non-empty detected values are available for the selected form's linked Data fields. Check label selection and extraction review.")
            return
        answer = QMessageBox.question(
            self, "Generate one form",
            f"Generate '{form_name}' using {len(rows_to_update)} detected field value(s)?\n\n"
            "Matching Data cells in a NEW workbook copy will be replaced with the PDF values. "
            "Other Data cells and all form layouts remain unchanged. The original workbook and PDF are not modified.\n\n"
            "Values that fail confidence, conflict or validation checks will still be blocked and require correction.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        from aofdesk.services.portable_paths import portable_folder
        default_pdf = portable_folder("Output") / f"{source.stem}_{self.pdf_path.stem}_{form_name.replace(' ', '_')}.pdf"
        pdf_path, _ = QFileDialog.getSaveFileName(self, "Save generated form PDF", str(default_pdf), "PDF files (*.pdf)")
        if not pdf_path:
            return
        selected_pdf_output = Path(pdf_path).expanduser().resolve()
        protected_inputs = {Path(self.pdf_path).expanduser().resolve(), source.resolve()}
        if self.workbook_path:
            protected_inputs.add(Path(self.workbook_path).expanduser().resolve())
        if selected_pdf_output in protected_inputs:
            QMessageBox.warning(
                self, "Choose a new PDF filename",
                "The generated PDF must be saved to a new file. The original PDF and Excel workbook are protected."
            )
            return
        self._single_form_generation = {"form": form_name, "pdf_path": str(selected_pdf_output)}
        self.save_reviewed_workbook()
        if self._pending_save is None and self._background_mode != "save":
            self._single_form_generation = None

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
        self._background_mode = "preview"
        self._workflow_start("Preview forms", "Rendering the selected workbook sheets in the background.")
        self.workflow_panel.set_busy(
            "Preview forms", f"Preparing preview for {len(names)} selected sheet(s)."
        )
        self._show_background_progress()

        def task(progress, cancel_token):
            cancel_token.raise_if_cancelled()
            html = workbook_sheets_html(source, names)
            cancel_token.raise_if_cancelled()
            progress("Workbook preview", 1, 1, 0, "Preview markup is ready.")
            return {"mode": "preview", "html": html, "count": len(names)}

        try:
            self.progress_controller.start(task)
        except RuntimeError as exc:
            self._background_mode = None
            self._hide_background_progress()
            QMessageBox.information(self, "Operation already running", str(exc))

    def export_selected_pdf(self):
        source = self.active_workbook_path()
        if not source:
            QMessageBox.information(self, "Select workbook", "Choose an Excel workbook first.")
            return
        names = self.selected_form_names()
        if not names:
            QMessageBox.information(self, "Select sheets", "Tick at least one form sheet first.")
            return
        from aofdesk.services.portable_paths import portable_folder
        default = portable_folder("Output") / (source.stem + "_selected_forms.pdf")
        path, _ = QFileDialog.getSaveFileName(self, "Export selected forms", str(default), "PDF files (*.pdf)")
        if not path:
            return
        self._pending_pdf_export = {"source": source, "names": names, "path": Path(path)}
        self._start_native_pdf_export()

    def _start_native_pdf_export(self):
        pending = self._pending_pdf_export
        self._background_mode = "pdf_export"
        self._workflow_start("PDF export", "Microsoft Excel is rendering the selected sheets in a background worker.")
        self.workflow_panel.set_busy(
            "PDF export", "Using Microsoft Excel's native print engine. The window remains responsive."
        )
        self._show_background_progress()
        task = make_native_pdf_export_task(
            pending["source"], pending["names"], pending["path"]
        )
        try:
            self.progress_controller.start(task)
        except RuntimeError as exc:
            self._background_mode = None
            self._hide_background_progress()
            QMessageBox.information(self, "Operation already running", str(exc))

    def _start_approximate_pdf_export(self):
        pending = self._pending_pdf_export
        self._background_mode = "pdf_export_approx"
        self._workflow_start("Approximate PDF export", "Preparing the selected workbook sheets in a background worker.")
        self.workflow_panel.set_busy(
            "Approximate PDF export", "Reconstructing workbook content. The final layout must be checked against Excel."
        )
        self._show_background_progress()

        def task(progress, cancel_token):
            cancel_token.raise_if_cancelled()
            html = workbook_sheets_html(pending["source"], pending["names"])
            cancel_token.raise_if_cancelled()
            progress("Approximate PDF", 1, 1, 0, "PDF content is ready for rendering.")
            return {"mode": "pdf_export_approx", "html": html}

        try:
            self.progress_controller.start(task)
        except RuntimeError as exc:
            self._background_mode = None
            self._hide_background_progress()
            QMessageBox.information(self, "Operation already running", str(exc))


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
        self._pending_print = {"source": source, "names": names}
        self._background_mode = "print_prepare"
        self._workflow_start("Prepare print job", "Preparing selected sheets in a background worker.")
        self.workflow_panel.set_busy(
            "Prepare print job", "Reading workbook cells before opening the Windows print dialog."
        )
        self._show_background_progress()

        def task(progress, cancel_token):
            cancel_token.raise_if_cancelled()
            html = workbook_sheets_html(source, names)
            cancel_token.raise_if_cancelled()
            progress("Print preparation", 1, 1, 0, "Print content is ready.")
            return {"mode": "print_prepare", "html": html}

        try:
            self.progress_controller.start(task)
        except RuntimeError as exc:
            self._background_mode = None
            self._pending_print = None
            self._hide_background_progress()
            QMessageBox.information(self, "Operation already running", str(exc))

    def _finish_print_preparation(self, html):
        self._pending_print = None
        self._background_mode = None
        try:
            # The native Windows print dialog must remain on the GUI thread.
            # HTML parsing and actual document rendering are done in a worker.
            printer = QPrinter(QPrinter.PrinterMode.HighResolution)
            dialog = QPrintDialog(printer, self)
            if dialog.exec() == QPrintDialog.DialogCode.Accepted:
                self._workflow_start(
                    "Print selected sheets",
                    "Rendering the selected sheets and sending them to the Windows print system in the background.",
                )
                self._show_background_progress()
                self._background_mode = "print_render"
                self.cancel_operation_button.hide()
                self.progress_controller.start(make_print_render_task(html, printer))
            else:
                self.workflow_panel.show_step(
                    "Print cancelled", "The print dialog was closed. No workbook data was changed."
                )
                self.status.setText("Print cancelled")
                self.cancel_operation_button.show()
        except Exception as exc:
            self._hide_background_progress()
            self._background_mode = None
            self._workflow_failed(
                "Print selected sheets", exc,
                "Check that a printer is installed and online. For the closest layout match, export with Microsoft Excel's native PDF engine and print that PDF.",
            )
            QMessageBox.critical(self, "Print error", explain_error(exc, "printing"))
        finally:
            if self._background_mode != "print_render":
                self.cancel_operation_button.show()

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

    def start_startup_asset_check(self, *, frozen=False):
        """Run integrity and offline OCR checks without freezing the first window."""
        self._startup_frozen = bool(frozen)
        self._workflow_start(
            "Checking offline resources",
            "Verifying the application package and bundled English/Urdu OCR resources.",
        )
        self._show_background_progress()
        self._background_mode = "startup_assets"
        self.cancel_operation_button.hide()
        try:
            self.progress_controller.start(
                make_startup_asset_check_task(frozen=frozen)
            )
        except RuntimeError as exc:
            self._background_mode = None
            self._hide_background_progress()
            self.cancel_operation_button.show()
            QMessageBox.critical(self, "Startup check could not start", str(exc))

    def _start_workbook_setup(self, path, *, native=True, backup_path=None):
        self._pending_workbook_source = Path(path).expanduser().resolve()
        self._workflow_start(
            "Preparing workbook",
            "Creating a safety backup and an isolated working copy in the background.",
        )
        self._show_background_progress()
        self._background_mode = "workbook_setup"
        try:
            self.progress_controller.start(
                make_workbook_setup_task(
                    self._pending_workbook_source, native=native,
                    backup_path=backup_path,
                )
            )
        except RuntimeError as exc:
            self._background_mode = None
            self._hide_background_progress()
            self.cancel_operation_button.show()
            QMessageBox.information(self, "Operation already running", str(exc))
            return False
        return True

    def load_workbook_path(self, path):
        source = Path(path).expanduser().resolve()
        if not source.is_file():
            QMessageBox.warning(self, "Workbook not found", "Choose an existing Excel workbook.")
            return False
        if source.suffix.casefold() not in (".xlsx", ".xlsm"):
            QMessageBox.warning(self, "Unsupported workbook", "Choose an Excel .xlsx or .xlsm workbook.")
            return False
        self._pending_workbook_source = source
        self._pending_workbook_backup = None
        return self._start_workbook_setup(source, native=True)

    def _finish_workbook_setup(self, payload):
        source_path = Path(payload["source"])
        template_path = Path(payload.get("template_path") or payload["source"])
        working_copy = Path(payload["working_copy"])
        info = payload["info"]
        # Keep the complete imported template as the persistent source for future
        # customer sessions; only the isolated working copy receives customer data.
        self.workbook_path = template_path
        self.settings.setValue("workbook/template_path", str(template_path))
        self.settings.sync()
        self.output_workbook_path = working_copy
        self.native_excel_mode = bool(payload.get("native"))
        self.customer_identity_baseline = None
        self.identity_reconciliation = None
        self.identity_baseline_reconciliation = None
        self.identity_candidate_conflicts = {}
        self.xlsx_label.setText(template_path.name + "  ·  saved app template / isolated working copy")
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
            for col, value in enumerate([
                sheet["name"], sheet["rows"], sheet["columns"], sheet["merged_ranges"]
            ]):
                self.summary.setItem(row, col, QTableWidgetItem(str(value)))
        self.update_forms_summary()
        self._background_mode = None
        self._hide_background_progress()
        self.cancel_operation_button.show()
        self.status.setText("Source workbook protected · isolated working copy created")
        self._workflow_complete(
            "Workbook ready",
            "Workbook inspected. Your source is protected and the working copy is ready. Choose the completed PDF.",
        )
        QMessageBox.information(
            self, "Safe working copy ready",
            f"Selected source (left unchanged):\n{source_path}\n\n"
            f"Persistent AOF Desk template (complete workbook copy):\n{template_path}\n\n"
            f"Writable customer working copy:\n{working_copy}\n\n"
            f"Safety backup of original:\n{payload['backup']}\n\n"
            "All app-generated sheets and changes stay in the working copy.",
        )
        self.refresh_backups()
        if self.batch_pdf_paths:
            self.new_customer(
                confirm=False, preserve_batch=True, previous_batch_index=-1
            )
        elif self.pdf_path:
            self.nav.setCurrentRow(1)
            self.run_extraction()

    def _start_new_customer(self, *, native=True, preserve_batch=False, previous_batch_index=None):
        source = self.workbook_path
        previous = self.active_workbook_path()
        self._pending_new_customer_previous_batch_index = (
            self.batch_pdf_index if previous_batch_index is None else previous_batch_index
        )
        self._pending_new_customer_preserve_batch = bool(preserve_batch)
        self._workflow_start(
            "Starting new customer",
            "Creating a clean working copy and clearing only Data value cells in the background.",
        )
        self._show_background_progress()
        self._background_mode = "new_customer"
        try:
            self.progress_controller.start(
                make_new_customer_task(
                    source, previous, native=native,
                )
            )
        except RuntimeError as exc:
            self._background_mode = None
            self._hide_background_progress()
            self.cancel_operation_button.show()
            QMessageBox.information(self, "Operation already running", str(exc))
            return False
        return True

    def new_customer(self, confirm=True, preserve_batch=False, previous_batch_index=None):
        """Start a clean customer session without blocking the application window."""
        if not self.workbook_path or not self.workbook_path.is_file():
            QMessageBox.information(self, "Select workbook", "Choose the original Excel template first.")
            return False
        if confirm:
            answer = QMessageBox.question(
                self, "Start a new customer?",
                "AOF Desk will create a fresh working copy from the original selected workbook and "
                "clear only the Data destination cells. Formulas, labels, form sheets and the original "
                "workbook remain unchanged. Current review values and PDF selection reset. Continue?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return False
        return self._start_new_customer(
            native=bool(self.native_excel_mode), preserve_batch=preserve_batch,
            previous_batch_index=previous_batch_index,
        )

    def _finish_new_customer(self, payload):
        working = Path(payload["working_copy"])
        cells = payload["cells"]
        self.output_workbook_path = working
        self.native_excel_mode = bool(payload.get("native"))
        self.pdf_path = None
        self.pages = []
        self.candidates = []
        self.schema = payload.get("schema", [])
        self.form_field_discovery = None
        self.customer_identity_baseline = None
        self.identity_reconciliation = None
        self.identity_baseline_reconciliation = None
        self.identity_candidate_conflicts = {}
        self.applicant_review = {}
        self.candidate_table.setRowCount(0)
        self._reset_review_history()
        self.approval_table.setRowCount(0)
        self.pdf_summary.setText(
            "New customer session ready. Choose the new customer's completed PDF."
        )
        self.pdf_label.setText("No PDF selected")
        self.xlsx_label.setText(
            self.workbook_path.name + " · fresh customer working copy"
        )
        preserve_batch = bool(
            getattr(self, "_pending_new_customer_preserve_batch", False)
        )
        if not preserve_batch:
            self.batch_pdf_paths = []
            self.batch_pdf_index = -1
            self.batch_consolidated_path = None
            self.batch_status.setText("Batch mode: no PDFs queued.")
            self.batch_continue_button.setEnabled(False)
        self.form_discovery_table.setRowCount(0)
        self.form_discovery_summary.setText(
            "Select output forms and scan their Data dependencies when ready."
        )
        self._background_mode = None
        self._hide_background_progress()
        self.cancel_operation_button.show()
        self.status.setText(
            "New customer session · previous customer values cleared from the working copy"
        )
        self._workflow_complete(
            "New customer ready",
            f"Cleared {len(cells)} Data value cell(s) in a fresh copy. "
            "The original workbook and form sheets were not changed.",
        )
        self.nav.setCurrentRow(0)
        self.refresh_backups()
        if preserve_batch and self.batch_pdf_paths:
            index = max(0, min(self.batch_pdf_index, len(self.batch_pdf_paths) - 1))
            self.batch_pdf_index = index
            self.pdf_path = self.batch_pdf_paths[index]
            self.aof_structure = {}
            self.pdf_label.setText(
                f"{self.pdf_path.name} · batch {index + 1} of {len(self.batch_pdf_paths)}"
            )
            self.batch_status.setText(
                f"Batch progress: {index + 1} of {len(self.batch_pdf_paths)}. "
                "Review and save this customer separately."
            )
            self.batch_continue_button.setEnabled(False)
            self.nav.setCurrentRow(1)
            self.run_extraction()



    def write_candidates_to_workbook(self, workbook_path):
        """Schedule review-sheet mirroring without blocking the GUI thread."""
        if not workbook_path or not Path(workbook_path).is_file():
            return False
        self._workflow_start(
            "Sync review worksheet",
            "Saving extracted evidence to the app-owned sheet in the background. Data values are not changed.",
        )
        self._show_background_progress()
        self._background_mode = "candidate_write"
        self.cancel_operation_button.hide()
        try:
            self.progress_controller.start(
                make_candidate_write_task(
                    workbook_path, self.candidates, native=bool(self.native_excel_mode)
                )
            )
            return True
        except RuntimeError as exc:
            self._background_mode = None
            self._hide_background_progress()
            self.cancel_operation_button.show()
            QMessageBox.information(self, "Operation already running", str(exc))
            return False


    def start_practice_mode(self):
        """Load a synthetic workbook/PDF pair; workbook preparation remains asynchronous."""
        try:
            workbook_path, pdf_path = create_practice_files()
            self.pdf_path = pdf_path
            self.pdf_label.setText(pdf_path.name + "  ·  synthetic practice data")
            self._practice_mode_pending = True
            if not self.load_workbook_path(workbook_path):
                self._practice_mode_pending = False
                self.pdf_path = None
                return
        except Exception as exc:
            self._practice_mode_pending = False
            QMessageBox.critical(
                self, "Practice mode error",
                explain_error(exc, "starting sample practice"),
            )


    def choose_batch_pdfs(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Select customer PDFs for sequential review", "", "PDF files (*.pdf)"
        )
        if paths:
            self._start_batch_queue([Path(path) for path in paths])

    def choose_batch_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose folder containing AOF PDFs")
        if not folder:
            return
        paths = sorted(set(Path(folder).rglob("*.pdf")) | set(Path(folder).rglob("*.PDF")))
        if not paths:
            QMessageBox.information(self, "No PDFs found", "No PDFs found in this folder or its subfolders")
            return
        self._start_batch_queue(paths)

    def _start_batch_queue(self, paths):
        self.batch_pdf_paths = [Path(path) for path in paths]
        if not self.batch_pdf_paths:
            return
        self.batch_consolidated_path = None
        if self.workbook_path:
            answer = QMessageBox.question(self, "Batch output format",
                "Choose Yes for ONE consolidated workbook register, or No for separate customer workbooks.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
            if answer == QMessageBox.StandardButton.Yes:
                default = str(Path(self.workbook_path).with_name("AOF-Batch-Register.xlsx"))
                destination, _ = QFileDialog.getSaveFileName(self, "Save consolidated batch workbook",
                    default, "Excel workbooks (*.xlsx)")
                if not destination:
                    self.batch_pdf_paths = []
                    return
                target = Path(destination)
                if target.resolve() == Path(self.workbook_path).resolve():
                    QMessageBox.warning(self, "Choose another file", "Consolidated workbook must be separate from the source template")
                    self.batch_pdf_paths = []
                    return
                from openpyxl import Workbook
                Workbook().save(target)
                self.batch_consolidated_path = target
        self.batch_pdf_index = 0
        self.pdf_path = self.batch_pdf_paths[0]
        self.aof_structure = {}
        self.pdf_label.setText(f"{self.pdf_path.name} · batch 1 of {len(self.batch_pdf_paths)}")
        self.batch_status.setText(
            f"Batch queued: {len(self.batch_pdf_paths)} AOF PDF(s). " +
            ("A consolidated register will be appended after each save." if self.batch_consolidated_path else
             "Each customer is saved separately.")
        )
        self.batch_continue_button.setEnabled(False)
        if self.workbook_path:
            if not self.new_customer(
                confirm=True, preserve_batch=True, previous_batch_index=-1
            ):
                self.batch_pdf_paths = []
                self.batch_pdf_index = -1
                self.batch_status.setText("Batch not started. The previous customer session was kept.")
        else:
            self.workflow_panel.show_step(
                "Batch PDFs selected",
                "Choose the original Excel template. AOF Desk will review the first PDF, then ask before moving to each next customer."
            )


    def continue_batch(self):
        """Prepare a clean workbook copy asynchronously before the next queued PDF."""
        if not self.batch_pdf_paths:
            self.batch_status.setText("Batch mode: no PDFs queued.")
            self.batch_continue_button.setEnabled(False)
            return
        next_index = self.batch_pdf_index + 1
        if next_index >= len(self.batch_pdf_paths):
            completed = len(self.batch_pdf_paths)
            self.batch_pdf_paths = []
            self.batch_pdf_index = -1
            self.batch_consolidated_path = None
            self.batch_status.setText(f"Batch complete: {completed} customer PDF(s) processed.")
            self.batch_continue_button.setEnabled(False)
            QMessageBox.information(
                self, "Batch complete",
                f"All {completed} customer PDF(s) have been processed and saved separately.",
            )
            return
        previous_index = self.batch_pdf_index
        self.batch_pdf_index = next_index
        if not self.new_customer(
            confirm=False, preserve_batch=True, previous_batch_index=previous_index
        ):
            self.batch_pdf_index = next_index - 1
            return


    def choose_pdf(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select source document", "",
            "Supported documents (*.pdf *.docx *.txt *.png *.jpg *.jpeg *.tif *.tiff *.bmp);;"
            "PDF files (*.pdf);;Word documents (*.docx);;Text files (*.txt);;"
            "Images (*.png *.jpg *.jpeg *.tif *.tiff *.bmp)"
        )
        if not path:
            return
        self.batch_pdf_paths = []
        self.batch_pdf_index = -1
        if hasattr(self, "batch_status"):
            self.batch_status.setText("Batch mode: no PDFs queued.")
            self.batch_continue_button.setEnabled(False)
        try:
            selected_pdf = Path(path).expanduser().resolve()
            if not self.pdf_path or Path(self.pdf_path).expanduser().resolve() != selected_pdf:
                self.aof_structure = {}
            self.pdf_path = selected_pdf
            self.pdf_label.setText(self.pdf_path.name)
            if not self.workbook_path:
                self.workflow_panel.show_step(
                    "PDF selected",
                    "Now choose the Excel master workbook. AOF Desk will start extraction automatically once both files are selected.",
                )
                self.status.setText("Document selected · waiting for Excel workbook")
                return
            self.nav.setCurrentRow(1)
            self.run_extraction()
        except Exception as exc:
            QMessageBox.critical(self, "PDF error", explain_error(exc, "PDF selection"))

    def run_extraction(self, *, ocr_urdu_labels: bool = False):
        self._apply_saved_engine_settings()
        if not self.pdf_path:
            QMessageBox.information(self, "Select document", "Choose a source document first.")
            return
        pdf_path = str(self.pdf_path)
        workbook_path = self.active_workbook_path()
        form_scope = self.current_form_scope().strip()
        learning_store = self.learning
        scopes = [
            self.form_scope_combo.itemText(i)
            for i in range(1, self.form_scope_combo.count())
        ]
        baseline = dict(self.customer_identity_baseline or {})
        self._workflow_start(
            "PDF extraction",
            "Reading the source document, using offline OCR only where required, matching Data fields and preparing review rows.",
        )
        self._show_background_progress()
        legacy_task = make_legacy_extraction_task(
            pdf_path, workbook_path, form_scope, scopes, learning_store,
            baseline, native_workbook=bool(self.native_excel_mode),
        )

        def task(progress, cancel_token):
            # Every PDF uses the same schema-independent document extraction
            # pipeline. Workbook labels are optional mapping hints; they do not
            # decide whether a PDF is supported or which pages are inspected.
            if workbook_path and Path(pdf_path).suffix.casefold() == ".pdf":
                use_urdu_label_ocr = self._should_ocr_urdu_labels(
                    is_pdf_document=True,
                    manually_requested=ocr_urdu_labels,
                )
                result = run_pdf_extraction(
                    pdf_path, workbook_path, form_scope=form_scope,
                    learning_store=learning_store, progress_cb=progress,
                    cancel_token=cancel_token,
                    ocr_urdu_labels=use_urdu_label_ocr,
                )
                return {"mode": "pdf", "result": result}
            return legacy_task(progress, cancel_token)
        try:
            self.progress_controller.start(task)
        except RuntimeError as exc:
            self._hide_background_progress()
            QMessageBox.information(self, "Operation already running", str(exc))


    def _show_background_progress(self):
        for widget in (self.progress_stage, self.progress_bar, self.progress_eta,
                       self.cancel_operation_button):
            widget.show()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(1)
        self.progress_stage.setText("Starting")
        self.progress_eta.setText("1%")

    def _hide_background_progress(self):
        for widget in (self.progress_stage, self.progress_bar, self.progress_eta,
                       self.cancel_operation_button):
            widget.hide()

    def _on_background_progress(self, event):
        self.progress_stage.setText(event.stage)
        phase = str(event.stage).casefold()
        # Progress events from individual stages have local totals. Mapping each
        # stage into an operation-wide range prevents the bar from jumping
        # backwards or reaching 100% after the first page of a multi-stage job.
        stage_ranges = {
            "document text extraction": (5, 20),
            "text layer": (5, 12),
            "document analysis": (12, 18),
            "workbook schema": (18, 25),
            "table layout": (25, 55),
            "pairing": (25, 55),
            "offline page ocr": (45, 65),
            "urdu ocr": (55, 70),
            "schema recovery": (70, 82),
            "workbook schema matching": (62, 72),
            "field matching": (82, 88),
            "structure analysis": (88, 96),
            "review preparation": (92, 97),
            "review workbook sync": (96, 99),
            "validation": (98, 100),
        }
        if phase in stage_ranges:
            start, end = stage_ranges[phase]
            fraction = (event.percent / 100) if event.percent is not None else 0.0
            estimate = start + round((end - start) * fraction)
            current = max(self.progress_bar.value(), estimate)
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(current)
            self.progress_eta.setText(
                f"~{round(event.eta_seconds)}s remaining"
                if event.eta_seconds is not None and event.total > event.current else
                f"Stage estimate · {current}%"
            )
            self.workflow_panel.update_progress(
                event.stage, event.message or "Working…", current,
            )
            return
        if event.percent is None:
            phase_progress = {
                "checking": 4, "startup": 4, "backup": 12, "workbook setup": 18,
                "workbook inspection": 28, "pdf reading": 34, "pdf text": 40,
                "ocr": 58, "mapping": 78, "review": 86, "writing": 92,
                "export": 96,
            }
            estimate = next(
                (value for key, value in phase_progress.items() if key in phase), 10
            )
            current = max(self.progress_bar.value(), estimate)
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(current)
            self.progress_eta.setText(f"Stage estimate · {current}%")
            self.workflow_panel.update_progress(
                event.stage, (event.message or "Working…") + " · stage estimate", current,
            )
            return
        current = max(self.progress_bar.value(), event.percent)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(current)
        self.progress_eta.setText(
            f"~{round(event.eta_seconds)}s remaining"
            if event.eta_seconds is not None and event.total > event.current else ""
        )
        self._workflow_progress(event.stage, event.message, current)

    def _on_background_finished(self, payload):
        if payload.get("mode") == "startup_assets":
            self._hide_background_progress()
            self._background_mode = None
            self.cancel_operation_button.show()
            if payload.get("asset_errors"):
                QMessageBox.critical(
                    self, "AOF Desk package is incomplete",
                    "The offline application package failed its integrity check. "
                    "Re-extract the official installer/portable package.\n\n"
                    + "\n".join(payload["asset_errors"]),
                )
                self.close()
                return
            warnings = payload.get("ocr_warnings", [])
            if warnings:
                QMessageBox.warning(
                    self, "Offline OCR needs attention",
                    "AOF Desk can still read native PDF text, but one or more OCR assets are unavailable. "
                    "Scanned Urdu/English pages and manual PDF-region OCR may not work.\n\n"
                    + "\n".join(warnings)
                    + "\n\nKeep the complete portable AOF Desk folder together or re-extract the official package.",
                )
                self.workflow_panel.attention(
                    "Offline OCR needs attention",
                    "Native PDF text extraction is available, but scanned-page OCR may not work until the bundled resources are repaired.",
                    "Keep the full application folder together or re-extract the official package.",
                )
            else:
                self._workflow_complete(
                    "AOF Desk ready",
                    "Package integrity and offline English/Urdu OCR resources passed startup checks.",
                )
                self.status.setText("Ready · offline English and Urdu OCR available")
            # Reuse the locally installed full workbook template on later launches.
            # No repeated file picker is needed unless the operator chooses to update it.
            from aofdesk.services.template_store import get_saved_template
            saved_template = get_saved_template()
            if saved_template:
                self.load_workbook_path(saved_template)
            return
        if payload.get("mode") == "workbook_setup":
            if payload.get("native_error"):
                self._hide_background_progress()
                self._background_mode = None
                answer = QMessageBox.question(
                    self, "Microsoft Excel automation unavailable",
                    payload["native_error"] + "\n\n"
                    "AOF Desk can continue in compatibility mode using a Python workbook library. "
                    "Common cells, formulas and formatting are supported, but complex shapes, "
                    "drawings, ActiveX objects or workbook-specific features may not survive. "
                    "For strict form fidelity, choose No and install/repair Microsoft Excel. Continue?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if answer == QMessageBox.StandardButton.Yes:
                    self._start_workbook_setup(
                        payload["source"], native=False, backup_path=payload.get("backup")
                    )
                else:
                    self.workflow_panel.show_step(
                        "Workbook import cancelled",
                        "No working copy was created. The original workbook remains unchanged.",
                    )
                    self.cancel_operation_button.show()
                return
            self._finish_workbook_setup(payload)
            return
        if payload.get("mode") == "new_customer":
            if payload.get("native_error"):
                self._hide_background_progress()
                self._background_mode = None
                answer = QMessageBox.question(
                    self, "Excel-native reset unavailable",
                    payload["native_error"] + "\n\n"
                    "Continue using compatibility mode? Complex workbook objects may not survive. "
                    "Your current customer session will be kept unless the new copy is completed.",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if answer == QMessageBox.StandardButton.Yes:
                    self._start_new_customer(
                        native=False,
                        preserve_batch=bool(getattr(self, "_pending_new_customer_preserve_batch", False)),
                        previous_batch_index=getattr(
                            self, "_pending_new_customer_previous_batch_index", self.batch_pdf_index
                        ),
                    )
                else:
                    self.batch_pdf_index = getattr(
                        self, "_pending_new_customer_previous_batch_index", self.batch_pdf_index
                    )
                    self._pending_new_customer_preserve_batch = False
                    self.workflow_panel.show_step(
                        "New customer cancelled",
                        "The previous customer session remains available and unchanged.",
                    )
                    self.cancel_operation_button.show()
                return
            self._finish_new_customer(payload)
            return
        if payload.get("mode") == "form_discovery":
            self._apply_form_discovery_result(payload)
            return
        if payload.get("mode") == "load_corrections":
            complete_sheet_corrections(self, payload)
            return
        if payload.get("mode") == "print_render":
            self._hide_background_progress()
            self._background_mode = None
            self.cancel_operation_button.show()
            self._workflow_complete(
                "Print job sent",
                "The selected sheets were rendered and sent to the Windows print system. Check the printed layout against the Excel workbook.",
            )
            self.status.setText("Approximate print job sent")
            return
        if payload.get("mode") == "candidate_write":
            self._background_mode = None
            self._hide_background_progress()
            self.cancel_operation_button.show()
            if payload.get("native_error"):
                self.workflow_panel.attention(
                    "Review evidence not synced",
                    "The extracted values remain available in the review table, but the optional AOF_Extraction worksheet could not be refreshed.",
                    "Close the workbook in Excel and retry the review sync. Do not use the worksheet as the approval record until it has been refreshed.",
                )
            else:
                self._workflow_complete(
                    "Review evidence synced",
                    "The AOF_Extraction worksheet was refreshed. Data values remain unchanged until you approve them.",
                )
            return
        if payload.get("mode") == "legacy_result":
            self._background_mode = None
            self._hide_background_progress()
            self.cancel_operation_button.show()
            result = payload["result"]
            if result.get("no_schema"):
                self.pages = result["pages"]
                self.schema = []
                self.candidates = []
                self._loading_candidates = True
                self.candidate_table.setRowCount(0)
                self._loading_candidates = False
                self._reset_review_history()
                self.pdf_summary.setText(
                    "NO DATA FIELD LABELS WERE RECOGNISED. Nothing has been changed. "
                    "Add English field labels beside their destination value cells in the Data sheet "
                    "(supported D/E, G/H or J/K blocks), then re-run extraction. "
                    "PDF_Extractor is not used as a replacement for the Data field list."
                )
                self.status.setText("Data field layout not recognised · no updates allowed")
                self.workflow_panel.failed(
                    "Data fields not recognised",
                    "AOF Desk could not identify required fields in the Excel Data sheet. No customer values were written.",
                    "Open the Data sheet in the working copy and add each English label beside its destination value cell. Save and re-run extraction.",
                )
                return
            detected = result.get("effective_scope", result.get("detected_scope", "*"))
            if self.current_form_scope() in ("", "*") and detected not in ("", "*"):
                self.form_scope_combo.setCurrentText(detected)
            self._apply_pdf_extraction_result(result)
            pages = result["pages"]
            candidates = result["candidates"]
            schema = result["schema"]
            found = sum(1 for item in candidates if not item.get("not_found"))
            missing = [item.get("field", "") for item in candidates if item.get("not_found")]
            profile = (result.get("diagnostics") or {}).get("document_profile") or {}
            structure = (result.get("diagnostics") or {}).get("aof_structure") or {}
            section_summary = "; ".join(
                f"p{item['page']}: {', '.join(item['sections'])}"
                for item in profile.get("sections", []) if item.get("sections")
            )
            page_progress = []
            for page_info in structure.get("pages", []):
                page_number = page_info.get("page")
                flagged_count = int(page_info.get("flagged_count", 0))
                role = str(page_info.get("role") or "unknown").replace("_", " ")
                if page_info.get("blank"):
                    page_progress.append(f"Page {page_number}: blank · skipped")
                elif page_info.get("duplicate_of"):
                    page_progress.append(
                        f"Page {page_number}: duplicate of page {page_info['duplicate_of']} · skipped"
                    )
                elif role == "declaration":
                    acknowledgement = page_info.get("declaration_acknowledged")
                    ack_text = "acknowledgement detected" if acknowledgement is True else "acknowledgement not machine-verifiable"
                    page_progress.append(f"Page {page_number}: declaration · skipped · {ack_text}")
                else:
                    completion = page_info.get("completion_percent")
                    completion_text = f" · {completion:.0f}% complete" if completion is not None else ""
                    detail = f"Page {page_number}: {role} · {page_info.get('field_count', 0)} fields · {flagged_count} flagged{completion_text}"
                    signature = page_info.get("signature") or {}
                    photo = page_info.get("photo") or {}
                    if signature.get("detected"):
                        detail += " · signature " + str(signature.get("status", "unverified"))
                    if photo.get("detected"):
                        detail += " · photo " + str(photo.get("status", "unverified"))
                    page_progress.append(detail)
            summary = (
                (f"AOF profile · {profile.get('page_count', len(pages))} pages. " +
                 (section_summary + "\n" if section_summary else ""))
                + f"{len(pages)} pages · {sum(page.word_count for page in pages)} extracted words · "
                + f"{result.get('ocr_pages', 0)} pages OCR processed · {found} matched / "
                + f"{len(schema)} Data fields searched. Review every value before approval."
            )
            if page_progress:
                summary += "\n\nPAGE COMPLETION\n" + "\n".join(page_progress)
            if structure.get("order_warnings"):
                summary += "\nPAGE ORDER / DUPLICATES: " + " ".join(structure["order_warnings"])
            if structure.get("missing_echoes"):
                summary += "\nMISSING SPECIMEN ECHOES: " + ", ".join(
                    item.get("field", "") for item in structure["missing_echoes"][:8]
                )
            if structure.get("signature_count_warning"):
                summary += "\nSIGNATURE CHECK: " + structure["signature_count_warning"]
            if structure.get("holder_count", 1) > 1:
                summary += f"\nJOINT HOLDERS: {structure.get('holder_count')} holder blocks detected; additional holder values are review-only until mapped to separate Data destinations."
            if structure.get("holder_fields"):
                holder_labels = sorted({str(item.get("label") or "") for item in structure["holder_fields"]})
                summary += "\nADDITIONAL HOLDER FIELDS: " + ", ".join(holder_labels[:10])
            if structure.get("stitched_suggestions"):
                summary += "\nADDRESS / EMPLOYMENT STITCH SUGGESTIONS (not auto-applied): " + "; ".join(
                    str(item.get("field")) + " from pages " + ", ".join(str(page) for page in item.get("pages", []))
                    for item in structure["stitched_suggestions"][:5]
                )
            if structure.get("revision_learning_required"):
                revision = structure.get("revision_match") or {}
                summary += (
                    "\nNEW / UNAPPROVED AOF REVISION · " + str(revision.get("revision_id", ""))
                    + ". Verify detected labels and confirm this layout before relying on revision-specific rules."
                )
            if missing:
                summary += " Not found: " + ", ".join(missing[:10]) + ("…" if len(missing) > 10 else "")
            if result.get("ocr_errors"):
                summary += "\nOCR warnings: " + "; ".join(result["ocr_errors"])
            if self.identity_reconciliation and self.identity_reconciliation.get("blocked"):
                summary += "\n\nIDENTITY MISMATCH — " + self.identity_reconciliation.get("reason", "Customer identity could not be reconciled.")
            if self.applicant_review.get("issues"):
                summary += "\n\nAPPLICANT STRUCTURE NEEDS ATTENTION — " + " ".join(self.applicant_review["issues"])
            if result.get("rule_warnings"):
                summary += "\nSaved region rule warnings: " + "; ".join(result["rule_warnings"][:3])
            extraction_diagnostics = result.get("diagnostics") or {}
            coordinator = extraction_diagnostics.get("engine_coordinator") or {}
            inventory = coordinator.get("inventory") or []
            if inventory:
                summary += "\n\nCOORDINATED ENGINE RUN"
                for engine in inventory:
                    summary += (
                        f"\n{engine.get('name')}: "
                        + str(engine.get("state", "unknown")).replace("_", " ")
                    )
                ocr_summary = coordinator.get("ocr_summary") or {}
                if ocr_summary.get("pages_processed"):
                    summary += (
                        f"\nScanned pages: {ocr_summary['pages_processed']} · "
                        f"Tesseract: {ocr_summary['tesseract_pages']} · "
                        f"Indra independent reads: {ocr_summary['indra_pages']} · "
                        f"Indra unavailable: {ocr_summary['indra_unavailable_pages']} · "
                        f"OCR disagreements: {ocr_summary['disagreement_pages']}"
                    )
                lynx_run = coordinator.get("lynxtsr_run") or {}
                summary += (
                    f"\nLynxTSR table agent: {lynx_run.get('status', 'not reported')} · "
                    f"{lynx_run.get('accepted_model_comparisons', 0)} model refinement(s) accepted."
                )
                urdu_run = coordinator.get("urdu_label_ocr") or {}
                summary += (
                    "\nUrdu label OCR: "
                    + ("enabled" if urdu_run.get("enabled") else "disabled")
                    + " · targeted label recognition/verification."
                )
                summary += (
                    f"\nSchema-guided recovery: {coordinator.get('schema_recovery_fields', 0)} "
                    "independent field recovery result(s)."
                )
                summary += (
                    f"\nLearning rules loaded: {coordinator.get('learning_rules_loaded', 0)}."
                )
                tiny_ai_count = extraction_diagnostics.get("tiny_ai_suggestion_count", 0)
                summary += (
                    f"\nTiny AI: {tiny_ai_count} unmapped label(s) have suggested destinations "
                    "(suggestions only; review required)."
                )
            self.pdf_summary.setText(summary)
            self.status.setText("PDF extraction complete · review extracted values before updating Data")
            if not candidates:
                self._workflow_failed(
                    "No fields detected",
                    f"PDF processing finished for {len(pages)} page(s), but no usable fields were matched. Nothing was approved or written to Data.",
                    "Confirm the selected PDF and workbook match. Check Data labels and OCR language resources. You can select a field and use Read selected PDF area for manual recovery.",
                )
            elif result.get("ocr_errors") or result.get("write_warning"):
                detail = f"Prepared {len(candidates)} review rows. Check every value against the PDF before approval."
                if result.get("ocr_errors"):
                    detail += f" {len(result['ocr_errors'])} scanned page(s) need manual review."
                if result.get("write_warning"):
                    detail += " The optional AOF_Extraction worksheet could not be synced."
                self.workflow_panel.attention(
                    "Extraction ready · attention needed", detail,
                    "Review all candidate values. Use the manual PDF-area reader for unreadable fields. AOF_Extraction is only a review mirror; the Data sheet is changed only after explicit approval.",
                )
            else:
                self._workflow_complete(
                    "Extraction ready",
                    f"Processed {len(pages)} page(s) and prepared {len(candidates)} review rows. Check every value before approving changes.",
                )
            return
        if payload.get("mode") == "region_anchor_preview":
            self._finish_region_anchor_preview(payload)
            return
        if payload.get("mode") == "manual_region_ocr":
            try:
                complete_manual_region_ocr(self, payload)
            except Exception as exc:
                self._hide_background_progress()
                self._background_mode = None
                self.cancel_operation_button.show()
                self._workflow_failed(
                    "Manual PDF field reading", exc,
                    "Select the full value area on a readable page. If OCR still fails, enter the verified English value manually and compare it with the source PDF.",
                )
                QMessageBox.critical(
                    self, "PDF selection OCR failed",
                    explain_error(exc, "manual PDF region OCR"),
                )
            return
        if payload.get("mode") == "backup":
            self._hide_background_progress()
            self._background_mode = None
            self.cancel_operation_button.show()
            self.refresh_backups()
            self.status.setText("Workbook backup created")
            self._workflow_complete("Backup created", "A timestamped backup of the working workbook is ready.")
            QMessageBox.information(self, "Backup created", "Backup saved to:\n" + payload["path"])
            return
        if payload.get("mode") == "restore":
            self._hide_background_progress()
            self._background_mode = None
            self.cancel_operation_button.show()
            self.status.setText("Workbook restored from backup")
            self._workflow_complete("Backup restored", "The selected backup was restored. The previous destination was backed up first.")
            self.refresh_backups()
            QMessageBox.information(self, "Restored", "Workbook restored successfully:\n" + payload["path"])
            return
        if payload.get("mode") == "save":
            self._hide_background_progress()
            result = payload
            if result.get("native_error"):
                answer = QMessageBox.question(
                    self, "Excel-native workbook editing unavailable",
                    result["native_error"] + "\n\n"
                    "Compatibility saving uses a Python workbook library. It preserves cell values, "
                    "formulas and common formatting, but may not preserve every Excel drawing, shape, "
                    "ActiveX object or workbook-specific feature. Continue with compatibility saving?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if answer == QMessageBox.StandardButton.Yes:
                    self.native_excel_mode = False
                    self._start_reviewed_save(native=False)
                else:
                    self._pending_save = None
                    self._background_mode = None
                    self.workflow_panel.show_step(
                        "Save cancelled",
                        "No approved changes were written. Your source workbook and working copy remain unchanged.",
                    )
                    self.cancel_operation_button.show()
                return
            self._finish_reviewed_save(result)
            return
        if payload.get("mode") == "print_prepare":
            self._hide_background_progress()
            self._finish_print_preparation(payload["html"])
            return
        if payload.get("mode") == "pdf_export":
            self._hide_background_progress()
            if payload.get("native_error"):
                pending = self._pending_pdf_export or {}
                if pending.get("strict_layout"):
                    self._pending_pdf_export = None
                    self._background_mode = None
                    self.cancel_operation_button.show()
                    QMessageBox.critical(
                        self, "Exact form export unavailable",
                        "AOF Desk could not export this form with Microsoft Excel's native print engine. "
                        "No approximate PDF was created because it could change the form layout. "
                        "Your generated workbook is saved safely at:\\n" + str(pending.get("source"))
                        + "\\n\\nTechnical detail: " + str(payload["native_error"])
                    )
                    return
                answer = QMessageBox.question(
                    self, "Native Excel export unavailable",
                    "AOF Desk could not use Microsoft Excel's native PDF export.\n\n"
                    + payload["native_error"] + "\n\n"
                    "Do you want to create an APPROXIMATE PDF instead? It may not preserve "
                    "complex objects, exact pagination or pixel-perfect layout.",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if answer == QMessageBox.StandardButton.Yes:
                    self._start_approximate_pdf_export()
                else:
                    self._pending_pdf_export = None
                    self._background_mode = None
                    self.status.setText("PDF export cancelled · reviewed Excel workbook remains safe")
                    self.workflow_panel.show_step(
                        "PDF export cancelled", "No PDF was created. Your reviewed Excel workbook is still safe."
                    )
                    self.cancel_operation_button.show()
                return
            pending = self._pending_pdf_export
            self._pending_pdf_export = None
            self._background_mode = None
            self._workflow_complete(
                "PDF exported", "Selected sheets were exported using Microsoft Excel native print settings."
            )
            self.status.setText("Selected sheets exported using Microsoft Excel print engine")
            self.cancel_operation_button.show()
            QMessageBox.information(
                self, "PDF exported",
                "Saved " + str(len(pending["names"])) + " sheet(s) using Microsoft Excel's native print engine:\n"
                + str(pending["path"]) + "\n\nOriginal worksheet print areas, page setup and pagination were used."
            )
            return
        if payload.get("mode") == "pdf_export_approx":
            pending = self._pending_pdf_export
            if not pending:
                self._background_mode = None
                self._hide_background_progress()
                self.cancel_operation_button.show()
                return
            self._background_mode = "pdf_export_approx_render"
            self.cancel_operation_button.hide()
            try:
                self.progress_controller.start(
                    make_approximate_pdf_render_task(
                        payload["html"], pending["path"], len(pending["names"])
                    )
                )
            except RuntimeError as exc:
                self._background_mode = None
                self._hide_background_progress()
                self.cancel_operation_button.show()
                QMessageBox.information(self, "Operation already running", str(exc))
            return
        if payload.get("mode") == "pdf_export_approx_render":
            self._hide_background_progress()
            pending = self._pending_pdf_export
            self._pending_pdf_export = None
            self._background_mode = None
            self.cancel_operation_button.show()
            self._workflow_complete(
                "Approximate PDF exported",
                "The reconstructed PDF was created. Check its page breaks and layout against Excel before using it for banking submission.",
            )
            self.status.setText("Approximate PDF export completed")
            QMessageBox.warning(
                self, "Approximate PDF exported",
                "Saved an approximate PDF for " + str(len(pending["names"])) + " sheet(s):\\n"
                + str(payload["path"])
                + "\\n\\nThis PDF was reconstructed from workbook cells and is NOT guaranteed "
                "to match Excel's original print layout. For bank submission, use Excel's native PDF export."
            )
            return
        if payload.get("mode") == "preview":
            self._hide_background_progress()
            self._background_mode = None
            self.preview.setHtml(payload["html"])
            self._workflow_complete(
                "Preview ready",
                f"Previewed {payload['count']} selected sheet(s). This is a guide; use native Excel PDF export for the closest print fidelity.",
            )
            self.cancel_operation_button.show()
            return
        result = payload.get("result", {})
        if result.get("cancelled"):
            self._on_background_cancelled()
            return
        self._apply_pdf_extraction_result(result)
        self.progress_bar.setValue(100)
        self.progress_stage.setText("Complete ✓")
        self.progress_eta.setText("")
        self.cancel_operation_button.hide()
        QTimer.singleShot(1500, self._hide_background_progress)

    def _on_background_failed(self, detail):
        mode = getattr(self, "_background_mode", None)
        self._hide_background_progress()
        self.cancel_operation_button.show()
        if mode == "startup_assets":
            self._background_mode = None
            self._workflow_failed(
                "Startup resource check", RuntimeError(detail),
                "Re-extract the official portable/installer package. Native PDF text remains available only if the application itself can start safely.",
            )
            QMessageBox.critical(
                self, "AOF Desk startup check failed",
                "The application could not verify its bundled offline resources. Re-extract the official package.\n\n" + detail,
            )
            self.close()
            return
        if mode in ("workbook_setup", "new_customer"):
            self._background_mode = None
            if mode == "new_customer":
                self.batch_pdf_index = getattr(
                    self, "_pending_new_customer_previous_batch_index", self.batch_pdf_index
                )
            title = "Workbook setup" if mode == "workbook_setup" else "New customer reset"
            self._workflow_failed(
                title, RuntimeError(detail),
                "Check that the original workbook is available and not locked by Excel. "
                "AOF Desk never edits the selected original workbook.",
            )
            QMessageBox.critical(self, title + " failed", detail)
            return
        if mode == "load_corrections":
            self._background_mode = None
            self._workflow_failed(
                "Load verified corrections", RuntimeError(detail),
                "Close the working workbook in Excel and confirm the AOF_Extraction sheet uses the current AOF Desk layout.",
            )
            QMessageBox.critical(
                self, "Could not read corrections",
                explain_error(RuntimeError(detail), "loading verified extraction-sheet corrections"),
            )
            return
        if mode == "print_render":
            self._background_mode = None
            self._workflow_failed(
                "Print selected sheets", RuntimeError(detail),
                "Check that a printer is installed and online. For the closest layout match, export with Microsoft Excel's native PDF engine and print that PDF.",
            )
            QMessageBox.critical(self, "Print error", explain_error(RuntimeError(detail), "printing"))
            return
        if mode == "form_discovery":
            self._background_mode = None
            self._workflow_failed(
                "Find relevant form fields", RuntimeError(detail),
                "Confirm the selected form sheets still exist and the working workbook is accessible. "
                "All Data fields remain available even if dependency scanning fails.",
            )
            QMessageBox.critical(self, "Form field scan error", detail)
            return
        if mode == "candidate_write":
            self._background_mode = None
            self.workflow_panel.attention(
                "Review worksheet not synced",
                "The extracted values remain available in the review table, but the optional AOF_Extraction worksheet could not be refreshed.",
                "Close the workbook in Excel and retry the sync. Data values have not been approved or changed.",
            )
            return
        if mode == "region_anchor_preview":
            self._background_mode = None
            self._workflow_failed(
                "Saved PDF region scan", RuntimeError(detail),
                "Check that the selected PDF is readable and that saved learning rules are intact. Invalid or out-of-page regions are ignored.",
            )
            QMessageBox.warning(
                self, "Saved region scan failed",
                explain_error(RuntimeError(detail), "scanning saved PDF regions"),
            )
            return
        if mode == "manual_region_ocr":
            self._background_mode = None
            self._workflow_failed(
                "Manual PDF field reading", RuntimeError(detail),
                "Select the full value area on a readable page. If OCR still fails, enter the verified English value manually and compare it with the source PDF.",
            )
            QMessageBox.critical(
                self, "PDF selection OCR failed",
                explain_error(RuntimeError(detail), "manual PDF region OCR"),
            )
            return
        if mode in ("backup", "restore"):
            self._background_mode = None
            title = "Create backup" if mode == "backup" else "Restore backup"
            self._workflow_failed(
                title, RuntimeError(detail),
                "Close the workbook in Excel, confirm the backup and destination are accessible, then retry. The original source workbook is not modified.",
            )
            QMessageBox.critical(self, title + " error", explain_error(RuntimeError(detail), title.casefold()))
            return
        if mode == "print_prepare":
            self._background_mode = None
            self._pending_print = None
            self._workflow_failed(
                "Prepare print job", RuntimeError(detail),
                "Confirm the workbook is saved, the selected sheets still exist, and the workbook is not locked.",
            )
            QMessageBox.critical(self, "Print preparation error", explain_error(RuntimeError(detail), "preparing the print job"))
            return
        if mode in ("pdf_export", "pdf_export_approx", "pdf_export_approx_render"):
            self._background_mode = None
            self._pending_pdf_export = None
            self._workflow_failed(
                "PDF export", RuntimeError(detail),
                "Check that the workbook and output folder are accessible, and close any PDF using the same filename before retrying.",
            )
            QMessageBox.critical(self, "PDF export error", explain_error(RuntimeError(detail), "exporting selected sheets"))
            return
        if mode == "preview":
            self._background_mode = None
            self._workflow_failed(
                "Preview forms", RuntimeError(detail),
                "Confirm the workbook is saved, the selected sheets still exist, and Excel is not locking the file.",
            )
            QMessageBox.critical(self, "Preview error", explain_error(RuntimeError(detail), "rendering the workbook preview"))
            return
        if mode == "save":
            self._background_mode = None
            self._workflow_failed(
                "Save workbook", RuntimeError(detail),
                "The output was not committed. Your original workbook and app working copy are retained. Check that the destination is writable and retry.",
            )
            QMessageBox.critical(self, "Save error", explain_error(RuntimeError(detail), "saving the reviewed workbook"))
            return
        self._background_mode = None
        self._workflow_failed(
            "PDF extraction", RuntimeError(detail),
            "Check the PDF, the Data sheet field layout, and the bundled Urdu OCR assets. "
            "No customer values are written until you approve them.",
        )
        QMessageBox.critical(self, "Extraction error", detail)


    def _on_background_cancelled(self):
        mode = getattr(self, "_background_mode", None)
        self._hide_background_progress()
        self.cancel_operation_button.show()
        if mode in ("workbook_setup", "new_customer"):
            self._background_mode = None
            if mode == "new_customer":
                self.batch_pdf_index = getattr(
                    self, "_pending_new_customer_previous_batch_index", self.batch_pdf_index
                )
            title = "Workbook setup" if mode == "workbook_setup" else "New customer reset"
            self.status.setText(title + " cancelled · previous files preserved")
            self.workflow_panel.show_step(
                title + " cancelled",
                "The operation stopped at a safe boundary. The original workbook and previous working session remain available.",
            )
            return
        if mode in ("form_discovery", "load_corrections"):
            self._background_mode = None
            label = "Form dependency scan" if mode == "form_discovery" else "Correction-sheet read"
            self.status.setText(label + " cancelled")
            self.workflow_panel.show_step(
                label + " cancelled",
                "The current review values remain unchanged. No Data fields were excluded or modified.",
            )
            return
        if mode == "candidate_write":
            self._background_mode = None
            self.status.setText(
                "Review worksheet sync cancelled · candidate values remain in the review table"
            )
            return
        if mode == "region_anchor_preview":
            self._background_mode = None
            self.status.setText("Saved region scan cancelled · no learning rules changed")
            self.workflow_panel.show_step(
                "Saved region scan cancelled",
                "No saved region was applied and no learning rule or workbook value was changed.",
            )
            return
        if mode == "manual_region_ocr":
            self._background_mode = None
            self.status.setText("Manual PDF reading cancelled · review value unchanged")
            self.workflow_panel.show_step(
                "PDF reading cancelled",
                "The selected field was not changed. Select the region again or enter a verified value manually.",
            )
            return
        if mode in ("backup", "restore"):
            self._background_mode = None
            title = "Backup" if mode == "backup" else "Restore"
            self.status.setText(title + " cancelled")
            self.workflow_panel.show_step(
                title + " cancelled",
                "The file operation stopped before its next safe work boundary.",
            )
            return
        if mode == "print_prepare":
            self._background_mode = None
            self._pending_print = None
            self.status.setText("Print preparation cancelled · workbook unchanged")
            self.workflow_panel.show_step(
                "Print preparation cancelled", "No workbook data was changed."
            )
            return
        if mode in ("pdf_export", "pdf_export_approx", "pdf_export_approx_render"):
            self._background_mode = None
            self._pending_pdf_export = None
            self.status.setText("PDF export cancelled · workbook unchanged")
            self.workflow_panel.show_step(
                "PDF export cancelled", "No PDF was created; the reviewed workbook remains unchanged."
            )
            return
        if mode == "preview":
            self._background_mode = None
            self.status.setText("Preview cancelled")
            self.workflow_panel.show_step("Preview cancelled", "No workbook data was changed.")
            return
        if mode == "save":
            self._background_mode = None
            self._pending_save = None
            self.status.setText("Save cancelled before writing · source workbook unchanged")
            self.workflow_panel.show_step(
                "Save cancelled",
                "The save did not start. Your source workbook and working copy remain unchanged.",
            )
            return
        self._background_mode = None
        self.status.setText("Extraction cancelled · no customer values were approved")
        self.workflow_panel.show_step(
            "Extraction cancelled",
            "The background operation stopped at its next safe work boundary.",
        )


    def export_candidate_data(self, format_name):
        if not self.candidates:
            QMessageBox.information(self, "No extraction", "Run AOF extraction before exporting.")
            return
        extension = "CSV (*.csv)" if format_name == "csv" else "JSON (*.json)"
        path, _ = QFileDialog.getSaveFileName(self, f"Export extracted fields as {format_name.upper()}",
                                              f"AOF-extraction.{format_name}", extension)
        if not path:
            return
        try:
            export_candidates(path, self.candidates, format_name=format_name)
            QMessageBox.information(self, "Export complete", f"Saved {len(self.candidates)} review rows to:\\n{path}")
        except Exception as exc:
            QMessageBox.critical(self, "Export failed", explain_error(exc, "exporting extracted fields"))

    def export_reconciliation(self):
        if not self.candidates:
            QMessageBox.information(self, "No extraction", "Run AOF extraction first")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save reconciliation report",
                                              "AOF-reconciliation.pdf", "PDF (*.pdf)")
        if not path:
            return
        try:
            analysis = analyze_aof_candidates(self.candidates, self.schema)
            write_reconciliation_report(path, analysis, self.pdf_path.name if self.pdf_path else "AOF PDF")
            QMessageBox.information(self, "Report created",
                f"Flagged: {analysis['flagged_count']} · Missing required: {len(analysis['missing_required'])} · Duplicates: {len(analysis['duplicate_fields'])}\\n{path}")
        except Exception as exc:
            QMessageBox.critical(self, "Report failed", explain_error(exc, "creating reconciliation report"))

    def _approved_batch_candidates(self):
        """Return only candidates explicitly marked Update and passing save-time checks."""
        approved = []
        for row, candidate in enumerate(self.candidates):
            if row >= self.candidate_table.rowCount() or self._row_decision(row).casefold() != "update":
                continue
            manual_verified = bool(candidate.get("manual_verified"))
            if (candidate.get("review_only") or candidate.get("not_applicable")
                    or candidate.get("ambiguous") or candidate.get("recovery_conflict") and not manual_verified
                    or candidate.get("applicability_hint") and not manual_verified):
                continue
            if ((candidate.get("validation_error") or candidate.get("not_found")
                    or candidate.get("urdu_disagreement") or candidate.get("pairing_warning"))
                    and not manual_verified):
                continue
            value_item = self.candidate_table.item(row, 1)
            value = value_item.text().strip() if value_item else str(candidate.get("value") or "").strip()
            if not value or (candidate.get("suspicious_value") and is_suspicious_value(value)):
                continue
            if confidence_requires_review(candidate.get("source"), candidate.get("confidence"),
                    candidate.get("low_confidence_words", 0)) and not manual_verified:
                continue
            threshold = candidate.get("confidence_threshold")
            if threshold is not None:
                try:
                    if float(candidate.get("confidence")) < float(threshold) and not manual_verified:
                        continue
                except (TypeError, ValueError):
                    if not manual_verified:
                        continue
            validation = validate_candidate_value(candidate.get("field", ""), value, candidate.get("value_type"))
            if not validation["valid"] or contains_urdu(value):
                continue
            approved.append({
                **candidate,
                "value": normalize_candidate_value(validation["normalized"], candidate.get("value_type", "Text")),
                "_operator_approved": True,
            })
        return approved

    def append_batch_record(self):
        if not self.candidates or not self.pdf_path:
            QMessageBox.information(self, "No extraction", "Run extraction before appending")
            return
        workbook = self.output_workbook_path or self.active_workbook_path()
        if not workbook:
            QMessageBox.information(self, "Workbook unavailable", "Open a working workbook first")
            return
        default = str(Path(workbook).with_name("AOF-Batch-Register.xlsx"))
        target, _ = QFileDialog.getSaveFileName(self, "Choose separate AOF batch register",
                                                default, "Excel workbook (*.xlsx)")
        if not target:
            return
        if Path(target).resolve() == Path(workbook).resolve():
            QMessageBox.warning(self, "Choose a separate file",
                "The batch register must be separate so the original AOF form workbook and its layout remain untouched.")
            return
        try:
            approved = self._approved_batch_candidates()
            if not approved:
                QMessageBox.information(self, "Nothing approved", "Set verified field rows to Update before appending.")
                return
            append_batch_register(target, approved, self.pdf_path)
            QMessageBox.information(self, "Record appended", f"Appended {len(approved)} approved field(s) to the separate AOF_Batch_Register workbook.")
        except Exception as exc:
            QMessageBox.critical(self, "Append failed", explain_error(exc, "appending batch register"))

    def export_learning_audit_csv(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export learning audit and provenance",
                                              "AOF-learning-audit.csv", "CSV (*.csv)")
        if not path:
            return
        try:
            export_learning_audit(path, self.learning.audit, self.candidates)
            QMessageBox.information(self, "Audit exported",
                "Learning audit and field provenance exported without PDF contents or extracted customer values.")
        except Exception as exc:
            QMessageBox.critical(self, "Audit export failed", explain_error(exc, "exporting audit"))

    def set_field_auto_accept_threshold(self):
        from PySide6.QtWidgets import QInputDialog
        row = self.candidate_table.currentRow()
        if row < 0 or row >= len(self.candidates):
            QMessageBox.information(self, "Select a field", "Select one review row first")
            return
        field = str(self.candidates[row].get("field") or "").strip()
        key = "auto_accept/" + field.casefold()
        current = float(self.settings.value(key, 100.0))
        value, accepted = QInputDialog.getDouble(self, "Native-text confidence threshold",
            f"Minimum confidence for {field} (100 disables):", current, 0, 100, 1)
        if accepted:
            self.settings.setValue(key, value)
            QMessageBox.information(self, "Threshold saved",
                f"{field}: {value:.0f}%. OCR values remain review-only and saving is always separate.")

    def apply_confidence_auto_accept(self):
        applied = 0
        for row, candidate in enumerate(self.candidates):
            field = str(candidate.get("field") or "").strip()
            threshold = float(self.settings.value("auto_accept/" + field.casefold(), 100.0))
            if threshold < 100 and auto_accept_eligible(candidate, threshold):
                self._set_row_decision(row, "Update")
                applied += 1
        QMessageBox.information(self, "Confidence review",
            f"Marked {applied} eligible native-text values as Update. Nothing was written; review and save separately.")

    def approve_current_aof_revision(self):
        """Confirm the currently detected AOF layout after operator review."""
        structure = getattr(self, "aof_structure", {}) or {}
        fingerprint = str(structure.get("form_fingerprint") or "")
        revision = structure.get("revision_match") or {}
        if not fingerprint:
            QMessageBox.information(self, "No AOF revision", "Run AOF extraction before confirming a form revision.")
            return
        labels = structure.get("detected_labels") or []
        preview = ", ".join(labels[:18])
        if len(labels) > 18:
            preview += f", and {len(labels) - 18} more"
        answer = QMessageBox.question(
            self, "Confirm AOF revision",
            "Confirm that you reviewed this AOF layout and its detected labels?\n\n"
            + str(revision.get("revision_id") or fingerprint[:12]) + "\n\nDetected labels: " + preview,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        if approve_aof_revision(fingerprint, "operator"):
            structure["revision_learning_required"] = False
            structure["revision_match"] = {**revision, "status": "approved", "known": True}
            self.aof_structure = structure
            self.pdf_summary.setText(self.pdf_summary.text() + "\n\nAOF revision confirmed. Rerun extraction to use revision-scoped learning rules.")
            QMessageBox.information(self, "Revision confirmed", "This AOF fingerprint is now approved in the portable local learning store.")
        else:
            QMessageBox.warning(self, "Revision not saved", "The local revision record could not be updated.")
    def filter_candidates_by_section(self, selected):
        """Filter review rows by the section inferred from the source PDF page."""
        self.filter_review_candidates()

    def filter_review_candidates(self, *_):
        """Keep required Excel destinations prominent and make extra PDF detections opt-in."""
        if not hasattr(self, "candidate_table"):
            return
        query = (
            self.candidate_search_input.text().strip().casefold()
            if hasattr(self, "candidate_search_input") else ""
        )
        view = (
            self.candidate_view_combo.currentText()
            if hasattr(self, "candidate_view_combo") else "Required Excel fields"
        )
        section = self.section_filter.currentText() if hasattr(self, "section_filter") else "All sections"
        group = self.group_filter.currentText() if hasattr(self, "group_filter") else "All groups"
        selected_label_keys = None
        if hasattr(self, "pdf_label_list") and self.pdf_label_list.count():
            selected_label_keys = {
                str(self.pdf_label_list.item(index).data(Qt.ItemDataRole.UserRole) or "")
                for index in range(self.pdf_label_list.count())
                if self.pdf_label_list.item(index).checkState() == Qt.CheckState.Checked
            }
        for row, candidate in enumerate(getattr(self, "candidates", [])):
            extra = bool(candidate.get("review_only"))
            ignored = bool(candidate.get("ignored_by_operator"))
            if view == "Ignored detections":
                visible = extra and ignored
            elif view == "Extra PDF detections":
                visible = extra and not ignored
            elif view == "All fields":
                visible = not ignored
            else:
                visible = not extra and not ignored
                if view == "Fields used by selected forms":
                    visible = visible and bool(candidate.get("selected_form_relevant"))
                if view in ("Updated values", "Same values", "Not found", "Needs correction"):
                    visible = visible and candidate.get("review_status") == {
                        "Updated values": "Updated", "Same values": "Same",
                        "Not found": "Not found", "Needs correction": "Needs correction",
                    }[view]
                if view == "Needs attention":
                    confidence = candidate.get("confidence")
                    threshold = candidate.get("confidence_threshold")
                    visible = visible and bool(
                        candidate.get("not_found") or candidate.get("ambiguous")
                        or candidate.get("validation_error") or candidate.get("recovery_conflict")
                        or candidate.get("urdu_disagreement") or candidate.get("suspicious_value")
                        or (confidence is not None and threshold is not None and confidence < threshold)
                    )
            if selected_label_keys is not None:
                candidate_label = str(candidate.get("source_label") or candidate.get("source_urdu_label") or "").strip()
                candidate_label_key = " ".join(candidate_label.casefold().split())
                if candidate_label_key:
                    visible = visible and candidate_label_key in selected_label_keys
            if section != "All sections":
                visible = visible and str(candidate.get("section") or "Unassigned") == section
            if group != "All groups":
                visible = visible and str(candidate.get("display_group") or "Other details") == group
            if query:
                searchable = " ".join(str(candidate.get(key) or "") for key in (
                    "field", "value", "source_label", "source_urdu_label",
                    "target_cell", "target_sheet", "section",
                )).casefold()
                visible = visible and query in searchable
            self.candidate_table.setRowHidden(row, not visible)
    def select_changed_values_for_update(self):
        """Preselect only changed, validated and confidently extracted Data values."""
        selected = 0
        for row, candidate in enumerate(self.candidates):
            eligible = (
                candidate.get("review_status") == "Updated"
                and not candidate.get("review_only")
                and not candidate.get("not_found")
                and not candidate.get("ambiguous")
                and not candidate.get("validation_error")
                and not candidate.get("recovery_conflict")
                and not candidate.get("urdu_disagreement")
                and not candidate.get("suspicious_value")
            )
            self._set_row_decision(row, "Update" if eligible else "Keep")
            selected += int(eligible)
        self.status.setText(
            f"Selected {selected} changed, eligible value(s). Same, missing, extra and correction-needed rows remain unchanged."
        )
        self.filter_review_candidates()

    def set_pdf_label_checks(self, checked):
        """Select or clear all detected PDF labels used to filter review rows."""
        if not hasattr(self, "pdf_label_list"):
            return
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        self.pdf_label_list.blockSignals(True)
        for index in range(self.pdf_label_list.count()):
            self.pdf_label_list.item(index).setCheckState(state)
        self.pdf_label_list.blockSignals(False)
        self.filter_review_candidates()

    def ignore_selected_extra_detections(self):
        """Hide selected unmapped PDF detections without deleting source evidence."""
        rows = sorted({index.row() for index in self.candidate_table.selectionModel().selectedRows()})
        changed = 0
        for row in rows:
            if 0 <= row < len(self.candidates) and self.candidates[row].get("review_only"):
                self.candidates[row]["ignored_by_operator"] = True
                changed += 1
        self.candidate_view_combo.setCurrentText("Extra PDF detections")
        self.filter_review_candidates()
        self.status.setText(
            f"Ignored {changed} extra PDF detection(s). They cannot update Excel and can be restored."
        )

    def restore_ignored_extra_detections(self):
        """Restore every extra PDF detection hidden by the operator."""
        changed = 0
        for candidate in self.candidates:
            if candidate.get("review_only") and candidate.pop("ignored_by_operator", False):
                changed += 1
        self.candidate_view_combo.setCurrentText("Extra PDF detections")
        self.filter_review_candidates()
        self.status.setText(f"Restored {changed} ignored PDF detection(s).")

    def show_extracted_document_text(self):
        """Show complete page text independently of workbook field mapping."""
        from PySide6.QtWidgets import QTextBrowser

        pages = getattr(self, "pages", []) or []
        blocks = getattr(self, "document_content_blocks", []) or []
        if not pages and not blocks:
            QMessageBox.information(
                self, "PDF text not available",
                "Run PDF extraction first. The full-text view is populated from every processed page.",
            )
            return

        by_page = {}
        for block in blocks:
            try:
                page_number = int(block.get("page") or 0)
            except (TypeError, ValueError):
                continue
            if page_number > 0 and str(block.get("text") or "").strip():
                by_page.setdefault(page_number, []).append(block)

        page_sections = []
        for index, page in enumerate(pages, start=1):
            page_number = int(getattr(page, "page_number", index) or index)
            page_blocks = sorted(
                by_page.get(page_number, []),
                key=lambda item: (
                    float((item.get("bbox") or (0, 0, 0, 0))[1]),
                    float((item.get("bbox") or (0, 0, 0, 0))[0]),
                ),
            )
            page_text = "\\n".join(
                str(item.get("text") or "").strip() for item in page_blocks
            ).strip() or str(getattr(page, "text", "") or "").strip()
            if any(item.get("source") == "full_page_ocr" for item in page_blocks):
                source = "OCR text · verify against the page"
            elif any(item.get("source") == "urdu_crop_ocr" for item in page_blocks):
                source = "Embedded PDF text + Urdu OCR labels · verify"
            else:
                source = "Embedded PDF text"
            page_sections.append(f"===== PAGE {page_number} · {source} =====\\n{page_text}")

        dialog = QDialog(self)
        dialog.setWindowTitle("Full extracted PDF text")
        dialog.resize(960, 720)
        layout = QVBoxLayout(dialog)
        browser = QTextBrowser(dialog)
        browser.setOpenExternalLinks(False)
        browser.setPlainText("\\n\\n".join(page_sections))
        layout.addWidget(browser, 1)
        actions = QHBoxLayout()
        export_button = QPushButton("Export text…", dialog)
        def export_text():
            target, _selected = QFileDialog.getSaveFileName(
                dialog, "Export extracted PDF text", "extracted_document.txt",
                "Text files (*.txt);;All files (*)",
            )
            if not target:
                return
            try:
                Path(target).write_text(browser.toPlainText(), encoding="utf-8")
            except OSError as exc:
                QMessageBox.warning(
                    dialog, "Text export failed",
                    explain_error(exc, "Saving extracted PDF text"),
                )
        export_button.clicked.connect(export_text)
        copy_button = QPushButton("Copy all text", dialog)
        copy_button.clicked.connect(
            lambda: QApplication.clipboard().setText(browser.toPlainText())
        )
        close_button = QPushButton("Close", dialog)
        close_button.clicked.connect(dialog.accept)
        actions.addWidget(export_button)
        actions.addWidget(copy_button)
        actions.addStretch()
        actions.addWidget(close_button)
        layout.addLayout(actions)
        dialog.exec()

    @_batch_candidate_table_updates
    def _apply_pdf_extraction_result(self, result):
        self.pages = result["pages"]
        self.document_content_blocks = result.get("content_blocks", [])
        self.schema = result["schema"]
        self.candidates = result["candidates"]
        from aofdesk.services.field_semantics import review_group_for_field
        for candidate in self.candidates:
            candidate["display_group"] = review_group_for_field(
                candidate.get("field", ""), candidate.get("source_label", "")
            )
        if hasattr(self, "pdf_label_list"):
            self.pdf_label_list.blockSignals(True)
            self.pdf_label_list.clear()
            seen_labels = set()
            for candidate in self.candidates:
                label = str(candidate.get("source_label") or candidate.get("source_urdu_label") or "").strip()
                key = " ".join(label.casefold().split())
                if not label or key in seen_labels:
                    continue
                seen_labels.add(key)
                from PySide6.QtWidgets import QListWidgetItem
                label_item = QListWidgetItem(label)
                label_item.setData(Qt.ItemDataRole.UserRole, key)
                label_item.setFlags(label_item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                label_item.setCheckState(Qt.CheckState.Checked)
                self.pdf_label_list.addItem(label_item)
            self.pdf_label_list.blockSignals(False)
        self.aof_structure = (result.get("diagnostics") or {}).get("aof_structure") or {}
        if hasattr(self, "section_filter"):
            self.section_filter.blockSignals(True)
            self.section_filter.clear()
            self.section_filter.addItem("All sections")
            for section in sorted({str(item.get("section") or "Unassigned") for item in self.candidates}):
                self.section_filter.addItem(section)
            self.section_filter.setCurrentIndex(0)
            self.section_filter.blockSignals(False)
        if hasattr(self, "group_filter"):
            self.group_filter.blockSignals(True)
            self.group_filter.clear()
            self.group_filter.addItem("All groups")
            for group in sorted({str(item.get("display_group") or "Other details") for item in self.candidates}):
                self.group_filter.addItem(group)
            self.group_filter.setCurrentIndex(0)
            self.group_filter.blockSignals(False)
        quality = analyze_aof_candidates(self.candidates, self.schema)
        duplicate_by_field = {item["field"]: item for item in quality.get("duplicate_fields", [])}
        for candidate in self.candidates:
            duplicate = duplicate_by_field.get(str(candidate.get("field") or "").casefold().strip())
            if duplicate:
                detail = (f"{duplicate['type'].title()} across PDF pages "
                          f"{', '.join(duplicate['pages'])}. Verify the correct value.")
                candidate["duplicate_warning"] = detail
                candidate["validation_error"] = "; ".join(
                    part for part in (str(candidate.get("validation_error") or ""), detail) if part
                )
                candidate["needs_review"] = True
        identity_candidates = [
            item for item in self.candidates
            if not confidence_requires_review(
                item.get("source"), item.get("confidence"),
                item.get("low_confidence_words", 0),
            )
            and not item.get("ambiguous")
            and not item.get("not_found")
            and not item.get("review_only")
            and item.get("confidence") is not None
            # Identity comparison is a safety gate, not an approval to write.
            # Include high-quality native-text identifiers even when their
            # stricter save threshold (e.g. account/CNIC 98%) requires review.
            and item.get("confidence", 0) >= 90
        ]
        incoming_identity = candidates_to_identity(identity_candidates)
        # Repeated identity fields can occur across pages. Identical readings
        # are harmless, but conflicting high-confidence readings must block
        # the session even when there is no previous customer baseline.
        candidate_identity_conflicts = identity_conflicts_from_candidates(
            identity_candidates
        )
        strong_keys = ("account_number", "cif", "cnic")
        # Compare the incoming PDF with identity values already populated in
        # the workbook's Data sheet. A reusable workbook may still contain a
        # previous customer's data; never silently replace it with a mismatch.
        master_identity = candidates_to_identity([
            {
                **item,
                "value": item.get("existing_excel_value"),
                "not_found": False,
                "ambiguous": False,
            }
            for item in self.candidates
            if not item.get("review_only")
        ])
        self.identity_baseline_reconciliation = compare_identity_sources(
            master_identity, incoming_identity, self.customer_identity_baseline
        )
        if (
            not self.identity_baseline_reconciliation
            or not self.identity_baseline_reconciliation.get("blocked")
        ) and not candidate_identity_conflicts and any(
            incoming_identity.get(key) for key in strong_keys
        ):
            self.customer_identity_baseline = incoming_identity

        self.identity_candidate_conflicts = candidate_identity_conflicts
        self.identity_reconciliation = self.identity_baseline_reconciliation
        if candidate_identity_conflicts:
            self._refresh_identity_reconciliation()
        self.applicant_review = review_applicant_structure(
            [item for item in self.candidates if not item.get("review_only")],
            self.current_form_scope()
        )
        # Compare every extracted value with its existing Data destination.
        # Safe differences are preselected for update; risky rows remain Keep.
        from aofdesk.services.review_status import classify_candidate
        for candidate in self.candidates:
            status, explanation = classify_candidate(
                candidate, candidate.get("existing_excel_value")
            )
            if (self.identity_reconciliation and self.identity_reconciliation.get("blocked")) or self.applicant_review.get("blocked"):
                status = "Needs correction"
                explanation = "Resolve the customer identity or applicant-structure warning before updating any values"
            candidate["review_status"] = status
            candidate["review_status_detail"] = explanation
            candidate["proposed_decision"] = "Update" if status == "Updated" else "Keep"
        # Put missing/weak and conflicting OCR candidates at the top of the review queue.
        self.candidates.sort(
            key=lambda item: (
                bool(item.get("review_only")),
                not bool(item.get("urdu_disagreement")),
                item.get("confidence") is not None,
                float(item.get("confidence") or 0),
            )
        )
        self._loading_candidates = True
        self.candidate_table.setUpdatesEnabled(False)
        self.candidate_table.setSortingEnabled(False)
        self.candidate_table.verticalHeader().setDefaultSectionSize(32)
        try:
            self.candidate_table.setRowCount(len(self.candidates))
            for row, item in enumerate(self.candidates):
                mapping = (
                    "Identity mismatch" if self.identity_reconciliation
                    and self.identity_reconciliation.get("blocked") else
                    "Review only · no Data destination" if item.get("review_only") else
                    "Not applicable" if item.get("not_applicable") else
                    "Possible N/A · verify" if item.get("applicability_hint") else
                    "Not found" if item.get("not_found") else
                    "Ambiguous label" if item.get("ambiguous") else
                    "Evidence conflict" if item.get("recovery_conflict") else
                    "Urdu OCR disagreement" if item.get("urdu_disagreement") else
                    "Rejected match: " + str(item.get("validation_error")) if item.get("validation_error") else
                    "Verify row pairing" if item.get("pairing_warning") else "Review"
                )
                if (
                    mapping == "Review"
                    and item.get("confidence") is not None
                    and item.get("confidence_threshold") is not None
                    and item["confidence"] < item["confidence_threshold"]
                ):
                    mapping = (
                        f"Low confidence · {item['confidence']:.0f}% / "
                        f"{item['confidence_threshold']:.0f}% threshold"
                    )
                target_display = (
                    item.get("target_sheet", "Data") + "!" + item.get("target_cell", "")
                    if item.get("target_cell") else ""
                )
                source_label = item.get("source_label", "")
                urdu_label = item.get("source_urdu_label", "")
                if urdu_label:
                    source_label = f"{source_label} · {urdu_label}"
                if item.get("urdu_disagreement"):
                    alternatives = " / ".join(item.get("urdu_alternates") or [])
                    source_label = f"{source_label} · OCR alternate: {alternatives}"
                confidence_parts = []
                if item.get("confidence") is not None:
                    status = str(item.get("confidence_calibration_status") or "uncalibrated")
                    confidence_parts.append(f"Overall {item['confidence']:.0f}% · {status}")
                if item.get("english_confidence") is not None:
                    confidence_parts.append(f"Text {item['english_confidence'] * 100:.0f}%")
                if item.get("pairing_confidence") is not None:
                    confidence_parts.append(f"Pair {item['pairing_confidence'] * 100:.0f}%")
                if item.get("urdu_confidence") is not None:
                    confidence_parts.append(f"Urdu raw {item['urdu_confidence']:.0f}%")
                urdu_calibration_status = str(item.get("urdu_calibration_status") or "")
                if urdu_calibration_status in ("calibrated", "calibrated_extrapolated") and item.get("urdu_calibrated_confidence") is not None:
                    confidence_parts.append(
                        f"Urdu calibrated {item['urdu_calibrated_confidence']:.0f}%"
                    )
                elif urdu_calibration_status:
                    confidence_parts.append(f"Urdu calibration {urdu_calibration_status}")
                confidence_display = " · ".join(confidence_parts) or "Not scored"
                provenance = (
                    f"Label: {item.get('source_english', 'unknown')} · "
                    f"Value: {item.get('source_value', 'unknown')} · "
                    f"Urdu: {item.get('source_urdu', 'none')}"
                )
                def format_bbox(bbox):
                    if not bbox or len(bbox) != 4:
                        return "—"
                    return ", ".join(f"{float(value):.1f}" for value in bbox)
                label_bbox = item.get("source_label_bbox")
                value_bbox = item.get("source_value_bbox")
                row_bbox = item.get("source_bbox")
                bbox_display = (
                    f"Label [{format_bbox(label_bbox)}] · "
                    f"Value [{format_bbox(value_bbox)}]"
                    if label_bbox or value_bbox else f"Row [{format_bbox(row_bbox)}]"
                )
                status_display = str(item.get("review_status") or "Needs correction")
                values = [
                    item["field"], item["value"], str(item["page"]), provenance,
                    confidence_display, target_display, mapping, source_label, bbox_display,
                ]
                for col, value in enumerate(values):
                    table_item = QTableWidgetItem(str(value))
                    if col not in (1, 7):
                        table_item.setFlags(
                            table_item.flags() & ~Qt.ItemFlag.ItemIsEditable
                        )
                    if col == 8:
                        table_item.setToolTip(
                            f"Page {item.get('page', '—')} source geometry: {bbox_display}. "
                            f"Row bounds: {format_bbox(row_bbox)}. "
                            f"Label source: {item.get('source_english', 'unknown')}; "
                            f"value source: {item.get('source_value', 'unknown')}; "
                            f"Urdu source: {item.get('source_urdu', 'none')}. "
                            f"Pairing warning: {item.get('pairing_warning') or 'None'}. "
                            f"Applicability evidence: {item.get('applicability_evidence') or 'None'}. "
                            f"Recovery alternatives: {item.get('recovery_alternates') or []}. "
                            f"OCR diagnostics: {item.get('urdu_ocr_diagnostics') or {}}"
                        )
                        table_item.setFlags(
                            table_item.flags() & ~Qt.ItemFlag.ItemIsEditable
                        )
                    self.candidate_table.setItem(row, col, table_item)
                group_item = QTableWidgetItem(str(item.get("display_group") or "Other details"))
                group_item.setToolTip("PDF section: " + str(item.get("section") or "Unassigned"))
                group_item.setFlags(group_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.candidate_table.setItem(row, 10, group_item)
                holder_display = f"Holder {item.get('holder_index', 1)} · {item.get('occurrence_role', '—')}"
                self.candidate_table.setItem(row, 11, QTableWidgetItem(holder_display))
                status_item = QTableWidgetItem(status_display)
                status_item.setToolTip(str(item.get("review_status_detail") or ""))
                status_item.setFlags(status_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.candidate_table.setItem(row, 12, status_item)
                status_colors = {
                    "Updated": QColor("#e2f3e8"), "Same": QColor("#edf1f6"),
                    "Not found": QColor("#fff2d9"), "Needs correction": QColor("#fbe7e7"),
                    "Extra field": QColor("#eee9f8"),
                }
                for column in range(self.candidate_table.columnCount()):
                    cell = self.candidate_table.item(row, column)
                    if cell is not None:
                        cell.setBackground(status_colors.get(status_display, QColor("#ffffff")))
                self._install_decision_buttons(row, item.get("proposed_decision", "Keep"))
        finally:
            self._loading_candidates = False
            self.candidate_table.setUpdatesEnabled(True)
            self.candidate_table.viewport().update()
        self._reset_review_history()
        self.filter_review_candidates()
        total_words = sum(page.word_count for page in self.pages)
        data_candidates = [item for item in self.candidates if not item.get("review_only")]
        found = sum(
            1 for item in data_candidates
            if not item.get("not_found") and not item.get("ambiguous")
            and not item.get("validation_error")
        )
        review_only_count = sum(1 for item in self.candidates if item.get("review_only"))
        status_counts = {
            name: sum(1 for item in self.candidates if item.get("review_status") == name)
            for name in ("Updated", "Same", "Not found", "Needs correction", "Extra field")
        }
        summary = (
            "COMPARISON — " + " · ".join(
                f"{name}: {count}" for name, count in status_counts.items()
            ) + "\n\n"
        ) + (
            f"{len(self.pages)} pages · {total_words} PDF words indexed · "
            f"{len(result['fields'])} paired PDF fields · {found} matched / "
            f"{len(self.schema)} Data fields searched · {review_only_count} extra PDF fields shown read-only. "
            "Native text is preferred; OCR supplements scanned or weak-text pages and Urdu label regions. "
            "Review every proposed value against its page, provenance and source coordinates. "
            "Use View full PDF text to inspect or export the complete extracted page content."
        )
        unrequested = result.get("diagnostics", {}).get("unrequested_pdf_fields", [])
        if unrequested:
            labels = "; ".join(
                f"{item['label']} (page {item['page']})" for item in unrequested[:12]
            )
            summary += (
                "\n\nFOUND BUT NOT IN DATA SCHEMA — " + labels
                + ". Add a Data destination if these fields should be extracted."
            )
        if self.identity_reconciliation and self.identity_reconciliation.get("blocked"):
            summary += "\n\nIDENTITY MISMATCH — " + self.identity_reconciliation.get(
                "reason", "Customer identity could not be reconciled."
            )
        if self.applicant_review.get("issues"):
            summary += "\n\nAPPLICANT STRUCTURE NEEDS ATTENTION — " + " ".join(
                self.applicant_review["issues"]
            )
        self.pdf_summary.setText(summary)
        self.status.setText("PDF extraction complete · review values before updating Data")
        self._workflow_complete(
            "PDF extraction ready",
            f"Prepared {len(data_candidates)} writable Data rows and {review_only_count} read-only PDF field detections. No read-only field can update Data.",
        )


    def _refresh_identity_reconciliation(self):
        """Combine batch identity checks with current within-PDF evidence conflicts."""
        self.identity_reconciliation = combine_identity_reconciliation(
            self.identity_baseline_reconciliation,
            self.identity_candidate_conflicts,
        )

    def save_reviewed_workbook(self):
        # Re-evaluate intra-PDF identity conflicts after operator edits. This
        # lets a corrected review row clear the safety hold without requiring
        # a fresh extraction, while preserving any separate batch identity
        # mismatch against the active customer baseline.
        current_identity_candidates = [
            item for item in self.candidates
            if not item.get("ambiguous")
            and not item.get("not_found")
            and (
                item.get("manual_verified")
                or (
                    item.get("confidence") is not None
                    and item.get("confidence", 0) >= 90
                    and not confidence_requires_review(
                        item.get("source"), item.get("confidence"),
                        item.get("low_confidence_words", 0),
                    )
                )
            )
        ]
        current_incoming_identity = candidates_to_identity(
            current_identity_candidates
        )
        current_master_identity = candidates_to_identity([
            {
                **item,
                "value": item.get("existing_excel_value"),
                "not_found": False,
                "ambiguous": False,
            }
            for item in self.candidates
            if not item.get("review_only")
        ])
        self.identity_baseline_reconciliation = compare_identity_sources(
            current_master_identity,
            current_incoming_identity,
            self.customer_identity_baseline,
        )
        self.identity_candidate_conflicts = identity_conflicts_from_candidates(
            current_identity_candidates
        )
        self._refresh_identity_reconciliation()
        if not self.workbook_path or not self.candidates:
            QMessageBox.information(self, "Missing files", "Select a workbook and extract PDF candidates first.")
            return
        if self.applicant_review.get("blocked"):
            QMessageBox.critical(
                self, "Applicant structure incomplete",
                "Saving is blocked because the selected joint/minor account template does not have "
                "separate required applicant fields. " + " ".join(self.applicant_review.get("issues", []))
            )
            return
        if self.identity_reconciliation and self.identity_reconciliation.get("blocked"):
            QMessageBox.critical(
                self, "Customer identity mismatch",
                self.identity_reconciliation.get("reason", "The incoming PDF does not match the active customer session.")
                + "\n\nNo values can be saved. Use New customer to start from a clean working copy."
            )
            return
        updates = []
        approved_values = {}
        approved_batch_candidates = []
        for row, candidate in enumerate(self.candidates):
            decision = self._row_decision(row).casefold()
            if decision == "keep":
                continue
            if decision == "update" and candidate.get("not_applicable"):
                QMessageBox.warning(
                    self, "Field not applicable",
                    f"{candidate['field']} is conditional and does not apply to the detected customer type. "
                    "Keep it unchanged; do not copy employer details into business-only fields."
                )
                return
            if decision == "update" and candidate.get("applicability_hint") and not candidate.get("manual_verified"):
                QMessageBox.warning(
                    self, "Confirm conditional field",
                    f"{candidate['field']} may not apply to this customer type. Verify its applicability in the PDF before Update."
                )
                return
            if decision == "update" and candidate.get("recovery_conflict") and not candidate.get("manual_verified"):
                QMessageBox.warning(
                    self, "Conflicting extraction evidence",
                    f"{candidate['field']} has conflicting extraction readings. Compare the alternatives with the PDF and manually verify the value before Update."
                )
                return
            if decision == "update" and candidate.get("pairing_warning") and not candidate.get("manual_verified"):
                QMessageBox.warning(
                    self, "Field pairing needs verification",
                    f"{candidate['field']} has uncertain label/value pairing. Verify the PDF region and manually correct the candidate before Update."
                )
                return
            if decision == "update" and candidate.get("ambiguous"):
                QMessageBox.warning(
                    self, "Ambiguous label mapping",
                    f"{candidate['field']} shares a PDF label with another field. Keep it for now, then teach a form-specific label or target mapping before updating.")
                return
            if decision == "update" and candidate.get("validation_error") and not candidate.get("manual_verified"):
                QMessageBox.warning(
                    self, "Unsafe field match",
                    f"{candidate['field']}: {candidate['validation_error']} "
                    "The value was deliberately left blank. Verify the correct PDF region and enter the value manually before updating."
                )
                return
            target_cell = candidate.get("target_cell")
            if candidate.get("review_only"):
                QMessageBox.warning(
                    self, "Detected field has no Data destination",
                    f"{candidate['field']} was found in the PDF, but the selected workbook has no Data-sheet destination for it. "
                    "It is shown for reference only and cannot be written until you add a Data field and connect the relevant form cells."
                )
                return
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
            if decision == "update" and candidate.get("urdu_disagreement") and not candidate.get("manual_verified"):
                QMessageBox.warning(
                    self, "Urdu OCR disagreement",
                    f"{candidate['field']} has different Urdu label readings across OCR layout passes. "
                    "Compare the displayed alternatives with the PDF and edit/retype the candidate value to mark it manually verified before Update."
                )
                return
            if decision == "update" and confidence_requires_review(candidate.get("source"), candidate.get("confidence"), candidate.get("low_confidence_words", 0)) and not candidate.get("manual_verified"):
                QMessageBox.warning(
                    self, "Low OCR confidence",
                    f"{candidate['field']} has low or missing OCR confidence. Verify the value visually in the PDF and type the corrected value into the Candidate value cell before choosing Update."
                )
                return
            if (decision == "update" and candidate.get("confidence") is not None
                    and candidate.get("confidence", 0) < candidate.get("confidence_threshold", 90)
                    and not candidate.get("manual_verified")):
                QMessageBox.warning(
                    self, "Field pairing needs verification",
                    f"{candidate['field']} is below its required pairing-confidence threshold. "
                    "Check the highlighted PDF row and type the verified value before choosing Update."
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
                if validation.get("warnings"):
                    answer = QMessageBox.question(
                        self, "Future account-opening date",
                        f"{candidate['field']}: " + " ".join(validation["warnings"])
                        + "\n\nVerify the date against the source document. Continue?",
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                        QMessageBox.StandardButton.No,
                    )
                    if answer != QMessageBox.StandardButton.Yes:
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
            if decision == "update":
                approved_values[candidate.get("field", "")] = corrected_value
                approved_batch_candidates.append({
                    **candidate, "value": corrected_value, "_operator_approved": True,
                })
            updates.append({
                "sheet": candidate.get("target_sheet") or "Data",
                "cell": target_cell, "decision": decision, "value": corrected_value,
                "value_type": candidate.get("value_type", "Text"),
                "provenance": {
                    "page": candidate.get("source_page", candidate.get("page")),
                    "bbox": candidate.get("source_bbox") or candidate.get("row_bbox"),
                    "method": candidate.get("source_method") or candidate.get("source"),
                    "label": candidate.get("source_label", ""),
                    "section": candidate.get("section", ""),
                    "holder_index": candidate.get("holder_index", 1),
                    "occurrence_role": candidate.get("occurrence_role", "primary"),
                },
            })
        related_issues = validate_related_values(approved_values)
        if related_issues:
            QMessageBox.warning(
                self, "Related field validation failed",
                "\n".join(related_issues)
                + "\n\nReview the related DOB, age, and CNIC dates before saving."
            )
            return
        if not updates:
            QMessageBox.information(self, "No changes", "No Update or Clear decisions were selected.")
            return
        source = self.active_workbook_path()
        if not source or not source.is_file():
            QMessageBox.warning(self, "Workbook unavailable", "The active working workbook cannot be found. No changes were saved.")
            return
        original = self.workbook_path or source
        suffix = source.suffix.lower()
        from aofdesk.services.portable_paths import portable_folder
        default_output = portable_folder("Output") / (
            original.stem + "_" + (self.pdf_path.stem if self.pdf_path else "customer")
            + "_reviewed" + suffix
        )
        generation = self._single_form_generation
        if generation:
            safe_form = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in generation["form"])
            default_output = portable_folder("Output") / (
                original.stem + "_" + (self.pdf_path.stem if self.pdf_path else "customer")
                + "_" + safe_form + "_generated" + suffix
            )
            if default_output.exists():
                from datetime import datetime
                default_output = default_output.with_name(
                    default_output.stem + "_" + datetime.now().strftime("%Y%m%d-%H%M%S") + default_output.suffix
                )
            path = str(default_output)
        else:
            path, _ = QFileDialog.getSaveFileName(
                self, "Save reviewed workbook as a new file",
                str(default_output), "Excel workbook (*.xlsx *.xlsm)")
            if not path:
                return
        try:
            selected_output = Path(path).resolve()
            protected_paths = {source.resolve()}
            if self.workbook_path:
                protected_paths.add(self.workbook_path.resolve())
            if selected_output in protected_paths:
                raise ValueError("Choose a new output filename. The original workbook and AOF Desk working copy are protected.")
            if selected_output.suffix.casefold() != suffix:
                raise ValueError("Keep the same workbook file type as the source (" + suffix + ").")
        except Exception as exc:
            QMessageBox.warning(self, "Invalid output path", str(exc))
            return
        self._pending_save = {
            "source": str(source),
            "output": str(selected_output),
            "updates": updates,
            "batch_candidates": approved_batch_candidates,
            "backup_dir": str(self.workbook_path.parent / "AOF-Desk Backups"),
            "backup_reference": str(self.workbook_path),
            "working_copy": str(source),
            "native": bool(self.native_excel_mode),
            "single_form_generation": generation,
        }
        self._start_reviewed_save(native=self._pending_save["native"])

    def _start_reviewed_save(self, *, native):
        pending = self._pending_save
        self._background_mode = "save"
        self._workflow_start(
            "Saving approved changes",
            "Writing only the approved Update/Clear decisions to a new workbook in the background. The original workbook remains protected.",
        )
        self.workflow_panel.set_busy(
            "Saving approved changes",
            f"Applying {len(pending['updates'])} approved change(s). You can continue using the window.",
        )
        self._show_background_progress()
        self.cancel_operation_button.hide()  # An in-flight Excel COM save is not safely interruptible.
        task = make_reviewed_save_task(pending, native=native)
        try:
            self.progress_controller.start(task)
        except RuntimeError as exc:
            self._hide_background_progress()
            self.cancel_operation_button.show()
            self._background_mode = None
            self._pending_save = None
            QMessageBox.information(self, "Operation already running", str(exc))

    def _finish_reviewed_save(self, payload):
        pending = self._pending_save
        output = Path(pending["output"])
        backup = payload["backup"]
        self.output_workbook_path = output
        try:
            saved_updates = pending.get("updates") or []
            self.learning.record_event(
                "workbook_saved",
                details={
                    "update_count": sum(1 for item in saved_updates
                                        if item.get("decision") == "update"),
                    "clear_count": sum(1 for item in saved_updates
                                       if item.get("decision") == "clear"),
                    "field_count": len(saved_updates),
                    "save_mode": "native_excel" if payload.get("native")
                    else "compatibility",
                },
            )
        except Exception as exc:
            QMessageBox.warning(
                self, "Audit history could not be saved",
                "The workbook was saved successfully, but its local audit event "
                "could not be recorded. Verify the local Learning folder is writable.\n\n"
                + explain_error(exc, "recording the workbook save event"),
            )
        if self.batch_consolidated_path and self.pdf_path and self.candidates:
            try:
                approved = pending.get("batch_candidates") or []
                if approved:
                    append_batch_register(self.batch_consolidated_path, approved, self.pdf_path)
            except Exception as exc:
                QMessageBox.warning(self, "Consolidated register append failed",
                    explain_error(exc, "appending consolidated batch register") +
                    "\\nThe individual customer workbook was saved successfully.")
        from aofdesk.services.portable_paths import portable_folder
        working_dir = portable_folder("Working")
        delete_working_copy(Path(pending["working_copy"]), working_dir)
        self._pending_save = None
        self._background_mode = None
        self._hide_background_progress()
        self.cancel_operation_button.show()
        generation = pending.get("single_form_generation")
        self._single_form_generation = None
        self._workflow_complete("Workbook saved", "Approved changes were saved to a new workbook. Your original workbook remains unchanged.")
        self.status.setText("Reviewed output workbook saved · preview now uses this copy")
        save_note = (
            "Microsoft Excel edited the copied workbook directly; original workbook objects and VBA were preserved."
            if payload["native"] else
            "Compatibility save was used because Microsoft Excel automation was unavailable. Complex drawings or objects may not be preserved; inspect the workbook carefully before using it."
        )
        QMessageBox.information(
            self, "Saved safely",
            f"New workbook:\n{output}\n\nSource backup:\n{backup}\n\n{save_note}"
        )
        if generation:
            self._pending_pdf_export = {
                "source": output,
                "names": [generation["form"]],
                "path": Path(generation["pdf_path"]),
                "strict_layout": True,
            }
            self._start_native_pdf_export()
            return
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

    def refresh_rules_list(self):
        """Refresh learning tables in one batched UI update.

        Repeated insertRow() calls trigger expensive Qt model/layout work on
        large rule histories. Build filtered rows first, allocate each table
        once, and suppress painting/signals until the batch is complete.
        """
        if not hasattr(self, "rules_table"):
            return
        query = self.rules_search.text().casefold().strip() if hasattr(self, "rules_search") else ""
        form_filter = self.rules_form_filter.text().casefold().strip() if hasattr(self, "rules_form_filter") else ""
        field_filter = self.rules_field_filter.text().casefold().strip() if hasattr(self, "rules_field_filter") else ""

        visible_rules = []
        for index, rule in enumerate(self.learning.rules):
            target = (rule.get("target_sheet") or "Data") + "!" + (rule.get("target_cell") or "schema")
            values = [
                rule.get("alias", ""), rule.get("urdu_alias", ""), rule.get("field", ""),
                rule.get("form", "*"), target, rule.get("field_type", ""),
                "Yes" if rule.get("region_anchor") else "No", "",
                rule.get("last_used_at") or "Never", str(rule.get("hit_count", 0)),
                str(rule.get("override_count", 0)),
            ]
            searchable = " ".join(str(value) for value in values).casefold()
            if query and query not in searchable:
                continue
            if form_filter and form_filter not in str(rule.get("form", "*")).casefold():
                continue
            if field_filter and field_filter not in str(rule.get("field", "")).casefold():
                continue
            visible_rules.append((index, rule, values))

        conflicts = self.learning.conflicts()
        anchored_rules = [
            rule for rule in self.learning.rules
            if isinstance(rule.get("region_anchor"), dict)
        ]
        tables = [self.rules_table]
        for name in ("learning_conflict_table", "learning_region_table"):
            table = getattr(self, name, None)
            if table is not None:
                tables.append(table)
        for table in tables:
            table.setUpdatesEnabled(False)
            table.setSortingEnabled(False)
        self.rules_table.blockSignals(True)
        try:
            self.rules_table.setRowCount(len(visible_rules))
            for row, (index, rule, values) in enumerate(visible_rules):
                for column, value in enumerate(values):
                    item = QTableWidgetItem(str(value))
                    if column in (0, 1, 2, 3, 4, 5):
                        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
                    else:
                        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    if column == 7:
                        item.setFlags((item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                                      & ~Qt.ItemFlag.ItemIsEditable)
                        item.setCheckState(Qt.CheckState.Checked if rule.get("enabled", True)
                                           else Qt.CheckState.Unchecked)
                    item.setData(Qt.ItemDataRole.UserRole, index)
                    self.rules_table.setItem(row, column, item)

            self.rules_summary.setText(
                f"{len(self.learning.rules)} saved local rules · {len(visible_rules)} shown · "
                f"storage: {self.learning.path}"
            )
            effectiveness = self.learning.effectiveness_warnings()
            if effectiveness:
                details = "; ".join(
                    f"{item['rule'].get('alias', '?')} → {item['rule'].get('field', '?')} ({item['override_rate']:.0%})"
                    for item in effectiveness[:6]
                )
                self.rules_summary.setText(self.rules_summary.text() +
                    f"\\nEffectiveness warning: {len(effectiveness)} rule(s) need re-teaching or disabling. " + details)

            if hasattr(self, "learning_conflicts"):
                if conflicts:
                    self.learning_conflicts.setText(
                        f"Conflicts: {len(conflicts)} · " + "; ".join(
                            f"{item['alias']} [{item['form']}] → "
                            + ", ".join(sorted({str(rule.get('target_cell') or rule.get('field')) for rule in item['rules']}))
                            for item in conflicts[:5]
                        ) + (" …" if len(conflicts) > 5 else "")
                    )
                else:
                    self.learning_conflicts.setText("No active mapping conflicts detected.")

            if hasattr(self, "learning_conflict_table"):
                table = self.learning_conflict_table
                table.setRowCount(len(conflicts))
                for row, conflict in enumerate(conflicts):
                    destinations = sorted({
                        (str(rule.get("target_sheet") or "Data") + "!" +
                         str(rule.get("target_cell") or "schema") + " · " + str(rule.get("field", "")))
                        for rule in conflict["rules"]
                    })
                    values = [
                        conflict["alias"], conflict["form"], " | ".join(destinations),
                        conflict["reason"],
                    ]
                    for column, value in enumerate(values):
                        table.setItem(row, column, QTableWidgetItem(str(value)))

            if hasattr(self, "learning_region_table"):
                table = self.learning_region_table
                table.setRowCount(len(anchored_rules))
                for row, rule in enumerate(anchored_rules):
                    anchor = rule["region_anchor"]
                    values = [
                        rule.get("alias", ""), rule.get("form", "*"),
                        str(int(anchor.get("page_index", 0)) + 1),
                        anchor.get("template_fingerprint", "Legacy anchor · no fingerprint"),
                    ]
                    for column, value in enumerate(values):
                        table.setItem(row, column, QTableWidgetItem(str(value)))
        finally:
            self.rules_table.blockSignals(False)
            for table in tables:
                table.setUpdatesEnabled(True)
                table.setSortingEnabled(True)

    def _learning_rule_item_changed(self, item):
        if getattr(self, "_updating_learning_table", False) or item is None:
            return
        row = item.row()
        index_item = self.rules_table.item(row, 0)
        if index_item is None:
            return
        rule_index = index_item.data(Qt.ItemDataRole.UserRole)
        if rule_index is None or not 0 <= int(rule_index) < len(self.learning.rules):
            return
        rule = self.learning.rules[int(rule_index)]
        try:
            if item.column() == 7:
                self.learning.set_enabled(int(rule_index), item.checkState() == Qt.CheckState.Checked)
            elif item.column() in (0, 1, 2, 3, 4, 5):
                alias = self.rules_table.item(row, 0).text().strip()
                urdu = self.rules_table.item(row, 1).text().strip()
                field = self.rules_table.item(row, 2).text().strip()
                form = self.rules_table.item(row, 3).text().strip() or "*"
                target = self.rules_table.item(row, 4).text().strip()
                field_type = self.rules_table.item(row, 5).text().strip()
                sheet, _, cell = target.partition("!")
                if sheet not in ("", "Data"):
                    raise ValueError("Learning rules may only target the Data sheet.")
                previous = dict(rule)
                self.learning.rules.pop(int(rule_index))
                try:
                    self.learning.teach(alias, field, form=form,
                        target_sheet=sheet or "Data", target_cell=cell if cell != "schema" else "",
                        urdu_alias=urdu, note=rule.get("note", ""),
                        field_type=field_type,
                        approved_by=self.operator_input.text())
                    self.learning.rules[-1]["enabled"] = previous.get("enabled", True)
                    self.learning.save(backup=False)
                except Exception:
                    self.learning.rules.insert(int(rule_index), previous)
                    raise
            self.refresh_rules_list()
            self.refresh_learning_history()
        except Exception as exc:
            QMessageBox.warning(self, "Invalid learning rule", str(exc))
            self.refresh_rules_list()

    def remove_selected_rule(self):
        selected = self.rules_table.selectionModel().selectedRows()
        if not selected:
            QMessageBox.information(self, "Select rule", "Choose a learning rule to remove.")
            return
        row = selected[0].row()
        index_item = self.rules_table.item(row, 0)
        rule_index = index_item.data(Qt.ItemDataRole.UserRole)
        if rule_index is None:
            return
        answer = QMessageBox.question(self, "Remove learning rule",
            "Delete the selected mapping? A backup will be created first.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            removed = self.learning.rules.pop(int(rule_index))
            self.learning.audit.append({
                "action": "delete",
                "timestamp": __import__("datetime").datetime.now().astimezone().isoformat(timespec="seconds"),
                "approved_by": self.operator_input.text(),
                "alias": removed.get("alias", ""),
                "field": removed.get("field", ""),
                "form": removed.get("form", "*"),
                "target_cell": removed.get("target_cell", ""),
            })
            self.learning.audit = self.learning.audit[-500:]
            self.learning.save()
            self.refresh_rules_list()
            self.refresh_learning_history()
            self._workflow_complete("Learning rule removed", "The selected mapping was removed from local learning.")
        except Exception as exc:
            self._workflow_failed("Remove learning rule", exc, "Close any program using the local AOF Desk data folder, then retry.")
            QMessageBox.critical(self, "Remove rule error", explain_error(exc, "removing a learning rule"))

    def suggest_field_meaning_offline(self):
        """Rank likely Data fields locally; the operator must confirm the result."""
        label = self.alias_input.text().strip() or self.urdu_alias_input.text().strip()
        if not label:
            QMessageBox.information(self, "Enter a PDF label", "Type the printed English or Urdu label first.")
            return
        try:
            from aofdesk.services.offline_intelligence import rank_field_suggestions
            suggestions = rank_field_suggestions(label, self.schema or [], limit=8)
        except Exception as exc:
            QMessageBox.warning(self, "Offline suggestion unavailable", explain_error(exc, "matching a PDF label"))
            return
        if not suggestions:
            QMessageBox.information(self, "No close field found", "The local matcher found no useful field suggestion. Add the correct Data field manually or teach a verified mapping.")
            return
        options = [
            f"{item['field']}  ·  {item['target']}  ·  {item['score']:.0%}  ·  {item['reason']}"
            for item in suggestions
        ]
        from PySide6.QtWidgets import QInputDialog
        choice, accepted = QInputDialog.getItem(
            self, "Offline field suggestions",
            "Possible meanings (similarity is a hint, not proof):", options, 0, False
        )
        if accepted and choice:
            index = options.index(choice)
            self.field_input.setText(suggestions[index]["field"])
            self.cell_input.setText(str(suggestions[index]["target"]).split("!", 1)[-1])
            self.sheet_input.setText(str(suggestions[index]["target"]).split("!", 1)[0])
            QMessageBox.information(
                self, "Suggestion selected",
                "The field and destination were filled into the learning editor. Verify the PDF meaning and exact Excel destination, then click Save learning rule. Nothing was learned or written automatically."
            )

    def teach_label(self):
        self._workflow_start("Save learning rule", "Validating and saving a reusable label mapping locally.")
        try:
            form = self.form_input.text().strip()
            if form in ("", "*"):
                if not self.allow_global_rule.isChecked():
                    raise ValueError("Choose a specific PDF profile, or explicitly enable the global-mapping checkbox.")
                answer = QMessageBox.warning(
                    self, "Confirm global learning rule",
                    "This mapping can be considered for every form profile. Use it only when the label has the same meaning and Data destination everywhere.",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if answer != QMessageBox.StandardButton.Yes:
                    return
                form = "*"
            self.learning.teach(self.alias_input.text(), self.field_input.text(),
                                form=form, target_sheet=self.sheet_input.text(),
                                target_cell=self.cell_input.text(),
                                urdu_alias=self.urdu_alias_input.text(),
                                approved_by=self.operator_input.text(),
                                field_type=self.field_type_input.text())
            self.refresh_rules_list()
            self.refresh_learning_history()
            self._workflow_complete("Learning rule saved", "The verified label mapping is stored locally and can be reused offline.")
            QMessageBox.information(self, "Saved", "This label rule will be used in future extraction.")
        except Exception as exc:
            self._workflow_failed("Save learning rule", exc, "Enter the printed PDF label, optional Urdu label, exact Data field and a specific form profile.")
            QMessageBox.warning(self, "Cannot save rule", str(exc))


    def merge_selected_learning_rules(self):
        """Merge only selected mappings with identical form and Data destination."""
        selected = self.rules_table.selectionModel().selectedRows()
        indices = []
        for selected_row in selected:
            item = self.rules_table.item(selected_row.row(), 0)
            if item is not None:
                index = item.data(Qt.ItemDataRole.UserRole)
                if index is not None:
                    indices.append(int(index))
        if len(indices) < 2:
            QMessageBox.information(
                self, "Select rules to merge",
                "Select at least two rows in Rules. Merging is allowed only when every rule has the same form, field and Data destination.",
            )
            return
        answer = QMessageBox.question(
            self, "Confirm safe rule merge",
            "Combine the selected aliases into one reusable rule? This is allowed only when all selected rules have the same form profile and exact Data destination. Usage and override counts will be combined.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            merged = self.learning.merge_rules(
                indices, approved_by=self.operator_input.text()
            )
            self.refresh_rules_list()
            self.refresh_learning_history()
            QMessageBox.information(
                self, "Rules merged",
                f"Combined {len(indices)} aliases for {merged.get('field')} "
                f"({merged.get('target_sheet') or 'Data'}!{merged.get('target_cell') or 'schema'}). "
                "Different destinations are never merged.",
            )
        except Exception as exc:
            QMessageBox.warning(self, "Rules not merged", str(exc))

    def apply_selected_region_anchor(self):
        """Apply the selected exact-match region to the selected review row."""
        apply_saved_region_anchor(self)

    def preview_saved_region_anchors(self):
        """Find exact saved-region matches without scanning PDFs on the UI thread."""
        table = getattr(self, "learning_region_preview_table", None)
        if table is None:
            return
        if not self.pdf_path or not self.pdf_path.is_file():
            QMessageBox.information(
                self, "Choose a PDF first",
                "Select the form PDF in Import Files, then scan for reusable region anchors.",
            )
            return
        if self.progress_controller.is_running:
            QMessageBox.information(
                self, "Operation already running",
                "Wait for the current background task to finish before scanning saved regions.",
            )
            return
        table.setRowCount(0)
        from aofdesk.services.ui_tasks import make_region_anchor_preview_task
        source = str(Path(self.pdf_path).expanduser().resolve())
        form = self.current_form_scope()
        rules = [dict(rule) for rule in self.learning.rules]
        self._background_mode = "region_anchor_preview"
        self._workflow_start(
            "Scan saved PDF regions",
            "Checking page layout fingerprints in the background. No OCR or workbook changes are made.",
        )
        self._show_background_progress()
        self.workflow_panel.set_busy(
            "Scan saved PDF regions",
            "Comparing saved region rules with each page's dimensions and static text.",
        )
        try:
            self.progress_controller.start(
                make_region_anchor_preview_task(source, form, rules)
            )
        except RuntimeError as exc:
            self._background_mode = None
            self._hide_background_progress()
            QMessageBox.information(self, "Operation already running", str(exc))

    def _finish_region_anchor_preview(self, payload):
        """Populate the learning preview from worker-produced plain data."""
        self._hide_background_progress()
        self._background_mode = None
        self.cancel_operation_button.show()
        table = getattr(self, "learning_region_preview_table", None)
        if table is None:
            return
        if not self.pdf_path or str(Path(self.pdf_path).expanduser().resolve()) != payload.get("source"):
            self.workflow_panel.show_step(
                "Saved region scan discarded",
                "The selected PDF changed while the scan was running. No stale region matches were applied.",
            )
            return
        table.setRowCount(0)
        for match in payload.get("matches", []):
            row = table.rowCount()
            table.insertRow(row)
            rect = match["rect"]
            values = [
                match["alias"],
                f"Page {int(match['page_index']) + 1}",
                ", ".join(f"{float(value):.3f}" for value in rect),
                match["form"],
                "Exact match",
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                item.setData(Qt.ItemDataRole.UserRole, dict(match))
                table.setItem(row, column, item)
        matched = table.rowCount()
        if matched:
            self._workflow_complete(
                "Matching saved regions found",
                f"Found {matched} exact page-layout match(es). Review the page and coordinates before using a saved region.",
            )
            QMessageBox.information(
                self, "Matching saved regions found",
                f"Found {matched} exact page-layout match(es) in this PDF. "
                "Review the page and coordinates before using a saved region. "
                "Pages with changed dimensions or static text are excluded.",
            )
        else:
            self._workflow_complete(
                "No exact region matches",
                "No saved region anchor matched this PDF's page dimensions and static text. No approximate match was applied.",
            )
            QMessageBox.information(
                self, "No exact region matches",
                "No saved region anchor matched this PDF's page dimensions and static text. "
                "Use Read selected PDF area to teach a fresh region; no approximate match was applied.",
            )

    def choose_learning_conflict_winner(self):
        selected = self.rules_table.selectionModel().selectedRows()
        if not selected:
            QMessageBox.information(self, "Select a rule", "Select the rule to keep as the conflict winner.")
            return
        row = selected[0].row()
        index = self.rules_table.item(row, 0).data(Qt.ItemDataRole.UserRole)
        try:
            disabled = self.learning.choose_conflict_winner(int(index))
            self.refresh_rules_list()
            self.refresh_learning_history()
            QMessageBox.information(self, "Conflict resolved",
                f"Kept the selected mapping and disabled {disabled} conflicting rule(s).")
        except Exception as exc:
            QMessageBox.critical(self, "Conflict resolution failed", explain_error(exc, "resolving a learning conflict"))

    def test_learning_rule(self):
        label = self.alias_input.text().strip()
        if not label:
            selected = self.rules_table.selectionModel().selectedRows()
            if selected:
                label = self.rules_table.item(selected[0].row(), 0).text()
        if not label:
            QMessageBox.information(self, "Enter a label", "Type a printed PDF label to test.")
            return
        scope = self.form_input.text().strip() or self.current_form_scope()
        result = self.learning.test_mapping(label, form=scope,
            target_sheet="Data", target_cell=self.cell_input.text().strip())
        if result["status"] == "unmatched":
            message = f"No rule matches '{label}' in profile '{scope}'."
        elif result["status"] == "conflict":
            message = f"Ambiguous: {len(result['matches'])} rules match. No destination will be selected. Tighten the form or target-cell scope."
        else:
            winner = result["winner"]
            message = (f"Would resolve '{label}' → {winner.get('field')} "
                       f"({winner.get('target_sheet') or 'Data'}!{winner.get('target_cell') or 'schema'}). "
                       "Dry run only; no rule, PDF or workbook was changed.")
        self.learning_test_result.setText(message)

    def refresh_learning_history(self):
        if not hasattr(self, "learning_history_list"):
            return
        self.learning_history_list.clear()
        folder = self.learning.path.parent / "rule_backups"
        backups = sorted(folder.glob("label_rules_*.json"),
                         key=lambda item: item.stat().st_mtime, reverse=True)[:20] if folder.exists() else []
        for backup in backups:
            from PySide6.QtWidgets import QListWidgetItem
            item = QListWidgetItem(backup.stem.replace("label_rules_", ""))
            item.setData(Qt.ItemDataRole.UserRole, str(backup))
            self.learning_history_list.addItem(item)
        if hasattr(self, "learning_audit_list"):
            self.learning_audit_list.clear()
            for event in reversed(self.learning.audit[-100:]):
                stamp = event.get("timestamp", "")
                operator = event.get("approved_by") or "Unspecified operator"
                label = event.get("alias", "")
                field = event.get("field", "")
                form = event.get("form", "*")
                self.learning_audit_list.addItem(
                    f"{stamp} · {operator} · {label} → {field} [{form}]"
                )

    def restore_learning_backup(self):
        item = self.learning_history_list.currentItem()
        if item is None:
            QMessageBox.information(self, "Choose a backup", "Select a timestamp from Learning history first.")
            return
        answer = QMessageBox.question(self, "Restore learning rules",
            "Replace the current label rules with this snapshot? Current rules will be backed up first.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            count = self.learning.restore_snapshot(item.data(Qt.ItemDataRole.UserRole))
            self.refresh_rules_list()
            self.refresh_learning_history()
            QMessageBox.information(self, "Learning restored", f"Restored {count} rules.")
        except Exception as exc:
            QMessageBox.critical(self, "Restore failed", explain_error(exc, "restoring learning rules"))

    def export_form_rule_bundle(self):
        from PySide6.QtWidgets import QFileDialog
        from aofdesk.services.portable_paths import portable_folder
        form = self.form_input.text().strip() or self.current_form_scope()
        if form in ("", "*"):
            QMessageBox.information(self, "Choose form profile", "Select a specific form profile before exporting a bundle.")
            return
        default = portable_folder("Learning") / (form.replace(" ", "_") + "-rules.bundle.json")
        path, _ = QFileDialog.getSaveFileName(self, "Export form rule bundle", str(default), "JSON (*.json)")
        if path:
            try:
                self.learning.export_form_bundle(path, form)
                QMessageBox.information(self, "Bundle exported", f"Exported rules for {form}. The file includes a SHA-256 integrity hash.")
            except Exception as exc:
                QMessageBox.critical(self, "Export failed", explain_error(exc, "exporting a form rule bundle"))

    def export_rules(self):
        from aofdesk.services.portable_paths import portable_folder
        default_rules = portable_folder("Learning") / "AOF-Desk-label-rules.json"
        path, _ = QFileDialog.getSaveFileName(
            self, "Export learning rules", str(default_rules), "JSON (*.json)")
        if path:
            try:
                self.learning.export_rules(path)
                QMessageBox.information(self, "Exported", "Learning rules exported without customer values.")
            except Exception as exc:
                QMessageBox.critical(self, "Export error", explain_error(exc, "exporting learning rules"))

    def import_rules(self):
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QVBoxLayout
        path, _ = QFileDialog.getOpenFileName(self, "Import learning rules", "", "JSON (*.json)")
        if not path:
            return
        try:
            preview = self.learning.preview_import(path)
            if not preview:
                QMessageBox.information(self, "Nothing to import", "The selected file contains no valid mapping rules.")
                return
            dialog = QDialog(self)
            dialog.setWindowTitle("Preview learning-rule import")
            dialog.resize(900, 460)
            layout = QVBoxLayout(dialog)
            table = QTableWidget(len(preview), 6, dialog)
            table.setHorizontalHeaderLabels(["Import", "Status", "Alias", "Urdu alias", "Field", "Form / target"])
            table.setAlternatingRowColors(True)
            for row, entry in enumerate(preview):
                rule = entry["rule"]
                check = QTableWidgetItem()
                check.setFlags(check.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                check.setCheckState(Qt.CheckState.Checked if entry["status"] in ("New", "Changed", "Conflict") else Qt.CheckState.Unchecked)
                table.setItem(row, 0, check)
                table.setItem(row, 1, QTableWidgetItem(entry["status"]))
                table.setItem(row, 2, QTableWidgetItem(rule.get("alias", "")))
                table.setItem(row, 3, QTableWidgetItem(rule.get("urdu_alias", "")))
                table.setItem(row, 4, QTableWidgetItem(rule.get("field", "")))
                table.setItem(row, 5, QTableWidgetItem(
                    f"{rule.get('form', '*')} · {rule.get('target_sheet') or 'Data'}!{rule.get('target_cell') or 'schema'}"
                ))
            table.horizontalHeader().setStretchLastSection(True)
            layout.addWidget(table)
            counts = {name: sum(1 for item in preview if item["status"] == name)
                      for name in ("New", "Changed", "Unchanged", "Conflict")}
            layout.addWidget(QLabel(" · ".join(f"{name}: {count}" for name, count in counts.items())))
            buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
            buttons.accepted.connect(dialog.accept)
            buttons.rejected.connect(dialog.reject)
            layout.addWidget(buttons)
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            selected = [row for row in range(table.rowCount())
                        if table.item(row, 0).checkState() == Qt.CheckState.Checked]
            count = self.learning.apply_import_preview(preview, selected)
            self.refresh_rules_list()
            self.refresh_learning_history()
            QMessageBox.information(self, "Import complete",
                f"Applied {count} selected mapping(s). Existing rules not selected were left unchanged.")
        except Exception as exc:
            QMessageBox.critical(self, "Import error", explain_error(exc, "importing learning rules"))


    def create_backup(self):
        if not self.workbook_path:
            QMessageBox.information(self, "No workbook", "Choose a workbook first.")
            return
        source = self.active_workbook_path()
        if not source or not Path(source).is_file():
            QMessageBox.warning(self, "No working workbook", "The active working workbook is unavailable. Reopen the workbook and retry.")
            return
        self._workflow_start("Create backup", "Creating a timestamped backup in the background. AOF Desk remains responsive.")
        self._show_background_progress()
        self._background_mode = "backup"
        self.cancel_operation_button.hide()
        try:
            self.progress_controller.start(make_backup_task(source))
        except RuntimeError as exc:
            self._hide_background_progress()
            self._background_mode = None
            self.cancel_operation_button.show()
            QMessageBox.information(self, "Operation already running", str(exc))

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
        destination = getattr(self, "backup_targets", {}).get(selected.text())
        if destination is None:
            QMessageBox.warning(self, "Backup target unavailable", "Could not determine which workbook this backup belongs to. Refresh the backup list and try again.")
            return
        self._workflow_start("Restore backup", "Protecting the current workbook and restoring the selected backup in the background.")
        self._show_background_progress()
        self._background_mode = "restore"
        try:
            self.progress_controller.start(make_restore_task(selected.text(), destination))
        except RuntimeError as exc:
            self._hide_background_progress()
            self._background_mode = None
            QMessageBox.information(self, "Operation already running", str(exc))


def main():
    app = QApplication([])
    app.setApplicationName("AOF Desk")
    try:
        window = MainWindow()
    except OSError as exc:
        QMessageBox.critical(
            None, "Portable folder is not writable",
            str(exc) + "\n\nMove the complete extracted AOF Desk folder to a writable location and start it again. No Windows AppData fallback will be used.",
        )
        return
    window.show()
    window.start_startup_asset_check(frozen=bool(getattr(sys, "frozen", False)))
    app.exec()


