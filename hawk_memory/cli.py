#!/usr/bin/env python3
"""
hawk-memory CLI
pip install hawk-memory-pip
hawk-memory start
"""
import argparse
import os
import sys
import subprocess
import platform
import requests
import tarfile
import zipfile
import shutil

HAWK_HOME = os.path.expanduser("~/.hawk")
BINARY_NAME = "hawk-memory"
REPO_OWNER = "relunctance"
REPO_NAME = "hawk-memory"
API_URL = f"https://api.github.com/repos/{REPO_OWNER}/{REPO_NAME}/releases/latest"


def get_system_info():
    system = platform.system().lower()
    machine = platform.machine().lower()
    if system == "linux":
        return "linux", "amd64" if machine in ["x86_64", "amd64"] else "arm64"
    elif system == "darwin":
        return "darwin", "amd64" if machine in ["x86_64"] else "arm64"
    elif system == "windows":
        return "windows", "amd64" if machine in ["AMD64", "x86_64"] else "arm64"
    return None, None


def get_binary_url(version: str, system: str, arch: str) -> str:
    ext = ".tar.gz" if system != "windows" else ".zip"
    return (
        f"https://github.com/{REPO_OWNER}/{REPO_NAME}/releases/download/{version}/"
        f"{BINARY_NAME}-{system}-{arch}{ext}"
    )


def download_binary():
    """Download the latest Go binary from GitHub releases."""
    system, arch = get_system_info()
    if not system:
        print(f"Unsupported system: {platform.system()}", file=sys.stderr)
        sys.exit(1)

    os.makedirs(HAWK_HOME, exist_ok=True)

    print(f"Fetching latest release from {REPO_OWNER}/{REPO_NAME}...")
    try:
        resp = requests.get(API_URL, timeout=30)
        resp.raise_for_status()
        release = resp.json()
        version = release["tag_name"]
    except Exception as e:
        print(f"Failed to fetch release info: {e}", file=sys.stderr)
        print(f"Please download manually from: https://github.com/{REPO_OWNER}/{REPO_NAME}/releases", file=sys.stderr)
        sys.exit(1)

    binary_url = get_binary_url(version, system, arch)
    binary_path = os.path.join(HAWK_HOME, f"{BINARY_NAME}-{version}")
    binary_exe = os.path.join(HAWK_HOME, BINARY_NAME)

    if os.path.exists(binary_exe):
        current_version = os.environ.get("HAWK_VERSION", "")
        if current_version == version:
            print(f"Binary already installed: {binary_exe}")
            return binary_exe

    print(f"Downloading {binary_url}...")
    try:
        resp = requests.get(binary_url, timeout=300, stream=True)
        resp.raise_for_status()
        temp_path = binary_path + ".tmp"
        with open(temp_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=8192):
                f.write(chunk)
    except Exception as e:
        print(f"Failed to download binary: {e}", file=sys.stderr)
        sys.exit(1)

    ext = ".zip" if system == "windows" else ".tar.gz"
    try:
        if system == "windows":
            with zipfile.ZipFile(temp_path, "r") as z:
                z.extractall(HAWK_HOME)
        else:
            with tarfile.open(temp_path, "r:gz") as t:
                t.extractall(HAWK_HOME)
        os.remove(temp_path)
        os.chmod(binary_exe, 0o755)
    except Exception as e:
        print(f"Failed to extract binary: {e}", file=sys.stderr)
        os.remove(temp_path)
        sys.exit(1)

    print(f"Installed: {binary_exe}")
    return binary_exe


def main():
    parser = argparse.ArgumentParser(prog="hawk-memory", description="hawk-memory CLI")
    subparsers = parser.add_subparsers(dest="command", help="Commands")

    start_parser = subparsers.add_parser("start", help="Start hawk-memory Go service")
    start_parser.add_argument("--port", type=int, default=18360, help="Port to listen on")

    server_parser = subparsers.add_parser("server", help="Start Python Unix Socket server (hawk-memory-pip)")
    server_parser.add_argument("--socket", default=None, help="Unix socket path")

    args = parser.parse_args()

    if args.command == "start":
        binary = download_binary()
        port = args.port
        print(f"Starting hawk-memory on port {port}...")
        os.environ["HAWK_PORT"] = str(port)
        os.execv(binary, [binary, "serve", "--port", str(port)])
    elif args.command == "server":
        from hawk_memory.unix_socket import serve
        import logging
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s %(levelname)s: %(message)s",
        )
        serve(socket_path=args.socket or os.path.expanduser("~/.hawk/hawk-memory.sock"))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
