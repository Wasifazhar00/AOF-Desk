import fitz

from aofdesk.services.lynxtsr_adapter import AssignedCell, GridResult
from aofdesk.services import lynxtsr_runtime
from aofdesk.services.pdf_content_extraction import _lynxtsr_table_rows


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


def test_lynxtsr_is_disabled_without_explicit_opt_in(monkeypatch):
    monkeypatch.delenv("AOF_LYNXTSR_ENABLED", raising=False)
    monkeypatch.delenv("AOF_LYNXTSR_WEIGHTS", raising=False)

    def unexpected(*args, **kwargs):
        raise AssertionError("LynxTSR must not run by default")

    monkeypatch.setattr(lynxtsr_runtime, "recognize_table_grid", unexpected)
    diagnostics = {}
    assert _lynxtsr_table_rows(FakePage(), diagnostics) is None
    assert diagnostics["lynxtsr_status"] == "disabled"


def test_lynxtsr_can_be_explicitly_disabled(monkeypatch):
    monkeypatch.setenv("AOF_LYNXTSR_ENABLED", "0")
    diagnostics = {}
    assert _lynxtsr_table_rows(FakePage(), diagnostics) is None
    assert diagnostics["lynxtsr_status"] == "disabled"


def test_strong_native_table_skips_lynxtsr_even_when_enabled(monkeypatch, tmp_path):
    from aofdesk.services import pdf_content_extraction as extraction

    source = tmp_path / "strong-grid.pdf"
    document = fitz.open()
    page = document.new_page()
    page.insert_text((20, 20), "Account Number 123456")
    document.save(source)
    document.close()

    strong_rows = [
        [("Account Number", (1, 1, 20, 10)), ("123456", (21, 1, 40, 10))],
        [("CNIC", (1, 12, 20, 21)), ("12345", (21, 12, 40, 21))],
        [("City", (1, 23, 20, 32)), ("Layyah", (21, 23, 40, 32))],
        [("Branch", (1, 34, 20, 43)), ("Main", (21, 34, 40, 43))],
    ]
    monkeypatch.setenv("AOF_LYNXTSR_ENABLED", "1")
    monkeypatch.setattr(extraction, "_table_rows", lambda *_args, **_kwargs: strong_rows)
    calls = []
    monkeypatch.setattr(
        extraction, "_lynxtsr_table_rows",
        lambda *_args, **_kwargs: calls.append(True) or None,
    )

    extraction.extract_pdf_table_fields(str(source))

    assert calls == []


def test_lynxtsr_refinement_is_reserved_for_weak_native_table_grids():
    from aofdesk.services.pdf_content_extraction import _needs_lynxtsr_refinement

    strong_rows = [
        [("Customer Name", (1, 1, 20, 10)), ("Example", (21, 1, 40, 10))],
        [("CNIC", (1, 12, 20, 21)), ("12345", (21, 12, 40, 21))],
        [("City", (1, 23, 20, 32)), ("Layyah", (21, 23, 40, 32))],
        [("Branch", (1, 34, 20, 43)), ("Main", (21, 34, 40, 43))],
    ]
    weak_rows = [
        [("Customer Name Example", (1, 1, 40, 10))],
        [("CNIC 12345", (1, 12, 40, 21))],
        [("City Layyah", (1, 23, 40, 32))],
        [("Branch Main", (1, 34, 40, 43))],
    ]

    assert _needs_lynxtsr_refinement(strong_rows) is False
    assert _needs_lynxtsr_refinement(weak_rows) is True
