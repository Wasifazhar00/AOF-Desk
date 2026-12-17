# AOF Desk

Offline Windows 11 x64 desktop app for extracting English/Urdu PDF data and reconciling it with existing Excel form workbooks.

## Implemented foundation

- Native PDF text extraction with bundled Tesseract OCR fallback for image-only/low-text pages.
- English + Urdu Tesseract language data included in the Windows packaging workflow.
- Conservative label/value candidates with source page and review-required status.
- Local user-taught label aliases, scoped by form and output sheet; JSON import/export.
- Timestamped workbook backups and restore helpers.
- Workbook sheet inspection and safe new-output selective cell update service.
- Customer identity conflict checks for account number, CIF, and CNIC.
- Windows x64 PyInstaller packaging and Inno Setup installer workflow.

## Important limitations — not yet a final release

The extraction/review and learning screens are integrated, but the complete field-to-Data-sheet mapping and final approval/write workflow still need implementation. Form-sheet selection, accurate Excel page rendering, selected-sheet PDF export, and direct printing are not complete. OCR candidate extraction is still conservative and needs benchmark testing against representative Urdu/English forms. A CI build is in progress; no installer is declared ready until its run succeeds and the artifact is tested on a clean Windows 11 machine.

## Safety

- Customer PDFs and workbooks must remain local and must never be committed to this repository.
- Source workbooks are not edited in place.
- OCR candidates are not verified facts; users must review them.
- Blank OCR output never means Clear.
- Conflicting identity identifiers block bulk updates.
- Keep backup files in a trusted local or encrypted location.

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
