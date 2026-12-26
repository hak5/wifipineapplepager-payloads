# LLDP Port Info

Plug a USB Ethernet adapter into a wall jack or switch port and the Pager tells you which switch and port it lands on, read from the switch's own LLDP (or Cisco CDP) announcement.

It is listen-only: the payload never transmits a frame.

## What it shows

- Switch name and port, plus the port description if the switch sends one
- VLAN (PVID / native VLAN) and VLAN names
- Management IP, chassis ID, source MAC, platform, capabilities
- The IP address the port handed the Pager, if any
- A `Match:` line saying how sure it is that this is the device on the other end of the cable

## Requirements

- A USB Ethernet adapter in the Pager's USB-A port (it shows up as `eth1`)
- Nothing to install: it only uses `tcpdump`, which ships with the firmware

If no adapter is found, the payload offers to listen on the USB-C port (`eth0`) instead.

## How it picks the right device

LLDP sent to `01:80:c2:00:00:0e` ("nearest bridge") is not forwarded by a standards-following switch, so it can only come from the device on the other end of the cable. CDP is different: switches that don't speak CDP flood it like any other multicast, so a CDP frame may come from a device several switches away.

The payload therefore collects frames for a while and ranks the senders:

| Sender | Score |
|---|---|
| LLDP to the nearest-bridge address | 100 |
| Other LLDP | 60 |
| CDP | 30 |
| Advertises Bridge/Switch capability | +10 |

The best one is shown in full and the rest are listed as `Also heard`. It warns when only CDP was heard, and when several devices answer as direct neighbors (usually an unmanaged switch or hub in between).

Listening stops a few seconds after a direct LLDP neighbor answers, or after `LISTEN_SECONDS` if none does.

## Options

Set at the top of `payload.sh`:

| Option | Default | Meaning |
|---|---|---|
| `IFACE` | empty | Interface to listen on. Empty auto-detects, preferring the USB adapter |
| `LISTEN_SECONDS` | `65` | Longest time to listen (LLDP is sent every 30 s by default, CDP every 60 s) |
| `SETTLE_SECONDS` | `3` | Keep listening this long after the direct neighbor answers |
| `FULL_LISTEN` | `0` | `1` always listens the whole window, to find every talker |
| `LINK_WAIT_SECONDS` | `10` | How long to wait for the port to link up |
| `MAX_FRAMES` | `200` | Safety cap on captured frames |
| `LOOT_DIR` | `/root/loot/lldp` | Where results are saved |
| `SAVE_LOOT` | `1` | `1` keeps a `.txt` summary and the raw `.pcap`, `0` keeps nothing |

## Loot

Each run saves `<timestamp>_<switch>_<port>.txt` and the matching `.pcap` to `/root/loot/lldp/`.

To decode a saved capture again over SSH:

```
/root/payloads/user/reconnaissance/LLDP_Port_Info/payload.sh --parse /root/loot/lldp/<file>.pcap
```

## LED and feedback

- `SETUP` while listening, `FINISH` plus a vibrate on a result
- `FAIL` when there is no link, or nothing was heard (with the `warning` ringtone)
