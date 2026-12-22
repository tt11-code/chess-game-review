"""Install or build whatever is missing, then serve the app and open the browser."""
import hashlib
import io
import shutil
import socket
import subprocess
import sys
import threading
import urllib.request
import webbrowser
import zipfile
from pathlib import Path

from review.engine import ENGINE_PATH

WEB = Path(__file__).parent / "web"
HOST, PORT = "127.0.0.1", 8765
STOCKFISH_URL = ("https://github.com/official-stockfish/Stockfish/releases/download/sf_19/"
                 "stockfish-windows-x86-64-universal.zip")
STOCKFISH_SHA256 = "3c8bf1f9ea66a09350a40df4f632288285ac206d99f33ab5842c408fc30b48a7"


def install_stockfish():
    if ENGINE_PATH.exists():
        return
    print("Downloading Stockfish 19 (78 MB)...")
    with urllib.request.urlopen(STOCKFISH_URL, timeout=60) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != STOCKFISH_SHA256:
        sys.exit("The Stockfish download did not match its expected checksum. Please try again.")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        exe = next(name for name in archive.namelist() if name.endswith(".exe"))
        ENGINE_PATH.parent.mkdir(exist_ok=True)
        partial = ENGINE_PATH.with_suffix(".part")
        partial.write_bytes(archive.read(exe))
        partial.replace(ENGINE_PATH)


def build_web():
    built = WEB / "dist" / "index.html"
    sources = [*WEB.glob("*.*"), *(WEB / "src").rglob("*.*")]
    if built.exists() and built.stat().st_mtime >= max(f.stat().st_mtime for f in sources):
        return
    npm = shutil.which("npm")
    if not npm:
        sys.exit("Node.js is needed to build the page. Install it from https://nodejs.org")
    print("Building the page...")
    subprocess.run([npm, "ci"], cwd=WEB, check=True)
    subprocess.run([npm, "run", "build"], cwd=WEB, check=True)


def main():
    url = f"http://{HOST}:{PORT}"
    with socket.socket() as probe:
        probe.settimeout(1)
        if probe.connect_ex((HOST, PORT)) == 0:
            print("Game Review is already running.")
            webbrowser.open(url)
            return
    install_stockfish()
    build_web()
    from review.app import app
    if "--no-browser" not in sys.argv:
        threading.Timer(1, webbrowser.open, [url]).start()
    print(f"Game Review is running at {url}. Close this window to stop it.")
    app.run(HOST, PORT, threaded=True)


if __name__ == "__main__":
    main()
