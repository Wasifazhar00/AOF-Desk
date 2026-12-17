# Release acceptance checklist

A successful CI build proves packaging and automated tests pass, not full product acceptance.

## Automated build coverage

- Python tests pass on Windows 11 x64.
- PyInstaller bundles the desktop UI and PDF/workbook dependencies.
- Tesseract executable and only the English/Urdu language models used by the app are included.
- Inno Setup produces the x64 installer and CI uploads installer and portable artifacts.

## Clean Windows 11 x64 acceptance

- Install and launch without Python, Tesseract, or developer tools installed.
- Verify bundled English and Urdu language data is detected.
- Test searchable PDFs, image-only scans, rotated pages, and mixed Urdu/English pages.
- Test the actual workbook and representative forms without committing customer data.
- Verify broken embedded Urdu fonts are routed through OCR while native English text remains preferred.
- Verify every labelled destination on the Data sheet is listed, including blank value cells and all adjacent label/value blocks.
- Verify `PDF_Extractor` contributes aliases / value types only and cannot replace Data as the field list.
- Verify exact labels mid-line, different aliases, Urdu labels, repeated labels, and two fields sharing one label.
- Verify the PDF matching profile remains selected after re-running extraction and does not control output form selection.
- Verify output form selection is independent, and Excel recalculates linked form formulas after Data changes.
- Verify deliberately different old account/CIF/CNIC values already present in Excel do NOT block extraction or saving; the reviewed PDF values replace them in Data.
- Verify each field can be Update, Keep, or Clear and blank OCR never clears a cell.
- Correct a candidate manually and confirm the corrected value is what gets saved.
- Teach a new alias and a new field with a target cell; restart and confirm the rule persists.
- Test form-specific rules, target-cell overrides, rule removal, export, and import.
- Confirm a timestamped backup is created and restore works.
- Verify formulas, macros, formatting, print areas, merged cells, images, and page setup after saving a new workbook.
- Select several form sheets, preview them, export to PDF, and print them.
- Compare PDF/print output with Excel. The current HTML renderer is not guaranteed pixel-identical.
- Test uninstall and upgrade without deleting user rules or backups.

Do not label a release production-ready until real-workbook acceptance tests and a clean-machine
installation test have passed.

## New offline OCR, workbook isolation, and portable workflow checks

- Confirm the selected source workbook is byte-for-byte unchanged after import, extraction, manual correction, and final save.
- Confirm an isolated working copy is created immediately; missing Data and AOF_Extraction sheets are created only in that copy.
- Confirm an unrelated pre-existing AOF_Extraction sheet is not cleared or overwritten.
- Confirm the AOF_Extraction sheet lists each Data destination and preserves Verified Correction values across extraction reruns.
- Edit column J in AOF_Extraction, save/close the workbook, load corrections in AOF Desk, and verify they still require explicit Update approval.
- Select a field row, draw a rectangle on any PDF page, OCR the crop offline, and verify page, source, confidence, and value appear in review.
- Approve a region-learning rule, restart the app, and confirm it is reused only for the exact selected profile, matching page size, and page containing the taught label.
- Verify declining learning approval leaves the learning store unchanged and that no customer values or selected images are stored in rules.
- Verify one PDF label can be taught to multiple target cells without one rule replacing the other; ambiguous lookup must remain unresolved without a target cell.
- Verify approved rules are stored beside the portable executable when writable and fall back to LOCALAPPDATA when the app folder is read-only.
- Verify the portable folder launches from USB on a clean Windows x64 machine without Python, installation, or internet access.
- Verify no AI mode, cloud OCR, telemetry, or automatic update checker is present.
- Record actual portable and installer sizes; confirm the build no longer collects every PySide6, fitz, and openpyxl submodule indiscriminately.
