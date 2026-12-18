#!/usr/bin/env python3
"""
PCDeck MSIX Builder for Microsoft Store
Automates packaging dist/msix_layout into dist/PCDeck.msix using makeappx.exe
Supports setting Partner Center Package Identity parameters.
"""

import sys
import os
import shutil
import hashlib
import argparse
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
DIST_DIR = ROOT_DIR / "dist"
ONEDIR_STAGE_DIR = DIST_DIR / "msix_stage" / "PCDeck"
LAYOUT_DIR = DIST_DIR / "msix_layout"
MANIFEST_PATH = LAYOUT_DIR / "AppxManifest.xml"
OUTPUT_MSIX = DIST_DIR / "PCDeck.msix"

SDK_MAKEAPPX = ROOT_DIR / "build_tools" / "msix_sdk" / "makeappx.exe"
PRESERVED_LAYOUT_ENTRIES = {"Assets", "AppxManifest.xml"}

def compute_sha256(filepath: Path) -> str:
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest().upper()

def sync_onedir_payload():
    """Sync PyInstaller --onedir payload (PCDeck.exe + _internal/) into dist/msix_layout."""
    src_exe = ONEDIR_STAGE_DIR / "PCDeck.exe"
    src_internal = ONEDIR_STAGE_DIR / "_internal"
    if not src_exe.exists() or not src_internal.is_dir():
        print(f"[ERROR] --onedir MSIX payload not found at {ONEDIR_STAGE_DIR}")
        print("        Run 'python build_exe.py --target onedir' first.")
        sys.exit(1)

    LAYOUT_DIR.mkdir(parents=True, exist_ok=True)
    # Remove previous payload files (old --onefile exe, stale _internal, stale [Content_Types].xml)
    for entry in list(LAYOUT_DIR.iterdir()):
        if entry.name in PRESERVED_LAYOUT_ENTRIES:
            continue
        if entry.is_dir():
            shutil.rmtree(entry)
        else:
            entry.unlink()

    dst_exe = LAYOUT_DIR / "PCDeck.exe"
    dst_internal = LAYOUT_DIR / "_internal"
    print(f"[*] Syncing --onedir payload from {ONEDIR_STAGE_DIR} -> {LAYOUT_DIR}...")
    shutil.copy2(src_exe, dst_exe)
    shutil.copytree(src_internal, dst_internal)

    internal_files = [p for p in dst_internal.rglob("*") if p.is_file()]
    total_bytes = dst_exe.stat().st_size + sum(p.stat().st_size for p in internal_files)
    print(
        f"[+] Payload verified: {dst_exe.name} ({dst_exe.stat().st_size:,} bytes) + "
        f"_internal/ ({len(internal_files)} files, {total_bytes / (1024 * 1024):.2f} MB total)"
    )

def update_manifest(identity_name: str = None, publisher: str = None, publisher_display: str = None, version: str = None):
    if not MANIFEST_PATH.exists():
        print(f"[ERROR] AppxManifest.xml not found at {MANIFEST_PATH}")
        sys.exit(1)

    # Register XML namespaces to avoid ns0 prefixes
    namespaces = {
        "": "http://schemas.microsoft.com/appx/manifest/foundation/windows10",
        "uap": "http://schemas.microsoft.com/appx/manifest/uap/windows10",
        "rescap": "http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities"
    }
    for prefix, uri in namespaces.items():
        ET.register_namespace(prefix, uri)

    tree = ET.parse(MANIFEST_PATH)
    root = tree.getroot()

    ns = {"appx": "http://schemas.microsoft.com/appx/manifest/foundation/windows10"}
    identity = root.find("appx:Identity", ns)
    properties = root.find("appx:Properties", ns)

    modified = False
    if identity is not None:
        if identity_name and identity.get("Name") != identity_name:
            print(f"[*] Updating Identity Name: {identity.get('Name')} -> {identity_name}")
            identity.set("Name", identity_name)
            modified = True
        if publisher and identity.get("Publisher") != publisher:
            print(f"[*] Updating Identity Publisher: {identity.get('Publisher')} -> {publisher}")
            identity.set("Publisher", publisher)
            modified = True
        if version and identity.get("Version") != version:
            print(f"[*] Updating Identity Version: {identity.get('Version')} -> {version}")
            identity.set("Version", version)
            modified = True

    if properties is not None and publisher_display:
        pub_disp = properties.find("appx:PublisherDisplayName", ns)
        if pub_disp is not None and pub_disp.text != publisher_display:
            print(f"[*] Updating PublisherDisplayName: {pub_disp.text} -> {publisher_display}")
            pub_disp.text = publisher_display
            modified = True

    if modified:
        tree.write(MANIFEST_PATH, encoding="utf-8", xml_declaration=True)
        print("[+] AppxManifest.xml updated successfully.")
    else:
        print("[+] AppxManifest.xml is up to date.")

def run_makeappx():
    if not SDK_MAKEAPPX.exists():
        print(f"[ERROR] makeappx.exe not found at {SDK_MAKEAPPX}")
        sys.exit(1)

    print(f"[*] Packaging MSIX from {LAYOUT_DIR} -> {OUTPUT_MSIX}...")
    cmd = [
        str(SDK_MAKEAPPX),
        "pack",
        "/d", str(LAYOUT_DIR),
        "/p", str(OUTPUT_MSIX),
        "/o"
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        print(f"[ERROR] makeappx failed (code {res.returncode}):")
        print(res.stdout)
        print(res.stderr)
        sys.exit(res.returncode)
    
    size_mb = OUTPUT_MSIX.stat().st_size / (1024 * 1024)
    sha256 = compute_sha256(OUTPUT_MSIX)
    
    # Create guaranteed unsigned copy for Microsoft Partner Center submission
    store_msix = DIST_DIR / "PCDeck_Store_Upload.msix"
    shutil.copy2(OUTPUT_MSIX, store_msix)

    print(f"\n==================================================")
    print(f" SUCCESS: MSIX Package Generated")
    print(f" Local Test MSIX:     {OUTPUT_MSIX} ({size_mb:.2f} MB)")
    print(f" Store Upload (Unsigned): {store_msix} ({store_msix.stat().st_size / (1024 * 1024):.2f} MB)")
    print(f" SHA256:              {sha256}")
    print(f"==================================================\n")

SDK_SIGNTOOL = ROOT_DIR / "build_tools" / "msix_sdk" / "signtool.exe"
PFX_PATH = ROOT_DIR / "build_tools" / "PCDeckTest.pfx"
PFX_PASS = "PCDeck123"

def sign_msix():
    if not SDK_SIGNTOOL.exists() or not PFX_PATH.exists():
        print(f"[*] Skipping signing (signtool or PFX not present). Store will sign automatically upon upload.")
        return
    print(f"[*] Signing {OUTPUT_MSIX} with local test certificate for immediate local install/testing...")
    cmd = [
        str(SDK_SIGNTOOL),
        "sign",
        "/fd", "SHA256",
        "/a",
        "/f", str(PFX_PATH),
        "/p", PFX_PASS,
        str(OUTPUT_MSIX)
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode == 0:
        print("[+] Package successfully signed! Can be double-clicked and installed locally.")
    else:
        print(f"[!] Warning: Signing failed (code {res.returncode}): {res.stderr.strip()}")

def main():
    parser = argparse.ArgumentParser(description="Build PCDeck.msix package for Microsoft Store")
    parser.add_argument("--identity-name", default="GresonParichha.PCDeck", help="Package Identity Name from Partner Center")
    parser.add_argument("--publisher", default="CN=EE1A7F1B-8959-4B69-B895-5E5FF21E385E", help="Publisher string from Partner Center")
    parser.add_argument("--publisher-display-name", default="Greson Parichha", help="Publisher Display Name (default: Greson Parichha)")
    parser.add_argument("--version", default=None, help="Optional App version string override (e.g. 2.8.2.0)")
    parser.add_argument("--unsigned", action="store_true", help="Do not sign PCDeck.msix (keep unsigned for Partner Center)")
    args = parser.parse_args()

    sync_onedir_payload()
    update_manifest(
        identity_name=args.identity_name,
        publisher=args.publisher,
        publisher_display=args.publisher_display_name,
        version=args.version
    )
    run_makeappx()
    if not args.unsigned:
        sign_msix()
    else:
        print("[*] Skipped local signing (--unsigned). Package is purely unsigned for Microsoft Store ingestion.")

if __name__ == "__main__":
    main()

