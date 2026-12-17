"""Read master data and extraction metadata from the existing workbook."""
from __future__ import annotations

from pathlib import Path
from openpyxl import load_workbook


def read_master_data(path: str | Path, sheet_name: str = "Data") -> dict[str, str]:
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        if sheet_name not in wb.sheetnames:
            raise ValueError(f"Workbook has no '{sheet_name}' sheet.")
        ws = wb[sheet_name]
        values: dict[str, str] = {}
        for row in ws.iter_rows():
            for col in range(0, len(row) - 1, 2):
                label, value = row[col].value, row[col + 1].value
                if label is None or str(label).strip() == "":
                    continue
                if value is not None and str(value).strip() != "":
                    values[str(label).strip()] = str(value).strip()
        return values
    finally:
        wb.close()


def read_extraction_schema(path: str | Path) -> list[dict]:
    """Read the existing PDF_Extractor field targets and matching rules."""
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        if "PDF_Extractor" not in wb.sheetnames:
            # Data-sheet fallback extraction is still available for simpler workbooks.
            return []
        ws = wb["PDF_Extractor"]
        schema = []
        for row in range(7, ws.max_row + 1):
            field, target, label = ws.cell(row, 3).value, ws.cell(row, 6).value, ws.cell(row, 7).value
            if not field or not target or not label:
                continue
            schema.append({
                "field": str(field).strip(), "target_cell": str(target).strip(),
                "pdf_label": str(label).strip(),
                "match_mode": str(ws.cell(row, 8).value or "Exact").strip(),
                "occurrence": int(ws.cell(row, 9).value or 1),
                "value_type": str(ws.cell(row, 10).value or "Text").strip(),
                "extractor_row": row,
            })
        return schema
    finally:
        wb.close()


def read_label_catalog(path: str | Path) -> dict[str, list[str]]:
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


def read_urdu_character_map(path: str | Path) -> dict[int, str]:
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
    """Read the known identity cells used by this workbook's Data master sheet."""
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        if "Data" not in wb.sheetnames:
            raise ValueError("Workbook has no Data sheet.")
        ws = wb["Data"]
        return {
            "name": str(ws["E7"].value or "").strip(),
            "account_number": str(ws["E6"].value or "").strip(),
            "cnic": str(ws["E13"].value or "").strip(),
            "cif": str(ws["H8"].value or "").strip(),
        }
    finally:
        wb.close()


def read_data_extraction_schema(path: str | Path, configured_schema: list[dict] | None = None) -> list[dict]:
    """Discover adjacent Data-sheet label/value pairs without assuming fixed columns.

    The workbook may have several side-by-side label/value blocks (for example
    D/E, G/H and J/K). Identify label columns by repeated adjacent values and
    label-cell formatting, then preserve each destination independently. This
    avoids treating customer values as labels and allows repeated labels at
    different destinations.
    """
    wb = load_workbook(path, read_only=False, data_only=True)
    try:
        if "Data" not in wb.sheetnames:
            return []
        ws = wb["Data"]
        configured = {
            str(item.get("target_cell", "")).strip().upper()
            for item in (configured_schema or [])
            if item.get("target_cell")
        }

        single_word_labels = {
            "cnic", "iban", "cif", "dob", "city", "country",
            "branch", "title", "gender", "mobile", "relation",
        }
        possible_label_columns = set()
        for col in range(1, ws.max_column):
            populated = [
                ws.cell(row, col) for row in range(1, ws.max_row + 1)
                if isinstance(ws.cell(row, col).value, str)
                and str(ws.cell(row, col).value).strip()
            ]
            if not populated:
                continue
            paired = sum(
                1 for cell in populated
                if ws.cell(cell.row, col + 1).value not in (None, "")
            )
            styled = sum(
                1 for cell in populated
                if (cell.fill and cell.fill.fill_type == "solid")
                or (cell.font and cell.font.bold)
            )
            different_style = sum(
                1 for cell in populated
                if ws.cell(cell.row, col + 1).style_id != cell.style_id
            )
            pair_ratio = paired / len(populated)
            style_ratio = styled / len(populated)
            different_style_ratio = different_style / len(populated)
            label_like = sum(
                1 for cell in populated
                if len(str(cell.value).strip().split()) >= 2
                or str(cell.value).strip().casefold() in single_word_labels
                or (cell.fill and cell.fill.fill_type == "solid")
                or (cell.font and cell.font.bold)
            )
            repeated_block = (
                len(populated) >= 2 and paired >= 2
                and ((pair_ratio >= 0.45 and style_ratio >= 0.5)
                     or pair_ratio >= 0.75)
            )
            styled_empty_block = (
                len(populated) >= 2 and styled >= 2
                and style_ratio >= 0.75 and different_style_ratio >= 0.75
            )
            single_row_pair = paired >= 1 and label_like >= 1
            if repeated_block or styled_empty_block or single_row_pair:
                possible_label_columns.add(col)

        label_terms = {
            "account", "number", "name", "mobile", "branch", "address",
            "cnic", "cif", "date", "country", "city", "income",
            "occupation", "contact", "type", "email", "iban", "relation",
            "relationship", "father", "mother", "source", "fund",
            "employer", "department", "remitter", "title", "birth",
            "expiry", "issue", "dob", "code", "mode",
        }
        # A value cell may itself look like a label (e.g. "John Smith").
        # If the next cell contains a known label phrase, this column is the
        # preceding value column, not another label column.
        for col in list(possible_label_columns):
            next_values = [
                ws.cell(row, col + 1).value for row in range(1, ws.max_row + 1)
            ]
            populated_next = [
                value for value in next_values if isinstance(value, str) and value.strip()
            ]
            label_like_next = sum(
                1 for value in populated_next
                if any(term in value.casefold() for term in label_terms)
            )
            if populated_next and label_like_next / len(populated_next) >= 0.5:
                possible_label_columns.discard(col)

        # If two adjacent columns still look like label columns, the latter
        # is normally the value column of the former (for example J/K).
        label_columns = sorted(
            col for col in possible_label_columns
            if col - 1 not in possible_label_columns
        )

        section_terms = (
            "DETAILS", "INFORMATION", "ANNEXURE", "DECLARATION",
            "CHECKLIST", "SECTION", "AOF / KYC", "ANEXURE", "ASSAN ACCOUNT", "ASAAN ACCOUNT",
        )
        results = []
        seen_targets = set(configured)
        for row in range(1, ws.max_row + 1):
            for col in label_columns:
                label_cell = ws.cell(row, col)
                value_cell = ws.cell(row, col + 1)
                if not isinstance(label_cell.value, str):
                    continue
                label_text = label_cell.value.strip()
                if not label_text or len(label_text) > 100 or "\n" in label_text:
                    continue
                upper = label_text.upper()
                if any(term in upper for term in section_terms):
                    continue
                target = value_cell.coordinate
                if target.upper() in seen_targets:
                    continue
                # Ignore numeric-only strings and obvious values accidentally
                # placed in a label column; real labels contain alphabetic text.
                if not any(char.isalpha() for char in label_text):
                    continue
                seen_targets.add(target.upper())
                results.append({
                    "field": label_text,
                    "target_cell": target,
                    "pdf_label": label_text,
                    "match_mode": "Exact",
                    "occurrence": 1,
                    "value_type": "Text",
                    "extractor_row": None,
                    "source": "Data sheet fallback",
                })
        return results
    finally:
        wb.close()
