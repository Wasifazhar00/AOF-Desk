"""Interactive PDF page viewer for manual field-region selection."""
from __future__ import annotations

import fitz
from PySide6.QtCore import Qt, QRect, QPoint, QThreadPool
from PySide6.QtGui import QPixmap, QPainter, QPen
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QScrollArea,
    QSpinBox, QSlider, QVBoxLayout,
)

from aofdesk.services.worker import Worker


class SelectionLabel(QLabel):
    """Displays a page image and returns a normalized drag-selection rectangle."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.setMouseTracking(True)
        self._origin: QPoint | None = None
        self._selection: QRect | None = None
        self._pixmap_size = None
        self._word_boxes = []

    def set_page_pixmap(self, pixmap: QPixmap, word_boxes=None):
        self._origin = None
        self._selection = None
        self._pixmap_size = pixmap.size()
        if word_boxes is not None:
            self._word_boxes = list(word_boxes)
        self.setText("")
        self.setPixmap(pixmap)
        self.setFixedSize(pixmap.size())
        self.update()

    def clear_page(self, message: str):
        self._origin = None
        self._selection = None
        self._pixmap_size = None
        self._word_boxes = []
        self.setPixmap(QPixmap())
        self.setText(message)
        self.setMinimumSize(520, 240)
        self.setFixedSize(520, 240)
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.pixmap():
            point = event.position().toPoint()
            width = max(1, self._pixmap_size.width())
            height = max(1, self._pixmap_size.height())
            for word in reversed(self._word_boxes):
                x0, y0, x1, y1 = word.get("rect", (0, 0, 0, 0))
                rect = QRect(
                    int(x0 * width), int(y0 * height),
                    max(1, int((x1 - x0) * width)),
                    max(1, int((y1 - y0) * height)),
                )
                if rect.contains(point):
                    self._origin = None
                    self._selection = rect
                    self.update()
                    return
            self._origin = point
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
        if not self._pixmap_size:
            return
        painter = QPainter(self)
        for word in self._word_boxes:
            x0, y0, x1, y1 = word.get("rect", (0, 0, 0, 0))
            rect = QRect(
                int(x0 * self._pixmap_size.width()),
                int(y0 * self._pixmap_size.height()),
                max(1, int((x1 - x0) * self._pixmap_size.width())),
                max(1, int((y1 - y0) * self._pixmap_size.height())),
            )
            painter.setPen(QPen(Qt.GlobalColor.darkGreen, 1, Qt.PenStyle.SolidLine))
            painter.drawRect(rect)
        if self._selection and not self._selection.isNull():
            painter.setPen(QPen(Qt.GlobalColor.red, 2, Qt.PenStyle.SolidLine))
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
            min(1.0, (rect.right() + 1) / width),
            min(1.0, (rect.bottom() + 1) / height),
        )


class PDFRegionDialog(QDialog):
    """Let the operator choose a PDF page and draw around the desired text."""

    def __init__(self, pdf_path: str, page_number: int | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Select PDF area for this field")
        self.resize(1050, 820)
        self.pdf_path = str(pdf_path)
        self.page_count = 0
        self._base_pixmap = None
        self._render_worker = None
        self._render_workers = {}
        self._render_request_id = 0

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(
            "Choose the page, click a recognized word or drag around the complete field value. "
            "Use a tight selection and avoid nearby fields."
        ))
        page_row = QHBoxLayout()
        page_row.addWidget(QLabel("PDF page"))
        self.page_spin = QSpinBox()
        self.page_spin.setRange(1, 1000000)
        self.page_spin.setValue(min(max(int(page_number or 1), 1), 1000000))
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
        self.image_label.clear_page("Rendering PDF preview…")
        scroll = QScrollArea()
        scroll.setWidget(self.image_label)
        scroll.setWidgetResizable(False)
        layout.addWidget(scroll, 1)
        self.status_label = QLabel("Loading PDF page in the background…")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._accept_selection)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.selection = None
        self.page_spin.valueChanged.connect(self._render_page)
        self.zoom_slider.valueChanged.connect(self._apply_zoom)
        self._render_page()

    def _render_page(self, value=None):
        if self._render_worker is not None:
            self._render_worker.cancel_token.cancel()
        self._render_request_id += 1
        request_id = self._render_request_id
        requested_index = self.page_spin.value() - 1
        self._base_pixmap = None
        self.image_label.clear_page("Rendering PDF preview…")
        self.status_label.setText("Rendering page preview in the background…")
        pdf_path = self.pdf_path

        def task(progress, cancel_token):
            cancel_token.raise_if_cancelled()
            with fitz.open(pdf_path) as document:
                count = len(document)
                if count < 1:
                    raise ValueError("The selected PDF contains no pages.")
                index = min(max(requested_index, 0), count - 1)
                page = document[index]
                pix = page.get_pixmap(
                    matrix=fitz.Matrix(160 / 72, 160 / 72), alpha=False
                )
                png = pix.tobytes("png")
                try:
                    from PIL import Image
                    from aofdesk.services.ocr import ocr_word_boxes_data
                    page_image = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                    word_boxes = ocr_word_boxes_data(page_image)
                except Exception:
                    # Clickable word selection is optional; keep drag selection working.
                    word_boxes = []
            cancel_token.raise_if_cancelled()
            return {
                "request_id": request_id, "page_count": count,
                "page_index": index, "png": png, "word_boxes": word_boxes,
            }

        worker = Worker(task)
        worker.signals.finished.connect(self._on_page_rendered)
        worker.signals.error.connect(
            lambda detail, request_id=request_id: self._on_page_render_error(detail, request_id)
        )
        worker.signals.cancelled.connect(
            lambda request_id=request_id: self._on_page_render_cancelled(request_id)
        )
        self._render_workers[request_id] = worker
        self._render_worker = worker
        QThreadPool.globalInstance().start(worker)

    def _on_page_rendered(self, result):
        request_id = result["request_id"]
        self._render_workers.pop(request_id, None)
        if request_id != self._render_request_id:
            return
        self._render_worker = None
        self.page_count = result["page_count"]
        self.page_spin.blockSignals(True)
        self.page_spin.setRange(1, self.page_count)
        self.page_spin.setValue(result["page_index"] + 1)
        self.page_spin.blockSignals(False)
        image = QPixmap()
        if not image.loadFromData(result["png"], "PNG"):
            self._on_page_render_error(
                "Could not decode the rendered PDF page image.", result["request_id"]
            )
            return
        self._word_boxes = result.get("word_boxes", [])
        self._base_pixmap = image.scaled(
            1200, 1600, Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self._apply_zoom()
        self.status_label.setText(
            f"Page {self.page_spin.value()} of {self.page_count} ready. "
            + ("Click a recognized word or drag around the complete value. "
               if self._word_boxes else "Drag around the field value; word selection is unavailable.")
        )

    def _on_page_render_error(self, detail, request_id=None):
        if request_id is not None:
            self._render_workers.pop(request_id, None)
        if request_id is not None and request_id != self._render_request_id:
            return
        self._render_worker = None
        message = str(detail).splitlines()[-1] if detail else "Unknown PDF rendering error."
        self.image_label.clear_page("Could not render this PDF page.")
        self.status_label.setText("PDF preview error: " + message)

    def _on_page_render_cancelled(self, request_id=None):
        if request_id is not None:
            self._render_workers.pop(request_id, None)
            if request_id == self._render_request_id:
                self._render_worker = None
        # A page change intentionally cancels the previous render request.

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
        self.image_label.set_page_pixmap(scaled, getattr(self, "_word_boxes", []))

    def _accept_selection(self):
        region = self.image_label.normalized_selection()
        if region is None:
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.information(
                self, "Select a field area",
                "Wait for the page preview to finish, then drag a rectangle around the text. "
                "The selected area is too small or empty.",
            )
            return
        self.selection = {
            "page_index": self.page_spin.value() - 1,
            "rect": list(region),
        }
        self.accept()

    def done(self, result):
        for worker in tuple(self._render_workers.values()):
            worker.cancel_token.cancel()
        super().done(result)
