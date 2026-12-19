"""Offline multilingual Indra OCR second-opinion engine.

The full default model is licensed for personal/research use under the upstream
modified OpenRAIL-M model licence. It is bundled only for this personal-use app.
All OCR candidates remain review-only; the runtime never downloads models.
"""
from __future__ import annotations

from functools import lru_cache
from importlib import metadata
import os
from pathlib import Path

from aofdesk.services.asset_integrity import bundled_root

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

_CANDIDATE_COUNT = 0

MODEL_FILES = (
    "det.onnx", "rec.onnx", "order.onnx", "meta.json",
    "rec_cjk.onnx", "rec_rtl.onnx", "rec_world.onnx", "rec_hw.onnx",
    "hw.onnx", "script.onnx", "rotcls.onnx", "tsr_refine.onnx",
    "lm.npz", "lm_cjk.npz", "lm_world.npz", "LICENSE", "PERSONAL_USE_NOTICE.txt",
)


def indra_model_dir() -> Path:
    override = os.environ.get("AOF_INDRA_MODEL_DIR", "").strip()
    return Path(override).expanduser().resolve() if override else bundled_root() / "models" / "indra_default"


def indra_status() -> dict:
    folder = indra_model_dir()
    missing = [name for name in MODEL_FILES if not (folder / name).is_file()]
    try:
        version = metadata.version("indra-ocr")
    except metadata.PackageNotFoundError:
        version = None
    try:
        ort_version = metadata.version("onnxruntime")
    except metadata.PackageNotFoundError:
        ort_version = None
    return {
        "package_version": version,
        "onnxruntime_version": ort_version,
        "model_variant": "default multilingual v1.2.0",
        "model_directory_found": folder.is_dir(),
        "model_files_found": not missing,
        "missing_model_files": missing,
        "scope": "Multilingual printed text and handwriting, including Urdu; math models excluded",
        "runtime_loaded": _load_converter.cache_info().currsize > 0,
        "successful_candidates": _CANDIDATE_COUNT,
        "license": "Modified OpenRAIL-M; personal/research use; see bundled LICENSE",
    }


@lru_cache(maxsize=1)
def _load_converter(folder: str):
    import indra_ocr
    return indra_ocr.load(
        path=folder, variant="default", threads=2, mode="ocr", math=False
    )


def run_indra_second_opinion(image, source_text: str = "") -> dict:
    """Read a selected page/region as a multilingual candidate; never replace primary OCR."""
    folder = indra_model_dir()
    missing = [name for name in MODEL_FILES if not (folder / name).is_file()]
    if missing:
        return {
            "status": "unavailable",
            "reason": "Bundled Indra multilingual model files are missing: " + ", ".join(missing),
        }
    try:
        import numpy as np
        converter = _load_converter(str(folder))
        gray = np.ascontiguousarray(np.asarray(image.convert("L"), dtype=np.uint8))
        page = converter.ocr(gray)
        lines = []
        confidences = []
        for line in getattr(page, "lines", []) or []:
            text = str(getattr(line, "text", "") or "").strip()
            if not text:
                continue
            try:
                confidence = float(getattr(line, "conf", 0.0))
            except (TypeError, ValueError):
                confidence = 0.0
            box = getattr(line, "box", None)
            lines.append({
                "text": text,
                "bbox_pixels": list(box) if box is not None else None,
                "confidence_raw": confidence,
            })
            confidences.append(confidence)
        text = str(getattr(page, "text", "") or "").strip()
        if not text:
            text = "\n".join(item["text"] for item in lines)
        if not text:
            return {"status": "empty", "engine": "Indra OCR 1.3.1 multilingual"}
        global _CANDIDATE_COUNT
        _CANDIDATE_COUNT += 1
        return {
            "status": "candidate",
            "engine": "Indra OCR 1.3.1 multilingual",
            "text": text,
            "lines": lines,
            "mean_confidence_raw": sum(confidences) / len(confidences) if confidences else None,
            "review_required": True,
            "replaces_primary_ocr": False,
            "source_text_was_empty": not bool(source_text.strip()),
        }
    except Exception as exc:
        return {
            "status": "error",
            "engine": "Indra OCR multilingual",
            "reason": f"{type(exc).__name__}: {str(exc)[:240]}",
        }
