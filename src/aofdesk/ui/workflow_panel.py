"""Compact workflow status, live progress, and recovery guidance."""
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFrame, QLabel, QProgressBar, QPushButton, QVBoxLayout, QHBoxLayout,
)


class WorkflowPanel(QFrame):
    """Shows current workflow guidance and honest progress without blocking the UI."""

    help_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("workflowPanel")
        self.setStyleSheet(
            "QFrame#workflowPanel{background:#ffffff;border:1px solid #dce5f1;"
            "border-radius:12px;} "
            "QLabel#workflowTitle{font-weight:700;color:#1b3152;font-size:10pt;}"
            "QLabel#workflowDetail{color:#64748b;}"
            "QLabel#workflowPercent{color:#2459a6;font-weight:700;}"
            "QLabel#workflowError{color:#8a2d2d;background:#fff1f1;"
            "border:1px solid #f0caca;border-radius:8px;padding:8px;}"
            "QProgressBar{height:9px;border:0;border-radius:4px;"
            "background:#e9eef5;text-align:center;}"
            "QProgressBar::chunk{background:#3974c6;border-radius:4px;}"
            "QPushButton#workflowHelp{background:transparent;border:0;color:#2459a6;"
            "padding:3px 5px;font-weight:600;text-align:right;}"
            "QPushButton#workflowHelp:hover{color:#163d78;text-decoration:underline;}"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 9, 14, 9)
        layout.setSpacing(5)

        header = QHBoxLayout()
        self.title = QLabel("WORKFLOW · READY")
        self.title.setObjectName("workflowTitle")
        self.percent = QLabel("0%")
        self.percent.setObjectName("workflowPercent")
        header.addWidget(self.title, 1)
        header.addWidget(self.percent, 0)
        layout.addLayout(header)

        self.detail = QLabel(
            "Start by selecting your Excel master workbook and completed PDF."
        )
        self.detail.setObjectName("workflowDetail")
        self.detail.setWordWrap(True)
        layout.addWidget(self.detail)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        layout.addWidget(self.progress)

        self.error = QLabel()
        self.error.setObjectName("workflowError")
        self.error.setWordWrap(True)
        self.error.hide()
        layout.addWidget(self.error)

        footer = QHBoxLayout()
        footer.addStretch()
        self.help_button = QPushButton("Step-by-step help  →")
        self.help_button.setObjectName("workflowHelp")
        self.help_button.clicked.connect(self.help_requested.emit)
        footer.addWidget(self.help_button)
        layout.addLayout(footer)

    def show_step(self, title, instruction):
        self.title.setText("WORKFLOW · " + title.upper())
        self.title.setStyleSheet("")
        self.detail.setText(instruction)
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.percent.setText("Ready")
        self.error.hide()

    def set_busy(self, title, detail):
        """Use an indeterminate bar when the underlying operation has no measurable units."""
        self.title.setText("WORKING · " + title.upper())
        self.title.setStyleSheet("")
        self.detail.setText(detail)
        self.progress.setRange(0, 100)
        self.progress.setValue(3)
        self.percent.setText("Starting · 3%")
        self.error.hide()

    def update_progress(self, title, detail, value):
        self.title.setText("WORKING · " + title.upper())
        self.title.setStyleSheet("")
        self.detail.setText(detail)
        self.progress.setRange(0, 100)
        self.progress.setValue(max(0, min(100, int(value))))
        self.percent.setText(f"{self.progress.value()}%")
        self.error.hide()

    def complete(self, title, detail):
        self.title.setText("COMPLETE · " + title.upper())
        self.title.setStyleSheet("")
        self.detail.setText(detail)
        self.progress.setRange(0, 100)
        self.progress.setValue(100)
        self.percent.setText("100%")
        self.error.hide()

    def attention(self, title, detail, solution):
        """Show a completed operation that still needs operator review."""
        self.title.setText("REVIEW NEEDED · " + title.upper())
        self.title.setStyleSheet("color:#92520b;")
        self.detail.setText(detail)
        self.progress.setRange(0, 100)
        self.progress.setValue(100)
        self.percent.setText("Complete · review")
        self.error.setStyleSheet(
            "color:#835414;background:#fff8e8;border:1px solid #efd8a7;"
            "border-radius:8px;padding:8px;"
        )
        self.error.setText("NEXT ACTION\n" + solution)
        self.error.show()

    def failed(self, title, detail, solution):
        self.title.setText("NEEDS ATTENTION · " + title.upper())
        self.title.setStyleSheet("color:#9b3030;")
        self.detail.setText(detail)
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.percent.setText("Not complete")
        self.error.setStyleSheet("")
        self.error.setText("WHAT TO TRY NEXT\n" + solution)
        self.error.show()
