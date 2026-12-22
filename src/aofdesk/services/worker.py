"""Reusable Qt worker and progress primitives for responsive offline operations."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import threading
import time
import traceback
from typing import Any, Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, Signal, Slot


@dataclass(frozen=True)
class ProgressEvent:
    stage: str
    current: int
    total: int
    eta_seconds: float | None
    message: str

    @property
    def percent(self) -> int | None:
        # Unknown totals are genuinely indeterminate; 0% falsely suggests a stalled task.
        if self.total <= 0:
            return None
        return max(0, min(100, round(self.current * 100 / self.total)))


class CancelToken:
    """Thread-safe cooperative cancellation token checked between work units."""

    def __init__(self) -> None:
        self._event = threading.Event()

    def cancel(self) -> None:
        self._event.set()

    def is_cancelled(self) -> bool:
        return self._event.is_set()

    def raise_if_cancelled(self) -> None:
        if self.is_cancelled():
            raise OperationCancelled("Operation cancelled by operator.")


class OperationCancelled(Exception):
    """Raised when a cooperative worker observes cancellation."""


class ProgressEstimator:
    """EMA of recent per-item durations; emits unknown ETA until work exists."""

    def __init__(self, alpha: float = 0.25, history: int = 12) -> None:
        self.alpha = alpha
        self._durations: deque[float] = deque(maxlen=history)
        self._ema: float | None = None
        self._last = time.monotonic()

    def update(self, current: int, total: int) -> float | None:
        now = time.monotonic()
        if current > 0:
            duration = max(0.0, now - self._last)
            self._durations.append(duration)
            self._ema = duration if self._ema is None else (
                self.alpha * duration + (1 - self.alpha) * self._ema
            )
        self._last = now
        if self._ema is None or total <= current:
            return 0.0 if total > 0 and current >= total else None
        return max(0.0, self._ema * (total - current))


class WorkerSignals(QObject):
    progress = Signal(object)
    finished = Signal(object)
    error = Signal(str)
    cancelled = Signal()


class Worker(QRunnable):
    """Run task(progress_cb, cancel_token) away from the GUI thread."""

    def __init__(self, task: Callable, *, cancel_token: CancelToken | None = None) -> None:
        super().__init__()
        self.task = task
        self.cancel_token = cancel_token or CancelToken()
        self.signals = WorkerSignals()
        self._estimators: dict[str, ProgressEstimator] = {}

    @Slot()
    def run(self) -> None:
        def progress(stage: str, current: int, total: int,
                     eta_seconds: float | None = None, message: str = "") -> None:
            eta = eta_seconds
            if eta is None and int(total) > 0:
                estimator = self._estimators.setdefault(str(stage), ProgressEstimator())
                eta = estimator.update(int(current), int(total))
            self.signals.progress.emit(ProgressEvent(
                str(stage), int(current), int(total), eta, str(message)
            ))

        try:
            self.cancel_token.raise_if_cancelled()
            # Tasks observe cancellation at safe checkpoints. Once a task has
            # returned successfully, a late Cancel click must not misreport a
            # committed file operation as cancelled.
            result = self.task(progress, self.cancel_token)
            self.signals.finished.emit(result)
        except OperationCancelled:
            self.signals.cancelled.emit()
        except Exception:
            self.signals.error.emit(traceback.format_exc())


class ProgressController(QObject):
    """Owns a QThreadPool and coalesces progress updates to at most 20 Hz."""

    progress_changed = Signal(object)
    operation_finished = Signal(object)
    operation_failed = Signal(str)
    operation_cancelled = Signal()

    def __init__(self, parent: QObject | None = None,
                 pool: QThreadPool | None = None) -> None:
        super().__init__(parent)
        self.pool = pool or QThreadPool.globalInstance()
        self._pending: ProgressEvent | None = None
        self._worker: Worker | None = None
        self._timer = QTimer(self)
        self._timer.setInterval(50)
        self._timer.timeout.connect(self._flush_progress)

    def start(self, task: Callable) -> Worker:
        if self._worker is not None:
            raise RuntimeError("A background operation is already active.")
        worker = Worker(task)
        worker.signals.progress.connect(self._queue_progress)
        worker.signals.finished.connect(self._on_finished)
        worker.signals.error.connect(self._on_error)
        worker.signals.cancelled.connect(self._on_cancelled)
        self._worker = worker
        self._timer.start()
        self.pool.start(worker)
        return worker

    @property
    def is_running(self) -> bool:
        """Whether a background task currently owns the worker slot."""
        return self._worker is not None

    def cancel(self) -> None:
        if self._worker is not None:
            self._worker.cancel_token.cancel()

    @Slot(object)
    def _queue_progress(self, event: ProgressEvent) -> None:
        self._pending = event

    @Slot()
    def _flush_progress(self) -> None:
        if self._pending is not None:
            event, self._pending = self._pending, None
            self.progress_changed.emit(event)

    def _finish(self) -> None:
        self._timer.stop()
        self._flush_progress()
        self._worker = None

    @Slot(object)
    def _on_finished(self, result: Any) -> None:
        self._finish()
        self.operation_finished.emit(result)

    @Slot(str)
    def _on_error(self, detail: str) -> None:
        self._finish()
        self.operation_failed.emit(detail)

    @Slot()
    def _on_cancelled(self) -> None:
        self._finish()
        self.operation_cancelled.emit()
