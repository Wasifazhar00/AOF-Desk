"""Safe workbook inspection, backups, and explicit selective updates."""
from pathlib import Path
from datetime import datetime
import shutil
from openpyxl import load_workbook
from openpyxl.comments import Comment
from .backup import backup_file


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
    source, destination = Path(source), Path(destination)
    if source.resolve() == destination.resolve():
        raise ValueError("Output must be a new file; source workbook is read-only.")
    if not source.is_file():
        raise FileNotFoundError(source)
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Preserve both the source and any existing destination before writing.
    backup = backup_file(backup_reference or source, backup_dir)
    if destination.exists():
        backup_file(destination, backup_dir)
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
            sheet, cell = item.get("sheet"), item.get("cell")
            if sheet not in wb.sheetnames or not cell:
                raise ValueError("Update target sheet or cell is invalid.")
            target = wb[sheet][cell]
            target.value = value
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
        # openpyxl preserves formulas but does not calculate them. Mark the
        # workbook for a full Excel recalculation so linked form sheets refresh
        # from the updated Data master sheet when the output is opened.
        if getattr(wb, "calculation", None) is not None:
            wb.calculation.calcMode = "auto"
            wb.calculation.fullCalcOnLoad = True
            wb.calculation.forceFullCalc = True
        wb.save(destination)
    finally:
        wb.close()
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
            actual = [ws.cell(1, column).value for column in range(1, 11)]
            if actual != expected[:10]:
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


def write_extraction_candidates(path: str | Path, candidates: list[dict]) -> None:
    """Refresh the app-owned extraction review sheet in the working copy."""
    path = Path(path)
    wb = load_workbook(path, keep_vba=path.suffix.lower() == ".xlsm")
    try:
        if "AOF_Extraction" not in wb.sheetnames:
            ws = wb.create_sheet("AOF_Extraction")
            ws.append(["Data Field", "Destination Sheet", "Destination Cell", "PDF Label", "Extracted Value", "PDF Page", "Source", "Confidence", "Status", "Verified Correction", "Source bbox", "Extraction method", "Section", "Holder index", "Occurrence role", "Primary page"])
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = "A1:P1"
        ws = wb["AOF_Extraction"]
        expected = ["Data Field", "Destination Sheet", "Destination Cell", "PDF Label", "Extracted Value", "PDF Page", "Source", "Confidence", "Status", "Verified Correction", "Source bbox", "Extraction method", "Section", "Holder index", "Occurrence role", "Primary page"]
        actual = [ws.cell(1, column).value for column in range(1, 11)]
        if actual != expected[:10]:
            raise ValueError("The AOF_Extraction sheet has a different layout; it will not be overwritten.")
        for column, heading in enumerate(expected[10:], start=11):
            ws.cell(1, column, heading)
        existing_corrections = {}
        for existing_row in ws.iter_rows(min_row=2, values_only=True):
            if len(existing_row) > 9:
                target = str(existing_row[2] or "").strip().upper()
                correction = str(existing_row[9] or "").strip()
                if target and correction:
                    existing_corrections[target] = correction
        if ws.max_row > 1:
            ws.delete_rows(2, ws.max_row - 1)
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
            ws.append([
                item.get("field", ""), item.get("target_sheet", "Data"),
                item.get("target_cell", ""), item.get("source_label", ""),
                item.get("value", ""), item.get("page", ""),
                item.get("source", ""), item.get("confidence", ""), status,
                existing_corrections.get(str(item.get("target_cell", "")).strip().upper(), ""),
                str(item.get("source_bbox") or item.get("row_bbox") or ""),
                item.get("source_method") or item.get("source", ""),
                item.get("section", "Unassigned"), item.get("holder_index", 1),
                item.get("occurrence_role", "primary"),
                item.get("primary_page", item.get("page", "")),
            ])
        if getattr(wb, "calculation", None) is not None:
            wb.calculation.calcMode = "auto"
            wb.calculation.fullCalcOnLoad = True
            wb.calculation.forceFullCalc = True
        wb.save(path)
    finally:
        wb.close()


def read_extraction_corrections(path: str | Path) -> dict[str, str]:
    """Read only operator-entered values from AOF_Extraction column J."""
    path = Path(path)
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        if "AOF_Extraction" not in wb.sheetnames:
            return {}
        ws = wb["AOF_Extraction"]
        expected = ["Data Field", "Destination Sheet", "Destination Cell", "PDF Label", "Extracted Value", "PDF Page", "Source", "Confidence", "Status", "Verified Correction"]
        actual = [ws.cell(1, column).value for column in range(1, 11)]
        if actual != expected:
            raise ValueError("The AOF_Extraction sheet has a different layout.")
        corrections = {}
        for row in ws.iter_rows(min_row=2, values_only=True):
            target = str(row[2] or "").strip().upper() if len(row) > 2 else ""
            value = str(row[9] or "").strip() if len(row) > 9 else ""
            if target and value:
                corrections[target] = value
        return corrections
    finally:
        wb.close()


def clear_customer_values_compat(path: str | Path, cells: list[str]) -> Path:
    """Clear only the supplied Data value cells in an app-owned compatibility copy."""
    import re
    target = Path(path).expanduser().resolve()
    unique_cells = list(dict.fromkeys(str(cell).strip().upper() for cell in cells if str(cell).strip()))
    if any(not re.fullmatch(r"[A-Z]{1,3}[1-9][0-9]*", cell) for cell in unique_cells):
        raise ValueError("A customer reset contains an invalid Data destination cell.")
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
