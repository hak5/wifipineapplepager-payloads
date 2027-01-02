#!/bin/bash
# Title: CYT Pager
# Author: Matej Fabijanic
# Description: Chasing Your Tail: passively warns when the same Wi-Fi/Bluetooth device keeps reappearing around you
# Version: 0.5.0
# Category: reconnaissance

DIR="$(cd "$(dirname "$0")" && pwd)"
export PATH="/usr/sbin:/usr/bin:/sbin:/bin:/mmc/usr/sbin:/mmc/usr/bin:$PATH"
export PYTHONDONTWRITEBYTECODE=1
BASE_PYTHONPATH="${PYTHONPATH:-}"
INSTALL_LOG=/tmp/cyt-install.log

find_python() {
  local candidate version
  for candidate in /usr/bin/python3 /mmc/usr/bin/python3; do
    [ -x "$candidate" ] || continue
    if [ "$candidate" = /mmc/usr/bin/python3 ]; then
      export LD_LIBRARY_PATH="/mmc/usr/lib:/mmc/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
    fi
    version=$("$candidate" -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>/dev/null) || continue
    PYTHON="$candidate"
    export PYTHONPATH="$DIR:/mmc/usr/lib/python$version:/mmc/usr/lib/python$version/lib-dynload${BASE_PYTHONPATH:+:$BASE_PYTHONPATH}"
    return 0
  done
  return 1
}

cyt() { "$PYTHON" -m cyt ${CYT_CONFIG:+-c "$CYT_CONFIG"} "$@" 2>&1; }

confirm() {
  local answer
  answer=$(CONFIRMATION_DIALOG "$1") || return 1
  [ "$answer" = "$DUCKYSCRIPT_USER_CONFIRMED" ]
}

ready() { find_python && [ "$(cyt self-check | tail -n 1)" = OK ]; }

if [ "${1:-}" = cli ] && ! find_python; then
  echo "Python 3 is not installed."
  exit 1
fi

if [ "${1:-}" != cli ] && find_python && ! ready; then
  # Python is there but CYT cannot start, e.g. a typo in config.json: say so
  # instead of offering to install. Only missing modules need an install.
  problem=$(cyt self-check | tail -n 1)
  case "$problem" in
    *"No module named"*) ;;
    *) ERROR_DIALOG "CYT cannot start: $problem"; exit 1 ;;
  esac
fi

if [ "${1:-}" != cli ] && ! ready; then
  confirm "CYT needs Python 3. Install it to the MMC? Internet access is required." || exit 0
  LOG "Installing Python..."
  if ! { opkg update && opkg install -d mmc python3; } >"$INSTALL_LOG" 2>&1; then
    ERROR_DIALOG "Installation failed. See $INSTALL_LOG"
    exit 1
  fi
  if ! ready; then
    ERROR_DIALOG "CYT cannot start: $(cyt self-check | tail -n 1)"
    exit 1
  fi
fi

# From an SSH shell: payload.sh cli status
if [ "${1:-}" = cli ]; then
  shift
  cyt "$@"
  exit
fi

review() {
  local out devices picked mac action
  if ! out=$(cyt review); then
    ERROR_DIALOG "$out"
    return
  fi
  mapfile -t devices <<<"$out"
  if [ -z "$out" ]; then
    PROMPT "No alerts to review."
    return
  fi
  picked=$(LIST_PICKER "Seen again" "${devices[@]}" "Back" "${devices[0]}") || return
  [ "$picked" = "Back" ] && return
  mac=${picked%% *}
  action=$(LIST_PICKER "$mac" "Mark as known" "Dismiss for 6 hours" "Back" "Back") || return
  case "$action" in
    "Mark as known") PROMPT "$(cyt known add "$mac" "reviewed on the Pager")" ;;
    "Dismiss for 6 hours") PROMPT "$(cyt dismiss "$mac")" ;;
  esac
}

while true; do
  action=$(LIST_PICKER "CYT Pager" \
    "Status" "Review alerts" "Start detection" "Stop detection" \
    "Stop laptop API" "Export" \
    "Add known device" "Learn surroundings" "Exit" "Status") || exit 0
  case "$action" in
    "Status") PROMPT "$(cyt status)" ;;
    "Review alerts") review ;;
    "Start detection")
      if out=$(cyt run --daemon); then
        cyt api --auto >/dev/null 2>&1
        PROMPT "Detection is running in the background. You can exit the payload."
      else
        ERROR_DIALOG "$out"
      fi ;;
    "Stop detection") PROMPT "$(cyt stop run)" ;;
    "Stop laptop API") PROMPT "$(cyt stop api)" ;;
    "Export") PROMPT "$(cyt export --hours 168)" ;;
    "Add known device")
      mac=$(MAC_PICKER "Device MAC?" "00:00:00:00:00:00") || continue
      PROMPT "$(cyt known add "$mac" "added on the Pager")" ;;
    "Learn surroundings")
      if confirm "All devices from the last 15 min become known and no longer raise alerts. Only do this at home. Continue?"; then
        PROMPT "$(cyt known learn)"
      fi ;;
    "Exit") exit 0 ;;
  esac
done
