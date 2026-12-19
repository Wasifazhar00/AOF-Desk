"""Offline Indra Tiny second-opinion OCR.

The bundled Tiny weights are Apache-2.0 and Latin-only. Urdu remains with the
existing Tesseract/native-PDF pipeline. The multilingual default Indra weights
are intentionally not redistributed because they carry a separate restrictive
model licence; no runtime model downloads are allowed.
"""
from __future__ import annotations

from functools import lru_cache
from importlib import metadata
import os
from pathlib import Path


from aofdesk.services.asset_integrity import bundled_root

# Prevent Hugging Face model fallback or telemetry from the installed app.
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

_CANDIDATE_COUNT = 0

MODEL_FILES = (
    "det.onnx", "rec.onnx", "order.onnx", "orient.onnx", "tsr_rel.onnx", "tsr_split.onnx", "meta.json", "table_verify.json",
)


def indra_model_dir() -> Path:
    override = os.environ.get("AOF_INDRA_MODEL_DIR", "").strip()
    return Path(override).expanduser().resolve() if override else bundled_root() / "models" / "indra_tiny"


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
        "model_variant": "tiny",
        "model_directory_found": folder.is_dir(),
        "model_files_found": not missing,
        "missing_model_files": missing,
        "scope": "Latin-script printed OCR and layout; not Urdu OCR",
        "runtime_loaded": _load_converter.cache_info().currsize > 0,
        "successful_candidates": _CANDIDATE_COUNT,
    }


def _contains_urdu(text: str) -> bool:
    return any(
        0x0600 <= ord(char) <= 0x06FF
        or 0x0750 <= ord(char) <= 0x077F
        or 0xFB50 <= ord(char) <= 0xFDFF
        or 0xFE70 <= ord(char) <= 0xFEFF
        for char in text
    )


@lru_cache(maxsize=1)
def _load_converter(folder: str):
    import indra_ocr
    return indra_ocr.load(path=folder, variant="tiny", threads=2, mode="ocr", math=False)


def run_indra_second_opinion(image, source_text: str = "") -> dict:
    """Read a Latin-only region as a review candidate; never replace primary OCR."""
    if _contains_urdu(source_text):
        return {"status": "skipped", "reason": "Indra Tiny is Latin-only; Urdu remains with Urdu OCR."}
    if not source_text.strip():
        return {"status": "skipped", "reason": "No Latin-script OCR evidence; avoid applying the Latin-only model to unknown script."}
    folder = indra_model_dir()
    missing = [name for name in MODEL_FILES if not (folder / name).is_file()]
    if missing:
        return {
            "status": "unavailable",
            "reason": "Bundled Indra Tiny model files are missing: " + ", ".join(missing),
        }
    try:
        converter = _load_converter(str(folder))
        import numpy as np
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
            return {"status": "empty", "engine": "Indra OCR Tiny 1.3.1"}
        global _CANDIDATE_COUNT
        _CANDIDATE_COUNT += 1
        return {
            "status": "candidate",
            "engine": "Indra OCR Tiny 1.3.1",
            "text": text,
            "lines": lines,
            "mean_confidence_raw": sum(confidences) / len(confidences) if confidences else None,
            "review_required": True,
            "replaces_primary_ocr": False,
        }
    except Exception as exc:
        return {
            "status": "error",
            "engine": "Indra OCR Tiny",
            "reason": f"{type(exc).__name__}: {str(exc)[:240]}",
        }
