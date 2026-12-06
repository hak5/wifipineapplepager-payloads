"""Wi-Fi on the Pager: every frame the Pager's monitor radio hears, read in a process of its own.

PineAP keeps wlan1mon in monitor mode and hops it across 2.4, 5 and 6 GHz. While PineAP hops, Quartermaster only
reads and never changes the channel. When the radio is down, or stays on one channel because PineAP is off or not
hopping, Quartermaster brings it up and hops it itself, coming back to 2.4 GHz channels 1, 6 and 11 most often.
Beacons and probe responses become the same network records an `iw` scan gives; probe requests, disconnect floods
and evil twin clashes go to Drive Alerts and Recon, as Deep scan does on the CardputerZero.
"""

import ctypes
import json
import multiprocessing
import os
import re
import socket
import struct
import subprocess
import threading
import time

from quartermaster import faults, monitor

INTERFACE = "wlan1mon"
ETH_P_ALL = 0x0003
LABEL = "Pager radio (PineAP monitor)"


SO_ATTACH_FILTER, SO_DETACH_FILTER = 26, 27
QUIET_SECONDS = 15.0
SYS_NET = "/sys/class/net"
SYS_PHY = "/sys/class/ieee80211"
MARKER = "/tmp/quartermaster-wlan1mon"
FREQ_LINE = re.compile(r"channel \d+ \((\d+) MHz\)")
MAIN = (2412, 2437, 2462)
DWELL = 0.25
OTHERS_EACH_ROUND = 6
FAST = 200
CHANNEL_LINE = re.compile(r"\*\s+(\d+)(?:\.\d+)?\s+MHz\s+\[(\d+)\](.*)")
FALLBACK = tuple(range(2412, 2473, 5)) + (5180, 5200, 5220, 5240, 5260, 5280, 5300, 5320, 5500, 5520, 5540, 5560,
                                          5580, 5600, 5620, 5640, 5660, 5680, 5700, 5720, 5745, 5765, 5785, 5805,
                                          5825) + tuple(5975 + 80 * i for i in range(15))
KEEP_BYTES = 4096
LD_B_ABS, LD_B_IND, LD_W_IND, TAX = 0x30, 0x50, 0x40, 0x07
AND_K, JEQ_K, RET_K = 0x54, 0x15, 0x06
OUIS = sorted(monitor.FLOCK_OUIS)


def program(ouis=OUIS):
    """Kernel filter: beacons, probe responses, deauthentications and disassociations, and any other management or
    data frame only when an address is one of the Flock prefixes.

    The frame reader looks at nothing else, so the rest are dropped before they reach Python. A radiotap header of 256 bytes or more is passed on
    for the reader to judge."""
    head = [(LD_B_ABS, 3), (JEQ_K, 0, "go", "keep"), ("go",), (LD_B_ABS, 2), (TAX, 0), (LD_B_IND, 0),
            (JEQ_K, 0x80, "keep", None), (JEQ_K, 0x50, "keep", None), (JEQ_K, 0xC0, "keep", None),
            (JEQ_K, 0xA0, "keep", None), (AND_K, 0x0C), (JEQ_K, 0x04, "drop", None), (JEQ_K, 0x0C, "drop", "addr2"),
            ("addr2",)]
    for at in (10, 4, 16):
        head.append((LD_W_IND, at))
        head.append((AND_K, 0xFFFFFF00))
        for oui in ouis:
            head.append((JEQ_K, oui << 8, "keep", None))
    head += [("drop",), (RET_K, 0), ("keep",), (RET_K, KEEP_BYTES)]
    labels, code = {}, []
    for item in head:
        if len(item) == 1:
            labels[item[0]] = len(code)
        else:
            code.append(item)
    out = []
    for i, item in enumerate(code):
        op, k = item[0], item[1]
        jt = jf = 0
        if op == JEQ_K:
            jt = labels[item[2]] - i - 1 if item[2] else 0
            jf = labels[item[3]] - i - 1 if item[3] else 0
            if not 0 <= jt <= 255 or not 0 <= jf <= 255:
                raise ValueError("filter jump too far")
        out.append((op, jt, jf, k & 0xFFFFFFFF))
    return out


def attach(sock, code=None):
    code = code or program()
    raw = b"".join(struct.pack("HBBI", *ins) for ins in code)
    buffer = ctypes.create_string_buffer(raw, len(raw))
    fprog = struct.pack("HL", len(code), ctypes.addressof(buffer))
    sock.setsockopt(socket.SOL_SOCKET, SO_ATTACH_FILTER, fprog)
    return buffer


def run(code, packet):
    a = x = 0
    pc = 0
    while True:
        op, jt, jf, k = code[pc]
        pc += 1
        try:
            if op == LD_B_ABS:
                a = packet[k]
            elif op == TAX:
                x = a
            elif op == LD_B_IND:
                a = packet[x + k]
            elif op == LD_W_IND:
                a = struct.unpack(">I", packet[x + k:x + k + 4])[0]
            elif op == AND_K:
                a &= k
            elif op == JEQ_K:
                pc += jt if a == k else jf
            elif op == RET_K:
                return k
        except (IndexError, struct.error):
            return 0


def present(interface=INTERFACE, net=SYS_NET):
    return os.path.isdir(os.path.join(net, interface))


def is_up(interface=INTERFACE, net=SYS_NET):
    try:
        with open(os.path.join(net, interface, "flags")) as f:
            return bool(int(f.read().strip(), 16) & 1)
    except (OSError, ValueError):
        return False


def phy_of(interface=INTERFACE, net=SYS_NET):
    link = os.path.join(net, interface, "phy80211")
    return os.path.basename(os.path.realpath(link)) if os.path.exists(link) else ""


def pager_phy(phys=SYS_PHY):
    """The phy of the Pager's own MT7921 radio, for when wlan1mon has to be made again."""
    try:
        names = sorted(os.listdir(phys))
    except OSError:
        return ""
    for name in names:
        driver = os.path.basename(os.path.realpath(os.path.join(phys, name, "device", "driver")))
        if driver.startswith("mt7921"):
            return name
    return ""


def note(line, marker=MARKER):
    """Write down a change to the radio, so that it is put back on exit, even by payload.sh after a crash."""
    try:
        with open(marker, "a") as f:
            f.write(line + "\n")
    except OSError:
        pass


def wake(interface=INTERFACE, run=subprocess.run, net=SYS_NET, phys=SYS_PHY, marker=MARKER):
    """Make sure the monitor radio is there and up. Returns "" when it is, or why not."""
    def call(*argv):
        try:
            return run(list(argv), capture_output=True, timeout=10).returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False
    if not present(interface, net):
        phy = pager_phy(phys)
        if not phy or not call("iw", "phy", phy, "interface", "add", interface, "type", "monitor"):
            return "%s is not there. Turn on PineAP or Recon on the Pager." % interface
        note("made %s" % interface, marker)
    if not is_up(interface, net):
        if not call("ip", "link", "set", "dev", interface, "up"):
            return "%s is down and could not be brought up." % interface
        note("raised %s" % interface, marker)
    return ""


def restore(run=subprocess.run, marker=MARKER):
    """Put the radio back as Quartermaster found it: its channel, down again, or gone again."""
    try:
        with open(marker) as f:
            lines = [line.split() for line in f if line.strip()]
    except OSError:
        return
    first = {}
    for words in lines:
        if len(words) >= 2:
            first.setdefault(words[0], words)
    commands = []
    if "pineap" in first and len(first["pineap"]) == 4:
        _, interface, rate, channel = first["pineap"]
        words = {"200": ["HOP", "fast"], "1000": ["HOP", "slow"]}.get(rate, ["CHANNEL", channel])
        commands.append(["_pineap", "INTERFACE", "SET", interface] + words)
    if "made" in first:
        commands.append(["iw", "dev", first["made"][1], "del"])
    else:
        if "freq" in first and len(first["freq"]) == 3:
            commands.append(["iw", "dev", first["freq"][1], "set", "freq", first["freq"][2]])
        if "raised" in first:
            commands.append(["ip", "link", "set", "dev", first["raised"][1], "down"])
    for argv in commands:
        try:
            run(argv, capture_output=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            pass
    try:
        os.remove(marker)
    except OSError:
        pass


def channel_plan(phy, run=subprocess.run):
    """Every frequency the radio can listen on: all of 2.4 and 5 GHz, and the 15 main 6 GHz channels."""
    found = []
    try:
        out = run(["iw", "phy", phy, "info"], capture_output=True, text=True, timeout=10).stdout if phy else ""
    except (OSError, subprocess.SubprocessError):
        out = ""
    for line in out.splitlines():
        match = CHANNEL_LINE.search(line)
        if not match or "disabled" in match.group(3):
            continue
        mhz, channel = int(match.group(1)), int(match.group(2))
        if mhz > 5925 and (channel - 5) % 16:
            continue
        if mhz not in found:
            found.append(mhz)
    return found or list(FALLBACK)


def rounds(plan, others_each=OTHERS_EACH_ROUND):
    """The order to listen in: 1, 6 and 11 every round, then the next few of the rest in turn."""
    main = [f for f in MAIN if f in plan]
    rest = [f for f in plan if f not in main]
    at = 0
    while True:
        step = rest[at:at + others_each]
        if len(step) < others_each and rest:
            step += rest[:others_each - len(step)]
        at = (at + others_each) % len(rest) if rest else 0
        yield main + step


def count_frames(interface=INTERFACE, seconds=3.0):
    try:
        sock = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(ETH_P_ALL))
        sock.bind((interface, 0))
    except OSError:
        return 0
    sock.settimeout(0.2)
    count, deadline = 0, time.monotonic() + seconds
    with sock:
        while time.monotonic() < deadline:
            try:
                sock.recv(4096)
                count += 1
            except OSError:
                pass
    return count


def pineap_state(data, interface=INTERFACE):
    """(hop rate, channel) of the interface in PineAP's interface list, wherever it sits in the JSON."""
    stack = [(data, None)]
    while stack:
        value, key = stack.pop()
        if isinstance(value, list):
            stack.extend((item, None) for item in reversed(value))
        elif isinstance(value, dict):
            names = {value.get(k) for k in ("interface", "iface", "ifname", "name", "device")} | {key}
            if interface in names:
                rate = next((value[k] for k in ("hoprate", "hop_rate", "hopRate") if k in value), None)
                try:
                    return int(rate), int(value.get("channel") or 0)
                except (TypeError, ValueError):
                    return None
            stack.extend((item, k) for k, item in reversed(list(value.items())))
    return None


class Hopper:
    """Hops the monitor radio when nobody else does: PineAP off, set to one channel, or not hopping."""

    def __init__(self, interface=INTERFACE, run=subprocess.run, dwell=DWELL):
        self.interface, self.run, self.dwell = interface, run, dwell
        self.hopping = False
        self.plan = []
        self.freq = None

    def pineap(self):
        """(hop rate in ms, channel) PineAP has for the radio, or None when PineAP does not answer.

        A hop rate of 200 is PineAP's fast hopping, 1000 slow, and 0 one fixed channel."""
        try:
            done = self.run(["_pineap", "INTERFACE", "LIST", "format=json"], capture_output=True, text=True,
                            timeout=10)
            return pineap_state(json.loads(done.stdout), self.interface) if done.returncode == 0 else None
        except (OSError, subprocess.SubprocessError, ValueError):
            return None

    def pineap_set(self, *words):
        try:
            return self.run(["_pineap", "INTERFACE", "SET", self.interface] + list(words), capture_output=True,
                            timeout=10).returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False

    def take(self, marker=MARKER):
        """Have PineAP hop fast across every band, and note how it was so it is put back. True when PineAP hops."""
        state = self.pineap()
        if state is None:
            return False
        rate, channel = state
        if rate == FAST:
            return True
        note("pineap %s %d %d" % (self.interface, rate, channel), marker)
        return self.pineap_set("HOP", "fast")

    def tune(self, mhz):
        try:
            done = self.run(["iw", "dev", self.interface, "set", "freq", str(mhz)], capture_output=True, timeout=5)
        except (OSError, subprocess.SubprocessError):
            return False
        if done.returncode == 0:
            self.freq = mhz
        return done.returncode == 0

    def current(self):
        try:
            out = self.run(["iw", "dev", self.interface, "info"], capture_output=True, text=True, timeout=5).stdout
        except (OSError, subprocess.SubprocessError):
            return None
        match = FREQ_LINE.search(out or "")
        return int(match.group(1)) if match else None

    def hop(self, stopped, marker=MARKER):
        self.hopping = True
        found = self.current()
        if found:
            note("freq %s %d" % (self.interface, found), marker)
        self.plan = channel_plan(phy_of(self.interface), self.run)
        for step in rounds(self.plan):
            for mhz in step:
                if stopped.is_set():
                    return
                self.tune(mhz)
                stopped.wait(self.dwell)


def adapter(interface=INTERFACE):
    return {"interface": interface, "label": LABEL, "bands": ["2.4", "5", "6"], "band_label": "2.4/5/6 GHz",
            "usb_id": "", "driver": "mt7921u", "phy": phy_of(interface), "product": "", "chipset": "MT7921AU",
            "monitor": True, "mac": "", "autosuspend": "", "external": False, "type": "803", "pager": True}


def capture(outbox, interface, rssi_step, opener=None):
    try:
        os.nice(10)
    except OSError:
        pass
    try:
        sock = opener() if opener else socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(ETH_P_ALL))
        if not opener:
            try:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 20)
            except OSError:
                pass
            sock.bind((interface, 0))
            try:
                attach(sock)
            except (OSError, ValueError):
                pass
        sock.settimeout(0.2)
    except OSError as exc:
        outbox.send(("error", "Cannot read %s: %s" % (interface, exc)))
        return
    worker = monitor.Worker(interface, rssi_step)
    filtered, started = not opener, time.monotonic()
    while True:
        try:
            raw = sock.recv(4096)
        except socket.timeout:
            raw = None
        except OSError as exc:
            outbox.send(("error", "%s stopped: %s" % (interface, exc)))
            return
        now = time.monotonic()
        if raw:
            filtered = False
        elif filtered and now - started > QUIET_SECONDS:
            filtered = False
            try:
                sock.setsockopt(socket.SOL_SOCKET, SO_DETACH_FILTER, 0)
            except OSError:
                pass
        try:
            if raw:
                for event in worker.feed(raw, now):
                    outbox.send(event)
            networks = worker.tick(now)
            if networks:
                outbox.send(("networks", networks))
            found = worker.stats(now)
            if found is not None:
                outbox.send(("stats", found))
        except (EOFError, BrokenPipeError):
            return


class PagerListen:
    """Stands where Deep scan stands in a wardrive or in Recon, with the Pager's monitor radio as its listener."""

    def __init__(self, cfg, interface=INTERFACE, process=None):
        self.cfg = cfg
        self.interface = interface
        self.process_factory = process
        self.state, self.detail, self.error = "off", "", ""
        self.monitor = None
        self.vif = interface
        self.sinks = {}
        self.stats = {}
        self.counts = {"flock": 0, "deauth": 0, "networks": 0}
        self.roles = {}
        self.tuning = {}
        self.listeners = {}
        self.paused, self.joining = set(), {}
        self.level, self.all_mode, self.cap, self.dropped, self.joined = 0, False, 1, 0, 0
        self._proc = self._outbox = None
        self._stop = threading.Event()
        self._thread = self._hop_thread = None
        self.hopper = Hopper(interface)
        self.waker, self.restorer = wake, restore

    def open(self):
        why = "" if present(self.interface) else "%s is not there. Turn on PineAP or Recon on the Pager." % self.interface
        if why:
            self.state, self.detail, self.error = "unavailable", why, why
            return False
        self.state, self.error = "ready", ""
        return True

    def plan_roles(self, adapters, nodes=()):
        self.roles = {"monitor": adapter(self.interface), "reasons": {}}
        return [a for a in adapters if a["interface"] != self.interface]

    def start(self, wifi_sink, frame_sink=None, deauth_sink=None, clash_sink=None):
        self.sinks = {"networks": wifi_sink, "frame": frame_sink, "deauth": deauth_sink, "clash": clash_sink}
        self.monitor = dict(adapter(self.interface), original=self.interface, role="monitor")
        self.listeners = {self.interface: {"adapter": adapter(self.interface), "original": self.interface}}
        self._stop.clear()
        if self.process_factory:
            self._proc, self._outbox = self.process_factory(self.interface, self.cfg.get("rssi_step", 4))
        else:
            context = multiprocessing.get_context("fork")
            self._outbox, writer = context.Pipe(duplex=False)
            self._proc = context.Process(target=capture, args=(writer, self.interface, self.cfg.get("rssi_step", 4)),
                                         daemon=True, name="pager-listen")
            self._proc.start()
            writer.close()
        self.state = "listening"
        self._thread = threading.Thread(target=self._dispatch, daemon=True, name="pager-listen-dispatch")
        self._thread.start()
        self._hop_thread = threading.Thread(target=self._channels, daemon=True, name="pager-listen-hop")
        self._hop_thread.start()
        return True

    def _channels(self):
        """PineAP hops the radio fast across 2.4, 5 and 6 GHz. Quartermaster never tunes the radio itself."""
        self.hopper.take()

    def _dispatch(self):
        while not self._stop.is_set():
            try:
                if not self._outbox.poll(0.5):
                    continue
                kind, payload = self._outbox.recv()
            except (EOFError, OSError, ValueError):
                if not self._stop.is_set():
                    self.error = "The Pager radio stopped sending frames."
                    self.state = "stopped"
                return
            try:
                self.handle(kind, payload)
            except Exception:
                faults.note("Pager radio")

    def handle(self, kind, payload):
        if kind == "error":
            self.error, self.state = payload, "stopped"
            return
        if kind == "stats":
            self.stats = payload
            return
        if kind == "frame":
            self.counts["flock"] += 1
        elif kind == "deauth":
            self.counts["deauth"] += 1
        elif kind == "networks":
            self.counts["networks"] += len(payload)
        sink = self.sinks.get(kind)
        if sink is None:
            return
        if kind == "networks":
            sink(payload, self.monitor)
        else:
            sink(payload)

    def managed(self, adapters):
        return [a for a in adapters if a["interface"] != self.interface and not a.get("pager")]

    def tune(self, adapters):
        pass

    def scanners(self, adapters):
        return adapters

    def follow(self, adapters, present_now=None, nodes=None, held=()):
        return self.managed(adapters)

    def watched(self):
        return []

    def moving(self):
        return set()

    def ease(self, name):
        return False

    def forget(self, name):
        pass

    def shed(self, why=""):
        return None

    def radio_status(self):
        return [{"interface": self.interface, "method": "monitor", "sweeps": 0, "sweep_seconds": None,
                 "error": self.error, "label": LABEL, "bands": ["2.4", "5", "6"],
                 "frames_per_s": self.stats.get("frames_per_s"), "flock": self.counts["flock"],
                 "original": self.interface, "channels": len(self.stats.get("channels", {}))}]

    def stop(self):
        self._stop.set()
        hopping, self._hop_thread = self._hop_thread, None
        if hopping is not None:
            hopping.join(2)
        self.restorer()
        proc, self._proc = self._proc, None
        if proc is not None:
            try:
                proc.terminate()
                proc.join(2)
            except (OSError, AttributeError):
                pass
        if self._outbox is not None:
            try:
                self._outbox.close()
            except OSError:
                pass
        self.state = "off"
        self.listeners = {}

    def status(self):
        listeners = [{"interface": self.interface, "original": self.interface, "label": LABEL,
                      "bands": ["2.4", "5", "6"], "channels": len(self.stats.get("channels", {}))}] \
            if self.listeners else []
        return {"state": self.state, "detail": self.detail, "monitor": self.monitor, "vif": self.vif,
                "reasons": {}, "unavailable": "", "stats": dict(self.stats), "counts": dict(self.counts),
                "error": self.error, "tuning": {}, "plan": "own" if self.hopper.hopping else "pineap", "level": 0, "all": False,
                "listeners": listeners, "cap": 1, "paused": [], "joining": [], "dropped": 0, "joined": 0}
