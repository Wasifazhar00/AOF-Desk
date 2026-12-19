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


def test_benchmark_qualification_requires_five_held_out_forms_and_100_fields():
    from scripts.benchmark_nbp import benchmark_qualification

    assert benchmark_qualification(1, 200, [True]) == "provisional"
    assert benchmark_qualification(5, 99, [True] * 5) == "provisional"
    assert benchmark_qualification(5, 100, [True] * 4 + [False]) == "provisional"
    assert benchmark_qualification(5, 100, [True] * 5) == "qualified"



def test_benchmark_scores_optional_section_holder_and_source_coordinates():
    expected = [{
        "target_sheet": "Data", "target_cell": "E5",
        "pdf_label": "Title of Account", "page": 1,
        "expected_value": "Verified Name",
        "section": "Customer Information", "holder_index": 1,
        "source_label_bbox": [10, 20, 80, 32],
        "source_value_bbox": [90, 20, 160, 32],
    }]
    candidates = [{
        "target_sheet": "Data", "target_cell": "E5",
        "source_label": "Title of Account", "page": 1,
        "value": "Verified Name", "not_found": False,
        "section": "Customer Information", "holder_index": 1,
        "source_label_bbox": [11, 20, 80, 32],
        "source_value_bbox": [90, 20, 160, 32],
        "source_value": "text", "source_english": "text",
        "source_urdu": "none",
    }]
    metrics = score_form(expected, candidates)
    assert metrics["five_axis"]["section"]["accuracy"] == 1.0
    assert metrics["five_axis"]["holder"]["accuracy"] == 1.0
    assert metrics["five_axis"]["source_coordinates"]["accuracy"] == 1.0
    assert metrics["stage_provenance_ledger"]["native_text"] == 1


def test_benchmark_reports_unavailable_axes_instead_of_guessing():
    expected = [{
        "target_sheet": "Data", "target_cell": "E5",
        "pdf_label": "Title of Account", "page": 1,
        "expected_value": "Verified Name",
        "section": "Customer Information", "holder_index": 2,
        "source_label_bbox": [10, 20, 80, 32],
        "source_value_bbox": [90, 20, 160, 32],
    }]
    candidate = {
        "target_sheet": "Data", "target_cell": "E5",
        "source_label": "Title of Account", "page": 1,
        "value": "Verified Name", "not_found": False,
    }
    metrics = score_form(expected, [candidate])
    assert metrics["five_axis"]["section"]["unavailable"] == 1
    assert metrics["five_axis"]["holder"]["unavailable"] == 1
    assert metrics["five_axis"]["source_coordinates"]["unavailable"] == 1
    assert metrics["five_axis"]["section"]["accuracy"] is None



def test_benchmark_attributes_each_recorded_pipeline_stage():
    expected = [{
        "target_sheet": "Data", "target_cell": "E5",
        "pdf_label": "Title of Account", "page": 1,
        "expected_value": "Verified Name",
    }]
    candidate = {
        "target_sheet": "Data", "target_cell": "E5",
        "source_label": "Title of Account", "page": 1,
        "value": "Verified Name", "not_found": False,
        "source_value": "text", "source_english": "text",
        "stage_provenance": {
            "native_text": "pymupdf",
            "layout": "pymupdf_native_blocks",
            "table_structure": "pymupdf_find_tables",
            "pairing": "aof_row_pairing",
            "urdu_recognition": "tesseract_urdu_bbox",
            "second_opinion": "not_run",
        },
    }
    ledger = score_form(expected, [candidate])["stage_provenance_ledger"]
    assert ledger["native_text"] == 1
    assert ledger["pairing"] == 1
    assert ledger["legacy_or_unattributed"] == 1
    assert ledger["indra_layout"] == 0
    assert ledger["lynxtsr_grid"] == 0
    assert ledger["tesseract_second_opinion"] == 0
