#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Live multi-channel ALE receive from an RSP2, with WWV timing from the same stream.
#
#   scripts/ale_rsp2_live.sh [options] DIAL_KHZ...
#
# One RSP2 I/Q stream (phoenix-wwv's rsp2_stream.py) feeds ale-multi, and with --wwv
# also wwv_live, through tee. The tuner sits at WWV - offset, as rsp2_stream sets it,
# so the captured span is (WWV - offset) +- rate/2. Every DIAL_KHZ must lie inside it.
#
# Options:
#   --phoenix DIR     phoenix-wwv checkout (default $PHOENIX_WWV, else ~/phoenix-wwv)
#   --rate SPS        I/Q rate (default 2000000; 6000000 spans about 1.9-7.9 MHz)
#   --wwv-khz KHZ     WWV frequency the stream is planned around (default 5000)
#   --offset-khz KHZ  tuner below WWV (default 100)
#   --wwv             also run wwv_live on the stream (UDP telemetry, see phoenix-wwv),
#                     with wwv_rsp2_live.sh's defaults (s16, scale 32, shift = offset);
#                     no band scan, ppm correction or segment reopen: that script has them
#   --out FILE        append decoded words (JSON lines) here as well as stdout
#   --offsets LIST    ale-multi frequency-offset search (default its own)
#   --secs N          stop after N seconds (default 0 = until Ctrl-C)
#   --no-service      do not start/stop sdrplay.service
#   -- ARGS           passed on to rsp2_stream.py (gain, antenna, ...)
#
# Example, 60 m channels with WWV 5 MHz:
#   scripts/ale_rsp2_live.sh --wwv --out ale.jsonl 5330.5 5346.5 5357 5371.5 5403.5
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(dirname "$HERE")
PHOENIX=${PHOENIX_WWV:-$HOME/phoenix-wwv}
RATE=2000000 WWV_KHZ=5000 OFFSET_KHZ=100 WWV=0 OUT= OFFSETS= SECS=0 SERVICE=1
DIALS=() EXTRA=()
while [ $# -gt 0 ]; do
  case $1 in
    --phoenix) PHOENIX=$2; shift 2 ;;
    --rate) RATE=$2; shift 2 ;;
    --wwv-khz) WWV_KHZ=$2; shift 2 ;;
    --offset-khz) OFFSET_KHZ=$2; shift 2 ;;
    --wwv) WWV=1; shift ;;
    --out) OUT=$2; shift 2 ;;
    --offsets) OFFSETS=$2; shift 2 ;;
    --secs) SECS=$2; shift 2 ;;
    --no-service) SERVICE=0; shift ;;
    --) shift; EXTRA=("$@"); break ;;
    -h|--help) sed -n '3,25p' "$0"; exit 0 ;;
    -*) echo "unknown option $1" >&2; exit 2 ;;
    *) DIALS+=("$1"); shift ;;
  esac
done
[ ${#DIALS[@]} -gt 0 ] || { echo "give at least one DIAL_KHZ" >&2; exit 2; }

ALE_MULTI=$REPO/build/ale-multi
STREAM=$PHOENIX/scripts/rsp2_stream.py
WWV_LIVE=$PHOENIX/build/wwv_live
[ -x "$ALE_MULTI" ] || { echo "ale-multi not built: cmake -S $REPO -B $REPO/build && cmake --build $REPO/build" >&2; exit 2; }
[ -f "$STREAM" ] || { echo "rsp2_stream.py not found at $STREAM (set --phoenix or PHOENIX_WWV)" >&2; exit 2; }
if [ "$WWV" = 1 ] && [ ! -x "$WWV_LIVE" ]; then
  echo "wwv_live not built at $WWV_LIVE (cmake -S $PHOENIX -B $PHOENIX/build && cmake --build $PHOENIX/build)" >&2; exit 2
fi

CENTER_KHZ=$(python3 -I -c "print($WWV_KHZ - $OFFSET_KHZ)")
say() { echo "[ale_rsp2_live] $(date -u +%Y-%m-%dT%H:%M:%SZ) $*" >&2; }

TMP=$(mktemp -d)
cleanup() {
  [ -n "${PIDS:-}" ] && kill $PIDS 2>/dev/null || true
  wait 2>/dev/null || true
  if [ "$SERVICE" = 1 ]; then sudo -n systemctl stop sdrplay.service || say "could not stop sdrplay.service"; fi
  /bin/rm -rf "$TMP"
}
trap cleanup EXIT INT TERM

if [ "$SERVICE" = 1 ]; then
  sudo -n systemctl start sdrplay.service || { say "could not start sdrplay.service (sudo -n); use --no-service if it is managed elsewhere"; exit 1; }
  sleep 2
fi

ANCHOR=$TMP/anchor.json
MULTI_ARGS=(--rate "$RATE" --center-khz "$CENTER_KHZ" --anchor-in "$ANCHOR")
[ -n "$OFFSETS" ] && MULTI_ARGS+=(--offsets "$OFFSETS")
say "tuner $CENTER_KHZ kHz, $RATE S/s; channels ${DIALS[*]} kHz; wwv_live $([ "$WWV" = 1 ] && echo on || echo off)"

sink() {
  if [ -n "$OUT" ]; then tee -a "$OUT"; else cat; fi
}

STREAM_ARGS=(--wwv-khz "$WWV_KHZ" --offset-khz "$OFFSET_KHZ" --rate "$RATE" --secs "$SECS" --anchor-out "$ANCHOR" "${EXTRA[@]}")
if [ "$WWV" = 1 ]; then
  python3 -I "$STREAM" "${STREAM_ARGS[@]}" \
    | tee >("$WWV_LIVE" -f s16 -r "$RATE" -s "$(python3 -I -c "print($OFFSET_KHZ * 1000)")" -g 32 \
              --anchor-in "$ANCHOR" >&2) \
    | "$ALE_MULTI" "${MULTI_ARGS[@]}" "${DIALS[@]}" | sink &
else
  python3 -I "$STREAM" "${STREAM_ARGS[@]}" \
    | "$ALE_MULTI" "${MULTI_ARGS[@]}" "${DIALS[@]}" | sink &
fi
PIDS=$!
wait $PIDS
