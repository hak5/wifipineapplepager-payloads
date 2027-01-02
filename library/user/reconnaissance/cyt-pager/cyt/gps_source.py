"""Where the Pager's GPS position comes from: a phone or a GPS receiver.

The firmware reads one selected device. A receiver is a serial port. A program
for phones (see phone_gps) creates a pseudo-terminal, selects it, and fills it with
what the phone sends to its HTTPS server. Only the kind of source is reported, never
the phone's address.
"""
import ipaddress
import os
import struct
import subprocess

from .netif import Interfaces
from .phone_gps import SOURCES, processes

ESTABLISHED = "01"


def _setting(name):
    try:
        return subprocess.run(["uci", "-q", "get", name], capture_output=True, text=True,
                              timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def selected_device():
    """The same rule as in the firmware's GPS_LIST: gpsd is disabled when pineapd
    reads the GPS directly."""
    if _setting("gpsd.core.enabled") == "0":
        return _setting("pineapd.@pineapd[0].gpsdevice")
    return _setting("gpsd.core.device")


def _address(text):
    """An address from /proc/net/tcp*: 32-bit words in the byte order of the CPU."""
    words = [int(text[i:i + 8], 16) for i in range(0, len(text), 8)]
    address = ipaddress.ip_address(struct.pack(f"={len(words)}I", *words))
    return str(getattr(address, "ipv4_mapped", None) or address)


def _clients(port, proc):
    """Addresses with an open connection to a local TCP port."""
    found = set()
    for name in ("tcp", "tcp6"):
        try:
            with open(os.path.join(proc, "net", name), encoding="ascii") as handle:
                lines = handle.read().splitlines()[1:]
        except OSError:
            continue
        for line in lines:
            _, local, remote, state = line.split()[:4]
            if state == ESTABLISHED and int(local.rpartition(":")[2], 16) == port:
                found.add(_address(remote.rpartition(":")[0]))
    return found


def gps_source(interfaces=None):
    """{"kind": "device"} for a receiver, {"kind", "name"} for a program for phones,
    or None if unknown. Mobile2GPS also has a "link": "wired", "wireless", or None
    while no phone is connected or clients on different kinds of interfaces are."""
    device = selected_device()
    if device.startswith(("/dev/tty", "/dev/serial/")):
        return {"kind": "device"} if os.path.exists(device) else None
    interfaces = interfaces or Interfaces()
    if not device.startswith("/dev/pts/"):
        return None
    found = next((source for source in SOURCES if processes(source.process, interfaces.proc)), None)
    if not found:
        return None
    result = {"kind": found.kind, "name": found.name}
    if found.port:
        links = set()
        for address in _clients(found.port, interfaces.proc):
            name = interfaces.interface_of(address)
            links.add(interfaces.kind(name)[0] if name else None)
        link = links.pop() if len(links) == 1 else None
        result["link"] = link if link in ("wired", "wireless") else None
    return result
