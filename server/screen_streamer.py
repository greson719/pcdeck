"""
High-Performance Screen Streaming Engine for PCDeck Pro
Captures the PC desktop with ultra-low latency 64-bit Win32 GDI and turbo SIMD JPEG compression.
"""

import io
import os
import sys
import time
import asyncio
import threading
import zlib
from typing import Optional, Tuple, Set, Any
from PIL import Image

try:
    import cv2
    _HAS_CV2 = True
except ImportError:
    _HAS_CV2 = False

try:
    import simplejpeg
    _HAS_SIMPLEJPEG = True
except ImportError:
    _HAS_SIMPLEJPEG = False

try:
    import numpy as np
    _HAS_NUMPY = True
except ImportError:
    _HAS_NUMPY = False

# ---------------------------------------------------------------------------
# High-Performance 64-Bit Win32 GDI Capture Setup
# ---------------------------------------------------------------------------
_USE_WIN32_GDI = sys.platform == "win32"

if _USE_WIN32_GDI:
    import ctypes
    from ctypes import wintypes, c_void_p, c_int, byref, Structure, sizeof

    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32

    # Enable Windows 1ms High-Resolution Multimedia Timer for Jitter-Free Frame Pacing
    try:
        ctypes.windll.winmm.timeBeginPeriod(1)
    except Exception:
        pass

    # Enable Per-Monitor DPI Awareness
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass

    user32.OpenInputDesktop.restype = wintypes.HDESK
    user32.OpenInputDesktop.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    user32.SetThreadDesktop.restype = wintypes.BOOL
    user32.SetThreadDesktop.argtypes = [wintypes.HDESK]
    user32.CloseDesktop.restype = wintypes.BOOL
    user32.CloseDesktop.argtypes = [wintypes.HDESK]

    def _attach_desktop():
        """Attach calling thread to active input desktop so GDI captures live display pixels."""
        try:
            # 0x01FF = MAXIMUM_ALLOWED / DESKTOP_ALL_ACCESS
            hdesk = user32.OpenInputDesktop(0, False, 0x01FF)
            if hdesk:
                user32.SetThreadDesktop(hdesk)
                user32.CloseDesktop(hdesk)
        except Exception:
            pass

    # Declare exact 64-bit types to prevent pointer sign-extension corruption
    user32.GetDC.restype = c_void_p
    user32.GetDC.argtypes = [c_void_p]

    user32.ReleaseDC.restype = c_int
    user32.ReleaseDC.argtypes = [c_void_p, c_void_p]

    user32.GetDesktopWindow.restype = c_void_p

    user32.GetSystemMetrics.restype = c_int
    user32.GetSystemMetrics.argtypes = [c_int]

    gdi32.CreateCompatibleDC.restype = c_void_p
    gdi32.CreateCompatibleDC.argtypes = [c_void_p]

    gdi32.CreateCompatibleBitmap.restype = c_void_p
    gdi32.CreateCompatibleBitmap.argtypes = [c_void_p, c_int, c_int]

    gdi32.SelectObject.restype = c_void_p
    gdi32.SelectObject.argtypes = [c_void_p, c_void_p]

    gdi32.BitBlt.restype = c_int
    gdi32.BitBlt.argtypes = [c_void_p, c_int, c_int, c_int, c_int, c_void_p, c_int, c_int, wintypes.DWORD]

    gdi32.StretchBlt.restype = c_int
    gdi32.StretchBlt.argtypes = [
        c_void_p, c_int, c_int, c_int, c_int,
        c_void_p, c_int, c_int, c_int, c_int,
        wintypes.DWORD
    ]

    gdi32.SetStretchBltMode.restype = c_int
    gdi32.SetStretchBltMode.argtypes = [c_void_p, c_int]

    gdi32.SetBrushOrgEx.restype = wintypes.BOOL
    gdi32.SetBrushOrgEx.argtypes = [c_void_p, c_int, c_int, c_void_p]

    gdi32.DeleteDC.restype = c_int
    gdi32.DeleteDC.argtypes = [c_void_p]

    gdi32.DeleteObject.restype = c_int
    gdi32.DeleteObject.argtypes = [c_void_p]

    gdi32.GetDIBits.restype = c_int
    gdi32.GetDIBits.argtypes = [c_void_p, c_void_p, wintypes.UINT, wintypes.UINT, c_void_p, c_void_p, wintypes.UINT]

    class BITMAPINFOHEADER(Structure):
        _fields_ = [
            ("biSize", wintypes.DWORD),
            ("biWidth", wintypes.LONG),
            ("biHeight", wintypes.LONG),
            ("biPlanes", wintypes.WORD),
            ("biBitCount", wintypes.WORD),
            ("biCompression", wintypes.DWORD),
            ("biSizeImage", wintypes.DWORD),
            ("biXPelsPerMeter", wintypes.LONG),
            ("biYPelsPerMeter", wintypes.LONG),
            ("biClrUsed", wintypes.DWORD),
            ("biClrImportant", wintypes.DWORD),
        ]

    class POINT(Structure):
        _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]

    class CURSORINFO(Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("flags", wintypes.DWORD),
            ("hCursor", wintypes.HANDLE),
            ("ptScreenPos", POINT),
        ]

    class ICONINFO(Structure):
        _fields_ = [
            ("fIcon", wintypes.BOOL),
            ("xHotspot", wintypes.DWORD),
            ("yHotspot", wintypes.DWORD),
            ("hbmMask", wintypes.HBITMAP),
            ("hbmColor", wintypes.HBITMAP),
        ]

    user32.GetCursorInfo.restype = wintypes.BOOL
    user32.GetCursorInfo.argtypes = [ctypes.POINTER(CURSORINFO)]

    user32.GetIconInfo.restype = wintypes.BOOL
    user32.GetIconInfo.argtypes = [wintypes.HICON, ctypes.POINTER(ICONINFO)]

    user32.DrawIconEx.restype = wintypes.BOOL
    user32.DrawIconEx.argtypes = [
        c_void_p, c_int, c_int, wintypes.HICON, c_int, c_int,
        wintypes.UINT, c_void_p, wintypes.UINT
    ]
else:
    user32 = None
    gdi32 = None
    def _attach_desktop():
        pass


def encode_frame_to_jpeg(buf, target_w: int, target_h: int, quality: int) -> bytes:
    """
    Ultra-fast SIMD JPEG encoding pipeline (sub-3ms).
    Prioritizes OpenCV (C++ libjpeg-turbo) and simplejpeg before falling back to PIL.
    """
    q = max(20, min(100, int(quality)))

    # Tier 1: OpenCV C++ SIMD libjpeg-turbo (2-3 ms per frame)
    if _HAS_CV2 and _HAS_NUMPY:
        raw_np = np.frombuffer(buf, dtype=np.uint8).reshape((target_h, target_w, 4))
        # cv2.imencode accepts BGRA numpy array directly with 0 conversion overhead
        success, enc = cv2.imencode(
            '.jpg',
            raw_np,
            [
                int(cv2.IMWRITE_JPEG_QUALITY), q,
                int(cv2.IMWRITE_JPEG_OPTIMIZE), 0,
            ]
        )
        if success:
            return enc.tobytes()

    # Tier 2: simplejpeg (Fast C extension)
    if _HAS_SIMPLEJPEG and _HAS_NUMPY:
        raw_np = np.frombuffer(buf, dtype=np.uint8).reshape((target_h, target_w, 4))
        subsampling = '444' if q >= 88 else '420'
        return simplejpeg.encode_jpeg(
            raw_np,
            quality=q,
            colorspace='BGRA',
            colorsubsampling=subsampling,
            fastdct=True
        )

    # Tier 3: PIL Image fallback
    img = Image.frombuffer("RGB", (target_w, target_h), buf, "raw", "BGRX", 0, 1)
    out = io.BytesIO()
    subsampling = 0 if q >= 88 else 1
    img.save(out, format="JPEG", quality=q, subsampling=subsampling, optimize=False)
    return out.getvalue()


class ScreenStreamer:
    """Manages ultra-high-speed desktop frame grabbing, turbo compression, and zero-latency async frame dispatch."""

    def __init__(self):
        self._lock = threading.Lock()
        self._condition = threading.Condition(self._lock)
        self._async_listeners = set()
        self.running = False
        self._latest_jpeg: Optional[bytes] = None
        self._width: int = 1920
        self._height: int = 1080
        self._monitor_idx: int = 1
        self.quality: int = 75
        self.scale: float = 0.85
        self.fps_limit: int = 60
        self._thread: Optional[threading.Thread] = None
        self._generation: int = 0
        self._frame_id: int = 0
        self._consumers: int = 0
        self._active_viewers: int = 0
        self._connected_client_ids: Set[Any] = set()
        self._paused_client_ids: Set[Any] = set()
        self._stop_timer: Optional[threading.Timer] = None
        self._wake_event = threading.Event()
        self._wake_event.set()

    def pause_consumer(self, client_id: Optional[Any] = None):
        """Puts capture loop into zero-overhead sleep when client switches away from screen tab."""
        with self._lock:
            if client_id is not None:
                self._paused_client_ids.add(client_id)
            else:
                self._active_viewers = max(0, self._active_viewers - 1)
            active = len(self._connected_client_ids - self._paused_client_ids) if self._connected_client_ids else self._active_viewers
            if active <= 0:
                self._latest_jpeg = None
                self._wake_event.clear()

    def resume_consumer(self, client_id: Optional[Any] = None):
        """Instantly wakes up capture loop when client focuses screen tab."""
        with self._lock:
            if client_id is not None:
                self._paused_client_ids.discard(client_id)
            else:
                self._active_viewers += 1
            self._wake_event.set()

    @property
    def monitor_info(self) -> dict:
        if _USE_WIN32_GDI:
            _attach_desktop()
            w = user32.GetSystemMetrics(0) if user32 else 1920
            h = user32.GetSystemMetrics(1) if user32 else 1080
            return {"width": w, "height": h, "top": 0, "left": 0, "count": 1}
        else:
            import mss
            try:
                sct = mss.mss()
                mon = sct.monitors[min(self._monitor_idx, len(sct.monitors) - 1)]
                res = {
                    "width": mon["width"],
                    "height": mon["height"],
                    "top": mon["top"],
                    "left": mon["left"],
                    "count": max(1, len(sct.monitors) - 1),
                }
                sct.close()
                return res
            except Exception:
                w = user32.GetSystemMetrics(0) if user32 else 1920
                h = user32.GetSystemMetrics(1) if user32 else 1080
                return {"width": w, "height": h, "top": 0, "left": 0, "count": 1}

    def get_monitors_summary(self) -> dict:
        """Returns details of all connected physical monitors."""
        if _USE_WIN32_GDI:
            w = user32.GetSystemMetrics(0) if user32 else 1920
            h = user32.GetSystemMetrics(1) if user32 else 1080
            return {
                "count": 1,
                "active_idx": 1,
                "monitors": [{"index": 1, "left": 0, "top": 0, "width": w, "height": h}],
            }
        import mss
        try:
            sct = mss.mss()
            count = max(1, len(sct.monitors) - 1)
            monitors = []
            for i in range(1, len(sct.monitors)):
                m = sct.monitors[i]
                monitors.append({
                    "index": i,
                    "left": m["left"],
                    "top": m["top"],
                    "width": m["width"],
                    "height": m["height"]
                })
            sct.close()
            return {
                "count": count,
                "active_idx": min(self._monitor_idx, count),
                "monitors": monitors,
            }
        except Exception:
            w = user32.GetSystemMetrics(0) if user32 else 1920
            h = user32.GetSystemMetrics(1) if user32 else 1080
            return {
                "count": 1,
                "active_idx": 1,
                "monitors": [{"index": 1, "left": 0, "top": 0, "width": w, "height": h}],
            }

    def set_monitor_index(self, idx: int) -> dict:
        """Switches the active streamed monitor index and returns the new monitor's bounding box."""
        with self._lock:
            summary = self.get_monitors_summary()
            count = summary["count"]
            clamped_idx = max(1, min(idx, count))
            self._monitor_idx = clamped_idx
            self._wake_event.set()
            for m in summary["monitors"]:
                if m["index"] == clamped_idx:
                    return m
            return summary["monitors"][0] if summary["monitors"] else {"index": 1, "left": 0, "top": 0, "width": 1920, "height": 1080}

    def register_async_listener(self, loop: asyncio.AbstractEventLoop, event: asyncio.Event):
        """Registers an asyncio.Event to receive zero-latency frame readiness notifications."""
        with self._lock:
            self._async_listeners.add((loop, event))

    def unregister_async_listener(self, event: asyncio.Event):
        """Unregisters an asyncio.Event listener."""
        with self._lock:
            self._async_listeners = {pair for pair in self._async_listeners if pair[1] is not event}

    def grab_single_frame(self, quality: int = 75, scale: float = 1.0) -> Tuple[bytes, int, int]:
        """Capture and encode a single frame on demand with turbo compression."""
        if _USE_WIN32_GDI:
            _attach_desktop()
            w = user32.GetSystemMetrics(0) if user32 else 1920
            h = user32.GetSystemMetrics(1) if user32 else 1080
            if w <= 0 or h <= 0:
                return b"", 0, 0
            target_w = (int(w * scale) // 2) * 2 if 0.1 < scale < 0.99 else (w // 2) * 2
            target_h = (int(h * scale) // 2) * 2 if 0.1 < scale < 0.99 else (h // 2) * 2
            if target_w <= 0 or target_h <= 0:
                return b"", 0, 0

            hdc_screen = None
            hdc_mem = None
            hbm = None
            old_bm = None
            try:
                hdc_screen = user32.GetDC(None)
                if not hdc_screen:
                    return b"", 0, 0
                hdc_mem = gdi32.CreateCompatibleDC(hdc_screen)
                if not hdc_mem:
                    return b"", 0, 0
                hbm = gdi32.CreateCompatibleBitmap(hdc_screen, target_w, target_h)
                if not hbm:
                    return b"", 0, 0
                old_bm = gdi32.SelectObject(hdc_mem, hbm)
                gdi32.SetStretchBltMode(hdc_mem, 3)  # COLORONCOLOR

                # Direct hardware Blit / StretchBlt with pure SRCCOPY (sub-1ms, zero DWM flush stall)
                rop = 0x00CC0020
                if target_w != w or target_h != h:
                    gdi32.StretchBlt(hdc_mem, 0, 0, target_w, target_h, hdc_screen, 0, 0, w, h, rop)
                else:
                    gdi32.BitBlt(hdc_mem, 0, 0, w, h, hdc_screen, 0, 0, rop)

                # Draw cursor into stream image
                try:
                    ci = CURSORINFO()
                    ci.cbSize = sizeof(CURSORINFO)
                    if user32.GetCursorInfo(byref(ci)) and (ci.flags & 1) and ci.hCursor:
                        ii = ICONINFO()
                        if user32.GetIconInfo(ci.hCursor, byref(ii)):
                            cx = ci.ptScreenPos.x - ii.xHotspot
                            cy = ci.ptScreenPos.y - ii.yHotspot
                            if target_w != w:
                                cx = int(cx * (target_w / w))
                                cy = int(cy * (target_h / h))
                            user32.DrawIconEx(hdc_mem, cx, cy, ci.hCursor, 0, 0, 0, None, 3)
                            if ii.hbmMask:
                                gdi32.DeleteObject(ii.hbmMask)
                            if ii.hbmColor:
                                gdi32.DeleteObject(ii.hbmColor)
                except Exception:
                    pass

                bmi = BITMAPINFOHEADER()
                bmi.biSize = sizeof(BITMAPINFOHEADER)
                bmi.biWidth = target_w
                bmi.biHeight = -target_h  # top-down DIB
                bmi.biPlanes = 1
                bmi.biBitCount = 32
                bmi.biCompression = 0

                buf = (ctypes.c_char * (target_w * target_h * 4))()
                gdi32.GetDIBits(hdc_mem, hbm, 0, target_h, buf, byref(bmi), 0)
                jpeg = encode_frame_to_jpeg(buf, target_w, target_h, quality)
                return jpeg, w, h
            finally:
                try:
                    if hdc_mem and old_bm:
                        gdi32.SelectObject(hdc_mem, old_bm)
                except Exception:
                    pass
                try:
                    if hbm:
                        gdi32.DeleteObject(hbm)
                except Exception:
                    pass
                try:
                    if hdc_mem:
                        gdi32.DeleteDC(hdc_mem)
                except Exception:
                    pass
                try:
                    if hdc_screen:
                        user32.ReleaseDC(None, hdc_screen)
                except Exception:
                    pass
        else:
            import mss
            with mss.mss() as sct:
                mon = sct.monitors[min(self._monitor_idx, len(sct.monitors) - 1)]
                shot = sct.grab(mon)
                orig_w, orig_h = shot.size
                target_w = int(orig_w * scale) if 0.1 < scale < 0.99 else orig_w
                target_h = int(orig_h * scale) if 0.1 < scale < 0.99 else orig_h

                if target_w != orig_w or target_h != orig_h:
                    img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
                    img = img.resize((target_w, target_h), Image.Resampling.BILINEAR)
                    buf = io.BytesIO()
                    img.save(buf, format="JPEG", quality=quality, subsampling=1, optimize=False)
                    return buf.getvalue(), orig_w, orig_h
                else:
                    jpeg = encode_frame_to_jpeg(shot.raw, orig_w, orig_h, quality)
                    return jpeg, orig_w, orig_h

    def _capture_loop(self, generation: int):
        """High-speed desktop capture loop with zero frame stalls."""
        if _USE_WIN32_GDI:
            self._capture_loop_win32(generation)
        else:
            self._capture_loop_mss(generation)

    def _capture_loop_win32(self, generation: int):
        _attach_desktop()
        hdc_mem = None
        hbm = None
        old_bm = None
        cur_w, cur_h = 0, 0
        cur_target_w, cur_target_h = 0, 0
        buf = None
        bmi = None
        last_frame_crc = None
        last_cursor_pos = None
        last_keyframe_time = 0.0

        try:
            while self.running and self._generation == generation:
                with self._lock:
                    has_active = (len(self._connected_client_ids - self._paused_client_ids) > 0) if self._connected_client_ids else (self._active_viewers > 0)
                    consumers = self._consumers
                if not has_active and consumers > 0:
                    # Viewers connected but screen tab paused -> sleep completely until resumed
                    self._wake_event.wait(timeout=0.5)
                    continue

                start_t = time.perf_counter()
                try:
                    w = user32.GetSystemMetrics(0) if user32 else 1920
                    h = user32.GetSystemMetrics(1) if user32 else 1080
                    if w <= 0 or h <= 0:
                        time.sleep(0.1)
                        continue
                    target_w = (int(w * self.scale) // 2) * 2 if 0.1 < self.scale < 0.99 else (w // 2) * 2
                    target_h = (int(h * self.scale) // 2) * 2 if 0.1 < self.scale < 0.99 else (h // 2) * 2
                    if target_w <= 0 or target_h <= 0:
                        time.sleep(0.1)
                        continue

                    if w != cur_w or h != cur_h or target_w != cur_target_w or target_h != cur_target_h or hdc_mem is None:
                        # Re-allocate GDI surfaces on resolution change
                        if hdc_mem:
                            try:
                                gdi32.SelectObject(hdc_mem, old_bm)
                                gdi32.DeleteObject(hbm)
                                gdi32.DeleteDC(hdc_mem)
                            except Exception:
                                pass

                        cur_w, cur_h = w, h
                        cur_target_w, cur_target_h = target_w, target_h
                        self._width, self._height = w, h
                        hdc_tmp = user32.GetDC(None)
                        if not hdc_tmp:
                            time.sleep(0.03)
                            continue
                        try:
                            hdc_mem = gdi32.CreateCompatibleDC(hdc_tmp)
                            hbm = gdi32.CreateCompatibleBitmap(hdc_tmp, target_w, target_h)
                        finally:
                            user32.ReleaseDC(None, hdc_tmp)
                        old_bm = gdi32.SelectObject(hdc_mem, hbm)
                        # COLORONCOLOR (3) provides instant hardware blitting with zero CPU dithering penalty
                        gdi32.SetStretchBltMode(hdc_mem, 3)

                        bmi = BITMAPINFOHEADER()
                        bmi.biSize = sizeof(BITMAPINFOHEADER)
                        bmi.biWidth = target_w
                        bmi.biHeight = -target_h  # top-down DIB
                        bmi.biPlanes = 1
                        bmi.biBitCount = 32
                        bmi.biCompression = 0
                        buf = (ctypes.c_char * (target_w * target_h * 4))()
                        last_frame_crc = None

                    # Acquire fresh desktop DC per frame so sleep/DWM/fullscreen transitions never serve a frozen surface
                    rop = 0x00CC0020
                    res = 0
                    hdc_frame = user32.GetDC(None)
                    if hdc_frame:
                        try:
                            if target_w != w or target_h != h:
                                res = gdi32.StretchBlt(hdc_mem, 0, 0, target_w, target_h, hdc_frame, 0, 0, w, h, rop)
                            else:
                                res = gdi32.BitBlt(hdc_mem, 0, 0, w, h, hdc_frame, 0, 0, rop)
                        finally:
                            user32.ReleaseDC(None, hdc_frame)

                    if not res:
                        # Desktop switched or DC invalidated (e.g. UAC or screen lock) -> re-attach & re-init DC
                        _attach_desktop()
                        if hdc_mem:
                            try:
                                gdi32.SelectObject(hdc_mem, old_bm)
                                gdi32.DeleteObject(hbm)
                                gdi32.DeleteDC(hdc_mem)
                            except Exception:
                                pass
                            hdc_mem = None
                        time.sleep(0.03)
                        continue

                    # Smoothly draw the mouse cursor into the offscreen buffer with zero PC physical monitor flicker
                    cursor_pos = None
                    try:
                        ci = CURSORINFO()
                        ci.cbSize = sizeof(CURSORINFO)
                        if user32.GetCursorInfo(byref(ci)) and (ci.flags & 1) and ci.hCursor:
                            cursor_pos = (ci.ptScreenPos.x, ci.ptScreenPos.y)
                            ii = ICONINFO()
                            if user32.GetIconInfo(ci.hCursor, byref(ii)):
                                cx = ci.ptScreenPos.x - ii.xHotspot
                                cy = ci.ptScreenPos.y - ii.yHotspot
                                if target_w != w:
                                    cx = int(cx * (target_w / w))
                                    cy = int(cy * (target_h / h))
                                user32.DrawIconEx(hdc_mem, cx, cy, ci.hCursor, 0, 0, 0, None, 3)
                                if ii.hbmMask:
                                    gdi32.DeleteObject(ii.hbmMask)
                                if ii.hbmColor:
                                    gdi32.DeleteObject(ii.hbmColor)
                    except Exception:
                        pass

                    gdi32.GetDIBits(hdc_mem, hbm, 0, target_h, buf, byref(bmi), 0)

                    # --- Sub-millisecond NumPy Dirty-Frame Detection ---
                    # If screen content & cursor have not changed, skip compression & don't increment frame_id!
                    # Forces periodic keyframe every 2.0s to ensure pixel integrity.
                    now_perf = time.perf_counter()
                    is_dirty = True
                    current_crc = None
                    if _HAS_NUMPY and (now_perf - last_keyframe_time) < 2.0:
                        raw_np = np.frombuffer(buf, dtype=np.uint8)
                        current_crc = zlib.crc32(raw_np.view(np.uint32).ravel()[::64].copy())
                        if last_frame_crc is not None and cursor_pos == last_cursor_pos and current_crc == last_frame_crc:
                            is_dirty = False

                    if is_dirty:
                        # Turbo JPEG compression
                        jpeg = encode_frame_to_jpeg(buf, target_w, target_h, self.quality)
                        if _HAS_NUMPY:
                            if current_crc is None:
                                raw_np = np.frombuffer(buf, dtype=np.uint8)
                                last_frame_crc = zlib.crc32(raw_np.view(np.uint32).ravel()[::64].copy())
                            else:
                                last_frame_crc = current_crc
                        last_cursor_pos = cursor_pos
                        last_keyframe_time = now_perf

                        with self._condition:
                            if self._generation != generation:
                                break
                            self._latest_jpeg = jpeg
                            self._frame_id += 1
                            self._condition.notify_all()
                            # Notify all async listeners directly on their event loops
                            for loop, event in list(self._async_listeners):
                                try:
                                    loop.call_soon_threadsafe(event.set)
                                except Exception:
                                    pass

                except Exception as e:
                    time.sleep(0.02)

                frame_interval = 1.0 / max(1, self.fps_limit)
                elapsed = time.perf_counter() - start_t
                sleep_time = frame_interval - elapsed
                if sleep_time > 0.001:
                    time.sleep(sleep_time)

        finally:
            with self._condition:
                if self._generation == generation:
                    self.running = False
                self._condition.notify_all()
            if hdc_mem:
                try:
                    gdi32.SelectObject(hdc_mem, old_bm)
                    gdi32.DeleteObject(hbm)
                    gdi32.DeleteDC(hdc_mem)
                except Exception:
                    pass

    def _capture_loop_mss(self, generation: int):
        import mss
        sct = None

        try:
            while self.running and self._generation == generation:
                with self._lock:
                    has_active = (len(self._connected_client_ids - self._paused_client_ids) > 0) if self._connected_client_ids else (self._active_viewers > 0)
                    consumers = self._consumers
                if not has_active and consumers > 0:
                    # Viewers connected but screen tab paused -> sleep completely until resumed
                    self._wake_event.wait(timeout=0.5)
                    continue
                start_t = time.perf_counter()
                try:
                    if sct is None:
                        sct = mss.mss()
                    mon = sct.monitors[min(self._monitor_idx, len(sct.monitors) - 1)]
                    shot = sct.grab(mon)

                    orig_w, orig_h = shot.size
                    self._width = orig_w
                    self._height = orig_h

                    if 0.1 < self.scale < 0.99:
                        target_w = (int(orig_w * self.scale) // 2) * 2
                        target_h = (int(orig_h * self.scale) // 2) * 2
                        img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
                        img = img.resize((target_w, target_h), Image.Resampling.BILINEAR)
                        buf = io.BytesIO()
                        img.save(buf, format="JPEG", quality=self.quality, subsampling=1, optimize=False)
                        jpeg = buf.getvalue()
                    else:
                        jpeg = encode_frame_to_jpeg(shot.raw, orig_w, orig_h, self.quality)

                    with self._condition:
                        if self._generation != generation:
                            break
                        self._latest_jpeg = jpeg
                        self._frame_id += 1
                        self._condition.notify_all()
                        for loop, event in list(self._async_listeners):
                            try:
                                loop.call_soon_threadsafe(event.set)
                            except Exception:
                                pass

                except Exception:
                    try:
                        if sct:
                            sct.close()
                    except Exception:
                        pass
                    sct = None
                    time.sleep(0.05)

                frame_interval = 1.0 / max(1, self.fps_limit)
                elapsed = time.perf_counter() - start_t
                sleep_time = frame_interval - elapsed
                if sleep_time > 0.001:
                    time.sleep(sleep_time)
        finally:
            with self._condition:
                if self._generation == generation:
                    self.running = False
                self._condition.notify_all()
            if sct:
                try:
                    sct.close()
                except Exception:
                    pass

    def _start_locked(self):
        """Starts the capture thread. Caller must hold self._lock."""
        if hasattr(self, "_stop_timer") and self._stop_timer:
            self._stop_timer.cancel()
            self._stop_timer = None
        self._wake_event.set()
        if not self.running or self._thread is None or not self._thread.is_alive():
            self._generation += 1
            generation = self._generation
            self.running = True
            self._thread = threading.Thread(
                target=self._capture_loop, args=(generation,), daemon=True
            )
            self._thread.start()

    def _shutdown_locked(self):
        """Retires the current capture session. Caller must hold self._lock."""
        if hasattr(self, "_stop_timer") and self._stop_timer:
            self._stop_timer.cancel()
            self._stop_timer = None
        self.running = False
        self._generation += 1
        self._wake_event.set()
        thread = self._thread
        self._thread = None
        self._latest_jpeg = None
        self._condition.notify_all()
        return thread

    @staticmethod
    def _join(thread):
        if thread and thread is not threading.current_thread():
            try:
                thread.join(timeout=0.3)
            except Exception:
                pass

    def acquire(self, client_id: Optional[Any] = None):
        """Registers a viewer and guarantees capture is running immediately."""
        with self._lock:
            if hasattr(self, "_stop_timer") and self._stop_timer:
                self._stop_timer.cancel()
                self._stop_timer = None
            if client_id is not None:
                self._connected_client_ids.add(client_id)
                self._paused_client_ids.discard(client_id)
                self._consumers = len(self._connected_client_ids)
                self._active_viewers = max(1, len(self._connected_client_ids - self._paused_client_ids))
            else:
                self._consumers += 1
                self._active_viewers += 1
            self._wake_event.set()
            self._start_locked()

    def release(self, client_id: Optional[Any] = None):
        """Unregisters a viewer with a graceful 4s warm cooldown instead of immediate thread kill."""
        with self._lock:
            if client_id is not None:
                self._connected_client_ids.discard(client_id)
                self._paused_client_ids.discard(client_id)
                self._consumers = len(self._connected_client_ids)
                self._active_viewers = max(0, len(self._connected_client_ids - self._paused_client_ids))
            else:
                self._consumers = max(0, self._consumers - 1)
                self._active_viewers = max(0, self._active_viewers - 1)

            if self._consumers > 0:
                if self._active_viewers > 0 or not self._paused_client_ids:
                    self._wake_event.set()
                return
            # Keep capture engine warm for 4 seconds in case client is switching tabs or reconnecting
            if hasattr(self, "_stop_timer") and self._stop_timer:
                self._stop_timer.cancel()
            def _delayed_stop():
                with self._lock:
                    if self._consumers == 0:
                        self._shutdown_locked()
            self._stop_timer = threading.Timer(4.0, _delayed_stop)
            self._stop_timer.daemon = True
            self._stop_timer.start()

    def start(self):
        """Start background capture thread."""
        with self._lock:
            self._start_locked()

    def stop(self):
        """Hard stop: drops the stale frame so no client is served a frozen desktop."""
        with self._lock:
            self._consumers = 0
            thread = self._shutdown_locked()
        self._join(thread)

    def get_latest_jpeg(self) -> Optional[bytes]:
        with self._lock:
            return self._latest_jpeg

    def get_latest_frame(self) -> Tuple[Optional[bytes], int]:
        """Returns the newest frame together with its id, so callers can skip resends."""
        with self._lock:
            return self._latest_jpeg, self._frame_id

    def wait_next_frame(self, last_id: int, timeout: float = 0.5) -> Tuple[Optional[bytes], int]:
        """Waits for a new frame event to fire, delivering frames instantly with 0ms polling delay."""
        with self._condition:
            if self._frame_id != last_id and self._latest_jpeg is not None:
                return self._latest_jpeg, self._frame_id
            self._condition.wait(timeout=timeout)
            return self._latest_jpeg, self._frame_id


# Singleton streamer instance
streamer = ScreenStreamer()
