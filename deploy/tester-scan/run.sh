#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Keeps ale-scan scanning HFN on this RTL-SDR and logging, for marscom (Tyr, Alex 2026-12-05).
# Started by cron @reboot and by tools/tester_scan.py; one copy only. Restarts the scanner 30 s after it stops.
# The log writer keeps the active log and one previous log, rotating while the scanner is running.
# Under the same lock it serves the owner's page, view.py, to his home LAN on port 8731, restarted 10 s after it stops.
#
# It runs as its own process group, and every process it starts holds run.lock open. A TERM or INT ends the
# whole group (scanner, page and their sleeps) and logs "run.sh: stopped"; tools/tester_scan.py stop sends TERM
# to every process that holds run.lock. Deployed by tools/tester_scan.py from deploy/tester-scan/run.sh.

# Its own process group: a stop ends everything it started, and nothing else.
if [ "$(ps -o pgid= -p "$$" | tr -d ' ')" != "$$" ]; then
    exec setsid "$0" "$@"
fi

cd "$HOME/ale-scan" || exit 1
exec 9>run.lock
flock -n 9 || exit 0
test -r rotate_log.py || exit 1

stamp() { date -u +%FT%TZ; }

# The page: one copy, on 0.0.0.0:8731 for loopback and the private LAN only (view.py refuses other clients).
# Its log holds its last run only.
(
    while true; do
        python3 -I view.py > view.log 2>&1
        sleep 10
    done
) &

# Keep the log writer alive through TERM so it can drain the final stop line.
exec 8> >(trap '' TERM INT; exec python3 -I rotate_log.py)
trap 'trap - TERM INT; printf "%s run.sh: stopped\n" "$(stamp)" >&8; kill -TERM -- "-$$" 2>/dev/null; exit 0' TERM INT

# Children run in the background and are waited for, so a TERM is handled at once, not when ale-scan exits.
while true; do
    printf '%s run.sh: ale-scan starting\n' "$(stamp)" >&8
    ./ale-scan --source rtlsdr --plan hfn-rtlsdr >&8 2>&1 &
    wait "$!"
    rc=$?
    printf '%s run.sh: ale-scan exited %s; restarting in 30 s\n' "$(stamp)" "$rc" >&8
    sleep 30 &
    wait "$!"
done
