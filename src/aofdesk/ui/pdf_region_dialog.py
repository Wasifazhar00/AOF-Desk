"""Interactive PDF page viewer for manual field-region selection."""
from __future__ import annotations

import fitz
from PySide6.QtCore import Qt, QRect, QPoint
from PySide6.QtGui import QPixmap, QPainter, QPen
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QScrollArea,
    QSpinBox, QSlider, QVBoxLayout,
)


class SelectionLabel(QLabel):
    """Displays a page image and returns a normalized drag-selection rectangle."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.setMouseTracking(True)
        self._origin: QPoint | None = None
        self._selection: QRect | None = None
        self._pixmap_size = None

    def set_page_pixmap(self, pixmap: QPixmap):
        self._origin = None
        self._selection = None
        self._pixmap_size = pixmap.size()
        self.setPixmap(pixmap)
        self.setFixedSize(pixmap.size())
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.pixmap():
            self._origin = event.position().toPoint()
            self._selection = QRect(self._origin, self._origin)
            self.update()

    def mouseMoveEvent(self, event):
        if self._origin is not None:
            self._selection = QRect(self._origin, event.position().toPoint()).normalized()
            self.update()

    def mouseReleaseEvent(self, event):
        if self._origin is not None and event.button() == Qt.MouseButton.LeftButton:
            self._selection = QRect(self._origin, event.position().toPoint()).normalized()
            self._origin = None
            self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._selection and not self._selection.isNull():
            painter = QPainter(self)
            pen = QPen(Qt.GlobalColor.red, 2, Qt.PenStyle.SolidLine)
            painter.setPen(pen)
            painter.drawRect(self._selection)
            painter.end()

    def normalized_selection(self):
        if not self._selection or not self._pixmap_size:
            return None
        rect = self._selection.normalized().intersected(self.rect())
        if rect.width() < 8 or rect.height() < 8:
            return None
        width = max(1, self._pixmap_size.width())
        height = max(1, self._pixmap_size.height())
        return (
            rect.left() / width,
            rect.top() / height,
            rect.right() / width,
            rect.bottom() / height,
        )


class PDFRegionDialog(QDialog):
    """Let the operator choose a PDF page and draw around the desired text."""

    def __init__(self, pdf_path: str, page_number: int | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Select PDF area for this field")
        self.resize(1050, 820)
        self.pdf_path = str(pdf_path)
        with fitz.open(self.pdf_path) as document:
            self.page_count = len(document)
        if self.page_count < 1:
            raise ValueError("The selected PDF contains no pages.")

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(
            "Choose the page, then drag a rectangle around the field value. "
            "Select the value only where possible; do not include nearby fields."
        ))
        page_row = QHBoxLayout()
        page_row.addWidget(QLabel("PDF page"))
        self.page_spin = QSpinBox()
        self.page_spin.setRange(1, self.page_count)
        self.page_spin.setValue(min(max(int(page_number or 1), 1), self.page_count))
        page_row.addWidget(self.page_spin)
        page_row.addWidget(QLabel("Zoom"))
        self.zoom_slider = QSlider(Qt.Orientation.Horizontal)
        self.zoom_slider.setRange(50, 200)
        self.zoom_slider.setSingleStep(10)
        self.zoom_slider.setValue(100)
        self.zoom_slider.setMaximumWidth(180)
        page_row.addWidget(self.zoom_slider)
        self.zoom_label = QLabel("100%")
        page_row.addWidget(self.zoom_label)
        page_row.addStretch(1)
        layout.addLayout(page_row)

        self.image_label = SelectionLabel()
        scroll = QScrollArea()
        scroll.setWidget(self.image_label)
        scroll.setWidgetResizable(False)
        layout.addWidget(scroll, 1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._accept_selection)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.selection = None
        self._base_pixmap = None
        self.page_spin.valueChanged.connect(self._render_page)
        self.zoom_slider.valueChanged.connect(self._apply_zoom)
        self._render_page()

    def _render_page(self):
        with fitz.open(self.pdf_path) as document:
            page = document[self.page_spin.value() - 1]
            pix = page.get_pixmap(matrix=fitz.Matrix(160 / 72, 160 / 72), alpha=False)
            image = QPixmap()
            image.loadFromData(pix.tobytes("png"))
        self._base_pixmap = image.scaled(
            1200, 1600, Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self._apply_zoom()

    def _apply_zoom(self, value=None):
        if self._base_pixmap is None:
            return
        zoom = self.zoom_slider.value()
        self.zoom_label.setText(str(zoom) + "%")
        scaled = self._base_pixmap.scaled(
            max(1, int(self._base_pixmap.width() * zoom / 100)),
            max(1, int(self._base_pixmap.height() * zoom / 100)),
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.image_label.set_page_pixmap(scaled)

    def _accept_selection(self):
        region = self.image_label.normalized_selection()
        if region is None:
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.information(
                self, "Select a field area",
                "Drag a rectangle around the text first. The selected area is too small or empty.",
            )
            return
        self.selection = {
            "page_index": self.page_spin.value() - 1,
            "rect": list(region),
        }
        self.accept()
