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

## Fast review of changed values

After extraction, each Data field is compared with the value currently stored in the workbook's Data sheet. The review table shows a highlighted **Excel comparison** status:

- **Updated** — the extracted value is different (or the Data cell is blank). Eligible, sufficiently confident values are preselected as Update.
- **Same** — the normalized text matches; the decision remains Keep.
- **Not found** — no usable PDF value; the decision remains Keep.
- **Needs correction** — conflict, low confidence, invalid value or another warning; the decision remains Keep until corrected.
- **Extra field** — detected in the PDF but has no Data destination; it can never update Excel.

Use the **Show** filter to view one status, or choose **More tools → Update only changed and eligible values** to safely select just the valid differences. Manually correcting a value refreshes its status immediately. Undo/redo includes the row decision.

## Native Excel PDF speed

The native export worker suppresses screen updates, events, link prompts and automatic recalculation for its read-only export session. It still uses Excel's saved print areas and page setup. Large workbooks, complex formulas, embedded images and Excel's own PDF renderer can still take time; AOF Desk does not bypass the native renderer with an approximate PDF when exact layout is required.

## Address handling

When the PDF has a single complete address line but the Data sheet has Address Line 1 and Address Line 2, AOF Desk preserves the original full address and divides it at a natural punctuation boundary near the midpoint (or at a word boundary when there is no punctuation). If a separate City/Tehsil value exists, it takes precedence and only the matching separated suffix is removed from Address Line 1. Both generated parts remain marked for review; no address text is discarded.

## Offline business and account understanding

The built-in semantic helper recognizes common alternate labels for Account Type (such as Type of Account, Account Category and Nature of Account) and related business/source-of-funds fields. If a business name ends with a clearly recognized trade phrase, such as **Asif Karyana Store**, it can suggest **Karyana Store** as Nature of Business. This is a local deterministic rule, not a cloud AI call. The suggested value is explicitly marked as an inference and remains below the automatic-accept threshold so it must be checked before saving.

## Grouped review

Use **Data group** to focus on Personal details, Business / Employment, Account details, Emergency contact / Next of Kin, Fund provider / Source of funds, or Other details. The separate **PDF section** filter remains available for the document's original page/section structure.

## Multi-sheet PDF export reliability

For multiple selected forms, AOF Desk exports each selected worksheet individually with Excel's native `ExportAsFixedFormat` method, then merges the resulting pages locally with PyMuPDF in the same order as the selection. This avoids Excel's fragile `Worksheets(array).Select()` COM operation while preserving each worksheet's saved print area and page setup. The final combined PDF is validated and atomically published only after every sheet succeeds; the original workbook is opened read-only and never saved.
