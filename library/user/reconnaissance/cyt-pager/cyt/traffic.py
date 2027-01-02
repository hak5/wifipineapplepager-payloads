"""How much the radios receive, for the graphs of CYT Desk: only read, never stored.

Wi-Fi packets are the kernel's counters of the monitor interfaces, Bluetooth events the
counter of blue5, the Pager's Bluetooth service. Samples are taken only while someone
asks for them.
"""
import glob
import logging
import re
import subprocess
import threading
import time
from collections import deque

log = logging.getLogger(__name__)
STEP = 2                # seconds between samples
KEEP = 60               # samples, two minutes
COUNT_EVERY = 5         # samples between two counts of access points and clients
IDLE_AFTER = 300        # seconds without a request
MONITOR = "803"         # the kernel's number for an interface in monitor mode
BLE_FIELDS = {"devices": "devs", "active": "act", "le": "le", "classic": "br", "dual": "dual"}


def run(*command):
    """What a command prints, "" if it fails. Exit codes say nothing: _pineap returns the count."""
    try:
        return subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              errors="replace", timeout=3).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def wifi_packets(root="/sys/class/net"):
    """{monitor interface: packets received}"""
    found = {}
    for path in glob.glob(f"{root}/*/type"):
        folder = path[:-len("/type")]
        try:
            with open(path, encoding="ascii") as handle:
                if handle.read().strip() != MONITOR:
                    continue
            with open(folder + "/statistics/rx_packets", encoding="ascii") as handle:
                found[folder.rsplit("/", 1)[1]] = int(handle.read())
        except (OSError, ValueError):
            continue        # unplugged meanwhile
    return found


def wifi_count(kind):
    match = re.match(r"(\d+) ", run("_pineap", "RECON", "COUNT", kind))
    return int(match[1]) if match else None


def blue5_status():
    """The numbers in the answer of blue5; {} if it does not run."""
    return {name: int(value) for name, value in
            re.findall(r"^(\w+)[ \t]+(\d+)[ \t]*$", run("blue5ctl", "status"), re.M)}


def rate(old, new, seconds):
    """Per second, over the counters in both; None if there are none or one started again."""
    shared = old.keys() & new.keys()
    if not shared or seconds <= 0 or any(new[key] < old[key] for key in shared):
        return None
    return round(sum(new[key] - old[key] for key in shared) / seconds, 1)


class Traffic:
    def __init__(self, now=time.monotonic):
        self.now = now
        self.lock = threading.Lock()
        self.thread = None
        self.asked = None
        self._clear()

    def _clear(self):
        self.taken = 0
        self.last = None        # (time, Wi-Fi counters, Bluetooth counters)
        self.rates = {"wifi": deque(maxlen=KEEP), "ble": deque(maxlen=KEEP)}
        self.counts = {"wifi": None, "ble": None}

    def read(self):
        """The samples so far; keeps the sampling going or starts it."""
        with self.lock:
            self.asked = self.now()
            if self.thread is None:
                self._clear()
                self.thread = threading.Thread(target=self._run, name="traffic", daemon=True)
                self.thread.start()
            answer = {"step": STEP, "size": KEEP, "taken": self.taken}
            for name, counts in self.counts.items():
                answer[name] = None if counts is None else {**counts, "rates": list(self.rates[name])}
            return answer

    def _run(self):
        while True:
            try:
                self.sample()
            except Exception:
                log.exception("Traffic sample failed")
            time.sleep(STEP)
            with self.lock:
                if self.now() - self.asked > IDLE_AFTER:
                    self.thread = None
                    return

    def sample(self):
        # Outside the lock: the commands can take a while.
        packets, status, moment = wifi_packets(), blue5_status(), self.now()
        wifi = self.counts["wifi"] or {}
        if self.taken % COUNT_EVERY == 0:
            wifi = {"aps": wifi_count("APS"), "clients": wifi_count("CLIENTS")}
        events = {"events": status["events"]} if "events" in status else {}
        with self.lock:
            self.taken += 1
            self.counts = {
                "wifi": wifi if packets or any(v is not None for v in wifi.values()) else None,
                "ble": {name: status.get(key) for name, key in BLE_FIELDS.items()}
                if status else None}
            if self.last:
                before, old_packets, old_events = self.last
                self.rates["wifi"].append(rate(old_packets, packets, moment - before))
                self.rates["ble"].append(rate(old_events, events, moment - before))
            self.last = moment, packets, events
