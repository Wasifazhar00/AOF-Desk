"""Copy LynxTSR's packaged licence and notice beside its offline weights."""
from __future__ import annotations

import argparse
from importlib.metadata import distribution
from pathlib import Path
import shutil


def copy_licenses(destination: Path) -> None:
    target = destination.resolve()
    target.mkdir(parents=True, exist_ok=True)
    dist = distribution("lynxtsr")
    files = list(dist.files or ())
    for name in ("LICENSE", "NOTICE"):
        candidates = [
            item for item in files
            if Path(str(item)).name == name and ".dist-info" in str(item)
        ]
        if not candidates:
            raise FileNotFoundError(f"LynxTSR wheel does not contain its {name} file.")
        source = Path(dist.locate_file(candidates[0]))
        if not source.is_file():
            raise FileNotFoundError(f"LynxTSR {name} file is missing from the installed wheel.")
        shutil.copy2(source, target / name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    copy_licenses(args.output)
    print("LynxTSR Apache-2.0 licence and NOTICE copied beside the model weights.")
