from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QFileDialog, QTableWidget, QTableWidgetItem, QMessageBox,
    QStackedWidget, QListWidget, QSplitter
)
from aofdesk.services.pdf_reader import extract_pdf
from aofdesk.services.workbook import inspect_workbook


STYLE = """
QMainWindow, QWidget { background: #f4f6fa; color: #172033; font-family: Segoe UI; font-size: 10pt; }
QLabel#brand { font-size: 20pt; font-weight: 700; color: #14213d; }
QLabel#muted { color: #68758a; }
QPushButton { background: #ffffff; border: 1px solid #dce2ec; border-radius: 8px; padding: 9px 14px; }
QPushButton:hover { background: #edf3ff; border-color: #8ba9e8; }
QTableWidget { background: white; border: 1px solid #e0e5ee; border-radius: 10px; gridline-color: #edf0f5; }
QHeaderView::section { background: #edf1f7; padding: 8px; border: 0; font-weight: 600; }
QListWidget { background: white; border: 1px solid #e0e5ee; border-radius: 10px; padding: 8px; }
"""


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("AOF Desk")
        self.resize(1180, 760)
        self.workbook_path = None
        self.pdf_path = None
        self.setStyleSheet(STYLE)

        root = QWidget()
        layout = QVBoxLayout(root)
        header = QHBoxLayout()
        brand = QLabel("AOF Desk")
        brand.setObjectName("brand")
        subtitle = QLabel("Offline document intelligence")
        subtitle.setObjectName("muted")
        header.addWidget(brand)
        header.addWidget(subtitle)
        header.addStretch()
        self.status = QLabel("Ready · Windows 11")
        self.status.setObjectName("muted")
        header.addWidget(self.status)
        layout.addLayout(header)

        split = QSplitter()
        self.nav = QListWidget()
        self.nav.addItems(["1  Import files", "2  Extract data", "3  Review changes",
                           "4  Select forms", "5  Preview & print"])
        self.nav.setFixedWidth(205)
        self.pages = QStackedWidget()
        self.pages.addWidget(self._import_page())
        self.pages.addWidget(self._placeholder("Extraction", "Import a PDF to inspect its text layer. Image-only pages will use the bundled OCR engine when integrated."))
        self.pages.addWidget(self._placeholder("Review changes", "Every field will offer Update, Keep, and Clear. Conflicting customer identifiers block bulk updates."))
        self.pages.addWidget(self._placeholder("Select forms", "Choose the workbook sheets to include in your output."))
        self.pages.addWidget(self._placeholder("Preview & print", "Preview selected sheets, export PDF, or print."))
        self.nav.currentRowChanged.connect(self.pages.setCurrentIndex)
        self.nav.setCurrentRow(0)
        split.addWidget(self.nav)
        split.addWidget(self.pages)
        layout.addWidget(split)
        self.setCentralWidget(root)

    def _import_page(self):
        page = QWidget()
        box = QVBoxLayout(page)
        title = QLabel("Start with your existing files")
        title.setObjectName("brand")
        box.addWidget(title)
        box.addWidget(QLabel("Your original files are never edited in place."))
        row = QHBoxLayout()
        self.xlsx_label = QLabel("No Excel workbook selected")
        xbtn = QPushButton("Choose Excel workbook")
        xbtn.clicked.connect(self.choose_workbook)
        row.addWidget(xbtn)
        row.addWidget(self.xlsx_label, 1)
        box.addLayout(row)
        row2 = QHBoxLayout()
        self.pdf_label = QLabel("No PDF selected")
        pbtn = QPushButton("Choose filled PDF")
        pbtn.clicked.connect(self.choose_pdf)
        row2.addWidget(pbtn)
        row2.addWidget(self.pdf_label, 1)
        box.addLayout(row2)
        box.addWidget(QLabel("Workbook structure"))
        self.summary = QTableWidget(0, 4)
        self.summary.setHorizontalHeaderLabels(["Sheet", "Rows", "Columns", "Merged cells"])
        self.summary.horizontalHeader().setStretchLastSection(True)
        box.addWidget(self.summary, 1)
        self.pdf_summary = QLabel("PDF extraction summary will appear here.")
        self.pdf_summary.setWordWrap(True)
        box.addWidget(self.pdf_summary)
        return page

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
        path, _ = QFileDialog.getOpenFileName(self, "Select Excel workbook", "", "Excel (*.xlsx *.xlsm)")
        if not path:
            return
        try:
            info = inspect_workbook(path)
            self.workbook_path = Path(path)
            self.xlsx_label.setText(self.workbook_path.name)
            self.summary.setRowCount(len(info["sheets"]))
            for r, sheet in enumerate(info["sheets"]):
                values = [sheet["name"], sheet["rows"], sheet["columns"], sheet["merged_ranges"]]
                for c, value in enumerate(values):
                    self.summary.setItem(r, c, QTableWidgetItem(str(value)))
            self.status.setText(f"Loaded {len(info['sheets'])} sheets")
        except Exception as exc:
            QMessageBox.critical(self, "Workbook error", str(exc))

    def choose_pdf(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select filled PDF", "", "PDF files (*.pdf)")
        if not path:
            return
        try:
            pages = extract_pdf(path)
            self.pdf_path = Path(path)
            self.pdf_label.setText(self.pdf_path.name)
            total_words = sum(p.word_count for p in pages)
            scanned = sum(p.is_scanned for p in pages)
            self.pdf_summary.setText(
                f"{len(pages)} pages · {total_words} native PDF words · "
                f"{scanned} pages flagged for OCR fallback. Text is not treated as verified data."
            )
            self.status.setText("PDF inspected")
        except Exception as exc:
            QMessageBox.critical(self, "PDF error", str(exc))


def main():
    app = QApplication([])
    app.setApplicationName("AOF Desk")
    window = MainWindow()
    window.show()
    app.exec()
