"""Conservative identity reconciliation."""
import re
from difflib import SequenceMatcher


_IDENTITY_DIGIT_TRANSLATION = str.maketrans({
    **{chr(0x0660 + digit): str(digit) for digit in range(10)},
    **{chr(0x06F0 + digit): str(digit) for digit in range(10)},
})


def normalize(value) -> str:
    """Normalize identity values across Excel numeric cells and bilingual digits."""
    if isinstance(value, float) and value.is_integer():
        raw = format(value, ".0f")
    else:
        raw = str(value or "").strip()
    raw = re.sub(r"(?<=\d)\.0+$", "", raw)
    translated = raw.translate(_IDENTITY_DIGIT_TRANSLATION).upper()
    return re.sub(r"[^A-Z0-9]", "", translated)


def compare_identity(master: dict, incoming: dict) -> dict:
    keys = ("account_number", "cif", "cnic")
    conflicts, matches, missing = [], [], []
    for key in keys:
        old, new = normalize(master.get(key)), normalize(incoming.get(key))
        if old and new:
            (matches if old == new else conflicts).append(key)
        elif old or new:
            missing.append(key)
    a, b = normalize(master.get("name")), normalize(incoming.get("name"))
    similarity = SequenceMatcher(None, a, b).ratio() if a and b else None
    # One matching identifier is not enough if another populated identifier conflicts.
    blocked = bool(conflicts) or not matches
    reason = ("Conflicting identity fields: " + ", ".join(conflicts)) if conflicts else (
        "No strong identifier matched; manual confirmation required." if not matches else
        "At least one identifier matched. Review missing identifiers and every field before update.")
    return {"blocked": blocked, "conflicts": conflicts, "matches": matches,
            "missing": missing, "name_similarity": similarity, "reason": reason}


def identity_key_for_label(label: str) -> str | None:
    """Classify identity fields from semantic labels, not workbook coordinates."""
    compact = re.sub(r"[^a-z0-9]+", "", str(label or "").casefold())
    # Dates and document metadata are not the identity number itself.
    if any(token in compact for token in (
        "issuedate", "expirydate", "expirationdate", "validitydate",
        "dateofissue", "dateofexpiry", "documenttype", "cniccopy",
    )):
        return None
    # Account-holder labels can include "(CNIC)" as a qualification; classify
    # the whole label as a name before checking the identity-number tokens.
    if any(token in compact for token in (
        "accountholdername", "accounttitle", "titleofaccount",
        "customername", "nameofcustomer", "nameaspercnic", "nameofaccountholder",
        "applicantname", "nameofapplicant",
    )):
        return "name"
    if any(token in compact for token in (
        "cnic", "nationalidentitynumber", "identitynumber", "identityno",
        "identitycardnumber", "identitycardno", "nationalid", "nationalidnumber",
    )):
        return "cnic"
    if any(token in compact for token in (
        "cif", "customerid", "customeridentificationnumber",
    )):
        return "cif"
    if any(token in compact for token in (
        "accountnumber", "accountno", "accountnum", "acnumber", "acno",
    )):
        return "account_number"
    return None


def _is_primary_identity_candidate(item: dict) -> bool:
    """Exclude explicit joint/secondary-holder identity fields from primary identity."""
    try:
        holder_index = int(item.get("holder_index") or 1)
    except (TypeError, ValueError, OverflowError):
        return False
    if holder_index != 1:
        return False
    semantic_context = " ".join(
        str(item.get(key) or "")
        for key in (
            "field", "source_label", "source_urdu_label",
            "section_context", "section", "display_group",
        )
    ).casefold()
    return not re.search(
        r"\b(?:remit\w*|next\s+of\s+kin|funds?\s+provider|"
        r"co[ -]?applicant|joint\s+(?:applicant|holder)|"
        r"(?:secondary|additional)\s+(?:applicant|holder)|"
        r"holder\s*(?:[2-9]|\d{2,})|applicant\s*(?:[2-9]|\d{2,})|"
        r"guarantor|nominee|witness|introducer|employer|father|mother|spouse|"
        r"parent|guardian|son|daughter|brother|sister|beneficiary)\b",
        semantic_context,
    )


def candidates_to_identity(candidates: list[dict]) -> dict:
    """Extract identity values from semantic Data labels, independent of cell layout."""
    identity = {}
    for item in candidates:
        if (
            not item.get("value")
            or str(item.get("value") or "").strip().startswith("=")
            or item.get("not_found")
            or item.get("review_only")
            or item.get("ambiguous")
            or str(item.get("target_sheet") or "Data").casefold() != "data"
            or not _is_primary_identity_candidate(item)
        ):
            continue
        key = identity_key_for_label(str(item.get("field") or ""))
        if key and key not in identity:
            identity[key] = item["value"]
    return identity



def identity_conflicts_from_candidates(candidates: list[dict]) -> dict[str, list[str]]:
    """Return distinct high-confidence identity readings that disagree within one PDF.

    Repeated labels are normal in multi-page forms, so identical normalized values
    are collapsed. Two different values for the same identity concept are not
    silently resolved by whichever candidate happened to appear first.
    """
    readings: dict[str, dict[str, str]] = {}
    for item in candidates:
        is_review_evidence = bool(item.get("review_only"))
        is_data_candidate = (
            str(item.get("target_sheet") or "Data").casefold() == "data"
        )
        if (
            not item.get("value")
            or item.get("not_found")
            or item.get("ambiguous")
            or (not is_review_evidence and not is_data_candidate)
            or not _is_primary_identity_candidate(item)
        ):
            continue
        key = identity_key_for_label(str(item.get("field") or ""))
        # Names can legitimately differ between account title and CNIC-name
        # labels. Only strong numeric identifiers are safe hard-stop signals.
        if key not in {"account_number", "cif", "cnic"}:
            continue
        value = str(item.get("value") or "").strip()
        normalized = normalize(value)
        if not normalized:
            continue
        readings.setdefault(key, {}).setdefault(normalized, value)

    return {
        key: list(values.values())
        for key, values in readings.items()
        if len(values) > 1
    }



def combine_identity_reconciliation(
    baseline: dict | None,
    candidate_conflicts: dict[str, list[str]] | None,
) -> dict | None:
    """Combine cross-document identity checks with conflicting readings in one PDF."""
    conflicts = candidate_conflicts or {}
    if not conflicts:
        return baseline

    conflict_keys = sorted(conflicts)
    result = dict(baseline or {
        "blocked": False, "conflicts": [], "matches": [], "missing": [],
    })
    result["blocked"] = True
    result["conflicts"] = sorted(set(result.get("conflicts", [])) | set(conflict_keys))
    result["candidate_conflicts"] = {
        key: list(values) for key, values in conflicts.items()
    }
    details = "; ".join(
        f"{key.replace('_', ' ')}: {' / '.join(values)}"
        for key, values in conflicts.items()
    )
    baseline_reason = str((baseline or {}).get("reason") or "").strip()
    result["reason"] = " ".join(part for part in (
        baseline_reason,
        "Conflicting identity readings were found within this PDF. "
        "Verify the source pages and correct the review rows before saving. " + details,
    ) if part)
    return result



def combine_identity_reconciliations(*checks: dict | None) -> dict | None:
    """Combine independent workbook and batch identity checks conservatively."""
    available = [dict(check) for check in checks if check is not None]
    if not available:
        return None
    result = dict(available[0])
    result["blocked"] = any(bool(check.get("blocked")) for check in available)
    result["conflicts"] = sorted({
        key for check in available for key in (check.get("conflicts") or [])
    })
    result["matches"] = sorted(
        {
            key for check in available for key in (check.get("matches") or [])
        } - set(result["conflicts"])
    )
    result["missing"] = sorted({
        key for check in available for key in (check.get("missing") or [])
    })
    reasons = []
    for check in available:
        reason = str(check.get("reason") or "").strip()
        if reason and reason not in reasons:
            reasons.append(reason)
    result["reason"] = " ".join(reasons)
    similarities = [
        check.get("name_similarity") for check in available
        if check.get("name_similarity") is not None
    ]
    if similarities:
        result["name_similarity"] = min(similarities)
    return result



def compare_identity_sources(
    workbook_identity: dict | None,
    incoming_identity: dict | None,
    session_baseline: dict | None = None,
) -> dict | None:
    """Check incoming identity against both the reusable workbook and batch session."""
    checks = []
    strong_keys = ("account_number", "cif", "cnic")
    workbook = workbook_identity or {}
    incoming = incoming_identity or {}
    if any(workbook.get(key) for key in strong_keys):
        checks.append(compare_identity(workbook, incoming))
    if session_baseline:
        checks.append(compare_identity(session_baseline, incoming))
    return combine_identity_reconciliations(*checks)
