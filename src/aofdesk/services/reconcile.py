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
