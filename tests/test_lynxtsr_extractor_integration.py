import fitz

from aofdesk.services.lynxtsr_adapter import AssignedCell, GridResult
from aofdesk.services import lynxtsr_runtime
from aofdesk.services.nbp_table_extraction import _lynxtsr_table_rows


class FakePixmap:
    width = 20
    height = 20
    samples = bytes(20 * 20 * 3)


class FakeTable:
    bbox = (5, 5, 45, 25)


class FakePage:
    rect = fitz.Rect(0, 0, 100, 100)
    rotation = 0

    def find_tables(self):
        return type("Found", (), {"tables": [FakeTable()]})()

    def get_pixmap(self, **kwargs):
        assert kwargs["alpha"] is False
        return FakePixmap()

    def get_text(self, mode, **kwargs):
        assert mode == "words"
        return [(10, 10, 20, 20, "Account", 0, 0, 0)]


def test_opt_in_lynxtsr_rows_use_native_text_and_record_provenance(monkeypatch, tmp_path):
    monkeypatch.setenv("AOF_LYNXTSR_ENABLED", "1")
    monkeypatch.setenv("AOF_LYNXTSR_WEIGHTS", str(tmp_path))
    seen = {}

    def fake_recognize(image, native_words, **kwargs):
        seen["native_words"] = native_words
        seen["crop_size"] = kwargs["crop_size"]
        return GridResult(
            rows=((AssignedCell(
                text="Account", bbox=(5, 5, 45, 25),
                row_span=1, col_span=1, word_count=1,
            ),),),
            model_sha256="model-hash",
        )

    monkeypatch.setattr(lynxtsr_runtime, "recognize_table_grid", fake_recognize)
    diagnostics = {}
    rows = _lynxtsr_table_rows(FakePage(), diagnostics)

    assert rows == [[("Account", (5, 5, 45, 25))]]
    assert seen["native_words"][0][4] == "Account"
    assert seen["crop_size"] == (20, 20)
    assert diagnostics["lynxtsr_status"] == "used"
    assert diagnostics["lynxtsr_model_sha256"] == ["model-hash"]


def test_lynxtsr_failure_fails_closed_to_legacy_extractor(monkeypatch, tmp_path):
    monkeypatch.setenv("AOF_LYNXTSR_ENABLED", "1")
    monkeypatch.setenv("AOF_LYNXTSR_WEIGHTS", str(tmp_path))

    def fail(*args, **kwargs):
        raise RuntimeError("model unavailable")

    monkeypatch.setattr(lynxtsr_runtime, "recognize_table_grid", fail)
    diagnostics = {}
    assert _lynxtsr_table_rows(FakePage(), diagnostics) is None
    assert diagnostics["lynxtsr_status"] == "fallback"
    assert "model unavailable" in diagnostics["lynxtsr_reason"]


def test_lynxtsr_uses_bundled_model_without_environment_configuration(monkeypatch, tmp_path):
    monkeypatch.delenv("AOF_LYNXTSR_ENABLED", raising=False)
    monkeypatch.delenv("AOF_LYNXTSR_WEIGHTS", raising=False)
    monkeypatch.setattr(lynxtsr_runtime, "default_weights_dir", lambda: tmp_path)
    seen = {}

    def fake_recognize(image, native_words, **kwargs):
        seen["weights_dir"] = kwargs["weights_dir"]
        return GridResult(
            rows=((AssignedCell(
                text="Account", bbox=(5, 5, 45, 25),
                row_span=1, col_span=1, word_count=1,
            ),),),
            model_sha256="bundled-model-hash",
        )

    monkeypatch.setattr(lynxtsr_runtime, "recognize_table_grid", fake_recognize)
    diagnostics = {}
    assert _lynxtsr_table_rows(FakePage(), diagnostics)
    assert seen["weights_dir"] == str(tmp_path)
    assert diagnostics["lynxtsr_status"] == "used"


def test_lynxtsr_can_be_explicitly_disabled(monkeypatch):
    monkeypatch.setenv("AOF_LYNXTSR_ENABLED", "0")
    diagnostics = {}
    assert _lynxtsr_table_rows(FakePage(), diagnostics) is None
    assert diagnostics["lynxtsr_status"] == "disabled"
