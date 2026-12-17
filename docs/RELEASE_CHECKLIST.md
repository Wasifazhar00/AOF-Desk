# Release acceptance checklist

A successful CI build proves packaging and automated tests pass, not full product acceptance.
Before calling a release ready, test the generated installer on a clean Windows 11 x64 machine:

- Install and launch without Python, Tesseract, or developer tools installed.
- Verify bundled English and Urdu language data is detected.
- Test searchable PDFs, image-only scans, rotated pages, and mixed Urdu/English pages.
- Test the actual workbook and representative forms without committing customer data.
- Verify conflicting account/CIF/CNIC blocks updates.
- Verify each field can be Update, Keep, or Clear and blank OCR never clears a cell.
- Teach an alias, restart the app, and confirm the rule persists and can be exported/imported.
- Confirm a timestamped backup is created and restore works.
- Verify workbook formulas, macros, formatting, print areas, merged cells, images, and page setup.
- Verify selected-sheet PDF export and direct printing.
- Test uninstall and upgrade without deleting user rules or backups.

Do not label a release production-ready until real-workbook acceptance tests and a clean-machine
installation test have passed.
