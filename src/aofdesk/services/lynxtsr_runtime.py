"""Offline LynxTSR inference bridge using the bundled CPU model by default.

The model is loaded from the verified local distribution or an explicit local
override. No network fallback is permitted. PyMuPDF remains authoritative for
text and PDF-point coordinates.
"""
from __future__ import annotations

import hashlib
import os
from functools import lru_cache
from importlib import metadata
from pathlib import Path
from typing import Iterable, Sequence

from aofdesk.services.lynxtsr_adapter import GridCell, GridResult, adapt_structure_grid
from aofdesk.services.asset_integrity import bundled_root

# Third-party model loaders must remain offline even if a local asset is missing.
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")


_USE_COUNT = 0


class LynxTSRUnavailable(RuntimeError):
    """The optional runtime or local model files are unavailable."""


def default_weights_dir() -> Path:
    """Find the bundled offline model; an explicit local override is supported."""
    override = os.environ.get("AOF_LYNXTSR_WEIGHTS", "").strip()
    return Path(override).expanduser().resolve() if override else bundled_root() / "models" / "lynxtsr"


def runtime_status() -> dict:
    folder = default_weights_dir()
    try:
        package_version = metadata.version("lynxtsr")
    except metadata.PackageNotFoundError:
        package_version = None
    try:
        onnxruntime_version = metadata.version("onnxruntime")
    except metadata.PackageNotFoundError:
        onnxruntime_version = None
    return {
        "package_version": package_version,
        "onnxruntime_version": onnxruntime_version,
        "model_files_found": all(
            (folder / name).is_file() for name in ("eyes_splitter.onnx", "head.onnx")
        ),
        "runtime_loaded": _load_reader.cache_info().currsize > 0,
        "successful_table_calls": _USE_COUNT,
        "mode": "CPU table structure; native PyMuPDF text remains authoritative",
    }


def _weights_fingerprint(folder: Path) -> str:
    digest = hashlib.sha256()
    for name in ("eyes_splitter.onnx", "head.onnx"):
        path = folder / name
        if not path.is_file():
            raise LynxTSRUnavailable(
                f"Missing local LynxTSR weight: {path}. Runtime downloads are disabled."
            )
        file_hash = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                file_hash.update(chunk)
        digest.update(name.encode("utf-8"))
        digest.update(file_hash.hexdigest().encode("ascii"))
    return digest.hexdigest()


@lru_cache(maxsize=2)
def _load_reader(folder: str, model_hash: str):
    try:
        from lynxtsr import TableReader
    except ImportError as exc:
        raise LynxTSRUnavailable(
            "The LynxTSR runtime is missing from this installation; reinstall the complete AOF Desk package."
        ) from exc
    return TableReader(weights=Path(folder), device="cpu", build="fp32")


def recognize_table_grid(
    image,
    native_words: Iterable[Sequence],
    *,
    crop_size: tuple[int, int],
    pdf_crop_bbox: Sequence[float],
    weights_dir: str | Path | None = None,
) -> GridResult:
    """Run LynxTSR structure-only inference on one upright table crop.

    image is a PIL image or uint8 OpenCV array. native_words are PyMuPDF
    word tuples in PDF points. No LynxOCR or other text recognition is run.
    The caller must render the crop and express crop_size in image pixels.
    """
    folder = Path(weights_dir).expanduser().resolve() if weights_dir else default_weights_dir()
    model_hash = _weights_fingerprint(folder)
    # Cache the CPU model across all table crops in this application session.
    # The model fingerprint is part of the cache key, so changed weights reload.
    reader = _load_reader(str(folder), model_hash)
    table = reader.read(image)
    global _USE_COUNT
    _USE_COUNT += 1
    predicted_rows: list[list[GridCell]] = [
        [] for _ in range(int(table.n_rows))
    ]
    for cell in table.cells:
        predicted_rows[int(cell.row)].append(
            GridCell(
                bbox=tuple(float(value) for value in cell.box),
                row_span=int(cell.row_span),
                col_span=int(cell.col_span),
                row_index=int(cell.row),
                col_index=int(cell.col),
            )
        )
    for row in predicted_rows:
        row.sort(key=lambda item: item.bbox[0])

    return adapt_structure_grid(
        predicted_rows,
        native_words,
        crop_size=crop_size,
        pdf_crop_bbox=pdf_crop_bbox,
        engine_version="lynxtsr-0.2.0",
        model_sha256=model_hash,
    )
