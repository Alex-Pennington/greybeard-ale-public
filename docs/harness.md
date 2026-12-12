# Test harness: targets that run alone or in series

One entry point, `tools/harness.py`, runs any test target alone or with what it needs first. The targets and their
needs are in `tools/harness_targets.json`; `tests/test_harness.py` (in T0) holds that file to the code it names.

## Commands

    python3 -I tools/harness.py list
    python3 -I tools/harness.py plan NAME... [--chain] [--stations]
    python3 -I tools/harness.py run NAME... [--chain] [--stations] [--slot gate|worker|choice6] [--remote]
    python3 -I tools/harness.py select (--base REF [--head REF] | --paths FILE...) [--stations]
    python3 -I tools/harness.py gate [--no-reuse] (--base REF [--head REF] | --paths FILE...) [--stations] [--slot ...] [--remote]

Add `--remote` to `run` or `gate` to run selected T1 cases on one fresh c-8 using Git HEAD, local
`third_party/melpe` and Saga’s `feat/appliance-core`. Only Saga reads station tables. A full `t1` runs
`t1:station-tables` locally and passes `--skip-station-tables` to the remote walk. The harness reports
the local check separately and requires both parts to pass. Selecting only `t1:station-tables` starts no host.
Local checks share the usual Saga test slot and run alongside remote T1. Each remote summary comes back to `local/test-results/harness/remote/<target>/`.
The harness deletes the host on exit and cleans up any host left by the same worktree on the next remote T1 run.

## Targets

| Kind | Names | What runs |
|---|---|---|
| unit | `unit:ale`, `unit:5066`, ... | the component's `tests/test_*.py` files T0 does not run, each `python3 -I` |
| t0 | `t0:build`, `t0:key-path`, ... | one T0 check: `agent_walk.py t0 --only ID` (neighbours share one call) |
| t1 | `t1:pair`, `t1:appa-tx`, ... | one T1 case: `agent_walk.py t1 --CASE` |
| station | `st:ale`, `st:emcon`, ... | one choice 6 step on Gangleri and Har: `scripts/test-menu.sh steps NAME...` |
| tier | `t0`, `t1` | the whole tier, as before (its result can be reused by tested commit) |

Components group a part of the appliance across tiers: modem, ale, lqa, 5066, emcon, standing, voice, keying,
radio, scan-clock, rx, core-services, kiosk, harness. Systems are named chains: `roundtrip` (web build, loopback
pair, controller stand), `ale-to-5066` (ALE, 110D, Appendix A and AQC on the bench; the reply-windows stand runs only inside `t1`, which keeps
it as no flag of its own),
`ale-to-5066-air` (the same on the stations), `choice6` (every station step in choice 6's order), and `daily`
(T0 and T1 whole, run once a day and before a milestone).

Alone, a name runs only its own targets. `--chain` runs each target's needs first. Only station steps have needs:
scan cleanup, both stations fresh, T2, front end and T3 come before any leg, and word label and the LQA service
step need this run's ALE leg.

## Results and the gate

Each target ends PASS, FAIL, HARNESS (the harness broke), REFUSED (inputs missing, a station busy) or NOT RUN (a
need did not pass, or the run stopped). A HARNESS target runs once more; a second HARNESS stops the run, and one
issue is filed by hand. Exit 1 on any FAIL, else 5 on any HARNESS, else 2 on any REFUSED or NOT RUN, else 0. The
exit code is the only gate; nothing asks anyone.

On clean HEAD, `gate --base REF` can reuse a whole-tier PASS from an ancestor containing the merge base if
the paths changed since that run select neither the tier nor any of its targets. The gate prints the original
commit, run ID and age for each reuse, and remote T1 requires a combined PASS including station tables.
Use `--no-reuse` to run every selected target again.

Choice 6, and `harness.py run choice6 --stations`, start with `prekey` (tools/prekey_check.py): a read-only check of a few
seconds per station. Each core answers on its line API, accepts its installed service tables (`--check-services`) and
passes the T2 preflight (T3's own checks, `agent_walk.py t2 --preflight-only`). A station that fails stops the run before
scan cleanup or any setup, and the output names the station and the check.


Two locks, apart (Alex, 2026-12-11). Saga's bench tiers, T0 and T1, take the test slot (`tools/test_slot.py`): a
run holds it from start to end when any bench target needs it, and everything it starts inherits it. Station legs (the
st: targets, `scripts/test-menu.sh steps` and choice 6's station part) take only the station lock,
`~/t9-station.lock`, and never wait on the test slot, so a bench run never holds up air time. Choice 6 runs its T0 and
T1 first under the test slot, then takes the station lock. The summary is `local/test-results/harness/last.json` and `last.txt`.

## Station targets

They run only with `--stations`, and only from saga main, through the menu's own steps: the same refusals, the same
setup stop, the same harness-fault rule and the same end (EMCON, ALE answers and grants off, WWV given back). No
user gate; transmitters into dummy loads as in choice 6. Choice 6 itself is unchanged; `harness.py run choice6
--stations` is the same steps through the new entry point.

## Path map

`select` maps each changed path to the targets whose `paths` globs match it, plus the files a target runs (a unit
target's `tests/test_X.py` also maps `tools/X.py`). A path in `no_tests` (roadmap, plans, results, docs not mapped
elsewhere) runs nothing. Any other path no target maps runs everything: `t0` and `t1`, and `choice6` with
`--stations`. The `run_everything` globs mark paths that deliberately run everything, including the four runners
(`tools/agent_walk.py`, `tools/t1_inputs.py`, `tools/test_slot.py`, and `scripts/test-menu.sh`).
The `t0:path-map` check lists every tracked path without a target or an entry in either manifest list and fails
once if it finds any. A broad check alone does not cover a path. `gate` runs what `select` picks. A change merges when
`gate --base saga/main` exits 0 (ROADMAP, Landing order, Alex 2026-12-11).
