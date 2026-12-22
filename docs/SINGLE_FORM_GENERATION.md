# Single-form generation and selectable PDF labels

## Use one PDF to generate one form

1. Import the Excel template and the filled PDF, then run extraction.
2. On the review page, untick any PDF labels that are clearly unrelated or misdetected. The filter only hides matching detections from the review; it never deletes the PDF evidence.
3. Open **Select forms** and select exactly one form sheet.
4. Click **Find relevant fields** while only that form is selected. AOF Desk scans formulas for direct links to cells on the Data sheet.
5. Click **Generate this form from PDF data**.
6. Confirm the replacement summary and choose a new PDF output filename.

AOF Desk creates a separate generated workbook copy, updates only eligible Data cells linked from the selected form, and exports only that form using desktop Excel's native PDF engine. Existing values in those mapped cells are replaced by the reviewed PDF values. Other Data cells are kept unchanged.

The original Excel workbook and input PDF are protected. The form sheet itself is not edited or reformatted. Excel's saved print areas, page setup, scaling, page breaks, headers and footers are used for PDF output.

## Safety limits

- Exactly one form must be selected.
- The dependency scan must find direct Data-cell formula references. If a form relies on named ranges, VBA or hard-coded values and dependencies cannot be proven, AOF Desk stops instead of guessing which Data cells to overwrite.
- Existing extraction safeguards still apply: unresolved conflicts, low confidence, invalid values, missing values, applicant mismatches and Urdu output values are blocked until corrected and verified.
- If Microsoft Excel's native PDF export is unavailable, AOF Desk does not create an approximate PDF for this exact-layout action. The filled workbook remains saved so you can repair Excel and retry the PDF export.
- The generated workbook is an intermediate output alongside the requested PDF, retained for traceability and later corrections.

## Selectable PDF labels

The **PDF labels to use** list on the review page starts with all detected labels checked. Untick labels that are false detections to hide their candidate rows; select all or clear the list as needed. This is a review filter, not a destructive delete. It does not change the PDF, workbook schema or saved learning rules.

## Offline label suggestions

The Learning page includes **Suggest field meaning · offline**. It ranks possible Data fields using Unicode normalization, a small built-in English/Urdu vocabulary, token overlap and spelling similarity. It requires no network or remote model. Scores are suggestions only; the operator must choose a result, verify the PDF meaning and exact Data destination, and explicitly save the learning rule. It never auto-approves a mapping or writes customer values.
