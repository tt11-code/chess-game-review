"""The server inside the desktop app. Prints its address, and stops when the app that started it goes away."""
import os
import socket
import sys
import threading

from werkzeug.serving import make_server

from review.app import app

PORT = 8766  # always the same if possible, because the page's own settings belong to its address


def stop_with_the_app():
    sys.stdin.read()
    os._exit(0)


def free_port():
    with socket.socket() as probe:
        if sys.platform != "win32":  # there, a port stays reserved for a minute after the last run
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind(("127.0.0.1", PORT))
            return PORT
        except OSError:
            return 0


threading.Thread(target=stop_with_the_app, daemon=True).start()
server = make_server("127.0.0.1", free_port(), app, threaded=True)
print(f"http://127.0.0.1:{server.port}", flush=True)
server.serve_forever()
