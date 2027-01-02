"""JSON API for the laptop application.

The main listener is on the loopback interface, reached through an SSH tunnel.
A request needs the token from api.json and a loopback Host header: a web page
on the laptop could otherwise reach the tunnel through DNS rebinding.

With api.direct on, a second listener serves a laptop on the USB-C cable
without SSH. It has a persistent token, accepts only connections that the
kernel places on a wired interface, which on the Pager is the USB-C link (see
netif), and only a Host header that is its own IP address. Traffic on it is
not encrypted.
"""
import hmac
import json
import logging
import math
import os
import secrets
import socket
import sqlite3
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from socketserver import TCPServer
from urllib.parse import parse_qs, unquote, urlsplit

from . import __version__, battery, config, mac as macs, netif, phone_gps, repair
from .location import published
from .store import Store, StoreBusy
from .traffic import Traffic

log = logging.getLogger(__name__)
HOST = "127.0.0.1"
LOOPBACK_NAMES = {"127.0.0.1", "localhost"}
MAX_BODY = 4096
MAX_LIMIT = 5000
MAX_PLACE_NAME = 40
MAX_PLACE_ADDRESS = 200
START_TIMEOUT = 30
# One start or stop at a time, for both listeners.
DETECTION_LOCK = threading.Lock()
GPS_LOCK = threading.Lock()
BLE_LOCK = threading.Lock()
TRAFFIC = Traffic()         # one set of samples for both listeners
# Sync tables: column order of the cursor, which is also the sort order.
CURSORS = {"devices": 2, "places": 2, "sightings": 4, "alerts": 1}


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def direct_token(cfg):
    """The direct listener's token, kept next to the database so the laptop
    can reuse it; created on first use."""
    path = os.path.join(os.path.dirname(os.path.abspath(cfg["paths"]["database"])),
                        "direct_token")
    try:
        with open(path, encoding="ascii") as handle:
            token = handle.read().strip()
        if len(token) >= 32:
            return token
    except (OSError, UnicodeDecodeError):
        pass
    token = secrets.token_urlsafe(32)
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    with open(os.open(path, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "w",
              encoding="ascii") as handle:
        handle.write(token + "\n")
    return token


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, cfg, now=time.monotonic, direct=False, interfaces=None,
                 start_command=None, config_path=None):
        self.cfg = cfg
        self.config_path = config_path
        self.start_command = start_command
        self.direct = direct
        self.interfaces = interfaces or netif.Interfaces()
        self.token = direct_token(cfg) if direct else secrets.token_urlsafe(32)
        self.now = now
        self.active = now()
        self.refused = None
        address = ((cfg["api"]["direct_address"], cfg["api"]["direct_port"]) if direct
                   else (HOST, cfg["api"]["port"]))
        super().__init__(address, Handler)

    def server_bind(self):
        if self.direct:
            # Bind even while the USB link is down; it starts working once plugged in.
            self.socket.setsockopt(socket.IPPROTO_IP, getattr(socket, "IP_FREEBIND", 15), 1)
        TCPServer.server_bind(self)     # skip HTTPServer's reverse DNS lookup
        self.server_name, self.server_port = self.server_address[:2]

    def verify_request(self, request, client_address):
        if not self.direct:
            return True
        allowed, name, reason = self.interfaces.check(
            client_address[0], self.cfg["api"]["direct_interfaces"])
        if not allowed and self.refused != (name, reason):
            self.refused = (name, reason)
            log.info("direct API refused a client on %s: %s", name or "unknown", reason)
        return allowed

    def set_detection(self, running):
        """Start or stop detection like the Pager's menu does; returns its state."""
        from .main import Lock, stop_service
        with DETECTION_LOCK:
            if running and not Lock(self.cfg, "run").owner():
                self._start_detection()
                log.info("detection started from the laptop API")
            elif not running:
                ok, message = stop_service(self.cfg, "run")
                if not ok:
                    raise ApiError(503, message)
                if message == "Stopped.":
                    log.info("detection stopped from the laptop API")
            return {"ok": True, "detection": bool(Lock(self.cfg, "run").owner())}

    def _start_detection(self):
        from .main import Lock
        if not self.start_command:
            raise ApiError(503, "this API cannot start detection")
        # Not the laptop's SSH session: detection outlives it.
        env = {key: value for key, value in os.environ.items() if not key.startswith("SSH_")}
        try:
            result = subprocess.run(self.start_command, stdin=subprocess.DEVNULL,
                                    capture_output=True, text=True, env=env,
                                    timeout=START_TIMEOUT)
        except (OSError, subprocess.SubprocessError) as error:
            raise ApiError(503, f"detection did not start: {error}") from None
        if result.returncode or not Lock(self.cfg, "run").owner():
            lines = (result.stdout + result.stderr).strip().splitlines()
            raise ApiError(503, lines[-1] if lines else "detection did not start")

    def set_gps_source(self, body):
        """Start one of the phone programs instead of the others, or stop them all."""
        ids = {source.id: source for source in phone_gps.SOURCES}
        name = body.get("source", "")
        if name is not None and (not isinstance(name, str) or name not in ids):
            raise ApiError(400, f"source must be null or one of: {', '.join(ids)}")
        with GPS_LOCK:
            try:
                phone_gps.select(self.cfg, ids.get(name))
            except phone_gps.SourceError as error:
                log.warning("GPS source not changed to %s: %s", name, error)
                raise ApiError(503, str(error)) from None
            log.info("GPS source from the laptop API: %s", name)
            return {"ok": True, "sources": phone_gps.overview(self.cfg)}

    def ble_source(self):
        """Where detection gets Bluetooth from the next time it starts; None if it is off."""
        cfg = self.cfg
        if self.config_path:
            try:
                cfg = config.load(self.config_path)     # it can be edited by hand, too
            except config.ConfigError:
                pass
        return cfg["ble"]["source"] if cfg["ble"]["enabled"] else None

    def set_ble_source(self, body):
        """Save the source and restart detection if it runs."""
        from .main import Lock
        source = body.get("source")
        if source not in config.BLE_SOURCES:
            raise ApiError(400, f"source must be one of: {', '.join(config.BLE_SOURCES)}")
        if not self.config_path:
            raise ApiError(503, "this API cannot change the settings")
        with BLE_LOCK:
            try:
                changed = config.save_ble_source(self.config_path, source)
            except config.ConfigError as error:
                raise ApiError(503, f"settings not changed: {error}") from None
            if changed:
                log.info("Bluetooth source from the laptop API: %s", source)
                if Lock(self.cfg, "run").owner():
                    self.set_detection(False)
                    self.set_detection(True)
        return {"ok": True, "source": source}

    def service_actions(self):
        if self.direct or self.cfg["api"]["direct"]:
            return
        if self.now() - self.active > self.cfg["api"]["idle_minutes"] * 60:
            log.info("API stopped after inactivity")
            self.finish()

    def finish(self):
        threading.Thread(target=self.shutdown, daemon=True).start()


def _cursor(text, size):
    """'ts,key,...' as integers; missing means from the start."""
    if text is None:
        return [-1] * size
    try:
        values = [int(part) for part in text.split(",")]
    except ValueError:
        values = []
    if len(values) != size:
        raise ApiError(400, "invalid cursor")
    return values


def _limit(text):
    try:
        value = int(text or 1000)
    except ValueError:
        value = 0
    if not 1 <= value <= MAX_LIMIT:
        raise ApiError(400, f"limit must be between 1 and {MAX_LIMIT}")
    return value


def _mac(text):
    address = macs.normalize(text)
    if not address:
        raise ApiError(400, "invalid MAC address")
    return address


def _label_text(value, field, longest):
    if not isinstance(value, str):
        raise ApiError(400, f"{field} must be text")
    text = " ".join(value.split())
    if len(text) > longest or any(ord(char) < 32 or 127 <= ord(char) < 160 for char in text):
        raise ApiError(400, f"{field} must be at most {longest} printable characters")
    return text


def _pin(value):
    if value is None:
        return None
    if not (isinstance(value, list) and len(value) == 2 and all(
            isinstance(part, (int, float)) and not isinstance(part, bool) and math.isfinite(part)
            for part in value)) or abs(value[0]) > 90 or abs(value[1]) > 180:
        raise ApiError(400, "pin must be [latitude, longitude] or null")
    return float(value[0]), float(value[1])


class Handler(BaseHTTPRequestHandler):
    server_version = "cyt-api"
    sys_version = ""
    timeout = 30

    def log_message(self, *args):
        pass

    def send(self, status, data):
        body = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        for key, value in (("Content-Type", "application/json; charset=utf-8"),
                           ("Content-Length", str(len(body))), ("Cache-Control", "no-store"),
                           ("X-Content-Type-Options", "nosniff")):
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def handle_request(self, method):
        try:
            url = urlsplit(self.path)
            parts = [unquote(part) for part in url.path.split("/") if part]
            self.check_host()
            if self.server.direct and method == "GET" and parts == ["v1", "hello"]:
                # No token yet: the laptop asks first, so its token never goes
                # out on a link the Pager would refuse anyway.
                self.send(200, {"direct": True, "version": __version__})
                return
            self.check_token()
            if parts[:1] != ["v1"]:
                raise ApiError(404, "not found")
            query = {key: values[-1] for key, values in parse_qs(url.query).items()}
            body = self.read_body() if method in ("POST", "PUT") else {}
            if method == "GET" and parts == ["v1", "gps"]:
                self.send(200, self.gps())      # asked every few seconds: no database
                return
            if method == "GET" and parts == ["v1", "traffic"]:
                self.send(200, TRAFFIC.read())
                return
            if method == "POST" and parts == ["v1", "gps", "source"]:
                self.send(200, self.server.set_gps_source(body))
                return
            if method == "POST" and parts == ["v1", "bluetooth"]:
                self.send(200, self.server.set_ble_source(body))
                return
            if method == "POST" and parts == ["v1", "detection"]:
                self.send(200, self.detection(body))    # also replaces a damaged database
                return
            self.send(200, self.with_store(method, parts[1:], query, body))
        except ApiError as error:
            self.send(error.status, {"error": str(error)})
        except Exception:       # never leak a traceback, keep serving
            log.exception("API request failed")
            self.send(500, {"error": "internal error"})

    def with_store(self, *request):
        try:
            store = Store(self.server.cfg["paths"]["database"])
            try:
                return self.route(*request, store)
            finally:
                store.close()
        except StoreBusy:
            raise ApiError(503, "the Pager's database is being replaced, try again in a minute") \
                from None
        except sqlite3.Error as error:
            if not repair.is_damage(error):
                raise
            log.error("Damaged database: %s", error)
            raise ApiError(503, "the Pager's database is damaged; " + self.what_now()) from None

    def what_now(self):
        """Detection replaces a damaged database."""
        from .main import Lock
        if not Lock(self.server.cfg, "run").owner():
            return "start detection on the Pager to replace it"
        problem = (self.cycle_state() or {}).get("database", "ok")
        if problem != "ok":
            return f"it could not be replaced: {problem}"
        repair.report(self.server.cfg["paths"]["runtime_dir"])
        return "detection is replacing it, try again in a minute"

    def detection(self, body):
        running = body.get("running")
        if not isinstance(running, bool):
            raise ApiError(400, "running must be true or false")
        return self.server.set_detection(running)

    def check_host(self):
        host = self.headers.get("Host", "")
        name = host.rsplit(":", 1)[0] if not host.startswith("[") else host
        allowed = {self.connection.getsockname()[0]} if self.server.direct else LOOPBACK_NAMES
        if name not in allowed:
            raise ApiError(403, "unexpected Host header")

    def check_token(self):
        token = self.headers.get("X-CYT-Token", "")
        if not hmac.compare_digest(token.encode(), self.server.token.encode()):
            raise ApiError(401, "missing or wrong token")
        self.server.active = self.server.now()

    def read_body(self):
        try:
            size = int(self.headers.get("Content-Length", 0))
        except ValueError:
            size = -1
        if not 0 <= size <= MAX_BODY:
            self.close_connection = True
            raise ApiError(413, "request body too large")
        try:
            data = json.loads(self.rfile.read(size) or b"{}")
        except ValueError:
            raise ApiError(400, "body must be JSON") from None
        if not isinstance(data, dict):
            raise ApiError(400, "body must be a JSON object")
        return data

    def route(self, method, parts, query, body, store):
        if method == "GET" and parts == ["status"]:
            return self.status(store)
        if method == "GET" and len(parts) == 2 and parts[0] == "sync" and parts[1] in CURSORS:
            limit = _limit(query.get("limit"))
            state = self.cycle_state()
            if state and not isinstance(state.get("time"), int):
                state = None
            rows = store.changes(parts[1], _cursor(query.get("after"), CURSORS[parts[1]]), limit,
                                 settled=state.get("time") if state else None)
            return {"db_id": store.db_id(), "rows": rows,
                    "next": rows[-1]["cursor"] if len(rows) == limit else None}
        if method == "GET" and parts == ["lists"]:
            return {"db_id": store.db_id(), "known": store.known_rows(),
                    "dismissed": store.dismissed_rows(time.time()),
                    "places": store.place_labels()}
        if method == "PUT" and len(parts) == 2 and parts[0] == "places":
            if not parts[1].isdigit():
                raise ApiError(404, "no such place")
            label = (_label_text(body.get("name", ""), "name", MAX_PLACE_NAME),
                     _label_text(body.get("address", ""), "address", MAX_PLACE_ADDRESS),
                     _pin(body.get("pin")))
            if not store.label_place(int(parts[1]), *label):
                raise ApiError(404, "no such place")
            return {"ok": True}
        if parts[:1] == ["known"]:
            if method == "POST" and len(parts) == 1:
                note = body.get("note", "")
                if not isinstance(note, str) or len(note) > 100:
                    raise ApiError(400, "note must be text of at most 100 characters")
                store.add_known([_mac(body.get("mac"))], note, time.time())
                return {"ok": True}
            if method == "DELETE" and len(parts) == 2:
                return {"ok": store.remove_known(_mac(parts[1]))}
        if parts[:1] == ["dismissed"]:
            if method == "POST" and len(parts) == 1:
                hours = body.get("hours", 6)
                if isinstance(hours, bool) or not isinstance(hours, (int, float)) \
                        or not 0 < hours <= 24 * 7:
                    raise ApiError(400, "hours must be between 0 and 168")
                store.dismiss(_mac(body.get("mac")), time.time() + hours * 3600)
                return {"ok": True}
            if method == "DELETE" and len(parts) == 2:
                return {"ok": store.undismiss(_mac(parts[1]))}
        raise ApiError(404, "not found")

    def cycle_state(self):
        """status.json of the detection loop, written at the end of each cycle."""
        try:
            with open(os.path.join(self.server.cfg["paths"]["runtime_dir"], "status.json"),
                      encoding="utf-8") as handle:
                state = json.load(handle)
        except (OSError, ValueError):
            return None
        return state if isinstance(state, dict) else None

    def gps(self):
        """The live position, for display only and None unless detection is running,
        and the phone programs that can provide it."""
        from .main import Lock
        running = bool(Lock(self.server.cfg, "run").owner())
        path = os.path.join(self.server.cfg["paths"]["runtime_dir"], "gps.json")
        return {"detection": running, "gps": published(path) if running else None,
                "sources": phone_gps.overview(self.server.cfg)}

    def status(self, store):
        state = self.cycle_state()
        from .main import Lock
        now = time.time()
        return {"version": __version__, "db_id": store.db_id(), "time": now,
                "detection": bool(Lock(self.server.cfg, "run").owner()), "state": state,
                "repaired": store.repaired(), "ble_source": self.server.ble_source(),
                "battery": battery.read(),
                "alerts_24h": store.rows("SELECT count(*) AS n FROM alert WHERE ts>=?",
                                         (int(now) - 86400,))[0]["n"]}

    def do_GET(self):
        self.handle_request("GET")

    def do_POST(self):
        self.handle_request("POST")

    def do_DELETE(self):
        self.handle_request("DELETE")

    def do_PUT(self):
        self.handle_request("PUT")
