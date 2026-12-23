"""Read master data and extraction metadata from the existing workbook."""
from __future__ import annotations

from pathlib import Path
from functools import lru_cache
import copy
from openpyxl import load_workbook

def normalize_data_target(value) -> str:
    """Normalize a Data destination cell, including absolute/sheet-qualified refs."""
    target = str(value or "").strip().replace("$", "")
    if "!" in target:
        sheet, target = target.rsplit("!", 1)
        sheet = sheet.strip().strip("'").strip('"').casefold()
        if sheet != "data":
            return ""
    return target.strip().upper()


def parse_occurrence(value) -> tuple[int, str]:
    """Parse a positive whole-number occurrence without aborting workbook import."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return 1, ""
    if isinstance(value, bool):
        return 1, "Occurrence must be a positive whole number; verify the PDF_Extractor setting."
    try:
        if isinstance(value, int):
            parsed = value
        elif isinstance(value, float):
            if not value.is_integer():
                raise ValueError
            parsed = int(value)
        else:
            text = str(value).strip()
            if not text.isdecimal():
                raise ValueError
            parsed = int(text)
        if parsed < 1:
            raise ValueError
        return parsed, ""
    except (TypeError, ValueError, OverflowError):
        return 1, "Occurrence must be a positive whole number; verify the PDF_Extractor setting."




def read_master_data(path: str | Path, sheet_name: str = "Data") -> dict[str, str]:
    """Read populated values from the workbook's discovered label/value schema.

    No fixed column coordinates or form-specific block layout are assumed.
    Formula cells are not treated as customer-entered values.
    """
    if sheet_name != "Data":
        wb = load_workbook(path, read_only=True, data_only=False)
        try:
            if sheet_name not in wb.sheetnames:
                return {}
            ws = wb[sheet_name]
            values = {}
            for row in ws.iter_rows():
                for index in range(len(row) - 1):
                    label, value = row[index].value, row[index + 1].value
                    if (isinstance(label, str) and label.strip()
                            and value not in (None, "")
                            and not (isinstance(value, str) and value.startswith("="))):
                        values[label.strip()] = str(value).strip()
            return values
        finally:
            wb.close()

    values: dict[str, str] = {}
    for item in read_data_extraction_schema(path):
        label = str(item.get("field") or "").strip()
        value = item.get("data_value")
        if not label or value in (None, ""):
            continue
        if isinstance(value, str) and value.startswith("="):
            continue
        values[label] = str(value).strip()
    return values


def _read_extraction_schema_uncached(path: str | Path) -> list[dict]:
    """Read the existing PDF_Extractor field targets and matching rules."""
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        if "PDF_Extractor" not in wb.sheetnames:
            # Data-sheet fallback extraction is still available for simpler workbooks.
            return []
        ws = wb["PDF_Extractor"]
        schema = []
        # Newer workbooks can use an explicit Review Only / Verify Only column.
        # Existing workbooks remain compatible with the historical target-cell
        # marker until their configuration is migrated by the operator.
        flag_columns = {}
        for header_row in range(1, min(6, ws.max_row) + 1):
            for column in range(1, ws.max_column + 1):
                header = str(ws.cell(header_row, column).value or "").strip().casefold()
                if header in {"review only", "verify only", "review_only"}:
                    flag_columns[column] = header_row
        for row in range(7, ws.max_row + 1):
            field, target, label = ws.cell(row, 3).value, ws.cell(row, 6).value, ws.cell(row, 7).value
            if not field or not target or not label:
                continue
            occurrence, occurrence_warning = parse_occurrence(ws.cell(row, 9).value)
            explicit_review_only = False
            for column in flag_columns:
                flag = ws.cell(row, column).value
                if isinstance(flag, bool):
                    explicit_review_only = explicit_review_only or flag
                else:
                    explicit_review_only = explicit_review_only or str(flag or "").strip().casefold() in {
                        "yes", "true", "1", "on", "review only", "verify only",
                    }
            legacy_review_only = "verify only" in str(target).casefold()
            schema.append({
                "field": str(field).strip(), "target_cell": str(target).strip(),
                "pdf_label": str(label).strip(),
                "match_mode": str(ws.cell(row, 8).value or "Exact").strip(),
                "occurrence": occurrence,
                "configuration_warning": occurrence_warning,
                "value_type": str(ws.cell(row, 10).value or "Text").strip(),
                "review_only": explicit_review_only or legacy_review_only,
                "extractor_row": row,
            })
        return schema
    finally:
        wb.close()


def _read_label_catalog_uncached(path: str | Path) -> dict[str, list[str]]:
    """Read English label synonyms from the user's editable Labels sheet."""
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        if "Labels" not in wb.sheetnames:
            return {}
        ws = wb["Labels"]
        catalog: dict[str, list[str]] = {}
        for row in range(2, ws.max_row + 1):
            canonical, synonyms = ws.cell(row, 1).value, ws.cell(row, 2).value
            urdu_label = ws.cell(row, 4).value
            if not canonical:
                continue
            labels = [str(canonical).strip()]
            if synonyms:
                labels.extend(part.strip() for part in str(synonyms).split("|") if part.strip())
            if urdu_label:
                labels.append(str(urdu_label).strip())
            catalog[str(canonical).strip()] = labels
        return catalog
    finally:
        wb.close()


def _read_urdu_character_map_uncached(path: str | Path) -> dict[int, str]:
    """Load the workbook's Unicode-codepoint to base-letter map."""
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        if "Urdu_Map" not in wb.sheetnames:
            return {}
        ws = wb["Urdu_Map"]
        mapping = {}
        for code, base in ws.iter_rows(min_row=2, max_col=2, values_only=True):
            try:
                if code is not None and base:
                    mapping[int(code)] = str(base)
            except (TypeError, ValueError):
                continue
        return mapping
    finally:
        wb.close()


def normalize_urdu_text(text: str, mapping: dict[int, str]) -> str:
    """Replace private/custom mapped codepoints with the workbook's base letters."""
    return "".join(mapping.get(ord(char), char) for char in text)


def read_master_identity(path: str | Path) -> dict[str, str]:
    """Read identity values from labelled Data fields, regardless of cell layout."""
    from .reconcile import identity_key_for_label
    identity: dict[str, str] = {}
    for item in read_data_extraction_schema(path):
        key = identity_key_for_label(str(item.get("field") or ""))
        value = str(item.get("data_value") or "").strip()
        if key and value and key not in identity:
            identity[key] = value
    return identity


def read_data_extraction_schema(path: str | Path, configured_schema: list[dict] | None = None) -> list[dict]:
    """Build the extraction target list from Data; PDF_Extractor supplies PDF-label hints only.

    Every labelled Data cell is included, even when its value cell is blank.
    Configured rows are joined by target cell, never used as the field list.
    """
    wb = load_workbook(path, read_only=False, data_only=False)
    try:
        if "Data" not in wb.sheetnames:
            # A destination schema is optional for general PDF reading.
            return []
        ws = wb["Data"]
        configured_by_target = {
            normalize_data_target(item.get("target_cell")): item
            for item in (configured_schema or [])
            if normalize_data_target(item.get("target_cell"))
        }
        section_terms = {
            "details", "information", "annex", "appendix",
            "declaration", "checklist", "section", "annexure", "anexure",
        }
        section_heading_tokens = {
            "details", "information", "annex", "appendix", "annexure", "anexure",
            "declaration", "checklist", "section",
        }
        single_word_labels = {
            "id", "reference", "number", "code", "city", "country", "title",
            "gender", "phone", "mobile", "relation", "name", "address",
            "relationship", "date", "email", "status", "type", "category",
            "amount", "currency", "quantity", "description", "notes",
            "employer", "company", "organization", "owner", "manager",
            "employee", "department", "role", "position", "project",
        }

        # Identify the left-hand columns of adjacent label/value blocks. Styled
        # label cells count even when the corresponding value cell is empty.
        candidate_columns: set[int] = set()
        for col in range(1, ws.max_column + 1):
            populated = [
                ws.cell(row, col) for row in range(1, ws.max_row + 1)
                if isinstance(ws.cell(row, col).value, str)
                and str(ws.cell(row, col).value).strip()
            ]
            if not populated:
                continue
            styled = sum(1 for cell in populated
                         if cell.fill and cell.fill.fill_type == "solid")
            paired = sum(1 for cell in populated
                         if ws.cell(cell.row, col + 1).value not in (None, "")
                         or ws.cell(cell.row, col + 1).has_style)
            different_style = sum(1 for cell in populated
                                  if ws.cell(cell.row, col + 1).style_id != cell.style_id)
            style_ratio = styled / len(populated)
            pair_ratio = paired / len(populated)
            different_ratio = different_style / len(populated)
            label_like = sum(
                1 for cell in populated
                if len(str(cell.value).strip().split()) >= 2
                or str(cell.value).strip().casefold() in single_word_labels
            )
            if ((len(populated) >= 2 and styled >= 2 and style_ratio >= 0.55
                 and different_ratio >= 0.55)
                or (len(populated) >= 2 and pair_ratio >= 0.5 and label_like >= 2)
                or (len(populated) == 1 and pair_ratio >= 1.0 and label_like >= 1)):
                candidate_columns.add(col)

        # In compact alternating layouts, multiword customer values can
        # resemble labels. Treat each contiguous run as alternating
        # label/value columns, starting with the leftmost candidate.
        label_columns: list[int] = []
        ordered_candidates = sorted(candidate_columns)
        index = 0
        while index < len(ordered_candidates):
            run = [ordered_candidates[index]]
            index += 1
            while (index < len(ordered_candidates)
                   and ordered_candidates[index] == run[-1] + 1):
                run.append(ordered_candidates[index])
                index += 1
            label_columns.extend(run[::2])
        results: list[dict] = []
        seen_targets: set[str] = set()
        section_context_by_column: dict[int, str] = {}
        for row in range(1, ws.max_row + 1):
            for col in label_columns:
                label_cell = ws.cell(row, col)
                value_cell = ws.cell(row, col + 1)
                if not isinstance(label_cell.value, str):
                    continue
                label_text = " ".join(label_cell.value.split()).strip()
                if not label_text or len(label_text) > 100:
                    continue
                normalized_heading = " ".join(label_text.casefold().split()).strip(" :.-")
                uppercase_heading = (
                    label_text.isupper()
                    and value_cell.value in (None, "")
                    and not value_cell.has_style
                    and bool(section_heading_tokens.intersection(
                        {word.strip(" :.-") for word in label_text.casefold().split()}
                    ))
                )
                if normalized_heading in section_terms or uppercase_heading:
                    section_context_by_column[col] = label_text
                    continue
                if not any(char.isalpha() for char in label_text):
                    continue

                target_cell = value_cell.coordinate
                for merged in ws.merged_cells.ranges:
                    if value_cell.coordinate in merged:
                        target_cell = ws.cell(merged.min_row, merged.min_col).coordinate
                        break
                target_key = target_cell.upper()
                if target_key in seen_targets:
                    continue
                seen_targets.add(target_key)
                configured = configured_by_target.get(target_key, {})
                value_type = str(configured.get("value_type") or "Text").strip()
                pdf_label = str(configured.get("pdf_label") or label_text).strip()
                occurrence, occurrence_warning = parse_occurrence(
                    configured.get("occurrence", 1)
                )
                configuration_warning = (
                    str(configured.get("configuration_warning") or "").strip()
                    or occurrence_warning
                )
                results.append({
                    "field": label_text,
                    "target_cell": target_cell,
                    "target_sheet": "Data",
                    "section_context": section_context_by_column.get(col, ""),
                    "pdf_label": pdf_label,
                    "match_mode": str(configured.get("match_mode") or "Exact").strip(),
                    "occurrence": occurrence,
                    "configuration_warning": configuration_warning,
                    "value_type": value_type,
                    "extractor_row": configured.get("extractor_row"),
                    "source": "Data sheet",
                    "data_value": value_cell.value,
                })
        return results
    finally:
        wb.close()



@lru_cache(maxsize=64)
def _cached_workbook_metadata(
    kind: str, path_text: str, modified_ns: int, file_size: int
):
    """Cache reusable workbook structure; the file fingerprint invalidates edits.

    Master/customer values are deliberately never stored in this cache.
    """
    path = Path(path_text)
    if kind == "extraction_schema":
        return _read_extraction_schema_uncached(path)
    if kind == "label_catalog":
        return _read_label_catalog_uncached(path)
    if kind == "urdu_character_map":
        return _read_urdu_character_map_uncached(path)
    raise ValueError(f"Unknown workbook metadata cache kind: {kind}")


def _read_cached_metadata(kind: str, path: str | Path):
    resolved = Path(path).expanduser().resolve()
    stat = resolved.stat()
    result = _cached_workbook_metadata(
        kind, str(resolved), stat.st_mtime_ns, stat.st_size
    )
    # Return independent objects so a caller cannot mutate cached metadata.
    return copy.deepcopy(result)


def read_extraction_schema(path: str | Path) -> list[dict]:
    """Read cached extraction rules, refreshing automatically after file edits."""
    return _read_cached_metadata("extraction_schema", path)


def read_label_catalog(path: str | Path) -> dict[str, list[str]]:
    """Read cached label aliases, refreshing automatically after file edits."""
    return _read_cached_metadata("label_catalog", path)


def read_urdu_character_map(path: str | Path) -> dict[int, str]:
    """Read cached Urdu character mappings, refreshing after file edits."""
    return _read_cached_metadata("urdu_character_map", path)


def clear_workbook_metadata_cache() -> None:
    """Clear reusable metadata after an in-app workbook configuration edit."""
    _cached_workbook_metadata.cache_clear()
