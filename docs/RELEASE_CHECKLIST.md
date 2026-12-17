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
