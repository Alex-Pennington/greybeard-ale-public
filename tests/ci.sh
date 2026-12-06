#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
#
# T0, the offline gate every merge passes (ROADMAP 2026-11-30 09:11Z). One command, one summary.
#
#   tests/ci.sh [--core-ref REF] [--core-runs N] [--jobs N]
#
# Runs, in order, each under a hard time limit: greybeard-ale's Python unittest files, gale-web's
# vitest and tsc -b, the walk tests (tools/agent_walk.py), then the amateur fixture comparison
# and phoenix_nest_mars's ctest at REF
# (default saga/feat/appliance-core, fetched first; a failed fetch fails the gate), built in
# .t/core from a worktree of that ref. The core suite runs N times (default 1, and 3 when the core
# commit is not the last one that ran green).
#
# Writes .t/ci/last.json, .t/ci/last.txt (at most 40 lines) and .t/ci/prev.json; logs under
# .t/ci/runs/<run_id>/. Exit 0 only when every phase passes. docs/ci.md says how to read it.
#
# Environment:
#   WALK_CHROME     a Chromium for the walk's end-to-end class (default: one under .t/pw,
#                   installed there on first use)
#   CI_NO_BROWSER   set to skip that install; the end-to-end class then shows as skipped
#   CI_CORE_REPO    the phoenix_nest_mars clone to take the ref from (default
#                   /home/rayven/phoenix_nest_mars); only `git worktree add` and `fetch` touch it
set -euo pipefail
REPO=$(cd "$(dirname "$0")/.." && pwd)
case "${1:-}" in -h|--help) awk 'NR>=4 && /^set -euo/{exit} NR>=4' "$0"; exit 0 ;; esac
# Scratch and dev binaries stay in the worktree, never in a shared temp directory.
mkdir -p "$REPO/.t/ci" "$REPO/.t/tmp"
export TMPDIR=$REPO/.t/tmp
exec python3 -I "$REPO/tests/ci.py" "$@"
