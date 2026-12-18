# AOF Desk architecture

AOF Desk is a local Windows desktop application. The Data worksheet is the authoritative extraction schema and destination map. PDF labels are matched to Data fields by normalized English aliases, configured label hints, and operator-approved learning rules; the application does not guess a field based on row order.

## NBP digital PDF extraction

For the known four-page NBP account-opening layout, PyMuPDF reads exact English text and table geometry. Raw character boxes split Latin and Urdu Unicode scripts within a cell, including concatenated bilingual labels. Only the Urdu character bounding box is rendered at 300 DPI and sent to bundled Tesseract with Urdu language data. Values remain native text. AcroForm widgets are read directly. The known declaration page is excluded and page 4 remains eligible for specimen-signature fields. Empty value cells and page provenance are retained.

This is a layout-specific path. The four synthetic fixtures exercise the four row patterns, but real NBP pairing accuracy, page exclusions, and Urdu OCR quality require the actual current four-page form and an operator-labelled validation set. No 95% real-form accuracy claim is made from synthetic tests.

## Worker and progress model

Worker runs a callable on QThreadPool and communicates only through Qt signals. A thread-safe CancelToken is checked between safe work units. ProgressController coalesces progress events at 20 Hz and estimates ETA with an exponential moving average. UI slots receive immutable ProgressEvent objects. The NBP PDF parsing, table pairing, Urdu crop OCR, and schema mapping run on the worker thread; only reviewed candidates are installed in the UI. No QApplication.processEvents() calls are used.

Reviewed workbook saves also run on this worker abstraction. Native Excel COM is initialized and uninitialized inside the worker thread; if Excel automation is unavailable, the worker returns a typed fallback request and the UI asks for explicit operator confirmation before starting a separate compatibility save. In-flight COM saves are intentionally not cancellable. The app-owned working copy is deleted only after the save worker reports success. Some legacy extraction, workbook preview rendering, and export paths may still perform synchronous work; do not assume every button action is non-blocking.

## Data safety

The original workbook is never written. AOF Desk creates an isolated working copy and writes only operator-approved Update/Clear decisions to a separate output. Low-confidence or ambiguous candidates remain review-gated. Diagnostics must remain redacted and must never contain customer field values, CNICs, account numbers, or document text.
