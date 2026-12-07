"""
Unit & Integration Tests for Configurable PC Receiving Folder (transfer_dir).
Covers persistence, validation, live server endpoint sync, fallback behavior,
and Desktop GUI folder picker integration.
"""

import json
import os
import sys
import tkinter as tk
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import server.main as server_main


@pytest.fixture
def isolated_transfer_settings(tmp_path, monkeypatch):
    """Isolate app_settings.json and restore server.main transfer dir state after each test."""
    cfg_path = tmp_path / ".pcdeck" / "app_settings.json"
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(json.dumps({"theme": "dark"}), encoding="utf-8")

    orig_transfer_dir = server_main.TRANSFER_DIR
    orig_last_bound = server_main._LAST_BOUND_TRANSFER_DIR

    monkeypatch.setattr(server_main, "_get_app_settings_path", lambda: str(cfg_path))
    monkeypatch.setattr(server_main, "TRANSFER_DIR", server_main.get_default_transfer_dir())
    monkeypatch.setattr(server_main, "_LAST_BOUND_TRANSFER_DIR", server_main.TRANSFER_DIR)

    yield cfg_path

    server_main.TRANSFER_DIR = orig_transfer_dir
    server_main._LAST_BOUND_TRANSFER_DIR = orig_last_bound


def test_set_and_reset_transfer_dir_persists_and_syncs_endpoints(isolated_transfer_settings, tmp_path):
    cfg_path = isolated_transfer_settings
    custom_dir = tmp_path / "PhoneReceived"

    ok, active, err = server_main.set_transfer_dir(str(custom_dir))
    assert ok is True
    assert err == ""
    assert os.path.normcase(active) == os.path.normcase(str(custom_dir))
    assert os.path.isdir(custom_dir)
    assert os.path.normcase(server_main.get_transfer_dir()) == os.path.normcase(str(custom_dir))
    assert os.path.normcase(server_main.TRANSFER_DIR) == os.path.normcase(str(custom_dir))

    # Preserves existing keys in app_settings.json
    saved = json.loads(cfg_path.read_text(encoding="utf-8"))
    assert saved["theme"] == "dark"
    assert os.path.normcase(saved["transfer_dir"]) == os.path.normcase(str(custom_dir))

    client = TestClient(server_main.app)

    # /api/info reports the live folder
    info = client.get("/api/info").json()
    assert os.path.normcase(info["transfer_dir"]) == os.path.normcase(str(custom_dir))

    # /api/fs/places flags Received from Phone with is_transfer_dir=True
    places = client.get("/api/fs/places").json()["places"]
    recv_place = next(p for p in places if p.get("is_transfer_dir"))
    assert os.path.normcase(recv_place["path"]) == os.path.normcase(str(custom_dir))

    # /api/fs/browse defaults to custom_dir and sets is_transfer_dir=True
    browse = client.get("/api/fs/browse").json()
    assert os.path.normcase(browse["current_path"]) == os.path.normcase(str(custom_dir))
    assert browse["is_transfer_dir"] is True

    # /api/fs/upload-stream lands directly in custom_dir when no dest_dir is supplied
    up = client.post(
        "/api/fs/upload-stream?filename=sample.txt",
        content=b"hello custom dir",
    )
    assert up.status_code == 200
    assert (custom_dir / "sample.txt").read_bytes() == b"hello custom dir"

    # Reset back to default
    ok, active_default, err = server_main.set_transfer_dir(None)
    assert ok is True
    assert err == ""
    assert os.path.normcase(active_default) == os.path.normcase(server_main.get_default_transfer_dir())
    saved_after_reset = json.loads(cfg_path.read_text(encoding="utf-8"))
    assert "transfer_dir" not in saved_after_reset
    assert saved_after_reset["theme"] == "dark"


def test_set_transfer_dir_rejects_unwritable_path(isolated_transfer_settings, tmp_path, monkeypatch):
    valid_dir = tmp_path / "ValidDir"
    ok, _, _ = server_main.set_transfer_dir(str(valid_dir))
    assert ok is True

    bad_dir = tmp_path / "BlockedDir"
    monkeypatch.setattr(
        server_main,
        "_is_dir_writable",
        lambda p: os.path.normcase(p) != os.path.normcase(str(bad_dir)),
    )

    ok, current, err = server_main.set_transfer_dir(str(bad_dir))
    assert ok is False
    assert "not writable" in err.lower()
    assert os.path.normcase(current) == os.path.normcase(str(valid_dir))
    assert os.path.normcase(server_main.get_transfer_dir()) == os.path.normcase(str(valid_dir))


def test_get_transfer_dir_falls_back_when_configured_dir_unavailable(isolated_transfer_settings, tmp_path, monkeypatch):
    cfg_path = isolated_transfer_settings
    missing_drive = tmp_path / "DetachedDrive"
    cfg_path.write_text(json.dumps({"transfer_dir": str(missing_drive)}), encoding="utf-8")

    monkeypatch.setattr(
        server_main,
        "_is_dir_writable",
        lambda p: os.path.normcase(p) != os.path.normcase(str(missing_drive)),
    )

    resolved = server_main.get_transfer_dir()
    assert os.path.normcase(resolved) == os.path.normcase(server_main.get_default_transfer_dir())


@pytest.mark.skipif(sys.platform != "win32", reason="Requires Windows GUI environment")
def test_gui_change_and_reset_transfers_folder(shared_tk_root, isolated_transfer_settings, tmp_path, monkeypatch):
    from server.gui import PCDeckProGUI, filedialog

    root = tk.Toplevel(shared_tk_root)
    root.withdraw()
    gui = PCDeckProGUI(root, start_minimized=True)
    try:
        target = tmp_path / "GuiChosenFolder"
        monkeypatch.setattr(filedialog, "askdirectory", lambda **kwargs: str(target))

        gui.change_transfers_folder()
        root.update()
        assert os.path.normcase(server_main.get_transfer_dir()) == os.path.normcase(str(target))
        assert str(gui.btn_reset_transfer_dir.cget("state")) == "normal"

        gui.reset_transfers_folder()
        root.update()
        assert os.path.normcase(server_main.get_transfer_dir()) == os.path.normcase(server_main.get_default_transfer_dir())
        assert str(gui.btn_reset_transfer_dir.cget("state")) == "disabled"
    finally:
        try:
            if gui.tray_icon:
                gui.tray_icon.stop()
        except Exception:
            pass
        try:
            if gui.server:
                gui.server.should_exit = True
        except Exception:
            pass
        try:
            root.destroy()
        except Exception:
            pass
