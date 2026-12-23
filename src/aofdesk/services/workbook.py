"""Safe workbook inspection, backups, and explicit selective updates."""
from pathlib import Path
from datetime import datetime
import shutil
from openpyxl import load_workbook
from openpyxl.comments import Comment
from .backup import backup_file
from .excel_safety import (
    normalize_single_cell_address, set_openpyxl_literal_value,
    validate_unique_update_destinations,
)


def prepare_working_copy_snapshot(source: str | Path, working_dir: str | Path | None = None) -> Path:
    """Create an exact byte-for-byte working copy without starting Excel.

    Import is a copy-only operation: preserve VBA, drawings, controls, print
    settings and every other workbook part exactly. Excel is started only for
    later operations that actually need to edit the workbook.
    """
    source_path = Path(source).expanduser().resolve()
    if not source_path.is_file():
        raise FileNotFoundError(source_path)
    if source_path.suffix.casefold() not in {".xlsx", ".xlsm"}:
        raise ValueError("Choose an Excel .xlsx or .xlsm workbook.")
    folder = Path(working_dir).expanduser().resolve() if working_dir else source_path.parent
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    destination = folder / f"{source_path.stem}_AOF-Desk_Working_{stamp}{source_path.suffix}"
    shutil.copy2(source_path, destination)
    return destination


def inspect_workbook(path: str | Path) -> dict:
    """Read workbook structure directly from XLSX package XML.

    This avoids loading every formula, style, drawing and cell object merely to
    populate the import summary. It works for both XLSX and XLSM and preserves
    the exact merged-range count shown in the UI.
    """
    import posixpath
    import zipfile
    import xml.etree.ElementTree as ET
    from openpyxl.utils.cell import range_boundaries

    main_ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    office_rel_ns = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
    package_rel_ns = "{http://schemas.openxmlformats.org/package/2006/relationships}"
    try:
        with zipfile.ZipFile(path, "r") as archive:
            workbook_root = ET.fromstring(archive.read("xl/workbook.xml"))
            rels_root = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
            targets = {
                rel.attrib["Id"]: rel.attrib["Target"]
                for rel in rels_root.findall(f"{package_rel_ns}Relationship")
            }
            sheets = []
            names = []
            for sheet in workbook_root.findall(f".//{main_ns}sheet"):
                name = str(sheet.attrib.get("name", ""))
                rel_id = sheet.attrib.get(f"{office_rel_ns}id", "")
                target = targets.get(rel_id, "")
                if not target:
                    continue
                member = (target.lstrip("/") if target.startswith("/")
                          else posixpath.normpath(posixpath.join("xl", target)))
                root = ET.fromstring(archive.read(member))
                dimension = root.find(f"{main_ns}dimension")
                rows = columns = 0
                if dimension is not None and dimension.attrib.get("ref"):
                    _min_col, _min_row, max_col, max_row = range_boundaries(
                        dimension.attrib["ref"]
                    )
                    rows, columns = max_row, max_col
                merged = root.find(f"{main_ns}mergeCells")
                merged_count = len(merged) if merged is not None else 0
                names.append(name)
                sheets.append({
                    "name": name, "rows": rows, "columns": columns,
                    "state": sheet.attrib.get("state", "visible"),
                    "merged_ranges": merged_count,
                })
            return {"sheet_names": names, "sheets": sheets}
    except (KeyError, OSError, ValueError, zipfile.BadZipFile, ET.ParseError):
        # Retain compatibility with unusual but valid workbooks that do not
        # expose the standard package parts expected above.
        wb = load_workbook(path, data_only=False, read_only=True)
        try:
            return {"sheet_names": list(wb.sheetnames), "sheets": [
                {"name": ws.title, "rows": ws.max_row or 0, "columns": ws.max_column or 0,
                 "state": ws.sheet_state, "merged_ranges": 0}
                for ws in wb.worksheets]}
        finally:
            wb.close()


def save_cell_updates(source: str | Path, destination: str | Path,
                      updates: list[dict], backup_dir: str | Path | None = None,
                      backup_reference: str | Path | None = None) -> Path:
    """Write reviewed updates to a validated temporary workbook, then atomically replace output."""
    import os
    import uuid

    source, destination = Path(source), Path(destination)
    if source.resolve() == destination.resolve():
        raise ValueError("Output must be a new file; source workbook is read-only.")
    if not source.is_file():
        raise FileNotFoundError(source)
    destination.parent.mkdir(parents=True, exist_ok=True)
    validate_unique_update_destinations(updates)
    # Preserve both the source and any existing destination before writing.
    backup = backup_file(backup_reference or source, backup_dir)
    if destination.exists():
        backup_file(destination, backup_dir)

    temp_destination = destination.with_name(
        f".{destination.stem}.{uuid.uuid4().hex}.tmp{destination.suffix}"
    )
    try:
        wb = load_workbook(source, keep_vba=source.suffix.lower() == ".xlsm")
        try:
            for item in updates:
                decision = item.get("decision")
                if decision == "keep":
                    continue
                if decision == "clear":
                    value = None
                elif decision == "update":
                    value = item.get("value")
                    if value in (None, ""):
                        raise ValueError("Empty update rejected; choose Clear explicitly.")
                else:
                    raise ValueError(f"Unknown decision: {decision}")
                sheet = item.get("sheet")
                cell = normalize_single_cell_address(item.get("cell"))
                if sheet not in wb.sheetnames:
                    raise ValueError("Update target sheet or cell is invalid.")
                target = wb[sheet][cell]
                if target.data_type == "f":
                    raise ValueError(
                        f"Destination {sheet}!{cell} contains a formula and cannot be overwritten."
                    )
                set_openpyxl_literal_value(target, value)
                if decision == "clear":
                    target.comment = None
                provenance = item.get("provenance") or {}
                if decision == "update" and provenance:
                    details = [
                        f"Source PDF page: {provenance.get('page', 'unknown')}",
                        f"Source method: {provenance.get('method', 'unknown')}",
                        f"Source label: {provenance.get('label', '')}",
                        f"Source bounding box: {provenance.get('bbox', '')}",
                        f"Section: {provenance.get('section', '')}",
                        f"Holder: {provenance.get('holder_index', 1)}",
                        f"Occurrence: {provenance.get('occurrence_role', 'primary')}",
                    ]
                    target.comment = Comment("\n".join(details), "AOF Desk")
            if getattr(wb, "calculation", None) is not None:
                wb.calculation.calcMode = "auto"
                wb.calculation.fullCalcOnLoad = True
                wb.calculation.forceFullCalc = True
            wb.save(temp_destination)
        finally:
            wb.close()

        # Verify ZIP integrity and reopen the generated package before replacing output.
        import zipfile
        with zipfile.ZipFile(temp_destination, "r") as package:
            bad_member = package.testzip()
            if bad_member:
                raise OSError(f"Temporary workbook package is damaged at {bad_member}.")
        check = load_workbook(
            temp_destination, read_only=True,
            keep_vba=temp_destination.suffix.lower() == ".xlsm",
            data_only=False,
        )
        try:
            if "Data" not in check.sheetnames:
                raise ValueError("The reviewed workbook is missing its Data sheet.")
        finally:
            check.close()
        os.replace(temp_destination, destination)
    finally:
        try:
            temp_destination.unlink(missing_ok=True)
        except OSError:
            pass
    return backup

def prepare_working_copy(source: str | Path, working_dir: str | Path | None = None) -> Path:
    """Compatibility fallback: create a copy and add the private review sheet.

    The selected source workbook is only read and copied; it is never opened for
    writing. Common cells, formulas, VBA and page setup are retained as supported
    by openpyxl, but complex Excel shapes, drawings and ActiveX objects may not
    survive. Prefer prepare_working_copy_with_excel when Microsoft Excel exists.
    """
    source = Path(source).expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(source)
    if source.suffix.lower() not in {".xlsx", ".xlsm"}:
        raise ValueError("Choose an Excel .xlsx or .xlsm workbook.")
    folder = Path(working_dir).expanduser().resolve() if working_dir else source.parent
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    destination = folder / f"{source.stem}_AOF-Desk_Working_{stamp}{source.suffix}"
    shutil.copy2(source, destination)

    wb = load_workbook(destination, keep_vba=source.suffix.lower() == ".xlsm")
    try:
        if "Data" not in wb.sheetnames:
            data_ws = wb.create_sheet("Data", 0)
            data_ws["A1"] = "AOF Desk created this blank Data sheet because the selected workbook had no Data master sheet."
            data_ws["A2"] = "Setup required: add each required English field label immediately left of its destination value cell."
            data_ws["A3"] = "Supported label/value pairs: D/E, G/H, and J/K. Existing form sheets are not used to invent the required field list."
            data_ws.column_dimensions["A"].width = 110
            data_ws.freeze_panes = "D1"
        if "AOF_Extraction" not in wb.sheetnames:
            ws = wb.create_sheet("AOF_Extraction")
            ws.append(["Data Field", "Destination Sheet", "Destination Cell", "PDF Label", "Extracted Value", "PDF Page", "Source", "Confidence", "Status", "Verified Correction", "Source bbox", "Extraction method", "Section", "Holder index", "Occurrence role", "Primary page"])
        else:
            ws = wb["AOF_Extraction"]
            expected = ["Data Field", "Destination Sheet", "Destination Cell", "PDF Label", "Extracted Value", "PDF Page", "Source", "Confidence", "Status", "Verified Correction", "Source bbox", "Extraction method", "Section", "Holder index", "Occurrence role", "Primary page"]
            actual = [ws.cell(1, column).value for column in range(1, 17)]
            if actual != expected:
                raise ValueError("A sheet named AOF_Extraction already exists with a different layout. Rename it in the working copy; AOF Desk will not overwrite it.")
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = "A1:P1"
        for column, width in {"A": 28, "B": 20, "C": 18, "D": 28, "E": 36, "F": 12, "G": 20, "H": 14, "I": 18, "J": 36, "K": 30, "L": 18, "M": 24, "N": 14, "O": 18, "P": 14}.items():
            ws.column_dimensions[column].width = width
        if getattr(wb, "calculation", None) is not None:
            wb.calculation.calcMode = "auto"
            wb.calculation.fullCalcOnLoad = True
            wb.calculation.forceFullCalc = True
        wb.save(destination)
    finally:
        wb.close()
    return destination


def _extraction_correction_key(sheet: str | None, cell: str | None) -> str:
    sheet_name = str(sheet or "Data").strip().casefold()
    cell_name = str(cell or "").strip().upper()
    return f"{sheet_name}!{cell_name}" if sheet_name and cell_name else ""


def _record_extraction_correction(mapping: dict[str, str], key: str, value: str) -> None:
    if not key:
        return
    previous = mapping.get(key)
    if previous is not None and previous != value:
        raise ValueError(f"Conflicting verified corrections exist for {key}; resolve them in AOF_Extraction.")
    mapping[key] = value


def write_extraction_candidates(path: str | Path, candidates: list[dict]) -> None:
    """Update only the app-owned review worksheet without starting Excel.

    The review mirror is written directly into the OOXML package. All existing
    worksheet XML, formulas, VBA, drawings, controls, print settings and other
    workbook parts are copied byte-for-byte; only AOF_Extraction is replaced.
    """
    import math
    import os
    import posixpath
    import re
    import tempfile
    import zipfile
    import xml.etree.ElementTree as ET
    from xml.sax.saxutils import escape

    path = Path(path).expanduser().resolve()
    if not path.is_file() or path.suffix.casefold() not in {".xlsx", ".xlsm"}:
        raise ValueError("Choose an existing .xlsx or .xlsm working copy.")

    headers = [
        "Data Field", "Destination Sheet", "Destination Cell", "PDF Label",
        "Extracted Value", "PDF Page", "Source", "Confidence", "Status",
        "Verified Correction", "Source bbox", "Extraction method", "Section",
        "Holder index", "Occurrence role", "Primary page",
    ]
    main_ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    office_rel_ns = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
    package_rel_ns = "{http://schemas.openxmlformats.org/package/2006/relationships}"
    worksheet_rel_type = (
        "http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet"
    )
    worksheet_content_type = (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"
    )

    with zipfile.ZipFile(path, "r") as source_zip:
        names = set(source_zip.namelist())
        workbook_xml = source_zip.read("xl/workbook.xml")
        rels_xml = source_zip.read("xl/_rels/workbook.xml.rels")
        content_types_xml = source_zip.read("[Content_Types].xml")
        workbook_root = ET.fromstring(workbook_xml)
        rels_root = ET.fromstring(rels_xml)
        relationships = {
            item.attrib.get("Id", ""): item.attrib.get("Target", "")
            for item in rels_root.findall(package_rel_ns + "Relationship")
        }
        sheets = workbook_root.findall(f".//{main_ns}sheet")
        review_sheet = next(
            (item for item in sheets if item.attrib.get("name") == "AOF_Extraction"),
            None,
        )
        existing_corrections: dict[str, str] = {}
        if review_sheet is not None:
            rel_id = review_sheet.attrib.get(office_rel_ns + "id", "")
            target = relationships.get(rel_id, "")
            if not target:
                raise ValueError("The AOF_Extraction worksheet relationship is missing.")
            if target.startswith("/"):
                sheet_path = target.lstrip("/")
            elif target.startswith("xl/"):
                sheet_path = posixpath.normpath(target)
            else:
                sheet_path = posixpath.normpath(posixpath.join("xl", target))
            if sheet_path not in names:
                raise ValueError("The AOF_Extraction worksheet XML is missing.")
            # Read the existing operator corrections without opening Excel or
            # saving the workbook through openpyxl.
            workbook = load_workbook(
                path, read_only=True, data_only=True, keep_links=False
            )
            try:
                ws = workbook["AOF_Extraction"]
                actual = [ws.cell(1, column).value for column in range(1, len(headers) + 1)]
                if actual != headers:
                    raise ValueError(
                        "The AOF_Extraction sheet has a different layout; it will not be overwritten."
                    )
                for row in ws.iter_rows(min_row=2, values_only=True):
                    if len(row) > 9:
                        target_sheet = str(row[1] or "Data").strip()
                        target_cell = str(row[2] or "").strip().upper()
                        correction = str(row[9] or "").strip()
                        if target_cell and correction:
                            _record_extraction_correction(existing_corrections,
                                _extraction_correction_key(target_sheet, target_cell), correction)
            finally:
                workbook.close()
            replacements = {sheet_path: None}
        else:
            used_sheet_numbers = {
                int(match.group(1))
                for name in names
                if (match := re.fullmatch(r"xl/worksheets/sheet(\d+)\.xml", name))
            }
            sheet_number = 1
            while sheet_number in used_sheet_numbers:
                sheet_number += 1
            sheet_path = f"xl/worksheets/sheet{sheet_number}.xml"
            sheet_ids = [
                int(item.attrib.get("sheetId", "0"))
                for item in sheets
                if str(item.attrib.get("sheetId", "0")).isdigit()
            ]
            sheet_id = max(sheet_ids, default=0) + 1
            rel_numbers = [
                int(match.group(1))
                for item in rels_root.findall(package_rel_ns + "Relationship")
                if (match := re.fullmatch(r"rId(\d+)", item.attrib.get("Id", "")))
            ]
            rel_id = f"rId{max(rel_numbers, default=0) + 1}"
            sheet_xml_entry = (
                f'<sheet name="AOF_Extraction" sheetId="{sheet_id}" r:id="{rel_id}"/>'
            ).encode("utf-8")
            rel_entry = (
                f'<Relationship Id="{rel_id}" Type="{worksheet_rel_type}" '
                f'Target="worksheets/sheet{sheet_number}.xml"/>'
            ).encode("utf-8")
            type_entry = (
                f'<Override PartName="/{sheet_path}" ContentType="{worksheet_content_type}"/>'
            ).encode("utf-8")
            if b"</sheets>" not in workbook_xml or b"</Relationships>" not in rels_xml:
                raise ValueError("The Excel workbook package has an unsupported worksheet structure.")
            if b"</Types>" not in content_types_xml:
                raise ValueError("The Excel workbook content-type manifest is invalid.")
            workbook_xml = workbook_xml.replace(
                b"</sheets>", sheet_xml_entry + b"</sheets>", 1
            )
            rels_xml = rels_xml.replace(
                b"</Relationships>", rel_entry + b"</Relationships>", 1
            )
            if f'PartName="/{sheet_path}"'.encode("utf-8") not in content_types_xml:
                content_types_xml = content_types_xml.replace(
                    b"</Types>", type_entry + b"</Types>", 1
                )
            replacements = {
                "xl/workbook.xml": workbook_xml,
                "xl/_rels/workbook.xml.rels": rels_xml,
                "[Content_Types].xml": content_types_xml,
                sheet_path: None,
            }

    rows = [headers]
    for item in candidates:
        if item.get("review_only"):
            status = "Review only - no Data destination"
        elif item.get("validation_error"):
            status = "Rejected - verify field match"
        elif item.get("not_found"):
            status = "Not found"
        elif item.get("ambiguous"):
            status = "Ambiguous - review"
        elif item.get("suspicious_value"):
            status = "Suspicious - review"
        else:
            status = "Needs review"
        target_cell = str(item.get("target_cell", "")).strip().upper()
        rows.append([
            item.get("field", ""), item.get("target_sheet", "Data"), target_cell,
            item.get("source_label", ""), item.get("value", ""), item.get("page", ""),
            item.get("source", ""), item.get("confidence", ""), status,
            existing_corrections.get(
                _extraction_correction_key(item.get("target_sheet") or "Data", target_cell), ""
            ),
            str(item.get("source_bbox") or item.get("row_bbox") or ""),
            item.get("source_method") or item.get("source", ""),
            item.get("section", "Unassigned"), item.get("holder_index", 1),
            item.get("occurrence_role", "primary"),
            item.get("primary_page", item.get("page", "")),
        ])

    def xml_text(value) -> str:
        raw = str(value if value is not None else "")
        safe = "".join(
            char for char in raw
            if char in "\t\n\r" or ord(char) >= 0x20
        )
        return escape(safe)

    def column_name(number: int) -> str:
        result = ""
        while number:
            number, remainder = divmod(number - 1, 26)
            result = chr(65 + remainder) + result
        return result

    def cell_xml(reference: str, value) -> str:
        # Keep numeric provenance fields numeric for Excel and existing review
        # tools; extracted account values remain strings to preserve leading zeros.
        if isinstance(value, bool):
            return f'<c r="{reference}" t="b"><v>{1 if value else 0}</v></c>'
        if isinstance(value, int):
            return f'<c r="{reference}"><v>{value}</v></c>'
        if isinstance(value, float) and math.isfinite(value):
            return f'<c r="{reference}"><v>{value:.15g}</v></c>'
        return (
            f'<c r="{reference}" t="inlineStr"><is><t xml:space="preserve">'
            f'{xml_text(value)}</t></is></c>'
        )

    sheet_rows = []
    for row_number, values in enumerate(rows, start=1):
        cells = []
        for column_number, value in enumerate(values, start=1):
            reference = f"{column_name(column_number)}{row_number}"
            cells.append(cell_xml(reference, value))
        sheet_rows.append(f'<row r="{row_number}">{"".join(cells)}</row>')
    last_row = len(rows)
    widths = [28, 20, 18, 28, 36, 12, 20, 14, 18, 36, 30, 18, 24, 14, 18, 14]
    cols = "".join(
        f'<col min="{index}" max="{index}" width="{width}" customWidth="1"/>'
        for index, width in enumerate(widths, start=1)
    )
    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<dimension ref="A1:P{last_row}"/>'
        '<sheetViews><sheetView workbookViewId="0">'
        '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
        '</sheetView></sheetViews>'
        '<sheetFormatPr defaultRowHeight="15"/>'
        f'<cols>{cols}</cols><sheetData>{"".join(sheet_rows)}</sheetData>'
        f'<autoFilter ref="A1:P{last_row}"/>'
        '<pageMargins left="0.25" right="0.25" top="0.5" bottom="0.5" header="0.2" footer="0.2"/>'
        '</worksheet>'
    ).encode("utf-8")
    replacements[sheet_path] = sheet_xml

    descriptor, temporary_name = tempfile.mkstemp(
        prefix=path.stem + "_review_", suffix=path.suffix, dir=path.parent
    )
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        with zipfile.ZipFile(path, "r") as source_zip:
            with zipfile.ZipFile(temporary, "w") as destination_zip:
                for info in source_zip.infolist():
                    data = replacements.pop(info.filename, None)
                    if data is None:
                        data = source_zip.read(info.filename)
                    destination_zip.writestr(info, data)
                for name, data in replacements.items():
                    destination_zip.writestr(
                        name, data, compress_type=zipfile.ZIP_DEFLATED
                    )
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def read_extraction_corrections(path: str | Path) -> dict[str, str]:
    """Read verified corrections keyed by normalized destination sheet and cell."""
    path = Path(path)
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        if "AOF_Extraction" not in wb.sheetnames:
            return {}
        ws = wb["AOF_Extraction"]
        expected = ["Data Field", "Destination Sheet", "Destination Cell", "PDF Label", "Extracted Value", "PDF Page", "Source", "Confidence", "Status", "Verified Correction", "Source bbox", "Extraction method", "Section", "Holder index", "Occurrence role", "Primary page"]
        actual = [ws.cell(1, column).value for column in range(1, 17)]
        while actual and actual[-1] in (None, ""):
            actual.pop()
        # Earlier AOF Desk workbooks used the original ten-column review layout.
        # Accept that compatible prefix when reading corrections, while writers
        # continue to require the current full schema before replacing a sheet.
        if len(actual) < 10 or actual != expected[:len(actual)]:
            raise ValueError("The AOF_Extraction sheet has a different layout.")
        corrections = {}
        for row in ws.iter_rows(min_row=2, values_only=True):
            sheet = str(row[1] or "Data").strip() if len(row) > 1 else "Data"
            target = str(row[2] or "").strip().upper() if len(row) > 2 else ""
            value = str(row[9] or "").strip() if len(row) > 9 else ""
            if target and value:
                _record_extraction_correction(corrections,
                    _extraction_correction_key(sheet, target), value)
        return corrections
    finally:
        wb.close()


def clear_customer_values_ooxml(path: str | Path, cells: list[str]) -> Path:
    """Clear only Data value cells in-place without loading or saving Excel.

    Formula cells are rejected. The Data worksheet package part is edited
    directly; every other workbook part remains byte-for-byte unchanged.
    """
    import os
    import posixpath
    import re
    import tempfile
    import zipfile
    import xml.etree.ElementTree as ET

    target = Path(path).expanduser().resolve()
    unique_cells = list(dict.fromkeys(normalize_single_cell_address(cell) for cell in cells))
    if not unique_cells:
        return target

    main_ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    office_rel_ns = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
    package_rel_ns = "{http://schemas.openxmlformats.org/package/2006/relationships}"
    with zipfile.ZipFile(target, "r") as source_zip:
        workbook_root = ET.fromstring(source_zip.read("xl/workbook.xml"))
        rels_root = ET.fromstring(source_zip.read("xl/_rels/workbook.xml.rels"))
        relationships = {
            item.attrib.get("Id", ""): item.attrib.get("Target", "")
            for item in rels_root.findall(package_rel_ns + "Relationship")
        }
        data_sheet = next(
            (item for item in workbook_root.findall(f".//{main_ns}sheet")
             if item.attrib.get("name") == "Data"),
            None,
        )
        if data_sheet is None:
            raise ValueError("The Data master sheet is missing; customer reset was not performed.")
        rel_id = data_sheet.attrib.get(office_rel_ns + "id", "")
        sheet_target = relationships.get(rel_id, "")
        if not sheet_target:
            raise ValueError("The Data worksheet relationship is missing.")
        if sheet_target.startswith("/"):
            sheet_path = sheet_target.lstrip("/")
        elif sheet_target.startswith("xl/"):
            sheet_path = posixpath.normpath(sheet_target)
        else:
            sheet_path = posixpath.normpath(posixpath.join("xl", sheet_target))
        if sheet_path not in source_zip.namelist():
            raise ValueError("The Data worksheet XML is missing.")
        sheet_xml = source_zip.read(sheet_path)

    cleared = 0
    for address in unique_cells:
        reference = address.encode("ascii")
        pattern = re.compile(
            rb'<c\b(?=[^>]*\br="' + reference + rb'")[^>]*(?:/>|>.*?</c>)',
            re.DOTALL,
        )
        formula_found = False

        def clear_cell(match):
            nonlocal formula_found, cleared
            raw = match.group(0)
            if raw.rstrip().endswith(b"/>"):
                return raw
            opening_end = raw.find(b">")
            if opening_end < 0:
                return raw
            opening = raw[:opening_end + 1]
            inner = raw[opening_end + 1:raw.rfind(b"</c>")]
            if re.search(rb"<f\b", inner):
                formula_found = True
                return raw
            had_value = bool(
                re.search(rb"<v\b", inner) or re.search(rb"<is\b", inner)
            )
            if not had_value:
                return raw
            inner = re.sub(rb"<v\b[^>]*>.*?</v>", b"", inner, flags=re.DOTALL)
            inner = re.sub(rb"<is\b[^>]*>.*?</is>", b"", inner, flags=re.DOTALL)
            opening = re.sub(rb'\s+t="[^"]+"', b"", opening)
            cleared += 1
            if not inner.strip():
                return opening[:-1] + b"/>"
            return opening + inner + b"</c>"

        sheet_xml, _ = pattern.subn(clear_cell, sheet_xml, count=1)
        if formula_found:
            raise ValueError(
                f"Data destination {address} contains a formula and cannot be reset as a customer value."
            )

    if not cleared:
        return target
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=target.stem + "_reset_", suffix=target.suffix, dir=target.parent
    )
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        with zipfile.ZipFile(target, "r") as source_zip:
            with zipfile.ZipFile(temporary, "w") as destination_zip:
                for info in source_zip.infolist():
                    data = sheet_xml if info.filename == sheet_path else source_zip.read(info.filename)
                    destination_zip.writestr(info, data)
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
    return target


def clear_customer_values_compat(path: str | Path, cells: list[str]) -> Path:
    """Clear only the supplied Data value cells in an app-owned compatibility copy."""
    target = Path(path).expanduser().resolve()
    unique_cells = list(dict.fromkeys(normalize_single_cell_address(cell) for cell in cells))
    wb = load_workbook(target, keep_vba=target.suffix.casefold() == ".xlsm")
    try:
        if "Data" not in wb.sheetnames:
            raise ValueError("The Data master sheet is missing; customer reset was not performed.")
        ws = wb["Data"]
        for address in unique_cells:
            if ws[address].data_type == "f":
                raise ValueError(f"Data destination {address} contains a formula and cannot be reset as a customer value.")
        for address in unique_cells:
            ws[address] = None
        if getattr(wb, "calculation", None) is not None:
            wb.calculation.calcMode = "auto"
            wb.calculation.fullCalcOnLoad = True
            wb.calculation.forceFullCalc = True
        wb.save(target)
    finally:
        wb.close()
    return target
