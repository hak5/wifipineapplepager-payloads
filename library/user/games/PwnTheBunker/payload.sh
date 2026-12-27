#!/bin/bash
# Title: Pwn the Bunker
# Description: First-person 3D game - help Tac-Pine free the crew from the bunker and beat Evil Twin
# Author: SECT0101
# Version: 1.0.0
# Category: Games
#
# An original first-person 3D game drawn straight to the Pager screen. Find the
# keycards, break your friends out and beat Evil Twin in his command room.
# Story only: it never touches a radio.
#
# Requirements:
#   - Pager firmware 2.0.0 or newer (UI_TAKEOVER)
#   - python3-light (asks before installing: opkg -d mmc install python3-light)
#
# LED State Descriptions
#   Magenta Solid  - Loading / installing
#   Green Solid    - Game starting
#   Red (FAIL)     - Game files not found, or the game stopped with an error
#   Off            - Exited, or could not start (a message says why)
#
# Controls
#   Up / down    - Walk
#   Left / right - Turn. Title screen: choose a level. Pause: change the detail
#   Up / down    - Difficulty menu: choose Easy, Normal or Hard
#   A            - Fire, open a door, press the exit switch
#   Down+A       - Call Sharky, once he is free
#   Down (title) - Run the speed test
#   Down (pause) - Leave to the title screen
#   B            - Pause and map. Hold 2 seconds to exit from anywhere
#
# Files
#   game/  the game (Python standard library)
#   Loot: /root/loot/PwnTheBunker (progress.txt: levels, difficulty and best times; speed.txt: the speed report)

# Options
SOUND="1"                       # 1 = buzzer sounds, 0 = silent
VIBRATE="1"                     # 1 = shake on hits, 0 = off
OPEN_LEVELS="1"                 # levels you can choose without reaching them first (1 to 4)

#############################################################################
# Internals - no changes needed below this line
#############################################################################

PAYLOAD_VERSION="1.0.0"
LOOT_DIR="/root/loot/PwnTheBunker"
GAME_LOG="/tmp/pwnthebunker.log"
UI_LOCK="/tmp/pagerscribe-display.lock"             # display lock shared with NetRider and PagerTAK
UI_LOCKS_OTHER="/tmp/netrider-display.lock"         # also checked, never held
UI_OWNER="/tmp/pwnthebunker-ui.owner"              # pid of the game while it owns the screen
VIBRATOR="/sys/class/gpio/vibrator/value"
FAILED=0

# The Pager runs payloads from a staging copy, so $0 is not the payload folder.
# Use the launcher's _PAYLOAD_HOME, then the installed locations.
GAME_DIR=""
find_game() {
    local d
    for d in "${_PAYLOAD_HOME:-}" "${PAYLOAD_HOME:-}" "$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd)" \
             /root/payloads/user/games/PwnTheBunker /mmc/root/payloads/user/games/PwnTheBunker \
             /root/payloads/user/*/PwnTheBunker; do
        [ -f "$d" ] && d=$(dirname "$d")
        [ -n "$d" ] || continue
        [ -f "$d/game/play_pager.py" ] && { GAME_DIR="$d/game"; return 0; }
        [ -f "$d/play_pager.py" ] && { GAME_DIR="$d"; return 0; }        # copied without its subfolder
    done
    return 1
}

fail() { FAILED=1; LED FAIL; LOG red "$1"; ERROR_DIALOG "$1"; exit 1; }

fw_at_least() {  # fw_at_least MAJOR.MINOR -> true when /etc/pineapplepager/version is that or newer
    local v maj min want_maj=${1%%.*} want_min=${1#*.}
    read -r v < /etc/pineapplepager/version 2>/dev/null || [ -n "$v" ] || return 0   # unknown: let UI_TAKEOVER decide
    maj=${v%%.*}; min=${v#*.}; min=${min%%.*}
    [[ $maj =~ ^[0-9]+$ && $min =~ ^[0-9]+$ ]] || return 0
    [ "$maj" -gt "$want_maj" ] || { [ "$maj" -eq "$want_maj" ] && [ "$min" -ge "$want_min" ]; }
}

configure_python() {
    PYTHON_BIN=""
    local c v
    for c in /usr/bin/python3 /mmc/usr/bin/python3; do
        [ -x "$c" ] || continue
        [ "$c" = /mmc/usr/bin/python3 ] && export LD_LIBRARY_PATH="/mmc/usr/lib:/mmc/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
        v=$("$c" -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>/dev/null) || continue
        PYTHON_BIN=$c
        [ -d "/mmc/usr/lib/python$v" ] && export PYTHONPATH="/mmc/usr/lib/python$v:/mmc/usr/lib/python$v/lib-dynload${PYTHONPATH:+:$PYTHONPATH}"
        return 0
    done
    return 1
}

install_python() {
    local r id
    r=$(CONFIRMATION_DIALOG "Pwn the Bunker needs python3-light (about 5 MB, internet). Install now?")
    [ "$r" = "$DUCKYSCRIPT_USER_CONFIRMED" ] || return 1
    id=$(START_SPINNER "Installing Python")
    { opkg update; opkg -d mmc install python3-light || opkg install python3-light; } > "$GAME_LOG" 2>&1
    STOP_SPINNER "$id"
    configure_python && return 0
    ERROR_DIALOG "Python install failed. See $GAME_LOG"
    return 1
}

screen_busy() { ERROR_DIALOG "Another app has the screen. Close it, then try again."; }

# Claims the job of handing the screen back, so it happens exactly once
ui_claim() { [ "$(cat "$UI_OWNER" 2>/dev/null)" = "$1" ] && mv "$UI_OWNER" "$UI_OWNER.$BASHPID" 2>/dev/null && rm -f "$UI_OWNER.$BASHPID"; }

# Only matters if the game was killed in the middle of a shake
stop_motor() { [ -w "$VIBRATOR" ] && echo 0 > "$VIBRATOR"; }

GAME_PID=""
TAKEN=""                                            # 1 while the screen is taken over but not yet the game's
release_screen() {
    if [ -n "$TAKEN" ]; then                        # stopped in that moment
        TAKEN=""
        GAME_PID=${GAME_PID:-$!}
        [ -n "$GAME_PID" ] && { kill "$GAME_PID"; wait "$GAME_PID"; } 2>/dev/null
        GAME_PID=""
        rm -f "$UI_OWNER"
        stop_motor
        UI_RELEASE >/dev/null 2>&1
        return
    fi
    [ -n "$GAME_PID" ] || return
    kill "$GAME_PID" 2>/dev/null
    wait "$GAME_PID" 2>/dev/null
    stop_motor
    ui_claim "$GAME_PID" && UI_RELEASE >/dev/null 2>&1
    GAME_PID=""
}
cleanup() {
    release_screen
    [ "$FAILED" = 1 ] || LED OFF
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM

run_game() {
    local fd="" f rc
    if ! fw_at_least 2.0; then
        ERROR_DIALOG "Pwn the Bunker needs Pager firmware 2.0.0 or newer (this Pager: $(head -n1 /etc/pineapplepager/version 2>/dev/null))."
        return 75
    fi
    if command -v flock >/dev/null 2>&1; then
        exec {fd}>>"$UI_LOCK" || fd=""
        if [ -n "$fd" ] && ! flock -n "$fd"; then screen_busy; return 75; fi
        for f in $UI_LOCKS_OTHER; do
            if [ -e "$f" ] && ! flock -n "$f" true 2>/dev/null; then screen_busy; return 75; fi
        done
    fi
    TAKEN=1
    if ! UI_TAKEOVER >/dev/null 2>&1; then
        TAKEN=""
        ERROR_DIALOG "Could not take over the display. This needs Pager firmware 2.0.0 or newer."
        return 75
    fi
    LED GREEN
    PTB_SOUND="$SOUND" PTB_VIBRATE="$VIBRATE" PTB_OPEN="$OPEN_LEVELS" PTB_SAVE="$LOOT_DIR/progress.txt" PTB_REPORT="$LOOT_DIR/speed.txt" "$PYTHON_BIN" -B "$GAME_DIR/play_pager.py" 2> "$GAME_LOG" &
    GAME_PID=$!
    printf '%s\n' "$GAME_PID" > "$UI_OWNER"
    TAKEN=""
    # If this script is killed outright, a detached watchdog stops the game and restores the normal screen
    local wd='trap "" HUP INT TERM; [ -n "$3" ] && eval "exec $3>&-"
        while kill -0 "$1" 2>/dev/null; do
            kill -0 "$4" 2>/dev/null || { kill "$1" 2>/dev/null; sleep 2; break; }
            read -r _ _ z _ < "/proc/$1/stat" 2>/dev/null; [ "$z" = Z ] && break; sleep 1
        done; [ -w "$5" ] && echo 0 > "$5"; sleep 1
        [ "$(cat "$2" 2>/dev/null)" = "$1" ] && mv "$2" "$2.wd" 2>/dev/null && { rm -f "$2.wd"; UI_RELEASE >/dev/null 2>&1; LED OFF; }'
    if command -v setsid >/dev/null 2>&1; then
        setsid bash -c "$wd" pwnthebunker-watchdog "$GAME_PID" "$UI_OWNER" "$fd" "$$" "$VIBRATOR" </dev/null >/dev/null 2>&1 &
    else
        ( bash -c "$wd" pwnthebunker-watchdog "$GAME_PID" "$UI_OWNER" "$fd" "$$" "$VIBRATOR" </dev/null >/dev/null 2>&1 & )
    fi
    wait "$GAME_PID"; rc=$?
    release_screen
    return "$rc"
}

LED MAGENTA
LOG green "Pwn the Bunker $PAYLOAD_VERSION"
find_game || fail "Game files not found. Copy the whole PwnTheBunker folder, with its game folder, to /root/payloads/user/games/"
[ -r "$GAME_DIR/play_pager.py" ] || chmod -R u+rwX "$GAME_DIR" 2>/dev/null
configure_python || install_python || exit 1
mkdir -p "$LOOT_DIR" 2>/dev/null
LOG white "D-pad=Move A=Fire/open B=Pause"
LOG white "Hold B 2 seconds to exit"
run_game; rc=$?
[ "$rc" = 75 ] && exit 1                           # screen busy / firmware too old: already said so
[ "$rc" -eq 0 ] || fail "Game error ($rc): $(tail -n 1 "$GAME_LOG" 2>/dev/null)"
lines=()
if grep -q "pictures/s" "$GAME_LOG" 2>/dev/null; then    # only when this session was played: else speed.txt is an older one
    LOG green "Speed report: $LOOT_DIR/speed.txt"
    [ -r "$LOOT_DIR/speed.txt" ] && mapfile -t lines < "$LOOT_DIR/speed.txt"
fi
for line in "${lines[@]}"; do LOG white "$line"; done

exit 0
