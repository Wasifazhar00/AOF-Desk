# PDF extraction benchmark and OCR calibration data

## Held-out extraction benchmark

The benchmark harness is `scripts/benchmark_pdf.py`. It compares extraction output
with operator-verified held-out ground truth and reports:

- Label and value exact-match rates.
- Empty-value correctness (an intentionally blank field stays blank).
- Populated-field exact-match rate.
- Optional section, holder, and source-coordinate axes when ground truth includes those values.
- A stage-provenance ledger showing recorded evidence for native text, Indra layout/OCR, LynxTSR grid, pairing, and Tesseract second opinion.

The five-axis report distinguishes unavailable metadata from incorrect and correct results. The current legacy extractor now records per-field provenance for PyMuPDF native text, table detection (PyMuPDF find_tables, geometry fallback, or inline blocks), AOF row pairing, and Tesseract OCR. AOF structure analysis attaches section and holder context to matched fields. Indra and LynxTSR provenance counts are populated only when their optional second-opinion engines are explicitly run; integration alone is not benchmark evidence. Coordinate accuracy is scored only when both source label and source value boxes are present.

For coordinate scoring, include both source_label_bbox and source_value_bbox in each expected field. Coordinates are compared in PDF points with a default tolerance of 3 points; override per field with bbox_tolerance_points. Candidates must expose both bbox fields. Stage-ledger counts are provenance coverage, not causal proof. The `legacy_or_unattributed` bucket intentionally captures current Tesseract Urdu OCR and any candidates without complete new-engine provenance. For causal attribution, compare paired baseline/new runs on the exact same held-out forms and inspect per-field regressions by stage.

Use at least **5 independent held-out forms and 100 expected fields** before treating
the report as a meaningful published benchmark. Smaller runs are explicitly marked
`provisional`; they are useful for debugging, not for making a 99% claim. Keep the
held-out forms separate from all tuning/training forms.

## Urdu OCR confidence calibration

The calibrator is `scripts/calibrate.py`. It requires at least 50 operator-labelled
OCR samples, at least five correct and five incorrect labels, and coverage across
three confidence bands. Sparse bins are merged before isotonic fitting to avoid
one-example bins. The input is only confidence and correctness; never include OCR
text or customer data.

Create a private JSON file like:

```json
[
  {"confidence": 92.4, "correct": true},
  {"confidence": 68.1, "correct": false}
]
```

Each row must be manually verified against the original form. Run:

```powershell
python scripts/calibrate.py "C:\private\urdu-ocr-labels.json" --output "AOF-Desk-Data\Learning\ocr_calibration.json"
```

The app automatically reads this file from `AOF-Desk-Data/Learning/ocr_calibration.json`
at startup, overriding the bundled uncalibrated default. No rebuild or copy into the
program folder is required. Restart AOF Desk after replacing the file. Until genuine
labels are supplied and this local file exists, the application correctly reports
confidence as uncalibrated.

## Privacy

Keep real PDFs, ground-truth JSON and calibration samples in a local private folder.
Do not commit them. Benchmark reports contain aggregate counts and rates only, not
field values, customer names, account numbers, CNICs or source text.

Copy `pdf_ground_truth.example.json` to a private location, replace the placeholders
with manually verified labels, pages and values, and run:

```powershell
python scripts/benchmark_pdf.py --workbook "C:\path\to\AOF_Auto_Latest_v13.xlsx" --ground-truth "C:\private\pdf-ground-truth.json" --output "C:\private\pdf-benchmark-report.json"
```
