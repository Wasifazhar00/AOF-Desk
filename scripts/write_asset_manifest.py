"""Write SHA-256 manifest for the complete offline distribution payload."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def build_manifest(bundle_root: Path) -> dict:
    required_assets = [
        "urdu_wordlist.txt", "urdu_confusion_matrix.json", "ocr_calibration.json",
        "nbp_aof_fixtures/nbp_pattern_A.pdf",
        "nbp_aof_fixtures/nbp_pattern_B.pdf",
        "nbp_aof_fixtures/nbp_pattern_C.pdf",
        "nbp_aof_fixtures/nbp_pattern_D.pdf",
    ]
    for relative in required_assets:
        if not (bundle_root / "assets" / relative).is_file():
            raise FileNotFoundError(f"Required offline asset missing: assets/{relative}")
    model_files = [
        "models/lynxtsr/eyes_splitter.onnx",
        "models/lynxtsr/head.onnx",
        "models/lynxtsr/LICENSE",
        "models/lynxtsr/NOTICE",
        "models/indra_tiny/det.onnx",
        "models/indra_tiny/rec.onnx",
        "models/indra_tiny/order.onnx",
        "models/indra_tiny/orient.onnx",
        "models/indra_tiny/tsr_rel.onnx",
        "models/indra_tiny/tsr_split.onnx",
        "models/indra_tiny/meta.json",
        "models/indra_tiny/table_verify.json",
        "models/indra_tiny/LICENSE",
    ]
    for relative in model_files:
        if not (bundle_root / relative).is_file():
            raise FileNotFoundError(f"Required offline AI model missing: {relative}")
    files = []
    roots = [
        (bundle_root / "assets", Path("assets")),
        (bundle_root / "models", Path("models")),
        (bundle_root.parent / "tesseract", Path("../tesseract")),
    ]
    for source_root, relative_root in roots:
        if not source_root.is_dir():
            raise FileNotFoundError(f"Required bundle directory missing: {source_root}")
        for path in sorted(item for item in source_root.rglob("*") if item.is_file()):
            relative = relative_root / path.relative_to(source_root)
            files.append({
                "path": relative.as_posix(),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "size": path.stat().st_size,
            })
    if not any(item["path"].endswith("urd.traineddata") for item in files):
        raise FileNotFoundError("Bundled urd.traineddata is missing.")
    if not any(item["path"].endswith("eng.traineddata") for item in files):
        raise FileNotFoundError("Bundled eng.traineddata is missing.")
    return {"schema_version": 1, "algorithm": "sha256", "files": files}


def write_manifest(bundle_root: Path) -> Path:
    """Create a valid UTF-8 JSON manifest after verifying every required asset."""
    root = bundle_root.resolve()
    manifest = build_manifest(root)
    output = root / "asset_manifest.json"
    output.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle-root", type=Path, required=True,
                        help="PyInstaller _internal directory")
    args = parser.parse_args()
    output = write_manifest(args.bundle_root)
    print(f"Verified manifest created: {output}")
