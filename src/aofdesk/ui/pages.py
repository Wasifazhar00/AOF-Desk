"""Composable workflow page builders for the AOF Desk main window."""

import os
from PySide6.QtCore import Qt
from aofdesk.ui.extraction_actions import (
    select_pdf_region, load_sheet_corrections, approve_selected_learning,
)
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QFrame, QHBoxLayout, QGridLayout, QLabel, QLineEdit,
    QListWidget, QPushButton, QTableWidget, QTextBrowser, QVBoxLayout, QWidget, QCheckBox, QTabWidget, QMenu, QToolButton,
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
        self.advanced_import_widgets = []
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
        self.workbook_button = QPushButton("Import / Update Excel Template")
        self.workbook_button.setObjectName("primaryButton")
        self.workbook_button.clicked.connect(self.choose_workbook)
        workbook_layout.addWidget(workbook_heading)
        workbook_layout.addWidget(self.xlsx_label)
        workbook_layout.addWidget(self.workbook_button)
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
        self.new_customer_button = QPushButton("Start new customer")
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
        self.advanced_import_widgets.extend([
            self.batch_status, batch_button, folder_button, self.batch_continue_button,
        ])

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
        self.advanced_extraction_widgets = []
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
        scope_row.addWidget(QLabel("Section"))
        self.section_filter = QComboBox()
        self.section_filter.addItem("All sections")
        self.section_filter.setMinimumWidth(150)
        scope_row.addWidget(self.section_filter)
        scope_row.addWidget(QLabel("Data group"))
        self.group_filter = QComboBox()
        self.group_filter.addItem("All groups")
        self.group_filter.setMinimumWidth(205)
        self.group_filter.currentTextChanged.connect(self.filter_review_candidates)
        scope_row.addWidget(self.group_filter)
        scope_row.addStretch()
        box.addLayout(scope_row)

        scope_note = QLabel(
            "The profile helps match different PDF labels; it does not select the destination form. "
            "Approved values always update the Data master sheet. Choose output forms separately."
        )
        scope_note.setObjectName("muted")
        scope_note.setWordWrap(True)
        box.addWidget(scope_note)
        self.advanced_extraction_widgets.extend([
            scope_label, self.form_scope_combo, self.section_filter, self.group_filter, scope_note,
        ])

        review_controls = QHBoxLayout()
        self.candidate_search_input = QLineEdit()
        self.candidate_search_input.setPlaceholderText("Find a field, value or PDF label…")
        self.candidate_search_input.setClearButtonEnabled(True)
        self.candidate_search_input.setMinimumWidth(230)
        self.candidate_search_input.textChanged.connect(self.filter_review_candidates)
        self.candidate_view_combo = QComboBox()
        self.candidate_view_combo.addItems([
            "Required Excel fields", "Updated values", "Same values", "Not found", "Needs correction", "Fields used by selected forms", "Needs attention", "All fields", "Extra PDF detections", "Ignored detections",
        ])
        self.candidate_view_combo.setToolTip(
            "Start with fields from your Excel Data sheet. Extra PDF detections are optional "
            "and cannot update Excel unless you first add a destination to Data."
        )
        self.candidate_view_combo.currentTextChanged.connect(self.filter_review_candidates)
        review_controls.addWidget(QLabel("Find"))
        review_controls.addWidget(self.candidate_search_input, 1)
        review_controls.addWidget(QLabel("Show"))
        review_controls.addWidget(self.candidate_view_combo)
        box.addLayout(review_controls)

        label_header = QHBoxLayout()
        label_header.addWidget(QLabel("PDF labels to use"))
        label_header.addStretch()
        label_all = QPushButton("Select all labels")
        label_none = QPushButton("Clear label selection")
        label_all.clicked.connect(lambda: self.set_pdf_label_checks(True))
        label_none.clicked.connect(lambda: self.set_pdf_label_checks(False))
        label_header.addWidget(label_all)
        label_header.addWidget(label_none)
        box.addLayout(label_header)
        self.pdf_label_list = QListWidget()
        self.pdf_label_list.setMaximumHeight(112)
        self.pdf_label_list.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.pdf_label_list.itemChanged.connect(self.filter_review_candidates)
        box.addWidget(self.pdf_label_list)
        label_help = QLabel("Untick a mistaken PDF label to hide its detections from review. This does not delete PDF evidence or change your Excel form.")
        label_help.setObjectName("muted")
        label_help.setWordWrap(True)
        box.addWidget(label_help)

        self.candidate_table = QTableWidget(0, 13)
        self.candidate_table.setHorizontalHeaderLabels(
            ["English field", "Candidate value", "PDF page", "Provenance",
             "Confidence", "Target", "Mapping", "PDF label (editable)", "Source bbox", "Decision",
             "Data group", "Holder / echo", "Excel comparison"])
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
        self.candidate_table.setColumnWidth(12, 150)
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

        action_row = QHBoxLayout()
        self.view_document_text_button = QPushButton("View full PDF text")
        self.view_document_text_button.setToolTip(
            "Open all extracted text blocks from every PDF page, including OCR-derived text, "
            "with page context. This view does not write to Excel."
        )
        self.view_document_text_button.clicked.connect(self.show_extracted_document_text)
        action_row.addWidget(self.view_document_text_button)
        self.extract_button = QPushButton("Run extraction again")
        self.extract_button.setObjectName("primaryButton")
        self.extract_button.clicked.connect(self.run_extraction)
        correct = QPushButton("Correct selected field…")
        correct.setToolTip("Edit the selected field value directly. The correction stays in review until you approve it.")
        correct.clicked.connect(self.correct_selected_candidate)
        region = QPushButton("Select PDF text / area for field")
        region.setToolTip(
            "Use this when a value is missing or unclear. Select the value on the PDF, "
            "then check the OCR suggestion before using it."
        )
        region.clicked.connect(lambda: select_pdf_region(self))
        action_row.addWidget(self.extract_button)
        action_row.addWidget(correct)
        action_row.addWidget(region)
        self.undo_review_button = QPushButton("Undo")
        self.undo_review_button.setToolTip("Undo your last review change.")
        self.undo_review_button.setEnabled(False)
        self.undo_review_button.clicked.connect(self.undo_review_change)
        self.redo_review_button = QPushButton("Redo")
        self.redo_review_button.setToolTip("Restore the review change you just undid.")
        self.redo_review_button.setEnabled(False)
        self.redo_review_button.clicked.connect(self.redo_review_change)
        action_row.addWidget(self.undo_review_button)
        action_row.addWidget(self.redo_review_button)

        tiny_ai = QPushButton("Tiny AI · suggest field mapping")
        tiny_ai.setToolTip(
            "Run the built-in offline bilingual field matcher on the selected PDF label. "
            "It suggests a Data destination; you must verify and save the learning rule."
        )
        tiny_ai.clicked.connect(self.tiny_ai_suggest_selected_mapping)
        action_row.addWidget(tiny_ai)
        tiny_ai_batch = QPushButton("Tiny AI · batch review missing mappings")
        tiny_ai_batch.setToolTip(
            "Review suggestions for multiple unresolved PDF labels together. Nothing is applied "
            "unless you tick Apply and confirm; extracted values remain unverified."
        )
        tiny_ai_batch.clicked.connect(self.tiny_ai_batch_review_mappings)
        action_row.addWidget(tiny_ai_batch)
        ai_tools = QPushButton("AI models & OCR status")
        ai_tools.setToolTip("Open local OCR/model controls, model names, availability and health checks.")
        ai_tools.clicked.connect(self.open_ai_tools)
        action_row.addWidget(ai_tools)
        more = QToolButton()
        more.setText("More tools ▾")
        more.setToolTip("Optional tools for difficult PDFs, exports, reports and advanced review.")
        menu = QMenu(more)
        menu.addAction("Retry extraction with slower Urdu OCR", lambda: self.run_extraction(ocr_urdu_labels=True))
        menu.addAction("Load corrections you already verified in Excel", lambda: load_sheet_corrections(self))
        menu.addSeparator()
        menu.addAction("Export review as CSV (spreadsheet)", lambda: self.export_candidate_data("csv"))
        menu.addAction("Export review as JSON (technical data)", lambda: self.export_candidate_data("json"))
        menu.addAction("Create reconciliation report (PDF)", self.export_reconciliation)
        menu.addAction("Add reviewed values to batch register", self.append_batch_record)
        menu.addAction("Export privacy-safe learning audit (CSV)", self.export_learning_audit_csv)
        menu.addSeparator()
        menu.addAction("Set automatic acceptance threshold", self.set_field_auto_accept_threshold)
        menu.addAction("Apply safe high-confidence suggestions", self.apply_confidence_auto_accept)
        menu.addAction("Confirm this PDF form revision", self.approve_current_aof_revision)
        menu.addAction("Remember selected PDF label mapping", lambda: approve_selected_learning(self))
        menu.addAction("Find fields used by the selected Excel forms", self.discover_form_fields)
        menu.addSeparator()
        menu.addAction("Remove selected extra PDF detections from this review", self.ignore_selected_extra_detections)
        menu.addAction("Restore ignored PDF detections", self.restore_ignored_extra_detections)
        menu.addSeparator()
        menu.addAction("Keep all Excel fields unchanged", lambda: self.set_all_decisions("Keep"))
        menu.addAction("Update only changed and eligible values", self.select_changed_values_for_update)
        menu.addAction("Mark all detected Excel fields for update", lambda: self.set_all_decisions("Update"))
        menu.addAction("Clear all target values…", lambda: self.set_all_decisions("Clear"))
        menu.addAction("Choose printable Excel forms", lambda: self.nav.setCurrentRow(3))
        more.setMenu(menu)
        more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        action_row.addWidget(more)
        action_row.addStretch()
        approval = QPushButton("Continue to save review  →")
        approval.setObjectName("primaryButton")
        approval.setToolTip("Check the proposed changes before saving a new Excel workbook.")
        approval.clicked.connect(lambda: (self.refresh_approval(), self.nav.setCurrentRow(2)))
        action_row.addWidget(approval)
        box.addLayout(action_row)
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

        beginner_guide = QLabel(
            "THE SIMPLE WAY TO TEACH AOF DESK\n"
            "1. In Extract & Review, select a field and correct its value or PDF label. "
            "This teaches which Data field that printed label means.\n"
            "2. If the value is in an unusual place, select its row and use "
            "Select PDF text / area for field. Drag over the value and verify the result.\n"
            "3. To remember a different printed label, choose Remember mapping after correction. "
            "It only proposes choices; you must verify and Save learning rule.\n"
            "4. Use Test against current PDF to check a rule without changing Excel. "
            "Learning never stores the customer's extracted value."
        )
        beginner_guide.setWordWrap(True)
        beginner_guide.setObjectName("actionCard")
        beginner_guide.setStyleSheet(
            "background:#edf4ff;border:1px solid #d6e4f8;border-radius:10px;padding:12px;"
        )
        box.addWidget(beginner_guide)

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
        field_help = {
            self.alias_input: "The exact wording printed beside the value on the PDF. Example: Client Full Name.",
            self.urdu_alias_input: "Optional Urdu wording for the same printed label. It points to the same Data field.",
            self.field_input: "Choose the exact English field name from the Excel Data sheet. Do not enter the customer's value here.",
            self.form_input: "The PDF form profile. Keep the detected profile; avoid global rules unless the meaning is identical on every form.",
            self.sheet_input: "Learning is limited to the Data master sheet.",
            self.cell_input: "Optional exact Data cell. Use this when the same printed label appears for different fields.",
            self.field_type_input: "Optional format hint such as CNIC, phone, date or IBAN. It helps validation; it does not teach OCR.",
            self.operator_input: "Optional local audit label. No customer information is stored here.",
        }
        for widget in (self.alias_input, self.urdu_alias_input, self.field_input,
                       self.form_input, self.sheet_input, self.cell_input,
                       self.field_type_input, self.operator_input):
            widget.setToolTip(field_help[widget])
            editor.addWidget(widget)
        rules_box.addLayout(editor)
        rules_box.addWidget(self.allow_global_rule)

        actions = QHBoxLayout()
        action_help = {
            "Tiny AI · suggest field meaning": "Step 1 · Get possible English Data fields for the printed label. Suggestions are not saved until you verify and save.",
            "Save learning rule": "Step 2 · Save the verified printed-label → Data-field mapping for the selected form profile.",
            "Remove selected": "Delete the selected local rule. This does not change the PDF or Excel workbook.",
            "Test against current PDF": "Dry run only · check whether this rule matches the current PDF. It does not write to Excel or change the rule.",
            "Choose conflict winner": "Use only when one printed label points to multiple Data destinations. Select the correct rule first; competing rules are disabled, not deleted.",
            "Merge selected · same destination only": "Combine alternate English/Urdu spellings only when they all mean the same Data field and target cell.",
        }
        for label, callback in (
            ("Tiny AI · suggest field meaning", self.suggest_field_meaning_offline),
            ("Save learning rule", self.teach_label),
            ("Remove selected", self.remove_selected_rule),
            ("Test against current PDF", self.test_learning_rule),
            ("Choose conflict winner", self.choose_learning_conflict_winner),
            ("Merge selected · same destination only", self.merge_selected_learning_rules),
        ):
            button = QPushButton(label)
            button.setToolTip(action_help[label])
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
        scan_anchors.setToolTip(
            "Advanced · compare saved page regions with this PDF. The scan is read-only and only exact layout fingerprints qualify."
        )
        scan_anchors.clicked.connect(self.preview_saved_region_anchors)
        region_preview_actions.addWidget(scan_anchors)
        apply_anchor = QPushButton("Apply selected anchor to selected review field")
        apply_anchor.setToolTip(
            "Advanced · reuse the selected saved region for the currently selected review field. Confirm the form and field before applying."
        )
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

        engines_tab = QWidget()
        engines_box = QVBoxLayout(engines_tab)
        engines_box.addWidget(QLabel(
            "Choose which local recognition engines AOF Desk may use. Native PDF text and "
            "Tesseract remain the primary path. Optional engines provide second opinions only; "
            "they never approve or write customer values."
        ))

        self.thorough_ocr_checkbox = QCheckBox(
            "Thorough Tesseract fallback · slower, higher-resolution retry"
        )
        self.thorough_ocr_checkbox.setChecked(
            self._engine_setting_bool("engine/thorough_ocr", "AOF_OCR_THOROUGH")
        )
        engines_box.addWidget(self.thorough_ocr_checkbox)
        engines_box.addWidget(QLabel(
            "When the first OCR pass is weak, use a 360-DPI six-pass English/Urdu fallback "
            "instead of the faster two-pass fallback. This can take longer and use more memory."
        ))

        self.urdu_label_ocr_checkbox = QCheckBox(
            "Automatically verify Urdu PDF labels during NBP extraction"
        )
        self.urdu_label_ocr_checkbox.setChecked(
            self._engine_setting_bool("engine/urdu_label_ocr", "AOF_URDU_LABEL_OCR")
        )
        engines_box.addWidget(self.urdu_label_ocr_checkbox)
        engines_box.addWidget(QLabel(
            "Runs the local Urdu crop recognizer on bilingual label areas, records disagreement, "
            "and can call Indra when the Urdu reading is weak. English native PDF text remains "
            "the primary mapping source; OCR results always require review."
        ))

        self.indra_second_opinion_checkbox = QCheckBox(
            "Enable Indra multilingual second opinion for weak OCR"
        )
        self.indra_second_opinion_checkbox.setChecked(
            self._engine_setting_bool("engine/indra_second_opinion", "AOF_INDRA_SECOND_OPINION")
        )
        engines_box.addWidget(self.indra_second_opinion_checkbox)
        engines_box.addWidget(QLabel(
            "Indra is surfaced for weak-confidence Urdu-label retries and selected-area OCR. "
            "Its output is a separate review-only candidate and never replaces the primary reading. "
            "The bundled model has a modified OpenRAIL-M personal/research-use licence; "
            "keep this option within the documented personal-use boundary."
        ))

        indra_path_row = QHBoxLayout()
        self.indra_model_dir_input = QLineEdit(
            str(self.settings.value("engine/indra_model_dir", os.environ.get("AOF_INDRA_MODEL_DIR", "")) or "")
        )
        self.indra_model_dir_input.setPlaceholderText(
            "Indra model folder override · blank uses bundled model"
        )
        indra_browse = QPushButton("Browse…")
        indra_browse.clicked.connect(self.browse_indra_model_dir)
        indra_path_row.addWidget(self.indra_model_dir_input, 1)
        indra_path_row.addWidget(indra_browse)
        engines_box.addLayout(indra_path_row)

        self.lynxtsr_enabled_checkbox = QCheckBox(
            "Enable LynxTSR experimental table-structure second opinion"
        )
        self.lynxtsr_enabled_checkbox.setChecked(
            self._engine_setting_bool("engine/lynxtsr_enabled", "AOF_LYNXTSR_ENABLED")
        )
        engines_box.addWidget(self.lynxtsr_enabled_checkbox)
        engines_box.addWidget(QLabel(
            "LynxTSR predicts table cell geometry only. PyMuPDF supplies the actual text. "
            "A model grid is accepted only if it preserves at least 98% of native text tokens "
            "and improves the row structure. Strong native grids are skipped automatically; "
            "weak layouts use the model when it can improve structure safely."
        ))

        lynx_path_row = QHBoxLayout()
        self.lynxtsr_weights_input = QLineEdit(
            str(self.settings.value("engine/lynxtsr_weights", os.environ.get("AOF_LYNXTSR_WEIGHTS", "")) or "")
        )
        self.lynxtsr_weights_input.setPlaceholderText(
            "LynxTSR weights folder override · blank uses bundled weights"
        )
        lynx_browse = QPushButton("Browse…")
        lynx_browse.clicked.connect(self.browse_lynxtsr_weights)
        lynx_path_row.addWidget(self.lynxtsr_weights_input, 1)
        lynx_path_row.addWidget(lynx_browse)
        engines_box.addLayout(lynx_path_row)

        engine_actions = QHBoxLayout()
        apply_engines = QPushButton("Apply engine settings")
        apply_engines.setObjectName("primaryButton")
        apply_engines.clicked.connect(lambda: self.apply_engine_settings())
        refresh_engines = QPushButton("Refresh engine status")
        refresh_engines.clicked.connect(self.refresh_engine_status)
        engine_actions.addWidget(apply_engines)
        engine_actions.addWidget(refresh_engines)
        engine_actions.addStretch()
        engines_box.addLayout(engine_actions)

        self.engine_status_label = QLabel("Engine availability has not been checked yet.")
        self.engine_status_label.setWordWrap(True)
        self.engine_status_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        engines_box.addWidget(self.engine_status_label)
        engines_box.addStretch()
        tabs.addTab(engines_tab, "OCR & Engines")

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
        self.refresh_engine_status()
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
        generate_btn = QPushButton("Generate this form from PDF data")
        generate_btn.setObjectName("primaryButton")
        generate_btn.setToolTip("Choose exactly one form. Approved PDF values replace the matching Data cells in a new workbook copy, then only that form is exported with Excel's saved print layout.")
        generate_btn.clicked.connect(self.generate_selected_form_from_pdf)
        row.addWidget(all_btn)
        row.addWidget(none_btn)
        row.addStretch()
        row.addWidget(find_btn)
        row.addWidget(preview_btn)
        box.addLayout(row)
        box.addWidget(generate_btn)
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

