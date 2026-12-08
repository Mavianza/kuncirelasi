"""Jalankan antarmuka KunciRelasi di browser melalui server loopback."""

import argparse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import sqlite3
import sys
import threading
import webbrowser

from kunci.analysis import Analyzer
from kunci.model import InputError, parse_name, parse_schema, parse_seed
from kunci.storage import Archive, ArchiveConflict


WEB_ROOT = Path(__file__).resolve().with_name("web")
DEFAULT_DATABASE = Path.home() / ".kuncirelasi" / "arsip.sqlite3"
MAX_BODY_BYTES = 96 * 1024
ARCHIVE_ITEM = re.compile(r"/api/arsip/([1-9][0-9]{0,17})")
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}
CONTENT_POLICY = (
    "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
    "form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
)


class RequestError(ValueError):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


class AppServer(ThreadingHTTPServer):
    def __init__(self, port, archive):
        self.archive = archive
        self.assets = {
            path: (mime, (WEB_ROOT / name).read_bytes()) for path, (name, mime) in STATIC.items()
        }
        super().__init__(("127.0.0.1", port), AppHandler)

    @property
    def authority(self):
        return f"127.0.0.1:{self.server_port}"

    @property
    def url(self):
        return f"http://{self.authority}"


class AppHandler(BaseHTTPRequestHandler):
    server: AppServer

    def setup(self):
        self.request.settimeout(8)
        super().setup()

    def log_message(self, format, *args):
        # Hindari mencetak setiap akses rutin ke localhost.
        return

    def _send(self, status, mime, content):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", CONTENT_POLICY)
        self.end_headers()
        self.wfile.write(content)

    def _json(self, status, value):
        content = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self._send(status, "application/json; charset=utf-8", content)

    def _body(self):
        if self.headers.get_content_type() != "application/json" or self.headers.get("Transfer-Encoding"):
            raise RequestError(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "Kirim objek JSON dengan panjang yang diketahui.")
        raw_length = self.headers.get("Content-Length", "")
        if not re.fullmatch(r"[0-9]{1,8}", raw_length):
            raise RequestError(HTTPStatus.BAD_REQUEST, "Panjang permintaan tidak valid.")
        count = int(raw_length)
        if not 1 <= count <= MAX_BODY_BYTES:
            raise RequestError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "Permintaan kosong atau terlalu besar.")
        data = self.rfile.read(count)
        try:
            body = json.loads(data.decode("utf-8"))
        except (UnicodeError, ValueError, RecursionError) as exc:
            raise RequestError(HTTPStatus.BAD_REQUEST, "Permintaan harus berisi objek JSON yang valid.") from exc
        if len(data) != count or not isinstance(body, dict):
            raise RequestError(HTTPStatus.BAD_REQUEST, "Permintaan harus berisi objek JSON yang lengkap.")
        return body

    def _dispatch(self, action):
        path = self.path.split("?", 1)[0]
        try:
            if self.headers.get_all("Host") != [self.server.authority]:
                raise RequestError(HTTPStatus.BAD_REQUEST, f"Buka aplikasi melalui {self.server.url}.")
            if self.command != "GET" and self.headers.get("Origin") not in (None, self.server.url):
                raise RequestError(HTTPStatus.FORBIDDEN, "Permintaan berasal dari halaman lain.")
            action(path)
        except RequestError as exc:
            self._json(exc.status, {"error": str(exc)})
        except InputError as exc:
            self._json(HTTPStatus.UNPROCESSABLE_ENTITY, {"error": str(exc), "field": exc.field})
        except ArchiveConflict as exc:
            self._json(HTTPStatus.CONFLICT, {"error": str(exc), "field": "name"})
        except sqlite3.Error:
            self._json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": "Arsip belum dapat diakses. Coba lagi beberapa saat."})

    @staticmethod
    def _missing():
        raise RequestError(HTTPStatus.NOT_FOUND, "Halaman atau salinan skema tidak ditemukan.")

    def _get(self, path):
        if path in self.server.assets:
            mime, data = self.server.assets[path]
            self._send(HTTPStatus.OK, mime, data)
        elif path == "/api/arsip":
            self._json(HTTPStatus.OK, {"items": self.server.archive.list()})
        elif match := ARCHIVE_ITEM.fullmatch(path):
            item = self.server.archive.get(int(match[1]))
            if item is None:
                self._missing()
            self._json(HTTPStatus.OK, item)
        else:
            self._missing()

    def _post(self, path):
        if path not in ("/api/analisis", "/api/penutupan", "/api/arsip"):
            self._missing()
        body = self._body()
        schema = parse_schema(body.get("attributes"), body.get("dependencies"))
        if path == "/api/arsip":
            name = parse_name(body.get("name"))
            key = self.server.archive.save(name, schema)
            self._json(HTTPStatus.CREATED, {"id": key, "name": name})
        elif path == "/api/penutupan":
            seed = parse_seed(body.get("seed"), schema)
            self._json(HTTPStatus.OK, Analyzer(schema).trace(seed))
        else:
            self._json(HTTPStatus.OK, Analyzer(schema).analyze())

    def _delete(self, path):
        match = ARCHIVE_ITEM.fullmatch(path)
        if match is None or not self.server.archive.remove(int(match[1])):
            self._missing()
        self._json(HTTPStatus.OK, {"deleted": True})

    def do_GET(self):
        self._dispatch(self._get)

    def do_POST(self):
        self._dispatch(self._post)

    def do_DELETE(self):
        self._dispatch(self._delete)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    parser.add_argument("--no-open", action="store_true", help="Cetak alamat tanpa membuka browser otomatis.")
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("Port harus 0–65535. Gunakan 0 untuk memilih port bebas.")
    try:
        archive = Archive(args.database.expanduser().resolve())
        server = AppServer(args.port, archive)
    except (OSError, sqlite3.Error) as exc:
        print(f"KunciRelasi tidak dapat dimulai: {exc}", file=sys.stderr)
        return 1
    with server:
        print(f"KunciRelasi aktif di {server.url}", flush=True)
        if not args.no_open:
            opener = threading.Thread(target=webbrowser.open, args=(server.url,), daemon=True)
            opener.start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nKunciRelasi ditutup.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
