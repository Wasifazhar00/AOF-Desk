"""Fetch the pinned, Apache-2.0 Indra Tiny model during the Windows build only."""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil

from huggingface_hub import snapshot_download

MODEL_REPO = "datalab-to/indra-tiny"
MODEL_REVISION = "v1"
REQUIRED = ("det.onnx", "rec.onnx", "order.onnx", "orient.onnx", "tsr_rel.onnx", "tsr_split.onnx", "meta.json", "table_verify.json", "LICENSE")


def fetch_model(destination: Path) -> Path:
    target = destination.resolve()
    target.mkdir(parents=True, exist_ok=True)
    snapshot_download(repo_id=MODEL_REPO, revision=MODEL_REVISION, local_dir=str(target))
    cache = target / ".cache"
    if cache.exists():
        shutil.rmtree(cache)
    missing = [name for name in REQUIRED if not (target / name).is_file()]
    if missing:
        raise FileNotFoundError("Indra Tiny model snapshot is incomplete: " + ", ".join(missing))
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(f"Fetching {MODEL_REPO}@{MODEL_REVISION} for offline packaging")
    print(fetch_model(args.output))
