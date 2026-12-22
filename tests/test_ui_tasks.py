from pathlib import Path

import pytest

from openpyxl import Workbook, load_workbook

from aofdesk.services.ui_tasks import (
    make_workbook_setup_task,
    make_new_customer_task,
    make_form_discovery_task,
    make_candidate_write_task,
    make_legacy_extraction_task,
    make_read_corrections_task,
    make_startup_asset_check_task,
    make_region_anchor_preview_task,
)


class _Token:
    def raise_if_cancelled(self):
        return None


def _make_template(path: Path):
    workbook = Workbook()
    data = workbook.active
    data.title = "Data"
    data["D1"] = "Customer Name"
    data["E1"] = "Old Customer"
    data["D2"] = "CNIC Number"
    data["E2"] = "12345-1234567-1"
    form = workbook.create_sheet("Account Form")
    form["A1"] = "=Data!E1"
    form["A2"] = "='Data'!$E$2"
    workbook.save(path)
    workbook.close()


def test_workbook_setup_task_creates_backup_and_isolated_copy(tmp_path):
    source = tmp_path / "master.xlsx"
    _make_template(source)

    result = make_workbook_setup_task(
        source, native=False, working_dir=tmp_path / "working"
    )(lambda *args: None, _Token())

    working = Path(result["working_copy"])
    assert result["mode"] == "workbook_setup"
    assert result["native"] is False
    assert working.is_file()
    assert Path(result["backup"]).is_file()
    assert "Data" in result["info"]["sheet_names"]
    assert source.is_file()


def test_new_customer_task_clears_only_data_values_in_new_copy(tmp_path):
    source = tmp_path / "master.xlsx"
    _make_template(source)
    previous = tmp_path / "working" / "old_AOF-Desk_Working_20261218-000000-000001.xlsx"
    previous.parent.mkdir()
    previous.write_bytes(b"old working copy")

    result = make_new_customer_task(
        source, previous, native=False, working_dir=previous.parent
    )(lambda *args: None, _Token())

    working = Path(result["working_copy"])
    workbook = load_workbook(working, data_only=False)
    try:
        assert workbook["Data"]["D1"].value == "Customer Name"
        assert workbook["Data"]["E1"].value is None
        assert workbook["Data"]["D2"].value == "CNIC Number"
        assert workbook["Data"]["E2"].value is None
        assert workbook["Account Form"]["A1"].value == "=Data!E1"
    finally:
        workbook.close()
    assert source.is_file()
    assert not previous.exists()
    assert len(result["cells"]) == 2


def test_form_discovery_task_scans_formulas_offline(tmp_path):
    source = tmp_path / "master.xlsx"
    _make_template(source)

    result = make_form_discovery_task(source, ["Account Form"], [])(
        lambda *args: None, _Token()
    )

    assert result["mode"] == "form_discovery"
    assert result["result"]["has_direct_links"] is True
    assert result["result"]["matched_fields"] == 2
    assert {item["target_cell"] for item in result["result"]["fields"]} == {"E1", "E2"}


def test_candidate_write_task_updates_only_app_owned_review_sheet(tmp_path):
    import zipfile

    source = tmp_path / "master.xlsx"
    _make_template(source)
    setup = make_workbook_setup_task(
        source, native=False, working_dir=tmp_path / "working"
    )(lambda *args: None, _Token())
    working = Path(setup["working_copy"])
    candidates = [{
        "field": "Customer Name", "target_sheet": "Data", "target_cell": "E1",
        "source_label": "Name", "value": "New Customer", "page": 1,
        "source": "Native text", "confidence": 99,
    }]
    with zipfile.ZipFile(working) as archive:
        original_data_xml = archive.read("xl/worksheets/sheet1.xml")
        original_form_xml = archive.read("xl/worksheets/sheet2.xml")

    # Even the native-mode call must not start Excel just to write this
    # app-owned evidence sheet.
    result = make_candidate_write_task(working, candidates, native=True)(
        lambda *args: None, _Token()
    )

    assert result == {"mode": "candidate_write", "saved": True}
    with zipfile.ZipFile(working) as archive:
        assert archive.read("xl/worksheets/sheet1.xml") == original_data_xml
        assert archive.read("xl/worksheets/sheet2.xml") == original_form_xml
    workbook = load_workbook(working, data_only=True)
    try:
        assert workbook["Data"]["E1"].value == "Old Customer"
        assert workbook["AOF_Extraction"]["A2"].value == "Customer Name"
        assert workbook["AOF_Extraction"]["E2"].value == "New Customer"
    finally:
        workbook.close()



def test_legacy_extraction_task_runs_pdf_ocr_and_mapping_in_worker(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import aofdesk.services.pdf_reader as pdf_reader
    import aofdesk.services.ocr as ocr
    import aofdesk.services.field_extract as field_extract

    page = SimpleNamespace(
        page_number=1, page_index=0, text="Customer Name: Example",
        ocr_text="", is_scanned=False, word_count=4,
        ocr_confidence=None, low_confidence_words=0,
    )
    candidate = {
        "field": "Customer Name", "value": "Example", "page": 1,
        "source": "Native text", "confidence": 99, "low_confidence_words": 0,
        "target_sheet": "Data", "target_cell": "E1", "source_label": "Customer Name",
        "not_found": False, "suspicious_value": False,
    }
    monkeypatch.setattr(pdf_reader, "extract_pdf", lambda path: [page])
    monkeypatch.setattr(ocr, "ocr_pdf_pages_data", lambda *args, **kwargs: ({}, {}))
    monkeypatch.setattr(
        field_extract, "extract_labeled_candidates",
        lambda pages, learning, scope: [dict(candidate)],
    )
    learning = SimpleNamespace(rules=[])

    task = make_legacy_extraction_task(
        tmp_path / "input.pdf", None, "*", [], learning, {},
        native_workbook=False,
    )
    progress = []
    result = task(lambda *args: progress.append(args), _Token())

    assert result["mode"] == "legacy_result"
    assert result["result"]["candidates"][0]["value"] == "Example"
    assert result["result"]["ocr_pages"] == 0
    assert progress



def test_verified_correction_read_task_reads_only_explicit_column_j_values(tmp_path):
    source = tmp_path / "master.xlsx"
    _make_template(source)
    setup = make_workbook_setup_task(
        source, native=False, working_dir=tmp_path / "working"
    )(lambda *args: None, _Token())
    working = Path(setup["working_copy"])
    # The review sheet is created lazily on the first candidate sync, not
    # during workbook selection/import.
    make_candidate_write_task(working, [], native=False)(
        lambda *args: None, _Token()
    )
    workbook = load_workbook(working)
    workbook["AOF_Extraction"]["C2"] = "E1"
    workbook["AOF_Extraction"]["J2"] = "Verified English Name"
    workbook.save(working)
    workbook.close()

    result = make_read_corrections_task(working)(lambda *args: None, _Token())

    assert result == {
        "mode": "load_corrections",
        "corrections": {"data!E1": "Verified English Name"},
    }



class _CancelOnCall:
    def __init__(self, number):
        self.number = number
        self.calls = 0

    def raise_if_cancelled(self):
        from aofdesk.services.worker import OperationCancelled
        self.calls += 1
        if self.calls == self.number:
            raise OperationCancelled("cancelled")


def test_workbook_setup_cancellation_removes_uncommitted_working_copy(tmp_path, monkeypatch):
    from aofdesk.services.worker import OperationCancelled

    portable_root = tmp_path / "portable-data"
    monkeypatch.setenv("AOF_DESK_PORTABLE_DIR", str(portable_root))
    source = tmp_path / "master.xlsx"
    _make_template(source)
    working_dir = tmp_path / "working"
    try:
        make_workbook_setup_task(
            source, native=False, working_dir=working_dir
        )(lambda *args: None, _CancelOnCall(3))
    except OperationCancelled:
        pass
    else:
        raise AssertionError("Expected cancellation before workbook inspection")

    assert list(working_dir.glob("*_AOF-Desk_Working_*.xlsx")) == []
    assert list((portable_root / "Backups").glob("master_*.xlsx"))


def test_new_customer_cancellation_keeps_previous_session_and_removes_new_copy(tmp_path):
    from aofdesk.services.worker import OperationCancelled

    source = tmp_path / "master.xlsx"
    _make_template(source)
    working_dir = tmp_path / "working"
    working_dir.mkdir()
    previous = working_dir / "old_AOF-Desk_Working_20261218-000000-000001.xlsx"
    previous.write_bytes(b"previous session")
    try:
        make_new_customer_task(
            source, previous, native=False, working_dir=working_dir
        )(lambda *args: None, _CancelOnCall(3))
    except OperationCancelled:
        pass
    else:
        raise AssertionError("Expected cancellation before committing the new session")

    assert previous.read_bytes() == b"previous session"
    assert list(working_dir.glob("*_AOF-Desk_Working_*.xlsx")) == [previous]



def test_startup_asset_integrity_and_ocr_checks_run_in_background_task(monkeypatch):
    import aofdesk.services.asset_integrity as integrity
    import aofdesk.services.ocr as ocr

    monkeypatch.setattr(integrity, "verify_asset_manifest", lambda: ["manifest mismatch"])
    monkeypatch.setattr(ocr, "validate_bundled_ocr_assets", lambda: ["Urdu model missing"])
    progress = []

    result = make_startup_asset_check_task(frozen=True)(
        lambda *args: progress.append(args), _Token()
    )

    assert result == {
        "mode": "startup_assets",
        "asset_errors": ["manifest mismatch"],
        "ocr_warnings": ["Urdu model missing"],
    }
    assert len(progress) == 3


def test_new_customer_task_uses_ooxml_reset_without_starting_excel(tmp_path, monkeypatch):
    from aofdesk.services import ui_tasks, workbook_data

    source = tmp_path / "master.xlsx"
    workbook = Workbook()
    data = workbook.active
    data.title = "Data"
    data["E1"] = "Previous Customer"
    form = workbook.create_sheet("Form")
    form["A1"] = "=Data!E1"
    workbook.save(source)
    workbook.close()

    monkeypatch.setattr(workbook_data, "read_extraction_schema", lambda _path: [])
    monkeypatch.setattr(
        workbook_data, "read_data_extraction_schema",
        lambda _path, _configured: [{"target_cell": "E1"}],
    )
    monkeypatch.setattr(
        ui_tasks, "_com_initialize",
        lambda: pytest.fail("New customer reset must not start Excel"),
    )

    task = make_new_customer_task(source, native=True, working_dir=tmp_path)
    result = task(lambda *_args, **_kwargs: None, _Token())
    working = Path(result["working_copy"])

    source_check = load_workbook(source, data_only=False)
    assert source_check["Data"]["E1"].value == "Previous Customer"
    source_check.close()
    working_check = load_workbook(working, data_only=False)
    assert working_check["Data"]["E1"].value is None
    assert working_check["Form"]["A1"].value == "=Data!E1"
    working_check.close()



def test_region_anchor_preview_task_finds_only_exact_layout_matches(tmp_path):
    import fitz
    from aofdesk.services.learning import LabelLearningStore

    pdf_path = tmp_path / "region-preview.pdf"
    document = fitz.open()
    page = document.new_page(width=612, height=792)
    page.insert_text((72, 72), "Account Opening Form")
    page.insert_text((72, 110), "Account Number")
    page_text = page.get_text("text")
    document.save(pdf_path)
    document.close()

    fingerprint = LabelLearningStore.page_template_fingerprint([612.0, 792.0], page_text)
    rules = [
        {
            "enabled": True, "form": "AOF", "alias": "Account Number",
            "field": "Account Number", "target_sheet": "Data", "target_cell": "D5",
            "region_anchor": {
                "template_fingerprint": fingerprint, "rect": [70, 95, 220, 125],
            },
        },
        {
            "enabled": True, "form": "AOF", "alias": "Wrong page",
            "field": "Wrong", "target_cell": "D6",
            "region_anchor": {
                "template_fingerprint": "not-the-current-layout", "rect": [1, 1, 2, 2],
            },
        },
        {
            "enabled": True, "form": "AOF", "alias": "NaN coordinate",
            "field": "Bad", "target_cell": "D7",
            "region_anchor": {
                "template_fingerprint": fingerprint, "rect": [1, 1, float("nan"), 2],
            },
        },
        {
            "enabled": True, "form": "AOF", "alias": "Outside page",
            "field": "Bad", "target_cell": "D8",
            "region_anchor": {
                "template_fingerprint": fingerprint, "rect": [1, 1, 700, 2],
            },
        },
        {
            "enabled": True, "form": "AOF", "alias": "Inverted rectangle",
            "field": "Bad", "target_cell": "D9",
            "region_anchor": {
                "template_fingerprint": fingerprint, "rect": [20, 20, 10, 10],
            },
        },
    ]
    task = make_region_anchor_preview_task(pdf_path, "AOF", rules)
    result = task(lambda *args: None, _Token())
    assert result["mode"] == "region_anchor_preview"
    assert len(result["matches"]) == 1
    assert result["matches"][0]["target_cell"] == "D5"
