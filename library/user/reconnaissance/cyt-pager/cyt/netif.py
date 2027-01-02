"""Which network interface a client reached the Pager on.

The Pager uses 172.16.52.1 on the USB-C link and on its management Wi-Fi
access point alike, so the address alone does not say where a client is. The
kernel does: the ARP table names the interface of each neighbour, and for a
bridge the forwarding database names the port behind a MAC address.

The USB-C port is a USB-Ethernet chip inside the Pager, so on the Pager's side
it is a plain wired port (eth0 in br-lan). A wired physical interface is
therefore allowed; Wi-Fi and virtual interfaces never are. Anything that
cannot be worked out is refused, so the direct API stays closed rather than
open by mistake.
"""
import ipaddress
import os
import struct

FDB_ENTRY = struct.Struct("6sBBIBBH")      # struct __fdb_entry in linux/if_bridge.h
ARP_COMPLETE = 0x2


class Interfaces:
    def __init__(self, proc="/proc", sysfs="/sys/class/net"):
        self.proc = proc
        self.sysfs = sysfs

    def _read(self, *parts, mode="r"):
        try:
            with open(os.path.join(self.sysfs, *parts), mode) as handle:
                return handle.read()
        except OSError:
            return None

    def neighbours(self):
        """{ip: (device, mac)} of complete IPv4 ARP entries."""
        found = {}
        try:
            with open(os.path.join(self.proc, "net", "arp"), encoding="ascii") as handle:
                lines = handle.read().splitlines()[1:]
        except (OSError, UnicodeDecodeError):
            return found
        for line in lines:
            fields = line.split()
            if len(fields) < 6:
                continue
            try:
                flags = int(fields[2], 16)
            except ValueError:
                continue
            if flags & ARP_COMPLETE and fields[3] != "00:00:00:00:00:00":
                found[fields[0]] = (fields[5], fields[3].lower())
        return found

    def bridge_port(self, bridge, mac):
        """Name of the bridge port that MAC was last seen on, or None."""
        data = self._read(bridge, "brforward", mode="rb")
        try:
            names = os.listdir(os.path.join(self.sysfs, bridge, "brif"))
        except OSError:
            names = []
        ports = {}
        for name in names:
            text = self._read(bridge, "brif", name, "port_no")
            try:
                ports[int(text.strip(), 0)] = name
            except (AttributeError, ValueError):
                continue
        if not data:
            return None
        wanted = bytes.fromhex(mac.replace(":", ""))
        for offset in range(0, len(data) - FDB_ENTRY.size + 1, FDB_ENTRY.size):
            address, port_no, is_local, _, port_hi, _, _ = FDB_ENTRY.unpack_from(data, offset)
            if address == wanted and not is_local:
                return ports.get(port_hi << 8 | port_no)
        return None

    def interface_of(self, ip):
        """The interface a neighbour at ip is reached on, or None."""
        try:
            if ipaddress.ip_address(ip).version != 4:
                return None
        except ValueError:
            return None
        entry = self.neighbours().get(ip)
        if entry is None:
            return None
        device, mac = entry
        if os.path.isdir(os.path.join(self.sysfs, device, "bridge")):
            return self.bridge_port(device, mac)
        return device

    def kind(self, name):
        """('wired' | 'wireless' | 'other', reason) of an interface."""
        base = os.path.join(self.sysfs, name)
        if not os.path.isdir(base):
            return "other", "not found"
        if os.path.isdir(os.path.join(base, "wireless")) or \
                os.path.exists(os.path.join(base, "phy80211")):
            return "wireless", "Wi-Fi interface"
        if not os.path.exists(os.path.join(base, "device")):
            return "other", "virtual interface"
        return "wired", "wired network device (USB-C cable)"

    def check(self, ip, names=()):
        """(allowed, interface, reason) for a client at ip."""
        name = self.interface_of(ip)
        if name is None:
            return False, None, "interface unknown"
        if names:
            if name in names:
                return True, name, "listed in api.direct_interfaces"
            return False, name, "not listed in api.direct_interfaces"
        kind, reason = self.kind(name)
        return kind == "wired", name, reason

    def report(self, names=()):
        """Lines for diag: every interface and every neighbour's interface,
        without addresses."""
        lines = []
        try:
            entries = sorted(os.listdir(self.sysfs))
        except OSError:
            entries = []
        for name in entries:
            if name == "lo":
                continue
            kind, reason = self.kind(name)
            bridge = os.path.isdir(os.path.join(self.sysfs, name, "bridge"))
            if names:
                verdict = "allowed (listed)" if name in names else "refused (not listed)"
            else:
                verdict = "allowed (cable)" if kind == "wired" else "refused"
            lines.append(f"interface {name}: {'bridge' if bridge else reason}"
                         + ("" if bridge else f", direct API {verdict}"))
        counts = {}
        for ip in self.neighbours():
            allowed, name, reason = self.check(ip, names)
            key = (name or "unknown", allowed, reason)
            counts[key] = counts.get(key, 0) + 1
        for (name, allowed, reason), count in sorted(counts.items()):
            lines.append(f"clients on {name}: {count}, direct API "
                         f"{'allowed' if allowed else 'refused'} ({reason})")
        if not lines:
            lines.append("no network interfaces found")
        return lines


def ssh_client_link(environ=None, interfaces=None, names=()):
    """{"link": wired | wireless | other | unknown, "interface": name} for the SSH
    client this process runs for, from SSH_CONNECTION ("client_ip port server_ip port").
    An interface in names (api.direct_interfaces) counts as the cable."""
    environ = os.environ if environ is None else environ
    fields = environ.get("SSH_CONNECTION", "").split()
    if not fields:
        return {"link": "unknown", "interface": None}
    interfaces = interfaces or Interfaces()
    name = interfaces.interface_of(fields[0])
    if name is None:
        return {"link": "unknown", "interface": None}
    if names:
        return {"link": "wired" if name in names else interfaces.kind(name)[0],
                "interface": name}
    return {"link": interfaces.kind(name)[0], "interface": name}
