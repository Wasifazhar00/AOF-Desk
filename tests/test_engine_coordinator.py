from aofdesk.services.engine_coordinator import compare_ocr_text, summarize_page_runs


def test_compare_ocr_text_reports_agreement_without_exposing_document_text():
    result = compare_ocr_text("Account Number 1234567890", "account   number 1234567890")
    assert result["status"] == "agree"
    assert result["similarity"] == 1.0
    assert "text" not in result
    assert "1234567890" not in repr(result)


def test_compare_ocr_text_flags_independent_engine_disagreement():
    result = compare_ocr_text("Account Number 1234567890", "Account Number 1234567899")
    assert result["status"] == "review_disagreement"
    assert result["similarity"] < 1.0
    assert result["reason"]


def test_compare_ocr_text_marks_missing_engine_output_incomplete():
    result = compare_ocr_text("recognized text", "")
    assert result["status"] == "incomplete"
    assert result["similarity"] is None


def test_summarize_page_runs_counts_independent_engine_participation():
    result = summarize_page_runs([
        {
            "tesseract": {"status": "candidate"},
            "indra": {"status": "candidate"},
            "comparison": {"status": "review_disagreement"},
        },
        {
            "tesseract": {"status": "candidate"},
            "indra": {"status": "unavailable"},
        },
    ])
    assert result == {
        "pages_processed": 2,
        "tesseract_pages": 2,
        "indra_pages": 1,
        "indra_unavailable_pages": 1,
        "indra_not_run_pages": 0,
        "disagreement_pages": 1,
    }
