# OCR engine evaluation

AOF Desk currently bundles Tesseract with English and Urdu language data as its
small, CPU-only offline baseline. Native PDF text extraction remains the first
choice because it avoids OCR errors on digitally generated PDFs.

Potential optional engines reviewed:
- PaddleOCR: Apache-2.0 toolkit with text detection, recognition, and document
  structure features. It may improve difficult layouts, but its runtime and model
  downloads make a self-contained Windows build substantially larger.
- RapidOCR: Apache-2.0 ONNX-based option suitable for a lighter CPU fallback.
  Model/language support must be validated for Urdu before it is selected.
- EasyOCR: Apache-2.0, broad language coverage, but PyTorch packaging can make
  the Windows distribution large.
- docTR: Apache-2.0 document OCR with detection and recognition; heavier runtime.

The initial production strategy is therefore native PDF text -> bundled Tesseract
(eng+urd) with page rendering and preprocessing -> manual correction. The provider
interface can add an optional engine after a repeatable Urdu/English benchmark on
representative local forms. No external OCR service is called; banking documents
stay on the user's computer.

References:
- https://github.com/tesseract-ocr/tesseract
- https://github.com/PaddlePaddle/PaddleOCR
- https://github.com/RapidAI/RapidOCR
- https://github.com/JaidedAI/EasyOCR
- https://github.com/mindee/doctr

OCR comparisons are workload-dependent. Published aggregate benchmarks are not a
substitute for testing the user's exact Urdu font encodings, scans, and form layouts.
