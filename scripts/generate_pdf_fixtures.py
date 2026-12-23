"""Generate tiny, fully synthetic PDF document layout fixtures for offline tests."""
from __future__ import annotations

from pathlib import Path

import fitz


def _line(page, x0, y0, x1, y1):
    page.draw_line((x0, y0), (x1, y1), color=(0, 0, 0), width=0.7)


def generate_fixtures(output_dir: str | Path) -> list[Path]:
    root = Path(output_dir)
    root.mkdir(parents=True, exist_ok=True)
    created = []

    # Pattern A: bilingual label cell adjacent to a wide value cell; blank Email Address.
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    xs, ys = [40, 220, 555], [90, 140, 190]
    for y in ys:
        _line(page, xs[0], y, xs[-1], y)
    for x in xs:
        _line(page, x, ys[0], x, ys[-1])
    page.insert_text((45, 120), "Reference Number", fontsize=9)
    page.insert_text((225, 120), "REF-123456", fontsize=9)
    page.insert_text((45, 170), "Email Address", fontsize=9)
    path = root / "document_pattern_A.pdf"
    doc.save(path, deflate=True)
    doc.close()
    created.append(path)

    # Pattern B: four columns, two label/value pairs.
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    xs, ys = [40, 170, 300, 430, 555], [90, 140]
    for y in ys:
        _line(page, xs[0], y, xs[-1], y)
    for x in xs:
        _line(page, x, ys[0], x, ys[-1])
    for x, value in [(45, "Full Name"), (175, "Alex Morgan"),
                     (305, "Phone"), (435, "+1 202 555 0144")]:
        page.insert_text((x, 120), value, fontsize=9)
    path = root / "document_pattern_B.pdf"
    doc.save(path, deflate=True)
    doc.close()
    created.append(path)

    # Pattern C and D are wide single-cell rows; table finders may not return
    # a one-cell table, so the extractor also recognizes native text lines.
    for pattern, text in (
        ("C", "Document Category: Current(قسم)"),
        ("D", "SIGNATURE SECTION(دستخط)"),
    ):
        doc = fitz.open()
        page = doc.new_page(width=595, height=842)
        page.draw_rect(fitz.Rect(40, 90, 555, 150), color=(0, 0, 0), width=0.7)
        page.insert_text((45, 125), text, fontsize=10)
        path = root / f"document_pattern_{pattern}.pdf"
        doc.save(path, deflate=True)
        doc.close()
        created.append(path)


    # Pattern E: PDF's real four-column layout (two independent
    # label/value pairs in one ruled row). All customer values are synthetic.
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((40, 35), "General Document Extraction Fixture", fontsize=10)
    xs, ys = [40, 150, 275, 390, 555], [90, 135, 180, 225]
    for y in ys:
        _line(page, xs[0], y, xs[-1], y)
    for x in xs:
        _line(page, x, ys[0], x, ys[-1])
    sample_rows = [
        ("Reference Number", "REF-123456", "Case ID", "CASE-98765"),
        ("Status", "Open", "Category", "Individual"),
        ("Mailing Address", "12 MODEL STREET", "Department", "Research"),
    ]
    for row_index, values in enumerate(sample_rows):
        baseline = ys[row_index] + 28
        for col_index, value in enumerate(values):
            page.insert_text((xs[col_index] + 4, baseline), value, fontsize=7.5)
    for page_number in range(2, 5):
        continuation = doc.new_page(width=595, height=842)
        continuation.insert_text(
            (40, 35), f"Continuation page {page_number}", fontsize=10
        )
    path = root / "document_pattern_E_four_column_real_layout.pdf"
    doc.save(path, deflate=True)
    doc.close()
    created.append(path)

    return created


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="assets/pdf_layout_fixtures")
    args = parser.parse_args()
    for fixture in generate_fixtures(args.output):
        print(fixture)
