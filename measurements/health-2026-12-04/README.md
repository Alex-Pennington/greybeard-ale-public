# Station health export, 2026-12-04 (issue #130)

A sanitized export of each station's health sampler (`tools/health_sample.py`, one sample a minute), with labeled
activity intervals, for the idle-CPU notice's baseline. Station 1 has 6 CPUs, station 2 has 8. Made by
`tools/health_export.py` from the existing logs; no station test was run and nothing was changed on a station.

| file | holds |
|---|---|
| `station-1.jsonl`, `station-2.jsonl` | one line per sample, UTC order |
| `intervals.json` | `{"station-1": [...], "station-2": [...]}`, each `{start_utc, end_utc, kind, count?}` |
| `roles.json` | `{"procs": {id: role}, "units": {id: role}}` |

## Time range

| station | first sample | last sample | samples |
|---|---|---|---|
| 1 | 2026-12-04T10:48:03Z | 2026-12-04T14:23:04Z | 216 |
| 2 | 2026-12-04T09:23:07Z | 2026-12-04T14:23:05Z | 212 |

Station 1's sampler log begins at its install by `--fresh` (10:47Z). The first sample of each log has no deltas and is
left out. There are no gaps over a minute.

## Sample fields

- `t`: end of the sample interval, UTC; `dur_s`: the interval's length in seconds.
- `ncpu`: CPU count. `cpu_s`: CPU seconds the whole machine used in the interval (`cpu_pct` is that over
  `ncpu * dur_s`, so 100 is every CPU busy). `load`: the 1, 5 and 15 minute load averages.
- `pkg_temp_c`: the CPU package temperature, degrees C.
- `procs`: `{id, cpu_s}` per process id. Entries under 0.05 CPU-s are dropped, so the ids do not sum to `cpu_s`.
  Processes with one name are summed.
- `units`: `{id, cpu_s, gone_s}` per systemd unit id: the unit's cgroup CPU seconds, and the part of it spent by
  processes that started and ended inside the interval (which the per-process list cannot see). A unit's cgroup
  includes its processes, so unit and process seconds are two views of the same CPU, not additive.
- `overlap`: the interval kinds that overlap `[t - dur_s, t]`. Empty means idle.

## Ids

Each distinct process name and unit name has an id (`p01`.., `u01`..), the same id on both stations; ids are stable
within this export only. Digits in login-session scopes, browser scopes and kernel worker names are folded first, so
those are one id each. `roles.json` gives each id a coarse role: `receive`, `modem`, `scan`, `radio-audio` (radio
driver, audio transport), `core`, `controller` (the station controller), `keying`, `kiosk-browser`, `sampler`,
`batch-decode` (the decode unit; its processes keep their own roles, `modem` or `receive`), `system`, `other`
(remote tools, test tooling, login sessions). The name map is not published. Host names, users, paths, command lines,
PIDs, calls, frequencies, addresses, serials, channel labels and any message or recording content are not in the files.

## Intervals

| kind | source | pairing |
|---|---|---|
| `send` | station controller's `send-ordered` to `send-done` (both stations); station 2 also its keying records (`unit-keys.jsonl`, which the controller keeps for the last hour), joined when within 90 s of each other (`count` = keys) and added only where no send event covers them | |
| `recording_move` | controller `buffer-flush-start` to `buffer-flush-ended` | |
| `batch_decode` | controller `decode-start` to `decode-done`; an unclosed start ends at the next start (cap 10 min) | |
| `station_test_run` | choice 6 run log: start is the time in the file name, end is the file's last write | |

Station 1's send spans come from the station controller's own event log (`send-ordered`/`send-done`, the time the
send was ordered to when it finished, including key-up, play and key-down). Its key log (gale-key's `keylog.jsonl`)
is not readable by the station user and was not read by any other route. gale-key's status over its socket gives
only an hourly key count, no key times, and the core's line API was not queried. So station 1's send spans are
send-order to send-done, a little wider than the keyed time; station 2's are the same, plus its key records.

## What idle means here

An idle sample is one with an empty `overlap`: no labeled interval touches its minute. By that rule no sample in
this day is idle: the controller flushes the recording buffer about every minute (`recording_move`, 1 to 20 s), and
test runs cover most of the rest. Counting a recording move as routine, the quiet samples (no send, batch decode or
station test run overlapping, only `recording_move`) are the baseline: station 1 has 31 (12:43-12:57Z, 14:08-14:23Z),
station 2 has 59 (in the spans 11:16-11:23Z, 12:28-12:57Z and 14:02-14:23Z, less one minute a send overlaps). Select them with
`set(overlap) <= {"recording_move"}`.

Read the baseline from `cpu_pct` of those samples. Station 2 holds steady near 5.3 % of 8 CPUs. Station 1 holds near
30 % of 6 CPUs, about 1.8 CPUs, roughly 44 CPU-s a minute in one receive process (`receive` role) and 27 in the
scanner (`scan`), with the audio transport (`radio-audio`) near 16 and the core near 7.

## Interval counts (clipped to each station's sample range)

| kind | station 1 | station 2 |
|---|---|---|
| send | 35 | 97 |
| batch_decode | 72 | 72 |
| recording_move | 219 | 304 |
| station_test_run | 3 | 4 |

Station test runs overlap most of the day; station 1's samples start after the earlier ones.
