import csv
import fitz
from openpyxl import Workbook, load_workbook

from aofdesk.services.aof_workflow import (
    classify_aof_document, analyze_aof_candidates, auto_accept_eligible,
    export_candidates, append_batch_register, export_learning_audit,
    write_reconciliation_report,
)
from aofdesk.services.nbp_pipeline import is_nbp_aof_pdf


def test_aof_classifier_accepts_two_through_six_pages_and_detects_sections():
    for count in (2, 3, 4, 5, 6):
        pages = ["National Bank of Pakistan - Account Opening Form",
                 "Customer Information / Account Information / Next of Kin",
                 "Terms and Conditions / Declaration",
                 "Specimen Signature Card", "Customer signature", "Additional AOF information"]
        result = classify_aof_document(pages[:count])
        assert result["document_type"] == "AOF"
        assert result["page_count"] == count
    assert classify_aof_document(["Bank statement"] * 4)["document_type"] == "unsupported"
    assert classify_aof_document(["National Bank of Pakistan - Account Statement"] * 4)["document_type"] == "unsupported"


def test_nbp_aof_detector_accepts_two_through_six_pages(tmp_path):
    for count in (2, 3, 4, 5, 6):
        path = tmp_path / f"aof-{count}.pdf"
        doc = fitz.open()
        for index in range(count):
            page = doc.new_page()
            if index == 0:
                page.insert_text((40, 40), "National Bank of Pakistan - Account Opening Form")
        doc.save(path)
        doc.close()
        assert is_nbp_aof_pdf(path)
    path = tmp_path / "statement.pdf"
    doc = fitz.open()
    for _ in range(4):
        doc.new_page()
    doc[0].insert_text((40, 40), "National Bank of Pakistan - Account Statement")
    doc.save(path)
    doc.close()
    assert not is_nbp_aof_pdf(path)
    generic = tmp_path / "generic-aof.pdf"
    doc = fitz.open()
    for index in range(3):
        page = doc.new_page()
        if index == 0:
            page.insert_text((40, 40), "Account Opening Form")
    doc.save(generic)
    doc.close()
    assert is_nbp_aof_pdf(generic)


def test_duplicate_and_required_field_checks():
    candidates = [
        {"field": "Account Number", "value": "1234567890", "page": 1},
        {"field": "Account Number", "value": "0987654321", "page": 2},
        {"field": "Customer Name", "value": "Test Person", "page": 1},
        {"field": "CNIC", "value": "", "page": 2, "not_found": True},
        {"field": "Employer Name", "value": "", "page": "—", "not_applicable": True},
    ]
    schema = [{"field": "Account Number"}, {"field": "Customer Name"},
              {"field": "CNIC"}, {"field": "Employer Name"}]
    result = analyze_aof_candidates(candidates, schema,
                                    ["Account Number", "Customer Name", "CNIC", "Employer Name"])
    assert result["duplicate_fields"][0]["type"] == "conflicting duplicate"
    assert result["missing_required"] == ["CNIC"]
    assert result["flagged_count"] == 1


def test_duplicate_detector_reads_multiple_source_occurrences():
    candidates = [{"field": "Account Number", "value": "1234567890", "page": 1,
                   "source_occurrences": [{"page": 4, "value": "0987654321"}]}]
    result = analyze_aof_candidates(candidates, [], [])
    assert result["duplicate_fields"][0]["type"] == "conflicting duplicate"



def test_not_found_ambiguous_and_suspicious_candidates_are_not_counted_as_passed():
    candidates = [
        {"field": "Name", "value": "", "not_found": True},
        {"field": "CNIC", "value": "12345", "ambiguous": True},
        {"field": "Address", "value": "some value", "suspicious_value": True},
        {"field": "Email", "value": ""},
        {"field": "Business Nature", "value": "", "not_applicable": True},
        {"field": "City", "value": "Lahore"},
    ]
    result = analyze_aof_candidates(candidates, [], [])
    assert result["passed_count"] == 1
    assert result["validated_count"] == 1
    assert result["flagged_count"] == 4
    assert any(item["field"] == "Email" and item["issues"] == "Value not recognized"
               for item in result["flagged"])


def test_consistent_repeated_value_is_informational_not_flagged():
    candidates = [{
        "field": "Account Number", "value": "1234567890", "page": 1,
        "source_occurrences": [{"page": 4, "value": "1234567890"}],
    }]
    result = analyze_aof_candidates(candidates, [], [])
    assert result["repeated_field_count"] == 1
    assert result["conflicting_duplicate_count"] == 0
    assert result["flagged_count"] == 0
    assert result["repeated_fields"][0]["type"] == "repeated value"


def test_reconciliation_report_separates_conflicts_from_consistent_repeats(tmp_path):
    candidates = [{
        "field": "Account Number", "value": "1234567890", "page": 1,
        "source_occurrences": [{"page": 4, "value": "1234567890"}],
    }, {
        "field": "CNIC", "value": "12345", "page": 1,
        "source_occurrences": [{"page": 2, "value": "99999"}],
    }]
    analysis = analyze_aof_candidates(candidates, [], [])
    report = write_reconciliation_report(
        tmp_path / "reconciliation.pdf", analysis, "synthetic.pdf"
    )
    import fitz
    with fitz.open(report) as document:
        content = "\n".join(page.get_text() for page in document)
    assert "Consistent repeated values (informational)" in content
    assert "Same value repeated; no conflict detected" in content
    assert "Conflicting values across pages" in content


def test_confidence_auto_accept_only_native_clean_text():
    clean = {"source": "Native PDF text", "confidence": 99, "value": "abc"}
    assert auto_accept_eligible(clean, 98)
    assert not auto_accept_eligible({**clean, "source": "Tesseract OCR"}, 98)
    assert not auto_accept_eligible({**clean, "validation_error": "bad"}, 98)
    assert not auto_accept_eligible(clean, 100)


def test_csv_json_exports_and_one_page_report(tmp_path):
    candidates = [{"field": "Customer Name", "value": "Test", "page": 1,
                   "source": "Native PDF text", "confidence": 99}]
    csv_path = export_candidates(tmp_path / "fields.csv", candidates)
    json_path = export_candidates(tmp_path / "fields.json", candidates)
    with csv_path.open(encoding="utf-8-sig") as handle:
        assert next(csv.DictReader(handle))["field"] == "Customer Name"
    assert '"Customer Name"' in json_path.read_text(encoding="utf-8")
    report = write_reconciliation_report(tmp_path / "report.pdf",
        analyze_aof_candidates(candidates, [], []), "sample.pdf")
    assert report.stat().st_size > 500


def test_batch_register_formula_like_values_are_written_as_text(tmp_path):
    target = tmp_path / "formula-safe-register.xlsx"
    append_batch_register(target, [{
        "field": "Free-text note", "value": "=HYPERLINK(\"https://example.invalid\",\"open\")",
        "target_cell": "E7", "_operator_approved": True,
    }], "sample.pdf")
    wb = load_workbook(target, data_only=False)
    try:
        cell = wb["AOF_Batch_Register"]["C2"]
        assert cell.value == "=HYPERLINK(\"https://example.invalid\",\"open\")"
        assert cell.data_type == "s"
    finally:
        wb.close()


def test_csv_exports_prefix_formula_like_values(tmp_path):
    path = export_candidates(tmp_path / "safe.csv", [{
        "field": "=1+1", "value": "+SUM(1,2)", "source_label": "@name",
    }])
    with path.open(encoding="utf-8-sig", newline="") as handle:
        row = next(csv.DictReader(handle))
    assert row["field"] == "'=1+1"
    assert row["value"] == "'+SUM(1,2)"
    assert row["source_label"] == "'@name"


def test_append_register_preserves_data_and_existing_records(tmp_path):
    path = tmp_path / "master.xlsx"
    wb = Workbook()
    wb.active.title = "Data"
    wb["Data"]["A1"] = "untouched"
    wb.save(path)
    wb.close()
    append_batch_register(path, [{
        "field": "Customer Name", "value": "First", "target_cell": "E7", "_operator_approved": True,
    }], "one.pdf")
    append_batch_register(path, [{
        "field": "Customer Name", "value": "Second", "target_cell": "E7", "_operator_approved": True,
    }], "two.pdf")
    wb = load_workbook(path, data_only=True)
    try:
        assert wb["Data"]["A1"].value == "untouched"
        ws = wb["AOF_Batch_Register"]
        assert ws.max_row == 3
        assert ws["B2"].value == "one.pdf"
        assert ws["B3"].value == "two.pdf"
        assert ws["C2"].value == "First"
        assert ws["C3"].value == "Second"
    finally:
        wb.close()


def test_batch_register_rejects_unapproved_candidates(tmp_path):
    import pytest
    target = tmp_path / "register.xlsx"
    with pytest.raises(ValueError, match="without explicit operator approval"):
        append_batch_register(target, [
            {"field": "Customer Name", "value": "Unapproved", "target_cell": "E7"}
        ], "aof.pdf")
    assert not target.exists()


def test_batch_register_rejects_unverified_pairing_threshold(tmp_path):
    import pytest
    with pytest.raises(ValueError, match="pairing threshold"):
        append_batch_register(tmp_path / "register.xlsx", [{
            "field": "Customer Name", "value": "Person", "target_cell": "E7",
            "confidence": 70, "confidence_threshold": 90, "_operator_approved": True,
        }], "aof.pdf")


def test_batch_register_preserves_duplicate_applicant_fields(tmp_path):
    target = tmp_path / "joint-register.xlsx"
    append_batch_register(target, [
        {"field": "Customer Name", "value": "Primary", "target_cell": "E7",
         "applicant_role": "Primary Applicant", "holder_index": 1, "_operator_approved": True},
        {"field": "Customer Name", "value": "Joint", "target_cell": "E30",
         "applicant_role": "Joint Applicant 2", "holder_index": 2, "_operator_approved": True},
    ], "joint.pdf")
    wb = load_workbook(target, data_only=True)
    try:
        ws = wb["AOF_Batch_Register"]
        headers = [ws.cell(1, col).value for col in range(1, ws.max_column + 1)]
        primary = next(i + 1 for i, value in enumerate(headers) if value and "Primary Applicant" in value)
        joint = next(i + 1 for i, value in enumerate(headers) if value and "Joint Applicant 2" in value)
        assert ws.cell(2, primary).value == "Primary"
        assert ws.cell(2, joint).value == "Joint"
    finally:
        wb.close()


def test_audit_export_excludes_extracted_customer_values(tmp_path):
    target = export_learning_audit(tmp_path / "audit.csv",
        [{"action": "teach", "alias": "CNIC", "field": "National ID"}],
        [{"field": "Customer Name", "value": "PRIVATE NAME", "page": 1,
          "source": "Native PDF text", "confidence": 98}])
    content = target.read_text(encoding="utf-8-sig")
    assert "CNIC" in content
    assert "PRIVATE NAME" not in content
    assert "extraction_provenance" in content


def test_append_register_can_create_a_new_standalone_workbook(tmp_path):
    target = tmp_path / "register.xlsx"
    append_batch_register(target, [{
        "field": "Account Number", "value": "1234567890", "target_cell": "E6", "_operator_approved": True,
    }], "aof.pdf")
    wb = load_workbook(target, data_only=True)
    try:
        assert "AOF_Batch_Register" in wb.sheetnames
        assert wb["AOF_Batch_Register"]["C2"].value == "1234567890"
    finally:
        wb.close()


def test_audit_export_includes_save_counts_but_no_output_path(tmp_path):
    target = export_learning_audit(tmp_path / "workflow-audit.csv", [{
        "action": "workbook_saved", "timestamp": "2026-12-21T12:00:00+00:00",
        "approved_by": "Operator", "update_count": 5, "clear_count": 1,
        "field_count": 6, "save_mode": "native_excel",
        "output_path": "C:/Private/customer.xlsx",
    }])
    with target.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert rows[0]["record_type"] == "learning_audit"
    assert rows[0]["update_count"] == "5"
    assert rows[0]["clear_count"] == "1"
    assert rows[0]["field_count"] == "6"
    assert rows[0]["save_mode"] == "native_excel"
    content = target.read_text(encoding="utf-8-sig")
    assert "output_path" not in content
    assert "customer.xlsx" not in content
