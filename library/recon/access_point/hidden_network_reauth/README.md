# Hidden Network Reauth

A payload for the Hak5 WiFi Pineapple Pager that goes after hidden networks. It lives under `recon/access_point`, so you run it from Recon on an access point you've selected, not from the main Payloads menu.

## The idea behind it

Hiding an SSID feels like it should help, but it doesn't buy you much. The name only gets stripped out of the beacon — it's still sitting right out in the open inside the association request every time a device reconnects. So if you can get a device to reconnect while you're listening on the right channel, you walk away with both the handshake and the name, and the network is yours to crack offline. This payload runs that whole sequence for you against a hidden AP.

## What it does when you run it

You select the hidden AP in Recon and kick this off. From there it:

- Checks that the AP is actually hidden first. If it isn't, it backs out — this one is only meant for hidden networks.
- Gives you a heads-up if the network looks like WPA3, or if nothing is connected to it, since neither of those is going to hand you a handshake.
- Asks how hard you want to hit it: a flat deauth of everything on the AP, a channel-switch (CSA) nudge, or both at once. Both is the default, and it's the one that shakes loose the clients that like to ignore a plain deauth.
- Pins the Pager to the AP's channel so it stops hopping around and sits there listening.
- Runs a full packet capture for the whole run. It has to be the full capture, not the trimmed-down one, so the association frame that carries the network name actually gets written to the file.
- Throws the reauth frames at every device on that AP across a few bursts, so whatever is connected drops and comes back.
- Stops the capture, puts the radio back to normal hopping, and runs everything through hcxpcapngtool.
- Tells you the truth at the end. It only reports success when the target AP's own handshake, with the name, actually made it into the file.

## Where to find it on the Pager

Recon → pick the hidden AP → **Targeted** → **Hidden Network Reauth**. It sits in there with the other targeted tools like EXAMINE and Channel Capture.

## What it leaves behind

Two time-stamped files land in the usual loot spots:

- `/root/loot/pcap/hidden_reauth-<timestamp>.pcap`
- `/root/loot/handshakes/hidden_reauth-<timestamp>.hc22000`

Both go out with your normal loot export and feed right into whatever you crack with. In the loot the network shows up under its real name, not "hidden." One thing worth knowing: the Recon screen itself may keep saying hidden the entire time, so trust the loot, not the screen.

## What it needs to work

- A WPA2 network with protected management frames (802.11w) turned off. WPA3 and PMF both throw out the deauth, and the Pager can't pull handshakes off WPA3 or 6 GHz regardless.
- At least one device connected to the AP. Nothing connected means there's nothing to knock off, which means no handshake.
- Nothing extra on the device — it only uses the Pager's own payload commands, and it's laid out the same way as Hak5's Channel Capture payload.

## Legal

This transmits deauthentication and disassociation frames and captures WPA handshakes. Only run it against networks you own or have written permission to test.
