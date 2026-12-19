"""Privacy-preserving diagnostics with no customer documents or personal paths."""
from __future__ import annotations

import json
import platform
import struct
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path

from .ocr import bundled_tesseract


def collect_redacted_diagnostics() -> dict:
    """Return environment and asset status only; never inspect customer files."""
    binary = bundled_tesseract()
    tessdata = binary.parent / "tessdata" if binary else None
    return {
        "application": "AOF Desk",
        "application_version": "0.3.0",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "system": {
            "platform": platform.system(),
            "release": platform.release(),
            "version": platform.version(),
            "architecture_bits": struct.calcsize("P") * 8,
            "machine": platform.machine(),
            "python_version": platform.python_version(),
        },
        "dependencies": {
            name: _version(name) for name in ("PySide6", "openpyxl", "PyMuPDF",
                                               "pytesseract", "Pillow", "pywin32", "onnxruntime", "opencv-python-headless", "lynxtsr", "indra-ocr")
        },
        "ai_engines": {
            "lynxtsr": _lynxtsr_status(),
            "indra_tiny": _indra_status(),
        },
        "offline_ocr": {
            "executable_found": bool(binary and binary.is_file()),
            "english_model_found": bool(tessdata and (tessdata / "eng.traineddata").is_file()),
            "urdu_model_found": bool(tessdata and (tessdata / "urd.traineddata").is_file()),
        },
        "privacy": {
            "customer_documents_read": False,
            "customer_values_included": False,
            "file_names_or_paths_included": False,
            "user_name_or_account_identifiers_included": False,
            "network_or_cloud_data_included": False,
        },
        "note": "This report contains technical environment status only. It does not include logs, PDFs, workbooks, extracted text, customer values, or personal file paths.",
    }


def _lynxtsr_status() -> dict:
    from .lynxtsr_runtime import default_weights_dir
    folder = default_weights_dir()
    return {
        "package_version": _version("lynxtsr"),
        "onnxruntime_version": _version("onnxruntime"),
        "model_files_found": all(
            (folder / name).is_file() for name in ("eyes_splitter.onnx", "head.onnx")
        ),
        "mode": "CPU table structure; native PyMuPDF text remains authoritative",
    }


def _indra_status() -> dict:
    from .indra_runtime import indra_status
    return indra_status()


def _version(distribution: str) -> str | None:
    try:
        return metadata.version(distribution)
    except metadata.PackageNotFoundError:
        return None


def write_redacted_diagnostics(destination: str | Path) -> Path:
    target = Path(destination).expanduser().resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(collect_redacted_diagnostics(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return target
