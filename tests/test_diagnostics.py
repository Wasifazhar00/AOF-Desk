import json

from aofdesk.services.diagnostics import collect_redacted_diagnostics, write_redacted_diagnostics


def test_diagnostics_are_technical_and_explicitly_redacted():
    report = collect_redacted_diagnostics()
    assert report["application"] == "AOF Desk"
    assert report["privacy"]["customer_documents_read"] is False
    assert report["privacy"]["customer_values_included"] is False
    assert report["privacy"]["file_names_or_paths_included"] is False
    assert report["privacy"]["user_name_or_account_identifiers_included"] is False
    assert "offline_ocr" in report
    assert "customer_name" not in json.dumps(report).casefold()


def test_diagnostics_export_writes_json(tmp_path):
    destination = write_redacted_diagnostics(tmp_path / "aofdesk-diagnostics.json")
    report = json.loads(destination.read_text(encoding="utf-8"))
    assert report["privacy"]["network_or_cloud_data_included"] is False
