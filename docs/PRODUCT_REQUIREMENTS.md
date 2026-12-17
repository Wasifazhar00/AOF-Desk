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

## 6. Acceptance criteria

A release is not considered compliant until tests and a Windows acceptance run verify:
- Both a new Excel workbook and selected-form PDFs can be generated from the same reviewed run.
- Missing, low-confidence, suspicious, and not-found fields are reviewable and never silently written or cleared.
- Repeated-label conflicts prompt the operator to choose a candidate or leave it unresolved; no automatic occurrence-order assignment is used as the default.
- Learning changes are not written until the operator approves each proposed rule.
- Cancelled learning approval leaves the local rule store unchanged.
- Learned rules contain no customer-specific values.
- Source files remain unchanged and output recovery/backup behavior works.
