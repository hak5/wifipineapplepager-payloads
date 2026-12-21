# Hidden Network Reauth

A payload for the Hak5 WiFi Pineapple Pager that goes after hidden networks. It lives under `recon/access_point`, so you run it from Recon on an access point you've selected, not from the main Payloads menu.

## The idea behind it

Hiding an SSID feels like it should help, but it doesn't buy you much. The name only gets stripped out of the beacon — it's still sitting right out in the open inside the probe responses and the association requests every time a device reconnects. So if you can get a device to reconnect while you're listening on the right channel, you walk away with both the handshake and the name, and the network is yours to crack offline. This payload runs that whole sequence for you against a hidden AP.

## What it does when you run it

You select the hidden AP in Recon and kick this off. From there it:

- Checks that the AP is actually hidden first. If it isn't, it backs out — this one is only meant for hidden networks.
- Gives you a heads-up if the network looks like WPA3, or if nothing is connected to it, since neither of those is going to hand you a handshake.
- Asks how hard you want to hit it, most effective first: **Combined** (deauth-all + channel-switch, the default), **Deauth all clients**, or **Channel-Switch (CSA)**. Combined is the one that shakes loose the clients that ignore a plain deauth. The deauth uses Hak5's own `PINEAPPLE_DEAUTH_CLIENT_ALL` and `PINEAPPLE_DEAUTH_CLIENT_CSA` commands.
- Pins the Pager to the AP's channel so it stops hopping around and sits there listening.
- Runs a full packet capture for the whole run. It has to be the full capture, not the trimmed-down one, so the association/probe frames that carry the network name actually get written to the file.
- Throws the reauth frames at every device on that AP across a few bursts, so whatever is connected drops and comes back.
- Stops the capture, puts the radio back to normal hopping, and runs everything through hcxpcapngtool.
- Pulls the hidden network's real name out of the capture and tells you plainly what it got — the decloaked name, and whether a handshake came with it.

## What it tells you at the end

It always reports the decloaked name if the capture revealed it, then the handshake outcome:

- **Name + crackable handshake:** `Hidden network name discovered: <name>` / `Handshake collected: CRACKABLE` — a full 4-way (or PMKID) for the target landed in the 22000 file, ready to crack.
- **Name + partial handshake:** `Hidden network name discovered: <name>` / `Handshake collected: PARTIAL` — EAPOL frames showed up but not a complete, crackable pair yet. Re-run while the client is active to finish it.
- **Name, no handshake:** `Hidden network AP name found: <name>` / `No handshake collected` — it decloaked the network but no device completed a reconnect in the window. Make sure a client is connected and run again.
- **No name, no handshake:** `Hidden SSID not decloaked and no handshake captured` — nothing to work with; confirm a client is on the AP and retry.

Getting the name but no handshake is a normal, useful result — decloaking the SSID and capturing a handshake are two separate things, and the name alone is still worth having.

## Where to find it on the Pager

Recon → pick the hidden AP → **Targeted** → **Hidden Network Reauth**. It sits in there with the other targeted tools like EXAMINE and Channel Capture.

## What it leaves behind

Time-stamped files land in the usual loot spots:

- `/root/loot/pcap/hidden_reauth-<timestamp>.pcap` — the full capture (kept even when no handshake, so you still have the decloak evidence)
- `/root/loot/handshakes/hidden_reauth-<timestamp>.hc22000` — written only when a crackable handshake was captured

Both go out with your normal loot export and feed right into whatever you crack with. In the loot the network shows up under its real name, not "hidden." One thing worth knowing: the Recon screen itself may keep saying hidden the entire time, so trust the payload's result and the loot, not the Recon screen.

## What it needs to work

- A WPA2 network with protected management frames (802.11w) turned off. WPA3 and PMF both throw out the deauth, and the Pager can't pull handshakes off WPA3 or 6 GHz regardless.
- At least one device connected to the AP. Nothing connected means there's nothing to knock off, which means no handshake (you may still get the name from probe traffic).
- Nothing extra on the device — it only uses the Pager's own payload commands, and the capture is laid out the same way as Hak5's Channel Capture payload. It also uses `tcpdump` and `hcxpcapngtool`, which ship on the Pager.

## Legal

This transmits deauthentication and disassociation frames and captures WPA handshakes. Only run it against networks you own or have written permission to test.
