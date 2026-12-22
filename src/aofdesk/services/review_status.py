"""Fast, conservative comparison of extracted values with Excel Data values."""
from __future__ import annotations

import re
import unicodedata


def normalize_comparison_value(value) -> str:
    """Normalize harmless spacing/case differences without altering identifiers."""
    text = unicodedata.normalize("NFKC", str(value or "")).strip()
    text = re.sub(r"\s+", " ", text)
    return text.casefold()


def classify_candidate(candidate: dict, existing_value) -> tuple[str, str]:
    """Return a review status and short explanation; never approves unsafe data."""
    value = str(candidate.get("value") or "").strip()
    if candidate.get("review_only"):
        return "Extra field", "Not linked to a Data destination"
    if candidate.get("not_found") or not value:
        return "Not found", "No usable PDF value was extracted"
    problems = (
        "ambiguous", "validation_error", "recovery_conflict",
        "urdu_disagreement", "suspicious_value", "pairing_warning",
    )
    if any(candidate.get(key) for key in problems):
        return "Needs correction", "Check the extraction warning before updating"
    confidence = candidate.get("confidence")
    threshold = candidate.get("confidence_threshold")
    if not candidate.get("manual_verified") and (confidence is None or (threshold is not None and confidence < threshold)):
        return "Needs correction", "Confidence is below the field's acceptance threshold"
    if "existing_excel_value" not in candidate and existing_value is None:
        return "Needs correction", "Existing Excel value was not loaded; comparison is unavailable"
    if existing_value is None or not str(existing_value).strip():
        return "Updated", "PDF contains a value; Excel destination is blank"
    if normalize_comparison_value(value) == normalize_comparison_value(existing_value):
        return "Same", "PDF and Excel values match"
    return "Updated", "PDF value differs from Excel and is ready for review"
