"""
Regression tests for Range-resumable downloads, YouTube media shortcuts,
time-bounded 60s Pro preview leases, low-latency audio tuning, and UI polish.
"""

import os
import sys
import pytest
from fastapi.testclient import TestClient

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from server import main as server_main
from server.input_controller import InputController


@pytest.fixture
def client():
    return TestClient(server_main.app)


def test_download_range_206_and_head(client, tmp_path):
    """/api/fs/download must serve exact 206 byte ranges, 416 on invalid range, and omit Connection: close."""
    payload = b"0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    sample_file = tmp_path / "sample_photo.jpg"
    sample_file.write_bytes(payload)

    tok = server_main.get_pairing_token()
    base_url = f"/api/fs/download?path={sample_file}&token={tok}"

    head_resp = client.head(base_url)
    assert head_resp.status_code == 200
    assert head_resp.headers.get("Content-Length") == str(len(payload))
    assert head_resp.headers.get("Accept-Ranges") == "bytes"
    assert head_resp.headers.get("Connection", "").lower() != "close"

    partial_resp = client.get(base_url, headers={"Range": "bytes=4-13"})
    assert partial_resp.status_code == 206
    assert partial_resp.content == b"456789ABCD"
    assert partial_resp.headers.get("Content-Range") == f"bytes 4-13/{len(payload)}"
    assert partial_resp.headers.get("Content-Length") == "10"

    oob_resp = client.get(base_url, headers={"Range": "bytes=500-600"})
    assert oob_resp.status_code == 416


def test_youtube_foreground_media_prev_next(monkeypatch):
    """media('prev'|'next') sends Shift+P/N when foreground window is YouTube, otherwise standard VK media keys."""
    ctrl = InputController()
    hotkeys = []
    presses = []
    monkeypatch.setattr(ctrl, "hotkey", lambda keys: hotkeys.append(list(keys)))
    monkeypatch.setattr(ctrl, "key_press", lambda key: presses.append(key))

    monkeypatch.setattr(ctrl, "_is_youtube_foreground", lambda: True)
    ctrl.media("next")
    ctrl.media("prev")
    assert hotkeys == [["shift", "n"], ["shift", "p"]]
    assert presses == []

    hotkeys.clear()
    monkeypatch.setattr(ctrl, "_is_youtube_foreground", lambda: False)
    ctrl.media("next")
    ctrl.media("prev")
    assert hotkeys == []
    assert presses == ["next", "prev"]


def test_pro_preview_lease_does_not_grant_permanent_pro(monkeypatch, tmp_path):
    """3-min Pro preview elevates is_pro_client() once, blocks repeat use for 3 days, without permanent Pro."""
    orig_client_pro = server_main.client_is_pro
    monkeypatch.setattr(server_main, "PREVIEW_STATE_FILE", str(tmp_path / "preview_state.json"))
    monkeypatch.setattr("server.license_manager.verify_license", lambda: {"pro_active": False})
    try:
        server_main.client_is_pro = False
        server_main.set_pro_preview(False)
        assert server_main._has_permanent_pro_license() is False

        ok, rem = server_main.set_pro_preview(True, duration_s=9999.0)
        assert ok is True and rem == 0.0
        assert server_main.is_pro_preview_active() is True
        assert server_main.is_pro_client() is True

        # End preview and verify 3-day cooldown blocks immediate replay
        server_main.set_pro_preview(False)
        assert server_main.is_pro_preview_active() is False
        assert server_main.get_pro_preview_remaining_seconds() == 0
        ok_again, rem_again = server_main.set_pro_preview(True)
        assert ok_again is False
        assert rem_again > 2 * 24 * 3600
        if not server_main._has_permanent_pro_license():
            assert server_main.is_pro_client() is False
    finally:
        server_main.set_pro_preview(False)
        server_main.client_is_pro = orig_client_pro


def test_debug_log_stripped_and_preview_sync_and_unc_blocked(client, monkeypatch, tmp_path):
    """Temporary debug beacon route is absent (404/405), UNC/device paths are rejected, and preview sync avoids permanent Pro leakage."""
    assert not any(getattr(r, "path", None) == "/api/debug_log" for r in server_main.app.routes)
    assert client.get("/api/debug_log").status_code == 404
    dbg_resp = client.post("/api/debug_log", json={"stage": "test", "detail": "x"})
    assert dbg_resp.status_code in (404, 405)

    tok = server_main.get_pairing_token()
    for bad_path in (r"\\192.168.1.99\share\secret.txt", "//192.168.1.99/share/secret.txt", "CON", "NUL", "NUL.txt"):
        r = client.get(f"/api/fs/download?path={bad_path}&token={tok}")
        assert r.status_code == 404

    orig_client_pro = server_main.client_is_pro
    monkeypatch.setattr(server_main, "PREVIEW_STATE_FILE", str(tmp_path / "preview_state_sync.json"))
    monkeypatch.setattr("server.license_manager.verify_license", lambda: {"pro_active": False})
    try:
        server_main.client_is_pro = False
        server_main.set_pro_preview(False)
        ok, _ = server_main.set_pro_preview(True, duration_s=120.0)
        assert ok is True

        ping = client.get("/api/ping")
        assert ping.status_code == 200
        ping_data = ping.json()
        assert ping_data["pro_active"] is False
        assert ping_data["preview_remaining_sec"] > 0
        assert ping_data["version"] == "2.8.2"
        assert ping_data["version_code"] == 282

        info = client.get(f"/api/info?token={tok}")
        assert info.status_code == 200
        info_data = info.json()
        assert info_data["pro_active"] is False
        assert info_data["preview_remaining_sec"] > 0
    finally:
        server_main.set_pro_preview(False)
        server_main.client_is_pro = orig_client_pro


def test_audio_low_latency_and_ux_contracts():
    """Audio buffers stay low-latency and UI ships SSL visual guide, indie review copy, 60s preview, and tier pills."""
    for rel in ("static/audio-player-processor.js", "static/audio-worklet-processor.js", "static/app.js"):
        with open(os.path.join(ROOT, rel), "r", encoding="utf-8") as fh:
            txt = fh.read()
        assert "this.TARGET_BUFFER_MS = 45;" in txt
        assert "this.MAX_CEILING_MS = 110;" in txt

    with open(os.path.join(ROOT, "static/index.html"), "r", encoding="utf-8") as fh:
        html = fh.read()
    assert 'id="titlebar-tier-group"' in html
    assert 'id="btn-try-pro-preview"' in html
    assert "Try Pro Free (3 min)" in html
    assert 'id="pro-preview-fab"' in html
    assert 'id="pro-preview-popover"' in html
    assert 'id="btn-preview-apply-aero"' in html
    assert 'id="ssl-carousel"' in html
    assert 'class="pro-visual-grid"' in html
    for req_id in (
        'id="pro-upgrade-modal"',
        'id="modal-btn-close-pro-top"',
        'id="modal-btn-close-pro"',
        'id="modal-btn-buy-pro"',
        'id="modal-btn-buy-pro-text"',
        'id="modal-btn-try-pro"',
        'id="modal-btn-preview-aero"',
        'id="btn-toggle-pro-key-entry"',
        'id="pro-key-entry-panel"',
        'id="modal-pro-key-input"',
        'id="modal-btn-activate-key"',
    ):
        assert req_id in html
    assert 'id="pro-corner-card"' not in html
    assert 'class="review-prompt-card"' in html
    assert "Unlock the full PCDeck experience." in html
    assert "/api/debug_log" not in html
    assert "ppp" not in html.lower()
    assert "Tax &amp; local currency applied automatically at checkout" in html
    assert 'id="pro-modal-country-select"' not in html
    assert "money-back" not in html.lower()
    assert "Instant license key" in html
    assert "PRO UNLOCK" in html
    assert 'id="btn-media-http-retry"' in html
    assert "indie developer" in html.lower()
    assert "our team" not in html.lower()

    with open(os.path.join(ROOT, "static/app.js"), "r", encoding="utf-8") as fh:
        js = fh.read()
    assert "PRO_UPGRADE_CONTEXTS" in js
    assert "pro-modal-open" in js
    assert "storeReviewHideTimer = setTimeout(hideStoreReviewCard, 45000);" in js
    assert "storeReviewHadError" in js
    assert "window.startProPreview" in js
    assert "const started = window.startProPreview();" in js
    assert "if (!started && !isProPreviewRunning()) return;" in js
    assert "window.syncServerProPreview" in js
    assert "Date.now() + 180000" in js
    assert "window.toggleProPreviewPopover" in js
    assert "window.togglePreviewFrutigerAero" in js
    assert "armMediaBufferStallTimer" in js
    assert "MAX_BROWSER_BLOB_BYTES = 64 * 1024 * 1024" in js
    assert "isWesternTier1User" not in js
    assert "screenConnectTimeoutTimer" in js
    assert "stopAudioStream(false, false)" in js
    assert "js-pcdeck-apk-link" in html
    assert server_main._PRO_PREVIEW_MAX_SECONDS == 185.0
    assert server_main.FastFileResponse.chunk_size == 262144


def test_audio_instant_start_and_transfer_fixes():
    """Verify instant 1-click audio start, APK HTTP rewrite, and AudioStreamer ready event."""
    with open(os.path.join(ROOT, "server/audio_streamer.py"), "r", encoding="utf-8") as fh:
        aud = fh.read()
    assert "_ready_event" in aud
    assert "self._ready_event.set()" in aud

    with open(os.path.join(ROOT, "static/app.js"), "r", encoding="utf-8") as fh:
        js = fh.read()
    assert "_audioWorkletModuleCtx" in js
    assert "pendingPcmChunks" in js
    assert "const canStreamToBlob = isHttpsBrowser &&" in js

    with open(os.path.join(ROOT, "android_app/src/com/pcdeck/app/MainActivity.java"), "r", encoding="utf-8") as fh:
        java = fh.read()
    assert "public void setPairingToken(" in java
    assert "prebufferTarget = 4096" in java
    assert "setFixedLengthStreamingMode(" in java

    with open(os.path.join(ROOT, "server/main.py"), "r", encoding="utf-8") as fh:
        srv = fh.read()
    assert 'clean_origin in ("null", "file://")' in srv
    assert "await asyncio.to_thread(streamer.grab_single_frame" in srv
    assert "public, max-age=31536000, immutable" in srv
    assert "async def _stream_file_slice" in srv
    assert "Starting Audio..." in js
    assert "SAVED ON PC" in js
    assert "UPLOAD FAILED" in js
    assert "ensureJsQrLoaded" in js
    assert "resolvedResumeFile != null" in java


def test_ws_slow_timer_order_and_concurrent_slice_pacing(tmp_path):
    """Ensure app.js defines ws before wsSlowWarningTimer, omits _pcdeckDbg, and paces concurrent LAN slices cleanly."""
    import asyncio

    with open(os.path.join(ROOT, "static/app.js"), "r", encoding="utf-8") as fh:
        js = fh.read()
    idx_decl = js.index("let ws = null;")
    idx_timer = js.index("wsSlowWarningTimer = setTimeout")
    assert idx_decl < idx_timer
    assert "ws = new WebSocket(state.wsUrl)" in js
    assert "_pcdeckDbg" not in js
    assert "single=1" in js

    payload = bytes(range(256)) * 1024  # 256 KB
    fpath = tmp_path / "parallel_test.bin"
    fpath.write_bytes(payload)

    c = TestClient(server_main.app)
    single_resp = c.get(f"/api/fs/download?path={fpath}&single=1")
    assert single_resp.status_code == 200
    assert single_resp.headers.get("Accept-Ranges") == "none"
    assert single_resp.content == payload

    chrome_ua = "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
    mob_resp = c.get(f"/api/fs/download?path={fpath}", headers={"User-Agent": chrome_ua})
    assert mob_resp.status_code == 200
    assert mob_resp.headers.get("Accept-Ranges") == "none"

    webview_ua = "Mozilla/5.0 (Linux; Android 13; wv) AppleWebKit/537.36 Chrome/131.0.0.0 Mobile Safari/537.36"
    wv_resp = c.get(f"/api/fs/download?path={fpath}", headers={"User-Agent": webview_ua})
    assert wv_resp.status_code == 200
    assert wv_resp.headers.get("Accept-Ranges") == "bytes"

    async def _run_concurrent_slices():
        client_ip = "10.72.92.233"

        async def _consume(start: int, length: int) -> bytes:
            out = bytearray()
            async for chunk in server_main._stream_file_slice(
                str(fpath), start, length, chunk_size=32768, client_ip=client_ip
            ):
                out.extend(chunk)
            return bytes(out)

        s1 = asyncio.create_task(_consume(0, 81920))
        s2 = asyncio.create_task(_consume(81920, 81920))
        s3 = asyncio.create_task(_consume(163840, 98304))
        parts = await asyncio.gather(s1, s2, s3)
        assert b"".join(parts) == payload
        pacer = server_main._get_ip_tx_pacer(client_ip)
        assert pacer.active == 0

    asyncio.run(_run_concurrent_slices())
