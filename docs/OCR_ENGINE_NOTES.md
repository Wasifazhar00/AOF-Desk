# OCR engine evaluation and selected offline stack

## Selected core OCR: Tesseract 5 + official Urdu/English traineddata

- Bundle Tesseract with `eng` and `urd` language models. Use the `tessdata_best` LSTM models for the default accuracy-first profile; retain a smaller `tessdata_fast` profile only if real AOF form benchmarks show an acceptable accuracy trade-off.
- Keep native PDF text extraction first. OCR only scanned pages, broken embedded-font pages, or operator-selected page regions. Preserve both native and OCR evidence rather than replacing one with the other.
- Run OCR on selected crops as well as full pages. Use preprocessing variants and confidence only as review signals; confidence is not a guarantee of correctness.
- Urdu Nastaliq and degraded scans remain difficult. AOF Desk must expose manual selection/correction and must never silently commit uncertain OCR output.

## Open-source projects reviewed

- Tesseract OCR: https://github.com/tesseract-ocr/tesseract — Apache-2.0 engine, CPU-friendly, deployable offline. Official language repositories include `tessdata_best` and `tessdata`; `urd.traineddata` is available. `tessdata_best` is the accuracy-first LSTM model collection.
- PyMuPDF: https://github.com/pymupdf/PyMuPDF — native PDF text, page rendering, word boxes, crop/clip support, and OCR integration. Its published ExtractBench comparison reports RapidOCR ahead overall, but this is not an Urdu-specific banking-form benchmark.
- RapidOCR: https://github.com/RapidAI/RapidOCR — Apache-2.0 and ONNX-based, fast CPU/offline deployment; its default documented models focus on Chinese and English. Urdu support must be verified before it can replace Tesseract for Urdu.
- EasyOCR: https://github.com/JaidedAI/EasyOCR — Apache-2.0 and Urdu is listed among supported languages; CPU mode exists, but PyTorch/model packaging is comparatively heavy for a lightweight USB distribution.
- UrduLens: https://github.com/abdullahbinmasood702/urdulens — useful public Urdu OCR benchmark project. Its published comparison reports better character error rate for EasyOCR than Tesseract on its synthetic 350-line test set, while also documenting weak results for Nastaliq and degraded scans. These synthetic results are a warning, not proof of performance on AOF PDFs.
- OCRmyPDF: https://github.com/ocrmypdf/OCRmyPDF — useful open-source OCR/PDF text-layer workflow, but it adds packaging components that are not needed for AOF Desk's interactive field-level extraction.

## Coordinated execution and operator controls

The default workflow prefers native PDF text and coordinates, then uses bundled Tesseract for scanned pages and selected regions. The fast fallback path is the default. In **Learning → OCR & Engines**, operators can explicitly enable:

- Thorough Tesseract fallback (360 DPI and a six-pass English/Urdu fallback matrix) for weak scans.
- Indra multilingual second opinion when primary OCR confidence is weak. Indra remains separate review evidence and never replaces Tesseract/native text.
- LynxTSR table-structure refinement for weak native table grids only. Strong native grids are skipped; candidate grids must preserve native text and improve pairable structure before use.

All three options are local and off by default where they add significant runtime or experimental behavior. Urdu label-crop OCR is a separate explicit **Retry with Urdu OCR (slower)** action. The operator can also select a PDF area and correct a value manually. No OCR result is auto-approved.

## Why EasyOCR and RapidOCR are not in the core bundle

EasyOCR has Urdu language support but adds PyTorch and model-weight overhead that conflicts with the lightweight portable requirement. RapidOCR is attractive for speed and CPU deployment, but Urdu recognition support is not established by its default model documentation. Neither should be bundled as a required engine until it passes a representative Urdu/English AOF benchmark and its full offline model/runtime size is measured.

## Current implementation direction

Native PDF text and coordinates -> PyMuPDF table extraction -> optional LynxTSR structure refinement on weak grids -> optional Urdu label-crop verification -> fast or operator-enabled thorough Tesseract fallback -> optional Indra second opinion on weak OCR -> schema-guided recovery -> conflict-aware human review and explicit approval. Keep OCR assets local; no external OCR endpoint, cloud processing, AI mode, or update checker.

## Required validation before release

Benchmark clean digital PDFs, scanned PDFs, low-resolution scans, Urdu Naskh, Urdu Nastaliq, mixed Urdu/English pages, handwritten entries, numerals, punctuation, and common banking symbols. Measure field-level exact match and false assignment rates, not only character accuracy. Keep difficult samples synthetic or redacted; never commit customer records to the repository.


## Bundled document AI engines

- **LynxTSR 0.2.0 (CPU/FP32):** included in the Windows package with the two
  structure weights. It predicts rows, columns and merged cells only; PyMuPDF
  native words remain the source of text. Rotated pages or any model/geometry
  failure fall back to the existing extractor.
- **Indra OCR 1.3.1 multilingual default v1.2.0:** included for local,
  multilingual second-opinion OCR, including Urdu, handwriting, orientation,
  layout and tables. Math models are excluded. The weights use the modified
  OpenRAIL-M model licence and this AOF Desk project is for the owner's
  personal use only. The complete licence is bundled beside the weights.
  Indra never replaces Tesseract/native PDF text or writes values to the Data
  worksheet automatically; candidates require operator review.
- Tesseract remains the bundled Urdu/English fallback. The Learning → OCR & Engines
  tab exposes persistent controls for thorough OCR, Indra, LynxTSR and local model
  folder overrides. Redacted diagnostics report installed versions, model-file
  presence, whether each runtime has loaded, and successful use counts. Runtime
  model loading is local-only; no first-run model download occurs.
