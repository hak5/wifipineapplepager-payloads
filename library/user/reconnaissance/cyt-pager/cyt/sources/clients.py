"""How many clients an access point has. Recon's database does not say which client
belongs to which access point, but the Pager's own server does.

It is asked over the local socket that the Pager's commands for payloads use, such as
BATTERY_PERCENT. The interface is not officially documented, so any other answer means
"unknown". One read-only request; the addresses of the clients are not asked for.
"""
import http.client
import json
import logging
import socket
import time

log = logging.getLogger(__name__)
SOCKET = "/tmp/api.sock"
PAGE = 200
MAX_PAGES = 10
MAX_ANSWER = 4 << 20
TIMEOUT = 3             # seconds without a byte
DEADLINE = 6            # seconds for everything
OLD = 300               # seconds; access points last heard before that are not asked for
PAUSE = 300             # seconds without requests after one that failed


class _Connection(http.client.HTTPConnection):
    def __init__(self, path):
        super().__init__("localhost", timeout=TIMEOUT)
        self.path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.path)


def _count(value):
    return value if type(value) is int and 0 <= value < 100_000 else None


class ClientCounts:
    def __init__(self, path=SOCKET, now=time.monotonic):
        self.path, self.now = path, now
        self.retry_at = None
        self.failed = False

    def add(self, observations):
        """The same observations, access points with the clients heard just now and
        during the whole scan."""
        wanted = {item.mac for item in observations if item.role == "ap"}
        if not wanted or (self.retry_at is not None and self.now() < self.retry_at):
            return observations
        try:
            counts = self._read(wanted)
        except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError,
                AttributeError, RecursionError) as error:
            self.retry_at = self.now() + PAUSE
            if not self.failed:
                log.warning("Numbers of clients are not available: %s: %s",
                            type(error).__name__, str(error)[:200])
            self.failed = True
            return observations
        self.retry_at, self.failed = None, False
        return [item._replace(clients=counts[item.mac][0], clients_seen=counts[item.mac][1])
                if item.role == "ap" and item.mac in counts else item for item in observations]

    def _read(self, wanted):
        found = {}
        deadline = self.now() + DEADLINE
        for page in range(MAX_PAGES):
            answer = self._page(page, deadline)
            devices = answer["devices"]
            for device in devices:      # the last heard first
                mac = device["mac"].upper()
                if mac in wanted and mac not in found:
                    found[mac] = _count(device.get("clients")), _count(device.get("clients_seen"))
            if len(devices) < PAGE or len(found) == len(wanted) \
                    or devices[-1]["time"] < answer["time"] - OLD:
                break
        return found

    def _page(self, page, deadline):
        connection = _Connection(self.path)
        try:
            connection.request("GET", "/api/recon/wifi/devices?type=aps&sort=time"
                                      f"&pagesize={PAGE}&page={page}")
            response = connection.getresponse()
            if response.status != 200:
                raise ValueError(f"status {response.status}")
            body = b""
            while part := response.read1(65536):
                body += part
                if len(body) > MAX_ANSWER or self.now() > deadline:
                    raise ValueError(f"too long, {len(body)} bytes so far")
            return json.loads(body)
        finally:
            connection.close()
