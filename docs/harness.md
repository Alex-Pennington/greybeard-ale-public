# Test harness: targets that run alone or in series

One entry point, `tools/harness.py`, runs any test target alone or with what it needs first. The targets and their
needs are in `tools/harness_targets.json`; `tests/test_harness.py` (in T0) holds that file to the code it names.

## Commands

    python3 -I tools/harness.py list
    python3 -I tools/harness.py plan NAME... [--chain] [--stations] [--remote]
    python3 -I tools/harness.py plan [--remote] [--stations] (--base REF [--head REF] | --paths FILE...)
    python3 -I tools/harness.py run NAME... [--no-reuse] [--chain] [--stations] [--slot gate|worker|choice6] [--remote]
    python3 -I tools/harness.py select (--base REF [--head REF] | --paths FILE...) [--stations]
    python3 -I tools/harness.py gate [--no-reuse] (--base REF [--head REF] | --paths FILE...) [--stations] [--slot ...] [--remote]

Preview a gate before pass reuse with `python3 -I tools/harness.py plan --paths tools/harness.py`.
A full local gate finishes T0, runs the units, then starts T1. With `plan --remote --paths tools/harness.py`
the preview shows T1 running alongside the local sequence of station tables, T0 and units.
The unit pool runs up to three test processes at once, or fewer on a smaller host. A unit's wall time
runs from its first file starting to its last file finishing. Times can overlap across targets.

Add `--remote` to `run` or `gate` to run selected T1 cases on one fresh c-8 using Git HEAD, local
`third_party/melpe` and Saga’s `feat/appliance-core`. Only Saga reads station tables. A full `t1` runs
`t1:station-tables` locally and passes `--skip-station-tables` to the remote walk. The harness reports
the local check separately and requires both parts to pass. Selecting only `t1:station-tables` starts no host.
Local checks run alongside remote T1. Each remote summary comes back to `local/test-results/harness/remote/<target>/`.
The harness deletes the host on exit and cleans up any host left by the same worktree on the next remote T1 run.

## Targets

| Kind | Names | What runs |
|---|---|---|
| local | `bare-plans` | compare channel and service plans with both local station bare sets |
| unit | `unit:ale`, `unit:5066`, ... | the component's `tests/test_*.py` files T0 does not run, each `python3 -I` |
| t0 | `t0:build`, `t0:key-path`, ... | one T0 check: `agent_walk.py t0 --only ID` (neighbours share one call) |
| t1 | `t1:pair`, `t1:appa-tx`, ... | one T1 case: `agent_walk.py t1 --CASE` |
| station | `st:ale`, `st:emcon`, ... | one choice 6 step on Gangleri and Har: `scripts/test-menu.sh steps NAME...` |
| tier | `t0`, `t1` | the whole tier, as before (its result can be reused by Git tree) |

Changes under `plans/channels/**` or `plans/services/**` select `bare-plans`, even alongside a full gate.
Run it alone with `python3 -I tools/harness.py run bare-plans`. It compares every file in both checkout
directories byte for byte with the same relative path under each of
`~/.local/share/greybeard-ale/station-bare-files/{gangleri,har}/`, using the `--fresh` one-master check.
It always runs locally, never reuses a pass and never writes to the bare set. A FAIL lists each stale or
missing copy by station and prints one command to run from the checkout on Saga. If the bare root is
absent, preflight refuses the plan with exit 2.

Components group a part of the appliance across tiers: modem, ale, lqa, 5066, emcon, standing, voice, keying,
radio, scan-clock, rx, core-services, kiosk, harness. Systems are named chains: `roundtrip` (web build, loopback
pair, controller stand), `ale-to-5066` (ALE, 110D, Appendix A and AQC on the bench; the reply-windows stand runs only inside `t1`, which keeps
it as no flag of its own),
`ale-to-5066-air` (the same on the stations), `choice6` (every station step in choice 6's order), and `daily`
(T0 and T1 whole, run once a day and before a milestone).

Alone, a name runs only its own targets. `--chain` runs each target's needs first. The `choice6` list
sets the order. Only station targets have `needs`, with these prerequisites shared by both menu paths.

- `prekey` must pass before scan cleanup can change either station. Both fresh deploys need that cleanup.
  They run independently, so a failed Gangleri deploy still lets Har deploy.
- `t2-both` needs both fresh stations with WWV held. The front end needs the paired T2 check.
- T3 and the independent legs need the prepared front end. No leg uses T3's result.
- `word-label` and `lqa-service` read this run's ALE call. If `ale` fails, both are NOT RUN.
  The other legs can still run.

## Results and the gate

Each target ends PASS, FAIL, HARNESS (the harness broke), REFUSED (inputs missing, a station busy)
or NOT RUN (a prerequisite failed or the run could not continue). Exit 1 on any FAIL, else 5 on any
HARNESS, else 2 on any REFUSED or NOT RUN, else 0. The exit code is the only gate.

The runner retries a bench HARNESS once. A second fault on one target gives no evidence that the
whole harness is broken, so later independent targets continue. A shared setup failure such as a
remote host that could not start still prevents all work requiring it.

The harness and agent_walk share whole-tier passes on clean commits across worktrees.
The harness also records each passing unit target independently. Both use
`~/.local/state/greybeard-ale/passes/<target>/<tree>.json` (or under `$XDG_STATE_HOME`).
Choice 6, the mode matrix, `run` and `gate` reuse T0 and T1 when clean HEAD has the
same Git tree as the recorded PASS. The harness also reuses individual unit passes.
A landing merge can change the commit ID while preserving the tree. A change to any
tracked file invalidates reuse, even when the path map would select unrelated tests.
Shared results print `reused gate pass from <commit> (<run>)` with the tree and original
checkout. Older local summaries require the exact commit. Remote T1 needs a combined
PASS including local station tables. Give `run` or `gate` `--no-reuse` to rerun every selected target.

For a repeat run on stations already set up for this checkout, use
`T6_MATRIX_NO_SETUP=1 scripts/test-menu.sh mode-matrix`. Both stations must have
clean tracked files at HEAD and pass manifest verification. The menu checks
deployment and pre-key readiness before the bench tiers and again under the
station lock. It skips scan cleanup, both `--fresh` deploys, T2, the front end
and T3. WWV holds and end cleanup still run. On a deployment mismatch, refresh
the affected station with `--fresh` before retrying.

Add `T6_NO_T0_T1=1` to skip the bench tiers too. That switch also applies to
choice 6. Named `steps` run only the steps requested and have no automatic setup.

## Preconditions by tier

A missing prerequisite stops the selected plan with exit 2. The refusal is the first
and last line, usually the only line. For example,

    REFUSED: remote T1: no free ondemand host: retry when a host is free

The checks run before installing dependencies, building, starting Playwright or a
remote host, or joining a queue. A pass reused for this tree needs no new build
inputs. Use `--no-reuse` to check and run everything selected. The menu uses
`python3 -I tools/harness.py preflight t0 t1 --remote --slot choice6` with just
the missing tiers to check the whole bench sequence without starting it.

| Entry | Required before work starts |
|---|---|
| `run`, `gate` | Valid targets or changed paths, `--stations` for explicit station requests, then all selected prerequisites below. Station deployment comes first. Selection notices and reuse messages wait until checks pass. |
| `bare-plans` | The local station bare root on Saga. A stale or missing individual copy remains a failed comparison. |
| T0 | The local core ref below, including for partial runs. UI naming, editable, keymap, simplecase and the audit tests require the pinned editable and keymap commits in `~/phoenix_nest_mars`. Web checks need Node, npm, npx and the web lockfile. Stub e2e needs the browser inputs below. The path-map, JITC coverage, harness waits, guide coverage and mode table checks can run without the web tools. |
| Local T1 | One compatible case. An executable core and services directory, supplied by flags or environment, or the local core ref for either missing input. Supplied modem directories must contain the programs in `t1_inputs.MODEM_PROGRAMS` at the top level or under `bin`. Full and WID 0 runs also need the three m110d programs. Uncached builds need CMake, g++ and Make. Web cases need the T0 web tools, browser inputs and an existing `dist/index.html` with `--no-build`. |
| T1 exceptions | Power and tuner need no build inputs. Appendix A and WID 0 need only modem inputs. Station tables use only core resolution. `--use-running` skips local core and modem resolution. |
| Remote T1 | The configured `core_archive` must advertise `refs/heads/feat/appliance-core`. `do-compute list` must answer and an ondemand number must be free or provably recoverable by this worktree. Unknown owners stay busy. The runner checks again under its host lock. A whole T1 also checks local station-table prerequisites. |
| T2 | Both address variables, a matching checkout and manifest for each selected station, and one common service. The shared state checks cover kiosk, core, SIS, live110a, tables, identity, book, plan, PTT, audio and Har's park. Full T2 adds dummy, ALE, time sync, test drop, voice decoders, front end, storage, recordings and Munin decode. `--preflight-only` uses the shared checks. |
| T3 | The round-trip service context, both addresses, both deployments, npx and installed Playwright, a common service, shared T2 checks and both dummy confirmations before screen setup. |
| Menu 5, 6, 9, 10, matrix and steps | A clean menu checkout current with Saga main, matching deployments, a writable station lock, no engineering takeover or active round trip, functioning core and receive units and no leftover test service. Leading repair steps can replace or clean up state. Choice 5 runs T2. Choice 10 measures idle state. Choice 9, choice 6, the matrix and ordinary steps also run the pre-key read below. |
| Choice 6 and mode matrix | Valid selected modes, then any missing local T0 and remote T1 prerequisites unless `T6_NO_T0_T1` selects station work only. Both recheck station state under the lock before setup. |
| Named steps | Known step names. Leading `fresh-gangleri` or `fresh-har` exempts only the deployment being replaced. A leading fresh or scan cleanup skips the pre-key read of the old setup. Choice 6 and the matrix deploy later, so both deployments must match at entry. |
| Engineering | Valid choice, station and options. e1 through e14 check the named deployment, e15 checks both. All take the station lock. e7 through e15 check for an active round trip before takeover or recovery. e12 also checks key room without waiting. e16 needs the local log comparison tool and a valid optional time delta, with no station takeover. |

The local core is `saga/feat/appliance-core` in the checkout used by
`tests/ci.py` (`CI_CORE_REPO`, normally `~/phoenix_nest_mars`). Fetch the branch there
if the ref is absent. The separate UI checkout must contain the commits recorded
in `docs/ui-review/{editable,keymap}.json`. If `GALE_CHROME` is set it must be
executable. An existing web dependency tree must include Playwright. An absent
tree or browser cache can be installed after preflight.

### Local scratch on saga

Before launching local children, `gate`, `run`, `preflight` and `scripts/test-menu.sh`
create `$CLAUDE_JOB_DIR/tmp` when the job directory is set, otherwise
`<checkout>/.t/tmp`. They override inherited `TMPDIR`, `TMP` and `TEMP` with that
directory. A path resolving to or below `/tmp`, `/var/tmp` or `/dev/shm` is
refused with exit 2, including through symlinks. Remote T1 uses its host's scratch.

Each unit file gets a private subdirectory under the same root, accessed through
a short Linux `/proc` alias. Keep test copies and builds under the checkout or job
scratch. For Unix sockets that exceed the 107-byte pathname limit, use a private
directory under `$XDG_RUNTIME_DIR` and remove it when the fixture closes.

### Unit builds

The `preflight` command checks selected test files, explicit external programs,
build tools and the local core ref when needed. It accepts a fresh checkout
without built programs. After those checks, `run` and `gate` build the programs
required by the remaining units once per plan, before starting either worker.
Reused passes and units without binary requirements add no build work.

The harness runs CMake for just the targets in the selected tests' requirements.
It reuses `build/` and `local/modem-build/obj/`, installing the modem programs
into `local/modem-build/bin/`. It calls `scripts/rehearse_sis.sh --build-only`
with the local CI core repository and `saga/feat/appliance-core` for the rehearsal
pair. Set `GALE_JOBS` to control build parallelism.

A failed build reports **FAIL** (exit 1) with the path to
`local/test-results/harness/unit-build-*.log` and its first and last lines.
After a successful build, the harness checks every required executable again.
A missing or non-executable program, including the node used by
`test_arq_ctl.Pair.test_remote_sis`, gives **REFUSED** (exit 2) before any test
can skip for that missing program.

| Target | Programs and lookup |
|---|---|
| `unit:5066` | `s5066-node` and `s5066-channel` under `S5066_BUILD` or `build/` for ARQ, plus the node and channel used by the SIS tests (`S5066_NODE`, `S5066_CHANNEL` or `build/`). Also `ale-link`, `ale-rx`, `m110_lan`, `m110a_rx` and the rehearsal pair below. The first two default to `build/`, the modem programs to `local/modem-build/bin/`. Each accepts its uppercase environment override with hyphens replaced by underscores. |
| `unit:ale` | `ALE_LINK` or `build/ale-link`, and `ale-scan` under `GALE_TEST_BUILD` or `build/`. |
| `unit:radio`, `unit:scan-clock` | `ale-scan` in the test build. Scan-clock also needs `cat_audio_test` and `ale-rx`. |
| `unit:core-services` | `ale-scan` and `ale-engine` under `build/` and the terminal's `GALE_BUILD` if set, `appc_rx` and `appc_tx` in the test build, and the rehearsal pair. |
| `unit:m110-modem-*` | CMake, g++, Make, CTest, NumPy and SciPy before the shared build. |

The rehearsal pair is `appliance-core` and `m110a_tx_file` under
`GALE_REHEARSE_BUILD` (default `~/.cache/greybeard-ale/rehearse`), individually
overridable with `GALE_REHEARSE_CORE` and `GALE_M110A_TX_FILE`.

### Station preflight and waits

`tools/station_read.py --deploy` compares the selected checkouts against HEAD
and runs the T2 manifest verifier concurrently. A mismatch or unreadable
deployment names the station. Use menu choice 2 to refresh both, or choice 3
for Gangleri and 4 for Har.

The station steps of choice 6 and `harness.py run choice6 --stations` start with `prekey` (tools/prekey_check.py): a read-only check of a few
seconds per station. Each core answers on its line API, accepts its installed service tables (`--check-services`) and
passes the T2 preflight (T3's own checks, `agent_walk.py t2 --preflight-only`). A station that fails stops the run before
scan cleanup or any setup, and the output names the station and the check.


Two locks, apart (Alex, 2026-12-11). Saga's bench tiers, T0 and T1, take the test slot (`tools/test_slot.py`): a
run holds it from start to end when any bench target needs it, and everything it starts inherits it. Station legs (the
st: targets, `scripts/test-menu.sh steps` and choice 6's station part) take only the station lock,
`~/t9-station.lock`, and never wait on the test slot, so a bench run never holds up air time. Choice 6 reuses passes for the exact
clean tree before taking the station lock. It runs missing T0 locally under the test slot and missing T1 remotely
with a local station-table check that takes no slot. The summary is `local/test-results/harness/last.json` and `last.txt`.

An unusable slot or queue path refuses before work. A blocked test slot, queue, station lock, port lock, build lock or results lock reports
the resource and elapsed time at least once a minute. Remote T1 reports long waits
for the host lock, startup, setup, execution and shutdown the same way.

## Last run by mode

[The mode table](mode-table.md) shows the latest check for each mode and direction.
Its [JSONL source](mode-table.jsonl) keeps one object per row.
A is Gangleri or stand A. B is Har or stand B. The radio pair identifies which
ran the test. The direction follows the initiating send, including its receipt
checks. A self-receive test updates only `self`. A plain 110A mode is non-ARQ.
The prefix `ARQ` names a 5066 check. A voice send updates the codec and its
transmit mode. The bundled Appendix D modem offers 3 kHz. Wider signals share
one exclusion per direction for the current SSB pair, citing measurement #131.

```sh
python3 -I tools/mode_table.py print
python3 -I tools/mode_table.py import path/to/seed.json
python3 -I tools/mode_table.py import path/to/seed-v2.tsv
python3 -I tools/mode_table.py sync
python3 -I tools/harness.py run t0:mode-table
```

Use `sync` after adding a mode. It adds missing rows without changing existing
results. Every tracked table write regenerates the Markdown. T0 checks coverage and compares
the generated Markdown byte for byte without repairing either file.
The historical TSV import retains `core_evidence` and reports modes unique to
each source. A NEVER SENT entry marks both on-air directions as NOT RUN
unless a dated result exists. Import also takes a JSON array
with the table's field names. Each result needs an ISO UTC timestamp ending in
`Z`, both commit hashes, a radio pair and a `path:line` citation. Set `cause`
to null for PASS and to the recorded reason for FAIL or LINK QUALITY (#190).
Only a strictly newer timestamp replaces a result. Skipped modes retain their
previous result.

### Reviewing silent payload failures (#190)

During the matrix, a keyed send with a missing decode and an empty receiver
window can count as LINK QUALITY when the same waveform appeared earlier
in the run and the logged modem process stayed alive through the window.
An unproved miss stays FAIL. The matrix does not retry it automatically.

Preview a review from the runner checkout that holds the original citations.

```sh
python3 -I tools/link_quality.py rejudge --since 2026-12-14T00:00:00Z --exclude D8S,D8M,D8L
```

The default is `--dry-run`. Add `--apply` to update the JSONL and Markdown.
Use bare mode names in the exclusion list. The q10 D8 through D12 failures
remain on hold pending a decoder check for each WID. Review needs the
original local sender marks and window, plus earlier and later bursts of
the same waveform in one receiver decoder run. Older citations lacking
that evidence stay FAIL. Review preserves the test time and citation.

Station legs read the sending station's deploy manifest. T1 uses the resolved
core revision. For a supplied binary without revision metadata, set
`GALE_CORE_COMMIT` to its source hash. Modem-only loopback uses no core, so
its core field is null. The harness saves masked verdicts under
`local/test-results/modes/`. Ordinary `harness.py run` and standalone mode
checks update the tracked JSONL and Markdown in the runner checkout.
The change is visible to Git and can affect clean-tree pass reuse. The menu
accepts an unstaged table update if it passes validation.

`harness.py gate` (including `--remote`) and `harness.py run --no-table`
append results to the ignored `local/test-results/modes/rows.jsonl` instead.
This keeps the landing worktree clean. A candidate commit may never reach
main, and its cited logs disappear when the worktree is removed.

### Publishing a run

After a run that updated the tracked table, the runner calls `python3 -I tools/mode_table.py publish`.
It reads only the tracked JSONL as input, fetches saga/main and creates a separate worktree under `.claude/worktrees`.
It combines both tables by mode and direction, keeps the newest UTC result,
and pushes only the two table files on a new `table/<UTC stamp>` branch.
After a successful push, it restores only `docs/mode-table.jsonl` and
`docs/mode-table.md` to the runner’s `HEAD` in both the index and working tree.
It reports the number of rows added or updated relative to `saga/main`,
the branch, the commit and confirmation that the table was restored.
If the push fails, it exits non-zero and leaves both files intact for a retry.
A dated result beats an undated placeholder. Equal timestamps keep the
destination row.

The landing coordinator configures the `modetable` merge driver named in
`.gitattributes` once per repository.

```sh
git config merge.modetable.driver 'python3 -I tools/mode_table.py merge %O %A %B'
```

The driver writes the union of the three JSONL inputs to the current side
(`%A`). If concurrent updates conflict in Markdown, regenerate it with
`python3 -I tools/mode_table.py sync` after resolving the JSONL, then stage
both files. The coordinator gates the table branch with
`python3 -I tools/harness.py gate --base saga/main` (selects `t0:mode-table`)
and merges the passing branch with `git merge --no-ff`.

## Station targets

Station targets require `--stations` and saga main. The harness sends consecutive steps to
`scripts/test-menu.sh steps` in one call under the station lock. The menu enforces prerequisites
within that call. Full menu choice 6 also gates station work on T0 and T1.

From T3 onward, both menu paths log a failed step by name, mark a HARNESS step known broken,
and run `station_read.py --in-run` after either FAIL or HARNESS. Independent legs continue if
the stations still match the deployed state. A failed state check or station refusal stops the
sequence. Cleanup turns off EMCON, ALE answers and grants and releases WWV on exit. The harness
keeps the station verdict because retrying a single step after cleanup would lose the original
setup and any evidence from that run's ALE call.

## Path map

`select` maps each changed path to the targets whose `paths` globs match it, plus the files a target runs (a unit
target's `tests/test_X.py` also maps `tools/X.py`). A path in `no_tests` (roadmap, other plans, results, docs not mapped
elsewhere) runs nothing. A match in `run_everything`, such as `tools/harness.py`, selects `t0`, `t1` and every
target of kind `unit`. The harness batches independent units for parallel execution. An unmapped path
adds `t0` and `t1` while keeping units selected by other paths. Both cases add `choice6` only with
`--stations`.
The `t0:path-map` check lists every tracked path without a target or an entry in either manifest list and fails
once if it finds any. A broad check alone does not cover a path. `gate` runs what `select` picks. A change merges when
`gate --base saga/main` exits 0 (ROADMAP, Landing order, Alex 2026-12-11).

For vendored trees with C++ tests or top-level CMake test registrations, every path mapped to a T1 target
also needs a unit target. This catches changes that would otherwise run only the appliance integration cases.

## Core installer

`python3 -I tools/harness.py run unit:install-core` runs the four class groups from
`tests/test_install_core.py`. Each target passes its `classes` to unittest and shares the
declared paths of `unit:core-services` through `paths_from`. The `core-services` component
includes all four groups. The harness tests check that each class runs exactly once.

## Vendored M110 modem

`python3 -I tools/harness.py run unit:m110-modem` runs four unit targets together. Each can also run alone.
The first process builds Release in a fresh batch directory under `TMPDIR`. The others wait for that build,
then run CTest with separate logs. LAN cases run serially and the other groups run at lower CPU priority
to protect carrier timing. Install NumPy and SciPy for the harness Python interpreter. Each group checks
its registered case count before running so a missing dependency cannot silently reduce coverage.

| Target | Cases | Tests |
|---|---:|---|
| `unit:m110-modem-rx` | 15 | `test_appd_preamble`, `test_serial_acquisition`, `test_sample_source`, `test_iq_file_source`, `test_iq_loopback`, `test_late_start`, `test_signal_end`, `test_block_gate`, `test_grid_step`, `test_dfe_context`, `test_multipath_acq`, `test_preamble_frames`, `test_table_xi_modes`, `hfchansim_freq_tones`, `hfchansim_freq_loopback` |
| `unit:m110-modem-tx` | 15 | `test_modem_tx`, `harris_tx_loopback`, `tx_loopback_rrc`, `tx_loopback_rrc_4800S`, `tx_loopback_rect`, `tx_loopback_lengths`, `tx_loopback_drift`, `rx_end_fade`, `tx_noise_gate`, `server_output_dir`, `appd_interop_quick`, `harris_melpe_scorer`, `test_melp_synth`, `melp_synth_cli`, `test_stanag4591_tables` |
| `unit:m110-modem-m75` | 9 | `test_m75`, `m75_fading_check`, `m75_awgn`, `m75_watterson_poor`, `m75_iq`, `m75_iq_lowsnr`, `m75_4415_awgn`, `m75_4415_doppler`, `m75_4415_interference` |
| `unit:m110-modem-lan` | 6 | `test_appa_proto`, `appa_rx_block_errors`, `appa_lan_dte`, `appa_rx_stream`, `appa_lan_75`, `appa_lan_110d` |

`rx_reencode_window` exceeded the harness’s 900-second unit budget including the build, even when
started immediately after compilation. It remains available separately in the modem’s CTest suite.

The checkout has metadata only in `release/examples/refrence_pcm`. These 15 cases require the missing
MS-DMT `tx_*.pcm` recordings and are absent from the selection in `tools/m110_modem.py`.

- `test_preamble_countdown`, `test_mode_detect`, `test_decode_quality`, `iq_frontend_vs_scipy`
- `iq_600S_auto_15dB_p15Hz_lead2.3`, `iq_600S_10dB_m15Hz_lead0.01`, `iq_150S_auto_6dB_m15Hz_lead0.7`,
  `iq_1200S_auto_12dB_p10Hz_lead1.1_stdin`, `iq_600L_auto_10dB_m7.6Hz_lead3.05`,
  `iq_2400L_auto_20dB_p15Hz_lead0.5`, `iq_300S_ppm_7MHz`
- `iq_sweep_mistune`, `iq_sweep_snr`, `iq_sweep_snr_1200S`, `iq_sweep_start`
