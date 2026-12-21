# LynxTSR adoption gate (AOF Desk)

Status: **Windows packaging provisions the CPU runtime and SHA-256-verified FP32 weights; production extraction keeps LynxTSR disabled by default until the acceptance gate passes.**

## Selected interface

Use the official `lynxtsr` package's structure-only API, not `WholeTableReader`. AOF Desk exposes this through `aofdesk.services.lynxtsr_runtime.recognize_table_grid`:

```python
from lynxtsr import TableReader

reader = TableReader(weights=local_weights_dir, device="cpu", build="fp32")
structure = reader.read(table_image)
assigned = structure.assign(native_words)
html = structure.to_html(assigned)
```

The PDF's PyMuPDF text layer remains authoritative. Render/crop each detected table upright, pass only the crop to LynxTSR, and supply PyMuPDF words transformed into that crop's pixel coordinate system. LynxTSR must not OCR, rewrite, normalize, or replace native text. Map the returned cell/grid geometry back to PDF points before the existing AOF row-pairing stage consumes it.

## Dependency and offline policy

- Upstream package: `lynxtsr==0.2.0`; package metadata declares Apache-2.0 and Python 3.10+.
- PyPI wheel SHA-256 recorded at review: `2d92dcfa9a426c1c5005f3c5c96de01ef922f716515a21c9e89831dfd930145b`.
- The package's model weights are fetched on first use unless supplied locally. AOF Desk must never download weights at runtime. Integration must require a pre-provisioned local weight directory (upstream documents `LYNXTSR_WEIGHTS`) and fail closed to existing PyMuPDF methods if the directory, expected files, or hashes are missing.
- The Windows build installs the pinned CPU runtime, copies the two FP32 ONNX weights and retains the wheel LICENSE/NOTICE in the internal models folder; the build verifies both upstream SHA-256 hashes and the offline manifest verifies every payload file again at startup. The TableReader is cached across table crops. No runtime download or environment-variable setup is required.
- Keep LynxTSR optional and disabled by default. No cloud processing or customer data upload.

## AOF-specific limitations

- LynxTSR expects one upright table per image. The extractor crops each detected table separately. Rotated pages deliberately fall back to the established extractor rather than being passed to LynxTSR.
- Upstream reports weaker table-structure performance for Urdu than for the other tested scripts (74.36 on its reported Urdu evaluation). AOF bilingual tables therefore require the existing native-text/geometry fallbacks and manual review; a structurally plausible grid is not proof of correct Urdu label association.
- Upstream documents occasional column-line placement errors that can put words in a neighbouring cell. Preserve word boxes and mark low-confidence/ambiguous assignments for review.
- Do not use LynxOCR or any OCR output from the table engine. OCR remains a separate, selective stage.

## Required adapter contract

The runtime bridge and adapter provide a replaceable table-grid provider with:
1. Input: upright crop image, crop-to-PDF transform, and native PyMuPDF words with PDF-point boxes.
2. Output: cell rectangles, row/column indices, merged-cell spans, assigned native words, and engine/version/hash provenance.
3. Validation: all output boxes finite and inside the crop; no empty/inverted cells; stable reading order; words assigned at most once unless a merged cell explicitly spans them; all coordinates reversible to PDF points.
4. Fallback: LynxTSR is disabled by default. Set `AOF_LYNXTSR_ENABLED=1` to explicitly opt in after reviewing the acceptance gate, or `AOF_LYNXTSR_WEIGHTS` to use a local override. Rotated pages, malformed crops, missing packages/weights, or empty word assignments return to `page.find_tables()`, then `_geometry_table_rows()`, then native inline blocks.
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

The runtime bridge is wired into the production extraction path behind an explicit environment opt-in and is covered by mocked integration tests. It has not yet been exercised with real model weights on Windows or benchmarked on held-out AOF forms; no accuracy improvement is claimed. It therefore remains disabled by default until real AOF benchmark results pass the five-axis acceptance gate.
