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
    "Learning and backups": """Learning stores approved label mappings and page-relative region rules only. It does not store customer values or screenshots. Export rules to move them to another PC. The Backups and recovery page can create and restore timestamped workbook backups.""",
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
