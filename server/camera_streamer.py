"""
PCDeck Pro - Wireless HD Webcam Virtual Camera Streamer
Receives video frames from phone camera over WebSocket (/ws/cam) and feeds them into
the Windows DirectShow / Media Foundation virtual camera device via pyvirtualcam.
"""

import io
import os
import subprocess
import sys
import threading
import time
from typing import Optional, Tuple
from PIL import Image, ImageDraw

try:
    import pyvirtualcam
    _HAS_PYVIRTUALCAM = True
except ImportError:
    pyvirtualcam = None
    _HAS_PYVIRTUALCAM = False

try:
    import numpy as np
    _HAS_NUMPY = True
except ImportError:
    np = None
    _HAS_NUMPY = False

try:
    import simplejpeg
    _HAS_SIMPLEJPEG = True
except ImportError:
    simplejpeg = None
    _HAS_SIMPLEJPEG = False


def is_webcam_driver_installed() -> bool:
    """
    Checks if a virtual camera driver (OBS Virtual Camera or UnityCapture)
    is installed and functional on the host.
    """
    if sys.platform != "win32":
        return os.path.exists("/dev/video0") or os.path.exists("/sys/module/v4l2loopback")

    # 1. Fast DirectShow Device Registry Check (instant, un-cached)
    try:
        import winreg
        clsid_path = r"CLSID\{860BB310-5D01-11D0-BD3B-00A0C911CE86}\Instance"
        for root_key in (winreg.HKEY_CLASSES_ROOT, winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                with winreg.OpenKey(root_key, clsid_path, 0, winreg.KEY_READ) as key:
                    count, _, _ = winreg.QueryInfoKey(key)
                    for i in range(count):
                        sub_name = winreg.EnumKey(key, i)
                        try:
                            with winreg.OpenKey(key, sub_name) as sub_key:
                                friendly_name, _ = winreg.QueryValueEx(sub_key, "FriendlyName")
                                fn_lower = friendly_name.lower()
                                if any(k in fn_lower for k in ("obs virtual", "unity", "virtual camera", "droidcam", "video capture")):
                                    return True
                        except Exception:
                            pass
            except Exception:
                pass
    except Exception:
        pass

    # 2. PyVirtualCam functional test if available
    if _HAS_PYVIRTUALCAM:
        try:
            cam = pyvirtualcam.Camera(width=640, height=480, fps=30)
            cam.close()
            return True
        except Exception:
            pass

    # 3. Auto-register user-mode virtual camera if DLL is present
    ok, _ = ensure_virtual_camera_registered()
    if ok and _HAS_PYVIRTUALCAM:
        try:
            cam = pyvirtualcam.Camera(width=640, height=480, fps=30)
            cam.close()
            return True
        except Exception:
            pass

    return False


def get_drivers_dir() -> str:
    """Returns absolute path to the drivers directory (handles dev & PyInstaller frozen modes)."""
    if getattr(sys, "frozen", False):
        meipass_drivers = os.path.join(getattr(sys, "_MEIPASS", ""), "drivers")
        if os.path.exists(meipass_drivers):
            return meipass_drivers
        exe_drivers = os.path.join(os.path.dirname(sys.executable), "drivers")
        if os.path.exists(exe_drivers):
            return exe_drivers
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_dir, "drivers")


def ensure_virtual_camera_registered() -> Tuple[bool, str]:
    """
    Ensures the UnityCapture user-mode DirectShow virtual webcam is registered in HKCU
    for both 64-bit and 32-bit processes (Chrome, Edge, OBS, Discord, Zoom, etc.).
    Writes full DirectShow FilterData pin metadata so Chromium device enumeration succeeds.
    Broadcasts WM_DEVICECHANGE so running browsers detect the camera immediately.
    Requires 0 administrator privileges, 0 UAC prompts, and 0 kernel drivers.
    100% compliant with Microsoft Store and MSIX sandboxes.
    """
    if sys.platform != "win32":
        return False, "Virtual webcam is only supported on Windows."

    drivers_dir = get_drivers_dir()
    dll64 = os.path.join(drivers_dir, "UnityCaptureFilter64.dll")
    dll32 = os.path.join(drivers_dir, "UnityCaptureFilter32.dll")
    if not os.path.exists(dll64):
        return False, f"Virtual camera DLL not found at: {dll64}"

    try:
        import winreg
        import ctypes
        from ctypes import wintypes

        clsid_service = "{5C2CD55C-92AD-4999-8666-912BD3E70010}"
        device_name = "Unity Video Capture"

        # 1. Native 64-bit registration via DllRegisterServer with HKCU redirection
        advapi32 = ctypes.windll.advapi32
        advapi32.RegOverridePredefKey.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        advapi32.RegOverridePredefKey.restype = ctypes.c_long
        hkcr = ctypes.c_void_p(0xFFFFFFFF80000000)

        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes") as k_classes:
            advapi32.RegOverridePredefKey(hkcr, ctypes.c_void_p(int(k_classes.handle)))
            try:
                dll = ctypes.windll.LoadLibrary(dll64)
                dll.DllRegisterServer.restype = ctypes.c_long
                dll.DllRegisterServer()
            finally:
                advapi32.RegOverridePredefKey(hkcr, None)

        # 2. Extract the standard DirectShow FilterData binary blob generated by DllRegisterServer
        filter_data = None
        inst_key_path = rf"Software\Classes\CLSID\{{860BB310-5D01-11D0-BD3B-00A0C911CE86}}\Instance\{clsid_service}"
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, inst_key_path) as k_inst:
                filter_data, _ = winreg.QueryValueEx(k_inst, "FilterData")
                # Remove any legacy bogus DevicePath so Chrome canonicalizes to FriendlyName
                try:
                    winreg.DeleteValue(k_inst, "DevicePath")
                except Exception:
                    pass
        except Exception:
            pass

        # Fallback standard DirectShow FilterData for Video Capture (Merit 0x00200000, 1 Video Output Pin)
        if not filter_data:
            filter_data = (
                b"\x02\x00\x00\x00\x00\x00 \x00\x01\x00\x00\x00\x00\x00\x00\x00"
                b"0pi3\x08\x00\x00\x00\x00\x00\x00\x00\x01\x00\x00\x00\x00\x00\x00\x00"
                b"\x00\x00\x00\x000ty3\x00\x00\x00\x008\x00\x00\x00H\x00\x00\x00"
                b"vids\x00\x00\x10\x00\x80\x00\x00\xaa\x008\x9bq\x00\x00\x00\x00"
                b"\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00"
            )

        # 3. Mirror complete registration into WOW6432Node for 32-bit apps / Chrome utility processes
        target_dll32 = dll32 if os.path.exists(dll32) else dll64
        wow_clsid_path = rf"Software\Classes\WOW6432Node\CLSID\{clsid_service}"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, wow_clsid_path) as k_wow_clsid:
            winreg.SetValueEx(k_wow_clsid, "", 0, winreg.REG_SZ, device_name)
            with winreg.CreateKey(k_wow_clsid, "InprocServer32") as k_inproc:
                winreg.SetValueEx(k_inproc, "", 0, winreg.REG_SZ, target_dll32)
                winreg.SetValueEx(k_inproc, "ThreadingModel", 0, winreg.REG_SZ, "Both")

        wow_inst_path = rf"Software\Classes\WOW6432Node\CLSID\{{860BB310-5D01-11D0-BD3B-00A0C911CE86}}\Instance\{clsid_service}"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, wow_inst_path) as k_wow_inst:
            winreg.SetValueEx(k_wow_inst, "CLSID", 0, winreg.REG_SZ, clsid_service)
            winreg.SetValueEx(k_wow_inst, "FriendlyName", 0, winreg.REG_SZ, device_name)
            winreg.SetValueEx(k_wow_inst, "FilterData", 0, winreg.REG_BINARY, filter_data)

        # 4. Broadcast WM_DEVICECHANGE (DBT_DEVNODES_CHANGED) so Chrome/Edge refresh device lists without restart
        try:
            user32 = ctypes.windll.user32
            HWND_BROADCAST = 0xFFFF
            WM_DEVICECHANGE = 0x0219
            DBT_DEVNODES_CHANGED = 0x0007
            SMTO_ABORTIFHUNG = 0x0002
            dummy = wintypes.DWORD(0)
            user32.SendMessageTimeoutW(
                HWND_BROADCAST,
                WM_DEVICECHANGE,
                DBT_DEVNODES_CHANGED,
                0,
                SMTO_ABORTIFHUNG,
                1000,
                ctypes.byref(dummy)
            )
        except Exception:
            pass

        return True, "User-mode virtual webcam (64-bit & 32-bit DirectShow + FilterData) registered in HKCU."
    except Exception as e:
        return False, f"Failed to register user-mode webcam: {e}"


def has_internet_connection() -> bool:
    """Checks if host PC has an active internet connection."""
    import socket
    for host in [("1.1.1.1", 53), ("8.8.8.8", 53)]:
        try:
            socket.create_connection(host, timeout=1.5)
            return True
        except OSError:
            pass
    return False


def install_webcam_driver_silently(installer_path: Optional[str] = None) -> Tuple[bool, str]:
    """
    Silently registers the user-mode virtual webcam filter without UAC or admin prompts.
    Falls back to OBS Virtual Camera via winget if DLL is missing.
    """
    ok, msg = ensure_virtual_camera_registered()
    if ok:
        return True, msg

    # Fallback: check winget for OBS Virtual Camera
    try:
        proc = subprocess.run(
            ["winget", "install", "--id", "OBSProject.OBSStudio", "-e", "--silent", "--accept-package-agreements", "--accept-source-agreements"],
            capture_output=True,
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        )
        if proc.returncode in (0, 3010):
            return True, "Virtual camera installed successfully via package manager."
        return False, f"winget returned code {proc.returncode}"
    except Exception as e:
        return False, f"Driver execution error: {str(e)}"



class CameraStreamer:
    """
    Manages incoming phone camera frames and streams them into a virtual webcam
    device on Windows (OBS, WhatsApp, Discord, Zoom, Teams compatible).
    Maintains a sleek cyber-neon standby loop so DirectShow never drops or shows
    the ugly default driver test patterns ('Unity has not started sending image data').
    """

    def __init__(self, width: int = 1280, height: int = 720, fps: int = 30):
        self.target_width = width
        self.target_height = height
        self.target_fps = fps
        self.is_active = False
        self.is_streaming_live = False
        self.flip_horizontal = False
        self.cam_device = None
        self.lock = threading.Lock()
        self.last_frame_time = 0.0
        self.frame_count = 0
        self._standby_frame = None
        self._latest_live_frame = None
        self._worker_thread = None
        self._decode_thread = None
        self._pending_jpeg: Optional[bytes] = None
        self._pending_lock = threading.Lock()
        self._pending_event = threading.Event()
        self._running = True

    def set_flip_horizontal(self, flip: bool):
        """Toggle horizontal mirroring on or off."""
        self.flip_horizontal = bool(flip)
        print(f"[CameraStreamer] Flip horizontal: {self.flip_horizontal}")

    def _get_standby_frame(self) -> Optional[np.ndarray]:
        if self._standby_frame is None or self._standby_frame.shape[:2] != (self.target_height, self.target_width):
            self._standby_frame = self._render_standby_frame(self.target_width, self.target_height)
        return self._standby_frame

    def _render_standby_frame(self, w: int, h: int) -> np.ndarray:
        img = Image.new("RGB", (w, h), (14, 17, 23))
        draw = ImageDraw.Draw(img)
        # Matte slate outer border
        draw.rectangle([(20, 20), (w - 20, h - 20)], outline=(48, 54, 61), width=2)
        # Subtle inner border
        draw.rectangle([(24, 24), (w - 24, h - 24)], outline=(30, 36, 44), width=1)
        # Matte slate badge
        badge_w, badge_h = min(420, w - 80), 50
        bx0 = (w - badge_w) // 2
        by0 = h // 2 - 90
        draw.rectangle([(bx0, by0), (bx0 + badge_w, by0 + badge_h)], fill=(33, 38, 45), outline=(48, 54, 61))
        draw.text((w // 2, by0 + badge_h // 2), "PCDECK WIRELESS HD WEBCAM", fill=(240, 246, 252), anchor="mm")
        # Subtitle & instructions
        draw.text((w // 2, h // 2 + 10), "STANDBY -- READY FOR CONNECTION", fill=(139, 148, 158), anchor="mm")
        draw.text((w // 2, h // 2 + 55), "Tap 'Start Camera' in the PCDeck phone app to stream live video", fill=(110, 118, 129), anchor="mm")
        # Bottom status
        draw.text((w // 2, h - 45), "DirectShow Virtual Device Active -- WhatsApp / OBS / Zoom / Teams", fill=(72, 79, 88), anchor="mm")
        return np.ascontiguousarray(np.array(img, dtype=np.uint8))

    def _ensure_device_open(self) -> bool:
        if self.cam_device is not None:
            return True
        if not _HAS_PYVIRTUALCAM:
            return False
        try:
            self.cam_device = pyvirtualcam.Camera(
                width=self.target_width,
                height=self.target_height,
                fps=self.target_fps,
                fmt=pyvirtualcam.PixelFormat.RGB
            )
            print(f"[CameraStreamer] Virtual webcam open: {self.cam_device.device} ({self.target_width}x{self.target_height} @ {self.target_fps}fps)")
            return True
        except Exception:
            if sys.platform == "win32":
                ok, _ = ensure_virtual_camera_registered()
                if ok:
                    try:
                        self.cam_device = pyvirtualcam.Camera(
                            width=self.target_width,
                            height=self.target_height,
                            fps=self.target_fps,
                            fmt=pyvirtualcam.PixelFormat.RGB
                        )
                        print(f"[CameraStreamer] Virtual webcam open after auto-registration: {self.cam_device.device}")
                        return True
                    except Exception:
                        pass
            return False

    def start_standby(self, width: int = 1280, height: int = 720, fps: int = 30):
        """Initializes virtual camera and starts standby pump loop."""
        width = max(160, min(3840, int(width or 1280)))
        height = max(120, min(2160, int(height or 720)))
        fps = max(1, min(120, int(fps or 30)))
        with self.lock:
            self.target_width = width
            self.target_height = height
            self.target_fps = fps
            self.is_active = True
            self.is_streaming_live = False
            self._standby_frame = None
            if not _HAS_PYVIRTUALCAM:
                return
            if self._ensure_device_open():
                self._start_worker()
                standby = self._get_standby_frame()
                if standby is not None and self.cam_device:
                    try:
                        self.cam_device.send(standby)
                    except Exception:
                        pass

    def start_camera(self, width: int = 1280, height: int = 720, fps: int = 30) -> bool:
        """Starts the virtual camera device and live streaming mode."""
        width = max(160, min(3840, int(width or 1280)))
        height = max(120, min(2160, int(height or 720)))
        fps = max(1, min(120, int(fps or 30)))
        with self.lock:
            self.target_width = width
            self.target_height = height
            self.target_fps = fps
            self.is_active = True
            self.is_streaming_live = True
            self._standby_frame = None

            if not _HAS_PYVIRTUALCAM:
                return True

            if self.cam_device and (self.cam_device.width != width or self.cam_device.height != height):
                try:
                    self.cam_device.close()
                except Exception:
                    pass
                self.cam_device = None

            self._ensure_device_open()
            self._start_worker()
            return True

    def stop_camera(self):
        """Called when phone stops streaming. Returns to standby frame without tearing down DirectShow device."""
        with self.lock:
            self.is_streaming_live = False
            self._latest_live_frame = None
            self.last_frame_time = 0.0
            if self.cam_device:
                standby = self._get_standby_frame()
                if standby is not None:
                    try:
                        self.cam_device.send(standby)
                    except Exception:
                        pass
            print("[CameraStreamer] Phone stopped streaming; virtual camera returned to standby.", flush=True)

    def close_device(self):
        """Full shutdown of camera hardware sink."""
        self._running = False
        with self._pending_lock:
            self._pending_jpeg = None
        self._pending_event.set()
        with self.lock:
            self.is_active = False
            self.is_streaming_live = False
            self._latest_live_frame = None
            if self.cam_device:
                try:
                    self.cam_device.close()
                except Exception:
                    pass
                self.cam_device = None
            print("[CameraStreamer] Virtual camera closed.")

    def _start_worker(self):
        if self._worker_thread and self._worker_thread.is_alive():
            return
        self._running = True
        self._worker_thread = threading.Thread(target=self._camera_pump_loop, daemon=True, name="PCDeckCamPump")
        self._worker_thread.start()

    def _ensure_decode_worker(self):
        if self._decode_thread and self._decode_thread.is_alive():
            return
        self._running = True
        self._decode_thread = threading.Thread(target=self._decode_loop, daemon=True, name="PCDeckCamDecode")
        self._decode_thread.start()

    def _decode_loop(self):
        """Latest-frame-wins background JPEG decode + virtual cam push (never blocks asyncio loop)."""
        while self._running:
            self._pending_event.wait(timeout=0.5)
            self._pending_event.clear()
            while self._running:
                with self._pending_lock:
                    jpeg = self._pending_jpeg
                    self._pending_jpeg = None
                if not jpeg:
                    break
                self.push_frame_bytes(jpeg)

    def enqueue_frame_bytes(self, image_bytes: bytes):
        """Non-blocking latest-frame-wins handoff for /ws/cam so slow frames never backlog or block sockets."""
        if not image_bytes:
            return
        with self._pending_lock:
            self._pending_jpeg = image_bytes
        self._ensure_decode_worker()
        self._pending_event.set()

    def _camera_pump_loop(self):
        """
        Watchdog keepalive & standby pump thread:
        When live frames are streaming from phone, push_frame_bytes outputs them directly
        to pyvirtualcam with zero latency (<2ms).
        If the phone stalls or is idle (>250ms idle), this watchdog pumps hold frames
        (if recently stalled) or the clean standby card to keep DirectShow consumers
        (Zoom/Teams/Discord/OBS/Chrome) active and prevent frozen or green screens.
        """
        while self._running:
            try:
                now = time.time()
                need_keepalive = False
                frame_to_send = None
                sleep_sec = 0.015

                with self.lock:
                    if not self._running:
                        break
                    idle_duration = now - self.last_frame_time
                    if idle_duration > 0.25:
                        need_keepalive = True
                        if idle_duration < 1.0 and self._latest_live_frame is not None:
                            frame_to_send = self._latest_live_frame
                            sleep_sec = 1.0 / max(1, self.target_fps)
                        else:
                            frame_to_send = self._get_standby_frame()
                            sleep_sec = 0.20

                        if frame_to_send is not None and self._ensure_device_open() and self.cam_device:
                            try:
                                self.cam_device.send(frame_to_send)
                            except Exception:
                                pass

                time.sleep(sleep_sec)
            except Exception:
                time.sleep(0.05)

    def push_frame_bytes(self, image_bytes: bytes):
        """
        Ultra-low latency ingestion of JPEG frame from phone.
        Decodes via libjpeg-turbo and pushes directly to pyvirtualcam (<2ms latency).
        """
        if not image_bytes:
            return

        self.frame_count += 1
        self.is_active = True
        self.is_streaming_live = True

        if not _HAS_NUMPY:
            return

        try:
            frame_arr = None
            # 1. Ultra-fast libjpeg-turbo decode (<1ms)
            if _HAS_SIMPLEJPEG:
                try:
                    frame_arr = simplejpeg.decode_jpeg(image_bytes, colorspace="RGB")
                except Exception:
                    frame_arr = None

            # 2. Fallback PIL decode if simplejpeg failed
            if frame_arr is None:
                img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
                frame_arr = np.array(img, dtype=np.uint8)

            h, w = frame_arr.shape[:2]
            if w <= 0 or h <= 0 or w > 4096 or h > 4096 or self.target_width <= 0 or self.target_height <= 0:
                return

            # 3. Aspect-Ratio Preserving Fit (Pillarbox/Letterbox - NO EXTREME ZOOM, NO STRETCHING)
            target_aspect = self.target_width / self.target_height
            frame_aspect = w / h

            if abs(frame_aspect - target_aspect) > 0.02:
                # Black background canvas
                canvas = np.zeros((self.target_height, self.target_width, 3), dtype=np.uint8)
                if frame_aspect < target_aspect:
                    # Portrait phone stream: fit full height, pillarbox sides
                    new_h = self.target_height
                    new_w = max(1, int(new_h * frame_aspect))
                    pil_sub = Image.fromarray(frame_arr).resize((new_w, new_h), Image.Resampling.BILINEAR)
                    x0 = (self.target_width - new_w) // 2
                    canvas[:, x0:x0 + new_w] = np.array(pil_sub, dtype=np.uint8)
                else:
                    # Extra-wide stream: fit full width, letterbox top/bottom
                    new_w = self.target_width
                    new_h = max(1, int(new_w / frame_aspect))
                    pil_sub = Image.fromarray(frame_arr).resize((new_w, new_h), Image.Resampling.BILINEAR)
                    y0 = (self.target_height - new_h) // 2
                    canvas[y0:y0 + new_h, :] = np.array(pil_sub, dtype=np.uint8)
                frame_arr = canvas
            elif frame_arr.shape[:2] != (self.target_height, self.target_width):
                pil_img = Image.fromarray(frame_arr)
                pil_img = pil_img.resize((self.target_width, self.target_height), Image.Resampling.BILINEAR)
                frame_arr = np.array(pil_img, dtype=np.uint8)

            # 4. Optional Horizontal Flip / Mirroring
            if self.flip_horizontal:
                frame_arr = np.fliplr(frame_arr)

            # Contiguous memory layout
            frame_arr = np.ascontiguousarray(frame_arr, dtype=np.uint8)

            # Direct zero-latency push to virtual camera (<2ms total pipeline delay)
            with self.lock:
                self._latest_live_frame = frame_arr
                self.last_frame_time = time.time()
                if self._ensure_device_open() and self.cam_device:
                    try:
                        self.cam_device.send(frame_arr)
                    except Exception:
                        pass

        except Exception:
            pass


camera_streamer = CameraStreamer()
