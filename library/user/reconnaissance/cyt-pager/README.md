# CYT Pager

Warns you when the same Wi-Fi or Bluetooth device keeps appearing around you in different places. It runs on the WiFi Pineapple Pager itself and keeps watching in the background after you leave the payload.

It only listens: it transmits nothing to other devices, never connects to them, and uses what the Pager's own Recon and Bluetooth service already hear.

- **Author:** Matej Fabijanic
- **Category:** reconnaissance
- **Source, CYT Desk and full documentation:** <https://github.com/mfabijanic/cyt-pager>

## Requirements

- WiFi Pineapple Pager. Firmware 1.0.8 is the oldest with the menu it uses; it was tested with 2.0.0 and newer.
- Python 3.10 or newer. If it is missing, the payload offers to install it to the MMC with `opkg`, which needs internet access once.
- Recon and Bluetooth scanning turned on.
- Optional: GPS, from a receiver or from a phone with [GeoRelay](https://github.com/mfabijanic/georelay) or Mobile2GPS. Without it, places are told apart by the access points around you.

## First steps

1. Copy the folder `cyt-pager` to `/root/payloads/user/reconnaissance/` on the Pager.
2. Open **Payloads > reconnaissance > CYT Pager** and choose **Start detection**.
3. The first time you are at home, let it run for 15 minutes and choose **Learn surroundings**. Every fixed address in range then becomes known and no longer raises alerts. Do not do this anywhere you suspect you are being followed.

Detection does not start by itself after the Pager restarts.

## Menu

| Item | What it does |
|---|---|
| Status | Shows whether detection runs, the current place, GPS and recent alerts |
| Review alerts | Marks a device as known, or dismisses it for 6 hours |
| Start detection, Stop detection | Runs in the background until you stop it or the Pager restarts |
| Stop laptop API | Closes the connection that CYT Desk uses |
| Export | Saves the last 7 days to `/root/loot/cyt/` as CSV and JSON |
| Add known device | Adds an address that never raises an alert |
| Learn surroundings | Marks the devices of the last 15 minutes as known |

## When it warns

A device raises an alert, with vibration, when it was heard at three places in the last 6 hours, with at least 10 minutes between the first and the last time. For a recognized tracker (Apple Find My, Google Find Hub, Tile, Samsung SmartTag, DULT), two places are enough. It warns again only if the device turns up at yet another place.

An alert is a reason to check, not proof. Fellow passengers, or a colleague with the same route, look the same. **No alerts does not mean that nobody is following you:** devices that are off cannot be heard, and phones change their address.

## Settings

None are required. To change something, copy `config.example.json` to `/root/cyt/config.json`, edit it and restart detection. For example, `"min_places": 2` warns earlier and more often.

## Privacy

The history stays on the Pager, in `/root/cyt`, unless you copy it with CYT Desk or an export, and is deleted after 7 days. Exports in `/root/loot/cyt/` are not deleted. Both show where you have been, so treat them as private.

CYT Desk, the optional laptop application, starts an API on the Pager over SSH when it needs it. It listens on the loopback address only, every request needs a token, and it stops after 15 minutes without requests. It can also listen for a laptop on the USB-C cable, but only if you turn that on.

## Credits and licence

Inspired by [Chasing-Your-Tail-NG](https://github.com/ArgeliusLabs/Chasing-Your-Tail-NG) and the original [Chasing Your Tail](https://github.com/azmatt/chasing_your_tail). The states and rules follow `cyt_core` of the former; the code is new and was written for the Pager.

Copyright © 2026–2027 Matej Fabijanic. GNU General Public License, version 3; see `LICENSE`. It comes without any warranty. Use it only where the law allows you to receive and store this data.
