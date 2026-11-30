"""Answers remote hosts' requests for captures, arriving through an SSH forward.

Listens on 127.0.0.1 only, and every request needs the secret token.
"""
import hmac
import json
import secrets
import tarfile
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import config, inbox

MANIFEST = "_manifest.json"


def token():
    """The shared secret, created on first use."""
    path = config.STATE / "token"
    if not path.exists():
        config.STATE.mkdir(parents=True, exist_ok=True)
        path.write_text(secrets.token_urlsafe(32), encoding="ascii")
    return path.read_text(encoding="ascii").strip()


def pack(inbox_dir, which, out):
    """Writes a tar.gz of the selected captures to the open file `out`."""
    ready, unfinished = inbox.select(inbox_dir, which)
    manifest = {"inbox": Path(inbox_dir).as_posix(),
                "captures": [f.name for f in ready],
                "unfinished": [f.name for f in unfinished]}
    with tarfile.open(fileobj=out, mode="w:gz", compresslevel=1) as tar:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / MANIFEST
            path.write_text(json.dumps(manifest), encoding="utf-8")
            tar.add(path, MANIFEST)
        for folder in ready:
            for item in sorted(folder.rglob("*")):
                if item.is_file() and item.name != inbox.READ_MARK:
                    tar.add(item, item.relative_to(folder.parent).as_posix())


def make_server(inbox_dir, port, secret, log):
    class Handler(BaseHTTPRequestHandler):
        timeout = 120

        def log_message(self, *_args):
            pass

        def allowed(self):
            given = self.headers.get("Authorization", "")
            if hmac.compare_digest(given.encode(), f"Bearer {secret}".encode()):
                return True
            log("refused a request with a wrong or missing token")
            self.send_error(403)
            return False

        def do_GET(self):
            url = urlsplit(self.path)
            if not self.allowed():
                return
            if url.path != "/fetch":
                return self.send_error(404)
            which = parse_qs(url.query).get("which", ["latest"])[0]
            with tempfile.TemporaryFile() as archive:
                try:
                    pack(inbox_dir, which, archive)
                except ValueError as exc:
                    return self.send_error(400, str(exc))
                size = archive.tell()
                archive.seek(0)
                self.send_response(200)
                self.send_header("Content-Type", "application/gzip")
                self.send_header("Content-Length", str(size))
                self.end_headers()
                while chunk := archive.read(1 << 16):
                    self.wfile.write(chunk)
            log(f"remote fetch: {which}")

        def do_POST(self):
            """The remote confirms what arrived, so only that is marked read."""
            if not self.allowed():
                return
            if self.path != "/ack":
                return self.send_error(404)
            try:
                length = min(int(self.headers.get("Content-Length", 0)), 100_000)
                names = set(json.loads(self.rfile.read(length)))
            except (ValueError, TypeError):
                return self.send_error(400)
            for _, folder in inbox.listing(inbox_dir):
                if folder.name in names:
                    inbox.mark_read(folder)
            self.send_response(204)
            self.end_headers()

    class Server(ThreadingHTTPServer):
        daemon_threads = True
        # On Windows, address reuse would let another program share the port.
        allow_reuse_address = False

    return Server(("127.0.0.1", port), Handler)


def start(cfg, log):
    try:
        server = make_server(cfg["inbox"], cfg["port"], token(), log)
    except OSError as exc:
        log(f"remote access is off: port {cfg['port']} is unavailable ({exc})")
        return None
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
