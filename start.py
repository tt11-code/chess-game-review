"""Install or build whatever is missing, then serve the app and open the browser."""
import hashlib
import io
import shutil
import socket
import subprocess
import sys
import tarfile
import threading
import urllib.request
import webbrowser
import zipfile
from pathlib import Path

from review.engine import ENGINE_PATH

WEB = Path(__file__).parent / "web"
HOST, PORT = "127.0.0.1", 8765
STOCKFISH_URL = "https://github.com/official-stockfish/Stockfish/releases/download/sf_19/"
STOCKFISH = {  # sys.platform -> (file, SHA-256)
    "win32": ("stockfish-windows-x86-64-universal.zip",
              "3c8bf1f9ea66a09350a40df4f632288285ac206d99f33ab5842c408fc30b48a7"),
    "darwin": ("stockfish-macos-universal.tar.gz",
               "a1f0e3bcc5a6927a11fe6fc8e54a779754645f3c2bae2cf13420fd1957adaa77"),
    "linux": ("stockfish-linux-x86-64-universal.tar.gz",
              "9defc0d4e55d49c65a6d042f3e571a39fcea499ade6dbe741b53b8c65e03611f"),
}


def install_stockfish():
    if ENGINE_PATH.exists():
        return
    print("Downloading Stockfish 19 (78 MB)...")
    name, sha256 = STOCKFISH[sys.platform]
    with urllib.request.urlopen(STOCKFISH_URL + name, timeout=60) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != sha256:
        sys.exit("The Stockfish download did not match its expected checksum. Please try again.")
    if name.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            files = {i.filename: archive.read(i) for i in archive.infolist()}
    else:
        with tarfile.open(fileobj=io.BytesIO(data)) as archive:
            files = {i.name: archive.extractfile(i).read() for i in archive if i.isfile()}
    ENGINE_PATH.parent.mkdir(exist_ok=True)
    partial = ENGINE_PATH.with_suffix(".part")
    partial.write_bytes(max(files.values(), key=len))  # the engine is by far the largest file
    partial.chmod(0o755)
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
