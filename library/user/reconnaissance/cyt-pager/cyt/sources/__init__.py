"""Observation sources. Both are strictly receive-only."""
from typing import NamedTuple, Optional


class Observation(NamedTuple):
    """One device heard during one polling interval."""
    mac: str                    # AA:BB:CC:DD:EE:FF
    kind: str                   # 'wifi' or 'ble', which stands for all of Bluetooth
    role: str                   # 'ap', 'client' or 'ble'
    rssi: Optional[int] = None
    name: str = ""              # beaconed SSID or Bluetooth name
    tracker: str = ""           # tracker family, if recognised
    randomized: bool = False
    bands: int = 0              # access points: 1 = 2.4 GHz, 2 = 5 GHz, 4 = 6 GHz, added up
    transports: int = 0         # Bluetooth: 1 = LE, 2 = Classic, 3 = both, 0 = not recorded
    # For display only; None if unknown. packets and rssi_avg are those of the scan it was last in.
    channel: Optional[int] = None
    security: Optional[int] = None      # access points: 0 = open, 2 = WEP, 4 = WPA, 8 = WPA2, 16 = WPA3
    packets: Optional[int] = None
    rssi_avg: Optional[int] = None      # Bluetooth
    clients: Optional[int] = None       # access points: heard just now, and during the whole scan
    clients_seen: Optional[int] = None
