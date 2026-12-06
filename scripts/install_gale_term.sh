#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Install gale-term on a unit's Linux console (tty1), run from munin over ssh.
#
#   scripts/install_gale_term.sh HOST [options]
#   scripts/install_gale_term.sh HOST --remove-core [--root DIR --local] [--no-systemctl]
#   scripts/install_gale_term.sh HOST --uninstall [--root DIR --local] [--no-systemctl]
#   scripts/install_gale_term.sh --help
#
# gale-term is frozen: the gale-web kiosk took tty1 (docs/gale-kiosk.md). Every mode (an
# install, --remove-core, --uninstall) refuses, before anything is changed, on a host
#   - where gale-kiosk.service is there (/etc/systemd/system/gale-kiosk.service): it
#     restarts getty@tty1, which stops the kiosk, and --uninstall removes the core's unit;
#     scripts/install_gale_kiosk.sh HOST --uninstall gives tty1 back to gale-term's getty;
#   - where appliance-core's unit was written by scripts/install_core.sh (its unit says
#     so): this installer would replace that core with its own, or stop it and remove its
#     unit (--remove-core, --uninstall). That core is install_core.sh's to change.
#
# What it does on HOST (the ssh login user's home is ~):
#   ~/gale-term/            gale_term.py gale_ctl.py gale_msg.py lqa_db.py gale_key.py
#                           cat_guard.py radio_mode.py services.py gale_voice.py,
#                           from this repo's HEAD
#                           (git archive: uncommitted edits are not sent);
#                           ~/gale-term/DEPLOYED_COMMIT records the commit. gale-term
#                           imports gale_key.py (which imports radio_mode.py, the radio's
#                           DIG mode, and services.py, the service tables' loader; without
#                           either beside it gale-term does not start) for the gale-key
#                           service's socket paths and limits, and
#                           runs it only as `gale-key --unkey`, the unkey fallback: Send's
#                           k keys through the gale-key service, never by running it.
#                           No CAT writer ships: only the station controller writes CAT
#                           (docs/station-controller.md). gale_voice.py is the Voice view's coder
#   ~/gale-term/prev/YYYYmmddTHHMMSSZ/
#                           what this run replaces (tools, DEPLOYED_COMMIT, the drop-in,
#                           gale-tx and m110a_tx_file, the core's files and unit), same
#                           names, in a new directory each run (-2, -3 when the second is
#                           taken). No earlier backup is overwritten or removed
#   ~/.local/bin/gale-tx    tools/gale_tx.py
#   ~/.local/lib/greybeard-ale/m110a_tx_file
#                           built here on munin from third_party/m110-modem at this repo's
#                           HEAD, or from --modem (as tools/m110a_tx/build.sh does, no
#                           -march=native), then copied
#   ~/.local/lib/greybeard-ale/codec2-1.2.0-2build1/
#                           Codec2's c2enc and c2dec, with libcodec2.so.1.2, for the Voice
#                           view: Ubuntu noble's codec2 and libcodec2-1.2 1.2.0-2build1
#                           amd64 packages, fetched here with apt-get download (or taken
#                           from --codec2-debs), checked against the SHA256 in this script
#                           and unpacked with dpkg-deb -x, as docs/gale-voice.md's tests
#                           ran them. apt installs nothing on HOST. The drop-in sets
#                           GALE_CODEC2_ROOT to it. One already there with the same files
#                           is left; one with other files is moved aside (.prev-<UTC>)
#   /etc/systemd/system/getty@tty1.service.d/gale-term.conf
#                           a drop-in that replaces the tty1 login with gale-term as the
#                           ssh user: TERM=linux, Nice=10, Restart=always (needs sudo -n)
#
# With --core DIR, the MARS message core (appliance-core) as well:
#   ~/.local/lib/greybeard-ale/appliance-core
#                           built here on munin from DIR's src/appliance-core at
#                           --core-ref (committed files only, Release, no -march=native),
#                           then copied; its commit goes into DEPLOYED_COMMIT as core=, and
#                           into appliance-core.DEPLOYED beside the core (with the
#                           binary's sha256), the record scripts/install_core.sh writes and
#                           reads: a later install_core.sh with no --core-ref builds that
#                           commit, never an older one
#   ~/.local/lib/greybeard-ale/appliance-core-launch, appliance.conf.default
#                           the launcher (below) and the first settings file
#   /etc/systemd/system/appliance-core.service (+ multi-user.target.wants link)
#                           a system unit run as the ssh user: User=, Nice=10,
#                           CPUQuota=25%, Restart=on-failure. It has no After, Wants or
#                           Requires on ale-scan or ale-engine-link: those are user units
#                           and the core does not need them running
#   gale-term gets --core-port 4100 (or --core-port N), and the core listens on
#   127.0.0.1:N only.
# The core's data is under --dir: DIR/core (the store, its outbox DIR/core/outbox), the
# captures it watches (DIR/captures, made at start), its one settings file
# DIR/appliance.conf (copied from appliance.conf.default at the first start, never
# overwritten) and DIR/core.json (its state). The launcher puts the core's places on its
# command line, which wins over the file: --db-dir, --captures, --outbox, --api-port,
# --link-socket (gale-term's --control) and the way a message leaves.
# How a message leaves is scripts/install_core.sh's own function (core_link), so the two
# installers start the same core on the same route. A core that has the station controller's
# link (its --help lists --controller-sis-dir) is started with --link controller,
# --controller-sis-dir /run/gale-rx and --controller-socket /run/gale-rx/control.sock, and no
# --tx-cmd: it hands each frame to the station controller (gale-rx) over STANAG 5066 SIS and
# never talks to gale-key (roadmap #18, D11; docs/station-controller.md). The run then
# refuses, before anything is changed, when DIR/appliance.conf sets gale-key-socket or
# controller-socket, or when the controller's settings
# (~/.local/share/greybeard-ale/private/rx-sched/gale-rx.conf) name another core-unit; and,
# once the core is active, it adds core-unit = appliance-core.service to those settings when
# they name none (gale-rx reads it at its next start; this installer does not restart it).
# A run that leaves the send path dead says so in its last line, "SEND PATH NOT LIVE until
# gale-rx is restarted": when it added core-unit, or when HOST has no station controller.
# --no-controller keeps such a core on the burst path instead, for a practice or test stand.
# A core from before the link is started with --tx-cmd (~/.local/bin/gale-tx), as before.
# With either, the run refuses when the installed appliance-core no longer takes
# DIR/appliance.conf. A file that
# sets tx-cmd, tx-arg or advisor, or the transmit route (link, s5066-peers, s5066-port,
# s5066-sap, s5066-ttl, s5066-confirm, s5066-broadcast, appa-port), is "bad settings"
# and the core is not started: the installer fixes the route. The
# station is `station` in the file, else the first address in DIR/own_address.txt
# (gale-term's own address, which --own-address writes); with neither, the launcher
# stays active in a "no station" state (systemctl status appliance-core, DIR/core.json)
# and starts nothing, and an install with --core refuses before it begins. A core without
# the link sends only by gale-tx writing a WAV into its own outbox: nothing here reads,
# plays or forwards that outbox, and nothing here keys a radio.
#
# Before it changes anything on HOST it refuses when: sudo -n fails; HOST is not x86_64
# (unless --no-codec2); with --core or
# --own-address, the --dir directory is missing; --own-address meets a different
# own_address.txt; with --core, the ssh user has a user unit appliance-core, the port is
# held by anything but this installer's own appliance-core, or there is no station
# (--own-address, own_address.txt, or station in DIR/appliance.conf). It checks the staged
# gale_term.py with --once (to /dev/null, rc 0); gale_key.py and gale_voice.py with --help,
# which opens no port and no sound device; the staged Codec2, with gale_voice.py encoding
# and decoding 0.2 s of silence; and, with --core, the staged
# appliance-core --check on HOST, and that the staged appliance-core takes
# DIR/appliance.conf. Then, in this order: the backup; the own address; the
# core (files, unit, daemon-reload, restart appliance-core, wait up to 20 s for
# 127.0.0.1:PORT to accept a connection, is-active); gale-term's files, gale-tx,
# m110a_tx_file and Codec2; gale-tx once into a scratch directory; gale_voice.py encoding and
# decoding 0.2 s of silence with the installed Codec2; the drop-in, --once in place,
# daemon-reload and restart getty@tty1. When the core fails, it prints the last 20
# lines of appliance-core's journal and stops: tty1's gale-term, its files and its
# drop-in are left as they were. It restarts appliance-core and getty@tty1 and nothing
# else. It reads ale-scan and ale-engine-link (systemctl --user is-active) before and
# after, and fails when one that was active is not; it never starts, stops, restarts or
# reloads them or the user manager.
#
# Options (paths on HOST; a leading ~/ is HOST's home):
#   --dir DIR          gale-term --dir            (default ~/greybeard-ale/local)
#   --gps PATH         gale-term --gps            (default ~/gps-pps/out/status.json)
#   --control PATH     gale-term --control        (default /run/user/UID/ale-scan.sock,
#                                                  UID of the ssh user)
#   --core-port N      gale-term --core-port N    (default: 4100 with --core, else not
#                                                  given and the core is off)
#   --core DIR         phoenix_nest_mars checkout on munin: install the message core
#   --core-ref REF     its commit to build        (default HEAD)
#   --no-controller    with --core: do not give the core the station controller's link,
#                      although it has it; it keeps the burst path (--tx-cmd), for a
#                      practice or test stand with no controller
#   --own-address ADDR the station's own ALE address (A-Z 0-9, at most 15): writes
#                      DIR/own_address.txt (ADDR on its own line) when that file is
#                      absent. A file there that says anything else is not
#                      overwritten: the run stops before anything is changed
#   --modem DIR        build the modem from this tree instead of from this repo's
#                                                 third_party/m110-modem at HEAD (default)
#   --build-dir DIR    munin build directory      (default ~/.cache/greybeard-ale/gale-term-build)
#   --no-tx            install neither gale-tx nor m110a_tx_file, and build neither
#   --codec2-debs DIR  take codec2_1.2.0-2build1_amd64.deb and libcodec2-1.2_1.2.0-
#                      2build1_amd64.deb from DIR (default: apt-get download into
#                      --build-dir). HOST must be x86_64
#   --no-codec2        install no Codec2 and set no GALE_CODEC2_ROOT: the Voice view
#                      says "Codec2 not found" unless c2enc and c2dec are on HOST's PATH
#   --remove-core      stop and disable appliance-core, remove its unit and link, rewrite
#                      the drop-in without --core-port (both backed up first), restart
#                      getty@tty1; the core's program and data stay
#   --uninstall        the same for the core, and remove the drop-in instead, which
#                      brings the login back; ~/gale-term, gale-tx, m110a_tx_file, Codec2,
#                      the core's program and its data stay
#                      Both take core-unit = appliance-core.service out of the station
#                      controller's gale-rx.conf, last, so the controller is not left
#                      naming a unit that is gone (scripts/install_core.sh, controller_forget)
# Test options:
#   --root DIR         prefix every HOST path with DIR (the drop-in's paths too), and
#                      write /etc under DIR without sudo
#   --no-systemctl     run no systemctl command on HOST
#   --local            run the HOST side with bash on this machine, not over ssh
#                      (needs --root)
#   GALE_CORE_WAIT_S   seconds to wait for the core's port (default 20)
set -euo pipefail

usage() { sed -n '3,/^set -euo/{/^set -euo/d;s/^# \{0,1\}//;p}' "$0"; }

HOST= ROOT= LOCAL= NO_SYSTEMCTL= NO_TX= NO_CODEC2= CODEC2_DEBS= UNINSTALL= CORE_PORT= CORE_DIR= CORE_REF=HEAD CORE_COMMIT= OWN_ADDR= OWN_SET= REMOVE_CORE=
NO_CONTROLLER=
OPT_DIR='~/greybeard-ale/local' OPT_GPS='~/gps-pps/out/status.json' OPT_CONTROL=
MODEM=
BUILD=$HOME/.cache/greybeard-ale/gale-term-build
while [ $# -gt 0 ]; do
  case $1 in
    -h|--help) usage; exit 0 ;;
    --dir) OPT_DIR=$2; shift 2 ;;
    --gps) OPT_GPS=$2; shift 2 ;;
    --control) OPT_CONTROL=$2; shift 2 ;;
    --core-port) CORE_PORT=$2; shift 2 ;;
    --core) CORE_DIR=$2; shift 2 ;;
    --core-ref) CORE_REF=$2; shift 2 ;;
    --no-controller) NO_CONTROLLER=1; shift ;;
    --own-address) OWN_ADDR=$2; OWN_SET=1; shift 2 ;;
    --modem) MODEM=$2; shift 2 ;;
    --build-dir) BUILD=$2; shift 2 ;;
    --no-tx) NO_TX=1; shift ;;
    --codec2-debs) CODEC2_DEBS=$2; shift 2 ;;
    --no-codec2) NO_CODEC2=1; shift ;;
    --uninstall) UNINSTALL=1; shift ;;
    --remove-core) REMOVE_CORE=1; shift ;;
    --root) ROOT=$2; shift 2 ;;
    --no-systemctl) NO_SYSTEMCTL=1; shift ;;
    --local) LOCAL=1; shift ;;
    -*) echo "unknown option $1 (see --help)" >&2; exit 2 ;;
    *) [ -z "$HOST" ] || { echo "one HOST only" >&2; exit 2; }; HOST=$1; shift ;;
  esac
done
[ -n "$HOST" ] || { echo "usage: install_gale_term.sh HOST [options] (see --help)" >&2; exit 2; }
[ -z "$LOCAL" ] || [ -n "$ROOT" ] || { echo "--local needs --root" >&2; exit 2; }
if [ -n "$ROOT" ]; then
  case $ROOT in /*) ;; *) echo "--root must be absolute" >&2; exit 2 ;; esac
  ROOT=${ROOT%/}
fi
[ -z "$UNINSTALL" ] || [ -z "$REMOVE_CORE" ] || { echo "--uninstall or --remove-core, not both" >&2; exit 2; }
[ -z "$NO_CODEC2" ] || [ -z "$CODEC2_DEBS" ] || { echo "--codec2-debs or --no-codec2, not both" >&2; exit 2; }
if [ -n "$UNINSTALL$REMOVE_CORE" ] && [ -n "$CODEC2_DEBS" ]; then
  echo "--codec2-debs is for an install, not --uninstall or --remove-core" >&2; exit 2
fi
if [ -n "$CODEC2_DEBS" ]; then
  [ -d "$CODEC2_DEBS" ] || { echo "--codec2-debs: no directory $CODEC2_DEBS" >&2; exit 2; }
  CODEC2_DEBS=$(cd "$CODEC2_DEBS" && pwd)
fi
if [ -n "$UNINSTALL$REMOVE_CORE" ] && [ -n "$CORE_DIR$OWN_SET" ]; then
  echo "--core and --own-address are for an install, not --uninstall or --remove-core" >&2; exit 2
fi
[ -z "$NO_CONTROLLER" ] || [ -n "$CORE_DIR" ] || { echo "--no-controller is for an install with --core" >&2; exit 2; }
if [ -n "$CORE_DIR" ]; then
  [ -f "$CORE_DIR/src/appliance-core/CMakeLists.txt" ] \
    || { echo "--core: no src/appliance-core in $CORE_DIR (a phoenix_nest_mars checkout)" >&2; exit 2; }
  CORE_COMMIT=$(git -C "$CORE_DIR" rev-parse --verify -q "$CORE_REF^{commit}") \
    || { echo "--core: no commit $CORE_REF in $CORE_DIR" >&2; exit 2; }
  [ -n "$CORE_PORT" ] || CORE_PORT=4100
fi
if [ -n "$OWN_SET" ]; then
  # Under LC_ALL=C: in other locales [A-Z] can match letters outside ASCII.
  (LC_ALL=C; [[ $OWN_ADDR =~ ^[A-Z0-9]{1,15}$ ]]) \
    || { echo "--own-address must be an ALE address: A-Z and 0-9, 1 to 15 characters" >&2; exit 2; }
fi
if [ -n "$CORE_PORT" ]; then
  case $CORE_PORT in ''|*[!0-9]*) echo "--core-port must be a number" >&2; exit 2 ;; esac
fi

REPO=$(cd "$(dirname "$0")/.." && pwd)
# Every tools/ module that one of these imports is in this list (tests/test_install_gale_term.py
# checks it): ~/gale-term holds these files and no other module.
TOOLS=(gale_term.py gale_ctl.py gale_msg.py lqa_db.py gale_key.py cat_guard.py radio_mode.py services.py gale_voice.py)
# Codec2 for the Voice view (gale_voice.py): Ubuntu noble's packages, pinned by version and
# SHA256 (apt's index for noble/universe amd64, as read on munin 2026-11-23). Only c2enc,
# c2dec, the library and the two copyright files are installed.
CODEC2_VER=1.2.0-2build1
CODEC2_PKGS=(codec2 libcodec2-1.2)
declare -A CODEC2_SHA=(
  [codec2]=f0451cae1f1b832577cafc8b4271e59152bad85d5e1e99f67e5fd37595ad1cca
  [libcodec2-1.2]=675a16e7260cc6773a325b9688c29f29fb7089f5780bc5360154ed6136d6331b
)
CODEC2_FILES=(usr/bin/c2enc usr/bin/c2dec usr/lib/x86_64-linux-gnu/libcodec2.so.1.2
              usr/share/doc/codec2/copyright usr/share/doc/libcodec2-1.2/copyright SOURCE)

# R, q, say, die, host_facts, hp, backup and the message core's stage: scripts/install_core.sh,
# one copy of each, sourced here.
PROG=install_gale_term
# shellcheck source=install_core.sh
. "$REPO/scripts/install_core.sh"

host_facts
[ -n "$OPT_CONTROL" ] || OPT_CONTROL=/run/user/$RUID/ale-scan.sock
GT=$(hp '~/gale-term')
PREV=$GT/prev
BIN=$(hp '~/.local/bin')
LIB=$(hp '~/.local/lib/greybeard-ale')
C2DIR=$LIB/codec2-$CODEC2_VER
DROPDIR=$ROOT/etc/systemd/system/getty@tty1.service.d
DROPIN=$DROPDIR/gale-term.conf
UNITDIR=$ROOT/etc/systemd/system
CORE_UNIT=$UNITDIR/appliance-core.service
CORE_WANTS=$UNITDIR/multi-user.target.wants/appliance-core.service
DATA=$(hp "$OPT_DIR")
# The station controller, where install_core.sh looks for it by default (core_link).
CTL_DIR=$(hp "$CTL_DIR_DEF")
CTL_CONF=$(hp "$CTL_CONF_DEF")
if [ -n "$ROOT" ]; then SUDO=; else SUDO='sudo -n'; fi

# Frozen: refuse a host that the kiosk or install_core.sh has moved on (see the header).
KIOSK_UNIT=$UNITDIR/gale-kiosk.service
if R "test -e $(q "$KIOSK_UNIT")"; then
  die "$HOST runs the gale-web kiosk ($KIOSK_UNIT is there): gale-term is frozen, and this installer would take tty1 from the kiosk (it restarts getty@tty1, which stops the kiosk; --uninstall also stops the core and removes its unit). Nothing was changed. scripts/install_gale_kiosk.sh $HOST --uninstall gives tty1 back to gale-term's getty; see docs/gale-kiosk.md"
fi
if R "test -f $(q "$CORE_UNIT") && grep -q 'scripts/install_core\.sh' $(q "$CORE_UNIT")"; then
  die "appliance-core's unit on $HOST ($CORE_UNIT) was written by scripts/install_core.sh: gale-term is frozen, and this installer would replace that core with its own, or stop it and remove its unit (--remove-core, --uninstall). Nothing was changed. The core is scripts/install_core.sh's to change; see docs/gale-kiosk.md"
fi

# The core's places, as before: under --dir; no data store and no web port from here.
CORE_DB=$DATA/core CORE_OUTBOX=$DATA/core/outbox CORE_CAPS=$DATA/captures CORE_STORE_MOUNT=
WEB_PORT= WEB_ARGS=
CORE_REMOVE_HINT="install_gale_term.sh HOST --uninstall"
CORE_WAIT_S=${GALE_CORE_WAIT_S:-20}
case $CORE_WAIT_S in ''|*[!0-9]*) die "GALE_CORE_WAIT_S must be a number of seconds" ;; esac
case $CTL_LOCK_WAIT_S in ''|*[!0-9]*) die "GALE_CTL_LOCK_WAIT_S must be a number of seconds" ;; esac

# The scanner's user units: read (is-active) before and after, never started, stopped,
# restarted or reloaded.
USER_UNITS=(ale-scan ale-engine-link)
# A clear state is one systemctl names; anything else (empty, unknown, no bus, an ssh
# error) means the check could not run.
CLEAR_STATES=' active inactive failed activating deactivating reloading maintenance refreshing '
health() {
  R "for u in ${USER_UNITS[*]}; do printf '%s %s\n' \"\$u\" \"\$(LC_ALL=C systemctl --user is-active \"\$u\" 2>/dev/null | head -n 1)\"; done"
}
unclear() {  # the units in HEALTH (lines "unit state") whose state is not a clear one
  local u st out=
  while read -r u st; do
    case $CLEAR_STATES in *" $st "*) ;; *) out+=" $u (${st:-no answer})" ;; esac
  done <<< "$1"
  printf '%s' "$out"
}
HEALTH_BEFORE=
if [ -z "$NO_SYSTEMCTL" ]; then
  HEALTH_BEFORE=$(health) || die "cannot read ${USER_UNITS[*]} on $HOST (systemctl --user is-active); nothing was changed"
  while read -r u st; do say "$u on $HOST before: ${st:-no answer}"; done <<< "$HEALTH_BEFORE"
  [ "$(wc -l <<< "$HEALTH_BEFORE")" = "${#USER_UNITS[@]}" ] || die "cannot read ${USER_UNITS[*]} on $HOST; nothing was changed"
  BAD=$(unclear "$HEALTH_BEFORE")
  [ -z "$BAD" ] || die "the state of${BAD} on $HOST is not clear (systemctl --user is-active); nothing was changed"
fi
health_after() {
  if [ -n "$NO_SYSTEMCTL" ]; then say "--no-systemctl: the ${USER_UNITS[*]} checks skipped"; return 0; fi
  local after u st was bad=
  after=$(health) || die "cannot read ${USER_UNITS[*]} on $HOST after the run (systemctl --user is-active)"
  bad=$(unclear "$after")
  while read -r u st; do
    was=$(awk -v u="$u" '$1 == u {print $2}' <<< "$HEALTH_BEFORE")
    say "$u on $HOST after: ${st:-no answer}"
    if [ "$was" = active ] && [ "$st" != active ]; then bad+=" $u (was active, is '${st}')"; fi
    [ "$was" = active ] || say "warning: $u was not active before this run"
  done <<< "$after"
  [ -z "$bad" ] || die "the scanner's units changed during this run:$bad"
}

if [ -z "$UNINSTALL$REMOVE_CORE$NO_CODEC2" ]; then
  ARCH=$(R 'uname -m') || die "cannot read the machine type on $HOST"
  [ "$ARCH" = x86_64 ] || die "$HOST is $ARCH; the Codec2 packages here are amd64 (--no-codec2); nothing was changed"
fi

if [ -n "$SUDO" ]; then
  R 'sudo -n true' 2>/dev/null || die "sudo -n does not work for $RUSER on $HOST; nothing was changed"
fi

# daemon-reload, restart getty@tty1, check it; or say what was skipped.
getty_restart() {
  if [ -n "$NO_SYSTEMCTL" ]; then say "--no-systemctl: daemon-reload and restart getty@tty1 skipped"; return 0; fi
  R "$SUDO systemctl daemon-reload && $SUDO systemctl restart getty@tty1.service && sleep 2 && \
     systemctl is-active getty@tty1.service" || die "getty@tty1 is not active on $HOST after the restart"
  R 'systemctl show -p ExecStart --value getty@tty1.service' | grep -o 'path=[^ ;]*' | head -1 \
    | sed 's/^/install_gale_term: getty@tty1 runs /' || true
}

# ---- pre-flight: every refusal comes before anything on HOST is changed ------------
own_check
[ -z "$CORE_DIR" ] || core_preflight

# ---- uninstall, remove the core ----------------------------------------------------
if [ -n "$UNINSTALL" ] || [ -n "$REMOVE_CORE" ]; then
  HAVE_UNIT=; R "test -f $(q "$CORE_UNIT")" && HAVE_UNIT=1
  HAVE_DROPIN=; R "test -f $(q "$DROPIN")" && HAVE_DROPIN=1
  BK=$(backup "$DROPIN" "$CORE_UNIT")
  [ -z "$BK" ] || say "backed up to $BK"
  if [ -n "$HAVE_UNIT" ]; then remove_core_unit; else say "no appliance-core unit at $CORE_UNIT"; fi
  if [ -n "$UNINSTALL" ]; then
    if [ -n "$HAVE_DROPIN" ]; then
      R "$SUDO rm $(q "$DROPIN") && { $SUDO rmdir $(q "$DROPDIR") 2>/dev/null || true; }"
      say "removed $DROPIN"
    else
      say "no drop-in at $DROPIN"
    fi
  elif [ -n "$HAVE_DROPIN" ] && R "grep -q -- '--core-port' $(q "$DROPIN")"; then
    R "sed -E 's/ --core-port [0-9]+//' $(q "$DROPIN") | $SUDO tee $(q "$DROPIN.new") >/dev/null && \
       $SUDO chmod 644 $(q "$DROPIN.new") && $SUDO mv -f $(q "$DROPIN.new") $(q "$DROPIN")"
    say "rewrote $DROPIN without --core-port"
  else
    say "the drop-in has no --core-port; left as it is"
  fi
  if [ -n "$HAVE_UNIT" ] || [ -n "$HAVE_DROPIN" ]; then getty_restart; fi
  health_after
  # The station controller is not left naming a unit that is gone: core-unit is taken out of its
  # settings (install_core.sh, controller_forget). Last, so that a line that cannot be taken
  # out fails the run only after tty1 is as it was asked.
  controller_forget
  if [ -n "$UNINSTALL" ]; then
    say "uninstalled: tty1 has its login getty; $GT is left in place"
  else
    say "core removed: tty1 runs gale-term without --core-port"
  fi
  exit 0
fi

# ---- install: everything is built and staged here first --------------------------
COMMIT=$(git -C "$REPO" rev-parse HEAD)
mkdir -p "$BUILD"
STAGE=$BUILD/stage
mkdir -p "$STAGE"
for f in "${TOOLS[@]}" gale_tx.py m110a_tx_file DEPLOYED_COMMIT "${CORE_FILES[@]}"; do rm -f "$STAGE/$f"; done
if [ -d "$STAGE/codec2" ]; then  # an earlier run staged Codec2: its files, then its empty directories
  for f in "${CODEC2_FILES[@]}"; do rm -f "$STAGE/codec2/$f"; done
  find "$STAGE/codec2" -depth -type d -empty -delete
  [ ! -e "$STAGE/codec2" ] || die "$STAGE/codec2 holds files this script did not stage; move them away"
fi
git -C "$REPO" archive --format=tar HEAD "${TOOLS[@]/#/tools/}" tools/gale_tx.py \
  | tar -x -C "$STAGE" --strip-components=1
MODEM_COMMIT=none
if [ -z "$NO_TX" ]; then
  if [ -z "$MODEM" ]; then
    # The modem source is in this repo: its tree at HEAD, by git archive. The modem's id in
    # DEPLOYED_COMMIT is the git tree hash of third_party/m110-modem, not a commit.
    MODEM_COMMIT=$(git -C "$REPO" rev-parse --verify -q HEAD:third_party/m110-modem) \
      || die "no third_party/m110-modem at HEAD in $REPO (--modem DIR, or --no-tx)"
    MODEM=$BUILD/modem-src/$MODEM_COMMIT
    if [ ! -f "$MODEM/CMakeLists.txt" ]; then
      mkdir -p "$MODEM"
      git -C "$REPO" archive --format=tar HEAD:third_party/m110-modem | tar -x -C "$MODEM"
    fi
    MODEM_FROM="third_party/m110-modem tree"
  else
    [ -f "$MODEM/CMakeLists.txt" ] || die "no modem tree at $MODEM (--modem DIR, or --no-tx)"
    MODEM_COMMIT=$(git -C "$MODEM" rev-parse HEAD 2>/dev/null || echo unknown)
    MODEM_FROM=$MODEM
  fi
  say "building m110a_tx_file from $MODEM_FROM $MODEM_COMMIT (tools/m110a_tx/build.sh at $COMMIT)"
  # One recipe: the repo's own build.sh at HEAD, which refuses a modem older than it needs.
  git -C "$REPO" archive --format=tar HEAD tools/m110a_tx | tar -x -C "$BUILD"
  M110A_BUILD="$BUILD/m110a-build" bash "$BUILD/tools/m110a_tx/build.sh" "$MODEM" "$STAGE" >/dev/null \
    || die "tools/m110a_tx/build.sh failed for $MODEM"
  if grep -rqs -- '-march=native' "$BUILD/m110a-build/CMakeCache.txt" "$BUILD/m110a-build/CMakeFiles"; then
    die "the modem build uses -march=native; the binary would not be portable"
  fi
  [ "$("$STAGE/m110a_tx_file" --ending 2>/dev/null)" = "eom+flush" ] \
    || die "m110a_tx_file --ending does not print eom+flush: modem or build.sh too old"
fi
if [ -z "$NO_CODEC2" ]; then
  # Ubuntu's packages as docs/gale-voice.md's tests used them: the pinned files, checked,
  # unpacked with dpkg-deb -x (no maintainer script runs, nothing is installed here).
  DEBS=${CODEC2_DEBS:-$BUILD/codec2-debs}
  mkdir -p "$DEBS" "$BUILD/codec2-x"
  for p in "${CODEC2_PKGS[@]}"; do
    deb=$DEBS/${p}_${CODEC2_VER}_amd64.deb
    if [ ! -f "$deb" ] && [ -z "$CODEC2_DEBS" ]; then
      say "fetching $p $CODEC2_VER (apt-get download)"
      (cd "$DEBS" && apt-get download -q "$p:amd64=$CODEC2_VER") > "$BUILD/codec2-apt.log" 2>&1 \
        || { tail -5 "$BUILD/codec2-apt.log" >&2; die "apt-get download $p=$CODEC2_VER failed (--codec2-debs DIR, or --no-codec2)"; }
    fi
    [ -f "$deb" ] || die "no $deb (--codec2-debs DIR, or --no-codec2)"
    [ "$(sha256sum < "$deb" | cut -d' ' -f1)" = "${CODEC2_SHA[$p]}" ] \
      || die "$deb: its SHA256 is not the one pinned for $p $CODEC2_VER; not used"
    dpkg-deb -x "$deb" "$BUILD/codec2-x"
  done
  for f in "${CODEC2_FILES[@]}"; do
    case $f in
      SOURCE) ;;
      usr/bin/*) install -D -m 755 "$BUILD/codec2-x/$f" "$STAGE/codec2/$f" ;;
      *) install -D -m 644 "$BUILD/codec2-x/$f" "$STAGE/codec2/$f" ;;
    esac
  done
  {
    echo "Codec2 (David Rowe, LGPL-2.1; the copyright files are under usr/share/doc), for"
    echo "gale-term's Voice view (gale_voice.py): c2enc, c2dec and libcodec2.so.1.2 as Ubuntu"
    echo "noble ships them, from:"
    for p in "${CODEC2_PKGS[@]}"; do echo "  ${p}_${CODEC2_VER}_amd64.deb sha256 ${CODEC2_SHA[$p]}"; done
    echo "Source: Ubuntu's source package codec2 $CODEC2_VER (apt-get source codec2=$CODEC2_VER),"
    echo "from https://github.com/drowe67/codec2 v1.2.0."
    echo "Installed by greybeard-ale scripts/install_gale_term.sh (DEPLOYED_COMMIT in ~/gale-term)."
  } > "$STAGE/codec2/SOURCE"
  chmod 644 "$STAGE/codec2/SOURCE"
  say "Codec2 $CODEC2_VER staged from $DEBS (SHA256 as pinned)"
fi
[ -z "$CORE_DIR" ] || core_build
# The route, and its refusals, before anything on HOST is changed (install_core.sh, core_link).
[ -z "$CORE_DIR" ] || core_link
{
  echo "$COMMIT"
  echo "modem=$MODEM_COMMIT"
  echo "core=${CORE_COMMIT:-none}"
  echo "installed=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
} > "$STAGE/DEPLOYED_COMMIT"

# gale-term's arguments, as the drop-in will give them.
C2ENV=; [ -n "$NO_CODEC2" ] || C2ENV=" GALE_CODEC2_ROOT=$C2DIR"
ARGS="--dir $(q "$(hp "$OPT_DIR")") --gps $(q "$(hp "$OPT_GPS")") --control $(q "$(hp "$OPT_CONTROL")")"
[ -z "$CORE_PORT" ] || ARGS="$ARGS --core-port $CORE_PORT"
dropin() {
  cat <<EOF
# gale-term on tty1, written by greybeard-ale scripts/install_gale_term.sh at $COMMIT.
# Remove this file (install_gale_term.sh HOST --uninstall) to get the login back.
[Service]
ExecStart=
ExecStart=/usr/bin/python3 -I $GT/gale_term.py $ARGS
User=$RUSER
Group=$RGROUP
WorkingDirectory=$GT
Environment=TERM=linux HOME=$RHOME LANG=C.UTF-8$C2ENV
Nice=10
Restart=always
RestartSec=2
EOF
}

[ -z "$CORE_DIR" ] || core_stage

# ---- copy to HOST and check the staged copy before anything is replaced ---------
R "mkdir -p $(q "$GT")"
INC=$(R "mktemp -d $(q "$GT/.incoming.XXXXXX")")
[ -n "$INC" ] || die "cannot make a staging directory on $HOST"
tar -C "$STAGE" -cf - . | R "tar -xf - -C $(q "$INC")"
R "cd $(q "$INC") && TERM=linux python3 -I -B $(q "$INC/gale_term.py") $ARGS --once >/dev/null" \
  || die "the new gale_term.py --once failed on $HOST (staged in $INC; nothing replaced)"
say "staged copy: gale_term.py --once rc 0"
# --help only: argparse prints and exits before gale-key opens a port or a sound device.
for t in gale_key.py gale_voice.py; do
  R "cd $(q "$INC") && python3 -I -B $(q "$INC/$t") --help >/dev/null" \
    || die "the new $t --help failed on $HOST (staged in $INC; nothing replaced)"
done
say "staged copy: gale_key.py --help, gale_voice.py --help rc 0"
# voice_check GALE_VOICE CODEC2_ROOT SCRATCH_PARENT: gale_voice.py encodes 0.2 s of silence
# (8 kHz mono) with that Codec2 and decodes it again, in a new scratch directory that it
# leaves empty and removes. No radio, no sound device.
voice_check() {
  R "set -e; d=\$(mktemp -d $(q "$3/.voicecheck.XXXXXX")); cd \"\$d\"
     python3 -I -c 'import sys, wave
w = wave.open(sys.argv[1], \"wb\"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000)
w.writeframes(bytes(3200)); w.close()' s.wav
     GALE_CODEC2_ROOT=$(q "$2") python3 -I -B $(q "$1") encode s.wav v.c2 >/dev/null
     GALE_CODEC2_ROOT=$(q "$2") python3 -I -B $(q "$1") decode v.c2 o.wav >/dev/null
     test -s o.wav; rm -f s.wav v.c2 o.wav; cd /; rmdir \"\$d\""
}
if [ -z "$NO_CODEC2" ]; then
  voice_check "$INC/gale_voice.py" "$INC/codec2" "$GT" \
    || die "the staged Codec2 does not encode and decode on $HOST (gale_voice.py; staged in $INC; nothing replaced; --no-codec2 installs without it)"
  say "staged copy: Codec2 encodes and decodes on $HOST"
fi
[ -z "$CORE_DIR" ] || core_staged_check
[ -z "$CORE_DIR" ] || core_staged_conf_check

# ---- back up what this run replaces ------------------------------------------------
BACKUP=("${TOOLS[@]/#/$GT/}" "$GT/DEPLOYED_COMMIT" "$DROPIN")
[ -n "$NO_TX" ] || BACKUP+=("$BIN/gale-tx" "$LIB/m110a_tx_file")
[ -z "$CORE_DIR" ] || BACKUP+=("${CORE_FILES[@]/#/$LIB/}" "$CORE_UNIT" "$LIB/appliance-core.DEPLOYED")
BK=$(backup "${BACKUP[@]}")
if [ -n "$BK" ]; then say "backed up to $BK"; else say "nothing there to back up"; fi
BKNOTE=${BK:-no backup: nothing was there}

# ---- the own address (with --own-address) -----------------------------------------
own_write

# ---- the core first, started and answering, before tty1 is touched ------------------
CORE_FAIL_NOTE="tty1 was not touched: gale-term's files and drop-in are as they were ($BKNOTE; staged files in $INC). install_gale_term.sh $HOST --remove-core takes the core out"
[ -z "$CORE_DIR" ] || controller_note
[ -z "$CORE_DIR" ] || core_install

# ---- gale-term's files, gale-tx, m110a_tx_file and Codec2 ---------------------------
# Codec2 goes to its own versioned directory. One there with the same files is left; one
# with other files is moved aside to .prev-<UTC>, never removed.
TX=; [ -n "$NO_TX" ] || TX=1
C2=; [ -n "$NO_CODEC2" ] || C2=1
C2STATE=$(R "set -e
  gt=$(q "$GT"); inc=$(q "$INC"); bin=$(q "$BIN"); lib=$(q "$LIB"); tx=$TX; c2=$C2; c2dir=$(q "$C2DIR"); c2state=
  for f in ${TOOLS[*]} DEPLOYED_COMMIT; do mv -f \"\$inc/\$f\" \"\$gt/\$f\"; done
  chmod 755 \"\$gt/gale_term.py\"
  if [ -n \"\$tx\" ]; then
    mkdir -p \"\$bin\" \"\$lib\"
    install -m 755 \"\$inc/gale_tx.py\" \"\$bin/gale-tx.new\" && mv -f \"\$bin/gale-tx.new\" \"\$bin/gale-tx\"
    install -m 755 \"\$inc/m110a_tx_file\" \"\$lib/m110a_tx_file.new\" && mv -f \"\$lib/m110a_tx_file.new\" \"\$lib/m110a_tx_file\"
  fi
  if [ -n \"\$c2\" ]; then
    mkdir -p \"\$lib\"
    if [ -d \"\$c2dir\" ] && diff -r -q \"\$inc/codec2\" \"\$c2dir\" >/dev/null 2>&1; then
      c2state=\"Codec2 already in \$c2dir, the same files; left\"
    else
      if [ -e \"\$c2dir\" ]; then
        old=\"\$c2dir.prev-\$(date -u +%Y%m%dT%H%M%SZ)\"; mv -T \"\$c2dir\" \"\$old\"
        c2state=\"moved the Codec2 that was there, with other files, to \$old; \"
      fi
      mv -T \"\$inc/codec2\" \"\$c2dir\"
      c2state=\"\${c2state}installed Codec2 in \$c2dir\"
    fi
  fi
  if [ -d \"\$inc/codec2\" ]; then
    for f in ${CODEC2_FILES[*]}; do rm -f \"\$inc/codec2/\$f\"; done
    find \"\$inc/codec2\" -depth -type d -empty -delete
  fi
  for f in gale_tx.py m110a_tx_file ${CORE_FILES[*]}; do rm -f \"\$inc/\$f\"; done
  rmdir \"\$inc\"
  printf '%s\n' \"\$c2state\"")
say "installed $GT at $COMMIT"
[ -z "$C2STATE" ] || say "$C2STATE"

# ---- gale-tx once, into a scratch directory on HOST ------------------------------
if [ -z "$NO_TX" ]; then
  R "set -e; d=\$(mktemp -d $(q "$GT/.txcheck.XXXXXX")); printf 'gale-term install check' > \"\$d/p.bin\"
     GALE_M110A_TX_FILE=$(q "$LIB/m110a_tx_file") $(q "$BIN/gale-tx") --waveform 110a --mode 2400S \
       --in \"\$d/p.bin\" --out \"\$d/b.wav\" >/dev/null
     test -s \"\$d/b.wav\"; rm -f \"\$d/p.bin\" \"\$d/b.wav\"; rmdir \"\$d\"" \
    || die "gale-tx did not write a WAV on $HOST"
  say "gale-tx with the new m110a_tx_file: WAV written"
fi

# ---- gale_voice.py with the installed Codec2, in a scratch directory on HOST ----------
if [ -z "$NO_CODEC2" ]; then
  voice_check "$GT/gale_voice.py" "$C2DIR" "$GT" || die "gale_voice.py did not encode and decode with $C2DIR on $HOST"
  say "gale_voice.py with $C2DIR: encodes and decodes"
fi

# ---- the drop-in, last ------------------------------------------------------------
dropin | R "$SUDO mkdir -p $(q "$DROPDIR") && $SUDO tee $(q "$DROPIN.new") >/dev/null && \
            $SUDO chmod 644 $(q "$DROPIN.new") && $SUDO mv -f $(q "$DROPIN.new") $(q "$DROPIN")"
say "wrote $DROPIN"
if [ -n "$NO_CODEC2" ] && R "test -d $(q "$C2DIR")"; then
  say "--no-codec2: the Voice view is off on $HOST now (no GALE_CODEC2_ROOT in the drop-in); the Codec2 installed before is left in $C2DIR"
fi

R "cd $(q "$GT") && TERM=linux python3 -I $(q "$GT/gale_term.py") $ARGS --once >/dev/null" \
  || die "gale_term.py --once failed on $HOST in place ($BKNOTE)"
say "installed copy: gale_term.py --once rc 0"

getty_restart
health_after
say "done: $HOST tty1 runs gale-term at $COMMIT${CORE_DIR:+, with appliance-core at $CORE_COMMIT on 127.0.0.1:$CORE_PORT}"
[ -z "$CORE_DIR" ] || send_path_note
