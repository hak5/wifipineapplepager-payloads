# Evil WPA Setup

Sets up the Pager's Evil WPA attack from one menu, instead of clicking through
PineAP > Evil WPA, Open AP, and SSID Pool by hand.

Pick a target, set the options, and it turns on a WPA access point on `wlan0wpa` and
leaves it running. Close the payload and the AP stays up. Turn it off in Settings when
you're done. While it's on, handshakes get saved to `/root/loot/handshakes/`.

## Steps

1. **Target** - "Clone nearby AP name" reads the recon scan and copies a real network's
   name (so its clients are nearby). Or "Pick SSID from pool" lists the current pool.
2. **BSSID** - "Own MAC" (default) uses the Pager's own address. You can also spoof the
   target AP's MAC or type one in, but own MAC is the one that works - see the note below.
3. **WPA type** - WPA2 first, then WPA2/3, WPA3, WPA.
4. **Passphrase** - type it, 8 characters or more. Default is `12345678`.
5. **Hidden** - yes or no.
6. **Confirm** and it goes live.

## Notes

- The AP is written to the Pager's real wifi settings, so it keeps running after the
  payload exits and shows up as a toggle in Settings.
- "Clone nearby AP" reads the recon database (`/root/recon/recon.db`) and shows the top
  25 APs by signal.
- You don't turn capture on - pineapd already logs handshakes to the loot folder.
- Use your own MAC, not the target's. A device connects to a network by its name, not
  its MAC, so there's no need to match it. If you copy the real AP's MAC while that AP is
  on the air, the two collide and the client can't connect - I ran into this on the bench,
  the connection kept failing until I switched to the Pager's own MAC. A different MAC
  also looks like a second AP on the same network, which nudges the client to connect and
  hand over a handshake. To pull a client over, use a stronger signal or deauth it off the
  real AP (see the `fenris` payload). MAC spoofing is left in for the rare time you want it.

## Credits

Made by DaGromflomite. Tested on a real Pager. Claude (AI) helped write the code.
