"""Short first-run workflow tour for non-technical operators."""
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWizard, QWizardPage


class GuidedTour(QWizard):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("AOF Desk · Guided tour")
        self.setWizardStyle(QWizard.WizardStyle.ModernStyle)
        self.setMinimumSize(680, 430)
        self.setOption(QWizard.WizardOption.NoBackButtonOnStartPage, True)
        self._add_page(
            "1. Start safely",
            "Choose your existing Excel workbook first. AOF Desk creates a separate working copy and a safety backup. "
            "Your original workbook and PDF are not edited in place. You do not need to upload or send files anywhere."
        )
        self._add_page(
            "2. Select the filled PDF",
            "Choose the completed customer's PDF. AOF Desk reads selectable PDF text and uses bundled English/Urdu OCR "
            "locally for scanned pages. The PDF supplies customer values; the Excel Data sheet supplies required fields."
        )
        self._add_page(
            "3. Review every field",
            "Compare each value with the PDF. Update writes a verified value, Keep leaves the Data cell unchanged, "
            "and Clear empties it only when you explicitly choose it. Missing, suspicious, and repeated labels need "
            "your attention. AOF Desk never guesses which repeated label belongs to which field."
        )
        self._add_page(
            "4. Save and export",
            "Save reviewed changes as a new Excel workbook. Then select the form sheets you need. PDF export uses "
            "Microsoft Excel's native print engine when available; an approximate PDF is offered only with a warning."
        )

    def _add_page(self, title, body):
        page = QWizardPage()
        page.setTitle(title)
        layout = QVBoxLayout(page)
        label = QLabel(body)
        label.setWordWrap(True)
        label.setMinimumHeight(150)
        layout.addWidget(label)
        layout.addStretch()
        self.addPage(page)
