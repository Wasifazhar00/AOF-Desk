# Offline assets and integrity

AOF Desk performs no network access, telemetry, model download, or cloud request at runtime. OCR models and supporting assets are copied into the Windows distribution during packaging.

## Required payload

- Tesseract executable and its required DLLs.
- tessdata/eng.traineddata and tessdata/urd.traineddata.
- assets/urdu_wordlist.txt.
- assets/urdu_confusion_matrix.json.
- assets/ocr_calibration.json.
- Synthetic PDF layout fixtures are generated into temporary test folders at runtime.

scripts/build_windows.ps1 stops if any required asset is missing. After the Tesseract files and PyInstaller assets are in place, scripts/write_asset_manifest.py writes asset_manifest.json under the PyInstaller _internal directory. It records SHA-256 and size for every file in the assets tree and the bundled Tesseract tree. The frozen application checks the manifest before showing the main window and fails closed if a file is missing or changed.

The manifest is generated from the exact bytes copied into the release bundle, including the LynxTSR and Indra multilingual model folders, the complete Indra OpenRAIL-M licence, and the AOF Desk personal-use notice. Redacted diagnostics report whether each runtime is loaded and how many successful calls it has made during the current session. Do not hand-edit it. Rebuild after replacing a model, wordlist, confusion matrix, calibration file, or fixture.

## Calibration

The committed calibration file is explicitly marked uncalibrated because no operator-labelled real PDF sample set has yet been approved. It must not be presented as measured accuracy. To calibrate, create a local JSON array with at least 20 records of {"confidence": 0..100, "correct": true|false} and run:

    python scripts/calibrate.py samples.json --output assets/ocr_calibration.json

The script uses pool-adjacent-violators isotonic regression and has no runtime ML dependency. Keep labelled data local; do not commit customer PII. Review and approve calibration changes before distributing them.

## Offline verification

The runtime has no code path to retrieve missing assets. A static AST regression test scans every application Python module and rejects imports of requests, urllib, httpx, socket, huggingface_hub or pip, as well as torch.hub and runtime pip-install strings. A failed startup hash check requires the operator to re-extract a trusted package. The build may retrieve pinned upstream build inputs on the build machine; those are not downloaded by the installed application.
