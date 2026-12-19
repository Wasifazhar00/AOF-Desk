"""Held-out NBP extraction benchmark. Reports aggregate metrics only; never prints field values."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import unicodedata

from aofdesk.services.nbp_pipeline import run_nbp_extraction


def normalize_value(value) -> str:
    text = unicodedata.normalize("NFKC", str(value or "")).strip().casefold()
    return re.sub(r"\s+", " ", text)


def score_form(expected_fields: list[dict], candidates: list[dict]) -> dict:
    by_target = {}
    for candidate in candidates:
        target = (
            str(candidate.get("target_sheet") or "Data").strip().casefold(),
            str(candidate.get("target_cell") or "").replace("$", "").strip().upper(),
        )
        by_target.setdefault(target, []).append(candidate)

    label_total = label_correct = exact_total = exact_correct = 0
    empty_total = empty_correct = 0
    populated_total = populated_correct = 0
    for expected in expected_fields:
        target = (
            str(expected.get("target_sheet") or "Data").strip().casefold(),
            str(expected.get("target_cell") or "").replace("$", "").strip().upper(),
        )
        options = by_target.get(target, [])
        candidate = options[0] if len(options) == 1 else None
        expected_page = int(expected["page"]) if expected.get("page") is not None else None
        label_found = bool(candidate) and not candidate.get("not_found")
        page_matches = (
            label_found and expected_page is not None
            and str(candidate.get("page")) == str(expected_page)
        )
        label_matches = (
            label_found
            and normalize_value(candidate.get("source_label"))
            == normalize_value(expected.get("pdf_label"))
            and page_matches
        )
        label_total += 1
        label_correct += int(bool(label_matches))

        expected_value = str(expected.get("expected_value", ""))
        actual_value = str(candidate.get("value", "")) if candidate else ""
        exact = bool(label_matches) and normalize_value(actual_value) == normalize_value(expected_value)
        exact_total += 1
        exact_correct += int(exact)
        if expected_value == "":
            empty_total += 1
            empty_correct += int(bool(label_matches) and actual_value.strip() == "")
        else:
            populated_total += 1
            populated_correct += int(exact)

    return {
        "expected_fields": len(expected_fields),
        "label_pairing_correct": label_correct,
        "label_pairing_accuracy": label_correct / label_total if label_total else None,
        "field_exact_correct": exact_correct,
        "field_exact_match_rate": exact_correct / exact_total if exact_total else None,
        "empty_expected": empty_total,
        "empty_correct": empty_correct,
        "empty_value_correctness": empty_correct / empty_total if empty_total else None,
        "populated_expected": populated_total,
        "populated_exact_correct": populated_correct,
        "populated_exact_match_rate": (
            populated_correct / populated_total if populated_total else None
        ),
    }


def benchmark_qualification(form_count: int, expected_fields: int, held_out_flags: list[bool]) -> str:
    """Only sufficiently large, explicitly held-out datasets qualify for publication."""
    if form_count >= 5 and expected_fields >= 100 and len(held_out_flags) == form_count and all(held_out_flags):
        return "qualified"
    return "provisional"


def run_benchmark(workbook: Path, truth_path: Path) -> dict:
    truth = json.loads(truth_path.read_text(encoding="utf-8"))
    if truth.get("schema_version") != 1 or not isinstance(truth.get("forms"), list):
        raise ValueError("Ground truth must use schema_version 1 and contain a forms list.")
    totals = {
        "forms": 0, "expected_fields": 0, "label_pairing_correct": 0,
        "field_exact_correct": 0, "empty_expected": 0, "empty_correct": 0,
        "populated_expected": 0, "populated_exact_correct": 0,
    }
    per_form = []
    seen_form_ids = set()
    held_out_flags = []
    for form in truth["forms"]:
        form_id = str(form.get("id") or "").strip()
        if not form_id or form_id in seen_form_ids:
            raise ValueError("Every benchmark form needs a unique, non-empty id.")
        seen_form_ids.add(form_id)
        held_out_flags.append(str(form.get("split", "")).casefold() == "held_out")
        raw_pdf_path = Path(form["pdf"]).expanduser()
        pdf_path = (
            raw_pdf_path if raw_pdf_path.is_absolute()
            else (truth_path.parent / raw_pdf_path)
        ).resolve()
        if not pdf_path.is_file():
            raise FileNotFoundError(f"Benchmark PDF is missing: {pdf_path.name}")
        expected = form.get("fields") or []
        result = run_nbp_extraction(pdf_path, workbook)
        metrics = score_form(expected, result["candidates"])
        totals["forms"] += 1
        for key in (
            "expected_fields", "label_pairing_correct", "field_exact_correct",
            "empty_expected", "empty_correct", "populated_expected",
            "populated_exact_correct",
        ):
            totals[key] += metrics[key]
        per_form.append({
            "form_id": f"form-{totals['forms']:03d}",
            **metrics,
        })

    def rate(correct, count):
        return correct / count if count else None

    report = {
        "schema_version": 1,
        "benchmark_qualification": benchmark_qualification(
            totals["forms"], totals["expected_fields"], held_out_flags
        ),
        "qualification_requirements": {
            "minimum_forms": 5,
            "minimum_expected_fields": 100,
            "all_forms_marked_held_out": True,
        },
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "benchmark_type": "held-out operator-verified NBP forms",
        "forms": totals["forms"],
        "expected_fields": totals["expected_fields"],
        "label_pairing_correct": totals["label_pairing_correct"],
        "label_pairing_accuracy": rate(
            totals["label_pairing_correct"], totals["expected_fields"]
        ),
        "field_exact_correct": totals["field_exact_correct"],
        "field_exact_match_rate": rate(
            totals["field_exact_correct"], totals["expected_fields"]
        ),
        "empty_expected": totals["empty_expected"],
        "empty_correct": totals["empty_correct"],
        "empty_value_correctness": rate(
            totals["empty_correct"], totals["empty_expected"]
        ),
        "populated_expected": totals["populated_expected"],
        "populated_exact_correct": totals["populated_exact_correct"],
        "populated_exact_match_rate": rate(
            totals["populated_exact_correct"], totals["populated_expected"]
        ),
        "per_form": per_form,
        "privacy": "Aggregate metrics only; no extracted values or customer identifiers are included.",
    }
    return report


def render_markdown(report: dict) -> str:
    def percent(value):
        return "N/A" if value is None else f"{value * 100:.2f}%"

    return "\n".join([
        "# NBP held-out extraction benchmark",
        "",
        f"- Generated (UTC): {report['generated_at_utc']}",
        f"- Forms: {report['forms']}",
        f"- Expected fields: {report['expected_fields']}",
        f"- Qualification: {report.get('benchmark_qualification', 'provisional').upper()}",
        "",
        "| Metric | Result | Correct / total |",
        "|---|---:|---:|",
        f"| Label-to-value pairing accuracy | {percent(report['label_pairing_accuracy'])} | {report['label_pairing_correct']} / {report['expected_fields']} |",
        f"| Field exact-match rate | {percent(report['field_exact_match_rate'])} | {report['field_exact_correct']} / {report['expected_fields']} |",
        f"| Empty-value correctness | {percent(report['empty_value_correctness'])} | {report['empty_correct']} / {report['empty_expected']} |",
        f"| Populated-field exact-match rate | {percent(report['populated_exact_match_rate'])} | {report['populated_exact_correct']} / {report['populated_expected']} |",
        "",
        "A qualified report requires at least 5 forms, 100 expected fields, and every form marked split=held_out. Otherwise results are provisional and must not support a public accuracy claim.",
        "Only operator-verified held-out forms belong in this benchmark. Keep PDFs and ground-truth files local; this report contains aggregate metrics only.",
        "",
    ])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workbook", required=True, type=Path, help="Local workbook containing the Data extraction schema.")
    parser.add_argument("--ground-truth", required=True, type=Path, help="Private operator-verified JSON ground truth.")
    parser.add_argument("--output", type=Path, default=Path("nbp-benchmark-report.json"))
    args = parser.parse_args()
    report = run_benchmark(args.workbook.resolve(), args.ground_truth.resolve())
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown_path = args.output.with_suffix(".md")
    markdown_path.write_text(render_markdown(report), encoding="utf-8")
    print(render_markdown(report))
    print(f"Aggregate report written to: {args.output}")
    print(f"Markdown report written to: {markdown_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
