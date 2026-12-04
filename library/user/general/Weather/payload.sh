#!/bin/bash

# Title: Weather
# Author: spywill
# Description: Checks internet, locates you via GPS (falls back to IP), lets you confirm or change the city,
#              then shows current conditions plus a detailed 3-day forecast using Open-Meteo.
# Version: 2.0

set -uo pipefail

# Config
# auto | metric | imperial  (auto = imperial in the US, metric elsewhere)
UNITS="auto"
GPS_TIMEOUT=8
FORECAST_DAYS=3
CURL_OPTS=(-fsS --max-time 10 --retry 2 --retry-delay 1)

# Helpers
fetch() { curl "${CURL_OPTS[@]}" "$@"; }
die() { LOG red "$1"; exit 0; }
is_num() { [[ "${1:-}" =~ ^-?[0-9]+([.][0-9]+)?$ ]]; }

# Trim leading/trailing whitespace
trim() {
	local s="$1"
	s="${s#"${s%%[![:space:]]*}"}"
	s="${s%"${s##*[![:space:]]}"}"
	printf '%s' "$s"
}

# gt A B -> true if A > B (both numeric)
gt() { is_num "${1:-}" && is_num "${2:-}" && awk -v a="$1" -v b="$2" 'BEGIN{exit !(a>b)}'; }

# fmt VALUE DECIMALS (non-numbers pass through unchanged)
fmt() {
	if is_num "${1:-}"; then
		awk -v v="$1" -v d="$2" 'BEGIN{printf "%." d "f", v}'
	else
		printf '%s' "${1:-N/A}"
	fi
}

# Weekday name from YYYY-MM-DD without relying on date -d
weekday() {
	local y m d
	local t=(0 3 2 5 0 3 5 1 4 6 2 4)
	local names=(Sun Mon Tue Wed Thu Fri Sat)
	IFS=- read -r y m d <<<"${1:-}"
	[[ "${y}${m}${d}" =~ ^[0-9]+$ ]] || return 0
	y=$((10#$y)); m=$((10#$m)); d=$((10#$d))
	(( m >= 1 && m <= 12 )) || return 0
	(( m < 3 )) && y=$((y - 1))
	echo "${names[$(( (y + y/4 - y/100 + y/400 + ${t[m-1]} + d) % 7 ))]}"
}

weather_desc() {
	case "$1" in
		0) echo "Clear sky" ;;
		1) echo "Mainly clear" ;;
		2) echo "Partly cloudy" ;;
		3) echo "Overcast" ;;
		45|48) echo "Fog" ;;
		51|53|55) echo "Drizzle" ;;
		56|57) echo "Freezing drizzle" ;;
		61) echo "Light rain" ;;
		63) echo "Rain" ;;
		65) echo "Heavy rain" ;;
		66|67) echo "Freezing rain" ;;
		71) echo "Light snow" ;;
		73) echo "Snow" ;;
		75) echo "Heavy snow" ;;
		77) echo "Snow grains" ;;
		80|81|82) echo "Rain showers" ;;
		85|86) echo "Snow showers" ;;
		95) echo "Thunderstorm" ;;
		96|99) echo "Thunderstorm (hail)" ;;
		*) echo "Unknown" ;;
	esac
}

# degrees -> compass
wind_dir() {
	is_num "$1" || { echo "N/A"; return; }
	local dirs=(N NNE NE ENE E ESE SE SSE S SSW SW WSW W WNW NW NNW)
	echo "${dirs[$(awk -v d="$1" 'BEGIN{printf "%d", ((d+11.25)%360)/22.5}')]}"
}

uv_label() {
	is_num "$1" || { echo ""; return; }
	if gt "$1" 10.99; then echo "Extreme"
	elif gt "$1" 7.99; then echo "Very high"
	elif gt "$1" 5.99; then echo "High"
	elif gt "$1" 2.99; then echo "Moderate"
	else echo "Low"; fi
}

secs_to_hm() {
	local s="${1%.*}"
	is_num "$s" || { echo "N/A"; return; }
	echo "$((s / 3600))h $(((s % 3600) / 60))m"
}

# Location sources try_gps: sets LAT/LON only when a valid fix is found.
try_gps() {
	local out="" nums lat lon
	# Pager's GPS command, if present
	if command -v GPS_GET >/dev/null 2>&1; then
		out=$(timeout "$GPS_TIMEOUT" GPS_GET 2>/dev/null) || out=""
	fi
	# Fallback: gpsd
	if [[ -z "$out" ]] && command -v gpspipe >/dev/null 2>&1; then
		out=$(timeout "$GPS_TIMEOUT" gpspipe -w -n 25 2>/dev/null \
			| jq -r 'select(.class=="TPV" and ((.mode // 0) >= 2)) | "\(.lat) \(.lon)"' 2>/dev/null \
			| head -1) || out=""
	fi
	[[ -z "$out" ]] && return 1

	nums=$(grep -Eo -- '-?[0-9]+\.[0-9]+' <<<"$out" | head -2)
	lat=$(sed -n 1p <<<"$nums")
	lon=$(sed -n 2p <<<"$nums")
	is_num "$lat" && is_num "$lon" || return 1
	# Reject the "no fix" 0,0 position
	if ! gt "$(awk -v a="$lat" 'BEGIN{print (a<0)?-a:a}')" 0.0001 \
	   && ! gt "$(awk -v a="$lon" 'BEGIN{print (a<0)?-a:a}')" 0.0001; then
		return 1
	fi
	LAT="$lat"; LON="$lon"
	return 0
}

# fills CITY/REGION/COUNTRY from LAT/LON
reverse_geocode() {
	local r
	CITY=""; REGION=""; COUNTRY=""

	# BigDataCloud
	r=$(fetch "https://api.bigdatacloud.net/data/reverse-geocode-client?latitude=${LAT}&longitude=${LON}&localityLanguage=en" 2>/dev/null) || r=""
	if [[ -n "$r" ]]; then
		CITY=$(jq -r '.city // empty' <<<"$r" 2>/dev/null)
		[[ -z "$CITY" ]] && CITY=$(jq -r '.locality // empty' <<<"$r" 2>/dev/null)
		REGION=$(jq -r '.principalSubdivision // empty' <<<"$r" 2>/dev/null)
		COUNTRY=$(jq -r '.countryName // empty' <<<"$r" 2>/dev/null)
	fi

	# OpenStreetMap Nominatim for anything still missing
	if [[ -z "$CITY" || -z "$REGION" || -z "$COUNTRY" ]]; then
		r=$(fetch -A "WiFiPager-Weather/2.1" \
			"https://nominatim.openstreetmap.org/reverse?format=jsonv2&zoom=12&addressdetails=1&accept-language=en&lat=${LAT}&lon=${LON}" 2>/dev/null) || r=""
		if [[ -n "$r" ]]; then
			[[ -z "$CITY" ]] && CITY=$(jq -r '(.address // {}) | (.city // .town // .village // .hamlet // .municipality // .suburb // .county // empty)' <<<"$r" 2>/dev/null)
			[[ -z "$REGION" ]] && REGION=$(jq -r '(.address // {}) | (.state // .province // empty)' <<<"$r" 2>/dev/null)
			[[ -z "$COUNTRY" ]] && COUNTRY=$(jq -r '(.address // {}) | (.country // empty)' <<<"$r" 2>/dev/null)
		fi
	fi
	[[ -n "$CITY" ]]
}

# try_ip: sets CITY/REGION/COUNTRY/LAT/LON only on success.
try_ip() {
	local r c rg co la lo
	r=$(fetch "http://ip-api.com/json?fields=status,city,regionName,country,lat,lon" 2>/dev/null) || r=""
	if [[ "$(jq -r '.status // empty' <<<"$r" 2>/dev/null)" == "success" ]]; then
		c=$(jq -r '.city // empty' <<<"$r");       rg=$(jq -r '.regionName // empty' <<<"$r")
		co=$(jq -r '.country // empty' <<<"$r");   la=$(jq -r '.lat // empty' <<<"$r")
		lo=$(jq -r '.lon // empty' <<<"$r")
		if is_num "$la" && is_num "$lo"; then
			CITY="$c"; REGION="$rg"; COUNTRY="$co"; LAT="$la"; LON="$lo"
			return 0
		fi
	fi

	r=$(fetch "https://ipapi.co/json/" 2>/dev/null) || return 1
	c=$(jq -r '.city // empty' <<<"$r");           rg=$(jq -r '.region // empty' <<<"$r")
	co=$(jq -r '.country_name // empty' <<<"$r");  la=$(jq -r '.latitude // empty' <<<"$r")
	lo=$(jq -r '.longitude // empty' <<<"$r")
	if [[ -n "$c" ]] && is_num "$la" && is_num "$lo"; then
		CITY="$c"; REGION="$rg"; COUNTRY="$co"; LAT="$la"; LON="$lo"
		return 0
	fi
	return 1
}

# geocode_city "City[, Region or Country]"
geocode_city() {
	local name="${1%%,*}" hint="" resp g
	[[ "$1" == *,* ]] && hint="${1#*,}"
	hint=$(trim "$(tr '[:upper:]' '[:lower:]' <<<"$hint")")
	name=$(trim "$name")
	[[ -z "$name" ]] && return 1

	resp=$(fetch -G "https://geocoding-api.open-meteo.com/v1/search" \
		--data-urlencode "name=${name}" --data-urlencode "count=10") || return 2
	g=$(jq -c --arg h "$hint" '
		(.results // []) as $r
		| (($r | map(select(
			((.admin1 // "") | ascii_downcase | contains($h))
			or ((.country // "") | ascii_downcase | contains($h))
		  )) | .[0]) // $r[0]) // empty' <<<"$resp" 2>/dev/null)
	[[ -z "$g" ]] && return 1

	LAT=$(jq -r '.latitude' <<<"$g"); LON=$(jq -r '.longitude' <<<"$g")
	CITY=$(jq -r '.name' <<<"$g")
	REGION=$(jq -r '.admin1 // "Unknown"' <<<"$g")
	COUNTRY=$(jq -r '.country // "Unknown"' <<<"$g")
	return 0
}

# Start
for dep in curl jq awk; do
	command -v "$dep" >/dev/null 2>&1 || die "Missing dependency: $dep"
done

# Test the service we actually need
if ! curl -s --max-time 5 -o /dev/null https://api.open-meteo.com/; then
	die "Internet connection required"
fi
LOG green "Online"

LAT=""; LON=""; CITY=""; REGION=""; COUNTRY=""; SOURCE=""

LOG "Checking GPS..."
if try_gps; then
	SOURCE="GPS"
	if reverse_geocode; then
		LOG green "GPS fix: ${CITY}, ${REGION}"
	else
		# No place name found: keep GPS coords, borrow region/country from IP only
		g_lat="$LAT"; g_lon="$LON"
		if [[ -z "$REGION" && -z "$COUNTRY" ]]; then try_ip || true; fi
		LAT="$g_lat"; LON="$g_lon"
		CITY="GPS location"
		LOG yellow "GPS fix, no place name found"
	fi
elif try_ip; then
	SOURCE="IP"
	LOG yellow "No GPS fix - using IP location"
else
	SOURCE="manual"
	LOG yellow "Could not auto-detect location"
fi

DEFAULT_CITY=$(trim "$CITY")
DEFAULT_LAT="$LAT"; DEFAULT_LON="$LON"
DEFAULT_REGION="$REGION"; DEFAULT_COUNTRY="$COUNTRY"

CHOSEN=$(TEXT_PICKER "Enter city" "$DEFAULT_CITY") || CHOSEN="$DEFAULT_CITY"
CHOSEN=$(trim "$CHOSEN")
[[ -z "$CHOSEN" ]] && die "No city entered"

if [[ "$CHOSEN" == "$DEFAULT_CITY" && -n "$DEFAULT_LAT" ]]; then
	# User accepted the detected location: keep exact coordinates
	CITY="$DEFAULT_CITY"; LAT="$DEFAULT_LAT"; LON="$DEFAULT_LON"
	REGION="${DEFAULT_REGION:-Unknown}"; COUNTRY="${DEFAULT_COUNTRY:-Unknown}"
else
	SOURCE="search"
	geocode_city "$CHOSEN"
	case $? in
		0) ;;
		2) die "Lookup failed - check connection" ;;
		*) die "City not found" ;;
	esac
fi

# Units
if [[ "$UNITS" == "auto" ]]; then
	case "$COUNTRY" in
		"United States"*|USA|US) UNITS="imperial" ;;
		*) UNITS="metric" ;;
	esac
fi
if [[ "$UNITS" == "imperial" ]]; then
	UNIT_Q="&temperature_unit=fahrenheit&wind_speed_unit=mph&precipitation_unit=inch"
	TU="°F"; WU="mph"; PU="in"; VU="mi"
else
	UNIT_Q=""
	TU="°C"; WU="km/h"; PU="mm"; VU="km"
fi

# Fetch weather
CUR="temperature_2m,relative_humidity_2m,apparent_temperature,precipitation,weather_code,cloud_cover,pressure_msl,wind_speed_10m,wind_direction_10m,wind_gusts_10m,visibility,is_day,uv_index"
DAY="weather_code,temperature_2m_max,temperature_2m_min,apparent_temperature_max,apparent_temperature_min,precipitation_probability_max,precipitation_sum,wind_speed_10m_max,wind_gusts_10m_max,uv_index_max,daylight_duration,sunrise,sunset"

DATA=$(fetch "https://api.open-meteo.com/v1/forecast?latitude=${LAT}&longitude=${LON}&current=${CUR}&daily=${DAY}&forecast_days=${FORECAST_DAYS}&timezone=auto${UNIT_Q}") \
	|| die "Weather request failed"
[[ -z "$DATA" ]] && die "Weather request failed"
jq -e '.current' >/dev/null 2>&1 <<<"$DATA" || die "Weather data invalid"

cj() { jq -r ".current.$1 // \"N/A\"" <<<"$DATA"; }

TEMP=$(cj temperature_2m);        FEELS=$(cj apparent_temperature)
HUM=$(cj relative_humidity_2m);   PRECIP=$(cj precipitation)
CLOUD=$(cj cloud_cover);          PRESSURE=$(cj pressure_msl)
WSPD=$(cj wind_speed_10m);        WDIR=$(cj wind_direction_10m)
GUST=$(cj wind_gusts_10m);        VIS=$(cj visibility)
CODE=$(jq -r '.current.weather_code // -1' <<<"$DATA")
ISDAY=$(cj is_day)
UV=$(cj uv_index)
TZ_NAME=$(jq -r '.timezone_abbreviation // ""' <<<"$DATA")
OBS_TIME=$(jq -r '.current.time // ""' <<<"$DATA")

if is_num "$VIS"; then
	if [[ "$UNITS" == "imperial" ]]; then
		VIS=$(awk -v v="$VIS" 'BEGIN{printf "%.1f", v/1609.34}')
	else
		VIS=$(awk -v v="$VIS" 'BEGIN{printf "%.1f", v/1000}')
	fi
fi

# Output
LOG ""
LOG yellow "Weather"
LOG blue "--------------------------------"
LOG "Location : $CITY"
LOG "Region   : $REGION"
LOG "Country  : $COUNTRY"
LOG "Coords   : $(fmt "$LAT" 4), $(fmt "$LON" 4) [$SOURCE]"
[[ -n "$OBS_TIME" ]] && LOG "Updated : ${OBS_TIME/T/ } $TZ_NAME"

LOG ""
LOG yellow "Current conditions"
LOG blue "--------------------------------"
DN="Night"; [[ "$ISDAY" == "1" ]] && DN="Day"
LOG "Condition  : $(weather_desc "$CODE") ($DN)"
LOG "Temp       : ${TEMP}${TU}"
LOG "Feels Like : ${FEELS}${TU}"
LOG "Humidity   : ${HUM}%"
LOG "Cloud      : ${CLOUD}%"
LOG "UV         : $(fmt "$UV" 1) $(uv_label "$UV")"
LOG "Precip     : ${PRECIP} ${PU}"
LOG "Wind       : ${WSPD} ${WU} $(wind_dir "$WDIR")"
LOG "Gusts      : ${GUST} ${WU}"
LOG "Pressure   : ${PRESSURE} hPa"
LOG "Visibility : ${VIS} ${VU}"

LOG ""
LOG yellow "${FORECAST_DAYS} Day Forecast"
LOG blue "--------------------------------"

ALERTS=()
while IFS=$'\t' read -r date wc tmax tmin fmax fmin pprob psum wmax gmax uv dl sr ss; do
	dn=$(weekday "$date")

	# Only show a % when the chance value is actually a number
	if is_num "$pprob"; then
		RAIN_TXT="${pprob}% chance, ${psum} ${PU}"
	else
		RAIN_TXT="${psum} ${PU}"
	fi

	LOG green "${dn:+$dn }$date - $(weather_desc "$wc")"
	LOG "Temp   : High ${tmax}${TU} / Low ${tmin}${TU}"
	LOG "Feels  : High ${fmax}${TU} / Low ${fmin}${TU}"
	LOG "Rain   : ${RAIN_TXT}"
	LOG "Wind   : ${wmax} ${WU} (gusts ${gmax})"
	LOG "UV     : $(fmt "$uv" 1) $(uv_label "$uv")"
	LOG "Day    : $(secs_to_hm "$dl") daylight"
	LOG "Sun    : ${sr#*T} / ${ss#*T}"
	LOG ""

	gt "$pprob" 60 && ALERTS+=("$date: rain likely (${pprob}%)")
	gt "$uv" 7.99 && ALERTS+=("$date: very high UV ($(fmt "$uv" 1))")
	if [[ "$UNITS" == "imperial" ]]; then
		gt "$gmax" 40 && ALERTS+=("$date: strong gusts (${gmax} mph)")
	else
		gt "$gmax" 60 && ALERTS+=("$date: strong gusts (${gmax} km/h)")
	fi

	case "$wc" in
		65|66|67|75|82|86|95|96|99)
			ALERTS+=("$date: $(weather_desc "$wc")")
		;;
	esac
done < <(jq -r '
	.daily as $d | range(0; ($d.time | length)) as $i
	| [$d.time[$i], $d.weather_code[$i], $d.temperature_2m_max[$i], $d.temperature_2m_min[$i],
	   $d.apparent_temperature_max[$i], $d.apparent_temperature_min[$i],
	   $d.precipitation_probability_max[$i], $d.precipitation_sum[$i],
	   $d.wind_speed_10m_max[$i], $d.wind_gusts_10m_max[$i], $d.uv_index_max[$i],
	   $d.daylight_duration[$i], $d.sunrise[$i], $d.sunset[$i]]
	| map(. // "N/A") | @tsv' <<<"$DATA")

if (( ${#ALERTS[@]} > 0 )); then
	LOG red "Heads up"
	LOG blue "--------------------------------"
	for a in "${ALERTS[@]}"; do LOG yellow "$a"; done
fi
