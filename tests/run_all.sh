#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
#
# One command that builds and scores every test set, and compares with tests/baseline.json.
#
#   tests/run_all.sh [--record] [--only NAME,...] [--offline] [--jobs N] [--via HOST] [--modem-clone]
#   nice -n 10 tests/run_all.sh          (as run on saga)
#   nice -n 10 tests/run_all.sh --via saga --modem-clone     (as run on munin)
#
# --jobs N runs N measures at once (default: half the machine's cores, at least 2).
#
# Steps:
#   1. builds this repo (build/) and the test programs that have no CMake target;
#   2. builds m110a_rx, m110a_tx, m110d_rx and harris_score from this repo's third_party/m110-modem
#      (imported from pennington_m110a_demod; third_party/m110-modem/IMPORTED.md), out of tree in
#      local/modem-build; no modem repo is read and nothing is fetched;
#   3. fetches the test sets kept outside the repo into local/testdata (tools/fetch_testdata.py);
#   4. runs tests/run_all.py: one row per measure, compared with the baseline. Exit 1 when
#      any row is worse or could not be measured; 0 otherwise.
#
# --record writes tests/baseline.json from this run instead. --only limits the run to the
# measures named (substring match, e.g. --only T1,T5). --offline skips the uror fetch.
# --via HOST pulls the test sets through HOST over ssh (tools/fetch_testdata.py --via), for a
# machine that holds neither excluded_from_git/ nor uror's credentials. --modem-clone is
# accepted and does nothing: the modem is in this repo.
# Rows that need the private MELPe coder show SKIP on a host without it (tests/run_all.py).
#
# Environment:
#   GALE_MODEM_SRC    build this modem tree as it stands, instead of third_party/m110-modem
#   GALE_MODEM_BUILD  modem build directory (default local/modem-build)
#   GALE_LIB          where the private tools are (default ~/.local/lib/greybeard-ale)
# Private tools used where installed (never in a repo): the MELPe reference coder
# (melpe-build/melpe) and m110a_tx_file under GALE_LIB, for T7 and the chain test.
set -euo pipefail
REPO=$(cd "$(dirname "$0")/.." && pwd)
CORES=$(nproc 2>/dev/null || echo 4)
JOBS=$(( CORES / 2 < 2 ? 2 : CORES / 2 ))
ARGS=()
FETCH=()
while [ $# -gt 0 ]; do
  case "$1" in
    --record) ARGS+=(--record) ;;
    --only) ARGS+=(--only "$2"); shift ;;
    --offline) FETCH+=(--offline) ;;
    --via) FETCH+=(--via "$2"); shift ;;
    --modem-clone) ;;
    --jobs) JOBS=$2; shift ;;
    -h|--help) sed -n '3,33p' "$0"; exit 0 ;;
    *) echo "run_all.sh: unknown argument $1" >&2; exit 2 ;;
  esac
  shift
done
# Scratch stays in the repo's local/ (gitignored), never in a shared temp directory.
case "${TMPDIR:-/tmp}" in
  /tmp*|/var/tmp*|/dev/shm*) export TMPDIR=$REPO/local/tmp ;;
esac
mkdir -p "$TMPDIR" "$REPO/local"
say() { echo "run_all: $*" >&2; }

# 1. This repo.
BUILD=$REPO/build
say "building greybeard-ale"
cmake -S "$REPO" -B "$BUILD" -DCMAKE_BUILD_TYPE=Release >/dev/null
cmake --build "$BUILD" -j"$JOBS" >/dev/null
INC=(-I"$REPO/src" -I"$REPO/third_party/openALE/include")
g++ -std=c++17 -O2 "${INC[@]}" "$REPO/tests/clock_count_test.cpp" "$BUILD/libopenale_rx.a" -lpthread \
    -o "$BUILD/clock_count_test"
g++ -std=c++17 -O2 -I"$REPO/src" "$REPO/tests/rsp2_stream_test.cpp" -o "$BUILD/rsp2_stream_test"
g++ -std=c++17 -O2 "${INC[@]}" "$REPO/tests/make_ale_wav.cpp" "$BUILD/libopenale_rx.a" -lpthread \
    -o "$BUILD/make_ale_wav"
g++ -std=c++17 -O2 -I"$REPO/src" "$REPO/tests/channel_cut.cpp" -o "$BUILD/channel_cut"

# 2. The modem programs, from third_party/m110-modem in this repo.
SRC=${GALE_MODEM_SRC:-$REPO/third_party/m110-modem}
MBUILD=${GALE_MODEM_BUILD:-$REPO/local/modem-build}
if [ -f "$SRC/CMakeLists.txt" ]; then
  say "building modem programs from $SRC"
  if [ -f "$MBUILD/CMakeCache.txt" ] && ! grep -qx "CMAKE_HOME_DIRECTORY:INTERNAL=$SRC" "$MBUILD/CMakeCache.txt"; then
    say "$MBUILD was configured from another tree: give GALE_MODEM_BUILD a fresh directory"
    exit 2
  fi
  cmake -S "$SRC" -B "$MBUILD" -DCMAKE_BUILD_TYPE=Release >/dev/null
  cmake --build "$MBUILD" -j"$JOBS" --target m110a_rx m110a_tx m110d_rx harris_score >/dev/null
else
  say "no modem tree at $SRC: the T5 and T7 rows will not be measured"
fi

# 3. Test data kept outside the repo.
python3 -I "$REPO/tools/fetch_testdata.py" --dest "$REPO/local/testdata" "${FETCH[@]}" >&2 \
  || say "some test sets are missing or do not match; their rows will show it"

# 4. Score and compare.
exec python3 -I "$REPO/tests/run_all.py" --build "$BUILD" --modem-src "$SRC" --modem-bin "$MBUILD/bin" \
  --data "$REPO/local/testdata" --work "$REPO/local/run_all" --jobs "$JOBS" "${ARGS[@]}"
