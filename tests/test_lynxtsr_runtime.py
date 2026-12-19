from types import SimpleNamespace
import sys

from aofdesk.services.lynxtsr_adapter import GridResult
from aofdesk.services import lynxtsr_runtime


def test_runtime_uses_local_table_reader_and_native_word_assignment(monkeypatch, tmp_path):
    (tmp_path / "eyes_splitter.onnx").write_bytes(b"splitter-test")
    (tmp_path / "head.onnx").write_bytes(b"merger-test")
    seen = {}

    class FakeTableReader:
        def __init__(self, *, weights, device, build):
            seen["init"] = (weights, device, build)

        def read(self, image):
            seen["image"] = image
            return SimpleNamespace(
                n_rows=1,
                cells=[SimpleNamespace(
                    row=0, col=0, row_span=1, col_span=1,
                    box=(0.0, 0.0, 100.0, 40.0),
                )],
            )

    monkeypatch.setitem(
        sys.modules, "lynxtsr",
        SimpleNamespace(TableReader=FakeTableReader),
    )
    result = lynxtsr_runtime.recognize_table_grid(
        image=object(),
        native_words=[(110, 210, 140, 220, "Customer")],
        crop_size=(100, 40),
        pdf_crop_bbox=(100, 200, 200, 240),
        weights_dir=tmp_path,
    )
    assert isinstance(result, GridResult)
    assert result.rows[0][0].text == "Customer"
    assert result.rows[0][0].bbox == (100.0, 200.0, 200.0, 240.0)
    assert seen["init"][1:] == ("cpu", "fp32")


def test_runtime_refuses_missing_local_weights_without_downloading(tmp_path):
    try:
        lynxtsr_runtime.recognize_table_grid(
            image=object(), native_words=[], crop_size=(10, 10),
            pdf_crop_bbox=(0, 0, 10, 10), weights_dir=tmp_path,
        )
    except lynxtsr_runtime.LynxTSRUnavailable as exc:
        assert "downloads are disabled" in str(exc)
    else:
        raise AssertionError("missing weights must fail closed")
