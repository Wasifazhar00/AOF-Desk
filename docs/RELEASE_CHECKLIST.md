# Release acceptance checklist

A successful CI build proves packaging and automated tests pass, not full product acceptance.

## Operator usability and privacy checks

- Confirm Beginner mode hides advanced navigation without hiding the core import, extraction, approval, forms, and preview workflow.
- Confirm Advanced mode reveals label learning and backup/recovery pages and the selected mode persists after restart.
- Confirm the first-run guided tour opens once, can be reopened from the header, and can be dismissed.
- Search the offline Help Centre by topic and verify empty searches show a useful no-results message.
- Start sample practice without selecting customer files; verify the generated synthetic workbook and PDF extract four sample fields and do not touch real customer files.
- Export redacted diagnostics and inspect the JSON: it must contain only technical environment and OCR asset status, with no usernames, personal paths, filenames, customer documents, extracted values, or account identifiers.
- Verify practice mode remains fully offline and uses only synthetic data.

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
- Compare PDF/print output with Excel. Native PDF export must use installed Excel's own print engine; if unavailable, the user must explicitly accept the approximate HTML renderer.
- Confirm native Excel workbook saving edits an isolated temporary copy, disables macros and external-link updates, applies only approved Data-cell changes, recalculates formulas, preserves VBA/drawings, and atomically replaces only the chosen output path after success.
- Confirm compatibility saving is offered only after an explicit warning when Excel automation is unavailable; never silently imply complex shapes or ActiveX objects are preserved.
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
- Verify approved rules are stored beside the portable executable when writable and fall back to LOCALAPPDATA when the app folder is read-only. Verify rules and their recent snapshots migrate from the legacy root-level `AOF-Desk-Data/label_rules.json` location without deleting the old copy.
- Verify the portable folder launches from USB on a clean Windows x64 machine without Python, installation, or internet access.
- Verify no AI mode, cloud OCR, telemetry, or automatic update checker is present.
- Record actual portable and installer sizes; confirm the build no longer collects every PySide6, fitz, and openpyxl submodule indiscriminately.

## Phase 2 hardening checks

- Import a truncated or corrupt XLSX/XLSM template and confirm it is rejected before the active managed template is backed up or replaced.
- Simulate corruption during the template copy and confirm the temporary copy is rejected, the previous managed template remains byte-for-byte unchanged, and no partial file becomes active.
- Corrupt the local learning-rules JSON deliberately; confirm AOF Desk preserves the original bytes in a timestamped `.corrupt-*.json` recovery file rather than silently treating the store as empty.
- Save learned mappings repeatedly and confirm JSON is written to a same-folder temporary file, parsed and schema-checked, then atomically replaced.
- Interrupt a learning-rules save and confirm the last valid rules file remains intact and temporary files are cleaned up.
- Confirm learning-rule snapshots are SHA-256 verified before they are retained as backups.
- Repeat template import and learning recovery tests on Windows 11 x64, including a read-only install location with LOCALAPPDATA fallback.
- Corrupt the AOF revision registry and verify its bytes are preserved before a fresh registry is written; simulate a failed atomic replacement and verify the last valid registry remains unchanged.
- Approve a previously unseen form revision and verify the operator and timestamp are persisted; confirm region-learning anchors are reused only for an exact matching page fingerprint.
- Save a reviewed workbook and confirm the local audit records Update/Clear counts and save mode, while excluding customer values, document contents, filenames and output paths.

## Reliability and packaging checks added in the current implementation batch

- Re-running OCR on an unchanged PDF reuses cached full-page results; changing the PDF invalidates the cache.
- Repeating OCR on the same selected region reuses the cached result; changing the selection or PDF version triggers a new OCR pass.
- Startup checks the bundled Tesseract executable and both English/Urdu traineddata files; missing OCR assets warn without blocking native PDF text extraction.
- The Windows build checks that Tesseract can load both `eng` and `urd` from the bundled `tessdata` directory before producing release artifacts.
- OCR traineddata is fetched from a pinned `tessdata_best` commit so language models are reproducible between builds.
- PyInstaller excludes optional Qt modules and unrelated heavy OCR/ML packages; verify the built app still opens, previews, prints, exports and performs OCR.
- The build produces `RELEASE-SIZES.txt` with the actual portable-folder and installer sizes.
- The packaged executable is launched for a startup smoke test; the installer is silently installed, launched, and uninstalled in an isolated Windows runner directory.
- A read-only install-folder test verifies mutable learning data falls back to `%LOCALAPPDATA%/AOF Desk` while writable portable copies continue storing data beside the executable.
- Every common file, workbook, Data schema, OCR, and review-sheet failure displays a stable error code and actionable recovery steps.
- A not-found field with page marker `—` can open manual region selection safely, starting at PDF page 1.
- A target-specific learned alias must not be applied to a different Data destination even when the Data labels are identical.
- Learning confirmation shows the PDF label, Data field, destination and temporary sample; confirm the sample is not written into the learning JSON.
- Review `docs/USER_GUIDE.md`; confirm it describes the implemented Beginner/Advanced modes, guided tour, Help Centre, synthetic practice, portable-storage fallback, and current Excel/PDF fidelity limitations accurately.
- Confirm the built-in HTML preview and approximate PDF fallback are described as non-pixel-perfect; native Excel export is the preferred PDF route.


## Customer reset, reconciliation, validation and retention
- Start New customer and confirm a fresh working copy is created from the original source.
- Verify only Data destination value cells are cleared; labels, formulas, form sheets and the source workbook remain unchanged.
- Verify a Data destination containing a formula is refused by reset.
- Extract a first PDF with identifiers, then select a different customer's PDF without resetting; identity reconciliation must block all saving.
- Start New customer, process the second PDF, and confirm the new identity baseline is used.
- Confirm old Data values in the original workbook are not used as the identity baseline.
- Verify invalid CNIC, mobile, IBAN and date values are blocked; accepted formats normalize without losing leading zeros.
- Verify low mean OCR confidence, missing OCR confidence, or weak Tesseract words highlight the candidate and block Update until an operator edits and verifies the value.
- Verify backup retention is per source workbook, keeps at most 10 backups and removes files older than 90 days.
- Verify cleanup removes only AOF Desk working copies older than 30 days from the dedicated LOCALAPPDATA working folder; it never deletes source workbooks or user-created output workbooks.
- Verify Excel COM startup/open failures offer compatibility mode and do not leave temporary files behind.


## Batch and applicant acceptance checks
- Select multiple PDFs; confirm the queue begins with the first selected PDF and each customer is reviewed individually.
- Save the first customer; confirm the next PDF is not processed until the operator confirms Continue batch.
- Confirm each batch customer starts from a fresh working copy of the original workbook and receives a distinct suggested output filename.
- Cancel the single-PDF picker while a batch is queued; confirm the queue remains intact.
- Joint-account templates must have separate Data destinations for a primary applicant and at least one joint applicant; incomplete schema blocks saving.
- Minor-account templates must have separate minor identity fields and guardian/parent fields; incomplete schema blocks saving.
- Repeated applicant labels must remain ambiguous unless the operator has supplied target-specific mapping; never assign applicant 1 data to applicant 2 by appearance order.
- Test the actual bank's joint and minor PDFs before enabling those templates for production; field roles are inferred from explicit Data labels and must be reviewed.


- After a successful save, confirm the transient LOCALAPPDATA working copy is deleted while the newly saved output and original template remain.
- Confirm the shared backup folder stores backups under the original template's name, not a unique temporary working-copy name; keep at most 10 backups per original template and 90 days.
- Confirm a confirmed New customer reset removes the previous app-owned working copy only after the new clean copy is successfully created.
- Confirm failed saves retain the active working copy for recovery.


## Coordinated extraction-engine acceptance

- On every digital PDF document, verify native PyMuPDF extraction and word coordinates remain the primary source.
- Confirm every detected native table receives a LynxTSR second opinion; verify model output is accepted only when native-token coverage is at least 98%, structural pairing improves, and no inline label/value field would be replaced.
- Confirm all usable Urdu label crops are OCR-checked automatically, including clean-looking native Urdu; native text remains primary when it is valid.
- Deliberately create a disagreement between native Urdu and Tesseract/Indra; confirm all readings are shown and the field requires operator review.
- On low-confidence or disagreeing OCR, confirm thorough Tesseract fallback and local Indra multilingual second opinion run automatically without internet access.
- Confirm Urdu-only labels can map through approved Urdu_Map/Labels/schema aliases while their original source text and coordinates remain visible.
- Confirm schema-guided recovery disagreements are retained as alternate evidence and block automatic prefill until resolved.
- Confirm all engine failures degrade to the best available local evidence, produce diagnostics, and never discard a previously extracted candidate.
