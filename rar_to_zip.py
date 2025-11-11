#!/usr/bin/env python3
"""
rar_to_zip.py

Converts a .rar archive to a .zip archive in a streaming-safe way (uses disk streaming,
Zip64 support). This script extracts the RAR to a temporary directory using an external
tool (7z or unrar) and then writes a ZIP using Python's zipfile with ZIP64 enabled,
copying files in chunks to avoid high memory usage.

Requirements:
 - Python 3.8+
 - Either `7z` (7-Zip) or `unrar` available on PATH (7z is preferred).
 - Sufficient disk space for extracted contents (temporary).
 - On Windows, install 7-Zip and add to PATH; on Linux install p7zip-full or unrar.

Usage:
    python rar_to_zip.py input.rar output.zip
    python rar_to_zip.py /path/to/archive.rar /path/to/out.zip --keep-temp
    python rar_to_zip.py archive.part1.rar out.zip   # multi-volume handled by 7z/unrar if supported

Notes:
 - The script enables ZIP64 so it supports very large zip files (>4GB).
 - The script streams file reads/writes in chunks to avoid loading files into memory.
 - If extraction tool fails on password-protected archives, you'll be prompted to
   use the extraction tool manually or supply a password (this script doesn't prompt password input to 3rd-party tools).
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED, ZIP64_LIMIT

CHUNK_SIZE = 64 * 1024  # 64 KiB


def find_extractor():
    """Return '7z' or 'unrar' if found, prefer 7z."""
    for exe in ("7z", "7za", "7zr", "unrar"):
        if shutil.which(exe):
            return exe
    return None


def extract_rar(exe, rar_path, out_dir):
    """
    Extract rar to out_dir using found extractor.
    Uses:
      - 7z x archive.rar -o<out_dir> -y
      - unrar x archive.rar <out_dir> -y
    Returns True on success.
    """
    rar_path = str(rar_path)
    out_dir = str(out_dir)
    if exe.startswith("7z") or exe.startswith("7za") or exe.startswith("7zr"):
        cmd = [exe, "x", rar_path, f"-o{out_dir}", "-y"]
    else:
        # assume unrar
        cmd = [exe, "x", rar_path, out_dir, "-y"]
    print("Running:", " ".join(cmd))
    try:
        proc = subprocess.run(cmd, check=False)
        return proc.returncode == 0
    except Exception as e:
        print("Error running extractor:", e)
        return False


def write_zip_from_dir(dir_path: Path, zip_path: Path):
    """
    Walk dir_path and write files into zip_path using streaming copy.
    ZIP64 is enabled automatically by specifying allowZip64=True, and Python's zipfile
    will use it for large files.
    """
    # Ensure parent exists
    zip_path.parent.mkdir(parents=True, exist_ok=True)

    # Use compression; allowZip64 True to support >4GB
    with ZipFile(zip_path, "w", compression=ZIP_DEFLATED, allowZip64=True) as zf:
        for root, dirs, files in os.walk(dir_path):
            for fname in files:
                full = Path(root) / fname
                # compute archive name (relative path inside zip)
                arcname = str(full.relative_to(dir_path))
                # Use writestr with streaming: open file and write in chunks via zipfile.ZipInfo + write? Simpler:
                # zipfile.write will read file in chunks internally (on CPython) but to be robust we use open + writestr in chunks
                # However writestr requires entire bytes; so instead use zf.write (which streams from file).
                # zf.write uses os.open/read/write and doesn't load whole file into memory.
                zf.write(full, arcname)
                print(f"Added: {arcname}")
    print("ZIP file written to:", zip_path)


def main():
    parser = argparse.ArgumentParser(description="Convert .rar to .zip (streaming-friendly, Zip64 enabled).")
    parser.add_argument("input_rar", type=Path, help="Input .rar file")
    parser.add_argument("output_zip", type=Path, help="Output .zip file to create")
    parser.add_argument("--keep-temp", action="store_true", help="Keep temporary extracted files (for debugging)")
    args = parser.parse_args()

    rar = args.input_rar
    out_zip = args.output_zip

    if not rar.exists():
        print("Input file not found:", rar)
        sys.exit(2)

    extractor = find_extractor()
    if not extractor:
        print("Error: No extraction tool found. Please install '7z' (7-Zip) or 'unrar' and ensure it's on your PATH.")
        print("On Ubuntu/Debian: sudo apt install p7zip-full   or  sudo apt install unrar")
        print("On Windows: install 7-Zip from https://www.7-zip.org and add to PATH.")
        sys.exit(3)

    tmpdir = Path(tempfile.mkdtemp(prefix="rar2zip_"))
    print("Extracting to temporary folder:", tmpdir)
    try:
        ok = extract_rar(extractor, rar, tmpdir)
        if not ok:
            print("Extraction failed. The external tool returned an error.")
            print("If archive is password-protected, try extracting manually (7z/x or unrar) and then run this script on the extracted folder.")
            sys.exit(4)

        # Create the ZIP by streaming the files
        write_zip_from_dir(tmpdir, out_zip)
        print("Conversion complete.")
    finally:
        if args.keep_temp:
            print("Temporary folder kept at:", tmpdir)
        else:
            try:
                shutil.rmtree(tmpdir)
            except Exception as e:
                print("Warning: failed to remove temporary folder:", e)


if __name__ == "__main__":
    main()
