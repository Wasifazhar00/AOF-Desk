"""AOF page-structure analysis and safeguards.

All analysis is local and read-only. The original PDF is never modified.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
import os
import uuid
from hashlib import sha256
import json
import re
import unicodedata
from pathlib import Path
from typing import Any

import fitz


ROLE_PATTERNS = {
    "data": (
        r"customer\s+information", r"account\s+information",
        r"next\s+of\s+kin", r"customer\s+details", r"account\s+details",
        r"کسٹمر معلومات", r"اکاؤنٹ کی معلومات", r"قریبی رشتہ دار",
    ),
    "declaration": (
        r"terms\s*(?:and|&)\s*conditions", r"account\s*holder\s+declaration",
        r"declaration", r"undertaking", r"customer\s+acknowledg", r"اعلان",
    ),
    "specimen": (
        r"specimen\s+signature", r"signature\s+card",
        r"specimen\s+sign", r"signature\s*/\s*thumb", r"نمونہ دستخط",
    ),
    "branch_verification": (
        r"branch\s+use", r"for\s+office\s+use", r"branch\s+manager",
        r"verified\s+by", r"officer\s+name", r"checklist", r"صرف برائے استعمال برانچ",
    ),
    "annexure_kyc": (
        r"annexure", r"fatca", r"crs", r"tax\s+residency",
        r"beneficial\s+owner", r"source\s+of\s+funds", r"ضمیمہ",
    ),
}
SECTION_PATTERNS = (
    "customer information", "account information", "account holder declaration", "accountholder declaration",
    "next of kin", "fatca", "crs", "declaration", "specimen signature",
    "branch use", "annexure", "employment details", "business details",
    "کسٹمر معلومات", "اکاؤنٹ کی معلومات", "قریبی رشتہ دار", "اعلان",
    "نمونہ دستخط", "صرف برائے استعمال برانچ", "ضمیمہ",
)
HOLDER_PATTERNS = (
    r"(?:joint\s+)?(?:second|2nd|third|3rd|fourth|4th)\s+(?:account\s+)?holder",
    r"holder\s*[#:]?\s*(\d+)", r"joint\s+applicant\s*[#:]?\s*(\d+)",
    r"applicant\s*[#:]?\s*(\d+)",
)
SIGNATURE_LABELS = (
    "signature/thumb impression", "signature / thumb impression",
    "specimen signature", "customer signature", "signature",
)
PHOTO_LABELS = ("passport size photograph", "passport photograph", "photograph", "photo")


def normalize_text(value: Any) -> str:
    text = unicodedata.normalize("NFKC", str(value or "")).casefold()
    return " ".join("".join(char if char.isalnum() else " " for char in text).split())


def _page_role(text: str) -> tuple[str, list[str], float]:
    lower = (text or "").casefold()
    found = []
    for role, patterns in ROLE_PATTERNS.items():
        if any(re.search(pattern, lower, re.I) for pattern in patterns):
            found.append(role)
    if not found:
        return "data" if len((text or "").split()) > 12 else "unknown", [], 0.25
    # Prefer explicit page headings over incidental mentions in legal prose.
    has_data_heading = bool(re.search(
        r"(?im)^\s*(?:customer|account)\s+information\b|^\s*next\s+of\s+kin\b",
        lower,
    ))
    if "specimen" in found:
        primary = "specimen"
    elif "annexure_kyc" in found:
        primary = "annexure_kyc"
    # Declaration pages often repeat officer titles in their footer. Treat
    # those incidental footer words as weaker evidence than the page heading.
    elif "declaration" in found and not has_data_heading:
        primary = "declaration"
    elif "branch_verification" in found:
        primary = "branch_verification"
    elif "data" in found:
        primary = "data"
    else:
        primary = found[0]
    return primary, found, min(0.99, 0.65 + 0.12 * len(found))


def _page_has_visual_content(page: fitz.Page) -> bool:
    if page.get_images(full=True):
        return True
    if page.get_drawings():
        return True
    return False


def _rect_for_label(page: fitz.Page, label: str):
    words = page.get_text("words", sort=True) or []
    target = normalize_text(label)
    for index, word in enumerate(words):
        text = normalize_text(word[4])
        if not text:
            continue
        joined = " ".join(normalize_text(item[4]) for item in words[index:index + 7])
        if target in joined or target == text:
            y0, y1 = float(word[1]), float(word[3])
            x0 = float(word[0])
            # Find a drawn rectangle near the label and to its right/below.
            candidates = []
            for drawing in page.get_drawings():
                for item in drawing.get("items", []):
                    if item[0] != "re":
                        continue
                    rect = fitz.Rect(item[1])
                    if rect.width < 35 or rect.height < 12:
                        continue
                    if rect.x0 >= x0 - 8 and rect.y1 >= y0 and rect.y0 <= y1 + 180:
                        candidates.append(rect)
            if candidates:
                rect = min(candidates, key=lambda r: abs(r.y0 - y0) + max(0, r.x0 - x0) * 0.08)
                return rect
            # No drawn field boundary: do not invent a crop that can include
            # printed labels or neighbouring text and report them as ink.
            return None
    return None


def _ink_ratio(page: fitz.Page, rect: fitz.Rect | None) -> float | None:
    if rect is None or rect.is_empty:
        return None
    # Render only a bounded local crop; this is local, offline and read-only.
    import io
    from PIL import Image
    clipped = rect & page.rect
    if clipped.is_empty or clipped.width < 8 or clipped.height < 8:
        return None
    pix = page.get_pixmap(matrix=fitz.Matrix(1.2, 1.2), clip=clipped, colorspace=fitz.csGRAY, alpha=False)
    image = Image.open(io.BytesIO(pix.tobytes("png"))).convert("L")
    # Printed labels and pre-printed instructions are not evidence of a
    # signature/photo. Mask every native PDF text word before measuring ink.
    from PIL import ImageDraw
    draw = ImageDraw.Draw(image)
    scale = 1.2
    for word in page.get_text("words", clip=clipped, sort=True) or []:
        x0, y0, x1, y1 = map(float, word[:4])
        bounds = (
            max(0, int((x0 - clipped.x0) * scale) - 2),
            max(0, int((y0 - clipped.y0) * scale) - 2),
            min(image.width - 1, int((x1 - clipped.x0) * scale) + 2),
            min(image.height - 1, int((y1 - clipped.y0) * scale) + 2),
        )
        if bounds[2] >= bounds[0] and bounds[3] >= bounds[1]:
            draw.rectangle(bounds, fill=255)
    pixels = list(image.getdata())
    if not pixels:
        return None
    # Exclude very light anti-aliasing; threshold is intentionally conservative.
    return sum(1 for value in pixels if value < 105) / len(pixels)


def _region_presence(page: fitz.Page, labels: tuple[str, ...], kind: str, threshold_override: float | None = None) -> dict:
    label = next((label for label in labels
                  if normalize_text(label) in normalize_text(page.get_text("text", sort=True))), None)
    if not label:
        return {"detected": False, "present": None, "label": None, "ink_ratio": None, "status": "not labelled"}
    rect = _rect_for_label(page, label)
    if rect is not None and rect.width > 12 and rect.height > 12:
        rect = fitz.Rect(rect.x0 + 3, rect.y0 + 3, rect.x1 - 3, rect.y1 - 3)
    try:
        ratio = _ink_ratio(page, rect)
    except Exception:
        ratio = None
    if ratio is None:
        return {"detected": True, "present": None, "label": label,
                "ink_ratio": None, "status": "region could not be measured"}
    # Threshold is deliberately reported as a heuristic, not a signature-authenticity test.
    threshold = float(threshold_override) if threshold_override is not None else (0.012 if kind == "signature" else 0.035)
    present = ratio >= threshold
    return {"detected": True, "present": present, "label": label,
            "ink_ratio": round(ratio, 4), "status": "ink detected" if present else "appears empty"}


def _section_headings(page_layout: dict) -> list[tuple[float, str]]:
    """Extract section headings once per page for reuse by every field."""
    headings = []
    normalized_terms = tuple(normalize_text(term) for term in SECTION_PATTERNS)
    for block in page_layout.get("blocks", []):
        for line in block.get("lines", []):
            value = " ".join("".join(span.get("text", "") for span in line.get("spans", [])).split())
            key = normalize_text(value)
            if key and any(key == term or key.startswith(term + " ")
                           for term in normalized_terms):
                line_bbox = line.get("bbox") or (0, 0, 0, 0)
                headings.append((float(line_bbox[1]), value.strip(" :-")))
    return sorted(headings, key=lambda item: item[0])


def _section_for_field(field: dict, page_layout: dict,
                       headings: list[tuple[float, str]] | None = None) -> str:
    bbox = field.get("row_bbox") or field.get("source_bbox")
    if not bbox:
        return "Unassigned"
    try:
        field_y = float(bbox[1])
    except (TypeError, ValueError, IndexError):
        return "Unassigned"
    page_headings = headings if headings is not None else _section_headings(page_layout)
    preceding = [item for item in page_headings if item[0] <= field_y]
    return max(preceding, key=lambda item: item[0])[1] if preceding else "Unassigned"


def _fingerprint(fields: list[dict], page_texts: list[str]) -> str:
    def stable_label(value: Any) -> str:
        return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", str(value or "")).casefold()).strip()
    labels = {
        stable_label(label)
        for item in fields
        for label in (item.get("english_label"), item.get("urdu_label"), item.get("field"))
        if stable_label(label)
    }
    headings = {
        stable_label(line)
        for text in page_texts for line in (text or "").splitlines()
        if any(normalize_text(term) in normalize_text(line) for term in SECTION_PATTERNS)
    }
    payload = json.dumps({
        "page_count": len(page_texts),
        "labels": sorted(labels),
        "headings": sorted(headings),
    }, ensure_ascii=False, separators=(",", ":"))
    return sha256(payload.encode("utf-8")).hexdigest()

def _holder_indices(page_texts: list[str]) -> dict[int, int]:
    result = {}
    current = 1
    for page_number, text in enumerate(page_texts, start=1):
        for line in (text or "").splitlines():
            for pattern in HOLDER_PATTERNS:
                match = re.search(pattern, line, re.I)
                if match:
                    number = next((int(group) for group in match.groups() if group and group.isdigit()), None)
                    if number:
                        current = max(1, number)
                    elif re.search(r"second|2nd", match.group(0), re.I):
                        current = 2
                    elif re.search(r"third|3rd", match.group(0), re.I):
                        current = 3
                    elif re.search(r"fourth|4th", match.group(0), re.I):
                        current = 4
                    result[page_number] = current
                    break
    return result



def load_aof_structure_config() -> dict:
    """Load portable operator rules; create a safe default on first run."""
    from aofdesk.services.portable_paths import portable_folder
    path = portable_folder("Config") / "aof_structure.json"
    default = {
        "version": 1,
        "extract_roles": ["data", "specimen", "branch_verification", "annexure_kyc", "unknown"],
        "skip_roles": ["declaration", "blank", "duplicate"],
        "stitch_rules": [],
        "expected_specimen_echoes": [
            "Title of Account", "Account Number", "Customer Name",
            "Name as per CNIC", "Mobile", "Mobile Number",
        ],
        "signature_ink_threshold": 0.012,
        "photo_ink_threshold": 0.035,
    }
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
        try:
            temporary.write_text(json.dumps(default, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
        return default
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default
    if not isinstance(loaded, dict):
        return default
    merged = {**default, **loaded}
    if not isinstance(merged.get("stitch_rules"), list):
        merged["stitch_rules"] = []
    return merged


def _load_revision_registry(path: Path) -> tuple[dict[str, Any], bool]:
    """Load the local revision registry, preserving malformed files for recovery."""
    if not path.exists():
        return {"revisions": []}, False
    try:
        registry = json.loads(path.read_text(encoding="utf-8"))
        if (not isinstance(registry, dict)
                or not isinstance(registry.get("revisions"), list)
                or any(not isinstance(item, dict) for item in registry["revisions"])):
            raise ValueError("Revision registry has an invalid structure.")
        for item in registry["revisions"]:
            fingerprint = str(item.get("fingerprint") or "")
            if not re.fullmatch(r"[0-9a-f]{64}", fingerprint):
                raise ValueError("Revision registry contains an invalid fingerprint.")
        return registry, False
    except (OSError, json.JSONDecodeError, ValueError):
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
        recovery = path.with_name(f"{path.stem}.corrupt-{stamp}{path.suffix}")
        try:
            os.replace(path, recovery)
        except OSError as exc:
            raise OSError(
                "The AOF revision registry is damaged and could not be preserved. "
                "No revision history was overwritten."
            ) from exc
        return {"revisions": []}, True


def _save_revision_registry(path: Path, registry: dict[str, Any]) -> None:
    """Write and validate a same-directory temporary file before atomic replacement."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        with temporary.open("w", encoding="utf-8", newline="") as handle:
            json.dump(registry, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        check = json.loads(temporary.read_text(encoding="utf-8"))
        if (not isinstance(check, dict)
                or not isinstance(check.get("revisions"), list)
                or any(not isinstance(item, dict) for item in check["revisions"])):
            raise OSError("The temporary AOF revision registry failed validation.")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def revision_status(fingerprint: str, page_count: int, *, labels: list[str] | None = None) -> dict:
    """Persist a pending fingerprint locally; unknown revisions enter learning mode."""
    if not re.fullmatch(r"[0-9a-f]{64}", str(fingerprint or "")):
        raise ValueError("A valid SHA-256 form fingerprint is required.")
    from aofdesk.services.portable_paths import portable_folder
    path = portable_folder("Learning") / "aof_revisions.json"
    registry, recovered = _load_revision_registry(path)
    revisions = registry["revisions"]
    known = next((item for item in revisions if item.get("fingerprint") == fingerprint), None)
    if known:
        return {"status": known.get("status", "pending_review"), "known": True,
                "revision_id": known.get("revision_id"), "first_seen": known.get("first_seen"),
                "recovered_corrupt_registry": recovered}
    entry = {
        "revision_id": f"AOF-{fingerprint[:12]}",
        "fingerprint": fingerprint,
        "page_count": int(page_count),
        "labels": sorted(set(str(label) for label in (labels or []) if str(label).strip())),
        "status": "pending_review",
        "first_seen": datetime.now(timezone.utc).isoformat(),
    }
    revisions.append(entry)
    _save_revision_registry(path, registry)
    return {"status": "new_revision", "known": False,
            "revision_id": entry["revision_id"], "first_seen": entry["first_seen"],
            "recovered_corrupt_registry": recovered}


def approve_aof_revision(fingerprint: str, approved_by: str = "operator") -> bool:
    """Approve a locally stored revision after the operator confirms its label map."""
    if not re.fullmatch(r"[0-9a-f]{64}", str(fingerprint or "")):
        return False
    from aofdesk.services.portable_paths import portable_folder
    path = portable_folder("Learning") / "aof_revisions.json"
    if not path.exists():
        return False
    try:
        registry, _recovered = _load_revision_registry(path)
    except OSError:
        return False
    for item in registry["revisions"]:
        if item.get("fingerprint") == fingerprint:
            item["status"] = "approved"
            item["approved_by"] = str(approved_by or "operator").strip()[:100]
            item["approved_at"] = datetime.now(timezone.utc).isoformat()
            try:
                _save_revision_registry(path, registry)
            except OSError:
                return False
            return True
    return False


def _holder_index_for_field(field: dict, page_layout: dict, fallback: int = 1) -> int:
    bbox = field.get("row_bbox") or field.get("source_bbox")
    if not bbox:
        return fallback
    try:
        field_y = float(bbox[1])
    except (TypeError, ValueError, IndexError):
        return fallback
    markers = []
    repeated_customer_sections = 0
    for block in page_layout.get("blocks", []):
        for line in block.get("lines", []):
            value = " ".join("".join(span.get("text", "") for span in line.get("spans", [])).split())
            lower = value.casefold()
            line_bbox = line.get("bbox") or (0, 0, 0, 0)
            y = float(line_bbox[1])
            explicit = None
            for pattern in HOLDER_PATTERNS:
                match = re.search(pattern, value, re.I)
                if match:
                    explicit = next((int(group) for group in match.groups()
                                     if group and group.isdigit()), None)
                    if explicit is None:
                        explicit = (2 if re.search(r"second|2nd", match.group(0), re.I)
                                    else 3 if re.search(r"third|3rd", match.group(0), re.I)
                                    else 4 if re.search(r"fourth|4th", match.group(0), re.I)
                                    else None)
                    break
            if explicit:
                markers.append((y, explicit))
            elif "customer information" in lower:
                repeated_customer_sections += 1
                markers.append((y, repeated_customer_sections))
    preceding = [marker for marker in markers if marker[0] <= field_y]
    return max(preceding, key=lambda item: item[0])[1] if preceding else fallback


def _holder_count(page_texts: list[str]) -> int:
    count = 1
    for text in page_texts:
        count = max(count, len(re.findall(r"customer\s+information", text or "", re.I)))
        for line in (text or "").splitlines():
            for pattern in HOLDER_PATTERNS:
                match = re.search(pattern, line, re.I)
                if match:
                    number = next((int(group) for group in match.groups()
                                   if group and group.isdigit()), None)
                    if number:
                        count = max(count, number)
                    elif re.search(r"second|2nd", match.group(0), re.I):
                        count = max(count, 2)
                    elif re.search(r"third|3rd", match.group(0), re.I):
                        count = max(count, 3)
                    elif re.search(r"fourth|4th", match.group(0), re.I):
                        count = max(count, 4)
    return count


def _signature_box_count(text: str) -> int:
    patterns = (r"signature\s*/\s*thumb\s+impression",
                r"specimen\s+signature", r"customer\s+signature")
    return sum(len(re.findall(pattern, text or "", re.I)) for pattern in patterns)


def _declaration_acknowledged(text: str, page: fitz.Page) -> bool | None:
    lower = (text or "").casefold()
    if not any(term in lower for term in ("declaration", "i hereby declare", "i agree", "undertaking")):
        return None
    if re.search(r"(?:☒|✓|✔|\[\s*x\s*\]|\(\s*x\s*\))", text or "", re.I):
        return True
    widgets = list(page.widgets() or [])
    if any(str(getattr(widget, "field_value", "")).casefold() in ("yes", "true", "1", "on") for widget in widgets):
        return True
    # No machine-readable tick is unknown, not proof of refusal.
    return None

def analyze_aof_structure(pdf_path: str | Path, page_texts: list[str],
                          extracted_fields: list[dict] | None = None,
                          candidates: list[dict] | None = None,
                          stitch_rules: list[dict] | None = None,
                          expected_specimen_echoes: list[str] | None = None,
                          signature_ink_threshold: float | None = None,
                          photo_ink_threshold: float | None = None,
                          *, measure_regions: bool = True) -> dict:
    """Classify pages and run AOF-specific structural safeguards."""
    extracted_fields = extracted_fields or []
    candidates = candidates or []
    pages = []
    hashes = {}
    duplicate_pages = []
    previous_roles = []
    section_page_map = {}
    with fitz.open(pdf_path) as document:
        for index, page in enumerate(document):
            section_page_map[index + 1] = page.get_text("dict", sort=True)
            number = index + 1
            text = page_texts[index] if index < len(page_texts) else ""
            normalized_page_text = re.sub(
                r"\s+", " ",
                unicodedata.normalize("NFKC", str(text or "")).casefold(),
            ).strip()
            digest = sha256(normalized_page_text.encode("utf-8")).hexdigest()
            duplicate_of = hashes.get(digest) if normalized_page_text else None
            if normalized_page_text and duplicate_of is None:
                hashes[digest] = number
            if duplicate_of:
                duplicate_pages.append({"page": number, "duplicate_of": duplicate_of})
            blank = not str(text or "").strip() and not _page_has_visual_content(page)
            role, roles, role_confidence = _page_role(text)
            if blank:
                role = "blank"
            page_fields = [item for item in extracted_fields if int(item.get("page") or 0) == number]
            signatures = (_region_presence(page, SIGNATURE_LABELS, "signature", signature_ink_threshold)
                          if measure_regions else {"detected": False, "present": None,
                                                   "label": None, "ink_ratio": None,
                                                   "status": "deferred"})
            photo = (_region_presence(page, PHOTO_LABELS, "photo", photo_ink_threshold)
                     if measure_regions else {"detected": False, "present": None,
                                              "label": None, "ink_ratio": None,
                                              "status": "deferred"})
            pages.append({
                "page": number, "role": role, "roles": roles,
                "role_confidence": role_confidence, "blank": blank,
                "duplicate_of": duplicate_of, "text_hash": digest,
                "word_count": len((text or "").split()),
                "field_count": len(page_fields),
                "signature": signatures, "photo": photo,
                "declaration_acknowledged": _declaration_acknowledged(text, page),
                "signature_box_count": _signature_box_count(text),
            })
            previous_roles.append(role)
    # Declaration pages should not precede the first substantive data page.
    data_positions = [i for i, role in enumerate(previous_roles) if role == "data"]
    declaration_positions = [i for i, role in enumerate(previous_roles) if role == "declaration"]
    order_warnings = []
    if data_positions and declaration_positions and min(declaration_positions) < max(data_positions):
        order_warnings.append("Declaration page appears before a later data page; verify page order.")
    if duplicate_pages:
        order_warnings.extend(
            f"Page {item['page']} duplicates page {item['duplicate_of']} and should be checked."
            for item in duplicate_pages
        )

    holder_pages = _holder_indices(page_texts)
    for page in pages:
        page["holder_index"] = holder_pages.get(page["page"], 1)
    # Reuse layouts collected during the first PDF pass; do not reopen the PDF.
    # Tag every extracted field with page role, section and holder context.
    section_heading_map = {
        number: _section_headings(layout)
        for number, layout in section_page_map.items()
    }
    for field in extracted_fields:
        try:
            number = int(field.get("page") or 0)
        except (TypeError, ValueError):
            number = 0
        if 1 <= number <= len(pages):
            page = pages[number - 1]
            field["page_role"] = page["role"]
            field["holder_index"] = _holder_index_for_field(field, section_page_map[number], page["holder_index"])
            field["section"] = _section_for_field(field, section_page_map[number], section_heading_map[number])
    # Compare repeated labels within each holder; joint-holder values are not echoes of one another.
    by_label = defaultdict(list)
    for field in extracted_fields:
        key = normalize_text(field.get("english_label") or field.get("field"))
        holder = int(field.get("holder_index") or 1)
        if key:
            by_label[(key, holder)].append(field)
    consistency = []
    for (key, holder), occurrences in by_label.items():
        occurrences.sort(key=lambda item: int(item.get("page") or 0))
        primary = occurrences[0]
        primary_value = normalize_text(primary.get("value"))
        for index, occurrence in enumerate(occurrences):
            occurrence["occurrence_role"] = "primary" if index == 0 else "echo"
            occurrence["primary_page"] = primary.get("page")
            occurrence["echo_agrees"] = (
                normalize_text(occurrence.get("value")) == primary_value
                if index and occurrence.get("value") and primary.get("value") else None
            )
        if len(occurrences) > 1:
            values = {normalize_text(item.get("value")) for item in occurrences if normalize_text(item.get("value"))}
            consistency.append({
                "field": key, "holder_index": holder, "primary_page": primary.get("page"),
                "pages": [item.get("page") for item in occurrences],
                "status": "conflict" if len(values) > 1 else "agreement" if values else "empty",
                "values": [str(item.get("value") or "") for item in occurrences],
            })
    # Missing echo: required specimen-card fields are checked per holder.
    specimen_pages = {item["page"] for item in pages if item["role"] == "specimen"}
    missing_echoes = []
    if specimen_pages:
        specimen_fields = {
            (normalize_text(item.get("english_label") or item.get("field")), int(item.get("holder_index") or 1)): item
            for item in extracted_fields if int(item.get("page") or 0) in specimen_pages
        }
        expected_echo_keys = {
            normalize_text(value) for value in (expected_specimen_echoes or [
                "Title of Account", "Account Number", "Customer Name",
                "Name as per CNIC", "Mobile", "Mobile Number",
            ])
        }
        expected_echo_keys.add("account no")
        for (key, holder), occurrences in by_label.items():
            if key not in expected_echo_keys:
                continue
            data_value = next((item for item in occurrences
                               if item.get("page_role") == "data" and str(item.get("value") or "").strip()), None)
            specimen_value = specimen_fields.get((key, holder))
            if data_value and (specimen_value is None or not str(specimen_value.get("value") or "").strip()):
                missing_echoes.append({"field": key, "holder_index": holder,
                                       "data_page": data_value.get("page"),
                                       "specimen_pages": sorted(specimen_pages)})
    # Holder signature completeness is only a heuristic when the document declares holder count.
    declared_holders = max(max([1, *holder_pages.values()]), _holder_count(page_texts))
    signature_boxes = sum(int(page.get("signature_box_count", 0)) for page in pages)
    signature_present_count = sum(1 for page in pages if page["signature"].get("present") is True)
    signature_count_warning = None
    if declared_holders > 1 and signature_boxes < declared_holders:
        signature_count_warning = (
            f"{declared_holders} holder block(s) detected but only {signature_boxes} "
            "labelled signature box(es) were found."
        )

    # Stitching is opt-in and only joins explicit configured continuations.
    stitched = []
    for rule in stitch_rules or []:
        pattern = str(rule.get("label_pattern") or "")
        continuation = str(rule.get("continuation_label") or "")
        separator = str(rule.get("join_with", " ")).replace("\\n", "\n")
        if not pattern or not continuation:
            continue
        matches = [item for item in candidates
                   if re.search(pattern, str(item.get("field") or item.get("source_label") or ""), re.I)]
        continuations = [item for item in candidates
                         if normalize_text(item.get("source_label") or item.get("field")) == normalize_text(continuation)]
        if matches and continuations:
            first, second = matches[0], continuations[0]
            if int(second.get("page") or 0) > int(first.get("page") or 0):
                stitched.append({
                    "field": first.get("field"), "value": separator.join(
                        part for part in (str(first.get("value") or "").strip(),
                                          str(second.get("value") or "").strip()) if part),
                    "pages": [first.get("page"), second.get("page")],
                    "status": "suggested", "applied": False,
                })
    # Attach metadata to matching candidates; conflicts always block auto-accept.
    for candidate in candidates:
        key = normalize_text(candidate.get("source_label") or candidate.get("field"))
        candidate_source = next((item for item in extracted_fields
                                 if normalize_text(item.get("english_label") or item.get("field")) == key
                                 and str(item.get("page")) == str(candidate.get("page"))), None)
        holder = int((candidate_source or {}).get("holder_index") or candidate.get("holder_index") or 1)
        occurrences = by_label.get((key, holder), [])
        if occurrences:
            primary = occurrences[0]
            candidate_page = candidate.get("page")
            source_occurrence = next(
                (item for item in occurrences if str(item.get("page")) == str(candidate_page)),
                primary,
            )
            candidate["occurrence_role"] = "primary" if source_occurrence is primary else "echo"
            candidate["primary_page"] = primary.get("page")
            candidate["holder_index"] = source_occurrence.get("holder_index", 1)
            candidate["section"] = source_occurrence.get("section", "Unassigned")
            candidate["page_role"] = source_occurrence.get("page_role", "unknown")
            conflict = next((item for item in consistency
                             if item["field"] == key and item.get("holder_index", 1) == holder and item["status"] == "conflict"), None)
            if conflict:
                candidate["cross_page_conflict"] = True
                candidate["validation_error"] = (
                    (str(candidate.get("validation_error") or "") + "; " if candidate.get("validation_error") else "")
                    + "Cross-page values disagree"
                )
                candidate["needs_review"] = True
        else:
            try:
                number = int(candidate.get("page") or 0)
            except (TypeError, ValueError):
                number = 0
            if 1 <= number <= len(pages):
                candidate["page_role"] = pages[number - 1]["role"]
                candidate["holder_index"] = pages[number - 1]["holder_index"]
                candidate.setdefault("section", "Unassigned")
        for source_occurrence in candidate.get("source_occurrences") or []:
            matching_source = next((item for item in extracted_fields
                                    if normalize_text(item.get("english_label") or item.get("field")) == key
                                    and str(item.get("page")) == str(source_occurrence.get("page"))), None)
            if matching_source:
                source_occurrence["holder_index"] = matching_source.get("holder_index", 1)
        candidate["source_page"] = candidate.get("page")
        candidate["source_bbox"] = candidate.get("source_bbox") or candidate.get("row_bbox")
        source_method = str(candidate.get("source_value") or candidate.get("source") or "").casefold()
        candidate["source_method"] = (
            "AcroForm" if "acroform" in source_method
            else "OCR" if "ocr" in source_method
            else "Text"
        )
    for page in pages:
        page_candidates = [
            item for item in candidates
            if str(item.get("page", "")) == str(page["page"])
        ]
        page["candidate_count"] = len(page_candidates)
        page["flagged_count"] = sum(
            1 for item in page_candidates
            if item.get("validation_error") or item.get("ambiguous")
            or item.get("not_found") or item.get("suspicious_value") or item.get("review_only")
            or item.get("cross_page_conflict")
        )
        checks_total = page["candidate_count"]
        checks_passed = page["candidate_count"] - page["flagged_count"]
        for region in (page.get("signature") or {}, page.get("photo") or {}):
            if region.get("detected") and region.get("present") is not None:
                checks_total += 1
                checks_passed += int(region.get("present") is True)
        if page.get("role") == "declaration" and page.get("declaration_acknowledged") is not None:
            checks_total += 1
            checks_passed += int(page["declaration_acknowledged"] is True)
        page["completion_percent"] = (
            round(100 * checks_passed / checks_total, 1) if checks_total else None
        )
        page["review_completion_percent"] = (
            round(100 * (page["candidate_count"] - page["flagged_count"])
                  / page["candidate_count"], 1)
            if page["candidate_count"] else None
        )

    fingerprint = _fingerprint(extracted_fields, page_texts)
    detected_labels = sorted({str(item.get("english_label") or "").strip()
                             for item in extracted_fields if str(item.get("english_label") or "").strip()})
    holder_fields = [
        {"label": item.get("english_label", ""), "value": item.get("value", ""),
         "page": item.get("page"), "holder_index": item.get("holder_index", 1),
         "section": item.get("section", "Unassigned"), "source_bbox": item.get("row_bbox"),
         "source_method": item.get("source_value", "text")}
        for item in extracted_fields if int(item.get("holder_index") or 1) > 1
    ]
    return {
        "pages": pages, "duplicate_pages": duplicate_pages,
        "detected_labels": detected_labels, "holder_fields": holder_fields,
        "order_warnings": order_warnings, "consistency": consistency,
        "missing_echoes": missing_echoes, "holder_count": declared_holders,
        "signature_box_count": signature_boxes,
        "signature_present_count": signature_present_count,
        "signature_count_warning": signature_count_warning,
        "form_fingerprint": fingerprint, "stitched_suggestions": stitched,
        "new_revision_candidate": None,
        "revision_note": "Compare this fingerprint with the saved AOF profile before applying revision-scoped rules.",
    }
