# Idle CPU notice

The kiosk shows **High CPU while idle** and the process name while a notice is active. The notice
clears after the next qualifying low-CPU intervals. The minute sampler reads CPU counters and
writes a local status record with the process name and timestamp.

## Station settings

Set the policy in `~/.config/greybeard-ale/idle-cpu.json` for the user running the health sampler.
Each station has its own policy. Put that station's file in its bare set as
`health/idle-cpu.json` before the next fresh deployment. With the file absent, ordinary
health sampling continues and the notice is unavailable.

| Key | Meaning |
| --- | --- |
| `quiet_cpu_pct` | Measured quiet baseline as a percentage of all CPUs |
| `excess_cpu_pct` | Headroom above that baseline, in percentage points |
| `process_cpu_pct` | Minimum aggregate usage outside the expected roles, as a percentage of one CPU |
| `hold_s` | Required seconds of eligible high samples for the same process name and unit |
| `clear_s` | Required seconds of eligible low samples to clear |
| `expected_units` | Exact unit names for dedicated station processes |
| `expected_names` | Optional exact process names for expected workloads outside dedicated units |
| `controller_socket` | Station controller's local control socket |
| `key_socket` | Local gale-key control socket on stations where gale-key can key |
| `test_units` | System services that run a station test on this station |

A sample is high when the aggregate CPU outside expected roles exceeds its floor or when
machine CPU, after deducting mover CPU, reaches the quiet baseline plus headroom. The busiest
process outside expected roles is named when that floor is exceeded. For excess machine load
alone the busiest measured process is named.

The December 4 export gave 31 quiet samples on the one station that then scanned, with median 31.5% and
peak 34.7%, and 59 on the other, with median 5.3% and peak 5.6%. The busiest process
classified as system or other peaked at 1.72% and 0.18% of one CPU respectively.
The aggregate of those roles peaked at 2.36% and 0.18%. Both stations scan since 2026-12-05, when the second
station got its own receiver, so its quiet load changed: its policy is now 21% plus six points,
measured from its samples since 00:00Z on 2026-12-06 (10th percentile 21.0%, median 24.0% of all CPUs). The
other station's initial calibration stays at 30% plus six points. A starting process floor of 15% of one CPU, a three-minute hold and a two-minute
clear separate the observed quiet distribution from a sustained CPU load. The export had no
sustained anomaly to measure sensitivity against. These values belong in station settings.

A send, batch decode or station test invalidates the interval. The monitor uses start counters
as well as active state, so an operation that finishes between snapshots still counts.
Missing activity evidence, a restarted activity source, or a sampling gap over two minutes
breaks the streak toward raising. While a notice shows, any of these intervals keeps the notice and
pauses its clear count, neither adding to it nor resetting it. Alex, 2026-12-05: "Activity pauses the
count but doesn't wipe a notice already showing. It clears only after 2 quiet low-CPU minutes. A
runaway process stays visible through decodes." The controller identifies flush intervals. In those intervals the sampler
deducts the mover's attributed CPU, including completed flushes, from the machine total and continues measuring other
processes. Station settings should identify dedicated units narrowly so unrelated workloads
within a shared unit still count.

## Walks

Use `python3 tools/agent_walk.py t1 --idle-cpu` on the development host. It uses the real
sampler, station controller, core and kiosk with a bounded local load. The bench's short
sample cadence and dwell settings keep this check under a minute.

Choice 10 of scripts/test-menu.sh (Alex, 2026-12-06: "Idle CPU check on its own"; choice 6 no longer runs it)
walks both station kiosks. It refuses while a round trip runs, turns EMCON, ALE answers and standing grants
off on both stations, then uses the
deployed sampler and reads the station policy, runs one low-priority CPU probe per station
in turn, verifies the notice in the core and on screen, stops the probe, then checks
that a fresh sample clears the notice. The step sends no traffic and changes no policy.
