#!/bin/bash
# Title: ISS Overhead
# Author: Dolev Taler
# Description: Pages you a few minutes before the International Space Station flies over, and tells you where to look. Orbits are computed on the Pager itself, so it keeps working offline.
# Version: 1.0
# Category: general
#
# Requirements: none beyond the stock firmware (bash, awk, curl, date).
# Needs: a correct clock (NTP or GPS), your position, and orbit data ("TLE") that is
# downloaded once when the Pager is online and then cached. See README.md.

# ---- Options -------------------------------------------------------------------
LATITUDE=""            # decimal degrees, north positive (e.g. 40.7128). Empty: saved value, GPS, or ask
LONGITUDE=""           # decimal degrees, east positive (e.g. -74.0060)
ALTITUDE_M=0           # metres above sea level; makes very little difference
MIN_ELEVATION=10       # ignore passes that stay lower than this many degrees above the horizon
VISIBLE_ONLY=0         # 1 = only alert for passes you can see (your sky is dark, the station is sunlit)
LEAD_MINUTES=5         # alert this many minutes before the station rises
LOOKAHEAD_HOURS=48     # how far ahead the pass list goes
CATALOG_NUMBER=25544   # NORAD number. 25544 is the ISS; any low-earth-orbit satellite works
TLE_URL="https://celestrak.org/NORAD/elements/gp.php?CATNR=${CATALOG_NUMBER}&FORMAT=TLE"
TLE_MAX_AGE_DAYS=3     # refresh the orbit data when it is older than this and the Pager is online
TLE_STALE_DAYS=14      # warn when predictions rest on orbit data older than this
ALERT_TUNE="ISS:d=8,o=5,b=140:c,e,g,c6,p,g,c6,2e6"
TIME_OFFSET=0          # seconds added to the clock. Demo and testing only; leave at 0
# ---------------------------------------------------------------------------------

NAME=iss_overhead
HOME_DIR="${_PAYLOAD_HOME:-$(cd "$(dirname "$0")" && pwd)}"; HOME_DIR=${HOME_DIR%/}
SELF="$HOME_DIR/payload.sh"
ENGINE="$HOME_DIR/iss.awk"
LOOT=/root/loot/$NAME
TLE_FILE=$LOOT/iss.tle
PASS_FILE=$LOOT/passes.txt
PIDFILE=/tmp/$NAME.pid

mkdir -p "$LOOT"

now() { echo $(( $(date +%s) + TIME_OFFSET )); }
engine() { awk -f "$ENGINE" "$@"; }
clock_time() { date -d "@$1" '+%a %H:%M'; }
clock_secs() { date -d "@$1" '+%H:%M:%S'; }

compass() {
	local names=(N NNE NE ENE E ESE SE SSE S SSW SW WSW W WNW NW NNW)
	echo "${names[$(( ( (${1%.*} * 10 + 112) / 225 ) % 16 ))]}"
}

is_number() { [[ "$1" =~ ^-?[0-9]+(\.[0-9]+)?$ ]]; }
in_range() { awk -v v="$1" -v lo="$2" -v hi="$3" 'BEGIN { exit !(v >= lo && v <= hi) }'; }

# ---- position -------------------------------------------------------------------

ask_coordinate() { # ask_coordinate "Latitude" 90  -> prints the value, non-zero when cancelled
	local what=$1 limit=$2 v
	while true; do
		v=$(TEXT_PICKER "$what, decimal degrees" "0.0") || return 1
		if is_number "$v" && in_range "$v" "-$limit" "$limit"; then
			echo "$v"
			return 0
		fi
		PROMPT "$what must be a number between -$limit and $limit"
	done
}

set_location() {
	local lat lon
	lat=$(ask_coordinate "Latitude" 90) || return 1
	lon=$(ask_coordinate "Longitude" 180) || return 1
	LATITUDE=$lat
	LONGITUDE=$lon
	PAYLOAD_SET_CONFIG $NAME latitude "$lat" >/dev/null
	PAYLOAD_SET_CONFIG $NAME longitude "$lon" >/dev/null
	LOG green "Position saved: $lat, $lon"
}

load_location() {
	local gps glat glon
	if is_number "$LATITUDE" && is_number "$LONGITUDE"; then return 0; fi
	LATITUDE=$(PAYLOAD_GET_CONFIG $NAME latitude 2>/dev/null)
	LONGITUDE=$(PAYLOAD_GET_CONFIG $NAME longitude 2>/dev/null)
	if is_number "$LATITUDE" && is_number "$LONGITUDE"; then return 0; fi
	gps=$(GPS_GET 2>/dev/null)
	read -r glat glon _ <<< "$gps"
	if is_number "$glat" && is_number "$glon" && ! { in_range "$glat" -0.0001 0.0001 && in_range "$glon" -0.0001 0.0001; }; then
		LATITUDE=$glat
		LONGITUDE=$glon
		LOG "Using GPS position: $glat, $glon"
		return 0
	fi
	[ "$1" = "quiet" ] && return 1
	PROMPT "ISS Overhead needs your position once. Enter latitude, then longitude."
	set_location
}

# ---- orbit data -----------------------------------------------------------------

tle_epoch() { engine -v mode=check "$TLE_FILE" 2>/dev/null | awk '$1 == "OK" { print $2 }'; }

tle_age_days() {
	local e
	e=$(tle_epoch)
	[ -n "$e" ] || { echo 9999; return; }
	echo $(( ( $(now) - e ) / 86400 ))
}

# download and validate; the cached copy is only replaced by a set that checks out
update_tle() {
	local tmp=$LOOT/iss.tle.new res
	if ! curl -fsS -m 20 "$TLE_URL" -o "$tmp" 2>/dev/null; then
		rm -f "$tmp"
		return 1
	fi
	res=$(engine -v mode=check "$tmp" 2>/dev/null)
	if [ "${res%% *}" != "OK" ] || [ "$(echo "$res" | awk '{ print $3 }')" != "$CATALOG_NUMBER" ]; then
		rm -f "$tmp"
		return 2
	fi
	mv "$tmp" "$TLE_FILE"
	return 0
}

ensure_tle() {
	local age
	if [ ! -s "$TLE_FILE" ] || [ "$(tle_age_days)" -gt "$TLE_MAX_AGE_DAYS" ]; then
		update_tle
		case $? in
			0) [ "$1" = "quiet" ] || LOG green "Orbit data updated" ;;
			2) [ "$1" = "quiet" ] || LOG red "Downloaded orbit data failed validation; keeping the old copy" ;;
		esac
	fi
	if [ ! -s "$TLE_FILE" ] || [ -z "$(tle_epoch)" ]; then
		[ "$1" = "quiet" ] || PROMPT "No orbit data. Connect the Pager to the internet once, or copy a two-line element set to $TLE_FILE"
		return 1
	fi
	age=$(tle_age_days)
	if [ "$age" -gt "$TLE_STALE_DAYS" ] && [ "$1" != "quiet" ]; then
		LOG yellow "Orbit data is $age days old. Predictions drift; go online to refresh."
	fi
	return 0
}

# ---- passes ---------------------------------------------------------------------

compute_passes() {
	engine -v mode=passes -v lat="$LATITUDE" -v lon="$LONGITUDE" -v alt_m="$ALTITUDE_M" \
		-v t0="$(now)" -v hours="$LOOKAHEAD_HOURS" -v minel="$MIN_ELEVATION" "$TLE_FILE" > "$PASS_FILE.new" 2>/dev/null
	if grep -q '^ERR' "$PASS_FILE.new"; then
		rm -f "$PASS_FILE.new"
		return 1
	fi
	grep '^PASS' "$PASS_FILE.new" > "$PASS_FILE"
	rm -f "$PASS_FILE.new"
	return 0
}

pass_label() { # PASS aos tmax los maxel az_aos az_max az_los visible
	# at most 23 characters, which is what a list row on the Pager shows: "Thu 19:42*67deg WNW-ESE"
	local star=" "
	[ "$9" = "1" ] && star="*"
	echo "$(clock_time "$2")$star${5%.*}deg $(compass "$6")-$(compass "$8")"
}

pass_detail() {
	local see
	if [ "$9" = "1" ]; then
		see="Yes. Look for a bright, steady light"
	else
		see="No (daylight, or the station is in the earth's shadow)"
	fi
	printf 'Rises   %s  %s\nHighest %s  %sdeg %s\nSets    %s  %s\nLasts %d min %d s\nVisible: %s' \
		"$(clock_secs "$2")" "$(compass "$6")" "$(clock_secs "$3")" "${5%.*}" "$(compass "$7")" \
		"$(clock_secs "$4")" "$(compass "$8")" $(( ($4 - $2) / 60 )) $(( ($4 - $2) % 60 )) "$see"
}

# ERROR_DIALOG and ALERT do not wait for a button, and a menu drawn afterwards covers them. So a
# message that is followed by more screens is a PROMPT; ERROR_DIALOG is kept for errors that end
# the payload.
# Stopping. The Pager stops a payload by sending INT to its process group and killing it about a
# second later. bash runs a trap only when the command in the foreground has ended, and "timeout"
# puts its command in a group of its own that the INT never reaches. So anything slow runs in the
# background and is waited for (a trap interrupts "wait" at once), and the trap ends what is
# still running and closes an open spinner, which would otherwise stay on the screen.
SPIN=""
spin() { SPIN=$(START_SPINNER "$1"); }
unspin() { [ -n "$SPIN" ] && STOP_SPINNER "$SPIN" > /dev/null 2>&1; SPIN=""; }
trap 'unspin; exit 0' INT TERM      # the alert watcher (watch, below) sets its own

show_passes() {
	local labels=() lines=() line choice i
	spin "Computing passes"
	compute_passes
	local rc=$?
	unspin
	if [ $rc -ne 0 ]; then
		PROMPT "Could not compute passes. The orbit data is too old; go online and update it."
		return
	fi
	while read -r line; do
		lines+=("$line")
		# shellcheck disable=SC2086
		labels+=("$(pass_label $line)")
		[ ${#lines[@]} -ge 12 ] && break
	done < "$PASS_FILE"
	if [ ${#lines[@]} -eq 0 ]; then
		PROMPT "No passes above ${MIN_ELEVATION} degrees in the next ${LOOKAHEAD_HOURS} hours."
		return
	fi
	while true; do
		choice=$(LIST_PICKER "Passes (* = visible)" "${labels[@]}" "<- Back" "${labels[0]}") || return
		[ "$choice" = "<- Back" ] && return
		for i in "${!labels[@]}"; do
			if [ "${labels[$i]}" = "$choice" ]; then
				# shellcheck disable=SC2086
				PROMPT "$(pass_detail ${lines[$i]})"
			fi
		done
	done
}

where_now() {
	local r el az rng slat slon h lit sunalt ns ew
	r=$(engine -v mode=now -v lat="$LATITUDE" -v lon="$LONGITUDE" -v alt_m="$ALTITUDE_M" -v t0="$(now)" "$TLE_FILE" 2>/dev/null)
	read -r tag el az rng slat slon h lit sunalt <<< "$r"
	if [ "$tag" != "NOW" ]; then
		PROMPT "Could not compute the position. Update the orbit data."
		return
	fi
	ns=N; [ "${slat:0:1}" = "-" ] && ns=S
	ew=E; [ "${slon:0:1}" = "-" ] && ew=W
	if in_range "$el" 0 90; then
		PROMPT "$(printf 'The station is ABOVE your horizon\n%sdeg up, bearing %s\n%s km away\nOver %s%s %s%s, %s km high' "${el%.*}" "$(compass "$az")" "$rng" "${slat#-}" "$ns" "${slon#-}" "$ew" "$h")"
	else
		PROMPT "$(printf 'The station is below your horizon\n%s km away\nOver %s%s %s%s, %s km high\n%s' "$rng" "${slat#-}" "$ns" "${slon#-}" "$ew" "$h" "$([ "$lit" = "1" ] && echo 'In sunlight' || echo "In the earth's shadow")")"
	fi
}

# ---- background watcher ---------------------------------------------------------

armed() { [ -s "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; }

# Sleeps run in the background and are waited for, so a disarm (SIGTERM) takes effect at once
# instead of after the current sleep.
nap() { sleep "$1" & NAP_PID=$!; wait "$NAP_PID"; }

sleep_until() { # wake up at least once a minute so a clock change cannot strand us
	local target=$1 left
	while true; do
		left=$(( target - $(now) ))
		[ "$left" -le 0 ] && return
		[ "$left" -gt 60 ] && left=60
		nap "$left"
	done
}

watch() {
	local line tag aos tmax los maxel az1 az2 az3 vis picked t
	echo $$ > "$PIDFILE"
	trap 'kill "$NAP_PID" 2>/dev/null; rm -f "$PIDFILE"; exit 0' TERM INT
	while true; do
		load_location quiet || { nap 600; continue; }
		ensure_tle quiet || { nap 3600; continue; }
		compute_passes || { nap 3600; continue; }
		t=$(now)
		picked=""
		while read -r tag aos tmax los maxel az1 az2 az3 vis; do
			[ "$VISIBLE_ONLY" = "1" ] && [ "$vis" != "1" ] && continue
			[ "$los" -le "$t" ] && continue
			picked=1
			break
		done < "$PASS_FILE"
		if [ -z "$picked" ]; then
			nap 3600
			continue
		fi
		if [ "$aos" -gt "$t" ]; then
			sleep_until $(( aos - LEAD_MINUTES * 60 ))
			RINGTONE --vibrate "$ALERT_TUNE" 2>/dev/null || RINGTONE "$ALERT_TUNE" 2>/dev/null
			ALERT "$(printf 'ISS rises %s in the %s\nHighest %sdeg %s, sets %s%s' "$(clock_secs "$aos")" "$(compass "$az1")" "${maxel%.*}" "$(compass "$az2")" "$(compass "$az3")" "$([ "$vis" = "1" ] && echo '. Visible!')")"
			sleep_until "$aos"
		fi
		VIBRATE "alert" 2>/dev/null
		ALERT "$(printf 'ISS is up: look %s\nHighest at %s, %sdeg %s' "$(compass "$az1")" "$(clock_secs "$tmax")" "${maxel%.*}" "$(compass "$az2")")"
		sleep_until $(( los + 30 ))
	done
}

arm() {
	armed && return 0
	setsid bash "$SELF" --watch > /dev/null 2>&1 < /dev/null &
	local i
	for i in 1 2 3 4 5 6 7 8 9 10; do
		armed && break
		sleep 0.3
	done
	if armed; then
		LOG green "Alerts armed: $LEAD_MINUTES min before each $([ "$VISIBLE_ONLY" = "1" ] && echo 'visible ')pass"
		PROMPT "Alerts armed. You can leave this payload; the Pager will page you ${LEAD_MINUTES} min before the station rises."
	else
		PROMPT "Could not start the background watcher"
	fi
}

disarm() {
	local pid i
	if armed; then
		pid=$(cat "$PIDFILE")
		kill "$pid" 2>/dev/null
		for i in 1 2 3 4 5 6 7 8 9 10; do
			kill -0 "$pid" 2>/dev/null || break
			sleep 0.2
		done
		rm -f "$PIDFILE"
	fi
	LOG "Alerts disarmed"
}

# ---- main -----------------------------------------------------------------------

if [ "$1" = "--watch" ]; then
	watch
	exit 0
fi

if [ ! -f "$ENGINE" ]; then
	ERROR_DIALOG "iss.awk is missing. It must sit next to payload.sh."
	exit 1
fi

if [ "$(date -d "@$(now)" +%Y)" -lt 2025 ]; then
	ERROR_DIALOG "The clock is not set. Connect to WiFi (NTP) or get a GPS fix, then run again."
	exit 1
fi

LOG "ISS Overhead"
ensure_tle || exit 1
load_location || { LOG red "No position set"; exit 1; }
LOG "Position $LATITUDE, $LONGITUDE. Orbit data $(tle_age_days) days old."

while true; do
	if armed; then toggle="Disarm alerts"; else toggle="Arm alerts"; fi
	choice=$(LIST_PICKER "ISS Overhead" "Next passes" "Where is it now?" "$toggle" "Set position" "Update orbit data" "Exit" "Next passes") || break
	case "$choice" in
		"Next passes") show_passes ;;
		"Where is it now?") where_now ;;
		"Arm alerts") arm ;;
		"Disarm alerts") disarm ;;
		"Set position") set_location ;;
		"Update orbit data")
			update_tle
			case $? in
				0) PROMPT "Orbit data updated. It is now $(tle_age_days) days old." ;;
				1) PROMPT "Download failed. Is the Pager online?" ;;
				2) PROMPT "The download was not a valid element set for satellite $CATALOG_NUMBER." ;;
			esac
			;;
		"Exit") break ;;
	esac
done
exit 0
