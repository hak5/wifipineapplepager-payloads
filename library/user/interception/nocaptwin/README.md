# 🔥 No Cap Twin

Evil-twin herd-and-MITM for the **Hak5 WiFi Pineapple Pager**.

Clone the target AP, deauth every client onto your twin, pin them there so they can't crawl back, then relay their traffic through a real uplink and capture the lot.

![No Cap Twin — MITM live on the Pager](screenshots/06-gotcha-mitm.png)

## What it does

- **Clones** the recon-selected 2.4GHz AP (SSID + PSK) as a twin.
- **Herds** every client over — broadcast + per-client deauth from an AP-free injector radio.
- **Pins** them — steady targeted deauth keeps the real AP locked out, so nobody roams back.
- **MITMs** everyone — real uplink to the target AP, NAT the whole twin out through it, full-packet capture on `br-lan`.
- **Self-heals** on launch — kills any prior run + leftover state so two instances never collide.

## Radios

Two radios, one job each. A monitor can't inject while an AP shares its radio, so the twin and the injector never touch.

| Radio | Job |
|-------|-----|
| `radio0` | twin AP + uplink STA |
| `radio1` | injector — deauth / pin |

## Run it

1. Recon → pick a 2.4GHz WPA2 target.
2. Arm `🔥NoCapTwin All Pcaps`.
3. Drop the PSK, confirm.

Everything reverts on exit — twin down, radios / filters / recon restored, uplink un-spoofed.

## Screens

| | |
|---|---|
| ![](screenshots/02-confirm.png) | ![](screenshots/04-twin-up.png) |
| ![](screenshots/05-deauth.png) | ![](screenshots/07-pinning.png) |

## Loot

`/root/loot/eviltwin_radio1/`

- `*.pcap` — full capture on `br-lan`. Pull it to Wireshark.
- `*.db` — live DNS log + client table.

## Notes

- Twin runs at max TX (23 dBm). It still has to out-shout the real AP **at the client** — keep the Pager close to your targets or nothing lands.
- Uplink shares `radio0` with the twin (only two radios on the box), so under heavy throughput it can blip and reassociate (~1s). The pin keeps the victim on you through it.
- 2.4GHz WPA2/WPA only. Open twin works; WPA3-only targets get knocked down to WPA2.

## Disclaimer

For authorized testing on networks you own or have written permission to hit. What you do with it is on you.

---
**B3SK4R**
