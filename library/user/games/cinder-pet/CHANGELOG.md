# Changelog

## 1.6.0 — 2026-12-17

### Flicker companion (Sparklet -> Fire Jumper -> Sunweaver) + three-companion roster

- Added **Flicker**, the fire jumping spider from
  `Fire_Jumping_Spider_Companion_Pack`, as a third companion alongside
  Cinder and Ember. Display name stays **Flicker** through all forms.
- **Evolution line:** Sparklet (LV 1) -> Fire Jumper (LV 5) -> Sunweaver
  (LV 15), using the same queued/safe auto-play ceremony, journal/goal
  milestones, relic badges, treat caches, reduce-motion card and A/B skip as
  Ember. Perks: Sparklet **Skitter** (+2 bond from playing), Fire Jumper
  **Pounce** (+10% training XP), Sunweaver **Sun Silk** (golden stage +
  aura + silk cricket on every hunt capture).
- **Three-card Companions screen** (Cinder / Ember / Flicker) with per-card
  level, stage, next evolution threshold, active/resting state and compact
  stats; schema v3 companions map adds `flicker` automatically for older v3
  and v2 saves while preserving existing companions.
- **Flicker foods:** Warm Cricket and Water Drop added as real foods with
  pack icons; Ember Berry/Fireleaf reused; Flicker starting stash, training
  drops and hunt drops switch to Ember Berry/Fireleaf/Warm Cricket/Water
  Drop with Sunweaver silk-cricket flourish; Flicker level rewards and
  favourite-food ordering added.
- **POUNCE action:** Flicker-only main action using the stage jump loop,
  3-minute cooldown, rotating snack + 8 XP.
- **Flicker Looks/Codex/Gallery:** relic badges **Silk Scarf** and
  **Ember Crown**, Flicker-specific Evolution Codex (Sparklet/Fire Jumper/
  Sunweaver cards, silhouettes, levels, lore, perks), Flicker gallery loops
  (`idle/crawl/jump/curious` + shared clips).
- **Art pipeline:** `tools/build_assets.py --flicker-source` converts 256px
  source frames to 160x160, copies 64px codex previews, generates locked
  silhouettes, copies 32px icons/food and renders sparklet/firejumper/
  sunweaver low/standard/high backgrounds. Flicker visual mapping uses
  jump for celebration/level-up (never the evolve strip), crawl for
  dodge/roam, curious/idle loops, shared feed/sleep/train/evolve with safe
  fallbacks; training hides Cinder's drone sprite.
- **Help/docs/previews:** updated README/help/credits; new screenshots
  `25-flicker-main.png`, `26-flicker-codex.png`, `27-flicker-looks.png`;
  updated `21-companions.png`.
- **Tests:** **129 host tests pass** (adds `test_pet_flicker.py` and
  `test_pet_flicker_ui.py`, plus Flicker asset checks and v3 missing-companion
  migration); `Cinder Pet 1.6.0 self-test OK`.


## 1.5.1 — 2026-12-17

### Fix: Ember level-ups no longer play the evolution animation

- Ember's ordinary `level_up` animation now uses the current stage's
  celebration (`play` loop) instead of the shared `evolve` strip. The evolve
  strip is reserved for real Kindling -> Ember / Ember -> Solflare ceremonies
  (and the Gallery preview).
- Normal level-ups below LV 5 (or LV 15 after Ember) never set
  `pending_evolution`, never show the evolution banner/cinematic, and no
  longer appear to "evolve" while training. Evolution still queues only at
  the real thresholds (LV 5 / LV 15) and still waits for training/tools to
  finish before auto-playing.
- Added regression tests for level-up visuals in service and UI training.
- Tests: **116 host tests pass**; `Cinder Pet 1.5.1 self-test OK`.


## 1.5.0 — 2026-12-17

### Ember companion, three-stage evolutions, codex, foods and Roam

- **Companion roster:** new **Menu → Companions** screen switches between
  Cinder and Ember (soot-dark ember spirit salamander). `pet.json` schema v3
  stores `active_companion`, shared settings/journal and separate
  `companions: {cinder, ember}` states (level, XP, needs, bond, food,
  unlocks, `stage`, `pending_evolution`, `roam_ready_at`). Old v2 saves
  migrate Cinder exactly as-is and create a fresh Kindling Ember. Only the
  active companion ages; the inactive one rests without decay. Settings,
  handshake loot, Hunt/Auto Hunt and the milestone journal archive are shared.
- **Evolutions:** Kindling → Ember at LV 5 → Solflare at LV 15. Evolution
  queues at a threshold and auto-plays only when safe (not training,
  PMKID/WPS/tool screen, confirm, radar, text or asleep; queue persists).
  ~1.7s one-shot ceremony using the shared 4-frame evolve strip at 420ms/frame
  with radial glow/flash, RTTTL fanfare, haptics, D-pad LED chase, banner,
  journal `evolution` milestone, evolution goals (`Evolve to Ember`,
  `Reach Solflare`), relic badges and one-time treat caches. Reduce Motion
  shows a static card + text; A/B skips immediately; second threshold queues
  after a 4s cooldown if level jumps across both forms.
- **Stage perks/backgrounds:** Kindling Warm Start (+2 bond feeding), Ember
  Stoked (+10% training XP), Solflare golden solar-glow stage + animated
  Solar Flare main aura + flare berry on every hunt capture. Low/standard/
  high 480x222 backgrounds per stage (`bg-kindling-*`, `bg-ember-*`,
  `bg-solflare-*`).
- **Evolution Codex + Ember Looks:** Looks for Ember shows relic badges
  (Ember Scarf, Flame Crown) and an Evolution Codex entry; Codex has three
  64px cards with dark silhouettes until reached, level requirements, lore
  and perk text. Cinder keeps existing cosmetics and drone skins unchanged.
- **Ember foods + drops:** Ember Berry, Char Fish, Fireleaf, Warm Water with
  pack 32px icons and balanced stats; Ember starts with a small stash;
  training and hunt drops use Ember treats while Ember is active (with
  Solflare flare berry). Cinder's food tables/drops unchanged.
- **ROAM action:** Ember-only main action uses the stage walk loop, 3-minute
  cooldown, returns a rotating snack + 8 XP.
- **Asset pipeline:** `tools/build_assets.py --ember-source` resizes the
  pack's 256px frames to 160x160 for Pager parity, copies 64px codex previews
  and 32px icons/items, generates locked silhouettes and stage backgrounds.
  Main visual mapping uses Ember stage loops + shared feed/sleep/train/evolve
  with safe fallbacks for all Cinder action names; Ember training uses the
  shared train clip (floating target) and hides Cinder's drone sprite.
- **Tests/docs/previews:** 114 host tests pass (adds `test_pet_ember.py` and
  `test_pet_ember_ui.py`); new screenshots `20-ember-main.png` through
  `24-ember-looks.png`; README/help updated; schema-v3 save migration tested.


## 1.4.0 — 2026-12-17

### PMKID strike, WPS Pixie Dust, Prey Radar and one-time tool install

- **PMKID strike** (AP Actions): pauses Auto Hunt, kills leftover `pineapd`,
  runs `hcxdumptool` on `wlan1mon` with a compiled target BPF filter and
  channel/band lock, converts with `hcxpcapngtool` into a non-partial
  hashcat `.22000` in `/root/loot/handshakes/` (plus `.pcapng`), and shows
  PMKID/EAPOL counts and the `hashcat -m 22000` command. Empty `.22000` files
  are removed (pcap kept). Stopping or finishing restores Auto Hunt and any
  target lock.
- **WPS Pixie Dust** (AP Actions): runs `wash` on the target channel (5 GHz
  flag supported), rejects missing/locked WPS, runs `reaver -K` pixie dust
  and an automatic `reaver -p PIN` finish when only a PIN lands first.
  Reports PIN/PSK live, saves a `0600` line to `wps_cracked.txt` in Cinder
  Pet's loot folder, and writes result screens for success/failure.
- **Prey Radar** (AP Actions): listen-only live RSSI tracker with rotating
  radar sweep, dBm readout, five signal bars, zone label, peak hold, D-pad
  LED pulsing (blue → amber → red), and optional Geiger-style chirps
  (`A` toggles, `B` back). Shows `HUNT OFF` / `NO SIGNAL` when Auto Hunt is
  stopped.
- **One-time install prompt:** selecting PMKID or WPS when binaries are
  missing opens `INSTALL TOOLS ONCE` listing the needed packages
  (`hcxdumptool`, `hcxtools`, `reaver`, `pixiewps`). On confirm Cinder runs
  the bundled `install_pkg.py` (with `--dest /mmc` fallback) in the
  background, verifies the binaries, writes a `tools.json` marker, and then
  auto-starts the requested tool. Later uses never prompt again. Failure
  shows installer output and a manual retry command. Needs internet once.
- **Tool progress screen:** animated indeterminate bar for installs, real
  progress bar/timers for captures/attacks, live log tail, recovered PIN/PSK
  highlight, and `A / B STOP` which terminates the child process cleanly.
- **New modules/helpers:** `pet_tools.py` (`ToolEngine`, wash/reaver/WPS/22000
  parsers, package/binary detection, marker handling); `payload.sh` cleanup
  now kills `hcxdumptool`, `wash`, `reaver`, `pixiewps` and `hcxpcapngtool`
  on exit/crash.
- **UI/docs/previews:** AP Actions list is scrollable (9 actions, 7 visible);
  help text and README updated; new screenshots `16-radar.png`,
  `17-install-prompt.png`, `18-pmkid-live.png`, `19-wps-result.png`.
- **Tests:** **100 host tests pass** (adds `tests/test_pet_tools.py` with 14
  fake-process tests and 6 UI tests covering install-once prompt/auto-run,
  WPS flows, failures, tool stop, and Prey Radar). No real RF command is run
  in tests.


## 1.3.0 — 2026-12-17

### WiFi AP browser and targeted attack screen

- New **Menu → WiFi APs** screen lists all PineAP recon APs sorted by
  RSSI with SSID, BSSID, channel/band, signal, client count, encryption and
  `HS` / `PART` / `TGT` status flags. APs update live from the PineAP recon loop and an empty list offers `A START HUNT`.
- Select an AP to open **AP ACTIONS**:
  - **Target hunt** — lock Auto Hunt onto the AP and send targeted deauth
    bursts until a handshake is captured (confirmation required).
  - **Watch AP** — lock channel/BSSID and watch for passive handshakes without
    sending deauth frames.
  - **Deauth AP burst** — send 5 broadcast deauth frames to the selected AP.
  - **Deauth client** — open the AP's client list and send 5 targeted deauth
    frames to one selected client.
  - **Handshake info** — list matching `/root/loot/handshakes/*.22000` files,
    full vs partial status and paths.
  - **Clear target** — release a target lock and return to all-AP Auto Hunt.
- Hunt engine additions: `snapshot_aps()`, `snapshot_clients()`,
  `handshake_info()`, `set_target()`/`clear_target()`, `targeted_deauth()`,
  target-lock/watch epoch filtering, automatic target clear on full capture,
  and target fields in status. Main and Auto Hunt screens show the active
  target.
- New confirmed-action dialog for all targeted deauth/watch actions.
- Preview screenshots `13-wifi.png`, `14-ap-actions.png`, `15-clients.png`.
- Host tests: **80 passed**; adds mocked-engine coverage for AP snapshots,
  target locking/watch, targeted bursts, handshake info, target clearing and
  full UI navigation/confirmation flows. No real RF action is sent in tests.


## 1.2.0 — 2026-12-16

### Quick Auto Hunt toggle and handshakes drop food

- Added **HUNT** as the first main-screen quick action. It shows
  `ACTION START HUNT` / `ACTION STOP HUNT`; pressing **A** toggles handshake
  capture immediately without opening the menu. The Hunt screen and
  Settings → Auto Hunt stay in sync.
- Captured full handshakes now drop food into Cinder's inventory, tied to a
  persistent capture streak (`hunt_captures_total` in `pet.json`):
  - every handshake: 1 Charcoal Kibble
  - every 2nd: +1 Heat Berries
  - every 5th: +1 Ember Fish Strip
  - every 10th: +1 Moon Cookie
  The capture message and result include the drops (`+kibble +berries ...`),
  and the food picker/header counts update immediately.
- Updated help, README, previews and tests (quick-toggle action, food drop
  cadence, persistence, UI reward flow).


## 1.1.0 — 2026-12-16

### Pwnagotchi-style Auto Hunt

- Cinder Pet now includes a Pwnagotchi-style autonomous WiFi handshake hunt
  that starts automatically on launch (toggle in `B → Hunt` or
  `Settings → Auto Hunt`).
- Reuses the Pager's native PineAP stack: starts `pineapd` with
  `--handshakes=true --partialhandshakes=true` on `wlan1mon` (stops/removes
  the stock procd entry while hunting and restores it on exit), polls
  `_pineap RECON APS/CLIENTS`, hops channels with `_pineap EXAMINE`, locks
  APs with `EXAMINE BSSID`, sends throttled targeted `_pineap DEAUTH` (with a
  bounded broadcast fallback when no client map is available) and skips APs
  that already have a full handshake.
- Watches `/root/loot/handshakes/*.22000`; full captures count and trigger
  Cinder Pet rewards (XP, bond, ember bits, journal entry, victory/level-up
  animation, sound/haptics), while partial captures are kept and the AP stays
  in rotation. Existing handshakes are counted and skipped across restarts.
- Main screen shows a live `HUNTING ch… AP… STA… HS…` status line; new
  **Auto Hunt** screen shows interface/channel/band/uptime, APs, clients,
  partials, handshakes this run/total, deauths, associations, epoch, state,
  last capture and loot path. `A` on that screen toggles hunting.
- `payload.sh` cleanup kills any leftover handshake `pineapd` even after a
  crash, cancels EXAMINE, restores stock `pineapd` and restarts
  `pineapplepager`.
- Host-side `tests/test_pet_hunt.py` mocks the command runner/PineAP outputs
  and covers pineapd ownership, recon parsing, targeted/broadcast deauth,
  interaction caps, handshake/partial detection, captured-AP skipping,
  events and cleanup. No hardware commands run during tests.
- Pager compatibility maintained: runtime still uses only `python3-light`
  modules (no pathlib/urllib/dataclasses/tempfile) plus bundled ctypes.


## 1.0.1 — 2026-12-16

### Pager python3-light compatibility

- Removed runtime `pathlib` use. On OpenWrt `python3-light`, `pathlib.pyc`
  imports `urllib.parse`, which lives in the separate `python3-urllib`
  package; Cinder Pet now uses `os.path` strings so it runs with stock
  `python3-light` + bundled ctypes without installing extra Python packages.
- Replaced runtime `tempfile` atomic-save helper with direct `os.open`
  exclusive-create temp files, and removed `functools.wraps` from the runtime
  service wrapper.
- Rebuilt the previews and payload zip. Self-test still passes.


## 1.0.0 — 2026-12-16

Initial WiFi Pineapple Pager port of **Cinder Pet** (Pet only; no Cinder
services, radios or network use).

### Included

- Portable Cinder Pet core: decay, 16 foods, training strike/dodge timing,
  personalities, XP/levels/rewards, cosmetics, four drone skins, goals,
  journal, rare moments, offline cap/floors and schema-v2 saves.
- Pager 480×222 `libpagerctl` UI with bitmap text, pre-rendered 480×222
  backgrounds, 208 original companion PNG frames and 32px food/UI icons.
- Main dashboard, training view, menu, food picker, looks, animation gallery,
  goals/journal/help text screens, settings, and optional Jump To handoff.
- Button mapping for A/B/D-pad/Power, RTTTL sound + vibration feedback, D-pad
  RGB LEDs by mood/training cue, and auto-dim with wake-only first press.
- Local persistence at `/mmc/root/loot/cinder-pet/pet.json` (fallback
  `/root/loot/cinder-pet/pet.json`) with atomic writes, 0600 file modes,
  corrupt-save preservation and offline welcome/cap.
- Self-contained payload runtime: bundled pagerctl library/wrapper, offline
  OpenWrt Python 3.11 `ctypes`/`libffi` modules and `install_pkg.py` fallback.
- `payload.sh` launcher with self-location, dependency checks, self-test,
  Pager UI stop/restore, error log/dialog and APP_HANDOFF loop.
- Host tests for core, service, UI (using a 480×222 Pager simulator with the
  Pager's 5×7 bitmap font), package/assets and payload checks; preview
  screenshots generated from the simulator.
