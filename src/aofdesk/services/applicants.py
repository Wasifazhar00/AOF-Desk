"""Applicant-role grouping and safety checks for joint/minor account templates."""
from __future__ import annotations

import re


def applicant_role_for_field(field: str, minor_context: bool = False) -> str:
    label = re.sub(r"[^a-z0-9]+", " ", str(field or "").casefold()).strip()
    if any(token in label for token in ("guardian", "legal guardian", "parent", "father name", "mother name")):
        return "Guardian / Parent"
    if "minor" in label or "child applicant" in label:
        return "Minor Applicant"
    if minor_context and any(token in label for token in ("account holder", "customer name", "name as per cnic", "applicant name", "cnic number", "applicant 1")):
        return "Minor Applicant"
    # Parse the explicit applicant number before the generic co-applicant
    # fallback; otherwise "Joint Applicant 3" is incorrectly collapsed to 2.
    match = re.search(r"(?:joint )?applicant (\d+)", label)
    if match:
        number = int(match.group(1))
        return "Primary Applicant" if number == 1 else f"Joint Applicant {number}"
    if any(token in label for token in ("second applicant", "co applicant", "joint holder", "joint account holder")):
        return "Joint Applicant 2"
    if any(token in label for token in ("primary applicant", "main applicant", "account holder", "customer name", "name as per cnic")):
        return "Primary Applicant"
    if minor_context and any(token in label for token in ("father", "mother", "parent")):
        return "Guardian / Parent"
    return "Account-level"


def review_applicant_structure(candidates: list[dict], form_scope: str = "*") -> dict:
    """Annotate field ownership and return blocking structural gaps for joint/minor forms."""
    scope = str(form_scope or "*").casefold()
    minor_context = "minor" in scope or any(
        "minor" in str(item.get("field", "")).casefold() for item in candidates
    )
    for item in candidates:
        item["applicant_role"] = applicant_role_for_field(
            item.get("field", ""), minor_context=minor_context
        )
    roles = {item["applicant_role"] for item in candidates}
    issues = []
    has_joint = any(role.startswith("Joint Applicant") for role in roles)
    has_primary = "Primary Applicant" in roles
    if "joint" in scope and (not has_joint or not has_primary):
        issues.append(
            "Joint account selected, but the Data schema must identify both a primary applicant "
            "and at least one separate joint applicant destination. Add distinct applicant-specific "
            "Data labels and destinations before saving."
        )
    if minor_context and "Minor Applicant" not in roles:
        issues.append(
            "Minor account detected, but no separate minor-applicant identity fields were identified. "
            "Add the minor applicant's own details to the Data schema."
        )
    if minor_context and "Guardian / Parent" not in roles:
        issues.append(
            "Minor account detected, but no guardian/parent fields were identified in the Data schema. "
            "Add and map the guardian details before saving."
        )
    return {
        "roles": sorted(roles),
        "issues": issues,
        "blocked": bool(issues),
        "applicant_field_count": sum(
            1 for item in candidates if item["applicant_role"] != "Account-level"
        ),
    }
