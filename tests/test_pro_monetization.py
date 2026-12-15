"""
Unit tests for Pro funnel telemetry, 10 MB/s Free transfer pacing,
Custom Macro Deck API/WebSocket gating, Play Store flavor default,
and thank-you redirect wiring.
"""

import asyncio
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import server.main as sm


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(sm, "PRO_FUNNEL_FILE", str(tmp_path / "pro_funnel.json"))
    monkeypatch.setattr(sm, "CUSTOM_MACROS_FILE", str(tmp_path / "custom_macros.json"))
    return TestClient(sm.app)


def test_funnel_endpoint_records_and_summarizes(client):
    r1 = client.post("/api/pro/funnel", json={"event": "modal_open", "source": "transfer"})
    assert r1.status_code == 200
    r2 = client.post("/api/pro/funnel", json={"event": "checkout_click", "source": "transfer"})
    assert r2.status_code == 200

    res = client.get("/api/pro/funnel")
    assert res.status_code == 200
    data = res.json()
    assert data["summary"]["events"]["modal_open"] == 1
    assert data["summary"]["events"]["checkout_click"] == 1
    assert data["summary"]["by_pair"]["checkout_click:transfer"] == 1
    assert data["checkout_click_rate"] == 1.0


def test_funnel_rejects_foreign_origin(client):
    res = client.post(
        "/api/pro/funnel",
        json={"event": "modal_open", "source": "fps"},
        headers={"origin": "http://evil.example"},
    )
    assert res.status_code == 403


def test_macros_free_user_gets_403_on_save_and_ws_gate(client, monkeypatch):
    monkeypatch.setattr(sm, "is_pro_client", lambda: False)

    get_res = client.get("/api/macros")
    assert get_res.status_code == 200
    assert get_res.json()["pro_active"] is False
    assert len(get_res.json()["macros"]) >= 3

    post_res = client.post(
        "/api/macros",
        json={"macros": [{"id": "m1", "label": "Test", "steps": [{"type": "hotkey", "keys": "ctrl+c"}]}]},
    )
    assert post_res.status_code == 403
    assert post_res.json()["pro_required"] is True

    with client.websocket_connect("/ws") as ws:
        ws.send_text("macro,preset_run_dialog")
        frames = []
        for _ in range(4):
            msg = ws.receive_text()
            frames.append(msg)
            if msg == "pro_required,shortcuts":
                break
        assert "pro_required,shortcuts" in frames


def test_macros_pro_user_can_save_and_execute(client, monkeypatch):
    monkeypatch.setattr(sm, "is_pro_client", lambda: True)
    executed = []
    monkeypatch.setattr(sm, "_execute_macro_steps_sync", lambda steps: executed.append(steps))

    payload = {
        "macros": [
            {
                "id": "obs_rec",
                "label": "OBS Record",
                "color": "rose",
                "steps": [{"type": "hotkey", "keys": "ctrl+alt+r"}],
            },
            {
                "id": "bad_macro",
                "label": "Bad",
                "steps": [{"type": "shell", "cmd": "whoami"}],
            },
        ]
    }
    res = client.post("/api/macros", json=payload)
    assert res.status_code == 200
    macros = res.json()["macros"]
    assert len(macros) == 1
    assert macros[0]["id"] == "obs_rec"
    assert macros[0]["subtitle"] == "CTRL+ALT+R"

    get_res = client.get("/api/macros")
    assert get_res.status_code == 200
    assert [m["id"] for m in get_res.json()["macros"]] == ["obs_rec"]

    with client.websocket_connect("/ws") as ws:
        ws.send_text("macro,obs_rec")
        ws.send_text("p,99")
        frames = []
        for _ in range(4):
            msg = ws.receive_text()
            frames.append(msg)
            if msg == "pong,99":
                break
        assert "pong,99" in frames
    assert executed == [[{"type": "hotkey", "keys": "ctrl+alt+r"}]]


def test_byte_rate_limiter_paces_free_and_skips_pro(monkeypatch):
    sleeps = []

    async def fake_sleep(dur):
        sleeps.append(dur)

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)

    monkeypatch.setattr(sm, "is_pro_client", lambda: False)
    limiter = sm._ByteRateLimiter(bytes_per_sec=1000)
    asyncio.run(limiter.pace(1000))
    assert any(s > 0.05 for s in sleeps)

    sleeps.clear()
    monkeypatch.setattr(sm, "is_pro_client", lambda: True)
    limiter_pro = sm._ByteRateLimiter(bytes_per_sec=1000)
    asyncio.run(limiter_pro.pace(1000))
    assert sleeps == []


def test_thank_you_redirect_and_play_flavor_defaults():
    root = Path(__file__).resolve().parent.parent
    assert (root / "website" / "thank-you" / "index.html").is_file()
    assert (root / "thank-you" / "index.html").is_file()
    assert "redirect_url=https://getpcdeck.com/thank-you/" in (root / "static" / "app.js").read_text(encoding="utf-8")
    assert "redirect_url=https://getpcdeck.com/thank-you/" in (root / "server" / "gui.py").read_text(encoding="utf-8")
    assert "redirect_url=https://getpcdeck.com/thank-you/" in (root / "pricing" / "index.html").read_text(encoding="utf-8")
    flavor = (root / "android_app" / "src" / "com" / "pcdeck" / "app" / "BuildFlavor.java").read_text(encoding="utf-8")
    assert "IS_PLAY_STORE_BUILD = false" in flavor
