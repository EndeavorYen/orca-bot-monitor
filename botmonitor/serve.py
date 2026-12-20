"""``--serve`` mode: a small local web server that keeps the page fresh while it is open.

Nothing runs in the background. Orca is read only when a browser asks for the
page or for new data, and at most once per ``ttl`` seconds however many tabs
are open (every tab shares one cache, and concurrent requests wait for the
same read). When a read fails, the last good page stays up next to the error.
The server binds to 127.0.0.1 only and still never writes to Orca.
"""
import html
import json
import os
import threading
import time
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from .render import LIVE_STATE_SLOT

HOST = "127.0.0.1"
DEFAULT_PORT = 8765
DEFAULT_TTL = 30
MIN_TTL = 5
POLL_SECONDS = 10
APP_ID = "orca-bot-monitor"


class PageCache:
    """Builds the page at most once per ``ttl`` seconds; keeps the last good page when a build fails.

    ``build()`` returns the page HTML or raises. Failed attempts count toward
    the limit too, so a broken Orca is not retried on every request.
    """

    def __init__(self, build, ttl=DEFAULT_TTL, clock=time.time):
        self._build = build
        self.ttl = ttl
        self._clock = clock
        self._lock = threading.Lock()
        self._attempt_at = None
        self.reads = 0
        self.page = None
        self.version = 0
        self.fetched_at = None
        self.error = None
        self.error_at = None

    def get(self):
        """Return the current state, reading again first when the last attempt is older than ``ttl``."""
        with self._lock:
            now = self._clock()
            if self._attempt_at is None or now - self._attempt_at >= self.ttl:
                self._attempt_at = now
                self.reads += 1
                try:
                    page = self._build()
                except Exception as exc:  # any failure: keep the old page, show why
                    self.error = str(exc).strip() or exc.__class__.__name__
                    self.error_at = now
                else:
                    self.page = page
                    self.version += 1
                    self.fetched_at = now
                    self.error = None
                    self.error_at = None
            return self.state()

    def state(self):
        def ms(sec):
            return None if sec is None else int(sec * 1000)
        return {"version": self.version, "fetched_at": ms(self.fetched_at), "now": ms(self._clock()),
                "error": self.error, "error_at": ms(self.error_at), "ttl": self.ttl}


def page_with_state(page, state):
    """Put the cache state into the live status line of one served page."""
    slot = 'data-state="' + html.escape(json.dumps(state), quote=True) + '"'
    return page.replace(LIVE_STATE_SLOT, slot, 1)


def make_handler(cache, waiting_page, port_ref):
    class Handler(BaseHTTPRequestHandler):
        server_version = APP_ID

        def log_message(self, fmt, *args):  # keep the console quiet
            pass

        def _host_ok(self):
            # Only answer requests addressed to this machine (blocks DNS rebinding).
            host = (self.headers.get("Host") or "").lower()
            port = port_ref[0]
            return host in (f"127.0.0.1:{port}", f"localhost:{port}")

        def _send(self, code, body, ctype):
            data = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            try:
                self._route()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

        def _route(self):
            if not self._host_ok():
                return self._send(403, "forbidden", "text/plain; charset=utf-8")
            url = urlsplit(self.path)
            if url.path in ("/", "/index.html"):
                state = cache.get()
                page = cache.page if cache.page is not None else waiting_page
                return self._send(200, page_with_state(page, state), "text/html; charset=utf-8")
            if url.path == "/data":
                state = cache.get()
                have = parse_qs(url.query).get("have", [""])[0]
                body = dict(state)
                if cache.page is not None and have != str(state["version"]):
                    body["html"] = cache.page
                return self._send(200, json.dumps(body), "application/json; charset=utf-8")
            if url.path == "/favicon.ico":
                self.send_response(204)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return None
            if url.path == "/healthz":
                return self._send(200, json.dumps({"app": APP_ID}), "application/json; charset=utf-8")
            return self._send(404, "not found", "text/plain; charset=utf-8")

    return Handler


class LocalServer(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows SO_REUSEADDR lets a second server take a port that is in use.
    allow_reuse_address = os.name != "nt"


def _running_monitor(port):
    try:
        with urllib.request.urlopen(f"http://{HOST}:{port}/healthz", timeout=1.5) as resp:
            return json.loads(resp.read().decode("utf-8")).get("app") == APP_ID
    except Exception:
        return False


def make_server(cache, waiting_page, port=DEFAULT_PORT):
    """Bind to 127.0.0.1:``port`` (``0`` picks a free port). Raises OSError when the port is taken."""
    port_ref = [port]
    server = LocalServer((HOST, port), make_handler(cache, waiting_page, port_ref))
    port_ref[0] = server.server_address[1]
    return server


def _log(msg):
    print(msg, flush=True)


def serve(build, waiting_page, port=DEFAULT_PORT, ttl=DEFAULT_TTL, open_browser=True, log=_log):
    cache = PageCache(build, ttl=max(MIN_TTL, ttl))
    try:
        server = make_server(cache, waiting_page, port)
    except OSError:
        if port and _running_monitor(port):
            url = f"http://{HOST}:{port}/"
            log(f"The monitor is already running at {url}; opening it.")
            if open_browser:
                webbrowser.open(url)
            return 0
        log(f"Port {port} is in use; picking a free port.")
        server = make_server(cache, waiting_page, 0)
    url = f"http://{HOST}:{server.server_address[1]}/"
    log(f"Monitor running at {url}")
    log(f"Orca is read only while a page is open, at most once every {cache.ttl} s. "
        "Press Ctrl+C or close this window to stop.")
    if open_browser:
        threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        log("Stopped.")
    finally:
        server.server_close()
    return 0

