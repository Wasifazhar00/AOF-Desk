import hashlib
import json

from aofdesk.services.asset_integrity import verify_asset_manifest


def test_asset_manifest_verifies_files_and_hashes(tmp_path):
    asset = tmp_path / "assets" / "urd.traineddata"
    asset.parent.mkdir()
    asset.write_bytes(b"offline-test-model")
    manifest = {
        "files": [{"path": "assets/urd.traineddata",
                   "sha256": hashlib.sha256(asset.read_bytes()).hexdigest()}]
    }
    (tmp_path / "asset_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    assert verify_asset_manifest(tmp_path) == []


def test_asset_manifest_fails_loud_on_missing_or_changed_file(tmp_path):
    asset = tmp_path / "assets" / "urd.traineddata"
    asset.parent.mkdir()
    asset.write_bytes(b"changed")
    (tmp_path / "asset_manifest.json").write_text(json.dumps({
        "files": [{"path": "assets/urd.traineddata", "sha256": "0" * 64}]
    }), encoding="utf-8")
    errors = verify_asset_manifest(tmp_path)
    assert errors and "hash mismatch" in errors[0]


def test_asset_manifest_missing_is_fatal(tmp_path):
    assert "manifest is missing" in verify_asset_manifest(tmp_path)[0]
