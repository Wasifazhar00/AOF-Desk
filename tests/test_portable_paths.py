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



def test_frozen_app_uses_localappdata_when_install_folder_is_read_only(
    tmp_path, monkeypatch
):
    import sys
    from pathlib import Path

    app_folder = tmp_path / "Program Files" / "AOF Desk"
    app_folder.mkdir(parents=True)
    local_data = tmp_path / "LocalAppData"
    monkeypatch.delenv("AOF_DESK_PORTABLE_DIR", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(local_data))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(app_folder / "AOF-Desk.exe"))

    original_write_text = Path.write_text

    def deny_install_folder_write(path, *args, **kwargs):
        if path.parent == app_folder / "AOF-Desk-Data":
            raise PermissionError("simulated Program Files access denied")
        return original_write_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", deny_install_folder_write)

    assert portable_root() == local_data / "AOF Desk"
    assert (local_data / "AOF Desk").is_dir()


def test_frozen_app_prefers_portable_folder_when_writable(tmp_path, monkeypatch):
    import sys

    app_folder = tmp_path / "USB" / "AOF Desk"
    app_folder.mkdir(parents=True)
    monkeypatch.delenv("AOF_DESK_PORTABLE_DIR", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "LocalAppData"))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(app_folder / "AOF-Desk.exe"))

    assert portable_root() == app_folder / "AOF-Desk-Data"
