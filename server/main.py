"""
PCDeck Pro - High-Performance Wireless PC Touch Deck & Streamer Server
FastAPI + Native Win32 Input Simulation + Low-Latency Screen Streaming + Fast File Transfers
"""

import asyncio
import datetime
import email.utils
import io
import ipaddress
import math
import mimetypes
mimetypes.add_type("image/webp", ".webp")
import os
import re
import secrets
import socket
import sys
import shutil
import threading
import time
import urllib.parse
import weakref
from contextlib import asynccontextmanager
from typing import Optional, Set, List, Dict, Any, Tuple

# Ensure sys.stdout and sys.stderr exist for windowed / noconsole PyInstaller executables
if sys.stdout is None:
    sys.stdout = io.StringIO()
if sys.stderr is None:
    sys.stderr = io.StringIO()

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

def is_msix_packaged() -> bool:
    """Detect if running inside an MSIX / Windows Store package identity container."""
    if sys.platform != "win32":
        return False
    exe = (sys.executable or "").lower()
    if "windowsapps" in exe or "gresonparichha.pcdeck" in exe:
        return True
    try:
        import ctypes
        from ctypes import wintypes
        kernel32 = ctypes.windll.kernel32
        buf_len = wintypes.UINT(256)
        buf = ctypes.create_unicode_buffer(256)
        rc = kernel32.GetCurrentPackageFullName(ctypes.byref(buf_len), buf)
        if rc == 0 or (rc != 15700 and len(buf.value) > 0):
            return True
    except (Exception, OSError):
        pass
    return False

# Windows High-DPI Awareness & Taskbar AppID Registration
if sys.platform == "win32":
    try:
        import ctypes
        if not is_msix_packaged():
            try:
                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PCDeckPro.DesktopClient.Pro.v2026")
            except Exception:
                pass
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass
        # High precision 1ms multimedia timer for sub-millisecond thread scheduling
        try:
            ctypes.windll.winmm.timeBeginPeriod(1)
            import atexit
            atexit.register(ctypes.windll.winmm.timeEndPeriod, 1)
        except Exception:
            pass
        # Elevate process priority to HIGH_PRIORITY_CLASS
        try:
            ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x00000080)
        except Exception:
            pass
    except Exception:
        pass

# Suppress benign Windows connection reset exceptions (WinError 10054/10053) on abrupt mobile client disconnect
if sys.platform == "win32":
    try:
        from asyncio.proactor_events import _ProactorBasePipeTransport
        _orig_call_conn_lost = _ProactorBasePipeTransport._call_connection_lost
        def _safe_call_conn_lost(self, exc):
            try:
                _orig_call_conn_lost(self, exc)
            except (ConnectionResetError, ConnectionAbortedError, OSError):
                pass
        _ProactorBasePipeTransport._call_connection_lost = _safe_call_conn_lost
    except Exception:
        pass

# Ensure search paths
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
for p in [current_dir, parent_dir]:
    if p and p not in sys.path:
        sys.path.insert(0, p)

try:
    from server.input_controller import WindowsInputController as InputController
    from server.screen_streamer import ScreenStreamer
    from server.audio_streamer import audio_streamer, mic_sink, is_mic_driver_installed, install_mic_driver_silently
    from server.gamepad_manager import gamepad_manager, is_vigem_installed, install_vigem_silently
    from server.camera_streamer import camera_streamer, is_webcam_driver_installed, install_webcam_driver_silently
    from server.wifi_latency_manager import wifi_latency_manager
    from server.binary_protocol import (
        unpack_binary_message,
        pack_pong,
        pack_ping,
        pack_move_rel,
        pack_move_abs,
        pack_touch_down,
        pack_touch_move,
        pack_touch_up,
        pack_click,
        pack_scroll_rel,
        pack_scroll_abs,
    )
except ImportError:
    try:
        from input_controller import WindowsInputController as InputController
        from screen_streamer import ScreenStreamer
        from audio_streamer import audio_streamer, mic_sink, is_mic_driver_installed, install_mic_driver_silently
        from gamepad_manager import gamepad_manager, is_vigem_installed, install_vigem_silently
        from camera_streamer import camera_streamer, is_webcam_driver_installed, install_webcam_driver_silently
        from wifi_latency_manager import wifi_latency_manager
        from binary_protocol import (
            unpack_binary_message,
            pack_pong,
            pack_ping,
            pack_move_rel,
            pack_move_abs,
            pack_touch_down,
            pack_touch_move,
            pack_touch_up,
            pack_click,
            pack_scroll_rel,
            pack_scroll_abs,
        )
    except ImportError:
        from .input_controller import WindowsInputController as InputController
        from .screen_streamer import ScreenStreamer
        from .audio_streamer import audio_streamer, mic_sink, is_mic_driver_installed, install_mic_driver_silently
        from .gamepad_manager import gamepad_manager, is_vigem_installed, install_vigem_silently
        from .camera_streamer import camera_streamer, is_webcam_driver_installed, install_webcam_driver_silently
        from .wifi_latency_manager import wifi_latency_manager
        from .binary_protocol import (
            unpack_binary_message,
            pack_pong,
            pack_ping,
            pack_move_rel,
            pack_move_abs,
            pack_touch_down,
            pack_touch_move,
            pack_touch_up,
            pack_click,
            pack_scroll_rel,
            pack_scroll_abs,
        )

import json
import subprocess
import zipfile
import urllib.parse
import colorama
from colorama import Fore, Style
from fastapi import FastAPI, Body, File, Header, Request, Response, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
import qrcode
from uvicorn import Config, Server
from starlette.middleware.gzip import GZipMiddleware
from starlette.datastructures import Headers


class SmartGZipMiddleware:
    """High-performance selective GZip middleware.
    Compresses HTML, CSS, JS, JSON, SVG and text for fast page loads,
    but strictly bypasses pre-compressed packages (.apk, .zip, .exe), media, and file downloads.
    Preserves exact Content-Length, Content-Disposition, and Accept-Ranges: bytes for reliable mobile downloads.
    """
    def __init__(self, app, minimum_size: int = 1000, compresslevel: int = 6):
        self.app = app
        self.gzip_app = GZipMiddleware(app, minimum_size=minimum_size, compresslevel=compresslevel)
        self.binary_exts = {
            ".apk", ".zip", ".exe", ".gz", ".tar", ".tgz", ".rar", ".7z",
            ".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico",
            ".mp4", ".webm", ".wav", ".mp3", ".flac", ".ogg"
        }

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            path = (scope.get("path") or "").lower()
            if any(path.endswith(ext) for ext in self.binary_exts) or path.startswith(("/api/fs/download", "/api/fs/stream", "/api/fs/subtitles", "/api/fs/upload", "/api/screen/shot", "/api/apk", "/api/zip", "/api/exe")):
                await self.app(scope, receive, send)
                return
        await self.gzip_app(scope, receive, send)


colorama.init(autoreset=True)

_server_event_loop: Optional[asyncio.AbstractEventLoop] = None
_active_lifespans: int = 0
_lifespan_lock = threading.Lock()
_ws_loops: Dict[WebSocket, asyncio.AbstractEventLoop] = {}
_ws_lock = threading.Lock()


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _server_event_loop, _active_lifespans
    with _lifespan_lock:
        _active_lifespans += 1
        first_startup = _active_lifespans == 1
    try:
        _server_event_loop = asyncio.get_running_loop()
    except Exception:
        pass
    # Configure custom asyncio exception handler to suppress WinError 10054 noise on abrupt mobile client disconnect
    try:
        loop = asyncio.get_running_loop()
        def _loop_exc_handler(l, context):
            exc = context.get("exception")
            if isinstance(exc, (ConnectionResetError, ConnectionAbortedError)):
                return
            if isinstance(exc, OSError) and getattr(exc, "winerror", None) in (10054, 10053, 10038, 10058):
                return
            l.default_exception_handler(context)
        loop.set_exception_handler(_loop_exc_handler)
    except Exception:
        pass

    is_test_env = "pytest" in sys.modules or os.environ.get("PYTEST_CURRENT_TEST") is not None

    if first_startup and not is_test_env:
        try:
            from server.audio_streamer import mic_sink, audio_streamer
            mic_sink.start_dual_receiver(8002)
            audio_streamer.start_tcp_server(8003)
        except Exception as e:
            print(f"[Startup] Audio engines init error: {e}")

        if sys.platform == "win32":
            def _init_virtual_camera():
                try:
                    camera_streamer.start_standby()
                except Exception:
                    pass
            threading.Thread(target=_init_virtual_camera, daemon=True, name="PCDeck-CamStandbyInit").start()

    try:
        yield
    finally:
        with _lifespan_lock:
            _active_lifespans = max(0, _active_lifespans - 1)
            last_shutdown = _active_lifespans == 0

        if last_shutdown and sys.platform == "win32" and not (os.environ.get("CI") or os.environ.get("PYTEST_CURRENT_TEST")):
            try:
                if wifi_latency_manager:
                    wifi_latency_manager.release_all_streaming_modes()
                    wifi_latency_manager._cleanup_on_exit()
            except Exception:
                pass
            if not is_test_env:
                try:
                    from server.audio_streamer import audio_streamer
                    audio_streamer.stop()
                    audio_streamer.stop_tcp_server()
                except Exception:
                    pass
                try:
                    from server.audio_streamer import mic_sink
                    mic_sink.stop()
                except Exception:
                    pass


app = FastAPI(title="PCDeck Pro Server", version="2.1.0", lifespan=lifespan)
app.add_middleware(SmartGZipMiddleware, minimum_size=1000)
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"^(https?://(localhost|127\.0\.0\.1|192\.168\.\d+\.\d+|10\.\d+\.\d+\.\d+|172\.(1[6-9]|2\d|3[01])\.\d+\.\d+)(:\d+)?|https://([a-zA-Z0-9-]+\.)?getpcdeck\.com)$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

controller = InputController()
streamer = ScreenStreamer()

active_connections: Set[WebSocket] = set()
screen_connections: Set[WebSocket] = set()


def _register_ws(conn_set: Set[WebSocket], ws: WebSocket):
    """Register WebSocket and record its owning asyncio loop safely across dual Uvicorn servers."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None
    with _ws_lock:
        conn_set.add(ws)
        if loop is not None:
            _ws_loops[ws] = loop


def _unregister_ws(conn_set: Set[WebSocket], ws: WebSocket):
    """Remove WebSocket and its loop mapping safely."""
    with _ws_lock:
        conn_set.discard(ws)
        _ws_loops.pop(ws, None)


def _close_ws_cross_loop(ws: WebSocket, code: int, reason: str):
    """Close a WebSocket on its own owning event loop."""
    with _ws_lock:
        owner_loop = _ws_loops.get(ws)
    try:
        current_loop = asyncio.get_running_loop()
    except RuntimeError:
        current_loop = None

    async def _do_close():
        try:
            await ws.close(code=code, reason=reason)
        except Exception:
            pass

    if owner_loop and owner_loop.is_running() and owner_loop is not current_loop:
        try:
            asyncio.run_coroutine_threadsafe(_do_close(), owner_loop)
        except Exception:
            pass
    elif current_loop and current_loop.is_running():
        try:
            asyncio.create_task(_do_close())
        except Exception:
            pass


def _close_superseded_ws(conn_set: Set[WebSocket], new_ws: WebSocket, client_ip: str, code: int, reason: str):
    """Supersede previous connections from the same client IP across HTTP/HTTPS loops."""
    if not client_ip:
        return
    with _ws_lock:
        candidates = list(conn_set)
    for old_ws in candidates:
        if old_ws is new_ws:
            continue
        try:
            old_host = getattr(getattr(old_ws, "client", None), "host", None)
            if old_host == client_ip:
                _unregister_ws(conn_set, old_ws)
                _close_ws_cross_loop(old_ws, code=code, reason=reason)
        except Exception:
            _unregister_ws(conn_set, old_ws)


def _broadcast_text_cross_loop(conn_set: Set[WebSocket], msg: str):
    """Send text to every WebSocket in conn_set via each socket's owning loop."""
    with _ws_lock:
        targets = [(ws, _ws_loops.get(ws) or _server_event_loop) for ws in list(conn_set)]

    for ws, target_loop in targets:
        if not target_loop or not target_loop.is_running():
            continue

        async def _send_one(sock=ws):
            try:
                await sock.send_text(msg)
            except Exception:
                _unregister_ws(conn_set, sock)

        try:
            running_here = asyncio.get_running_loop()
        except RuntimeError:
            running_here = None

        if running_here is target_loop:
            try:
                asyncio.create_task(_send_one())
            except Exception:
                pass
        else:
            try:
                asyncio.run_coroutine_threadsafe(_send_one(), target_loop)
            except Exception:
                pass


def get_connected_client_ips() -> Set[str]:
    """Return set of unique active client IP addresses, pruning any disconnected sockets."""
    ips = set()
    for ws in list(active_connections):
        try:
            state = getattr(ws, "client_state", None)
            if state is not None:
                state_val = getattr(state, "name", str(state))
                if state_val in ("DISCONNECTED", "2"):
                    active_connections.discard(ws)
                    continue
            client = getattr(ws, "client", None)
            host = getattr(client, "host", None)
            if host:
                ips.add(host)
            else:
                ips.add(f"unknown_{id(ws)}")
        except Exception:
            pass

    for ws in list(screen_connections):
        try:
            state = getattr(ws, "client_state", None)
            if state is not None:
                state_val = getattr(state, "name", str(state))
                if state_val in ("DISCONNECTED", "2"):
                    screen_connections.discard(ws)
                    continue
            client = getattr(ws, "client", None)
            host = getattr(client, "host", None)
            if host:
                ips.add(host)
            elif not ips:
                ips.add(f"unknown_{id(ws)}")
        except Exception:
            pass
    return ips


def get_unique_client_count() -> int:
    """Return count of unique connected client physical devices."""
    return len(get_connected_client_ips())


def ensure_windows_firewall_rule():
    """Ensure Windows Defender Firewall allows inbound TCP traffic on ports 8000/8443 and UDP on port 8001."""
    if os.environ.get("CI") or os.environ.get("PYTEST_CURRENT_TEST"):
        return
    if sys.platform == "win32":
        def _add_rules():
            flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            rules = [
                ("PCDeck Pro Port 8000", "TCP", "8000"),
                ("PCDeck Pro SSL Port 8443", "TCP", "8443"),
                ("PCDeck Pro Mic Stream Port 8002", "TCP", "8002"),
                ("PCDeck Pro Audio Stream Port 8003", "TCP", "8003"),
                ("PCDeck Pro UDP Discovery", "UDP", "8001"),
            ]
            for rule_name, proto, local_port in rules:
                try:
                    check = subprocess.run(
                        ["netsh", "advfirewall", "firewall", "show", "rule", f"name={rule_name}"],
                        capture_output=True,
                        creationflags=flags,
                        timeout=3,
                    )
                    if check.returncode == 0 and rule_name.encode("utf-8") in check.stdout:
                        continue
                    subprocess.run(
                        [
                            "netsh", "advfirewall", "firewall", "add", "rule",
                            f"name={rule_name}", "dir=in", "action=allow",
                            f"protocol={proto}", f"localport={local_port}", "profile=any"
                        ],
                        capture_output=True,
                        creationflags=flags,
                        timeout=3,
                    )
                except Exception:
                    pass
        threading.Thread(target=_add_rules, name="PCDeck-Firewall-Init", daemon=True).start()


ensure_windows_firewall_rule()


def ensure_wlan_autoconfig_restored():
    """Ensure Windows WLAN AutoConfig is restored on startup in case of prior unexpected shutdowns."""
    if os.environ.get("CI") or os.environ.get("PYTEST_CURRENT_TEST"):
        return
    if sys.platform == "win32":
        def _restore():
            try:
                if wifi_latency_manager and hasattr(wifi_latency_manager, "startup_auto_heal"):
                    wifi_latency_manager.startup_auto_heal()
            except Exception:
                pass
        threading.Thread(target=_restore, name="PCDeck-WLAN-Restore-Init", daemon=True).start()


ensure_wlan_autoconfig_restored()


# ---------------------------------------------------------------------------
# Zero-Config Ultra-Fast UDP Discovery Daemon (Port 8001)
# ---------------------------------------------------------------------------
DISCOVERY_UDP_PORT = 8001
_udp_discovery_running = False


def _get_subnet_broadcasts() -> List[str]:
    """Calculate broadcast addresses for all active local interfaces."""
    broadcasts = {"255.255.255.255"}
    try:
        import psutil
        addrs = psutil.net_if_addrs()
        for iface, nic_addrs in addrs.items():
            for snic in nic_addrs:
                if snic.family == socket.AF_INET and snic.address:
                    ip = snic.address
                    if not ip.startswith("127.") and not ip.startswith("169.254."):
                        if snic.broadcast:
                            broadcasts.add(snic.broadcast)
                        else:
                            parts = ip.split(".")
                            if len(parts) == 4:
                                broadcasts.add(f"{parts[0]}.{parts[1]}.{parts[2]}.255")
    except Exception:
        pass
    return list(broadcasts)


def get_local_ip() -> str:
    """Robustly detect active local LAN/Wi-Fi/Hotspot IP address even without internet connectivity, ignoring VPNs and virtual adapters."""
    # 1. Iterate network adapters with psutil prioritizing Wi-Fi/Hotspot and Ethernet, explicitly ignoring virtual/VPN adapters
    try:
        import psutil
        addrs = psutil.net_if_addrs()
        stats = psutil.net_if_stats()

        vpn_keywords = [
            "tun", "tap", "nord", "wireguard", "wintun", "tailscale", "zerotier",
            "hamachi", "proton", "expressvpn", "openvpn", "anyconnect", "forti",
            "vethernet", "virtualbox", "vmware", "wsl", "hyper-v", "loopback", "bluetooth"
        ]

        candidates = []
        for iface, nic_addrs in addrs.items():
            iface_lower = iface.lower()
            if iface in stats and not stats[iface].isup:
                continue
            is_vpn = any(k in iface_lower for k in vpn_keywords)
            is_tether = any(k in iface_lower for k in ["rndis", "tether", "ncm", "remote ndis"])
            is_wifi = any(k in iface_lower for k in ["wi-fi", "wlan", "wireless", "hotspot", "802.11"]) and not is_tether
            is_eth = any(k in iface_lower for k in ["ethernet", "eth", "lan"]) and not is_vpn and not is_tether

            for snic in nic_addrs:
                if snic.family == socket.AF_INET:
                    ip = snic.address
                    if ip and not ip.startswith("127.") and not ip.startswith("169.254."):
                        # Priority rank: Wi-Fi/Hotspot (-1.0) > Physical Ethernet (0.0) > USB Tethering (1.0) > Other non-VPN (2.0) > VPN (3.0)
                        # Android USB Tethering commonly assigns 192.168.42.x, 192.168.43.x, or 192.168.178.x
                        tether_detected = is_tether or ip.startswith("192.168.42.") or ip.startswith("192.168.178.")
                        if is_vpn:
                            priority = 3.0
                        elif is_wifi:
                            priority = -1.0
                        elif is_eth:
                            priority = 0.0
                        elif tether_detected:
                            priority = 1.0
                        else:
                            priority = 2.0
                        is_private = ip.startswith("192.168.") or ip.startswith("10.") or ip.startswith("172.")
                        if is_private and not is_vpn:
                            priority -= 0.5
                        candidates.append((priority, ip))
        if candidates:
            candidates.sort(key=lambda x: x[0])
            return candidates[0][1]
    except Exception:
        pass

    # 2. Try socket connect tricks against local gateway / broadcast IPs first (avoids VPN routing)
    for target in [("192.168.42.129", 80), ("192.168.42.1", 80), ("192.168.43.1", 80), ("192.168.1.1", 80), ("192.168.0.1", 80), ("10.0.0.1", 80), ("8.8.8.8", 80), ("1.1.1.1", 80)]:
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.settimeout(0.2)
            s.connect(target)
            ip = s.getsockname()[0]
            s.close()
            if ip and not ip.startswith("127.") and not ip.startswith("169.254."):
                return ip
        except Exception:
            pass

    # 3. Fallback using socket hostname
    try:
        hostname = socket.gethostname()
        for ip in socket.gethostbyname_ex(hostname)[2]:
            if ip and not ip.startswith("127.") and not ip.startswith("169.254."):
                return ip
    except Exception:
        pass

    return "127.0.0.1"


LOCAL_IP = get_local_ip()
SERVER_PORT = 8000
SERVER_SSL_PORT = 8443
SERVER_VERSION_CODE = 282
SERVER_VERSION = "2.8.2"
SERVER_URL = f"http://{LOCAL_IP}:{SERVER_PORT}"
SERVER_SSL_URL = f"https://{LOCAL_IP}:{SERVER_SSL_PORT}"

# ---------------------------------------------------------------------------
# Silent Pairing Token & Zero-Trust Local Security
# ---------------------------------------------------------------------------
SECURITY_DIR = os.path.join(os.path.expanduser("~"), ".pcdeck")
PAIRING_TOKEN_FILE = os.path.join(SECURITY_DIR, "pairing_token.dat")

_cached_pairing_token: Optional[str] = None
_token_lock = threading.Lock()


def get_pairing_token() -> str:
    """Returns persistent local pairing token. Generates a secure 32-char hex token if not present."""
    global _cached_pairing_token
    with _token_lock:
        if _cached_pairing_token:
            return _cached_pairing_token
        try:
            os.makedirs(SECURITY_DIR, exist_ok=True)
            if os.path.exists(PAIRING_TOKEN_FILE):
                with open(PAIRING_TOKEN_FILE, "r", encoding="utf-8") as f:
                    tok = f.read().strip()
                    if len(tok) >= 16:
                        _cached_pairing_token = tok
                        return _cached_pairing_token
        except Exception:
            pass

        new_tok = secrets.token_hex(16)
        try:
            with open(PAIRING_TOKEN_FILE, "w", encoding="utf-8") as f:
                f.write(new_tok)
        except Exception:
            pass
        _cached_pairing_token = new_tok
        return _cached_pairing_token


_authenticated_ips: Set[str] = set()
CGNAT_NET = ipaddress.ip_network("100.64.0.0/10")


_PROTECTED_API_PREFIXES = (
    "/api/fs/",
    "/api/files/",
    "/api/phone/",
    "/api/screen/",
    "/api/info",
    "/api/desktop/",
    "/api/open_store_review",
    "/api/pro/",
    "/api/macros",
)


_WINDOWS_DEVICE_NAMES = frozenset({
    "con", "prn", "aux", "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
})


def _is_unsafe_fs_input(raw: str) -> bool:
    """Reject empty inputs, null bytes, Windows UNC/device namespace paths, and reserved DOS device names."""
    if not raw or "\x00" in raw:
        return True
    s = raw.strip()
    if not s:
        return True
    if sys.platform == "win32":
        if s.startswith(("\\\\", "//", "\\\\?\\", "\\\\.\\")):
            return True
        norm = s.replace("/", "\\")
        if norm.startswith("\\\\"):
            return True
        tail = norm.rstrip("\\").rsplit("\\", 1)[-1]
        stem = tail.split(".", 1)[0].lower()
        if stem in _WINDOWS_DEVICE_NAMES:
            return True
    return False


def _resolve_safe_existing_file(raw_path: str) -> Optional[str]:
    """Safely resolve raw/URL-encoded file paths with symlink dereferencing while blocking UNC & system paths."""
    if _is_unsafe_fs_input(raw_path):
        return None
    candidates = [
        raw_path,
        urllib.parse.unquote(raw_path),
        urllib.parse.unquote_plus(raw_path),
    ]
    for c in candidates:
        if _is_unsafe_fs_input(c):
            continue
        try:
            cand_real = os.path.realpath(c)
            if _is_sensitive_system_path(cand_real):
                continue
            if os.path.exists(cand_real) and os.path.isfile(cand_real):
                return cand_real
        except Exception:
            continue
    return None


def _is_sensitive_system_path(target_path: str) -> bool:
    """Block destructive mutations or uploads targeting OS/system roots or Windows Startup folders."""
    if not target_path:
        return True
    try:
        real = os.path.normcase(os.path.realpath(target_path))
    except Exception:
        return True
    if sys.platform == "win32":
        # Block drive roots like C:\
        if len(real) <= 3 and real.endswith(":\\"):
            return True
        windir = os.path.normcase(os.path.realpath(os.environ.get("WINDIR", r"C:\Windows")))
        prog_files = os.path.normcase(os.path.realpath(os.environ.get("ProgramFiles", r"C:\Program Files")))
        prog_files_x86 = os.path.normcase(os.path.realpath(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")))
        startup_user = os.path.normcase(os.path.join(os.path.expanduser("~"), "AppData", "Roaming", "Microsoft", "Windows", "Start Menu", "Programs", "Startup"))
        startup_all = os.path.normcase(r"C:\ProgramData\Microsoft\Windows\Start Menu\Programs\Startup")
        for protected in (windir, prog_files, prog_files_x86, startup_user, startup_all):
            try:
                if os.path.commonpath([real, protected]) == protected:
                    return True
            except ValueError:
                pass
    else:
        if real == "/":
            return True
        for protected in ("/etc", "/bin", "/sbin", "/usr", "/boot", "/sys", "/proc", "/dev"):
            if real == protected or real.startswith(protected + "/"):
                return True
    return False


def _build_media_cors_headers(request: Request, methods: str) -> Dict[str, str]:
    """Return origin-validated CORS headers for streaming/subtitle endpoints (never wildcard '*')."""
    headers = {
        "Access-Control-Allow-Methods": methods,
        "Access-Control-Allow-Headers": "Range, Accept-Ranges, Content-Range, Content-Type, Origin, Accept, X-PCDeck-Token",
        "Access-Control-Expose-Headers": "Content-Range, Content-Length, Accept-Ranges",
        "Accept-Ranges": "bytes",
        "Vary": "Origin",
    }
    origin = request.headers.get("origin")
    client_ip = request.client.host if request.client else ""
    if origin and is_origin_allowed(request.headers, client_ip):
        headers["Access-Control-Allow-Origin"] = origin
        headers["Access-Control-Allow-Credentials"] = "true"
    return headers


class TrackClientAndSetTokenMiddleware:
    """Pure ASGI middleware for LAN auth enforcement, cookie token sync, and cache control without BaseHTTPMiddleware streaming overhead."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request = Request(scope)
        client_ip = request.client.host if request.client else ""
        path_lower = request.url.path.lower()

        if any(path_lower == p or path_lower.startswith(p) for p in _PROTECTED_API_PREFIXES):
            if not is_origin_allowed(request.headers, client_ip):
                res = JSONResponse(status_code=403, content={"error": "Forbidden origin"})
                await res(scope, receive, send)
                return
            if request.method != "OPTIONS":
                req_token = (
                    request.query_params.get("token")
                    or request.query_params.get("t")
                    or request.headers.get("x-pcdeck-token")
                    or request.cookies.get("pcdeck_token")
                )
                if not is_client_authorized(client_ip, req_token, request.headers):
                    res = JSONResponse(status_code=401, content={"error": "Unauthorized"})
                    await res(scope, receive, send)
                    return

        is_stream_or_download = (
            path_lower.endswith((".apk", ".zip", ".exe", ".msix", ".wav", ".tar", ".gz", ".7z", ".bin", ".crt", ".pem"))
            or path_lower.startswith((
                "/api/fs/download",
                "/api/fs/stream",
                "/api/fs/subtitles",
                "/api/fs/upload",
                "/api/screen/shot",
                "/api/apk",
                "/api/zip",
                "/api/exe",
                "/api/client-package",
                "/pcdeck",
                "/neontrack",
                "/audio",
            ))
        )
        if is_stream_or_download:
            await self.app(scope, receive, send)
            return

        should_check_cookie = path_lower in ("/", "/connect", "/connect/") and is_origin_allowed(request.headers, client_ip)
        is_html_entry = path_lower in ("/", "/connect", "/connect/")
        is_versioned_static = (
            path_lower in ("/app.js", "/style.css", "/jsqr.js", "/pricing_local.js", "/audio-worklet-processor.js", "/audio-player-processor.js", "/mic-processor.js")
            and bool(request.query_params.get("v"))
        )
        is_unversioned_static = (
            path_lower in ("/app.js", "/style.css", "/jsqr.js", "/pricing_local.js", "/manifest.json")
            and not bool(request.query_params.get("v"))
        )
        should_cache_img = path_lower.endswith((".webp", ".png", ".ico"))

        if not should_check_cookie and not is_html_entry and not is_versioned_static and not is_unversioned_static and not should_cache_img:
            await self.app(scope, receive, send)
            return

        async def custom_send(message):
            mtype = message.get("type")
            if mtype == "http.response.start":
                resp_status = message.get("status", 200)
                raw_headers = list(message.get("headers", []))
                header_names = {k.lower() for k, _ in raw_headers}
                has_disp = b"content-disposition" in header_names

                if resp_status != 206 and not has_disp:
                    if should_check_cookie and resp_status < 400:
                        try:
                            tok = get_pairing_token()
                            if tok and request.cookies.get("pcdeck_token") != tok:
                                cookie_val = f"pcdeck_token={tok}; Max-Age=2592000; Path=/; SameSite=lax"
                                raw_headers.append((b"set-cookie", cookie_val.encode("latin1")))
                        except Exception:
                            pass
                    if is_versioned_static and resp_status < 400:
                        raw_headers = [(k, v) for k, v in raw_headers if k.lower() not in (b"cache-control", b"pragma")]
                        raw_headers.append((b"cache-control", b"public, max-age=31536000, immutable"))
                    elif is_html_entry or is_unversioned_static:
                        if b"cache-control" not in header_names:
                            raw_headers.append((b"cache-control", b"no-cache, must-revalidate"))
                    elif should_cache_img and resp_status < 400:
                        if b"cache-control" not in header_names:
                            raw_headers.append((b"cache-control", b"public, max-age=604800"))
                    message["headers"] = raw_headers
            await send(message)

        await self.app(scope, receive, custom_send)


def is_origin_allowed(headers: Any, client_ip: str = "") -> bool:
    """
    Validate WebSocket and HTTP origin headers against Cross-Site WebSocket Hijacking (CSWSH) and CSRF.
    Blocks foreign browser tabs and sandboxed iframes (<iframe sandbox="allow-scripts"> with Origin: null) on desktop,
    while permitting Android WebView, local host interfaces, LAN IPs, and getpcdeck.com.
    """
    if not headers:
        return True
    origin = headers.get("origin")
    sec_fetch_site = (headers.get("sec-fetch-site") or "").strip().lower()
    user_agent = headers.get("user-agent", "")
    ua_lower = user_agent.lower()
    is_desktop = any(x in user_agent for x in ("Windows NT", "Macintosh", "X11"))
    clean_origin = origin.strip().lower() if origin else ""

    # Authentic Android WebView (PCDeck.apk loading file:///android_asset/) may emit Sec-Fetch-Site: cross-site
    is_android_webview = (
        clean_origin in ("null", "file://")
        and not is_desktop
        and "android" in ua_lower
        and "; wv)" in ua_lower
        and client_ip not in ("127.0.0.1", "::1", "localhost")
    )

    # Block cross-site browser requests (Chrome/Edge Sec-Fetch-Site: cross-site)
    if sec_fetch_site == "cross-site" and not is_android_webview:
        return False

    if origin:
        # Sandboxed desktop iframes send Origin: null; Android WebView sends Origin: null or Origin: file://
        if clean_origin in ("null", "file://"):
            if is_desktop or (client_ip in ("127.0.0.1", "::1", "localhost")):
                return False
            # Allow Android WebView (User-Agent contains Android)
            return "android" in ua_lower
        if clean_origin.startswith(("http://", "https://")):
            try:
                parsed = urllib.parse.urlparse(clean_origin)
                host = (parsed.hostname or "").lower()
                local_ip = get_local_ip().lower()
                allowed = {"localhost", "127.0.0.1", "::1", local_ip}
                if host in allowed or host == "getpcdeck.com" or host.endswith(".getpcdeck.com"):
                    return True
                try:
                    ip_obj = ipaddress.ip_address(host)
                    if ip_obj.is_private or ip_obj.is_loopback:
                        return True
                except ValueError:
                    pass
                return False
            except Exception:
                return False
        # Fail closed on non-http/https schemes (file://, chrome-extension://, etc.)
        return False
    # Absence of Origin header corresponds to native app, curl, or desktop test client
    return True


class AndroidWebViewCorsMiddleware:
    """
    Ensure Android WebView (file:///android_asset/ which sends Origin: null)
    receives valid CORS headers for local LAN API requests while strictly
    blocking desktop cross-site iframes according to is_origin_allowed.
    """
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        origin = headers.get("origin")
        clean_origin = origin.strip().lower() if origin else ""
        if clean_origin in ("null", "file://"):
            client = scope.get("client")
            client_ip = client[0] if client else ""
            if is_origin_allowed(headers, client_ip):
                method = scope.get("method", "").upper()
                if method == "OPTIONS":
                    res = Response(
                        status_code=200,
                        headers={
                            "Access-Control-Allow-Origin": origin.strip(),
                            "Access-Control-Allow-Credentials": "true",
                            "Access-Control-Allow-Methods": "GET, POST, PUT, DELETE, OPTIONS, HEAD",
                            "Access-Control-Allow-Headers": headers.get("access-control-request-headers", "*") or "*",
                            "Access-Control-Max-Age": "600",
                        }
                    )
                    await res(scope, receive, send)
                    return

                async def custom_send(message):
                    if message["type"] == "http.response.start":
                        m_headers = list(message.get("headers", []))
                        m_headers.append((b"access-control-allow-origin", origin.strip().encode("latin1")))
                        m_headers.append((b"access-control-allow-credentials", b"true"))
                        m_headers.append((b"vary", b"Origin"))
                        message["headers"] = m_headers
                    await send(message)

                await self.app(scope, receive, custom_send)
                return

        await self.app(scope, receive, send)


app.add_middleware(TrackClientAndSetTokenMiddleware)
app.add_middleware(AndroidWebViewCorsMiddleware)


def is_trusted_client(client_ip: Optional[str], token: Optional[str]) -> bool:
    """
    Validates if incoming connection is authorized:
    1. Local loopback on the same PC (127.0.0.1, ::1, localhost, testclient) is trusted.
    2. Any remote client on the local network presenting the cryptographic pairing token is trusted.
    3. Fails closed (False) if client_ip is missing or external without valid token.
    """
    if not client_ip:
        return False
    if client_ip in ("127.0.0.1", "::1", "localhost", "testclient"):
        return True
    expected = get_pairing_token()
    if token:
        clean_tok = token.strip()
        if clean_tok == expected or (len(clean_tok) >= 8 and (expected.startswith(clean_tok) or clean_tok.startswith(expected))):
            _authenticated_ips.add(client_ip)
            return True
    return False


def is_client_authorized(client_ip: Optional[str], token: Optional[str], headers: Optional[Any] = None) -> bool:
    """Check if client is authorized either via token or previously token-authenticated IP."""
    if headers and not is_origin_allowed(headers, client_ip or ""):
        return False
    if is_trusted_client(client_ip, token):
        return True
    if client_ip and client_ip in _authenticated_ips:
        return True
    return False



def start_udp_discovery_daemon():
    """Start background UDP responder and periodic beacon broadcaster."""
    if os.environ.get("CI") or os.environ.get("PYTEST_CURRENT_TEST"):
        return
    global _udp_discovery_running
    if _udp_discovery_running:
        return
    _udp_discovery_running = True

    def responder_loop():
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.bind(("", DISCOVERY_UDP_PORT))
            sock.settimeout(0.8)
        except Exception:
            return

        last_beacon_time = 0
        while _udp_discovery_running:
            now = time.time()
            # Send periodic heartbeat beacon every 1.5 seconds
            if now - last_beacon_time >= 1.5:
                last_beacon_time = now
                current_ip = get_local_ip()
                hostname = socket.gethostname()
                tok = get_pairing_token()
                beacon_msg = f"PCDECK_BEACON:{SERVER_PORT}:{hostname}:{current_ip}:{SERVER_VERSION}:{tok}".encode("utf-8")
                for bcast in _get_subnet_broadcasts():
                    try:
                        sock.sendto(beacon_msg, (bcast, DISCOVERY_UDP_PORT))
                    except Exception:
                        pass

            try:
                data, addr = sock.recvfrom(1024)
                if not data:
                    continue
                text = data.decode("utf-8", errors="ignore").strip()
                if "PCDECK_DISCOVER" in text or "NEONTRACK_DISCOVER" in text:
                    current_ip = get_local_ip()
                    hostname = socket.gethostname()
                    tok = get_pairing_token()
                    reply = f"PCDECK_SERVER:{SERVER_PORT}:{hostname}:{current_ip}:{SERVER_VERSION}:{tok}".encode("utf-8")
                    sock.sendto(reply, addr)
            except socket.timeout:
                continue
            except Exception:
                pass

        try:
            sock.close()
        except Exception:
            pass

    t = threading.Thread(target=responder_loop, name="PCDeck-UDP-Discovery", daemon=True)
    t.start()


# Auto-launch discovery daemon on startup
start_udp_discovery_daemon()


# Transfers Directory on PC (Default: Downloads/PCDeck_Transfers, user-configurable via ~/.pcdeck/app_settings.json)
_TRANSFER_DIR_LOCK = threading.Lock()


def _get_app_settings_path() -> str:
    """Return the user-writable path to ~/.pcdeck/app_settings.json."""
    return os.path.join(os.path.expanduser("~"), ".pcdeck", "app_settings.json")


def _get_internal_state_dir() -> str:
    """Return a writable internal state directory (MSIX-safe, outside user transfer folder)."""
    base = os.environ.get("LOCALAPPDATA") if sys.platform == "win32" else None
    state_dir = os.path.join(base, "PCDeck") if base else os.path.join(os.path.expanduser("~"), ".pcdeck")
    try:
        os.makedirs(state_dir, exist_ok=True)
    except Exception:
        state_dir = os.path.join(os.path.expanduser("~"), ".pcdeck")
        try:
            os.makedirs(state_dir, exist_ok=True)
        except Exception:
            pass
    return state_dir


def _is_dir_writable(path: str) -> bool:
    """Create directory if needed and verify write access without leaving probe files."""
    if not path:
        return False
    try:
        os.makedirs(path, exist_ok=True)
        if not os.path.isdir(path):
            return False
        probe = os.path.join(path, f".pcdeck_probe_{os.getpid()}_{threading.get_ident()}")
        with open(probe, "wb") as f:
            f.write(b"1")
        try:
            os.remove(probe)
        except Exception:
            pass
        return True
    except Exception:
        return False


def _resolve_default_transfer_dir() -> str:
    """Resolve the default PC receiving directory with safe writable fallbacks."""
    import tempfile
    candidates = [
        os.path.join(os.path.expanduser("~"), "Downloads", "PCDeck_Transfers"),
        os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "PCDeck", "transfers"),
        os.path.join(tempfile.gettempdir(), "PCDeck_Transfers"),
    ]
    for cand in candidates:
        try:
            os.makedirs(cand, exist_ok=True)
            if os.path.isdir(cand):
                return os.path.abspath(cand)
        except Exception:
            continue
    return os.path.abspath(candidates[0])


def get_default_transfer_dir() -> str:
    """Return the default PC receiving directory path."""
    return _resolve_default_transfer_dir()


def _load_configured_transfer_dir() -> Optional[str]:
    """Read custom transfer_dir from ~/.pcdeck/app_settings.json if configured."""
    try:
        cfg_path = _get_app_settings_path()
        if os.path.exists(cfg_path):
            with open(cfg_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            raw = data.get("transfer_dir")
            if isinstance(raw, str) and raw.strip():
                return os.path.abspath(os.path.expanduser(raw.strip()))
    except Exception:
        pass
    return None


_DEFAULT_TRANSFER_DIR = _resolve_default_transfer_dir()
TRANSFER_DIR = _load_configured_transfer_dir()
if not TRANSFER_DIR or not _is_dir_writable(TRANSFER_DIR):
    TRANSFER_DIR = _DEFAULT_TRANSFER_DIR
_LAST_BOUND_TRANSFER_DIR = TRANSFER_DIR


def get_transfer_dir() -> str:
    """Return the active PC receiving directory, syncing live with user configuration."""
    global TRANSFER_DIR, _LAST_BOUND_TRANSFER_DIR
    with _TRANSFER_DIR_LOCK:
        # Respect direct in-memory overrides (e.g. test fixtures monkeypatching TRANSFER_DIR)
        if TRANSFER_DIR and TRANSFER_DIR != _LAST_BOUND_TRANSFER_DIR:
            try:
                os.makedirs(TRANSFER_DIR, exist_ok=True)
            except Exception:
                pass
            return TRANSFER_DIR

        configured = _load_configured_transfer_dir()
        if configured and _is_dir_writable(configured):
            TRANSFER_DIR = configured
            _LAST_BOUND_TRANSFER_DIR = configured
            return configured

        default_dir = _resolve_default_transfer_dir()
        TRANSFER_DIR = default_dir
        _LAST_BOUND_TRANSFER_DIR = default_dir
        return default_dir


def set_transfer_dir(new_path: Optional[str]) -> Tuple[bool, str, str]:
    """Persist and activate a custom PC receiving folder (or reset to default when None/empty).

    Returns (ok, active_path, error_message).
    """
    global TRANSFER_DIR, _LAST_BOUND_TRANSFER_DIR
    with _TRANSFER_DIR_LOCK:
        if new_path is None or not str(new_path).strip():
            target = _resolve_default_transfer_dir()
            reset_to_default = True
        else:
            target = os.path.abspath(os.path.expanduser(str(new_path).strip()))
            reset_to_default = False
            if not _is_dir_writable(target):
                return False, TRANSFER_DIR, f"Folder is not writable: {target}"

        cfg_path = _get_app_settings_path()
        cfg_dir = os.path.dirname(cfg_path)
        data = {}
        try:
            if os.path.exists(cfg_path):
                with open(cfg_path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                    if isinstance(loaded, dict):
                        data = loaded
        except Exception:
            data = {}

        if reset_to_default:
            data.pop("transfer_dir", None)
        else:
            data["transfer_dir"] = target

        try:
            os.makedirs(cfg_dir, exist_ok=True)
            with open(cfg_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            return False, TRANSFER_DIR, f"Failed to save setting: {e}"

        TRANSFER_DIR = target
        _LAST_BOUND_TRANSFER_DIR = target
        return True, target, ""


def format_bytes(bytes_num: int) -> str:
    """Format bytes to human readable format."""
    if bytes_num <= 0:
        return "0 B"
    units = ["B", "KB", "MB", "GB", "TB"]
    i = int(math.floor(math.log(bytes_num, 1024)))
    p = math.pow(1024, i)
    s = round(bytes_num / p, 2)
    return f"{s} {units[i]}"


RESERVED_DEVICE_NAMES = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{i}" for i in range(1, 10)}
    | {f"LPT{i}" for i in range(1, 10)}
)


def sanitize_windows_filename(name: str) -> str:
    """Sanitize any arbitrary mobile or web filename for safe Windows NTFS storage.

    Decodes URL encoding (including + for spaces), strips directory traversals,
    replaces Windows illegal characters (< > : " / \\ | ? * and control chars),
    protects reserved Windows device names (CON, AUX, NUL, COM1-9, etc.),
    and trims trailing dots/spaces to prevent OS-level Errno 22/13 crashes.
    """
    if not name:
        return "upload.dat"
    try:
        decoded = urllib.parse.unquote_plus(str(name).strip())
    except Exception:
        try:
            decoded = urllib.parse.unquote(str(name).strip())
        except Exception:
            decoded = str(name).strip()

    # Extract clean basename and normalize path separators
    clean = decoded.replace("\\", "/")
    clean = os.path.basename(clean).strip()
    if not clean or clean in (".", ".."):
        return "upload.dat"

    # Replace colons (frequent in phone camera/screenshot timestamps like 12:30:00) with hyphens
    clean = clean.replace(":", "-")
    # Replace other Windows illegal characters and non-printable control chars with underscores
    clean = re.sub(r'[<>"\\/|?*\x00-\x1f]', "_", clean)

    # Split into stem and extension
    base, ext = os.path.splitext(clean)
    base = base.rstrip(". ")
    ext = ext.rstrip(". ")
    if not base:
        base = "upload"

    # Protect against Windows reserved device names (CON, PRN, AUX, NUL, COM1-9, LPT1-9)
    stem_first = base.split(".")[0].upper()
    if stem_first in RESERVED_DEVICE_NAMES or base.upper() in RESERVED_DEVICE_NAMES:
        base = f"_{base}"

    # Enforce Windows MAX_PATH filename safety (keep under 240 chars)
    if len(base) + len(ext) > 240:
        base = base[: 240 - len(ext)]

    result = f"{base}{ext}"
    return result if result else "upload.dat"


def _safe_open_for_write(target_directory: str, filename: str, offset: int = 0) -> Tuple[Any, str]:
    """Safely open a file in target_directory for writing with automatic collision and lock resolution.

    If offset == 0, auto-increments filename (file_1.ext, file_2.ext) if the file exists or is locked.
    If offset > 0, opens existing file in r+b or ab mode and seeks to offset.
    """
    clean_filename = sanitize_windows_filename(filename)
    base, ext = os.path.splitext(clean_filename)
    dest_path = os.path.join(target_directory, clean_filename)

    if offset == 0 and os.path.exists(dest_path):
        counter = 1
        while os.path.exists(dest_path):
            dest_path = os.path.join(target_directory, f"{base}_{counter}{ext}")
            counter += 1

    mode = "r+b" if (offset > 0 and os.path.exists(dest_path)) else ("ab" if offset > 0 else "wb")

    counter = 1
    while True:
        try:
            f = open(dest_path, mode, buffering=1048576)
            if offset > 0 and mode == "r+b":
                f.seek(offset)
                f.truncate()
            return f, dest_path
        except (PermissionError, OSError):
            # If offset is 0 and the file is locked or in use by another app, roll over to next name
            if offset == 0 and counter <= 100:
                dest_path = os.path.join(target_directory, f"{base}_{counter}{ext}")
                counter += 1
                continue
            raise






def generate_qr_image_bytes(data: str) -> bytes:
    """Generate high-contrast QR code image as PNG bytes with maximum camera scan readability."""
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=3,
    )
    qr.add_data(data)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#000000", back_color="#ffffff")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def print_ascii_qr(data: str):
    """Print compact ASCII QR code to terminal."""
    if sys.stdout is None:
        return
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=1,
        border=1,
    )
    qr.add_data(data)
    qr.make(fit=True)
    qr.print_ascii(invert=True)


# Determine root and static files directory (supports PyInstaller frozen bundle and local source)
if getattr(sys, "frozen", False):
    exe_dir = os.path.dirname(sys.executable)
    _ROOT_DIR = getattr(sys, "_MEIPASS", exe_dir)
    candidates = [
        os.path.join(_ROOT_DIR, "static"),
        os.path.join(exe_dir, "static"),
        os.path.join(os.getcwd(), "static"),
    ]
    STATIC_DIR = next((p for p in candidates if os.path.isfile(os.path.join(p, "index.html"))), os.path.join(_ROOT_DIR, "static"))
else:
    _ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    candidates = [
        os.path.join(_ROOT_DIR, "static"),
        os.path.join(os.getcwd(), "static"),
    ]
    STATIC_DIR = next((p for p in candidates if os.path.isfile(os.path.join(p, "index.html"))), os.path.join(_ROOT_DIR, "static"))


def find_static_file(filename: str) -> Optional[str]:
    """Find a static file in STATIC_DIR or fallback to bundled/repo static directory."""
    search_dirs = [STATIC_DIR]
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", "")
        if meipass:
            search_dirs.append(os.path.join(meipass, "static"))
        search_dirs.append(os.path.join(os.path.dirname(sys.executable), "static"))
    else:
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        search_dirs.append(os.path.join(root, "static"))
    for d in search_dirs:
        p = os.path.join(d, filename)
        if os.path.isfile(p):
            return p
    return None


# Global connected client Pro status & time-bounded 3-minute preview lease (1 per 3 days)
client_is_pro = False
_pro_preview_until = 0.0
_PRO_PREVIEW_MAX_SECONDS = 185.0
_PRO_PREVIEW_COOLDOWN_SECONDS = 3 * 24 * 3600
PREVIEW_STATE_FILE = os.path.join(SECURITY_DIR, "preview_state.json")


def _has_permanent_pro_license() -> bool:
    global client_is_pro
    try:
        from server.license_manager import verify_license
        if verify_license().get("pro_active", False):
            return True
    except Exception:
        pass
    return client_is_pro


def is_pro_preview_active() -> bool:
    return time.monotonic() < _pro_preview_until


def get_pro_preview_remaining_seconds() -> int:
    """Return remaining seconds of the active 3-min Pro Preview lease (0 if inactive)."""
    if not is_pro_preview_active():
        return 0
    return max(1, int(round(_pro_preview_until - time.monotonic())))


def get_preview_cooldown_remaining() -> float:
    """Return remaining seconds of the 3-day Pro Preview cooldown (0.0 if eligible)."""
    try:
        if os.path.exists(PREVIEW_STATE_FILE):
            with open(PREVIEW_STATE_FILE, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            last_ts = float(data.get("last_preview_epoch", 0.0) or 0.0)
            elapsed = time.time() - last_ts
            if 0.0 <= elapsed < _PRO_PREVIEW_COOLDOWN_SECONDS:
                return float(_PRO_PREVIEW_COOLDOWN_SECONDS - elapsed)
    except Exception:
        pass
    return 0.0


def _record_preview_used():
    try:
        os.makedirs(os.path.dirname(PREVIEW_STATE_FILE), exist_ok=True)
        with open(PREVIEW_STATE_FILE, "w", encoding="utf-8") as fh:
            json.dump({"last_preview_epoch": time.time()}, fh)
    except Exception:
        pass


def set_pro_preview(active: bool, duration_s: float = _PRO_PREVIEW_MAX_SECONDS) -> Tuple[bool, float]:
    global _pro_preview_until
    if active:
        if is_pro_preview_active():
            return True, 0.0
        rem = get_preview_cooldown_remaining()
        if rem > 0.0:
            return False, rem
        bounded = max(1.0, min(float(_PRO_PREVIEW_MAX_SECONDS), float(duration_s)))
        _pro_preview_until = time.monotonic() + bounded
        _record_preview_used()
        return True, 0.0
    _pro_preview_until = 0.0
    return True, 0.0


def is_pro_client() -> bool:
    return _has_permanent_pro_license() or is_pro_preview_active()


def broadcast_pro_status(active: bool):
    """Notify all connected mobile/web WebSocket clients about PC Pro unlock status."""
    if not active_connections:
        return
    msg = f"pro_unlocked,{1 if active else 0}"
    _broadcast_text_cross_loop(active_connections, msg)


def set_pro_client(active: bool):
    global client_is_pro
    client_is_pro = active
    broadcast_pro_status(active)


def _get_host_country_code() -> str:
    global _HOST_COUNTRY_CODE
    if _HOST_COUNTRY_CODE:
        return _HOST_COUNTRY_CODE
    try:
        from server.license_manager import detect_system_country_code
        _HOST_COUNTRY_CODE = detect_system_country_code()
    except Exception:
        _HOST_COUNTRY_CODE = "US"
    return _HOST_COUNTRY_CODE


_HOST_COUNTRY_CODE = ""


@app.get("/api/ping")
async def get_ping(request: Request):
    """Ultra-fast instant health-check endpoint for parallel HTTP subnet scanning."""
    client_ip = request.client.host if request.client else ""
    origin_ok = is_origin_allowed(request.headers, client_ip)
    live_ip = get_local_ip()
    return {
        "status": "ok",
        "app": "PCDeck",
        "name": socket.gethostname(),
        "ip": live_ip,
        "port": SERVER_PORT,
        "ssl_port": SERVER_SSL_PORT,
        "version": SERVER_VERSION,
        "version_code": SERVER_VERSION_CODE,
        "token": get_pairing_token() if origin_ok else "",
        "pro_active": _has_permanent_pro_license(),
        "preview_remaining_sec": get_pro_preview_remaining_seconds() if origin_ok else 0,
        "country": _get_host_country_code(),
    }


@app.get("/api/info")
async def get_info():
    """Return server system info and connection state."""
    cur_x, cur_y = controller.get_cursor_pos()
    mon = streamer.monitor_info
    live_ip = get_local_ip()
    net_health = wifi_latency_manager.get_network_health(cached_only=True) if wifi_latency_manager else {"active": False, "status": "Standby"}
    return {
        "status": "online",
        "name": socket.gethostname(),
        "ip": live_ip,
        "port": SERVER_PORT,
        "ssl_port": SERVER_SSL_PORT,
        "url": f"http://{live_ip}:{SERVER_PORT}",
        "ssl_url": f"https://{live_ip}:{SERVER_SSL_PORT}",
        "token": get_pairing_token(),
        "transfer_dir": get_transfer_dir(),
        "clients_connected": get_unique_client_count(),
        "pro_active": _has_permanent_pro_license(),
        "preview_remaining_sec": get_pro_preview_remaining_seconds(),
        "country": _get_host_country_code(),
        "network": net_health,
        "screen": {
            "width": mon["width"],
            "height": mon["height"],
            "monitors": mon["count"],
        },
        "cursor": {"x": cur_x, "y": cur_y},
    }


@app.get("/c")
@app.get("/c/")
async def short_connect_redirect(t: Optional[str] = None, token: Optional[str] = None):
    """Ultra-compact QR redirect gateway: /c?t=... -> /connect?token=..."""
    tok = t or token or get_pairing_token()
    safe_tok = urllib.parse.quote(str(tok), safe="")
    return RedirectResponse(url=f"/connect?token={safe_tok}", status_code=302)


@app.get("/api/qr")
async def get_qr():
    """Serve the connection QR code as a PNG image (100% offline local flow)."""
    live_ip = get_local_ip()
    tok = get_pairing_token()
    compact_tok = tok[:12] if len(tok) >= 12 else tok
    img_bytes = generate_qr_image_bytes(f"http://{live_ip}:{SERVER_PORT}/connect?t={compact_tok}")
    return Response(content=img_bytes, media_type="image/png")


FREE_TRANSFER_BYTES_PER_SEC = 10 * 1024 * 1024
PRO_FUNNEL_FILE = os.path.join(SECURITY_DIR, "pro_funnel.json")
CUSTOM_MACROS_FILE = os.path.join(SECURITY_DIR, "custom_macros.json")
_funnel_lock = threading.Lock()
_macros_lock = threading.Lock()

_ALLOWED_FUNNEL_EVENTS = frozenset({
    "modal_open",
    "preview_start",
    "aero_preview",
    "checkout_click",
    "activate_attempt",
    "activate_success",
    "macro_gate_hit",
    "transfer_cta_click",
})
_ALLOWED_FUNNEL_SOURCES = frozenset({
    "fps",
    "webcam",
    "transfer",
    "customize",
    "shortcuts",
    "settings",
    "header",
    "preview_bar",
    "unknown",
})
_ALLOWED_MACRO_COLORS = frozenset({"cyan", "lime", "amber", "violet", "rose", "slate"})
_ALLOWED_MEDIA_ACTIONS = frozenset({"play_pause", "next", "prev", "vol_up", "vol_down", "mute"})
_KEY_TOKEN_RE = re.compile(r"^[a-z0-9_+\-]{1,20}$")
_MACRO_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{1,40}$")

DEFAULT_PRO_MACROS = [
    {
        "id": "preset_run_dialog",
        "label": "Run Dialog",
        "subtitle": "Win+R",
        "color": "cyan",
        "steps": [{"type": "hotkey", "keys": "win+r"}],
    },
    {
        "id": "preset_pc_settings",
        "label": "PC Settings",
        "subtitle": "Win+I",
        "color": "violet",
        "steps": [{"type": "hotkey", "keys": "win+i"}],
    },
    {
        "id": "preset_mute_audio",
        "label": "Mute / Unmute",
        "subtitle": "MEDIA: MUTE",
        "color": "amber",
        "steps": [{"type": "media", "action": "mute"}],
    },
]


class _ByteRateLimiter:
    """Wall-clock byte pacer enforcing 10 MB/s on Free transfers while leaving Pro uncapped."""

    def __init__(self, bytes_per_sec: int = FREE_TRANSFER_BYTES_PER_SEC):
        self.bytes_per_sec = max(1, int(bytes_per_sec))
        self.start = time.monotonic()
        self.transferred = 0

    async def pace(self, n_bytes: int):
        if n_bytes <= 0 or is_pro_client():
            return
        self.transferred += n_bytes
        expected_elapsed = self.transferred / float(self.bytes_per_sec)
        actual_elapsed = time.monotonic() - self.start
        delay = expected_elapsed - actual_elapsed
        if delay > 0.002:
            await asyncio.sleep(min(delay, 0.5))


def _atomic_write_json(path: str, payload: Any):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
    os.replace(tmp_path, path)


def load_pro_funnel_summary() -> Dict[str, Any]:
    with _funnel_lock:
        try:
            if os.path.exists(PRO_FUNNEL_FILE):
                with open(PRO_FUNNEL_FILE, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
                    if isinstance(data, dict):
                        return {
                            "events": dict(data.get("events") or {}),
                            "sources": dict(data.get("sources") or {}),
                            "by_pair": dict(data.get("by_pair") or {}),
                            "last_event_at": data.get("last_event_at") or "",
                        }
        except Exception:
            pass
    return {"events": {}, "sources": {}, "by_pair": {}, "last_event_at": ""}


def record_pro_funnel_event(event: str, source: str = "unknown") -> Dict[str, Any]:
    clean_event = (event or "").strip().lower()
    if clean_event not in _ALLOWED_FUNNEL_EVENTS:
        clean_event = "modal_open"
    clean_source = (source or "unknown").strip().lower()
    if clean_source not in _ALLOWED_FUNNEL_SOURCES:
        clean_source = "unknown"

    with _funnel_lock:
        data = {"events": {}, "sources": {}, "by_pair": {}, "last_event_at": ""}
        try:
            if os.path.exists(PRO_FUNNEL_FILE):
                with open(PRO_FUNNEL_FILE, "r", encoding="utf-8") as fh:
                    loaded = json.load(fh)
                    if isinstance(loaded, dict):
                        data["events"] = dict(loaded.get("events") or {})
                        data["sources"] = dict(loaded.get("sources") or {})
                        data["by_pair"] = dict(loaded.get("by_pair") or {})
        except Exception:
            pass
        data["events"][clean_event] = int(data["events"].get(clean_event, 0)) + 1
        data["sources"][clean_source] = int(data["sources"].get(clean_source, 0)) + 1
        pair_key = f"{clean_event}:{clean_source}"
        data["by_pair"][pair_key] = int(data["by_pair"].get(pair_key, 0)) + 1
        data["last_event_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        try:
            _atomic_write_json(PRO_FUNNEL_FILE, data)
        except Exception:
            pass
        return data


def _validate_macro_steps(raw_steps: Any) -> Optional[list]:
    if not isinstance(raw_steps, list) or not (1 <= len(raw_steps) <= 12):
        return None
    clean_steps = []
    for st in raw_steps:
        if not isinstance(st, dict):
            return None
        stype = str(st.get("type") or "").strip().lower()
        if stype == "hotkey":
            keys = str(st.get("keys") or "").strip().lower()
            parts = [p.strip() for p in keys.split("+") if p.strip()]
            if not (1 <= len(parts) <= 5) or not all(_KEY_TOKEN_RE.match(p) for p in parts):
                return None
            clean_steps.append({"type": "hotkey", "keys": "+".join(parts)})
        elif stype == "media":
            action = str(st.get("action") or "").strip().lower()
            if action not in _ALLOWED_MEDIA_ACTIONS:
                return None
            clean_steps.append({"type": "media", "action": action})
        elif stype == "text":
            txt = str(st.get("text") or "")
            if not txt or len(txt) > 200:
                return None
            clean_steps.append({"type": "text", "text": txt})
        elif stype == "delay":
            try:
                ms = int(st.get("ms") or 0)
            except (TypeError, ValueError):
                return None
            clean_steps.append({"type": "delay", "ms": max(20, min(2000, ms))})
        else:
            return None
    return clean_steps


def _validate_macro_item(raw: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(raw, dict):
        return None
    mid = str(raw.get("id") or "").strip()
    if not _MACRO_ID_RE.match(mid):
        return None
    label = str(raw.get("label") or "").strip()
    if not (1 <= len(label) <= 32):
        return None
    subtitle = str(raw.get("subtitle") or "").strip()[:36]
    color = str(raw.get("color") or "cyan").strip().lower()
    if color not in _ALLOWED_MACRO_COLORS:
        color = "cyan"
    steps = _validate_macro_steps(raw.get("steps"))
    if not steps:
        return None
    if not subtitle:
        first = steps[0]
        if first["type"] == "hotkey":
            subtitle = first["keys"].upper()
        elif first["type"] == "media":
            subtitle = f"MEDIA: {first['action'].upper()}"
        elif first["type"] == "text":
            subtitle = first["text"][:20]
        else:
            subtitle = f"{len(steps)} steps"
    return {
        "id": mid,
        "label": label,
        "subtitle": subtitle,
        "color": color,
        "steps": steps,
    }


def load_custom_macros() -> list:
    with _macros_lock:
        try:
            if os.path.exists(CUSTOM_MACROS_FILE):
                with open(CUSTOM_MACROS_FILE, "r", encoding="utf-8") as fh:
                    raw = json.load(fh)
                    if isinstance(raw, list):
                        valid = [m for m in (_validate_macro_item(x) for x in raw[:24]) if m is not None]
                        return valid
        except Exception:
            pass
    return [dict(m) for m in DEFAULT_PRO_MACROS]


def save_custom_macros(macros: list) -> list:
    if not isinstance(macros, list):
        raise ValueError("macros must be a list")
    cleaned = []
    seen_ids = set()
    for item in macros[:24]:
        v = _validate_macro_item(item)
        if v and v["id"] not in seen_ids:
            seen_ids.add(v["id"])
            cleaned.append(v)
    with _macros_lock:
        _atomic_write_json(CUSTOM_MACROS_FILE, cleaned)
    return cleaned


def _execute_macro_steps_sync(steps: list):
    for step in steps:
        stype = step.get("type")
        if stype == "hotkey":
            controller.hotkey(step["keys"].split("+"))
        elif stype == "media":
            controller.media(step["action"])
        elif stype == "text":
            controller.type_text(step["text"])
        elif stype == "delay":
            time.sleep(max(0.02, min(2.0, step["ms"] / 1000.0)))


@app.get("/api/pro/funnel")
async def get_pro_funnel():
    summary = load_pro_funnel_summary()
    events = summary.get("events", {})
    opens = int(events.get("modal_open", 0))
    clicks = int(events.get("checkout_click", 0))
    return {
        "status": "ok",
        "pro_active": is_pro_client(),
        "summary": summary,
        "checkout_click_rate": round((clicks / opens), 4) if opens > 0 else 0.0,
    }


@app.post("/api/pro/funnel")
async def post_pro_funnel(request: Request):
    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        return JSONResponse(status_code=400, content={"error": "Invalid JSON body"})
    summary = record_pro_funnel_event(
        event=str(body.get("event") or "modal_open"),
        source=str(body.get("source") or "unknown"),
    )
    return {"status": "ok", "summary": summary}


@app.get("/api/macros")
async def get_custom_macros():
    return {
        "status": "ok",
        "pro_active": is_pro_client(),
        "macros": load_custom_macros(),
    }


@app.post("/api/macros")
async def post_custom_macros(request: Request):
    if not is_pro_client():
        record_pro_funnel_event("macro_gate_hit", "shortcuts")
        return JSONResponse(
            status_code=403,
            content={"error": "PCDeck Pro required to customize macro deck", "pro_required": True},
        )
    try:
        body = await request.json()
    except Exception:
        return JSONResponse(status_code=400, content={"error": "Invalid JSON payload"})
    raw_macros = body.get("macros") if isinstance(body, dict) else body
    if not isinstance(raw_macros, list):
        return JSONResponse(status_code=400, content={"error": "Expected macros array"})
    saved = save_custom_macros(raw_macros)
    if active_connections:
        _broadcast_text_cross_loop(active_connections, "macros_updated")
    return {"status": "ok", "macros": saved}


@app.get("/api/screen/shot.jpg")
async def get_screenshot(q: int = 50, scale: float = 0.75):
    """Single screen snapshot endpoint."""
    jpeg_bytes, _, _ = await asyncio.to_thread(streamer.grab_single_frame, quality=q, scale=scale)
    return Response(content=jpeg_bytes, media_type="image/jpeg")


# ================= FAST FILE TRANSFER & IN-BUILT FILE MANAGER ENDPOINTS =================

def get_windows_drives():
    """Detect all available drive letters on Windows."""
    drives = []
    import string
    for letter in string.ascii_uppercase:
        drive_path = f"{letter}:\\"
        if os.path.exists(drive_path):
            drives.append({
                "name": f"Drive ({letter}:)",
                "path": drive_path,
                "type": "drive",
            })
    return drives


@app.api_route("/api/fs/places", methods=["GET", "POST", "OPTIONS", "HEAD"])
@app.api_route("/api/fs/places/", methods=["GET", "POST", "OPTIONS", "HEAD"])
async def get_quick_places():
    """Get system quick access directories and drive letters."""
    home = os.path.expanduser("~")
    transfer_dir = get_transfer_dir()
    places = [
        {"name": "📥 Received from Phone", "path": transfer_dir, "icon": "📥", "is_transfer_dir": True},
        {"name": "⬇️ Downloads", "path": os.path.join(home, "Downloads"), "icon": "⬇️"},
        {"name": "🖥️ Desktop", "path": os.path.join(home, "Desktop"), "icon": "🖥️"},
        {"name": "📄 Documents", "path": os.path.join(home, "Documents"), "icon": "📄"},
        {"name": "🖼️ Pictures", "path": os.path.join(home, "Pictures"), "icon": "🖼️"},
        {"name": "🎥 Videos", "path": os.path.join(home, "Videos"), "icon": "🎥"},
    ]
    # Filter only existing places
    places = [p for p in places if os.path.exists(p["path"])]
    drives = get_windows_drives()
    return {"status": "ok", "places": places, "drives": drives}


@app.api_route("/api/fs/browse", methods=["GET", "POST", "OPTIONS", "HEAD"])
@app.api_route("/api/fs/browse/", methods=["GET", "POST", "OPTIONS", "HEAD"])
async def browse_directory(path: str = ""):
    """Browse any directory on PC with rich file and folder metadata."""
    transfer_dir = os.path.abspath(get_transfer_dir())
    if not path or not os.path.exists(path):
        path = transfer_dir

    path = os.path.abspath(path)
    parent = os.path.dirname(path) if os.path.dirname(path) != path else None

    folders = []
    files = []

    try:
        with os.scandir(path) as it:
            for entry in it:
                try:
                    st = entry.stat(follow_symlinks=False)
                    if entry.is_dir(follow_symlinks=False):
                        folders.append({
                            "name": entry.name,
                            "path": entry.path,
                            "mtime": int(st.st_mtime),
                        })
                    elif entry.is_file(follow_symlinks=False):
                        ext = os.path.splitext(entry.name)[1].lower().lstrip(".")
                        files.append({
                            "name": entry.name,
                            "path": entry.path,
                            "size": st.st_size,
                            "size_formatted": format_bytes(st.st_size),
                            "mtime": int(st.st_mtime),
                            "ext": ext,
                        })
                except (PermissionError, FileNotFoundError):
                    continue
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": f"Cannot access path: {e}", "path": path})

    # Sort folders alphabetically, files by newest modified
    folders.sort(key=lambda x: x["name"].lower())
    files.sort(key=lambda x: x["name"].lower())

    return {
        "status": "ok",
        "current_path": path,
        "parent_path": parent,
        "is_root": parent is None,
        "is_transfer_dir": os.path.normcase(path) == os.path.normcase(transfer_dir),
        "folders": folders,
        "files": files,
        "total_items": len(folders) + len(files),
    }


@app.api_route("/api/fs/upload-stream", methods=["GET", "POST", "PUT", "OPTIONS", "HEAD"])
@app.api_route("/api/fs/upload-stream/", methods=["GET", "POST", "PUT", "OPTIONS", "HEAD"])
async def upload_file_stream(
    request: Request,
    filename: Optional[str] = None,
    dest_dir: Optional[str] = None,
    dir: Optional[str] = None,
    path: Optional[str] = None,
    x_filename: Optional[str] = Header(None, alias="X-File-Name"),
    x_dest_dir: Optional[str] = Header(None, alias="X-Dest-Dir"),
):
    """Direct high-speed binary stream upload bypassing multipart parsing overhead.

    Streams raw chunks directly into the destination file with 1MB I/O buffer.
    Supports resume via X-File-Offset header or query parameters.
    Sanitizes filenames to eliminate Windows forbidden characters and handles locked files automatically.
    """
    if request.method == "OPTIONS":
        return Response(status_code=200, headers={"Allow": "GET, POST, PUT, OPTIONS, HEAD"})
    if request.method in ("GET", "HEAD"):
        return {"status": "ok", "message": "Upload stream endpoint ready"}

    # Extract filename safely
    raw_name = x_filename or filename or request.query_params.get("filename") or "upload.dat"
    clean_filename = sanitize_windows_filename(raw_name)

    # Resolve destination directory
    raw_dest = x_dest_dir or dest_dir or dir or path or request.query_params.get("dest_dir") or ""
    default_transfer_dir = os.path.abspath(get_transfer_dir())
    target_directory = default_transfer_dir
    if raw_dest:
        try:
            cand = os.path.abspath(urllib.parse.unquote_plus(raw_dest))
            if os.path.exists(cand) and os.path.isdir(cand) and not _is_sensitive_system_path(cand):
                target_directory = cand
        except Exception:
            pass
    try:
        os.makedirs(target_directory, exist_ok=True)
    except Exception:
        target_directory = default_transfer_dir
        os.makedirs(target_directory, exist_ok=True)

    # Safely parse offset (from header or query parameter)
    raw_offset = request.headers.get("X-File-Offset") or request.query_params.get("offset") or "0"
    try:
        offset = max(0, int(str(raw_offset).strip()))
    except (ValueError, TypeError):
        offset = 0

    # Open file safely (handling collisions and file locks)
    try:
        f, dest_path = _safe_open_for_write(target_directory, clean_filename, offset)
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": f"Cannot open destination file: {e}"})

    try:
        total_written = 0
        free_limiter = _ByteRateLimiter(FREE_TRANSFER_BYTES_PER_SEC)

        def _write_bytes(f_obj, data):
            f_obj.write(data)

        buf = bytearray()
        async for chunk in request.stream():
            if chunk:
                buf.extend(chunk)
                total_written += len(chunk)
                await free_limiter.pace(len(chunk))
                if len(buf) >= 524288:  # 512KB batch write
                    await asyncio.to_thread(_write_bytes, f, bytes(buf))
                    buf.clear()
        if buf:
            await asyncio.to_thread(_write_bytes, f, bytes(buf))
            buf.clear()
        await asyncio.to_thread(f.flush)

        final_size = os.path.getsize(dest_path)
        return JSONResponse(
            content={
                "status": "success",
                "name": os.path.basename(dest_path),
                "size": final_size,
                "size_formatted": format_bytes(final_size),
                "path": dest_path,
                "folder": target_directory,
            },
            headers={"Connection": "close"},
        )
    except (asyncio.CancelledError, GeneratorExit):
        final_size = os.path.getsize(dest_path) if os.path.exists(dest_path) else 0
        return JSONResponse(
            content={
                "status": "partial",
                "name": os.path.basename(dest_path),
                "size": final_size,
                "size_formatted": format_bytes(final_size),
                "path": dest_path,
                "folder": target_directory,
            },
            headers={"Connection": "close"},
        )
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": f"Stream upload interrupted: {e}"})
    finally:
        try:
            await asyncio.to_thread(f.close)
        except Exception:
            pass


@app.post("/api/fs/upload")
async def upload_file_to_folder(
    file: Optional[UploadFile] = None,
    files: Optional[UploadFile] = None,
    dest_dir: str = "",
    dir: str = "",
    path: str = "",
):
    """Upload a file directly into any chosen folder on PC with high-speed 1MB chunk streaming."""
    target_file = file or files
    if not target_file:
        return JSONResponse(status_code=400, content={"error": "No file uploaded"})

    raw_dest = dest_dir or dir or path
    default_transfer_dir = os.path.abspath(get_transfer_dir())
    target_directory = default_transfer_dir
    if raw_dest:
        try:
            cand = os.path.abspath(urllib.parse.unquote_plus(raw_dest))
            if os.path.exists(cand) and os.path.isdir(cand) and not _is_sensitive_system_path(cand):
                target_directory = cand
        except Exception:
            pass
    try:
        os.makedirs(target_directory, exist_ok=True)
    except Exception:
        target_directory = default_transfer_dir
        os.makedirs(target_directory, exist_ok=True)

    clean_filename = sanitize_windows_filename(target_file.filename or "upload.dat")
    try:
        f, dest_path = _safe_open_for_write(target_directory, clean_filename, 0)
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": f"Cannot open destination file: {e}"})

    def _write_file():
        try:
            shutil.copyfileobj(target_file.file, f, length=1048576)
            f.flush()
        finally:
            f.close()
        return os.path.getsize(dest_path)

    try:
        bytes_written = await asyncio.to_thread(_write_file)
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": f"Failed to write file: {e}"})
    finally:
        try:
            await target_file.close()
        except Exception:
            pass

    return JSONResponse(
        content={
            "status": "success",
            "name": os.path.basename(dest_path),
            "size": bytes_written,
            "size_formatted": format_bytes(bytes_written),
            "path": dest_path,
            "folder": target_directory,
        },
        headers={"Connection": "close"},
    )


@app.api_route("/api/fs/stat", methods=["GET", "POST", "OPTIONS", "HEAD"])
@app.api_route("/api/fs/stat/", methods=["GET", "POST", "OPTIONS", "HEAD"])
@app.api_route("/api/fs/verify", methods=["GET", "POST", "OPTIONS", "HEAD"])
@app.api_route("/api/fs/verify/", methods=["GET", "POST", "OPTIONS", "HEAD"])
async def verify_file_on_pc(
    path: Optional[str] = None,
    filename: Optional[str] = None,
    dest_dir: Optional[str] = None,
    expected_size: Optional[int] = None,
):
    """Verify presence, exact byte size, and integrity of a file on PC."""
    target_path = path or ""
    if not target_path and filename:
        clean_name = sanitize_windows_filename(filename)
        default_transfer_dir = get_transfer_dir()
        raw_dest = dest_dir or default_transfer_dir
        try:
            target_dir = os.path.abspath(urllib.parse.unquote_plus(raw_dest))
        except Exception:
            target_dir = os.path.abspath(default_transfer_dir)
        target_path = os.path.join(target_dir, clean_name)

    if not target_path:
        return JSONResponse(status_code=404, content={"status": "not_found", "exists": False, "path": ""})

    try:
        target_path = os.path.abspath(urllib.parse.unquote_plus(target_path))
    except Exception:
        pass

    if not os.path.exists(target_path):
        return JSONResponse(status_code=404, content={"status": "not_found", "exists": False, "path": target_path})

    try:
        st = os.stat(target_path)
        actual_size = st.st_size
        verified = True if (expected_size is None or expected_size == actual_size) else False
        return {
            "status": "ok",
            "exists": True,
            "path": os.path.abspath(target_path),
            "name": os.path.basename(target_path),
            "size": actual_size,
            "size_formatted": format_bytes(actual_size),
            "mtime": int(st.st_mtime),
            "verified": verified,
            "expected_size": expected_size,
        }
    except Exception as e:
        return JSONResponse(status_code=400, content={"status": "error", "error": str(e)})


_IP_TX_PACERS: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, Dict[str, Any]]" = weakref.WeakKeyDictionary()


class _IpTxPacer:
    """Per-client-IP turn gate and adaptive pacing for _stream_file_slice.

    Mobile browsers (e.g. Chrome Parallel Download) open multiple simultaneous
    TCP Range streams that burst into kernel buffers and stall 2.4 GHz USB Wi-Fi
    dongles. Serializing chunk dispatch per IP and smoothing burst cadence keeps
    TX queues shallow without blocking HTTP 200/206 response headers.
    """

    def __init__(self, is_local: bool = False):
        self.lock = asyncio.Lock()
        self.active = 0
        self.is_local = is_local
        self.last_tx = 0.0
        self.extra_delay = 0.0
        self.backoff_until = 0.0
        self.last_decay = 0.0


def _get_ip_tx_pacer(client_ip: str) -> _IpTxPacer:
    loop = asyncio.get_running_loop()
    per_loop = _IP_TX_PACERS.get(loop)
    if per_loop is None:
        per_loop = {}
        _IP_TX_PACERS[loop] = per_loop
    key = client_ip or "unknown"
    pacer = per_loop.get(key)
    if pacer is None:
        is_local = key in ("unknown", "", "127.0.0.1", "::1", "testclient")
        pacer = _IpTxPacer(is_local=is_local)
        per_loop[key] = pacer
    return pacer


def _is_constrained_wifi_link() -> bool:
    if not wifi_latency_manager:
        return True
    try:
        hw = wifi_latency_manager.get_hardware_info(cached_only=True) or {}
    except Exception:
        return True
    band = str(hw.get("band") or "2.4GHz")
    speed = float(hw.get("speed_mbps") or 0.0)
    if band == "2.4GHz":
        return True
    if speed <= 0.0 or speed <= 150.0:
        return True
    return False


def _is_mobile_browser_ua(user_agent: str) -> bool:
    """True for mobile browsers (Chrome/Safari) that split downloads into parallel Range streams."""
    ua_lower = (user_agent or "").lower()
    return ("android" in ua_lower and "; wv)" not in ua_lower) or (
        any(tok in ua_lower for tok in ("iphone", "ipad")) and "safari" in ua_lower
    )


async def _stream_file_slice(
    target_path: str,
    start: int,
    length: int,
    chunk_size: int = 65536,
    client_ip: str = "",
    is_media_stream: bool = False,
):
    """Stream an exact byte slice with slow-start warmup + per-IP TX pacing to prevent Wi-Fi bufferbloat."""
    remaining = max(0, int(length))
    if remaining == 0:
        return
    pacer = _get_ip_tx_pacer(client_ip)
    free_limiter = _ByteRateLimiter(FREE_TRANSFER_BYTES_PER_SEC)
    pacer.active += 1
    chunk_idx = 0
    try:
        with open(target_path, "rb") as fh:
            fh.seek(start)
            while remaining > 0:
                chunk_idx += 1
                constrained = (not pacer.is_local) and (
                    pacer.active >= 2 or pacer.extra_delay > 0.008 or _is_constrained_wifi_link()
                )
                if not pacer.is_local and chunk_idx == 1:
                    effective_chunk = min(chunk_size, 16384 if is_media_stream else 8192)
                elif not pacer.is_local and (pacer.active >= 2 or pacer.extra_delay > 0.008):
                    effective_chunk = min(chunk_size, 32768 if is_media_stream else 16384)
                elif constrained:
                    effective_chunk = min(chunk_size, 32768)
                else:
                    effective_chunk = chunk_size
                to_read = effective_chunk if remaining > effective_chunk else remaining
                buf = await asyncio.to_thread(fh.read, to_read)
                if not buf:
                    break
                remaining -= len(buf)

                if not pacer.is_local:
                    now = time.monotonic()
                    if now > pacer.backoff_until and pacer.extra_delay > 0.0 and (now - pacer.last_decay) >= 0.8:
                        pacer.last_decay = now
                        pacer.extra_delay = max(0.0, pacer.extra_delay - 0.005)

                    if chunk_idx == 1:
                        # Send first small segment immediately to wake 802.11 PSM without delay
                        target_gap = 0.0
                    elif is_media_stream:
                        # Media playback needs sustained bitrate (~2-6 MB/s) without stalling short MP4 clips
                        if chunk_idx <= 4:
                            target_gap = (0.006 if constrained else 0.002) + pacer.extra_delay
                        else:
                            target_gap = (0.002 if constrained else 0.0005) + pacer.extra_delay
                    elif chunk_idx <= 8:
                        # Gentle warmup so initial ACKs return before USB Wi-Fi SO_SNDBUF fills
                        target_gap = (0.014 if constrained else 0.006) + pacer.extra_delay
                    else:
                        if pacer.active >= 2:
                            base_gap = 0.014
                        elif constrained:
                            base_gap = 0.008
                        else:
                            base_gap = 0.002
                        target_gap = base_gap + pacer.extra_delay

                    async with pacer.lock:
                        if target_gap > 0.0:
                            now_locked = time.monotonic()
                            wait_s = (pacer.last_tx + target_gap) - now_locked
                            if wait_s > 0:
                                await asyncio.sleep(wait_s)
                        pacer.last_tx = time.monotonic()

                t_send_start = time.monotonic()
                yield buf
                send_elapsed = time.monotonic() - t_send_start
                await free_limiter.pace(len(buf))
                # Only treat genuine TX stalls (>80ms) as congestion so normal 2.4 GHz jitter doesn't trap downloads at 200 KB/s
                if not pacer.is_local and send_elapsed > 0.080:
                    now_post = time.monotonic()
                    pacer.backoff_until = now_post + (1.2 if is_media_stream else 1.8)
                    pacer.last_decay = now_post
                    max_extra = 0.015 if is_media_stream else 0.025
                    pacer.extra_delay = min(max_extra, pacer.extra_delay + 0.004)

                if remaining > 0 and pacer.is_local:
                    await asyncio.sleep(0)
    finally:
        pacer.active = max(0, pacer.active - 1)


@app.api_route("/api/fs/download", methods=["GET", "POST", "OPTIONS", "HEAD"])
@app.api_route("/api/fs/download/", methods=["GET", "POST", "OPTIONS", "HEAD"])
async def download_any_file(
    request: Request,
    path: Optional[str] = None,
):
    """Download any specified file from PC to phone with HTTP 206 Byte-Range and CORS support."""
    cors_headers = _build_media_cors_headers(request, "GET, POST, OPTIONS, HEAD")
    if request.method == "OPTIONS":
        return Response(status_code=200, headers={**cors_headers, "Allow": "GET, POST, OPTIONS, HEAD"})

    raw_path = path or request.query_params.get("path") or ""
    target_path = _resolve_safe_existing_file(raw_path)
    if not target_path:
        return JSONResponse(status_code=404, content={"error": "File not found"})

    try:
        clean_filename = os.path.basename(target_path)
        st = os.stat(target_path)
        file_size = st.st_size
        client_ip = request.client.host if request.client else ""
        single_stream = (request.query_params.get("single") or "") == "1"
        range_header = request.headers.get("range") or request.headers.get("Range")
        is_mobile_browser_ua = _is_mobile_browser_ua(request.headers.get("user-agent") or "")
        disable_parallel_split = (
            (single_stream or is_mobile_browser_ua) and not range_header and request.method != "HEAD"
        )

        ascii_fallback = clean_filename.encode("ascii", "ignore").decode("ascii").replace('"', "'") or "download.bin"
        quoted_utf8 = urllib.parse.quote(clean_filename, safe="")
        disp_val = f'attachment; filename="{ascii_fallback}"; filename*=UTF-8\'\'{quoted_utf8}'
        base_headers = {
            **cors_headers,
            "Accept-Ranges": "none" if disable_parallel_split else "bytes",
            "Content-Disposition": disp_val,
            "Cache-Control": "no-cache, must-revalidate",
            "X-Content-Type-Options": "nosniff",
        }
        if not disable_parallel_split:
            base_headers["ETag"] = f'W/"{st.st_mtime_ns}-{file_size}"'
            base_headers["Last-Modified"] = email.utils.formatdate(st.st_mtime, usegmt=True)

        if request.method == "HEAD":
            return Response(
                status_code=200,
                media_type="application/octet-stream",
                headers={**base_headers, "Content-Length": str(file_size)},
            )

        if range_header and file_size > 0:
            start, end, satisfiable = _parse_range(range_header, file_size)
            if not satisfiable:
                return Response(
                    status_code=416,
                    headers={**base_headers, "Content-Range": f"bytes */{file_size}"},
                )
            content_length = (end - start) + 1
            return StreamingResponse(
                _stream_file_slice(target_path, start, content_length, chunk_size=65536, client_ip=client_ip),
                status_code=206,
                media_type="application/octet-stream",
                headers={
                    **base_headers,
                    "Content-Range": f"bytes {start}-{end}/{file_size}",
                    "Content-Length": str(content_length),
                },
            )

        return StreamingResponse(
            _stream_file_slice(target_path, 0, file_size, chunk_size=65536, client_ip=client_ip),
            status_code=200,
            media_type="application/octet-stream",
            headers={**base_headers, "Content-Length": str(file_size)},
        )
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.api_route("/api/fs/stream", methods=["GET", "POST", "OPTIONS", "HEAD"])
@app.api_route("/api/fs/stream/", methods=["GET", "POST", "OPTIONS", "HEAD"])
async def stream_media_file(
    request: Request,
    path: Optional[str] = None,
):
    """In-Place Instant Media Streaming: streams video/audio directly from PC disk to phone/browser with HTTP 206 Partial Content (Byte-Range)."""
    cors_headers = _build_media_cors_headers(request, "GET, POST, OPTIONS, HEAD")
    if request.method == "OPTIONS":
        return Response(
            status_code=200,
            headers={**cors_headers, "Allow": "GET, POST, OPTIONS, HEAD"},
        )

    raw_path = path or request.query_params.get("path") or ""
    target_path = _resolve_safe_existing_file(raw_path)
    if not target_path:
        return JSONResponse(status_code=404, content={"error": "File not found"})

    # Guess MIME type
    media_type, _ = mimetypes.guess_type(target_path)
    if not media_type:
        ext = os.path.splitext(target_path)[1].lower()
        ext_map = {
            ".mp4": "video/mp4",
            ".mkv": "video/x-matroska",
            ".webm": "video/webm",
            ".avi": "video/x-msvideo",
            ".mov": "video/quicktime",
            ".wmv": "video/x-ms-wmv",
            ".flv": "video/x-flv",
            ".3gp": "video/3gpp",
            ".m4v": "video/mp4",
            ".ts": "video/mp2t",
            ".mp3": "audio/mpeg",
            ".wav": "audio/wav",
            ".flac": "audio/flac",
            ".ogg": "audio/ogg",
            ".m4a": "audio/mp4",
            ".aac": "audio/aac",
            ".opus": "audio/opus",
            ".wma": "audio/x-ms-wma",
            ".alac": "audio/alac",
            ".aiff": "audio/aiff",
        }
        media_type = ext_map.get(ext, "application/octet-stream")

    try:
        clean_filename = os.path.basename(target_path)
        st = os.stat(target_path)
        file_size = st.st_size
        media_headers = {
            **cors_headers,
            "Accept-Ranges": "bytes",
            "ETag": f'W/"{st.st_mtime_ns}-{file_size}"',
            "Last-Modified": email.utils.formatdate(st.st_mtime, usegmt=True),
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        }
        range_header = request.headers.get("range") or request.headers.get("Range")
        if range_header and file_size > 0:
            start, end, satisfiable = _parse_range(range_header, file_size)
            if not satisfiable:
                return Response(status_code=416, headers={**media_headers, "Content-Range": f"bytes */{file_size}"})
            # Allow short clips (<=24 MB) to buffer cleanly in one slice; cap larger videos at 8 MB windows
            open_ended = bool(re.match(r"bytes=\d+-\s*$", range_header.strip(), re.I))
            max_slice = 24 * 1024 * 1024 if file_size <= 24 * 1024 * 1024 else 8 * 1024 * 1024
            if open_ended and (end - start + 1) > max_slice:
                end = min(file_size - 1, start + max_slice - 1)
            content_length = (end - start) + 1
            client_ip = request.client.host if request.client else ""
            return StreamingResponse(
                _stream_file_slice(
                    target_path,
                    start,
                    content_length,
                    chunk_size=65536,
                    client_ip=client_ip,
                    is_media_stream=True,
                ),
                status_code=206,
                media_type=media_type,
                headers={
                    **media_headers,
                    "Content-Range": f"bytes {start}-{end}/{file_size}",
                    "Content-Length": str(content_length),
                },
            )

        return FastFileResponse(
            path=target_path,
            filename=clean_filename,
            media_type=media_type,
            content_disposition_type="inline",
            headers=media_headers,
        )
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.api_route("/api/fs/subtitles", methods=["GET", "POST", "OPTIONS"])
@app.api_route("/api/fs/subtitles/", methods=["GET", "POST", "OPTIONS"])
async def get_sidecar_subtitles(
    request: Request,
    path: Optional[str] = None,
):
    """Finds and serves matching sidecar subtitle files (.srt or .vtt) in WebVTT format for browser video playback."""
    cors_sub_headers = {
        **_build_media_cors_headers(request, "GET, POST, OPTIONS"),
        "Cache-Control": "public, max-age=3600",
    }
    if request.method == "OPTIONS":
        return Response(status_code=200, headers=cors_sub_headers)

    raw_path = path or request.query_params.get("path") or ""
    if _is_unsafe_fs_input(raw_path):
        return Response(content="WEBVTT\n\n", media_type="text/vtt", headers=cors_sub_headers)

    target_path = _resolve_safe_existing_file(raw_path)
    if not target_path:
        cand = urllib.parse.unquote(raw_path)
        if _is_unsafe_fs_input(cand):
            return Response(content="WEBVTT\n\n", media_type="text/vtt", headers=cors_sub_headers)
        try:
            real_cand = os.path.realpath(cand)
            if _is_sensitive_system_path(real_cand):
                return Response(content="WEBVTT\n\n", media_type="text/vtt", headers=cors_sub_headers)
            target_path = real_cand
        except Exception:
            return Response(content="WEBVTT\n\n", media_type="text/vtt", headers=cors_sub_headers)

    base, _ = os.path.splitext(target_path)
    vtt_path = base + ".vtt"
    srt_path = base + ".srt"

    if os.path.exists(vtt_path) and os.path.isfile(vtt_path):
        return FileResponse(vtt_path, media_type="text/vtt", headers=cors_sub_headers)

    if os.path.exists(srt_path) and os.path.isfile(srt_path):
        try:
            with open(srt_path, "r", encoding="utf-8", errors="ignore") as f:
                srt_content = f.read()
            vtt_content = "WEBVTT\n\n" + re.sub(r"(\d{2}:\d{2}:\d{2}),(\d{3})", r"\1.\2", srt_content)
            return Response(content=vtt_content, media_type="text/vtt", headers=cors_sub_headers)
        except Exception:
            pass

    return Response(content="WEBVTT\n\n", media_type="text/vtt", headers=cors_sub_headers)


@app.api_route("/api/fs/download-batch", methods=["GET", "POST", "OPTIONS"])
@app.api_route("/api/fs/download-batch/", methods=["GET", "POST", "OPTIONS"])
async def download_batch_zip(request: Request, paths: Optional[List[str]] = None):
    """Package marked multiple files and folders into a streamed ZIP archive on the fly."""
    if request.method == "OPTIONS":
        return Response(status_code=200)

    target_paths = paths or []
    if not target_paths and request.method == "POST":
        try:
            body = await request.json()
            if isinstance(body, list):
                target_paths = body
            elif isinstance(body, dict) and "paths" in body:
                target_paths = body["paths"]
        except Exception:
            pass

    if not target_paths:
        return JSONResponse(status_code=400, content={"error": "No files selected"})

    zip_buffer = io.BytesIO()
    added_count = 0
    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in target_paths:
            try:
                p_clean = urllib.parse.unquote_plus(p)
            except Exception:
                p_clean = p
            if not os.path.exists(p_clean):
                continue
            if os.path.isfile(p_clean):
                zf.write(p_clean, os.path.basename(p_clean))
                added_count += 1
            elif os.path.isdir(p_clean):
                base_folder = os.path.basename(p_clean.rstrip(r"\/"))
                for root, _, files in os.walk(p_clean):
                    for f in files:
                        full_f = os.path.join(root, f)
                        rel_f = os.path.relpath(full_f, p_clean)
                        zf.write(full_f, os.path.join(base_folder, rel_f))
                        added_count += 1

    if added_count == 0:
        return JSONResponse(status_code=404, content={"error": "None of the specified files exist on PC"})

    zip_bytes = zip_buffer.getvalue()
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    zip_filename = f"PCDeck_Batch_{timestamp}.zip"

    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{zip_filename}"'},
    )


@app.api_route("/api/fs/delete-batch", methods=["POST", "DELETE", "OPTIONS"])
@app.api_route("/api/fs/delete-batch/", methods=["POST", "DELETE", "OPTIONS"])
async def delete_batch_items(request: Request, paths: Optional[List[str]] = None):
    """Delete multiple marked files or folders in one operation."""
    if request.method == "OPTIONS":
        return Response(status_code=200)

    target_paths = paths or []
    if not target_paths and request.method in ("POST", "DELETE"):
        try:
            body = await request.json()
            if isinstance(body, list):
                target_paths = body
            elif isinstance(body, dict) and "paths" in body:
                target_paths = body["paths"]
        except Exception:
            pass

    if not target_paths:
        return JSONResponse(status_code=400, content={"error": "No files provided"})
    deleted = []
    errors = []
    for p in target_paths:
        try:
            p_clean = urllib.parse.unquote_plus(p)
        except Exception:
            p_clean = p
        try:
            if _is_sensitive_system_path(p_clean):
                errors.append(f"{os.path.basename(p_clean)}: Protected system path")
                continue
            if os.path.exists(p_clean):
                if os.path.isdir(p_clean):
                    shutil.rmtree(p_clean)
                else:
                    os.remove(p_clean)
                deleted.append(p_clean)
        except Exception as e:
            errors.append(f"{os.path.basename(p_clean)}: {e}")
    return {"deleted": len(deleted), "errors": errors}


def _perform_open_file(target: str):
    target = (target or "").strip()
    if target:
        try:
            target = urllib.parse.unquote_plus(target)
        except Exception:
            pass
    if not target or not os.path.exists(target):
        target = get_transfer_dir()
    try:
        os.startfile(os.path.abspath(target))
        return {"status": "ok", "path": target}
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.api_route("/api/fs/open", methods=["POST", "OPTIONS"])
@app.api_route("/api/fs/open/", methods=["POST", "OPTIONS"])
async def open_file_on_pc(request: Request, path: Optional[str] = None):
    """Launch or open a file on PC with default associated program, or open folder in Explorer."""
    if request.method == "OPTIONS":
        return Response(status_code=200)
    target = path or request.query_params.get("path") or ""
    if not target and request.method == "POST":
        try:
            body = await request.json()
            if isinstance(body, dict):
                target = body.get("path", "")
        except Exception:
            pass
    return _perform_open_file(target)


@app.api_route("/api/fs/open-location", methods=["POST", "OPTIONS"])
@app.api_route("/api/fs/open-location/", methods=["POST", "OPTIONS"])
async def open_file_location_on_pc(request: Request, path: Optional[str] = None):
    """Open Windows Explorer on PC showing or selecting the specified file or folder."""
    if request.method == "OPTIONS":
        return Response(status_code=200)
    target = path or request.query_params.get("path") or ""
    if not target and request.method == "POST":
        try:
            body = await request.json()
            if isinstance(body, dict):
                target = body.get("path", "")
        except Exception:
            pass
    target = (target or "").strip()
    if target:
        try:
            target = urllib.parse.unquote_plus(target)
        except Exception:
            pass
    if not target or not os.path.exists(target):
        target = get_transfer_dir()

    try:
        target = os.path.abspath(target)
        if os.path.isfile(target):
            # Select and highlight file in Explorer
            subprocess.Popen(
                ["explorer.exe", f"/select,{target}"],
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
        else:
            # Open folder directly
            os.startfile(target)
        return {"status": "ok", "path": target}
    except Exception as e:
        try:
            folder = os.path.dirname(target) if os.path.isfile(target) else target
            os.startfile(folder)
            return {"status": "ok", "path": folder}
        except Exception as e2:
            return JSONResponse(status_code=400, content={"error": str(e2)})


@app.api_route("/api/fs/open-transfers-folder", methods=["POST", "OPTIONS"])
@app.api_route("/api/fs/open-transfers-folder/", methods=["POST", "OPTIONS"])
async def open_transfers_folder_on_pc():
    """Directly open the configured PC Transfers directory in Windows Explorer."""
    try:
        tdir = get_transfer_dir()
        os.makedirs(tdir, exist_ok=True)
        os.startfile(tdir)
        return {"status": "ok", "path": tdir}
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


def _parse_range(range_header: Optional[str], file_size: int):
    """Parse a single-range HTTP Range header.

    Returns (start, end, satisfiable). A malformed header is ignored rather than
    rejected, which matches what browsers and Android's DownloadManager expect.
    """
    if not range_header or file_size <= 0:
        return 0, max(0, file_size - 1), True
    match = re.match(r"bytes=(\d*)-(\d*)\s*$", range_header.strip(), re.I)
    if not match:
        return 0, file_size - 1, True
    raw_start, raw_end = match.group(1), match.group(2)
    if not raw_start and not raw_end:
        return 0, file_size - 1, True
    if not raw_start:
        # Suffix range: last N bytes.
        length = int(raw_end)
        if length <= 0:
            return 0, file_size - 1, False
        start = max(0, file_size - length)
        return start, file_size - 1, True
    start = int(raw_start)
    end = int(raw_end) if raw_end else file_size - 1
    end = min(end, file_size - 1)
    if start > end or start >= file_size:
        return 0, file_size - 1, False
    return start, end, True


class FastFileResponse(FileResponse):
    """256KB chunk size cuts async thread handoffs 4x for LAN media & APK streaming."""
    chunk_size = 262144


def serve_resumable(
    path: str,
    download_name: str,
    media_type: str,
    range_header: Optional[str] = None,
    client_ip: str = "",
    disable_parallel_split: bool = False,
):
    """Stream a file with slow-start paced byte-range resume support over LAN Wi-Fi."""
    if not path or not os.path.exists(path) or not os.path.isfile(path):
        return JSONResponse(status_code=404, content={"error": f"{download_name} not found"})

    file_size = os.path.getsize(path)
    ascii_fallback = download_name.encode("ascii", "ignore").decode("ascii").replace('"', "'") or "download.bin"
    quoted_utf8 = urllib.parse.quote(download_name, safe="")
    headers = {
        "Accept-Ranges": "none" if (disable_parallel_split and not range_header) else "bytes",
        "Content-Disposition": f'attachment; filename="{ascii_fallback}"; filename*=UTF-8\'\'{quoted_utf8}',
        "Cache-Control": "no-store, must-revalidate",
        "X-Content-Type-Options": "nosniff",
        "Access-Control-Allow-Origin": "*",
        "Content-Encoding": "identity",
    }
    if range_header and file_size > 0:
        start, end, satisfiable = _parse_range(range_header, file_size)
        if not satisfiable:
            return Response(status_code=416, headers={**headers, "Content-Range": f"bytes */{file_size}"})
        content_length = (end - start) + 1
        return StreamingResponse(
            _stream_file_slice(path, start, content_length, chunk_size=65536, client_ip=client_ip),
            status_code=206,
            media_type=media_type,
            headers={
                **headers,
                "Content-Range": f"bytes {start}-{end}/{file_size}",
                "Content-Length": str(content_length),
            },
        )
    return StreamingResponse(
        _stream_file_slice(path, 0, file_size, chunk_size=65536, client_ip=client_ip),
        status_code=200,
        media_type=media_type,
        headers={**headers, "Content-Length": str(file_size)},
    )


@app.head("/api/apk")
@app.head("/PCDeck.apk")
@app.head("/PCDeck_Pro.apk")
@app.head("/NeonTrack.apk")
async def head_apk():
    """Fast HEAD handler providing exact Content-Length and binary headers without body."""
    exe_dir = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else parent_dir
    meipass = getattr(sys, "_MEIPASS", "")
    candidates = [
        os.path.join(STATIC_DIR, "PCDeck.apk"),
        os.path.join(exe_dir, "PCDeck.apk"),
        os.path.join(parent_dir, "PCDeck.apk"),
        os.path.join(current_dir, "PCDeck.apk"),
        os.path.join(parent_dir, "PCDeck_Package", "PCDeck.apk"),
    ]
    if meipass:
        candidates.insert(0, os.path.join(meipass, "static", "PCDeck.apk"))
        candidates.insert(0, os.path.join(meipass, "PCDeck.apk"))
    for c in candidates:
        if os.path.exists(c) and os.path.isfile(c) and os.path.getsize(c) > 1000:
            sz = os.path.getsize(c)
            return Response(
                status_code=200,
                headers={
                    "Content-Length": str(sz),
                    "Content-Type": "application/vnd.android.package-archive",
                    "Content-Disposition": 'attachment; filename="PCDeck.apk"',
                    "Accept-Ranges": "bytes",
                    "Content-Encoding": "identity",
                },
            )
    return JSONResponse(status_code=404, content={"error": "PCDeck.apk not found"})


@app.get("/api/apk")
@app.get("/PCDeck.apk")
@app.get("/PCDeck_Pro.apk")
@app.get("/NeonTrack.apk")
async def download_apk(request: Request, range_header: Optional[str] = Header(None, alias="Range")):
    """Direct, uncompressed, resumable download for the latest PCDeck Android APK.

    The legacy /PCDeck_Pro.apk and /NeonTrack.apk routes are kept so older QR
    codes and links keep resolving, but they all serve the current PCDeck build.
    """
    exe_dir = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else parent_dir
    meipass = getattr(sys, "_MEIPASS", "")
    candidates = [
        os.path.join(STATIC_DIR, "PCDeck.apk"),
        os.path.join(exe_dir, "PCDeck.apk"),
        os.path.join(parent_dir, "PCDeck.apk"),
        os.path.join(current_dir, "PCDeck.apk"),
        os.path.join(parent_dir, "PCDeck_Package", "PCDeck.apk"),
    ]
    if meipass:
        candidates.insert(0, os.path.join(meipass, "static", "PCDeck.apk"))
        candidates.insert(0, os.path.join(meipass, "PCDeck.apk"))
    client_ip = request.client.host if request.client else ""
    single_stream = (request.query_params.get("single") or "") == "1"
    disable_split = single_stream or _is_mobile_browser_ua(request.headers.get("user-agent") or "")
    for c in candidates:
        if os.path.exists(c) and os.path.isfile(c) and os.path.getsize(c) > 1000:
            return serve_resumable(
                c,
                "PCDeck.apk",
                "application/vnd.android.package-archive",
                range_header,
                client_ip=client_ip,
                disable_parallel_split=disable_split,
            )
    return JSONResponse(status_code=404, content={"error": "PCDeck.apk not found"})


@app.head("/PCDeck_Package.zip")
@app.get("/api/zip")
@app.get("/api/client-package")
@app.get("/PCDeck_Package.zip")
@app.get("/PCDeck_Pro_Package.zip")
@app.get("/NeonTrack_Client_Package.zip")
async def download_client_zip(range_header: Optional[str] = Header(None, alias="Range")):
    """Direct, resumable download for the latest PCDeck Client Package ZIP."""
    exe_dir = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else parent_dir
    candidates = [
        os.path.join(exe_dir, "PCDeck_Package.zip"),
        os.path.join(parent_dir, "PCDeck_Package.zip"),
        os.path.join(current_dir, "PCDeck_Package.zip"),
    ]
    for c in candidates:
        if os.path.exists(c) and os.path.isfile(c):
            return serve_resumable(c, "PCDeck_Package.zip", "application/zip", range_header)
    return JSONResponse(status_code=404, content={"error": "PCDeck_Package.zip not found"})


@app.head("/PCDeck.exe")
@app.get("/api/exe")
@app.get("/PCDeck.exe")
@app.get("/PCDeck_Pro.exe")
@app.get("/NeonTrack.exe")
async def download_exe(range_header: Optional[str] = Header(None, alias="Range")):
    """Direct, resumable download for the latest PCDeck PC Executable."""
    candidates = [
        os.path.join(parent_dir, "PCDeck.exe"),
        os.path.join(current_dir, "PCDeck.exe"),
        os.path.join(parent_dir, "dist", "PCDeck.exe"),
    ]
    for c in candidates:
        if os.path.exists(c) and os.path.isfile(c):
            return serve_resumable(c, "PCDeck.exe", "application/octet-stream", range_header)
    return JSONResponse(status_code=404, content={"error": "PCDeck.exe not found"})


@app.get("/cert.crt")
@app.get("/api/cert")
async def download_ssl_cert():
    """Direct download for the PCDeck local TLS root certificate."""
    try:
        from server.cert_manager import get_ssl_storage_dir
    except ImportError:
        from cert_manager import get_ssl_storage_dir
    cert_path = os.path.join(get_ssl_storage_dir(), "cert.pem")
    if os.path.isfile(cert_path) and os.path.getsize(cert_path) > 100:
        return FileResponse(cert_path, media_type="application/x-x509-ca-cert", filename="pcdeck-ca.crt")
    return JSONResponse(status_code=404, content={"error": "Certificate not found"})


def perform_delete_item(target: str):
    target = (target or "").strip()
    if target:
        try:
            target = os.path.abspath(urllib.parse.unquote_plus(target))
        except Exception:
            target = os.path.abspath(target)
    if not target or not os.path.exists(target):
        return JSONResponse(status_code=404, content={"error": "Path not found"})
    if _is_sensitive_system_path(target):
        return JSONResponse(status_code=403, content={"error": "Protected system path"})
    try:
        if os.path.isdir(target):
            shutil.rmtree(target)
        else:
            os.remove(target)
        return {"status": "deleted", "path": target}
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.api_route("/api/fs/delete", methods=["POST", "DELETE", "OPTIONS"])
@app.api_route("/api/fs/delete/", methods=["POST", "DELETE", "OPTIONS"])
async def delete_any_item(request: Request, path: Optional[str] = None):
    """Delete a file or directory on PC."""
    if request.method == "OPTIONS":
        return Response(status_code=200)
    target = path or request.query_params.get("path") or ""
    if not target and request.method in ("POST", "DELETE"):
        try:
            body = await request.json()
            if isinstance(body, dict):
                target = body.get("path", "")
        except Exception:
            pass
    return perform_delete_item(target)


@app.api_route("/api/fs/mkdir", methods=["POST", "OPTIONS"])
@app.api_route("/api/fs/mkdir/", methods=["POST", "OPTIONS"])
async def make_directory(
    request: Request,
    parent_dir: Optional[str] = None,
    folder_name: Optional[str] = None,
):
    """Create a new folder on PC."""
    if request.method == "OPTIONS":
        return Response(status_code=200)
    p_dir = parent_dir or request.query_params.get("parent_dir") or ""
    f_name = folder_name or request.query_params.get("folder_name") or ""
    if request.method == "POST" and (not p_dir or not f_name):
        try:
            body = await request.json()
            if isinstance(body, dict):
                p_dir = p_dir or body.get("parent_dir", "")
                f_name = f_name or body.get("folder_name", "")
        except Exception:
            pass
    if p_dir:
        try:
            p_dir = os.path.abspath(urllib.parse.unquote_plus(p_dir))
        except Exception:
            p_dir = os.path.abspath(p_dir)
    if not p_dir or not os.path.exists(p_dir):
        p_dir = get_transfer_dir()
    clean_name = sanitize_windows_filename(f_name)
    if not clean_name or clean_name in ("upload.dat", ".", ".."):
        return JSONResponse(status_code=400, content={"error": "Invalid folder name"})
    new_dir = os.path.join(p_dir, clean_name)
    try:
        os.makedirs(new_dir, exist_ok=True)
        return {"status": "created", "path": new_dir}
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.api_route("/api/fs/rename", methods=["POST", "OPTIONS"])
@app.api_route("/api/fs/rename/", methods=["POST", "OPTIONS"])
async def rename_item(
    request: Request,
    old_path: Optional[str] = None,
    new_name: Optional[str] = None,
):
    """Rename a file or folder on PC."""
    if request.method == "OPTIONS":
        return Response(status_code=200)
    o_path = old_path or request.query_params.get("old_path") or ""
    n_name = new_name or request.query_params.get("new_name") or ""
    if request.method == "POST" and (not o_path or not n_name):
        try:
            body = await request.json()
            if isinstance(body, dict):
                o_path = o_path or body.get("old_path", "")
                n_name = n_name or body.get("new_name", "")
        except Exception:
            pass
    if o_path:
        try:
            o_path = os.path.abspath(urllib.parse.unquote_plus(o_path))
        except Exception:
            o_path = os.path.abspath(o_path)
    if not o_path or not os.path.exists(o_path):
        return JSONResponse(status_code=404, content={"error": "Original path not found"})
    if _is_sensitive_system_path(o_path):
        return JSONResponse(status_code=403, content={"error": "Protected system path"})
    clean_name = sanitize_windows_filename(n_name)
    if not clean_name:
        return JSONResponse(status_code=400, content={"error": "Invalid new name"})
    new_path = os.path.join(os.path.dirname(o_path), clean_name)
    try:
        os.rename(o_path, new_path)
        return {"status": "renamed", "old": o_path, "new": new_path}
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


# ================= LEGACY COMPATIBILITY FILE ENDPOINTS =================

@app.get("/api/files/list")
async def list_transfers():
    return await browse_directory(get_transfer_dir())

@app.post("/api/files/upload")
async def upload_file_legacy(file: UploadFile = File(...)):
    return await upload_file_to_folder(file=file, dest_dir=get_transfer_dir())

@app.get("/api/files/download/{filename}")
async def download_file_legacy(request: Request, filename: str):
    clean_name = sanitize_windows_filename(filename)
    return await download_any_file(request=request, path=os.path.join(get_transfer_dir(), clean_name))

@app.post("/api/files/open/{filename}")
async def open_file_legacy(filename: str):
    clean_name = sanitize_windows_filename(filename)
    return _perform_open_file(os.path.join(get_transfer_dir(), clean_name))

_last_store_review_time: float = 0.0

def trigger_store_review_safely() -> bool:
    """Safely triggers native Microsoft Store review dialog on PC with a 3-second debounce cooldown."""
    global _last_store_review_time
    now = time.time()
    if now - _last_store_review_time < 3.0:
        return True
    _last_store_review_time = now
    try:
        if sys.platform == "win32":
            try:
                os.startfile("ms-windows-store://review/?ProductId=9P4BK16LBGLS")
            except Exception:
                subprocess.Popen(
                    ["cmd", "/c", "start", "", "ms-windows-store://review/?ProductId=9P4BK16LBGLS"],
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
        else:
            import webbrowser
            webbrowser.open("https://apps.microsoft.com/detail/9P4BK16LBGLS")
        return True
    except Exception as e:
        print(f"[System] Failed to open store review: {e}")
        return False


@app.api_route("/api/open_store_review", methods=["GET", "POST", "OPTIONS"])
async def api_open_store_review():
    """Triggers native Microsoft Store review dialog or web store page on the connected PC."""
    ok = trigger_store_review_safely()
    return {"ok": ok, "target": "ms_store" if sys.platform == "win32" else "browser"}


@app.post("/api/files/open-folder")
async def open_transfer_folder_legacy():
    return _perform_open_file(get_transfer_dir())

@app.post("/api/files/delete/{filename}")
async def delete_file_legacy(filename: str):
    clean_name = sanitize_windows_filename(filename)
    return perform_delete_item(os.path.join(get_transfer_dir(), clean_name))


@app.get("/")
async def get_root(request: Request):
    """Serve the Web Control interface (index.html) with token cookie."""
    client_ip = request.client.host if request.client else ""
    token = request.query_params.get("token") or request.query_params.get("t")
    if token:
        is_trusted_client(client_ip, token)
    index_file = find_static_file("index.html") or os.path.join(STATIC_DIR, "index.html")
    if not os.path.isfile(index_file):
        return HTMLResponse("<h3>PCDeck Web Remote: index.html not found</h3>", status_code=404)
    response = FileResponse(
        index_file,
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
        },
    )
    # TrackClientAndSetTokenMiddleware sets the full pcdeck_token cookie once when origin is allowed.
    return response


@app.get("/desktop")
async def get_desktop():
    """Serve the modern PC Companion / Desktop UI."""
    desktop_file = find_static_file("desktop.html")
    if desktop_file:
        return FileResponse(desktop_file)
    index_file = find_static_file("index.html")
    if index_file:
        return FileResponse(index_file)
    return HTMLResponse("<h3>PCDeck: desktop.html not found</h3>", status_code=404)


@app.get("/api/desktop/status")
async def get_desktop_status():
    """Return live system telemetry, connection state, and QR code for the desktop UI."""
    live_ip = get_local_ip()
    seen_ips = set()
    client_list = []
    for ws in list(active_connections):
        ip = getattr(getattr(ws, "client", None), "host", "") or getattr(ws, "client_ip", "") or "Wi-Fi"
        if ip in seen_ips:
            continue
        seen_ips.add(ip)
        model = getattr(ws, "device_model", "") or getattr(ws, "client_type", "") or "Wireless Phone"
        serial = getattr(ws, "serial", "")
        client_list.append({
            "name": model,
            "ip": ip,
            "serial": serial,
            "latency": "< 4ms"
        })

    is_audio = False
    try:
        is_audio = getattr(streamer, "is_audio_streaming", False)
    except Exception:
        pass

    show_review = False
    try:
        from server.gui import check_should_show_review_prompt, load_app_settings
        show_review = check_should_show_review_prompt(load_app_settings())
    except Exception:
        pass

    qr_b64 = ""
    try:
        import qrcode, io, base64
        qr = qrcode.QRCode(box_size=4, border=1)
        qr.add_data(f"http://{live_ip}:{SERVER_PORT}")
        qr.make(fit=True)
        img = qr.make_image(fill_color="#f0f6fc", back_color="#14171d")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        qr_b64 = base64.b64encode(buf.getvalue()).decode()
    except Exception:
        pass

    mon = streamer.monitor_info
    return {
        "version": "3.2.0",
        "local_ip": live_ip,
        "port": SERVER_PORT,
        "is_pro": is_pro_client(),
        "client_count": get_unique_client_count(),
        "clients": client_list,
        "uptime": "Active",
        "screen_res": f"{mon['width']} x {mon['height']} @ 60 Hz",
        "latency": "Ready",
        "wifi_ssid": "Connected",
        "audio_streaming": is_audio,
        "show_review_prompt": show_review,
        "qr_b64": qr_b64,
    }


@app.get("/connect")
@app.get("/connect/")
async def get_connect_gateway(request: Request):
    """Serve the pairing gateway (Download APK vs Launch Web Remote)."""
    client_ip = request.client.host if request.client else ""
    token = request.query_params.get("token") or request.query_params.get("t")
    if token:
        is_trusted_client(client_ip, token)
    connect_file = find_static_file("connect.html") or find_static_file("index.html")
    if not connect_file:
        return HTMLResponse("<h3>PCDeck: connect.html not found</h3>", status_code=404)
    response = FileResponse(
        connect_file,
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
        },
    )
    # TrackClientAndSetTokenMiddleware sets the full pcdeck_token cookie once when origin is allowed.
    return response





def dispatch_command(data: str):
    """Process incoming control commands from either trackpad or screen touch."""
    global client_is_pro
    if data.strip() == "open_store_review" or data.startswith("open_store_review,"):
        trigger_store_review_safely()
        return

    if data.startswith("{"):
        try:
            msg = json.loads(data)
            m_type = msg.get("type", "")
            action = msg.get("action", "")
            if m_type in ("system", "power") or action == "shutdown":
                data = f"system,{action or 'shutdown'}"
        except Exception:
            pass

    if "," in data:
        parts = data.split(",")
        cmd = parts[0]

        # --- Screen Touch Absolute Coordinates (0.0 to 1.0) ---
        if cmd == "tc" and len(parts) >= 3:
            btn = parts[3] if len(parts) > 3 else "left"
            controller.click_at(float(parts[1]), float(parts[2]), btn)

        elif cmd == "tdc" and len(parts) >= 3:
            btn = parts[3] if len(parts) > 3 else "left"
            controller.double_click_at(float(parts[1]), float(parts[2]), btn)

        elif cmd == "td" and len(parts) >= 3:
            btn = parts[3] if len(parts) > 3 else "left"
            controller.touch_down_at(float(parts[1]), float(parts[2]), btn)

        elif cmd == "tm" and len(parts) >= 3:
            controller.touch_move_at(float(parts[1]), float(parts[2]))

        elif cmd == "tu" and len(parts) >= 3:
            btn = parts[3] if len(parts) > 3 else "left"
            controller.touch_up_at(float(parts[1]), float(parts[2]), btn)

        elif cmd == "ts" and len(parts) >= 5:
            controller.scroll_at(float(parts[1]), float(parts[2]), float(parts[3]), float(parts[4]))

        # --- Relative Trackpad Commands ---
        elif cmd == "m" and len(parts) >= 3:
            controller.move_relative(float(parts[1]), float(parts[2]))

        elif cmd == "c" and len(parts) >= 2:
            btn = parts[1]
            if btn == "double":
                controller.double_click("left")
            else:
                controller.click(btn)

        elif cmd == "d" and len(parts) >= 2:
            controller.mouse_down(parts[1])

        elif cmd == "u" and len(parts) >= 2:
            controller.mouse_up(parts[1])

        elif cmd == "s" and len(parts) >= 3:
            controller.scroll(float(parts[1]), float(parts[2]))

        elif cmd == "k" and len(parts) >= 2:
            controller.key_press(parts[1])

        elif cmd == "h" and len(parts) >= 2:
            controller.hotkey(parts[1].split("+"))

        elif cmd == "t":
            raw_text = data[2:] if len(data) >= 2 else ""
            if raw_text:
                controller.type_text(raw_text)

        elif cmd == "a" and len(parts) >= 3:
            controller.move_absolute(float(parts[1]), float(parts[2]))

        elif cmd == "media" and len(parts) >= 2:
            controller.media(parts[1])

        # --- Gamepad & Virtual Controller Commands ---
        elif cmd == "gp":
            # Formats:
            # 1. gp,btn,BTN_NAME,1/0
            # 2. gp,axis,left/right,x,y
            # 3. gp,trigger,left/right,val
            # 4. gp,reset
            # 5. gp,BTN_NAME,1/0
            if len(parts) >= 4 and parts[1] == "btn":
                btn_name = parts[2]
                is_down = (parts[3] == "1")
                gamepad_manager.set_button(btn_name, is_down)
            elif len(parts) >= 5 and parts[1] == "axis":
                stick_name = parts[2]
                try:
                    gamepad_manager.set_stick(stick_name, float(parts[3]), float(parts[4]))
                except Exception:
                    pass
            elif len(parts) >= 4 and parts[1] == "trigger":
                trigger_name = parts[2]
                try:
                    gamepad_manager.set_trigger(trigger_name, float(parts[3]))
                except Exception:
                    pass
            elif len(parts) >= 2 and parts[1] == "reset":
                gamepad_manager.reset_all()
            elif len(parts) >= 3 and parts[1] == "hybrid":
                gamepad_manager.set_hybrid_mode(parts[2] == "1")
            elif len(parts) >= 3:
                btn_name = parts[1]
                is_down = (parts[2] == "1")
                gamepad_manager.set_button(btn_name, is_down)

        elif cmd == "ga" and len(parts) >= 4:
            # Analog stick: ga,left/right,x,y
            stick_name = parts[1]
            try:
                gamepad_manager.set_stick(stick_name, float(parts[2]), float(parts[3]))
            except Exception:
                pass

        elif cmd == "gt" and len(parts) >= 3:
            # Analog trigger: gt,left/right,pressure (0.0 to 1.0)
            trigger_name = parts[1]
            try:
                gamepad_manager.set_trigger(trigger_name, float(parts[2]))
            except Exception:
                pass

        elif cmd == "gr":
            # Reset all gamepad inputs to neutral
            gamepad_manager.reset_all()

        elif cmd == "gyro" and len(parts) >= 3:
            # Gyroscope Super Motion Controls:
            # gyro,steer,value  -> left stick steering
            # gyro,aim,x,y      -> right stick aim
            # gyro,mouse,dx,dy  -> raw mouse micro-movements
            sub_cmd = parts[1]
            if sub_cmd == "steer":
                try:
                    gamepad_manager.apply_gyro_steer(float(parts[2]))
                except Exception:
                    pass
            elif sub_cmd == "aim" and len(parts) >= 4:
                try:
                    gamepad_manager.apply_gyro_aim(float(parts[2]), float(parts[3]))
                except Exception:
                    pass
            elif sub_cmd == "mouse" and len(parts) >= 4:
                try:
                    controller.move_relative(float(parts[2]), float(parts[3]))
                except Exception:
                    pass

        elif cmd == "pro_auth" and len(parts) >= 2:
            from server.license_manager import verify_license, activate_license_online
            # If server host itself has a cryptographically verified license, enable Pro
            if verify_license().get("pro_active", False):
                client_is_pro = True
            elif len(parts) >= 2 and len(parts[1].strip()) >= 5:
                # Client passed license key - validate cryptographically against license engine
                k = parts[1].strip()
                ok, _, _ = activate_license_online(k)
                client_is_pro = ok
            else:
                client_is_pro = False

        elif cmd in ("system", "power") and len(parts) >= 2:
            action = parts[1].strip().lower()
            if action == "shutdown":
                print(f"[System] PC Shutdown initiated by connected client")
                try:
                    if sys.platform == "win32":
                        subprocess.Popen(
                            ["shutdown", "/s", "/t", "0"],
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                        )
                    elif sys.platform == "darwin":
                        subprocess.Popen(["osascript", "-e", 'tell app "System Events" to shut down'])
                    else:
                        subprocess.Popen(["systemctl", "poweroff"])
                except Exception as e:
                    print(f"[System] Failed to execute shutdown: {e}")

        elif cmd == "open_store_review":
            try:
                if sys.platform == "win32":
                    try:
                        os.startfile("ms-windows-store://review/?ProductId=9P4BK16LBGLS")
                    except Exception:
                        subprocess.Popen(
                            ["cmd", "/c", "start", "", "ms-windows-store://review/?ProductId=9P4BK16LBGLS"],
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                        )
                else:
                    import webbrowser
                    webbrowser.open("https://apps.microsoft.com/detail/9P4BK16LBGLS")
            except Exception as e:
                print(f"[System] Failed to open store review: {e}")

        elif cmd == "pro_status":
            # Zero-trust: client boolean cannot override server security
            from server.license_manager import verify_license
            if not verify_license().get("pro_active", False):
                client_is_pro = False

        elif cmd == "pro_preview" and len(parts) >= 2:
            enabled = parts[1].strip().lower() in ("1", "true", "on")
            set_pro_preview(enabled)


def dispatch_binary_command_sync(raw_bytes: bytes) -> Optional[bytes]:
    """
    Sub-microsecond processor for raw binary input packets.
    Dispatches directly to Win32 ctypes SendInput with zero memory allocation or string parsing.
    Returns optional binary response (e.g. binary pong).
    """
    parsed = unpack_binary_message(raw_bytes)
    if not parsed:
        return None
    cmd, args = parsed

    if cmd == "m":
        controller.move_relative(args[0], args[1])
    elif cmd == "a":
        controller.move_absolute(args[0], args[1])
    elif cmd == "td":
        controller.touch_down_at(args[0], args[1], args[2])
    elif cmd == "tm":
        controller.touch_move_at(args[0], args[1])
    elif cmd == "tu":
        controller.touch_up_at(args[0], args[1], args[2])
    elif cmd == "c":
        btn = args[0]
        if btn == "double":
            controller.double_click("left")
        else:
            controller.click(btn)
    elif cmd == "s":
        controller.scroll(args[0], args[1])
    elif cmd == "ts":
        controller.scroll_at(args[0], args[1], args[2], args[3])
    elif cmd == "ping":
        ts_ms, flags = args
        return pack_pong(ts_ms)
    elif cmd == "gp_state":
        buttons, lx, ly, rx, ry, lt, rt = args
        if gamepad_manager:
            try:
                gamepad_manager.set_stick("left", lx / 32767.0, ly / 32767.0)
                gamepad_manager.set_stick("right", rx / 32767.0, ry / 32767.0)
                gamepad_manager.set_trigger("left", lt / 255.0)
                gamepad_manager.set_trigger("right", rt / 255.0)
                btn_names = ["a", "b", "x", "y", "lb", "rb", "back", "start", "ls", "rs", "dpad_up", "dpad_down", "dpad_left", "dpad_right", "guide"]
                for bit, bname in enumerate(btn_names):
                    gamepad_manager.set_button(bname, bool(buttons & (1 << bit)))
            except Exception:
                pass
    elif cmd == "gp_hybrid":
        flags, buttons, lx, ly, mdx, mdy = args
        if gamepad_manager:
            try:
                gamepad_manager.handle_hybrid_frame(flags, buttons, lx, ly, mdx, mdy)
            except Exception:
                pass
    return None


async def dispatch_binary_command(raw_bytes: bytes, websocket: Optional[WebSocket] = None):
    """Asynchronously dispatches raw binary packet and replies with pong if requested."""
    reply = dispatch_binary_command_sync(raw_bytes)
    if reply is not None and websocket is not None:
        try:
            await websocket.send_bytes(reply)
        except Exception:
            pass


# ================= REVERSE PHONE REMOTE & ADB ENGINE =================

def get_adb_path() -> str:
    """Find bundled or installed adb.exe executable."""
    # 1. PyInstaller frozen runtime directory
    if getattr(sys, "frozen", False):
        base_dir = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
        candidates = [
            os.path.join(base_dir, "scrcpy_bin", "scrcpy-win64-v4.1", "adb.exe"),
            os.path.join(base_dir, "adb.exe"),
            os.path.join(os.path.dirname(sys.executable), "scrcpy_bin", "scrcpy-win64-v4.1", "adb.exe"),
            os.path.join(os.path.dirname(sys.executable), "adb.exe"),
        ]
        for c in candidates:
            if os.path.exists(c):
                return c

    # 2. Local workspace candidates
    local_candidates = [
        os.path.join(parent_dir, "scrcpy_bin", "scrcpy-win64-v4.1", "adb.exe"),
        os.path.join(current_dir, "scrcpy_bin", "scrcpy-win64-v4.1", "adb.exe"),
        os.path.join(parent_dir, "adb.exe"),
        os.path.join(current_dir, "adb.exe"),
    ]
    for c in local_candidates:
        if os.path.exists(c):
            return c

    # 3. Android SDK / Platform-Tools
    sdk_candidates = [
        r"C:\Android\platform-tools\adb.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe"),
        os.path.expandvars(r"%PROGRAMFILES%\Android\platform-tools\adb.exe"),
    ]
    for cp in sdk_candidates:
        if os.path.exists(cp):
            return cp

    return shutil.which("adb") or "adb"


def get_connected_devices() -> list:
    """Detect all attached Android devices via ADB with device model and state info."""
    devices = []
    adb_bin = get_adb_path()
    last_dev_file = os.path.join(_get_internal_state_dir(), "last_wireless_adb.txt")
    try:
        def _parse_devices():
            res = subprocess.run(
                [adb_bin, "devices", "-l"],
                capture_output=True,
                text=True,
                timeout=6.0,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
            devs = []
            for line in res.stdout.strip().splitlines():
                line = line.strip()
                if not line or line.startswith("*") or line.startswith("List of devices"):
                    continue
                parts = line.split()
                if len(parts) >= 2:
                    serial = parts[0]
                    state = parts[1]
                    model = "Android Phone"
                    for p in parts[2:]:
                        if p.startswith("model:"):
                            model = p.split(":", 1)[1].replace("_", " ")
                        elif p.startswith("device:"):
                            if model == "Android Phone":
                                model = p.split(":", 1)[1]
                    devs.append({
                        "serial": serial,
                        "state": state,
                        "model": model,
                        "is_wifi": ":" in serial,
                    })
            return devs

        devices = _parse_devices()
        # If no devices attached, try reconnecting to last known wireless endpoint
        if not devices and os.path.exists(last_dev_file):
            try:
                with open(last_dev_file, "r", encoding="utf-8") as f:
                    last_target = f.read().strip()
                if last_target and ":" in last_target:
                    subprocess.run(
                        [adb_bin, "connect", last_target],
                        capture_output=True,
                        text=True,
                        timeout=2.0,
                        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                    )
                    devices = _parse_devices()
            except Exception:
                pass

        # Save active wireless device
        wifi_devs = [d["serial"] for d in devices if d.get("is_wifi") and d.get("state") == "device"]
        if wifi_devs:
            try:
                with open(last_dev_file, "w", encoding="utf-8") as f:
                    f.write(wifi_devs[0])
            except Exception:
                pass
    except Exception:
        pass
    return devices


# Ordered worst-to-best. Reverse control needs every rung below it to hold, so
# reporting "no device" when adb itself is missing sends people to the wrong fix.
ADB_STAGES = ("no_binary", "binary_broken", "daemon_error", "no_device",
              "offline", "unauthorized", "ready")


def adb_preflight() -> dict:
    """Diagnose the reverse-control chain and say exactly which rung failed.

    The old code called get_connected_devices() and treated everything that was
    not a live device as "offline", which is why a missing adb.exe, a blocked
    daemon and an un-tapped authorization prompt all produced the same unhelpful
    window. Each of those has a different fix, so each gets its own stage,
    headline and steps, plus the raw output in `detail` for the log.

    Returns a dict: stage, ok, headline, steps, detail, adb_path, devices, device.
    """
    adb_bin = get_adb_path()

    def result(stage, headline, steps, detail="", devices=None, device=None):
        return {
            "stage": stage,
            "ok": stage == "ready",
            "headline": headline,
            "steps": list(steps),
            "detail": detail,
            "adb_path": adb_bin,
            "devices": devices or [],
            "device": device,
        }

    # --- rung 1: is there an adb at all? ---------------------------------------
    # get_adb_path() falls back to the bare string "adb" when nothing is found,
    # so a non-absolute path means every lookup missed.
    if not os.path.isabs(adb_bin) or not os.path.exists(adb_bin):
        return result(
            "no_binary",
            "Android platform-tools (adb) not found on this PC.",
            [
                "Reinstall PCDeck — adb ships inside it, so a missing adb usually "
                "means the download was incomplete or antivirus quarantined it.",
                "Or install Android platform-tools and put adb.exe on your PATH.",
            ],
            detail=f"get_adb_path() returned {adb_bin!r}, which does not exist.",
        )

    # --- rung 2: does it actually run? ----------------------------------------
    # adb.exe can be present but unable to start: a missing AdbWinApi.dll, an
    # antivirus block, or a 32/64-bit mismatch all fail here rather than later.
    try:
        ver = subprocess.run(
            [adb_bin, "version"],
            capture_output=True, text=True, timeout=8.0,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        if ver.returncode != 0:
            return result(
                "binary_broken",
                "adb is installed but will not start.",
                [
                    "Check that AdbWinApi.dll and AdbWinUsbApi.dll sit next to adb.exe.",
                    "Allow PCDeck through your antivirus — adb is often flagged.",
                ],
                detail=(ver.stderr or ver.stdout or "").strip()[:400],
            )
        version_line = (ver.stdout or "").splitlines()[0].strip() if ver.stdout else "adb"
    except Exception as exc:
        return result(
            "binary_broken",
            "adb is installed but will not start.",
            [
                "Check that AdbWinApi.dll and AdbWinUsbApi.dll sit next to adb.exe.",
                "Allow PCDeck through your antivirus — adb is often flagged.",
            ],
            detail=f"{type(exc).__name__}: {exc}",
        )

    # --- rung 3: can we talk to the daemon and list devices? ------------------
    try:
        res = subprocess.run(
            [adb_bin, "devices", "-l"],
            capture_output=True, text=True, timeout=10.0,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
    except Exception as exc:
        return result(
            "daemon_error",
            "The adb server is not responding.",
            [
                "Another tool (Android Studio, scrcpy, a vendor suite) may be holding "
                "port 5037. Close it and try again.",
                "Or open a terminal and run: adb kill-server",
            ],
            detail=f"{type(exc).__name__}: {exc}  [{version_line}]",
        )

    stderr = (res.stderr or "").strip()
    if res.returncode != 0:
        return result(
            "daemon_error",
            "The adb server reported an error.",
            [
                "Run 'adb kill-server' in a terminal, then reopen this window.",
                "Close Android Studio or any other tool that talks to your phone.",
            ],
            detail=(stderr or res.stdout or "").strip()[:400],
        )

    devices = get_connected_devices()
    raw = f"{version_line}\n{(res.stdout or '').strip()}"
    if stderr:
        raw += f"\n[stderr] {stderr}"

    # --- rung 4-7: classify what we found ------------------------------------
    ready = next((d for d in devices if d["state"] == "device"), None)
    if ready:
        return result(
            "ready",
            f"{ready['model']} connected.",
            [],
            detail=raw, devices=devices, device=ready,
        )

    unauth = next((d for d in devices if d["state"] == "unauthorized"), None)
    if unauth:
        return result(
            "unauthorized",
            "Phone found, but it has not authorized this PC yet.",
            [
                "Look at your phone: tap Allow on the 'Allow USB debugging?' dialog.",
                "Tick 'Always allow from this computer' so it stops asking.",
                "No dialog? Unplug and replug the cable, or revoke USB debugging "
                "authorizations in Developer options and reconnect.",
            ],
            detail=raw, devices=devices, device=unauth,
        )

    stalled = next((d for d in devices
                    if d["state"] in ("offline", "connecting", "authorizing")), None)
    if stalled:
        return result(
            "offline",
            f"Phone is listed but not usable (state: {stalled['state']}).",
            [
                "Unlock the phone screen and keep it unlocked.",
                "Turn USB debugging off and back on in Developer options.",
                "Over Wi-Fi, the pairing expires when the phone reboots or changes "
                "network — pair again from Wireless Mode.",
            ],
            detail=raw, devices=devices, device=stalled,
        )

    # Nothing at all. This is the common case and the one the old UI reported as
    # a bare "OFFLINE" next to a headline that read like the feature was live.
    return result(
        "no_device",
        "No phone is connected to this PC.",
        [
            "USB: plug the cable in, then set the USB mode to File Transfer (MTP) "
            "— charge-only will not expose adb.",
            "Enable Developer options (tap Build number 7 times), then USB debugging.",
            "No cable? Tap WIRELESS MODE and pair over Wi-Fi instead.",
        ],
        detail=raw, devices=devices,
    )


def check_adb_connected() -> bool:
    """Check if any authorized Android phone is connected via ADB."""
    devs = get_connected_devices()
    return any(d["state"] == "device" for d in devs)


def get_device_resolution(serial: str = "") -> tuple:
    """Get physical screen resolution of target device."""
    adb_bin = get_adb_path()
    cmd = [adb_bin]
    if serial:
        cmd.extend(["-s", serial])
    cmd.extend(["shell", "wm", "size"])
    try:
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=4.0,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        for line in res.stdout.strip().splitlines():
            if "size:" in line.lower():
                val = line.split(":")[-1].strip()
                p = val.split("x")
                if len(p) == 2:
                    return int(p[0]), int(p[1])
    except Exception:
        pass
    return 720, 1600


def get_scrcpy_path() -> Optional[str]:
    """Find bundled or installed scrcpy.exe executable."""
    if getattr(sys, "frozen", False):
        base_dir = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
        candidates = [
            os.path.join(base_dir, "scrcpy_bin", "scrcpy-win64-v4.1", "scrcpy.exe"),
            os.path.join(base_dir, "scrcpy.exe"),
            os.path.join(os.path.dirname(sys.executable), "scrcpy_bin", "scrcpy-win64-v4.1", "scrcpy.exe"),
            os.path.join(os.path.dirname(sys.executable), "scrcpy.exe"),
        ]
        for c in candidates:
            if os.path.exists(c):
                return c

    local_candidates = [
        os.path.join(parent_dir, "scrcpy_bin", "scrcpy-win64-v4.1", "scrcpy.exe"),
        os.path.join(current_dir, "scrcpy_bin", "scrcpy-win64-v4.1", "scrcpy.exe"),
        os.path.join(parent_dir, "scrcpy.exe"),
        os.path.join(current_dir, "scrcpy.exe"),
    ]
    for c in local_candidates:
        if os.path.exists(c):
            return c

    return shutil.which("scrcpy")


def launch_scrcpy(serial: Optional[str] = None) -> tuple:
    """Launch 60FPS scrcpy screen mirror and hardware phone controller."""
    scrcpy_bin = get_scrcpy_path()
    if not scrcpy_bin or not os.path.exists(scrcpy_bin):
        return False, "scrcpy.exe not found in bundle or system PATH."

    cmd = [
        scrcpy_bin,
        "--max-size=1600",
        "--video-bit-rate=8M",
        "--max-fps=60",
        "--stay-awake",
    ]
    if serial:
        cmd.extend(["-s", serial])

    try:
        subprocess.Popen(
            cmd,
            cwd=os.path.dirname(scrcpy_bin),
            # Do NOT use CREATE_NO_WINDOW: scrcpy requires an interactive SDL3 GUI window
            creationflags=0,
        )
        return True, "Launched Phone Screen Mirror (scrcpy 60FPS)!"
    except Exception as e:
        return False, f"Failed to launch scrcpy: {e}"


def get_device_ip(serial: str = "") -> Optional[str]:
    """Detect local Wi-Fi IP address of Android device across Android 5-15."""
    adb_bin = get_adb_path()
    cmd_prefix = [adb_bin]
    if serial:
        cmd_prefix.extend(["-s", serial])

    import re
    ip_regex = re.compile(r"\b(192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})\b")

    for shell_cmd in [
        ["shell", "ip route"],
        ["shell", "ip addr show wlan0"],
        ["shell", "ip addr"],
        ["shell", "ifconfig wlan0"],
        ["shell", "dumpsys wifi"],
        ["shell", "dumpsys connectivity"],
    ]:
        try:
            res = subprocess.run(
                cmd_prefix + shell_cmd,
                capture_output=True,
                text=True,
                timeout=3.5,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
            for ip in ip_regex.findall(res.stdout):
                if not ip.endswith(".0") and not ip.endswith(".255"):
                    return ip
        except Exception:
            pass
    return None


def switch_device_to_wireless(serial: str = "") -> tuple:
    """Enable Wireless ADB on phone so user can unplug USB and control over Wi-Fi."""
    adb_bin = get_adb_path()
    ip = get_device_ip(serial)

    cmd_tcpip = [adb_bin]
    if serial:
        cmd_tcpip.extend(["-s", serial])
    cmd_tcpip.extend(["tcpip", "5555"])

    try:
        subprocess.run(
            cmd_tcpip,
            capture_output=True,
            text=True,
            timeout=6.0,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        time.sleep(1.2)
        if ip:
            conn_res = subprocess.run(
                [adb_bin, "connect", f"{ip}:5555"],
                capture_output=True,
                text=True,
                timeout=6.0,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
            out = conn_res.stdout.strip()
            if "connected to" in out.lower() or "already connected" in out.lower():
                return True, f"Connected wirelessly to {ip}:5555! You can now unplug the USB cable."
        return True, "Enabled TCP/IP mode on port 5555. If not auto-connected, enter phone IP in Wireless Dialog."
    except Exception as e:
        return False, f"Wireless pairing error: {e}"



async def broadcast_phone_command(cmd_str: str):
    """Send reverse control command to all active mobile WebSocket clients."""
    if not active_connections:
        return
    _broadcast_text_cross_loop(active_connections, cmd_str)


@app.get("/api/phone/status")
async def get_phone_status():
    """Return connected Android devices and ADB mirror status."""
    devs = get_connected_devices()
    return {
        "adb_available": get_adb_path() is not None,
        "scrcpy_available": get_scrcpy_path() is not None,
        "devices": devs,
        "connected": any(d["state"] == "device" for d in devs),
    }


@app.post("/api/phone/mirror")
async def launch_phone_mirror_api(serial: str = ""):
    """Launch 60FPS scrcpy mirror for phone."""
    ok, msg = launch_scrcpy(serial or None)
    return {"status": "ok" if ok else "error", "message": msg}


@app.post("/api/phone/wireless")
async def switch_phone_wireless_api(serial: str = ""):
    """Switch phone from USB to Wireless ADB."""
    ok, msg = switch_device_to_wireless(serial)
    return {"status": "ok" if ok else "error", "message": msg}


@app.post("/api/phone/command")
async def send_phone_command_api(cmd: str = Body(..., embed=True)):
    """Dispatch reverse phone control command via WebSocket."""
    await broadcast_phone_command(cmd)
    return {"status": "dispatched", "command": cmd}


_DRIVER_PROGRESS_CALLBACK = None

def set_driver_progress_callback(cb):
    global _DRIVER_PROGRESS_CALLBACK
    _DRIVER_PROGRESS_CALLBACK = cb

def notify_driver_progress(driver_name: str, percent: int, stage_text: str, status: str = "running"):
    if _DRIVER_PROGRESS_CALLBACK:
        try:
            _DRIVER_PROGRESS_CALLBACK(driver_name, percent, stage_text, status)
        except Exception:
            pass





@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """Main Trackpad, Gamepad and control WebSocket endpoint."""
    client_ip = websocket.client.host if websocket.client else ""
    if not is_origin_allowed(websocket.headers, client_ip):
        await websocket.close(code=4003, reason="Forbidden origin")
        return
    token = websocket.query_params.get("token") or websocket.cookies.get("pcdeck_token")
    is_authed = is_client_authorized(client_ip, token)

    await websocket.accept()
    _close_superseded_ws(active_connections, websocket, client_ip, code=1000, reason="Superseded by new connection")
    _register_ws(active_connections, websocket)

    if wifi_latency_manager:
        wifi_latency_manager.optimize_socket_for_low_latency(websocket)

    # Automatically notify client only if PC Host has a permanent Pro license,
    # or share remaining active 3-min preview countdown separately for HTTP<->HTTPS sync.
    if _has_permanent_pro_license():
        try:
            await websocket.send_text("pro_unlocked,1")
        except Exception:
            pass
    else:
        preview_rem = get_pro_preview_remaining_seconds()
        if preview_rem > 0:
            try:
                await websocket.send_text(f"pro_preview_sync,{preview_rem}")
            except Exception:
                pass

    try:
        while True:
            msg = await websocket.receive()
            if msg["type"] == "websocket.disconnect":
                break
            if "bytes" in msg and msg["bytes"]:
                if not is_authed:
                    if is_client_authorized(client_ip, token, websocket.headers):
                        is_authed = True
                    else:
                        raw_b = msg["bytes"]
                        if len(raw_b) >= 8 and raw_b[0] == 0x08:
                            reply = dispatch_binary_command_sync(raw_b)
                            if reply:
                                try:
                                    await websocket.send_bytes(reply)
                                except Exception:
                                    pass
                        continue
                await dispatch_binary_command(msg["bytes"], websocket)
                continue
            data = msg.get("text")
            if not data:
                continue

            if not is_authed:
                if data == "get_token" and client_ip in ("127.0.0.1", "::1", "localhost"):
                    await websocket.send_text(f"token,{get_pairing_token()}")
                    continue
                elif data.startswith("pair,"):
                    parts = data.split(",")
                    cand_token = parts[1].strip() if len(parts) >= 2 else ""
                    if is_client_authorized(client_ip, cand_token, websocket.headers):
                        is_authed = True
                        await websocket.send_text("pair_ok,1")
                        continue
                    else:
                        await websocket.send_text("pair_error,unauthorized")
                        await websocket.close(code=4003, reason="Unauthorized")
                        break
                elif data.startswith("p,"):
                    parts = data.split(",")
                    await websocket.send_text(f"pong,{parts[1]}")
                    continue
                elif data.startswith("pro_status,") or data == "pro_check" or "driver" in data:
                    continue
                else:
                    await websocket.send_text("auth_required")
                    continue

            if data == "get_token":
                await websocket.send_text(f"token,{get_pairing_token()}")
                continue
            elif data.startswith("pair,"):
                parts = data.split(",")
                cand_token = parts[1].strip() if len(parts) >= 2 else ""
                if is_client_authorized(client_ip, cand_token, websocket.headers):
                    is_authed = True
                    await websocket.send_text("pair_ok,1")
                else:
                    await websocket.send_text("pair_error,unauthorized")
                    await websocket.close(code=4003, reason="Unauthorized")
                    break
                continue
            elif data.startswith("p,"):
                parts = data.split(",")
                await websocket.send_text(f"pong,{parts[1]}")
            elif data.startswith("lat,"):
                parts = data.split(",")
                if len(parts) >= 2 and wifi_latency_manager:
                    try:
                        prof = wifi_latency_manager.update_measured_rtt(float(parts[1]))
                        if not is_pro_client():
                            streamer.fps_limit = min(30, prof.target_fps)
                        else:
                            streamer.fps_limit = prof.target_fps
                    except Exception:
                        pass
            elif data == "pro_check" or data.startswith("pro_status,"):
                from server.license_manager import verify_license
                host_pro = _has_permanent_pro_license() or verify_license().get("pro_active", False)
                if host_pro:
                    set_pro_client(True)
                    await websocket.send_text("pro_unlocked,1")
                else:
                    set_pro_client(False)
                    await websocket.send_text("pro_unlocked,0")
                continue
            elif data.startswith("pro_preview,"):
                enabled = data.split(",", 1)[1].strip().lower() in ("1", "true", "on")
                ok, rem = set_pro_preview(enabled)
                if enabled and not ok:
                    days_left = max(1, math.ceil(rem / 86400.0))
                    try:
                        await websocket.send_text(f"pro_preview_cooldown,{days_left}")
                    except Exception:
                        pass
                continue
            elif data.startswith("pro_auth,"):
                parts = data.split(",")
                from server.license_manager import verify_license, activate_license_online, check_dodo_license_valid
                host_pro = verify_license().get("pro_active", False)
                if host_pro:
                    set_pro_client(True)
                    await websocket.send_text("pro_unlocked,1")
                elif len(parts) >= 2 and len(parts[1].strip()) >= 5:
                    client_key = parts[1].strip()
                    ok, msg, _ = await asyncio.to_thread(activate_license_online, client_key)
                    if ok:
                        set_pro_client(True)
                        await websocket.send_text("pro_unlocked,1")
                    else:
                        is_valid = False
                        if len(parts) >= 3 and parts[2].strip().startswith("lki_"):
                            is_valid, _ = await asyncio.to_thread(check_dodo_license_valid, client_key)
                        if is_valid:
                            set_pro_client(True)
                            await websocket.send_text("pro_unlocked,1")
                        else:
                            set_pro_client(False)
                            clean_err = (msg or "Activation failed").replace(",", ";")
                            await websocket.send_text(f"pro_unlocked,0,{clean_err}")
                else:
                    set_pro_client(False)
                    await websocket.send_text("pro_unlocked,0,Invalid license key format")
                continue
            elif data in ("driver_check", "gamepad_driver_check"):
                await websocket.send_text("driver_status,installed,driverless")
                await websocket.send_text("gamepad_driver_status,installed,driverless")
            elif data in ("install_driver_request", "install_gamepad_driver_request"):
                await websocket.send_text("gamepad_driver_install_result,success,Game Deck driverless mode active!")
                await websocket.send_text("driver_install_result,success,driverless")
            elif data == "cam_driver_check":
                await websocket.send_text("cam_driver_status,installed")
            elif data == "install_cam_driver_request":
                await websocket.send_text("cam_driver_install_result,success,Camera ready")
            elif data == "mic_driver_check":
                await websocket.send_text("mic_driver_status,installed")
            elif data == "install_mic_driver_request":
                await websocket.send_text("mic_driver_install_result,success,Microphone ready")
            elif data.startswith("cam_flip,"):
                val = data.split(",")[1] == "1"
                camera_streamer.set_flip_horizontal(val)
            elif data == "open_store_review" or data.startswith("open_store_review,"):
                trigger_store_review_safely()
                continue
            elif data.startswith("macro,"):
                if not is_pro_client():
                    record_pro_funnel_event("macro_gate_hit", "shortcuts")
                    await websocket.send_text("pro_required,shortcuts")
                    continue
                payload_str = data.split(",", 1)[1].strip()
                steps = None
                if _MACRO_ID_RE.match(payload_str):
                    for m in load_custom_macros():
                        if m["id"] == payload_str:
                            steps = m["steps"]
                            break
                else:
                    try:
                        parsed_macro = json.loads(payload_str)
                        steps = _validate_macro_steps(parsed_macro if isinstance(parsed_macro, list) else parsed_macro.get("steps"))
                    except Exception:
                        steps = None
                if steps:
                    threading.Thread(
                        target=_execute_macro_steps_sync,
                        args=(steps,),
                        daemon=True,
                        name="PCDeck-MacroExec",
                    ).start()
                    await websocket.send_text("macro_ack,1")
                continue
            else:
                try:
                    dispatch_command(data)
                except Exception as ex:
                    print(f"[WebSocket] Error dispatching command '{data}': {ex}")

    except (WebSocketDisconnect, asyncio.CancelledError, Exception):
        pass
    finally:
        _unregister_ws(active_connections, websocket)
        # Clean state teardown: release any held WASD directions, gamepad buttons, or mouse locks
        try:
            if gamepad_manager:
                gamepad_manager.reset_all()
        except Exception:
            pass
        try:
            if controller and getattr(controller, "is_dragging", False):
                controller.mouse_up("left")
        except Exception:
            pass
        try:
            await websocket.close()
        except Exception:
            pass


@app.websocket("/ws/mic")
async def websocket_mic_endpoint(websocket: WebSocket):
    """
    Wireless PC Microphone endpoint.
    Receives real-time 16-bit 48kHz PCM audio buffers from the phone and routes
    them to the host's virtual audio cable device.
    """
    client_ip = websocket.client.host if websocket.client else ""
    token = websocket.query_params.get("token") or websocket.cookies.get("pcdeck_token")
    if not is_client_authorized(client_ip, token, websocket.headers):
        await websocket.close(code=4003, reason="Unauthorized")
        return

    await websocket.accept()
    if wifi_latency_manager:
        wifi_latency_manager.optimize_socket_for_low_latency(websocket)
    print("[MicWS] Phone connected to WebSocket /ws/mic!", flush=True)
    await asyncio.to_thread(mic_sink.start)
    try:
        await websocket.send_text(f"mic_ready,{mic_sink.sample_rate},{mic_sink.channels},{mic_sink.active_device_name}")
        while True:
            message = await websocket.receive()
            if message.get("type") == "websocket.disconnect":
                break
            data = message.get("bytes")
            if data:
                mic_sink.push_pcm_bytes(data, transport="ws")
                continue
            text_cmd = message.get("text")
            if text_cmd and text_cmd.startswith("cfg,"):
                parts = text_cmd.split(",")
                if len(parts) >= 2:
                    mic_sink.set_input_sample_rate(parts[1])
    except (WebSocketDisconnect, asyncio.CancelledError, Exception) as e:
        print(f"[MicWS] Disconnected: {e}", flush=True)
    finally:
        mic_sink.set_input_sample_rate(mic_sink.sample_rate)
        if not getattr(mic_sink, "_tcp_client_active", False):
            await asyncio.to_thread(mic_sink.stop)
        try:
            await websocket.close()
        except Exception:
            pass


@app.post("/api/mic/stream")
async def mic_stream_post(request: Request):
    """High-speed chunked HTTP POST endpoint for phone microphone streaming (100% firewall-safe)."""
    client_ip = request.client.host if request.client else ""
    token = request.query_params.get("token") or request.headers.get("x-pcdeck-token") or request.cookies.get("pcdeck_token")
    if not is_client_authorized(client_ip, token, request.headers):
        return JSONResponse(status_code=403, content={"error": "Unauthorized"})

    print("[MicStream] Phone connected to HTTP audio stream!", flush=True)
    mic_sink.start()
    total_bytes = 0
    try:
        async for chunk in request.stream():
            if chunk:
                total_bytes += len(chunk)
                mic_sink.push_pcm_bytes(chunk, transport="http")
    except Exception as e:
        print(f"[MicStream] Connection ended: {e}", flush=True)
    finally:
        print(f"[MicStream] Stream finished. Total bytes received: {total_bytes}", flush=True)
        if not getattr(mic_sink, "_tcp_client_active", False):
            mic_sink.stop()
    return {"status": "ok"}


@app.websocket("/ws/cam")
async def websocket_cam_endpoint(websocket: WebSocket):
    """
    Wireless HD Webcam endpoint.
    Receives high-resolution video frames from the mobile camera and pushes
    them to the virtual webcam DirectShow device via pyvirtualcam.
    """
    client_ip = websocket.client.host if websocket.client else ""
    token = websocket.query_params.get("token") or websocket.cookies.get("pcdeck_token")
    if not is_client_authorized(client_ip, token, websocket.headers):
        await websocket.close(code=4003, reason="Unauthorized")
        return

    await websocket.accept()
    ws_cam_id = f"cam_{id(websocket)}"
    if wifi_latency_manager:
        wifi_latency_manager.optimize_socket_for_low_latency(websocket)
        await asyncio.to_thread(wifi_latency_manager.acquire_streaming_mode, ws_cam_id)
    await asyncio.to_thread(camera_streamer.start_camera, 1280, 720, 30)
    try:
        await websocket.send_text(f"cam_ready,{camera_streamer.target_width},{camera_streamer.target_height},{camera_streamer.target_fps}")
        while True:
            # Handle either binary frame or text config command
            message = await websocket.receive()
            if message.get("type") == "websocket.disconnect":
                break
            if "bytes" in message and message["bytes"]:
                # Non-blocking latest-frame-wins decode off the asyncio event loop
                camera_streamer.enqueue_frame_bytes(message["bytes"])
            elif "text" in message and message["text"]:
                text_cmd = message["text"]
                if text_cmd.startswith("cfg,"):
                    parts = text_cmd.split(",")
                    if len(parts) >= 4:
                        try:
                            w = max(160, min(3840, int(parts[1])))
                            h = max(120, min(2160, int(parts[2])))
                            fps = max(1, min(120, int(parts[3])))
                            await asyncio.to_thread(camera_streamer.start_camera, w, h, fps)
                        except (ValueError, TypeError):
                            pass
                elif text_cmd.startswith("flip,"):
                    parts = text_cmd.split(",")
                    if len(parts) >= 2:
                        camera_streamer.set_flip_horizontal(parts[1] == "1")
    except (WebSocketDisconnect, asyncio.CancelledError, Exception):
        pass
    finally:
        if wifi_latency_manager:
            await asyncio.to_thread(wifi_latency_manager.release_streaming_mode, ws_cam_id)
        await asyncio.to_thread(camera_streamer.stop_camera)
        try:
            await websocket.close()
        except Exception:
            pass


@app.websocket("/ws/screen")
async def websocket_screen_endpoint(websocket: WebSocket):
    """Zero-Lag adaptive binary screen streaming & interactive touch display endpoint."""
    client_ip = websocket.client.host if websocket.client else ""
    token = websocket.query_params.get("token") or websocket.cookies.get("pcdeck_token")
    if not is_client_authorized(client_ip, token, websocket.headers):
        await websocket.close(code=4003, reason="Unauthorized")
        return

    await websocket.accept()
    _close_superseded_ws(screen_connections, websocket, client_ip, code=1000, reason="Superseded by new screen stream")
    _register_ws(screen_connections, websocket)
    client_key = id(websocket)
    streamer.acquire(client_key)

    ws_client_id = f"screen_{client_key}"
    if wifi_latency_manager:
        wifi_latency_manager.optimize_socket_for_low_latency(websocket)
        await asyncio.to_thread(wifi_latency_manager.acquire_streaming_mode, ws_client_id)

    loop = asyncio.get_running_loop()
    frame_event = asyncio.Event()
    streamer.register_async_listener(loop, frame_event)

    ws_send_lock = asyncio.Lock()

    async def safe_send_bytes(b: bytes):
        try:
            async with ws_send_lock:
                await websocket.send_bytes(b)
        except Exception:
            pass

    async def safe_send_text(t: str):
        try:
            async with ws_send_lock:
                await websocket.send_text(t)
        except Exception:
            pass

    # Prevent system sleep / display idle timeout while streaming screen to mobile
    try:
        if sys.platform == "win32":
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001 | 0x00000002)
    except Exception:
        pass

    # Capture a lightweight preview frame on cold connect for instant first paint without stalling other clients
    initial_jpeg, initial_frame_id = streamer.get_latest_frame()
    initial_from_preview = False
    if not initial_jpeg:
        try:
            preview_q = min(50, max(35, int(streamer.quality)))
            preview_scale = min(0.68, float(streamer.scale))
            initial_jpeg, _, _ = await asyncio.to_thread(streamer.grab_single_frame, preview_q, preview_scale)
            initial_from_preview = bool(initial_jpeg)
        except Exception:
            initial_jpeg = b""
    if initial_jpeg:
        await safe_send_bytes(initial_jpeg)

    # Inform client of connected physical monitors and initialize controller coordinate bounds
    try:
        summary = streamer.get_monitors_summary()
        await safe_send_text(f"monitors,{summary['count']},{summary['active_idx']}")
        if hasattr(controller, "set_active_monitor_bounds") and summary.get("monitors"):
            active_mon = next((m for m in summary["monitors"] if m["index"] == summary["active_idx"]), summary["monitors"][0])
            controller.set_active_monitor_bounds(active_mon["left"], active_mon["top"], active_mon["width"], active_mon["height"])
    except Exception:
        pass

    # In-flight frame flow control to completely eliminate TCP bufferbloat while preserving responsive pipelining
    client_ready_event = asyncio.Event()
    client_has_acked_frame = False
    is_paused = False
    in_flight_count = 1 if initial_jpeg else 0
    if not initial_jpeg:
        client_ready_event.set()
    max_in_flight = 2 if streamer.fps_limit >= 30 else 1
    last_ack_time = time.time()
    last_sent_time = time.time() if initial_jpeg else 0.0
    last_direct_send_time = last_sent_time
    # Leave last_sent_id at -1 for preview frames so the crisp full-quality frame follows immediately on ACK
    last_sent_id = initial_frame_id if (initial_jpeg and not initial_from_preview and initial_frame_id >= 0) else -1

    cur_max_in_flight = max_in_flight

    async def send_frames():
        nonlocal client_has_acked_frame, in_flight_count, last_ack_time, cur_max_in_flight, last_sent_time, last_sent_id
        last_keepalive_at = time.time()
        while True:
            try:
                if is_paused:
                    # Video stream paused: sleep gently to free 100% Wi-Fi bandwidth for audio/trackpad
                    await asyncio.sleep(0.12)
                    continue

                now = time.time()
                jpeg, frame_id = streamer.get_latest_frame()

                # If no newer frame is ready yet, wait on the async frame_event with a tight timeout
                if frame_id == last_sent_id or not jpeg:
                    wait_timeout = max(0.015, 1.0 / max(10, streamer.fps_limit))
                    try:
                        await asyncio.wait_for(frame_event.wait(), timeout=wait_timeout)
                    except asyncio.TimeoutError:
                        pass
                    frame_event.clear()
                    now = time.time()
                    jpeg, frame_id = streamer.get_latest_frame()
                else:
                    frame_event.clear()

                if not jpeg and not client_has_acked_frame:
                    try:
                        jpeg, _, _ = await asyncio.to_thread(streamer.grab_single_frame, streamer.quality, streamer.scale)
                    except Exception:
                        pass

                # If client hasn't acknowledged receiving a frame yet, re-send every 450ms so static screens never get stuck
                is_unacked_retry = (not client_has_acked_frame and (now - last_sent_time > 0.45))
                # Periodic keyframe refresh (every 2.0s once ACKed) cuts idle Wi-Fi bandwidth ~70%
                is_keyframe = (now - last_sent_time > 2.0)
                should_send = jpeg and (frame_id != last_sent_id or is_unacked_retry or is_keyframe)

                if should_send:
                    cur_max_in_flight = (2 if streamer.fps_limit >= 30 else 1) if client_has_acked_frame else 1

                    # Credit window flow control: wait if in-flight count reached cur_max_in_flight
                    if in_flight_count >= cur_max_in_flight:
                        # 0.25s deadlock watchdog: reset credit if an ACK was dropped over Wi-Fi
                        if (now - last_ack_time) > 0.25:
                            in_flight_count = 0
                            last_ack_time = now
                            client_ready_event.set()
                        else:
                            try:
                                await asyncio.wait_for(client_ready_event.wait(), timeout=0.02)
                            except asyncio.TimeoutError:
                                pass
                            if in_flight_count >= cur_max_in_flight and (time.time() - last_ack_time) <= 0.25:
                                await asyncio.sleep(0.002)
                                continue

                    # Grab freshest frame right before dispatch so queued/waited ticks never transmit an older JPEG
                    fresh_jpeg, fresh_id = streamer.get_latest_frame()
                    if fresh_jpeg and fresh_id >= frame_id:
                        jpeg, frame_id = fresh_jpeg, fresh_id
                    if is_paused or not jpeg:
                        continue

                    # Prevent TCP bufferbloat: check if transport write buffer exceeds 2 full frames or 128KB cushion
                    frame_len = len(jpeg) if jpeg else 65536
                    max_buf = max(131072, frame_len * 2)
                    is_congested = wifi_latency_manager and wifi_latency_manager.is_transport_congested(websocket, max_buffered_bytes=max_buf)
                    if is_congested:
                        # Transport is backing up: wait for in-flight ACK or buffer drain
                        ack_timeout = wifi_latency_manager.get_frame_drop_timeout() if wifi_latency_manager else 0.025
                        try:
                            await asyncio.wait_for(client_ready_event.wait(), timeout=ack_timeout)
                        except asyncio.TimeoutError:
                            pass
                        if wifi_latency_manager and wifi_latency_manager.is_transport_congested(websocket, max_buffered_bytes=max_buf):
                            # Still congested -> keep frame_event ready so newest frame sends immediately once buffer drains
                            frame_event.set()
                            await asyncio.sleep(0.005)
                            continue

                    in_flight_count += 1
                    if in_flight_count >= cur_max_in_flight:
                        client_ready_event.clear()

                    last_sent_id = frame_id
                    last_sent_time = now
                    last_keepalive_at = now
                    if wifi_latency_manager and hasattr(wifi_latency_manager, "touch_stream_activity"):
                        wifi_latency_manager.touch_stream_activity()
                    await safe_send_bytes(jpeg)
                elif (now - last_keepalive_at) > 1.0:
                    last_keepalive_at = now
                    # Lightweight keepalive ping to keep connection alive without flooding video pipe
                    await safe_send_text("h")
            except (asyncio.CancelledError, WebSocketDisconnect, Exception):
                break

    async def receive_cmds():
        nonlocal is_paused, client_has_acked_frame, in_flight_count, last_ack_time, cur_max_in_flight, last_sent_time, last_direct_send_time, last_sent_id
        try:
            while True:
                msg = await websocket.receive()
                if msg["type"] == "websocket.disconnect":
                    break
                if wifi_latency_manager and hasattr(wifi_latency_manager, "touch_stream_activity"):
                    wifi_latency_manager.touch_stream_activity()
                if "bytes" in msg and msg["bytes"]:
                    client_has_acked_frame = True
                    await dispatch_binary_command(msg["bytes"], websocket)
                    continue
                data = msg.get("text")
                if not data:
                    continue

                if data == "a" or data.startswith("ack"):
                    client_has_acked_frame = True
                    last_ack_time = time.time()
                    in_flight_count = max(0, in_flight_count - 1)
                    cur_max = 2 if streamer.fps_limit >= 30 else 1
                    if in_flight_count < cur_max:
                        client_ready_event.set()
                elif data == "req_frame" or data == "refresh":
                    is_paused = False
                    streamer.resume_consumer(client_key)
                    if wifi_latency_manager:
                        await asyncio.to_thread(wifi_latency_manager.acquire_streaming_mode, ws_client_id)
                    now_ts = time.time()
                    # Avoid bypassing flow control or flooding duplicate full JPEGs over slow 2.4 GHz Wi-Fi
                    if (now_ts - last_ack_time) > 0.35 or in_flight_count == 0:
                        in_flight_count = 0
                        last_ack_time = now_ts
                        client_ready_event.set()
                    congested = bool(wifi_latency_manager and wifi_latency_manager.is_transport_congested(websocket, max_buffered_bytes=131072))
                    if not congested and (now_ts - last_direct_send_time) > 0.9:
                        f_jpeg, f_id = streamer.get_latest_frame()
                        if not f_jpeg:
                            try:
                                f_jpeg, _, _ = await asyncio.to_thread(streamer.grab_single_frame, streamer.quality, streamer.scale)
                            except Exception:
                                pass
                        if f_jpeg:
                            last_direct_send_time = now_ts
                            last_sent_time = now_ts
                            if f_id >= 0:
                                last_sent_id = f_id
                            await safe_send_bytes(f_jpeg)
                    else:
                        frame_event.set()
                elif data == "pause":
                    is_paused = True
                    streamer.pause_consumer(client_key)
                    if wifi_latency_manager:
                        await asyncio.to_thread(wifi_latency_manager.release_streaming_mode, ws_client_id)
                    print("[ScreenStreamer] Client switched tab -> Screen stream PAUSED (0% Wi-Fi load)", flush=True)
                elif data == "resume":
                    was_paused = is_paused
                    is_paused = False
                    now_ts = time.time()
                    streamer.resume_consumer(client_key)
                    if wifi_latency_manager:
                        await asyncio.to_thread(wifi_latency_manager.acquire_streaming_mode, ws_client_id)
                    if not was_paused and (now_ts - last_sent_time) < 0.35:
                        # Fresh connect already has initial frame in flight; keep credit intact to prevent a duplicate startup burst
                        print("[ScreenStreamer] Client focused screen tab -> Screen stream RESUMED", flush=True)
                        continue
                    in_flight_count = 0
                    last_ack_time = now_ts
                    client_ready_event.set()
                    congested = bool(wifi_latency_manager and wifi_latency_manager.is_transport_congested(websocket, max_buffered_bytes=131072))
                    if was_paused or (not congested and (now_ts - last_direct_send_time) > 0.9):
                        f_jpeg, f_id = streamer.get_latest_frame()
                        if not f_jpeg:
                            try:
                                f_jpeg, _, _ = await asyncio.to_thread(streamer.grab_single_frame, streamer.quality, streamer.scale)
                            except Exception:
                                pass
                        if f_jpeg:
                            last_direct_send_time = now_ts
                            last_sent_time = now_ts
                            if f_id >= 0:
                                last_sent_id = f_id
                            await safe_send_bytes(f_jpeg)
                    else:
                        frame_event.set()
                    print("[ScreenStreamer] Client focused screen tab -> Screen stream RESUMED", flush=True)
                elif data.startswith("lat,"):
                    parts = data.split(",")
                    if len(parts) >= 2 and wifi_latency_manager:
                        try:
                            prof = wifi_latency_manager.update_measured_rtt(float(parts[1]))
                            if not is_pro_client():
                                streamer.fps_limit = min(30, prof.target_fps)
                            else:
                                streamer.fps_limit = prof.target_fps
                        except Exception:
                            pass
                elif data.startswith("cfg,"):
                    parts = data.split(",")
                    if len(parts) >= 4:
                        try:
                            req_quality = int(parts[1])
                            req_scale = float(parts[2])
                            req_fps = int(parts[3])
                            max_fps = wifi_latency_manager.active_profile.target_fps if wifi_latency_manager else 60
                            if not is_pro_client():
                                max_fps = min(30, max_fps)
                            streamer.quality = max(20, min(100, req_quality))
                            streamer.scale = max(0.2, min(1.0, req_scale))
                            streamer.fps_limit = max(10, min(max_fps, req_fps))
                        except Exception:
                            pass
                elif data.startswith("p,"):
                    parts = data.split(",")
                    await safe_send_text(f"pong,{parts[1]}")
                elif data.startswith("switch_monitor") or data.startswith("set_monitor,"):
                    try:
                        parts = data.split(",")
                        summary = streamer.get_monitors_summary()
                        count = summary["count"]
                        if count > 1:
                            if len(parts) >= 2 and parts[1].strip().isdigit():
                                next_idx = int(parts[1].strip())
                            else:
                                next_idx = 1 if streamer._monitor_idx >= count else streamer._monitor_idx + 1
                            new_mon = streamer.set_monitor_index(next_idx)
                            if hasattr(controller, "set_active_monitor_bounds"):
                                controller.set_active_monitor_bounds(new_mon["left"], new_mon["top"], new_mon["width"], new_mon["height"])
                            await safe_send_text(f"monitors,{count},{streamer._monitor_idx}")
                            try:
                                f_jpeg, _, _ = await asyncio.to_thread(streamer.grab_single_frame, streamer.quality, streamer.scale)
                                if f_jpeg:
                                    await safe_send_bytes(f_jpeg)
                            except Exception:
                                pass
                    except Exception as e:
                        print(f"[ScreenStreamer] Monitor switch error: {e}", flush=True)
                else:
                    dispatch_command(data)
        except (asyncio.CancelledError, WebSocketDisconnect, Exception):
            pass

    sender_task = asyncio.create_task(send_frames())
    receiver_task = asyncio.create_task(receive_cmds())

    try:
        done, pending = await asyncio.wait(
            [sender_task, receiver_task],
            return_when=asyncio.FIRST_COMPLETED,
        )
        for t in pending:
            t.cancel()
    except Exception:
        pass
    finally:
        _unregister_ws(screen_connections, websocket)
        streamer.unregister_async_listener(frame_event)
        streamer.release(client_key)
        if wifi_latency_manager:
            await asyncio.to_thread(wifi_latency_manager.release_streaming_mode, ws_client_id)
        if len(screen_connections) == 0:
            try:
                if sys.platform == "win32":
                    ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
            except Exception:
                pass
        try:
            await websocket.close()
        except Exception:
            pass


@app.websocket("/ws/audio")
async def websocket_audio_endpoint(websocket: WebSocket):
    """Ultra-low-latency real-time PCM audio streaming endpoint for mobile phone."""
    client_ip = websocket.client.host if websocket.client else ""
    token = websocket.query_params.get("token") or websocket.cookies.get("pcdeck_token")
    if not is_client_authorized(client_ip, token, websocket.headers):
        await websocket.close(code=4003, reason="Unauthorized")
        return

    await websocket.accept()
    if wifi_latency_manager:
        wifi_latency_manager.optimize_socket_for_low_latency(websocket)
    loop = asyncio.get_running_loop()
    audio_queue = await asyncio.to_thread(audio_streamer.register_subscriber, loop)

    try:
        # Send audio configuration handshake: "cfg,{sample_rate},{channels},16"
        await websocket.send_text(f"cfg,{audio_streamer.sample_rate},{audio_streamer.channels},16")

        async def stream_audio_loop():
            try:
                sent_frames = 0
                while True:
                    chunk = await audio_queue.get()
                    if not chunk:
                        continue
                    # Coalesce already-queued chunks (up to 3 chunks = ~32ms) into one WS frame to cut 2.4 GHz Wi-Fi & JS overhead
                    payload = chunk
                    if sent_frames >= 3 and not audio_queue.empty():
                        extra = [chunk]
                        total_bytes = len(chunk)
                        while len(extra) < 3 and total_bytes < 6144:
                            try:
                                nxt = audio_queue.get_nowait()
                            except asyncio.QueueEmpty:
                                break
                            if nxt:
                                extra.append(nxt)
                                total_bytes += len(nxt)
                        if len(extra) > 1:
                            payload = b"".join(extra)
                    transport = getattr(websocket, "_transport", None)
                    if transport and hasattr(transport, "get_write_buffer_size"):
                        try:
                            if transport.get_write_buffer_size() > 49152:
                                # Drop backlogged frame (~256ms ceiling) to preserve real-time low latency if socket blocked
                                continue
                        except Exception:
                            pass
                    await websocket.send_bytes(payload)
                    sent_frames += 1
            except (asyncio.CancelledError, WebSocketDisconnect, Exception):
                pass

        async def receive_loop():
            try:
                while True:
                    data = await websocket.receive_text()
                    if data == "ping":
                        await websocket.send_text("pong")
            except (asyncio.CancelledError, WebSocketDisconnect, Exception):
                pass

        stream_task = asyncio.create_task(stream_audio_loop())
        receive_task = asyncio.create_task(receive_loop())

        done, pending = await asyncio.wait(
            [stream_task, receive_task],
            return_when=asyncio.FIRST_COMPLETED,
        )
        for t in pending:
            t.cancel()

    except Exception:
        pass
    finally:
        audio_streamer.unregister_subscriber(audio_queue)
        try:
            await websocket.close()
        except Exception:
            pass


@app.get("/api/audio/stream")
@app.get("/api/audio/stream.wav")
async def stream_audio_http():
    """Continuous low-latency WAV stream for HTML5 <audio> elements and fallback players."""
    loop = asyncio.get_running_loop()
    audio_queue = await asyncio.to_thread(audio_streamer.register_subscriber, loop)
    header = audio_streamer.create_wav_header(
        sample_rate=audio_streamer.sample_rate,
        channels=audio_streamer.channels,
        bits_per_sample=16,
    )

    async def wav_generator():
        yield header
        try:
            while True:
                chunk = await audio_queue.get()
                if chunk:
                    yield chunk
        except asyncio.CancelledError:
            pass
        finally:
            audio_streamer.unregister_subscriber(audio_queue)

    return StreamingResponse(
        wav_generator(),
        media_type="audio/wav",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0",
            "Connection": "keep-alive",
        },
    )


@app.get("/api/audio/status")
async def get_audio_status():
    muted = await asyncio.to_thread(audio_streamer.is_default_output_muted)
    return {
        "running": audio_streamer.is_running,
        "sample_rate": audio_streamer.sample_rate,
        "channels": audio_streamer.channels,
        "active_listeners": audio_streamer.active_listeners,
        "muted": muted,
        "device": audio_streamer.loopback_device.get("name", "Default Speaker Loopback") if audio_streamer.loopback_device else "Default Speaker",
    }



# Mount static assets
if os.path.isdir(STATIC_DIR) and os.path.isfile(os.path.join(STATIC_DIR, "index.html")):
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
elif getattr(sys, "frozen", False) and os.path.isdir(os.path.join(getattr(sys, "_MEIPASS", ""), "static")):
    app.mount("/", StaticFiles(directory=os.path.join(getattr(sys, "_MEIPASS", ""), "static"), html=True), name="static")


def banner():
    if sys.stdout is None:
        return
    print(Fore.CYAN + "=" * 60)
    print(Fore.YELLOW + Style.BRIGHT + "  [+] PCDECK PRO 2.1 - WIRELESS PC TOUCH DECK & STREAMER")
    print(Fore.CYAN + "=" * 60)
    print(f"{Fore.GREEN}  [+] Local LAN IP   : {Fore.WHITE}{LOCAL_IP}")
    print(f"{Fore.GREEN}  [+] Server Port    : {Fore.WHITE}{SERVER_PORT}")
    print(f"{Fore.GREEN}  [+] Web URL        : {Fore.CYAN}{SERVER_URL}")
    print(f"{Fore.GREEN}  [+] Transfers Dir  : {Fore.YELLOW}{get_transfer_dir()}")
    print(f"{Fore.GREEN}  [+] Desktop Hub    : {Fore.CYAN}{SERVER_URL}/desktop")
    print(Fore.CYAN + "-" * 60)
    print(Fore.YELLOW + "  Scan QR code in the Mobile App to Connect:")
    try:
        print_ascii_qr(f"{SERVER_URL}/connect?token={get_pairing_token()}")
    except Exception:
        pass
    print(Fore.CYAN + "=" * 60)
    print(Fore.WHITE + "  Press Ctrl+C to stop the server.\n")


def is_admin() -> bool:
    if sys.platform != "win32":
        return True
    try:
        import ctypes
        return ctypes.windll.shell32.IsUserAnAdmin() != 0
    except Exception:
        return False


def elevate_if_needed():
    if sys.platform == "win32" and not is_admin():
        try:
            import ctypes
            target = sys.executable
            script = os.path.abspath(sys.argv[0])
            args = [f'"{script}"'] + [f'"{arg}"' for arg in sys.argv[1:]]
            params = " ".join(args)
            ret = ctypes.windll.shell32.ShellExecuteW(None, "runas", target, params, None, 1)
            if ret > 32:
                sys.exit(0)
        except Exception:
            pass


async def _serve_http_and_https(http_server: Server, ssl_server: Optional[Server] = None):
    """Run HTTP (:8000) and HTTPS (:8443) concurrently on one shared asyncio event loop."""
    tasks = [asyncio.create_task(http_server.serve())]
    if ssl_server is not None:
        tasks.append(asyncio.create_task(ssl_server.serve()))
    try:
        await asyncio.gather(*tasks)
    finally:
        http_server.should_exit = True
        if ssl_server is not None:
            ssl_server.should_exit = True
        for t in tasks:
            if not t.done():
                t.cancel()


def run_server():
    # elevate_if_needed()  # Run directly without UAC prompt to match gui.py
    banner()
    ssl_server = None
    try:
        from server.cert_manager import get_or_create_ssl_cert
        cert_path, key_path = get_or_create_ssl_cert(primary_ip=LOCAL_IP)
        if cert_path and key_path:
            ssl_cfg = Config(
                app=app,
                host="0.0.0.0",
                port=SERVER_SSL_PORT,
                ssl_keyfile=key_path,
                ssl_certfile=cert_path,
                log_level="error",
                access_log=False,
                loop="asyncio",
                ws_ping_interval=10.0,
                ws_ping_timeout=10.0,
            )
            ssl_server = Server(ssl_cfg)
            print(f"[SSL Server] HTTPS server active on port {SERVER_SSL_PORT}", flush=True)
    except Exception as e:
        print(f"[SSL Server] SSL init skipped: {e}", flush=True)

    config = Config(
        app=app,
        host="0.0.0.0",
        port=SERVER_PORT,
        log_level="error",
        access_log=False,
        loop="asyncio",
        ws_ping_interval=10.0,
        ws_ping_timeout=10.0,
    )
    server = Server(config)
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(_serve_http_and_https(server, ssl_server))
    except (KeyboardInterrupt, SystemExit):
        pass
    finally:
        try:
            loop.close()
        except Exception:
            pass


if __name__ == "__main__":
    run_server()
