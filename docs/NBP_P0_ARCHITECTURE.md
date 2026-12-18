# NBP P0 extraction architecture

The NBP extraction path is deliberately separate from the legacy line-based OCR
fallback while the synthetic fixtures and actual bank PDF are being validated.

1. PyMuPDF owns the PDF text/table layer. English label/value text is read from
   native text and table cells.
2. Urdu script is split by Unicode range where the ToUnicode map is valid.
   For the supplied NBP PDF's broken ToUnicode runs, rawdict font-run boundaries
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

Known limitation: table detection quality depends on PyMuPDF's table finder and
the exact PDF layout. The actual four-page NBP AOF is required to tune table
boundaries, declaration exclusion and pairing confidence before claiming the
acceptance percentages.
