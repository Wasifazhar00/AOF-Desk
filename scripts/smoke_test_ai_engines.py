"""Exercise bundled local AI models on synthetic images only."""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


def smoke_lynxtsr(folder: Path) -> None:
    from lynxtsr import TableReader

    image = Image.new("RGB", (900, 420), "white")
    draw = ImageDraw.Draw(image)
    for x in (20, 300, 600, 880):
        draw.line((x, 20, x, 400), fill="black", width=3)
    for y in (20, 140, 270, 400):
        draw.line((20, y, 880, y), fill="black", width=3)
    reader = TableReader(weights=folder, device="cpu", build="fp32")
    table = reader.read(image)
    if int(getattr(table, "n_rows", 0)) < 1 or not getattr(table, "cells", None):
        raise RuntimeError("LynxTSR did not return a usable synthetic table grid.")
    print(f"LynxTSR CPU smoke test passed: {table.n_rows} rows, {len(table.cells)} cells.")


def smoke_indra(folder: Path) -> None:
    import indra_ocr

    image = Image.new("RGB", (1200, 360), "white")
    draw = ImageDraw.Draw(image)
    draw.text((40, 50), "ACCOUNT OPENING FORM", fill="black")
    draw.text((40, 150), "CUSTOMER NAME: SAMPLE PERSON", fill="black")
    converter = indra_ocr.load(
        path=str(folder), variant="default", threads=2, mode="ocr", math=False
    )
    page = converter.ocr(np.ascontiguousarray(np.asarray(image.convert("L"), dtype=np.uint8)))
    if page is None or not hasattr(page, "lines") or not page.lines:
        raise RuntimeError("Indra multilingual OCR did not return line/layout output.")
    print(f"Indra multilingual CPU smoke test passed: {len(page.lines)} lines returned.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--lynxtsr", type=Path, required=True)
    parser.add_argument("--indra-default", type=Path, required=True)
    args = parser.parse_args()
    smoke_lynxtsr(args.lynxtsr)
    smoke_indra(args.indra_default)
