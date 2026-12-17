import os

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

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
