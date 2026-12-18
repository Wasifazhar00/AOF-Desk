"""Lightweight in-place decision editor without one widget per table row."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QStyledItemDelegate


class DecisionDelegate(QStyledItemDelegate):
    """Create a compact combo editor only while a decision cell is being edited."""

    OPTIONS = ("Keep", "Update", "Clear")

    def createEditor(self, parent, option, index):
        editor = QComboBox(parent)
        editor.addItems(self.OPTIONS)
        return editor

    def setEditorData(self, editor, index):
        value = str(index.data(Qt.ItemDataRole.EditRole) or "Keep")
        position = editor.findText(value)
        editor.setCurrentIndex(max(0, position))

    def setModelData(self, editor, model, index):
        model.setData(index, editor.currentText(), Qt.ItemDataRole.EditRole)
