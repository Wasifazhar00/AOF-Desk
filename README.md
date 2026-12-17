# AOF Desk 0.3.0 release candidate

Offline Windows 11 x64 desktop app for extracting Urdu/English PDF fields and reconciling them with an existing Excel banking-form workbook.

## Implemented in the current development build

- Native PDF text extraction preferred, with bundled Tesseract OCR supplementation for image-only pages and broken embedded-font text.
- Greek/Cyrillic mojibake detection for PDFs whose embedded Urdu font maps to unreadable symbols.
- Bundled Tesseract English + Urdu language models with multiple offline OCR passes (mixed-language, English-only, Urdu-only), image enhancement, page-level confidence and weak-word counts.
- Corrupted embedded-font text is excluded from field matching when the visible page is being OCR-processed, so symbol-like PDF text cannot silently outrank readable OCR candidates.
- Mixed English-label/Urdu-value lines remain Unicode text and can be reviewed without sending customer data to an online service.
- Workbook-driven extraction using `PDF_Extractor`, `Labels`, `Urdu_Map`, and `Data`.
- Exact labels can be found in the middle of a line, supporting two-column PDF rows.
- English synonyms and Urdu printed labels are read from the workbook.
- Per-field review with editable values and Keep / Update / Clear decisions, including bulk decision controls.
- Customer identity checks using account number, CIF, and CNIC; conflicts or no strong match block saving.
- Local learned aliases, form scope, target sheet/cell overrides, and standalone rules for fields missing from `PDF_Extractor`.
- Learning rules can be listed, removed, exported, and imported; every rule change first backs up the previous local rules file.
- Timestamped workbook backup and restore.
- New-output workbook saving with source protection and backup creation.
- Multi-sheet form selection, HTML preview, selected-sheet PDF export, and print-dialog support.
- Windows x64 PyInstaller and Inno Setup installer workflow.

## Important preview limitation

The form preview and PDF/print output preserve cell text and basic cell styling, but are not guaranteed to be pixel-identical to Excel. Complex shapes, floating objects, exact print areas, row/column pagination, and some workbook-specific rendering may differ. Treat the preview as a review aid until compared with Excel output.

## Release status

GitHub Actions has produced earlier development installers and portable artifacts. The separate Windows Validation Build runs tests and packages a validation build after relevant source changes. The specifically named FINAL VERSION workflow remains manual-only and should be run only after validation is complete.

The current build still needs validation on a clean Windows 11 x64 computer and against representative Urdu/English PDFs and the real workbook. OCR quality can vary with scan resolution, skew, handwriting, and print quality; extracted values always require human review. A successful CI run does not replace this acceptance test. See `docs/RELEASE_CHECKLIST.md`.

## Safety

- Customer PDFs and workbooks must remain local and must never be committed to this repository.
- Source workbooks are never edited in place.
- OCR candidates are suggestions, not verified facts.
- Blank OCR output never means Clear.
- Conflicting or insufficient customer identity blocks saving.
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
