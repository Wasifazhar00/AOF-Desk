"""Searchable, offline operator help centre."""
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QTextBrowser, QVBoxLayout


HELP_TOPICS = {
    "Simple workflow": """1. Select the Excel workbook. AOF Desk makes a protected working copy.
2. Select the completed customer PDF. The PDF is the source of current customer values.
3. Review every extracted field and compare it with the PDF.
4. Choose Update, Keep, or Clear for each destination.
5. Save to a new Excel workbook. Select the output form sheets separately.
6. Export PDF using Microsoft Excel's native print engine when available.""",
    "Progress and step navigation": """Use Back and Continue at the bottom of the app to move through the workflow. The status panel at the top changes its instructions for the selected step. During OCR, the percentage advances as scanned pages finish and the message identifies the page. For Excel operations that do not provide measurable progress, an indeterminate working indicator is shown instead of a guessed percentage. A completed bar means processing finished, not that customer values are verified. Read any What to try next message, compare extracted values with the PDF, and approve changes manually.""",
    "Excel Data sheet": """The Data sheet defines every required field and destination cell. Labels should be in the supported adjacent label/value layout (D/E, G/H, or J/K). PDF_Extractor and Labels provide alternate PDF wording and value-type hints only. They do not replace the Data field list.""",
    "Repeated or similar labels": """AOF Desk does not decide that the first repeated label belongs to one field and the second to another. Rows with shared labels are marked Ambiguous and Update is blocked. Select the exact value area for each Data destination, verify it, and optionally approve a target-specific reusable region rule.""",
    "Urdu and English OCR": """AOF Desk reads native PDF text first and uses bundled local Tesseract OCR for scanned or damaged pages. Urdu can help locate labels, but the English master Data sheet requires verified English values. OCR confidence is a review hint, not a guarantee. Always compare values with the PDF.""",
    "Manual correction": """Edit a candidate value directly in the review table. For missed or ambiguous fields, select the row and choose Select PDF area for selected field. You can also enter a verified value in column J of the AOF_Extraction sheet, save and close the workbook, then load corrections in AOF Desk. Every correction still needs Update approval.""",
    "Learning and backups": """The easiest way to teach AOF Desk is to correct a PDF label in Extract & Review, then choose Remember mapping and approve the exact Data field. This teaches the label meaning, not the customer's value.

If the value is in an unusual position, select the review row and choose Read a selected PDF area. Draw around the value, run local OCR, check the returned text, and approve a reusable region only if the page layout is correct. Region anchors are reused only when the form fingerprint matches.

Suggest field meaning · offline only offers possible Data fields. Verify the suggestion and click Save learning rule to teach it. Test against current PDF is a dry run and does not change Excel. Choose conflict winner resolves a label mapped to multiple destinations. Merge is only for alternate spellings that share the same destination.

Learning stores approved labels, form scope, optional target cells and safe page-relative region metadata. It never stores customer values or screenshots. Export rules to back them up or move them to another PC. The Backups and recovery page handles workbook backups.""",
    "What each learning tool does": """Remember mapping: the easiest training method. Correct the PDF label in the review table, then approve Remember mapping. It saves the label-to-Data-field relationship.

Read a selected PDF area: use when the value is missed, split, or placed unusually. Select the review row, draw a box around the value, inspect OCR output, and only then approve a reusable region.

Suggest field meaning · offline: asks the local matcher for possible Data fields. It does not learn by itself. Confirm the exact field and save the rule.

Save learning rule: stores the verified mapping locally for future matching forms. Test against current PDF: dry-run preview only. Scan current PDF for matching anchors: checks whether saved regions fit this page layout. Apply selected anchor: uses a matching saved region for the selected field. Choose conflict winner: disables competing mappings after you select the correct destination. Merge: combines aliases only when destination is identical.

Import / Export: make a metadata-only backup of learned rules or preview rules from another trusted PC before selectively importing. OCR engine settings are recognition options, not training; they change which local recognizers may provide review candidates.""",
    "Excel and PDF output": """The reviewed Excel workbook is saved under a new name. Native PDF export uses installed Microsoft Excel to preserve original print areas and page layout. If Excel is unavailable, AOF Desk offers an approximate reconstructed PDF only after warning you. Do not treat an approximate PDF as pixel-perfect.""",
    "Privacy and diagnostics": """PDFs and workbooks are processed locally. There is no cloud OCR or AI mode. The diagnostic report contains technical environment and OCR asset status only; it does not inspect customer files, filenames, paths, extracted values, or account details."""
}


class HelpCenterDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("AOF Desk · Offline Help Centre")
        self.resize(900, 620)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Search help topics"))
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search PDF, Urdu OCR, Data sheet, backups, repeated labels…")
        layout.addWidget(self.search)
        split = QHBoxLayout()
        self.topics = QListWidget()
        self.viewer = QTextBrowser()
        split.addWidget(self.topics, 1)
        split.addWidget(self.viewer, 3)
        layout.addLayout(split, 1)
        self.search.textChanged.connect(self.filter_topics)
        self.topics.currentTextChanged.connect(self.show_topic)
        self.filter_topics("")

    def filter_topics(self, query):
        needle = str(query or "").casefold().strip()
        current = self.topics.currentItem().text() if self.topics.currentItem() else ""
        self.topics.clear()
        for title, body in HELP_TOPICS.items():
            if not needle or needle in title.casefold() or needle in body.casefold():
                self.topics.addItem(title)
        current_row = next(
            (index for index in range(self.topics.count())
             if self.topics.item(index).text() == current),
            -1,
        )
        if current_row >= 0:
            self.topics.setCurrentRow(current_row)
        elif self.topics.count():
            self.topics.setCurrentRow(0)
        else:
            self.viewer.setPlainText("No matching help topic. Try another search.")

    def show_topic(self, title):
        if title in HELP_TOPICS:
            self.viewer.setPlainText(HELP_TOPICS[title])
