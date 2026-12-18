"""Stable, plain-language error guidance for AOF Desk operations."""
from __future__ import annotations

import zipfile


def explain_error(error: Exception, operation: str = "operation") -> str:
    """Return actionable guidance without echoing customer data or full file paths."""
    message = str(error).casefold()
    if isinstance(error, PermissionError):
        code = "AOF-FILE-002"
        what = "AOF Desk could not access or save a file."
        cause = "Windows denied access. This can be caused by folder permissions, security software, a read-only drive, or a genuine file lock."
        fix = "Close the workbook in Excel if it is actually open. If it is not open elsewhere, check folder write permissions and Windows security prompts, or choose a writable local folder."
        next_step = "Retry the same action. Your original source workbook is not overwritten."
    elif isinstance(error, FileNotFoundError):
        code = "AOF-FILE-001"
        what = "A required file or folder could not be found."
        cause = "It may have been moved, renamed, disconnected, or removed from a USB drive."
        fix = "Reconnect the drive and select the workbook or PDF again."
        next_step = "Retry the action after confirming the file is visible in File Explorer."
    elif isinstance(error, zipfile.BadZipFile) or "not a zip file" in message or "file is not a zip" in message:
        code = "AOF-XLSX-001"
        what = "The selected Excel file is not a readable .xlsx/.xlsm workbook."
        cause = "The file may be damaged, incomplete, password-protected, or have the wrong extension."
        fix = "Open it in Excel, use Save As to create a fresh .xlsx or .xlsm copy, then select that copy."
        next_step = "Keep the original file and its backup until the new copy opens successfully."
    elif (
        "excel" in message and any(token in message for token in (
            "com", "automation", "could not prepare", "could not update",
            "approved changes", "dispatch", "workbook",
        ))
    ) or "com_error" in type(error).__name__.casefold() or "pywintypes" in type(error).__module__.casefold():
        code = "AOF-EXCEL-001"
        what = "Microsoft Excel automation could not prepare or update the working copy."
        cause = "Excel's Windows automation interface can fail even when the workbook is not open in another application. This is different from a normal file-lock error."
        fix = "AOF Desk now offers a compatibility-copy route. Accept it only if you can inspect the resulting workbook; for exact preservation of shapes, VBA and print layout, repair Microsoft Excel and retry."
        next_step = "The selected source workbook is not edited. If compatibility mode also fails, export a fresh .xlsx copy from Excel and retry."
    elif "tesseract" in message or "traineddata" in message or "ocr engine" in message:
        code = "AOF-OCR-001"
        what = "The offline Urdu/English OCR engine could not start."
        cause = "The portable OCR executable, a required runtime DLL, or an English/Urdu language model may be missing."
        fix = "Move the complete AOF Desk folder together; do not copy only AOF-Desk.exe. If files are missing, rebuild or re-extract the official portable package."
        next_step = "Retry OCR. Native PDF text extraction and manual review may still be available."
    elif "ocr" in message or "selected area" in message:
        code = "AOF-OCR-002"
        what = "OCR could not read the selected PDF page or region."
        cause = "The selected box may be too small, the text may be blurred or faint, or the page may be rotated."
        fix = "Select a larger box containing the complete value, use a clearer page, and check that the correct English/Urdu language models are present."
        next_step = "Try the selection again. If recognition remains uncertain, type the verified English value and keep it for review."
    elif "data sheet" in message or "data field" in message:
        code = "AOF-DATA-001"
        what = "AOF Desk could not identify the required fields in the Data master sheet."
        cause = "The Data sheet may be blank or its field labels may not be immediately left of their destination cells."
        fix = "In the AOF Desk working copy, place each English field label beside its value cell in one of the supported label/value blocks (D/E, G/H, or J/K)."
        next_step = "Save the working copy, return to AOF Desk, and run extraction again. The source workbook remains unchanged."
    elif "aof_extraction" in message:
        code = "AOF-REVIEW-001"
        what = "The AOF_Extraction review sheet could not be read or updated."
        cause = "The sheet may be open in Excel, or an unrelated sheet may already use that name."
        fix = "Close the workbook in Excel. If the sheet has a different layout, rename it in the AOF Desk working copy; do not delete unrelated source sheets."
        next_step = "Reopen the working copy and retry the extraction or correction import."
    elif isinstance(error, ValueError):
        code = "AOF-INPUT-001"
        what = "AOF Desk rejected an input or destination to protect your workbook."
        cause = "A required field, target cell, file type, or review decision may be missing or invalid."
        fix = "Read the affected screen's instruction, correct the field or choose a valid destination, then retry."
        next_step = "No unapproved customer value is written to Data."
    elif isinstance(error, OSError):
        code = "AOF-FILE-003"
        what = "Windows reported a file or storage error."
        cause = "The drive may be full, disconnected, read-only, or temporarily unavailable."
        fix = "Check free disk space, reconnect the drive, and choose a writable local folder if necessary."
        next_step = "Retry after confirming the original workbook and its backup are still present."
    else:
        code = "AOF-GEN-001"
        what = f"AOF Desk could not complete the {operation}."
        cause = f"An unexpected {type(error).__name__} occurred."
        fix = "Close other programs using the selected files, then retry once. Keep the original workbook and backup unchanged."
        next_step = "If it happens again, note the error code and the step you were performing."

    return (
        f"Error code: {code}\n\nWhat happened: {what}\n\nLikely cause: {cause}"
        f"\n\nHow to fix it: {fix}\n\nWhat to do next: {next_step}"
    )
