"""``--serve`` mode: a small local web server that keeps the page fresh while it is open.

Nothing runs in the background. Orca is read only when a browser asks for the
page or for new data, and at most once per ``ttl`` seconds however many tabs
are open (every tab shares one cache, and concurrent requests wait for the
same read). When a read fails, the last good page stays up next to the error.
The server binds to 127.0.0.1 only and still never writes to Orca.

Languages: every page lives at ``/<lang>/`` (``/en/``, ``/zh-TW/``,
``/pseudo/``), so the page's own relative ``data`` requests stay in that
language. ``/`` redirects there, choosing ``?lang=`` > the reader's last
click on the switch (a cookie) > config ``language`` > the browser language;
``/zh-TW`` (no slash) and other spellings redirect too, and so does any
path that is not a page (``/fr/``, ``/zh-TW//``): to the page ``/`` would pick.
Opening a language URL (``/zh-TW/`` or ``?lang=``) is a choice and is
remembered like a click on the switch. Every language is rendered from the
same cached read, so switching language never reads Orca again.
"""
import html
import http.cookies
import json
import os
import threading
import time
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from .i18n import LANG_COOKIE, known_language
from .render import LIVE_STATE_SLOT

HOST = "127.0.0.1"
DEFAULT_PORT = 8765
DEFAULT_TTL = 30
MIN_TTL = 5
POLL_SECONDS = 10
APP_ID = "orca-bot-monitor"
# Paths a request can end in once the language prefix is taken off; anything else goes to the default page.
ROUTES = ("/", "/index.html", "/data", "/favicon.ico", "/healthz")
# Set for a moment by redirects the server chose itself, so the page they lead to is not mistaken for a choice.
AUTO_COOKIE = "orca_bot_monitor_auto"
ONE_YEAR = 31536000


def _set_cookie(name, value, max_age):
    # Same attributes as the switch's own cookie (assets/lang.js); not HttpOnly, or the script could not overwrite it.
    return f"{name}={value}; Path=/; Max-Age={max_age}; SameSite=Strict"


class PageCache:
    """Builds at most once per ``ttl`` seconds; keeps the last good result when a build fails.

    ``build()`` returns the page HTML, or with ``render`` the data to render
    (``render(data, lang)`` -> HTML), or raises. Failed attempts count toward
    the limit too, so a broken Orca is not retried on every request.
    ``reads`` counts builds; rendering another language does not add one.
    ``pick(requested, accept_language, chosen)`` chooses the language of a request.
    """

    def __init__(self, build, ttl=DEFAULT_TTL, clock=time.time, render=None, pick=None):
        self._build = build
        self._render = render
        self._pick = pick
        self.ttl = ttl
        self._clock = clock
        self._lock = threading.Lock()
        self._attempt_at = None
        self._pages = {}
        self.reads = 0
        self.value = None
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
                    self.value = page
                    self._pages = {}
                    self.version += 1
                    self.fetched_at = now
                    self.error = None
                    self.error_at = None
            return self.state()

    @property
    def page(self):
        """The last good page in the default language (None before the first good build)."""
        return self.page_for(None)

    @property
    def languages(self):
        return self._render is not None

    def language(self, requested=None, accept_language=None, chosen=None):
        """The language to render a request in (None when this cache does not render languages)."""
        if self._render is None:
            return None
        if self._pick:
            return self._pick(requested, accept_language, chosen)
        return known_language(requested) or known_language(chosen, pseudo=False) or "en"

    def page_for(self, lang):
        """The last good page in ``lang``, rendered once per build and language."""
        with self._lock:
            if self.value is None or self._render is None:
                return self.value
            lang = lang or self.language()
            key = (self.version, lang)
            if key not in self._pages:
                self._pages = {k: v for k, v in self._pages.items() if k[0] == self.version}
                self._pages[key] = self._render(self.value, lang)
            return self._pages[key]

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
    def waiting_for(lang):
        return waiting_page(lang or "en") if callable(waiting_page) else waiting_page

    class Handler(BaseHTTPRequestHandler):
        server_version = APP_ID

        def log_message(self, fmt, *args):  # keep the console quiet
            pass

        def _host_ok(self):
            # Only answer requests addressed to this machine (blocks DNS rebinding).
            host = (self.headers.get("Host") or "").lower()
            port = port_ref[0]
            return host in (f"127.0.0.1:{port}", f"localhost:{port}")

        def _send(self, code, body, ctype, cookies=()):
            data = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            for cookie in cookies:
                self.send_header("Set-Cookie", cookie)
            self.end_headers()
            self.wfile.write(data)

        def _cookie(self, name):
            try:
                morsel = http.cookies.SimpleCookie(self.headers.get("Cookie") or "").get(name)
            except http.cookies.CookieError:
                return None
            return morsel.value if morsel else None

        def _redirect(self, location, cookies=()):
            self.send_response(302)
            self.send_header("Location", location)
            self.send_header("Content-Length", "0")
            self.send_header("Cache-Control", "no-store")
            for cookie in cookies:
                self.send_header("Set-Cookie", cookie)
            self.end_headers()

        def _to_default(self, asked, accept, chosen):
            """The redirect ``/`` makes. Always a fixed ``/<lang>/`` (nothing from the request is echoed)."""
            # A ``?lang=`` is a choice: the page it leads to remembers it. Without one the server picked the language.
            auto = [] if known_language(asked) else [_set_cookie(AUTO_COOKIE, "1", 30)]
            return self._redirect(f"/{cache.language(asked, accept, chosen)}/", auto)

        def _remember(self, code, chosen):
            """Cookies for a page opened at an explicit ``/<lang>/``: remember it, unless the server sent the reader here."""
            if self._cookie(AUTO_COOKIE):
                return [_set_cookie(AUTO_COOKIE, "", 0)]
            if known_language(code, pseudo=False) and code != chosen:
                return [_set_cookie(LANG_COOKIE, code, ONE_YEAR)]
            return []

        def do_GET(self):
            try:
                self._route()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

        def _route(self):
            if not self._host_ok():
                return self._send(403, "forbidden", "text/plain; charset=utf-8")
            url = urlsplit(self.path)
            query = parse_qs(url.query)
            asked = query.get("lang", [""])[0]
            path, lang, cookies = url.path, None, []
            if cache.languages:
                accept = self.headers.get("Accept-Language")
                chosen = self._cookie(LANG_COOKIE)
                parts = path.split("/")  # "/zh-TW/data" -> ["", "zh-TW", "data"]
                code = known_language(parts[1]) if len(parts) > 1 else None
                rest = "/" + "/".join(parts[2:]) if code else path
                if rest not in ROUTES:  # "/fr/", "/zh-TW//", "/nope": the page "/" would pick
                    return self._to_default(asked, accept, chosen)
                if code:
                    if parts[1] != code or len(parts) == 2:  # "/ZH_tw/..." or "/zh-TW": one canonical URL
                        return self._redirect(f"/{code}{rest}" + (f"?{url.query}" if url.query else ""))
                    lang, path = code, rest
                    if path in ("/", "/index.html"):
                        cookies = self._remember(code, chosen)
                elif path in ("/", "/index.html"):
                    return self._to_default(asked, accept, chosen)
                else:
                    lang = cache.language(asked, accept, chosen)
            if path in ("/", "/index.html"):
                state = cache.get()
                page = cache.page_for(lang)
                page = page if page is not None else waiting_for(lang)
                return self._send(200, page_with_state(page, state), "text/html; charset=utf-8", cookies)
            if path == "/data":
                state = cache.get()
                have = query.get("have", [""])[0]
                body = dict(state)
                if cache.value is not None and have != str(state["version"]):
                    body["html"] = cache.page_for(lang)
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


def serve(build, waiting_page, port=DEFAULT_PORT, ttl=DEFAULT_TTL, open_browser=True, log=_log, render=None, pick=None):
    cache = PageCache(build, ttl=max(MIN_TTL, ttl), render=render, pick=pick)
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

