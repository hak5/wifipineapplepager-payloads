# ISS Overhead

Pages you a few minutes before the International Space Station passes over, and again as it rises, with where to look. Nothing to do with Wi-Fi: just a pager doing pager things.

## How it works
The payload downloads the station's orbital elements (a two-line element set from CelesTrak, about 170 bytes) and predicts passes itself: `iss.awk` is a complete SGP4 orbit propagator written for the Pager's BusyBox awk. After the download it works offline for days. Your position comes from the options, the GPS if one is attached, or a one-time prompt, and is saved.

## Use
Run it and pick from the menu: **Next passes** (time, peak height, direction; a `*` marks a pass you can see with the naked eye), **Where is it now?**, **Arm alerts** (a background watcher that buzzes before each pass and keeps running after you leave the payload), **Set position**, **Update orbit data**.

## Options
| Option | Default | Meaning |
|---|---|---|
| `LATITUDE`, `LONGITUDE` | empty | Your position in decimal degrees. Empty = saved value, GPS, then prompt |
| `ALTITUDE_M` | 0 | Your height above sea level in metres |
| `MIN_ELEVATION` | 10 | Ignore passes lower than this many degrees |
| `VISIBLE_ONLY` | 0 | 1 = alert only for passes you can see (dark sky, sunlit station) |
| `LEAD_MINUTES` | 5 | Warning time before the station rises |
| `LOOKAHEAD_HOURS` | 48 | How far ahead to list passes |
| `CATALOG_NUMBER` | 25544 | Satellite to follow (25544 = ISS) |
| `TLE_URL` | CelesTrak | Where the orbital elements come from. Fetched only when the saved copy is older than `TLE_MAX_AGE_DAYS` |
| `TLE_MAX_AGE_DAYS` / `TLE_STALE_DAYS` | 3 / 14 | Refresh age / age at which predictions are flagged unreliable |
| `ALERT_TUNE` | a short RTTTL tune | Ringtone for the alert |
| `TIME_OFFSET` | 0 | Seconds added to the clock. For demos and testing only |

## Notes
- Needs the Pager's clock to be right (it warns if the clock looks unset) and internet once every few days.
- Armed alerts do not survive a reboot. Arm them again after the Pager restarts.
- Only near-earth orbits are supported (period under 225 minutes), which covers the ISS, Tiangong and most bright satellites.
- Loot: `/root/loot/iss_overhead/` (orbit data and the last pass list).

## Accuracy
Checked against the reference `sgp4` library (positions identical to the printed precision, 4 satellites x 12 times) and against Skyfield for six cities over 72 hours: every pass found, rise/set within 1 second, peak elevation within 0.01 degrees.
