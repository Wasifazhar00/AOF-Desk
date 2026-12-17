# AOF Desk — Product Requirements (Approved Defaults)

These decisions were confirmed by the product owner on 17 December 2026. They are normative requirements for the user workflow, not optional suggestions.

## 1. Output format: Both (default)

- Every completed run must produce a new reviewed Excel workbook and PDF exports of the selected form sheets.
- The original source workbook and source PDF must never be overwritten.
- PDF export must use the reviewed output workbook, not the unmodified source workbook.
- The user must be able to select which form sheets are included in the PDF output.
- If PDF export fails after the Excel workbook is saved, preserve the workbook, report the PDF failure clearly, and allow PDF export to be retried without repeating extraction.

## 2. Missing or uncertain fields: Review (default)

- Every field defined by the workbook's Data sheet must appear in the review, including fields not found in the PDF and fields with low-confidence, suspicious, or conflicting candidates.
- Missing or uncertain values must be visibly identified and must never be silently guessed.
- A missing/blank extraction must never clear or overwrite a Data cell.
- The user can correct a value manually, keep the existing workbook value, or explicitly clear a value where supported.
- Saving must require an explicit review decision for every proposed update. Unresolved fields remain unchanged.

## 3. Repeated labels: Ask (default)

- When one printed label can map to multiple Data destinations, AOF Desk must not silently assign values by occurrence order or guess based only on page order.
- Show the relevant candidate occurrences with page, nearby context/section, source label, and extracted value.
- Ask the user to select the correct occurrence for each destination, or to leave it unresolved.
- A special deterministic split is allowed only for a documented, tested rule (for example, a combined Branch Code–Branch Name line) and must remain visible in review.
- Repeated labels with insufficient context remain unresolved until the user chooses.

## 4. Learning: Approval required (default)

- Corrections and new label mappings may be proposed during review, but must not be persisted automatically.
- Before saving a learned rule, show the canonical field, observed PDF label/alias, form scope, destination sheet/cell, and any user note.
- Persist the rule only after an explicit user approval. Declining or cancelling must leave the learning store unchanged.
- Learning stores reusable mappings and instructions only; it must never store customer values, extracted identity data, or source document contents.
- Rule changes must retain the existing backup, export, import, and removal/recovery capabilities.

## 5. Source-of-truth and safety constraints

- The selected PDF is the sole source of customer values.
- The Excel Data sheet is the authoritative list of required fields and destination cells.
- Existing values in the source workbook may belong to a previous customer; they must not be compared against PDF identifiers or used to block extraction.
- PDF_Extractor, Labels, and Urdu mapping sheets provide aliases, value-type hints, and OCR normalization support only; they must not replace the Data field list.
- All processing remains local/offline. Customer PDFs and workbooks must not be uploaded to external services or committed to the repository.

## 6. Field identity and semantic separation

- Customer Name and Account Title are distinct canonical fields with distinct destinations. Never copy, substitute, or auto-merge them because their text is similar. Matching must use the Data-sheet field identity, PDF label, section heading, and nearby context.
- Customer Contact Number, Emergency Contact Number, and Next of Kin (NOK) Contact Number are distinct fields. A phone number must not be assigned to the customer's own contact field merely because it is the nearest number on the page. Use its label, section, relationship/person name, and surrounding context.
- If the PDF context cannot reliably distinguish these fields, mark the candidates ambiguous and ask the operator. Never infer a person's role from the number alone.

## 7. Two-part address handling

- Preserve the workbook's two address destinations independently.
- Address Line 1 receives the first/main address portion.
- Address Line 2 receives the continuation/location-administration portion, including Tehsil, District, and equivalent locality details when present.
- Detect line breaks, field boundaries, Urdu and English location terms, and nearby labels. Do not concatenate both parts into one cell or shift Tehsil/District into Address Line 1.
- If the source has a single combined address, split only using a clear printed boundary or an operator-confirmed rule. Show both proposed parts in review.

## 8. Hybrid bilingual PDF extraction and matching

- Use both embedded-PDF text extraction and OCR. Run text extraction first where available, and OCR on scanned pages or regions with missing/poor text; allow both sources to contribute candidates.
- Support English and Urdu labels and values. Normalize common Urdu/Arabic character variants, punctuation, whitespace, OCR confusions, and right-to-left text ordering without changing the displayed source evidence.
- Match against the Data-sheet required field list, using workbook aliases and approved local mappings as supplemental evidence only.
- Use a staged deterministic matcher: exact normalized label match; approved alias match; bilingual fuzzy/phonetic match; then section, page, and spatial context. Do not use AI or semantic-model guesses to auto-assign fields.
- Keep source page, bounding box/region, detection method (PDF text or OCR), original label, surrounding text, confidence, and candidate alternatives available to the review screen.
- Prioritize speed with page-level caching, OCR only where needed, bounded parallel processing, and reuse of extracted page text/images during one run. Never sacrifice ambiguity safeguards for speed.

## 9. Local learning without AI

- Do not include an AI mode, cloud model, local LLM, semantic model, or AI assistant. AOF Desk must use deterministic extraction, explicit mappings, OCR, and operator-approved rules.
- Learn only after the operator confirms a correction or mapping. Store the observed PDF label, canonical Data field, form/profile, destination sheet/cell, page/region anchor where available, nearby non-customer section context, and rule version.
- Never store customer values, extracted identity data, source PDF text, screenshots, or workbook contents in the learning store.
- Reuse a learned rule only when its form/profile and visual/context anchor match. If the layout differs, the rule is ambiguous, or the anchor cannot be found, ask the operator rather than guessing.
- Provide local rule backup, restore, export/import, review, and deletion. Validate imported rules and keep versioned backups before changing active rules.
- Learning must remain available offline and must not require a network connection.

## 10. Final form selection and A4 output

- After extraction review and saving the new Excel workbook, show a final form-selection step listing available printable form worksheets.
- Let the operator select any subset of eligible form sheets for PDF generation. Do not assume every form is required for every customer; allow select all and clear selection shortcuts.
- Generate one combined PDF or separate PDFs according to the app's existing supported export design, but only from selected sheets. Clearly show which sheets will be exported before final confirmation.
- Preserve the source workbook's existing A4 print configuration: print areas, page orientation, scaling/fit-to-page, margins, page breaks, headers/footers, and print titles. Do not reset print areas or force all sheets to print.
- If a selected sheet lacks a valid print area or A4 setup, warn and show the affected sheet before export; do not silently alter the template.
- The original workbook remains unchanged. The reviewed output workbook is the source for the PDF export.

## 11. Acceptance criteria for the added requirements

- A test PDF containing different Customer Name and Account Title values maps them to separate Data destinations.
- A test PDF containing customer, emergency, and NOK phone numbers maps each number only to its correctly labelled destination; ambiguous numbers require operator choice.
- A two-line address retains Address Line 1 and the Tehsil/District continuation in Address Line 2.
- English and Urdu PDFs are processed using embedded text extraction and OCR as applicable, with evidence and confidence visible for both detection paths.
- Offline semantic suggestions work with networking disabled if the optional model is included; the application remains usable without the model.
- Learning suggestions are approval-gated and the local store contains no customer-specific values.
- The final export step allows a subset of form sheets to be selected, and unselected sheets are not included in PDF output.
- A4 page setup and each selected worksheet's existing print area are preserved and verified in the exported PDF.


## 12. Portable, lightweight distribution

- The primary deliverable must be a genuinely portable Windows x64 package that runs without a conventional installation, Python installation, developer tools, or internet access.
- The portable package must be usable from a USB drive or copied folder on another compatible Windows PC. It must not depend on the original build machine's paths, registry entries, or user profile.
- Provide a clear launcher (for example, AOF Desk.exe), a concise README/Quick Start, and a predictable folder structure.
- Do not require administrator privileges for ordinary use where Windows and the chosen storage location permit it. Explain any unavoidable Windows security prompt or permission limitation accurately.
- Keep the core executable and required runtime compact. Avoid bundling duplicate libraries, unused assets, debug symbols, test data, caches, or development files in the user-facing portable package.
- Bundle the required OCR engines and language data for supported offline English and Urdu recognition. Do not silently require internet downloads during normal operation.
- Do not claim a single-file executable if the actual distribution requires companion files. Prefer a portable folder/ZIP with all required runtime assets over a fragile oversized one-file bundle.
- Store user settings, approved learning rules, logs, and backups in a clearly documented writable data location. Offer a portable-data mode that stores this data beside the application on removable media, plus a user-data mode for computers where the application folder is read-only.
- Provide a safe backup/export and restore/migration process so the user's mappings and settings can move between computers without moving customer records.
- Never store customer PDFs, workbooks, extracted customer values, or generated customer forms in the application package or learning backup by default.
- Provide a startup compatibility check for Windows version, writable storage, required runtime assets, OCR language packs, and available disk space. Report unsupported environments with actionable guidance.

## 13. Complete step-by-step guidance and accessible operation

- Include an interactive first-run tour that can be skipped, resumed, replayed, and opened later from Help.
- Provide a guided workflow from start to finish: choose source PDF; choose source workbook/template and form profile; inspect detected fields; review missing/uncertain values; approve learning suggestions; save a new Excel workbook; choose the required form sheets; export selected sheets to PDF; and locate the results.
- Explain every screen, panel, button, option, field status, and major action in plain language. Provide contextual help beside complex controls rather than relying only on a separate manual.
- Offer Beginner and Advanced modes. Beginner mode should use plain language, sensible defaults, guided next steps, and protection against accidental destructive actions. Advanced mode should expose detailed evidence, confidence, diagnostics, mapping management, logs, and performance controls.
- Allow users to switch modes at any time without losing the current job or unsaved review decisions.
- Include a searchable offline help centre, a complete illustrated user manual, a quick-start guide, a glossary of banking/form terms, and a guided practice workflow using synthetic sample documents that contain no real customer information.
- Every error and warning must explain: what happened, likely causes, exact steps to resolve it, and what to do next. Error messages must identify the affected file/page/field where safe, provide a stable error code, and offer a copy/save diagnostic report action.
- Provide recovery actions appropriate to the error: retry the failed page, rerun OCR for selected pages, change language, correct a mapping, reopen the review, retry PDF export, restore a backup, or continue with unaffected work. Do not force users to restart the entire extraction when a safe partial retry is possible.
- Diagnostic reports and logs must redact customer values and personal information by default. User-initiated sharing/export must clearly warn and preview what will be included; the app must never transmit diagnostics automatically.
- Use consistent status labels and visual cues for complete, needs review, missing, ambiguous, failed, and saved states. Do not rely on colour alone; include text and accessible labels.
- Keep navigation predictable, minimize unnecessary workflow branches, and show a clear progress indicator and current step. Explain why a user must take an action instead of presenting unexplained technical controls.
- Include keyboard navigation, readable scaling, clear focus indicators, and usable layouts at common Windows display sizes.

## 14. Portability and usability acceptance criteria

- The portable package starts on a clean compatible Windows x64 machine without Python, developer tools, a conventional installer, or network access.
- The app can be launched from a removable drive and from a normal writable folder; it clearly handles read-only locations and offers an appropriate data-storage choice.
- Required English and Urdu OCR works offline from the portable package. The app remains usable if the optional semantic model is absent.
- The distributable excludes development-only files and is size-audited; release notes report actual installer/portable package sizes.
- First-run tour, Beginner mode, Advanced mode, searchable help, and detailed error guidance are available offline.
- Each major workflow step has contextual instructions, a clear next action, and recovery guidance.
- Common errors have tested explanations and actionable remedies; retrying a failed page or export does not require repeating successful earlier steps.
- Logs and diagnostic exports redact customer information by default.
- A basic user can complete a synthetic sample workflow using only the built-in guide, while an advanced user can inspect OCR/text evidence, mappings, confidence, and diagnostics.


## 15. Core workflow acceptance criteria

A release is not considered compliant until tests and a Windows acceptance run verify:
- Both a new Excel workbook and selected-form PDFs can be generated from the same reviewed run.
- Missing, low-confidence, suspicious, and not-found fields are reviewable and never silently written or cleared.
- Repeated-label conflicts prompt the operator to choose a candidate or leave it unresolved; no automatic occurrence-order assignment is used as the default.
- Learning changes are not written until the operator approves each proposed rule.
- Cancelled learning approval leaves the local rule store unchanged.
- Learned rules contain no customer-specific values.
- Source files remain unchanged and output recovery/backup behavior works.

## 15. Manual PDF region selection and guided recovery

- Every field in the Data sheet remains visible in review even when automatic extraction fails.
- Provide a PDF page viewer with zoom, page navigation, and a rectangle selection tool. The operator can draw a box around a label, a value, or a complete field region.
- When a value region is selected, run the bundled offline Urdu/English OCR on that crop, show the recognized text and confidence, and allow the operator to correct it before approval.
- The selection tool must preserve the PDF page number and normalized region coordinates so the same field can be found on later PDFs with a matching form/profile and layout.
- A confirmed selection may be saved as a reusable rule only after explicit operator approval. Store the label/field mapping, profile, region anchor, and context—not the selected image, OCR text, or customer value.
- If the same label appears more than once, show each occurrence and ask the operator to select the correct one. Never infer the destination from occurrence order alone.
- Provide a separate app-owned `AOF_Extraction` sheet in the working copy. It must list required Data fields, destination cells, matched PDF label, extracted candidate, page, source method, confidence, status, and a verified correction column. It is a review/audit surface, not a replacement for Data as the authoritative schema.
- If `AOF_Extraction` is missing, create it in the working copy. If `Data` is missing, create a clearly marked blank Data setup sheet in the working copy and guide the operator to add required labels/destinations. Do not infer or fabricate the required field list from form sheets or PDF_Extractor. Never add sheets to or modify the original source workbook.
- Corrections entered in `AOF_Extraction` must synchronize with the review screen and be revalidated before any Data cell is updated.

## 16. Source workbook isolation and optional update feature

- Immediately after a workbook is selected, create a separate working copy and use only that copy for app operations. The source workbook must remain byte-for-byte unchanged by AOF Desk.
- Add app-owned sheets only to the working copy. Existing source form sheets, formulas, print areas, page setup, and VBA must be preserved in the copy; do not create or rewrite existing form sheets.
- The final reviewed workbook must be saved as another new output file, based on the working copy. Never save reviewed values over the selected source workbook or the initial working copy.
- Do not add an in-app automatic update checker or network-based update feature. Normal use and OCR must work fully offline.
