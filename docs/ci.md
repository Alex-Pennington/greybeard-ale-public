# T0: the offline gate (tests/ci.sh)

T0 is the first tier of the MARS appliance test protocol (ROADMAP.md, 2026-11-30 09:11Z). Every
merge passes it on saga before T1 runs. It is one command that writes one summary. Read the
summary, fix the cause it names, and run the same command again. Do not hand-run a phase, and do
not tail its logs while it runs.

## Run it

From the root of a greybeard-ale checkout or worktree on saga:

```
tests/ci.sh [--core-ref REF] [--core-runs N] [--jobs N]
```

- `--core-ref REF`: the phoenix_nest_mars commit to build and test. The default is
  `saga/feat/appliance-core`, because saga is the source of truth and GitHub is its mirror. A
  ref of the form `remote/branch` is fetched from that remote first. If the fetch fails, the core
  build phase fails with the fetch's reason, and no core suite runs: the gate never tests a core
  that may be stale. The ref resolves in `/home/rayven/phoenix_nest_mars` (`CI_CORE_REPO`).
- `--core-runs N`: how many times the core suite runs. The default is 1 when the core commit is
  the last one whose suite ran green, and 3 otherwise.
- `--jobs N`: the number of unittest processes at once. The default is twice the machine's core
  count, because most of these tests wait on sockets and timers rather than compute. The core
  builds with one job per core and runs ctest at `-j4`.

It exits 0 only when every phase passes. It exits 1 on any failure and 2 on bad usage.

Everything it makes stays in the checkout, under `.t/`, which git ignores:

- `.t/ci/`: the summary and the logs.
- `.t/core/src`: a detached `git worktree` of phoenix_nest_mars at the ref. It is never the
  shared checkout.
- `.t/core/build`: the core's build directory, kept between runs so a rebuild is incremental.
- `.t/pw`: a Chromium for the walk's end-to-end class, installed on first use. `WALK_CHROME`
  names another one. `CI_NO_BROWSER=1` skips the install, and the class then shows as skipped.
- `.t/ct`: `TMPDIR` for every phase, emptied before and after each run. It is kept short and
  free of digits on purpose. The tests make Unix sockets under it, and a socket path is at most
  107 bytes. Their masking checks also fail when output names a path with a run of 6 digits. Run
  the gate from a checkout whose path is under about 55 characters. A note in the summary says
  when it is not.

What it keeps between runs is in the repo's git common directory, under `ci/` (for the main
checkout on saga, `.git/ci/`), so every worktree of the repo shares it:

- `durations.json`: each unittest file's, class's and method's last time, used to start the
  longest first and to decide what to split.
- `core-green`: the last core commit whose suite passed every run.

`apps/gale-web/node_modules` comes from `npm ci`, which runs again only when
`package-lock.json` changes.

## What it runs

The phases run in this order. Each has a hard time limit. A phase that hits its limit is killed
with its whole process group, and fails with "timed out after N s".

| Phase | What | Limit |
|---|---|---|
| python unittest | every `tests/test_*.py` except the walk tests, `python3 -I -m unittest discover -s tests -p FILE`, in parallel | 900 s per process |
| gale-web vite build | `vite build`; vitest's offline check reads the built `dist/` | 300 s |
| gale-web vitest | `vitest run` | 300 s |
| gale-web tsc -b | the type check | 300 s |
| walk tests | the tests for `tools/agent_walk.py` (`test_agent_walk_mask.py`, `test_agent_walk_run.py`, `test_kiosk_walk.py`), one at a time | 600 s per file |
| core table parity | the selected core's amateur fixture exactly matches the shipped public table | 10 s |
| core build | cmake and build of `src/appliance-core` at the ref | 1200 s |
| core ctest run k/N | the core's ctest, each run its own phase, `--timeout 300` per test | 900 s per run |

The unittest files are the same ones `tests/run_all.sh` runs as its unittest rows, run the same
way (`python3 -I`), plus every other `tests/test_*.py`. `run_all.sh` is not run, and neither are
its scoring rows: they are the decoder's measures, they take about 50 minutes, and they need the
test sets. A file that took over 60 s on its last run (or, with no time yet, has over 2500 lines)
runs as one process per TestCase class. A class that took over 90 s runs as one process per test
method. The counts add up to the file's, and the longest-running work starts first. Each
process runs in its own process group. Anything it leaves running is killed when it ends, and
stopping the gate kills every group.

The core suite runs more than once after a core change because `test_receipt_back` used to fail
about 1 run in 3. Each run is reported on its own line, so a failure that happens only
sometimes shows as one red run among green ones.

## Read the summary

Read `.t/ci/last.txt` first. It is at most 40 lines:

```
T0 tests/ci.sh  run <run_id>  result PASS|FAIL  <seconds> s
greybeard-ale <commit> (<branch>)   core <commit> (<ref>), runs <N>
first failure: <phase> | <test>
  <one-line reason>
phase                     pass  fail  skip       s
...one line per phase...
note: ...
failures:
  <phase> | <test>: <reason>
logs: .t/ci/runs/<run_id>/
```

Then read `.t/ci/last.json` for the detail:

- `run_id`: the UTC start time, which also names the log directory.
- `tier`: "T0".
- `result`: "pass" or "fail".
- `first_failure`: the first failing phase in run order, as `suite`, `test`, `reason` (one line)
  and `log`. It is null on a pass.
- `versions`: `greybeard_ale` (commit, `greybeard_ale_branch`, `greybeard_ale_dirty`), `core` (the
  commit the ref resolved to) and `core_ref`.
- `core_runs`: how many core suite runs this run made.
- `phases[]`: each phase with `pass`, `fail`, `skip`, `seconds`, `log` and `failures[]` (`test`,
  `reason`, `log`). The unittest phases also give `files` and `slowest`, the three files with
  the most process time.
- `timings`: `started`, `ended`, `total_s`, `web_setup_s` and `by_phase_s`.
- `notes`: setup that ran (npm ci, the Chromium install) and why the core ran 3 times.
- `logs`: the run's log directory and each phase's log, as paths.

`.t/ci/prev.json` is the run before, in the same shape. Compare the two to see what changed.

A test's reason is the first line of the exception that ended it. When an install test's
message includes the command's stderr, the reason shows the first stderr line. The full
traceback is in the log the failure names.

## How long it takes

The target is about 10 minutes. Two parts dominate: the python unittest phase, bounded by its
slowest single process, and the core suite, which takes about as long per run as the unittest
phase does in all. A run after a core change makes three core runs, so it takes several minutes
longer than one that makes one. `timings.by_phase_s` in last.json gives each phase's share, and
the unittest phase's `slowest` names the files with the most process time.
