#!/usr/bin/env bash
# Title: Pager Jukebox
# Description: Shard-themed full-screen jukebox (2.1.0 pwmplay + buzzer RTTTL)
#              with a live now-playing UI: real title + progress bar on /dev/fb0.
#              Plays .mp3 and .rtttl across two switchable folders.
# Author: RootJunky
# Version: 5
#
# Reference: ../../docs/command-reference.md
# Rules: LF line endings only. Ends with `exit 0`. DuckyScript commands are ALL-CAPS.
#
# Controls:
#   A           pause / resume   (SIGSTOP / SIGCONT on the player process)
#   LEFT RIGHT  previous / next track
#   UP DOWN     switch source folder (mp3 <-> ringtones)
#   B           stop and exit
#
# Two file types, auto-detected per track:
#   .mp3   -> pwmplay (PCM buzzer), fixed level (FIXED_GAIN)
#   .rtttl -> parsed and played note-by-note straight on /sys/class/leds/buzzer
#             (full skip/pause/progress; pineapd RINGTONE is async + unstoppable).
# Playback uses a FIXED level: the buzzer has no live mixer and pwmplay bakes its
# gain in at launch, so there is no in-player volume control.
#
# UI (Tier B): if the pre-rendered Shard assets exist in frames/ AND UI_TAKEOVER
#   succeeds, the screen shows a 480x222 "now playing" takeover drawn straight to
#   /dev/fb0. The device has no Python, so the computer-side tools/gen_ui.py
#   pre-renders (already rotated into fb0 orientation): base.raw, a glyph atlas
#   under frames/glyphs/, fill.raw, paused.raw and layout.sh. The payload STAMPS
#   the real title/counter/times (glyph tiles) and extends the progress fill with
#   small dd writes, then cats the frame to fb0. Without the assets or takeover it
#   falls back to LOG output and never fights the pineapd daemon for the screen.

PAYLOAD_NAME="pager_jukebox"
HOME_DIR="${_PAYLOAD_HOME:-$(cd "$(dirname "$0")" && pwd)}"
# Two source folders on the eMMC (not in the payload folder). UP/DOWN switches
# between them live. Each may hold .mp3 (played via pwmplay) and/or .rtttl
# ringtones (played note-by-note straight on the buzzer - see play_rtttl).
SOURCES=("/mmc/root/mp3" "/mmc/root/ringtones")
BUZ="/sys/class/leds/buzzer"         # buzzer sysfs: frequency (Hz) + brightness (on/off)
FRAMES="${HOME_DIR}/frames"
GL="${FRAMES}/glyphs"
BASE="${FRAMES}/base.raw"
FILL="${FRAMES}/fill.raw"
PAUSED="${FRAMES}/paused.raw"
JBDRAW="${HOME_DIR}/jbdraw.lua"
FB="/dev/fb0"
FIXED_GAIN=200                       # pwmplay -g (percent; default 200). Your level.

STATE="$(mktemp -d)"
CUR="${STATE}/cur.raw"               # the current composed frame (tmpfs)
CURP="${STATE}/curp.raw"             # paused overlay copy
DST="$CUR"                           # stamp destination (global)
USE_FB=0
LUA_OK=0                             # 1 = fast Lua compositor available
LUA_CMD="$(command -v lua 2>/dev/null || echo /mmc/usr/bin/lua)"

# The whole UI is drawn two ways. FAST PATH: a single Lua process (tools-free,
# installed once to /mmc, ~0.15s/frame) composes each frame via jbdraw.lua. Each
# dd fork on this mipsel CPU costs ~10ms, so the bash compositor below (hundreds
# of dd writes) is only the OFFLINE FALLBACK when Lua can't be installed.
ensure_lua() {
  export LD_LIBRARY_PATH="/mmc/usr/lib:${LD_LIBRARY_PATH}"
  "$LUA_CMD" -e 'os.exit(0)' 2>/dev/null && { LUA_OK=1; return; }
  LOG "One-time: installing lua for the fast UI (needs internet)..."
  opkg update >/dev/null 2>&1
  opkg install -d mmc lua >/dev/null 2>&1       # -d mmc: persists across reboots/upgrades
  LUA_CMD="$(command -v lua 2>/dev/null || echo /mmc/usr/bin/lua)"
  if "$LUA_CMD" -e 'os.exit(0)' 2>/dev/null; then LUA_OK=1; LOG green "lua ready";
  else LOG "no lua (offline?) - using the slower bash UI"; fi
}

# FAST PATH: compose+write one full frame. $1=mode(play|pause) $2=elapsed seconds
render_lua() {
  local dur; dur="$(cat "$STATE/dur")"; [ -n "$dur" ] || dur=-1
  "$LUA_CMD" "$JBDRAW" "$HOME_DIR" "$FB" "$1" \
    "$(cat "$STATE/title")" "$(cat "$STATE/counter")" "$2" "$dur" 2>/dev/null
}

# ============================ framebuffer compositor ======================
have_assets() { [ -f "$BASE" ] && [ -f "$FRAMES/layout.sh" ] && [ -d "$GL" ]; }

# stamp a pre-rotated tile ($1) of landscape size CW($2) x CH($3) at landscape
# (lx $4, ly $5) into $DST. Each of CW rows is CH*2 bytes at stride STRIDE.
stamp() {
  local tile="$1" CW="$2" CH="$3" lx="$4" ly="$5"
  local rowlen=$(( CH * 2 )) coloff=$(( (FB_W - ly - CH) * 2 )) r=0 off
  while [ "$r" -lt "$CW" ]; do
    off=$(( (lx + r) * STRIDE + coloff ))
    dd if="$tile" of="$DST" bs=1 skip=$(( r * rowlen )) count="$rowlen" seek="$off" conv=notrunc 2>/dev/null
    r=$(( r + 1 ))
  done
}

# stamp a string ($1) using atlas prefix ($2) with cell CW($3) CH($4) at (lx $5,
# ly $6), max chars ($7); $8="r" right-aligns within the field.
stamp_string() {
  local s CW="$3" CH="$4" lx="$5" ly="$6" max="$7" i=0 len ch code hex tile
  s=$(printf '%s' "$1" | tr 'a-z' 'A-Z'); s=$(printf '%.*s' "$max" "$s"); len=${#s}
  [ "$8" = "r" ] && lx=$(( lx + (max - len) * CW ))
  while [ "$i" -lt "$len" ]; do
    ch=${s:$i:1}; printf -v code '%d' "'$ch"; printf -v hex '%02X' "$code"
    tile="${GL}/$2_${hex}.raw"; [ -f "$tile" ] || tile="${GL}/$2_20.raw"
    stamp "$tile" "$CW" "$CH" $(( lx + i * CW )) "$ly"
    i=$(( i + 1 ))
  done
}

mmss() {  # seconds -> MM:SS, or --:-- if empty/unknown
  if [ -z "$1" ] || [ "$1" -lt 0 ] 2>/dev/null; then printf -- '--:--'; return; fi
  printf '%02d:%02d' $(( $1 / 60 )) $(( $1 % 60 ))
}

draw_track() {  # compose a fresh frame for the current track into CUR
  cp "$BASE" "$CUR"
  DST="$CUR"
  stamp_string "$(cat "$STATE/counter")" S "$S_CW" "$S_CH" "$C_LX" "$C_LY" "$C_MAX"
  stamp_string "$(cat "$STATE/title")"   B "$B_CW" "$B_CH" "$T_LX" "$T_LY" "$T_MAX"
  stamp_string "$(mmss "$(cat "$STATE/dur")")" S "$S_CW" "$S_CH" "$TT_LX" "$TT_LY" "$TT_MAX" r
  echo 0 > "$STATE/pr"
}

draw_elapsed() { stamp_string "$(mmss "$1")" S "$S_CW" "$S_CH" "$TE_LX" "$TE_LY" "$TE_MAX"; }

draw_fill() {   # extend the pink fill up to $1 rows (incremental)
  local tr="$1" pr r off rowlen=$(( P_TH * 2 )) coloff
  pr=$(cat "$STATE/pr"); [ "$tr" -le "$pr" ] && return
  [ "$tr" -gt "$P_W" ] && tr=$P_W
  coloff=$(( (FB_W - P_LY - P_TH) * 2 )); r=$pr
  while [ "$r" -lt "$tr" ]; do
    off=$(( (P_LX + r) * STRIDE + coloff ))
    dd if="$FILL" of="$CUR" bs=1 skip=$(( r * rowlen )) count="$rowlen" seek="$off" conv=notrunc 2>/dev/null
    r=$(( r + 1 ))
  done
  echo "$tr" > "$STATE/pr"
}

# FALLBACK UI ticker (no Lua): the ONLY writer to CUR/fb0 (avoids draw races).
# Uses incremental dd stamping - correct but slow on this CPU.
ticker_bash() {
  local el start dur now last=-1
  while [ "$(cat "$STATE/stop")" = 0 ]; do
    if [ "$(cat "$STATE/tc")" = 1 ]; then
      echo 0 > "$STATE/tc"; draw_track; last=-1
      [ "$(cat "$STATE/paused")" = 1 ] || cat "$CUR" > "$FB" 2>/dev/null
    fi
    if [ "$(cat "$STATE/empty" 2>/dev/null)" = 1 ]; then sleep 1; continue; fi
    if [ "$(cat "$STATE/paused")" = 1 ]; then
      if [ "$(cat "$STATE/pd")" != 1 ]; then
        cp "$CUR" "$CURP"; DST="$CURP"
        stamp "$PAUSED" "$PB_W" "$PB_CH" "$PB_LX" "$PB_LY"; DST="$CUR"
        cat "$CURP" > "$FB" 2>/dev/null; echo 1 > "$STATE/pd"
      fi
    else
      [ "$(cat "$STATE/pd")" = 1 ] && echo 0 > "$STATE/pd"
      start=$(cat "$STATE/start"); dur=$(cat "$STATE/dur"); now=$(date +%s)
      el=$(( now - start )); [ "$el" -lt 0 ] && el=0
      [ -n "$dur" ] && [ "$dur" -gt 0 ] 2>/dev/null && [ "$el" -gt "$dur" ] && el=$dur
      if [ "$el" != "$last" ]; then
        last=$el; draw_elapsed "$el"
        if [ -n "$dur" ] && [ "$dur" -gt 0 ] 2>/dev/null; then
          draw_fill $(( P_W * el / dur ))
        fi
        cat "$CUR" > "$FB" 2>/dev/null
      fi
    fi
    sleep 1
  done
}

# FAST UI ticker (Lua): recomposes the whole frame each change (~0.15s)
ticker_lua() {
  local el start dur now last=-2 psig=""
  while [ "$(cat "$STATE/stop")" = 0 ]; do
    [ "$(cat "$STATE/tc")" = 1 ] && { echo 0 > "$STATE/tc"; last=-2; }
    if [ "$(cat "$STATE/empty" 2>/dev/null)" = 1 ]; then
      [ "$psig" = E ] || { render_lua play 0; psig=E; }   # static empty-folder notice, no clock
      sleep 0.3; continue
    fi
    if [ "$(cat "$STATE/paused")" = 1 ]; then
      if [ "$psig" != P ]; then
        render_lua pause "$(( $(cat "$STATE/pause_at") - $(cat "$STATE/start") ))"; psig=P
      fi
    else
      psig=""
      start=$(cat "$STATE/start"); now=$(date +%s); el=$(( now - start )); [ "$el" -lt 0 ] && el=0
      dur=$(cat "$STATE/dur"); [ -n "$dur" ] && [ "$dur" -gt 0 ] 2>/dev/null && [ "$el" -gt "$dur" ] && el=$dur
      [ "$el" != "$last" ] && { last=$el; render_lua play "$el"; }
    fi
    sleep 0.3
  done
}

# dispatcher: Lua if available, else the bash fallback
ticker() { [ "$USE_FB" = 1 ] || return 0; if [ "$LUA_OK" = 1 ]; then ticker_lua; else ticker_bash; fi; }

# ============================ mp3 duration (device-side) ==================
# read $3 decimal bytes from $1 at offset $2 - fast seek (no byte-by-byte dd),
# hexdump because this firmware has no `od`.
_bytes() {
  if [ "$2" -le 0 ]; then head -c "$3" "$1" 2>/dev/null | hexdump -v -e '/1 "%u "'
  else tail -c +"$(( $2 + 1 ))" "$1" 2>/dev/null | head -c "$3" | hexdump -v -e '/1 "%u "'; fi
}

mp3_duration() {
  local f="$1" sz h astart i found B2 B3 ver bri sri brt srt spf bitrate srate w p flags nframes
  [ -f "$f" ] || return 0
  h=( $(_bytes "$f" 0 10) )
  astart=0
  if [ "${h[0]}" = 73 ] && [ "${h[1]}" = 68 ] && [ "${h[2]}" = 51 ]; then
    astart=$(( 10 + ( (${h[6]}<<21) | (${h[7]}<<14) | (${h[8]}<<7) | ${h[9]} ) ))
  fi
  w=( $(_bytes "$f" "$astart" 80) )
  found=-1; i=0
  while [ "$i" -le 8 ]; do
    if [ "${w[i]}" = 255 ] && [ $(( ${w[i+1]} & 224 )) = 224 ]; then found=$i; break; fi
    i=$(( i + 1 ))
  done
  [ "$found" -lt 0 ] && return 0
  B2=${w[found+1]}; B3=${w[found+2]}
  ver=$(( (B2>>3) & 3 )); bri=$(( (B3>>4) & 15 )); sri=$(( (B3>>2) & 3 ))
  [ "$sri" = 3 ] && return 0
  if [ "$ver" = 3 ]; then
    brt=(0 32 40 48 56 64 80 96 112 128 160 192 224 256 320 0); srt=(44100 48000 32000); spf=1152
  else
    brt=(0 8 16 24 32 40 48 56 64 80 96 112 128 144 160 0); srt=(22050 24000 16000); spf=576
    [ "$ver" = 0 ] && srt=(11025 12000 8000)
  fi
  bitrate=${brt[bri]}; srate=${srt[sri]}
  [ -z "$srate" ] || [ "$srate" = 0 ] && return 0
  p=-1; i=0
  while [ "$i" -le 72 ]; do
    if { [ "${w[i]}" = 88 ] && [ "${w[i+1]}" = 105 ] && [ "${w[i+2]}" = 110 ] && [ "${w[i+3]}" = 103 ]; } ||
       { [ "${w[i]}" = 73 ] && [ "${w[i+1]}" = 110 ] && [ "${w[i+2]}" = 102 ] && [ "${w[i+3]}" = 111 ]; }; then p=$i; break; fi
    i=$(( i + 1 ))
  done
  if [ "$p" -ge 0 ]; then
    flags=$(( (${w[p+4]}<<24)|(${w[p+5]}<<16)|(${w[p+6]}<<8)|${w[p+7]} ))
    if [ $(( flags & 1 )) = 1 ]; then
      nframes=$(( (${w[p+8]}<<24)|(${w[p+9]}<<16)|(${w[p+10]}<<8)|${w[p+11]} ))
      [ "$nframes" -gt 0 ] && { echo $(( nframes * spf / srate )); return 0; }
    fi
  fi
  i=$(( found + 36 ))
  if [ "${w[i]}" = 86 ] && [ "${w[i+1]}" = 66 ] && [ "${w[i+2]}" = 82 ] && [ "${w[i+3]}" = 73 ]; then
    nframes=$(( (${w[i+14]}<<24)|(${w[i+15]}<<16)|(${w[i+16]}<<8)|${w[i+17]} ))
    [ "$nframes" -gt 0 ] && { echo $(( nframes * spf / srate )); return 0; }
  fi
  [ "$bri" = 0 ] || [ "$bri" = 15 ] && return 0
  [ "$bitrate" -gt 0 ] 2>/dev/null || return 0
  sz=$(stat -c %s "$f" 2>/dev/null) || sz=$(wc -c < "$f" 2>/dev/null)   # size only needed for CBR
  [ -n "$sz" ] || return 0
  echo $(( (sz - astart) * 8 / (bitrate * 1000) ))
}

# ============================ cleanup =====================================
# ============================ sources / playlist ==========================
# A playlist is just the active source folder's .mp3 + .rtttl files, one path
# per line in $STATE/playlist. The chain reads it fresh each track, so a live
# folder switch (UP/DOWN) takes effect on the very next track.
SRC_NAME() {                         # pretty label for the counter line
  case "$1" in
    */mp3)       echo "MP3" ;;
    */ringtones) echo "RINGTONES" ;;
    *)           basename "$1" | tr 'a-z' 'A-Z' ;;
  esac
}
list_source() { ls -1 "$1"/*.mp3 "$1"/*.rtttl 2>/dev/null; }
write_playlist() {                   # ($STATE/src -> $STATE/playlist)
  local d="${SOURCES[$(cat "$STATE/src")]}"
  : > "$STATE/playlist"
  list_source "$d" | while IFS= read -r f; do [ -n "$f" ] && printf '%s\n' "$f"; done >> "$STATE/playlist"
}
playlist_count() { local c; c=$(grep -c . "$STATE/playlist" 2>/dev/null); echo "${c:-0}"; }
playlist_get()   { sed -n "$(( $1 + 1 ))p" "$STATE/playlist"; }

# ============================ RTTTL buzzer player =========================
# RINGTONE (pineapd) plays ringtones async and can't be stopped/skipped, so we
# parse RTTTL ourselves and drive /sys/class/leds/buzzer directly: full skip,
# pause and progress, and never fighting the daemon for the beeper.
declare -A SEMI=( [c]=0 [c#]=1 [d]=2 [d#]=3 [e]=4 [f]=5 [f#]=6 [g]=7 [g#]=8 [a]=9 [a#]=10 [b]=11 )
RT_BASE4=(262 277 294 311 330 349 370 392 415 440 466 494)   # octave-4 Hz, by semitone
rtttl_each() {                       # $1 = rtttl string, $2 = callback(freq ms ispause)
  local s="$1" cb="$2" rest settings notes defd defo defb whole p tok d note sharp oct dot ms idx m freq
  s="${s//[[:space:]]/}"; rest="${s#*:}"; settings="${rest%%:*}"; notes="${rest#*:}"
  defd=4; defo=6; defb=63
  local IFS=','
  for p in $settings; do case "$p" in d=*) defd="${p#d=}";; o=*) defo="${p#o=}";; b=*) defb="${p#b=}";; esac; done
  whole=$(( 240000 / defb ))         # whole-note ms = 4 * (60000 / bpm)
  for tok in $notes; do
    [ -z "$tok" ] && continue; tok="${tok,,}"
    [[ "$tok" =~ ^([0-9]*)([a-gp])(#?)([0-9]*)(\.?)$ ]] || continue
    d="${BASH_REMATCH[1]}"; [ -z "$d" ] && d=$defd
    note="${BASH_REMATCH[2]}"; sharp="${BASH_REMATCH[3]}"
    oct="${BASH_REMATCH[4]}"; [ -z "$oct" ] && oct=$defo; dot="${BASH_REMATCH[5]}"
    ms=$(( whole / d )); [ -n "$dot" ] && ms=$(( ms * 3 / 2 ))
    if [ "$note" = p ]; then
      "$cb" 0 "$ms" 1
    else
      idx=${SEMI[${note}${sharp}]}; m=$(( oct - 4 ))
      if [ "$m" -ge 0 ]; then freq=$(( RT_BASE4[idx] << m )); else freq=$(( RT_BASE4[idx] >> (-m) )); fi
      "$cb" "$freq" "$ms" 0
    fi
  done
  unset IFS
}
_rt_sum=0; _rt_add() { _rt_sum=$(( _rt_sum + $2 )); }
rtttl_duration() {                   # whole-tune length in whole seconds (>=1)
  _rt_sum=0; rtttl_each "$1" _rt_add; local s=$(( (_rt_sum + 999) / 1000 )); [ "$s" -lt 1 ] && s=1; echo "$s"
}
_rt_sleepms() { sleep "$(( $1 / 1000 )).$(printf '%03d' $(( $1 % 1000 )))"; }
_rt_play() {                         # freq ms ispause -> drive the buzzer
  local on
  if [ "$3" = 1 ]; then echo 0 > "$BUZ/brightness" 2>/dev/null; _rt_sleepms "$2"; return; fi
  on=$(( $2 * 85 / 100 ))
  echo "$1" > "$BUZ/frequency" 2>/dev/null; echo 255 > "$BUZ/brightness" 2>/dev/null; _rt_sleepms "$on"
  echo 0 > "$BUZ/brightness" 2>/dev/null; _rt_sleepms "$(( $2 - on ))"
}
play_rtttl() {                       # $1 = rtttl string (runs as a killable bg job)
  trap 'echo 0 > "$BUZ/brightness" 2>/dev/null; exit 0' TERM INT
  echo none > "$BUZ/trigger" 2>/dev/null
  rtttl_each "$1" _rt_play
  echo 0 > "$BUZ/brightness" 2>/dev/null
}

cleanup() {
  echo 1 > "$STATE/stop" 2>/dev/null
  echo 0 > "$BUZ/brightness" 2>/dev/null
  [ -s "$STATE/pid" ]   && kill "$(cat "$STATE/pid")"   2>/dev/null
  [ -s "$STATE/chain" ] && kill "$(cat "$STATE/chain")" 2>/dev/null
  [ -s "$STATE/tick" ]  && kill "$(cat "$STATE/tick")"  2>/dev/null
  [ "$USE_FB" = 1 ] && UI_RELEASE 2>/dev/null
  rm -rf "$STATE"
}
trap cleanup EXIT

# ============================ preflight ===================================
command -v pwmplay >/dev/null 2>&1 || { ERROR_DIALOG "pwmplay not found (needs firmware 2.1.0+)"; exit 1; }

# Create both source folders in the right place if they are not there yet, so the
# user always has somewhere to drop audio (.mp3) and ringtones (.rtttl).
for d in "${SOURCES[@]}"; do
  [ -d "$d" ] || { mkdir -p "$d" 2>/dev/null && LOG "Created $d"; }
done

# Need at least one source folder with a playable file - warn clearly if empty.
INIT_SRC=-1
for i in "${!SOURCES[@]}"; do
  if [ -n "$(list_source "${SOURCES[$i]}" | head -n1)" ]; then INIT_SRC=$i; break; fi
done
if [ "$INIT_SRC" -lt 0 ]; then
  LOG red "No audio found. Add files, then run again."
  ERROR_DIALOG "Jukebox: no audio yet. Put .mp3 in ${SOURCES[0]} or .rtttl in ${SOURCES[1]}, then run again."
  exit 1
fi

# UI assets + Lua fast path (both optional - the payload still plays without them).
if have_assets; then
  . "$FRAMES/layout.sh"
  ensure_lua                         # installs the lua dependency on first run (warns if offline)
  if UI_TAKEOVER 2>/dev/null; then USE_FB=1; cat "$BASE" > "$FB" 2>/dev/null; fi
else
  LOG "UI assets missing (frames/) - playing with log output only"
fi

# ============================ shared state ================================
echo 0 > "$STATE/idx"; echo 0 > "$STATE/stop"; echo 0 > "$STATE/nav"
echo 0 > "$STATE/paused"; echo 0 > "$STATE/pd"; echo 0 > "$STATE/tc"; echo 0 > "$STATE/pr"
: > "$STATE/pid"; : > "$STATE/title"; : > "$STATE/counter"; : > "$STATE/dur"
echo mp3 > "$STATE/type"; echo 0 > "$STATE/empty"
echo "$INIT_SRC" > "$STATE/src"; write_playlist
date +%s > "$STATE/start"; echo 0 > "$STATE/pause_at"

# ============================ background audio chain ======================
chain() {
  local idx f name dur n
  while [ "$(cat "$STATE/stop")" = 0 ]; do
    n=$(playlist_count)
    if [ "$n" -lt 1 ]; then echo 0 > "$STATE/nav"; sleep 1; continue; fi
    echo 0 > "$STATE/empty"
    idx=$(cat "$STATE/idx"); [ "$idx" -ge "$n" ] && { idx=0; echo 0 > "$STATE/idx"; }
    f="$(playlist_get "$idx")"; [ -z "$f" ] && { sleep 1; continue; }
    name=$(basename "$f"); name=${name%.*}
    echo "$name" > "$STATE/title"
    echo "$(SRC_NAME "${SOURCES[$(cat "$STATE/src")]}") $(( idx + 1 ))/$n" > "$STATE/counter"
    case "$f" in
      *.rtttl) echo rtttl > "$STATE/type"; dur=$(rtttl_duration "$(cat "$f")") ;;
      *)       echo mp3   > "$STATE/type"; dur=$(mp3_duration "$f") ;;
    esac
    echo "$dur" > "$STATE/dur"
    date +%s > "$STATE/start"; echo 0 > "$STATE/paused"; echo 0 > "$STATE/pd"
    echo 1 > "$STATE/tc"
    LOG green "Now playing: $name"
    if [ "$(cat "$STATE/type")" = rtttl ]; then
      play_rtttl "$(cat "$f")" & echo $! > "$STATE/pid"
    else
      pwmplay -p rt -g "$FIXED_GAIN" "$f" & echo $! > "$STATE/pid"
    fi
    wait "$(cat "$STATE/pid")" 2>/dev/null
    if [ "$(cat "$STATE/nav")" = 1 ]; then
      echo 0 > "$STATE/nav"
    else
      echo $(( (idx + 1) % n )) > "$STATE/idx"
    fi
  done
}
chain &  echo $! > "$STATE/chain"
ticker & echo $! > "$STATE/tick"

skip() {  # $1 = +1 or -1
  local n cur
  n=$(playlist_count); [ "$n" -lt 1 ] && return
  echo 1 > "$STATE/nav"
  echo $(( ( $(cat "$STATE/idx") + $1 + n ) % n )) > "$STATE/idx"
  cur=$(cat "$STATE/pid"); kill -CONT "$cur" 2>/dev/null; kill "$cur" 2>/dev/null
}

switch_source() {  # UP/DOWN: move to the next source folder (even if it is empty)
  local cur s n nm was_empty
  was_empty=$(cat "$STATE/empty" 2>/dev/null)
  s=$(( ( $(cat "$STATE/src") + 1 ) % ${#SOURCES[@]} ))
  echo "$s" > "$STATE/src"; write_playlist
  echo 0 > "$STATE/idx"; paused=0; echo 0 > "$STATE/paused"
  # Only guard idx if a track is actually playing (coming from a non-empty folder).
  [ "$was_empty" = 1 ] || echo 1 > "$STATE/nav"
  nm="$(SRC_NAME "${SOURCES[$s]}")"
  n=$(playlist_count)
  if [ "$n" -lt 1 ]; then
    # Empty folder: stop playback and explain on screen why there is no music.
    echo "$nm: EMPTY" > "$STATE/counter"
    echo "${SOURCES[$s]}" > "$STATE/title"
    echo 0 > "$STATE/dur"; echo 1 > "$STATE/empty"; echo 1 > "$STATE/tc"
    LOG red "$nm empty - add .mp3/.rtttl to ${SOURCES[$s]}"
  else
    echo 0 > "$STATE/empty"
    LOG green "Source: $nm"
  fi
  cur=$(cat "$STATE/pid"); kill -CONT "$cur" 2>/dev/null; kill "$cur" 2>/dev/null
}

# ============================ foreground: D-pad ===========================
paused=0
while :; do
  BTN="$(WAIT_FOR_INPUT)" || break
  cur=$(cat "$STATE/pid")
  case "$BTN" in
    A)
      if [ "$paused" -eq 0 ]; then
        kill -STOP "$cur" 2>/dev/null; paused=1
        # rtttl plays on the buzzer; STOP freezes the player mid-note, so mute it
        [ "$(cat "$STATE/type")" = rtttl ] && echo 0 > "$BUZ/brightness" 2>/dev/null
        date +%s > "$STATE/pause_at"; echo 1 > "$STATE/paused"; LOG "Paused"
      else
        kill -CONT "$cur" 2>/dev/null; paused=0
        local_now=$(date +%s); pa=$(cat "$STATE/pause_at"); st=$(cat "$STATE/start")
        echo $(( st + local_now - pa )) > "$STATE/start"; echo 0 > "$STATE/paused"; LOG green "Resume"
      fi ;;
    RIGHT) paused=0; echo 0 > "$STATE/paused"; skip  1 ;;
    LEFT)  paused=0; echo 0 > "$STATE/paused"; skip -1 ;;
    UP|DOWN) switch_source ;;
    B)     break ;;
  esac
done

LOG "Jukebox closed"
exit 0
