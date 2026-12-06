#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
#
# M4 in one command (docs/terminal-plan.md section 7): measure a terminal PC.
#
#   scripts/m4_measure.sh [--host HOST] [--secs 30] [--via saga] [--shape 6,5,5,5 | --plan FILE]
#                         [--no-build] [--out DIR] [--noise-off OFF.cs16 --noise-on ON.cs16 --noise-dial-hz HZ]
#   scripts/m4_measure.sh --report-only DIR/m4-report.json --noise-off OFF.cs16 --noise-on ON.cs16 --noise-dial-hz HZ
#   scripts/m4_measure.sh --pc [--out DIR] [--ppm-secs 600] [--max-ppm N] [--gps-status FILE] [--private DIR]
#                         [--own-sender]
#
# --pc: step 0, the PC with nothing keyed, on this host (a station): no build, no bundle, no chain run.
# tools/m4_measure.py pc says what it reads; it keys nothing and opens no sound card or serial port.
# --own-sender (the engineering take-over's e1 only): the sound card row sends the card's stream itself.
#
# Here (the build host, munin):
#   1. builds ale-scan and ale-engine (build/), and m110a_rx, m110a_tx, m110d_rx from this repo's
#      third_party/m110-modem (imported from pennington_m110a_demod), out of tree in
#      local/m4/modem-build; nothing is fetched;
#   2. fetches T5 (tools/fetch_testdata.py --sets T5, through --via HOST when given);
#   3. tools/m4_measure.py prepare: a bundle in local/m4/bundle with the programs, the scan plan
#      (21 channels in 4 windows at 8 MS/s by default, the live plan's shape; test frequencies),
#      an ALE I/Q segment, a 110A test signal and a T5 110D recording.
# Then on the machine measured (here, or HOST over ssh with the bundle copied to ~/m4-measure):
#   4. tools/m4_measure.py run: lscpu, the audio codec (/proc/asound), aplay -l, USB audio
#      devices; the whole chain at once for --secs seconds (ALE full search, 110A, 110D), CPU by
#      rusage; WWV is a marked hook, not run.
#   5. tools/m4_measure.py finish: the noise step (two raw CS16 captures, PC off and on, computed
#      by tools/iq_floor.py; without them NOT MEASURED and the procedure printed), the pass/fail
#      summary, and the report: DIR/m4-report.json and DIR/m4-report.txt.
# Exit 0 when every measured step passes (M4 PASS or INCOMPLETE), 1 on a FAIL, 2 on bad use.
#
# HOST needs ssh (BatchMode), python3 and glibc 2.39 or newer (the programs are built here on
# Ubuntu 24.04). Nothing transmits: the replay is files, and the modems only receive.
# The report never carries a frequency. Run it at low priority inside munin's cap, e.g.
#   systemd-run --user --scope -q -p MemoryMax=8G -- nice -n 10 scripts/m4_measure.sh
set -euo pipefail
REPO=$(cd "$(dirname "$0")/.." && pwd)
HOST= SECS=30 VIA= SHAPE= PLAN= BUILD=1 OUT= REPORT_ONLY=
NOISE=() PCARGS=() PC=
while [ $# -gt 0 ]; do
  case "$1" in
    --host) HOST=$2; shift ;;
    --secs) SECS=$2; shift ;;
    --via) VIA=$2; shift ;;
    --shape) SHAPE=$2; shift ;;
    --plan) PLAN=$2; shift ;;
    --no-build) BUILD= ;;
    --out) OUT=$2; shift ;;
    --report-only) REPORT_ONLY=$2; shift ;;
    --pc) PC=1 ;;
    --ppm-secs|--max-ppm|--gps-status|--private) PCARGS+=("$1" "$2"); shift ;;
    --own-sender) PCARGS+=("$1") ;;
    --noise-off|--noise-on|--noise-dial-hz|--noise-rate|--noise-center-hz|--noise-max-rise-db)
      NOISE+=("$1" "$2"); shift ;;
    -h|--help) sed -n '3,36p' "$0"; exit 0 ;;
    *) echo "m4_measure.sh: unknown argument $1" >&2; exit 2 ;;
  esac
  shift
done
case "${TMPDIR:-/tmp}" in
  /tmp*|/var/tmp*|/dev/shm*) export TMPDIR=$REPO/local/tmp ;;
esac
mkdir -p "$TMPDIR"
say() { echo "m4_measure: $*" >&2; }
PY=(python3 -I "$REPO/tools/m4_measure.py")

if [ -n "$PC" ]; then
  [ -n "$OUT" ] && PCARGS+=(--out "$OUT")
  exec "${PY[@]}" pc "${PCARGS[@]}"
fi

if [ -n "$REPORT_ONLY" ]; then
  exec "${PY[@]}" finish --report "$REPORT_ONLY" "${NOISE[@]}"
fi

M4=$REPO/local/m4
BUNDLE=$M4/bundle
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
# The modem is this repo's third_party/m110-modem, built as it stands; its id is the git tree hash.
PIN=$(git -C "$REPO" rev-parse --short=12 HEAD:third_party/m110-modem 2>/dev/null || echo unknown)
MSRC=$REPO/third_party/m110-modem MBUILD=$M4/modem-build

if [ -n "$BUILD" ]; then
  # 1. Programs.
  say "building ale-scan, ale-engine"
  cmake -S "$REPO" -B "$REPO/build" -DCMAKE_BUILD_TYPE=Release >/dev/null
  cmake --build "$REPO/build" --target ale-scan ale-engine -j"${GALE_JOBS:-4}" >/dev/null
  [ -f "$MSRC/CMakeLists.txt" ] || { say "no modem source at $MSRC"; exit 2; }
  if [ -f "$MBUILD/CMakeCache.txt" ] && ! grep -qx "CMAKE_HOME_DIRECTORY:INTERNAL=$MSRC" "$MBUILD/CMakeCache.txt"; then
    say "$MBUILD was configured from another tree"; exit 2
  fi
  say "building m110a_rx, m110a_tx, m110d_rx from third_party/m110-modem (tree $PIN)"
  cmake -S "$MSRC" -B "$MBUILD" -DCMAKE_BUILD_TYPE=Release >/dev/null
  cmake --build "$MBUILD" --target m110a_rx m110a_tx m110d_rx -j"${GALE_JOBS:-4}" >/dev/null

  # 2. T5.
  FETCH=(--sets T5)
  [ -n "$VIA" ] && FETCH+=(--via "$VIA")
  python3 -I "$REPO/tools/fetch_testdata.py" --dest "$REPO/local/testdata" "${FETCH[@]}" >&2

  # 3. Bundle.
  PREP=(--bundle "$BUNDLE" --build "$REPO/build" --modem-bin "$MBUILD/bin" --t5 "$REPO/local/testdata/T5"
        --modem-commit "$PIN" --repo-commit "$(git -C "$REPO" rev-parse --short HEAD)")
  [ -n "$SHAPE" ] && PREP+=(--shape "$SHAPE")
  [ -n "$PLAN" ] && PREP+=(--plan "$PLAN" --remake)
  "${PY[@]}" prepare "${PREP[@]}" >&2
fi
[ -f "$BUNDLE/bundle.json" ] || { say "no bundle in $BUNDLE: run without --no-build"; exit 2; }

# 4. Run, here or on HOST.
if [ -z "$HOST" ]; then
  OUT=${OUT:-$M4/reports/$(hostname)-$STAMP}
  "${PY[@]}" run --bundle "$BUNDLE" --out "$OUT" --secs "$SECS" --cache "$M4" >&2
else
  OUT=${OUT:-$M4/reports/$HOST-$STAMP}
  SSH=(ssh -o BatchMode=yes "$HOST")
  say "copying the bundle to $HOST:m4-measure/bundle"
  "${SSH[@]}" 'mkdir -p ~/m4-measure/bundle'
  rsync -a "$BUNDLE/" "$HOST:m4-measure/bundle/"
  "${SSH[@]}" "cd ~/m4-measure && python3 -I bundle/m4_measure.py run --bundle bundle --out reports/$STAMP --secs $SECS --cache ." >&2
  mkdir -p "$OUT"
  rsync -a "$HOST:m4-measure/reports/$STAMP/" "$OUT/"
fi

# 5. Noise step and summary (here: iq_floor needs numpy).
exec "${PY[@]}" finish --report "$OUT/m4-report.json" "${NOISE[@]}"
