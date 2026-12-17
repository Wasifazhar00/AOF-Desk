"""Conservative identity reconciliation."""
import re
from difflib import SequenceMatcher


def normalize(value) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(value or "").upper())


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


def candidates_to_identity(candidates: list[dict]) -> dict:
    """Read identity candidates by both their Data label and authoritative target cell."""
    identity = {}
    field_mapping = {
        "account_number": ("Account Number", "Account Number (AOF)", "Account No",
                          "A/C Number", "Account number"),
        "cif": ("CIF Number", "CIF No", "CIF", "Customer ID"),
        "cnic": ("CNIC Number", "Identity No", "CNIC", "National Identity Number"),
        "name": ("Account Holder Name (CNIC)", "Account Holder Name",
                 "Title (Account Title)", "Account Title", "Customer Name",
                 "Name as per CNIC", "Account holder name"),
    }
    target_mapping = {
        "E6": "account_number",
        "H8": "cif",
        "E13": "cnic",
        "E7": "name",
    }
    # Prefer exact Data destinations: field labels can be edited or differ
    # between workbook versions, but the target cell remains authoritative.
    for item in candidates:
        if not item.get("value") or item.get("not_found"):
            continue
        if str(item.get("target_sheet") or "Data").casefold() != "data":
            continue
        key = target_mapping.get(str(item.get("target_cell") or "").strip().upper())
        if key and key not in identity:
            identity[key] = item["value"]
    for key, names in field_mapping.items():
        if key in identity:
            continue
        match = next((item for item in candidates
                      if not item.get("not_found")
                      and item.get("field") in names and item.get("value")), None)
        if match:
            identity[key] = match["value"]
    return identity
