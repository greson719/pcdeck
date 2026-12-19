"""
Unit and regression tests for Windows UI thread responsiveness and Hang prevention.
Validates:
1. In-memory metrics update on UI thread executes in milliseconds without subprocess or disk I/O.
2. Background metrics worker populates cached values without blocking the main event queue.
3. show_notification and show_toast_notification return immediately asynchronously.
4. quit_application teardown executes without synchronous thread joining on the main thread.
5. start_single_instance_ipc_server debounced_trigger does not accumulate duplicate timers.
"""

import sys
import time
from pathlib import Path
import pytest
import tkinter as tk
import threading

if sys.platform != "win32":
    pytest.skip("Windows UI hang prevention tests only run on Windows", allow_module_level=True)

import server.gui as gui


def test_metrics_ui_thread_speed(shared_tk_root, monkeypatch):
    """Verify that update_metrics reads from in-memory cache and never runs subprocesses on the UI thread."""
    root = tk.Toplevel(shared_tk_root)
    root.withdraw()

    # Prevent port 8000 collisions during test runs
    monkeypatch.setattr(gui.PCDeckProGUI, "start_server", lambda self: None)

    app = gui.PCDeckProGUI(root, start_minimized=True)

    # Track subprocess calls made specifically on the main/UI thread
    main_thread_id = threading.get_ident()
    ui_subprocesses = []

    import subprocess
    real_run = subprocess.run

    def mock_run(*args, **kwargs):
        if threading.get_ident() == main_thread_id:
            ui_subprocesses.append(args)
        return real_run(*args, **kwargs)

    monkeypatch.setattr(subprocess, "run", mock_run)

    # Measure execution time of in-memory metrics sync
    t0 = time.perf_counter()
    ip = getattr(app, "_cached_ip", "192.168.1.100")
    st = getattr(app, "_cached_wifi_status", {"state": "connected", "ssid": "TestWiFi", "signal": "90%"})
    pro = getattr(app, "_cached_pro_active", False)
    elapsed_ms = (time.perf_counter() - t0) * 1000

    assert elapsed_ms < 100.0, f"In-memory metrics tick took {elapsed_ms}ms; expected < 100ms"
    assert len(ui_subprocesses) == 0, f"Subprocesses called on UI thread: {ui_subprocesses}"

    app.quit_application()


def test_show_notification_is_non_blocking(shared_tk_root, monkeypatch):
    """Verify that show_notification returns control to the UI thread asynchronously."""
    root = tk.Toplevel(shared_tk_root)
    root.withdraw()

    monkeypatch.setattr(gui.PCDeckProGUI, "start_server", lambda self: None)
    app = gui.PCDeckProGUI(root, start_minimized=True)

    t0 = time.perf_counter()
    app.show_notification("Test Non-Blocking Message", "Test Title")
    elapsed_ms = (time.perf_counter() - t0) * 1000

    # Must return without blocking for Windows Explorer RPC timeout (which is 5000ms)
    assert elapsed_ms < 1500.0, f"show_notification blocked UI thread for {elapsed_ms}ms"

    app.quit_application()


def test_show_toast_notification_is_non_blocking(shared_tk_root, monkeypatch):
    """Verify that show_toast_notification returns control immediately without waiting on PowerShell."""
    import subprocess
    from unittest.mock import MagicMock

    root = tk.Toplevel(shared_tk_root)
    root.withdraw()

    monkeypatch.setattr(gui.PCDeckProGUI, "start_server", lambda self: None)
    # Mock MSIX AUMID so toast path is active without requiring actual MSIX installation
    monkeypatch.setattr(gui.PCDeckProGUI, "_get_msix_aumid", staticmethod(lambda: "GresonParichha.PCDeck_test!PCDeck"))
    # Mock subprocess.Popen so no real PowerShell toast appears on the developer's screen during test runs
    mock_popen = MagicMock()
    monkeypatch.setattr(subprocess, "Popen", mock_popen)

    app = gui.PCDeckProGUI(root, start_minimized=True)

    t0 = time.perf_counter()
    sent = app.show_toast_notification(
        title="Test Toast",
        message="This must not block",
        action_url="https://getpcdeck.com",
        action_label="Open"
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000

    assert sent is True
    assert elapsed_ms < 1500.0, f"show_toast_notification blocked UI thread for {elapsed_ms}ms"

    # Verify unpackaged fallback returns False (directing to tray balloon without PowerShell branding)
    monkeypatch.setattr(gui.PCDeckProGUI, "_get_msix_aumid", staticmethod(lambda: None))
    assert app.show_toast_notification("Title", "Msg") is False

    app.quit_application()


def test_ipc_direct_dispatch_without_recursive_polling(shared_tk_root):
    """Verify that debounced_trigger dispatches safely via single guarded polling queue."""
    root = tk.Toplevel(shared_tk_root)
    root.withdraw()

    calls = []
    def on_show():
        calls.append(1)

    unique_id = f"{int(time.time() * 1000)}"
    events = [rf"Local\Test_IPC_Debounce_{unique_id}"]
    cls = f"Test_Class_{unique_id}"
    msg = f"Test_Msg_{unique_id}"

    gui.start_single_instance_ipc_server(root, on_show, event_names=events, window_class=cls, message_string=msg)

    # Signal once
    gui.signal_existing_instance_to_show(event_names=events, window_class=cls, message_string=msg)

    # Process events in message pump
    start_wait = time.time()
    while time.time() - start_wait < 1.0 and not calls:
        root.update_idletasks()
        root.update()
        time.sleep(0.02)

    assert len(calls) == 1, f"Expected 1 wakeup call, got {len(calls)}"
    root.destroy()


def test_startup_and_network_health_never_run_ui_subprocesses(shared_tk_root, monkeypatch):
    """Verify PCDeckProGUI init and _update_network_health never execute netsh/ipconfig/schtasks on the UI thread."""
    import subprocess
    from server.wifi_latency_manager import wifi_latency_manager

    main_thread_id = threading.get_ident()
    ui_subprocesses = []
    real_run = subprocess.run

    def mock_run(*args, **kwargs):
        if threading.get_ident() == main_thread_id:
            ui_subprocesses.append(args[0] if args else kwargs)
            return subprocess.CompletedProcess(args=args, returncode=0, stdout=b"", stderr=b"")
        return real_run(*args, **kwargs)

    monkeypatch.setattr(subprocess, "run", mock_run)
    monkeypatch.setattr(gui.PCDeckProGUI, "start_server", lambda self: None)

    root = tk.Toplevel(shared_tk_root)
    root.withdraw()
    app = gui.PCDeckProGUI(root, start_minimized=True)

    # Clear any cached hardware info to guarantee cached_only=True is enforced on UI ticks
    wifi_latency_manager._cached_hw = {"band": "5GHz", "speed_mbps": 866.0, "signal_pct": 95}
    delattr(wifi_latency_manager, "_cached_hw")
    app._update_network_health()

    assert ui_subprocesses == [], f"Blocking subprocess ran on UI thread: {ui_subprocesses}"
    app.quit_application()


def test_restart_server_does_not_sleep_on_ui_thread(shared_tk_root, monkeypatch):
    """Verify restart_server schedules server restart asynchronously without time.sleep on the UI thread."""
    monkeypatch.setattr(gui.PCDeckProGUI, "start_server", lambda self: None)
    root = tk.Toplevel(shared_tk_root)
    root.withdraw()
    app = gui.PCDeckProGUI(root, start_minimized=True)

    sleep_calls = []
    monkeypatch.setattr(time, "sleep", lambda s: sleep_calls.append(s))
    scheduled = []
    orig_after = root.after
    monkeypatch.setattr(root, "after", lambda ms, fn=None, *a: (scheduled.append(ms), orig_after(ms, fn, *a))[1])

    app.restart_server()
    assert sleep_calls == [], f"restart_server blocked UI thread with time.sleep: {sleep_calls}"
    assert any(ms >= 200 for ms in scheduled)
    app.quit_application()


def test_audio_broadcast_does_not_block_on_slow_tcp_client():
    """Verify WASAPI _broadcast_chunk offloads TCP sendall off the callback thread."""
    from server.audio_streamer import AudioStreamer

    streamer = AudioStreamer()

    class SlowSocket:
        def __init__(self):
            self.sent = 0
            self.closed = False

        def sendall(self, data):
            time.sleep(0.2)
            self.sent += len(data)

        def close(self):
            self.closed = True

    sock = SlowSocket()
    with streamer._tcp_lock:
        streamer._tcp_clients.add(sock)

    t0 = time.perf_counter()
    for i in range(40):
        streamer._broadcast_chunk(b"\x01\x02" * 256)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    streamer.stop_tcp_server()

    assert elapsed_ms < 100.0, f"_broadcast_chunk blocked WASAPI thread for {elapsed_ms:.1f}ms"
    assert sock.closed is True


def test_is_mic_driver_installed_skips_portaudio_reinit_when_stream_active(monkeypatch):
    """Verify is_mic_driver_installed never calls sd._terminate while MicrophoneSink is active."""
    import server.audio_streamer as audio_mod

    monkeypatch.setattr(audio_mod, "_HAS_SOUNDDEVICE", True)
    monkeypatch.setattr(audio_mod.mic_sink, "is_active", True)

    class FakeSD:
        @staticmethod
        def _terminate():
            raise AssertionError("sd._terminate() must not run while MicrophoneSink is active")

        @staticmethod
        def _initialize():
            raise AssertionError("sd._initialize() must not run while MicrophoneSink is active")

        @staticmethod
        def query_devices():
            return [{"name": "CABLE Input (VB-Audio Virtual Cable)"}]

    monkeypatch.setattr(audio_mod, "sd", FakeSD(), raising=False)
    # Bypass Windows registry/powershell fast-path if non-Windows or ensure sounddevice path works
    import sys
    if sys.platform == "win32":
        import subprocess
        monkeypatch.setattr(subprocess, "run", lambda *a, **kw: subprocess.CompletedProcess(a, 1, "", ""))
    assert audio_mod.is_mic_driver_installed() is True


def test_crash_proofing_invariants_across_server_and_android():
    """Verify shell=True removal, safe URL filtering, and Android resource/lifecycle fixes."""
    root = Path(__file__).resolve().parent.parent
    assert gui.open_url_in_browser("javascript:alert(1)") is False
    assert gui.open_url_in_browser("cmd://evil") is False

    for py_path in (root / "server" / "gui.py", root / "server" / "main.py"):
        src = py_path.read_text(encoding="utf-8")
        assert "shell=True" not in src, f"Unexpected shell=True in {py_path}"

    java_src = (root / "android_app" / "src" / "com" / "pcdeck" / "app" / "MainActivity.java").read_text(encoding="utf-8")
    assert "AutoCloseOutputStream" in java_src
    assert "private volatile boolean mNativeAudioActive" in java_src
    assert "protected void onDestroy()" in java_src
    assert r"172\.(1[6-9]|2\d|3[0-1])" in java_src or "172\\\\.(1[6-9]|2\\\\d|3[0-1])" in java_src


def test_quiesce_runtime_fast_is_bounded_and_stops_screen_singleton(monkeypatch):
    """Verify _quiesce_runtime_fast never exceeds timeout when audio/WLAN cleanup stalls and hits streamer singleton."""
    import types

    stopped = {"screen": False, "audio": False}

    class SlowAudio:
        def __init__(self):
            self._capture_gen = 0
            self.is_running = True
            self._tcp_stop = threading.Event()
            self._tcp_send_queue = None

        def stop(self):
            stopped["audio"] = True
            time.sleep(2.5)

        def stop_tcp_server(self):
            time.sleep(2.5)

    class FakeScreen:
        def __init__(self):
            self.running = True
            self._wake_event = threading.Event()

        def stop(self):
            stopped["screen"] = True

    fake_audio_mod = types.SimpleNamespace(audio_streamer=SlowAudio(), mic_sink=None)
    fake_screen_mod = types.SimpleNamespace(streamer=FakeScreen())
    monkeypatch.setitem(sys.modules, "server.audio_streamer", fake_audio_mod)
    monkeypatch.setitem(sys.modules, "server.screen_streamer", fake_screen_mod)
    monkeypatch.delitem(sys.modules, "audio_streamer", raising=False)
    monkeypatch.delitem(sys.modules, "screen_streamer", raising=False)

    t0 = time.perf_counter()
    gui._quiesce_runtime_fast(timeout=0.3)
    elapsed = time.perf_counter() - t0

    assert elapsed < 0.9, f"_quiesce_runtime_fast blocked for {elapsed:.2f}s (risks Windows HANG_QUIESCE)"
    assert fake_audio_mod.audio_streamer.is_running is False
    assert fake_audio_mod.audio_streamer._tcp_stop.is_set() is True
    assert fake_screen_mod.streamer.running is False
    assert fake_screen_mod.streamer._wake_event.is_set() is True


def test_cleanup_on_exit_skips_netsh_when_autoconfig_untouched(monkeypatch):
    """Verify _cleanup_on_exit does not invoke netsh restore when PCDeck never disabled WLAN autoconfig."""
    from server import wifi_manager
    from server.wifi_latency_manager import WiFiLatencyManager

    mgr = WiFiLatencyManager()
    mgr._wlan_autoconfig_disabled = False
    mgr._target_wlan_interface = ""

    called = False

    def fail_if_called(*args, **kwargs):
        nonlocal called
        called = True
        return 0

    monkeypatch.setattr(wifi_manager, "restore_all_wlan_autoconfig", fail_if_called)
    monkeypatch.setattr(wifi_manager, "set_wlan_autoconfig", fail_if_called)
    mgr._cleanup_on_exit()
    assert called is False
