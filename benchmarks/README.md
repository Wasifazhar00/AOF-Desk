# NBP benchmark data

The benchmark harness is `scripts/benchmark_nbp.py`. It compares extraction output
with operator-verified held-out ground truth and reports:

- Label-to-value pairing accuracy (expected label and page were correctly paired).
- Field-level exact-match rate.
- Empty-value correctness (a field intentionally left blank stays blank).
- Populated-field exact-match rate.

## Privacy

Keep real PDFs and ground-truth JSON in a local private folder. Do not commit them.
The benchmark report contains aggregate counts and rates only, not field values,
customer names, account numbers, CNICs, or source text.

Copy `nbp_ground_truth.example.json` to a private location, replace the placeholders
with manually verified labels, pages and values, and run:

```powershell
python scripts/benchmark_nbp.py --workbook "C:\path\to\AOF_Auto_Latest_v13.xlsx" --ground-truth "C:\private\nbp-ground-truth.json" --output "C:\private\nbp-benchmark-report.json"
```

Use separate held-out forms that were not used to tune labels, thresholds or OCR
rules. A single PDF is a smoke test, not a defensible accuracy benchmark.
