"""Tiny explainable offline field-label matcher.

This is a deterministic local helper, not a cloud model. It ranks likely field
meanings using Unicode normalization, bilingual vocabulary, token overlap and
character similarity. It only suggests; it never approves or writes values.
"""
from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher


_SYNONYMS = {
    "account": {"account", "acct", "khata", "اکاؤنٹ", "کھاتہ"},
    "number": {"number", "no", "num", "نمبر"},
    "name": {"name", "holder", "applicant", "نام"},
    "father": {"father", "parent", "والد", "ولد"},
    "address": {"address", "residence", "پتہ", "رہائش"},
    "city": {"city", "town", "شہر"},
    "district": {"district", "ضلع"},
    "phone": {"phone", "mobile", "telephone", "موبائل", "فون"},
    "date": {"date", "تاریخ"},
    "birth": {"birth", "dob", "پیدائش"},
    "identity": {"cnic", "nic", "identity", "شناختی"},
    "branch": {"branch", "برانچ"},
    "occupation": {"occupation", "profession", "job", "پیشہ"},
    "income": {"income", "salary", "آمدن", "تنخواہ"},
    "email": {"email", "e-mail", "ای میل"},
    "permanent": {"permanent", "مستقل"},
    "present": {"present", "current", "موجودہ"},
    "line": {"line", "سط"}
}
_TOKEN_TO_CONCEPT = {
    token: concept for concept, tokens in _SYNONYMS.items() for token in tokens
}


def normalize_label_text(value: str) -> str:
    value = unicodedata.normalize("NFKC", str(value or "")).casefold()
    value = value.replace("ـ", "")
    return " ".join(re.findall(r"[\w]+", value, flags=re.UNICODE))


def _concept_tokens(value: str) -> set[str]:
    tokens = set(normalize_label_text(value).split())
    return {_TOKEN_TO_CONCEPT.get(token, token) for token in tokens}


def rank_field_suggestions(label: str, fields: list[dict], *, limit: int = 5) -> list[dict]:
    """Return explainable ranked schema matches; low scores remain suggestions only."""
    query = normalize_label_text(label)
    if not query:
        return []
    query_tokens = _concept_tokens(query)
    ranked = []
    for field in fields:
        name = str(field.get("field") or "").strip()
        aliases = [name, str(field.get("pdf_label") or ""),
                   str(field.get("source_label") or "")]
        aliases = [item for item in aliases if item]
        if not name:
            continue
        best_score = 0.0
        best_reason = "token and spelling similarity"
        for alias in aliases:
            candidate = normalize_label_text(alias)
            candidate_tokens = _concept_tokens(candidate)
            union = query_tokens | candidate_tokens
            overlap = len(query_tokens & candidate_tokens) / len(union) if union else 0.0
            spelling = SequenceMatcher(None, query, candidate).ratio()
            reason = "token and spelling similarity"
            score = 0.68 * overlap + 0.32 * spelling
            if query == candidate:
                score, reason = 1.0, "exact normalized label"
            elif overlap >= 0.5:
                reason = "shared bilingual meaning"
            if score > best_score:
                best_score, best_reason = score, reason
        if best_score >= 0.28:
            ranked.append({
                "field": name,
                "target": str(field.get("target_sheet") or "Data") + "!" + str(field.get("target_cell") or ""),
                "score": round(best_score, 3),
                "reason": best_reason,
            })
    ranked.sort(key=lambda item: (-item["score"], item["field"].casefold()))
    return ranked[:max(1, min(int(limit), 10))]
