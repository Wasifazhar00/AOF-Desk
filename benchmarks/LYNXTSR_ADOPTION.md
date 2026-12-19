# LynxTSR adoption gate (AOF Desk)

Status: **research complete; integration remains opt-in and is not yet enabled**.

## Selected interface

Use the official `lynxtsr` package's structure-only API, not `WholeTableReader`:

```python
from lynxtsr import TableReader

reader = TableReader()
structure = reader.read(table_image)
assigned = structure.assign(native_words)
html = structure.to_html(assigned)
```

The PDF's PyMuPDF text layer remains authoritative. Render/crop each detected table upright, pass only the crop to LynxTSR, and supply PyMuPDF words transformed into that crop's pixel coordinate system. LynxTSR must not OCR, rewrite, normalize, or replace native text. Map the returned cell/grid geometry back to PDF points before the existing AOF row-pairing stage consumes it.

## Dependency and offline policy

- Upstream package: `lynxtsr==0.2.0`; package metadata declares Apache-2.0 and Python 3.10+.
- PyPI wheel SHA-256 recorded at review: `2d92dcfa9a426c1c5005f3c5c96de01ef922f716515a21c9e89831dfd930145b`.
- The package's model weights are fetched on first use unless supplied locally. AOF Desk must never download weights at runtime. Integration must require a pre-provisioned local weight directory (upstream documents `LYNXTSR_WEIGHTS`) and fail closed to existing PyMuPDF methods if the directory, expected files, or hashes are missing.
- Do not add the package or weights to the default installer until model licensing, package/wheel hashes, Windows Python 3.11 compatibility, disk footprint, and offline startup are verified in CI.
- Keep LynxTSR optional and disabled by default. No cloud processing or customer data upload.

## AOF-specific limitations

- LynxTSR expects one upright table per image. The adapter must crop tables separately and normalize rotation before inference.
- Upstream reports weaker table-structure performance for Urdu than for the other tested scripts (74.36 on its reported Urdu evaluation). AOF bilingual tables therefore require the existing native-text/geometry fallbacks and manual review; a structurally plausible grid is not proof of correct Urdu label association.
- Upstream documents occasional column-line placement errors that can put words in a neighbouring cell. Preserve word boxes and mark low-confidence/ambiguous assignments for review.
- Do not use LynxOCR or any OCR output from the table engine. OCR remains a separate, selective stage.

## Required adapter contract

The adapter must be a pure, replaceable table-grid provider with:
1. Input: upright crop image, crop-to-PDF transform, and native PyMuPDF words with PDF-point boxes.
2. Output: cell rectangles, row/column boundaries, merged-cell spans, assigned native words, and engine/version/hash provenance.
3. Validation: all output boxes finite and inside the crop; no empty/inverted cells; stable reading order; words assigned at most once unless a merged cell explicitly spans them; all coordinates reversible to PDF points.
4. Fallback: on missing weights, import/runtime/model errors, malformed geometry, or timeout, use `page.find_tables()`, then `_geometry_table_rows()`, then native inline blocks. Record the fallback reason without losing fields.
5. AOF pairing: pass normalized cell rows to the existing `pair_table_row` logic so Patterns A-F, Urdu-only alias subrows, and current safety checks remain in force.

## Acceptance gate before defaulting

- Add synthetic tests for two-pair rows, 2-cell label/value rows, full-width headers, merged cells, blank value cells, Urdu-only alias rows, skew/rotation, and word-to-cell edge cases.
- Run the same held-out AOF set through the legacy baseline and LynxTSR adapter. Compare label, value, section, holder, and source-coordinate axes, including unavailable metadata and per-field regressions.
- Do not switch the default unless all five axes improve or remain non-regressed under a pre-agreed tolerance, no critical field regressions occur, and offline Windows CI passes.
- Publish aggregate counts/rates only. Keep source PDFs, workbook data, expected values, and detailed per-field diffs local.

## Evidence reviewed

- Upstream README: https://github.com/torvexlabs/lynxtsr
- PyPI release metadata: https://pypi.org/project/lynxtsr/
- Upstream documents the `TableReader` structure-only workflow, local weight configuration, Apache-2.0 license, one-upright-table input, and known Urdu/column-placement limitations.

This document records a candidate integration boundary; it does not claim that LynxTSR has been integrated, benchmarked on AOF forms, or shown to improve AOF extraction.
