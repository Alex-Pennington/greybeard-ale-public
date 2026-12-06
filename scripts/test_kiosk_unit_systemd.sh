#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
#
# The kiosk unit's stop, restart and fallback under real systemd: munin's user manager
# (systemctl --user), with stand-ins for cage, chromium and getty@tty1 (docs/gale-kiosk.md,
# Stop, restart and the fallback). Nothing runs as root and no VT is touched.
#
#   scripts/test_kiosk_unit_systemd.sh
#
# Run it under munin's load rule:
#   systemd-run --user --scope -q -p CPUQuota=100% nice -n 19 ionice -c3 scripts/test_kiosk_unit_systemd.sh
#
# The units, all user units named galekt-<run>-*, gone at the end:
#   kiosk-*    transient (systemd-run --user), each shaped as install_gale_kiosk.sh writes
#              gale-kiosk.service: Restart=always, a start limit, Conflicts= the getty stand-in,
#              OnFailure= a fallback. ExecStart is the real gale-kiosk-launch with a stand-in cage
#              (its app a copy of sleep named chromium), or, for the old layout, the stand-in
#              cage itself as the main process (the launcher used to exec cage).
#   getty      the getty@tty1 stand-in (sleep), linked into the user manager with
#              systemctl --user link --runtime from this run's directory
#   fb@        the fallback as installed: gale-kiosk-vt fallback, no start limit of its own,
#              its unit, getty and record named through GALE_KIOSK_UNIT, GALE_KIOSK_GETTY
#              and GALE_KIOSK_STOP_FILE, its systemctl --user. Kiosks with it have the
#              installed ExecStopPost too (gale-kiosk-vt stopped)
#   fbold@     the fallback before this change: start the getty, unconditionally
# The stand-in cage dies on SIGTERM by SIGKILL to itself, not SIGABRT: a real abort would be
# filed by munin's apport as a crash report. systemd's verdict is the same: a death by a
# signal outside its clean set (signal, as core-dump) fails the unit, and OnFailure= runs.
#
# The cases:
#   old        the old layout reproduces Gangleri's race: restart, the stop fails, the
#              unconditional fallback starts the getty, its Conflicts= cancels the start: the
#              kiosk is down and the getty up
#   restart    the new unit: restart brings the kiosk back with a new main process; the stop
#              is clean (the launcher exits 0), and the getty stays down
#   fbonly     the old layout's dying cage with the new fallback: restart, then stop. Each
#              stop fails and OnFailure= runs; the fallback leaves the getty alone, the
#              restart brings the kiosk back, the stop leaves it stopped. So the unit does
#              not depend on the launcher's clean stop
#   crash      chromium killed: the unit restarts the kiosk, the getty stays down
#   stop       systemctl stop: the kiosk stops, result success, no getty
#   limit      a kiosk that cannot start (no cage): restarts until the start limit, then the
#              fallback starts the getty; a manual start the limit refuses leaves it up.
#              tty1 is never blank
#   refused    for contrast, the same kiosk with the getty taken by Conflicts= rather than its
#              last ExecStartPre: after the give-up, a manual start that the limit refuses
#              stops the getty, and tty1 is left blank. (The old unconditional fallback never
#              reaches the limit at all: each getty start cancels the kiosk through Conflicts=)
#   waitpage   the core down, then up, with a real browser: chromium headless (Playwright's
#              build on munin, GALE_KIOSK_TEST_CHROME) behind a stand-in cage, the real
#              launcher, the real wait page, and the real gale-kiosk-vt state as a linked unit
#              that the kiosk wants. The kiosk opens the wait page, shows the reason from
#              core.json and follows its change, stays up with the getty down however long the
#              core is away, and opens the core's page when a stand-in core (an HTTP server,
#              a transient unit) starts, with no relaunch. Then the core goes again and the
#              kiosk stays. chromium's console (--enable-logging) shows the page's lines and
#              any CSP violation; the kiosk's output goes to a file in the run's directory, as
#              the journal was measured to drop chromium's console lines after the first. Skipped without a chromium, or without a TMPDIR short
#              enough for chromium's socket ($CLAUDE_JOB_DIR/tmp), or with 127.0.0.1:4101 taken
#              (the page's one port). Then the core up before the kiosk starts: the page opens
#              it within seconds
#   nopage     a kiosk whose wait page is missing fails its ExecStartPre, ends in the start
#              limit, and the fallback gives the getty
# Each run has its own directory, .tmp/kiosk-unit-test/<UTC>/, left in place.
set -euo pipefail

REPO=$(cd "$(dirname "$0")/.." && pwd)
case ${1:-} in -h|--help) sed -n '3,/^set -euo/p' "$0" | sed '$d'; exit 0 ;; '') ;; *) echo "unknown option $1" >&2; exit 2 ;; esac
systemctl --user show-environment > /dev/null 2>&1 || { echo "no user manager (systemctl --user)" >&2; exit 2; }
RUN=$REPO/.tmp/kiosk-unit-test/$(date -u +%Y%m%dT%H%M%SZ)
mkdir -p "$RUN/units" "$RUN/bin" "$RUN/state"
ID=galekt-$(date +%s)-$$
L=$REPO/apps/gale-web/kiosk/gale-kiosk-launch
VTH=$REPO/apps/gale-web/kiosk/gale-kiosk-vt
PASS=0 FAIL=0
ok() { PASS=$((PASS + 1)); echo "test_kiosk_unit_systemd: ok    $*"; }
bad() { FAIL=$((FAIL + 1)); echo "test_kiosk_unit_systemd: FAIL  $*"; }
check() { local what=$1; shift; if "$@"; then ok "$what"; else bad "$what"; fi; }
say() { echo "test_kiosk_unit_systemd: $*"; }
SC() { systemctl --user "$@"; }
say "run $RUN, units $ID-*"

# ---- stand-ins ------------------------------------------------------------------------------
cp /usr/bin/sleep "$RUN/bin/chromium"
cat > "$RUN/bin/cage" <<'SHEOF'
#!/bin/bash
# cage's stand-in: runs its app (chromium, a copy of sleep) and ends when it does, with its
# status. On SIGTERM it dies by a signal, as cage aborted on Gangleri.
"$FAKE_CAGE_DIR/chromium" 3600 & app=$!
trap 'kill -KILL $$' TERM
echo "$app" > "$FAKE_CAGE_DIR/chromium.pid"
while :; do wait "$app"; rc=$?; [ -d "/proc/$app" ] || break; done
exit "$rc"
SHEOF
chmod 755 "$RUN/bin/cage"
printf '#!/bin/sh\nexec systemctl --user "$@"\n' > "$RUN/bin/sc-user"
chmod 755 "$RUN/bin/sc-user"

cat > "$RUN/units/$ID-getty.service" <<EOF
[Unit]
Description=getty@tty1 stand-in ($ID)
[Service]
ExecStart=/usr/bin/sleep infinity
EOF
cat > "$RUN/units/$ID-fb@.service" <<EOF
[Unit]
Description=gale-kiosk-fallback stand-in for %i ($ID)
StartLimitIntervalSec=0
[Service]
Type=oneshot
Environment=GALE_KIOSK_UNIT=$ID-%i.service GALE_KIOSK_GETTY=$ID-getty.service GALE_KIOSK_SYSTEMCTL=$RUN/bin/sc-user GALE_KIOSK_STOP_FILE=$RUN/stop-%i
ExecStart=$VTH fallback 1
StandardOutput=append:$RUN/fb-%i.log
StandardError=append:$RUN/fb-%i.log
EOF
cat > "$RUN/units/$ID-fbold@.service" <<EOF
[Unit]
Description=the old gale-kiosk-fallback for %i ($ID)
[Service]
Type=oneshot
ExecStart=/usr/bin/systemctl --user --no-block start $ID-getty.service
ExecStartPost=/bin/sh -c 'echo ran >> $RUN/fb-%i.log'
EOF
LINKED=()
cleanup() {
  set +e
  for u in $(SC list-units --all --plain --no-legend "$ID-*" 2>/dev/null | awk '{print $1}'); do SC stop "$u" 2>/dev/null; done
  SC reset-failed "$ID-*" 2>/dev/null
  for u in "${LINKED[@]}"; do SC disable --runtime -q "$u" 2>/dev/null; done
  SC daemon-reload 2>/dev/null
}
trap cleanup EXIT
for u in "$ID-getty.service" "$ID-fb@.service" "$ID-fbold@.service"; do
  SC link --runtime -q "$RUN/units/$u"; LINKED+=("$u")
done

# kiosk NAME LAYOUT FALLBACK [extra -p...]: a transient kiosk unit $ID-NAME.service, shaped as
# gale-kiosk.service. LAYOUT: new (the launcher, KillMode=mixed) or old (cage as the main
# process, KillMode control-group). FALLBACK: fb or fbold.
kiosk() {
  local name=$1 layout=$2 fb=$3; shift 3
  local -a p=(-p Restart=always -p RestartSec=1 -p StartLimitIntervalSec=120 -p StartLimitBurst=5
              -p "OnFailure=$ID-$fb@$name.service" -p "After=$ID-getty.service"
              -p TimeoutStopSec=20
              -p "Environment=FAKE_CAGE_DIR=$RUN/bin GALE_KIOSK_CAGE=$RUN/bin/cage GALE_KIOSK_BROWSER=$RUN/bin/chromium GALE_KIOSK_STATE=$RUN/state GALE_KIOSK_STOP_S=2")
  if [ "$fb" = fb ] && [ -n "${CONFLICTS:-}" ]; then
    # The installed fallback with the getty taken by Conflicts= instead (the refused case).
    p+=("$@" -p "Conflicts=$ID-getty.service" -p "ExecStopPost=-$VTH stopped"
        -p "Environment=GALE_KIOSK_UNIT=$ID-$name.service GALE_KIOSK_SYSTEMCTL=$RUN/bin/sc-user GALE_KIOSK_STOP_FILE=$RUN/stop-$name")
  elif [ "$fb" = fb ]; then
    # As installed (the user-manager form, no +): the caller's ExecStartPre checks, then the
    # getty stopped by the last ExecStartPre; the ExecStopPost record.
    p+=("$@" -p "ExecStartPre=$RUN/bin/sc-user stop $ID-getty.service" -p "ExecStopPost=-$VTH stopped"
        -p "Environment=GALE_KIOSK_UNIT=$ID-$name.service GALE_KIOSK_SYSTEMCTL=$RUN/bin/sc-user GALE_KIOSK_STOP_FILE=$RUN/stop-$name")
  else
    p+=("$@" -p "Conflicts=$ID-getty.service")   # the unit before this change
  fi
  set --
  if [ "$layout" = new ]; then
    SC start "$ID-getty.service"
    systemd-run --user -q --no-block --unit "$ID-$name" "${p[@]}" -p KillMode=mixed "$@" "$L"
  else
    SC start "$ID-getty.service"
    systemd-run --user -q --no-block --unit "$ID-$name" "${p[@]}" "$@" "$RUN/bin/cage"
  fi
}
prop() { SC show -p "$2" --value "$ID-$1.service"; }
active() { [ "$(SC is-active "$ID-$1.service" 2>/dev/null)" = active ]; }
getty_up() { [ "$(SC is-active "$ID-getty.service" 2>/dev/null)" = active ]; }
getty_down() { ! getty_up; }
# until SECONDS CMD...: true once CMD is, within SECONDS
until_() { local n=$(( $1 * 5 )); shift; for _ in $(seq "$n"); do "$@" && return 0; sleep 0.2; done; "$@"; }
# settled NAME PID: the kiosk is active with a main process other than PID, and chromium runs
settled() { active "$1" && [ "$(prop "$1" MainPID)" != "$2" ] && [ "$(prop "$1" MainPID)" != 0 ] && pgrep -f "$RUN/bin/chromium" > /dev/null; }
quiet() { sleep "$1"; }   # give a wrong outcome (a late fallback, a Conflicts= stop) time to show
up_down() { getty_up && ! active "$1"; }                  # NAME: the getty up, the kiosk not
kiosk_only() { active "$1" && getty_down && [ ! -e "$RUN/fb-$1.log" ]; }  # NAME: no fallback ran
back_getty_down() { settled "$1" "$2" && getty_down; }   # NAME PID
no_kiosk_procs() { ! pgrep -f "^($RUN/bin/chromium|/bin/bash $RUN/bin/cage)( |\$)" > /dev/null; }

# ---- old: the race, reproduced ---------------------------------------------------------------
kiosk old old fbold
until_ 10 settled old 0 || true
check "old: the kiosk runs and its Conflicts= stopped the getty" getty_down
P0=$(prop old MainPID)
SC restart "$ID-old.service" || true
quiet 6
check "old: reproduced: the restart's stop failed and the old fallback ran" test -s "$RUN/fb-old.log"
check "old: reproduced: the getty is up and the kiosk is not ($(prop old ActiveState))" up_down old
SC stop "$ID-old.service" "$ID-getty.service" 2>/dev/null || true; SC reset-failed "$ID-old.service" 2>/dev/null || true

# ---- restart: the new unit ---------------------------------------------------------------------
kiosk restart new fb
until_ 10 settled restart 0 || true
P0=$(prop restart MainPID)
check "restart: the kiosk runs (main $P0), and its last ExecStartPre stopped the getty" getty_down
SC restart "$ID-restart.service" || true
until_ 15 settled restart "$P0" || true
quiet 5
check "restart: back with a new main process ($(prop restart MainPID), was $P0)" settled restart "$P0"
check "restart: the getty is still down" getty_down
check "restart: the stop was clean: OnFailure= never ran" test ! -e "$RUN/fb-restart.log"
check "restart: the launcher said so" bash -c 'journalctl --user -u "$1" --no-pager -o cat 2>/dev/null | grep -q "gale-kiosk: stopped (cage.s status"' _ "$ID-restart.service"
# The unit's own start limit, as installed: 5 starts in 120 s. Two more restarts (4 starts in
# all) stay inside it; the crash below is the 5th.
P1=$(prop restart MainPID)
for i in 1 2; do SC restart "$ID-restart.service" || true; done
until_ 15 settled restart "$P1" || true
quiet 4
check "restart: two more restarts in a row: the kiosk is up, the getty down, no fallback" kiosk_only restart

# ---- crash: chromium dies, the unit restarts the kiosk ----------------------------------------------
P0=$(prop restart MainPID)
kill -KILL "$(cat "$RUN/bin/chromium.pid")" || true
until_ 15 settled restart "$P0" || true
quiet 4
check "crash: the kiosk is back (main $(prop restart MainPID), was $P0; NRestarts $(prop restart NRestarts))" settled restart "$P0"
check "crash: the getty stays down" getty_down
check "crash: the fallback, if OnFailure= ran it, left the getty alone" \
  bash -c '[ ! -e "$1" ] || ! grep -q "gave up" "$1"' _ "$RUN/fb-restart.log"

# ---- stop: a requested stop is not a failure ----------------------------------------------------------
NFB=$(grep -c . "$RUN/fb-restart.log" 2>/dev/null || echo 0)
SC stop "$ID-restart.service"
quiet 3
check "stop: the kiosk is stopped (result $(prop restart Result), state $(prop restart ActiveState))" \
  bash -c '[ "$1" = success ] && [ "$2" = inactive ]' _ "$(prop restart Result)" "$(prop restart ActiveState)"
check "stop: no new fallback run (OnFailure= ran only for the crash)" test "$(grep -c . "$RUN/fb-restart.log" 2>/dev/null || echo 0)" = "$NFB"
check "stop: no getty (an asked-for stop)" getty_down
check "stop: no chromium or cage left" no_kiosk_procs
SC stop "$ID-getty.service" 2>/dev/null || true

# ---- fbonly: a cage that dies on SIGTERM as the main process, with the new fallback ----------------------
kiosk fbonly old fb
until_ 10 settled fbonly 0 || true
P0=$(prop fbonly MainPID)
SC restart "$ID-fbonly.service" || true
until_ 15 settled fbonly "$P0" || true
quiet 5
check "fbonly: the stop failed and OnFailure= ran the fallback" test -s "$RUN/fb-fbonly.log"
check "fbonly: the fallback left the getty alone ($(tr '\n' ' ' < "$RUN/fb-fbonly.log" 2>/dev/null))" \
  bash -c 'grep -q "not given up" "$1" && ! grep -q "gave up" "$1"' _ "$RUN/fb-fbonly.log"
check "fbonly: the kiosk is back (main $(prop fbonly MainPID), was $P0), the getty down" back_getty_down fbonly "$P0"
N=$(grep -c . "$RUN/fb-fbonly.log" || true)
SC stop "$ID-fbonly.service" || true
until_ 10 bash -c '[ "$(grep -c . "$1")" -gt "$2" ]' _ "$RUN/fb-fbonly.log" "$N" || true
quiet 3
check "fbonly stop: cage died on SIGTERM, so the stop failed ($(prop fbonly ActiveState), $(prop fbonly Result))" \
  bash -c '[ "$1" = failed ]' _ "$(prop fbonly ActiveState)"
check "fbonly stop: the stop was recorded as asked for ($(cat "$RUN/stop-fbonly" 2>/dev/null))" grep -q '^asked' "$RUN/stop-fbonly"
check "fbonly stop: the fallback ran and left the getty alone: $(tail -n 1 "$RUN/fb-fbonly.log")" \
  bash -c '[ "$(grep -c . "$1")" -gt "$2" ] && tail -n 1 "$1" | grep -q "after a stop that was asked for"' _ "$RUN/fb-fbonly.log" "$N"
check "fbonly stop: the getty is down" getty_down
SC stop "$ID-getty.service" 2>/dev/null || true; SC reset-failed "$ID-fbonly.service" 2>/dev/null || true

# ---- limit: a kiosk that cannot start ends with the getty ------------------------------------------------
kiosk limit new fb -p "ExecStartPre=/usr/bin/test -x $RUN/bin/no-such-cage"
until_ 40 bash -c '[ "$(systemctl --user show -p ActiveState --value "$1")" = failed ]' _ "$ID-limit.service" || true
until_ 10 getty_up || true
check "limit: systemd gave up (state $(prop limit ActiveState), result $(prop limit Result): the last failure's, not start-limit-hit, on systemd 255)" \
  bash -c '[ "$1" = failed ] && journalctl --user -u "$2" --no-pager -o cat | grep -q "Start request repeated too quickly"' _ "$(prop limit ActiveState)" "$ID-limit.service"
check "limit: the fallback started the getty: tty1 has its login prompt" getty_up
check "limit: the fallback said why" grep -q "gave up (exit-code, last stop unasked): starting $ID-getty.service" "$RUN/fb-limit.log"
check "limit: OnFailure= ran on every failure, and the fallback left the getty alone until the last" \
  bash -c '[ "$(grep -c "not given up" "$1")" -ge 3 ] && [ "$(grep -c "gave up (" "$1")" = 1 ] && tail -n 1 "$1" | grep -q "gave up ("' _ "$RUN/fb-limit.log"
# A manual start, refused by the limit: the getty stays. Under Conflicts= the refused start's
# transaction stopped it, and nothing brought it back.
N=$(journalctl --user -u "$ID-limit.service" --no-pager -o cat | grep -c "Start request repeated too quickly" || true)
SC start "$ID-limit.service" 2>/dev/null || true
quiet 3
check "limit: a manual start after it is refused by the limit (no OnFailure= on systemd 255)" \
  bash -c '[ "$(journalctl --user -u "$1" --no-pager -o cat | grep -c "Start request repeated too quickly")" -gt "$2" ]' _ "$ID-limit.service" "$N"
check "limit: the getty is still up after the refused start: tty1 is not blank" getty_up

# ---- refused: the getty taken by Conflicts=, for contrast ---------------------------------------------------
SC stop "$ID-getty.service" 2>/dev/null || true
CONFLICTS=1 kiosk refused new fb -p "ExecStartPre=/usr/bin/test -x $RUN/bin/no-such-cage"
until_ 40 bash -c '[ "$(systemctl --user show -p ActiveState --value "$1")" = failed ]' _ "$ID-refused.service" || true
until_ 10 getty_up || true
check "refused (Conflicts=): after the give-up the fallback brought the getty" getty_up
SC start "$ID-refused.service" 2>/dev/null || true
quiet 3
check "refused (Conflicts=): reproduced: a manual start the limit refuses stopped the getty, tty1 blank" getty_down
SC stop "$ID-getty.service" 2>/dev/null || true

# ---- waitpage: the core down, then up, with a real browser ------------------------------------------------
CHROME=${GALE_KIOSK_TEST_CHROME:-$(ls -d "$HOME"/.cache/ms-playwright/chromium-*/chrome-linux64/chrome 2>/dev/null | tail -n 1)}
CTMP=${CLAUDE_JOB_DIR:+$CLAUDE_JOB_DIR/tmp}
if [ -z "$CHROME" ] || [ ! -x "$CHROME" ]; then
  say "skip  waitpage: no chromium (GALE_KIOSK_TEST_CHROME)"
elif (exec 3<>/dev/tcp/127.0.0.1/4101) 2>/dev/null; then
  say "skip  waitpage: 127.0.0.1:4101, the wait page's one port, is taken"
elif [ -z "$CTMP" ] || [ $(( ${#CTMP} + 45 )) -gt 107 ]; then
  say "skip  waitpage: no TMPDIR short enough for chromium's socket (CLAUDE_JOB_DIR)"
else
  SC stop "$ID-getty.service" 2>/dev/null || true
  mkdir -p "$CTMP" "$RUN/run" "$RUN/web" "$RUN/wstate"
  CPORT=4101   # the wait page's one port
  echo '<!doctype html><title>gale-web stand-in</title><p>the core screen' > "$RUN/web/index.html"
  printf '{"t": 1, "core": "store not mounted", "why": "STORE NOT MOUNTED: /srv/greybeard-store is not a mount point K9SECRET"}\n' > "$RUN/core.json"
  # The browser's cage: runs the launcher's chromium, headless, on the page the launcher chose.
  cat > "$RUN/bin/cage-browser" <<'SHEOF'
#!/bin/bash
app= prof=
for a in "$@"; do case $a in --app=*) app=${a#--app=} ;; --user-data-dir=*) prof=${a#--user-data-dir=} ;; esac; done
b=; while [ $# -gt 0 ]; do [ "$1" = -- ] && { b=$2; break; }; shift; done
"$b" --headless=new --no-sandbox --disable-gpu --no-first-run "--user-data-dir=$prof" \
  --enable-logging=stderr --v=0 "$app" & app_pid=$!
wait "$app_pid"
SHEOF
  chmod 755 "$RUN/bin/cage-browser"
  cat > "$RUN/units/$ID-state.service" <<EOF
[Unit]
Description=gale-kiosk-state stand-in ($ID)
PartOf=$ID-waitpage.service
[Service]
Environment=GALE_KIOSK_CORE_JSON=$RUN/core.json GALE_KIOSK_STATE_JS=$RUN/run/state.js
ExecStart=$VTH state
Restart=always
RestartSec=1
EOF
  SC link --runtime -q "$RUN/units/$ID-state.service"; LINKED+=("$ID-state.service")
  SC start "$ID-getty.service"
  systemd-run --user -q --no-block --unit "$ID-waitpage" -p Restart=always -p RestartSec=1 \
    -p StartLimitIntervalSec=120 -p StartLimitBurst=5 -p "OnFailure=$ID-fb@waitpage.service" \
    -p "StandardOutput=append:$RUN/waitpage.log" -p "StandardError=append:$RUN/waitpage.log" \
    -p "Wants=$ID-state.service" -p "After=$ID-state.service $ID-getty.service" -p KillMode=mixed -p TimeoutStopSec=20 \
    -p "ExecStartPre=/usr/bin/test -f $REPO/apps/gale-web/kiosk/wait.html" -p "ExecStartPre=/usr/bin/test -f $REPO/apps/gale-web/kiosk/wait.js" \
    -p "ExecStartPre=$RUN/bin/sc-user stop $ID-getty.service" -p "ExecStopPost=-$VTH stopped" \
    -p "Environment=GALE_KIOSK_UNIT=$ID-waitpage.service GALE_KIOSK_SYSTEMCTL=$RUN/bin/sc-user GALE_KIOSK_STOP_FILE=$RUN/stop-waitpage" \
    -p "Environment=TMPDIR=$CTMP GALE_KIOSK_URL=http://127.0.0.1:$CPORT/ GALE_KIOSK_CAGE=$RUN/bin/cage-browser GALE_KIOSK_BROWSER=$CHROME GALE_KIOSK_STATE=$RUN/wstate GALE_KIOSK_STOP_S=2" \
    -p "Environment=GALE_KIOSK_WAIT_PAGE=file://$REPO/apps/gale-web/kiosk/wait.html#state=file://$RUN/run/state.js" \
    "$L"
  KJ() { cat "$RUN/waitpage.log" 2>/dev/null; }
  kj_has() { KJ | grep -qF -- "$1"; }
  until_ 40 kj_has "gale-kiosk wait: The data store is not mounted." || true
  check "waitpage: the core down: the launcher opened the wait page" kj_has "gale-kiosk: the wait page (file://$REPO/apps/gale-web/kiosk/wait.html"
  check "waitpage: the page shows the reason from core.json" kj_has "gale-kiosk wait: The data store is not mounted."
  check "waitpage: the getty is down: tty1 shows the wait page" getty_down
  W0=$(prop waitpage MainPID)
  printf '{"t": 2, "core": "store full", "why": "STORE FULL: /srv/greybeard-store has 3 MiB free K9SECRET"}\n' > "$RUN/core.json"
  until_ 15 kj_has "gale-kiosk wait: The data store is full." || true
  check "waitpage: the reason follows core.json (store full), without a reload of the kiosk" \
    bash -c 'grep -qF "gale-kiosk wait: The data store is full." "$3" && [ "$(systemctl --user show -p MainPID --value "$1")" = "$2" ]' _ "$ID-waitpage.service" "$W0" "$RUN/waitpage.log"
  quiet 12
  check "waitpage: 25 s and more with the core down: the kiosk still runs (main $(prop waitpage MainPID), NRestarts $(prop waitpage NRestarts)), the getty down" \
    bash -c '[ "$(systemctl --user show -p MainPID --value "$1")" = "$2" ] && [ "$(systemctl --user show -p NRestarts --value "$1")" = 0 ] && ! systemctl --user is-active -q "$3"' _ "$ID-waitpage.service" "$W0" "$ID-getty.service"
  check "waitpage: no fallback ran" test ! -e "$RUN/fb-waitpage.log"
  check "waitpage: nothing of core.json's why reached the page (no path, no call)" bash -c '! grep -qE "K9SECRET|/srv/greybeard-store" "$1" "$2"' _ "$RUN/waitpage.log" "$RUN/run/state.js"
  check "waitpage: no CSP violation" bash -c '! grep -qi "content security policy" "$1"' _ "$RUN/waitpage.log"
  # The core comes up.
  # A transient unit: made again for each start (a stopped one is gone).
  core_up() { SC reset-failed "$ID-core.service" 2>/dev/null || true
    systemd-run --user -q --unit "$ID-core" -p "WorkingDirectory=$RUN/web" python3 -I -m http.server "$CPORT" --bind 127.0.0.1; }
  core_up
  CJ() { journalctl --user -u "$ID-core.service" --no-pager -o cat 2>/dev/null; }
  # The page's poll is one GET /; opening the core's screen is a second, with its favicon.
  nav() { [ "$(CJ | grep -c '"GET / ')" -ge 2 ] && CJ | grep -q '"GET /favicon.ico'; }
  until_ 20 nav || true
  check "waitpage: the core up: the page opened the core's screen ($(CJ | grep -c '"GET ' || true) requests)" nav
  check "waitpage: the page said so" kj_has "gale-kiosk wait: the core answers; opening http://127.0.0.1:$CPORT/"
  check "waitpage: the same chromium, no relaunch (main $(prop waitpage MainPID))" test "$(prop waitpage MainPID)" = "$W0"
  check "waitpage: the getty still down" getty_down
  # The core goes again, mid-session.
  SC stop "$ID-core.service" 2>/dev/null || true
  quiet 6
  check "waitpage: the core gone mid-session: the kiosk still runs, the same chromium, the getty down" \
    bash -c '[ "$(systemctl --user show -p MainPID --value "$1")" = "$2" ] && ! systemctl --user is-active -q "$3"' _ "$ID-waitpage.service" "$W0" "$ID-getty.service"
  # The core up before the kiosk starts: the page opens it at once (no probe, no race).
  core_up
  until_ 10 bash -c '(exec 3<>/dev/tcp/127.0.0.1/4101) 2>/dev/null' || true
  N0=$(CJ | grep -c '"GET /favicon.ico' || true)
  SC restart "$ID-waitpage.service"
  up_again() { [ "$(CJ | grep -c '"GET /favicon.ico' || true)" -gt "$N0" ]; }
  t0=$SECONDS; until_ 20 up_again || true
  check "waitpage: the core up at the start: the wait page opened it ($((SECONDS - t0)) s after the restart)" up_again
  check "waitpage: the getty still down" getty_down
  SC stop "$ID-core.service" 2>/dev/null || true
  check "waitpage: the state unit stops with the kiosk (PartOf=)" \
    bash -c 'systemctl --user stop "$1"; sleep 1; ! systemctl --user is-active -q "$2"' _ "$ID-waitpage.service" "$ID-state.service"
  # By the profile, not the cgroup: chromium moves itself into a scope of its own.
  check "waitpage: no chromium left on the kiosk's profile" \
    bash -c 'for d in /proc/[0-9]*; do tr "\0" "\n" < "$d/cmdline" 2>/dev/null | grep -qxF -- "--user-data-dir=$1" && exit 1; done; exit 0' _ "$RUN/wstate/profile"
fi

# ---- nopage: the wait page missing -----------------------------------------------------------------------
SC stop "$ID-getty.service" 2>/dev/null || true
kiosk nopage new fb -p "ExecStartPre=/usr/bin/test -f $RUN/no-such-kiosk/wait.html"
until_ 40 bash -c '[ "$(systemctl --user show -p ActiveState --value "$1")" = failed ]' _ "$ID-nopage.service" || true
until_ 10 getty_up || true
check "nopage: a missing wait page fails the start until systemd gives up (state $(prop nopage ActiveState))" \
  test "$(prop nopage ActiveState)" = failed
check "nopage: the fallback started the getty: tty1 has its login prompt" getty_up
SC stop "$ID-getty.service" 2>/dev/null || true

say "units and logs in $RUN"
if [ "$FAIL" = 0 ]; then say "PASS ($PASS checks)"; exit 0; fi
say "FAIL ($FAIL of $((PASS + FAIL)) checks)"; exit 1
