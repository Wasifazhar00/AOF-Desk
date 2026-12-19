"""Composable workflow page builders for the AOF Desk main window."""
from aofdesk.ui.extraction_actions import (
    select_pdf_region, load_sheet_corrections, approve_selected_learning,
)
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QFrame, QHBoxLayout, QGridLayout, QLabel, QLineEdit,
    QListWidget, QPushButton, QTableWidget, QTextBrowser, QVBoxLayout, QWidget, QCheckBox, QTabWidget,
)



class FormSelectionButton(QPushButton):
    """Checkable form-sheet button with QListWidgetItem-compatible helpers."""

    def __init__(self, label, checked=True, parent=None):
        super().__init__(label, parent)
        self.setCheckable(True)
        self.setChecked(bool(checked))
        self.setMinimumHeight(48)
        self.setToolTip("Select this form sheet for preview, printing and PDF export.")
        self.setStyleSheet(
            "QPushButton{text-align:left;padding:10px 13px;border-radius:9px;}"
            "QPushButton:checked{background:#e6efff;color:#174783;border:2px solid #3974c6;}"
        )

    def checkState(self):
        from PySide6.QtCore import Qt
        return Qt.CheckState.Checked if self.isChecked() else Qt.CheckState.Unchecked

    def setCheckState(self, state):
        from PySide6.QtCore import Qt
        self.setChecked(state == Qt.CheckState.Checked)


class FormButtonSelector(QFrame):
    """Grid of large form buttons, avoiding a dense checkbox list."""

    from PySide6.QtCore import Signal
    itemChanged = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._buttons = []
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(6, 6, 6, 6)
        self._grid.setSpacing(9)

    def clear(self):
        for button in self._buttons:
            self._grid.removeWidget(button)
            button.deleteLater()
        self._buttons.clear()

    def addItem(self, item):
        from PySide6.QtCore import Qt
        button = FormSelectionButton(
            item.text(), item.checkState() == Qt.CheckState.Checked, self
        )
        button.toggled.connect(lambda checked, current=button: self.itemChanged.emit(current))
        index = len(self._buttons)
        self._buttons.append(button)
        self._grid.addWidget(button, index // 2, index % 2)

    def count(self):
        return len(self._buttons)

    def item(self, index):
        return self._buttons[index]


class MainWindowPages:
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
        workbook_heading = QLabel("1. Saved Excel form template")
        workbook_heading.setStyleSheet("font-weight:700; color:#1d3150;")
        self.xlsx_label = QLabel("No saved template yet · import once to begin")
        self.xlsx_label.setObjectName("muted")
        self.xlsx_label.setWordWrap(True)
        xbtn = QPushButton("Import / Update Excel Template")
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
        folder_button = QPushButton("Process PDF folder")
        folder_button.clicked.connect(self.choose_batch_folder)
        self.batch_continue_button = QPushButton("Continue batch")
        self.batch_continue_button.clicked.connect(self.continue_batch)
        self.batch_continue_button.setEnabled(False)
        batch_row.addWidget(self.batch_status, 1)
        batch_row.addWidget(batch_button)
        batch_row.addWidget(folder_button)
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
"""Composable workflow page builders for the AOF De        scope_row.addWidget(QLabel("Section"))
        self.section_filter = QComboBox()
        self.section_filter.addItem("All sections")
        self.section_filter.setMinimumWidth(170)
        scope_row.addWidget(self.section_filter)
sk main window."""
from aofdesk.ui.extraction_actions import (
    select_pdf_region, load_sheet_corrections, approve_selected_learning,
)
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QFrame, QHBoxLayout, QGridLayout, QLabel, QLineEdit,
    QListWidget, QPushButton, QTableWidget, QTextBrowser, QVBoxLayout, QWidget, QCheckBox, QTabWidget,
)



class FormSelectionButton(QPushButton):
    """Checkable form-sheet button with QListWidgetItem-compatible helpers."""

    def __init__(self, label, checked=True, parent=None):
        super().__init__(label, parent)
        self.setCheckable(True)
        self.setChecked(bool(checked))
        self.setMinimumHeight(48)
        self.setToolTip("Select this form sheet for preview, printing and PDF export.")
        self.setStyleSheet(
            "QPushButton{text-align:left;padding:10px 13px;border-radius:9px;}"
            "QPushButton:checked{background:#e6efff;color:#174783;border:2px solid #3974c6;}"
        )

    def checkState(self):
        from PySide6.QtCore import Qt
        return Qt.CheckState.Checked if self.isChecked() else Qt.CheckState.Unchecked

    def setCheckState(self, state):
        from PySide6.QtCore import Qt
        self.setChecked(state == Qt.CheckState.Checked)


class FormButtonSelector(QFrame):
    """Grid of large form buttons, avoiding a dense checkbox list."""

    from PySide6.QtCore import Signal
    itemChanged = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._buttons = []
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(6, 6, 6, 6)
        self._grid.setSpacing(9)

    def clear(self):
        for button in self._buttons:
            self._grid.removeWidget(button)
            button.deleteLater()
        self._buttons.clear()

    def addItem(self, item):
        from PySide6.QtCore import Qt
        button = FormSelectionButton(
            item.text(), item.checkState() == Qt.CheckState.Checked, self
        )
        button.toggled.connect(lambda checked, current=button: self.itemChanged.emit(current))
        index = len(self._buttons)
        self._buttons.append(button)
        self._grid.addWidget(button, index // 2, index % 2)

    def count(self):
        return len(self._buttons)

    def item(self, index):
        return self._buttons[index]


class MainWindowPages:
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
        workbook_heading = QLabel("1. Saved Excel form template")
        workbook_heading.setStyleSheet("font-weight:700; color:#1d3150;")
        self.xlsx_label = QLabel("No saved template yet · import once to begin")
        self.xlsx_label.setObjectName("muted")
        self.xlsx_label.setWordWrap(True)
        xbtn = QPushButton("Import / Update Excel Template")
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
        folder_button = QPushButton("Process PDF folder")
        folder_button.clicked.connect(self.choose_batch_folder)
        self.batch_continue_button = QPushButton("Continue batch")
        self.batch_continue_button.clicked.connect(self.continue_batch)
        self.batch_continue_button.setEnabled(False)
        batch_row.addWidget(self.batch_status, 1)
        batch_row.addWidget(batch_button)
        batch_row.addWidget(folder_button)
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
        scope_row.addStretch()
        box.addLayout(scope_row)

        scope_note = QLabel(
            "The profile helps match different PDF labels; it does not select the destination form. "
            "Approved values always update the Data master sheet. Choose output forms separately."
        )
        scope_note.setObjectName("muted")
        scope_note.setWordWrap(True)
        box.addWidget(scope_note)

        self.candidate_table = QTableWidget(0, 12)
        self.candidate_table.setHorizontalHeaderLabels(
            ["English field", "Candidate value", "PDF page", "Provenance",
             "Confidence", "Target", "Mapping", "PDF label (editable)", "Source bbox", "Decision",
             "Section", "Holder / echo"])
        self.candidate_table.horizontalHeader().setStretchLastSection(True)
        self.candidate_table.setAlternatingRowColors(True)
        self.candidate_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.candidate_table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.candidate_table.verticalHeader().setDefaultSectionSize(40)
        self.candidate_table.setColumnWidth(0, 180)
        self.candidate_table.setColumnWidth(1, 210)
        self.candidate_table.setColumnWidth(2, 68)
        self.candidate_table.setColumnWidth(3, 125)
        self.candidate_table.setColumnWidth(4, 92)
        self.candidate_table.setColumnWidth(5, 135)
        self.candidate_table.setColumnWidth(6, 115)
        self.candidate_table.setColumnWidth(7, 175)
        self.candidate_table.setColumnWidth(8, 190)
        self.candidate_table.itemChanged.connect(self._candidate_item_changed)
        self.section_filter.currentTextChanged.connect(self.filter_candidates_by_section)
        suggestion_row = QHBoxLayout()
        self.learning_suggestion = QLabel("A corrected label can be remembered for this PDF profile.")
        self.learning_suggestion.setWordWrap(True)
        self.learning_suggestion.hide()
        self.remember_suggestion_button = QPushButton("Remember mapping")
        self.remember_suggestion_button.clicked.connect(self.remember_suggested_mapping)
        self.remember_suggestion_button.hide()
        self.dismiss_suggestion_button = QPushButton("Do not ask again for this field")
        self.dismiss_suggestion_button.clicked.connect(self.dismiss_learning_suggestion)
        self.dismiss_suggestion_button.hide()
        suggestion_row.addWidget(self.learning_suggestion, 1)
        suggestion_row.addWidget(self.remember_suggestion_button)
        suggestion_row.addWidget(self.dismiss_suggestion_button)
        box.addLayout(suggestion_row)
        box.addWidget(self.candidate_table, 1)

        recovery_row = QHBoxLayout()
        rerun = QPushButton("Re-run extraction")
        rerun.setObjectName("primaryButton")
        rerun.clicked.connect(self.run_extraction)
        urdu_ocr = QPushButton("OCR Urdu labels")
        urdu_ocr.setToolTip(
            "Re-run NBP label extraction with Urdu bounding-box OCR enabled. "
            "Only label crops are processed; cached results are reused."
        )
        urdu_ocr.clicked.connect(self.run_extraction)
        region = QPushButton("Read selected PDF area")
        region.clicked.connect(lambda: select_pdf_region(self))
        corrections = QPushButton("Load verified corrections")
        corrections.clicked.connect(lambda: load_sheet_corrections(self))
        for button in (rerun, urdu_ocr, region, corrections):
            recovery_row.addWidget(button)
        recovery_row.addStretch()
        box.addLayout(recovery_row)

        export_row = QHBoxLayout()
        actions = [("Export CSV", lambda: self.export_candidate_data("csv")),
                   ("Export JSON", lambda: self.export_candidate_data("json")),
                   ("Reconciliation report", self.export_reconciliation),
                   ("Append to batch register", self.append_batch_record),
                   ("Export audit CSV", self.export_learning_audit_csv),
                   ("Set field auto-accept threshold", self.set_field_auto_accept_threshold),
                   ("Apply eligible auto-accept", self.apply_confidence_auto_accept)]
        for label, callback in actions:
            button = QPushButton(label)
            button.clicked.connect(callback)
            export_row.addWidget(button)
        box.addLayout(export_row)

        decision_row = QHBoxLayout()
        learning = QPushButton("Remember selected mapping")
        learning.clicked.connect(lambda: approve_selected_learning(self))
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
        heading = QLabel("Learning · reusable label mappings")
        heading.setObjectName("brand")
        box.addWidget(heading)
        intro = QLabel(
            "Rules are saved locally and never store extracted customer values. "
            "A mapping is only used after you approve it; ambiguous matches are not applied."
        )
        intro.setWordWrap(True)
        box.addWidget(intro)

        tabs = QTabWidget()
        self.learning_tabs = tabs

        rules_tab = QWidget()
        rules_box = QVBoxLayout(rules_tab)
        editor = QHBoxLayout()
        self.alias_input = QLineEdit()
        self.alias_input.setPlaceholderText("Printed label / alias")
        self.urdu_alias_input = QLineEdit()
        self.urdu_alias_input.setPlaceholderText("Urdu alias (optional)")
        self.field_input = QLineEdit()
        self.field_input.setPlaceholderText("Exact field label from Data")
        self.form_input = QLineEdit()
        self.form_input.setPlaceholderText("Form profile (auto-filled; * = global)")
        self.allow_global_rule = QCheckBox("Allow a global mapping (applies across form profiles)")
        self.allow_global_rule.setToolTip("Only enable this if the printed label has the same meaning and destination on every supported form.")

        self.form_scope_combo.currentIndexChanged.connect(
            lambda _index: self.form_input.setText(
                self.current_form_scope() if self.current_form_scope() != "*" else ""
            )
        )
        self.sheet_input = QLineEdit("Data")
        self.sheet_input.setReadOnly(True)
        self.cell_input = QLineEdit()
        self.cell_input.setPlaceholderText("Target cell (optional)")
        self.operator_input = QLineEdit()
        self.operator_input.setPlaceholderText("Operator name (optional, local audit only)")
        self.field_type_input = QLineEdit()
        self.field_type_input.setPlaceholderText("Format hint (optional: CNIC, phone, date, IBAN…)")
        for widget in (self.alias_input, self.urdu_alias_input, self.field_input,
                       self.form_input, self.sheet_input, self.cell_input,
                       self.field_type_input, self.operator_input):
            editor.addWidget(widget)
        rules_box.addLayout(editor)
        rules_box.addWidget(self.allow_global_rule)

        actions = QHBoxLayout()
        for label, callback in (
            ("Save learning rule", self.teach_label),
            ("Remove selected", self.remove_selected_rule),
            ("Test against current PDF", self.test_learning_rule),
            ("Choose conflict winner", self.choose_learning_conflict_winner),
            ("Merge selected · same destination only", self.merge_selected_learning_rules),
        ):
            button = QPushButton(label)
            button.clicked.connect(callback)
            actions.addWidget(button)
        rules_box.addLayout(actions)

        filters = QHBoxLayout()
        self.rules_search = QLineEdit()
        self.rules_search.setPlaceholderText("Search alias, Urdu, field or target…")
        self.rules_search.textChanged.connect(self.refresh_rules_list)
        self.rules_form_filter = QLineEdit()
        self.rules_form_filter.setPlaceholderText("Filter by form…")
        self.rules_form_filter.textChanged.connect(self.refresh_rules_list)
        self.rules_field_filter = QLineEdit()
        self.rules_field_filter.setPlaceholderText("Filter by field…")
        self.rules_field_filter.textChanged.connect(self.refresh_rules_list)
        filters.addWidget(self.rules_search, 2)
        filters.addWidget(self.rules_form_filter, 1)
        filters.addWidget(self.rules_field_filter, 1)
        rules_box.addLayout(filters)

        self.rules_summary = QLabel(f"{len(self.learning.rules)} saved local rules · storage: {self.learning.path}")
        self.rules_summary.setWordWrap(True)
        rules_box.addWidget(self.rules_summary)
        self.rules_table = QTableWidget(0, 11)
        self.rules_table.setHorizontalHeaderLabels(
            ["Alias", "Urdu alias", "Field", "Form", "Target", "Format hint", "Region?", "Enabled", "Last used", "Hits", "Overrides"]
        )
        self.rules_table.setAlternatingRowColors(True)
        self.rules_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.rules_table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.rules_table.setSortingEnabled(True)
        self.rules_table.horizontalHeader().setStretchLastSection(True)
        self.rules_table.itemChanged.connect(self._learning_rule_item_changed)
        rules_box.addWidget(self.rules_table, 1)
        self.learning_test_result = QLabel("Dry-run results appear here. Testing never changes the PDF or Data sheet.")
        self.learning_test_result.setWordWrap(True)
        rules_box.addWidget(self.learning_test_result)
        tabs.addTab(rules_tab, "Rules")

        suggestions_tab = QWidget()
        suggestions_box = QVBoxLayout(suggestions_tab)
        suggestions_box.addWidget(QLabel(
            "Suggestions appear on Extract & Review after you correct a PDF label or value. "
            "They never change extraction automatically. Choose Remember mapping to approve, "
            "or Do not ask again for this field to suppress that suggestion for this session."
        ))
        go_review = QPushButton("Open Extract & Review")
        go_review.clicked.connect(lambda: self.nav.setCurrentRow(1))
        suggestions_box.addWidget(go_review)
        suggestions_box.addStretch()
        tabs.addTab(suggestions_tab, "Suggestions")

        self.learning_conflicts = QLabel("No active mapping conflicts detected.")
        self.learning_conflicts.setWordWrap(True)
        conflicts_tab = QWidget()
        conflicts_box = QVBoxLayout(conflicts_tab)
        conflicts_box.addWidget(QLabel(
            "A conflict means the same label and form profile point to multiple destinations. "
            "Select the intended rule in Rules, then choose Choose conflict winner. Other competing rules are disabled, not deleted."
        ))
        conflicts_box.addWidget(self.learning_conflicts)
        self.learning_conflict_table = QTableWidget(0, 4)
        self.learning_conflict_table.setHorizontalHeaderLabels(["Alias", "Form", "Competing destinations", "Reason"])
        self.learning_conflict_table.setAlternatingRowColors(True)
        self.learning_conflict_table.horizontalHeader().setStretchLastSection(True)
        conflicts_box.addWidget(self.learning_conflict_table, 1)
        conflicts_box.addStretch()
        tabs.addTab(conflicts_tab, "Conflicts")

        advanced_toggle = QCheckBox("Show advanced learning tools")
        tabs_box = QWidget()
        advanced_box = QVBoxLayout(tabs_box)
        advanced_box.addWidget(QLabel("Region anchors are stored as normalized page coordinates. They must be verified against the matching form layout before reuse."))
        self.learning_region_table = QTableWidget(0, 4)
        self.learning_region_table.setHorizontalHeaderLabels(["Label", "Form", "Page", "Template fingerprint"])
        self.learning_region_table.setAlternatingRowColors(True)
        self.learning_region_table.horizontalHeader().setStretchLastSection(True)
        advanced_box.addWidget(self.learning_region_table)
        region_preview_actions = QHBoxLayout()
        scan_anchors = QPushButton("Scan current PDF for matching anchors")
        scan_anchors.clicked.connect(self.preview_saved_region_anchors)
        region_preview_actions.addWidget(scan_anchors)
        apply_anchor = QPushButton("Apply selected anchor to selected review field")
        apply_anchor.clicked.connect(self.apply_selected_region_anchor)
        region_preview_actions.addWidget(apply_anchor)
        advanced_box.addLayout(region_preview_actions)
        self.learning_region_preview_table = QTableWidget(0, 5)
        self.learning_region_preview_table.setHorizontalHeaderLabels(
            ["Saved label", "Matching PDF page", "Reusable region", "Form", "Fingerprint match"]
        )
        self.learning_region_preview_table.setAlternatingRowColors(True)
        self.learning_region_preview_table.horizontalHeader().setStretchLastSection(True)
        advanced_box.addWidget(QLabel(
            "Preview is read-only. Only exact page-size + static-text fingerprint matches are listed; "
            "a changed or uncertain page is never offered for reuse."
        ))
        advanced_box.addWidget(self.learning_region_preview_table, 1)
        tabs.addTab(tabs_box, "Region anchors")

        import_tab = QWidget()
        import_box = QVBoxLayout(import_tab)
        import_box.addWidget(QLabel("Import preview shows New, Changed, Unchanged and Conflict rules. Select exactly which metadata-only mappings to merge. Per-form bundles include a SHA-256 integrity hash."))
        import_actions = QHBoxLayout()
        for label, callback in (
            ("Export all rules", self.export_rules),
            ("Import with preview", self.import_rules),
            ("Export current form bundle", self.export_form_rule_bundle),
        ):
            button = QPushButton(label)
            button.clicked.connect(callback)
            import_actions.addWidget(button)
        import_box.addLayout(import_actions)
        tabs.addTab(import_tab, "Import / Export")

        history_tab = QWidget()
        history_box = QVBoxLayout(history_tab)
        history_box.addWidget(QLabel("Latest 20 local rule backups. Restore replaces the current rules after making a safety backup."))
        self.learning_history_list = QListWidget()
        history_box.addWidget(self.learning_history_list, 1)
        restore = QPushButton("Restore selected rule backup")
        restore.clicked.connect(self.restore_learning_backup)
        history_box.addWidget(restore)
        self.learning_audit_list = QListWidget()
        history_box.addWidget(QLabel("Optional local operator audit trail · latest 100 events"))
        history_box.addWidget(self.learning_audit_list, 1)
        tabs.addTab(history_tab, "History / Backups")

        advanced_tabs = {"Region anchors", "Import / Export"}
        for index in range(tabs.count()):
            if tabs.tabText(index) in advanced_tabs:
                tabs.setTabVisible(index, False)
        advanced_toggle.toggled.connect(lambda visible: [
            tabs.setTabVisible(index, visible)
            for index in range(tabs.count()) if tabs.tabText(index) in advanced_tabs
        ])
        box.addWidget(advanced_toggle)
        box.addWidget(tabs, 1)
        self.refresh_rules_list()
        self.refresh_learning_history()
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
        self.forms_list = FormButtonSelector()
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

