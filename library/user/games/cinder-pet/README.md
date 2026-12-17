# Cinder Pet for the WiFi Pineapple Pager

Cinder's ember-fox companion, ported as a standalone **WiFi Pineapple Pager**
payload with a **Pwnagotchi-style autonomous WiFi handshake hunt** plus
clientless **PMKID strikes**, **WPS Pixie Dust**, a **Prey Radar** RSSI
tracker and **three companions — Cinder, Ember and Flicker** — with
three-stage evolutions for Ember and Flicker. This is **Cinder Pet only** —
not all of Cinder — plus the native
PineAP hunt loop. No uploads and no cloud; optional offensive tool packages
are installed once from the Pager's opkg feed only after an in-app
confirmation (the Pager needs internet once for that install).

![Cinder Pet main screen](screenshots/01-main.png)

## Features

- Full Cinder Pet behavior model: gentle hunger/energy/bond/curiosity decay,
  16 foods, nap/wake, play, petting, timed strike-and-dodge training, three
  personalities (curious/bold/mellow), XP and levels, ember bits, level
  rewards, cosmetics, four practice-drone skins, no-deadline goals, a local
  category-only journal and rare idle moments.
- **Three companions + separate progression (schema v3):** **Menu →
  Companions** shows three cards and switches between **Cinder** (original
  ember fox-cat), **Ember** (soot-dark ember spirit salamander) and
  **Flicker** (fire jumping spider; name stays Flicker through all forms).
  Each keeps its own level, XP, needs, bond, food, journal progress and
  evolution stage in `pet.json` schema v3 (`active_companion`,
  `companions: {cinder, ember, flicker}`). Old v2 saves migrate Cinder
  exactly as-is and create fresh **Kindling** Ember and **Sparklet** Flicker;
  older v3 saves missing Flicker get a fresh Sparklet automatically.
  Settings, handshake loot, Hunt/Auto Hunt and the milestone journal archive
  are shared; only the active companion ages and the others rest with no
  decay.
- **Ember evolutions + ceremony:** **Kindling → Ember at LV 5 → Solflare at
  LV 15**. Evolution queues at a threshold and auto-plays when safe (not
  during training, PMKID/WPS/tool screens, confirmations or text results):
  stretch the one-shot 4-frame `evolve` strip to ~1.7s with radial glow/flash,
  RTTTL fanfare, haptics, D-pad LED chase, `EVOLUTION! KINDLING -> EMBER!`
  banner, journal `evolution` milestone, evolution goal (`Evolve to Ember`,
  `Reach Solflare`), relic badge and a one-time treat cache. **Reduce Motion**
  shows a static card + text; **A/B** skips the ceremony immediately.
- **Stage perks + stage glow backgrounds:** Kindling gets **Warm Start**
  (+2 bond from feeding); Ember gets **Stoked** (+10% training XP); Solflare
  gets a golden solar-glow stage, an animated **Solar Flare** aura on main,
  and a **flare berry** on every hunt capture. Flicker evolves **Sparklet →
  Fire Jumper at LV 5 → Sunweaver at LV 15** with **Skitter** (+2 bond from
  playing), **Pounce** (+10% training XP), and **Sun Silk** (golden stage,
  aura, and a silk cricket on every hunt capture). All six stage
  backgrounds have low/standard/high 480×222 glow variants.
- **Evolution Codex:** **Looks → Evolution Codex** shows the active stage
  companion's three 64px cards (locked stages use dark silhouettes), level
  requirements, unlock status, lore and perk text. Ember and Flicker show
  relic badges instead of Cinder's overlay cosmetics; Cinder keeps all
  cosmetics and drone skins unchanged.
- **Ember treats + ROAM:** **Menu → Feed** adds four real Ember foods using
  the pack's 32px icons — **Ember Berry, Char Fish, Fireleaf, Warm Water**.
  While Ember is active, training and hunt drops use those items (fireleaf
  each, ember berry every 2nd, char fish every 5th, warm water every 10th).
  Ember's main **ROAM** action plays the stage walk loop, has a 3-minute
  cooldown, and brings back a tiny snack + 8 XP.
- **Flicker treats + POUNCE:** adds **Warm Cricket** and **Water Drop** as
  real foods (plus the shared Ember Berry/Fireleaf icons), with a Flicker
  starting stash. Training and hunt drops use fireleaf each, ember berry
  every 2nd, warm cricket every 5th and water drop every 10th while Flicker
  is active. Flicker's **POUNCE** action plays the stage jump loop, has a
  3-minute cooldown, and catches a rotating snack + 8 XP. Flicker's Looks
  shows relic badges **Silk Scarf** and **Ember Crown**, plus its own
  Evolution Codex.
- **WiFi AP browser + targeted attacks:** **Menu → WiFi APs** lists every
  PineAP recon AP (SSID, BSSID, channel/band, RSSI, clients, encryption,
  `HS`/`PART`/`TGT`). Select an AP for confirmed **Target hunt**, **Watch AP**
  (lock channel/BSSID, no deauth), **Deauth AP burst** (5x broadcast),
  **Deauth client** (pick a client), **Handshake info** (full/partial
  `.22000` files and paths) and **Clear target**. Target lock focuses Auto
  Hunt on that AP and auto-clears when the handshake lands.
- **PMKID strike (clientless):** AP Actions → **PMKID strike** pauses Auto
  Hunt, compiles a targeted BPF filter, runs `hcxdumptool` on `wlan1mon`
  locked to the AP's channel, converts the capture with `hcxpcapngtool` into
  a hashcat `.22000` in the handshake loot folder, and reports PMKID/EAPOL
  counts plus the exact `hashcat -m 22000` command. Auto Hunt (and any target
  lock) resumes afterwards; no connected client is required.
- **WPS Pixie Dust:** AP Actions → **WPS Pixie Dust** runs `wash` on the
  target channel, verifies WPS is enabled and unlocked, then runs `reaver -K`
  pixie dust (plus an automatic `reaver -p PIN` finish when the PIN arrives
  first). PIN/PSK are shown live and saved `0600` to `wps_cracked.txt` in
  Cinder Pet's loot folder.
- **Prey Radar:** AP Actions → **Prey Radar** opens a listen-only live RSSI
  tracker: rotating radar sweep, big dBm readout, five signal bars, zone
  label, peak hold, D-pad LED pulsing (blue → amber → red) and optional
  Geiger-style chirps (**A** toggles chirp, **B** back).
- **One-time tool install prompt:** the first time PMKID or WPS is selected
  while its binaries are absent, Cinder asks once (`INSTALL TOOLS ONCE`).
  On **A YES** it installs `hcxdumptool`, `hcxtools` (for `hcxpcapngtool`),
  `reaver` (for `wash` + `reaver`) and `pixiewps` with the bundled
  `install_pkg.py` (`opkg download` + tarfile, because Pager 2.x removed
  `opkg install`). A `tools.json` marker and binary check mean the install
  runs only once and Cinder never asks again. Needs internet once; declining
  leaves the Pager untouched.
- **Auto Hunt (Pwnagotchi-style):** on launch Cinder Pet starts its own
  `pineapd` with `--recon=true --handshakes=true --partialhandshakes=true`
  on `wlan1mon` (stopping/removing the stock procd entry while hunting),
  polls `_pineap RECON APS/CLIENTS`, hops channels with `_pineap EXAMINE`,
  locks APs with `EXAMINE BSSID`, sends throttled targeted `_pineap DEAUTH`
  bursts (with a bounded broadcast fallback for APs with no client map), and
  watches `/root/loot/handshakes/*.22000` for new handshakes. Already-captured
  APs are skipped; partial captures stay in rotation. Each full capture
  rewards Cinder with XP, bond, ember bits, a journal entry, a
  victory/level-up animation + sound/haptics, **and food**: kibble every
  capture, berries every 2nd, fish every 5th and a Moon Cookie every 10th
  (tracked persistently in `pet.json`). Existing handshakes are counted and
  preserved across restarts.
- The original 208-frame companion artwork: 160×160 mood/action/cosmetic
  frames, 80×80 drone frames, and 32×32 food and UI icons, rendered at
  480×222 with the Pager's bitmap font and `libpagerctl` PNG alpha blitting.
- Pager-native feedback: optional RTTTL sounds and vibration (both off by
  default), D-pad RGB LEDs that reflect Cinder's mood and training cues, and
  backlight auto-dim with first-press-to-wake.
- Local-only persistence at `/mmc/root/loot/cinder-pet/pet.json` (fallback
  `/root/loot/cinder-pet/pet.json`), atomic saves, schema-v2 compatibility
  with Cinder Pet saves, capped eight-hour offline progress with care floors,
  and a preserved `.corrupt` copy if a save is ever unreadable. No death state.
- Self-contained offline runtime: `libpagerctl.so` + `pagerctl.py` and the
  OpenWrt 24.10 Python 3.11 `mipselsf` `ctypes`/`libffi` modules are bundled
  under `lib/` and `deps/`. No Pillow/PIL, no opkg packages and no internet
  are required on a Pager 2.0.0 image with `python3-light`.

## Screens

| Main | Training |
|---|---|
| ![Main](screenshots/01-main.png) | ![Training](screenshots/03-training-strike.png) |

| Menu | Feed |
|---|---|
| ![Menu](screenshots/04-menu.png) | ![Feed](screenshots/05-food.png) |

| Looks | Gallery |
|---|---|
| ![Looks](screenshots/06-looks.png) | ![Gallery](screenshots/07-gallery.png) |

| Auto Hunt | WiFi APs | AP actions |
|---|---|---|
| ![Auto Hunt](screenshots/12-hunt.png) | ![WiFi APs](screenshots/13-wifi.png) | ![AP actions](screenshots/14-ap-actions.png) |

| Prey Radar | Install prompt | PMKID live |
|---|---|---|
| ![Prey Radar](screenshots/16-radar.png) | ![Install prompt](screenshots/17-install-prompt.png) | ![PMKID live](screenshots/18-pmkid-live.png) |

| WPS result | Ember main | Companions |
|---|---|---|
| ![WPS result](screenshots/19-wps-result.png) | ![Ember main](screenshots/20-ember-main.png) | ![Companions](screenshots/21-companions.png) |

| Evolution Codex | Evolution ceremony | Ember Looks |
|---|---|---|
| ![Evolution Codex](screenshots/22-ember-codex.png) | ![Evolution](screenshots/23-evolution.png) | ![Ember Looks](screenshots/24-ember-looks.png) |

| Flicker main | Flicker Codex | Flicker Looks |
|---|---|---|
| ![Flicker main](screenshots/25-flicker-main.png) | ![Flicker Codex](screenshots/26-flicker-codex.png) | ![Flicker Looks](screenshots/27-flicker-looks.png) |

| Clients | Goals | Settings |
|---|---|---|
| ![Clients](screenshots/15-clients.png) | ![Goals](screenshots/08-goals.png) | ![Settings](screenshots/09-settings.png) |

| Settings | Help | High contrast |
|---|---|---|
| ![Settings](screenshots/09-settings.png) | ![Help](screenshots/10-help.png) | ![High contrast](screenshots/11-main-high-contrast.png) |

Previews are rendered by the host simulator using the same 5×7 Pager bitmap
font and 480×222 layout (`tools/render_previews.py`).

## Controls

### Main screen

| Button | Action |
|---|---|
| **A / Green** | Run the selected action. **HUNT** is first: toggles handshake capture on/off immediately. Also `FEED`, `TRAIN`, `PET`, `PLAY`, `ROAM` (Ember only), `POUNCE` (Flicker only), `NAP`/`WAKE` |
| **Left / Right** or **Up / Down** | Pick the action |
| **B / Red** or **Power** | Open the menu (menu has **Exit to Pager**) |

`FEED` on the main screen quick-feeds Cinder's favourite available food.
Open **B → Feed** to pick a specific food from the inventory.

### Training

| Button | Action |
|---|---|
| **A / Green** | Strike when the cue says `STRIKE!` |
| **Left / Right** (or Up / Down) | Dodge |
| **B / Red** or **Power** | Stop training |

Two misses pause the drill; misses spend a little energy but never remove XP.
Every completed round drops a snack (kibble each round, berries every 2nd,
fish every 5th).

### Menus

| Screen | Controls |
|---|---|
| Menu / Looks / Gallery / Settings / Jump | Up/Down move, **A** select/change, **B** back |
| Feed | Up/Down move, **A** feed selected food, **B** back |
| Goals / Journal / Help | Up/Down scroll one line, Left/Right page, **B** back |
| Auto Hunt | **A** toggle hunting on/off, **B** back |
| WiFi APs | Up/Down select AP, **A** open AP actions (or start HUNT when empty), **B** back |
| AP actions | Up/Down scroll actions (Target hunt, Watch AP, Deauth AP/client, PMKID strike, WPS Pixie Dust, Prey Radar, Handshake info, Clear target), **A** activate/confirm, **B** back to WiFi APs |
| Clients | Up/Down select client, **A** confirm targeted deauth, **B** back to AP actions |
| Tool progress | **A** or **B** stop and clean up the radio; the result/text screen opens automatically when finished |
| Prey Radar | **A** toggle chirps on/off, **B** back to AP actions |
| Companions | Left/Right or Up/Down select Cinder/Ember/Flicker, **A** switch, **B** back |
| Looks (Ember/Flicker) | Up/Down select relic badge or Evolution Codex, **A** open, **B** back |
| Evolution Codex | Left/Right or Up/Down inspect stages, **B** back to Looks |
| Evolution ceremony | **A** or **B** skip and apply evolution immediately (auto-finishes after ~1.7s) |
| Confirm dialog | **A** yes / **B** no |

The quickest toggle is the main **HUNT** action: select it (it is first by
default) and press **A**; the footer switches between `ACTION START HUNT` and
`ACTION STOP HUNT`. `B → Hunt` and `Settings → Auto Hunt` do the same thing.
It is on by default like Pwnagotchi; turn it off before the payload stops
active WiFi testing if you only want the companion. The main screen shows
`HUNTING ch… AP… STA… HS…`; the Auto Hunt screen shows live AP/client/
handshake/epoch/deauth/uptime stats, the last capture and the loot path.

## Install

Copy the whole `cinder-pet` folder to the Pager under the Games payload
category:

```sh
scp -r cinder-pet root@172.16.52.1:/root/payloads/user/games/
ssh root@172.16.52.1 'chmod +x /root/payloads/user/games/cinder-pet/payload.sh'
```

Or install from `cinder-pet-1.6.0-pager.zip` and unzip it under
`/root/payloads/user/games/`.

Then on the Pager choose **Payloads → Games → Cinder Pet**. The payload
self-locates if you put it in another category folder. Keep the whole folder
together (`payload.sh`, `pet*.py`, `lib/`, `deps/`, `assets/`).

The payload stops the stock Pager UI while it owns the framebuffer and starts
it again on exit, including after a normal Exit or a crash. Cleanup also kills
any handshake `pineapd` it started, cancels PineAP EXAMINE focus, restarts the
stock `pineapd` service and then restarts `pineapplepager`. On abnormal exit
it leaves the error tail in `last-error.log` under the loot folder and shows
an error dialog when available.

## What is different from Cinder's Pet screen

This port keeps the companion model, assets and content, and replaces only
the platform-specific pieces:

| Cinder (CardputerZero) | Pager port |
|---|---|
| 320×170 Tk/PIL canvas | 480×222 `libpagerctl` RGB565 UI + bitmap font |
| Keyboard `F/T/P/N/E/M` etc. | Pager A/B/D-pad, menu navigation |
| PIL image loading | native PNG frame blitting with alpha in `libpagerctl` |
| WAV files via `aplay` | RTTTL melodies via the Pager buzzer + vibration |
| `/var/lib/cinder/pet/pet.json` | `/mmc/root/loot/cinder-pet/pet.json` |
| Cinder event/Pwnagotchi/Recon watcher | Pager-native PineAP Auto Hunt (below) |
| Wardrive/upload buttons (W/U/G) | not included (no uploads or internet use) |

### Auto Hunt details

- **Start:** creates/uses `/root/loot/handshakes`; stops the stock `pineapd`
  service and removes its procd entry, then starts our handshake-enabled
  `pineapd` on `wlan1mon` (2.4/5/6 GHz, fast hop). If an existing `pineapd`
  already has `--handshakes=true`, it is reused without killing it.
- **Loop:** recon APs/clients (`_pineap RECON APS/CLIENTS format=json`), group
  APs by channel (most populated first), lock channel (`EXAMINE CHANNEL`),
  lock each uncaptured AP (`EXAMINE BSSID`), throttle associations and
  targeted deauths (`_pineap DEAUTH AP CLIENT CHANNEL`), cap interactions per
  MAC, and use a single broadcast (`FF:FF:FF:FF:FF:FF`) fallback when no
  client map is known. Wait on each channel for reconnect/handshake, then
  clear focus and start the next epoch.
- **Capture detection:** polls the handshake directory every second. Full
  `.22000` files count and mark the AP done; files with `_partial` in the name
  are counted separately and leave the AP in rotation. Full captures emit an
  event to the UI; the file is never modified or deleted. Each full capture
  also drops food into Cinder's inventory: kibble each time, berries every
  2nd, fish every 5th, Moon Cookie every 10th; the capture message shows the
  drops and `hunt_captures_total` is saved in `pet.json`.
- **Targeting:** the WiFi AP screen can lock one AP (`Target hunt`) or focus
  it passively (`Watch AP`). Auto Hunt then restricts epochs to that BSSID;
  targeted actions send bounded deauth bursts through `_pineap DEAUTH`, and
  full capture of the locked AP clears the lock automatically so general
  hunting resumes. `Clear target` releases it manually.
- **Stop/cleanup:** `Hunt` toggle or `A` on the Auto Hunt screen stops the
  worker, kills our `pineapd` and cancels `EXAMINE`. `payload.sh` repeats
  `killall pineapd`, restarts stock `pineapd` and `pineapplepager` even if
  Python crashed. It also kills leftover `hcxdumptool`, `wash`, `reaver`,
  `pixiewps` and `hcxpcapngtool` child processes. Existing handshakes are
  untouched.
- **Scope:** authorized networks only. Hunting sends deauthentication frames
  and starts active radio capture; do not leave Auto Hunt running where you
  are not authorized to test WiFi. Nothing is uploaded by Cinder Pet.

### PMKID, WPS and Prey Radar details

- **Radio ownership:** selecting **PMKID strike** or **WPS Pixie Dust**
  pauses Auto Hunt (clearing its `pineapd`/`EXAMINE` state), runs
  `killall pineapd`, and gives `wlan1mon` to the external tool. When the tool
  finishes (or is stopped) Auto Hunt restarts and any target lock is restored.
  `A`/`B` on the progress screen stops the tool and cleans up its child
  process before the result screen opens.
- **PMKID strike:** runs `hcxdumptool -i wlan1mon -w <pcapng> --rds=1` with a
  compiled `--bpf=wlan addr3 <target>` filter and `-c <channel><band>`
  (`2.4a` / `5b` / `6c`) for 45 seconds, then converts with
  `hcxpcapngtool -o <name>.22000 -E <essids> <pcapng>`. Captures land in
  `/root/loot/handshakes/pmkid_<bssid>_<timestamp>.22000` (non-partial, so
  Auto Hunt's normal reward/food logic also counts it) next to the `.pcapng`.
  If nothing is captured the empty `.22000` is removed and the `.pcapng` is
  kept; the result screen shows the reason and output tail.
- **WPS Pixie Dust:** runs `wash -i wlan1mon -c <channel>` (plus `-5` on
  5 GHz), parses the target row (rejects missing/locked WPS), then runs
  `reaver -i wlan1mon -b <bssid> -c <channel> -vv -K` (plus `-5` on 5 GHz).
  If the first pixie-dust pass yields only a PIN, it runs
  `reaver ... -p <PIN>` to recover the PSK. Success saves a `0600` line to
  `/mmc/root/loot/cinder-pet/wps_cracked.txt` (fallback
  `/root/loot/cinder-pet/wps_cracked.txt`) with timestamp, BSSID, SSID,
  channel, PIN and PSK. 6 GHz targets are reported as unsupported by the WPS
  tools.
- **One-time install:** the install prompt lists the missing packages
  (initially `hcxdumptool hcxtools reaver pixiewps`). On **A YES** the
  background installer tries `install_pkg.py <packages>` to the running
  Python's root and falls back to `--dest /mmc`, then verifies the binaries.
  On success `tools.json` is written to Cinder Pet's loot folder; a later
  action goes straight to the tool with no prompt. On failure the result
  screen shows installer output and the exact manual retry command. The
  Pager needs internet once for `opkg update`/`opkg download`.
- **Prey Radar:** listen-only display over the latest PineAP recon snapshot.
  RSSI is smoothed (60/40), peak is held, proximity maps -95..-30 dBm to
  0..100%, bars/zones/LED pulse speed track proximity, and chirps (when
  enabled, `A` toggles) speed up as the signal gets hotter. If Auto Hunt is
  stopped the radar shows `HUNT OFF` / `NO SIGNAL` and stays silent; no
  extra frames are sent.

**Not included:** the rest of Cinder, Nightrider, wardriving/uploads,
NetPoison, RF tools, or any upload/cloud connection. Auto Hunt uses the
Pager's native PineAP recon/deauth/handshake capture; PMKID/WPS use the
optional OpenWrt tools only after confirmation. Pet state, handshakes, pcap
files and WPS loot stay local on the device.

### Ember companion, evolutions, codex and stage data

- **Save format (schema v3):** `pet.json` stores `active_companion`,
  `settings`, shared `journal`, and `companions: {cinder, ember}` with each
  companion's own hunger/energy/bond/curiosity/level/xp/food/inventory/
  unlocks/`stage`/`pending_evolution`/`roam_ready_at`. Loading a v2 save
  restores Cinder exactly and adds a fresh Kindling Ember; an unreadable save
  is still preserved as `pet.json.corrupt`. Only the active companion ticks
  and takes offline decay (capped 8h, care floors unchanged); the inactive
  companion rests with no decay.
- **Evolution flow:** `Kindling` (starter) → `Ember` (LV 5) → `Solflare`
  (LV 15). Crossing a threshold sets `pending_evolution`; the UI auto-plays
  it only when safe (not training, tool progress, confirm, radar, text or
  asleep). `finish_evolution()` swaps the stage, adds the stage relic badge
  (`scarf` at Ember, `flame_crown` at Solflare), increments the evolution
  goal, records the `evolution` journal milestone, applies the one-time treat
  cache (`kindling->ember`: 3 Ember Berry + 2 Fireleaf; `ember->solflare`:
  2 Char Fish + 2 Warm Water + 1 Moon Cookie), and queues the next form after
  a 4-second cooldown if the level jumped across both thresholds. The
  ceremony uses the shared `evolve` strip at 420ms/frame (1.68s),
  radial glow/flash, fanfare (`evolve` RTTTL), haptics, LED chase and banner.
- **Art pipeline:** `tools/build_assets.py --ember-source
  /path/to/Ember_Companion_Asset_Pack/assets --out assets` converts the
  256px source frames to 160×160 RGBA under `assets/ember/stages/<stage>/`
  and `assets/ember/shared/`, copies 64px codex previews and generates locked
  silhouettes under `assets/ember/codex/`, copies the 32px pack icons/items
  into `assets/ember/icons/` and `assets/food/`, and renders stage-specific
  `assets/backgrounds/bg-<stage>-<glow>.png` files. The pack's own note about
  AI-generated grid crops is respected by resizing each normalized source
  frame on the same canvas (no 64px upscaling on main).
- **Ember visual mapping:** stage `idle/walk/play/curious` loops map from
  moods and actions; shared `feed/sleep/train/evolve` handles feeding, sleep,
  training (includes the floating charcoal target) and real evolution
  ceremonies. Ordinary level-ups celebrate with the current stage's `play`
  loop, never the evolve strip; the evolve clip only plays for real
  Kindling -> Ember / Ember -> Solflare evolutions (and the Gallery preview).
  Missing Cinder actions use safe Ember fallbacks (victory/play, dodge/walk,
  exhausted/sleep, rare moments play/curious). Ember training hides Cinder's
  separate drone sprite and uses the shared train animation.
- **Companion data:** `assets/data/companions.json` defines Cinder, Ember
  and Flicker — stage levels, lore, perks, relic badges, treat caches and
  starting foods; `assets/data/food_catalog.json` includes all six companion
  treats (Ember Berry, Char Fish, Fireleaf, Warm Water, Warm Cricket, Water
  Drop); evolution goals live in `assets/data/companion_features.json`.
- **Flicker art pipeline:** `tools/build_assets.py --flicker-source
  /path/to/Fire_Jumping_Spider_Companion_Pack/assets --out assets` resizes
  the 256px Sparklet/Fire Jumper/Sunweaver loops (`idle/crawl/jump/curious`)
  and shared `feed/sleep/train/evolve` frames to 160×160 under
  `assets/flicker/`, copies 64px codex previews, generates locked
  silhouettes, copies 32px icons (including practice_orb, silk_scarf,
  ember_crown) and adds Warm Cricket/Water Drop food icons and stage
  backgrounds. Flicker maps `jump` to play/victory/level-up celebrations
  (never the evolve strip), `crawl` to dodge/roam, and shared `train` hides
  Cinder's separate drone sprite. Level-up animation regression tests cover
  both Ember and Flicker.

## Settings

Available in **B → Settings** and saved in `pet.json`:

- Personality (curious / bold / mellow)
- Ember glow (low / standard / high; changes the stage glow background)
- Sound (RTTTL, off by default)
- Haptics (vibration, off by default)
- Reduce motion, high contrast
- Care reminders, offline progress
- Auto-dim (off / 30s / 60s / 120s, default 60s; dims backlight to 10% and
  turns LEDs off; the first press only wakes the screen)
- Brightness (30 / 50 / 70 / 90%; default 70%)
- Auto Hunt (on by default; toggles the autonomous PineAP hunt)
- Save now

## App handoff (optional)

`payload.sh` supports the APP_HANDOFF convention: drop `launch_*.sh` scripts
with `# Title:` / `# Requires:` headers into the `cinder-pet` folder and a
**Jump to...** item appears in the menu. Selecting one writes
`data/.next_payload` and exits with code 42 so `payload.sh` can launch the
peer and return to Cinder Pet if the peer exits 42. No peer scripts are
bundled.

## Host tests and previews

```sh
python3 -m pytest -q tests
python3 -m ruff check --select F,E9 pet_core.py pet_assets.py pet_service.py pet_ui.py pet_hunt.py pet_tools.py pet.py tools tests
python3 tools/build_assets.py --source /path/to/cinder/assets/pet --out assets
python3 tools/build_assets.py --ember-source /path/to/Ember_Companion_Asset_Pack/assets --out assets
python3 tools/build_assets.py --flicker-source /path/to/Fire_Jumping_Spider_Companion_Pack/assets --out assets
python3 tools/render_previews.py
python3 pet.py --self-test
```

`tests/` covers the portable core (behavior, decay, training, goals, offline
progress, save migration), the service layer (animation paths, training
state machine, feedback, hunt rewards, persistence/permissions/corrupt
recovery), the autonomous hunt engine with a mocked PineAP/command runner
(`tests/test_pet_hunt.py`: pineapd ownership, recon parsing, targeted and
broadcast deauth, interaction caps, handshake/partial detection, captured-AP
skipping, AP/client snapshots, target lock/watch, targeted bursts, handshake
info and cleanup), the tool engine with fake commands/processes
(`tests/test_pet_tools.py`: binary detection, missing-package plan, one-time
install + marker + `/mmc` fallback + failure logs, PMKID capture/convert/no
capture/cancel, WPS wash scan/locked/no-WPS/pixie dust/PIN-to-PSK follow-up/
loot permissions, 5 GHz flags), the full Pager UI with a 480×222 simulator
(`tools/pager_sim.py`), button-driven navigation including Auto Hunt, WiFi
AP browser, AP/client actions, PMKID/WPS confirm/install/result flows, tool
stop button, confirmation dialogs, Prey Radar live RSSI/chirps/LEDs,
Ember and Flicker companions/evolutions/codex/roam/pounce (separate
progression migration, shared settings/journal, rest semantics, stage
mapping, perks, foods, evolution ceremony, reduce-motion card, LED chase,
skip/queue rules, level-up visual regression), auto-dim/wake, handoff, and
the asset/runtime package manifest. The runtime code itself uses only
`python3-light` standard modules (+ bundled ctypes); Pillow is needed only
on the host tools/tests. `tests/` currently has **129 tests**.

## Bundled runtime and credits

- Companion artwork and behavior reference: Cinder Pet companion asset pack
  (Cinder), supplied for the Cinder project, plus
  `Ember_Companion_Asset_Pack` (Ember and evolutions) and
  `Fire_Jumping_Spider_Companion_Pack` (Flicker and evolutions). See
  `assets/NOTICE.md`, `assets/ember/README.md` and
  `assets/flicker/README.md`.
- Auto Hunt design inspired by Pwnagotchi and the PagerGotchi Pager port
  (brAinphreAk / pineapple-pager-projects), using the Pager's native
  `_pineap`/`pineapd` command patterns.
- `lib/pagerctl.py`, `lib/libpagerctl.so`: Pager hardware control library by
  brAinphreAk / `pineapple-pager-projects`, MIT.
- `deps/`: `python3-ctypes` and `libffi` modules extracted from OpenWrt 24.10.4
  packages for `mipsel_24kc` (Python 3.11). See `deps/README.md`.
- `install_pkg.py`: `.ipk` installer (uses `opkg download` + tarfile on
  Pager 2.x where `opkg install` is removed) for the optional one-time tool
  install.
- `pet_tools.py`: PMKID/WPS tool runner and one-time installer. Uses
  OpenWrt 24.10 `hcxdumptool`, `hcxtools`, `reaver` and `pixiewps` packages
  only when the user confirms the install prompt.

## Legal

For personal/authorized testing with the companion artwork. Auto Hunt sends
deauthentication frames and runs handshake capture; PMKID strike, WPS Pixie
Dust and Prey Radar are active WiFi testing tools. Use them only on networks
you own or have explicit written authorization to test. The optional tool
packages are downloaded from the Pager's opkg feed only after explicit
confirmation; nothing is uploaded and Pet state, handshakes, pcaps and WPS
loot stay local on the device. Pager hardware control and the optional
OpenWrt packages follow their respective licenses.
