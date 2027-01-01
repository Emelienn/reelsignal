"""Loopback-only browser Studio. Uploads and report responses remain in memory.

No file/archive writes, arbitrary paths, external API calls, account connections,
or persistent browser session storage. Designed as a local single-user app,
not a hosted/multi-user service.
"""
from __future__ import annotations

import base64
import csv
import hashlib
import json
import math
import secrets
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from pathlib import PurePath

from . import __version__
from .analysis import analyze
from .data import DIMENSIONS, FIELDS, load_documents, unique_json_object, MAX_INT
from .demo import demo_rows
from .longitudinal import parse_checkpoints
from .report import JS, csv_rows
from .cli import render_outputs

MAX_REQUEST_BYTES = 12 * 1024 * 1024
MAX_UPLOAD_BYTES = 4 * 1024 * 1024
MAX_FILES = 16
MAX_ROWS = 5_000
MAX_POSTS = 1_000
MAX_RESPONSE_BYTES = 32 * 1024 * 1024
STATIC = {"studio.js": "text/javascript; charset=utf-8", "studio.css": "text/css; charset=utf-8"}

OPTIONS = {"age_hours", "tolerance_hours", "window_hours", "forecast_hours", "min_reach",
           "min_views", "segment_by", "timeline_hours", "delimiter", "decimal_comma", "skip_invalid"}


def numeric(opts: dict, key: str, default, *, integer: bool = False, nullable: bool = False,
            positive: bool = False):
    value = opts.get(key, default)
    if nullable and value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{key}: expected a number")
    if integer:
        if not isinstance(value, int) or not 0 <= value <= MAX_INT:
            raise ValueError(f"{key}: expected a nonnegative integer")
    else:
        if not 0 <= value <= 100_000 or not math.isfinite(value) or (positive and value <= 0):
            raise ValueError(f"{key}: expected {'positive' if positive else 'nonnegative'} hours <= 100000")
    return value


def boolean(opts: dict, key: str, default: bool = False) -> bool:
    value = opts.get(key, default)
    if type(value) is not bool:
        raise ValueError(f"{key}: expected true or false")
    return value


def build_report(payload: dict) -> dict:
    if not isinstance(payload, dict) or set(payload) - {"files", "options", "mapping", "demo"}:
        raise ValueError("expected files, options, optional mapping and demo")
    demo = boolean(payload, "demo")
    opts = payload.get("options", {})
    if not isinstance(opts, dict) or set(opts) - OPTIONS:
        raise ValueError("unknown or invalid report options")
    age = numeric(opts, "age_hours", 24, nullable=True)
    tolerance = numeric(opts, "tolerance_hours", 2)
    window = numeric(opts, "window_hours", 24, positive=True)
    horizon = numeric(opts, "forecast_hours", 24)
    min_reach = numeric(opts, "min_reach", 0, integer=True)
    min_views = numeric(opts, "min_views", 0, integer=True)
    dimensions = opts.get("segment_by", list(DIMENSIONS))
    if not isinstance(dimensions, list) or not all(isinstance(d, str) and d in DIMENSIONS for d in dimensions) or len(set(dimensions)) != len(dimensions):
        raise ValueError("segment_by: expected distinct creator dimension names")
    checkpoints = opts.get("timeline_hours", "")
    if not isinstance(checkpoints, str):
        raise ValueError("timeline_hours: expected comma-separated ages")
    timeline_hours = parse_checkpoints(checkpoints)
    delimiter = opts.get("delimiter", "auto")
    if not isinstance(delimiter, str) or delimiter not in ("auto","comma","semicolon","tab"):
        raise ValueError("invalid CSV delimiter")
    comma = boolean(opts, "decimal_comma")
    skip_invalid = boolean(opts, "skip_invalid")
    mapping = payload.get("mapping")
    if mapping is not None and (not isinstance(mapping, dict) or not all(isinstance(k, str) and isinstance(v, str) for k,v in mapping.items()) or set(mapping)-set(FIELDS)):
        raise ValueError("mapping must map canonical field names to exact input headers")
    documents = payload.get("files", [])
    if demo:
        if documents or mapping:
            raise ValueError("demo does not accept uploaded files or a header mapping")
        docs = [("synthetic-demo.json", json.dumps(demo_rows(), ensure_ascii=False, allow_nan=False))]
        # Demo uses canonical JSON; import settings do not affect it.
        snapshots, notices = load_documents(docs)
        notices.append("Synthetic demo data only; no real creator metrics.")
    else:
        if not isinstance(documents, list) or not 1 <= len(documents) <= MAX_FILES:
            raise ValueError(f"Choose 1–{MAX_FILES} CSV/JSON files")
        docs = []
        size = 0
        for doc in documents:
            if not isinstance(doc, dict) or set(doc) != {"name", "content"}:
                raise ValueError("invalid uploaded document")
            name, content = doc["name"], doc["content"]
            if (not isinstance(name, str) or not 1 <= len(name) <= 150 or any(ord(c)<32 or c in "/\\" for c in name)
                or PurePath(name).suffix.casefold() not in (".csv",".json")):
                raise ValueError("expected a safe filename ending in .csv or .json")
            try:
                name.encode("utf-8", "strict")
            except UnicodeError as exc:
                raise ValueError("invalid filename encoding") from exc
            if not isinstance(content, str):
                raise ValueError("uploaded content must be UTF-8 text")
            if "\x00" in content:
                raise ValueError(f"{name}: NUL bytes are not allowed in text")
            try:
                size += len(content.encode("utf-8", "strict"))
            except UnicodeError as exc:
                raise ValueError(f"{name}: invalid UTF-8 content") from exc
            if size > MAX_UPLOAD_BYTES:
                raise ValueError("Uploaded text exceeds 4 MiB; use CLI for larger datasets")
            docs.append((name, content))
        snapshots, notices = load_documents(docs, mapping, comma, delimiter, skip_invalid, max_rows=MAX_ROWS)
    if len({s.key for s in snapshots}) > MAX_POSTS:
        raise ValueError("Studio supports up to 1000 distinct posts; use CLI for larger datasets")
    data = analyze(snapshots, age, tolerance, window, horizon, min_reach, min_views,
                   tuple(dimensions), timeline_hours)
    outputs = render_outputs(data, notices)
    return {"ok": True, "counts": data["counts"], "notices": len(notices)+len(data["quality"]),
            "outputs": outputs, "demo": demo}


class StudioServer(ThreadingHTTPServer):
    daemon_threads = True
    # Deliberately IPv4 loopback only; no bind/host flag.
    def __init__(self, port: int = 8765):
        if not isinstance(port, int) or isinstance(port, bool) or not 0 <= port <= 65535:
            raise ValueError("port must be between 0 and 65535")
        super().__init__(("127.0.0.1", port), StudioHandler)
        self.token = secrets.token_urlsafe(32)
        self.host = f"127.0.0.1:{self.server_port}"
        self.origin = f"http://{self.host}"
        self.work_slots = threading.BoundedSemaphore(2)


class StudioHandler(BaseHTTPRequestHandler):
    server: StudioServer
    server_version = "ReelSignalStudio"
    sys_version = ""

    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def log_message(self, format, *args):
        # No request logs or uploaded identifiers. No persistent activity.
        return

    def send_bytes(self, status: int, content: bytes, mime: str, disposition: str | None = None):
        try:
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            report_hash = base64.b64encode(hashlib.sha256(JS.encode()).digest()).decode()
            self.send_header("Content-Security-Policy",
                             "default-src 'none'; script-src 'self' 'sha256-" + report_hash +
                             "'; style-src 'self' 'unsafe-inline'; connect-src 'self'; frame-src blob: 'self'; "
                             "object-src 'none'; base-uri 'none'; form-action 'none'")
            if disposition:
                self.send_header("Content-Disposition", disposition)
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(content)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            pass
        self.close_connection = True

    def send_json(self, status: int, obj: dict):
        content = json.dumps(obj, ensure_ascii=True, allow_nan=False, separators=(",",":")).encode("utf-8")
        if len(content) > MAX_RESPONSE_BYTES:
            self.send_json(413, {"ok": False, "error": "Report exceeds Studio response limit; use CLI for this dataset"})
            return
        self.send_bytes(status, content, "application/json; charset=utf-8")

    def fail(self, status: int, message: str):
        self.send_json(status, {"ok": False, "error": message})

    def valid_host(self) -> bool:
        return (self.client_address[0] == "127.0.0.1" and self.headers.get_all("Host") == [self.server.host])

    def do_GET(self):
        if not self.valid_host():
            self.fail(403, "Use the exact local address printed by ReelSignal")
            return
        if self.path == "/":
            html = files("reelsignal").joinpath("static", "studio.html").read_text(encoding="utf-8")
            html = html.replace("__STUDIO_TOKEN__", self.server.token).replace("__VERSION__", __version__)
            self.send_bytes(200, html.encode("utf-8"), "text/html; charset=utf-8")
            return
        if self.path == "/template.csv":
            self.send_bytes(200, csv_rows([], list(FIELDS)).encode("utf-8"), "text/csv; charset=utf-8",
                            'attachment; filename="reelsignal-template.csv"')
            return
        key = self.path.removeprefix("/")
        if key in STATIC:
            content = files("reelsignal").joinpath("static", key).read_bytes()
            self.send_bytes(200, content, STATIC[key])
            return
        self.fail(404, "Not found")

    def do_POST(self):
        if not self.valid_host():
            self.fail(403, "Invalid local Host")
            return
        if self.path != "/api/report":
            self.fail(404, "Not found")
            return
        if (self.headers.get_all("Origin") != [self.server.origin] or
            self.headers.get_all("X-ReelSignal-Token") != [self.server.token]):
            # Session token plus exact browser origin, no CORS, DNS-rebinding Host guard.
            self.fail(403, "Open Studio at its exact localhost address; refresh if the server restarted")
            return
        if self.headers.get("Transfer-Encoding") is not None:
            self.fail(400, "Transfer-Encoding is not supported")
            return
        if self.headers.get_content_type() != "application/json":
            self.fail(415, "Content-Type must be application/json")
            return
        lengths = self.headers.get_all("Content-Length")
        if not lengths or len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdigit() or len(lengths[0]) > 12:
            self.fail(411, "Content-Length required")
            return
        length = int(lengths[0])
        if not 1 <= length <= MAX_REQUEST_BYTES:
            self.fail(413, "Request too large or empty")
            return
        if not self.server.work_slots.acquire(blocking=False):
            self.fail(429, "Studio is busy; wait for another report to finish")
            return
        try:
            body = self.rfile.read(length)
            if len(body) != length:
                self.fail(400, "Incomplete request")
                return
            payload = json.loads(body.decode("utf-8"), object_pairs_hook=unique_json_object,
                                 parse_constant=lambda x: (_ for _ in ()).throw(ValueError(f"invalid JSON number {x}")))
            self.send_json(200, build_report(payload))
        except (ValueError, TypeError, UnicodeError, csv.Error, RecursionError, OverflowError) as exc:
            self.fail(400, str(exc)[:10_000])
        except (TimeoutError, ConnectionResetError):
            self.close_connection = True
        except Exception:
            self.fail(500, "Internal report error. No private input is logged. Try the CLI for detailed diagnostics.")
        finally:
            self.server.work_slots.release()

    def do_OPTIONS(self):
        # No cross-origin access, including browser preflight.
        self.fail(403, "Cross-origin access is not supported")


def run_studio(port: int = 8765, open_browser: bool = True) -> int:
    with StudioServer(port) as server:
        print(f"ReelSignal Studio: {server.origin}/", flush=True)
        print("Loopback only. Data is processed in memory. Ctrl+C to stop.", flush=True)
        if open_browser:
            threading.Thread(target=lambda: webbrowser.open(server.origin+"/"), daemon=True).start()
        try:
            server.serve_forever(poll_interval=.25)
        except KeyboardInterrupt:
            print("\nStudio stopped.", flush=True)
    return 0
