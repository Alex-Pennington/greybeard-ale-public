#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
#
# scripts/install_gale_kiosk.sh against a Mint-like target that is a directory on munin, not a
# host (--local --root DIR). Nothing is installed anywhere and no host is reached.
#
#   scripts/test_install_gale_kiosk.sh [--dist DIR] [--boot-only]
#
# The fake target has gale-term's tty1 getty drop-in (as scripts/install_gale_term.sh writes
# it). Two kinds of run:
#   - --no-systemctl: the installer's file work only;
#   - stand-ins: a directory of fake systemctl, loginctl, apt-get, apt-cache, useradd,
#     getent, id, pgrep, ss, journalctl and dpkg-query on PATH (GALE_KIOSK_FAKE_BIN), each
#     logging what it was asked and answering as FAKE_* says. The installer refuses --local
#     without --no-systemctl unless every one of them resolves there, so munin's own
#     systemctl is never run. Units' states live in the run's own directory.
# The core's command line comes from GALE_KIOSK_TEST_CORE_CMDLINE, except in the core-layout
# cases: there real process trees run on munin under the run's directory (a copy of bash named
# appliance-core, as the unit's main process or under a launcher), the fake systemctl names the
# tree's top as MainPID (FAKE_MAINPID), and the installer reads /proc. They are killed at the
# end. VT checks use fixture processes only, independent of the host console.
# Each run has its own directory, .tmp/install-test/<UTC>/, left in place.
set -euo pipefail

REPO=$(cd "$(dirname "$0")/.." && pwd)
BOOT_ONLY=
DIST=$REPO/apps/gale-web/dist
while [ $# -gt 0 ]; do
  case $1 in
    --boot-only) BOOT_ONLY=1; shift ;;
    --dist) DIST=$2; shift 2 ;;
    -h|--help) sed -n '3,/^set -euo/p' "$0" | sed '$d'; exit 0 ;;
    *) echo "unknown option $1" >&2; exit 2 ;;
  esac
done
[ -f "$DIST/index.html" ] || { echo "no $DIST/index.html (npm run build in apps/gale-web)" >&2; exit 2; }
RUN=$REPO/.tmp/install-test/$(date -u +%Y%m%dT%H%M%SZ)
if [ -n "$BOOT_ONLY" ]; then RUN=$(mktemp -d); fi
F=$RUN/fakes
mkdir -p "$F"
I=$REPO/scripts/install_gale_kiosk.sh
PASS=0 FAIL=0
ok() { PASS=$((PASS + 1)); echo "test_install_gale_kiosk: ok    $*"; }
bad() { FAIL=$((FAIL + 1)); echo "test_install_gale_kiosk: FAIL  $*"; }
check() { local what=$1; shift; if "$@"; then ok "$what"; else bad "$what"; fi; }
fails() { ! "$@"; }

# ---- the stand-ins ------------------------------------------------------------------------------
# Every call is logged to $FAKE_LOG; units' states are files in $FAKE_STATE. FAKE_FAIL is a
# regex: a systemctl call whose words match it fails.
cat > "$F/systemctl" <<'EOF'
#!/bin/bash
echo "systemctl $*" >> "$FAKE_LOG"
if [ -n "${FAKE_FAIL:-}" ] && [[ "systemctl $*" =~ $FAKE_FAIL ]]; then echo "fake: refused" >&2; exit 1; fi
st() { cat "$FAKE_STATE/$1" 2>/dev/null || echo inactive; }
units() { local a; for a in "$@"; do case $a in *.service) echo "$a" ;; esac; done; }
newinv() { od -An -N16 -tx1 /dev/urandom | tr -d ' \n' > "$FAKE_STATE/$1.inv"; }   # each start is a new invocation
case $1 in
  is-active) st "$2"; [ "$(st "$2")" = active ] ;;
  start|restart)
    for u in $(units "$@"); do
      newinv "$u"
      case $u in appliance-core.service) date +%s%N >> "$FAKE_STATE/appliance-core.restarted" ;; esac   # FAKE_WEB=settle-*: the core serves its root from now
      case $u in gale-kiosk.service) echo inactive > "$FAKE_STATE/getty@tty1.service"; rm -f "$FAKE_STATE/getty@tty1.service.inv"   # its ExecStartPre stops the getty
        [ "${FAKE_STATEUNIT:-up}" = down ] && echo failed > "$FAKE_STATE/gale-kiosk-state.service" \
          || echo active > "$FAKE_STATE/gale-kiosk-state.service" ;; esac   # its Wants=
      case $u in getty@tty1.service) [ "$(st gale-kiosk.service)" != active ] || echo inactive > "$FAKE_STATE/gale-kiosk.service" ;; esac
      echo active > "$FAKE_STATE/$u"
    done ;;
  stop) for u in $(units "$@"); do echo inactive > "$FAKE_STATE/$u"; rm -f "$FAKE_STATE/$u.inv"; done ;;
  disable) for u in $(units "$@"); do echo disabled > "$FAKE_STATE/$u.enabled"; case " $* " in *" --now "*) echo inactive > "$FAKE_STATE/$u"; rm -f "$FAKE_STATE/$u.inv" ;; esac; done ;;
  enable) for u in $(units "$@"); do echo enabled > "$FAKE_STATE/$u.enabled"; done ;;
  daemon-reload) ;;
  get-default) cat "$FAKE_STATE/default-target" 2>/dev/null || echo "${FAKE_DEFAULT:-graphical.target}" ;;   # Mint's stock default
  set-default) for a in "$@"; do case $a in *.target) echo "$a" > "$FAKE_STATE/default-target" ;; esac; done ;;
  list-units) printf '%s\n' "getty@tty1.service loaded active running Getty on tty1" "appliance-core.service loaded active running core" ;;
  show)   # FAKE_AUTOVT: alias (autovt@tty1 is getty@tty1 under another name) or separate (its own unit, no drop-in)
    case "$*" in
      *MainPID*) echo "${FAKE_MAINPID:-4242}" ;;
      *"-p Id "*autovt@tty1.service*) [ "${FAKE_AUTOVT:-alias}" = alias ] && echo getty@tty1.service || echo autovt@tty1.service ;;
      *"-p Id "*getty@tty1.service*) echo getty@tty1.service ;;
      *"-p DropInPaths "*autovt@tty1.service*) [ "${FAKE_AUTOVT:-alias}" = alias ] && echo /etc/systemd/system/getty@tty1.service.d/gale-term.conf || echo "" ;;
      *"-p DropInPaths "*getty@tty1.service*) echo /etc/systemd/system/getty@tty1.service.d/gale-term.conf ;;
      *"-p InvocationID "*)   # the unit's current invocation, empty when inactive; autovt@tty1 as its alias
        u=${*: -1}; [ "$u" = autovt@tty1.service ] && [ "${FAKE_AUTOVT:-alias}" = alias ] && u=getty@tty1.service
        cat "$FAKE_STATE/$u.inv" 2>/dev/null || echo "" ;;
      *) echo "" ;;
    esac ;;
  *) echo "fake systemctl: $*" >&2; exit 1 ;;
esac
EOF
cat > "$F/loginctl" <<'EOF'
#!/bin/bash
# show-session SID -p Service|VTNr --value: from FAKE_SESSIONS, "SID:SERVICE:VT ..."
echo "loginctl $*" >> "$FAKE_LOG"
case $1 in
  list-sessions) exit 0 ;;
  show-session)
    for e in ${FAKE_SESSIONS:-}; do
      IFS=: read -r sid svc vt <<< "$e"
      [ "$sid" = "$2" ] || continue
      case "$*" in *"-p Service"*) echo "$svc" ;; *"-p VTNr"*) echo "$vt" ;; *) exit 1 ;; esac
      exit 0
    done
    exit 1 ;;
  *) exit 1 ;;
esac
EOF
cat > "$F/apt-cache" <<'EOF'
#!/bin/bash
case ${FAKE_APT:-mint} in
  mint) v=158.0.8127.88~linuxmint1+mint22.3; o="http://packages.linuxmint.com zena/upstream" ;;
  snap) v=2:1snap1-0ubuntu2; o="http://archive.ubuntu.com/ubuntu noble/universe" ;;
  ubuntu) v=130.0.6723.58-0ubuntu1; o="http://archive.ubuntu.com/ubuntu noble/universe" ;;
  elsewhere) v=158.0.8127.88~linuxmint1+mint22.3; o="http://mirror.example.invalid/mint zena/upstream" ;;
esac
printf 'chromium:\n  Installed: (none)\n  Candidate: %s\n  Version table:\n     %s 500\n        500 %s amd64 Packages\n' "$v" "$v" "$o"
EOF
cat > "$F/apt-get" <<'EOF'
#!/bin/bash
echo "apt-get NEEDRESTART_MODE=${NEEDRESTART_MODE:-unset} NEEDRESTART_SUSPEND=${NEEDRESTART_SUSPEND:-unset} $*" >> "$FAKE_LOG"
case " $* " in
  *" -s "*)
    echo "Inst cage (0.1.5+20240127-2build1 Ubuntu:24.04/noble [amd64])"
    echo "Inst chromium (158.0.8127.88~linuxmint1+mint22.3 linuxmint:22.3/zena [amd64])"
    case ${FAKE_APT_SIM:-} in
      upgrade-libc) echo "Inst libc6 [2.39-0ubuntu8.3] (2.39-0ubuntu8.4 Ubuntu:24.04/noble-updates [amd64])" ;;
      remove) echo "Remv snapd [2.63]" ;;
      upgrade-own) echo "Inst libpam-systemd [255.4-1ubuntu8] (255.4-1ubuntu8.4 Ubuntu:24.04/noble-updates [amd64])" ;;
    esac
    echo "Conf cage (0.1.5+20240127-2build1 Ubuntu:24.04/noble [amd64])" ;;
esac
exit 0
EOF
cat > "$F/useradd" <<'EOF'
#!/bin/bash
echo "useradd $*" >> "$FAKE_LOG"; touch "$FAKE_STATE/user-made"
EOF
cat > "$F/getent" <<'EOF'
#!/bin/bash
if [ "$1 $2" = "passwd gale-kiosk" ]; then
  row="gale-kiosk:x:999:999:gale-web kiosk:/var/lib/gale-kiosk:/usr/sbin/nologin"
  case ${FAKE_KUSER:-absent} in
    absent) [ -f "$FAKE_STATE/user-made" ] && echo "$row" || exit 2 ;;
    ok|extra-group) echo "$row" ;;
    shell) echo "${row%:*}:/bin/bash" ;;
  esac
  exit 0
fi
exec /usr/bin/getent "$@"
EOF
cat > "$F/id" <<'EOF'
#!/bin/bash
case " $* " in
  *" gale-kiosk "*)
    case $1 in
      -Gn) [ "${FAKE_KUSER:-}" = extra-group ] && echo "gale-kiosk video" || echo gale-kiosk ;;
      -u) echo 999 ;;
      *) echo "uid=999(gale-kiosk) gid=999(gale-kiosk) groups=999(gale-kiosk)" ;;
    esac ;;
  *) exec /usr/bin/id "$@" ;;
esac
EOF
cat > "$F/pgrep" <<'EOF'
#!/bin/bash
# FAKE_CHROMIUM_FAIL_N: the first N calls find no chromium (a new kiosk that does not come up).
echo "pgrep $*" >> "$FAKE_LOG"
n=$(( $(cat "$FAKE_STATE/pgrep-n" 2>/dev/null || echo 0) + 1 )); echo "$n" > "$FAKE_STATE/pgrep-n"
[ "$n" -gt "${FAKE_CHROMIUM_FAIL_N:-0}" ] || exit 1
[ "${FAKE_CHROMIUM:-up}" = up ] && [ "$(cat "$FAKE_STATE/gale-kiosk.service" 2>/dev/null)" = active ] && { echo 5555; exit 0; }
exit 1
EOF
cat > "$F/ss" <<'EOF'
#!/bin/bash
# Listeners, or (state established) the connections to the web port: gale-kiosk's chromium
# (pid 5555, as the fake pgrep says) while the kiosk is active. FAKE_CONN: none (no
# connection) or other (a chromium that is not gale-kiosk's, pid 7777).
echo "ss $*" >> "$FAKE_LOG"
case " $* " in
  *" established "*)
    [ "$(cat "$FAKE_STATE/gale-kiosk.service" 2>/dev/null)" = active ] || exit 0
    case ${FAKE_CONN:-up} in
      up) echo 'ESTAB 0 0 127.0.0.1:50412 127.0.0.1:4101 users:(("chromium",pid=5555,fd=31))' ;;
      other) echo 'ESTAB 0 0 127.0.0.1:50412 127.0.0.1:4101 users:(("chromium",pid=7777,fd=31))' ;;
    esac ;;
  *)
    echo 'LISTEN 0 128 127.0.0.1:4101 0.0.0.0:* users:(("appliance-core",pid=4242,fd=7))'
    [ -z "${FAKE_LISTEN:-}" ] || echo 'LISTEN 0 10 127.0.0.1:9222 0.0.0.0:* users:(("chromium",pid=5555,fd=3))' ;;
esac
EOF
cat > "$F/journalctl" <<'EOF'
#!/bin/bash
echo "journalctl $*" >> "$FAKE_LOG"; echo "(fake journal)"
EOF
cat > "$F/dpkg-query" <<'EOF'
#!/bin/bash
printf '%s\n' "cage 0.1.5+20240127-2build1" "chromium 158.0.8127.88~linuxmint1+mint22.3" "libpam-systemd 255.4-1ubuntu8"
EOF
cat > "$F/usermod" <<'EOF'
#!/bin/bash
echo "usermod $*" >> "$FAKE_LOG"
EOF
chmod 755 "$F"/*
export PATH=$F:$PATH

# Every process this test starts is in TREES, killed at the end.
TREES=
kill_tree() { local c; for c in $(/bin/ps -o pid= --ppid "$1" 2>/dev/null); do kill_tree "$c"; done; kill "$1" 2>/dev/null || true; }
trap 'for t in $TREES; do kill_tree "$t"; done' EXIT

# The core's web screen, for GET / (GALE_KIOSK_TEST_WEB_PORT): three servers on free ports
# on 127.0.0.1. good serves this build's dist/; other serves a page that is not this build's;
# 404 serves nothing (the core whose web root was made after it started). FAKE_WEB picks one.
# settle_web NAME MARKER starts one more, settle-NAME: 404 until MARKER exists (the fake systemctl
# writes it when appliance-core.service restarts), then this build's dist/: a core that settled its
# web root at its start, before the root was there.
mkdir -p "$RUN/web-other" "$RUN/web-404"
echo '<!doctype html><title>gale-web</title>an older build' > "$RUN/web-other/index.html"
cat > "$RUN/serve.py" <<'PYEOF'
import http.server, os, sys
root, portfile = sys.argv[1], sys.argv[2]
marker = sys.argv[3] if len(sys.argv) > 3 else None
class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k): super().__init__(*a, directory=root, **k)
    def list_directory(self, path): self.send_error(404); return None
    def send_head(self):
        if marker and not os.path.exists(marker): self.send_error(404); return None
        return super().send_head()
    def log_message(self, *a): pass
s = http.server.HTTPServer(("127.0.0.1", 0), H)
open(portfile + ".new", "w").write(str(s.server_address[1])); os.rename(portfile + ".new", portfile)
s.serve_forever()
PYEOF
declare -A WEBPORT
for w in good other 404; do
  case $w in good) d=$DIST ;; *) d=$RUN/web-$w ;; esac
  python3 -I "$RUN/serve.py" "$d" "$RUN/web-$w.port" & TREES="$TREES $!"
  for _ in $(seq 50); do [ -s "$RUN/web-$w.port" ] && break; sleep 0.1; done
  WEBPORT[$w]=$(cat "$RUN/web-$w.port")
done
settle_web() {  # NAME MARKER: WEBPORT[settle-NAME], 404 until MARKER exists, then dist/
  python3 -I "$RUN/serve.py" "$DIST" "$RUN/web-settle-$1.port" "$2" & TREES="$TREES $!"
  for _ in $(seq 50); do [ -s "$RUN/web-settle-$1.port" ] && break; sleep 0.1; done
  WEBPORT[settle-$1]=$(cat "$RUN/web-settle-$1.port")
}

CORE_OK="/home/mint/.local/lib/greybeard-ale/appliance-core --config /home/mint/greybeard-ale/local/appliance.conf --db-dir /home/mint/greybeard-ale/local/core --api-port 4100 --link-socket /run/user/1001/ale-scan.sock --web-port 4101 --web-root /opt/gale/web"
DROPIN_TEXT='# gale-term on tty1, written by greybeard-ale scripts/install_gale_term.sh (a test copy).
[Service]
ExecStart=
ExecStart=/usr/bin/python3 -I /home/mint/gale-term/gale_term.py --core-port 4100
User=mint'
DROPIN_REL=etc/systemd/system/getty@tty1.service.d/gale-term.conf
mkroot() {  # NAME: a fresh Mint-like root with gale-term's drop-in and its own fake state; prints its path
  local r=$RUN/$(printf '%s' "$1" | tr -c 'A-Za-z0-9._-' '_')
  mkdir -p "$r/etc/systemd/system/getty@tty1.service.d" "$r.state"
  printf '%s\n' "$DROPIN_TEXT" > "$r/$DROPIN_REL"
  echo active > "$r.state/getty@tty1.service"
  echo "$r"
}
SHA0=$(printf '%s\n' "$DROPIN_TEXT" | sha256sum)
inst() {  # ROOT ARGS...: the installer on ROOT, file work only; output to ROOT.log
  local r=$1; shift
  GALE_KIOSK_TEST_CORE_CMDLINE=${CMD-$CORE_OK} "$I" mint-like --local --root "$r" --no-systemctl --dist "$DIST" "$@" >> "$r.log" 2>&1
}
instf() {  # ROOT ARGS...: the installer on ROOT with the stand-ins; output to ROOT.log, calls to ROOT.calls
  local r=$1; shift
  GALE_KIOSK_FAKE_BIN=$F FAKE_LOG=$r.calls FAKE_STATE=$r.state GALE_KIOSK_START_WAIT_S=2 \
    GALE_KIOSK_TEST_WEB_PORT=${WEBPORT[${FAKE_WEB:-good}]} \
    GALE_KIOSK_TEST_CORE_CMDLINE=${CMD-$CORE_OK} "$I" mint-like --local --root "$r" --dist "$DIST" "$@" >> "$r.log" 2>&1
}
files() { find "$1" -type f | sort | sed "s#^$1##"; }
pristine() { [ "$(files "$1")" = "/$DROPIN_REL" ]; }
dropin_back() { [ -f "$1/$DROPIN_REL" ] && [ "$(sha256sum < "$1/$DROPIN_REL")" = "$SHA0" ]; }
called() { grep -qE -- "$2" "$1.calls"; }               # ROOT REGEX: a stand-in was asked that
after() { awk -v a="$2" -v b="$3" '$0 ~ a && !x {x = NR} $0 ~ b && x {y = NR} END {exit !(x && y)}' "$1.calls"; }  # ROOT A B: B after A
state() { cat "$1.state/$2" 2>/dev/null || echo inactive; }

# Give every --local invocation an empty process list unless a case supplies holders.
export GALE_KIOSK_TEST_HOLDERS=/dev/null

# ---- the fallback: a login prompt only when systemd has given up on the kiosk -----------------------
# gale-kiosk-vt fallback and stopped with a stand-in systemctl (GALE_KIOSK_SYSTEMCTL): show
# answers from FB_STATE and FB_RESULT, list-jobs from FB_JOBS (a job type, or empty), and
# every call is logged. The record (GALE_KIOSK_STOP_FILE) is this run's. The real-systemd
# version is scripts/test_kiosk_unit_systemd.sh.
VTH=$REPO/apps/gale-web/kiosk/gale-kiosk-vt
cat > "$RUN/fb-systemctl" <<'FBEOF'
#!/bin/bash
echo "$*" >> "$FB_LOG"
case $1 in
  show) [ -z "${FB_SHOW_FAILS:-}" ] || exit 1
        printf 'Result=%s\nActiveState=%s\n' "$FB_RESULT" "$FB_STATE" ;;
  list-jobs) [ -z "${FB_JOBS_FAIL:-}" ] || exit 1
             [ -z "${FB_JOBS:-}" ] || echo "4711 gale-kiosk.service $FB_JOBS running" ;;
  --no-block) ;;
  *) exit 1 ;;
esac
FBEOF
chmod 755 "$RUN/fb-systemctl"
FBREC=$RUN/fb-last-stop
fb() {  # NAME STATE RESULT JOB HOW: run the fallback for tty1 (HOW: the record, or "none")
  local n=$1; : > "$RUN/fb-$n.log"
  if [ "$5" = none ]; then rm -f "$FBREC"; else echo "$5 signal" > "$FBREC"; fi
  FB_LOG=$RUN/fb-$n.log FB_STATE=$2 FB_RESULT=$3 FB_JOBS=$4 GALE_KIOSK_STOP_FILE=$FBREC \
    GALE_KIOSK_SYSTEMCTL=$RUN/fb-systemctl "$VTH" fallback 1 > "$RUN/fb-$n.out" 2>&1
}

# Audit 3.1: a stock graphical boot, before gale-term has ever been installed.
# The login is enabled for the next boot but idle now, so the VT is free to install.
if [ -n "$BOOT_ONLY" ]; then
  r=$(mkroot boot)
  rm "$r/$DROPIN_REL"
  echo inactive > "$r.state/getty@tty1.service"
  echo enabled > "$r.state/getty@tty1.service.enabled"
  echo graphical.target > "$r.state/default-target"
  instf "$r" || { tail -15 "$r.log"; exit 1; }

  units=$r/etc/systemd/system
  kiosk=$units/gale-kiosk.service
  target=$(cat "$r.state/default-target")
  check "boot: desktop target is out of the boot path" test "$target" = multi-user.target
  check "boot: default target starts the installed kiosk" test "$units/$target.wants/gale-kiosk.service" -ef "$kiosk"
  check "boot: kiosk is active" test "$(state "$r" gale-kiosk.service)" = active
  check "boot: kiosk owns tty1" grep -Fxq 'TTYPath=/dev/tty1' "$kiosk"
  check "boot: kiosk runs the web launcher" grep -Fxq 'ExecStart=/opt/gale/kiosk/gale-kiosk-launch' "$kiosk"
  check "boot: web launcher installed" test -x "$r/opt/gale/kiosk/gale-kiosk-launch"
  check "boot: kiosk starts the wait page state service" grep -Eq '^Wants=.*gale-kiosk-state[.]service' "$kiosk"
  check "boot: state service runs the state helper" grep -Fxq 'ExecStart=/opt/gale/kiosk/gale-kiosk-vt state' "$units/gale-kiosk-state.service"
  check "boot: kiosk stops both tty1 login names before starting" grep -Eq '^ExecStartPre=.*systemctl stop getty@tty1[.]service autovt@tty1[.]service' "$kiosk"
  check "boot: fallback runs only the recovery helper" test \
    "$(grep '^Exec' "$units/gale-kiosk-fallback.service")" = 'ExecStart=/opt/gale/kiosk/gale-kiosk-vt fallback 1'
  check "boot: fallback on failure" grep -Fxq 'OnFailure=gale-kiosk-fallback.service' "$kiosk"
  # Check both ways the installer enables units: links and the fake systemctl.
  # Include arbitrary session and greeter names, even ones unknown to this fixture.
  check "boot: only the kiosk is linked into the default target" test \
    "$(find "$units" \( -path "*/$target.wants/*" -o -path "*/$target.requires/*" \) -printf '%f\n')" = gale-kiosk.service
  check "boot: no desktop session or display manager greeter pulled in by the kiosk" awk '
    /^[[:space:]]*(Wants|Requires|BindsTo)[[:space:]]*=/ {
      sub(/^[^=]*=/, "")
      for (i = 1; i <= NF; i++)
        if ($i !~ /^(dbus[.]socket|systemd-logind[.]service|gale-kiosk-state[.]service)$/) exit 1
    }' "$units"/gale-kiosk*.service
  for flag in "$r.state"/*.service.enabled; do
    case ${flag##*/} in gale-kiosk.service.enabled|getty@tty1.service.enabled) continue ;; esac
    check "boot: ${flag##*/} is not enabled" test "$(cat "$flag")" != enabled
  done

  # The one maintenance path is the stock tty1 recovery login. With no local
  # unit or drop-in, getty prompts for credentials instead of starting a shell.
  check "boot: tty1 recovery login remains enabled for maintenance" test "$(state "$r" getty@tty1.service.enabled)" = enabled
  check "boot: recovery login is idle while the kiosk runs" test "$(state "$r" getty@tty1.service)" = inactive
  check "boot: no getty override for console autologin or another operator screen" test -z \
    "$(find "$units" ! -type d \( -name 'getty@*' -o -name 'autovt@*' -o -path '*/getty@*.service.d/*' -o -path '*/autovt@*.service.d/*' \))"

  VTH=$r/opt/gale/kiosk/gale-kiosk-vt
  check "boot: installed fallback handles a kiosk that gave up" fb recovery failed start-limit-hit '' none
  check "boot: recovery starts only the maintenance login" test \
    "$(grep -vE '^(show|list-jobs) ' "$RUN/fb-recovery.log")" = '--no-block start getty@tty1.service'
  exit "$FAIL"
fi

# ---- options ------------------------------------------------------------------------------------
set +e
"$I" mint-like --no-systemctl --dry-run > "$RUN/opt-nosysctl.log" 2>&1; rc=$?
check "options: --no-systemctl without --root is refused (rc $rc)" test "$rc" = 2
r=$(mkroot no-fakes)
PATH=${PATH#$F:} GALE_KIOSK_TEST_CORE_CMDLINE=$CORE_OK "$I" mint-like --local --root "$r" --dist "$DIST" --dry-run > "$r.log" 2>&1; rc=$?
set -e
check "options: --local with systemctl steps and no stand-ins is refused (rc $rc)" bash -c '[ "$1" = 2 ] && grep -q "refusing to run it here\|needs GALE_KIOSK_FAKE_BIN" "$2"' _ "$rc" "$r.log"
check "options: and wrote nothing" pristine "$r"

# ---- dry run, file work only ------------------------------------------------------------------------
r=$(mkroot dry)
set +e; inst "$r" --dry-run; rc=$?; set -e
check "dry run: exit 0 (rc $rc)" test "$rc" = 0
check "dry run: names the drop-in it would move" grep -q "would move .*getty@tty1.service.d/gale-term.conf aside" "$r.log"
check "dry run: reads the core's screen (127.0.0.1:4101 from /opt/gale/web)" grep -q "serves the screen on 127.0.0.1:4101 from /opt/gale/web (absent)" "$r.log"
check "dry run: Mint's chromium accepted" grep -q "chromium on mint-like: 158.0.8127.88~linuxmint1+mint22.3 from http://packages.linuxmint.com" "$r.log"
check "dry run: says the missing web root will be made, root's, mode 755" grep -q "/opt/gale/web is not there yet: it will be made, owned by root, mode 755" "$r.log"
check "dry run: plans to make the web root first" grep -q "in /opt/gale/web (made first), and" "$r.log"
check "dry run: nothing written" pristine "$r"

# ---- refusals before any change: each leaves the root as it was ---------------------------------------
refuse() {  # NAME WANT_TEXT [ARGS...]: with CMD, FAKE_* from the environment
  local name=$1 want=$2 r rc; shift 2
  r=$(mkroot "refuse-$name")
  set +e; inst "$r" "$@"; rc=$?; set -e
  check "refuses $name (rc $rc): $(grep -o -- "$want" "$r.log" | head -n 1)" bash -c '[ "$1" != 0 ] && grep -q -- "$2" "$3"' _ "$rc" "$want" "$r.log"
  check "refuses $name: nothing written" pristine "$r"
}
CMD="" refuse no-core "appliance-core is not running"
CMD="/usr/bin/sleep infinity appliance-core" refuse core-name-substring "main process is '/usr/bin/sleep'"
CMD="${CORE_OK% --web-port*}" refuse no-web-port "runs without --web-port"
CMD="${CORE_OK/--web-port 4101/--web-port 4102}" refuse other-port "serves the screen on port 4102"
for wr in /home/mint/web /srv/store/web /opt /opt/gale /usr/share/gale-web /etc/gale / /opt/gale/w%b /opt/gale/../etc/web; do
  CMD="${CORE_OK/--web-root \/opt\/gale\/web/--web-root $wr}" refuse "web-root $wr" "is not a directory two or more levels under /opt"
done
r=$(mkroot refuse-web-other); mkdir -p "$r/opt/gale/web"; echo keep > "$r/opt/gale/web/notes.txt"
set +e; inst "$r"; rc=$?; set -e
check "refuses a web root holding other things (rc $rc)" bash -c '[ "$1" != 0 ] && grep -q "holds something that is not a gale-web build (notes.txt" "$2"' _ "$rc" "$r.log"
check "refuses a web root holding other things: it is untouched" bash -c '[ "$(cat "$1/opt/gale/web/notes.txt")" = keep ] && [ ! -e "$1/opt/gale/web.new" ] && [ ! -e "$1/opt/gale/kiosk" ]' _ "$r"
r=$(mkroot prior-build); mkdir -p "$r/opt/gale/web"; cp -r "$DIST/." "$r/opt/gale/web/"
set +e; inst "$r" --dry-run; rc=$?; set -e
check "accepts a web root holding an earlier gale-web build (rc $rc)" bash -c '[ "$1" = 0 ] && grep -q "from /opt/gale/web (ours)" "$2"' _ "$rc" "$r.log"
FAKE_APT=snap refuse snap-stub "is a snap stub"
FAKE_APT=ubuntu refuse not-mint "not a Linux Mint build"
FAKE_APT=elsewhere refuse other-archive "not packages.linuxmint.com"
echo '4000 tty1 1001 mint /user.slice/user-1001.slice/session-3.scope bash' > "$RUN/held-tty1"
GALE_KIOSK_TEST_HOLDERS=$RUN/held-tty1 refuse held-tty1 "tty1 on mint-like is held" --vt 1
check "refuses held-tty1: holder named by program name only, no arguments" \
  grep -Fq '  process 4000 bash (user mint) has tty1 as its terminal' "$RUN/refuse-held-tty1.log"

# ---- refusals with the stand-ins -----------------------------------------------------------------------
refusef() {  # NAME WANT_TEXT [ARGS...]
  local name=$1 want=$2 r rc; shift 2
  r=$(mkroot "refusef-$name")
  set +e; instf "$r" "$@"; rc=$?; set -e
  check "refuses $name (rc $rc): $(grep -o -- "$want" "$r.log" | head -n 1)" bash -c '[ "$1" != 0 ] && grep -q -- "$2" "$3"' _ "$rc" "$want" "$r.log"
  check "refuses $name: nothing written, no install asked of apt, no unit started" \
    bash -c '[ "$(find "$1" -type f | sort | sed "s#^$1##")" = "/$2" ] && ! grep -qE "^apt-get .* install" <(grep -v " -s " "$1.calls" 2>/dev/null) && ! grep -qE "^systemctl (start|restart|stop|disable|enable)" "$1.calls" 2>/dev/null' _ "$r" "$DROPIN_REL"
}
FAKE_APT_SIM=upgrade-libc refusef apt-upgrades-libc6 "apt would change packages outside the kiosk's own set on mint-like: upgrade libc6"
FAKE_APT_SIM=remove refusef apt-removes "apt would change packages outside the kiosk's own set on mint-like: remove snapd"
FAKE_KUSER=extra-group refusef kiosk-user-in-other-group "is in the groups 'gale-kiosk video'"
FAKE_KUSER=shell refusef kiosk-user-with-shell "has the shell /bin/bash"
FAKE_FAIL='show -p TTYPath' refusef unit-ttypath-unreadable "cannot read appliance-core.service's TTYPath"
r=$(mkroot apt-own-upgrade)
set +e; FAKE_APT_SIM=upgrade-own instf "$r" --dry-run; rc=$?; set -e
check "allows apt to upgrade the kiosk's own libpam-systemd (rc $rc)" test "$rc" = 0

# ---- autovt@tty1 active alongside gale-term's getty ----------------------------------------------------
# As on Gangleri: getty@.service declares Alias=autovt@.service, so systemctl reports autovt@tty1
# active too, resolved to getty@tty1.service with gale-term's drop-in. That is gale-term's getty.
# An autovt@tty1 that is a unit of its own without gale-term's drop-in holds tty1.
mkroot_autovt() { local r; r=$(mkroot "$1"); echo active > "$r.state/autovt@tty1.service"; echo "$r"; }
r=$(mkroot_autovt autovt-alias-dry)
set +e; FAKE_AUTOVT=alias instf "$r" --dry-run; rc=$?; set -e
check "autovt alias: dry run accepted (rc $rc), autovt@tty1 named as getty@tty1 under another name" \
  bash -c '[ "$1" = 0 ] && grep -q "unit autovt@tty1.service is active: it is getty@tty1.service under another name, with gale-term.s drop-in" "$2" && ! grep -q "is held" "$2"' _ "$rc" "$r.log"
check "autovt alias: dry run wrote nothing" pristine "$r"
r=$(mkroot_autovt autovt-alias-install)
set +e; FAKE_AUTOVT=alias instf "$r"; rc=$?; set -e
check "autovt alias: install exit 0 (rc $rc); getty@tty1.service, the name systemd uses, disabled after the kiosk started" \
  bash -c '[ "$1" = 0 ] && [ "$(cat "$2.state/getty@tty1.service.enabled")" = disabled ] && [ "$(cat "$2.state/gale-kiosk.service")" = active ]' _ "$rc" "$r"
check "autovt alias: the takeover disabled getty@tty1 after the kiosk's start" after "$r" 'restart gale-kiosk.service' 'disable -q getty@tty1.service'
check "autovt alias: no systemctl call acts on the alias name" bash -c '! grep -E "^systemctl (start|restart|stop|disable|enable)" "$1" | grep -q autovt' _ "$r.calls"
r=$(mkroot_autovt autovt-alias-roll)
set +e; FAKE_AUTOVT=alias FAKE_CHROMIUM=none instf "$r"; rc=$?; set -e
check "autovt alias: a failed install (rc $rc) restores getty@tty1.service, enabled and started" \
  bash -c '[ "$1" != 0 ] && [ "$(cat "$2.state/getty@tty1.service.enabled")" = enabled ]' _ "$rc" "$r"
check "autovt alias: rollback put gale-term's drop-in back" dropin_back "$r"
check "autovt alias: rollback started getty@tty1.service after the kiosk" after "$r" 'restart gale-kiosk.service' 'start getty@tty1.service'
r=$(mkroot_autovt autovt-separate)
set +e; FAKE_AUTOVT=separate instf "$r" --dry-run; rc=$?; set -e
check "autovt without gale-term's drop-in: refused (rc $rc) as holding tty1" \
  bash -c '[ "$1" != 0 ] && grep -q "  unit autovt@tty1.service is active$" "$2" && grep -q "tty1 on mint-like is held" "$2"' _ "$rc" "$r.log"
check "autovt without gale-term's drop-in: nothing written, nothing started" \
  bash -c '[ "$(find "$1" -type f | sort | sed "s#^$1##")" = "/$2" ] && ! grep -qE "^systemctl (start|restart|stop|disable|enable)" "$1.calls"' _ "$r" "$DROPIN_REL"

# ---- install with the stand-ins ---------------------------------------------------------------------
r=$(mkroot full)
set +e; instf "$r"; rc=$?; set -e
check "install: exit 0 (rc $rc)" test "$rc" = 0
check "install: apt ran with NEEDRESTART_MODE=l NEEDRESTART_SUSPEND=1 and --no-upgrade" \
  called "$r" '^apt-get NEEDRESTART_MODE=l NEEDRESTART_SUSPEND=1 -y -q --no-install-recommends --no-upgrade install cage chromium libpam-systemd$'
check "install: apt simulated first, with the same flags" called "$r" '^apt-get NEEDRESTART_MODE=l NEEDRESTART_SUSPEND=1 -s -y -q --no-install-recommends --no-upgrade install'
check "install: the kiosk was started before gale-term's getty was disabled" after "$r" 'restart gale-kiosk.service' 'disable -q getty@tty1.service'
check "install: listeners read after the start" after "$r" 'restart gale-kiosk.service' '^ss -Hltnp'
check "install: the core answered GET / (200), so it was not restarted, and the run says so" \
  grep -q "appliance-core not restarted: GET / on 127.0.0.1:4101 answers 200, not 404" "$r.log"
check "install: never touched the core, ale-scan or gale-term's own unit" \
  bash -c '! grep -E "appliance-core|ale-scan|ale-engine|gale-term" "$1" | grep -qE "^systemctl (start|restart|stop|disable|enable|kill)"' _ "$r.calls"
check "install: drop-in moved aside, bytes kept" bash -c 'f=$(ls -1 "$1"/var/backups/gale-kiosk/*/MOVED-gale-term.conf | head -n 1); [ -n "$f" ] && [ "$(sha256sum < "$f")" = "$2" ] && [ ! -e "$1/$3" ]' _ "$r" "$SHA0" "$DROPIN_REL"
check "install: getty@tty1 disabled, the kiosk active and enabled" \
  bash -c '[ "$(cat "$1.state/getty@tty1.service.enabled")" = disabled ] && [ "$(cat "$1.state/gale-kiosk.service")" = active ] && [ -L "$1/etc/systemd/system/multi-user.target.wants/gale-kiosk.service" ]' _ "$r"
check "install: the record names this install's backup and the drop-in's" \
  bash -c 'grep -qx "takeover=1" "$1/opt/gale/kiosk/INSTALLED" && b=$(sed -n "s/^gt_backup=//p" "$1/opt/gale/kiosk/INSTALLED") && [ -f "$b/MOVED-gale-term.conf" ]' _ "$r"
U=$r/etc/systemd/system/gale-kiosk.service
for want in 'User=gale-kiosk' 'TTYPath=/dev/tty1' 'PAMName=gale-kiosk' \
            "ExecStartPre=+/bin/sh -c 'trap \"\" HUP; exec /bin/systemctl stop getty@tty1.service autovt@tty1.service'" \
            'Environment=GALE_KIOSK_URL=http://127.0.0.1:4101/ GALE_KIOSK_PORT=4101 GALE_KIOSK_STOP_S=5' 'ExecStartPre=/usr/bin/test -f /opt/gale/web/index.html' \
            'ExecStartPre=/usr/bin/test -f /opt/gale/kiosk/wait.html' 'ExecStartPre=/usr/bin/test -f /opt/gale/kiosk/wait.js' \
            'ExecStartPre=/usr/bin/test -x /usr/bin/cage' 'ExecStartPre=/usr/bin/test -x /usr/lib/chromium/chromium' \
            'KillMode=mixed' 'TimeoutStopSec=25' 'ExecStopPost=-+/opt/gale/kiosk/gale-kiosk-vt stopped' \
            'ExecStart=/opt/gale/kiosk/gale-kiosk-launch' \
            'Wants=dbus.socket systemd-logind.service gale-kiosk-state.service' \
            'StartLimitIntervalSec=120' 'StartLimitBurst=5' 'OnFailure=gale-kiosk-fallback.service' 'Restart=always'; do
  check "install: unit has $want" grep -qxF -- "$want" "$U"
done
check "install: the getty stop ignores SIGHUP (stopping it hangs up tty1, which the start holds: the first start died with SIGHUP)" \
  bash -c 'grep "^ExecStartPre=+" "$1" | grep -q "trap \"\" HUP; exec /bin/systemctl stop getty@tty1"' _ "$U"
check "install: a graphical default is set to multi-user.target, after the kiosk was enabled, and the record keeps what it was" \
  bash -c '[ "$(cat "$1.state/default-target")" = multi-user.target ] && grep -qx "prev_default=graphical.target" "$1/opt/gale/kiosk/INSTALLED" && grep -q "^systemctl set-default -q multi-user.target" "$1.calls"' _ "$r"
check "install: the fallback gives tty1 its getty back through gale-kiosk-vt fallback, with no start limit of its own" \
  bash -c 'grep -qxF "ExecStart=/opt/gale/kiosk/gale-kiosk-vt fallback 1" "$1" && grep -qxF "StartLimitIntervalSec=0" "$1"' _ "$r/etc/systemd/system/gale-kiosk-fallback.service"
check "install: the unit has no Condition (a skipped unit would leave tty1 blank)" fails grep -q '^Condition' "$U"
check "install: the unit has no Conflicts= (a start the limit refuses would still stop the getty)" fails grep -q '^Conflicts=' "$U"
check "install: TimeoutStopSec covers the launcher's worst stop, 3 x GALE_KIOSK_STOP_S + 2 s" \
  bash -c 't=$(sed -n "s/^TimeoutStopSec=//p" "$1"); k=$(grep -o "GALE_KIOSK_STOP_S=[0-9]*" "$1" | cut -d= -f2); [ -n "$t" ] && [ -n "$k" ] && [ $((3 * k + 2)) -lt "$t" ]' _ "$U"
check "install: the wait page's files are checked before the getty is stopped (a missing page fails the start)" \
  bash -c 'grep "^ExecStartPre=" "$1" | grep -n . | awk -F: "/wait.html|wait.js/ {w = \$1} /systemctl stop getty/ {g = \$1} END {exit !(w && g && w < g)}"' _ "$U"
check "install: the getty is stopped by the last ExecStartPre, after the three checks; no wait for the core" \
  bash -c '[ "$(grep -c "^ExecStartPre=" "$1")" = 6 ] && [ "$(grep "^ExecStartPre=" "$1" | tail -n 1)" = "ExecStartPre=+/bin/sh -c '"'"'trap \"\" HUP; exec /bin/systemctl stop getty@tty1.service autovt@tty1.service'"'"'" ] && ! grep -q "gale-kiosk-vt wait" "$1"' _ "$U"
SU=$r/etc/systemd/system/gale-kiosk-state.service
for want in "User=$(id -un)" 'PartOf=gale-kiosk.service' 'RuntimeDirectory=gale-kiosk' 'RuntimeDirectoryMode=0755' \
            'Environment=GALE_KIOSK_CORE_JSON=/home/mint/greybeard-ale/local/core.json' \
            'ExecStart=/opt/gale/kiosk/gale-kiosk-vt state' 'Restart=always'; do
  check "install: the state unit has $want" grep -qxF -- "$want" "$SU"
done
check "install: the state unit has no [Install] (the kiosk wants it) and is not root" \
  bash -c '! grep -q "^\[Install\]" "$1" && ! grep -qx "User=root" "$1"' _ "$SU"
for f in wait.html wait.js wait.css; do
  check "install: /opt/gale/kiosk/$f, readable by all" bash -c 'cmp -s "$1" "$2" && [ "$(stat -c %a "$2")" = 644 ]' _ "$REPO/apps/gale-web/kiosk/$f" "$r/opt/gale/kiosk/$f"
done
check "install: the screen was checked (GET /, then chromium's connection) before getty@tty1 was disabled" \
  bash -c 'grep -q "GET / on 127.0.0.1:4101: 200, this build.s index.html" "$1.log" && grep -q "chromium (pid 5555, gale-kiosk) is connected to 127.0.0.1:4101" "$1.log"' _ "$r"
check "install: the connection was read after the start and before the takeover" \
  bash -c 'after() { awk -v a="$2" -v b="$3" "\$0 ~ a && !x {x = NR} \$0 ~ b && x {y = NR} END {exit !(x && y)}" "$1.calls"; }
           after "$1" "restart gale-kiosk.service" "^ss -Htnp state established" && after "$1" "^ss -Htnp state established" "disable -q getty@tty1"' _ "$r"
check "install: unit names no gale-term, ale-scan or scanner socket" bash -c '! grep -Eq "gale-term\.service|gale_term|ale-scan|ale-engine|/run/user" "$1"' _ "$U"
for f in opt/gale/kiosk/gale-kiosk-launch opt/gale/kiosk/gale-kiosk-vt opt/gale/kiosk/gale-kiosk-walk-relay; do check "install: $f executable" test -x "$r/$f"; done
check "install: the walk drop-in names the station user as the walk account" \
  bash -c 'grep -qx "Environment=GALE_KIOSK_WALK_USER=$2" "$1" && grep -qx "RuntimeDirectory=gale-kiosk-walk" "$1" && grep -qx "RuntimeDirectoryMode=0750" "$1"' _ "$r/etc/systemd/system/gale-kiosk.service.d/walk.conf" "$(id -un)"
check "install: the station user joins group gale-kiosk" called "$r" "^usermod -aG gale-kiosk $(id -un)\$"
check "install: PAM file" cmp -s "$REPO/apps/gale-web/kiosk/gale-kiosk.pam" "$r/etc/pam.d/gale-kiosk"
check "install: chromium policy" cmp -s "$REPO/apps/gale-web/kiosk/gale-kiosk-policy.json" "$r/etc/chromium/policies/managed/gale-kiosk.json"
check "install: gale-web in the core's web root, marked" bash -c 'cmp -s "$1/index.html" "$2/opt/gale/web/index.html" && [ -f "$2/opt/gale/web/.gale-web-build" ]' _ "$DIST" "$r"
check "install: nothing under /home (the station's data and gale-term's files)" test ! -e "$r/home"
check "install: the missing web root and the directories above it made mode 755" \
  bash -c '[ "$(stat -c %a "$1/opt" "$1/opt/gale" "$1/opt/gale/web" "$1/opt/gale/kiosk" | tr "\n" " ")" = "755 755 755 755 " ]' _ "$r"
check "install: gale-web's files readable by all, none writable but by their owner" \
  bash -c '[ -z "$(find "$1/opt/gale/web" \( ! -perm -a+r -o -perm /go+w \) -print -quit)" ]' _ "$r"

# A reinstall keeps the record of where the drop-in went; an uninstall then puts it back from there,
# not from the newest backup directory.
set +e; instf "$r"; rc=$?; set -e
check "reinstall: exit 0 (rc $rc), the drop-in's backup still recorded" \
  bash -c '[ "$1" = 0 ] && grep -qx "takeover=1" "$2/opt/gale/kiosk/INSTALLED" && b=$(sed -n "s/^gt_backup=//p" "$2/opt/gale/kiosk/INSTALLED") && [ -f "$b/MOVED-gale-term.conf" ]' _ "$rc" "$r"
check "reinstall: the record still names the first boot target, graphical, and the default stays multi-user" \
  bash -c 'grep -qx "prev_default=graphical.target" "$1/opt/gale/kiosk/INSTALLED" && [ "$(cat "$1.state/default-target")" = multi-user.target ]' _ "$r"
mkdir -p "$r/var/backups/gale-kiosk/99991231T235959Z"; echo DECOY > "$r/var/backups/gale-kiosk/99991231T235959Z/MOVED-gale-term.conf"

# ---- uninstall with the stand-ins ----------------------------------------------------------------------
r2=$(mkroot uninstall-stop-fails)
set +e; instf "$r2"; FAKE_FAIL='disable --now' instf "$r2" --uninstall; rc=$?; set -e
check "uninstall: a failed stop is refused (rc $rc)" bash -c '[ "$1" != 0 ] && grep -q "could not stop and disable gale-kiosk" "$2"' _ "$rc" "$r2.log"
check "uninstall: after a failed stop the unit is kept" test -f "$r2/etc/systemd/system/gale-kiosk.service"
check "uninstall: after a failed stop getty@tty1 is not started" fails after "$r2" "disable --now" "start getty@tty1"
set +e; instf "$r" --uninstall; rc=$?; set -e
check "uninstall: exit 0 (rc $rc)" test "$rc" = 0
check "uninstall: gale-term's drop-in is back from this install's own backup, not the newest" dropin_back "$r"
check "uninstall: the boot target is put back to graphical, what it was" test "$(cat "$r.state/default-target")" = graphical.target
check "uninstall: getty@tty1 enabled and started" bash -c '[ "$(cat "$1.state/getty@tty1.service.enabled")" = enabled ] && [ "$(cat "$1.state/getty@tty1.service")" = active ]' _ "$r"
check "uninstall: units, link, PAM file and policy gone; the record set aside" \
  bash -c 'for f in etc/systemd/system/gale-kiosk.service etc/systemd/system/gale-kiosk-fallback.service etc/systemd/system/gale-kiosk-state.service etc/systemd/system/multi-user.target.wants/gale-kiosk.service etc/pam.d/gale-kiosk etc/chromium/policies/managed/gale-kiosk.json opt/gale/kiosk/INSTALLED; do [ ! -e "$1/$f" ] || exit 1; done; ls "$1"/opt/gale/kiosk/INSTALLED.uninstalled-* >/dev/null' _ "$r"

# ---- failures after the start roll tty1 back -----------------------------------------------------------
rolled_back() {  # ROOT: gale-term's drop-in in place, getty@tty1 started after the kiosk, kiosk stopped, not enabled, no record
  dropin_back "$1" && after "$1" 'restart gale-kiosk.service' 'start getty@tty1.service' \
    && [ "$(state "$1" gale-kiosk.service)" != active ] && [ "$(state "$1" getty@tty1.service)" = active ] \
    && [ ! -e "$1/etc/systemd/system/multi-user.target.wants/gale-kiosk.service" ] && [ ! -e "$1/opt/gale/kiosk/INSTALLED" ]
}
rollcase() {  # NAME WANT_TEXT: with FAKE_* from the environment
  local name=$1 want=$2 r rc
  r=$(mkroot "roll-$name")
  set +e; instf "$r"; rc=$?; set -e
  check "rollback, $name (rc $rc): $(grep -o -- "$want" "$r.log" | head -n 1)" bash -c '[ "$1" != 0 ] && grep -q -- "$2" "$3"' _ "$rc" "$want" "$r.log"
  check "rollback, $name: gale-term's drop-in back, getty@tty1 started, the kiosk stopped and not enabled" rolled_back "$r"
}
FAKE_CHROMIUM=none rollcase chromium-never-starts "is not running chromium as gale-kiosk"
FAKE_STATEUNIT=down rollcase state-unit-down "with gale-kiosk-state.service active"
FAKE_LISTEN=1 rollcase devtools-listener "chromium or cage listens on TCP"
FAKE_FAIL='disable -q getty@tty1' rollcase disable-getty-fails "could not disable getty@tty1"
FAKE_FAIL='restart gale-kiosk' rollcase kiosk-start-fails "gale-kiosk did not start"
FAKE_WEB=other rollcase page-not-this-build "answers 200 but not with this build's index.html"
FAKE_CONN=none rollcase no-chromium-connection "no chromium process of gale-kiosk's holds a connection to 127.0.0.1:4101"
FAKE_CONN=other rollcase connection-not-gale-kiosks "no chromium process of gale-kiosk's holds a connection to 127.0.0.1:4101"
# ---- a web root made after the core started: the core restarted once, before the VT is touched ---------
# Item 8 of #18: on a first install the core had settled its web root (missing then) at its start, and
# answered 404; the run rolled the VT back. Now it restarts the core once, only then, and says so.
ncore() { grep -cE "^systemctl restart appliance-core.service$" "$1.calls" || true; }
r=$(mkroot core-settles-absent); settle_web absent "$r.state/appliance-core.restarted"
set +e; FAKE_WEB=settle-absent instf "$r"; rc=$?; set -e
check "core settles, web root made by this run: install exit 0 (rc $rc)" test "$rc" = 0
check "core settles, made by this run: says why it restarts the core" \
  grep -q "GET / on 127.0.0.1:4101 answers 404: /opt/gale/web was made by this run after appliance-core started, and the core settles its web root at its start. Restarting appliance-core.service once" "$r.log"
check "core settles, made by this run: appliance-core restarted exactly once ($(ncore "$r"))" test "$(ncore "$r")" = 1
check "core settles, made by this run: the restart came before the kiosk started" after "$r" '^systemctl restart appliance-core.service$' 'restart gale-kiosk.service'
check "core settles, made by this run: then the screen loads" \
  bash -c 'grep -q "restarted appliance-core.service once; GET / on 127.0.0.1:4101 now answers 200" "$1" && grep -q "GET / on 127.0.0.1:4101: 200, this build.s index.html" "$1"' _ "$r.log"
check "core settles, made by this run: the kiosk active and enabled" \
  bash -c '[ "$(cat "$1.state/gale-kiosk.service")" = active ] && [ -L "$1/etc/systemd/system/multi-user.target.wants/gale-kiosk.service" ]' _ "$r"
r=$(mkroot core-settles-empty); mkdir -p "$r/opt/gale/web"; settle_web empty "$r.state/appliance-core.restarted"
set +e; FAKE_WEB=settle-empty instf "$r"; rc=$?; set -e
check "core settles, web root empty when the run began: install exit 0 (rc $rc), the core restarted once ($(ncore "$r"))" \
  bash -c '[ "$1" = 0 ] && [ "$2" = 1 ] && grep -q "/opt/gale/web was empty after appliance-core started" "$3.log"' _ "$rc" "$(ncore "$r")" "$r"
# A core that still answers 404 after the one restart: the run stops there, before the VT.
r=$(mkroot core-serves-404)
set +e; FAKE_WEB=404 instf "$r"; rc=$?; set -e
check "core still 404 after its one restart: refused (rc $rc), named" \
  bash -c '[ "$1" != 0 ] && grep -q "still answers 404 after this run restarted appliance-core once: the core does not serve /opt/gale/web. tty1 was not touched" "$2.log"' _ "$rc" "$r"
check "core still 404 after its one restart: restarted once only ($(ncore "$r"))" test "$(ncore "$r")" = 1
check "core still 404 after its one restart: the kiosk never started, the getty never stopped or disabled, gale-term's drop-in in place" \
  bash -c '! grep -qE "^systemctl (start|restart|stop|disable).*(gale-kiosk|getty@tty1)" "$1.calls" && [ "$(cat "$1.state/getty@tty1.service")" = active ] && [ -f "$1/$2" ]' _ "$r" "$DROPIN_REL"
# Over an earlier build the core settled a root that was there: a 404 is not that, and the core is left alone.
r=$(mkroot roll-404-prior); mkdir -p "$r/opt/gale/web"; cp -r "$DIST/." "$r/opt/gale/web/"
set +e; FAKE_WEB=404 instf "$r"; rc=$?; set -e
check "rollback, 404 over an earlier build (rc $rc): the restart fix named, not 'made by this run'" \
  bash -c '[ "$1" != 0 ] && grep -q "The fix: restart appliance-core once" "$2.log" && ! grep -q "made by this run" "$2.log"' _ "$rc" "$r"
check "rollback, 404 over an earlier build: the core not restarted, and the run says why" \
  bash -c '! grep -E "^systemctl (start|restart|stop|kill|try-restart|reload)" "$1.calls" | grep -q appliance-core && grep -q "appliance-core not restarted: its web root held gale-web when this run began" "$1.log"' _ "$r"
check "rollback, 404 over an earlier build: rolled back" rolled_back "$r"

# A reinstall that fails: tty1 gets its getty back even though the earlier install had disabled it.
r=$(mkroot roll-reinstall)
set +e; instf "$r"; FAKE_CHROMIUM=none instf "$r"; rc=$?; set -e
check "rollback, failed reinstall (rc $rc): getty@tty1 enabled and started, never blank" \
  bash -c '[ "$1" != 0 ] && [ "$(cat "$2.state/getty@tty1.service")" = active ] && [ "$(cat "$2.state/getty@tty1.service.enabled")" = enabled ]' _ "$rc" "$r"
set +e; instf "$r"; rc=$?; set -e
check "rollback, failed reinstall: a rerun is accepted and installs (rc $rc)" \
  bash -c '[ "$1" = 0 ] && grep -q "the login prompt an earlier run.s rollback started" "$2.log" && [ "$(cat "$2.state/gale-kiosk.service")" = active ] && [ ! -e "$2/opt/gale/kiosk/ROLLBACK-GETTY" ]' _ "$rc" "$r"
check "rollback with gale-term's drop-in back: no login-prompt record (the getty is gale-term's)" \
  test ! -e "$RUN/roll-chromium-never-starts/opt/gale/kiosk/ROLLBACK-GETTY"

# ---- a rerun after a failed first install on a host with no gale-term (item 8 of #18) -----------------------
# The droplet's state: no gale-term drop-in, getty@tty1 not running. The failed run's rollback starts
# getty@tty1 (tty1 is never blank) and records that invocation; a rerun takes that login prompt back,
# and no other: not one restarted since, not one recorded for another VT, not one with no record.
mkroot_free() {  # NAME: a Mint-like root with no gale-term drop-in, getty@tty1 inactive; prints its path
  local r=$RUN/$(printf '%s' "$1" | tr -c 'A-Za-z0-9._-' '_')
  mkdir -p "$r/etc/systemd/system" "$r.state"; echo "$r"
}
REC=opt/gale/kiosk/ROLLBACK-GETTY
r=$(mkroot_free free-retry)
set +e; FAKE_CHROMIUM=none instf "$r"; rc=$?; set -e
check "free host, failed first install (rc $rc): getty@tty1 started (a login prompt), recorded by its invocation" \
  bash -c '[ "$1" != 0 ] && [ "$(cat "$2.state/getty@tty1.service")" = active ] && grep -qx "vt=1" "$2/$3" && grep -qx "invocation=$(cat "$2.state/getty@tty1.service.inv")" "$2/$3" && grep -q "a rerun of this installer takes that login prompt back" "$2.log"' _ "$rc" "$r" "$REC"
: > "$r.log"
set +e; instf "$r"; rc=$?; set -e
check "free host, rerun after the rollback: accepted and installed (rc $rc)" \
  bash -c '[ "$1" = 0 ] && ! grep -q "is held" "$2.log" && grep -q "unit getty@tty1.service is active: the login prompt a failed run.s rollback started" "$2.log" && [ "$(cat "$2.state/gale-kiosk.service")" = active ] && [ -L "$2/etc/systemd/system/multi-user.target.wants/gale-kiosk.service" ]' _ "$rc" "$r"
check "free host, rerun: the record is gone once the kiosk is installed" test ! -e "$r/$REC"
r=$(mkroot_free free-restarted)
set +e; FAKE_CHROMIUM=none instf "$r"; GALE_KIOSK_FAKE_BIN=$F FAKE_LOG=$r.calls FAKE_STATE=$r.state "$F/systemctl" restart getty@tty1.service
: > "$r.log"; instf "$r"; rc=$?; set -e
check "free host, the getty restarted since the rollback: refused as held (rc $rc), nothing started" \
  bash -c '[ "$1" != 0 ] && grep -q "  unit getty@tty1.service is active$" "$2.log" && [ "$(grep -c "restart gale-kiosk.service" "$2.calls")" = 1 ]' _ "$rc" "$r"
r=$(mkroot_free free-other-vt)
set +e; FAKE_CHROMIUM=none instf "$r"; sed -i 's/^vt=1$/vt=2/' "$r/$REC"; : > "$r.log"; instf "$r"; rc=$?; set -e
check "free host, a record for another VT: refused as held (rc $rc)" \
  bash -c '[ "$1" != 0 ] && grep -q "tty1 on mint-like is held" "$2.log" && [ "$(grep -c "restart gale-kiosk.service" "$2.calls")" = 1 ]' _ "$rc" "$r"
r=$(mkroot_free free-getty-no-record); echo active > "$r.state/getty@tty1.service"; echo 0123456789abcdef0123456789abcdef > "$r.state/getty@tty1.service.inv"
set +e; instf "$r"; rc=$?; set -e
check "free host, a login prompt no rollback of this installer started: refused as held (rc $rc), nothing started" \
  bash -c '[ "$1" != 0 ] && grep -q "  unit getty@tty1.service is active$" "$2.log" && ! grep -qE "^systemctl (start|restart|stop|disable|enable)" "$2.calls"' _ "$rc" "$r"

# ---- the running kiosk's own processes on tty1 are not holders --------------------------------------------
# As measured on Gangleri: cage and its children in the kiosk's logind session scope, chromium in
# the kiosk user's own app scope, (sd-pam) in its manager's init.scope (uid 999 here, the fake id's).
# GALE_KIOSK_TEST_HOLDERS stands in for ps; FAKE_SESSIONS for loginctl show-session.
KS1=/user.slice/user-999.slice
hold() {  # NAME SESSIONS ROWS...: a dry run with those tty1 processes; ROOT in HR
  local name=$1 sess=$2; shift 2
  HR=$(mkroot "holders-$name")
  printf '%s\n' "$@" > "$HR.holders"
  set +e; FAKE_SESSIONS=$sess GALE_KIOSK_TEST_HOLDERS=$HR.holders instf "$HR" --dry-run; HRC=$?; set -e
}
KROWS=("131280 tty1 999 gale-ki+ $KS1/session-12.scope cage"
       "131302 tty1 999 gale-ki+ $KS1/user@999.service/init.scope (sd-pam)"
       "131343 tty1 999 gale-ki+ $KS1/user@999.service/app.slice/app-org.chromium.Chromium-131343.scope chromium"
       "131352 tty1 999 gale-ki+ $KS1/session-12.scope chromium"
       "131400 tty1 999 gale-ki+ $KS1/user@999.service/app.slice/app-org.chromium.Chromium-131343.scope chromium")
hold kiosk "12:gale-kiosk:1" "${KROWS[@]}"
check "holders: the running kiosk (session scope, app scope, sd-pam) is its own, not a holder (rc $HRC)" \
  bash -c '[ "$1" = 0 ] && ! grep -q "is held" "$2.log"' _ "$HRC" "$HR"
hold mint-bash "12:gale-kiosk:1" "${KROWS[@]}" "4000 tty1 1001 mint /user.slice/user-1001.slice/session-3.scope bash"
check "holders: another user's process on tty1 still holds it (rc $HRC)" \
  bash -c '[ "$1" != 0 ] && grep -q "process 4000 bash (user mint) has tty1 as its terminal" "$2.log" && grep -q "tty1 on mint-like is held" "$2.log"' _ "$HRC" "$HR"
hold login-session "12:login:1" "${KROWS[@]}"
check "holders: the kiosk user in a session that is not gale-kiosk's holds it (rc $HRC)" \
  bash -c '[ "$1" != 0 ] && grep -q "process 131280 cage (user gale-ki+) has tty1" "$2.log"' _ "$HRC" "$HR"
hold other-vt "12:gale-kiosk:2" "${KROWS[@]}"
check "holders: the kiosk user's session on another VT holds it (rc $HRC)" \
  bash -c '[ "$1" != 0 ] && grep -q "process 131280 cage" "$2.log"' _ "$HRC" "$HR"
hold no-session "" "${KROWS[@]}"
check "holders: a session loginctl cannot show holds it (rc $HRC)" test "$HRC" != 0
hold system-unit "12:gale-kiosk:1" "5000 tty1 999 gale-ki+ /system.slice/other.service sh"
check "holders: the kiosk user in another unit holds it (rc $HRC)" \
  bash -c '[ "$1" != 0 ] && grep -q "process 5000 sh" "$2.log"' _ "$HRC" "$HR"
hold other-users-scope "12:gale-kiosk:1" "5001 tty1 1001 mint /user.slice/user-1001.slice/user@1001.service/app.slice/app-x.scope chromium"
check "holders: another user's app scope holds it (rc $HRC)" \
  bash -c '[ "$1" != 0 ] && grep -q "process 5001 chromium (user mint)" "$2.log"' _ "$HRC" "$HR"
hold scope-of-another-uid "12:gale-kiosk:1" "5002 tty1 999 gale-ki+ /user.slice/user-1001.slice/user@1001.service/app.slice/app-x.scope chromium"
check "holders: the kiosk user in another user's manager holds it (rc $HRC)" test "$HRC" != 0
hold other-tty "12:gale-kiosk:1" "${KROWS[@]}" "6000 tty2 1001 mint /user.slice/user-1001.slice/session-3.scope bash"
check "holders: a process on another VT is not tty1's holder (rc $HRC)" test "$HRC" = 0
HR=$(mkroot holders-nosystemctl); printf '%s\n' "${KROWS[0]}" > "$HR.holders"
set +e; FAKE_SESSIONS="12:gale-kiosk:1" GALE_KIOSK_TEST_HOLDERS=$HR.holders inst "$HR" --dry-run; HRC=$?; set -e
check "holders: --no-systemctl cannot ask logind, so a session-scope process holds it (rc $HRC)" test "$HRC" != 0

# ---- an update over a running kiosk ------------------------------------------------------------------------
# First an install (the kiosk runs, getty@tty1 disabled), then the update. The "previous" kiosk is
# marked: a line in its unit and its gale-web build's mark, so a rollback can be seen putting it back.
mkupdate() {  # NAME: a root with an installed, running kiosk; prints it
  local r; r=$(mkroot "update-$1")
  instf "$r" > /dev/null 2>&1 || { echo "the first install failed" >&2; return 1; }
  echo '# PREVIOUS-KIOSK' >> "$r/etc/systemd/system/gale-kiosk.service"
  echo PREVIOUS > "$r/opt/gale/web/.gale-web-build"
  echo 0 > "$r.state/pgrep-n"; : > "$r.calls"
  echo "$r"
}
r=$(mkupdate ok)
set +e; instf "$r"; rc=$?; set -e
check "update: over a running kiosk, exit 0 (rc $rc), said so" \
  bash -c '[ "$1" = 0 ] && grep -q "the gale-web kiosk runs (0 of its processes on tty1); this run updates it in place" "$2.log"' _ "$rc" "$r"
check "update: the kiosk restarted with the new unit and build, enabled; getty@tty1 never started" \
  bash -c '[ "$(cat "$1.state/gale-kiosk.service")" = active ] && ! grep -q PREVIOUS-KIOSK "$1/etc/systemd/system/gale-kiosk.service" && ! grep -qx PREVIOUS "$1/opt/gale/web/.gale-web-build" && [ -L "$1/etc/systemd/system/multi-user.target.wants/gale-kiosk.service" ] && ! grep -qE "^systemctl (start|enable).* getty@tty1" "$1.calls"' _ "$r"
r=$(mkupdate back)
set +e; FAKE_CHROMIUM_FAIL_N=1 instf "$r"; rc=$?; set -e
check "update fails, the previous kiosk comes back (rc $rc)" \
  bash -c '[ "$1" != 0 ] && grep -q "rolling back to the previous kiosk" "$2.log" && grep -q "the previous kiosk runs again on tty1; it stays enabled" "$2.log"' _ "$rc" "$r"
check "update fails: the previous unit and gale-web build are back, this run's build set aside" \
  bash -c 'grep -q PREVIOUS-KIOSK "$1/etc/systemd/system/gale-kiosk.service" && grep -qx PREVIOUS "$1/opt/gale/web/.gale-web-build" && ls -d "$1"/opt/gale/web.failed-* > /dev/null' _ "$r"
check "update fails: the kiosk runs and stays enabled; getty@tty1 neither started nor enabled" \
  bash -c '[ "$(cat "$1.state/gale-kiosk.service")" = active ] && [ -L "$1/etc/systemd/system/multi-user.target.wants/gale-kiosk.service" ] && ! grep -qE "^systemctl (start|enable).* getty@tty1" "$1.calls" && [ "$(cat "$1.state/getty@tty1.service.enabled")" = disabled ]' _ "$r"
check "update fails: the kiosk restarted twice: the new one, then the previous one" \
  bash -c '[ "$(grep -c "restart gale-kiosk.service" "$1.calls")" = 2 ]' _ "$r"
r=$(mkupdate neither)
set +e; FAKE_CHROMIUM=none instf "$r"; rc=$?; set -e
check "update fails and the previous kiosk does not come back either (rc $rc): getty@tty1 enabled and started, never blank" \
  bash -c '[ "$1" != 0 ] && grep -q "the previous kiosk did not come back" "$2.log" && [ "$(cat "$2.state/getty@tty1.service")" = active ] && [ "$(cat "$2.state/getty@tty1.service.enabled")" = enabled ] && [ "$(cat "$2.state/gale-kiosk.service")" != active ]' _ "$rc" "$r"

r=$(mkupdate noconn)
set +e; FAKE_CONN=none instf "$r"; rc=$?; set -e
check "update fails, the previous kiosk runs but does not connect (rc $rc): said so, evidence printed twice, getty@tty1 started" \
  bash -c '[ "$1" != 0 ] && grep -q "the previous kiosk did not come back: .*holds a connection to 127.0.0.1:4101" "$2.log" && [ "$(grep -c "^journalctl -u gale-kiosk.service -n 20" "$2.calls")" = 2 ] && [ "$(cat "$2.state/getty@tty1.service")" = active ]' _ "$rc" "$r"
check "connection failure prints the kiosk journal and the port's connection state" \
  bash -c 'grep -q "(fake journal)" "$1.log" && grep -q "connections to 127.0.0.1:4101 on .* (ss -Htnp, all states)" "$1.log"' _ "$r"

# ---- a stale half-made copy of the web root is moved aside, not written into -------------------------------
r=$(mkroot stale-web-new); mkdir -p "$r/opt/gale/web.new"; echo junk > "$r/opt/gale/web.new/junk.txt"
set +e; inst "$r"; rc=$?; set -e
check "install over a stale web.new (rc $rc): moved aside, kept, and not in the web root" \
  bash -c '[ "$1" = 0 ] && ls "$2"/opt/gale/web.new.stale-*/junk.txt >/dev/null && [ ! -e "$2/opt/gale/web/junk.txt" ]' _ "$rc" "$r"

# ---- where the core runs: the unit's main process, or the launcher's direct child ----------------------
# A copy of bash named appliance-core stands in for the core: its argv[0] and its comm are
# appliance-core, and its argv carries the core's flags. $RUN/bin/launch stands in for
# install_core.sh's launcher; its own argv carries decoy flags the installer must not read.
mkdir -p "$RUN/bin"
cp /bin/bash "$RUN/bin/appliance-core"
cat > "$RUN/bin/launch" <<'EOF'
#!/bin/bash
# launch KIND [decoys...]: the core's flags come from CORE_ARGS
# (simple commands, not a function: an async simple command is exec'd in the forked child)
read -ra A <<< "$CORE_ARGS"
L='while :; do sleep 1; done'
case $1 in
  child) "$CORE" -c "$L" appliance-core "${A[@]}" & ;;
  grandchild) ( "$CORE" -c "$L" appliance-core "${A[@]}"; : ) & ;;
  other) sleep 600 & ;;
  two) "$CORE" -c "$L" appliance-core "${A[@]}" & "$CORE" -c "$L" appliance-core "${A[@]}" & ;;
esac
wait
EOF
chmod 755 "$RUN/bin/launch"
tree() {  # KIND CORE_ARGS: start a process tree; sets TOP to the pid systemd would call MainPID
  local kind=$1 n
  if [ "$kind" = main ]; then
    "$RUN/bin/appliance-core" -c 'while :; do sleep 1; done' appliance-core $2 & TOP=$!
  else
    CORE=$RUN/bin/appliance-core CORE_ARGS=$2 /bin/bash "$RUN/bin/launch" "$kind" --web-port 4199 --web-root /opt/decoy/web & TOP=$!
  fi
  TREES="$TREES $TOP"
  case $kind in main|child|other) n=1 ;; grandchild) n=2 ;; two) n=2 ;; esac
  for _ in $(seq 50); do   # until the tree has its shape
    case $kind in
      main) [ "$(cat /proc/$TOP/comm 2>/dev/null)" = appliance-core ] && return 0 ;;
      grandchild) for c in $(/bin/ps -o pid= --ppid "$TOP"); do [ -n "$(/bin/ps -o pid= --ppid "$c")" ] && return 0; done ;;
      *) [ "$(/bin/ps -o comm= --ppid "$TOP" | grep -c .)" -ge "$n" ] && [ -z "$(/bin/ps -o comm= --ppid "$TOP" | grep -x bash)" ] && return 0 ;;
    esac
    sleep 0.1
  done
  echo "test_install_gale_kiosk: the $kind tree did not take its shape" >&2; return 1
}
instp() {  # ROOT ARGS...: the installer on ROOT with the stand-ins, the core read from /proc under FAKE_MAINPID=$TOP
  local r=$1; shift
  GALE_KIOSK_FAKE_BIN=$F FAKE_LOG=$r.calls FAKE_STATE=$r.state FAKE_MAINPID=$TOP GALE_KIOSK_START_WAIT_S=2 \
    GALE_KIOSK_TEST_WEB_PORT=${WEBPORT[good]} "$I" mint-like --local --root "$r" --dist "$DIST" "$@" >> "$r.log" 2>&1
}
WEBARGS="--api-port 4100 --web-port 4101 --web-root /opt/gale/web"

tree main "$WEBARGS"
check "core layout, old: the main process is appliance-core itself" test "$(cat /proc/$TOP/comm)" = appliance-core
r=$(mkroot core-main)
set +e; instp "$r" --dry-run; rc=$?; set -e
check "core layout, old (rc $rc): found as the unit's main process" \
  bash -c '[ "$1" = 0 ] && grep -q "appliance-core on mint-like: its unit.s main process$" "$2" && grep -q "serves the screen on 127.0.0.1:4101 from /opt/gale/web (absent)" "$2"' _ "$rc" "$r.log"
check "core layout, old: nothing written" pristine "$r"

tree child "--api-port 4100 --web-port 4101 --web-root /opt/gale/web2"
check "core layout, new: the main process is the launcher, its child appliance-core" \
  bash -c '[ "$(cat /proc/$1/comm)" = bash ] && [ "$(/bin/ps -o comm= --ppid "$1")" = appliance-core ]' _ "$TOP"
r=$(mkroot core-child)
set +e; instp "$r" --dry-run; rc=$?; set -e
check "core layout, new (rc $rc): found as the launcher's direct child" \
  bash -c '[ "$1" = 0 ] && grep -q "appliance-core on mint-like: the direct child of its unit.s main process (bash)" "$2"' _ "$rc" "$r.log"
check "core layout, new: port and web root read from the child, not the launcher's decoys" \
  bash -c 'grep -q "serves the screen on 127.0.0.1:4101 from /opt/gale/web2 (absent)" "$1" && ! grep -q "decoy\|4199" "$1"' _ "$r.log"
check "core layout, new: nothing written" pristine "$r"
r=$(mkroot core-child-install)
set +e; instp "$r"; rc=$?; set -e
check "core layout, new: install (rc $rc) makes the missing web root /opt/gale/web2 and fills it" \
  bash -c '[ "$1" = 0 ] && cmp -s "$3/index.html" "$2/opt/gale/web2/index.html" && [ -f "$2/opt/gale/web2/.gale-web-build" ] && [ "$(stat -c %a "$2/opt/gale" "$2/opt/gale/web2" | tr "\n" " ")" = "755 755 " ]' _ "$rc" "$r" "$DIST"
check "core layout, new: the unit checks the child's web root" grep -qxF 'ExecStartPre=/usr/bin/test -f /opt/gale/web2/index.html' "$r/etc/systemd/system/gale-kiosk.service"
check "core layout, new: the core and its launcher were not touched" \
  bash -c '! grep -E "appliance-core" "$1" | grep -qE "^systemctl (start|restart|stop|disable|enable|kill)" && kill -0 "$2"' _ "$r.calls" "$TOP"

tree child "--api-port 4100 --web-port 4102 --web-root /opt/gale/web"
r=$(mkroot core-child-port)
set +e; instp "$r" --dry-run; rc=$?; set -e
check "core layout, new: the child's own --web-port 4102 is refused (rc $rc)" \
  bash -c '[ "$1" != 0 ] && grep -q "serves the screen on port 4102" "$2"' _ "$rc" "$r.log"

refusep() {  # NAME WANT_TEXT: with TOP from tree
  local name=$1 want=$2 r rc
  r=$(mkroot "refusep-$name")
  set +e; instp "$r" --dry-run; rc=$?; set -e
  check "core layout, refuses $name (rc $rc): $(grep -o -- "$want" "$r.log" | head -n 1)" bash -c '[ "$1" != 0 ] && grep -q -- "$2" "$3"' _ "$rc" "$want" "$r.log"
  check "core layout, refuses $name: nothing written" pristine "$r"
}
tree grandchild "$WEBARGS"
refusep grandchild "its unit's main process is bash: bash, and neither it nor a direct child is appliance-core"
tree other "$WEBARGS"
refusep other-program "its unit's main process is bash: sleep, and neither it nor a direct child is appliance-core"
tree two "$WEBARGS"
refusep two-cores "has 2 direct children named appliance-core"
TOP=0 refusep no-main-pid "appliance-core is not running on mint-like (its unit's main process is 'none')"

# Gives the getty: systemd has given up.
for c in "crash-loop-gave-up failed exit-code - unasked" "crash-loop-core-dump failed core-dump - unasked" \
         "manual-start-refused failed start-limit-hit - asked" "no-record failed exit-code - none"; do
  set -- $c; j=$4; [ "$j" != - ] || j=
  set +e; fb "$1" "$2" "$3" "$j" "$5"; rc=$?; set -e
  check "fallback: $1 ($2, $3, last stop $5; rc $rc): starts getty@tty1 without waiting" \
    bash -c '[ "$1" = 0 ] && grep -qx -- "--no-block start getty@tty1.service" "$2"' _ "$rc" "$RUN/fb-$1.log"
done
check "fallback: reads gale-kiosk.service's state and jobs" \
  bash -c 'grep -qx "show -p ActiveState -p Result gale-kiosk.service" "$1" && grep -qx "list-jobs --no-legend --plain gale-kiosk.service" "$1"' _ "$RUN/fb-crash-loop-gave-up.log"
# Leaves it alone: a requested stop (even one where cage died badly), a restart, a crash
# being restarted, a running kiosk.
for c in "stop-cage-aborted failed signal - asked" "stop-cage-core-dump failed core-dump - asked" \
         "restart-stop-phase failed core-dump restart asked" "restart-start-queued failed signal start asked" \
         "restart-already-back active success - asked" "restart-starting activating success - asked" \
         "crash-auto-restart activating exit-code - unasked" "crash-restart-job failed exit-code restart unasked" \
         "stopped-clean inactive success - asked" "running active success - unasked"; do
  set -- $c; j=$4; [ "$j" != - ] || j=
  set +e; fb "$1" "$2" "$3" "$j" "$5"; rc=$?; set -e
  check "fallback: $1 ($2, $3, job ${j:-none}, last stop $5; rc $rc): getty@tty1 left alone" \
    bash -c '[ "$1" = 0 ] && ! grep -q start "$2"' _ "$rc" "$RUN/fb-$1.log"
done
for v in FB_SHOW_FAILS FB_JOBS_FAIL; do
  : > "$RUN/fb-unreadable.log"
  set +e; env "$v=1" FB_LOG=$RUN/fb-unreadable.log FB_STATE=failed FB_RESULT=exit-code GALE_KIOSK_STOP_FILE=$FBREC \
    GALE_KIOSK_SYSTEMCTL=$RUN/fb-systemctl "$VTH" fallback 1 > /dev/null 2>&1; rc=$?; set -e
  check "fallback: $v, the kiosk's state unreadable (rc $rc): nothing started, the fallback fails" \
    bash -c '[ "$1" = 1 ] && ! grep -q start "$2"' _ "$rc" "$RUN/fb-unreadable.log"
done
for a in "" 0 x1; do
  set +e; GALE_KIOSK_SYSTEMCTL=$RUN/fb-systemctl FB_LOG=$RUN/fb-arg.log "$VTH" fallback $a > /dev/null 2>&1; rc=$?; set -e
  check "fallback: VT '$a' refused (rc $rc)" test "$rc" = 2
done
: > "$RUN/fb-vt3.log"; echo "unasked exit-code" > "$FBREC"
set +e; FB_LOG=$RUN/fb-vt3.log FB_STATE=failed FB_RESULT=exit-code GALE_KIOSK_STOP_FILE=$FBREC \
  GALE_KIOSK_SYSTEMCTL=$RUN/fb-systemctl "$VTH" fallback 3 > /dev/null 2>&1; set -e
check "fallback: --vt 3 starts getty@tty3" grep -qx -- '--no-block start getty@tty3.service' "$RUN/fb-vt3.log"
# stopped: the record says whether the stop was asked for, from the kiosk's job.
st() {  # JOB RESULT: run stopped; prints the record
  rm -f "$FBREC"; FB_LOG=$RUN/fb-stopped.log FB_JOBS=$1 SERVICE_RESULT=$2 GALE_KIOSK_STOP_FILE=$FBREC \
    GALE_KIOSK_SYSTEMCTL=$RUN/fb-systemctl "$VTH" stopped > /dev/null 2>&1; cat "$FBREC"
}
check "stopped: a stop job: asked" test "$(st stop core-dump)" = "asked core-dump"
check "stopped: a restart job: asked" test "$(st restart signal)" = "asked signal"
check "stopped: a start job (a failed start, an auto-restart's): unasked" test "$(st start exit-code)" = "unasked exit-code"
check "stopped: no job (a crash): unasked" test "$(st '' signal)" = "unasked signal"
rm -f "$FBREC"
set +e; FB_JOBS_FAIL=1 FB_LOG=$RUN/fb-stopped.log GALE_KIOSK_STOP_FILE=$FBREC GALE_KIOSK_SYSTEMCTL=$RUN/fb-systemctl "$VTH" stopped > /dev/null 2>&1; rc=$?; set -e
check "stopped: jobs unreadable (rc $rc): unasked, and it never fails the stop" bash -c '[ "$1" = 0 ] && grep -q "^unasked" "$2"' _ "$rc" "$FBREC"
set +e; GALE_KIOSK_STOP_FILE=$RUN/no-such-dir/rec GALE_KIOSK_SYSTEMCTL=$RUN/fb-systemctl FB_LOG=$RUN/fb-stopped.log "$VTH" stopped > /dev/null 2>&1; rc=$?; set -e
check "stopped: the record cannot be written (rc $rc): it still exits 0" test "$rc" = 0

# ---- the launcher's stop: chromium first, then cage; exit 0 on a requested stop ----------------------
# A stand-in cage runs its "chromium" (a copy of sleep, an ELF file named chromium) as its child
# and ends when it does, with its status. FAKE_CAGE_TERM: abort (on SIGTERM, ends with status
# 134, what an abort gives its parent, as cage did on Gangleri; not a real SIGABRT, which
# munin's apport would file as a crash report), ignore (deaf to SIGTERM) or exit.
# FAKE_CAGE_KEEP=1: cage does not end when chromium does. FAKE_CAGE_RC: the status cage ends
# with once chromium has ended.
LB=$RUN/launch; mkdir -p "$LB"
cp /usr/bin/sleep "$LB/chromium"
cat > "$LB/cage" <<'SHEOF'
#!/bin/bash
echo $$ > "$FAKE_CAGE_DIR/cage.pid"
printf '%s\n' "$@" > "$FAKE_CAGE_DIR/cage.args"
"$FAKE_CAGE_DIR/chromium" 300 & app=$!
# After the app starts: an ignored signal would be passed on to it, and chromium is not deaf.
case ${FAKE_CAGE_TERM:-exit} in
  abort) trap 'exit 134' TERM ;;
  ignore) trap '' TERM ;;
esac
echo "$app" > "$FAKE_CAGE_DIR/chromium.pid"
while :; do
  wait "$app"; rc=$?
  [ -d "/proc/$app" ] && continue
  break
done
# An interruptible wait (sleep in the background), so a trapped SIGTERM is acted on at once.
[ -z "${FAKE_CAGE_KEEP:-}" ] || while :; do sleep 1 & wait $!; done
exit "${FAKE_CAGE_RC:-$rc}"
SHEOF
chmod 755 "$LB/cage"
L=$REPO/apps/gale-web/kiosk/gale-kiosk-launch
launch() {  # NAME: start the launcher in the background, its pid in LPID, once chromium runs
  rm -f "$LB/cage.pid" "$LB/chromium.pid"
  env FAKE_CAGE_DIR="$LB" GALE_KIOSK_CAGE="$LB/cage" GALE_KIOSK_BROWSER="$LB/chromium" GALE_KIOSK_STATE="$LB/state" \
    GALE_KIOSK_STOP_S=1 "$L" > "$LB/$1.out" 2>&1 & LPID=$!; TREES="$TREES $LPID"
  for _ in $(seq 100); do [ -s "$LB/chromium.pid" ] && break; sleep 0.05; done
  CAGEPID=$(cat "$LB/cage.pid") CHPID=$(cat "$LB/chromium.pid")
}
gone() { local p; for p in "$@"; do [ ! -d "/proc/$p" ] || [ "$(awk '{print $3}' "/proc/$p/stat" 2>/dev/null)" = Z ] || return 1; done; }
stopcase() {  # NAME: TERM the launcher; LRC its status; LSECS how long it took
  launch "$1"; local t0=$SECONDS
  kill -TERM "$LPID"; set +e; wait "$LPID"; LRC=$?; set -e; LSECS=$((SECONDS - t0))
}
stopcase clean
check "launcher stop: cage ends with chromium: exit 0, chromium and cage gone" \
  bash -c '[ "$1" = 0 ] && grep -q "stopping: chromium first, then cage" "$2" && grep -q "stopped (cage.s status" "$2"' _ "$LRC" "$LB/clean.out"
check "launcher stop: nothing left (clean)" gone "$CAGEPID" "$CHPID"
FAKE_CAGE_TERM=abort FAKE_CAGE_KEEP=1 stopcase abort
check "launcher stop: cage aborts on SIGTERM (status 134): the launcher still exits 0" \
  bash -c '[ "$1" = 0 ] && grep -q "stopped (cage.s status 134)" "$2"' _ "$LRC" "$LB/abort.out"
check "launcher stop: nothing left (abort)" gone "$CAGEPID" "$CHPID"
FAKE_CAGE_TERM=ignore FAKE_CAGE_KEEP=1 stopcase deaf
check "launcher stop: cage deaf to SIGTERM: SIGKILL after the waits, exit 0 ($LSECS s)" \
  bash -c '[ "$1" = 0 ] && grep -q "stopped (cage.s status 137)" "$2" && [ "$3" -le 6 ]' _ "$LRC" "$LB/deaf.out" "$LSECS"
check "launcher stop: nothing left (deaf)" gone "$CAGEPID" "$CHPID"
launch crash
kill -KILL "$CHPID"; set +e; wait "$LPID"; LRC=$?; set -e
check "launcher: chromium crashes, cage ends: the launcher fails (rc $LRC), so Restart=always restarts it" \
  bash -c '[ "$1" != 0 ] && grep -q "cage ended by itself with status 137" "$2"' _ "$LRC" "$LB/crash.out"
FAKE_CAGE_RC=0 launch crash-clean
kill -KILL "$CHPID"; set +e; wait "$LPID"; LRC=$?; set -e
check "launcher: cage ends by itself with status 0: still a failure (rc $LRC)" test "$LRC" = 1

# A chromium that left cage's tree (on munin, chromium moves itself into a systemd scope of its
# own): the launcher ends it before it exits, on a stop and on a crash alike.
stray() {  # start a process of this user with the kiosk's profile, not cage's child; STRAY its pid
  python3 -I -c 'import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN) if __import__("sys").argv[1] == "deaf" else None; time.sleep(300)' \
    "$1" "--user-data-dir=$LB/state/profile" & STRAY=$!; TREES="$TREES $STRAY"
}
launch escaped; stray plain
kill -TERM "$LPID"; set +e; wait "$LPID"; LRC=$?; set -e
check "launcher stop: a chromium left on its profile outside cage's tree is ended too (rc $LRC)" \
  bash -c '[ "$1" = 0 ] && grep -q "ending chromium left on its profile (pid $3)" "$2" && sleep 0.3 && { [ ! -d "/proc/$3" ] || [ "$(awk "{print \$3}" "/proc/$3/stat" 2>/dev/null)" = Z ]; }' _ "$LRC" "$LB/escaped.out" "$STRAY"
kill -KILL "$STRAY" 2>/dev/null || true; wait "$STRAY" 2>/dev/null || true
launch escaped-deaf; stray deaf
t0=$SECONDS; kill -TERM "$LPID"; set +e; wait "$LPID"; set -e
check "launcher stop: one deaf to SIGTERM gets SIGKILL ($((SECONDS - t0)) s)" bash -c 'sleep 0.3; [ ! -d "/proc/$1" ] || [ "$(awk "{print \$3}" "/proc/$1/stat")" = Z ]' _ "$STRAY"
kill -KILL "$STRAY" 2>/dev/null || true; wait "$STRAY" 2>/dev/null || true
launch escaped-crash; stray plain
kill -KILL "$CHPID"; set +e; wait "$LPID"; LRC=$?; set -e
check "launcher crash: the one left on the profile is ended before the restart (rc $LRC)" \
  bash -c '[ "$1" != 0 ] && grep -q "ending chromium left on its profile" "$2" && sleep 0.3 && { [ ! -d "/proc/$3" ] || [ "$(awk "{print \$3}" "/proc/$3/stat")" = Z ]; }' _ "$LRC" "$LB/escaped-crash.out" "$STRAY"
kill -KILL "$STRAY" 2>/dev/null || true; wait "$STRAY" 2>/dev/null || true
launch other-profile
python3 -I -c 'import time; time.sleep(300)' "--user-data-dir=$LB/other/profile" & OTHER=$!; TREES="$TREES $OTHER"
python3 -I -c 'import time; time.sleep(300)' "--user-data-dir=$LB/state/profile2" & SIB=$!; TREES="$TREES $SIB"
kill -TERM "$LPID"; set +e; wait "$LPID"; set -e
check "launcher stop: a process with another profile is left alone" test -d "/proc/$OTHER"
check "launcher stop: a sibling profile (.../profile2) is left alone" test -d "/proc/$SIB"
kill "$OTHER" "$SIB" 2>/dev/null || true; wait "$OTHER" "$SIB" 2>/dev/null || true
# A chromium a SIGKILLed or crashed launcher left on the profile: swept before cage starts.
stray plain
launch stale-at-start
check "launcher start: a chromium left on the profile is ended before cage starts" \
  bash -c 'grep -q "ending chromium left on its profile (pid $2)" "$1" && { [ ! -d "/proc/$2" ] || [ "$(awk "{print \$3}" "/proc/$2/stat")" = Z ]; } && [ -s "$3" ]' _ "$LB/stale-at-start.out" "$STRAY" "$LB/chromium.pid"
kill -KILL "$STRAY" 2>/dev/null || true; wait "$STRAY" 2>/dev/null || true
kill -TERM "$LPID"; set +e; wait "$LPID"; set -e
# The worst stop: chromium gone, cage deaf to SIGTERM, a chromium on the profile deaf too.
FAKE_CAGE_TERM=ignore FAKE_CAGE_KEEP=1 launch worst; stray deaf
t0=$(date +%s.%N); kill -TERM "$LPID"; set +e; wait "$LPID"; LRC=$?; set -e; t1=$(date +%s.%N)
WORST=$(python3 -I -c 'import sys; print(round(float(sys.argv[2]) - float(sys.argv[1]), 1))' "$t0" "$t1")
check "launcher stop: the worst case took $WORST s, within 3 x GALE_KIOSK_STOP_S + 2 s (5 s at 1 s), exit 0 (rc $LRC)" \
  python3 -I -c 'import sys; sys.exit(not (float(sys.argv[1]) <= 5 and sys.argv[2] == "0"))' "$WORST" "$LRC"
kill -KILL "$STRAY" 2>/dev/null || true; wait "$STRAY" 2>/dev/null || true

# ---- the launcher's page: always the wait page, which opens gale-web itself --------------------------
GALE_KIOSK_URL=http://127.0.0.1:${WEBPORT[good]}/ launch page-core-up
kill -TERM "$LPID"; set +e; wait "$LPID"; set -e
check "launcher: the core's port answering or not, chromium opens the wait page (no probe)" grep -qxF -- '--app=file:///opt/gale/kiosk/wait.html' "$LB/cage.args"
check "launcher: and says so" grep -q "the wait page (file:///opt/gale/kiosk/wait.html) .* it opens http://127.0.0.1:${WEBPORT[good]}/ when the core answers" "$LB/page-core-up.out"
check "launcher: no probe of the core's port" fails grep -q '/dev/tcp' "$L"
for bad in http://example.invalid/x.html file:///opt/gale/kiosk/wait.html#x=1 'file:///opt/gale/kiosk/wait.html#state=http://x/state.js' file:///opt/gale/kiosk/wait.js; do
  set +e; env GALE_KIOSK_DRY_RUN=1 GALE_KIOSK_WAIT_PAGE="$bad" GALE_KIOSK_CAGE="$LB/cage" GALE_KIOSK_BROWSER="$LB/chromium" "$L" > /dev/null 2>&1; rc=$?; set -e
  check "launcher: refuses the wait page $bad (rc $rc)" test "$rc" = 1
done
check "launcher: the dry run's page is the wait page" \
  bash -c 'env GALE_KIOSK_DRY_RUN=1 GALE_KIOSK_CAGE="$2" GALE_KIOSK_BROWSER="$3" GALE_KIOSK_STATE="$4" "$1" | grep -qxF -- --app=file:///opt/gale/kiosk/wait.html' _ "$L" "$LB/cage" "$LB/chromium" "$LB/state"

# ---- the wait page's reason: gale-kiosk-vt state ------------------------------------------------------
# Fixed sentences for core.json's "core" states (scripts/install_core.sh's launcher); nothing
# else of core.json, whose "why" names paths and the call.
SJ=$RUN/state
mkdir -p "$SJ"
sreason() {  # CORE_STATE: the reason written for a core.json with that state
  printf '{"t": 1, "core": "%s", "why": "STORE FULL: /srv/greybeard-store/greybeard-ale/gangleri K9SECRET"}\n' "$1" > "$SJ/core.json"
  GALE_KIOSK_STATE_ONCE=1 GALE_KIOSK_CORE_JSON=$SJ/core.json GALE_KIOSK_STATE_JS=$SJ/state.js "$VTH" state > /dev/null
  sed -n 's/^window.GALE_KIOSK_STATE = {"reason": "\(.*\)"};$/\1/p' "$SJ/state.js"
}
while IFS='|' read -r st want; do
  check "state: '$st' gives '$want'" test "$(sreason "$st")" = "$want"
done <<'TABLE'
store not mounted|The data store is not mounted.
store not set up|The station's directory on the data store is not there.
store full|The data store is full.
store not writable|The data store refuses writes.
store not answering|The data store is not answering.
not answering|The data store is not answering.
no station identity on the store|There is no station identity.
more than one station identity in /home/mint/greybeard-ale/local/core|There is more than one station identity.
station identity mismatch on the store|The station identity does not match the settings.
no station database on the store|The station's database is missing.
no station|No station call is set.
bad settings|The core's settings are refused.
stopped|The core is stopped.
running|The core says it is running, but its screen does not answer yet.
TABLE
for st in "something new" "store full /srv/x" "k9secret" "no station K9SECRET"; do
  r=$(sreason "$st")
  check "state: '$st' gives a fixed sentence or none ('$r'), never its own words" \
    bash -c '! grep -qiE "srv|k9secret|something" <<< "$1" && { [ "$1" = "" ] || [ "$1" = "The data store is full." ] || [ "$1" = "No station call is set." ]; }' _ "$r"
done
sreason "store full" > /dev/null
check "state: nothing of core.json's why reaches the page (no path, no call)" \
  bash -c '! grep -qE "/srv|K9SECRET|greybeard-store" "$1"' _ "$SJ/state.js"
check "state: the file is one line of JavaScript that sets GALE_KIOSK_STATE" \
  bash -c '[ "$(grep -c . "$1")" = 1 ] && grep -q "^window.GALE_KIOSK_STATE = {" "$1"' _ "$SJ/state.js"
# A stand-in systemctl: this machine's own is never asked (the core's unit, when core.json gives no state).
printf '#!/bin/bash\n[ "$1" = is-active ] && echo "${FAKE_CORE_ACTIVE:-inactive}"\n' > "$SJ/systemctl"; chmod 755 "$SJ/systemctl"
printf 'not json at all\n' > "$SJ/core.json"
FAKE_CORE_ACTIVE=unknown GALE_KIOSK_SYSTEMCTL=$SJ/systemctl GALE_KIOSK_STATE_ONCE=1 GALE_KIOSK_CORE_JSON=$SJ/core.json GALE_KIOSK_STATE_JS=$SJ/state.js "$VTH" state > /dev/null
check "state: a core.json it cannot read gives no reason of its own (the unit's word, here none)" grep -q '"reason": ""' "$SJ/state.js"
# No core.json state (no launcher wrote one: a dev host): systemd's word for the core's unit.
nojson() {  # WORD [JSON]: the reason written when core.json is not there (or JSON is), the core unit being WORD
  rm -f "$SJ/no-such.json"; [ -z "${2:-}" ] || printf '%s\n' "$2" > "$SJ/no-such.json"
  FAKE_CORE_ACTIVE=$1 GALE_KIOSK_SYSTEMCTL=$SJ/systemctl GALE_KIOSK_STATE_ONCE=1 GALE_KIOSK_CORE_JSON=$SJ/no-such.json GALE_KIOSK_STATE_JS=$SJ/state.js "$VTH" state > /dev/null
  sed -n 's/^window.GALE_KIOSK_STATE = {"reason": "\(.*\)"};$/\1/p' "$SJ/state.js"
}
while IFS='|' read -r w want; do
  check "state: no core.json, the core's unit '$w' gives '$want'" test "$(nojson "$w")" = "$want"
done <<'TABLE'
failed|The core service failed.
inactive|The core service is not running.
activating|The core service is starting.
active|The core service is running, but its screen does not answer yet.
unknown|
TABLE
check "state: a core.json with a state it does not know gives no reason, whatever the unit says" test "$(nojson failed '{"t": 1, "core": "something new"}')" = ""
check "state: a core.json state wins over the unit's word" test "$(nojson failed '{"t": 1, "core": "stopped"}')" = "The core is stopped."
check "state: the file carries the reason only (no URL: the page's is fixed)" fails grep -q '"url"' "$SJ/state.js"

# ---- the wait page itself: local, CSP-clean, no outside URL ----------------------------------------------
K=$REPO/apps/gale-web/kiosk
check "wait page: one CSP, as designed" grep -qF '<meta http-equiv="Content-Security-Policy" content="default-src '"'"'none'"'"'; script-src file:; style-src file:; connect-src http://127.0.0.1:4101">' "$K/wait.html"
check "wait page: no inline script or style, no on* handler" \
  bash -c '! grep -qE "<script>|<script [^>]*>[^<]|<style|style=| on[a-z]+=" "$1"' _ "$K/wait.html"
check "wait page: script and stylesheet are its own files, relative" \
  bash -c 'grep -q "<script src=\"wait.js\" defer></script>" "$1" && grep -q "<link rel=\"stylesheet\" href=\"wait.css\">" "$1"' _ "$K/wait.html"
check "wait page: no URL but 127.0.0.1 and its own files" \
  bash -c '! grep -hoE "(https?|wss?)://[^ \"'"'"')]*" "$@" | grep -vE "^http://127\.0\.0\.1:"' _ "$K/wait.html" "$K/wait.js" "$K/wait.css"
check "wait page: its one port is 4101, in the CSP and the script, nothing else" \
  bash -c '[ "$(grep -ohE "127\.0\.0\.1:[0-9*]+" "$1" "$2" | sort -u)" = "127.0.0.1:4101" ]' _ "$K/wait.html" "$K/wait.js"
check "wait page: says plainly that the core is not answering" grep -q '<h1>The message core is not answering.</h1>' "$K/wait.html"
check "wait page: the reason is set as text, never markup" bash -c '! grep -qE "innerHTML|outerHTML|insertAdjacentHTML|document.write" "$1" && grep -q "el.textContent = reason" "$1"' _ "$K/wait.js"
check "policy: allows the wait page, its files and state.js, and nothing else new" \
  python3 -I -c 'import json, sys; a = json.load(open(sys.argv[1]))["URLAllowlist"]; sys.exit(a != ["127.0.0.1:4101", "file:///opt/gale/kiosk/wait.html", "file:///opt/gale/kiosk/wait.js", "file:///opt/gale/kiosk/wait.css", "file:///run/gale-kiosk/state.js"])' "$K/gale-kiosk-policy.json"

echo "test_install_gale_kiosk: run $RUN"
if [ "$FAIL" = 0 ]; then echo "test_install_gale_kiosk: PASS ($PASS checks)"; exit 0; fi
echo "test_install_gale_kiosk: FAIL ($FAIL of $((PASS + FAIL)) checks)"; exit 1
