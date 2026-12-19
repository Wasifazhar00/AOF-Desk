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


def test_build_manifest_writes_valid_json_for_all_required_offline_assets(tmp_path):
    from scripts.write_asset_manifest import write_manifest

    bundle = tmp_path / "_internal"
    assets = bundle / "assets"
    fixtures = assets / "nbp_aof_fixtures"
    fixtures.mkdir(parents=True)
    (assets / "urdu_wordlist.txt").write_text("اکاؤنٹ", encoding="utf-8")
    (assets / "urdu_confusion_matrix.json").write_text("{}", encoding="utf-8")
    (assets / "ocr_calibration.json").write_text("{}", encoding="utf-8")
    for pattern in "ABCD":
        (fixtures / f"nbp_pattern_{pattern}.pdf").write_bytes(b"%PDF-fixture")
    models = bundle / "models"
    (models / "lynxtsr").mkdir(parents=True)
    (models / "lynxtsr" / "eyes_splitter.onnx").write_bytes(b"lynx-split")
    (models / "lynxtsr" / "head.onnx").write_bytes(b"lynx-head")
    (models / "lynxtsr" / "LICENSE").write_text("Apache-2.0", encoding="utf-8")
    (models / "lynxtsr" / "NOTICE").write_text("LynxTSR notice", encoding="utf-8")
    (models / "indra_default").mkdir(parents=True)
    for name in ("det.onnx", "rec.onnx", "order.onnx", "meta.json",
                 "rec_cjk.onnx", "rec_rtl.onnx", "rec_world.onnx", "rec_hw.onnx",
                 "hw.onnx", "script.onnx", "rotcls.onnx", "tsr_refine.onnx",
                 "lm.npz", "lm_cjk.npz", "lm_world.npz", "LICENSE", "PERSONAL_USE_NOTICE.txt"):
        (models / "indra_default" / name).write_bytes(name.encode())
    tessdata = tmp_path / "tesseract" / "tessdata"
    tessdata.mkdir(parents=True)
    (tessdata / "eng.traineddata").write_bytes(b"english-model")
    (tessdata / "urd.traineddata").write_bytes(b"urdu-model")

    output = write_manifest(bundle)
    raw = output.read_bytes()
    assert raw.endswith(b"\n")
    manifest = json.loads(raw.decode("utf-8"))
    paths = {entry["path"] for entry in manifest["files"]}
    assert "assets/urdu_wordlist.txt" in paths
    assert "models/lynxtsr/eyes_splitter.onnx" in paths
    assert "models/indra_default/rec.onnx" in paths
    assert "../tesseract/tessdata/urd.traineddata" in paths
