import zipfile

from aofdesk.services.error_guidance import explain_error


def test_permission_error_has_safe_actionable_recovery():
    message = explain_error(PermissionError("C:/Users/private/customer.xlsx"), "save")
    assert "AOF-FILE-002" in message
    assert "Close the workbook in Excel" in message
    assert "customer.xlsx" not in message


def test_missing_urdu_ocr_runtime_has_portable_folder_guidance():
    message = explain_error(RuntimeError("Bundled OCR engine is missing"), "OCR")
    assert "AOF-OCR-001" in message
    assert "complete AOF Desk folder" in message
    assert "language model" in message


def test_unreadable_selected_region_has_specific_guidance():
    message = explain_error(RuntimeError("OCR could not read the selected area"), "OCR")
    assert "AOF-OCR-002" in message
    assert "larger box" in message


def test_invalid_workbook_has_recovery_instructions():
    message = explain_error(zipfile.BadZipFile("bad workbook"), "open")
    assert "AOF-XLSX-001" in message
    assert "Save As" in message


def test_excel_com_failure_has_specific_guidance_not_file_lock_assumption():
    message = explain_error(RuntimeError("Microsoft Excel COM automation could not prepare the working copy"), "workbook setup")
    assert "AOF-EXCEL-001" in message
    assert "even when the workbook is not open" in message
    assert "compatibility-copy route" in message


def test_raw_pywintypes_com_error_gets_excel_recovery_code():
    class com_error(Exception):
        pass

    com_error.__module__ = "pywintypes"
    message = explain_error(com_error("Automation interface unavailable"), "workbook loading")
    assert "AOF-EXCEL-001" in message
    assert "compatibility-copy route" in message
