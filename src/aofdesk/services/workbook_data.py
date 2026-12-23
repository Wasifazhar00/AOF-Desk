"""Read master data and extraction metadata from the existing workbook."""
from __future__ import annotations

from pathlib import Path
from functools import lru_cache
import logging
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
    # Style metadata is required to distinguish AOF label/value blocks from
    # legacy alternating pairs; read_only worksheets expose ReadOnlyCell
    # objects without style_id/fill information.
    wb = load_workbook(path, read_only=False, data_only=True)
    try:
        if sheet_name not in wb.sheetnames:
            raise ValueError(f"Workbook has no '{sheet_name}' sheet.")
        ws = wb[sheet_name]
        values: dict[str, str] = {}
        # The standard AOF master sheet uses three side-by-side blocks:
        # D/E, G/H and J/K. Older/simple workbooks use alternating pairs
        # from A/B onward. Detect the AOF layout from its label columns so
        # value columns are never accidentally treated as labels.
        aof_label_columns = (3, 6, 9)  # zero-based D, G, J

        # Do not identify the AOF layout merely because D/G/J contain text:
        # in legacy alternating-pair workbooks those columns are value
        # columns and commonly contain customer names or addresses. The AOF
        # label columns are consistently styled differently from their
        # adjacent value cells. Require a real label/value style pattern in
        # at least two of the three blocks before selecting the AOF layout.
        aof_layout_blocks = 0
        for col in aof_label_columns:
            populated = [
                ws.cell(row, col + 1)
                for row in range(1, ws.max_row + 1)
                if isinstance(ws.cell(row, col + 1).value, str)
                and str(ws.cell(row, col + 1).value).strip()
            ]
            if len(populated) < 2:
                continue
            styled_labels = sum(
                1 for cell in populated
                if cell.fill and cell.fill.fill_type == "solid"
            )
            distinct_value_styles = sum(
                1 for cell in populated
                if ws.cell(cell.row, col + 2).style_id != cell.style_id
            )
            count = len(populated)
            if styled_labels / count >= 0.55 and distinct_value_styles / count >= 0.55:
                aof_layout_blocks += 1
        has_aof_layout = aof_layout_blocks >= 2
        if not has_aof_layout:
            # If the three AOF label/value positions are populated but the
            # template lacks the expected style cues, the alternating-pair
            # fallback may misread the workbook. Keep the fallback for legacy
            # files, but make the ambiguity visible in application diagnostics.
            label_terms = (
                "account", "customer", "branch", "cnic", "name", "address",
                "date", "number", "contact", "email", "profession", "occupation",
                "remitter", "fund", "source", "relation", "type", "code",
                "city", "state", "title",
            )
            plausible_blocks = 0
            for col in aof_label_columns:
                label_count = sum(
                    1 for row in range(1, ws.max_row + 1)
                    if (
                        ws.cell(row, col + 1).value not in (None, "")
                        and ws.cell(row, col + 2).value not in (None, "")
                        and any(
                            term in str(ws.cell(row, col + 1).value).casefold()
                            for term in label_terms
                        )
                    )
                )
                if label_count >= 2:
                    plausible_blocks += 1
            if plausible_blocks >= 2:
                logging.getLogger(__name__).warning(
                    "Data sheet may use the D/E, G/H, J/K AOF layout, but its "
                    "style cues did not pass detection; alternating-pair fallback "
                    "was used. Verify the label/value mapping before saving."
                )
        pair_starts = aof_label_columns if has_aof_layout else tuple(
            range(0, max(0, ws.max_column - 1), 2)
        )
        for row in ws.iter_rows():
            for col in pair_starts:
                if col + 1 >= len(row):
                    continue
                label, value = row[col].value, row[col + 1].value
                if label is None or str(label).strip() == "":
                    continue
                if value is not None and str(value).strip() != "":
                    values[str(label).strip()] = str(value).strip()
        return values
    finally:
        wb.close()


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
            # The NBP PDF's printed label is extracted as "IBAN (IBAN)"
            # because its English label and Urdu-script hint share one cell.
            if str(canonical).strip().casefold() == "iban":
                labels.append("IBAN (IBAN)")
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
            raise ValueError(
                "This workbook has no Data sheet. AOF Desk requires the Data master sheet; "
                "PDF_Extractor cannot be used as a substitute field list."
            )
        ws = wb["Data"]
        configured_by_target = {
            normalize_data_target(item.get("target_cell")): item
            for item in (configured_schema or [])
            if normalize_data_target(item.get("target_cell"))
        }
        section_terms = (
            "DETAILS", "INFORMATION", "ANNEXURE", "DECLARATION", "CHECKLIST",
            "SECTION", "AOF / KYC", "ANEXURE",
            "REMITTANCE ANEXURE", "E REMITTNACE",
        )
        single_word_labels = {
            "cnic", "iban", "cif", "dob", "city", "country", "branch", "title",
            "gender", "mobile", "relation", "name", "address", "relationship",
            "date", "email", "profession",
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
                if any(term in label_text.upper() for term in section_terms):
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
                # Correct two known workbook hints that point at a semantically
                # different field in the supplied NBP template. A generic
                # "Customer Type" is not an account mandate; "Contact No" on
                # this form belongs to the Next-of-Kin block, not an alternate
                # customer contact number.
                from .learning import normalize_label
                normalized_field = normalize_label(label_text)
                normalized_hint = normalize_label(pdf_label)
                if normalized_field == "mandate of account" and normalized_hint == "customer type":
                    pdf_label = "Account Operation Mode"
                elif normalized_field in ("contact no (other)", "contact no other") and normalized_hint == "contact no":
                    pdf_label = "Other Contact No"
                # These Data destinations describe the customer's own business,
                # not the employer fields used elsewhere in the AOF. The older
                # extractor rows incorrectly pointed both at "Employer Name".
                # Resolve business hints from the actual Data label, not a
                # hard-coded cell coordinate. Templates may move these fields.
                if normalized_field in {
                    "name of customers business", "name of customer business",
                    "name of customer s business", "name of customers s business",
                    "business name", "name of business",
                }:
                    pdf_label = "Business Name"
                elif normalized_field in {
                    "nature of customers business", "nature of customer business",
                    "nature of customer s business", "nature of customers s business",
                    "nature of business", "business nature",
                }:
                    pdf_label = "Nature of Business"
                # The workbook's second address line is explicitly the city /
                # tehsil field; the PDF prints it under the separate City label.
                if value_type.casefold() == "addr2":
                    pdf_label = "City"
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
