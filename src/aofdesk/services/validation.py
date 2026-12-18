"""Banking-field validation helpers used before customer data is approved."""
from __future__ import annotations

import re
from datetime import date, datetime


LOW_CONFIDENCE_THRESHOLD = 70.0


def _digits(value: str) -> str:
    translation = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
    return re.sub(r"\D", "", str(value).translate(translation))


def _parse_date(value: str) -> date | None:
    text = str(value or "").strip()
    for pattern in ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y",
                    "%Y-%m-%d", "%Y/%m/%d", "%d %b %Y",
                    "%d %B %Y", "%b %d, %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(text, pattern).date()
        except ValueError:
            continue
    return None


def validate_candidate_value(field: str, value, value_type: str | None = None) -> dict:
    """Validate common Pakistan banking fields without silently rewriting values."""
    text = str(value or "").strip()
    label = re.sub(r"[^a-z0-9]+", " ", str(field or "").casefold()).strip()
    kind = str(value_type or "").casefold()
    issues: list[str] = []
    normalized = text

    if not text:
        return {"valid": False, "issues": ["Value is empty."], "normalized": ""}

    if "cnic" in label or "identity number" in label or "national identity" in label or kind == "cnic":
        digits = _digits(text)
        if len(digits) != 13:
            issues.append("CNIC must contain exactly 13 digits.")
        else:
            normalized = f"{digits[:5]}-{digits[5:12]}-{digits[12]}"
    elif any(token in label for token in ("mobile", "cell number", "cell no", "contact number", "contact no", "phone")) or kind in {"phone", "mobile"}:
        digits = _digits(text)
        if digits.startswith("0092"):
            digits = "0" + digits[4:]
        elif digits.startswith("92") and len(digits) == 12:
            digits = "0" + digits[2:]
        if len(digits) != 11 or not digits.startswith("03"):
            issues.append("Pakistani mobile number must be 11 digits and start with 03 (or use +92).")
        else:
            normalized = digits
    elif "iban" in label:
        compact = re.sub(r"\s+", "", text).upper()
        if not re.fullmatch(r"PK\d{22}", compact):
            issues.append("Pakistan IBAN must start with PK and contain 24 characters.")
        else:
            normalized = compact
    elif "date" in label or kind in {"date", "dob"}:
        parsed = _parse_date(text)
        if parsed is None:
            issues.append("Enter a valid date (for example DD/MM/YYYY).")
        elif parsed > date.today():
            issues.append("Date cannot be in the future.")
        elif "expiry" in label and parsed < date.today():
            issues.append("Expiry date is in the past; verify it against the document.")
        else:
            normalized = parsed.strftime("%d/%m/%Y")

    return {"valid": not issues, "issues": issues, "normalized": normalized}


def confidence_requires_review(source: str, confidence, low_confidence_words: int = 0) -> bool:
    """Require operator verification for weak, missing, or unscored OCR evidence."""
    source_text = str(source or "").casefold()
    is_ocr = "ocr" in source_text or "tesseract" in source_text
    if not is_ocr:
        return False
    try:
        if int(low_confidence_words or 0) > 0:
            return True
    except (TypeError, ValueError):
        return True
    if confidence is None:
        return True
    try:
        score = float(confidence)
    except (TypeError, ValueError):
        return True
    return score < LOW_CONFIDENCE_THRESHOLD
