#!/bin/bash

# Title: SlothSentry Pager
# Author: CyberSloth
# Description: Local defensive security and system health assessment
# Version: 1.0.7
# Category: incident_response
# Target: WiFi Pineapple Pager
# Dependencies: Pager LOG, Bash, standard Linux utilities; optional UCI, fw4, nft, Tailscale.
# Reports are local and may contain sensitive system/network information. Do not publish them.

# Native Pager logging is required; stop before creating or cleaning up reports.
if ! command -v LOG >/dev/null 2>&1; then
    printf '%s\n' 'SlothSentry Pager requires the native Pager payload environment (LOG unavailable).' >&2
    exit 1
fi

umask 077
set -o pipefail

VERSION="1.0.7"
START=$SECONDS
PASSED=0
FAILED=0
WARNINGS=0

# Keep community reports separate from private editions.
REPORT_DIR="/mmc/root/slothsentry-pager/reports"
# Set this to a verified temperature sensor on your device if different.
SENSOR="/sys/class/hwmon/hwmon0/temp1_input"
TEMP_LIMIT=75
STORAGE_LIMIT=85
MEMORY_LIMIT=90
RETENTION_DAYS=30

# Optional local listener policy. No ports or services are approved by default.
# Each entry: tcp4|tcp6|udp4|udp6:port:process:loopback|specific|wildcard
APPROVED_LISTENERS=()

LOG "================================"
LOG "SLOTHSENTRY PAGER"
LOG "Community Edition v$VERSION"
LOG "Developed by CyberSloth"
LOG "Trust Nothing. Verify Everything."
LOG "================================"

pass() {
    LOG green "PASS: $1"
    if [[ -n "${REPORT:-}" ]]; then
        printf '%s\n' "PASS: $1" >> "$REPORT" || REPORT_WRITE_FAILED=1
    fi
    PASSED=$((PASSED+1))
}

fail() {
    LOG red "FAIL: $1"
    if [[ -n "${REPORT:-}" ]]; then
        printf '%s\n' "FAIL: $1" >> "$REPORT" || REPORT_WRITE_FAILED=1
    fi
    FAILED=$((FAILED+1))
}

warn() {
    LOG yellow "WARNING: $1"
    if [[ -n "${REPORT:-}" ]]; then
        printf '%s\n' "WARNING: $1" >> "$REPORT" || REPORT_WRITE_FAILED=1
    fi
    WARNINGS=$((WARNINGS+1))
}

# Initialize private report storage. Do not fall back to the root filesystem.
REPORT_WRITE_FAILED=0
if ! awk '$2 == "/mmc" {found=1} END {exit !found}' /proc/mounts; then
    LOG red "Report storage /mmc is not mounted"
    exit 1
fi

if [[ -L "$REPORT_DIR" ]]; then
    LOG red "Report directory must not be a symbolic link"
    exit 1
fi

if ! mkdir -p "$REPORT_DIR" ||
   ! chmod 700 "$REPORT_DIR"; then
    LOG red "Cannot initialize report storage"
    exit 1
fi

if ! REPORT=$(mktemp "$REPORT_DIR/health-$(date +%Y%m%d-%H%M%S)-XXXXXX") ||
   [ -z "$REPORT" ] || [ ! -f "$REPORT" ]; then
    LOG red "Cannot create report"
    exit 1
fi

# System information

LOG "=== SYSTEM INFORMATION ==="

HOST=$(cat /proc/sys/kernel/hostname 2>/dev/null)
KERNEL=$(uname -r)
ARCH=$(uname -m)

LOG "Hostname: $HOST"
LOG "Kernel: $KERNEL"
LOG "Architecture: $ARCH"

{
    echo "SLOTHSENTRY PAGER COMMUNITY EDITION v$VERSION"
    echo "Trust Nothing. Verify Everything."
    echo "Author: CyberSloth"
    date
    printf "%s\n" "$HOST"
    uname -a
    uptime
} >> "$REPORT" || REPORT_WRITE_FAILED=1

# SSH security assessment

LOG "=== SSH SECURITY ==="

ssh_bool() {
    local section="$1" option="$2" value
    if ! value=$(uci -q get "dropbear.$section.$option") || [[ -z "$value" ]]; then
        printf '%s\n' unknown
        return
    fi

    # Match OpenWrt's documented boolean aliases; do not assume unset defaults.
    case "$value" in
        0|off|false|no|disabled) printf '%s\n' off ;;
        1|on|true|yes|enabled) printf '%s\n' on ;;
        *) printf '%s\n' unknown ;;
    esac
}

check_ssh_configuration() {
    local config key type section enabled password_auth root_password_auth root_login
    local found=0 assessed=0 label

    if ! command -v uci >/dev/null 2>&1; then
        warn "SSH configuration: UCI unavailable"
        return
    fi
    if ! config=$(uci -q show dropbear) || [[ -z "$config" ]]; then
        warn "SSH configuration unavailable: cannot enumerate Dropbear sections"
        return
    fi

    LOG "SSH configuration checks assess saved settings; see runtime listener assessment"

    # UCI emits section declarations as dropbear.<section>=dropbear.
    # A here-string keeps counters in this shell; no UCI output is evaluated as code.
    while IFS='=' read -r key type; do
        [[ "$key" == dropbear.* && "$type" == dropbear ]] || continue
        section=${key#dropbear.}
        [[ -n "$section" && "$section" != *.* ]] || continue
        found=$((found+1))
        label="Dropbear [$section]"
        enabled=$(ssh_bool "$section" enable)

        if [[ "$enabled" == off ]]; then
            LOG "$label disabled in saved configuration; skipped"
            continue
        fi
        assessed=$((assessed+1))
        if [[ "$enabled" == unknown ]]; then
            warn "$label: enable flag unset or unrecognized; assessing saved configuration"
        fi

        password_auth=$(ssh_bool "$section" PasswordAuth)
        root_password_auth=$(ssh_bool "$section" RootPasswordAuth)
        root_login=$(ssh_bool "$section" RootLogin)

        case "$password_auth" in
            off) pass "$label: password authentication disabled in configuration" ;;
            on) fail "$label: password authentication enabled in configuration" ;;
            *) warn "$label: password authentication setting unavailable or unrecognized" ;;
        esac

        # Any explicit blocker prevents root password authentication for this section.
        # Missing settings stay unknown unless another setting determines the result.
        if [[ "$password_auth" == off ]]; then
            pass "$label: root password authentication blocked by PasswordAuth=off"
        elif [[ "$root_login" == off ]]; then
            pass "$label: root logins disabled in configuration"
        elif [[ "$root_password_auth" == off ]]; then
            pass "$label: root password authentication disabled in configuration"
        elif [[ "$password_auth" == on && "$root_password_auth" == on && "$root_login" == on ]]; then
            fail "$label: root password authentication enabled in configuration"
        else
            warn "$label: root password policy incomplete or unrecognized; verify firmware defaults"
        fi
    done <<< "$config"

    if [[ "$found" -eq 0 ]]; then
        warn "No Dropbear configuration sections found"
    elif [[ "$assessed" -eq 0 ]]; then
        warn "All configured Dropbear sections are disabled; running SSH state is unverified"
    fi
}

check_ssh_configuration

KEYFILE="/etc/dropbear/authorized_keys"

if [ -s "$KEYFILE" ]; then
    pass "Authorized keys present"

    PERMS=$(ls -ldn "$KEYFILE" 2>/dev/null | cut -d " " -f 1)

    if [ "$PERMS" = "-rw-------" ]; then
        pass "Authorized-key file mode is 600"
    else
        warn "Review SSH key permissions"
    fi
else
    warn "No authorized keys detected"
fi

# Firewall assessment

LOG "=== FIREWALL SECURITY ==="

if command -v fw4 >/dev/null 2>&1; then
    if fw4 check >> "$REPORT" 2>&1; then
        pass "Firewall syntax valid"
    else
        fail "Firewall validation failed"
    fi
else
    warn "Firewall utility unavailable"
fi

if command -v nft >/dev/null 2>&1 &&
   nft list table inet fw4 >> "$REPORT" 2>&1; then
    pass "Firewall ruleset present"
else
    warn "Unable to verify firewall ruleset"
fi

# Memory assessment

LOG "=== MEMORY HEALTH ==="

if MEMORY=$(awk '
    /MemTotal:/ {t=$2}
    /MemAvailable:/ {a=$2; seen=1}
    END {
        if(t>0 && seen && a>=0 && a<=t)
            printf "%.0f",100*(t-a)/t
    }
' /proc/meminfo) && [[ "$MEMORY" =~ ^[0-9]+$ ]]; then
    LOG "Memory utilization: ${MEMORY}%"

    if [ "$MEMORY" -ge "$MEMORY_LIMIT" ]; then
        warn "High memory utilization"
    else
        pass "Memory utilization normal"
    fi
else
    warn "Memory information unavailable"
fi

if ! free -m >> "$REPORT" 2>&1; then
    warn "Unable to record free -m output"
fi

# Storage assessment

LOG "=== STORAGE HEALTH ==="

if STORAGE=$(df -P /mmc 2>/dev/null |
    awk 'NR==2 {gsub(/%/,"",$5); print $5}') && [[ "$STORAGE" =~ ^[0-9]+$ ]]; then
    LOG "Storage utilization: ${STORAGE}%"

    if [ "$STORAGE" -ge "$STORAGE_LIMIT" ]; then
        warn "Storage capacity warning"
    else
        pass "Storage utilization normal"
    fi
else
    warn "Storage information unavailable"
fi

if ! df -h >> "$REPORT" 2>&1; then
    warn "Unable to record df -h output"
fi

# Temperature assessment

LOG "=== TEMPERATURE ==="

if [ -r "$SENSOR" ]; then
    if TEMP=$(awk 'NR==1 && $1 ~ /^-?[0-9]+$/ {printf "%.0f",$1/1000}' "$SENSOR") &&
       [[ "$TEMP" =~ ^-?[0-9]+$ ]]; then
        LOG "Sensor temperature: ${TEMP} C"

        if [ "$TEMP" -ge "$TEMP_LIMIT" ]; then
            warn "High temperature detected"
        else
            pass "Temperature below warning limit"
        fi
    else
        warn "Temperature reading unavailable or invalid"
    fi
else
    warn "Temperature sensor unavailable"
fi

# Network assessment

LOG "=== NETWORK HEALTH ==="

if ! command -v ip >/dev/null 2>&1; then
    warn "IP utility unavailable"
elif ! DEFAULT_ROUTES=$(ip route show default 2>> "$REPORT"); then
    warn "Unable to query default network route"
elif grep -q "^default" <<< "$DEFAULT_ROUTES"; then
    pass "Default route available"
else
    warn "No default network route"
fi

if ! ip addr show >> "$REPORT" 2>&1; then
    warn "Unable to record ip addr show output"
fi
if ! ip route show >> "$REPORT" 2>&1; then
    warn "Unable to record ip route show output"
fi

# IPv6 assessment (local observations, not a connectivity or exposure test)

LOG "=== IPV6 HEALTH ==="

# Informational findings do not change the health score.
info() {
    LOG "$1"
    printf '%s\n' "$1" >> "$REPORT" || REPORT_WRITE_FAILED=1
}

# Read each non-loopback interface; conf/all/disable_ipv6 is not a reliable
# aggregate status. A missing or unreadable setting is not proof of disabling.
IPV6_DISABLED=0
check_ipv6_interfaces() {
    local interfaces iface setting enabled=0 disabled=0 unknown=0
    if ! interfaces=$(ls -1 /sys/class/net 2>> "$REPORT"); then
        warn "IPv6 interface status unavailable"
        return
    fi
    while IFS= read -r iface; do
        [[ -n "$iface" && "$iface" != lo ]] || continue
        # Interface names are kernel-provided; reject path components.
        [[ "$iface" != */* && "$iface" != . && "$iface" != .. ]] || continue
        if setting=$(cat "/proc/sys/net/ipv6/conf/$iface/disable_ipv6" 2>> "$REPORT"); then
            case "$setting" in
                0) enabled=$((enabled+1)) ;;
                1) disabled=$((disabled+1)) ;;
                *) unknown=$((unknown+1)) ;;
            esac
        else
            setting=unknown
            unknown=$((unknown+1))
        fi
        printf 'IPv6 interface %s disable_ipv6=%s\n' "$iface" "$setting" >> "$REPORT" || REPORT_WRITE_FAILED=1
    done <<< "$interfaces"
    info "IPv6 interfaces: enabled $enabled, disabled $disabled, unknown $unknown"
    if (( enabled == 0 && disabled > 0 && unknown == 0 )); then
        IPV6_DISABLED=1
        info "IPv6 disabled on all assessed non-loopback interfaces"
    elif (( unknown > 0 || enabled + disabled == 0 )); then
        warn "IPv6 interface status incomplete"
    else
        info "IPv6 enabled on one or more non-loopback interfaces"
    fi
}

check_ipv6_interfaces

# IPv6 address classification is informational. A global-unicast address
# does not prove Internet reachability, and ULA is not proof of isolation.
if command -v ip >/dev/null 2>&1; then
    if V6_ADDRS=$(ip -6 addr show 2>> "$REPORT") &&
       V6_COUNTS=$(awk '
        $1 == "inet6" {
            a=tolower($2); sub(/\/.*/, "", a)
            if (a == "::1" || a == "0:0:0:0:0:0:0:1") loopback++
            else if (a ~ /^fe[89ab]/) link++
            else if (a ~ /^f[cd]/) ula++
            else if (a ~ /^[23][0-9a-f]*:/) global++
            else other++
        }
        END {printf "IPv6 addresses: link-local %d, ULA %d, global-unicast %d, other %d, loopback %d", link, ula, global, other, loopback}
       ' <<< "$V6_ADDRS"); then
        info "$V6_COUNTS"
        printf 'IPv6 address inventory:\n%s\n' "$V6_ADDRS" >> "$REPORT" || REPORT_WRITE_FAILED=1
    elif (( IPV6_DISABLED )); then
        info "IPv6 address inventory unavailable; interfaces disabled"
    else
        warn "Unable to query IPv6 addresses"
    fi
    if V6_ROUTES=$(ip -6 route show 2>> "$REPORT"); then
        printf 'IPv6 main routing table:\n%s\n' "$V6_ROUTES" >> "$REPORT" || REPORT_WRITE_FAILED=1
        if grep -q '^default\([[:space:]]\|$\)' <<< "$V6_ROUTES"; then
            info "IPv6 default route present (main table)"
        else
            info "No IPv6 default route in main table (may be intentional)"
        fi
    elif (( IPV6_DISABLED )); then
        info "IPv6 route inventory unavailable; interfaces disabled"
    else
        warn "Unable to query IPv6 routes"
    fi
elif (( ! IPV6_DISABLED )); then
    warn "IPv6 address and route inventory unavailable"
else
    info "IPv6 address and route inventory skipped: ip unavailable"
fi

# fw4's inet filter chains can apply to both IPv4 and IPv6. Inspect only
# the named base hooks/default policies; do not infer effective protection.
check_ipv6_filter_hooks() {
    local hook rules policy
    if (( IPV6_DISABLED )); then
        info "IPv6 filter-hook review skipped: non-loopback interfaces disabled"
        return
    fi
    if ! command -v nft >/dev/null 2>&1; then
        warn "IPv6-capable firewall hooks unavailable: nft missing"
        return
    fi
    for hook in input forward; do
        if ! rules=$(nft list chain inet fw4 "$hook" 2>> "$REPORT"); then
            warn "Unable to inspect IPv6-capable fw4 $hook hook"
            continue
        fi
        printf 'IPv6-capable fw4 %s chain:\n%s\n' "$hook" "$rules" >> "$REPORT" || REPORT_WRITE_FAILED=1
        if ! policy=$(awk -v hook="$hook" '
            $1=="type" && $2=="filter" && $3=="hook" && $4==hook {
                for(i=5;i<NF;i++) if($i=="policy") {p=$(i+1); sub(/;$/, "", p); print p; exit}
            }' <<< "$rules"); then
            warn "Unable to interpret IPv6-capable fw4 $hook hook"
        else
            case "$policy" in
                drop) pass "IPv6-capable fw4 $hook hook: default drop (review rules)" ;;
                accept) warn "IPv6-capable fw4 $hook hook: default accept; review rules" ;;
                *) warn "IPv6-capable fw4 $hook hook or policy not verified" ;;
            esac
        fi
    done
}

check_ipv6_filter_hooks

# Inspect local kernel socket tables rather than relying on a netstat build
# having IPv6 support. TCP LISTEN is 0A; UDP 07 is unconnected, not TCP LISTEN.
# Record only local endpoints from these tables, not remote endpoints.
check_ipv6_sockets() {
    local proto="$1" state="$2" sockets endpoints count
    if ! sockets=$(cat "/proc/net/${proto}6" 2>> "$REPORT") ||
       ! endpoints=$(awk -v state="$state" '
         NR==1 {if ($1!="sl" || $2!="local_address" || $3!="remote_address" || $4!="st") bad=1; next}
         NF {if(NF<4 || $2 !~ /^[0-9A-Fa-f]+:[0-9A-Fa-f]+$/ || length($2)!=37) bad=1;
             else if(toupper($4)==state && substr($2,34)!="0000") print $2}
         END {if(NR<1 || bad) exit 1}
       ' <<< "$sockets") ||
       ! count=$(awk 'NF {n++} END {print n+0}' <<< "$endpoints"); then
        if (( IPV6_DISABLED )); then
            info "IPv6 $proto socket inventory unavailable; interfaces disabled"
        else
            warn "Unable to inspect IPv6 $proto sockets"
        fi
        return
    fi
    if [[ "$proto" == tcp ]]; then
        info "IPv6 TCP listening sockets: $count"
    else
        info "IPv6 UDP unconnected bound sockets: $count"
    fi
    printf 'IPv6 %s local endpoints (kernel hex address:port):\n%s\n' "$proto" "$endpoints" >> "$REPORT" || REPORT_WRITE_FAILED=1
}

check_ipv6_sockets tcp 0A
check_ipv6_sockets udp 07

# Optional VPN assessment

LOG "=== VPN STATUS ==="

if command -v tailscale >/dev/null 2>&1; then
    if tailscale ip -4 >/dev/null 2>&1; then
        pass "Tailscale address available"
    else
        warn "Tailscale address unavailable"
    fi
    if VPN6=$(tailscale ip -6 2>> "$REPORT"); then
        if [[ "$VPN6" == *:* && "$VPN6" =~ ^[0-9A-Fa-f:]+$ ]]; then
            pass "Tailscale IPv6 address available"
        else
            info "Tailscale IPv6 address not reported (optional)"
        fi
    elif (( IPV6_DISABLED )); then
        info "Tailscale IPv6 address unavailable; interfaces disabled"
    else
        warn "Tailscale IPv6 address query unavailable"
    fi
else
    LOG "Tailscale not installed - optional"
fi

# Listening services

LOG "=== LISTENING SERVICES ==="

if command -v netstat >/dev/null 2>&1; then
    if netstat -lntp >> "$REPORT" 2>&1; then
        LOG "Listening services recorded"
    else
        warn "Unable to record listening services"
    fi
else
    warn "Network statistics unavailable"
fi

# Runtime listener assessment. All observations are local snapshots.
LOG "=== RUNTIME LISTENER SECURITY ==="

# Read actual kernel socket state and inode. TCP LISTEN=0A; UDP 07 means
# unconnected bound, not TCP LISTEN. Do not record remote endpoints.
listener_kernel_rows() {
    local proto="$1" family="$2" state="$3" table width
    width=13
    [[ "$family" == 6 ]] && width=37
    table="/proc/net/$proto"
    [[ "$family" == 6 ]] && table="${table}6"
    cat "$table" 2>/dev/null | awk -v kind="$proto$family" -v state="$state" -v width="$width" '
        function hexnum(s, n,i,d) {
            n=0; s=toupper(s)
            for(i=1;i<=length(s);i++) {d=index("0123456789ABCDEF",substr(s,i,1))-1; if(d<0)return -1; n=n*16+d}
            return n
        }
        NR==1 {
            if($1!="sl" || $2!="local_address" || ($3!="remote_address" && $3!="rem_address") || $4!="st") bad=1
            next
        }
        NF {
            if(NF<10 || length($2)!=width || substr($2,width-4,1)!=":" || $2 !~ /^[0-9A-Fa-f]+:[0-9A-Fa-f]+$/ || $4 !~ /^[0-9A-Fa-f][0-9A-Fa-f]$/ || $10 !~ /^[0-9]+$/) {bad=1; next}
            if(toupper($4)!=state) next
            port=hexnum(substr($2,width-3)); if(port<0) {bad=1; next}; if(!port) next
            printf "%s %s %d %s\n",kind,toupper(substr($2,1,width-5)),port,$10
        }
        END {if(NR<1 || bad) exit 1}
    '
}

# Associate socket inodes with observed process file descriptors. Only the
# inode and PID are retained from ls output; no unrelated fd targets are saved.
listener_owner_rows() {
    # Expand process paths before forking ls. Listing /proc/self/fd would
    # inspect ls itself, whose directory descriptor may disappear.
    local -a dirs=(/proc/[0-9]*/fd)
    LC_ALL=C ls -l "${dirs[@]}" 2>&1 | awk '
        /^ls:/ {bad=1; next}
        /^\/proc\/[0-9]+\/fd:$/ {pid=$0; sub(/^\/proc\//,"",pid); sub(/\/fd:$/,"",pid); next}
        /^\/proc\// {pid=""; next}
        pid!="" && $1 ~ /^l/ && $(NF-2) ~ /^[0-9]+$/ && $(NF-1)=="->" && $NF ~ /^socket:\[[0-9]+\]$/ {
            inode=$NF; sub(/^socket:\[/,"",inode); sub(/\]$/,"",inode)
            if(!seen[inode SUBSEP pid]++) print inode, pid
        }
        END {if(bad) exit 1}
    '
}

# Linux proc socket tables use native integer byte order. Read EI_DATA
# from the native Bash ELF header, using only a Bash builtin. Do not infer
# endianness from an architecture name (some architectures support both).
listener_byte_order() {
    local LC_ALL=C header
    IFS= read -r -N 6 header 2>/dev/null < /proc/self/exe || return 1
    [[ ${#header} == 6 && "${header:0:4}" == $'\177ELF' ]] || return 1
    case "${header:4:1}" in $'\001'|$'\002') ;; *) return 1 ;; esac
    case "${header:5:1}" in
        $'\001') printf '%s\n' little ;;
        $'\002') printf '%s\n' big ;;
        *) return 1 ;;
    esac
}

listener_scope() {
    local kind="$1" address="$2" endian="$3"
    if [[ "$address" != *[!0]* ]]; then printf '%s\n' wildcard; return; fi
    case "$kind:$endian" in
        tcp4:little|udp4:little) [[ "$address" == *7F ]] && { printf '%s\n' loopback; return; } ;;
        tcp4:big|udp4:big) [[ "$address" == 7F* ]] && { printf '%s\n' loopback; return; } ;;
        tcp6:little|udp6:little) [[ "$address" == 00000000000000000000000001000000 ]] && { printf '%s\n' loopback; return; } ;;
        tcp6:big|udp6:big) [[ "$address" == 00000000000000000000000000000001 ]] && { printf '%s\n' loopback; return; } ;;
        *) printf '%s\n' unknown; return ;;
    esac
    # Includes IPv4-mapped IPv6 addresses; never assume these are isolated.
    printf '%s\n' specific
}

# Inspect only recognized Dropbear launch switches. Never save raw argv.
# The read side accepts NUL-delimited arguments; a failed cat invalidates
# the result through pipefail. Unknown options are not interpreted as safe.
listener_dropbear_flags() {
    local arg rest ch argc=0 need=0 multi=0 password=0 root=0 blank=0
    while IFS= read -r -d '' arg; do
        argc=$((argc+1))
        if (( argc == 1 )); then
            case "${arg##*/}" in dropbear) ;; dropbearmulti) multi=1 ;; *) return 1 ;; esac
            continue
        fi
        if (( multi )); then
            [[ "$arg" == dropbear ]] || return 1
            multi=0; continue
        fi
        if (( need )); then need=0; continue; fi
        [[ "$arg" == -?* && "$arg" != --* ]] || return 1
        rest=${arg#-}
        while [[ -n "$rest" ]]; do
            ch=${rest:0:1}; rest=${rest:1}
            case "$ch" in
                s) password=1; root=1 ;;
                g|w) root=1 ;;
                B) blank=1 ;;
                F|E|R|j|k|a|m|e|t|v|z) ;;
                b|c|d|r|D|G|T|p|P|l|W|K|I|M|A)
                    [[ -n "$rest" ]] || need=1
                    rest="" ;;
                *) return 1 ;;
            esac
        done
    done
    [[ -z "$arg" ]] && (( argc > 0 && !need && !multi )) || return 1
    printf '%s %s %s\n' "$password" "$root" "$blank"
}

check_runtime_listeners() {
    local kind proto family state rows all_rows="" map_rows map_ok=1 tables_ok=1 endian attempt
    local inode pid address port scope owner key rule flags pw root blank valid_policy=1
    local total=0 unknown=0 unknown_scope=0 approved=0 unapproved=0 dropbear_count=0 dropbear_unknown=0 dropbear_pwd=0 dropbear_root=0 dropbear_blank=0
    local -A owners=() seen_process=() process_name=() policy=() counts=()
    local -a pids=()
    for kind in tcp4 udp4 tcp6 udp6; do
        proto=${kind:0:3}; family=${kind:3:1}; state=0A
        [[ "$proto" == udp ]] && state=07
        if rows=$(listener_kernel_rows "$proto" "$family" "$state"); then
            counts[$kind]=0
            while IFS= read -r key; do
                [[ -n "$key" ]] || continue
                counts[$kind]=$((counts[$kind]+1))
            done <<< "$rows"
            info "Runtime $kind sockets: ${counts[$kind]}"
            all_rows+="$rows"$'\n'
        else
            # Disabled non-loopback IPv6 does not imply no loopback listener.
            tables_ok=0
            warn "Runtime $kind socket table unavailable or invalid"
        fi
    done

    # Retry a racing snapshot, not a union of stale observations. Keep
    # the last partial result for diagnostics, but never certify it complete.
    for attempt in 1 2 3; do
        if map_rows=$(listener_owner_rows); then
            map_ok=1
            if (( attempt > 1 )); then info "Socket owner inventory recovered on retry"; fi
            break
        fi
        map_ok=0
    done
    if (( !map_ok )); then
        warn "Socket owner inventory incomplete; processes may have changed"
    fi
    while read -r inode pid; do
        [[ "$inode" =~ ^[1-9][0-9]*$ && "$pid" =~ ^[1-9][0-9]*$ ]] || continue
        owners[$inode]="${owners[$inode]:-} $pid"
    done <<< "$map_rows"

    endian=$(listener_byte_order) || endian=unknown
    for rule in "${APPROVED_LISTENERS[@]}"; do
        if [[ "$rule" =~ ^(tcp4|tcp6|udp4|udp6):([1-9][0-9]{0,4}):([A-Za-z0-9_.+-]+):(loopback|specific|wildcard)$ ]] && (( 10#${BASH_REMATCH[2]} <= 65535 )); then
            policy[$rule]=1
        else
            valid_policy=0
        fi
    done
    if (( !valid_policy )); then
        warn "Approved listener list invalid; policy not assessed"
    elif (( ${#APPROVED_LISTENERS[@]} == 0 )); then
        valid_policy=0
        warn "Approved listener list empty; unexpected services not assessed"
    fi

    printf '\nRuntime listener inventory (local hex address, decimal port, binding, inode, PID, process):\n' >> "$REPORT" || REPORT_WRITE_FAILED=1
    while read -r kind address port inode; do
        [[ -n "$kind" ]] || continue
        total=$((total+1))
        scope=$(listener_scope "$kind" "$address" "$endian")
        [[ "$scope" != unknown ]] || unknown_scope=$((unknown_scope+1))
        read -r -a pids <<< "${owners[$inode]:-}"
        if (( ${#pids[@]} == 0 )); then
            unknown=$((unknown+1))
            printf '%s %s %s %s %s unknown unknown\n' "$kind" "$address" "$port" "$scope" "$inode" >> "$REPORT" || REPORT_WRITE_FAILED=1
            continue
        fi
        local socket_unknown=0 socket_unapproved=0
        for pid in "${pids[@]}"; do
            if [[ ! ${process_name[$pid]+present} ]]; then
                if owner=$(cat "/proc/$pid/comm" 2>/dev/null) && [[ "$owner" =~ ^[A-Za-z0-9_.+-]+$ ]]; then
                    process_name[$pid]="$owner"
                else
                    process_name[$pid]=""
                fi
            fi
            owner=${process_name[$pid]}
            printf '%s %s %s %s %s %s %s\n' "$kind" "$address" "$port" "$scope" "$inode" "$pid" "${owner:-unknown}" >> "$REPORT" || REPORT_WRITE_FAILED=1
            if [[ -z "$owner" ]]; then socket_unknown=1; continue; fi
            if (( valid_policy )); then
                key="$kind:$port:$owner:$scope"
                [[ ${policy[$key]+present} ]] || socket_unapproved=1
            fi
            if [[ "$kind" == tcp* && ( "$owner" == dropbear || "$owner" == dropbearmulti ) && ! ${seen_process[$pid]+present} ]]; then
                seen_process[$pid]=1
                dropbear_count=$((dropbear_count+1))
                if flags=$(cat "/proc/$pid/cmdline" 2>/dev/null | listener_dropbear_flags); then
                    read -r pw root blank <<< "$flags"
                    dropbear_pwd=$((dropbear_pwd+pw)); dropbear_root=$((dropbear_root+root)); dropbear_blank=$((dropbear_blank+blank))
                    printf 'Dropbear listener PID %s: password-disable flag=%s root-password/login blocker=%s blank-password flag=%s\n' "$pid" "$pw" "$root" "$blank" >> "$REPORT" || REPORT_WRITE_FAILED=1
                else
                    dropbear_unknown=$((dropbear_unknown+1))
                fi
            fi
        done
        if (( socket_unknown )); then unknown=$((unknown+1)); fi
        if (( valid_policy )); then
            if (( socket_unapproved )); then unapproved=$((unapproved+1))
            elif (( !socket_unknown )) && [[ "$scope" != unknown ]]; then approved=$((approved+1)); fi
        fi
    done <<< "$all_rows"

    if (( tables_ok )); then pass "Runtime TCP/UDP socket tables read (IPv4/IPv6)"; fi
    if (( unknown )); then
        warn "Socket ownership unresolved: $unknown of $total sockets"
    elif (( total > 0 && tables_ok && map_ok )); then
        pass "Observed process owners identified: $total sockets"
    elif (( total == 0 && tables_ok )); then
        info "No TCP listeners or unconnected bound UDP sockets observed"
    fi
    if (( unknown_scope )); then warn "Binding classification unavailable: $unknown_scope sockets"
    elif (( total > 0 && tables_ok )); then pass "Local socket binding scopes classified"; fi
    if (( valid_policy )); then
        if (( unapproved )); then warn "Listeners outside approved list: $unapproved sockets"; fi
        if (( approved == total && total > 0 && !unknown && tables_ok && map_ok )); then
            pass "All observed listeners match approved list"
        elif (( !unapproved )); then
            info "Approved listener policy not fully verified"
        fi
    fi
    if (( dropbear_count == 0 )); then
        warn "No Dropbear TCP listener owner verified"
    else
        if (( tables_ok && map_ok && !unknown )); then
            pass "Active Dropbear TCP listener processes identified: $dropbear_count"
        else
            info "Observed Dropbear listener processes: $dropbear_count (inventory incomplete)"
        fi
        if (( dropbear_unknown )); then warn "Dropbear launch options unavailable: $dropbear_unknown processes"; fi
        if (( dropbear_pwd == dropbear_count && tables_ok && map_ok && !unknown )); then
            pass "Observed Dropbear launch flags disable password logins"
        elif (( dropbear_pwd < dropbear_count - dropbear_unknown )); then
            warn "Dropbear password-disable launch flag not observed on all assessed listeners"
        fi
        if (( dropbear_root == dropbear_count && tables_ok && map_ok && !unknown )); then
            pass "Observed Dropbear launch flags block root password logins or root login"
        elif (( dropbear_root < dropbear_count - dropbear_unknown )); then
            warn "Dropbear root-login/password blocker not observed on all assessed listeners"
        fi
        if (( dropbear_blank )); then warn "Dropbear blank-password launch flag observed; review configuration"; fi
    fi
    info "Runtime observations only; live SSH authentication and external reachability not tested"
}

check_runtime_listeners

# Authentication logs

LOG "=== AUTHENTICATION AUDIT ==="

if command -v logread >/dev/null 2>&1; then
    if logread 2>> "$REPORT" | awk 'tolower($0) ~ /dropbear/ {lines[n%20]=$0; n++} END {for (i=(n>20?n-20:0); i<n; i++) print lines[i%20]}' >> "$REPORT"; then
        LOG "Recent SSH logs checked"
    else
        warn "Unable to read SSH logs"
    fi
else
    warn "System logs unavailable"
fi

# Report retention

LOG "=== REPORT RETENTION ==="

if find "$REPORT_DIR" -maxdepth 1 \
    -type f -name 'health-????????-??????-??????' \
    -mtime +"$RETENTION_DAYS" \
    -exec rm -f {} +; then

    LOG green "Retention cleanup completed"
else
    warn "Report retention cleanup failed"
fi

# Final assessment

RUNTIME=$((SECONDS-START))

LOG "================================"
LOG "=== HEALTH SUMMARY ==="
LOG green "Passed: $PASSED"
LOG "Failed: $FAILED"
LOG "Warnings: $WARNINGS"
LOG "Runtime: $RUNTIME seconds"

if [ "$FAILED" -gt 0 ]; then
    STATUS="ATTENTION REQUIRED"
elif [ "$WARNINGS" -gt 0 ]; then
    STATUS="WARNINGS DETECTED"
else
    STATUS="ALL CHECKS PASSED"
fi

# Save assessment summary

if [ "$REPORT_WRITE_FAILED" -ne 0 ]; then
    LOG red "One or more report writes failed"
    exit 1
fi

if {
    echo
    echo "=== HEALTH SUMMARY ==="
    echo "Passed: $PASSED"
    echo "Failed: $FAILED"
    echo "Warnings: $WARNINGS"
    echo "Runtime: $RUNTIME seconds"
    echo "Status: $STATUS"
} >> "$REPORT"; then
    LOG green "Health report saved"
else
    LOG red "Report write failed"
    exit 1
fi

if [ "$FAILED" -gt 0 ]; then
    LOG red "STATUS: $STATUS"
elif [ "$WARNINGS" -gt 0 ]; then
    LOG yellow "STATUS: $STATUS"
else
    LOG green "STATUS: $STATUS"
fi

LOG "================================"
LOG "SlothSentry Pager by CyberSloth"
LOG "Assessment complete"
LOG "================================"

if [ "$FAILED" -gt 0 ]; then
    exit 1
fi

exit 0
