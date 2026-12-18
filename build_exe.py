"""
Build Script for PCDeck Windows Binaries
- Standalone portable PCDeck.exe (--onefile) for GitHub / website direct downloads
- MSIX Store payload (--onedir) in dist/msix_stage/PCDeck for zero-unpack startup in WindowsApps
Uses PyInstaller in the local .venv with full hidden-import resolution for simplejpeg, vgamepad, and WASAPI audio.
"""

import argparse
import os
import sys
import subprocess
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PYTHON_EXE = ROOT / ".venv" / "Scripts" / "python.exe"
MSIX_STAGE_DIST = ROOT / "dist" / "msix_stage"

COMMON_DATA_ARGS = [
    "--add-data", f"{ROOT / 'static'};static",
    "--add-data", f"{ROOT / 'drivers'};drivers",
    "--add-data", f"{ROOT / 'PCDeck.apk'};.",
    "--add-data", f"{ROOT / 'app_icon.ico'};.",
    "--add-data", f"{ROOT / 'PCDeck.ico'};.",
]

COMMON_HIDDEN_IMPORTS = [
    "server.gui",
    "server.main",
    "server.cert_manager",
    "cryptography",
    "server.binary_protocol",
    "server.license_manager",
    "server.screen_streamer",
    "server.wifi_manager",
    "server.wifi_latency_manager",
    "server.gamepad_manager",
    "server.audio_streamer",
    "server.camera_streamer",
    "cv2",
    "simplejpeg",
    "numpy",
    "vgamepad",
    "pystray",
    "sounddevice",
    "pyaudiowpatch",
    "pyvirtualcam",
    "qrcode",
    "tkinter",
    "uvicorn.loops",
    "uvicorn.loops.auto",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan.on",
    "pynput",
    "mss",
    "PIL",
]

COLLECT_ALL_MODULES = ["vgamepad", "pystray"]


def _build_pyinstaller_cmd(mode: str, dist_path: Path, work_path: Path) -> list[str]:
    """Construct shared PyInstaller command for either --onefile or --onedir."""
    mode_flag = "--onefile" if mode == "onefile" else "--onedir"
    cmd = [
        str(PYTHON_EXE), "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        "--noupx",
        mode_flag,
        "--windowed",
        "--name", "PCDeck",
        "--icon", str(ROOT / "app_icon.ico"),
        "--version-file", str(ROOT / "version_info.txt"),
        "--distpath", str(dist_path),
        "--workpath", str(work_path),
        "--specpath", str(work_path),
        *COMMON_DATA_ARGS,
        "--exclude-module", "PIL._avif",
    ]
    for mod in COMMON_HIDDEN_IMPORTS:
        cmd.extend(["--hidden-import", mod])
    for mod in COLLECT_ALL_MODULES:
        cmd.extend(["--collect-all", mod])
    cmd.append(str(ROOT / "server" / "gui.py"))
    return cmd


def _copy_with_lock_fallback(src: Path, target: Path) -> None:
    """Copy built binary to target, renaming a running binary to .old if locked."""
    try:
        shutil.copy2(src, target)
        print(f"\n[OK] SUCCESS: Copied {src.name} to {target.relative_to(ROOT)} ({target.stat().st_size / (1024*1024):.1f} MB)")
    except (PermissionError, OSError):
        backup = target.with_name(f"{target.name}.old")
        try:
            if backup.exists():
                try:
                    backup.unlink()
                except Exception:
                    pass
            target.rename(backup)
            shutil.copy2(src, target)
            print(f"\n[OK] SUCCESS: Replaced running {target.relative_to(ROOT)} (old binary moved to {backup.name})")
        except Exception as e:
            print(f"[-] Could not overwrite {target.name}: {e}. Output remains at {src.relative_to(ROOT)}")


def _run_build(mode: str, dist_path: Path, work_path: Path) -> None:
    print(f"\n[+] Running PyInstaller --{mode} build...")
    (ROOT / "build").mkdir(parents=True, exist_ok=True)
    res = subprocess.run(_build_pyinstaller_cmd(mode, dist_path, work_path), cwd=str(ROOT))
    if res.returncode != 0:
        print(f"[-] PyInstaller --{mode} build failed.")
        sys.exit(res.returncode)


def build(target: str = "all"):
    print("=======================================================")
    print("       [+] BUILDING PCDECK WINDOWS BINARIES            ")
    print("=======================================================")

    # Remove nested APK inside static/ to prevent double-bundling inside executable/internal dirs
    static_apk = ROOT / "static" / "PCDeck.apk"
    if static_apk.exists():
        try:
            static_apk.unlink()
            print("    [+] Purged duplicate static/PCDeck.apk before packaging")
        except Exception:
            pass

    try:
        if target in ("all", "onefile"):
            _run_build("onefile", ROOT / "dist", ROOT / "build" / "onefile")
            dist_exe = ROOT / "dist" / "PCDeck.exe"
            if dist_exe.exists():
                for copy_target in (ROOT / "PCDeck.exe", ROOT / "website" / "PCDeck.exe"):
                    if copy_target.parent.exists():
                        _copy_with_lock_fallback(dist_exe, copy_target)

        if target in ("all", "onedir"):
            onedir_out = MSIX_STAGE_DIST / "PCDeck"
            if onedir_out.exists():
                shutil.rmtree(onedir_out)
            _run_build("onedir", MSIX_STAGE_DIST, ROOT / "build" / "onedir")
            if not (onedir_out / "PCDeck.exe").exists() or not (onedir_out / "_internal").is_dir():
                print(f"[-] Expected --onedir payload missing in {onedir_out}")
                sys.exit(1)
            print(f"\n[OK] SUCCESS: MSIX --onedir payload staged at {onedir_out.relative_to(ROOT)}")
    finally:
        # Restore static/PCDeck.apk for local server development
        if (ROOT / "PCDeck.apk").exists() and not static_apk.exists():
            try:
                shutil.copy2(ROOT / "PCDeck.apk", static_apk)
            except Exception:
                pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build PCDeck Windows portable (--onefile) and MSIX (--onedir) binaries")
    parser.add_argument(
        "--target",
        choices=["all", "onefile", "onedir"],
        default="all",
        help="Which target(s) to build (default: all)",
    )
    args = parser.parse_args()
    build(target=args.target)
