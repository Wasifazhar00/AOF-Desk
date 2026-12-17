"""Conservative PDF label/value candidate extraction with user-taught aliases."""
from __future__ import annotations

import re
from .pdf_reader import ExtractedPage
from .learning import LabelLearningStore, normalize_label

LABELS = {
    "account_number": [r"Account Number", r"Account No"],
    "name": [r"Title of Account", r"Name as per CNIC", r"Customer Name", r"Full Name"],
    "cif": [r"CIF No", r"CIF Number"],
    "father_name": [r"Father\s*/\s*Husband Name", r"Father Name", r"Husband Name"],
    "mother_name": [r"Mother Name"],
    "date_of_birth": [r"Date of Birth", r"DOB"],
    "cnic": [r"Identity No", r"CNIC No", r"National Identity Number"],
    "cnic_issue_date": [r"CNIC Issue Date", r"Date of Issue"],
    "cnic_expiry_date": [r"CNIC Expiry Date", r"Date of Expiry"],
    "present_address": [r"Present Address", r"Current Address"],
    "city": [r"City"],
    "country": [r"Country"],
    "mobile": [r"Mobile No", r"Contact No", r"Cell No"],
    "iban": [r"IBAN"],
    "account_type": [r"Account Type"],
    "branch": [r"Branch"],
}


def _label_patterns(store: LabelLearningStore | None, form: str) -> dict[str, list[str]]:
    patterns = {key: list(values) for key, values in LABELS.items()}
    if store:
        for rule in store.rules:
            if rule.get("form", "*") not in ("*", form):
                continue
            field = rule.get("field", "")
            alias = rule.get("alias", "")
            if field in patterns and alias:
                patterns[field].append(re.escape(alias))
    return patterns


def extract_labeled_candidates(pages: list[ExtractedPage],
                               learning_store: LabelLearningStore | None = None,
                               form: str = "*") -> list[dict]:
    results = []
    patterns = _label_patterns(learning_store, form)
    all_patterns = [p for group in patterns.values() for p in group]
    for page in pages:
        lines = [re.sub(r"\s+", " ", line).strip() for line in page.text.splitlines()]
        for index, line in enumerate(lines):
            for field, aliases in patterns.items():
                match = next((re.search(rf"^\s*(?:{p})\s*[:：\-]?\s*(.*?)\s*$",
                                        line, re.IGNORECASE) for p in aliases
                              if re.search(rf"^\s*(?:{p})\b", line, re.IGNORECASE)), None)
                if not match:
                    continue
                value = (match.group(1) or "").strip(" :-：")
                if not value:
                    value = next((candidate for candidate in lines[index + 1:index + 4]
                                  if candidate and not _looks_like_label(candidate, all_patterns)), "")
                if value:
                    results.append({"field": field, "value": value, "page": page.page_number,
                                    "source": "native_pdf_text", "confidence": 0.65,
                                    "needs_review": True, "source_label": line,
                                    "form": form})
                break
    # Keep first candidate per field/page; duplicates across pages are retained for review.
    return results


def _looks_like_label(text: str, patterns: list[str]) -> bool:
    return any(re.search(rf"^\s*(?:{p})\b", text, re.IGNORECASE) for p in patterns)
