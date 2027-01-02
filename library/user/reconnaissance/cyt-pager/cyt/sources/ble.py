"""Passive BLE reception with btmon, used only if ble.source is "btmon" (see blue5.py).

btmon records HCI traffic into a btsnoop file, which is parsed here. Newer
firmware runs its own scanner (blue5), so a scan is started only if nothing
else is scanning, and always with --passive: no scan requests, no connections.
"""
import logging
import os
import re
import shutil
import signal
import struct
import subprocess
import threading

from . import Observation

log = logging.getLogger(__name__)
HCI_EVENT = 3       # btmon monitor opcode


# -- parsing ------------------------------------------------------------------

def read_btsnoop(data, adapter=0):
    """Yield HCI event payloads from btmon's btsnoop format."""
    if len(data) < 16 or data[:8] != b"btsnoop\0" or struct.unpack(">I", data[12:16])[0] != 2001:
        return
    offset = 16
    while offset + 24 <= len(data):
        _, size, flags = struct.unpack_from(">III", data, offset)
        offset += 24
        if offset + size > len(data):
            return      # btmon was stopped mid-record
        if flags & 0xFFFF == HCI_EVENT and flags >> 16 == adapter:
            yield data[offset:offset + size]
        offset += size


def parse_event(event):
    """Yield (mac, is_random, rssi, advertising data) from an HCI event."""
    if len(event) < 4 or event[0] != 0x3E:
        return
    body = event[2:2 + event[1]]
    if len(body) < 2:
        return
    extended = body[0] == 0x0D
    if not extended and body[0] != 0x02:
        return
    offset = 2
    for _ in range(body[1]):
        if extended:
            if offset + 24 > len(body):
                return
            kind, address = body[offset + 2], body[offset + 3:offset + 9]
            rssi, size = body[offset + 13], body[offset + 23]
            start = offset + 24
            offset = end = start + size
        else:
            if offset + 9 > len(body):
                return
            kind, address, size = body[offset + 1], body[offset + 2:offset + 8], body[offset + 8]
            start = offset + 9
            end = start + size
            if end >= len(body):
                return
            rssi = body[end]
            offset = end + 1
        if end > len(body):
            return
        rssi = rssi - 256 if rssi > 127 else rssi
        if kind == 0xFF:
            continue        # anonymous advertisement
        mac = ":".join(f"{byte:02X}" for byte in reversed(address))
        yield mac, bool(kind & 1), rssi if rssi < 0 else None, body[start:end]


def ad_fields(data):
    offset = 0
    while offset + 1 < len(data):
        size = data[offset]
        if size == 0 or offset + 1 + size > len(data):
            return
        yield data[offset + 1], data[offset + 2:offset + 1 + size]
        offset += 1 + size


def identify(data):
    """Return (tracker family, device name)."""
    tracker = name = ""
    services = set()
    for kind, value in ad_fields(data):
        if kind == 0xFF and value[:2] == b"\x4c\x00":
            # Find My, full-length form: sent only while separated from the owner.
            if value[2:4] == b"\x12\x19":
                tracker = "Apple Find My"
        elif kind == 0x16 and len(value) >= 2:
            uuid = value[0] | value[1] << 8
            # 0xFEAA is shared with harmless Eddystone beacons.
            if uuid != 0xFEAA:
                services.add(uuid)
            elif value[2:3] in (b"\x40", b"\x41"):
                tracker = "Google Find Hub"
        elif kind in (0x02, 0x03):
            services.update(value[i] | value[i + 1] << 8 for i in range(0, len(value) - 1, 2))
        elif kind in (0x08, 0x09):
            name = value.decode("utf-8", "replace").strip("\0")
    if not tracker:
        if services & {0xFEED, 0xFEEC}:
            tracker = "Tile"
        elif 0xFD5A in services:
            tracker = "Samsung SmartTag"
        elif 0xFCB2 in services:
            tracker = "DULT tracker"
    return tracker, name


def observations(data, adapter=0):
    found = {}
    for event in read_btsnoop(data, adapter):
        for mac, is_random, rssi, advert in parse_event(event):
            tracker, name = identify(advert)
            old = found.get(mac)
            if old:
                levels = [v for v in (old.rssi, rssi) if v is not None]
                rssi = max(levels) if levels else None
                tracker, name = tracker or old.tracker, name or old.name
            found[mac] = Observation(mac, "ble", "ble", rssi, name, tracker, is_random,
                                     transports=1)
    return list(found.values())


# -- capture ------------------------------------------------------------------

class BleSource(threading.Thread):
    def __init__(self, cfg, runtime_dir, pause):
        super().__init__(name="ble", daemon=True)
        self.adapter = cfg["adapter"]
        self.seconds = cfg["scan_seconds"]
        self.pause = pause
        self.capture = os.path.join(runtime_dir, "ble.btsnoop")
        self.stopping = threading.Event()
        self.lock = threading.Lock()
        self.pending = {}
        self.status = "starting"
        self.own_scan = False

    def drain(self):
        with self.lock:
            items, self.pending = list(self.pending.values()), {}
        return items

    def stop(self):
        self.stopping.set()
        if self.is_alive():
            self.join(timeout=10)

    def run(self):
        if not shutil.which("btmon"):
            self.status = "off: btmon not found"
            return
        while not self.stopping.is_set():
            try:
                self._cycle()
            except (OSError, subprocess.SubprocessError) as error:
                self.status = f"error: {error}"
                log.warning("BLE: %s", error)
            self.stopping.wait(self.pause)

    def _cycle(self):
        scanner = self._start_scan() if self.own_scan else None
        if self.own_scan and scanner is None:
            self.own_scan = False
            return
        try:
            data = self._record()
        finally:
            failed = scanner is not None and scanner.poll() not in (None, 0)
            _interrupt(scanner)
        found = observations(data, self.adapter)
        with self.lock:
            self.pending.update((item.mac, item) for item in found)
        if found:
            self.status = "running"     # the count is in status.json as ble_devices
        elif failed:
            self.status = "error: hcitool cannot scan"
            self.own_scan = False
        elif self.own_scan:
            self.status = "running, no advertisements"
        elif _succeeds(["blue5ctl", "status"]):
            self.status = "waiting: the blue5 service is not receiving BLE"
        elif not shutil.which("hcitool"):
            self.status = "no advertisements, and hcitool is missing"
        else:
            self.own_scan = True        # nobody else scans: do it from the next cycle
            self.status = "starting a passive scan"

    def _start_scan(self):
        name = f"hci{self.adapter}"
        if shutil.which("hciconfig"):
            result = subprocess.run(["hciconfig", name], capture_output=True, timeout=5)
            if result.returncode:
                self.status = f"no adapter {name}"
                return None
            if not re.search(rb"\bUP\b", result.stdout):
                subprocess.run(["hciconfig", name, "up"], capture_output=True, timeout=10)
        return subprocess.Popen(["hcitool", "-i", name, "lescan", "--passive", "--duplicates"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _record(self):
        try:
            os.unlink(self.capture)
        except FileNotFoundError:
            pass
        monitor = subprocess.Popen(["btmon", "-w", self.capture],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            self.stopping.wait(self.seconds)
            if monitor.poll() is not None:
                raise OSError(f"btmon exited (code {monitor.returncode})")
        finally:
            _interrupt(monitor)
        try:
            with open(self.capture, "rb") as handle:
                return handle.read()
        finally:
            os.unlink(self.capture)


def _interrupt(process):
    """SIGINT lets hcitool switch scanning off again."""
    if process is None or process.poll() is not None:
        return
    process.send_signal(signal.SIGINT)
    try:
        process.wait(timeout=3)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def _succeeds(command):
    try:
        return subprocess.run(command, capture_output=True, timeout=5).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False
