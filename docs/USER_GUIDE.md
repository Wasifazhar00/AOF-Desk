# AOF Desk — Complete User Guide

This guide describes the current AOF Desk workflow. It is written for operators who do not need programming knowledge. The app includes a Beginner/Advanced navigation switch, an interactive first-run guided tour, a searchable offline Help Centre, synthetic sample practice files, and a one-click technical diagnostics export. These are local UI features; diagnostics are deliberately redacted.

## 1. What AOF Desk does

AOF Desk reads a completed customer PDF, finds the fields defined by the Excel workbook's **Data** sheet, and prepares values for review. It can read native PDF text and run bundled English/Urdu OCR locally. You decide what is written.

- The PDF is the source of the current customer's values.
- The Excel Data sheet defines required fields and destination cells.
- Existing customer values in Excel may belong to someone else. They are not used to block extraction.
- AOF Desk never writes to the selected source workbook or source PDF.
- It creates an isolated working copy, then saves the reviewed workbook as another new file.
- No AI mode, cloud OCR, telemetry, or automatic update checker is included.

## 2. First launch, help and practice

- The first-run guided tour explains the safe workbook/PDF workflow. Open it again with **Guided tour**.
- **Beginner** mode keeps the main workflow visible. Switch to **Advanced** to show label-learning and backup/recovery pages.
- Use **Help centre** to search offline help topics.
- If you do not have an Excel workbook or PDF yet, choose **Try sample practice** on the Import page. AOF Desk creates a synthetic training workbook and PDF; no customer files are needed.
- **Diagnostics** exports a technical JSON report. It includes OS/app/dependency and OCR asset status only. It does not read customer PDFs or workbooks and does not include extracted values, account identifiers, filenames, or personal paths.

## 3. Before starting

1. Copy the complete AOF Desk portable folder to a writable local folder or USB drive. Keep all companion files and the `tesseract` folder together.
2. Start `AOF-Desk.exe`. Do not launch it from inside a ZIP archive.
3. Keep enough free disk space for a working workbook, a safety backup, and the final output.
4. Close the Excel workbook in Microsoft Excel before selecting it in AOF Desk. This avoids file-lock and stale-save problems.
5. Keep the original PDF and workbook in a safe location. AOF Desk does not need to upload either file.

## 4. Select the Excel workbook

1. Choose **Select Excel workbook**.
2. Select an `.xlsx` or `.xlsm` workbook.
3. AOF Desk creates a timestamped backup of the selected workbook.
4. It creates a separate working copy and uses that copy for all app-owned review work.
5. Check the workbook structure list. Existing form sheets are listed separately from helper sheets.

The original workbook is read-only to AOF Desk. The app-owned `AOF_Extraction` sheet is created in the working copy only. When Microsoft Excel is installed, AOF Desk uses Excel automation to create the working copy and review sheet without round-tripping the form through a third-party spreadsheet library. If Excel automation is unavailable, it asks before using compatibility mode; complex shapes, drawings, or ActiveX objects may not survive that fallback. Cancel if exact workbook fidelity is required.

### If the workbook has no Data sheet

AOF Desk creates a clearly marked blank Data sheet in the working copy. It does not guess the required field list from PDF_Extractor or from the form sheets.

Add the required English field labels immediately to the left of their destination value cells in the supported blocks:

- D label / E value
- G label / H value
- J label / K value

Save the working copy in Excel, return to AOF Desk, and run extraction again. Do not change the original source workbook if you want it to remain untouched.

### What other sheets do

- **Data:** required fields and destination cells; authoritative.
- **PDF_Extractor / Labels:** alternate printed PDF labels and value-type hints only.
- **Urdu_Map:** optional character normalization for custom embedded Urdu glyphs.
- **AOF_Extraction:** app-owned extraction review and correction sheet in the working copy.
- **Form sheets:** existing templates linked to Data; AOF Desk does not create replacement versions of these sheets.

If a sheet named `AOF_Extraction` already exists but has a different layout, AOF Desk refuses to overwrite it. Rename the unrelated sheet in the working copy, then select the source workbook again to create a clean app-owned review sheet.

## 5. Select the filled PDF

1. Choose **Choose filled PDF**.
2. Select the completed customer PDF.
3. AOF Desk reads embedded PDF text first.
4. Pages that are scanned, empty, or have broken embedded fonts are sent to bundled Tesseract OCR using English and Urdu models. AOF Desk processes at most two pages concurrently and reuses cached OCR for unchanged pages and selected regions.
5. Wait for extraction to finish. The summary shows the number of pages, matched fields, OCR pages, and any OCR warnings.

All PDF processing is local. OCR confidence is a review signal, not a guarantee that a value is correct.

### Undo and redo during review

The extraction review page includes **Undo** and **Redo** for candidate-value edits, PDF-label edits and Keep/Update/Clear decisions. The in-session history is limited to the most recent 250 changes and resets when a new extraction or customer session replaces the review. It does not modify the original PDF or source workbook. Use **Learning → History / Backups** to restore a previously saved working-copy version.

### Full local OCR toolset

On the first launch after this update, all bundled local engines are enabled by default: thorough Tesseract fallback, automatic Urdu-label verification for documents with detected Urdu label regions, Indra multilingual second opinions, and LynxTSR table-structure refinement. You can change each option in **Learning → OCR & Engines**; your choices are saved locally. The engines are selective rather than wastefully running on every page: thorough OCR and Indra run when confidence is weak, Urdu OCR is limited to label crops, and LynxTSR runs only when the native table grid looks weak. Every OCR/model result remains review-only and never approves a value automatically.

### Optional OCR and table engines

Open **Learning → OCR & Engines** to control the bundled local engines:

- **Thorough Tesseract fallback:** enables a slower 360-DPI retry with six language/layout passes when the first OCR pass is weak. Leave it off for routine digital PDFs; turn it on for difficult scans.
- **Indra second opinion:** runs the bundled multilingual model locally for weak-confidence Urdu-label retries and selected-area OCR. Its output is shown as a separate review-only result and never replaces the primary reading. The model is licensed for personal/research use under its modified OpenRAIL-M terms; keep use within the project's personal-use boundary.
- **LynxTSR table structure:** optionally asks the local model for cell geometry on weak native table grids. PyMuPDF text remains authoritative, and a model grid is accepted only when it preserves native text and improves pairing structure. It is experimental; leave it off unless testing on copies.
- Model folder overrides are optional. Leave them blank to use the packaged local model files. No model is downloaded and no customer document is sent online.
- Use **Refresh engine status** to check local executable, package and model-file availability. Apply settings before starting a new extraction; changing them does not rewrite existing files or approve any candidate.

The normal safe defaults keep Indra and LynxTSR disabled and use the fast Tesseract fallback. Every OCR-derived value still requires human review.

## 6. Choose the PDF label profile

The PDF label profile helps AOF Desk select form-specific aliases and learning rules. It does not select which Excel form sheets will be exported.

- **Auto-detect:** use when the PDF clearly identifies its form.
- **Specific profile:** choose the matching form if auto-detection is uncertain or if a reusable mapping is form-specific.
- Keep the same profile when rerunning extraction on the same form.

Output form selection is a separate step.

## 7. Review extracted fields

The review table lists the English Data field, candidate value, PDF page, source, OCR confidence, target cell, mapping status, editable PDF label, and decision.

Common statuses:

- **Review / Needs review:** a candidate was found; verify it against the PDF.
- **Not found:** no safe candidate was found. The field remains visible.
- **Ambiguous:** the same label may refer to more than one Data destination. Do not approve it until you resolve the correct occurrence.
- **Suspicious value:** OCR or embedded text contains characters that need correction.
- **Verified sheet correction:** a value was loaded from column J of AOF_Extraction; verify it again before Update.

For each row:

1. Compare the candidate with the PDF.
2. Correct the candidate value directly in the review table if required.
3. Choose **Update** only when the value and destination are correct.
4. Choose **Keep** to leave the working copy's existing Data value unchanged.
5. Choose **Clear** only when you intentionally want to empty that Data cell.

A blank or missing OCR result is never treated as Clear. Urdu-script values are not automatically written into the English Data sheet; enter the verified English value before choosing Update.

## 8. Recover a field with PDF region selection

Use this when automatic extraction misses a field or returns an unreadable value.

1. Click the missing or incorrect field row in the review table.
2. Choose **Select PDF area for selected field**.
3. If the field was not found, the selector opens on page 1. Otherwise it starts on the candidate's page.
4. Use the page selector to move between pages.
5. Adjust Zoom to make the label/value readable.
6. Drag a rectangle around the value. Select only the value where possible; avoid nearby fields.
7. Confirm the selection. Tesseract OCR processes only that region locally.
8. Check the recognized value and confidence in the review table.
9. Correct the value if needed, then choose Update only after verification.

If OCR returns no text, select a larger and clearer area, check the page orientation, or type the verified English value manually. If a cached result appears stale after replacing a PDF, close and reopen that PDF so the file-change check can invalidate the cache. A selection can be saved as a reusable region rule only after you approve it.

### How region learning is reused

A saved rule contains the form profile, field mapping, target cell, and normalized page-relative rectangle. It does not contain the customer's value, screenshot, or PDF text.

A later PDF must match the saved profile, page number, page dimensions, and expected label evidence before AOF Desk reuses the region. If the label is not present or the layout does not match, the rule is skipped; use manual selection again rather than trusting a stale coordinate.

## 9. Use the AOF_Extraction worksheet for manual corrections

1. Open the **working copy** in Excel, not the original source workbook.
2. Open the `AOF_Extraction` sheet.
3. Find the row for the required Data destination.
4. Enter a verified English value in column J, **Verified Correction**.
5. Save the workbook and close it in Excel.
6. Return to AOF Desk and choose **Load verified corrections from sheet**.
7. Confirm each loaded value in the review table.
8. Select Update for each value you want written to Data.

Corrections are associated with the destination cell and are preserved when extraction is rerun. They are not written to Data until you explicitly approve Update and save a new workbook.

## 10. Teach a reusable PDF label

1. Select the field row.
2. Edit the **PDF label** column if the printed wording is different from the Data label.
3. Choose **Approve label learning**.
4. Confirm the form profile, PDF label, Data field, destination cell, and temporary sample value.
5. Approve only if the mapping is correct.

The temporary sample is shown for confirmation but is not stored. The rule stores only the label-to-field mapping and scope. Rules are local and work offline.

For repeated labels that belong to different fields, AOF Desk never assigns the first and second appearance to different Data destinations just because they occur in that order. The matching rows are marked Ambiguous and Update is blocked. Select the exact value region for each destination, then approve the target-specific region rule if you want to reuse it on future matching forms. An occurrence number in the workbook is treated as an explicit operator-authored distinction; do not set occurrence numbers unless you have verified the PDF layout.

## 11. Save the reviewed Excel workbook

1. Finish reviewing every field.
2. Select Update, Keep, or Clear for each row.
3. Choose **Continue to approval** and inspect the proposed changes.
4. Save the reviewed workbook using a new filename.
5. Do not choose the original workbook or the AOF Desk working copy as the output path.

AOF Desk saves the final workbook from the isolated working copy. Existing formulas are retained and Excel recalculation is requested when the file is opened. AOF Desk does not calculate Excel formulas itself.

## 12. Select output form sheets and export

1. Open **Select forms**.
2. Tick only the form worksheets required for this customer. Use **Select all** or **Select none** when useful.
3. Choose **Find relevant fields**. AOF Desk scans formulas on the selected sheets for direct references to cells on the authoritative Data sheet.
4. Review the discovered field list and its Data destinations. The report also shows how many Data fields were found and any referenced cells that do not match a known Data field.
5. If no direct Data formulas are present, AOF Desk explains that the template may use named ranges, VBA, external links, or fixed values. It then displays the complete Data field list instead of assuming no fields are needed.
6. AOF Desk keeps all Data fields available during extraction and review, even when only a subset is directly referenced. This is deliberate: fields may be used indirectly by formulas/macros or be required for a selected workflow even when the dependency is not visible. The scan is a guide, not permission to silently discard fields.
7. Open **Preview, export and print**, review the selected sheets, and export them to one PDF or print them.

The Excel output workbook is edited through Microsoft Excel when available, preserving its native print settings and workbook objects. Compatibility mode uses openpyxl and may not preserve complex objects. **PDF export first uses Microsoft Excel's native print engine** (Excel must be installed on the Windows PC). It exports only the selected worksheets and respects their original print areas, page setup, page breaks, headers/footers and floating objects as Excel renders them. If native Excel automation is unavailable, AOF Desk asks before creating an explicitly labelled approximate PDF reconstructed from cells. Do not submit an approximate PDF as a pixel-perfect copy. The built-in preview is still an HTML-based visual guide, not an exact Excel rendering.

If PDF export fails after the Excel workbook is saved, keep the saved workbook and retry export from that workbook. Do not repeat extraction unnecessarily.

## 13. Backups and moving to another PC

- The original workbook receives a timestamped backup when selected.
- The working copy is separate from the original.
- The reviewed output is a new file.
- The Backups and recovery screen can create and restore workbook backups.
- Approved learning rules can be exported and imported separately. They contain mappings, not customer records.
- In a writable portable folder, learning rules are stored in `AOF-Desk-Data/Learning/label_rules.json` beside the executable. If the install folder is read-only (for example, under Program Files), they are stored under `%LOCALAPPDATA%/AOF Desk/Learning/label_rules.json` instead.
- To move rules to another PC, export the rules JSON, copy the complete portable app folder, then import the rules on the other PC. Do not move customer workbooks or PDFs as part of a learning backup.

## 14. Common errors and what to do

| Error code | Meaning | Recovery |
|---|---|---|
| AOF-FILE-001 | File or folder missing | Reconnect the USB drive or select the file again. |
| AOF-FILE-002 | File access denied | Close the workbook in Excel and choose a writable folder. |
| AOF-FILE-003 | Windows storage error | Check free disk space, drive connection, and folder permissions. |
| AOF-XLSX-001 | Excel workbook unreadable | Open it in Excel and Save As a fresh .xlsx/.xlsm copy. |
| AOF-OCR-001 | OCR runtime or language pack missing | Keep the complete portable folder together or re-extract the package. |
| AOF-OCR-002 | Selected PDF region unreadable | Select a larger, clearer area or correct the value manually. |
| AOF-DATA-001 | Data field schema not recognized | Check the Data label/value pairs in D/E, G/H, or J/K in the working copy. |
| AOF-REVIEW-001 | Extraction review sheet unavailable | Close Excel; rename an unrelated AOF_Extraction sheet in the working copy. |
| AOF-INPUT-001 | Invalid or incomplete input | Correct the field, target, file type, or review decision and retry. |
| AOF-GEN-001 | Unexpected error | Retry once, keep source files and backups safe, and note the error code and workflow step. |

If an error repeats, note the error code, the action you were performing, and whether the workbook was open in Excel. Do not send customer PDFs or workbooks as diagnostics.

## 15. Privacy and limitations

- AOF Desk does not send customer data to a cloud OCR or AI service.
- Learning rules do not store customer values, extracted PDF text, or screenshots.
- Do not place customer documents in the app folder or the learning-rules backup.
- Urdu Nastaliq, faint scans, handwritten text, stamps, and unusual banking symbols may be misread. Always compare the candidate with the PDF.
- The built-in PDF renderer is not guaranteed to reproduce complex Excel templates pixel-for-pixel.
- Beginner/Advanced navigation, the interactive guided tour, searchable offline help, synthetic sample practice, and redacted technical diagnostics are included. Diagnostics never inspect customer files or include customer values.


## 16. Workflow progress and step navigation

- The status panel at the top of the app explains the current step and links directly to the offline Help Centre.
- Use **Back** and **Continue** at the bottom of the workspace to move through the visible steps. Beginner mode keeps the core workflow simple; Advanced mode reveals label learning and backup tools.
- During scanned-PDF processing, the progress percentage advances as each OCR page completes. The message identifies the page and whether it was read or needs manual review.
- Some Excel operations do not expose reliable progress measurements. During those operations AOF Desk shows an indeterminate working indicator instead of inventing a percentage.
- A completed extraction with no matched fields is shown as **Needs attention**, not success. Follow the suggested checks, correct the Data labels or use manual PDF-area reading, then retry.
- When an operation fails, read the error code and **What to try next** guidance. Keep the source workbook unchanged and retry only after addressing the stated cause.
- A completed progress bar means the processing step finished; it does not mean extracted customer values are verified. Always compare candidate values with the PDF and approve each Update or Clear decision yourself.


## New customer, joint/minor accounts, and batch processing

### Start a new customer
1. Return to the Import page and select **New customer · clear previous customer data**.
2. Confirm the reset. AOF Desk creates a fresh copy from the original selected workbook.
3. Only the Data destination value cells are cleared. Labels, formulas, form sheets and the original workbook remain unchanged.
4. Select the next customer's PDF and extract it. Do not reuse a previous customer's review values.

### Joint and minor accounts
- The Data sheet must contain separate destination cells and clear field labels for each applicant (for example, Applicant 1 CNIC and Joint Applicant 2 CNIC).
- Joint account mode requires both a primary applicant and at least one separately identified joint applicant.
- Minor account mode requires the minor applicant's own identity fields and guardian/parent fields.
- If these fields are missing or ambiguous, AOF Desk blocks saving rather than guessing which applicant a value belongs to. Add or correct the Data labels and destinations in the template first.

### Batch PDFs
1. Choose **Choose multiple customer PDFs** and select the PDFs to process.
2. Select the original Excel template if it has not already been selected.
3. Review and save the first customer's values as a separate workbook.
4. Confirm **Continue batch** to create a clean working copy for the next PDF. Each customer is reviewed and saved separately; the app does not bulk-approve OCR values.
5. The suggested output filename includes the PDF filename to help prevent accidental overwrites.


After a successful reviewed-workbook save, AOF Desk removes the transient working copy because the approved output has been saved separately. The original template is backed up in the AOF-Desk Backups folder. If you start a new customer before saving, the confirmation explicitly warns that the current review session will be discarded.
