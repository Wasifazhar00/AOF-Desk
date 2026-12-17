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
- Use a staged matcher: exact normalized label match; approved alias match; bilingual fuzzy/phonetic match; section and spatial context; then optional offline semantic similarity. Do not use semantic similarity alone to auto-assign a sensitive or ambiguous field.
- Keep source page, bounding box/region, detection method (PDF text or OCR), original label, surrounding text, confidence, and candidate alternatives available to the review screen.
- Prioritize speed with page-level caching, OCR only where needed, bounded parallel processing, and reuse of extracted page text/images during one run. Never sacrifice ambiguity safeguards for speed.

## 9. Offline learning / AI assistant

- All AI and learning must run locally. No cloud LLM, hosted OCR, telemetry containing document data, or remote API is permitted.
- Start with deterministic rules and approved aliases. Add an optional packaged offline semantic model only if it can run on supported Windows machines without network access; model files and runtime must be versioned and integrity-checked.
- AI may suggest field matches, equivalent label wording, Urdu/English label relationships, likely field type, and address-part boundaries. It must show evidence and confidence and defer uncertain decisions to the operator.
- Learn only approved, reusable rules (canonical field, alias/translation, form/profile scope, section/context rule, destination identity, and optional operator note). Never persist extracted customer values, names, account numbers, CNICs, phone numbers, addresses, PDFs, or workbook contents.
- Provide local learning-store backup, restore, export/import, review, and deletion. Validate imported rules and keep versioned backups before changing the active store.
- Model output is advisory. It must never override the Data-sheet schema, explicit operator choices, or the separation rules in sections 6 and 7.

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


## 12. Acceptance criteria

A release is not considered compliant until tests and a Windows acceptance run verify:
- Both a new Excel workbook and selected-form PDFs can be generated from the same reviewed run.
- Missing, low-confidence, suspicious, and not-found fields are reviewable and never silently written or cleared.
- Repeated-label conflicts prompt the operator to choose a candidate or leave it unresolved; no automatic occurrence-order assignment is used as the default.
- Learning changes are not written until the operator approves each proposed rule.
- Cancelled learning approval leaves the local rule store unchanged.
- Learned rules contain no customer-specific values.
- Source files remain unchanged and output recovery/backup behavior works.
