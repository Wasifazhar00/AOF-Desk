"""Local extraction engine registry and evidence-coordination helpers.

This module does not call cloud services. It reports what is actually installed,
what is enabled, and which independent engines contributed to a document run.
"""
from __future__ import annotations

from difflib import SequenceMatcher
import os
import re
import unicodedata


def _enabled(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().casefold() in {"1", "true", "yes", "on"}


def _runtime_status(loader, label: str) -> dict:
    try:
        result = loader()
        return {
            "name": label,
            "available": bool(result.get("package_version") and result.get("model_files_found")),
            "enabled": True,
            "state": "ready" if result.get("package_version") and result.get("model_files_found") else "unavailable",
            "details": result,
        }
    except Exception as exc:
        return {
            "name": label, "available": False, "enabled": True,
            "state": "error", "reason": f"{type(exc).__name__}: {str(exc)[:240]}",
        }


def collect_engine_inventory() -> list[dict]:
    """Return truthful availability and activation status for every core module."""
    engines = [{
        "name": "PyMuPDF native PDF reader",
        "role": "Selectable text, words, coordinates, widgets and page geometry",
        "available": True, "enabled": True, "state": "ready",
    }, {
        "name": "Tesseract English + Urdu OCR",
        "role": "Primary scanned-page and region OCR with alternate preprocessing/PSM passes",
        "available": False, "enabled": True, "state": "checking",
    }, {
        "name": "Urdu label/crop OCR",
        "role": "Targeted Urdu label recognition and script verification",
        "available": False, "enabled": _enabled("AOF_URDU_LABEL_OCR", True),
        "state": "checking",
    }, {
        "name": "Indra multilingual OCR agent",
        "role": "Independent OCR second opinion for scanned pages; never silently replaces primary text",
        "available": False, "enabled": _enabled("AOF_INDRA_SECOND_OPINION", True),
        "state": "checking",
    }, {
        "name": "LynxTSR table-structure agent",
        "role": "Table cell/row geometry; native PDF text remains authoritative",
        "available": False, "enabled": _enabled("AOF_LYNXTSR_ENABLED", True),
        "state": "checking",
    }, {
        "name": "Tiny AI field-mapping agent",
        "role": "Explainable bilingual field-label suggestions; no automatic approval or Excel writes",
        "available": True, "enabled": True, "state": "ready",
    }, {
        "name": "Schema-guided recovery",
        "role": "Independent recovery pass for configured workbook destinations",
        "available": True, "enabled": True, "state": "ready",
    }, {
        "name": "Learning and alias rules",
        "role": "User-taught field names, alternate labels and destination mappings",
        "available": True, "enabled": True, "state": "ready",
    }, {
        "name": "Validation and reconciliation",
        "role": "Format checks, missing-field accounting and source/baseline comparison",
        "available": True, "enabled": True, "state": "ready",
    }]

    try:
        from aofdesk.services.ocr import bundled_tesseract, validate_bundled_ocr_assets
        binary = bundled_tesseract()
        warnings = validate_bundled_ocr_assets()
        ready = bool(binary and not warnings)
        engines[1].update(
            available=ready, state="ready" if ready else "unavailable",
            reason="; ".join(warnings) if warnings else ("" if ready else "Tesseract executable missing"),
        )
        engines[2].update(
            available=ready, state=("ready" if ready else "unavailable")
            if engines[2]["enabled"] else "disabled",
            reason="Urdu label OCR requires the bundled Tesseract Urdu language data." if not ready else "",
        )
    except Exception as exc:
        for engine in engines[1:3]:
            engine.update(state="error", reason=f"{type(exc).__name__}: {str(exc)[:200]}")

    for index, loader, label in (
        (3, "aofdesk.services.indra_runtime", "indra_status"),
        (4, "aofdesk.services.lynxtsr_runtime", "runtime_status"),
    ):
        try:
            module = __import__(loader, fromlist=[label])
            status = getattr(module, label)()
            ready = bool(status.get("package_version") and status.get("model_files_found"))
            engines[index].update(
                available=ready,
                state=("ready" if ready else "unavailable") if engines[index]["enabled"] else "disabled",
                reason=("; ".join(status.get("missing_model_files", [])) if not ready else ""),
                runtime_loaded=bool(status.get("runtime_loaded")),
            )
        except Exception as exc:
            engines[index].update(
                state="error", reason=f"{type(exc).__name__}: {str(exc)[:200]}"
            )

    for engine in engines:
        if engine.get("state") == "checking":
            engine["state"] = "ready" if engine.get("available") else "unavailable"
        if not engine.get("enabled"):
            engine["state"] = "disabled"
    return engines


def compare_ocr_text(primary: str, independent: str) -> dict:
    """Compare independent OCR text without exposing document text in diagnostics."""
    def normalize(value: str) -> str:
        value = unicodedata.normalize("NFKC", str(value or "")).casefold()
        return re.sub(r"\s+", " ", value).strip()

    left, right = normalize(primary), normalize(independent)
    if not left or not right:
        return {
            "status": "incomplete",
            "similarity": None,
            "primary_characters": len(left),
            "independent_characters": len(right),
            "reason": "One OCR engine returned no text.",
        }
    similarity = SequenceMatcher(None, left, right, autojunk=False).ratio()
    # Character similarity alone is unsafe for banking identifiers: a single
    # changed digit in a ten-digit account number can still score above 0.97.
    # Compare digit-bearing tokens independently and always route a mismatch
    # to review, even when the surrounding sentence is otherwise identical.
    digit_token = re.compile(r"\\w*\\d\\w*", re.UNICODE)
    primary_identifiers = digit_token.findall(left)
    independent_identifiers = digit_token.findall(right)
    identifier_mismatch = primary_identifiers != independent_identifiers
    agrees = similarity >= 0.92 and not identifier_mismatch
    return {
        "status": "agree" if agrees else "review_disagreement",
        "similarity": round(similarity, 4),
        "primary_characters": len(left),
        "independent_characters": len(right),
        "identifier_mismatch": identifier_mismatch,
        "reason": "" if agrees else (
            "Numeric or alphanumeric identifier tokens differ; verify against the PDF."
            if identifier_mismatch else
            "Independent OCR outputs differ; retain both as review evidence."
        ),
    }


def summarize_page_runs(page_runs: list[dict]) -> dict:
    """Summarize scanned-page engine participation and failures."""
    indra_states = [str((item.get("indra") or {}).get("status", "not_run")) for item in page_runs]
    tesseract_states = [str((item.get("tesseract") or {}).get("status", "not_run")) for item in page_runs]
    return {
        "pages_processed": len(page_runs),
        "tesseract_pages": sum(state == "candidate" for state in tesseract_states),
        "indra_pages": sum(state == "candidate" for state in indra_states),
        "indra_unavailable_pages": sum(state in {"unavailable", "error"} for state in indra_states),
        "indra_not_run_pages": sum(state == "not_run" for state in indra_states),
        "disagreement_pages": sum(
            (item.get("comparison") or {}).get("status") == "review_disagreement"
            for item in page_runs
        ),
    }
