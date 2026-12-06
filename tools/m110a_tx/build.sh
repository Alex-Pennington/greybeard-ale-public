#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Build m110a_tx_file against the modem source in this repo (third_party/m110-modem, imported from
# Alex's pennington_m110a_demod), out of its tree:
#   tools/m110a_tx/build.sh [MODEM_TREE] [OUT_DIR]   -> OUT_DIR/m110a_tx_file
# MODEM_TREE defaults to third_party/m110-modem of the checkout this script is in, and OUT_DIR to
# ~/.local/lib/greybeard-ale.
# The modem library and m110a_rx are built in M110A_BUILD (default OUT_DIR/m110a-build);
# a build dir configured from another modem tree is reconfigured from scratch.
# M110A_JOBS sets the build jobs (default 2).
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
M=$(cd "${1:-$HERE/../../third_party/m110-modem}" && pwd)
OUT=${2:-$HOME/.local/lib/greybeard-ale}
BUILD=${M110A_BUILD:-$OUT/m110a-build}
mkdir -p "$OUT"
if [ -f "$BUILD/CMakeCache.txt" ] && \
   ! grep -qx "CMAKE_HOME_DIRECTORY:INTERNAL=$M" "$BUILD/CMakeCache.txt"; then
  /bin/rm -rf "$BUILD/CMakeCache.txt" "$BUILD/CMakeFiles"
fi
cmake -S "$M" -B "$BUILD" -DCMAKE_BUILD_TYPE=Release >/dev/null
nice -n 10 cmake --build "$BUILD" -j"${M110A_JOBS:-2}" --target m110a_modem m110a_rx >/dev/null
nice -n 10 g++ -std=c++17 -O2 -D_USE_MATH_DEFINES -I"$M" -I"$M/src" "$HERE/m110a_tx_file.cpp" \
  "$BUILD/libm110a_modem.a" -lpthread -o "$OUT/m110a_tx_file"
echo "built $OUT/m110a_tx_file and $BUILD/bin/m110a_rx from $M" \
     "(greybeard-ale $(git -C "$HERE" rev-parse --short HEAD 2>/dev/null || echo unknown))"
