import threading

from aofdesk.services import ocr


def test_ocr_reports_each_page_completion_on_calling_thread(monkeypatch):
    def fake_page(_path, index, _languages):
        return {"text": f"page-{index}", "mean_word_confidence": 90}

    monkeypatch.setattr(ocr, "ocr_pdf_page_data", fake_page)
    events = []
    caller_thread = threading.get_ident()
    callback_threads = []

    def report(done, total, index, ok):
        callback_threads.append(threading.get_ident())
        events.append((done, total, index, ok))

    results, errors = ocr.ocr_pdf_pages_data(
        "sample.pdf", [0, 1, 2], max_workers=2,
        progress_callback=report,
    )

    assert len(results) == 3
    assert errors == {}
    assert set(callback_threads) == {caller_thread}
    assert [event[0] for event in events] == [1, 2, 3]
    assert all(event[1] == 3 and event[3] for event in events)
    assert {event[2] for event in events} == {0, 1, 2}


def test_ocr_reports_failed_pages_without_stopping_other_pages(monkeypatch):
    def fake_page(_path, index, _languages):
        if index == 1:
            raise RuntimeError("simulated OCR failure")
        return {"text": f"page-{index}", "mean_word_confidence": 90}

    monkeypatch.setattr(ocr, "ocr_pdf_page_data", fake_page)
    events = []
    results, errors = ocr.ocr_pdf_pages_data(
        "sample.pdf", [0, 1, 2], max_workers=2,
        progress_callback=lambda done, total, index, ok: events.append(
            (done, total, index, ok)
        ),
    )

    assert set(results) == {0, 2}
    assert "simulated OCR failure" in errors[1]
    assert len(events) == 3
    assert sum(not event[3] for event in events) == 1
