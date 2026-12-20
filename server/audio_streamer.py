"""
PCDeck Pro - Ultra-Low-Latency Windows WASAPI Audio Loopback Streamer
Captures Default PC Audio (Speakers/Headphones) -> Encodes Opus/PCM -> Streams to Phone
"""

import asyncio
import io
import os
import socket
import struct
import subprocess
import sys
import threading
import time
import queue
from typing import Set, Optional, AsyncGenerator, Tuple
import numpy as np

try:
    import pyaudiowpatch as pyaudio
except ImportError:
    try:
        import pyaudio
    except ImportError:
        pyaudio = None


class AudioStreamer:
    """Captures system output audio on Windows via WASAPI Loopback and broadcasts to phone clients."""

    def __init__(self, sample_rate: int = 48000, channels: int = 2, chunk_size: int = 512):
        self.sample_rate = sample_rate
        self.channels = channels
        self.chunk_size = chunk_size  # 512 frames = 10.66ms for competitive game streaming
        self.is_running = False
        self.pyaudio_instance = None
        self.stream = None
        self.capture_thread = None
        self.loopback_device = None

        # Active WebSocket subscriber queues
        self._subscribers: Set[Tuple[Optional[asyncio.AbstractEventLoop], asyncio.Queue]] = set()
        self._subscribers_lock = threading.Lock()
        self._lifecycle_lock = threading.Lock()
        self._capture_gen = 0
        self._ready_event = threading.Event()
        self._last_device_name = ""
        self._restart_times = []
        self._muted_cache = (0.0, None)

        # Native Direct TCP audio stream clients (port 8003)
        self._tcp_clients = set()
        self._tcp_lock = threading.Lock()
        self._tcp_send_queue: queue.Queue = queue.Queue(maxsize=8)
        self._tcp_sender_thread = None
        self._tcp_server_thread = None
        self._tcp_stop = threading.Event()

        # Listeners count
        self.active_listeners = 0

    def _find_loopback_device(self, p):
        """Locates the default output speaker's WASAPI loopback device."""
        # 0. Direct pyaudiowpatch default loopback API (fastest & most accurate on Windows)
        if hasattr(p, "get_default_wasapi_loopback"):
            try:
                loopback = p.get_default_wasapi_loopback()
                if loopback:
                    return loopback
            except Exception:
                pass

        default_speaker_name = ""
        try:
            wasapi_info = p.get_host_api_info_by_type(pyaudio.paWASAPI)
            if wasapi_info and "defaultOutputDevice" in wasapi_info:
                def_out = p.get_device_info_by_index(wasapi_info["defaultOutputDevice"])
                default_speaker_name = def_out.get("name", "")
        except Exception:
            pass

        # 1. Search loopback devices for matching speaker name
        if hasattr(p, "get_loopback_device_info_generator"):
            for dev in p.get_loopback_device_info_generator():
                if default_speaker_name and default_speaker_name in dev.get("name", ""):
                    return dev

            # 2. Return first available loopback device
            for dev in p.get_loopback_device_info_generator():
                return dev

        # 3. Fallback: scan all devices
        for i in range(p.get_device_count()):
            try:
                dev = p.get_device_info_by_index(i)
                if dev.get("isLoopbackDevice", False) or "loopback" in dev.get("name", "").lower():
                    return dev
            except Exception:
                pass

        return None

    def start(self):
        """Starts the audio capture thread if not already active."""
        with self._lifecycle_lock:
            if self.is_running and self.capture_thread and self.capture_thread.is_alive():
                return
            self._capture_gen += 1
            gen = self._capture_gen
            self._ready_event.clear()
            self.is_running = True
            self.capture_thread = threading.Thread(
                target=self._run_capture, args=(gen,), daemon=True, name="AudioLoopbackCapture"
            )
            self.capture_thread.start()

    def stop(self):
        """Stops the audio capture without cross-thread double-free of PortAudio handles."""
        thread_to_join = None
        stream = None
        pa = None
        with self._lifecycle_lock:
            self._capture_gen += 1
            self.is_running = False
            thread_to_join = self.capture_thread
            self.capture_thread = None
            if not thread_to_join:
                stream = self.stream
                self.stream = None
                pa = self.pyaudio_instance
                self.pyaudio_instance = None

        # Let _run_capture's finally block own stop_stream/close/terminate when the thread is alive
        # to prevent PortAudio/WASAPI C-heap corruption (0xc0000374) during shutdown.
        if thread_to_join and thread_to_join is not threading.current_thread() and thread_to_join.is_alive():
            thread_to_join.join(timeout=2.0)
            return

        if stream:
            try:
                stream.stop_stream()
                stream.close()
            except Exception:
                pass
        if pa:
            try:
                pa.terminate()
            except Exception:
                pass

    def _audio_callback(self, in_data, frame_count, time_info, status):
        """Real-time WASAPI callback when audio frames are rendered by Windows."""
        if in_data and len(in_data) > 0:
            self._last_audio_time = time.time()
            self._broadcast_chunk(in_data)
        return (in_data, pyaudio.paContinue)

    def _run_capture(self, gen: Optional[int] = None):
        """Internal non-blocking audio capture loop with continuous pacing and self-healing."""
        self._last_audio_time = time.time()
        local_pa = None
        local_stream = None
        try:
            # Boost thread priority on Windows to prevent any audio underruns or stutter
            try:
                import ctypes
                thread_handle = ctypes.windll.kernel32.GetCurrentThread()
                # THREAD_PRIORITY_HIGHEST = 2, THREAD_PRIORITY_TIME_CRITICAL = 15
                ctypes.windll.kernel32.SetThreadPriority(thread_handle, 2)
            except Exception:
                pass

            local_pa = pyaudio.PyAudio()
            with self._lifecycle_lock:
                if gen is not None and gen != self._capture_gen:
                    return
                self.pyaudio_instance = local_pa

            dev = self._find_loopback_device(local_pa)
            if not dev:
                return

            self.loopback_device = dev
            self._last_device_name = dev.get("name", "")
            self.sample_rate = int(dev.get("defaultSampleRate", 48000))
            self.channels = min(2, max(1, int(dev.get("maxInputChannels", 2))))

            local_stream = local_pa.open(
                format=pyaudio.paInt16,
                channels=self.channels,
                rate=self.sample_rate,
                input=True,
                input_device_index=dev["index"],
                frames_per_buffer=self.chunk_size,
                stream_callback=self._audio_callback,
            )
            with self._lifecycle_lock:
                if gen is not None and gen != self._capture_gen:
                    return
                self.stream = local_stream
            local_stream.start_stream()
            self._ready_event.set()

            silence_chunk = b"\x00" * (self.chunk_size * self.channels * 2)
            chunk_dur = self.chunk_size / float(self.sample_rate or 48000)
            # Prime new subscribers immediately (~42ms) so client prebuffers fill without waiting on Windows audio activity
            for _ in range(4):
                if not self.is_running or (gen is not None and gen != self._capture_gen):
                    break
                self._broadcast_chunk(silence_chunk)
            next_keepalive = time.monotonic()
            next_health_check = next_keepalive + 2.5
            needs_restart = False

            while self.is_running and (gen is None or gen == self._capture_gen):
                now = time.time()
                mono = time.monotonic()
                # During real playback Windows fires _audio_callback every ~10.6ms, so idle > 45ms means genuine silence/pause.
                # Emit paced silence chunks so browser ring buffers never starve into underrun-rebuffer thrashing.
                if now - self._last_audio_time > 0.045:
                    if mono >= next_keepalive:
                        # Catch up by exact chunk duration (max 2 chunks) to match 48kHz even on 15.6ms Windows timer ticks
                        sent = 0
                        while mono >= next_keepalive and sent < 2:
                            self._broadcast_chunk(silence_chunk)
                            next_keepalive += chunk_dur
                            sent += 1
                        if mono - next_keepalive > chunk_dur * 2:
                            next_keepalive = mono + chunk_dur
                        self._last_audio_time = now - 0.045
                else:
                    next_keepalive = mono + 0.045

                # Self-healing loopback monitor: detect dead PortAudio stream or switched Windows default output device
                if mono >= next_health_check:
                    next_health_check = mono + 2.5
                    if self.active_listeners > 0 or bool(self._tcp_clients):
                        try:
                            if not local_stream.is_active():
                                print("[AudioStreamer] Loopback stream went inactive — scheduling self-restart", flush=True)
                                needs_restart = True
                                break
                        except Exception:
                            needs_restart = True
                            break
                        if hasattr(local_pa, "get_default_wasapi_loopback"):
                            try:
                                cur_def = local_pa.get_default_wasapi_loopback()
                                cur_name = cur_def.get("name", "") if cur_def else ""
                                if cur_name and self._last_device_name and cur_name != self._last_device_name:
                                    print(f"[AudioStreamer] Default output changed ({self._last_device_name} -> {cur_name}) — restarting loopback", flush=True)
                                    needs_restart = True
                                    break
                            except Exception:
                                pass
                time.sleep(0.008)

        except Exception:
            pass
        finally:
            self._ready_event.set()
            should_respawn = False
            with self._lifecycle_lock:
                is_owner = (gen is None or gen == self._capture_gen)
                if is_owner:
                    self.is_running = False
                    if self.stream is local_stream:
                        self.stream = None
                    if self.pyaudio_instance is local_pa:
                        self.pyaudio_instance = None
                    if needs_restart and (self.active_listeners > 0 or bool(self._tcp_clients)):
                        now_m = time.monotonic()
                        self._restart_times = [t for t in self._restart_times if (now_m - t) < 60.0]
                        if len(self._restart_times) < 6:
                            self._restart_times.append(now_m)
                            should_respawn = True
            if local_stream:
                try:
                    local_stream.stop_stream()
                    local_stream.close()
                except Exception:
                    pass
            if local_pa:
                try:
                    local_pa.terminate()
                except Exception:
                    pass
            if should_respawn:
                def _respawn():
                    time.sleep(0.35)
                    if self.active_listeners > 0 or bool(self._tcp_clients):
                        self.start()
                threading.Thread(target=_respawn, daemon=True, name="AudioLoopbackRespawn").start()

    def _broadcast_chunk(self, chunk: bytes):
        """Dispatches audio chunk to all active subscribers across threads safely without backlog bloat."""
        # 1. WebSocket subscriber queues
        with self._subscribers_lock:
            for loop, q in list(self._subscribers):
                try:
                    if loop and loop.is_running():
                        def safe_put(queue=q, data=chunk):
                            try:
                                # Keep browser WS subscriber backlog <= 12 chunks (~128ms) to absorb 2.4 GHz bursts without lag drift
                                while queue.qsize() > 12:
                                    try:
                                        queue.get_nowait()
                                    except Exception:
                                        break
                                queue.put_nowait(data)
                            except Exception:
                                pass
                        loop.call_soon_threadsafe(safe_put)
                    else:
                        while q.qsize() > 12:
                            try:
                                q.get_nowait()
                            except Exception:
                                break
                        q.put_nowait(chunk)
                except Exception:
                    pass

        # 2. Native Direct TCP Sockets (non-blocking handoff to dedicated sender thread)
        if self._tcp_clients:
            self._ensure_tcp_sender()
            try:
                self._tcp_send_queue.put_nowait(chunk)
            except queue.Full:
                try:
                    self._tcp_send_queue.get_nowait()
                except queue.Empty:
                    pass
                try:
                    self._tcp_send_queue.put_nowait(chunk)
                except queue.Full:
                    pass

    def _send_tcp_chunk(self, chunk: bytes):
        """Synchronously delivers one PCM chunk to connected TCP audio clients off the WASAPI thread."""
        with self._tcp_lock:
            clients = list(self._tcp_clients)
        if not clients:
            return
        dead = []
        for client in clients:
            try:
                client.sendall(chunk)
            except Exception:
                dead.append(client)
        if dead:
            with self._tcp_lock:
                for d in dead:
                    self._tcp_clients.discard(d)
            for d in dead:
                try:
                    d.close()
                except Exception:
                    pass

    def _tcp_sender_loop(self):
        """Dedicated background TCP audio writer so socket stalls never block WASAPI callbacks."""
        while not self._tcp_stop.is_set():
            try:
                chunk = self._tcp_send_queue.get(timeout=0.25)
            except queue.Empty:
                continue
            if chunk is None:
                break
            self._send_tcp_chunk(chunk)

    def _ensure_tcp_sender(self):
        """Starts the TCP audio sender worker if not already alive."""
        if self._tcp_stop.is_set():
            return
        t = self._tcp_sender_thread
        if t and t.is_alive():
            return
        with self._lifecycle_lock:
            t = self._tcp_sender_thread
            if t and t.is_alive():
                return
            self._tcp_sender_thread = threading.Thread(
                target=self._tcp_sender_loop, name="AudioStreamer-TCPSender", daemon=True
            )
            self._tcp_sender_thread.start()

    def start_tcp_server(self, port: int = 8003):
        """Starts high-speed native TCP audio server on port 8003 for native mobile clients."""
        if hasattr(self, "_tcp_server_thread") and self._tcp_server_thread and self._tcp_server_thread.is_alive():
            return

        self._tcp_stop.clear()
        self._ensure_tcp_sender()

        def _tcp_listener():
            server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                server_sock.bind(("0.0.0.0", port))
                server_sock.listen(5)
                server_sock.settimeout(1.0)
                print(f"[AudioStreamer] Native TCP Audio Engine active on 0.0.0.0:{port}", flush=True)
                while not self._tcp_stop.is_set():
                    try:
                        client, addr = server_sock.accept()
                        try:
                            client.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                            client.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 16384)
                            # Allow brief 2.4 GHz Wi-Fi jitter spikes without killing the native APK audio socket
                            client.settimeout(1.5)
                        except Exception:
                            pass
                        # Supersede stale TCP audio socket from the same phone IP so a dead socket never stalls the new stream
                        stale_clients = []
                        peer_ip = addr[0] if addr else ""
                        with self._tcp_lock:
                            if peer_ip:
                                for existing in list(self._tcp_clients):
                                    try:
                                        if existing.getpeername()[0] == peer_ip:
                                            self._tcp_clients.discard(existing)
                                            stale_clients.append(existing)
                                    except Exception:
                                        self._tcp_clients.discard(existing)
                                        stale_clients.append(existing)
                            self._tcp_clients.add(client)
                        for stale in stale_clients:
                            try:
                                stale.close()
                            except Exception:
                                pass
                        self._ensure_tcp_sender()
                        self.start()
                        print(f"[AudioStreamer] Native audio client connected from {addr[0]}:{addr[1]}", flush=True)
                    except socket.timeout:
                        continue
                    except Exception:
                        pass
            except Exception as e:
                print(f"[AudioStreamer] TCP server error on {port}: {e}", flush=True)
            finally:
                try: server_sock.close()
                except Exception: pass

        self._tcp_server_thread = threading.Thread(target=_tcp_listener, name="AudioStreamer-TCPListener", daemon=True)
        self._tcp_server_thread.start()

    def stop_tcp_server(self):
        """Stops the TCP server and closes all connected clients cleanly."""
        if self._tcp_stop:
            self._tcp_stop.set()
        try:
            self._tcp_send_queue.put_nowait(None)
        except queue.Full:
            try:
                self._tcp_send_queue.get_nowait()
            except queue.Empty:
                pass
            try:
                self._tcp_send_queue.put_nowait(None)
            except queue.Full:
                pass
        sender = self._tcp_sender_thread
        if sender and sender is not threading.current_thread() and sender.is_alive():
            sender.join(timeout=1.0)
        self._tcp_sender_thread = None
        while not self._tcp_send_queue.empty():
            try:
                self._tcp_send_queue.get_nowait()
            except queue.Empty:
                break
        with self._tcp_lock:
            for client in list(self._tcp_clients):
                try: client.close()
                except Exception: pass
            self._tcp_clients.clear()
        print("[AudioStreamer] TCP server stopped.", flush=True)

    def register_subscriber(self, loop: Optional[asyncio.AbstractEventLoop] = None) -> asyncio.Queue:
        """Registers a new WebSocket subscriber queue with its event loop."""
        if loop is None:
            try:
                loop = asyncio.get_running_loop()
            except Exception:
                loop = None

        q = asyncio.Queue(maxsize=32)
        with self._subscribers_lock:
            self._subscribers.add((loop, q))
            self.active_listeners = len(self._subscribers)
        already_running = self.is_running and self._ready_event.is_set()
        self.start()
        if not self._ready_event.is_set():
            self._ready_event.wait(timeout=0.6)
        # If capture was already running and idle, prime this new subscriber immediately so startup feels instant
        if already_running and (time.time() - getattr(self, "_last_audio_time", 0.0)) > 0.03:
            silence_chunk = b"\x00" * (self.chunk_size * self.channels * 2)
            for _ in range(4):
                try:
                    if loop and loop.is_running():
                        loop.call_soon_threadsafe(lambda qq=q, d=silence_chunk: qq.put_nowait(d) if not qq.full() else None)
                    elif not q.full():
                        q.put_nowait(silence_chunk)
                except Exception:
                    break
        return q

    def unregister_subscriber(self, q: asyncio.Queue):
        """Removes a subscriber queue."""
        with self._subscribers_lock:
            self._subscribers = {item for item in self._subscribers if item[1] != q}
            self.active_listeners = len(self._subscribers)

    def is_default_output_muted(self) -> Optional[bool]:
        """Returns cached mute state of Windows default output endpoint (None if unavailable)."""
        if sys.platform != "win32":
            return None
        now = time.monotonic()
        ts, cached = self._muted_cache
        if (now - ts) < 1.5:
            return cached
        muted = None
        try:
            import ctypes
            from ctypes import wintypes, POINTER, byref, c_float, c_int, c_uint, c_void_p
            import comtypes
            from comtypes import GUID, IUnknown, COMMETHOD, HRESULT

            class _IMMDevice(IUnknown):
                _iid_ = GUID("{D666063F-1587-4E43-81F1-B948E807363F}")
                _methods_ = [
                    COMMETHOD([], HRESULT, "Activate", (["in"], POINTER(GUID), "iid"), (["in"], wintypes.DWORD, "dwClsCtx"), (["in"], c_void_p, "pActivationParams"), (["out"], POINTER(POINTER(IUnknown)), "ppInterface")),
                    COMMETHOD([], HRESULT, "OpenPropertyStore", (["in"], wintypes.DWORD, "stgmAccess"), (["out"], POINTER(c_void_p), "ppProperties")),
                    COMMETHOD([], HRESULT, "GetId", (["out"], POINTER(wintypes.LPWSTR), "ppstrId")),
                    COMMETHOD([], HRESULT, "GetState", (["out"], POINTER(wintypes.DWORD), "pdwState")),
                ]

            class _IMMDeviceEnumerator(IUnknown):
                _iid_ = GUID("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
                _methods_ = [
                    COMMETHOD([], HRESULT, "EnumAudioEndpoints", (["in"], c_int, "dataFlow"), (["in"], wintypes.DWORD, "dwStateMask"), (["out"], POINTER(c_void_p), "ppDevices")),
                    COMMETHOD([], HRESULT, "GetDefaultAudioEndpoint", (["in"], c_int, "dataFlow"), (["in"], c_int, "role"), (["out"], POINTER(POINTER(_IMMDevice)), "ppEndpoint")),
                ]

            class _IAudioEndpointVolume(IUnknown):
                _iid_ = GUID("{5CDF2C82-841E-4546-9722-0CF74078229A}")
                _methods_ = [
                    COMMETHOD([], HRESULT, "RegisterControlChangeNotify", (["in"], c_void_p, "p")),
                    COMMETHOD([], HRESULT, "UnregisterControlChangeNotify", (["in"], c_void_p, "p")),
                    COMMETHOD([], HRESULT, "GetChannelCount", (["out"], POINTER(c_uint), "pnChannelCount")),
                    COMMETHOD([], HRESULT, "SetMasterVolumeLevel", (["in"], c_float, "fLevelDB"), (["in"], POINTER(GUID), "g")),
                    COMMETHOD([], HRESULT, "SetMasterVolumeLevelScalar", (["in"], c_float, "fLevel"), (["in"], POINTER(GUID), "g")),
                    COMMETHOD([], HRESULT, "GetMasterVolumeLevel", (["out"], POINTER(c_float), "pfLevelDB")),
                    COMMETHOD([], HRESULT, "GetMasterVolumeLevelScalar", (["out"], POINTER(c_float), "pfLevel")),
                    COMMETHOD([], HRESULT, "SetChannelVolumeLevel", (["in"], c_uint, "n"), (["in"], c_float, "f"), (["in"], POINTER(GUID), "g")),
                    COMMETHOD([], HRESULT, "SetChannelVolumeLevelScalar", (["in"], c_uint, "n"), (["in"], c_float, "f"), (["in"], POINTER(GUID), "g")),
                    COMMETHOD([], HRESULT, "GetChannelVolumeLevel", (["in"], c_uint, "n"), (["out"], POINTER(c_float), "pf")),
                    COMMETHOD([], HRESULT, "GetChannelVolumeLevelScalar", (["in"], c_uint, "n"), (["out"], POINTER(c_float), "pf")),
                    COMMETHOD([], HRESULT, "SetMute", (["in"], wintypes.BOOL, "bMute"), (["in"], POINTER(GUID), "g")),
                    COMMETHOD([], HRESULT, "GetMute", (["out"], POINTER(wintypes.BOOL), "pbMute")),
                ]

            comtypes.CoInitialize()
            try:
                en = comtypes.CoCreateInstance(GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}"), _IMMDeviceEnumerator)
                dev = en.GetDefaultAudioEndpoint(0, 0)
                iid_vol = GUID("{5CDF2C82-841E-4546-9722-0CF74078229A}")
                vol = dev.Activate(byref(iid_vol), 23, None).QueryInterface(_IAudioEndpointVolume)
                muted = bool(vol.GetMute())
            finally:
                try:
                    comtypes.CoUninitialize()
                except Exception:
                    pass
        except Exception:
            muted = None
        self._muted_cache = (now, muted)
        return muted

    def create_wav_header(self, sample_rate: int = 48000, channels: int = 2, bits_per_sample: int = 16) -> bytes:
        """Generates standard 44-byte WAV header for streaming."""
        byte_rate = sample_rate * channels * (bits_per_sample // 8)
        block_align = channels * (bits_per_sample // 8)
        # 0x7fffffff size indicates continuous infinite streaming
        data_size = 0x70000000
        total_size = data_size + 36

        header = struct.pack(
            '<4sI4s4sIHHIIHH4sI',
            b'RIFF',
            total_size,
            b'WAVE',
            b'fmt ',
            16,             # Subchunk1Size (16 for PCM)
            1,              # AudioFormat (1 for PCM)
            channels,
            sample_rate,
            byte_rate,
            block_align,
            bits_per_sample,
            b'data',
            data_size
        )
        return header


# ---------------------------------------------------------------------------
# Wireless Microphone Sink (Phone Mic -> PC Virtual Audio Cable)
# ---------------------------------------------------------------------------

try:
    import sounddevice as sd
    _HAS_SOUNDDEVICE = True
except ImportError:
    sd = None
    _HAS_SOUNDDEVICE = False


def is_mic_driver_installed() -> bool:
    """
    Checks if a virtual audio cable (e.g. VB-CABLE, Virtual Audio Cable)
    is installed and available in Windows audio devices.
    """
    if sys.platform == "win32":
        # 1. Check Windows PnP device status directly (un-cached & instant)
        try:
            res = subprocess.run(
                ["powershell", "-NoProfile", "-Command", "Get-PnpDevice -FriendlyName '*cable*' -Status OK -ErrorAction SilentlyContinue | Select-Object -ExpandProperty FriendlyName"],
                capture_output=True, text=True,
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            )
            if any(k in res.stdout.lower() for k in ("vb-audio", "virtual cable", "cable input", "cable output")):
                return True
        except Exception:
            pass

    if _HAS_SOUNDDEVICE:
        try:
            sink = globals().get("mic_sink")
            can_reinit = True
            acquired = False
            if sink is not None:
                lock = getattr(sink, "lock", None)
                if lock is not None:
                    acquired = lock.acquire(blocking=False)
                    if not acquired or sink.is_active or sink.out_stream is not None:
                        can_reinit = False
                elif sink.is_active or sink.out_stream is not None:
                    can_reinit = False
            try:
                if can_reinit:
                    # Re-initialize sounddevice / PortAudio cache only when no stream is open/opening
                    try:
                        sd._terminate()
                        sd._initialize()
                    except Exception:
                        pass
                devices = sd.query_devices()
                for dev in devices:
                    name = dev.get("name", "").lower()
                    if any(k in name for k in ("cable input", "cable output", "vb-audio", "virtual audio cable", "line 1")):
                        return True
            finally:
                if acquired and sink is not None:
                    sink.lock.release()
        except Exception:
            pass

    return False


def get_default_playback_id() -> str:
    """Queries and returns the ID of the current default Windows audio playback device."""
    if sys.platform != "win32":
        return ""
    try:
        cmd = ["powershell", "-NoProfile", "-Command",
               "(Get-AudioDevice -List -ErrorAction SilentlyContinue | Where-Object { $_.Default -eq $true -and $_.Type -eq 'Playback' }).ID"]
        res = subprocess.run(cmd, capture_output=True, text=True,
                             creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)
        return res.stdout.strip()
    except Exception:
        return ""


def restore_playback_id(dev_id: str = "") -> bool:
    """Restores original Windows audio playback device to keep PC speakers active."""
    if sys.platform != "win32":
        return False
    try:
        if not dev_id or "cable" in dev_id.lower():
            # Fallback to physical Speakers
            cmd = ["powershell", "-NoProfile", "-Command",
                   "(Get-AudioDevice -List -ErrorAction SilentlyContinue | Where-Object { $_.Name -like '*Speakers*' -and $_.Type -eq 'Playback' }) | Set-AudioDevice"]
        else:
            cmd = ["powershell", "-NoProfile", "-Command", f'Set-AudioDevice -ID "{dev_id}"']
        res = subprocess.run(cmd, capture_output=True, text=True,
                             creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)
        return res.returncode == 0
    except Exception:
        return False



def get_drivers_dir() -> str:
    """Returns safe fallback directory."""
    return os.path.dirname(os.path.abspath(__file__))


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


def install_mic_driver_silently(installer_path: Optional[str] = None) -> Tuple[bool, str]:
    """
    Installs the VB-Audio Virtual Cable driver online via winget on Windows.
    Returns (success: bool, message: str).
    """
    if sys.platform != "win32":
        return False, "Virtual Audio Cable is only supported on Windows."

    # Install via winget
    try:
        proc = subprocess.run(
            ["winget", "install", "--id", "VB-Audio.VirtualCable", "-e", "--silent", "--accept-package-agreements", "--accept-source-agreements"],
            capture_output=True,
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        )
        if proc.returncode in (0, 3010):
            return True, "VB-CABLE driver installed successfully via package manager."
        else:
            return False, f"winget returned code {proc.returncode}"
    except Exception as e:
        return False, f"Installation error: {str(e)}"


class MicrophoneSink:
    """
    Receives uncompressed 16-bit 48kHz PCM audio chunks streamed from the phone
    and plays them into a virtual audio cable (e.g. VB-Cable) so PC applications
    (Discord, Zoom, OBS) receive them as microphone input.
    """

    def __init__(self, sample_rate: int = 48000, channels: int = 2):
        self.sample_rate = sample_rate
        self.channels = channels
        self.is_active = False
        self.out_stream = None
        self.lock = threading.Lock()
        self.active_device_name = "Virtual Audio Cable"
        self.audio_queue = queue.Queue(maxsize=40)
        self.worker_thread = None
        self._stop_event = threading.Event()
        # Jitter buffer & transport arbitration
        self._prebuffer_threshold = 4  # 4 blocks of 512 frames = ~42.6ms buffer cushion
        self._accum_mono = bytearray()
        self._accum_lock = threading.Lock()
        self._input_sample_rate = sample_rate
        self._tcp_client_active = False
        self._last_tcp_time = 0.0

    def set_input_sample_rate(self, rate: int):
        """Updates expected incoming PCM sample rate for transparent resampling when client != 48kHz."""
        try:
            r = int(rate)
            if 8000 <= r <= 96000:
                self._input_sample_rate = r
        except (TypeError, ValueError):
            pass

    def _resample_mono_int16(self, pcm_bytes: bytes) -> bytes:
        """Fast linear resampler when phone AudioContext rate (e.g. 44100Hz) differs from sink rate (48000Hz)."""
        src_rate = self._input_sample_rate
        dst_rate = self.sample_rate
        if src_rate == dst_rate or not pcm_bytes:
            return pcm_bytes
        usable = len(pcm_bytes) - (len(pcm_bytes) % 2)
        if usable < 4:
            return pcm_bytes[:usable]
        src = np.frombuffer(pcm_bytes[:usable], dtype=np.int16)
        n_in = len(src)
        n_out = max(1, int(round(n_in * (dst_rate / float(src_rate)))))
        x_in = np.linspace(0.0, 1.0, num=n_in, endpoint=False)
        x_out = np.linspace(0.0, 1.0, num=n_out, endpoint=False)
        dst = np.interp(x_out, x_in, src.astype(np.float32))
        return np.clip(dst, -32768.0, 32767.0).astype(np.int16).tobytes()

    def _find_virtual_audio_device(self) -> Optional[int]:
        """Finds virtual audio cable device index on Windows if present, prioritizing low-latency WASAPI."""
        if not _HAS_SOUNDDEVICE:
            return None
        try:
            devices = sd.query_devices()
            # 1. Prefer WASAPI standard 2ch CABLE Input (sub-10ms latency, highest precision on Windows)
            for idx, dev in enumerate(devices):
                if dev.get('max_output_channels', 0) > 0:
                    name = dev.get('name', '').lower()
                    api = sd.query_hostapis(dev.get('hostapi', 0)).get('name', '').lower()
                    if 'cable input' in name and '16ch' not in name and 'wasapi' in api:
                        return idx
            # 2. Prefer DirectSound standard CABLE Input
            for idx, dev in enumerate(devices):
                if dev.get('max_output_channels', 0) > 0:
                    name = dev.get('name', '').lower()
                    api = sd.query_hostapis(dev.get('hostapi', 0)).get('name', '').lower()
                    if 'cable input' in name and '16ch' not in name and 'directsound' in api:
                        return idx
            # 3. Prefer MME standard CABLE Input
            for idx, dev in enumerate(devices):
                if dev.get('max_output_channels', 0) > 0:
                    name = dev.get('name', '').lower()
                    api = sd.query_hostapis(dev.get('hostapi', 0)).get('name', '').lower()
                    if 'cable input' in name and '16ch' not in name and 'mme' in api:
                        return idx
            # 4. Fallback to any vb-audio or virtual audio (non-16ch)
            for idx, dev in enumerate(devices):
                if dev.get('max_output_channels', 0) > 0:
                    name = dev.get('name', '').lower()
                    if ('vb-audio' in name or 'virtual audio' in name) and '16ch' not in name:
                        return idx
        except Exception:
            pass
        return None

    def _audio_worker(self):
        """Dedicated background audio player loop with adaptive jitter buffer & anti-gating."""
        if sys.platform == "win32":
            try:
                import ctypes
                thread_handle = ctypes.windll.kernel32.GetCurrentThread()
                # THREAD_PRIORITY_HIGHEST = 2
                ctypes.windll.kernel32.SetThreadPriority(thread_handle, 2)
            except Exception:
                pass

        is_buffering = True

        while not self._stop_event.is_set():
            if is_buffering:
                # Smooth pre-buffering: accumulate 4 chunks (~42ms cushion) before starting playback to absorb Wi-Fi jitter
                if self.audio_queue.qsize() < self._prebuffer_threshold:
                    time.sleep(0.004)
                    continue
                is_buffering = False

            try:
                # Timeout must exceed 42.67ms browser fallback blocks so normal packets never re-arm buffering
                chunk = self.audio_queue.get(timeout=0.12)
            except queue.Empty:
                # Genuine Wi-Fi gap / underrun: re-arm buffering state smoothly without click
                is_buffering = True
                continue

            if chunk is None:
                break

            try:
                if self.out_stream and self.is_active:
                    self.out_stream.write(chunk)
            except Exception as e:
                pass

    def start(self):
        """Starts the virtual microphone output stream with dedicated audio thread."""
        with self.lock:
            if self.is_active and self.out_stream:
                return

            if not _HAS_SOUNDDEVICE:
                print("[MicrophoneSink] sounddevice not available. Operating in buffer loopback mode.")
                self.is_active = True
                return

            try:
                dev_idx = self._find_virtual_audio_device()
                if dev_idx is not None:
                    dev_info = sd.query_devices(dev_idx)
                    self.active_device_name = dev_info.get('name', 'Virtual Audio Cable')
                else:
                    self.active_device_name = "Default Audio Output"

                self.out_stream = sd.RawOutputStream(
                    samplerate=self.sample_rate,
                    channels=self.channels,
                    dtype='int16',
                    device=dev_idx,
                    blocksize=512,
                    latency='low'
                )
                self.out_stream.start()
                self.is_active = True
                self._stop_event.clear()

                # Clear queue & accumulator
                with self._accum_lock:
                    self._accum_mono.clear()
                while not self.audio_queue.empty():
                    try: self.audio_queue.get_nowait()
                    except queue.Empty: break

                self.worker_thread = threading.Thread(target=self._audio_worker, name="PCDeck-MicrophoneWorker", daemon=True)
                self.worker_thread.start()
                print(f"[MicrophoneSink] Active — Routing phone microphone to: {self.active_device_name} ({self.sample_rate}Hz {self.channels}ch)")
            except Exception as e:
                print(f"[MicrophoneSink] Could not open output device ({e}). Ingesting frames in loopback mode.")
                self.is_active = True

    def stop(self):
        """Stops the microphone stream and worker thread."""
        with self.lock:
            self.is_active = False
            self._stop_event.set()
            try:
                self.audio_queue.put_nowait(None)
            except Exception:
                pass
            if self.out_stream:
                try:
                    self.out_stream.stop()
                    self.out_stream.close()
                except Exception:
                    pass
                self.out_stream = None
            with self._accum_lock:
                self._accum_mono.clear()
            self._tcp_client_active = False
            print("[MicrophoneSink] Stopped.")

    def push_pcm_bytes(self, pcm_bytes: bytes, transport: str = "tcp"):
        """Writes incoming raw 16-bit PCM bytes to queue with sample alignment, jitter buffering and deduplication."""
        if not pcm_bytes:
            return

        now = time.time()
        if transport == "tcp":
            self._tcp_client_active = True
            self._last_tcp_time = now
        elif transport == "udp":
            # If TCP stream is active, discard duplicate UDP packets to prevent comb-filtering & stutter
            if self._tcp_client_active and (now - self._last_tcp_time < 1.5):
                return

        if not self.is_active or not self.out_stream:
            self.start()

        if transport in ("ws", "http") and self._input_sample_rate != self.sample_rate:
            pcm_bytes = self._resample_mono_int16(pcm_bytes)

        try:
            with self._accum_lock:
                self._accum_mono.extend(pcm_bytes)
                # Each mono sample is 2 bytes (16-bit). We output chunks of 512 frames (1024 bytes mono -> 2048 bytes stereo)
                CHUNK_MONO_BYTES = 1024
                while len(self._accum_mono) >= CHUNK_MONO_BYTES:
                    raw_chunk = bytes(self._accum_mono[:CHUNK_MONO_BYTES])
                    del self._accum_mono[:CHUNK_MONO_BYTES]

                    if self.channels == 2:
                        mono_arr = np.frombuffer(raw_chunk, dtype=np.int16)
                        stereo_arr = np.repeat(mono_arr, 2)
                        out_bytes = stereo_arr.tobytes()
                    else:
                        out_bytes = raw_chunk

                    # Keep queue bounded (~149ms) to absorb Wi-Fi jitter bursts without latency drift
                    while self.audio_queue.qsize() > 14:
                        try:
                            self.audio_queue.get_nowait()
                        except queue.Empty:
                            break

                    try:
                        self.audio_queue.put_nowait(out_bytes)
                    except queue.Full:
                        pass

                # If queue is starved and we have at least 480 bytes (240 samples) remaining of even length:
                if self.audio_queue.empty() and len(self._accum_mono) >= 480:
                    flush_len = len(self._accum_mono) - (len(self._accum_mono) % 2)
                    raw_chunk = bytes(self._accum_mono[:flush_len])
                    del self._accum_mono[:flush_len]

                    if self.channels == 2:
                        mono_arr = np.frombuffer(raw_chunk, dtype=np.int16)
                        stereo_arr = np.repeat(mono_arr, 2)
                        out_bytes = stereo_arr.tobytes()
                    else:
                        out_bytes = raw_chunk

                    try:
                        self.audio_queue.put_nowait(out_bytes)
                    except queue.Full:
                        pass
        except Exception:
            pass

    def start_dual_receiver(self, port: int = 8002):
        """Starts both high-speed TCP stream listener and UDP datagram listener on port 8002 with deduplication."""
        if hasattr(self, "_net_stop") and self._net_stop and not self._net_stop.is_set():
            return

        self._net_stop = threading.Event()

        # 1. High-Speed Reliable TCP Stream Server (100% reliable, zero dropped packets)
        def _tcp_worker():
            tcp_server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                tcp_server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                tcp_server.bind(("0.0.0.0", port))
                tcp_server.listen(5)
                tcp_server.settimeout(1.0)
                print(f"[MicrophoneSink] TCP Audio Engine active on 0.0.0.0:{port}", flush=True)
                while not self._net_stop.is_set():
                    try:
                        client_sock, addr = tcp_server.accept()
                        print(f"[MicrophoneSink] Phone connected via TCP from {addr[0]}:{addr[1]}", flush=True)
                        try:
                            client_sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                            client_sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 65536)
                        except Exception:
                            pass
                        if not self.is_active:
                            self.start()

                        def _handle_client(sock, client_addr):
                            pkt_count = 0
                            try:
                                while not self._net_stop.is_set():
                                    data = sock.recv(4096)
                                    if not data:
                                        break
                                    pkt_count += 1
                                    if pkt_count % 100 == 1:
                                        usable = len(data) - (len(data) % 2)
                                        arr = np.frombuffer(data[:usable], dtype=np.int16) if usable > 0 else np.array([])
                                        p = int(np.max(np.abs(arr))) if len(arr) > 0 else 0
                                        print(f"[MicrophoneSink] TCP incoming from {client_addr[0]}: {pkt_count} chunks (Live Peak: {p})", flush=True)
                                    self.push_pcm_bytes(data, transport="tcp")
                            except Exception as e:
                                print(f"[MicrophoneSink] TCP client read error: {e}", flush=True)
                            finally:
                                print(f"[MicrophoneSink] TCP client {client_addr[0]} disconnected after {pkt_count} chunks", flush=True)
                                self._tcp_client_active = False
                                try: sock.close()
                                except Exception: pass

                        th = threading.Thread(target=_handle_client, args=(client_sock, addr), daemon=True)
                        th.start()
                    except socket.timeout:
                        continue
                    except Exception:
                        pass
            except Exception as e:
                print(f"[MicrophoneSink] TCP listener bind failed on {port}: {e}", flush=True)
            finally:
                try: tcp_server.close()
                except Exception: pass

        self._tcp_thread = threading.Thread(target=_tcp_worker, name="MicrophoneSink-TCPWorker", daemon=True)
        self._tcp_thread.start()

        # 2. UDP datagram listener fallback
        def _udp_worker():
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                try:
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 65536)
                except Exception:
                    pass
                sock.bind(("0.0.0.0", port))
                sock.settimeout(1.0)
                print(f"[MicrophoneSink] UDP Audio Engine active on 0.0.0.0:{port}", flush=True)
                while not self._net_stop.is_set():
                    try:
                        data, addr = sock.recvfrom(4096)
                        if data:
                            now = time.time()
                            # Suppress UDP datagrams if TCP client is actively streaming
                            if self._tcp_client_active and (now - self._last_tcp_time < 1.5):
                                continue
                            if not self.is_active:
                                self.start()
                            self.push_pcm_bytes(data, transport="udp")
                    except socket.timeout:
                        continue
                    except Exception:
                        pass
            except Exception as e:
                print(f"[MicrophoneSink] UDP listener failed to bind to {port}: {e}", flush=True)
            finally:
                try: sock.close()
                except Exception: pass

        self._udp_thread = threading.Thread(target=_udp_worker, name="MicrophoneSink-UDPWorker", daemon=True)
        self._udp_thread.start()


# Global singletons
audio_streamer = AudioStreamer()
mic_sink = MicrophoneSink()

