#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Install the gale-web kiosk on Gangleri's tty1, run from munin over ssh (docs/gale-kiosk.md).
# gale-web is the one operator interface: cage runs chromium full screen on the operator
# screen the message core serves, as gale-kiosk, a system user of its own (Alex,
# 2026-11-25). gale-term is frozen and has no place in the field build: when its tty1 getty
# drop-in is there, this installer moves it aside once the kiosk runs, so gale-term no
# longer starts on tty1. gale-term's own files stay.
#
#   scripts/install_gale_kiosk.sh HOST [--vt N] [options]
#   scripts/install_gale_kiosk.sh HOST --dry-run [--vt N]
#   scripts/install_gale_kiosk.sh HOST --uninstall
#   scripts/install_gale_kiosk.sh --image-root DIR --url http://127.0.0.1:PORT/
#     Stage the standalone tty1 kiosk in a fresh factory tree. The builder supplies
#     the user and packages, and the profile preset enables gale-kiosk.service.
#   scripts/install_gale_kiosk.sh --help
#
# It installs the kiosk only. The message core must already be installed and running with
# its web screen (appliance-core --web-port 4101 --web-root DIR; scripts/install_core.sh):
# the installer reads the port and the web root from the running core's own command line,
# puts gale-web's files in that web root, and changes nothing else of the core's. It never
# starts or stops the core, ale-scan or anything of the scanner's, and never needs gale-term. It
# restarts the core once in one case only: the web root was missing or empty when this run began,
# and once gale-web is in it the core answers GET / with 404 (the core settles its web root at its
# start). The run says whether it restarted the core, and why.
#
# HOST's facts are read from HOST, never assumed: the ssh login user (the station user, who
# runs the core), its uid, and the core's command line. HOST's login shell must be bash (the
# commands sent are quoted for it).
#
# Before it changes anything it refuses when:
#   - VT N (default 1) is held by anything but gale-term's tty1 getty: a process with ttyN
#     as its terminal, an active getty@ttyN or autovt@ttyN, any other loaded unit with
#     TTYPath=/dev/ttyN, or a logind session on VT N. gale-term's getty is getty@tty1 with
#     the drop-in /etc/systemd/system/getty@tty1.service.d/gale-term.conf
#     (scripts/install_gale_term.sh); its processes are in that unit. Nor is the login prompt an
#     earlier run's rollback started on VT N (getty@ttyN, recorded in
#     /opt/gale/kiosk/ROLLBACK-GETTY with its systemd InvocationID), while it is that same
#     invocation: a getty restarted since, or a logind session on VT N, still holds it. An active autovt@tty1
#     counts as gale-term's only when systemd resolves it to getty@tty1.service (the alias
#     getty@.service declares) with that drop-in; then disabling getty@tty1 and starting it
#     again on a rollback act on the unit both names mean. Any check that cannot
#     run, or any systemctl or loginctl call that fails, is a refusal too;
#   - appliance-core is not running: the core is its unit's main process, or the one direct
#     child of the main process (scripts/install_core.sh's launcher runs the core as its
#     child), and its program name is appliance-core. A grandchild, two such children, or
#     another program is refused. Or the core runs without --web-port, or on a port other
#     than 4101 (gale-web's own Content-Security-Policy allows ws://127.0.0.1:4101 only);
#   - the core's web root is not a directory two or more levels under /opt made of letters,
#     digits and . _ - / only (/opt/gale/web, the core's default, is one), or it holds
#     anything but an earlier gale-web build. A web root that is not there yet is made;
#   - a user named gale-kiosk exists with a login shell, a uid of 1000 or more, or in any
#     group but its own;
#   - HOST's chromium is not Linux Mint's own .deb: apt's candidate must be a "linuxmint"
#     version from packages.linuxmint.com (a snap stub is refused);
#   - apt, asked to simulate the install, would remove any package or upgrade any installed
#     package outside cage, chromium and libpam-systemd;
#   - sudo -n does not work.
# --dry-run stops there and prints what it would do; it changes nothing.
#
# What it does on HOST (with sudo -n); what it replaces goes first to
# /var/backups/gale-kiosk/<UTC>/:
#   1. the kiosk user gale-kiosk: useradd --system --user-group, no shell, no home, in no
#      other group; its uid is HOST's to allocate, read back and printed;
#   2. apt-get install --no-upgrade cage chromium libpam-systemd, with
#      NEEDRESTART_MODE=l and NEEDRESTART_SUSPEND=1, so needrestart restarts nothing (not
#      the core, not the scanner);
#   3. gale-web's dist/ into the core's web root: built here from this repo's HEAD (npm ci,
#      npm run build with its offline check; git archive, so uncommitted edits are not
#      sent), or --dist DIR, marked with .gale-web-build. The one before is kept as
#      <web root>.prev-<UTC>. A missing web root, and any missing directory above it under
#      /opt, is made owned by root, mode 755; gale-web's files are root's, readable by all;
#   4. /opt/gale/kiosk/gale-kiosk-launch, gale-kiosk-vt and gale-kiosk-walk-relay, the wait page
#      (wait.html, wait.js, wait.css), /etc/pam.d/gale-kiosk and
#      /etc/chromium/policies/managed/gale-kiosk.json, from apps/gale-web/kiosk/ at HEAD; the
#      walk drop-in gale-kiosk.service.d/walk.conf (gale-kiosk-walk.conf, the walk account the
#      station user), and the station user joins group gale-kiosk, so a walk drives the kiosk
#      screen through the relay's socket (docs/gale-kiosk.md, The walk's pipe);
#   5. gale-kiosk.service on VT N, as gale-kiosk, gale-kiosk-fallback.service and
#      gale-kiosk-state.service (the wait page's reason, as the station user, from the core's
#      core.json beside its --config), then the kiosk is started (it stops getty@ttyN and
#      opens the wait page, which opens gale-web once the core answers) and must run chromium as
#      gale-kiosk with no chromium or cage process listening on TCP (read with sudo);
#      then the screen must load: GET / on the core's web port answers 200 with this
#      build's index.html, byte for byte, and a chromium process of gale-kiosk's holds an
#      established connection to the web port. Before the kiosk starts, when the web root was
#      missing or empty as this run began, GET / is asked once gale-web is in it: a 404 then is
#      the core that settled its web root at its start, before it was there, and the core is
#      restarted once (systemctl restart appliance-core.service), and must then answer. Any
#      other 404, or a 404 after that restart, is a failure, named for what it usually is;
#   6. only then, on tty1 with gale-term's drop-in there: the drop-in is moved (not
#      deleted) into the backup directory, getty@tty1 is disabled, and the run says so;
#   7. the kiosk is enabled, and /opt/gale/kiosk/INSTALLED records this install's backup
#      directory.
# Any failure from step 5 on rolls back: the kiosk is stopped and not enabled, gale-term's
# drop-in is put back, and getty@tty1 is enabled and started again, so tty1 is never left
# blank. When that getty is a plain login prompt (no gale-term drop-in), the rollback records
# it in /opt/gale/kiosk/ROLLBACK-GETTY (VT, unit, InvocationID), so a rerun takes that one
# login prompt back and no other. Nothing is written under the station's data directory.
#
# The kiosk unit restarts chromium at most 5 times in 120 s. Past that systemd gives up on it,
# and its OnFailure= runs gale-kiosk-fallback.service, which starts getty@ttyN: the VT gets a
# login prompt back instead of a blank screen. The fallback starts it only when the kiosk has
# truly given up; a requested stop or restart, or a crash being restarted, never starts the
# getty, even when cage aborts or dumps core on SIGTERM (docs/gale-kiosk.md, Stop, restart
# and the fallback).
#
# Options:
#   --vt N        the kiosk's VT (default 1)
#   --dist DIR    gale-web's built dist/ (default: built here from HEAD)
#   --dry-run     check and print the plan; change nothing
#   --uninstall   stop and disable the kiosk (refused, with nothing removed, when the stop
#                 fails), then remove its units, PAM file and policy (backed up first). When
#                 the install moved gale-term's drop-in aside, it is put back from that
#                 install's own backup directory, and getty@tty1 enabled and started again.
#                 The user, the packages, /opt/gale/kiosk and the web root stay
# Test options:
#   --root DIR    prefix every HOST path with DIR, and write without sudo
#   --no-systemctl  run no systemctl, useradd or apt-get on HOST, and skip the checks that
#                 need them (the VT check then reads processes only). Needs --root
#   --local       run the HOST side with bash on this machine, not over ssh (needs --root).
#                 Without --no-systemctl it also needs GALE_KIOSK_FAKE_BIN: a directory of
#                 stand-ins that systemctl, loginctl, apt-get, apt-cache, useradd, journalctl,
#                 pgrep, ss, getent, id and dpkg-query must all resolve into, or it refuses.
#                 With --local, GALE_KIOSK_TEST_CORE_CMDLINE (one line, spaces) stands in for
#                 the core's command line, GALE_KIOSK_START_WAIT_S for the 120 s start wait,
#                 and GALE_KIOSK_TEST_WEB_PORT for the port the GET / check fetches from.
#                 Without GALE_KIOSK_TEST_CORE_CMDLINE the core is looked up in /proc from the
#                 (fake) systemctl's MainPID, as on HOST
set -euo pipefail

usage() { sed -n '3,/^set -euo/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; }
# Factory images mask the gettys. There is no station, web root, walk or
# fallback login to manage. Keep the launcher's PAM session and stop contract.
if [ "${1:-}" = --image-root ]; then
  if [[ $# != 4 || $3 != --url || ! $4 =~ ^http://127\.0\.0\.1:([1-9][0-9]{0,4})/$ ]]; then
    echo "expected --image-root DIR --url http://127.0.0.1:PORT/" >&2; exit 2
  fi
  port=${BASH_REMATCH[1]}
  root=$(realpath -- "$2")
  [[ $root != / && -d $root && $port -le 65535 ]] || { echo "invalid image root or port" >&2; exit 2; }
  src=$(dirname "$0")/../apps/gale-web/kiosk
  dest=$root/opt/gale/kiosk
  install -D -m755 "$src/gale-kiosk-launch" "$dest/gale-kiosk-launch"
  install -D -m644 "$src/gale-kiosk.pam" "$root/etc/pam.d/gale-kiosk"
  install -m644 "$src/wait.css" "$dest/"
  sed -e "s/127.0.0.1:4101/127.0.0.1:$port/g" -e 's/message core/host/g;s/the core/the host/g;s/gale-web: //g' \
    "$src/wait.html" > "$dest/wait.html"
  sed -e "s/127.0.0.1:4101/127.0.0.1:$port/g" -e '/^  loadState();/d; /^  setInterval(loadState,/d' \
    "$src/wait.js" > "$dest/wait.js"
  mkdir -p "$root/etc/chromium/policies/managed" "$root/usr/lib/systemd/system"
  sed "s/127.0.0.1:4101/127.0.0.1:$port/g" "$src/gale-kiosk-policy.json" \
    > "$root/etc/chromium/policies/managed/gale-kiosk.json"
  cat > "$root/usr/lib/systemd/system/gale-kiosk.service" <<EOF
[Unit]
Description=Appliance kiosk on tty1
Wants=dbus.socket systemd-logind.service
After=dbus.socket systemd-logind.service systemd-user-sessions.service

[Service]
User=gale-kiosk
PAMName=gale-kiosk
StateDirectory=gale-kiosk
StateDirectoryMode=0700
Environment=LANG=C.UTF-8 HOME=/var/lib/gale-kiosk GALE_KIOSK_STATE=/var/lib/gale-kiosk
Environment=GALE_KIOSK_URL=$4 GALE_KIOSK_PORT=$port GALE_KIOSK_STOP_S=5
ExecStart=/opt/gale/kiosk/gale-kiosk-launch
KillMode=mixed
TimeoutStopSec=25
TTYPath=/dev/tty1
TTYReset=yes
TTYVHangup=yes
TTYVTDisallocate=yes
StandardInput=tty-fail
StandardOutput=journal
StandardError=journal
UtmpIdentifier=tty1
UtmpMode=user
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
  exit 0
fi

HOST= VT=1 DIST= DRY= UNINSTALL= ROOT= NO_SYSTEMCTL= LOCAL=
KUSER=gale-kiosk PORT_WANT=4101 KPKGS='cage chromium libpam-systemd'
while [ $# -gt 0 ]; do
  case $1 in
    -h|--help) usage; exit 0 ;;
    --vt) VT=$2; shift 2 ;;
    --dist) DIST=$2; shift 2 ;;
    --dry-run) DRY=1; shift ;;
    --uninstall) UNINSTALL=1; shift ;;
    --root) ROOT=$2; shift 2 ;;
    --no-systemctl) NO_SYSTEMCTL=1; shift ;;
    --local) LOCAL=1; shift ;;
    -*) echo "unknown option $1 (see --help)" >&2; exit 2 ;;
    *) [ -z "$HOST" ] || { echo "one HOST only" >&2; exit 2; }; HOST=$1; shift ;;
  esac
done
[ -n "$HOST" ] || { echo "usage: install_gale_kiosk.sh HOST [--vt N] [options] (see --help)" >&2; exit 2; }
case $VT in ''|*[!0-9]*|0) echo "--vt must be a VT number, 1 to 63" >&2; exit 2 ;; esac
[ "$VT" -le 63 ] || { echo "--vt must be a VT number, 1 to 63" >&2; exit 2; }
[ -z "$LOCAL" ] || [ -n "$ROOT" ] || { echo "--local needs --root" >&2; exit 2; }
[ -z "$NO_SYSTEMCTL" ] || [ -n "$ROOT" ] || { echo "--no-systemctl needs --root (it is a test option)" >&2; exit 2; }
[ -z "$DRY" ] || [ -z "$UNINSTALL" ] || { echo "--dry-run or --uninstall, not both" >&2; exit 2; }
if [ -n "$ROOT" ]; then
  case $ROOT in /*) ROOT=${ROOT%/} ;; *) echo "--root must be absolute" >&2; exit 2 ;; esac
fi
# --local with systemctl steps runs them on this machine: only against stand-ins.
if [ -n "$LOCAL" ] && [ -z "$NO_SYSTEMCTL" ]; then
  FB=${GALE_KIOSK_FAKE_BIN:-}
  [ -n "$FB" ] && [ -d "$FB" ] || { echo "--local without --no-systemctl needs GALE_KIOSK_FAKE_BIN (stand-ins)" >&2; exit 2; }
  for c in systemctl loginctl apt-get apt-cache useradd usermod journalctl pgrep ss getent id dpkg-query; do
    [ "$(command -v "$c")" = "$FB/$c" ] || { echo "--local: $c resolves to '$(command -v "$c")', not $FB/$c; refusing to run it here" >&2; exit 2; }
  done
fi

REPO=$(cd "$(dirname "$0")/.." && pwd)
COMMIT=$(git -C "$REPO" rev-parse HEAD)
TTY=tty$VT
if [ -n "$LOCAL" ]; then R() { bash -c "$1"; }; else R() { ssh -o BatchMode=yes "$HOST" "$1"; }; fi
q() { printf '%q' "$1"; }
say() { echo "install_gale_kiosk: $*"; }
die() { echo "install_gale_kiosk: $*" >&2; exit 1; }
if [ -n "$ROOT" ]; then SUDO=; else SUDO='sudo -n'; fi
SC() { [ -n "$NO_SYSTEMCTL" ] || R "$1"; }   # a systemctl step, skipped with --no-systemctl
UTC() { date -u +%Y%m%dT%H%M%SZ; }

read -r RBASH RUSER RUID < <(R 'printf "%s %s %s\n" "${BASH_VERSION:-none}" "$(id -un)" "$(id -u)"') || die "cannot reach $HOST"
[ -n "$RUID" ] || die "cannot read the user on $HOST"
[ "$RBASH" != none ] || die "the login shell on $HOST is not bash; the commands this installer sends are quoted for bash. Nothing was changed"
UNITDIR=$ROOT/etc/systemd/system
UNIT=$UNITDIR/gale-kiosk.service
FALLBACK=$UNITDIR/gale-kiosk-fallback.service
STATEUNIT=$UNITDIR/gale-kiosk-state.service
WANTS=$UNITDIR/multi-user.target.wants/gale-kiosk.service
PAM=$ROOT/etc/pam.d/gale-kiosk
POLICY=$ROOT/etc/chromium/policies/managed/gale-kiosk.json
KDIR=$ROOT/opt/gale/kiosk
STATE=$KDIR/INSTALLED
RBREC=$KDIR/ROLLBACK-GETTY
GT_DROPIN=$UNITDIR/getty@tty1.service.d/gale-term.conf
WALKDROP=$UNITDIR/gale-kiosk.service.d/walk.conf
BKROOT=$ROOT/var/backups/gale-kiosk
say "$HOST: station user $RUSER (uid $RUID); the kiosk goes on $TTY as $KUSER"

if [ -n "$SUDO" ] && [ -z "$DRY" ]; then
  R 'sudo -n true' 2>/dev/null || die "sudo -n does not work for $RUSER on $HOST; nothing was changed"
fi

newbackup() {  # a new BKROOT/<UTC>[-N] on HOST; prints it
  R "set -e; $SUDO mkdir -p $(q "$BKROOT"); s=\$(date -u +%Y%m%dT%H%M%SZ); b=$(q "$BKROOT")/\$s; n=1
     while ! $SUDO mkdir \"\$b\" 2>/dev/null; do n=\$((n+1)); [ \$n -lt 1000 ]; b=$(q "$BKROOT")/\$s-\$n; done; echo \"\$b\""
}
copy_in() {  # DIR PATH...: copy the PATHs that exist into DIR
  local d=$1 p; shift
  for p in "$@"; do R "[ ! -f $(q "$p") ] || $SUDO cp -p $(q "$p") $(q "$d/")"; done
}
mkdirs() {  # DIR (ROOT-prefixed, under ROOT/opt): make each missing directory from ROOT/opt down, root's, mode 755
  R "set -e; p=$(q "$ROOT"); rel=$(q "${1#"$ROOT"/}"); IFS=/; for c in \$rel; do p=\$p/\$c
     [ -d \"\$p\" ] || $SUDO mkdir -m 755 \"\$p\"; done"
}
put() {  # MODE SRC DEST: one file onto HOST, atomically
  R "$SUDO mkdir -p $(q "$(dirname "$3")") && $SUDO tee $(q "$3.new") >/dev/null && $SUDO chmod $1 $(q "$3.new") && $SUDO mv -f $(q "$3.new") $(q "$3")" < "$2"
}

# ---- uninstall ----------------------------------------------------------------------------------
if [ -n "$UNINSTALL" ]; then
  if R "test -f $(q "$UNIT")"; then
    SC "$SUDO systemctl disable --now -q gale-kiosk.service" \
      || die "could not stop and disable gale-kiosk on $HOST; nothing was removed and getty@tty1 was not started"
  fi
  # This install's own backup directory, from its record.
  OWN_BK=$(R "sed -n 's/^gt_backup=//p' $(q "$STATE") 2>/dev/null | head -n 1" || true)
  TOOK=$(R "sed -n 's/^takeover=//p' $(q "$STATE") 2>/dev/null | head -n 1" || true)
  PREV_DEF=$(R "sed -n 's/^prev_default=//p' $(q "$STATE") 2>/dev/null | head -n 1" || true)
  BK=$(newbackup)
  copy_in "$BK" "$UNIT" "$FALLBACK" "$STATEUNIT" "$PAM" "$POLICY" "$WALKDROP" "$STATE"
  say "backed up to $BK"
  R "$SUDO rm -f $(q "$WANTS") $(q "$UNIT") $(q "$FALLBACK") $(q "$STATEUNIT") $(q "$PAM") $(q "$POLICY") $(q "$WALKDROP")"
  [ ! "$(R "test -f $(q "$STATE") && echo y || true")" = y ] || R "$SUDO mv $(q "$STATE") $(q "$STATE.uninstalled-$(UTC)")"
  say "removed gale-kiosk's units, PAM file and policy"
  if [ -n "$PREV_DEF" ]; then
    SC "$SUDO systemctl set-default -q $(q "$PREV_DEF")" && say "boot target: $PREV_DEF again (this install had set multi-user.target)" \
      || say "could not put the boot target back to $PREV_DEF; it is multi-user.target (sudo systemctl set-default $PREV_DEF)"
  fi
  if [ "$TOOK" = 1 ] && [ -n "$OWN_BK" ] && R "test -f $(q "$OWN_BK/MOVED-gale-term.conf")"; then
    if R "test -e $(q "$GT_DROPIN")"; then
      say "gale-term's drop-in is already back at $GT_DROPIN; left as it is"
      SC "$SUDO systemctl daemon-reload"
    else
      R "$SUDO mkdir -p $(q "$(dirname "$GT_DROPIN")") && $SUDO cp -p $(q "$OWN_BK/MOVED-gale-term.conf") $(q "$GT_DROPIN")"
      SC "$SUDO systemctl daemon-reload && $SUDO systemctl enable -q getty@tty1.service && $SUDO systemctl start getty@tty1.service"
      say "put gale-term's tty1 drop-in back from this install's backup $OWN_BK and enabled and started getty@tty1"
    fi
  else
    SC "$SUDO systemctl daemon-reload"
  fi
  say "uninstalled; $KUSER, the packages, /opt/gale/kiosk and the web root stay"
  exit 0
fi

# ---- pre-flight -----------------------------------------------------------------------------------
# Who holds the VT. Each holder on its own line, tagged GT (gale-term's tty1 getty, which this
# installer takes over) or HELD (anything else). A check or call that fails is HELD. Processes
# are named by their program name only, never their arguments.
# The running kiosk's own processes are not holders: its unit's, and those of the kiosk user
# ($KUSER, by uid) in its own user manager (chromium's app-*.scope, the manager's init.scope
# with its (sd-pam)) or in a logind session whose Service is gale-kiosk on this VT (cage under
# PAMName=gale-kiosk). Measured on Gangleri: cage and its children in session-N.scope, chromium
# in user@UID.service/app.slice/app-org.chromium.Chromium-PID.scope. Any other process with the
# VT as its terminal holds it. With --local, GALE_KIOSK_TEST_HOLDERS (a file of lines
# "PID TTY UID USER CGROUP COMM") stands in for the process list.
HOLDERS_FILE=
[ -z "$LOCAL" ] || HOLDERS_FILE=${GALE_KIOSK_TEST_HOLDERS:-}
# The login prompt an earlier run's rollback started on this VT (RBREC): its InvocationID, when the
# record names this VT. The getty counts as that one only while systemd still reports that
# invocation; one restarted since (a login and logout, or anyone's restart) holds the VT.
RBINV=$(R "f=$(q "$RBREC"); [ -f \"\$f\" ] && [ \"\$(sed -n 's/^vt=//p' \"\$f\" | head -n 1)\" = $(q "$VT") ] && sed -n 's/^invocation=//p' \"\$f\" | head -n 1 || true") || RBINV=
[[ $RBINV =~ ^[0-9a-f]{32}$ ]] || RBINV=
OWNERS=$(R "t=$TTY; n=$VT; dropin=$(q "$GT_DROPIN"); hf=$(q "$HOLDERS_FILE"); nosc=$(q "$NO_SYSTEMCTL"); rbinv=$(q "$RBINV")
  gt=; [ \"\$t\" = tty1 ] && [ -f \"\$dropin\" ] && gt=1
  rb=; [ -z \"\$gt\" ] && [ -z \"\$nosc\" ] && [ -n \"\$rbinv\" ] \\
    && [ \"\$(systemctl show -p InvocationID --value getty@\$t.service 2>/dev/null)\" = \"\$rbinv\" ] && rb=1
  kuid=\$(id -u $(q "$KUSER") 2>/dev/null) || kuid=
  if [ -n \"\$hf\" ]; then
    rows=\$(cat \"\$hf\") || { echo 'HELD cannot read the test holders'; exit 0; }
  else
    all=\$(/bin/ps -e -o pid=,tty=,uid=,user=,comm=) || { echo 'HELD cannot list processes (ps -e failed)'; exit 0; }
    rows=\$(printf '%s\n' \"\$all\" | awk -v t=\"\$t\" '\$2 == t' | while read -r p tt id u c; do
      cg=\$(sed -n 's/^0:://p' /proc/\$p/cgroup 2>/dev/null | head -n 1)
      printf '%s %s %s %s %s %s\n' \"\$p\" \"\$tt\" \"\$id\" \"\$u\" \"\${cg:--}\" \"\$c\"
    done)
  fi
  printf '%s\n' \"\$rows\" | awk -v t=\"\$t\" 'NF && \$2 == t' | while read -r p _ id u cg c; do
    case \$cg in */gale-kiosk.service|*/gale-kiosk.service/*) continue ;; esac
    if [ -n \"\$kuid\" ] && [ \"\$id\" = \"\$kuid\" ]; then
      case \$cg in
        */user-\$kuid.slice/user@\$kuid.service/app.slice/app-*.scope|*/user-\$kuid.slice/user@\$kuid.service/init.scope)
          echo \"KIOSK process \$p \$c (user \$u) of the kiosk user's own manager\"; continue ;;
        */user-\$kuid.slice/session-*.scope)
          sid=\${cg##*/session-}; sid=\${sid%.scope}
          if [ -z \"\$nosc\" ] && [ \"\$(loginctl show-session \"\$sid\" -p Service --value 2>/dev/null)\" = gale-kiosk ] \\
             && [ \"\$(loginctl show-session \"\$sid\" -p VTNr --value 2>/dev/null)\" = \"\$n\" ]; then
            echo \"KIOSK process \$p \$c (user \$u) of the kiosk's logind session \$sid\"; continue
          fi ;;
      esac
    fi
    if [ -n \"\$gt\" ] && { case \$cg in *getty@tty1.service*) true ;; *) false ;; esac; }; then
      echo \"GT process \$p \$c (user \$u) of getty@tty1\"
    elif [ -n \"\$rb\" ] && { case \$cg in */getty@\$t.service) true ;; *) false ;; esac; }; then
      echo \"RB process \$p \$c (user \$u) of getty@\$t\"
    else
      echo \"HELD process \$p \$c (user \$u) has \$t as its terminal\"
    fi
  done
  if [ -z $(q "$NO_SYSTEMCTL") ]; then
    for u in getty@\$t.service autovt@\$t.service; do
      a=\$(systemctl is-active \$u 2>/dev/null) || true
      case \$a in active|inactive|failed|activating|deactivating|reloading) ;; *) echo \"HELD cannot read \$u (systemctl is-active: '\$a')\"; continue ;; esac
      [ \"\$a\" = active ] || continue
      if [ -n \"\$gt\" ] && [ \$u = getty@tty1.service ]; then echo \"GT unit \$u is active, with gale-term's drop-in\"
      # autovt@tty1 is gale-term's getty only as another name of getty@tty1.service (getty@.service's
      # Alias=autovt@.service): systemd resolves it to that unit, with gale-term's drop-in.
      elif [ -n \"\$gt\" ] && [ \$u = autovt@tty1.service ] \\
           && [ \"\$(systemctl show -p Id --value \$u 2>/dev/null)\" = getty@tty1.service ] \\
           && case \" \$(systemctl show -p DropInPaths --value \$u 2>/dev/null) \" in *\" \"$(q "${GT_DROPIN#"$ROOT"}")\" \"*) true ;; *) false ;; esac; then
        echo \"GT unit \$u is active: it is getty@tty1.service under another name, with gale-term's drop-in\"
      elif [ -n \"\$rb\" ] && [ \$u = getty@\$t.service ]; then echo \"RB unit \$u is active: the login prompt a failed run's rollback started (invocation \$rbinv)\"
      elif [ -n \"\$rb\" ] && [ \$u = autovt@\$t.service ] \\
           && [ \"\$(systemctl show -p Id --value \$u 2>/dev/null)\" = getty@\$t.service ]; then
        echo \"RB unit \$u is active: it is getty@\$t.service under another name, the login prompt a failed run's rollback started\"
      else echo \"HELD unit \$u is active\"; fi
    done
    units=\$(systemctl list-units --type=service --all --plain --no-legend 2>/dev/null) || { echo 'HELD cannot list units (systemctl failed)'; exit 0; }
    sess=\$(loginctl list-sessions --no-legend 2>/dev/null) || { echo 'HELD cannot list sessions (loginctl failed)'; exit 0; }
    printf '%s\n' \"\$units\" | awk 'NF {print \$1}' | while read -r u; do
      case \$u in gale-kiosk.service|getty@\$t.service|autovt@\$t.service) continue ;; esac
      tp=\$(systemctl show -p TTYPath --value \"\$u\" 2>/dev/null) || { echo \"HELD cannot read \$u's TTYPath (systemctl show failed)\"; continue; }
      [ \"\$tp\" != /dev/\$t ] || echo \"HELD unit \$u has TTYPath=/dev/\$t\"
    done
    printf '%s\n' \"\$sess\" | awk 'NF {print \$1}' | while read -r s; do
      vt=\$(loginctl show-session \"\$s\" -p VTNr --value 2>/dev/null) || { echo \"HELD cannot read session \$s (loginctl show-session failed)\"; continue; }
      [ \"\$vt\" = \"\$n\" ] || continue
      sv=\$(loginctl show-session \"\$s\" -p Service --value 2>/dev/null) || { echo \"HELD cannot read session \$s's service\"; continue; }
      [ \"\$sv\" != gale-kiosk ] || continue
      echo \"HELD logind session \$s (user \$(loginctl show-session \"\$s\" -p Name --value 2>/dev/null), \$sv) is on VT \$n\"
    done
  fi") || die "cannot read who holds $TTY on $HOST; nothing was changed"
HELD=$(grep '^HELD ' <<< "$OWNERS" | sed 's/^HELD //' || true)
KIOSKP=$(grep -c '^KIOSK ' <<< "$OWNERS" || true)
GT=$(grep '^GT ' <<< "$OWNERS" | sed 's/^GT //' || true)
RB=$(grep '^RB ' <<< "$OWNERS" | sed 's/^RB //' || true)
if [ -n "$HELD" ]; then
  printf '%s\n' "$HELD" | sed "s/^/install_gale_kiosk:   /" >&2
  die "$TTY on $HOST is held (above); nothing was changed. Pick a free VT with --vt N"
fi
if [ -n "$RB" ]; then
  say "$TTY on $HOST: the login prompt an earlier run's rollback started ($RBREC), that same invocation:"
  printf '%s\n' "$RB" | sed "s/^/install_gale_kiosk:   /"
  say "  the kiosk takes it again when it starts; a failure gives it back"
fi
# An update in place: the kiosk runs now. A failure then rolls back to it, not to a getty.
WAS_RUNNING=
if [ -z "$NO_SYSTEMCTL" ] && R "test -f $(q "$UNIT")" && [ "$(R 'systemctl is-active gale-kiosk.service' || true)" = active ]; then
  WAS_RUNNING=1
  say "$TTY on $HOST: the gale-web kiosk runs ($KIOSKP of its processes on $TTY); this run updates it in place, and a failure brings it back"
fi
# An earlier install's record: where it put gale-term's drop-in, carried over on a reinstall.
PREV_GT_BK=$(R "[ \"\$(sed -n 's/^takeover=//p' $(q "$STATE") 2>/dev/null | head -n 1)\" = 1 ] && sed -n 's/^gt_backup=//p' $(q "$STATE") | head -n 1 || true")
TAKE_GT=
if R "[ $(q "$TTY") = tty1 ] && test -f $(q "$GT_DROPIN")"; then
  TAKE_GT=1
  say "$TTY on $HOST: gale-term's getty (drop-in $GT_DROPIN)${GT:+:}"
  [ -z "$GT" ] || printf '%s\n' "$GT" | sed "s/^/install_gale_kiosk:   /"
  say "  once the kiosk runs, the drop-in will be moved aside (not deleted) and getty@tty1 disabled, so gale-term no longer starts on tty1; its files stay"
else
  say "$TTY on $HOST: free"
fi

# The core, as it runs: its unit's main process (the old layout), or that process's one direct
# child named appliance-core (install_core.sh's launcher runs the core as its child). The first
# line says which: "main", "child LAUNCHER", or why there is none ("none", "other MAIN:
# CHILDREN", "many MAIN N"); then the core's own argv, one word a line. Other processes are
# named by their program name only, never their arguments.
read -r -d '' CORE_LOOKUP <<'EOF' || true
m=$(systemctl show -p MainPID --value appliance-core.service 2>/dev/null) || { echo none; exit 0; }
[ -n "$m" ] && [ "$m" != 0 ] || { echo none; exit 0; }
a0() { local z; z=$(tr '\0' '\n' < "/proc/$1/cmdline" 2>/dev/null | head -n 1); z=${z##*/}; printf '%s' "${z:-?}"; }
if [ "$(a0 "$m")" = appliance-core ]; then
  echo main; p=$m
else
  p= n=0 kids=
  for c in $(/bin/ps -o pid= --ppid "$m" 2>/dev/null); do
    k=$(a0 "$c"); kids="$kids $k"
    [ "$k" = appliance-core ] || continue
    p=$c; n=$((n + 1))
  done
  [ "$n" -le 1 ] || { echo "many $(a0 "$m") $n"; exit 0; }
  [ -n "$p" ] || { echo "other $(a0 "$m"):${kids:- no child}"; exit 0; }
  echo "child $(a0 "$m")"
fi
tr '\0' '\n' < "/proc/$p/cmdline" 2>/dev/null
EOF
if [ -n "$LOCAL" ] && [ -n "${GALE_KIOSK_TEST_CORE_CMDLINE+x}" ]; then
  ARGV=$(tr ' ' '\n' <<< "$GALE_KIOSK_TEST_CORE_CMDLINE" | grep . || true)
  CORE_HOW=main
elif [ -n "$NO_SYSTEMCTL" ]; then
  ARGV= CORE_HOW=none
else
  ARGV=$(R "$CORE_LOOKUP" || true)
  CORE_HOW=$(head -n 1 <<< "$ARGV")
  ARGV=$(tail -n +2 <<< "$ARGV")
fi
mapfile -t CW <<< "$ARGV"
case $CORE_HOW in
  main) CORE_WHERE="its unit's main process" ;;
  child\ *) CORE_WHERE="the direct child of its unit's main process (${CORE_HOW#child })" ;;
  many\ *) set -- ${CORE_HOW#many }
           die "appliance-core.service's main process ($1) on $HOST has $2 direct children named appliance-core; the core is one. Nothing was changed" ;;
  other\ *) die "appliance-core is not running on $HOST (its unit's main process is ${CORE_HOW#other }, and neither it nor a direct child is appliance-core): install and start the core first (scripts/install_core.sh); nothing was changed" ;;
  *) CORE_WHERE= ;;
esac
[ -n "$CORE_WHERE" ] && [ -n "${CW[0]:-}" ] && [ "$(basename -- "${CW[0]}")" = appliance-core ] \
  || die "appliance-core is not running on $HOST (its unit's main process is '${CW[0]:-none}'): install and start the core first (scripts/install_core.sh); nothing was changed"
say "appliance-core on $HOST: $CORE_WHERE"
WPORT= WROOT= WCONF=
for ((i = 1; i < ${#CW[@]}; i++)); do
  case ${CW[$i]} in
    --config) WCONF=${CW[$((i + 1))]:-} ;;
    --config=*) WCONF=${CW[$i]#--config=} ;;
    --web-port) WPORT=${CW[$((i + 1))]:-} ;;
    --web-port=*) WPORT=${CW[$i]#--web-port=} ;;
    --web-root) WROOT=${CW[$((i + 1))]:-} ;;
    --web-root=*) WROOT=${CW[$i]#--web-root=} ;;
  esac
done
[ -n "$WPORT" ] || die "appliance-core on $HOST runs without --web-port: it serves no operator screen. Install the core with its web screen (--web-port $PORT_WANT --web-root DIR) first; nothing was changed"
[ "$WPORT" = "$PORT_WANT" ] || die "appliance-core on $HOST serves the screen on port $WPORT; gale-web's CSP allows ws://127.0.0.1:$PORT_WANT only. Nothing was changed"
WROOT=${WROOT:-/opt/gale/web}   # the core's own default (appliance-core --help)
# The core's state file, for the wait page's reason: core.json beside its --config, in the
# launcher's data directory (scripts/install_core.sh). Without one, the page gives no reason.
CORE_JSON=
if [[ $WCONF =~ ^/[A-Za-z0-9._/-]+/[A-Za-z0-9._-]+$ ]] && [[ /$WCONF/ != */../* ]]; then
  CORE_JSON=${WCONF%/*}/core.json
  say "the wait page's reason: $CORE_JSON, read by gale-kiosk-state.service as $RUSER"
else
  say "the core runs without --config: the wait page will give no reason"
fi
# Two or more levels under /opt, safe characters only, no . or .. step: never /, /usr, /etc,
# /srv (the store), /home, /var or /opt itself.
if ! [[ $WROOT =~ ^/opt/[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+)+$ ]] || [[ /$WROOT/ == */./* || /$WROOT/ == */../* ]]; then
  die "the core's web root '$WROOT' is not a directory two or more levels under /opt (letters, digits, . _ - only), like /opt/gale/web. Nothing was changed"
fi
WEB=$ROOT$WROOT
# What is there now: nothing, empty, an earlier gale-web build, or something else (refused).
WSTATE=$(R "d=$(q "$WEB")
  if [ ! -e \"\$d\" ]; then echo absent
  elif [ ! -d \"\$d\" ] || [ -L \"\$d\" ]; then echo 'other: not a plain directory'
  elif [ -z \"\$(ls -A \"\$d\")\" ]; then echo empty
  elif [ -f \"\$d/.gale-web-build\" ]; then echo ours
  else
    extra=\$(ls -A \"\$d\" | grep -vx -e index.html -e assets -e OFL.txt | tr '\n' ' ')
    if [ -z \"\$extra\" ] && grep -q '<title>gale-web</title>' \"\$d/index.html\" 2>/dev/null; then echo ours
    else echo \"other: \${extra:-index.html is not a gale-web page}\"; fi
  fi")
case $WSTATE in
  absent|empty|ours) ;;
  *) die "the core's web root $WROOT on $HOST holds something that is not a gale-web build (${WSTATE#other: }); nothing was changed" ;;
esac
say "appliance-core on $HOST serves the screen on 127.0.0.1:$WPORT from $WROOT ($WSTATE)"
[ "$WSTATE" != absent ] || say "  $WROOT is not there yet: it will be made, owned by root, mode 755"

# The kiosk user: absent (made below), or a system user without a shell, in its own group only.
UROW=$(R "getent passwd $(q "$KUSER") || true")
if [ -n "$UROW" ]; then
  IFS=: read -r _ _ KUID _ _ _ USHELL <<< "$UROW"
  case $USHELL in */nologin|*/false) ;; *) die "$KUSER on $HOST has the shell $USHELL; the kiosk user has none. Nothing was changed" ;; esac
  [ "$KUID" -lt 1000 ] || die "$KUSER on $HOST is uid $KUID, a login user's range; the kiosk user is a system user. Nothing was changed"
  KGROUPS=$(R "id -Gn $(q "$KUSER")") || die "cannot read $KUSER's groups on $HOST; nothing was changed"
  [ "$KGROUPS" = "$KUSER" ] || die "$KUSER on $HOST is in the groups '$KGROUPS'; the kiosk user is in its own group only. Nothing was changed"
  say "$KUSER on $HOST: there already, uid $KUID, group $KGROUPS only"
else
  say "$KUSER on $HOST: not there; useradd --system will make it"
fi

# chromium: Linux Mint's own .deb, from Mint's archive.
POLICY_OUT=$(R 'LC_ALL=C apt-cache policy chromium 2>/dev/null') || POLICY_OUT=
CAND=$(sed -n 's/^ *Candidate: //p' <<< "$POLICY_OUT" | head -n 1)
CAND_FROM=$(awk -v c="$CAND" '($1 == c || ($1 == "***" && $2 == c)) {f = 1; next} f && /^ +[0-9]+ / {print $2; exit} f {exit}' <<< "$POLICY_OUT")
case $CAND in
  ''|'(none)') die "no chromium candidate in $HOST's apt; nothing was changed" ;;
  *snap*) die "chromium on $HOST is a snap stub ($CAND); the kiosk needs Mint's .deb. Nothing was changed" ;;
  *linuxmint*) ;;
  *) die "chromium's candidate on $HOST is $CAND, not a Linux Mint build; nothing was changed" ;;
esac
case $CAND_FROM in
  http://packages.linuxmint.com*|https://packages.linuxmint.com*) ;;
  *) die "chromium $CAND on $HOST comes from '${CAND_FROM:-unknown}', not packages.linuxmint.com; nothing was changed" ;;
esac
say "chromium on $HOST: $CAND from $CAND_FROM (Mint's own .deb)"

# What apt would do: nothing removed, nothing installed upgraded outside the kiosk's own set.
APT_ENV="DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=l NEEDRESTART_SUSPEND=1"
APT_ARGS="-y -q --no-install-recommends --no-upgrade install $KPKGS"
if [ -z "$NO_SYSTEMCTL" ]; then
  SIM=$(R "LC_ALL=C $APT_ENV apt-get -s $APT_ARGS") || die "apt-get -s install $KPKGS failed on $HOST; nothing was changed"
  BADAPT=$(awk -v own=" $KPKGS " '
    /^Remv / {print "remove " $2; next}
    /^Inst [^ ]+ \[/ {if (index(own, " " $2 " ") == 0) print "upgrade " $2 " " $3}' <<< "$SIM")
  [ -z "$BADAPT" ] || die "apt would change packages outside the kiosk's own set on $HOST: $(tr '\n' ';' <<< "$BADAPT")nothing was changed"
  say "apt on $HOST would install $(grep -c '^Inst ' <<< "$SIM" || true) package(s), remove none, and upgrade nothing outside $KPKGS"
fi

if [ -n "$DRY" ]; then
  say "dry run: would $([ -n "$UROW" ] || echo 'make the system user gale-kiosk, then ')apt-get install $KPKGS ($CAND) with $APT_ENV"
  say "dry run: would put gale-web ($([ -n "$DIST" ] && echo "$DIST" || echo "built from $COMMIT")) in $WROOT$([ "$WSTATE" != absent ] || echo ' (made first)'), and the launcher, VT helper, PAM file and policy in /opt/gale/kiosk, /etc/pam.d and /etc/chromium/policies/managed"
  say "dry run: would write $UNIT ($TTY, as $KUSER) and its fallback unit, start the kiosk and check it"
  [ -z "$TAKE_GT" ] || say "dry run: then would move $GT_DROPIN aside into /var/backups/gale-kiosk and disable getty@tty1 (gale-term stops showing on tty1; its files stay)"
  say "dry run: then would enable the kiosk. Nothing was changed"
  exit 0
fi

# ---- build and stage here -------------------------------------------------------------------------
STAGE=$REPO/.tmp/install-gale-kiosk/$(UTC)
mkdir -p "$STAGE"
git -C "$REPO" archive --format=tar HEAD apps/gale-web/kiosk | tar -x -C "$STAGE"
KS=$STAGE/apps/gale-web/kiosk
if [ -z "$DIST" ]; then
  NODE_BIN=${GALE_NODE_BIN:-$HOME/.local/opt/node-v22.23.5/bin}
  [ -x "$NODE_BIN/npm" ] || die "no npm in $NODE_BIN (GALE_NODE_BIN), and no --dist"
  git -C "$REPO" archive --format=tar HEAD apps/gale-web | tar -x -C "$STAGE"
  say "building gale-web at $COMMIT"
  (cd "$STAGE/apps/gale-web" && export PATH=$NODE_BIN:$PATH TMPDIR=$STAGE && nice npm ci --no-audit --no-fund && nice npm run build) \
    > "$STAGE/npm.log" 2>&1 || { tail -20 "$STAGE/npm.log" >&2; die "the gale-web build failed"; }
  grep -q '^check-offline: ok' "$STAGE/npm.log" || die "gale-web's offline check did not pass ($STAGE/npm.log)"
  DIST=$STAGE/apps/gale-web/dist
fi
[ -f "$DIST/index.html" ] || die "no $DIST/index.html"
WANT_SHA=$(sha256sum < "$DIST/index.html" | cut -d' ' -f1)
GET_PORT=$WPORT
[ -z "$LOCAL" ] || GET_PORT=${GALE_KIOSK_TEST_WEB_PORT:-$WPORT}   # tests: a server on a free port
get_root() {  # GET / on the core's web port, on HOST: "CODE SHA256", "404 -", or "none WHY"
  R "python3 -I -c '
import hashlib, sys, urllib.error, urllib.request
o = urllib.request.build_opener(urllib.request.ProxyHandler({}))
try:
    r = o.open(sys.argv[1], timeout=10); b = r.read(); print(r.status, hashlib.sha256(b).hexdigest())
except urllib.error.HTTPError as e:
    print(e.code, \"-\")
except Exception as e:
    print(\"none\", type(e).__name__)
' http://127.0.0.1:$GET_PORT/" || echo "none python3-failed"
}
# The launcher's stop takes at most 3 x KSTOP_S + 2 s (gale-kiosk-launch, GALE_KIOSK_STOP_S);
# the unit's TimeoutStopSec is derived from it, with room, and checked here.
KSTOP_S=5
KTIMEOUT_S=$((3 * KSTOP_S + 10))
[ $((3 * KSTOP_S + 2)) -lt "$KTIMEOUT_S" ] || die "internal: TimeoutStopSec $KTIMEOUT_S s does not cover the launcher's stop"
cat > "$STAGE/gale-kiosk.service" <<EOF
# The gale-web kiosk on $TTY, as $KUSER (docs/gale-kiosk.md). Written by greybeard-ale
# scripts/install_gale_kiosk.sh at $COMMIT; install_gale_kiosk.sh HOST --uninstall removes it.
# A PAM session (/etc/pam.d/gale-kiosk) registers it with logind on $TTY, so logind gives
# cage the seat. Its Wayland socket is in $KUSER's own runtime directory, which no other
# user can open. It opens the wait page (/opt/gale/kiosk/wait.html; gale-kiosk-state.service
# gives its reason), which opens the core's screen on 127.0.0.1:$WPORT as soon as it answers.
# It starts nothing else.
# Restart=always: a crash starts it again. At most 5 starts in 120 s; past that systemd gives
# up, and gale-kiosk-fallback.service (OnFailure=) gives $TTY its getty back. systemd runs
# OnFailure= on every failure, so the fallback decides (gale-kiosk-vt fallback): only a kiosk
# that is failed, with no job, and either refused by the start limit or last stopped without
# being asked. ExecStopPost records whether each stop was asked for (gale-kiosk-vt stopped).
# So a requested stop or restart never starts the getty, even when cage aborts on SIGTERM.
# A missing cage, chromium, gale-web page or wait page is a failed ExecStartPre, not a Condition: a skipped unit
# would leave $TTY blank, a failed one ends in the start limit and the getty. The getty is
# stopped by the last ExecStartPre; the kiosk then shows the wait page or gale-web, so $TTY is
# never blank while the kiosk runs, however long the core is down.
[Unit]
Description=gale-web kiosk (cage and chromium) on $TTY
Wants=dbus.socket systemd-logind.service gale-kiosk-state.service
After=dbus.socket systemd-logind.service systemd-user-sessions.service appliance-core.service gale-kiosk-state.service
After=getty@$TTY.service
StartLimitIntervalSec=120
StartLimitBurst=5
OnFailure=gale-kiosk-fallback.service

[Service]
User=$KUSER
PAMName=gale-kiosk
StateDirectory=gale-kiosk
StateDirectoryMode=0700
Environment=LANG=C.UTF-8 HOME=/var/lib/gale-kiosk GALE_KIOSK_STATE=/var/lib/gale-kiosk
Environment=GALE_KIOSK_URL=http://127.0.0.1:$WPORT/ GALE_KIOSK_PORT=$WPORT GALE_KIOSK_STOP_S=$KSTOP_S
ExecStartPre=/usr/bin/test -x /usr/bin/cage
ExecStartPre=/usr/bin/test -x /usr/lib/chromium/chromium
ExecStartPre=/usr/bin/test -f $WROOT/index.html
ExecStartPre=/usr/bin/test -f /opt/gale/kiosk/wait.html
ExecStartPre=/usr/bin/test -f /opt/gale/kiosk/wait.js
# The getty goes only now, from inside a start that runs: not by Conflicts=, which stops it
# even for a start the start limit then refuses (systemd 255), leaving $TTY blank with no
# OnFailure= to bring it back.
# Stopping the getty hangs up $TTY, and the hangup reaches the process that holds it as its terminal:
# this very ExecStartPre (StandardInput=tty-fail), so the first start at boot died with SIGHUP and
# only Restart=always, 5 s later, brought it up. SIGHUP is ignored for the stop, so the start goes on.
ExecStartPre=+/bin/sh -c 'trap "" HUP; exec /bin/systemctl stop getty@$TTY.service autovt@$TTY.service'
ExecStart=/opt/gale/kiosk/gale-kiosk-launch
ExecStopPost=-+/opt/gale/kiosk/gale-kiosk-vt stopped
# SIGTERM to the launcher only: it ends chromium, then cage, and exits 0 (gale-kiosk-launch).
# What is left when it has gone gets SIGKILL.
KillMode=mixed
# At most 3 x GALE_KIOSK_STOP_S + 2 s for the launcher's stop; this leaves room.
TimeoutStopSec=$KTIMEOUT_S
TTYPath=/dev/$TTY
TTYReset=yes
TTYVHangup=yes
TTYVTDisallocate=yes
StandardInput=tty-fail
StandardOutput=journal
StandardError=journal
UtmpIdentifier=$TTY
UtmpMode=user
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
cat > "$STAGE/gale-kiosk-fallback.service" <<EOF
# gale-kiosk.service's OnFailure=, which systemd runs on every failure of the kiosk. It starts
# getty@$TTY (a login prompt) only when systemd has given up on the kiosk, so $TTY is never
# blank; on any other failure (a stop or restart where cage aborted, a crash being restarted)
# it does nothing (gale-kiosk-vt fallback). No start limit of its own: it runs once per kiosk
# failure, and the run that matters is the last. Written by greybeard-ale
# scripts/install_gale_kiosk.sh at $COMMIT.
[Unit]
Description=Give $TTY its getty back when the gale-web kiosk gives up
StartLimitIntervalSec=0

[Service]
Type=oneshot
ExecStart=/opt/gale/kiosk/gale-kiosk-vt fallback $VT
EOF
cat > "$STAGE/gale-kiosk-state.service" <<EOF
# The wait page's reason (gale-kiosk-vt state): as $RUSER, the station user, who can read the
# core's core.json, it writes /run/gale-kiosk/state.js every 2 s with a fixed sentence for the
# core's state, and nothing else of core.json. gale-kiosk.service wants it; it stops and
# restarts with the kiosk (PartOf=), and its failure fails nothing of the kiosk's. Written by
# greybeard-ale scripts/install_gale_kiosk.sh at $COMMIT.
[Unit]
Description=Why the message core is not answering, for the gale-web kiosk's wait page
PartOf=gale-kiosk.service

[Service]
User=$RUSER
RuntimeDirectory=gale-kiosk
RuntimeDirectoryMode=0755
${CORE_JSON:+Environment=GALE_KIOSK_CORE_JSON=$CORE_JSON
}ExecStart=/opt/gale/kiosk/gale-kiosk-vt state
Restart=always
RestartSec=5
EOF

# ---- HOST: user, packages, files ---------------------------------------------------------------
BK=$(newbackup)
copy_in "$BK" "$UNIT" "$FALLBACK" "$STATEUNIT" "$PAM" "$POLICY" "$KDIR/gale-kiosk-launch" "$KDIR/gale-kiosk-vt" \
  "$KDIR/gale-kiosk-walk-relay" "$WALKDROP" "$KDIR/wait.html" "$KDIR/wait.js" "$KDIR/wait.css" "$STATE"
say "backups in $BK"
if [ -z "$NO_SYSTEMCTL" ]; then
  if [ -z "$UROW" ]; then
    R "$SUDO useradd --system --user-group --home-dir /var/lib/gale-kiosk --no-create-home --shell /usr/sbin/nologin --comment 'gale-web kiosk' $(q "$KUSER")" \
      || die "useradd $KUSER failed on $HOST"
  fi
  # The walk comes in as the station user: it joins the kiosk user's group, which owns the walk
  # socket's directory and nothing else that user could read.
  R "$SUDO usermod -aG $(q "$KUSER") $(q "$RUSER")" || die "usermod -aG $KUSER $RUSER failed on $HOST"
  say "kiosk user on $HOST: $(R "id $(q "$KUSER")")"
  R "$SUDO env $APT_ENV apt-get $APT_ARGS" || die "apt-get install failed on $HOST (tty1 was not touched)"
  say "installed: $(R "dpkg-query -W -f '\${Package} \${Version}\n' $KPKGS" | tr '\n' ';')"
fi
mkdirs "$KDIR" || die "could not make $KDIR on $HOST"
mkdirs "$(dirname "$WEB")" || die "could not make the directories above $WROOT on $HOST"
put 755 "$KS/gale-kiosk-launch" "$KDIR/gale-kiosk-launch"
put 755 "$KS/gale-kiosk-vt" "$KDIR/gale-kiosk-vt"
put 755 "$KS/gale-kiosk-walk-relay" "$KDIR/gale-kiosk-walk-relay"
for f in wait.html wait.js wait.css; do put 644 "$KS/$f" "$KDIR/$f"; done
put 644 "$KS/gale-kiosk.pam" "$PAM"
put 644 "$KS/gale-kiosk-policy.json" "$POLICY"
# A stale half-made copy from an earlier run is moved aside, never written into.
R "[ ! -e $(q "$WEB.new") ] || $SUDO mv -T $(q "$WEB.new") $(q "$WEB.new.stale-$(UTC)")"
R "$SUDO mkdir -m 755 $(q "$WEB.new") && $SUDO tar -x -C $(q "$WEB.new") --no-same-owner" < <(tar -C "$DIST" -cf - .)
printf '%s\n' "$COMMIT" | R "$SUDO tee $(q "$WEB.new/.gale-web-build") >/dev/null"
PREV_WEB=$WEB.prev-$(UTC)
R "set -e; $SUDO chmod -R u=rwX,go=rX $(q "$WEB.new")
   if [ -d $(q "$WEB") ]; then $SUDO mv -T $(q "$WEB") $(q "$PREV_WEB"); fi
   $SUDO mv -T $(q "$WEB.new") $(q "$WEB")"
R "test -d $(q "$PREV_WEB")" || PREV_WEB=
say "installed gale-web in $WROOT, /opt/gale/kiosk, the PAM file and the policy"
# The core settles its web root once, at its start (core 0fb6c5b; the core repo's issue 3, ask 17). When
# the root was missing or empty as this run began, a core that started before gale-web was in it
# answers 404: it is restarted once, here, before the kiosk or the VT is touched. Otherwise it is
# left alone.
CORE_RESTARTED=
if [ -n "$NO_SYSTEMCTL" ]; then
  :
elif [ "$WSTATE" = absent ] || [ "$WSTATE" = empty ]; then
  read -r PRE_CODE _ <<< "$(get_root)"
  if [ "$PRE_CODE" = 404 ]; then
    say "GET / on 127.0.0.1:$WPORT answers 404: $WROOT was $([ "$WSTATE" = absent ] && echo 'made by this run' || echo 'empty') after appliance-core started, and the core settles its web root at its start. Restarting appliance-core.service once, so it serves gale-web"
    R "$SUDO systemctl restart appliance-core.service" \
      || die "systemctl restart appliance-core.service failed on $HOST: the core may be down (sudo systemctl status appliance-core.service). tty1 was not touched"
    CORE_RESTARTED=1
    for _ in $(seq $(( (${GALE_KIOSK_START_WAIT_S:-120} + 1) / 2 ))); do
      read -r PRE_CODE _ <<< "$(get_root)"
      [ "$PRE_CODE" = none ] || break
      sleep 2
    done
    [ "$PRE_CODE" != 404 ] || die "GET / on 127.0.0.1:$WPORT on $HOST still answers 404 after this run restarted appliance-core once: the core does not serve $WROOT. tty1 was not touched"
    say "restarted appliance-core.service once; GET / on 127.0.0.1:$WPORT now answers $PRE_CODE"
  else
    say "appliance-core not restarted: GET / on 127.0.0.1:$WPORT answers ${PRE_CODE:-nothing}, not 404"
  fi
else
  say "appliance-core not restarted: its web root held gale-web when this run began"
fi
put 644 "$STAGE/gale-kiosk.service" "$UNIT"
put 644 "$STAGE/gale-kiosk-fallback.service" "$FALLBACK"
put 644 "$STAGE/gale-kiosk-state.service" "$STATEUNIT"
sed "s/@WALK_USER@/$RUSER/" "$KS/gale-kiosk-walk.conf" > "$STAGE/walk.conf"
put 644 "$STAGE/walk.conf" "$WALKDROP"
say "wrote $UNIT ($TTY, as $KUSER), $FALLBACK and $STATEUNIT; not enabled yet"

# ---- the VT: start and check the kiosk, then take tty1 over; any failure rolls back -----------------
MOVED=
ARMED=
# The files this run replaced, as backed up in BK (same names), for an update's rollback.
OWN_FILES=("$UNIT" "$FALLBACK" "$STATEUNIT" "$PAM" "$POLICY" "$KDIR/gale-kiosk-launch" "$KDIR/gale-kiosk-vt"
           "$KDIR/gale-kiosk-walk-relay" "$WALKDROP"
           "$KDIR/wait.html" "$KDIR/wait.js" "$KDIR/wait.css")
# Wait up to $1 s for a chromium process of gale-kiosk's to hold an established connection to the web
# port; sets conn to its pid, empty when none does.
wait_connected() {
  local _ p
  conn=
  for _ in $(seq $(( ($1 + 1) / 2 ))); do
    KPIDS=$(R "pgrep -u $(q "$KUSER") -x chromium || true" | tr '\n' ' ')
    EST=$(R "$SUDO ss -Htnp state established '( dport = :$WPORT )'" || true)
    for p in $KPIDS; do
      if grep -q "\"chromium\",pid=$p," <<< "$EST"; then conn=$p; return 0; fi
    done
    sleep 2
  done
  return 1
}
# The evidence for a failed connection wait: gale-kiosk's recent journal and every connection to the web port.
conn_evidence() {
  R "$SUDO journalctl -u gale-kiosk.service -n 20 --no-pager" >&2 || true
  echo "install_gale_kiosk: connections to 127.0.0.1:$WPORT on $HOST (ss -Htnp, all states):" >&2
  R "$SUDO ss -Htnp '( dport = :$WPORT )'" >&2 || true
}
rollback_update() {  # put the previous kiosk back and start it; 0 when it runs again
  local f b ok=
  echo "install_gale_kiosk: rolling back to the previous kiosk (it ran when this run began)" >&2
  SC "$SUDO systemctl stop gale-kiosk.service" >&2
  for f in "${OWN_FILES[@]}"; do
    b=$BK/$(basename "$f")
    R "[ ! -f $(q "$b") ] || $SUDO cp -p $(q "$b") $(q "$f")"
  done
  if [ -n "${PREV_WEB:-}" ]; then
    R "$SUDO mv -T $(q "$WEB") $(q "$WEB.failed-$(UTC)") && $SUDO mv -T $(q "$PREV_WEB") $(q "$WEB")" \
      && echo "install_gale_kiosk: put the previous gale-web back in $WROOT (this run's is $WROOT.failed-*)" >&2
  fi
  echo "install_gale_kiosk: put the previous kiosk's files back from $BK" >&2
  SC "$SUDO systemctl daemon-reload && $SUDO systemctl restart gale-kiosk.service" >&2 || return 1
  # The same test as the install: active, and chromium connected to the web port, not merely running.
  if [ "$(R 'systemctl is-active gale-kiosk.service' || true)" = active ] && wait_connected "${GALE_KIOSK_START_WAIT_S:-120}"; then ok=1; fi
  if [ -z "$ok" ]; then
    echo "install_gale_kiosk: the previous kiosk did not come back: it is not active, or no chromium process of $KUSER's holds a connection to 127.0.0.1:$WPORT within ${GALE_KIOSK_START_WAIT_S:-120} s" >&2
    conn_evidence
    return 1
  fi
  echo "install_gale_kiosk: the previous kiosk runs again on $TTY; it stays enabled" >&2
}
rollback() {
  set +e
  if [ -n "$WAS_RUNNING" ] && rollback_update; then return 0; fi
  echo "install_gale_kiosk: rolling back the VT" >&2
  SC "$SUDO systemctl stop gale-kiosk.service" >&2
  R "$SUDO rm -f $(q "$WANTS")"
  if [ -n "$MOVED" ] && ! R "test -e $(q "$GT_DROPIN")"; then
    R "$SUDO mkdir -p $(q "$(dirname "$GT_DROPIN")") && $SUDO cp -p $(q "$BK/MOVED-gale-term.conf") $(q "$GT_DROPIN")"
    echo "install_gale_kiosk: put gale-term's drop-in back from $BK/MOVED-gale-term.conf" >&2
  fi
  SC "$SUDO systemctl daemon-reload" >&2
  # The VT gets its getty back, whatever was there: gale-term when its drop-in is in place,
  # else a login prompt (on a reinstall the earlier install had disabled it). Never blank.
  if [ "$TTY" = tty1 ]; then SC "$SUDO systemctl enable -q getty@tty1.service" >&2; fi
  SC "$SUDO systemctl start getty@$TTY.service" >&2
  if [ "$TTY" = tty1 ] && R "test -e $(q "$GT_DROPIN")"; then
    echo "install_gale_kiosk: getty@$TTY started again: gale-term is back on tty1" >&2
  else
    echo "install_gale_kiosk: getty@$TTY started again (a login prompt)" >&2
    # Recorded, so a rerun takes this one login prompt back (its InvocationID), and no other.
    inv=
    [ -n "$NO_SYSTEMCTL" ] || inv=$(R "systemctl show -p InvocationID --value getty@$TTY.service" 2>/dev/null) || inv=
    if [[ $inv =~ ^[0-9a-f]{32}$ ]] \
       && printf 'vt=%s\nunit=getty@%s.service\ninvocation=%s\nat=%s\n' "$VT" "$TTY" "$inv" "$(UTC)" | R "$SUDO tee $(q "$RBREC") >/dev/null"; then
      echo "install_gale_kiosk: recorded it in $RBREC: a rerun of this installer takes that login prompt back" >&2
    fi
  fi
  echo "install_gale_kiosk: the kiosk is stopped and not enabled; its files stay for a look" >&2
}
trap 'rc=$?; if [ -n "$ARMED" ]; then ARMED=; rollback; fi; exit $rc' EXIT
ARMED=1

if [ -n "$NO_SYSTEMCTL" ]; then
  say "--no-systemctl: the kiosk was not started or checked"
else
  START_WAIT_S=${GALE_KIOSK_START_WAIT_S:-120}
  R "$SUDO systemctl daemon-reload && $SUDO systemctl restart gale-kiosk.service" || die "gale-kiosk did not start on $HOST"
  ok=
  for _ in $(seq $(( (START_WAIT_S + 1) / 2 ))); do
    if [ "$(R 'systemctl is-active gale-kiosk.service' || true)" = active ] && [ -n "$(R "pgrep -u $(q "$KUSER") -x chromium || true")" ] \
       && [ "$(R 'systemctl is-active gale-kiosk-state.service' || true)" = active ]; then ok=1; break; fi
    sleep 2
  done
  if [ -z "$ok" ]; then
    R "$SUDO journalctl -u gale-kiosk.service -n 20 --no-pager" >&2 || true
    R "$SUDO journalctl -u gale-kiosk-state.service -n 5 --no-pager" >&2 || true
    die "gale-kiosk is not running chromium as $KUSER, with gale-kiosk-state.service active, on $HOST within $START_WAIT_S s"
  fi
  LISTEN=$(R "$SUDO ss -Hltnp") || die "cannot read $HOST's TCP listeners (sudo ss -Hltnp)"
  KLISTEN=$(grep -E '"(chromium|cage)"' <<< "$LISTEN" || true)
  [ -z "$KLISTEN" ] || die "chromium or cage listens on TCP on $HOST (no DevTools port is allowed): $(tr '\n' ' ' <<< "$KLISTEN")"
  say "gale-kiosk: active on $TTY, chromium as $KUSER, gale-kiosk-state active, no chromium or cage TCP listener"

  # The screen loads, before tty1 is taken: (a) GET / on the core's web port is 200 with this
  # build's index.html, byte for byte; (b) a chromium process of gale-kiosk's holds an
  # established connection to the web port. Either failing rolls back.
  GOT=$(get_root)
  read -r GOT_CODE GOT_SHA <<< "$GOT"
  case $GOT_CODE in
    200) [ "$GOT_SHA" = "$WANT_SHA" ] \
           || die "GET / on 127.0.0.1:$WPORT on $HOST answers 200 but not with this build's index.html (sha256 $GOT_SHA, want $WANT_SHA): the core serves another web root than $WROOT" ;;
    404) [ -z "$CORE_RESTARTED" ] || die "GET / on 127.0.0.1:$WPORT on $HOST answers 404 again, after this run restarted appliance-core once: the core serves no page from $WROOT"
         die "GET / on 127.0.0.1:$WPORT on $HOST answers 404: the core serves no page. appliance-core settles its web root once, when it starts (core 0fb6c5b; the core repo's issue 3, ask 17). The fix: restart appliance-core once (sudo systemctl restart appliance-core.service on $HOST), then run this installer again. This installer restarts the core itself only when the web root was missing or empty as it began" ;;
    *) die "GET / on 127.0.0.1:$WPORT on $HOST did not answer 200 ($GOT_CODE ${GOT_SHA:-}): the screen does not load" ;;
  esac
  say "GET / on 127.0.0.1:$WPORT: 200, this build's index.html (sha256 $WANT_SHA)"
  wait_connected "$START_WAIT_S" || true
  [ -n "$conn" ] || { conn_evidence; die "no chromium process of $KUSER's holds a connection to 127.0.0.1:$WPORT on $HOST within $START_WAIT_S s: the screen did not load"; }
  say "chromium (pid $conn, $KUSER) is connected to 127.0.0.1:$WPORT: the screen loads"
fi

if [ -n "$TAKE_GT" ]; then
  R "$SUDO mv $(q "$GT_DROPIN") $(q "$BK/MOVED-gale-term.conf")" || die "could not move gale-term's drop-in aside"
  MOVED=1
  SC "$SUDO systemctl daemon-reload && $SUDO systemctl disable -q getty@tty1.service" || die "could not disable getty@tty1"
  say "moved gale-term's tty1 drop-in to $BK/MOVED-gale-term.conf (not deleted) and disabled getty@tty1: gale-term no longer starts on tty1. Its files stay; --uninstall puts the drop-in back"
fi
R "$SUDO mkdir -p $(q "$(dirname "$WANTS")") && $SUDO ln -sfn ../gale-kiosk.service $(q "$WANTS")" || die "could not enable gale-kiosk"
GT_BK=; TOOK=0
if [ -n "$TAKE_GT" ]; then GT_BK=$BK; TOOK=1; elif [ -n "$PREV_GT_BK" ]; then GT_BK=$PREV_GT_BK; TOOK=1; fi
# The boot target. On a stock desktop (Mint) the default is graphical.target, which puts lightdm in
# front of the kiosk on the same display. The kiosk is a multi-user.target service: set it as the
# default, and record what it was, so --uninstall puts that back. Left alone when it already is.
NOW_DEF=; [ -n "$NO_SYSTEMCTL" ] || NOW_DEF=$(R 'systemctl get-default' || true)
PREV_DEF=$(R "sed -n 's/^prev_default=//p' $(q "$STATE") 2>/dev/null | head -n 1" || true)   # a reinstall keeps the first record
SET_DEF=
if [ -n "$NOW_DEF" ] && [ "$NOW_DEF" != multi-user.target ]; then PREV_DEF=$NOW_DEF; SET_DEF=1; fi
printf 'commit=%s\nbackup=%s\nvt=%s\ntakeover=%s\ngt_backup=%s\ninstalled=%s\nprev_default=%s\n' "$COMMIT" "$BK" "$VT" "$TOOK" "$GT_BK" "$(UTC)" "$PREV_DEF" \
  | R "$SUDO tee $(q "$STATE") >/dev/null" || die "could not write $STATE"
ARMED=
R "$SUDO rm -f $(q "$RBREC")" || true
say "enabled gale-kiosk; this install's record is $STATE"
if [ -n "$SET_DEF" ]; then
  R "$SUDO systemctl set-default -q multi-user.target" || die "could not set multi-user.target as the default boot target on $HOST (it was $NOW_DEF); the kiosk is installed and enabled"
  say "boot target: multi-user.target (was $NOW_DEF, so the display manager no longer starts in front of the kiosk); --uninstall puts $PREV_DEF back"
fi
say "done: $HOST $TTY runs the gale-web kiosk at $COMMIT"
