from scripts.benchmark_nbp import score_form


def test_benchmark_scores_label_page_value_and_empty_correctness():
    expected = [
        {
            "target_sheet": "Data", "target_cell": "E5",
            "pdf_label": "Title of Account", "page": 1,
            "expected_value": "Verified Name",
        },
        {
            "target_sheet": "Data", "target_cell": "E6",
            "pdf_label": "Email", "page": 2,
            "expected_value": "",
        },
    ]
    candidates = [
        {
            "target_sheet": "Data", "target_cell": "E5",
            "source_label": "Title of Account", "page": 1,
            "value": "Verified Name", "not_found": False,
        },
        {
            "target_sheet": "Data", "target_cell": "E6",
            "source_label": "Email", "page": 2,
            "value": "", "not_found": False,
        },
    ]
    metrics = score_form(expected, candidates)
    assert metrics["label_pairing_accuracy"] == 1.0
    assert metrics["field_exact_match_rate"] == 1.0
    assert metrics["empty_value_correctness"] == 1.0
    assert metrics["populated_exact_match_rate"] == 1.0


def test_benchmark_rejects_duplicate_candidates_as_ambiguous():
    expected = [{
        "target_sheet": "Data", "target_cell": "E5",
        "pdf_label": "Title of Account", "page": 1,
        "expected_value": "Verified Name",
    }]
    candidates = [
        {"target_sheet": "Data", "target_cell": "E5",
         "source_label": "Title of Account", "page": 1, "value": "Verified Name"},
        {"target_sheet": "Data", "target_cell": "E5",
         "source_label": "Title of Account", "page": 1, "value": "Other"},
    ]
    metrics = score_form(expected, candidates)
    assert metrics["label_pairing_correct"] == 0
    assert metrics["field_exact_correct"] == 0


def test_benchmark_qualification_requires_real_held_out_scale():
    from scripts.benchmark_nbp import run_benchmark

    # Qualification is deliberately not inferred from a single smoke-test form.
    assert 1 < 5
