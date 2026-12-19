"""Fetch the pinned multilingual Indra model for the personal-use Windows build."""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil

from huggingface_hub import snapshot_download

MODEL_REPO = "datalab-to/indra-ocr"
MODEL_REVISION = "v1.2.0"
REQUIRED = (
    "det.onnx", "rec.onnx", "order.onnx", "meta.json",
    "rec_cjk.onnx", "rec_rtl.onnx", "rec_world.onnx", "rec_hw.onnx",
    "hw.onnx", "script.onnx", "rotcls.onnx", "tsr_refine.onnx",
    "lm.npz", "lm_cjk.npz", "lm_world.npz", "LICENSE",
)


def fetch_model(destination: Path) -> Path:
    target = destination.resolve()
    target.mkdir(parents=True, exist_ok=True)
    from indra_ocr.models import download_patterns
    allow, ignore = download_patterns(math=False)
    allow = [*allow, "LICENSE", "README.md"]
    snapshot_download(
        repo_id=MODEL_REPO,
        revision=MODEL_REVISION,
        allow_patterns=allow,
        ignore_patterns=ignore,
        local_dir=str(target),
    )
    cache = target / ".cache"
    if cache.exists():
        shutil.rmtree(cache)
    missing = [name for name in REQUIRED if not (target / name).is_file()]
    if missing:
        raise FileNotFoundError("Indra multilingual model is incomplete: " + ", ".join(missing))
    license_text = (target / "LICENSE").read_text(encoding="utf-8", errors="replace")
    if "OPEN RAIL-M" not in license_text.upper() or "ATTACHMENT A" not in license_text.upper():
        raise RuntimeError("The downloaded Indra model licence is missing or unexpected.")
    print(f"Verified {MODEL_REPO}@{MODEL_REVISION}; math weights excluded.")
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(fetch_model(args.output))
