# ISS Overhead

ISS pass prediction and alerts, computed on the Pager. No Wi-Fi involved: it is a pager, so it pages you when the station is about to come over.

## How it works
- `iss.awk` is a near-earth SGP4 propagator (Vallado et al. 2006, WGS-72 constants) written for the firmware's BusyBox awk. Given a TLE and an observer position it returns rise, peak and set times with azimuths for every pass above `MIN_ELEVATION`.
- A pass is marked visible when the station is sunlit while the sun is at least 6 degrees below the observer's horizon.
- The TLE (168 bytes) comes from CelesTrak and is cached in loot. It is re-fetched only when the cached set is older than `TLE_MAX_AGE_DAYS`, so the payload keeps working offline for days.
- Observer position: the options, else the saved value, else `GPS_GET`, else a one-time prompt.
- Alerts come from a detached watcher process, so they keep firing after you leave the payload.

## Usage
- **Next passes**: local time, peak elevation, rise and set bearing. `*` marks a pass visible to the naked eye. Select a pass for rise, peak and set times.
- **Where is it now?**: elevation and bearing when the station is above your horizon, otherwise range and the point it is over.
- **Arm alerts** / **Disarm alerts**: ringtone and vibration `LEAD_MINUTES` before the station rises, and a second buzz when it does.
- **Set position**, **Update orbit data**.

## Options
| Option | Default | Meaning |
|---|---|---|
| `LATITUDE`, `LONGITUDE` | empty | Observer position in decimal degrees. Empty = saved value, GPS, then prompt |
| `ALTITUDE_M` | 0 | Height above sea level in metres |
| `MIN_ELEVATION` | 10 | Ignore passes that peak lower than this many degrees |
| `VISIBLE_ONLY` | 0 | 1 = alert only for visible passes (dark sky, sunlit station) |
| `LEAD_MINUTES` | 5 | Warning time before the station rises |
| `LOOKAHEAD_HOURS` | 48 | How far ahead to list passes |
| `CATALOG_NUMBER` | 25544 | NORAD id to follow (25544 = ISS) |
| `TLE_URL` | CelesTrak | TLE source. Fetched only when the cached set is older than `TLE_MAX_AGE_DAYS` |
| `TLE_MAX_AGE_DAYS` / `TLE_STALE_DAYS` | 3 / 14 | Refresh age / age at which a staleness warning is logged |
| `ALERT_TUNE` | a short RTTTL tune | Ringtone for the alert |
| `TIME_OFFSET` | 0 | Seconds added to the clock. Demo and testing only |

## Caveats
- Predictions are only as good as the clock. The payload refuses to start when the clock is clearly unset; sync by NTP or GPS first.
- TLEs go stale. Past `TLE_STALE_DAYS` a warning is logged; go online and update.
- Armed alerts do not survive a reboot. Arm again after the Pager restarts.
- Near-earth orbits only (period under 225 minutes). Any low-earth-orbit object works through `CATALOG_NUMBER`; deep-space element sets are not supported.
- Loot: `/root/loot/iss_overhead/` (the TLE and the last pass list).

## Validation
- Propagator against the reference python `sgp4` library: 4 satellites x 12 times, positions equal to the printed 1e-6 km.
- Pass prediction against Skyfield: six sites over 72 hours, every pass found, rise and set within 1 second, same peak elevation at 0.1 degree resolution, same visibility flag.
- Tested against firmware 2.1.0 under emulation (stock bash, BusyBox awk, curl and the UI daemon). Not run on hardware yet: ringtone, vibration and GPS input are unverified.

## References
- Vallado, Crawford, Hujsak and Kelso, "Revisiting Spacetrack Report #3", AIAA 2006-6753.
- Orbital elements from CelesTrak (https://celestrak.org).
