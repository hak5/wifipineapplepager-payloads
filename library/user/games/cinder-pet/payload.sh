#!/bin/bash
# Title: Cinder Pet
# Description: Cinder's ember-fox companion on the WiFi Pineapple Pager with a
#              Pwnagotchi-style autonomous WiFi handshake hunt (native PineAP
#              recon/examine/deauth + handshake capture), plus Cinder and Ember
#              companions (Cinder, Ember, Flicker) with evolutions, codex and
#              companion foods. Feed, pet, play,
#              nap, timed training, goals, journal, looks, animation gallery,
#              offline progress and local saves. Optional PMKID/WPS tools
#              are installed once after an in-app prompt. Authorized testing
#              only; no uploads, no cloud.
# Author: Cinder
# Version: 1.6.0
# Category: games
# Firmware: WiFi Pineapple Pager 2.0.0+
# Dependencies: python3 + ctypes (offline runtime bundled), pagerctl (bundled);
#               optional hcxdumptool/hcxtools/reaver/pixiewps installed once
#               from opkg after confirmation for PMKID/WPS/Prey Radar features
# Library: libpagerctl.so (pagerctl)

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd)"
PAYLOAD_DIR=""
for candidate in "${_PAYLOAD_HOME:-}" "${PAYLOAD_HOME:-}" "$SCRIPT_DIR" \
                 /root/payloads/user/*/cinder-pet \
                 /mmc/root/payloads/user/*/cinder-pet; do
    [ -n "$candidate" ] || continue
    if [ -f "$candidate/pet.py" ]; then
        PAYLOAD_DIR="$candidate"
        break
    fi
done
if [ -z "$PAYLOAD_DIR" ]; then
    for root in /root/payloads /mmc/root/payloads /root /mmc/root /tmp; do
        [ -d "$root" ] || continue
        FOUND_FILE="$(find -L "$root" -maxdepth 7 -name pet_ui.py -print -quit 2>/dev/null)"
        if [ -n "$FOUND_FILE" ]; then
            PAYLOAD_DIR="$(dirname "$FOUND_FILE")"
            break
        fi
    done
fi
[ -n "$PAYLOAD_DIR" ] || PAYLOAD_DIR="$SCRIPT_DIR"

export PYTHONDONTWRITEBYTECODE=1
export PATH="/mmc/usr/sbin:/mmc/usr/bin:/mmc/sbin:/mmc/bin:/usr/sbin:/usr/bin:/sbin:/bin:$PATH"
for pylib in /mmc/usr/lib/python3* /mmc/usr/lib/python3*/site-packages \
             /mmc/usr/lib/python3*/lib-dynload /usr/lib/python3* \
             /usr/lib/python3*/lib-dynload; do
    [ -d "$pylib" ] && PYTHONPATH="$pylib:${PYTHONPATH:-}"
done
# Offline ctypes/libffi bundled with the payload (OpenWrt 24.10 / Python 3.11).
DEPS="$PAYLOAD_DIR/deps"
if [ -d "$DEPS/ctypes/usr/lib/python3.11" ]; then
    PYTHONPATH="$DEPS/ctypes/usr/lib/python3.11:$DEPS/ctypes/usr/lib/python3.11/lib-dynload:${PYTHONPATH:-}"
fi
if [ -d "$DEPS/libffi/usr/lib" ]; then
    LD_LIBRARY_PATH="$DEPS/libffi/usr/lib:${LD_LIBRARY_PATH:-}"
fi
export PYTHONPATH="$PAYLOAD_DIR/lib:$PAYLOAD_DIR:${PYTHONPATH:-}"
export LD_LIBRARY_PATH="/mmc/usr/lib:$PAYLOAD_DIR/lib:${LD_LIBRARY_PATH:-}"

log() {
    if command -v LOG >/dev/null 2>&1; then
        LOG "$@" 2>/dev/null || true
    else
        echo "$*"
    fi
}

pick() {
    if command -v LIST_PICKER >/dev/null 2>&1; then
        LIST_PICKER "$@"
    else
        echo "${@: -1}"
    fi
}

python_ok() {
    command -v python3 >/dev/null 2>&1 && \
        ( cd "$PAYLOAD_DIR" && python3 -c 'import ctypes, pagerctl' >/dev/null 2>&1 )
}

install_ctypes() {
    INSTALLER="$PAYLOAD_DIR/install_pkg.py"
    if [ ! -f "$INSTALLER" ]; then
        log "red" "install_pkg.py is missing from $PAYLOAD_DIR"
        return 1
    fi
    INSTALL_LOG=/tmp/cinder-pet-install.log
    : > "$INSTALL_LOG"
    log ""
    log "cyan" "Checking Pager package feed..."
    opkg update >>"$INSTALL_LOG" 2>&1 || true
    for CMD in \
        "python3 $INSTALLER python3-ctypes" \
        "python3 $INSTALLER --dest /mmc python3-ctypes" \
        "opkg install -d mmc python3-ctypes"; do
        log "cyan" "Trying: $CMD"
        OUTPUT=$(eval "$CMD" 2>&1)
        printf '%s\n' "$OUTPUT" >>"$INSTALL_LOG"
        printf '%s\n' "$OUTPUT" | while IFS= read -r line; do
            [ -n "$line" ] && log "  $line"
        done
        if python_ok; then
            log "green" "python3-ctypes installed."
            return 0
        fi
    done
    log "red" "python3-ctypes install failed. Last lines:"
    tail -n 6 "$INSTALL_LOG" 2>/dev/null | while IFS= read -r line; do
        log "  $line"
    done
    return 1
}

check_python() {
    if ! command -v python3 >/dev/null 2>&1; then
        log ""
        log "red" "Python 3 is not installed."
        log "The Pager's stock python3-light is normally present."
        local choice
        choice=$(pick "Python 3 required" \
            "Install python3 to MMC" "Exit" "Install python3 to MMC") || exit 0
        [ "$choice" = "Install python3 to MMC" ] || exit 0
        log "cyan" "Updating package lists..."
        opkg update 2>&1 | while IFS= read -r line; do log "  $line"; done
        log "cyan" "Installing python3 to MMC..."
        opkg -d mmc install python3 2>&1 | while IFS= read -r line; do log "  $line"; done
        if ! command -v python3 >/dev/null 2>&1; then
            log "red" "python3 is still missing."
            command -v ERROR_DIALOG >/dev/null 2>&1 && \
                ERROR_DIALOG "Python 3 is required for Cinder Pet."
            exit 1
        fi
    fi
    if python_ok; then
        return 0
    fi
    if ! python3 -c 'import ctypes' >/dev/null 2>&1; then
        log ""
        log "yellow" "Python 3 is present but ctypes is missing."
        local choice
        choice=$(pick "Pager graphics runtime" \
            "Install python3-ctypes" "Exit" "Install python3-ctypes") || exit 0
        if [ "$choice" != "Install python3-ctypes" ]; then
            exit 0
        fi
        if ! install_ctypes; then
            log "red" "Graphical runtime is not available."
            command -v ERROR_DIALOG >/dev/null 2>&1 && \
                ERROR_DIALOG "ctypes failed to load. Check the payload log."
            exit 1
        fi
        python_ok && return 0
    fi
    # ctypes exists but pagerctl failed to load its shared library.
    if [ -f "$PAYLOAD_DIR/pet.py" ] && [ -f "$PAYLOAD_DIR/lib/pagerctl.py" ] && \
       [ -f "$PAYLOAD_DIR/lib/libpagerctl.so" ]; then
        LOAD_ERR="$(cd "$PAYLOAD_DIR" && python3 -c 'import pagerctl' 2>&1 >/dev/null)"
        log "red" "pagerctl failed to load: $LOAD_ERR"
    else
        log "red" "Cinder Pet runtime files are missing from $PAYLOAD_DIR"
    fi
    command -v ERROR_DIALOG >/dev/null 2>&1 && \
        ERROR_DIALOG "Cinder Pet runtime failed to load. Re-copy the payload folder."
    return 1
}

if [ ! -f "$PAYLOAD_DIR/pet.py" ] || \
   [ ! -f "$PAYLOAD_DIR/lib/pagerctl.py" ] || \
   [ ! -f "$PAYLOAD_DIR/lib/libpagerctl.so" ]; then
    log "red" "Cinder Pet payload is incomplete in $PAYLOAD_DIR"
    command -v ERROR_DIALOG >/dev/null 2>&1 && \
        ERROR_DIALOG "Cinder Pet files missing. Re-copy the whole cinder-pet folder."
    exit 1
fi
if [ ! -f "$PAYLOAD_DIR/assets/data/manifest.json" ]; then
    log "red" "Cinder Pet assets are missing from $PAYLOAD_DIR/assets"
    command -v ERROR_DIALOG >/dev/null 2>&1 && \
        ERROR_DIALOG "Cinder Pet assets missing. Re-copy the whole folder."
    exit 1
fi

check_python || exit 1
: > /tmp/cinder-pet-selftest.log 2>/dev/null || true
if ! python3 "$PAYLOAD_DIR/pet.py" --self-test >>/tmp/cinder-pet-selftest.log 2>&1; then
    DETAIL=$(tail -n 3 /tmp/cinder-pet-selftest.log 2>/dev/null | tr '\n' ' ')
    log "red" "Cinder Pet self-test failed: $DETAIL"
    command -v ERROR_DIALOG >/dev/null 2>&1 && \
        ERROR_DIALOG "Cinder Pet self-test failed. ${DETAIL:-See /tmp/cinder-pet-selftest.log}"
    exit 1
fi

if [ -d /mmc/root/loot ] && [ -w /mmc/root/loot ]; then
    LOOT=/mmc/root/loot/cinder-pet
else
    LOOT=/root/loot/cinder-pet
fi
mkdir -p "$LOOT" 2>/dev/null || LOOT=/tmp/cinder-pet
mkdir -p "$LOOT" 2>/dev/null || true
chmod 700 "$LOOT" 2>/dev/null || true
ERRLOG="$LOOT/last-error.log"
: > "$ERRLOG" 2>/dev/null || ERRLOG=/tmp/cinder-pet.err

TAKEOVER=""
PAGER_WAS_RUNNING=0
CLEANED=0
cleanup() {
    [ "$CLEANED" = "1" ] && return
    CLEANED=1
    if [ "$TAKEOVER" = "ui" ]; then
        UI_RELEASE >/dev/null 2>&1 || true
    fi
    # Stop any external offensive tool child processes and our own pineapd
    # even if Python died before its cleanup, then restore the stock service.
    killall hcxdumptool wash reaver pixiewps hcxpcapngtool \
        >/dev/null 2>&1 || true
    killall pineapd >/dev/null 2>&1 || true
    sleep 0.2
    if [ "$PAGER_WAS_RUNNING" -eq 1 ] || ! pgrep -x pineapple >/dev/null 2>&1; then
        /etc/init.d/pineapplepager start >/dev/null 2>&1 || true
    fi
    sleep 0.3
    if [ -x /etc/init.d/pineapd ] && ! pgrep -x pineapd >/dev/null 2>&1; then
        /etc/init.d/pineapd start >/dev/null 2>&1 || true
    fi
    rm -f "$PAYLOAD_DIR/data/.next_payload" 2>/dev/null || true
}
on_signal() {
    cleanup
    exit 130
}
trap cleanup EXIT
trap on_signal INT TERM

if [ -x /etc/init.d/pineapplepager ] && \
   /etc/init.d/pineapplepager status >/dev/null 2>&1; then
    PAGER_WAS_RUNNING=1
fi
if command -v UI_TAKEOVER >/dev/null 2>&1; then
    UI_TAKEOVER >/dev/null 2>&1 && TAKEOVER=ui
fi
# Free the framebuffer and input device for the C pagerctl library.
/etc/init.d/pineapplepager stop >/dev/null 2>&1 || true
sleep 0.3

NEXT_PAYLOAD_FILE="$PAYLOAD_DIR/data/.next_payload"
mkdir -p "$PAYLOAD_DIR/data" 2>/dev/null || true
rm -f "$NEXT_PAYLOAD_FILE" 2>/dev/null || true

EXIT_CODE=0
while true; do
    cd "$PAYLOAD_DIR" || { EXIT_CODE=1; break; }
    export CINDER_PET_LOOT="$LOOT"
    python3 "$PAYLOAD_DIR/pet.py" --loot "$LOOT" >/dev/null 2>"$ERRLOG"
    EXIT_CODE=$?

    if [ "$EXIT_CODE" -eq 42 ] && [ -f "$NEXT_PAYLOAD_FILE" ]; then
        NEXT_SCRIPT=$(cat "$NEXT_PAYLOAD_FILE")
        rm -f "$NEXT_PAYLOAD_FILE"
        if [ -f "$NEXT_SCRIPT" ]; then
            sh "$NEXT_SCRIPT"
            PEER_CODE=$?
            if [ "$PEER_CODE" -eq 42 ]; then
                continue
            fi
            EXIT_CODE=0
        fi
    fi
    break
done

cleanup
trap - EXIT INT TERM

case "$EXIT_CODE" in
    0|42) exit 0 ;;
    *)
        DETAIL=$(tail -n 2 "$ERRLOG" 2>/dev/null | tr '\n' ' ')
        log "red" "Cinder Pet stopped ($EXIT_CODE). ${DETAIL:-}"
        if command -v ERROR_DIALOG >/dev/null 2>&1; then
            ERROR_DIALOG "Cinder Pet exited ($EXIT_CODE). ${DETAIL:-See $ERRLOG}"
        fi
        exit "$EXIT_CODE"
        ;;
esac
