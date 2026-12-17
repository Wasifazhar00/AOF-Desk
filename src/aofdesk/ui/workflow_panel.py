"""Compact workflow progress and recovery guidance for the desktop UI."""
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFrame, QLabel, QProgressBar, QPushButton, QVBoxLayout


class WorkflowPanel(QFrame):
    """Shows honest phase progress, completion state, and actionable recovery help."""

    help_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("workflowPanel")
        self.setStyleSheet(
            "QFrame#workflowPanel{background:#ffffff;border:1px solid #dce5f1;"
            "border-radius:12px;} "
            "QLabel#workflowTitle{font-weight:700;color:#1b3152;font-size:10pt;}"
            "QLabel#workflowDetail{color:#64748b;}"
            "QLabel#workflowError{color:#8a2d2d;background:#fff1f1;"
            "border:1px solid #f0caca;border-radius:8px;padding:8px;}"
            "QProgressBar{height:10px;border:0;border-radius:5px;"
            "background:#e9eef5;text-align:center;}"
            "QProgressBar::chunk{background:#3974c6;border-radius:5px;}"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(5)
        self.title = QLabel("WORKFLOW · READY")
        self.title.setObjectName("workflowTitle")
        self.detail = QLabel("Start by selecting your Excel master workbook and completed PDF.")
        self.detail.setObjectName("workflowDetail")
        self.detail.setWordWrap(True)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.percent = QLabel("0%")
        self.percent.setObjectName("workflowDetail")
        self.error = QLabel()
        self.error.setObjectName("workflowError")
        self.error.setWordWrap(True)
        self.error.hide()
        self.help_button = QPushButton("Open step-by-step help")
        self.help_button.setObjectName("quietButton")
        self.help_button.clicked.connect(self.help_requested.emit)
        layout.addWidget(self.title)
        layout.addWidget(self.detail)
        layout.addWidget(self.progress)
        layout.addWidget(self.percent)
        layout.addWidget(self.error)
        layout.addWidget(self.help_button, 0)

    def show_step(self, title, instruction):
        self.title.setText("WORKFLOW · " + title.upper())
        self.detail.setText(instruction)
        self.error.hide()

    def update_progress(self, title, detail, value):
        self.title.setText("WORKING · " + title.upper())
        self.detail.setText(detail)
        self.progress.setValue(max(0, min(100, int(value))))
        self.percent.setText(f"{self.progress.value()}% complete")
        self.error.hide()

    def complete(self, title, detail):
        self.title.setText("COMPLETE · " + title.upper())
        self.detail.setText(detail)
        self.progress.setValue(100)
        self.percent.setText("100% complete")
        self.error.hide()

    def failed(self, title, detail, solution):
        self.title.setText("NEEDS ATTENTION · " + title.upper())
        self.detail.setText(detail)
        self.error.setText("What to try next: " + solution)
        self.error.show()
