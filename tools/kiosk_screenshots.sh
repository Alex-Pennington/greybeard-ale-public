#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Pictures of one station's kiosk screens, for the public site: PNGs and captions.txt in OUTDIR.
#
#   tools/kiosk_screenshots.sh STATION OUTDIR
#   GALE_SHOT_URL=http://127.0.0.1:PORT/?stub=1 tools/kiosk_screenshots.sh --tutorial - OUTDIR
#
# STATION is the ssh name agent_walk uses. Run it from saga when nothing else holds that station's kiosk relay
# (a relay serves one walk at a time), and from a checkout with `npm ci` done in apps/gale-web. It forwards the
# station's walk socket over ssh, then runs e2e-roundtrip/screenshots.spec.ts, which opens each main screen by
# its key, takes the picture with Page.captureScreenshot, and returns to MAIN. Read-only on the station.
# Needs a relay that allows Page.captureScreenshot: the kiosk restarted on a deploy of this change.
#
# Frames instead of pictures (the video of a run, docs/t6-video.md):
#   tools/kiosk_screenshots.sh --frames SECONDS STATION OUTDIR
# takes the kiosk's picture every GALE_SHOT_MS (1000) for SECONDS as JPEGs named by epoch ms under OUTDIR/STATION/, with
# frames.jsonl. It presses no key. It holds the relay, so use it only when no walk does: during T3 and the ALE leg the same
# recorder rides inside the walk (e2e-roundtrip/frames-tap.mjs in the node walks, tools/frames_tap.py in the Python walks, both started by tools/t6_record.sh).
#
# For the stub instead of a station (off the air):  GALE_SHOT_URL=http://127.0.0.1:PORT/?stub=1 tools/kiosk_screenshots.sh - OUTDIR
set -euo pipefail
if [[ ${1:-} == --tutorial ]]; then
  shift
  [[ ${1:-} == - && -z ${GALE_SHOT_RELAY:-} && -n ${GALE_SHOT_URL:-} ]] || { echo "tutorial pictures require - and GALE_SHOT_URL for the stub" >&2; exit 2; }
  export GALE_TUTORIAL_SHOTS=1
fi
if [[ ${1:-} == --frames ]]; then
  [[ ${2:-} =~ ^[0-9]+$ && $# -eq 4 && ${3:-} != - ]] || { echo "usage: $0 --frames SECONDS STATION OUTDIR" >&2; exit 2; }
  export GALE_SHOT_FRAMES=$2 GALE_SHOT_STATION=$3
  shift 2
fi
[ $# -eq 2 ] || { echo "usage: $0 STATION OUTDIR" >&2; exit 2; }
station=$1
out=$(mkdir -p "$2" && cd "$2" && pwd)
here=$(cd "$(dirname "$0")/.." && pwd)
export GALE_SHOT_OUT=$out
tunnel=
dir=
cleanup() {
  [ -z "$tunnel" ] || kill "$tunnel" 2>/dev/null || true
  [ -z "$dir" ] || { /bin/rm -f "$dir/walk.sock"; rmdir "$dir"; }
}
trap cleanup EXIT
if [ "$station" != "-" ]; then
  dir=$(mktemp -d -p "${XDG_RUNTIME_DIR:-$HOME/.cache}" gale-shots.XXXXXX)
  # a Unix socket path holds at most 107 bytes: refuse before ssh says "Bad local forwarding specification"
  n=$(printf '%s' "$dir/walk.sock" | LC_ALL=C wc -c)
  [ "$n" -le 107 ] || { echo "the local socket path $dir/walk.sock is $n bytes, over the 107-byte limit: not calling ssh" >&2; exit 1; }
  ssh -N -o BatchMode=yes -o ExitOnForwardFailure=yes -o ConnectTimeout=10 -o StreamLocalBindUnlink=yes \
      -L "$dir/walk.sock:/run/gale-kiosk-walk/walk.sock" "$station" &
  tunnel=$!
  for _ in $(seq 1 50); do [ -S "$dir/walk.sock" ] && break; sleep 0.2; done
  [ -S "$dir/walk.sock" ] || { echo "the ssh forward to $station's kiosk socket did not come up" >&2; exit 1; }
  export GALE_SHOT_RELAY=$dir/walk.sock GALE_SHOT_ORIGIN=http://127.0.0.1:4101
fi
cd "$here/apps/gale-web"
npx playwright test -c playwright.roundtrip.config.ts screenshots.spec.ts
