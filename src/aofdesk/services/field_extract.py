"""Conservative English-label extraction from native PDF text.

OCR/native strings are candidates only. The review screen must show source page and
confidence and require user approval before writing anything to Excel.
"""
import re
from .pdf_reader import ExtractedPage

LABELS = {
    "account_number": [r"Account Number"],
    "name": [r"Title of Account", r"Name as per CNIC"],
    "cif": [r"CIF No"],
    "father_name": [r"Father/ Husband Name"],
    "mother_name": [r"Mother Name"],
    "date_of_birth": [r"Date of Birth"],
    "cnic": [r"Identity No"],
    "cnic_issue_date": [r"CNIC Issue Date"],
    "cnic_expiry_date": [r"CNIC Expiry Date"],
    "present_address": [r"Present Address"],
    "city": [r"City"],
    "country": [r"Country"],
    "mobile": [r"Mobile No", r"Contact No"],
    "iban": [r"IBAN"],
    "account_type": [r"Account Type"],
    "branch": [r"Branch:"],
}


def extract_labeled_candidates(pages: list[ExtractedPage]) -> list[dict]:
    results = []
    for page in pages:
        lines = [re.sub(r"\s+", " ", line).strip() for line in page.text.splitlines()]
        for field, patterns in LABELS.items():
            for i, line in enumerate(lines):
                if any(re.search(pattern, line, re.IGNORECASE) for pattern in patterns):
                    # Values usually appear on the next line; avoid reusing another label.
                    value = next((x for x in lines[i + 1:i + 4] if x and not _looks_like_label(x)), "")
                    if value:
                        results.append({"field": field, "value": value, "page": page.page_number,
                                        "source": "native_pdf_text", "confidence": 0.65,
                                        "needs_review": True})
                    break
    return results


def _looks_like_label(text: str) -> bool:
    known = [p for patterns in LABELS.values() for p in patterns]
    return any(re.search(p, text, re.IGNORECASE) for p in known)
