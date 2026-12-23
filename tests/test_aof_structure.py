import json
from pathlib import Path

import fitz

from aofdesk.services.aof_structure import (
    analyze_aof_structure, load_aof_structure_config, revision_status, _page_role,
)


def _make_pdf(path, page_texts):
    doc = fitz.open()
    for text in page_texts:
        page = doc.new_page()
        if text:
            page.insert_textbox(fitz.Rect(40, 40, 550, 780), text, fontsize=12)
    doc.save(path)
    doc.close()


def test_page_roles_blank_duplicate_and_order(tmp_path):
    path = tmp_path / "aof.pdf"
    texts = [
        "CUSTOMER INFORMATION\nAccount Number\n123456",
        "TERMS AND CONDITIONS\nI hereby declare",
        "SPECIMEN SIGNATURE CARD\nAccount Number\n123456",
        "CUSTOMER INFORMATION\nAccount Number\n123456",
        "",
    ]
    _make_pdf(path, texts)
    result = analyze_aof_structure(path, texts, measure_regions=False)
    assert [item["role"] for item in result["pages"]] == [
        "data", "declaration", "specimen", "data", "blank"
    ]
    assert result["duplicate_pages"] == [{"page": 4, "duplicate_of": 1}]
    assert result["pages"][4]["blank"] is True
    assert result["order_warnings"]



def test_declaration_heading_outranks_branch_manager_footer():
    text = (
        "CUSTOMER DECLARATION\\nI confirm that the information is true.\\n"
        "Account Opening Officer\\nBranch Manager"
    )
    role, found, confidence = _page_role(text)
    assert role == "declaration"
    assert "branch_verification" in found
    assert confidence > 0.6



def test_declaration_continuation_with_branch_use_footer_is_skipped():
    text = (
        "6. I/We hereby declare and confirm that I/We have received a copy of: "
        "Terms & Conditions of the account. "
        "I/We confirm that I/We have read and accept the terms & conditions. "
        "FOR BRANCH USE "
        "Account Opening Officer "
        "Branch Manager"
    )
    role, found, _confidence = _page_role(text)
    config = load_aof_structure_config()

    assert role == "declaration"
    assert "branch_verification" in found
    assert role in config["skip_roles"]


def test_cross_page_primary_echo_conflict_and_missing_specimen_echo(tmp_path):
    path = tmp_path / "aof.pdf"
    texts = [
        "CUSTOMER INFORMATION\nAccount Number\n123456\nCustomer Name\nA Person",
        "TERMS AND CONDITIONS\nI hereby declare",
        "SPECIMEN SIGNATURE CARD\nAccount Number\n654321\nCustomer Name",
    ]
    _make_pdf(path, texts)
    fields = [
        {"english_label": "Account Number", "value": "123456", "page": 1,
         "row_bbox": (50, 100, 200, 120)},
        {"english_label": "Account Number", "value": "654321", "page": 3,
         "row_bbox": (50, 100, 200, 120)},
        {"english_label": "Customer Name", "value": "A Person", "page": 1,
         "row_bbox": (50, 150, 200, 170)},
    ]
    candidates = [{"field": "Account Number", "source_label": "Account Number",
                   "value": "123456", "page": 1}]
    result = analyze_aof_structure(path, texts, fields, candidates, measure_regions=False)
    account = next(item for item in result["consistency"] if item["field"] == "account number")
    assert account["status"] == "conflict"
    assert fields[0]["occurrence_role"] == "primary"
    assert fields[1]["occurrence_role"] == "echo"
    assert candidates[0]["cross_page_conflict"] is True
    assert any(item["field"] == "customer name" for item in result["missing_echoes"])


def test_page_role_routing_fingerprint_and_revision_learning_are_portable(tmp_path, monkeypatch):
    monkeypatch.setenv("AOF_DESK_PORTABLE_DIR", str(tmp_path / "portable"))
    config = load_aof_structure_config()
    assert "declaration" in config["skip_roles"]
    assert config["stitch_rules"] == []
    path = tmp_path / "aof.pdf"
    texts = ["CUSTOMER INFORMATION\nAccount Number\n123",
             "TERMS AND CONDITIONS", "SPECIMEN SIGNATURE CARD"]
    _make_pdf(path, texts)
    result = analyze_aof_structure(path, texts, measure_regions=False)
    first = revision_status(result["form_fingerprint"], 3, labels=["Account Number"])
    second = revision_status(result["form_fingerprint"], 3, labels=["Account Number"])
    assert first["status"] == "new_revision"
    assert second["known"] is True
    registry = json.loads((tmp_path / "portable" / "Learning" / "aof_revisions.json").read_text())
    assert len(registry["revisions"]) == 1


def test_stitch_rules_only_suggest_and_never_auto_apply(tmp_path):
    path = tmp_path / "aof.pdf"
    texts = ["CUSTOMER INFORMATION\nAddress\n12 Main", "Continuation", "SPECIMEN SIGNATURE CARD"]
    _make_pdf(path, texts)
    candidates = [
        {"field": "Address", "value": "12 Main", "page": 1, "source_label": "Address"},
        {"field": "Address continuation", "value": "Street Road", "page": 2,
         "source_label": "Address line 2"},
    ]
    result = analyze_aof_structure(
        path, texts, [], candidates,
        stitch_rules=[{"label_pattern": "^Address$", "continuation_label": "Address line 2",
                       "join_with": ", "}],
        measure_regions=False,
    )
    assert result["stitched_suggestions"][0]["value"] == "12 Main, Street Road"
    assert result["stitched_suggestions"][0]["applied"] is False


def test_joint_holder_blocks_are_not_misreported_as_echo_conflicts(tmp_path):
    path = tmp_path / "joint-aof.pdf"
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((40, 50), "CUSTOMER INFORMATION")
    page.insert_text((40, 80), "Customer Name: First Holder")
    page.insert_text((40, 300), "CUSTOMER INFORMATION")
    page.insert_text((40, 330), "Customer Name: Second Holder")
    page.insert_text((40, 600), "TERMS AND CONDITIONS")
    doc.new_page().insert_text((40, 40), "Specimen Signature Card")
    doc.new_page().insert_text((40, 40), "Account Opening Form")
    doc.save(path)
    doc.close()
    texts = [
        "CUSTOMER INFORMATION\nCustomer Name: First Holder\nCUSTOMER INFORMATION\nCustomer Name: Second Holder",
        "Specimen Signature Card", "Account Opening Form",
    ]
    fields = [
        {"english_label": "Customer Name", "value": "First Holder", "page": 1,
         "row_bbox": (40, 80, 220, 100)},
        {"english_label": "Customer Name", "value": "Second Holder", "page": 1,
         "row_bbox": (40, 330, 220, 350)},
    ]
    result = analyze_aof_structure(path, texts, fields, measure_regions=False)
    assert result["holder_count"] == 2
    assert fields[0]["holder_index"] == 1
    assert fields[1]["holder_index"] == 2
    assert result["consistency"] == []
    assert result["holder_fields"][0]["holder_index"] == 2


def test_revision_fingerprint_ignores_extraction_variance_but_tracks_template_headings():
    from aofdesk.services.aof_structure import _fingerprint

    pages = ["CUSTOMER INFORMATION", "TERMS AND CONDITIONS", "SPECIMEN SIGNATURE CARD"]
    english_label = {"english_label": "Customer Name", "urdu_label": "کسٹمر نام"}
    changed_urdu = {"english_label": "Customer Name", "urdu_label": "صارف کا نام"}
    assert _fingerprint([english_label], pages) == _fingerprint([changed_urdu], pages)
    assert _fingerprint([english_label], pages) == _fingerprint([], pages)
    assert _fingerprint([english_label], pages) != _fingerprint([english_label], pages + ["FATCA"])



def test_corrupt_revision_registry_is_preserved_before_rebuilding(tmp_path, monkeypatch):
    monkeypatch.setenv("AOF_DESK_PORTABLE_DIR", str(tmp_path / "portable"))
    from aofdesk.services.aof_structure import revision_status

    learning = tmp_path / "portable" / "Learning"
    learning.mkdir(parents=True)
    registry_path = learning / "aof_revisions.json"
    original = b'{"revisions":[invalid'
    registry_path.write_bytes(original)

    result = revision_status("a" * 64, 3, labels=["Account Number"])

    assert result["status"] == "new_revision"
    assert result["recovered_corrupt_registry"] is True
    recovered = list(learning.glob("aof_revisions.corrupt-*.json"))
    assert len(recovered) == 1
    assert recovered[0].read_bytes() == original
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    assert registry["revisions"][0]["fingerprint"] == "a" * 64


def test_revision_registry_write_is_atomic_when_replace_fails(tmp_path, monkeypatch):
    import pytest
    from aofdesk.services import aof_structure

    monkeypatch.setenv("AOF_DESK_PORTABLE_DIR", str(tmp_path / "portable"))
    first = "a" * 64
    second = "b" * 64
    aof_structure.revision_status(first, 3, labels=["Account Number"])
    registry_path = tmp_path / "portable" / "Learning" / "aof_revisions.json"
    original = registry_path.read_bytes()
    real_replace = aof_structure.os.replace

    def fail_registry_replace(source, destination):
        if Path(destination) == registry_path:
            raise OSError("simulated interrupted registry commit")
        return real_replace(source, destination)

    monkeypatch.setattr(aof_structure.os, "replace", fail_registry_replace)
    with pytest.raises(OSError, match="simulated interrupted"):
        aof_structure.revision_status(second, 3, labels=["CNIC"])

    assert registry_path.read_bytes() == original
    assert not list(registry_path.parent.glob(".aof_revisions.json.*.tmp"))


def test_revision_approval_is_persisted_with_operator_and_timestamp(tmp_path, monkeypatch):
    from aofdesk.services.aof_structure import approve_aof_revision, revision_status

    monkeypatch.setenv("AOF_DESK_PORTABLE_DIR", str(tmp_path / "portable"))
    fingerprint = "c" * 64
    revision_status(fingerprint, 3, labels=["Account Number"])

    assert approve_aof_revision(fingerprint, "Branch Operator") is True
    registry_path = tmp_path / "portable" / "Learning" / "aof_revisions.json"
    item = json.loads(registry_path.read_text(encoding="utf-8"))["revisions"][0]
    assert item["status"] == "approved"
    assert item["approved_by"] == "Branch Operator"
    assert item["approved_at"]


def test_signature_presence_is_unknown_without_a_drawn_field_boundary(tmp_path):
    from aofdesk.services.aof_structure import _rect_for_label, _region_presence

    path = tmp_path / "printed-signature-label.pdf"
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((40, 80), "Signature of Applicant")
    page.insert_text((40, 105), "Applicant Name")
    doc.save(path)
    doc.close()
    with fitz.open(path) as document:
        page = document[0]
        assert _rect_for_label(page, "Signature of Applicant") is None
        result = _region_presence(page, ("Signature of Applicant",), "signature")
    assert result["detected"] is True
    assert result["present"] is None
    assert result["ink_ratio"] is None


def test_signature_ink_ratio_masks_preprinted_words_inside_drawn_box(tmp_path):
    from aofdesk.services.aof_structure import _region_presence

    path = tmp_path / "printed-label-in-signature-box.pdf"
    doc = fitz.open()
    page = doc.new_page()
    page.draw_rect(fitz.Rect(40, 90, 260, 150), color=(0, 0, 0), width=0.8)
    page.insert_text((48, 112), "Signature of Applicant", fontsize=10)
    doc.save(path)
    doc.close()

    with fitz.open(path) as document:
        result = _region_presence(
            document[0], ("Signature of Applicant",), "signature"
        )
    assert result["detected"] is True
    assert result["present"] is False


def test_structure_normalization_preserves_urdu_and_mixed_script_labels():
    from aofdesk.services.aof_structure import normalize_text

    assert normalize_text("اکاؤنٹ نمبر") == "اکاؤنٹ نمبر"
    assert normalize_text("Account نمبر") == "account نمبر"


def test_urdu_only_section_heading_is_classified_and_indexed():
    from aofdesk.services.aof_structure import _page_role, _section_headings

    role, found, _confidence = _page_role("کسٹمر معلومات")
    assert role == "data"
    assert "data" in found
    layout = {"blocks": [{"lines": [{"spans": [{"text": "کسٹمر معلومات"}], "bbox": (1, 10, 100, 25)}]}]}
    assert _section_headings(layout) == [(10.0, "کسٹمر معلومات")]
