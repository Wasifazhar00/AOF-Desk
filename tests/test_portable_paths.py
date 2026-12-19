from pathlib import Path

from aofdesk.services.portable_paths import portable_folder, portable_root


def test_portable_root_uses_explicit_portable_override(tmp_path, monkeypatch):
    root = tmp_path / "copied-app"
    monkeypatch.setenv("AOF_DESK_PORTABLE_DIR", str(root))
    assert portable_root() == root
    assert (root / ".write-test").exists() is False


def test_portable_folder_is_created_under_portable_root(tmp_path, monkeypatch):
    root = tmp_path / "portable"
    monkeypatch.setenv("AOF_DESK_PORTABLE_DIR", str(root))
    folder = portable_folder("Working")
    assert folder == root / "Working"
    assert folder.is_dir()
