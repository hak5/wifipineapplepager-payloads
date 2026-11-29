#!/bin/bash
# Title: LLDP Port Info
# Author: Nix
# Description: Plug a USB Ethernet adapter into a wall jack or switch port and
#              show which switch and port it lands on, from the switch's own
#              LLDP (or Cisco CDP) announcement. Listen-only: sends nothing.
# Version: 1.1
# Category: reconnaissance
#
# Needs: a USB Ethernet adapter in the Pager's USB-A port (shows up as eth1).
# Uses only tcpdump, which ships with the firmware.
#
# How it picks the right device:
#   LLDP sent to 01:80:c2:00:00:0e ("nearest bridge") is never forwarded by a
#   standards-following switch, so it can only come from whatever is on the
#   other end of the cable. CDP is different: switches that don't speak CDP
#   (UniFi, MikroTik, ...) flood it like any multicast, so a CDP frame may come
#   from a device several switches away. The payload therefore collects frames
#   for a while, ranks them, and lists the rest under "Also heard".
#
# Offline use: payload.sh --parse /root/loot/lldp/<file>.pcap
#              prints the decoded fields of a saved capture.

# Options
IFACE=""              # Interface to listen on. Empty = auto-detect (prefers USB adapter)
LISTEN_SECONDS=65     # LLDP is sent every 30 s by default, CDP every 60 s
SETTLE_SECONDS=3      # Keep listening this long after the direct neighbor answers
FULL_LISTEN=0         # 1 = always listen the whole LISTEN_SECONDS (finds every talker)
LINK_WAIT_SECONDS=10  # How long to wait for the port to link up
MAX_FRAMES=200        # Safety cap on captured frames
LOOT_DIR="/root/loot/lldp"
SAVE_LOOT=1           # 1 = keep a .txt summary and the raw .pcap, 0 = keep nothing

# LLDP ethertype, or CDP (SNAP, Cisco OUI, protocol 0x2000) on the Cisco multicast MAC
FILTER='ether proto 0x88cc or (ether dst 01:00:0c:cc:cc:cc and ether[20:2] = 0x2000)'
# LLDP addressed to the nearest bridge: only the directly connected device sends this
DIRECT_FILTER='ether proto 0x88cc and ether dst 01:80:c2:00:00:0e'

# Decode every captured frame, rank the senders, print the best one as
# "Label: value" lines followed by a Match/Note line and "Also heard" lines.
parse_capture() {
    tcpdump -nn -v -e -r "$1" 2>/dev/null | awk '
        function val(s) { sub(/^[^:]*: */, "", s); return s }
        function unq(s) { gsub(/^\047|\047$/, "", s); return s }
        function reset() {
            proto = dst = src = sysname = port = portdesc = pvid = vlans = vid = ""
            mgmt = chassis = platform = duplex = caps = descr = want = ""
        }
        function flush(   key, sc) {
            if (proto == "") return
            key = src "|" proto
            if (!(key in seen)) { order[++n] = key; seen[key] = 1 }
            if (proto == "LLDP") sc = (dst == "01:80:c2:00:00:0e") ? 100 : 60
            else                 sc = 30
            isbridge[key] = (caps ~ /Bridge|Switch/) ? 1 : 0
            score[key] = sc + isbridge[key] * 10
            direct[key] = (sc == 100)
            R[key, "proto"] = proto;       R[key, "src"] = src
            R[key, "sysname"] = sysname;   R[key, "port"] = port
            R[key, "portdesc"] = portdesc; R[key, "pvid"] = pvid
            R[key, "vlans"] = vlans;       R[key, "mgmt"] = mgmt
            R[key, "chassis"] = chassis;   R[key, "platform"] = platform
            R[key, "duplex"] = duplex;     R[key, "caps"] = caps
            R[key, "descr"] = descr
        }
        # A new packet starts on an unindented line
        /^[0-9]/ {
            flush(); reset()
            if ($0 ~ /ethertype LLDP/) proto = "LLDP"
            else if ($0 ~ /pid CDP/)   proto = "CDP"
            for (i = 1; i <= NF; i++) if ($i == ">") { src = $(i - 1); dst = $(i + 1); sub(/,$/, "", dst) }
            next
        }
        # ---- LLDP ----
        /Chassis ID TLV/         { want = "chassis"; next }
        /Port ID TLV/            { want = "port"; next }
        /System Description TLV/ { want = "descr"; next }
        want == "chassis" { chassis = val($0); want = ""; next }
        want == "port"    { port = val($0); want = ""; next }
        want == "descr"   { sub(/^[ \t]+/, ""); descr = $0; want = ""; next }
        /Port Description TLV/   { if ($0 ~ /length [0-9]+: /) portdesc = val($0) }
        /System Name TLV/        { if ($0 ~ /length [0-9]+: /) sysname = val($0) }
        /Management Address length/ { m = val($0); mgmt = mgmt ? mgmt ", " m : m }
        /port vlan id \(PVID\)/  { pvid = val($0) }
        /vlan id \(VID\)/        { vid = val($0) }
        /vlan name:/             { m = val($0); vlans = vlans ? vlans ", " vid " " m : vid " " m }
        /Enabled Capabilities/   { if (match($0, /\[[^]]*\]/)) caps = substr($0, RSTART + 1, RLENGTH - 2) }
        # ---- CDP ----
        /Device-ID \(0x01\)/      { sysname = unq(val(val($0))) }
        /Port-ID \(0x03\)/        { port = unq(val(val($0))) }
        /Platform \(0x06\)/       { platform = unq(val(val($0))) }
        /Native VLAN ID \(0x0a\)/ { pvid = val(val($0)) }
        /Duplex \(0x0b\)/         { duplex = val(val($0)) }
        /Capability \(0x04\)/     { caps = $0; sub(/^.*\): */, "", caps) }
        /Address \(0x02\)/        { m = $0; sub(/^.*\) */, "", m); mgmt = mgmt ? mgmt ", " m : m }
        /Version String \(0x05\)/ { want = "descr"; next }
        END {
            flush()
            if (n == 0) exit 1

            best = order[1]
            for (i = 1; i <= n; i++) {
                k = order[i]
                if (score[k] > score[best]) best = k
                if (direct[k]) ndirect++
                if (R[k, "proto"] == "CDP") ncdp++
            }

            b = best
            print "Protocol: " R[b, "proto"]
            if (R[b, "sysname"]  != "") print (isbridge[b] ? "Switch: " : "Device: ") R[b, "sysname"]
            if (R[b, "port"]     != "") print "Port: " R[b, "port"]
            if (R[b, "portdesc"] != "") print "Port desc: " R[b, "portdesc"]
            if (R[b, "pvid"]     != "") print "VLAN: " R[b, "pvid"]
            if (R[b, "vlans"]    != "") print "VLAN names: " R[b, "vlans"]
            if (R[b, "mgmt"]     != "") print "Mgmt IP: " R[b, "mgmt"]
            if (R[b, "chassis"]  != "") print "Chassis ID: " R[b, "chassis"]
            if (R[b, "src"]      != "") print "Source MAC: " R[b, "src"]
            if (R[b, "platform"] != "") print "Platform: " R[b, "platform"]
            if (R[b, "duplex"]   != "") print "Duplex: " R[b, "duplex"]
            if (R[b, "caps"]     != "") print "Capabilities: " R[b, "caps"]
            if (R[b, "descr"]    != "") print "Description: " substr(R[b, "descr"], 1, 120)

            if (direct[b] && ndirect == 1) {
                print "Match: direct neighbor (LLDP)"
            } else if (direct[b]) {
                print "Match: uncertain"
                print "Note: " ndirect " devices answered as direct neighbors. There is probably an unmanaged switch or hub between this port and them."
            } else if (R[b, "proto"] == "LLDP") {
                print "Match: likely (LLDP, not nearest-bridge address)"
            } else if (ncdp == 1 && isbridge[b]) {
                print "Match: likely (CDP only, no LLDP heard)"
            } else {
                print "Match: uncertain (CDP only)"
                print "Note: switches that do not speak CDP pass it along, so this may be a device elsewhere on the network, not the switch on this cable."
            }

            for (i = 1; i <= n; i++) {
                k = order[i]
                if (k == best) continue
                line = "Also heard: " R[k, "proto"] " " (R[k, "sysname"] != "" ? R[k, "sysname"] : R[k, "src"])
                if (R[k, "port"] != "") line = line " port " R[k, "port"]
                if (R[k, "mgmt"] != "") line = line " (" R[k, "mgmt"] ")"
                print line
            }
        }'
}

# Offline mode: decode a saved capture and exit (no Pager UI needed)
if [ "$1" = "--parse" ]; then
    [ -r "$2" ] || { echo "usage: $0 --parse <file.pcap>"; exit 1; }
    parse_capture "$2" || { echo "No LLDP or CDP frame in $2"; exit 1; }
    exit 0
fi

# Wired, physical interfaces that are not Wi-Fi
wired_ifaces() {
    local p n
    for p in /sys/class/net/*; do
        n=${p##*/}
        [ -e "$p/device" ] || continue      # skips lo, bridges, tunnels
        [ -d "$p/wireless" ] && continue
        case "$n" in wlan*|mon*) continue ;; esac
        echo "$n"
    done
}

choose_iface() {
    if [ -n "$IFACE" ]; then
        [ -d "/sys/class/net/$IFACE" ] || { ERROR_DIALOG "Interface $IFACE not found"; return 1; }
        echo "$IFACE"; return 0
    fi

    local all adapters count resp
    all=$(wired_ifaces)
    adapters=$(echo "$all" | grep -v '^eth0$')     # eth0 is the Pager's own USB-C link
    count=$(echo "$adapters" | grep -c .)

    if [ "$count" -eq 1 ]; then
        echo "$adapters"; return 0
    elif [ "$count" -gt 1 ]; then
        # shellcheck disable=SC2086
        resp=$(LIST_PICKER "Listen on which port?" $adapters "$(echo "$adapters" | head -1)") || return 1
        [ -d "/sys/class/net/$resp" ] || return 1
        echo "$resp"; return 0
    fi

    resp=$(CONFIRMATION_DIALOG "No USB Ethernet adapter found. Listen on the USB-C port (eth0) instead?") || return 1
    [ "$resp" = "$DUCKYSCRIPT_USER_CONFIRMED" ] || return 1
    echo "eth0"
}

IF=$(choose_iface) || { LOG red "No interface selected"; exit 1; }
LOG "Interface: $IF"

# Bring the port up and wait for link
ip link set "$IF" up 2>/dev/null
waited=0
while [ "$(cat "/sys/class/net/$IF/carrier" 2>/dev/null)" != "1" ]; do
    if [ "$waited" -ge "$LINK_WAIT_SECONDS" ]; then
        LED FAIL
        ERROR_DIALOG "No link on $IF. Check the cable and the wall jack."
        exit 1
    fi
    sleep 1
    waited=$((waited + 1))
done
speed=$(cat "/sys/class/net/$IF/speed" 2>/dev/null)
LOG green "Link up${speed:+ at ${speed} Mb/s}"

# Collect LLDP/CDP frames (inbound only). Stop early once the directly
# connected device has answered, otherwise listen for the whole window.
mkdir -p "$LOOT_DIR" 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M%S)
PCAP="/tmp/lldp_$STAMP.pcap"
TPID=""
trap '[ -n "$TPID" ] && kill "$TPID" 2>/dev/null; rm -f "$PCAP"' EXIT

LED SETUP
spinner=$(START_SPINNER "Listening for LLDP/CDP (up to ${LISTEN_SECONDS}s)")
tcpdump -i "$IF" -Q in -nn -U -s 0 -c "$MAX_FRAMES" -w "$PCAP" "$FILTER" >/dev/null 2>&1 &
TPID=$!

started=$SECONDS
direct_at=""
while kill -0 "$TPID" 2>/dev/null; do
    sleep 1
    [ $((SECONDS - started)) -ge "$LISTEN_SECONDS" ] && break
    [ "$FULL_LISTEN" = "1" ] && continue
    if [ -z "$direct_at" ] && tcpdump -nn -r "$PCAP" "$DIRECT_FILTER" 2>/dev/null | grep -q .; then
        direct_at=$SECONDS
    fi
    [ -n "$direct_at" ] && [ $((SECONDS - direct_at)) -ge "$SETTLE_SECONDS" ] && break
done
kill "$TPID" 2>/dev/null
wait "$TPID" 2>/dev/null
TPID=""
STOP_SPINNER "$spinner"

RESULT=$(parse_capture "$PCAP")
if [ -z "$RESULT" ]; then
    LED FAIL
    LOG red "Nothing heard on $IF in ${LISTEN_SECONDS}s"
    LOG "The switch may have LLDP/CDP turned off,"
    LOG "or this jack goes to an unmanaged switch."
    RINGTONE warning
    exit 1
fi

# What address did this port hand us, if any
MYIP=$(ip -4 -o addr show dev "$IF" 2>/dev/null | awk '{print $4}' | head -1)
[ -n "$MYIP" ] && RESULT="$RESULT
My IP on $IF: $MYIP"

LED FINISH
VIBRATE
while IFS= read -r line; do
    case "$line" in
        Switch:*|Device:*|Port:*) LOG green "$line" ;;
        VLAN:*)                   LOG blue "$line" ;;
        "Match: direct"*)         LOG green "$line" ;;
        "Match: uncertain"*|Note:*) LOG red "$line" ;;
        *)                        LOG "$line" ;;
    esac
done <<< "$RESULT"

if [ "$SAVE_LOOT" = "1" ]; then
    sw=$(echo "$RESULT" | awk -F': ' '/^(Switch|Device): / { print $2; exit }')
    pt=$(echo "$RESULT" | awk -F': ' '/^Port: / { print $2; exit }')
    name=$(echo "${STAMP}_${sw:-unknown}_${pt:-port}" | tr -c 'A-Za-z0-9._\n-' '_')
    { echo "Captured: $(date)"; echo "Interface: $IF"; echo "$RESULT"; } > "$LOOT_DIR/$name.txt"
    cp "$PCAP" "$LOOT_DIR/$name.pcap"
    LOG "Saved: $LOOT_DIR/$name.txt"
fi
