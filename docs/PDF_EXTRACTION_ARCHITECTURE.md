# PDF P0 extraction architecture

The PDF extraction path is deliberately separate from the legacy line-based OCR
fallback while the synthetic fixtures and actual bank PDF are being validated.

1. PyMuPDF owns the PDF text/table layer. English label/value text is read from
   native text and table cells.
2. Urdu script is split by Unicode range where the ToUnicode map is valid.
   For the supplied PDF PDF's broken ToUnicode runs, rawdict font-run boundaries
   provide a fallback: the separate Arial non-ASCII label run is isolated from
   the Helvetica English run. Character-level boxes identify the Urdu-only crop;
   the OCR callback receives only that crop.
3. Four-column rows pair 0→1 and 2→3; two-cell rows pair label→value; inline
   English: value (Urdu) rows are parsed with the dedicated Pattern C expression.
4. AcroForm widgets are read directly from PyMuPDF.
5. Every emitted field carries page, row bounding box and independent source
   provenance. Empty values are retained.

The current four-page Library sample was inspected locally: pages 1, 2, and 4
contain native text/table structures; page 3 is declaration prose and is skipped.
The inspection confirmed that the Urdu ToUnicode mapping is not reliable, so
font-run isolation is necessary for this particular PDF. This is a structural
inspection, not a field-accuracy certification.

The review workflow validates common Pakistani banking identifiers and values
before any Update decision is written. Pakistan IBAN uses the mod-97 checksum;
DOB/age and CNIC issue/expiry relationships are cross-checked when the operator
approves those related fields together. A validation warning blocks the save
until the operator corrects the candidate values.

Known limitation: table detection quality depends on PyMuPDF's table finder and
the exact PDF layout. The four synthetic fixtures exercise the four row patterns,
but the actual PDF PDF still needs an independently labelled gold set to measure
character-level Urdu accuracy and pairing precision/recall. No 95% real-form
accuracy claim is made from synthetic tests or OCR non-empty output coverage.


Urdu label crops are processed by independent PSM 7 and PSM 6 passes; PSM 13 is a recovery mode when both primary passes are weak. Different readings are surfaced as alternates in the review table and require manual verification before Update. The bundled `tessdata_best` LSTM model uses OEM 1; legacy OEM 0 is not enabled because that model family does not provide the legacy engine.


## Coordinated multi-engine evidence policy

The normal extraction path uses the available local engines as a coordinated
cascade rather than requiring the operator to select them:

1. Native PyMuPDF text, character boxes, AcroForm widgets and table geometry
   remain the first source of truth for source text and coordinates.
2. PyMuPDF table detection is compared with LynxTSR on every detected table.
   LynxTSR is accepted only when at least 98% of native text tokens are retained
   and its row-pairing structure score is better. Inline label/value rows are
   never replaced by a table-grid prediction.
3. Urdu OCR checks every usable Urdu label crop. Readable native Urdu remains
   primary; OCR fills missing/garbled script and adds an alternate plus a review
   warning when the readings disagree. Crop results are cached for the session.
4. Scanned pages receive a temporary searchable layer. Difficult full-page OCR
   automatically runs the thorough Tesseract language/segmentation fallback
   matrix; weak or disagreeing Tesseract results trigger the local Indra
   multilingual second opinion. Neither OCR engine silently overwrites another.
5. Independent schema-guided native-text recovery runs after table pairing.
   If it finds a different value for the same label/page/region, both readings
   are retained and the Data candidate is left blank until the operator resolves
   the evidence conflict.
6. Data destinations define the fields to produce. PDF_Extractor, Labels,
   Urdu_Map and approved learning rules add aliases or type hints only.

The user-facing workflow is therefore automatic and thorough by default. The
environment switches for disabling a model or selecting the fast OCR mode are
emergency troubleshooting overrides, not normal workflow choices. Missing
model files or runtime errors fall back to native text and preserve diagnostics;
they never trigger network downloads or prevent a native-text extraction.
