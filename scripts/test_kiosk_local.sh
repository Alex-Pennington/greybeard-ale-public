#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
#
# The gale-web kiosk's checks on munin, headless, against the real message core
# (docs/gale-kiosk.md). Nothing is installed: cage, chromium, wtype,
# wl-clipboard and grim are unpacked from their .debs into this run's directory.
#
#   scripts/test_kiosk_local.sh --core-bin FILE --kiosk-deb FILE [--dist DIR] [--debs DIR]
#
# Run it under munin's load rule:
#   systemd-run --user --scope -q -p CPUQuota=100% nice -n 19 ionice -c3 scripts/test_kiosk_local.sh ...
#
# --core-bin FILE  appliance-core with --web-port (the core repo's src/appliance-core,
#                  76390b1 or later), built here
# --kiosk-deb FILE Linux Mint's chromium .deb, as Gangleri's apt has it (apt-get download chromium
#                  on a Mint 22.x host, or packages.linuxmint.com); its Version must be a
#                  "linuxmint" build
# --dist DIR       gale-web's build (default apps/gale-web/dist; npm run build first)
# --debs DIR       where cage, wtype, wl-clipboard, grim and their libraries are, or are
#                  fetched with apt-get download (default: this run's directory)
#
# Each run gets a new directory, .tmp/kiosk-test/<UTC>/, and leaves it (nothing here deletes):
# the core's stores, the browser profile, screenshots (*.png) and logs.
#
# The checks:
#   launcher   gale-kiosk-launch's command (GALE_KIOSK_DRY_RUN): cage -s -d, the spec's flags,
#              --ozone-platform=wayland, no remote-debugging flag; it refuses a wrapper
#              script, a snap, and a page that is not http://127.0.0.1:PORT/
#   vt         gale-kiosk-vt wait fails on a closed port and passes on an open one, and
#              switches no VT unless GALE_KIOSK_ACTIVATE asks (GALE_KIOSK_NO_VT prints it)
#   page       the core (a loopback pair of made-up stations STA-A and STA-B, no airtime,
#              no radio) serves gale-web on 127.0.0.1:4101; cage (headless backend, pixman)
#              runs the launcher's own command, with one test-only flag, --no-sandbox (an
#              unpacked chrome-sandbox cannot be setuid root). It opens the repo's wait page,
#              which opens the core's page on 127.0.0.1:4101; the page opens the core's WebSocket
#   devtools   no chromium process listens on any TCP port, and none carries a
#              remote-debugging flag
#   clipboard  STA-B sends STA-A a message. Keys typed through cage's virtual keyboard
#              (wtype): F3, Down, Enter, y on MSG-VIEW. The Wayland clipboard (wl-paste) then
#              holds the message's lines: the system clipboard took the copy, not only the
#              app's own buffer. Then F2 and Ctrl+V into Compose (screenshot only; nothing sent)
#   trusted    F8, F4, X, y: the protected "mark all done" takes the y typed through the
#              virtual keyboard, and the core shows nothing pending. So a key typed into the
#              compositor is a trusted key, and the boundary is who can open the Wayland socket
#
# Not checked here (needs Gangleri): the managed policy (read only from
# /etc/chromium/policies), logind and the PAM session on a real VT, the setuid sandbox, the
# GPU, and VT switching.
set -euo pipefail

usage() { sed -n '3,/^set -euo/p' "$0" | sed '$d'; }
CORE_BIN= KIOSK_DEB= DIST= DEBS=
while [ $# -gt 0 ]; do
  case $1 in
    --core-bin) CORE_BIN=$2; shift 2 ;;
    --kiosk-deb) KIOSK_DEB=$2; shift 2 ;;
    --dist) DIST=$2; shift 2 ;;
    --debs) DEBS=$2; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown option $1 (see --help)" >&2; exit 2 ;;
  esac
done
REPO=$(cd "$(dirname "$0")/.." && pwd)
DIST=${DIST:-$REPO/apps/gale-web/dist}
[ -x "$CORE_BIN" ] || { echo "--core-bin: not an executable: $CORE_BIN" >&2; exit 2; }
"$CORE_BIN" --help 2>&1 | grep -q -- '--web-port' || { echo "--core-bin: this core has no --web-port" >&2; exit 2; }
[ -f "$DIST/index.html" ] || { echo "no $DIST/index.html (npm run build in apps/gale-web)" >&2; exit 2; }
[ -f "$KIOSK_DEB" ] || { echo "--kiosk-deb: no file $KIOSK_DEB" >&2; exit 2; }
[ "$(dpkg-deb -f "$KIOSK_DEB" Package)" = chromium ] && dpkg-deb -f "$KIOSK_DEB" Version | grep -q linuxmint \
  || { echo "--kiosk-deb: $KIOSK_DEB is not Linux Mint's chromium .deb" >&2; exit 2; }
echo "test_kiosk_local: chromium $(dpkg-deb -f "$KIOSK_DEB" Version), sha256 $(sha256sum < "$KIOSK_DEB" | cut -d' ' -f1)"
for p in 4101 4102 4190 4191; do
  if (exec 3<>"/dev/tcp/127.0.0.1/$p") 2>/dev/null; then echo "port $p on 127.0.0.1 is taken" >&2; exit 2; fi
done

RUN=$REPO/.tmp/kiosk-test/$(date -u +%Y%m%dT%H%M%SZ)
mkdir -p "$RUN"
# chromium puts its singleton socket under TMPDIR: the path must stay under 108 bytes.
export TMPDIR=$REPO/.tmp
DEBS=${DEBS:-$RUN/debs}
ROOT=$RUN/root
L=$REPO/apps/gale-web/kiosk
PASS=0 FAIL=0
ok() { PASS=$((PASS + 1)); echo "test_kiosk_local: ok    $*"; }
bad() { FAIL=$((FAIL + 1)); echo "test_kiosk_local: FAIL  $*"; }
check() { local what=$1; shift; if "$@"; then ok "$what"; else bad "$what"; fi; }
fails() { ! "$@"; }  # check "..." fails CMD: the check passes when CMD fails
say() { echo "test_kiosk_local: $*"; }
say "run $RUN"

# ---- the programs, unpacked -----------------------------------------------------------
PKGS=(cage libwlroots12t64 libseat1 libliftoff0 libdisplay-info1 libxcb-composite0 libxcb-ewmh2
      libxcb-icccm4 libxcb-res0 libxcb-render-util0 wtype wl-clipboard grim)
mkdir -p "$DEBS" "$ROOT"
for p in "${PKGS[@]}"; do
  ls "$DEBS/${p}_"*.deb >/dev/null 2>&1 || (cd "$DEBS" && apt-get download -q "$p" >>"$RUN/apt.log" 2>&1) \
    || { say "apt-get download $p failed ($RUN/apt.log)"; exit 1; }
done
for d in "$DEBS"/*.deb "$KIOSK_DEB"; do dpkg-deb -x "$d" "$ROOT"; done
export LD_LIBRARY_PATH=$ROOT/usr/lib/x86_64-linux-gnu
CAGE=$ROOT/usr/bin/cage BROWSER=$ROOT/usr/lib/chromium/chromium WTYPE=$ROOT/usr/bin/wtype

# ---- launcher ---------------------------------------------------------------------------
# The launcher always opens the wait page, which opens the core's page on 127.0.0.1:4101 once
# it answers: here the repo's own wait page.
dry() { env -i PATH=/usr/bin:/bin GALE_KIOSK_DRY_RUN=1 GALE_KIOSK_CAGE="$CAGE" GALE_KIOSK_BROWSER="$BROWSER" \
          GALE_KIOSK_STATE="$RUN/state" GALE_KIOSK_WAIT_PAGE="file://$L/wait.html" "$@" "$L/gale-kiosk-launch"; }
CMD=$(dry) || true
check "launcher: cage -s -d -- chromium" test "$(printf '%s\n' "$CMD" | head -5 | tr '\n' ' ')" = "$CAGE -s -d -- $BROWSER "
for f in --kiosk "--app=file://$L/wait.html" --no-first-run --noerrdialogs --disable-translate \
         --disable-features=Translate,MediaRouter --disable-pinch --overscroll-history-navigation=0 \
         "--user-data-dir=$RUN/state/profile" --ozone-platform=wayland; do
  check "launcher: flag $f" grep -qxF -- "$f" <<< "$CMD"
done
check "launcher: no remote-debugging flag" fails grep -q remote-debugging <<< "$CMD"
check "launcher: refuses the chromium wrapper script" fails \
  env GALE_KIOSK_DRY_RUN=1 GALE_KIOSK_CAGE="$CAGE" GALE_KIOSK_BROWSER="$ROOT/usr/bin/chromium" "$L/gale-kiosk-launch"
check "launcher: refuses a page off loopback" fails \
  env GALE_KIOSK_DRY_RUN=1 GALE_KIOSK_CAGE="$CAGE" GALE_KIOSK_BROWSER="$BROWSER" GALE_KIOSK_URL=http://example.invalid/ "$L/gale-kiosk-launch"

# ---- vt ----------------------------------------------------------------------------------
vt() { env GALE_KIOSK_NO_VT=1 GALE_KIOSK_WAIT_S=2 "$@"; }
check "vt: wait fails on a closed port" fails vt GALE_KIOSK_PORT=4101 "$L/gale-kiosk-vt" wait

# ---- the core and the page ----------------------------------------------------------------
mkdir -p "$RUN/db" "$RUN/xdg" "$RUN/state"
chmod 700 "$RUN/xdg"
PIDS=()
cleanup() { for p in "${PIDS[@]}"; do kill "$p" 2>/dev/null || true; done; }
trap cleanup EXIT
"$CORE_BIN" --loopback-pair STA-A,STA-B --loopback-bps 0 --db-dir "$RUN/db" --api-port 4190 \
  --web-port 4101 --web-root "$DIST" > "$RUN/core.log" 2>&1 &
PIDS+=($!)
for _ in $(seq 80); do (exec 3<>/dev/tcp/127.0.0.1/4101) 2>/dev/null && break; sleep 0.25; done
check "vt: wait passes on the core's open port" vt GALE_KIOSK_PORT=4101 "$L/gale-kiosk-vt" wait
check "vt: wait switches no VT unless asked" fails grep -q 'switch' <<< "$(vt GALE_KIOSK_PORT=4101 "$L/gale-kiosk-vt" wait)"
check "vt: wait switches to the VT asked for" grep -q 'would switch to tty1' <<< "$(vt GALE_KIOSK_PORT=4101 GALE_KIOSK_ACTIVATE=1 "$L/gale-kiosk-vt" wait)"

mapfile -t ARGV <<< "$CMD"
ARGV+=(--no-sandbox)   # TEST ONLY: an unpacked chrome-sandbox is not setuid root
(
  unset DISPLAY WAYLAND_DISPLAY
  export XDG_RUNTIME_DIR=$RUN/xdg WLR_BACKENDS=headless WLR_RENDERER=pixman WLR_HEADLESS_OUTPUTS=1 \
         WLR_LIBINPUT_NO_DEVICES=1 XDG_CONFIG_HOME=$RUN/state/config XDG_CACHE_HOME=$RUN/state/cache
  exec "${ARGV[@]}"
) > "$RUN/cage.log" 2>&1 &
PIDS+=($!)
export XDG_RUNTIME_DIR=$RUN/xdg WAYLAND_DISPLAY=wayland-0
conn() { ss -Htn state established '( sport = :4101 )' | grep -c . || true; }
# The page may close its first WebSocket and open another (the client reconnects every 2 s),
# so the check counts what the wait saw, not one later look.
SEEN=0
for _ in $(seq 360); do SEEN=$(conn); [ "$SEEN" -ge 1 ] && break; sleep 0.25; done   # 90 s: a slow start under the CPU cap
check "page: the kiosk opened a connection to the core's web port" test "$SEEN" -ge 1
# The page loads its first screen after the connection; the first key typed before then
# was lost in one run. Settle, then a harmless Shift.
sleep 5
"$WTYPE" -k Shift_L
"$ROOT/usr/bin/grim" "$RUN/1-start.png"

# ---- devtools ---------------------------------------------------------------------------
CPIDS=$(pgrep -f -- "--user-data-dir=$RUN/state/profile" || true)
check "devtools: chromium is running" test -n "$CPIDS"
LISTEN=$(ss -Hltnp | grep -E "pid=($(echo $CPIDS | tr ' ' '|'))," || true)
check "devtools: no chromium process listens on a TCP port" test -z "$LISTEN"
RD=$(for p in $CPIDS; do tr '\0' ' ' < "/proc/$p/cmdline" 2>/dev/null; echo; done | grep -c remote-debugging || true)
check "devtools: no chromium process carries a remote-debugging flag" test "$RD" = 0

# ---- clipboard --------------------------------------------------------------------------
line() {  # PORT JSON: one request on the core's line API, the reply on stdout
  python3 -I -c 'import json, socket, sys
s = socket.create_connection(("127.0.0.1", int(sys.argv[1])), timeout=5)
s.sendall((sys.argv[2] + "\n").encode()); print(s.makefile().readline().strip())' "$1" "$2"
}
SENT=$(line 4191 '{"cmd":"compose_send","template":"GENADMIN_SIMPLE","prec":"R","routing":"STA-A","to":"STA-A","subj":"KIOSK CLIP TEST","remarks":"ABCDE FGHIJ KLMNO PQRST"}')
check "clipboard: STA-B sent a message" grep -q '"ok": *true' <<< "$SENT"
for _ in $(seq 40); do line 4190 '{"cmd":"list","dir":"in","limit":"5"}' | grep -q 'STA-B-' && break; sleep 0.25; done
"$WTYPE" -k F3; "$WTYPE" -s 600 -k Down; "$WTYPE" -s 400 -k Return; "$WTYPE" -s 1200 y; "$WTYPE" -s 800 -k Shift_L
"$ROOT/usr/bin/grim" "$RUN/2-view-after-y.png"
CLIP=$(timeout 5 "$ROOT/usr/bin/wl-paste" -n 2>/dev/null || true)
printf '%s\n' "$CLIP" > "$RUN/clipboard.txt"
check "clipboard: the system clipboard holds the message (SUBJ line)" grep -qxF 'SUBJ/KIOSK CLIP TEST//' <<< "$CLIP"
check "clipboard: and its text line" grep -qxF 'GENTEXT/REMARKS/ABCDE FGHIJ KLMNO PQRST//' <<< "$CLIP"
"$WTYPE" -k Escape; "$WTYPE" -s 500 -k F2; "$WTYPE" -s 1200 -M ctrl v -m ctrl; "$WTYPE" -s 800 -k Shift_L
"$ROOT/usr/bin/grim" "$RUN/3-compose-after-ctrl-v.png"
"$WTYPE" -k Escape; "$WTYPE" -s 300 -k Escape

# ---- trusted ----------------------------------------------------------------------------
"$WTYPE" -s 500 -k F8; "$WTYPE" -s 600 -k F4; "$WTYPE" -s 1200 X; "$WTYPE" -s 1200 -k Shift_L
"$ROOT/usr/bin/grim" "$RUN/4-confirm.png"
"$WTYPE" y; "$WTYPE" -s 2000 -k Shift_L
"$ROOT/usr/bin/grim" "$RUN/5-after-y.png"
PEND=$(line 4190 '{"cmd":"pending"}')
check "trusted: a y typed through the virtual keyboard passed the protected confirm" grep -q '"pending_count": *0' <<< "$PEND"

say "screenshots and logs in $RUN"
if [ "$FAIL" = 0 ]; then say "PASS ($PASS checks)"; exit 0; fi
say "FAIL ($FAIL of $((PASS + FAIL)) checks)"; exit 1
