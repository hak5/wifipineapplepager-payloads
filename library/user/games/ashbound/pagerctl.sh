#!/bin/sh
# Title: Ashbound: The Hollow Crown
# Description: Original dark fantasy action dungeon crawler with ten neon depths and three heroes.
# Author: sinXne0
# Version: 1.1.0
# Category: Games
set -eu
SCRIPT_DIR="$(CDPATH= cd -- "$(dirname "$0")" && pwd)"
PAYLOAD_DIR="${ASHBOUND_DIR:-$SCRIPT_DIR}"
if [ ! -f "$PAYLOAD_DIR/main.py" ]; then
    for candidate in "$SCRIPT_DIR" \
                     /root/payloads/user/*/ashbound /root/payloads/user/*/Ashbound \
                     /mmc/root/payloads/user/*/ashbound /mmc/root/payloads/user/*/Ashbound \
                     /root/payloads/user/*/games/ashbound /root/payloads/user/*/games/Ashbound \
                     /mmc/root/payloads/user/*/games/ashbound /mmc/root/payloads/user/*/games/Ashbound; do
        if [ -f "$candidate/main.py" ] && [ -f "$candidate/game.py" ]; then
            PAYLOAD_DIR="$candidate"
            break
        fi
    done
fi
if [ ! -f "$PAYLOAD_DIR/main.py" ]; then
    echo "Ashbound files were not found (looked next to pagerctl.sh and in the Pager payload folders)." >&2
    exit 2
fi
cd "$PAYLOAD_DIR"
export PATH="/mmc/usr/sbin:/mmc/usr/bin:/mmc/sbin:/mmc/bin:/usr/sbin:/usr/bin:/sbin:/bin:$PATH"
export PYTHONDONTWRITEBYTECODE=1
if [ ! -d "$PAYLOAD_DIR/assets" ]; then
    echo "Ashbound assets folder is missing from $PAYLOAD_DIR. Re-copy the complete Ashbound folder." >&2
    exit 2
fi
for pylib in /mmc/usr/lib/python3* /mmc/usr/lib/python3*/site-packages \
             /mmc/usr/lib/python3*/lib-dynload /usr/lib/python3* \
             /usr/lib/python3*/lib-dynload; do
    [ -d "$pylib" ] && PYTHONPATH="$pylib:${PYTHONPATH:-}"
done
DEPS="$PAYLOAD_DIR/deps"
if [ -d "$DEPS/ctypes/usr/lib/python3.11" ]; then
    PYTHONPATH="$DEPS/ctypes/usr/lib/python3.11:$DEPS/ctypes/usr/lib/python3.11/lib-dynload:${PYTHONPATH:-}"
fi
if [ -d "$DEPS/libffi/usr/lib" ]; then
    LD_LIBRARY_PATH="$DEPS/libffi/usr/lib:${LD_LIBRARY_PATH:-}"
fi
FOUND="${PAGERCTL_DIR:-}"
if [ -z "$FOUND" ]; then
    for P in "$PAYLOAD_DIR/lib" "$PAYLOAD_DIR" \
             /mmc/root/payloads/user/utilities/PAGERCTL \
             /mmc/root/payloads/utilities/PAGERCTL \
             /root/payloads/user/utilities/PAGERCTL \
             /root/payloads/utilities/PAGERCTL \
             /mmc/root/payloads/user/*/PAGERCTL /root/payloads/user/*/PAGERCTL; do
        if [ -f "$P/pagerctl.py" ] && [ -f "$P/libpagerctl.so" ]; then
            FOUND="$P"
            break
        fi
    done
fi
if [ -z "$FOUND" ]; then
    echo "Ashbound requires the PAGERCTL library (pagerctl.py and libpagerctl.so). Re-copy the complete Ashbound folder. See README." >&2
    exit 2
fi
if ! command -v python3 >/dev/null 2>&1 || ! python3 -c 'import ctypes' >/dev/null 2>&1; then
    echo "Install python3 and python3-ctypes first." >&2
    exit 2
fi
export PYTHONPATH="$FOUND:$PAYLOAD_DIR:$PAYLOAD_DIR/lib:${PYTHONPATH:-}"
export LD_LIBRARY_PATH="/mmc/usr/lib:$PAYLOAD_DIR/lib:$FOUND:${LD_LIBRARY_PATH:-}"
exec python3 "$PAYLOAD_DIR/main.py"
