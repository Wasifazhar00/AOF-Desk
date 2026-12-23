# AOF Desk 0.3.0 release candidate

Offline Windows 11 x64 desktop app for extracting structured content from PDFs, DOCX documents, text files and common raster images, then filling an Excel user-selected workbook. The selected document is the source of customer values; the workbook supplies the destination structure.

## Implemented in the current development build

- Native document text extraction preferred, with bundled Tesseract OCR for scanned PDF/image pages. DOCX paragraphs and tables are read offline; text files are read directly. Legacy binary `.doc` files must be saved as `.docx` first.
- Greek/Cyrillic mojibake detection for PDFs whose embedded Urdu font maps to unreadable symbols.
- Bundled Tesseract English + Urdu language models with offline OCR passes (mixed-language, English-only, Urdu-only), image enhancement, page-level confidence and weak-word counts. Urdu label-crop OCR is an explicit slower retry, not work performed on every fast extraction.
- OCR performance defaults: scanned pages use 300-DPI mixed-language OCR plus two targeted fallback passes; automatic embedded-image OCR uses a bounded fast pass. The full six-pass 360-DPI fallback is disabled by default and can be enabled with `AOF_OCR_THOROUGH=1`. Indra's heavier multilingual second opinion is also disabled by default and requires explicit opt-in with `AOF_INDRA_SECOND_OPINION=1`.
- Native PyMuPDF table detection is the default. LynxTSR is an optional structure-only second opinion; it should be enabled only when its local model assets are present and its results improve held-out PDF benchmarks. Repeated small embedded images are skipped as likely logos/watermarks, and repeated larger images are OCRed at most once per document.
- Corrupted embedded-font text is excluded from field matching when the visible page is being OCR-processed, so symbol-like PDF text cannot silently outrank readable OCR candidates.
- Mixed English-label/Urdu-value lines remain Unicode text and can be reviewed without sending customer data to an online service. Every PDF page is inspected. Native text, table geometry, full-page OCR for scanned pages, and targeted region OCR are combined; unmapped text remains available in the full-text viewer and read-only review list.
- **Data-first extraction:** every labelled destination in the workbook's `Data` sheet defines a field to search, including blank destination cells. `PDF_Extractor` supplies matching hints and value types only; it can never silently replace the Data field list. Additional PDF labels that are not mapped to Data are reported by label and page in the review summary; their customer values are not copied or approved automatically.
- Workbook layouts are discovered from the selected workbook's configured destinations; no single form layout is required.
- Exact labels can be found in the middle of a line, supporting two-column PDF rows.
- English synonyms and Urdu printed labels are read from the workbook.
- Per-field review with editable values and Keep / Update / Clear decisions, including bulk decision controls.
- PDF-first content extraction: existing values in the Excel Data sheet are treated as potentially stale and are never compared with PDF identifiers or used to block extraction / saving.
- Local learned aliases, form scope, target sheet/cell overrides, and standalone rules for fields missing from `PDF_Extractor`.
- Learning rules can be listed, removed, exported, and imported; every rule change first backs up the previous local rules file.
- Timestamped workbook backup and restore, with per-original-template retention (latest 10, maximum 90 days). Transient app working copies are deleted after a successful save or confirmed customer reset; abandoned copies older than 30 days are cleaned up.
- New customer reset: creates a fresh isolated copy from the selected original template and clears only Data destination values; it refuses to clear formula cells and never modifies the source.
- Session identity reconciliation: subsequent PDFs are compared with the first reliable identified customer in the active session; a mismatch blocks saving until a new customer session is started. Stale source-workbook values are not used as identity baselines.
- Sequential batch mode: queue multiple customer PDFs, review and save each customer separately, and create a fresh customer working copy between files.
- Joint/minor applicant safeguards: role-aware checks apply only when the selected workbook explicitly defines applicant-specific destinations. General PDF extraction does not impose a fixed applicant count or page layout.
- Field-type-aware validation when the selected workbook defines a suitable validator; OCR candidates with low confidence or weak words require manual operator verification before Update.

- New-output workbook saving with source protection and backup creation. When Microsoft Excel is installed, AOF Desk edits the isolated copy through Excel automation to preserve workbook-native shapes, drawings, VBA and print settings, then recalculates linked form formulas. If Excel automation is unavailable, a clearly warned compatibility save is offered; complex workbook objects may not survive that fallback.
- Multi-sheet form selection and HTML preview. Selected-sheet PDF export uses Microsoft Excel's native print engine when installed; if Excel automation is unavailable, the app asks before producing a clearly labelled approximate PDF. The PDF matching profile is separate from output form selection.
- Beginner/Advanced navigation with Learning and Backups available in both modes, an interactive first-run guided tour, a searchable offline Help Centre, and a synthetic sample-practice workflow that does not require customer files.
- Persistent **Learning → OCR & Engines** controls for thorough Tesseract fallback, optional Indra second opinions, optional LynxTSR table refinement, local model-folder overrides, and engine availability checks. Optional engines remain off by default and never auto-approve values.
- One-click redacted diagnostics that report technical environment and OCR asset status without reading customer documents or including personal paths or customer values.
- Responsive, scrollable desktop pages for smaller Windows displays.
- Windows x64 PyInstaller portable-only workflow.

## Important preview limitation

The built-in HTML preview and optional approximate PDF fallback preserve cell text and basic styling but are not guaranteed to be pixel-identical to Excel. Formula results containing Urdu-script text are intentionally suppressed in the HTML preview because the browser renderer cannot reliably shape the RTL text; inspect those cells in Excel. The preferred PDF export opens the reviewed workbook read-only in installed Microsoft Excel and uses Excel's own print engine and original worksheet print settings. If Excel is unavailable, AOF Desk asks before creating an approximate PDF; do not use that fallback as a pixel-perfect form reproduction.

## Release status

**Latest source code:** use the current `main` branch. Check the newest GitHub Actions runs before treating a source revision as validated.

**Windows package status:** only use the portable artifact attached to a successful Windows validation run for the exact current `main` commit. Artifacts from earlier commits are historical and are not evidence that the current source passed packaging.

This is a **validated personal-use engineering build**, not a production or FINAL VERSION release. A clean-machine operator acceptance test with the real workbook and representative Urdu/English PDFs with varied layouts is still outstanding. OCR quality varies with scan resolution, skew, handwriting, and print quality; extracted values always require human review. See `docs/RELEASE_CHECKLIST.md`.

**Personal-use boundary:** the owner has specified that AOF Desk is for their own personal use only, not for redistribution or third-party/employer/bank/customer use. PyMuPDF's AGPL terms and the bundled Indra multilingual model's modified OpenRAIL-M terms still apply. Indra is optional and off by default; its licence includes a share-alike condition for model outputs, so keep Indra-derived OCR candidates and outputs private unless the complete licence permits the intended sharing. Do not redistribute the portable package. See `docs/LICENSING.md` and `docs/INDRA_PERSONAL_USE.md`.

**Repository visibility note:** this GitHub repository is currently public. Public source and Actions artifacts may be accessible to other people; that does not match a strict personal-only distribution boundary. Consider making the repository private before treating the project and its packages as private. I have not changed repository visibility.

## Safety

- Customer PDFs and workbooks must remain local and must never be committed to this repository.
- Source workbooks are never edited in place.
- OCR candidates are suggestions, not verified facts.
- Blank OCR output never means Clear.
- Existing Excel customer values may belong to a previous customer; they are replaced only through reviewed PDF extraction decisions.
- Keep backups in a trusted local or encrypted location.

## Development

Python is only required for development/build. End users receive a portable Windows folder that can be extracted and run without installation.
Requires Python 3.11 for development:

```powershell
python -m pip install -r requirements-win.lock
python -m pip install --no-deps --no-build-isolation -e .
python -m pytest -q
python -m aofdesk
```

See `docs/LEARNING_AND_RECOVERY.md`, `docs/OCR_ENGINE_NOTES.md`, and
`docs/RELEASE_CHECKLIST.md`.

## Offline OCR, manual recovery, and workbook safety

- AOF Desk uses native PDF text where reliable and bundled Tesseract OCR with English (`eng`) and Urdu (`urd`) language data for scanned or damaged pages. Every page is processed regardless of document type or page count; workbook schemas guide optional field mapping but never gate raw content extraction.
- The PDF profile uses native English/Urdu text first and skips Urdu label-crop OCR when it is not requested. Use **Retry with Urdu OCR (slower)** only when the fast pass misses labels; crop results are cached.
- Borderless tables use a word-coordinate row/column fallback when PDF table detection finds no tables. Pairing confidence is calculated from geometry, proximity, alignment, and intervening text rather than fixed scores.
- Mixed pages OCR partial embedded-image regions only; existing native text is preserved. Near-full-page scans remain on the separate scanned-page workflow.
- The review grid shows per-field provenance, confidence, and source label/value bounding boxes. OCR calibration is applied to Urdu OCR scores only; seeded Urdu confusion rules are surfaced for review and never silently auto-correct text.
- A held-out PDF benchmark harness reports label-to-value pairing accuracy, exact-match rate, and empty-value correctness without including customer values. Keep PDFs and ground truth local; see `benchmarks/README.md`.
- If automatic extraction misses a value, select the field row and draw a rectangle on the PDF page. The selected crop is processed locally with OCR.
- You can also enter a verified correction in column J (`Verified Correction`) of the app-owned `AOF_Extraction` worksheet in the working copy, then load it into the review screen.
- Reusable label mappings and page-relative region rules are saved only after explicit approval. Region rules are scoped to a form profile and checked against page size and label evidence before reuse.
- No AI assistant, cloud OCR, telemetry, or automatic update checker is included. All customer document processing remains offline.
- Selecting an Excel workbook creates an isolated byte-for-byte working copy and inspects package metadata without launching Excel. The `AOF_Extraction` review mirror is created/updated directly in the OOXML package; existing Data/form-sheet XML, formulas, VBA and drawings are not rewritten for this housekeeping operation. The source workbook is never written. If `Data` is missing, AOF Desk creates a blank setup sheet and asks the operator to define the required field labels rather than guessing them.
- Mutable app data is stored in `AOF-Desk-Data` beside the executable when that folder is writable. If the app is installed in a read-only location such as Program Files, AOF Desk safely falls back to `%LOCALAPPDATA%\\AOF Desk`. An explicit `AOF_DESK_PORTABLE_DIR` override is also supported. The app does not use the Windows Registry for its own state.
- When using writable portable storage, copying the complete extracted `AOF-Desk` folder, including `AOF-Desk-Data`, carries the saved template, preferences, learning rules, and backups with it. If the app has fallen back to LOCALAPPDATA, that separate data folder must be backed up or migrated separately; export/import learning rules when moving to another PC.
## Complete operator guide

The full step-by-step manual, including workbook setup, OCR review, manual PDF region selection, learning, output export, backup/recovery, error codes, and known limitations, is available in [docs/USER_GUIDE.md](docs/USER_GUIDE.md).


## Licensing and redistribution

AOF Desk does not yet have a root project license. PyMuPDF is dual-licensed under AGPL-3.0 or commercial terms; see [docs/LICENSING.md](docs/LICENSING.md). Do not redistribute the app externally until the owner selects and satisfies the applicable licensing path.
