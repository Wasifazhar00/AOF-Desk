"""Conservative PDF label/value candidate extraction with user-taught aliases."""
from __future__ import annotations

import re
from .pdf_reader import ExtractedPage
from .learning import LabelLearningStore
from .pdf_reader import looks_garbled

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


def _page_sources(page: ExtractedPage):
    """Keep readable native English lines; use OCR to supplement broken glyphs."""
    if page.text:
        if not looks_garbled(page.text):
            yield page.text, page.native_source, None
        else:
            # Some bank PDFs have a valid English text layer beside broken
            # embedded Urdu glyphs. Rejecting the whole page discards the
            # English labels and values too. Filter only the corrupted lines.
            readable_lines = [
                line for line in page.text.splitlines()
                if line.strip() and not looks_garbled(line)
            ]
            if readable_lines:
                yield "\n".join(readable_lines), page.native_source, None
    if page.ocr_text:
        yield page.ocr_text, "Tesseract OCR", page.ocr_confidence


def _label_patterns(store: LabelLearningStore | None, form: str) -> dict[str, list[str]]:
    patterns = {key: list(values) for key, values in LABELS.items()}
    if store:
        for rule in store.rules:
            if rule.get("form", "*") not in ("*", form):
                continue
            field = rule.get("field", "")
            alias = rule.get("alias", "")
            # Without a Data destination, only use aliases whose mapping is
            # unambiguous across all saved target cells.
            resolved = store.resolve(alias, form=form) if alias else None
            if (field in patterns and alias and not rule.get("target_cell")
                    and resolved and resolved.get("field") == field):
                patterns[field].append(re.escape(alias))
    return patterns


def _looks_like_label(text: str, patterns: list[str]) -> bool:
    return any(re.search(rf"^\s*(?:{pattern})\b", text, re.IGNORECASE)
               for pattern in patterns)


def contains_urdu(value: str) -> bool:
    """Urdu helps locate fields but is never accepted as an English output value."""
    return any(
        "\u0600" <= char <= "\u06ff"
        or "\u0750" <= char <= "\u077f"
        or "\ufb50" <= char <= "\ufdff"
        or "\ufe70" <= char <= "\ufeff"
        for char in str(value or "")
    )


def is_suspicious_value(value: str) -> bool:
    text = str(value or "")
    if not text:
        return False
    return any("\ufffd" == char or "\ue000" <= char <= "\uf8ff"
               or "\u0370" <= char <= "\u03ff"
               or "\u0400" <= char <= "\u04ff"
               for char in text)


def _value_after_label(line: str, end: int, aliases: list[str]) -> str:
    tail = line[end:]
    positions = []
    for alias in aliases:
        match = re.search(re.escape(alias), tail, re.IGNORECASE)
        if match:
            remainder = tail[match.end():].strip()
            # A field label at the very end of a value line is often ordinary
            # value text (for example, a branch named "MAIN BRANCH").
            if remainder:
                positions.append(match.start())
    if positions:
        tail = tail[:min(positions)]
    return tail.strip(" :：-\t")


class _LabelMatch:
    """Small re.Match-compatible result for normalized/fuzzy label matches."""

    def __init__(self, line: str, start: int, end: int):
        self._line = line
        self._start = start
        self._end = end

    def start(self) -> int:
        return self._start

    def end(self) -> int:
        return self._end

    def group(self, index: int = 0) -> str:
        if index not in (0, 1):
            raise IndexError(index)
        return self._line[self._start:self._end]


def _normalized_words(text: str) -> list[str]:
    import unicodedata

    value = unicodedata.normalize("NFKC", str(text or "")).casefold()
    value = value.replace("&", " and ")
    return re.findall(r"[a-z0-9]+|[\u0600-\u06ff]+", value)


def _find_label(line: str, alias: str, mode: str, known_aliases: list[str] | None = None):
    if alias.strip().casefold() == "branch" and re.search(
        r"\bbranch\s+(?:manager|name|code|office|use|officials?)\b",
        line, re.IGNORECASE,
    ):
        return None

    parts = [part for part in re.split(r"\s+", alias.strip()) if part]
    escaped = r"[\W_]*".join(re.escape(part) for part in parts)
    if mode == "starts":
        exact = re.search(rf"^\s*{escaped}\b\s*[:：-]?", line, re.IGNORECASE)
    elif mode == "contains":
        exact = re.search(escaped, line, re.IGNORECASE)
    else:
        exact = None
        for match in re.finditer(rf"(?<!\w){escaped}(?!\w)\s*[:：-]?", line, re.IGNORECASE):
            prefix = line[:match.start()].strip()
            remainder = line[match.end():].lstrip(" :：-\t")
            if re.match(
                r"^(?:of|as|for|manager|name|code|number|no\.?|details|date|issue|expiry|line|type|account|use|officials?)\b",
                remainder, re.IGNORECASE,
            ):
                continue
            if not prefix or any(re.search(re.escape(other), prefix, re.IGNORECASE)
                                 for other in (known_aliases or [])):
                exact = match
                break
    if exact:
        return exact

    # Conservative typo-tolerant fallback for OCR spelling errors. Short
    # one-word labels are excluded to avoid matching ordinary value text.
    from difflib import SequenceMatcher

    alias_words = _normalized_words(alias)
    line_words = list(re.finditer(r"[\w]+", line, re.UNICODE))
    if not alias_words or (len(alias_words) == 1 and len(alias_words[0]) < 5):
        return None
    expected = " ".join(alias_words)
    threshold = 0.86 if len(alias_words) > 1 else 0.92
    best = None
    best_score = 0.0
    for count in range(max(1, len(alias_words) - 1), min(len(line_words), len(alias_words) + 1) + 1):
        for offset in range(0, len(line_words) - count + 1):
            first, last = line_words[offset], line_words[offset + count - 1]
            candidate = " ".join(_normalized_words(line[first.start():last.end()]))
            score = SequenceMatcher(None, expected, candidate).ratio()
            if score < threshold or score <= best_score:
                continue
            prefix = line[:first.start()].strip()
            if prefix and not any(re.search(re.escape(other), prefix, re.IGNORECASE)
                                  for other in (known_aliases or [])):
                continue
            remainder = line[last.end():].lstrip(" :：-\t")
            if re.match(
                r"^(?:of|as|for|manager|name|code|number|no\.?|details|date|issue|expiry|line|type|account|use|officials?)\b",
                remainder, re.IGNORECASE,
            ):
                continue
            best = _LabelMatch(line, first.start(), last.end())
            best_score = score
    return best

def extract_labeled_candidates(pages: list[ExtractedPage],
                               learning_store: LabelLearningStore | None = None,
                               form: str = "*") -> list[dict]:
    results = []
    patterns = _label_patterns(learning_store, form)
    all_patterns = [p for group in patterns.values() for p in group]
    seen = set()
    for page in pages:
        for text, source, confidence in _page_sources(page):
            lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines()]
            for index, line in enumerate(lines):
                for field, aliases in patterns.items():
                    match = next((re.search(rf"^\s*({pattern})\s*[:：-]?\s*(.*?)\s*$",
                                            line, re.IGNORECASE) for pattern in aliases
                                  if re.search(rf"^\s*(?:{pattern})\b", line, re.IGNORECASE)), None)
                    if not match:
                        continue
                    value = (match.group(2) or "").strip(" :-：")
                    if not value:
                        value = next((candidate for candidate in lines[index + 1:index + 4]
                                      if candidate and not _looks_like_label(candidate, all_patterns)), "")
                    key = (field, page.page_number, value.casefold())
                    if value and key not in seen:
                        seen.add(key)
                        results.append({
                            "field": field, "value": value, "page": page.page_number,
                            "source": source, "confidence": confidence,
                            "needs_review": True, "source_label": match.group(1).strip(), "source_line": line, "form": form,
                            "low_confidence_words": page.low_confidence_words,
                        })
                    break
    return results


def _geometry_rows(page: ExtractedPage) -> list[list[tuple[float, float, float, float, str]]]:
    """Group positioned PDF words into visual rows, independent of PDF text order."""
    rows: list[list[tuple[float, float, float, float, str]]] = []
    for word in sorted(page.word_boxes, key=lambda item: ((item[1] + item[3]) / 2, item[0])):
        center_y = (word[1] + word[3]) / 2
        target = next(
            (row for row in rows
             if abs(((row[0][1] + row[0][3]) / 2) - center_y) <= 3.5),
            None,
        )
        if target is None:
            rows.append([word])
        else:
            target.append(word)
    for row in rows:
        row.sort(key=lambda item: item[0])
    return rows


def _geometry_candidates(page: ExtractedPage, aliases: list[str],
                         all_labels: list[str], mode: str = "exact") -> list[dict]:
    """Extract a value from the same visual row as its label."""
    if not page.word_boxes:
        return []
    found: list[dict] = []
    for row in _geometry_rows(page):
        line = " ".join(word[4] for word in row)
        for alias in aliases:
            match = _find_label(line, alias, mode, all_labels)
            if not match:
                continue
            positions = []
            cursor = 0
            for word in row:
                start, end = cursor, cursor + len(word[4])
                positions.append((start, end, word))
                cursor = end + 1
            start_index = next(
                (i for i, (_, end, _) in enumerate(positions) if end > match.end()),
                len(row),
            )
            stop_index = len(row)
            for other in all_labels:
                other_match = _find_label(line, other, mode, all_labels)
                if other_match and other_match.start() > match.end():
                    next_index = next(
                        (i for i, (start, _, _) in enumerate(positions)
                         if start >= other_match.start()),
                        len(row),
                    )
                    stop_index = min(stop_index, next_index)
            value = " ".join(
                word[4] for word in row[start_index:stop_index]
                if word[4].strip(" :：-")
            ).strip(" :：-")
            if value:
                found.append({
                    "value": value, "page": page.page_number,
                    "source_label": match.group(0).strip(" :：-"),
                    "source_line": line, "source": "Native PDF text + layout",
                    "confidence": None, "low_confidence_words": page.low_confidence_words,
                })
                break
    return found


def extract_from_workbook_schema(pages: list[ExtractedPage], schema: list[dict],
                                 label_catalog: dict[str, list[str]] | None = None,
                                 learning_store: LabelLearningStore | None = None,
                                 form: str = "*") -> list[dict]:
    """Use the user's editable PDF_Extractor and Labels sheets as extraction metadata."""
    from .workbook_data import parse_occurrence

    catalog = label_catalog or {}
    all_labels = [alias for aliases in catalog.values() for alias in aliases]
    section_headings = {"account opening form", "customer information", "account information",
                        "account holder declaration", "specimen signature card",
                        "fatca information section", "common reporting section"}
    known_field_labels = [label for label in all_labels
                          if label.casefold().strip() not in section_headings]
    prepared = []
    for item in schema:
        label = item["pdf_label"]
        # Data's own label is the primary search term. PDF_Extractor and
        # the Labels sheet add alternate printed wording, never replace the
        # authoritative Data field list.
        data_label = str(item.get("field", "")).strip()
        aliases = [data_label] if data_label else []
        if label and label not in aliases:
            aliases.append(label)
        aliases.extend(catalog.get(label, []))
        aliases.extend(catalog.get(data_label, []))
        aliases = list(dict.fromkeys(alias for alias in aliases if alias))
        matching_rules = []
        target_sheet_name = item.get("target_sheet") or "Data"
        if learning_store:
            for rule in learning_store.rules:
                if not rule.get("enabled", True):
                    continue
                rule_sheet = rule.get("target_sheet", "")
                rule_cell = str(rule.get("target_cell", "")).strip().upper()
                item_cell = str(item.get("target_cell", "")).strip().upper()
                cell_matches = bool(rule_cell and item_cell and rule_cell == item_cell)
                # A target-specific rule must never leak to another Data cell,
                # even if two Data labels happen to have identical wording.
                unscoped_field_matches = not rule_cell and rule.get("field") == item["field"]
                if (rule.get("form", "*") in ("*", form)
                        and rule_sheet in ("", target_sheet_name)
                        and (cell_matches or unscoped_field_matches)):
                    aliases.append(rule.get("alias", ""))
                    matching_rules.append(rule)
        matching_rules.sort(
            key=lambda rule: (
                rule.get("form", "*") == form,
                rule.get("target_sheet", "") == target_sheet_name,
            ),
            reverse=True,
        )
        aliases = [alias for alias in aliases if alias]
        all_labels.extend(aliases)
        known_field_labels.extend(
            alias for alias in aliases
            if alias.casefold().strip() not in section_headings
        )
        prepared.append((item, aliases, matching_rules))

    # Never assign repeated labels to Data destinations by PDF appearance order.
    # Even when enough appearances exist, their semantic meaning may differ
    # (for example personal phone vs emergency contact). A workbook may specify
    # a deliberate occurrence index, but identical/default occurrence mappings
    # remain ambiguous until the operator selects the correct PDF region or
    # explicitly teaches a target-specific rule.

    results = []
    for item, aliases, matching_rules in prepared:
        mode = item.get("match_mode", "Exact").casefold()
        native_occurrences = []
        ocr_occurrences = []
        seen_native = set()
        seen_ocr = set()
        for page in pages:
            # Preserve table columns and side-by-side fields using positioned words.
            layout_found = _geometry_candidates(page, aliases, all_labels, mode)
            if layout_found:
                native_occurrences.extend(layout_found)
                continue
            for text, source, confidence in _page_sources(page):
                # Native text wins for this field/page; OCR is used only if it
                # did not produce a candidate on that same page.
                if source == "Tesseract OCR" and any(
                    found.get("page") == page.page_number for found in native_occurrences
                ):
                    continue
                lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines()]
                for index, line in enumerate(lines):
                    for alias in aliases:
                        matched = _find_label(line, alias, mode, known_field_labels)
                        if not matched:
                            continue
                        value = _value_after_label(line, matched.end(), all_labels)
                        if not value:
                            value = next((candidate for candidate in lines[index + 1:index + 4]
                                          if candidate and not _looks_like_label(
                                              candidate, [re.escape(x) for x in all_labels])), "")
                        key = (page.page_number, value.casefold())
                        if source != "Tesseract OCR":
                            # Preserve two occurrences of the same label/value
                            # on one page; only collapse OCR duplicates later.
                            native_key = (page.page_number, index, value.casefold())
                            if value and native_key not in seen_native:
                                seen_native.add(native_key)
                                native_occurrences.append({
                                    "value": value, "page": page.page_number,
                                    "source_label": matched.group(0).strip(" :：-\t"), "source_line": line, "source": source,
                                    "confidence": confidence,
                                    "low_confidence_words": page.low_confidence_words,
                                })
                        elif value and key not in seen_ocr:
                            seen_ocr.add(key)
                            ocr_occurrences.append({
                                "value": value, "page": page.page_number,
                                "source_label": matched.group(0).strip(" :：-\t"),
                                "source_line": line, "source": source,
                                "confidence": confidence,
                                "low_confidence_words": page.low_confidence_words,
                            })
                        break

        native_keys = {(item["page"], item["value"].casefold()) for item in native_occurrences}
        occurrences = native_occurrences + [
            item for item in ocr_occurrences
            if (item["page"], item["value"].casefold()) not in native_keys
        ]
        # English labels always outrank Urdu fallback labels, regardless of page order.
        occurrences.sort(key=lambda found: (
            contains_urdu(found.get("source_label", "")),
            found.get("source") == "Tesseract OCR",
        ))
        occurrence, occurrence_warning = parse_occurrence(
            item.get("occurrence", 1)
        )
        configuration_warning = (
            str(item.get("configuration_warning") or "").strip()
            or occurrence_warning
        )
        occurrence_index = occurrence - 1
        if not configuration_warning and occurrence_index < len(occurrences):
            found = occurrences[occurrence_index]
            target_cell = item["target_cell"]
            # Data-sheet destinations are authoritative; a learned alias
            # must never redirect a field into a form sheet.
            target_sheet = item.get("target_sheet") or "Data"
            learned_field = next((rule.get("field") for rule in matching_rules
                                  if rule.get("field")), item["field"])
            value = found["value"]
            field_key = re.sub(r"[^a-z]", "", str(item.get("field", "")).casefold())
            # A single printed Branch line contains both the branch code and name.
            # Split it for the two distinct Data destinations instead of flagging
            # the shared label as an ambiguous mapping.
            if field_key == "branchcode":
                branch_match = re.search(r"\b(\d{3,})\s*[-–:]\s*(.+)$", value)
                if branch_match:
                    value = branch_match.group(1)
            elif field_key == "branchname":
                branch_match = re.search(r"\b\d{3,}\s*[-–:]\s*(.+)$", value)
                if branch_match:
                    value = branch_match.group(1).strip()
            source_alias_key = re.sub(
                r"[^a-z0-9\u0600-\u06ff]", "",
                str(found.get("source_label", "")).casefold(),
            )
            results.append({
                "field": learned_field, "value": value,
                "page": found["page"], "source": found["source"],
                "source_label": found["source_label"],
                "source_line": found.get("source_line", ""),
                "target_cell": target_cell, "target_sheet": target_sheet,
                "section_context": item.get("section_context", ""),
                "existing_excel_value": item.get("data_value"),
                "extractor_row": item.get("extractor_row"),
                "confidence": found["confidence"],
                "low_confidence_words": found.get("low_confidence_words", 0), "needs_review": True,
                "ambiguous": (
                    field_key not in ("branchname", "branchcode")
                    and any(
                        (str(other.get("target_sheet") or "Data"),
                         str(other.get("target_cell") or "").upper())
                        != (str(item.get("target_sheet") or "Data"),
                            str(item.get("target_cell") or "").upper())
                        and int(other.get("occurrence") or 1) ==
                            int(item.get("occurrence") or 1)
                        and source_alias_key in {
                            re.sub(r"[^a-z0-9\u0600-\u06ff]", "", str(alias).casefold())
                            for alias in other_aliases
                        }
                        for other, other_aliases, _ in prepared
                    )
                ),
                "value_type": item.get("value_type", "Text"),
                "suspicious_value": is_suspicious_value(found["value"]),
                "requires_english": contains_urdu(found["value"]),
            })

    # Keep every Data-sheet destination visible in review, including fields
    # whose labels are absent from this particular PDF. This makes it clear
    # what was searched and prevents a one-match result from hiding the rest.
    found_targets = {
        (str(item.get("target_sheet") or "Data"), str(item.get("target_cell") or "").upper())
        for item in results if item.get("target_cell") and not item.get("not_found")
    }
    for item in schema:
        target = str(item.get("target_cell") or "").upper()
        sheet = str(item.get("target_sheet") or "Data")
        if not target or (sheet, target) in found_targets:
            continue
        results.append({
            "field": item.get("field", target),
            "value": "",
            "page": "—",
            "source": "Not found in PDF",
            "source_label": item.get("pdf_label", item.get("field", "")),
            "source_line": "",
            "target_cell": item.get("target_cell"),
            "target_sheet": sheet,
            "section_context": item.get("section_context", ""),
            "existing_excel_value": item.get("data_value"),
            "configuration_warning": str(item.get("configuration_warning") or "").strip(),
            "validation_error": configuration_warning if configuration_warning else "",
            "extractor_row": item.get("extractor_row"),
            "confidence": None,
            "needs_review": True,
            "ambiguous": False,
            "value_type": item.get("value_type", "Text"),
            "suspicious_value": False,
            "requires_english": False,
            "not_found": True,
        })

    # User-taught standalone rules can add a field missing from PDF_Extractor.
    if learning_store:
        known_targets = {item.get("target_cell") for item in schema}
        for rule in learning_store.rules:
            if not rule.get("enabled", True):
                continue
            target_cell = rule.get("target_cell", "").strip()
            alias = rule.get("alias", "").strip()
            if (not target_cell or not alias or target_cell in known_targets
                    or rule.get("form", "*") not in ("*", form)):
                continue
            found = None
            for page in pages:
                for text, source, confidence in _page_sources(page):
                    lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines()]
                    for index, line in enumerate(lines):
                        match = _find_label(line, alias, "exact", known_field_labels)
                        if not match:
                            continue
                        value = _value_after_label(line, match.end(), all_labels)
                        if not value:
                            value = next((candidate for candidate in lines[index + 1:index + 4]
                                          if candidate and not _looks_like_label(
                                              candidate, [re.escape(x) for x in all_labels])), "")
                        if value:
                            found = {
                                "value": value, "page": page.page_number,
                                "source_label": match.group(0).strip(" :：-\t"),
                                "source_line": line,
                                "source": source + " + learned label",
                                "confidence": confidence,
                                "low_confidence_words": page.low_confidence_words,
                            }
                            break
                    if found:
                        break
                if found:
                    break
            if found:
                results.append({
                    "field": rule.get("field", alias), "value": found["value"],
                    "page": found["page"], "source": found["source"],
                    "source_label": found["source_label"],
                    "source_line": found.get("source_line", ""), "target_cell": target_cell,
                    "target_sheet": rule.get("target_sheet") or "Data",
                    "confidence": found["confidence"],
                    "low_confidence_words": found.get("low_confidence_words", 0), "needs_review": True,
                    "ambiguous": False, "value_type": "Text",
                    "suspicious_value": is_suspicious_value(found["value"]),
                    "requires_english": contains_urdu(found["value"]),
                })
    return results


def normalize_candidate_value(value: str, value_type: str = "Text"):
    """Apply safe workbook type hints without discarding identifiers or leading zeros."""
    text = str(value or "").strip()
    kind = (value_type or "Text").casefold()
    if kind == "upper":
        return text.upper()
    if kind == "number" and re.fullmatch(r"[0-9]+", text):
        if len(text) > 1 and text.startswith("0"):
            return text
        try:
            return int(text)
        except ValueError:
            return text
    return text


def detect_form_scope(pages: list[ExtractedPage], available_scopes: list[str]) -> str:
    """Infer ownership and product type separately (for example, Joint Savings)."""
    text = " ".join(
        source_text
        for page in pages
        for source_text in (page.text, page.ocr_text)
        if source_text
    ).casefold()
    patterns = {
        "joint": (
            r"\bjoint\s+account\b",
            r"\bjoint\s+applicant\b",
            r"\bjoint\s+savings?\b",
            r"\bjoint\s+current\b",
        ),
        "minor": (
            r"\bminor\s+account\b",
            r"\bminor\s+savings?\b",
            r"\baccount\s+for\s+minor\b",
        ),
        "asaan": (r"\basaan\b", r"\bsimplified\s+account\b"),
        "current": (r"\bcurrent\s+account\b",),
        "savings": (r"\bsavings?\s+account\b",),
    }
    detected = {
        kind for kind, regexes in patterns.items()
        if any(re.search(pattern, text) for pattern in regexes)
    }
    if not detected:
        return "*"
    normalized_scopes = [
        (scope, re.sub(r"[^a-z]", "", scope.casefold()))
        for scope in available_scopes
    ]
    # Joint is an ownership attribute; savings/current/Asaan is the product.
    # Match both when a workbook has a combined form name.
    for scope, normalized in normalized_scopes:
        if detected.issubset(set(patterns)) and all(
            token in normalized for token in detected
        ):
            return scope
    if len(detected) == 1:
        kind = next(iter(detected))
        for scope, normalized in normalized_scopes:
            if kind in normalized:
                return scope
    # If a joint form is explicitly identified but the workbook only has a
    # generic joint template, prefer it rather than treating product words as conflict.
    if "joint" in detected:
        for scope, normalized in normalized_scopes:
            if "joint" in normalized:
                return scope
    return "*"
