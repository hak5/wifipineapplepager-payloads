# Pager Jukebox

A full-screen jukebox for the WiFi Pineapple Pager, built on the **2.1.0**
audio stack. It plays two kinds of file across **two switchable folders**:
**`.mp3`** (through `pwmplay`, the new ALSA buzzer path) and **`.rtttl`**
ringtones (parsed and played **note-by-note straight on the buzzer**). It adds a
playlist, D-pad transport, and a **Shard-themed** full-screen "now playing"
screen — with the **real track title**, a **live progress bar** and MM:SS
times — drawn straight to the framebuffer.

## Install

Copy the `pager_jukebox/` folder to `/root/payloads/user/` on the Pager and run
it from the Payloads menu. **No manual setup needed** — on launch the payload:

1. **Creates both source folders** in the right place if they don't exist yet:
   - **`/mmc/root/mp3`** — your `.mp3` library
   - **`/mmc/root/ringtones`** — `.rtttl` ringtones (the stock folder)
2. **Installs the Lua dependency** on first run (`opkg install -d mmc lua`, to
   `/mmc` so it persists) for the fast UI — see *Fast path* below.
3. **Warns if anything is missing**: if both folders are empty it shows a dialog
   telling you exactly where to drop files and exits; if it's offline and Lua
   isn't installed yet it falls back to the slower bash UI with a log note.

So the usual flow is: run it once (it makes the folders + installs Lua), drop your
`.mp3`/`.rtttl` files into those folders, and run it again. Either folder may hold
either file type (detected per file). Switch folders live with **UP/DOWN**.

```
pager_jukebox/
  payload.sh        # the player (reads /mmc/root/mp3 and /mmc/root/ringtones)
  jbdraw.lua        # on-device Lua compositor (fast path) - runs on the Pager
  frames/           # pre-rendered UI assets, already rotated for /dev/fb0:
    base.raw        #   static Shard screen (panels, disc, EQ shards, empty bar)
    glyphs/         #   per-character tiles (B_* big title, S_* small) for live text
    fill.raw        #   one pink progress-fill row segment
    paused.raw      #   PAUSED badge tile
    layout.sh       #   coords/cell sizes for the bash fallback
    layout.lua      #   same, for jbdraw.lua
    base.png        #   human preview of base.raw
  tools/            # computer-side only (the Pager has no Python):
    gen_ui.py       #   build the assets + a byte-exact reference compositor/preview
    skit.py         #   Shard art kit (Pillow): angular font, cut-corner panels, shards

/mmc/root/mp3/        # <-- .mp3 library (source 1), on the eMMC not in the payload
/mmc/root/ringtones/  # <-- .rtttl ringtones (source 2), the stock folder
```

> You supply the audio; none is bundled. Keeping the library on the eMMC keeps
> big files out of the payload folder. To use different paths, edit the
> `SOURCES=(...)` array at the top of `payload.sh` (two or more folders).

## Controls

| Button | Action |
|---|---|
| `A` | Pause / resume (SIGSTOP / SIGCONT on the player) |
| `LEFT` / `RIGHT` | Previous / next track |
| `UP` / `DOWN` | Switch source folder (mp3 ⇄ ringtones) |
| `B` | Stop and exit |

The counter line shows the active folder and position, e.g. **`RINGTONES 3/8`**.
Switching folders jumps to that folder's first track. If you switch to an **empty
folder**, playback stops and the screen shows a notice — `MP3: EMPTY` with the
folder path (e.g. `/MMC/ROOT/MP3`) as the title and the clock frozen at `00:00` —
so it's clear *why* there's no music and where to add files. Switch again to leave.

Playback is at a **fixed level** (`FIXED_GAIN` at the top of `payload.sh`) — see
Volume below. The playlist auto-advances when a track ends and loops at the end.
Buttons are read with `WAIT_FOR_INPUT` (which returns `UP`/`DOWN`/`LEFT`/`RIGHT`/
`A`/`B`) — **not** `WAIT_FOR_BUTTON_PRESS`, which waits for one named button and
returns nothing.

## How it uses `pwmplay` (2.1.0)

Playback runs at realtime scheduling for smoother audio:

```
pwmplay -p rt -g <FIXED_GAIN> track.mp3
```

- **`-g` gain** sets the level. Default `FIXED_GAIN=200` (pwmplay's default; it
  soft-clips above 100). Change the one value at the top of `payload.sh`.
- **`-p rt`** keeps playback smooth under load.
- The buzzer-tuning flags (`-f` high-pass 1000 Hz, `-e` resonance 2700 Hz,
  `-b` 12 dB, `-a` AGC) are left at their defaults — already tuned for the buzzer.

### Volume — why it's fixed
There is **no live volume on this hardware**, verified on-device:
- No mixer (`amixer` isn't installed, no volume sysfs the ALSA path honours).
- `/sys/class/leds/buzzer/volume` is an output-duty reflection the driver
  overwrites each sample — writing it during PCM playback does nothing.
- `pwmplay` bakes its `-g` gain in at launch and has no live control.
- The Pager's system volume (Mute/Low/Med/High, `uci system.@pager[0].volume`)
  drives ringtones/alerts through `pineapd`, **not** `pwmplay` music.

So a playing track's level can't be changed without restarting it. Rather than
restart on every press, the player uses one `FIXED_GAIN` and has no volume
buttons. `pwmplay` is also one-shot (no pause/seek), so pause is done by stopping
the process (`kill -STOP/-CONT`).

### Mute
2.1.0 made ringtones follow the global mute, but on this firmware "mute" only
silences event *ringtones* (when muted they become the silent `Mute:...` RTTTL,
visible via `uci show | grep -i mute`). It does not mute the audio device, and is
often just the default state, so the jukebox does **not** gate on it — you opened
the player on purpose and `pwmplay` plays regardless.

## RTTTL ringtones — played directly on the buzzer

`.rtttl` files (Ring Tone Text Transfer Language, e.g.
`Achievement:d=16,o=5,b=125:c6,e6,g6,c7,e7,g7`) are **not** played through
`pwmplay`. The payload parses the RTTTL itself and drives the buzzer sysfs
(`/sys/class/leds/buzzer`) note-by-note: `frequency` sets the pitch, `brightness`
gates it on/off, and the note timing comes from the `d` (duration), `o` (octave)
and `b` (BPM) fields. Note frequencies are computed from an octave-4 semitone
table shifted by octave.

**Why not the `RINGTONE` command?** `RINGTONE "<rtttl>"` POSTs to pineapd's
`pager/beeper/play` API, which plays the tune **asynchronously and can't be
stopped** — a long ringtone keeps playing through a skip/exit, and a second
`RINGTONE` does not interrupt it (both verified on-device). Driving the buzzer
directly gives the jukebox real **skip, pause and a correct progress bar**, and
it never fights `pineapd` for the beeper. The player runs as a killable
background job just like `pwmplay`: skip/exit `kill` it (a `TERM` trap silences
the buzzer), and pause `STOP`s it (the foreground mutes `brightness` so no note
is held). Track **duration** for the bar is summed from the note values.

## The full-screen "now playing" UI (framebuffer)

If `frames/` is present **and** `UI_TAKEOVER` succeeds, the payload takes over the
screen and shows a live Shard-themed now-playing UI: the real **track title**, a
**TRACK i / n** counter, a **live pink progress bar** and **MM:SS** elapsed/total
times, plus static Shard chrome (indigo cut-corner panels, a ring "disc" and
colourful EQ shards). With no assets or if takeover fails it falls back to `LOG`
output and never touches the screen — so it is always safe to run.

### Drawing live text with no Python on-device

The Pager has **no Python**, and `/dev/fb0` is a rotated panel, so the device can
only `cat`/`dd` bytes. The trick: `tools/gen_ui.py` (on your computer) pre-renders
**everything already rotated into fb0 orientation** — a static `base.raw`, a
**glyph atlas** (one small tile per character, `frames/glyphs/`), a `fill.raw`
bar segment, a `paused.raw` badge, and `layout.{sh,lua}` with exact coordinates.
The frame is then composed on-device by **stamping glyph tiles** (title, counter,
times) into `base.raw` and **extending the progress fill**, in fb0 orientation.

**Fast path (Lua).** This mipsel CPU forks `dd` in ~10 ms, and a title is a few
hundred rows, so pure-bash stamping took ~8 s per track change. Instead the
payload composes the whole frame in **one Lua process** (`jbdraw.lua`, ~0.15 s)
and writes it to `/dev/fb0`. Lua isn't preinstalled, so on first run the payload
does a one-time `opkg install -d mmc lua` (installed to **/mmc** so it survives
reboots and firmware upgrades; ~70 KB). It checks for Lua on every launch and
warns if it can't install (e.g. offline). Output is byte-identical to the
computer-side reference (verified by md5, and the live `/dev/fb0` matches too).

**Fallback (bash).** With no Lua (offline, never installed), the payload uses the
original bash compositor — hundreds of small `dd` writes, a background ticker as
the sole writer to avoid races. Correct, just slower; the UI still works offline.

Track **duration** (for a proportional bar + total time) is parsed on-device from
the mp3 header in bash — ID3v2 tag skip, first Layer III frame header, and
Xing/Info or VBRI frame counts, else a CBR estimate. Uses `hexdump` (this firmware
has no `od`) with fast `tail -c +N | head -c` seeking and `stat` for size (never
`wc -c`, which would read the whole file). Verified against `ffprobe`.

### How the takeover works

The screen is painted by the firmware daemon **`pineapd`**. **`UI_TAKEOVER`** tells
it to hand the display *and* input to the payload; `UI_RELEASE` (in the cleanup
trap) gives them back. Do **not** use the `echo 0 > /sys/class/vtconsole/vtcon1/bind`
trick — this hardware has no `vtcon1` (only a dummy `vtcon0`), so it is a no-op and
frames just flicker as `pineapd` repaints over them.

### Framebuffer facts (from the device)

`/dev/fb0` is **222 x 480, 16bpp RGB565** (213,120 bytes, stride 444). The panel is
physically **portrait, rotated 90°** for the landscape 480x222 UI, so assets are
drawn landscape and rotated **`cw`** into the buffer (confirmed on-device; matches
the stock `display_image` `convert.py`). Landscape `(lx,ly)` maps to byte offset
`lx*444 + (221-ly)*2` — the one formula both `gen_ui.py` and `payload.sh` use.

### Regenerate / restyle (on your computer)

```
python3 tools/gen_ui.py build          # base.raw + glyph atlas + fill/paused + layout.{sh,lua}
python3 tools/gen_ui.py preview --title "..." --counter "TRACK 1 / 3" \
        --elapsed 42 --total 183       # frames/_preview.png + byte-exact _expected.raw
```

Needs Pillow. The palette/layout live near the top of `gen_ui.py` (Shard colours
come from `skit.py`). The `preview` command's `_expected.raw` is the byte-exact
reference used to verify the device: compose the same state on-device and the
bytes match (checked via md5). Each `.raw` frame is exactly 213,120 bytes.

## Status

**Working and verified on-device** (firmware 2.1.0): `.mp3` playback (`pwmplay`)
**and** `.rtttl` playback (direct buzzer), **live folder switching** between
`/mmc/root/mp3` and `/mmc/root/ringtones` (UP/DOWN), pause/resume, next/previous
track at a fixed level (no live volume on this hardware), auto-advance + loop,
clean exit, and the Shard-themed full-screen UI via `UI_TAKEOVER` with the
**live track title and progress bar**. A scripted-input end-to-end run played
mp3 → skipped → switched to ringtones (RTTTL on the buzzer, auto-advancing) →
switched back → exited cleanly, leaving the buzzer silent. The Lua compositor
is verified **byte-for-byte** against the computer-side reference (identical md5),
and the running payload's live `/dev/fb0` matches a fresh render too — so the panel
output is pixel-exact. Track changes render in **< 1 s** (Lua ~0.15 s + duration
parse ~0.13 s), down from ~8 s on the bash path.

Notes:
- The Pager has **no Python** — `tools/gen_ui.py` + `skit.py` run on your computer
  only. On-device, `jbdraw.lua` composes frames (fast), or bash `dd` as fallback.
- Lua is installed once via `opkg` to `/mmc`. Needs internet the first time only;
  offline first-run falls back to the (slower) bash UI.
- Control hints: **B EXIT** + **A PLAY/PAUSE** grouped bottom-left (the A/B
  buttons are together); bottom-right shows **`< > TRACK`** and **`^v SOURCE`**
  (the d-pad: left/right = track, up/down = folder).
- Titles are uppercased (Shard lettering) and truncated to the panel width; very
  long names are clipped (marquee scrolling is a future option).
- Duration is an estimate for VBR files without a Xing/VBRI header (rare); the bar
  then advances at the first-frame bitrate.
