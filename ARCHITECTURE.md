## Worker and progress model

Worker runs a callable on QThreadPool and communicates only through Qt signals. A thread-safe CancelToken is checked between safe work units. ProgressController coalesces progress events at 20 Hz and estimates ETA with an exponential moving average. UI slots receive immutable ProgressEvent objects. The PDF PDF parsing, table pairing, Urdu crop OCR, and schema mapping run on the worker thread; only reviewed candidates are installed in the UI. No QApplication.processEvents() calls are used.

Reviewed workbook saves run on this worker abstraction. Native Excel COM is initialized and uninitialized inside the worker thread; if Excel automation is unavailable, the worker returns a typed fallback request and the UI asks for explicit operator confirmation before starting a separate compatibility save. In-flight COM saves are intentionally not cancellable. The app-owned working copy is deleted only after the save worker reports success.

Workbook preview HTML generation, native Excel PDF export, and the data preparation for approximate PDF export and direct printing also run in the worker pool. PDF fingerprinting for repeated Urdu label crops is cached against the resolved path, file size, and modification time so a multi-label PDF is not re-hashed for every crop. Excel COM is owned by the PDF export worker; the Qt document/printer objects and interactive print dialog remain on the UI thread. Native Excel PDF export is preferred because it preserves the workbook's actual print settings. Approximate output is clearly labelled and must be checked against Excel. Legacy fallback extraction and some file-management actions still contain synchronous work and remain candidates for later responsiveness profiling.

## Data safety

The original workbook is never written. AOF Desk creates an isolated working copy and writes only operator-approved Update/Clear decisions to a separate output. Low-confidence or ambiguous candidates remain review-gated. CNIC, PDF account number, Pakistan IBAN mod-97, mobile, amount, name, date, and related DOB/age/CNIC issue/expiry checks run before approved updates are saved. Cross-field checks apply when the related values are approved together. Diagnostics must remain redacted and must never contain customer field values, CNICs, account numbers, or document text.


Urdu OCR uses independent Tesseract PSM 7 and PSM 6 layout passes, with PSM 13 as a recovery pass when both primary passes are weak. Differing recognized Urdu strings are carried into the review row, shown as alternatives, and block Update until the operator manually verifies the associated value. The review queue prioritizes conflicting and lowest-confidence candidates.
