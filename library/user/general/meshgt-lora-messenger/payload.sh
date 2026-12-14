#!/bin/bash
# SPDX-License-Identifier: MIT
# Title: MeshGT LoRa Messenger
# Description: Native on-device Meshtastic and MeshCore messaging on the Pager.
# Author: Glytch
# Version: 1.0.1
# Category: general

export PATH="/usr/sbin:/usr/bin:/sbin:/bin:/mmc/bin:/mmc/sbin:/mmc/usr/bin:/mmc/usr/sbin${PATH:+:$PATH}"
export LC_ALL=C
umask 077
release=https://github.com/glytchtech/MeshGT/releases/latest/download
cache=/root/.meshgt-release
max_bundle=8388608
lock_dir=/var/lock/meshgt-release.lock
runtime_files=(payload.sh messages.txt assets/meshlink.ipk assets/VERSION assets/SHA256SUMS)

log() { printf 'MeshGT: %s\n' "$*" >&2; }
die() {
    log "$*"
    if command -v ERROR_DIALOG >/dev/null 2>&1 && command -v timeout >/dev/null 2>&1; then
        timeout 30 ERROR_DIALOG "MeshGT: $*" >/dev/null 2>&1 || :
    fi
    return 1
}
fetch() (
    # Bound both HTTP time/size and output written by older curl versions.
    set +o posix # Use Bash's 1 KiB file-limit blocks.
    ulimit -f "$(( ($3+1023)/1024 ))" || exit 1
    exec curl -q -fSsL --proto '=https' --proto-redir '=https' --max-redirs 5 \
        --connect-timeout 5 --max-time "$4" --max-filesize "$3" --output "$2" "$release/$1"
)
parse_manifest() {
    local bytes line pattern='^MESHGT_RELEASE 1 ([a-f0-9]{64}) ([1-9][0-9]{0,6})$'
    [ -f "$1" ] && [ ! -L "$1" ] && bytes=$(wc -c <"$1") && [ "$bytes" -le 96 ] || return 1
    IFS= read -r line <"$1" || return 1
    [[ "$line" =~ $pattern ]] && [ "$bytes" -eq "$((${#line}+1))" ] || return 1
    sha=${BASH_REMATCH[1]} size=${BASH_REMATCH[2]}
    [ "$size" -le "$max_bundle" ]
}
verify_bundle() {
    local actual
    [ -f "$1" ] && [ ! -L "$1" ] && [ "$(wc -c <"$1")" -eq "$size" ] || return 1
    actual=$(sha256sum <"$1") || return 1
    [ "${actual%% *}" = "$sha" ]
}
unpack_runtime() {
    local name limit prefix='general/Mesh GT'
    mkdir -p "$2/assets" || return 1
    # Copy named regular outputs only; never give an archive control over paths or permissions.
    for name in "${runtime_files[@]}"; do
        case "$name" in
            assets/meshlink.ipk) limit=$max_bundle ;;
            *) limit=65536 ;;
        esac
        ( set +o posix && ulimit -f "$(((limit+1023)/1024))" && exec tar -xOzf "$1" "$prefix/$name" ) >"$2/$name" || return 1
        [ -s "$2/$name" ] && [ "$(wc -c <"$2/$name")" -le "$limit" ] || return 1
    done
    bash -n "$2/payload.sh"
}
# A receipt is derived only from an archive whose SHA and length matched the
# release manifest. Read fixed names on every launch, including the script.
receipt() (
    cd -- "$1" && [ ! -L assets ] || return 1
    local file
    for file in "${runtime_files[@]}"; do [ -f "$file" ] && [ ! -L "$file" ] || return 1; done
    printf '%s %s\n' "$sha" "$size" && sha256sum "${runtime_files[@]}"
)
verified_runtime() {
    local dir="$cache/$sha.runtime" actual
    [ -d "$dir" ] && [ ! -L "$dir" ] && [ -f "$dir/receipt" ] && [ ! -L "$dir/receipt" ] &&
        [ "$(wc -c <"$dir/receipt")" -lt 1024 ] && actual=$(receipt "$dir") &&
        [ "$actual" = "$(<"$dir/receipt")" ]
}
prepare_work() {
    [ -n "$work" ] || work=$(mktemp -d "$cache/stage.XXXXXX")
}
stage_runtime() {
    local archive=$1 dir="$cache/$sha.runtime"
    verify_bundle "$archive" && prepare_work || return 1
    rm -rf -- "$work/runtime"
    unpack_runtime "$archive" "$work/runtime" &&
        receipt "$work/runtime" >"$work/runtime/receipt" || return 1
    # A corrupt derivative is replaced only after a complete verified rebuild.
    if [ -e "$dir" ] || [ -L "$dir" ]; then mv -- "$dir" "$work/damaged-$sha" || return 1; fi
    mv -- "$work/runtime" "$dir"
}
checked_recently() {
    local stamp ttl
    [ -f "$cache/checked" ] && [ ! -L "$cache/checked" ] &&
        read -r stamp ttl <"$cache/checked" &&
        [[ "$stamp" =~ ^[1-9][0-9]{0,9}$ ]] && [[ "$now" =~ ^[1-9][0-9]{0,9}$ ]] &&
        { [ "$ttl" = 86400 ] || [ "$ttl" = 3600 ]; } &&
        (( now >= stamp && now - stamp < ttl ))
}
mark_checked() {
    [ -n "$work" ] && printf '%s %s\n' "$now" "$1" >"$work/checked" &&
        mv -f -- "$work/checked" "$cache/checked"
}
matches_install() {
    local line version='' status='' info
    [ -d "$1" ] && [ ! -L "$1" ] && [ ! -L "$1/assets" ] &&
        [ -f "$1/assets/VERSION" ] && [ ! -L "$1/assets/VERSION" ] &&
        [ "$(wc -c <"$1/assets/VERSION")" -le 128 ] || return 1
    info=$(opkg status meshlink 2>/dev/null) || return 1
    while IFS= read -r line; do
        case "$line" in 'Version: '*) version=${line#Version: } ;; 'Status: '*) status=${line#Status: } ;; esac
    done <<< "$info"
    [[ "$status" = *' installed' ]] && [ -n "$version" ] && [ "$version" = "$(<"$1/assets/VERSION")" ]
}
publish_manifest() {
    # mv would otherwise follow a directory destination and report success
    # after nesting the manifest inside it. A regular malformed file is repairable.
    [ ! -L "$2" ] && { [ ! -e "$2" ] || [ -f "$2" ]; } && mv -f -- "$1" "$2"
}
forget_release() {
    rm -rf -- "$cache/$1.runtime" "$cache/$1.tar.gz"
}
cached_runtime() { verified_runtime || stage_runtime "$cache/$sha.tar.gz"; }
check_update() {
    local pointer=current victim='' new_dir=0
    fetch meshgt-release.txt "$work/remote" 512 10 && parse_manifest "$work/remote" || return 1
    [ "$sha" != "$selected" ] || return 0
    # Until the runtime is installed, keep the currently working release.
    if [ -n "$selected" ]; then pointer=pending; victim=$pending; fi
    [ -e "$cache/$sha.runtime" ] || [ -L "$cache/$sha.runtime" ] || new_dir=1
    cached_runtime || { fetch meshgt-pager-runtime.tar.gz "$work/bundle" "$max_bundle" 60 &&
        stage_runtime "$work/bundle"; } || return 1
    if ! publish_manifest "$work/remote" "$cache/$pointer"; then
        [ "$new_dir" != 1 ] || [ "$sha" = "$current" ] || [ "$sha" = "$pending" ] || forget_release "$sha"
        return 1
    fi
    [ -z "$victim" ] || [ "$victim" = "$sha" ] || [ "$victim" = "$selected" ] ||
        [ "$current" != "$selected" ] || forget_release "$victim"
    selected=$sha
}
clean() {
    [ -z "$work" ] || rm -rf -- "$work"
    [ "$shared_lock" = 0 ] || rm -f -- "$cache/lock"
    rmdir "$lock_dir" 2>/dev/null || :
}
# Some Pager firmware builds do not ship a standalone stat. Bash checks
# ownership; BusyBox ls supplies the mode without weakening the private cache.
private_cache() {
    local listing mode
    [ ! -L "$cache" ] && mkdir -p "$cache" && [ -d "$cache" ] && [ -O "$cache" ] || return 1
    listing=$(LC_ALL=C ls -ldn -- "$cache") || return 1
    read -r mode _ <<< "$listing"
    [ "$mode" = drwx------ ]
}
# Consent is scoped to this invocation and to first installation only.
# Do not fetch anything if the first-run confirmation is unavailable or declined.
confirm_first_install() {
    local answer
    command -v CONFIRMATION_DIALOG >/dev/null 2>&1 ||
        { die 'Pager confirmation dialog unavailable. No runtime downloaded.'; return 1; }
    answer=$(CONFIRMATION_DIALOG "$1") ||
        { die 'Pager confirmation dialog failed. No runtime downloaded.'; return 1; }
    case "$answer" in 1|"${DUCKYSCRIPT_USER_CONFIRMED:-CONFIRMED}") return 0 ;; *) return 2 ;; esac
}
main() (
    local required work='' sha='' size='' current='' pending='' selected='' child='' force=0 shared_lock=0
    local now path payload_dir custom package_info consent=0 reply question
    if [ "${1:-}" = --check-update ]; then force=1; shift; fi
    [ "$(id -u)" = 0 ] || { die 'Run from the Pager as root.'; return 1; }
    for required in sha256sum wc ls opkg; do
        command -v "$required" >/dev/null 2>&1 || { die "Missing command: $required."; return 1; }
    done
    private_cache ||
        { die 'Release cache is unavailable or has unsafe permissions.'; return 1; }
    mkdir "$lock_dir" 2>/dev/null || { die 'Mesh GT launcher lock unavailable. If interrupted, reboot before trying again.'; return 1; }
    trap clean EXIT
    trap '[ -z "$child" ] || { kill -TERM "$child" 2>/dev/null || :; wait "$child" || :; }; exit 130' HUP INT TERM

    # Old launchers mkdir this path. The empty file excludes them even when
    # they start later. Only one new launcher holds the volatile lock; it can
    # reuse an empty file left behind by a reboot without stealing an old lock.
    if [ ! -L "$cache/lock" ] && { { [ -f "$cache/lock" ] && [ ! -s "$cache/lock" ]; } ||
        { [ ! -e "$cache/lock" ] && (set -C; : >"$cache/lock") 2>/dev/null; }; }; then
        shared_lock=1
    else
        die 'Older launcher lock present. Check that the old payload has exited before clearing it.'
        return 1
    fi
    if parse_manifest "$cache/current"; then current=$sha; fi
    # Reconcile a completed install before using the previous cached app.
    if parse_manifest "$cache/pending"; then
        pending=$sha
        if matches_install "$cache/$sha.runtime" && verified_runtime; then
            selected=$sha
            if publish_manifest "$cache/pending" "$cache/current"; then
                [ -z "$current" ] || [ "$current" = "$sha" ] || forget_release "$current"
                current=$sha
                pending=''
            fi
        fi
    fi
    for path in "$cache"/stage.??????; do
        [ ! -d "$path" ] || rm -rf -- "$path" || return 1
    done
    if [ -z "$selected" ] && parse_manifest "$cache/current"; then
        if cached_runtime; then selected=$sha; fi
    fi
    if [ -n "$selected" ]; then rm -f -- "$cache/$selected.tar.gz"; fi

    package_info=$(opkg status meshlink 2>/dev/null) || :
    if [ -z "$package_info" ]; then
        question='Download and install MeshGT runtime from repo?'
        if [ -n "$selected" ] && [ "$force" = 0 ]; then question='Install the downloaded MeshGT runtime?'; fi
        reply=0
        confirm_first_install "$question" || reply=$?
        [ "$reply" != 2 ] || return 0
        [ "$reply" = 0 ] || return 1
        consent=1
    fi

    now=$(date +%s) || now=''
    if [ "$force" = 1 ] || [ -z "$selected" ] ||
        { [ "$consent" = 0 ] && ! checked_recently; }; then
        if prepare_work && check_update; then mark_checked 86400 || :
        else
            mark_checked 3600 || :
            [ -z "$selected" ] || log 'Update unavailable or failed verification; using the cached release.'
        fi
    fi
    [ -n "$selected" ] || { die 'No verified release available. Check internet access and cache space, then try again.'; return 1; }
    # Release compressed downloads and partial writes before the UI or opkg
    # needs space. Only a custom message overlay lasts for the session.
    if [ -n "$work" ]; then rm -rf -- "$work" || return 1; work=''; fi
    path="$cache/$selected.runtime"
    payload_dir="${_PAYLOAD_HOME:-${PAYLOAD_HOME:-${_payload_home:-${payload_home:-}}}}"
    [ -n "$payload_dir" ] || payload_dir=$(dirname -- "${BASH_SOURCE[0]}")
    [ ! -f "$payload_dir" ] || payload_dir=$(dirname -- "$payload_dir")
    custom="$payload_dir/messages.txt"
    payload_dir=$path
    if [ -f "$custom" ] && [ ! -L "$custom" ] && [ "$(wc -c <"$custom")" -le 65536 ]; then
        prepare_work && mkdir "$work/custom" && ln -s "$path/assets" "$work/custom/assets" &&
            cp "$custom" "$work/custom/messages.txt" || { die 'Cannot prepare custom canned messages. Check cache space.'; return 1; }
        payload_dir="$work/custom"
    fi
    MESHLINK_FIRST_INSTALL_APPROVED="$consent" MESHLINK_PAYLOAD_LIB_ONLY=0 MESHLINK_PAYLOAD_DIR="$payload_dir" \
        bash "$path/payload.sh" "$@" &
    child=$!
    wait "$child"
)
if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then main "$@"; fi
