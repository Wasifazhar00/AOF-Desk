"""Banking-field validation helpers used before customer data is approved."""
from __future__ import annotations

import math
import re
from datetime import date, datetime


LOW_CONFIDENCE_THRESHOLD = 70.0
_DIGIT_TRANSLATION = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def _translated_digits(value: str) -> str:
    """Normalize Urdu, Persian and Arabic-Indic digits before validation."""
    return str(value).translate(_DIGIT_TRANSLATION)


def _digits(value: str) -> str:
    return re.sub(r"\D", "", _translated_digits(value))


def _matches_numeric_format(value: str, allowed: str = r"\s-") -> bool:
    """Reject alphabetic/OCR noise instead of silently extracting digits from it."""
    return bool(re.fullmatch(rf"[0-9{allowed}]+", _translated_digits(value)))


def _parse_date(value: str) -> date | None:
    text = _translated_digits(str(value or "").strip())
    for pattern in ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y",
                    "%Y-%m-%d", "%Y/%m/%d", "%d %b %Y",
                    "%d %B %Y", "%b %d, %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(text, pattern).date()
        except ValueError:
            continue
    return None


def _iban_mod97(value: str) -> int:
    rearranged = value[4:] + value[:4]
    remainder = 0
    for char in rearranged:
        expanded = str(ord(char) - 55) if char.isalpha() else char
        for digit in expanded:
            remainder = (remainder * 10 + int(digit)) % 97
    return remainder


def _field_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(value or "").casefold()).strip("_")


def validate_candidate_value(field: str, value, value_type: str | None = None) -> dict:
    """Validate common Pakistan banking fields without silently rewriting values."""
    text = "" if value is None else str(value).strip()
    label = re.sub(r"[^a-z0-9]+", " ", str(field or "").casefold()).strip()
    kind = str(value_type or "").casefold()
    issues: list[str] = []
    warnings: list[str] = []
    normalized = text

    if not text:
        return {"valid": False, "issues": ["Value is empty."], "warnings": [], "normalized": ""}

    if (("cnic" in label and not any(token in label for token in ("issue", "expiry", "name")))
            or "identity number" in label or "identity no" in label
            or "national identity" in label or kind == "cnic"):
        digits = _digits(text)
        if not _matches_numeric_format(text):
            issues.append("CNIC may contain digits, spaces and hyphens only.")
        elif len(digits) != 13:
            issues.append("CNIC must contain exactly 13 digits.")
        else:
            normalized = f"{digits[:5]}-{digits[5:12]}-{digits[12]}"
    elif "account number" in label or "account no" in label or kind == "account_number":
        digits = _digits(text)
        if not _matches_numeric_format(text):
            issues.append("Account number may contain digits, spaces and hyphens only.")
        elif len(digits) != 10:
            issues.append("NBP account number must contain exactly 10 digits.")
        else:
            normalized = digits
    elif "iban" in label or kind == "iban":
        compact = re.sub(r"\s+", "", text).upper()
        if not re.fullmatch(r"PK[A-Z0-9]{22}", compact):
            issues.append("Pakistan IBAN must start with PK and contain 24 characters.")
        elif _iban_mod97(compact) != 1:
            issues.append("IBAN checksum is invalid (mod-97 check failed).")
        else:
            normalized = compact
    elif any(token in label for token in (
        "mobile", "cell number", "cell no", "contact number", "contact no", "phone"
    )) or kind in {"phone", "mobile"}:
        digits = _digits(text)
        if not _matches_numeric_format(text, r"\s()+-"):
            issues.append("Mobile number contains unsupported characters.")
        elif digits.startswith("0092"):
            digits = "0" + digits[4:]
        elif digits.startswith("92") and len(digits) == 12:
            digits = "0" + digits[2:]
        if len(digits) != 11 or not digits.startswith("03"):
            issues.append("Pakistani mobile number must be 11 digits and start with 03 (or use +92).")
        else:
            normalized = digits
    elif "age" in label or kind == "age":
        digits = _digits(text)
        if not _matches_numeric_format(text, r"\s"):
            issues.append("Age may contain digits only.")
        elif not digits or len(digits) > 3 or not 1 <= int(digits) <= 120:
            issues.append("Age must be a whole number between 1 and 120.")
        else:
            normalized = str(int(digits))
    elif any(token in label for token in (
        "amount", "balance", "monthly income", "annual income", "income amount", "salary", "turnover", "deposit", "withdrawal"
    )) or kind == "amount":
        compact = _translated_digits(text)
        compact = re.sub(r"(?i)^(?:PKR|Rs\.?|Rupees?)\s*", "", compact)
        compact = re.sub(r"(?i)\s*(?:PKR|Rs\.?|Rupees?)$", "", compact)
        compact = compact.replace(",", "").strip()
        if not re.fullmatch(r"\d+(?:\.\d{1,2})?", compact):
            issues.append("Amount must be a non-negative number with up to two decimal places.")
        else:
            normalized = compact
    elif any(token in label for token in (
        "name", "title of account", "account title", "father", "mother", "husband", "spouse", "guardian",
        "nominee", "employer", "beneficiary", "next of kin"
    )) or kind == "name":
        alphanumeric = [char for char in text if char.isalnum()]
        letters = sum(char.isalpha() for char in alphanumeric)
        digits = sum(char.isdigit() for char in alphanumeric)
        if letters < 2 or (letters + digits and digits / (letters + digits) > 0.25):
            issues.append("Name must contain readable letters and must not be mostly digits.")
    elif "date" in label or kind in {"date", "dob"}:
        parsed = _parse_date(text)
        if parsed is None:
            issues.append("Enter a valid date (for example DD/MM/YYYY).")
        elif "expiry" in label and parsed < date.today():
            issues.append("Expiry date is in the past; verify it against the document.")
        elif "expiry" not in label and parsed > date.today():
            opening_date = (
                "account opening date" in label
                or "date of account opening" in label
                or label == "opening date"
                or "scheduled opening date" in label
            )
            if opening_date:
                warnings.append(
                    "Future account-opening date; confirm that this is a scheduled opening."
                )
                normalized = parsed.strftime("%d/%m/%Y")
            else:
                issues.append("Date cannot be in the future.")
        else:
            normalized = parsed.strftime("%d/%m/%Y")

    return {
        "valid": not issues, "issues": issues, "warnings": warnings,
        "normalized": normalized,
    }


def validate_related_values(values: dict[str, str], today: date | None = None) -> list[str]:
    """Validate DOB, age and CNIC dates within each applicant, never across applicants."""
    current = today or date.today()
    groups: dict[str, dict[str, str]] = {}
    patterns = {
        "dob": ("date_of_birth", "birth_date", "dob"),
        "age": ("age",),
        "issue": ("cnic_issue_date", "identity_issue_date", "issue_date"),
        "expiry": ("cnic_expiry_date", "identity_expiry_date", "expiry_date"),
    }

    for raw_key, raw_value in values.items():
        key = _field_key(raw_key)
        value = "" if raw_value is None else str(raw_value).strip()
        for kind, tokens in patterns.items():
            match = None
            for token in tokens:
                match = re.search(rf"(?:^|_){re.escape(token)}(?:_|$)", key)
                if match:
                    break
            if not match:
                continue
            # Remove the field-type token to leave the applicant identifier.
            # This supports both "Applicant 2 DOB" and "DOB for Applicant 2".
            group = key[:match.start()] + key[match.end():]
            group = re.sub(r"(?:^|_)(?:of|for|the)(?=_|$)", "_", group)
            group = re.sub(r"_+", "_", group).strip("_")
            groups.setdefault(group, {})[kind] = value
            break

    issues = []
    for group, fields in groups.items():
        dob = _parse_date(fields.get("dob", "")) if fields.get("dob") else None
        issue_date = _parse_date(fields.get("issue", "")) if fields.get("issue") else None
        expiry_date = _parse_date(fields.get("expiry", "")) if fields.get("expiry") else None
        age_value = fields.get("age", "")
        prefix = f"{group.replace('_', ' ').title()}: " if group else ""

        if dob and age_value:
            digits = _digits(age_value)
            if digits:
                age = int(digits)
                expected_age = current.year - dob.year - (
                    (current.month, current.day) < (dob.month, dob.day)
                )
                if abs(age - expected_age) > 1:
                    issues.append(
                        prefix + f"Age ({age}) does not agree with date of birth "
                        f"(approximately {expected_age})."
                    )
        if dob and issue_date and issue_date < dob:
            issues.append(prefix + "CNIC issue date cannot be earlier than date of birth.")
        if issue_date and expiry_date and expiry_date <= issue_date:
            issues.append(prefix + "CNIC expiry date must be later than its issue date.")
    return issues


def confidence_requires_review(source: str, confidence, low_confidence_words: int = 0) -> bool:
    """Require operator verification for weak, missing, or unscored OCR evidence."""
    source_text = str(source or "").casefold()
    is_ocr = any(token in source_text for token in (
        "ocr", "tesseract", "indra", "recognition", "text detection",
        "paddle", "easyocr", "rapidocr", "doctr",
    ))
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
    return not math.isfinite(score) or score < LOW_CONFIDENCE_THRESHOLD
