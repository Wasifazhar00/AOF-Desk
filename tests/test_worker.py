from aofdesk.services.worker import (
    CancelToken, OperationCancelled, ProgressEstimator, ProgressEvent, Worker,
)


def test_progress_event_percent_is_bounded():
    assert ProgressEvent("OCR", 3, 4, None, "working").percent == 75
    assert ProgressEvent("OCR", 9, 4, None, "working").percent == 100
    assert ProgressEvent("OCR", 1, 0, None, "working").percent == 0


def test_cancel_token_is_cooperative():
    token = CancelToken()
    assert not token.is_cancelled()
    token.cancel()
    assert token.is_cancelled()
    try:
        token.raise_if_cancelled()
    except OperationCancelled:
        pass
    else:
        raise AssertionError("Expected cancellation exception")


def test_progress_estimator_returns_unknown_before_first_item():
    estimator = ProgressEstimator()
    assert estimator.update(0, 10) is None


def test_worker_emits_finished_and_progress(qtbot):
    worker = Worker(lambda progress, token: (
        progress("pairing", 1, 2, None, "row 1"), "done"
    )[1])
    progress_events = []
    finished = []
    worker.signals.progress.connect(progress_events.append)
    worker.signals.finished.connect(finished.append)
    worker.run()
    assert finished == ["done"]
    assert progress_events[0].stage == "pairing"
