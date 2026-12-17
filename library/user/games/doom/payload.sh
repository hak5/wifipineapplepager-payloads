#!/bin/bash
# Title: DOOM
# Description: DOOM for the Pager: every WAD that is on it, and deathmatch
# Author: @lmacken
# Version: 7.0
# Category: Games

# One payload for all of it. Every WAD in its wads/ folder is a game: the
# shareware one that comes in it, and any WAD copied there, whether
# anybody has heard of it or not:
#   scp sunlust.wad root@172.16.52.1:/root/payloads/user/games/doom/wads/
# It asks which one to play (LIST_PICKER, firmware 1.0.8 and later), and
# starts the engine on that one. Firmware without the list has nothing to
# ask with: there it starts the game that the file last-game names, which
# is the shareware game unless somebody has written another one's name
# from the list into it.
#
# Where this payload lives: the firmware says (1.0.9 and later), and it is
# installed here
PAYLOAD_DIR="/root/payloads/user/games/doom"
[ -n "$_PAYLOAD_HOME" ] && [ -f "$_PAYLOAD_HOME/doomgeneric" ] && PAYLOAD_DIR="$_PAYLOAD_HOME"
GAME_LOG="${TMPDIR:-/tmp}/doom.log"
ENGINE="$PAYLOAD_DIR/doomgeneric"
# What is changed on the game's "Pager extras" page (Options) is kept
# here, for every game.
EXTRAS="$PAYLOAD_DIR/extras.cfg"

# The picture: the view drawn straight into the panel's image, in the
# panel's own colours, with 64 light levels where DOOM has 32, fireballs
# and explosions see-through, and the lit parts of walls bright in the
# dark. Take the options out, last first, for DOOM's own picture.
LOOK="-direct -truelight -translucent -brightmaps"

# How the game gets the screen and the buttons. service: the Pager's own
# program is stopped for the game and started again after it, which takes
# a few seconds each way. ui: firmware 1.1.2 and later can lend them
# (UI_TAKEOVER) with the program still running, and has them back at once;
# but the program then dims the screen after a few seconds without a
# button, and later switches it off, and the game has the buttons. Seen
# on firmware 2.1.0: service until that is settled.
: "${TAKEOVER:=service}"

# Something is missing: a dialog where the firmware has one (1.0.8 and
# later), and a line in the payload's log in any case
fail() {
    LOG red "ERROR: $1"
    command -v ERROR_DIALOG >/dev/null 2>&1 && ERROR_DIALOG "DOOM: $1" >/dev/null 2>&1
    exit 1
}

cd "$PAYLOAD_DIR" || fail "$PAYLOAD_DIR not found"
[ -f "$ENGINE" ] || fail "doomgeneric not found"
chmod +x "$ENGINE"

# ---- the games that are here ---------------------------------------------

# The WADs: whatever is in wads/, and then any WAD beside the engine, where
# earlier releases kept the shareware one. (Of two files of one name,
# whatever case it is written in, the first counts: the one in wads/.)
WADS=()
HAVE=/
for W in "$PAYLOAD_DIR"/wads/*.[wW][aA][dD] "$PAYLOAD_DIR"/WADS/*.[wW][aA][dD] "$PAYLOAD_DIR"/*.[wW][aA][dD]; do
    [ -f "$W" ] || continue
    BASE=${W##*/}; BASE=${BASE,,}
    case "$HAVE" in *"/$BASE/"*) continue ;; esac
    HAVE="$HAVE$BASE/"
    WADS+=("$W")
done

# find_wad NAME...: the first of these (small letters) that is here, by
# whatever case its name is written in. (With the shell's own means: a
# program started for every comparison took seconds on the Pager.)
find_wad() {
    local name w base
    for name in "$@"; do
        for w in "${WADS[@]}"; do
            base=${w##*/}
            [ "${base,,}" = "$name" ] && { echo "$w"; return 0; }
        done
    done
    return 1
}

# wad_look WAD: what a WAD says about itself. Asked of its directory, the
# list of its lumps (sixteen bytes each: where the lump is, how long, its
# name), which its header says where to find and how long it is. Sets
#   W_MAPS   doom2: it has maps named MAP01 and so on; doom: E1M1 and so
#            on; none; or nothing, if that could not be told
#   W_TITLE  its name, and
#   W_IWAD   the game it goes on top of, where it has the lump in which
#            the WADs of the 2024 release say both (GAMECONF)
# (Looking through the whole file for "MAP01" took four seconds a WAD on
# the Pager, and a text in it could say MAP01 as well.)
wad_look() {
    local hdr n ofs dir conf pos size
    W_MAPS=; W_TITLE=; W_IWAD=
    hdr=$(hexdump -s 4 -n 8 -e '2/4 "%u "' "$1" 2>/dev/null)
    n=${hdr%% *}; ofs=${hdr#* }; ofs=${ofs%% *}
    case "$n" in ''|*[!0-9]*) n= ;; esac
    case "$ofs" in ''|*[!0-9]*) n= ;; esac
    if [ -z "$n" ]; then
        # (no hexdump here, or no header to speak of: the slow way)
        grep -a -q "MAP01" "$1" && W_MAPS=doom2
        return
    fi
    W_MAPS=none
    [ "$n" -gt 0 ] && [ "$n" -le 100000 ] || return
    # (a line a lump: where:how long:NAME, the name filled up with dots;
    # kept are the lines of maps and of GAMECONF)
    dir=$(hexdump -v -s "$ofs" -n $((n * 16)) -e '1/4 "%u:" 1/4 "%u:" 8/1 "%_p" "\n"' "$1" 2>/dev/null \
          | grep -e ':MAP[0-9][0-9]\.\.\.$' -e ':E[1-9]M[1-9]\.\.\.\.$' -e ':GAMECONF$')
    case "$dir" in
        *:MAP[0-9][0-9]...*) W_MAPS=doom2 ;;
        *:E[1-9]M[1-9]....*) W_MAPS=doom ;;
    esac
    case "$dir" in *:GAMECONF*) ;; *) return ;; esac
    conf=${dir%%:GAMECONF*}; conf=${conf##*$'\n'}
    pos=${conf%%:*}; size=${conf#*:}
    [ "$size" -gt 0 ] && [ "$size" -le 8192 ] || return
    conf=$(dd if="$1" bs=1 skip="$pos" count="$size" 2>/dev/null | tr -d '\r' | tr -c '\n -~' '?')
    W_TITLE=$(echo "$conf" | sed -n 's/.*"title"[[:space:]]*:[[:space:]]*"\([^"\\]*\)".*/\1/p' | head -n 1)
    W_TITLE=${W_TITLE:0:32}
    W_IWAD=$(echo "$conf" | sed -n 's/.*"iwad"[[:space:]]*:[[:space:]]*"\([^"\\/]*\)".*/\1/p' | head -n 1)
    W_IWAD=${W_IWAD,,}
}

# wad_name FILE: what a well-known WAD is called, by the name of its file
# in small letters without the .wad; sets NAMED, to nothing for a WAD that
# is not in this table. (A name, not a promise: some of these ask more of
# an engine than this one has.)
wad_name() {
    case "$1" in
        # games of their own
        freedoom1)  NAMED="Freedoom: Phase 1" ;;
        freedoom2)  NAMED="Freedoom: Phase 2" ;;
        freedm)     NAMED="FreeDM" ;;
        hacx)       NAMED="HacX" ;;
        chex)       NAMED="Chex Quest" ;;
        rekkrsa)    NAMED="REKKR" ;;
        id1)        NAMED="Legacy of Rust" ;;
        # for DOOM
        e1m4b)      NAMED="Phobos Mission Control" ;;
        e1m8b)      NAMED="Tech Gone Bad" ;;
        dtwid)      NAMED="Doom the Way id Did" ;;
        dtwid-le)   NAMED="DTWID: The Lost Episodes" ;;
        neis)       NAMED="No End in Sight" ;;
        2002ado)    NAMED="2002: A Doom Odyssey" ;;
        class_ep)   NAMED="Classic Episode" ;;
        dbimpact)   NAMED="Double Impact" ;;
        bgcomp)     NAMED="Base Ganymede" ;;
        fava)       NAMED="Fava Beans" ;;
        deathless)  NAMED="Deathless" ;;
        doomzero)   NAMED="Doom Zero" ;;
        rekkr)      NAMED="REKKR" ;;
        udino)      NAMED="Ultimate Doom in Name Only" ;;
        # for DOOM II
        av)         NAMED="Alien Vendetta" ;;
        hr)         NAMED="Hell Revealed" ;;
        hr2final)   NAMED="Hell Revealed II" ;;
        mm)         NAMED="Memento Mori" ;;
        mm2)        NAMED="Memento Mori II" ;;
        requiem)    NAMED="Requiem" ;;
        scythe)     NAMED="Scythe" ;;
        scythe2)    NAMED="Scythe 2" ;;
        scythex)    NAMED="Scythe X" ;;
        icarus)     NAMED="Icarus: Alien Vanguard" ;;
        eternal)    NAMED="Eternal Doom" ;;
        strain)     NAMED="STRAIN" ;;
        perdgate)   NAMED="Perdition's Gate" ;;
        hell2pay)   NAMED="Hell to Pay" ;;
        'tvr!')     NAMED="Revolution!" ;;
        darken)     NAMED="The Darkening" ;;
        darken2)    NAMED="The Darkening: Episode 2" ;;
        ksutra)     NAMED="Kama Sutra" ;;
        dv)         NAMED="Deus Vult" ;;
        dv2)        NAMED="Deus Vult II" ;;
        cchest)     NAMED="Community Chest" ;;
        cchest2)    NAMED="Community Chest 2" ;;
        cchest3)    NAMED="Community Chest 3" ;;
        cchest4)    NAMED="Community Chest 4" ;;
        pl2)        NAMED="Plutonia 2" ;;
        prcp)       NAMED="Plutonia Revisited" ;;
        tntr)       NAMED="TNT: Revilution" ;;
        d2twid)     NAMED="Doom 2 the Way id Did" ;;
        d2ino)      NAMED="Doom 2 in Name Only" ;;
        d2reload)   NAMED="Doom 2 Reloaded" ;;
        btsx_e1)    NAMED="Back to Saturn X: Episode 1" ;;
        sunlust)    NAMED="Sunlust" ;;
        sunder)     NAMED="Sunder" ;;
        eviternity) NAMED="Eviternity" ;;
        eviternity2|"eviternity ii") NAMED="Eviternity II" ;;
        aaliens)    NAMED="Ancient Aliens" ;;
        valiant)    NAMED="Valiant" ;;
        gd)         NAMED="Going Down" ;;
        sodfinal)   NAMED="Speed of Doom" ;;
        resurge)    NAMED="Resurgence" ;;
        epic)       NAMED="Epic" ;;
        epic2)      NAMED="Epic 2" ;;
        vanguard)   NAMED="Vanguard" ;;
        lunatic)    NAMED="Lunatic" ;;
        jenesis)    NAMED="Jenesis" ;;
        zone300)    NAMED="Zone 300" ;;
        wos)        NAMED="Whispers of Satan" ;;
        ur_final)   NAMED="Unholy Realms" ;;
        uacultra)   NAMED="UAC Ultra" ;;
        swtchrm)    NAMED="Switcheroom" ;;
        sid)        NAMED="Suspended in Dusk" ;;
        jpcp)       NAMED="Japanese Community Project" ;;
        h_phobia)   NAMED="Hadephobia" ;;
        struggle)   NAMED="Struggle: Antaresian Legacy" ;;
        nova)       NAMED="NOVA: The Birth" ;;
        hellbnd)    NAMED="Hellbound" ;;
        ndcp)       NAMED="NewDoom Community Project" ;;
        ndcp2)      NAMED="NewDoom Community Project II" ;;
        intercep)   NAMED="Interception" ;;
        intercep2)  NAMED="Interception II" ;;
        sd20x6)     NAMED="Stardate 20X6" ;;
        sd20x7)     NAMED="Stardate 20X7" ;;
        swtw)       NAMED="Swim with the Whales" ;;
        akeldama)   NAMED="Akeldama" ;;
        lostciv)    NAMED="Lost Civilization" ;;
        moonblood)  NAMED="Moonblood" ;;
        rush)       NAMED="Rush" ;;
        ozonia)     NAMED="Ozonia" ;;
        mutiny)     NAMED="Mutiny" ;;
        syringe)    NAMED="Syringe" ;;
        crusades)   NAMED="Crusades" ;;
        dmonfear)   NAMED="Demonfear" ;;
        10sector)   NAMED="10 Sectors" ;;
        1klinecp)   NAMED="1000 Line Community Project" ;;
        dwango5)    NAMED="DWANGO 5" ;;
        gothicdm)   NAMED="Gothic Deathmatches" ;;
        *)          NAMED= ;;
    esac
}

LABELS=(); IWADS=(); FLAGS=(); PWADS=()

# add_game LABEL IWAD [-file|-merge PWAD]
add_game() {
    LABELS+=("$1"); IWADS+=("$2"); FLAGS+=("$3"); PWADS+=("$4")
}

# The games everybody knows, by their names
SHAREWARE=$(find_wad doom1.wad) && add_game "DOOM (Shareware)" "$SHAREWARE"
ULTIMATE=$(find_wad doom.wad doomu.wad) && add_game "The Ultimate DOOM" "$ULTIMATE"
SIGIL=$(find_wad sigil.wad sigil_v1_23.wad sigil_v1_21.wad sigil_v1_2.wad)
SIGIL2=$(find_wad sigil2.wad sigil_ii_v1_0.wad sigil_ii_v1_1.wad)
# (both an episode of their own in New Game: the engine knows them. An
# add-on whose game is not here is in the list all the same, and says what
# it needs when it is picked.)
[ -n "$SIGIL" ] && add_game "SIGIL" "${ULTIMATE:-needs doom.wad}" -file "$SIGIL"
[ -n "$SIGIL2" ] && add_game "SIGIL II" "${ULTIMATE:-needs doom.wad}" -merge "$SIGIL2"
DOOM2=$(find_wad doom2.wad) && add_game "DOOM II" "$DOOM2"
NERVE=$(find_wad nerve.wad)
MASTER=$(find_wad masterlevels.wad)
[ -n "$NERVE" ] && add_game "No Rest for the Living" "${DOOM2:-needs doom2.wad}" -file "$NERVE"
[ -n "$MASTER" ] && add_game "Master Levels" "${DOOM2:-needs doom2.wad}" -file "$MASTER"
TNT=$(find_wad tnt.wad) && add_game "TNT: Evilution" "$TNT"
PLUTONIA=$(find_wad plutonia.wad) && add_game "Plutonia" "$PLUTONIA"

# Every other WAD. Its name in the list: what it calls itself (GAMECONF),
# else what a well-known WAD of that file name is called, else the name of
# its file. An IWAD is a game of its own; a PWAD goes on top of the game it
# names, else the one its maps are for (MAP01 and so on: DOOM II; else
# DOOM), and one that has no maps says so in the list: textures or sounds
# for other WADs, not a game. One whose game is not here is in the list
# all the same, and says what it needs when it is picked. (The shareware
# game is nobody's game here: the engine takes no add-on on it, as DOOM
# never did.)
for W in "${WADS[@]}"; do
    case "$W" in
        "$SHAREWARE"|"$ULTIMATE"|"$SIGIL"|"$SIGIL2"|"$DOOM2"|"$NERVE"|"$MASTER"|"$TNT"|"$PLUTONIA") continue ;;
    esac
    # (a second copy of one of those; the copies of SIGIL made for engines
    # that know four episodes)
    NAME=${W##*/}
    case "${NAME,,}" in
        doom1.wad|doom.wad|doomu.wad|doom2.wad|tnt.wad|plutonia.wad|nerve.wad|masterlevels.wad) continue ;;
        sigil.wad|sigil2.wad|sigil_v1_*.wad|sigil_ii_v1_*.wad|*compat*) continue ;;
    esac
    NAME=${NAME%.*}
    KIND=$(head -c 4 "$W")
    case "$KIND" in IWAD|PWAD) ;; *) continue ;; esac
    wad_look "$W"
    wad_name "${NAME,,}"
    TITLE=${W_TITLE:-${NAMED:-$NAME}}
    [ "$KIND" = PWAD ] && [ "$W_MAPS" = none ] && TITLE="$TITLE (no maps)"
    # (two that are called the same are told apart by their files)
    for L in "${LABELS[@]}"; do [ "$L" = "$TITLE" ] && { TITLE="$TITLE ($NAME)"; break; }; done
    if [ "$KIND" = IWAD ]; then
        add_game "$TITLE" "$W"
    elif [ -n "$W_IWAD" ]; then
        BASE=$(find_wad "$W_IWAD") || BASE="needs $W_IWAD"
        add_game "$TITLE" "$BASE" -file "$W"
    elif [ "$W_MAPS" = doom2 ]; then
        add_game "$TITLE" "${DOOM2:-needs doom2.wad}" -file "$W"
    else
        add_game "$TITLE" "${ULTIMATE:-needs doom.wad}" -file "$W"
    fi
done

[ ${#LABELS[@]} -gt 0 ] || fail "No WAD in $PAYLOAD_DIR/wads"

# The list in the order of the alphabet, whatever the case of a name.
# (Sorted as bytes, so that it is the same list on the Pager as anywhere
# else.)
ORDER=$(for N in "${!LABELS[@]}"; do
            KEY=${LABELS[$N],,}
            printf '%s\t%s\n' "${KEY//$'\t'/ }" "$N"
        done | LC_ALL=C sort | cut -f 2)
SORTED_LABELS=(); SORTED_IWADS=(); SORTED_FLAGS=(); SORTED_PWADS=()
for N in $ORDER; do
    SORTED_LABELS+=("${LABELS[$N]}"); SORTED_IWADS+=("${IWADS[$N]}")
    SORTED_FLAGS+=("${FLAGS[$N]}"); SORTED_PWADS+=("${PWADS[$N]}")
done
LABELS=("${SORTED_LABELS[@]}"); IWADS=("${SORTED_IWADS[@]}")
FLAGS=("${SORTED_FLAGS[@]}"); PWADS=("${SORTED_PWADS[@]}")

# deathmatch, which is not a WAD, after the last of them: it is played on
# the shareware maps, which everybody has
DEATHMATCH="Deathmatch (online)"
[ -n "$SHAREWARE" ] && LABELS+=("$DEATHMATCH")

# ---- which one -----------------------------------------------------------

# Without a list to pick from: the game that last-game names (the one
# picked last, where there has been a list), else the game that is always
# there
LAST_FILE="$PAYLOAD_DIR/last-game"
CHOICE=${LABELS[0]}
[ -n "$SHAREWARE" ] && CHOICE="DOOM (Shareware)"
LAST=$(cat "$LAST_FILE" 2>/dev/null)
for L in "${LABELS[@]}"; do [ "$L" = "$LAST" ] && CHOICE=$L; done

if [ ${#LABELS[@]} -gt 1 ] && command -v LIST_PICKER >/dev/null 2>&1; then
    # (The option named last is the one the picker comes up on, and the
    # Pager shows that one on top of the list, whatever its place: seen on
    # firmware 2.1.0 with the game played last. So it is the first, and
    # the list is seen in its order. Backed out of: nothing is started.)
    PICKED=$(LIST_PICKER "DOOM" "${LABELS[@]}" "${LABELS[0]}") || exit 0
    for L in "${LABELS[@]}"; do [ "$L" = "$PICKED" ] && CHOICE=$L; done
fi
echo "$CHOICE" > "$LAST_FILE" 2>/dev/null

if [ "$CHOICE" = "$DEATHMATCH" ]; then
    # ---- deathmatch: who, and how to find the others ----
    CONFIG_FILE="$PAYLOAD_DIR/server.conf"
    [ -f "$CONFIG_FILE" ] && source "$CONFIG_FILE"
    : "${PLAYER_NAME:=Pager}"
    : "${CONNECTION_MODE:=automatch}"
    : "${SERVER_IP:=64.227.99.100}"
    : "${SERVER_PORT:=2342}"
    : "${MAP:=E1M1}"
    : "${TIMELIMIT:=10}"

    NEW=$(TEXT_PICKER "Player Name" "$PLAYER_NAME")
    [ -n "$NEW" ] && PLAYER_NAME="$NEW"

    if command -v LIST_PICKER >/dev/null 2>&1; then
        case "$CONNECTION_MODE" in
            browse) HOW="Browse servers" ;;
            direct) HOW="Direct connect" ;;
            *)      HOW="Find a match" ;;
        esac
        HOW=$(LIST_PICKER "Deathmatch" "Find a match" "Browse servers" "Direct connect" "$HOW") || exit 0
    else
        HOW=$(NUMBER_PICKER "1=Auto 2=Browse 3=Direct" "1")
    fi
    case "$HOW" in
        2|"Browse servers") CONNECTION_MODE="browse" ;;
        3|"Direct connect") CONNECTION_MODE="direct" ;;
        *)                  CONNECTION_MODE="automatch" ;;
    esac

    if [ "$CONNECTION_MODE" = "direct" ]; then
        NEW=$(IP_PICKER "Server IP" "$SERVER_IP")
        [ -n "$NEW" ] && SERVER_IP="$NEW"
    fi

    cat > "$CONFIG_FILE" << EOF
PLAYER_NAME="$PLAYER_NAME"
CONNECTION_MODE="$CONNECTION_MODE"
SERVER_IP="$SERVER_IP"
SERVER_PORT="$SERVER_PORT"
MAP="$MAP"
TIMELIMIT="$TIMELIMIT"
EOF

    # Parse map (E1M4 -> 1 4)
    EPISODE=$(echo "$MAP" | sed -n 's/^E\([0-9]\)M[0-9]$/\1/p')
    MAP_NUM=$(echo "$MAP" | sed -n 's/^E[0-9]M\([0-9]\)$/\1/p')
    [ -z "$EPISODE" ] && EPISODE=1
    [ -z "$MAP_NUM" ] && MAP_NUM=1

    # -altdeath: items respawn after 30 sec; -skill 3: normal damage
    ARGS=(-iwad "$SHAREWARE" -name "$PLAYER_NAME" -warp "$EPISODE" "$MAP_NUM"
          -altdeath -skill 3 -nomonsters -features "$EXTRAS")
    [ "$TIMELIMIT" -gt 0 ] 2>/dev/null && ARGS+=(-timer "$TIMELIMIT")
    case "$CONNECTION_MODE" in
        browse) ARGS+=(-browse) ;;
        direct) ARGS+=(-connect "$SERVER_IP:$SERVER_PORT") ;;
        *)      ARGS+=(-automatch) ;;
    esac
    WAITING="Connecting..."
else
    # ---- a game: its WADs, and where its saves are kept ----
    for N in "${!LABELS[@]}"; do [ "${LABELS[$N]}" = "$CHOICE" ] && break; done
    IWAD=${IWADS[$N]}; PWAD=${PWADS[$N]}
    case "$IWAD" in "needs "*) fail "$CHOICE $IWAD, which is not in wads/" ;; esac

    # Every game has a folder of saves of its own under saves/; only the
    # shareware game saves beside the engine, as it always has.
    SAVES=
    if [ "$IWAD" != "$SHAREWARE" ] || [ -n "$PWAD" ]; then
        NAME=${PWAD:-$IWAD}; NAME=${NAME##*/}; NAME=${NAME%.*}; NAME=${NAME,,}
        SAVES="$PAYLOAD_DIR/saves/$NAME"
        mkdir -p "$SAVES"
    fi

    ARGS=(-iwad "$IWAD")
    [ -n "$PWAD" ] && ARGS+=("${FLAGS[$N]}" "$PWAD")
    [ -n "$SAVES" ] && ARGS+=(-savedir "$SAVES")
    ARGS+=(-features "$EXTRAS")
    WAITING="Loading DOOM..."

    # Display controls (single LOG for faster rendering)
    LOG "$CHOICE

D-pad=Move  Red=Fire  Power=Weapon
Green+Up=Use  Green+L/R=Strafe
Green+Pwr=Save  Red+Pwr=Load
Red+Green=Menu

Press any button to start..."
    WAIT_FOR_INPUT >/dev/null 2>&1
fi

# Firmware that cannot hand its screen over takes a few seconds to stop its
# program: a spinner for that time (it goes with the program)
{ [ "$TAKEOVER" != service ] && command -v UI_TAKEOVER >/dev/null 2>&1; } \
    || START_SPINNER "$WAITING" >/dev/null 2>&1

# >>> the screen, the buttons and the buzzer go to the game (tools/pager-lib.sh) >>>
# Firmware 1.1.2 and later hand the screen and the buttons to a payload
# (UI_TAKEOVER) and take them back (UI_RELEASE) with the Pager's own
# program still running: nothing has to start again after the game, the
# log and the dialogs work the moment it ends, and the web interface stays
# up throughout. On older firmware, or if the Pager says no, its program
# is stopped for the game and started again after it. Bluetooth and
# PineAP's scanning stop for the game either way: it shares one small
# processor with them.
#
# (INITD: where the services' scripts are. The tests put stand-ins there.)
: "${INITD:=/etc/init.d}"

# the D-pad lights as they are now, to put back afterwards
LEDS=$(for f in /sys/class/leds/*-led-*/brightness; do [ -f "$f" ] && echo "$f=$(cat "$f")"; done)
TOOK=

# However this script ends from here on, the Pager gets its screen and its
# services back, the motor is off and the lights are as they were. (bash
# acts on a signal only once the game has ended: to stop a game that
# hangs, kill the game.)
restore() {
    trap - EXIT
    { echo 0 > /sys/class/gpio/vibrator/value; } 2>/dev/null
    for kv in $LEDS; do { echo "${kv##*=}" > "${kv%=*}"; } 2>/dev/null; done
    if [ "$TOOK" = ui ]; then
        PINEAPPLE_PINEAPD_RESPAWN on >/dev/null 2>&1
        # (should the Pager's program not answer, starting it again gives
        # the screen back as well)
        UI_RELEASE >/dev/null 2>&1 || "$INITD/pineapplepager" restart 2>/dev/null
    elif [ "$TOOK" = service ]; then
        "$INITD/php8-fpm" start 2>/dev/null &
        "$INITD/nginx" start 2>/dev/null &
        "$INITD/pineapplepager" start 2>/dev/null &
        "$INITD/pineapd" start 2>/dev/null &
    fi
    "$INITD/bluetoothd" start 2>/dev/null &
    TOOK=
}
trap restore EXIT
trap 'exit 1' HUP INT TERM

"$INITD/bluetoothd" stop 2>/dev/null
# (TAKEOVER=service, set ahead of these lines: the Pager's program is
# stopped also where it could lend its screen. Lent, it keeps its idle
# timers running and sees no buttons, the game having them: it dims the
# screen after dim_timeout and switches it off after lcd_timeout.)
if [ "${TAKEOVER:-ui}" != service ] && command -v UI_TAKEOVER >/dev/null 2>&1 && UI_TAKEOVER >/dev/null 2>&1; then
    TOOK=ui
    PINEAPPLE_PINEAPD_STOP >/dev/null 2>&1
else
    TOOK=service
    # (the web interface of firmware 1.x; 2.0 and later have neither)
    "$INITD/php8-fpm" stop 2>/dev/null
    "$INITD/nginx" stop 2>/dev/null
    "$INITD/pineapplepager" stop 2>/dev/null
    "$INITD/pineapd" stop 2>/dev/null
fi
sleep 0.5
# <<< from here on the Pager gets them back however this ends <<<
# The Pager's own program dims the screen when no button has been pressed
# for a while, and later switches it off (dim_timeout and lcd_timeout of
# its settings). Under a takeover it is still running and sees no buttons:
# the game has them. So while the game runs the light is put back if it
# changes. (Seen on firmware 2.1.0: it does dim a screen it has lent, after
# 15 seconds, and the light comes back a moment late each time.)
BL=/sys/class/backlight/backlight_pwm
KEEPER=
if [ "$TOOK" = ui ] && [ -r "$BL/brightness" ]; then
    BRIGHT=$(cat "$BL/brightness")
    ( while sleep 2 && kill -0 $$ 2>/dev/null; do
          [ "$(cat "$BL/brightness")" = "$BRIGHT" ] || echo "$BRIGHT" > "$BL/brightness"
          [ "$(cat "$BL/bl_power" 2>/dev/null)" = 0 ] || echo 0 > "$BL/bl_power"
      done ) >/dev/null 2>&1 &
    KEEPER=$!
fi

# Run DOOM. Sound effects and music play through the buzzer.
"$ENGINE" "${ARGS[@]}" $LOOK >"$GAME_LOG" 2>&1
RC=$?
[ -n "$KEEPER" ] && kill "$KEEPER" 2>/dev/null

HOW=$TOOK
restore
if [ "$HOW" = ui ]; then
    # The Pager's program never left: it can say how the game ended.
    if [ $RC = 0 ]; then
        LOG "DOOM exited."
    else
        LOG red "DOOM stopped (exit $RC): $(tail -n 1 "$GAME_LOG")"
        ERROR_DIALOG "DOOM stopped: $(tail -n 1 "$GAME_LOG")" >/dev/null 2>&1
    fi
else
    LOG "DOOM exited. Press any button..."
    WAIT_FOR_INPUT >/dev/null 2>&1
fi
