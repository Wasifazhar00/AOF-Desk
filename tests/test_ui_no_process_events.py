from pathlib import Path


def test_main_window_does_not_force_process_events():
    source = (
        Path(__file__).resolve().parents[1]
        / "src" / "aofdesk" / "ui" / "main_window.py"
    ).read_text(encoding="utf-8")
    assert ("QApplication" + ".processEvents(") not in source
