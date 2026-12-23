#!/bin/bash
# Title: Ashbound: The Hollow Crown
# Description: Original dark fantasy action dungeon crawler with ten neon depths and three heroes.
# Author: sinXne0
# Version: 1.1.0
# Category: Games
# Firmware: WiFi Pineapple Pager 2.0.0+
# Dependencies: python3 + ctypes (offline runtime bundled), pagerctl (bundled)

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd)"
PAYLOAD_DIR=""
for candidate in "${_PAYLOAD_HOME:-}" "${PAYLOAD_HOME:-}" "$SCRIPT_DIR" \
                 /root/payloads/user/*/ashbound /root/payloads/user/*/Ashbound \
                 /mmc/root/payloads/user/*/ashbound /mmc/root/payloads/user/*/Ashbound \
                 /root/payloads/user/*/games/ashbound /root/payloads/user/*/games/Ashbound \
                 /mmc/root/payloads/user/*/games/ashbound /mmc/root/payloads/user/*/games/Ashbound; do
    [ -n "$candidate" ] || continue
    if [ -f "$candidate/main.py" ] && [ -f "$candidate/game.py" ]; then
        PAYLOAD_DIR="$candidate"
        break
    fi
done
if [ -z "$PAYLOAD_DIR" ]; then
    for root in /root/payloads /mmc/root/payloads /root /mmc/root /tmp; do
        [ -d "$root" ] || continue
        FOUND_FILE="$(find -L "$root" -maxdepth 8 -name main.py -print -quit 2>/dev/null)"
        if [ -n "$FOUND_FILE" ]; then
            candidate="$(dirname "$FOUND_FILE")"
            if [ -f "$candidate/game.py" ] && [ -f "$candidate/render.py" ]; then
                PAYLOAD_DIR="$candidate"
                break
            fi
        fi
    done
fi
[ -n "$PAYLOAD_DIR" ] || PAYLOAD_DIR="$SCRIPT_DIR"
LOG_FILE="$PAYLOAD_DIR/ashbound.log"
if ! : >"$LOG_FILE" 2>/dev/null; then LOG_FILE=/tmp/ashbound.log; : >"$LOG_FILE" 2>/dev/null || true; fi

report() {
    if command -v LOG >/dev/null 2>&1; then
        LOG "$@" 2>/dev/null || true
    else
        echo "$*"
    fi
}

fail() {
    printf '%s\n' "ERROR: $*" >>"$LOG_FILE" 2>/dev/null || true
    report "red" "$*"
    if command -v WAIT_FOR_INPUT >/dev/null 2>&1; then
        report "yellow" "Press any button to return to the Pager UI..."
        WAIT_FOR_INPUT >/dev/null 2>&1 || true
    elif command -v ERROR_DIALOG >/dev/null 2>&1; then
        ERROR_DIALOG "$*" >/dev/null 2>&1 || true
    fi
    exit 2
}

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

PAGERCTL_DIR=""
for P in "$PAYLOAD_DIR/lib" "$PAYLOAD_DIR" \
         /mmc/root/payloads/user/utilities/PAGERCTL \
         /mmc/root/payloads/utilities/PAGERCTL \
         /root/payloads/user/utilities/PAGERCTL \
         /root/payloads/utilities/PAGERCTL \
         /mmc/root/payloads/user/*/PAGERCTL /root/payloads/user/*/PAGERCTL; do
    [ -n "$P" ] || continue
    if [ -f "$P/pagerctl.py" ] && [ -f "$P/libpagerctl.so" ]; then
        PAGERCTL_DIR="$P"
        break
    fi
done
if [ -z "$PAGERCTL_DIR" ]; then
    fail "Ashbound is missing its bundled PAGERCTL library (lib/libpagerctl.so). Re-copy the complete Ashbound folder."
fi

for f in main.py game.py render.py backend.py world.py; do
    [ -f "$PAYLOAD_DIR/$f" ] || fail "Ashbound is missing $f in $PAYLOAD_DIR. Re-copy the complete Ashbound folder."
done
if [ ! -d "$PAYLOAD_DIR/assets" ]; then
    fail "Ashbound assets folder is missing from $PAYLOAD_DIR. Re-copy the complete Ashbound folder."
fi

export PYTHONPATH="$PAGERCTL_DIR:$PAYLOAD_DIR:$PAYLOAD_DIR/lib:${PYTHONPATH:-}"
export LD_LIBRARY_PATH="/mmc/usr/lib:$PAYLOAD_DIR/lib:$PAGERCTL_DIR:${LD_LIBRARY_PATH:-}"
printf 'Ashbound launch: dir=%s pagerctl=%s python=%s\n' "$PAYLOAD_DIR" "$PAGERCTL_DIR" "$(python3 --version 2>&1 || true)" >>"$LOG_FILE" 2>/dev/null || true

if ! command -v python3 >/dev/null 2>&1; then
    fail "Ashbound requires python3. Install python3 to MMC first."
fi
if ! python3 -c 'import ctypes' >/dev/null 2>&1; then
    INSTALL_LOG=/tmp/ashbound-install.log
    : >"$INSTALL_LOG" 2>/dev/null || true
    report "yellow" "python3-ctypes missing; trying package install..."
    if [ -f "$PAYLOAD_DIR/install_pkg.py" ]; then
        opkg update >>"$INSTALL_LOG" 2>&1 || true
        python3 "$PAYLOAD_DIR/install_pkg.py" python3-ctypes >>"$INSTALL_LOG" 2>&1 || \
            python3 "$PAYLOAD_DIR/install_pkg.py" --dest /mmc python3-ctypes >>"$INSTALL_LOG" 2>&1 || \
            opkg install -d mmc python3-ctypes >>"$INSTALL_LOG" 2>&1 || true
    fi
    if ! python3 -c 'import ctypes' >/dev/null 2>&1; then
        fail "Ashbound requires python3-ctypes. Install it to MMC first; see README."
    fi
fi
if ! ( cd "$PAYLOAD_DIR" && python3 -c 'import pagerctl' >/dev/null 2>&1 ); then
    LOAD_ERR="$(cd "$PAYLOAD_DIR" && python3 -c 'import pagerctl' 2>&1 >/dev/null)"
    fail "PAGERCTL failed to load from $PAGERCTL_DIR: $LOAD_ERR"
fi

# Follow the upstream PAGERCTL demo's documented display-ownership lifecycle.
TAKEOVER=""
PAGER_WAS_RUNNING=0
CLEANED=0
cleanup() {
    [ "$CLEANED" = "1" ] && return
    CLEANED=1
    if [ "$TAKEOVER" = "ui" ]; then
        UI_RELEASE >/dev/null 2>&1 || true
    fi
    if [ "$PAGER_WAS_RUNNING" = "1" ] || ! pgrep -x pineapple >/dev/null 2>&1; then
        /etc/init.d/pineapplepager start >/dev/null 2>&1 || true
    fi
}
trap cleanup EXIT
trap 'exit 130' INT TERM HUP
report "Launching Ashbound..."
if [ -x /etc/init.d/pineapplepager ] && \
   /etc/init.d/pineapplepager status >/dev/null 2>&1; then
    PAGER_WAS_RUNNING=1
fi
if command -v UI_TAKEOVER >/dev/null 2>&1; then
    UI_TAKEOVER >/dev/null 2>&1 && TAKEOVER=ui
fi
/etc/init.d/pineapplepager stop >/dev/null 2>&1 || true
sleep 0.3

ASHBOUND_DIR="$PAYLOAD_DIR" PAGERCTL_DIR="$PAGERCTL_DIR" \
    sh "$PAYLOAD_DIR/pagerctl.sh" >>"$LOG_FILE" 2>&1
RC=$?
if [ "$RC" -ne 0 ]; then
    report "red" "Ashbound exited ($RC). Log: $LOG_FILE"
    tail -n 10 "$LOG_FILE" 2>/dev/null | while IFS= read -r line; do
        [ -n "$line" ] && report "red" "  $line"
    done
    if command -v WAIT_FOR_INPUT >/dev/null 2>&1; then
        report "yellow" "Press any button to return to the Pager UI..."
        WAIT_FOR_INPUT >/dev/null 2>&1 || true
    elif command -v ERROR_DIALOG >/dev/null 2>&1; then
        DETAIL="$(tail -n 4 "$LOG_FILE" 2>/dev/null | tr '\n' ' ')"
        ERROR_DIALOG "Ashbound exited ($RC). ${DETAIL:-See $LOG_FILE}" >/dev/null 2>&1 || true
    fi
fi
exit "$RC"
