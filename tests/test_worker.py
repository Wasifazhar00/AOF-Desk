from aofdesk.services.worker import (
    CancelToken, OperationCancelled, ProgressEstimator, ProgressEvent, Worker,
)


def test_progress_event_percent_is_bounded():
    assert ProgressEvent("OCR", 3, 4, None, "working").percent == 75
    assert ProgressEvent("OCR", 9, 4, None, "working").percent == 100
    assert ProgressEvent("OCR", 1, 0, None, "working").percent is None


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



def test_unknown_progress_is_indeterminate_not_zero_percent():
    event = ProgressEvent("OCR", 0, 0, None, "Finding page count")
    assert event.percent is None


def test_progress_estimators_are_independent_per_stage(qtbot):
    worker = Worker(lambda progress, token: (
        progress("OCR", 1, 4, None, "page 1"),
        progress("OCR", 2, 4, None, "page 2"),
        progress("Mapping", 1, 1, None, "mapped"),
        "done",
    )[-1])
    events = []
    worker.signals.progress.connect(events.append)
    worker.run()
    assert [event.stage for event in events] == ["OCR", "OCR", "Mapping"]
    assert events[-1].percent == 100



def test_late_cancel_after_successful_task_does_not_hide_completed_result():
    token = CancelToken()
    finished = []
    cancelled = []
    worker = Worker(
        lambda progress, cancel: (cancel.cancel(), "committed")[1],
        cancel_token=token,
    )
    worker.signals.finished.connect(finished.append)
    worker.signals.cancelled.connect(lambda: cancelled.append(True))

    worker.run()

    assert finished == ["committed"]
    assert cancelled == []
