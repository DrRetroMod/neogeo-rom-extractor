"""A throwaway signed release on localhost, used only by the update tests."""
import base64
import hashlib
import json
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from cryptography.hazmat.primitives import serialization as ser
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class Server(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        pass  # The updater hangs up on purpose when a download is too large.


class FakeRelease:
    def __init__(self, folder, platform):
        self.folder = Path(folder)
        self.platform = platform
        self.private = Ed25519PrivateKey.generate()
        self.key = base64.b64encode(self.private.public_key().public_bytes(
            ser.Encoding.Raw, ser.PublicFormat.Raw)).decode()
        self.server = Server(("127.0.0.1", 0), partial(Handler, directory=str(folder)))
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def publish(self, version, data, private=None, **changes):
        """Serve data as the download. changes replace signed fields for this platform."""
        where = self.folder / f"download/v{version}/App.bin"
        where.parent.mkdir(parents=True, exist_ok=True)
        where.write_bytes(data)
        item = dict(name="App.bin", size=len(data), sha256=hashlib.sha256(data).hexdigest()) | changes
        payload = json.dumps({"app": "neogeo-rom-extractor", "version": version, "files": {self.platform: item}})
        signature = base64.b64encode((private or self.private).sign(payload.encode())).decode()
        self.manifest(json.dumps({"payload": payload, "signature": signature}))
        return where

    def manifest(self, text):
        path = self.folder / "latest/download/update.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def close(self):
        self.server.shutdown()
        self.server.server_close()
