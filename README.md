# AOF Desk

Offline Windows 11 x64 desktop app for extracting English/Urdu PDF data and reconciling it with an existing Excel form workbook.

## Implemented

- Native PDF text extraction with OCR fallback for image-only and suspicious embedded-font pages.
- Bundled Tesseract English + Urdu OCR path, with word-level confidence reporting.
- Reads the workbook's own `PDF_Extractor`, `Labels`, `Urdu_Map`, and `Data` sheets.
- Uses the workbook's field target cells, match modes, label synonyms, and Urdu character map.
- Candidate review table with editable values and Keep / Update / Clear decisions.
- Customer identity checks using account number, CIF, and CNIC; conflicting or insufficient identity blocks output.
- Save approved changes to a separate new workbook; source backup is created first.
- Local user-taught label aliases, form/sheet scope, and JSON import/export.
- Timestamped workbook backup and restore UI.
- Windows x64 PyInstaller packaging and Inno Setup installer workflow.

## Not yet a final production release

The current build still needs verification on the actual workbook and representative PDFs. The workbook-driven extractor is conservative; repeated labels such as Branch can be ambiguous and must be manually reviewed. Full form-sheet selection, Excel-faithful page preview, selected-sheet PDF export, and direct printing are not yet complete. The Windows installer build is being checked by GitHub Actions and has not yet been confirmed as a successful downloadable artifact.

A successful CI run alone is not enough: the installer must also be tested on a clean Windows 11 x64 machine, including OCR, backup/restore, workbook formatting, and print output.

## Safety

- Customer PDFs and workbooks must stay local and must never be committed to this repository.
- Source workbooks are not edited in place.
- OCR candidates are suggestions, not verified facts.
- Blank OCR output never means Clear.
- Conflicting or insufficient customer identity blocks workbook output.
- Keep backups in a trusted local or encrypted location.

## Development

Python is only required for development/build. End users receive a bundled Windows installer.
Requires Python 3.11 for development:

```powershell
python -m pip install -e ".[dev]"
python -m pytest -q
python -m aofdesk
```

See `docs/LEARNING_AND_RECOVERY.md`, `docs/OCR_ENGINE_NOTES.md`, and
`docs/RELEASE_CHECKLIST.md`.
