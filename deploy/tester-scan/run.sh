#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Keeps ale-scan scanning HFN on this RTL-SDR and logging, for marscom (Tyr, Alex 2026-12-05).
# Started by cron @reboot and by tools/tester_scan.py; one copy only. Restarts the scanner 30 s after it stops.
# The log is text only (frames and the scanner's own lines); at 50 MB it moves to ale-scan.log.1.
# Under the same lock it serves the owner's page, view.py, on 127.0.0.1 only, restarted 10 s after it stops.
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

stamp() { date -u +%FT%TZ; }
trap 'trap - TERM INT; printf "%s run.sh: stopped\n" "$(stamp)" >> ale-scan.log; kill -TERM -- "-$$" 2>/dev/null; exit 0' TERM INT

# The page: one copy, 127.0.0.1 only (view.py refuses any other address). Its log holds its last run only.
(
    while true; do
        python3 -I view.py > view.log 2>&1
        sleep 10
    done
) &

# Children run in the background and are waited for, so a TERM is handled at once, not when ale-scan exits.
while true; do
    if [ -f ale-scan.log ] && [ "$(stat -c %s ale-scan.log)" -gt 52428800 ]; then
        mv -f ale-scan.log ale-scan.log.1
    fi
    printf '%s run.sh: ale-scan starting\n' "$(stamp)" >> ale-scan.log
    ./ale-scan --source rtlsdr --plan hfn-rtlsdr >> ale-scan.log 2>&1 &
    wait "$!"
    rc=$?
    printf '%s run.sh: ale-scan exited %s; restarting in 30 s\n' "$(stamp)" "$rc" >> ale-scan.log
    sleep 30 &
    wait "$!"
done
