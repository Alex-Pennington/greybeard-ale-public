#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
#
# M4 in one command (docs/terminal-plan.md section 7): measure a terminal PC.
#
#   scripts/m4_measure.sh [--host HOST] [--secs 30] [--via saga] [--shape 6,5,5,5 | --plan FILE]
#                         [--arch aarch64] [--wwv-src DIR] [--no-build] [--out DIR] [--noise-off OFF.cs16 --noise-on ON.cs16 --noise-dial-hz HZ]
#   scripts/m4_measure.sh --modems-only [--modems 110a,110d] [--host HOST] [--secs 160] [--arch aarch64] [--no-build]
#   scripts/m4_measure.sh --report-only DIR/m4-report.json --noise-off OFF.cs16 --noise-on ON.cs16 --noise-dial-hz HZ
#   scripts/m4_measure.sh --pc [--out DIR] [--ppm-secs 600] [--max-ppm N] [--gps-status FILE] [--private DIR]
#                         [--own-sender]
#
# --pc: step 0, the PC with nothing keyed, on this host (a station): no build, no bundle, no chain run.
# tools/m4_measure.py pc says what it reads; it keys nothing and opens no sound card or serial port.
# --own-sender (the engineering take-over's e1 only): the sound card row sends the card's stream itself.
#
# --modems-only: the live receive modems alone, no ALE scan, on one radio's receive audio at its pace (noise
# throughout, 110A 1200H, 2400S, 2400L, 4800S and two T5 110D recordings in it; --secs rounds up to whole
# 76 s cycles). 110A runs the station's own live path, rtp_send.py -> live_110a.py -> m110_lan, on 127.0.0.1;
# 110D runs m110d_rx --stream at 8 kHz, as gale-rx feeds it. Per decoder: cores, busiest thread, decoded, lag,
# and whether it kept pace; then the thermal conditions. A modems report, not an M4 verdict (exit 1 when a
# decoder fell behind or missed one). Needs no ALE replay; the stream file is 7.3 MB a cycle.
#
# Here (the build host, munin):
#   1. builds ale-scan and ale-engine (build/), and m110a_rx, m110a_tx, m110d_rx, m110_lan, modem_tx_wav from this repo's
#      third_party/m110-modem (imported from pennington_m110a_demod), out of tree in
#      local/m4/modem-build. Builds wwv_live at Gangleri's pin from the phoenix-wwv clone
#      given by --wwv-src DIR (default ~/phoenix-wwv). Without a local clone, GALE_FETCH_WWV=1
#      fetches the pin from saga over ssh into local/m4/phoenix-wwv.
#   2. fetches T5 (tools/fetch_testdata.py --sets T5, through --via HOST when given);
#   3. tools/m4_measure.py prepare: a bundle in local/m4/bundle with the programs, the scan plan
#      (21 channels in 4 windows at 8 MS/s by default, the live plan's shape; test frequencies),
#      an ALE I/Q segment, a 110A test signal and a T5 110D recording.
# Then on the machine measured (here, or HOST over ssh with the bundle copied to ~/m4-measure):
#   4. tools/m4_measure.py run: lscpu, the audio codec (/proc/asound), aplay -l, USB audio
#      devices; the whole chain at once for --secs seconds (ALE full search, 110A, 110D), CPU by
#      rusage; includes wwv_live during the synthetic WWV block.
#   5. tools/m4_measure.py finish: the noise step (two raw CS16 captures, PC off and on, computed
#      by tools/iq_floor.py; without them NOT MEASURED and the procedure printed), the pass/fail
#      summary, and the report: DIR/m4-report.json and DIR/m4-report.txt.
# Exit 0 when every measured step passes (M4 PASS or INCOMPLETE), 1 on a FAIL, 2 on bad use.
#
# --arch aarch64: the programs for a Raspberry Pi 5 on Raspberry Pi OS trixie (arm64), cross-built here
# under .t/pi-m4 (GALE_PI_OUT): the Raspberry Pi 5 recipe's toolchain file, read with git show from
# phoenix_nest_mars (GALE_PHOENIX, GALE_PHOENIX_REF, default origin/build/raspberry-pi-5; never kept here),
# the signature-checked trixie sysroot of tools/pi_sysroot.py, and the recipe's replay-only scanner
# (-DGALE_REPLAY_ONLY=ON: no SDR library on the station). ale-scan, ale-engine, m110a_rx and m110d_rx are
# aarch64; m110a_tx stays native, because prepare runs it here. Each aarch64 program gets the recipe's
# checks: readelf -h says AArch64, and the target's loader under qemu-aarch64 resolves its libraries in the
# sysroot. The bundle is local/m4/bundle-aarch64. Without --host on a host that is not aarch64 it stops
# after the bundle (exit 0); with --host it runs there, as below.
# HOST needs ssh (BatchMode), rsync and python3, and for the x86 programs glibc 2.39 or newer (they are
# built here on Ubuntu 24.04). Nothing transmits: the replay is files, and the modems only receive.
# The report never carries a frequency. Run it at low priority inside munin's cap, e.g.
#   systemd-run --user --scope -q -p MemoryMax=8G -- nice -n 10 scripts/m4_measure.sh
set -euo pipefail
REPO=$(cd "$(dirname "$0")/.." && pwd)
WPIN=bfcf6fa45d619f489c666346d20890b18f81ec87
WWV_REPO=
HOST= SECS=30 VIA= SHAPE= PLAN= BUILD=1 OUT= REPORT_ONLY= ARCH=
NOISE=() PCARGS=() PC= RUNARGS=()
while [ $# -gt 0 ]; do
  case "$1" in
    --wwv-src) WWV_REPO=$2; shift ;;
    --host) HOST=$2; shift ;;
    --secs) SECS=$2; shift ;;
    --via) VIA=$2; shift ;;
    --shape) SHAPE=$2; shift ;;
    --plan) PLAN=$2; shift ;;
    --no-build) BUILD= ;;
    --arch) ARCH=$2; shift ;;
    --out) OUT=$2; shift ;;
    --report-only) REPORT_ONLY=$2; shift ;;
    --pc) PC=1 ;;
    --modems-only) RUNARGS+=(--modems-only) ;;
    --modems) RUNARGS+=(--modems "$2"); shift ;;
    --ppm-secs|--max-ppm|--gps-status|--private) PCARGS+=("$1" "$2"); shift ;;
    --own-sender) PCARGS+=("$1") ;;
    --noise-off|--noise-on|--noise-dial-hz|--noise-rate|--noise-center-hz|--noise-max-rise-db)
      NOISE+=("$1" "$2"); shift ;;
    -h|--help) sed -n '3,/^set -euo/{ /^#/p; }' "$0"
      echo "Build wwv_live from phoenix-wwv commit $WPIN"; exit 0 ;;
    *) echo "m4_measure.sh: unknown argument $1" >&2; exit 2 ;;
  esac
  shift
done
case "${TMPDIR:-/tmp}" in
  /tmp*|/var/tmp*|/dev/shm*) export TMPDIR=$REPO/local/tmp ;;
esac
mkdir -p "$TMPDIR"
say() { echo "m4_measure: $*" >&2; }
case "$ARCH" in
  ""|"$(uname -m)") ARCH= ;;
  aarch64) ;;
  *) echo "m4_measure.sh: --arch takes aarch64" >&2; exit 2 ;;
esac
PY=(python3 -I "$REPO/tools/m4_measure.py")

if [ -n "$PC" ]; then
  [ -n "$OUT" ] && PCARGS+=(--out "$OUT")
  exec "${PY[@]}" pc "${PCARGS[@]}"
fi

if [ -n "$REPORT_ONLY" ]; then
  exec "${PY[@]}" finish --report "$REPORT_ONLY" "${NOISE[@]}"
fi

M4=$REPO/local/m4
BUNDLE=$M4/bundle${ARCH:+-$ARCH}
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
# The modem is this repo's third_party/m110-modem, built as it stands; its id is the git tree hash.
PIN=$(git -C "$REPO" rev-parse --short=12 HEAD:third_party/m110-modem 2>/dev/null || echo unknown)
MSRC=$REPO/third_party/m110-modem MBUILD=$M4/modem-build

# aarch64: everything under PI (never /tmp).
PI=${GALE_PI_OUT:-$REPO/.t/pi-m4}
PHOENIX=${GALE_PHOENIX:-$HOME/phoenix_nest_mars}
PHOENIX_REF=${GALE_PHOENIX_REF:-origin/build/raspberry-pi-5}
SYSROOT=$PI/sysroot
LOADER=$SYSROOT/lib/ld-linux-aarch64.so.1

# The recipe's checks on one aarch64 program: readelf -h says AArch64; the target's loader under QEMU user
# emulation lists every library from the sysroot, none missing, every NEEDED entry among them.
check_aarch64() {
  local bin=$1 machine libs need n
  machine=$(readelf -h "$bin" | sed -n 's/^ *Machine: *//p')
  say "$(basename "$bin"): readelf -h: Machine: $machine"
  [ "$machine" = "AArch64" ] || { say "$bin is not AArch64"; return 1; }
  if ! libs=$(qemu-aarch64 -L "$SYSROOT" "$LOADER" --list "$bin" 2>&1); then
    echo "$libs" >&2; say "the target loader could not resolve $bin's libraries"; return 1
  fi
  echo "$libs" | sed "s|^|m4_measure: $(basename "$bin"): loader: |" >&2
  if echo "$libs" | grep -q "not found"; then say "a library or symbol version is missing for $bin"; return 1; fi
  need=$(readelf -d "$bin" | sed -n 's/.*(NEEDED).*\[\(.*\)\]/\1/p')
  for n in $need; do
    echo "$libs" | grep -q "$n" || { say "the loader did not list $n for $bin"; return 1; }
  done
  say "$(basename "$bin"): ok: AArch64, $(echo $need | wc -w) libraries resolve in the trixie sysroot"
}

# Export the station commit without changing the source clone's working tree.
prepare_wwv() {
  local base=$M4/wwv-live${ARCH:+-$ARCH}/m${WPIN:0:7} n=0
  WDIR=$base
  while [ -e "$WDIR" ]; do
    if [ -f "$WDIR/SOURCE_COMMIT" ] && [ "$(<"$WDIR/SOURCE_COMMIT")" = "$WPIN" ]; then
      return
    fi
    n=$((n + 1))
    WDIR=$base-$n
  done

  if [ -z "$WWV_REPO" ] && [ ! -d "$HOME/phoenix-wwv" ] && [ "${GALE_FETCH_WWV:-0}" = 1 ]; then
    WWV_REPO=$M4/phoenix-wwv
    if [ ! -d "$WWV_REPO" ]; then git init -q --bare "$WWV_REPO"; fi
    if ! git --git-dir="$WWV_REPO" cat-file -e "$WPIN^{commit}" 2>/dev/null; then
      say "fetching phoenix-wwv $WPIN from saga"
      GIT_SSH_COMMAND="ssh -o BatchMode=yes" git --git-dir="$WWV_REPO" fetch --no-tags \
        saga:phoenix-wwv "$WPIN:refs/pins/$WPIN"
    fi
  fi
  WWV_REPO=${WWV_REPO:-$HOME/phoenix-wwv}
  git -C "$WWV_REPO" cat-file -e "$WPIN^{commit}" || {
    say "need phoenix-wwv commit $WPIN in $WWV_REPO (see --wwv-src DIR)"; exit 1
  }
  mkdir -p "$(dirname "$WDIR")"
  mkdir "$WDIR"
  mkdir "$WDIR/src"
  git -C "$WWV_REPO" archive --format=tar "$WPIN" | tar -x -C "$WDIR/src"
  echo "$WPIN" > "$WDIR/SOURCE_COMMIT"
}

if [ -n "$BUILD" ]; then
  # 1. Programs.
  XC=()
  [ -f "$MSRC/CMakeLists.txt" ] || { say "no modem source at $MSRC"; exit 2; }
  if [ -f "$MBUILD/CMakeCache.txt" ] && ! grep -qx "CMAKE_HOME_DIRECTORY:INTERNAL=$MSRC" "$MBUILD/CMakeCache.txt"; then
    say "$MBUILD was configured from another tree"; exit 2
  fi
  if [ -z "$ARCH" ]; then
    say "building ale-scan, ale-engine"
    cmake -S "$REPO" -B "$REPO/build" -DCMAKE_BUILD_TYPE=Release -DGALE_RTLSDR=OFF >/dev/null
    cmake --build "$REPO/build" --target ale-scan ale-engine -j"${GALE_JOBS:-4}" >/dev/null
    say "building m110a_rx, m110a_tx, m110d_rx, m110_lan, modem_tx_wav from third_party/m110-modem (tree $PIN)"
    cmake -S "$MSRC" -B "$MBUILD" -DCMAKE_BUILD_TYPE=Release >/dev/null
    cmake --build "$MBUILD" --target m110a_rx m110a_tx m110d_rx m110_lan modem_tx_wav -j"${GALE_JOBS:-4}" >/dev/null
    SCANBUILD=$REPO/build RXBIN=$MBUILD/bin
  else
    case "$PI/" in
      /tmp/*|/var/tmp/*|/dev/shm/*) say "$PI: never under /tmp, /var/tmp or /dev/shm"; exit 2 ;;
      /*) ;;
      *) say "GALE_PI_OUT must be an absolute path"; exit 2 ;;
    esac
    for t in aarch64-linux-gnu-g++ qemu-aarch64 readelf; do
      command -v "$t" >/dev/null || { say "no $t (apt install g++-aarch64-linux-gnu qemu-user binutils)"; exit 1; }
    done
    mkdir -p "$PI"
    git -C "$PHOENIX" show "$PHOENIX_REF:src/appliance-core/packaging/linux-aarch64.cmake" > "$PI/linux-aarch64.cmake" \
      || { say "cannot read the toolchain file at $PHOENIX_REF in $PHOENIX"; exit 1; }
    say "toolchain: $PHOENIX_REF ($(git -C "$PHOENIX" rev-parse --short "$PHOENIX_REF")):src/appliance-core/packaging/linux-aarch64.cmake"
    if [ ! -f "$SYSROOT/manifest.json" ] || [ ! -e "$LOADER" ]; then
      python3 -I "$REPO/tools/pi_sysroot.py" --out "$SYSROOT" --cache "$PI/debs" >&2 || { say "the sysroot was not made"; exit 1; }
    fi
    # The recipe's configure(): its toolchain and sysroot, Release, and its replay-only scanner.
    XC=(-DCMAKE_TOOLCHAIN_FILE="$PI/linux-aarch64.cmake" -DCMAKE_SYSROOT="$SYSROOT" -DCMAKE_BUILD_TYPE=Release)
    say "cross-building ale-scan, ale-engine (aarch64, GALE_REPLAY_ONLY)"
    cmake -S "$REPO" -B "$PI/build" "${XC[@]}" -DGALE_RTLSDR=OFF -DGALE_REPLAY_ONLY=ON -DBUILD_TESTING=OFF >/dev/null
    cmake --build "$PI/build" --target ale-scan ale-engine -j"${GALE_JOBS:-4}" >/dev/null
    say "cross-building m110a_rx, m110d_rx, m110_lan (aarch64) from third_party/m110-modem (tree $PIN)"
    cmake -S "$MSRC" -B "$PI/modem-build" "${XC[@]}" >/dev/null
    cmake --build "$PI/modem-build" --target m110a_rx m110d_rx m110_lan -j"${GALE_JOBS:-4}" >/dev/null
    say "building m110a_tx, modem_tx_wav natively (prepare runs them here)"
    cmake -S "$MSRC" -B "$MBUILD" -DCMAKE_BUILD_TYPE=Release >/dev/null
    cmake --build "$MBUILD" --target m110a_tx modem_tx_wav -j"${GALE_JOBS:-4}" >/dev/null
    for b in "$PI/build/ale-scan" "$PI/build/ale-engine" "$PI/modem-build/bin/m110a_rx" "$PI/modem-build/bin/m110d_rx" \
             "$PI/modem-build/bin/m110_lan"; do
      check_aarch64 "$b" || exit 1
    done
    SCANBUILD=$PI/build RXBIN=$PI/modem-build/bin
  fi

  say "building wwv_live from phoenix-wwv commit $WPIN"
  prepare_wwv
  WBUILD=$WDIR/build
  cmake -S "$WDIR/src" -B "$WBUILD" -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF "${XC[@]}" >/dev/null
  cmake --build "$WBUILD" --target wwv_live -j"${GALE_JOBS:-4}" >/dev/null
  if [ -n "$ARCH" ]; then check_aarch64 "$WBUILD/wwv_live" || exit 1; fi

  # 2. T5.
  FETCH=(--sets T5)
  [ -n "$VIA" ] && FETCH+=(--via "$VIA")
  python3 -I "$REPO/tools/fetch_testdata.py" --dest "$REPO/local/testdata" "${FETCH[@]}" >&2

  # 3. Bundle.
  PREP=(--bundle "$BUNDLE" --build "$SCANBUILD" --modem-bin "$RXBIN" --tx-bin "$MBUILD/bin" --t5 "$REPO/local/testdata/T5"
        --wwv-live "$WBUILD/wwv_live" --wwv-commit "$WPIN" --modem-commit "$PIN" --repo-commit "$(git -C "$REPO" rev-parse --short HEAD)")
  [ -n "$SHAPE" ] && PREP+=(--shape "$SHAPE")
  [ -n "$PLAN" ] && PREP+=(--plan "$PLAN" --remake)
  "${PY[@]}" prepare "${PREP[@]}" >&2
fi
[ -f "$BUNDLE/bundle.json" ] || { say "no bundle in $BUNDLE: run without --no-build"; exit 2; }

# ldd can succeed even when a dependency is missing. Run on the target after copying.
preflight() {
  local bin libs rc
  for bin in "$1"/bin/*; do
    rc=0
    libs=$(LC_ALL=C ldd "$bin" 2>&1) || rc=$?
    if [[ $libs == *"not found"* ]]; then
      printf 'REFUSED: %s: %s\n' "$bin" "$(grep -m1 'not found' <<< "$libs")" >&2
      exit 2
    fi
    if (( rc )); then
      printf 'REFUSED: %s: %s\n' "$bin" "$libs" >&2
      exit 2
    fi
  done
}

# 4. Run, here or on HOST.
if [ -z "$HOST" ] && [ -n "$ARCH" ]; then
  say "bundle ready: $BUNDLE ($ARCH; this host is $(uname -m)); run it with --arch $ARCH --no-build --host HOST"
  exit 0
fi
if [ -z "$HOST" ]; then
  OUT=${OUT:-$M4/reports/$(hostname)-$STAMP}
  preflight "$BUNDLE"
  "${PY[@]}" run --bundle "$BUNDLE" --out "$OUT" --secs "$SECS" --cache "$M4" "${RUNARGS[@]}" >&2
else
  OUT=${OUT:-$M4/reports/$HOST-$STAMP}
  SSH=(ssh -o BatchMode=yes "$HOST")
  say "copying the bundle to $HOST:m4-measure/bundle"
  "${SSH[@]}" 'mkdir -p ~/m4-measure/bundle'
  rsync -a "$BUNDLE/" "$HOST:m4-measure/bundle/"
  "${SSH[@]}" 'bash -s' <<< "$(declare -f preflight); preflight ~/m4-measure/bundle"
  "${SSH[@]}" "cd ~/m4-measure && python3 -I bundle/m4_measure.py run --bundle bundle --out reports/$STAMP --secs $SECS --cache . ${RUNARGS[*]}" >&2
  mkdir -p "$OUT"
  rsync -a "$HOST:m4-measure/reports/$STAMP/" "$OUT/"
fi

# 5. Noise step and summary (here: iq_floor needs numpy).
exec "${PY[@]}" finish --report "$OUT/m4-report.json" "${NOISE[@]}"
