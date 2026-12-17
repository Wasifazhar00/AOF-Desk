import os

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QFrame, QPushButton

from aofdesk.ui.help_dialog import HelpCenterDialog
from aofdesk.ui.main_window import MainWindow
from aofdesk.ui.tour_dialog import GuidedTour


@pytest.fixture(scope="module")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    yield app


def test_main_window_beginner_and_advanced_navigation(qapp):
    QSettings("AOFDesk", "AOFDesk").remove("ui_mode")
    window = MainWindow()
    assert window.nav.count() == 7
    assert window.nav.isRowHidden(5)
    assert window.nav.isRowHidden(6)

    window.mode_combo.setCurrentText("Advanced")
    assert not window.nav.isRowHidden(5)
    assert not window.nav.isRowHidden(6)

    window.mode_combo.setCurrentText("Beginner")
    assert window.nav.isRowHidden(5)
    assert window.nav.isRowHidden(6)
    window.close()


def test_help_centre_search_and_no_results(qapp):
    dialog = HelpCenterDialog()
    dialog.search.setText("repeated")
    assert dialog.topics.count() == 1
    assert dialog.topics.item(0).text() == "Repeated or similar labels"

    dialog.search.setText("this topic does not exist")
    assert dialog.topics.count() == 0
    assert "No matching help topic" in dialog.viewer.toPlainText()
    dialog.close()


def test_guided_tour_has_four_workflow_steps(qapp):
    tour = GuidedTour()
    assert tour.pageIds()
    assert len(tour.pageIds()) == 4
    tour.close()

def test_dashboard_has_clear_workflow_and_safe_file_actions(qapp):
    window = MainWindow()
    dashboard = window.stack.widget(0).widget()
    assert dashboard.findChild(QFrame, "heroCard") is not None
    assert dashboard.findChild(QFrame, "actionCard") is not None
    assert dashboard.findChild(QPushButton, "primaryButton") is not None
    assert "No Excel workbook selected" in window.xlsx_label.text()
    assert "No PDF selected" in window.pdf_label.text()
    window.close()

def test_extraction_and_approval_workspaces_have_clear_actions(qapp):
    window = MainWindow()
    assert window.candidate_table.columnCount() == 9
    assert window.candidate_table.horizontalHeaderItem(0).text() == "English field"
    assert window.approval_table.columnCount() == 4
    assert window.approval_table.horizontalHeaderItem(0).text() == "Data field"
    window.close()

def test_first_run_tour_is_not_opened_for_hidden_window(qapp, monkeypatch):
    window = MainWindow()
    calls = []
    monkeypatch.setattr(window, "show_guided_tour", lambda: calls.append("shown"))

    window.offer_first_run_tour()

    assert calls == []
    window.close()
