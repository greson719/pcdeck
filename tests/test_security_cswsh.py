"""
Unit tests for Cross-Site WebSocket Hijacking (CSWSH) and Origin Validation.
Verifies protections against cross-site browser requests, sandboxed desktop iframes,
and validates legitimate Android WebView and local client connections.
"""

import os
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from server.main import app, get_pairing_token


@pytest.fixture
def client():
    return TestClient(app)


def test_api_ping_foreign_origin_redacts_token(client):
    """Foreign origins (e.g. evil.com) must NOT receive the pairing token."""
    res = client.get("/api/ping", headers={"origin": "http://evil.com"})
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["token"] == ""


def test_api_ping_sandboxed_desktop_iframe_redacts_token(client):
    """Desktop browsers sending Origin: null (<iframe sandbox="allow-scripts">) must NOT receive token."""
    res = client.get(
        "/api/ping",
        headers={
            "origin": "null",
            "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["token"] == ""


def test_api_ping_android_webview_receives_token(client):
    """Android WebView sending Origin: null (file:///android_asset/) must receive the pairing token."""
    res = client.get(
        "/api/ping",
        headers={
            "origin": "null",
            "user-agent": "Mozilla/5.0 (Linux; U; Android 14; en-us; Pixel 7 Build/UQ1A.240205.002) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Mobile Safari/537.36",
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["token"] == get_pairing_token()
    assert len(data["token"]) == 32


def test_websocket_foreign_origin_rejected(client):
    """WebSocket connection with foreign origin (e.g. http://evil.com) must be rejected with 4003."""
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect("/ws", headers={"origin": "http://evil.com"}):
            pass
    assert exc_info.value.code == 4003


def test_websocket_sandboxed_desktop_iframe_rejected(client):
    """WebSocket connection from desktop with Origin: null must be rejected with 4003."""
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect(
            "/ws",
            headers={
                "origin": "null",
                "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            },
        ):
            pass
    assert exc_info.value.code == 4003


def test_websocket_android_webview_allowed(client):
    """WebSocket connection from Android WebView with Origin: null must be allowed."""
    with client.websocket_connect(
        "/ws",
        headers={
            "origin": "null",
            "user-agent": "Mozilla/5.0 (Linux; U; Android 14; en-us; Pixel 7 Build/UQ1A.240205.002) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Mobile Safari/537.36",
        },
    ) as ws:
        ws.send_text("p,123")
        resp = ws.receive_text()
        if resp.startswith("pro_unlocked,"):
            resp = ws.receive_text()
        assert resp == "pong,123"


def test_origin_blocks_suffix_spoof_and_unknown_schemes():
    """Reject evilgetpcdeck.com, desktop file://, chrome-extension://, and Sec-Fetch-Site: cross-site."""
    from server.main import is_origin_allowed

    assert is_origin_allowed({"origin": "https://getpcdeck.com"}, "192.168.1.50") is True
    assert is_origin_allowed({"origin": "https://www.getpcdeck.com"}, "192.168.1.50") is True
    assert is_origin_allowed({"origin": "https://evilgetpcdeck.com"}, "192.168.1.50") is False
    assert is_origin_allowed({"origin": "chrome-extension://abcdef"}, "192.168.1.50") is False
    assert is_origin_allowed({"origin": "file://", "user-agent": "Windows NT 10.0"}, "192.168.1.50") is False
    assert is_origin_allowed({"origin": "file://", "user-agent": "Linux; Android 14"}, "192.168.1.50") is True
    assert is_origin_allowed({"origin": "null", "sec-fetch-site": "cross-site", "user-agent": "Linux; Android 14"}, "192.168.1.50") is False
    assert is_origin_allowed({"origin": "null", "sec-fetch-site": "cross-site", "user-agent": "Mozilla/5.0 (Linux; Android 14; Pixel 7; wv) AppleWebKit/537.36"}, "192.168.1.50") is True
    assert is_origin_allowed({"origin": "null", "sec-fetch-site": "cross-site", "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; wv)"}, "192.168.1.50") is False


def test_fs_endpoints_block_get_csrf_wildcard_cors_and_unauth_remote(client, tmp_path):
    """Verify GET CSRF is disabled, wildcard CORS is gone, /c works, and system paths are blocked."""
    from server.main import is_client_authorized, _is_sensitive_system_path

    # Unauthenticated remote LAN IP must not pass authorization without token
    assert is_client_authorized("192.168.1.99", None, {}) is False
    assert is_client_authorized("192.168.1.99", get_pairing_token(), {}) is True

    # GET CSRF on mutating fs routes must be rejected (404 from StaticFiles fallback or 405) and never mutate disk
    keep_file = tmp_path / "keep.txt"
    keep_file.write_bytes(b"safe")
    assert client.get(f"/api/fs/delete?path={keep_file}").status_code in (404, 405)
    assert keep_file.exists()
    assert client.get(f"/api/fs/mkdir?parent_dir={tmp_path}&folder_name=csrf_dir").status_code in (404, 405)
    assert not (tmp_path / "csrf_dir").exists()

    # /api/fs/stream must not return Access-Control-Allow-Origin: *
    sample = tmp_path / "clip.mp4"
    sample.write_bytes(b"1234")
    r = client.get(f"/api/fs/stream?path={sample}", headers={"origin": "https://getpcdeck.com"})
    assert r.status_code == 200
    assert r.headers.get("access-control-allow-origin") == "https://getpcdeck.com"
    r_evil = client.get(f"/api/fs/stream?path={sample}", headers={"origin": "https://evil.com"})
    assert r_evil.status_code == 403

    # /c QR redirect must return 302 without NameError
    r_qr = client.get("/c?t=abc123", follow_redirects=False)
    assert r_qr.status_code == 302
    assert r_qr.headers["location"] == "/connect?token=abc123"

    # Sensitive OS paths must be rejected while tmp_path remains allowed
    assert _is_sensitive_system_path(str(sample)) is False
    assert _is_sensitive_system_path("C:\\") is True if os.name == "nt" else _is_sensitive_system_path("/") is True
