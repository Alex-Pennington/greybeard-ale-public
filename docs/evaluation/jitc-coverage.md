# JITC ALE coverage for MIL-STD-188-141B

This inventory covers the procedures identified in this checkout. The full JITC
Appendix C is absent. **GAP** means there is no verified mapping. The four
unnumbered cases need their subtest numbers checked against the original.

| Subtest / step or case | Observation | Harness evidence |
|---|---|---|
| 35 / 5 | Protocols, individual call, both operators see `up` (A.5.5.3.4) | T1 `tools/agent_walk.py::run_ale_case`, station `tools/ale_leg.py::after_grant`, stub `apps/gale-web/src/screens/main/link.test.tsx` |
| 35 / 6 | Manual release, both operators see `ended` (A.5.5.3.5) | T1 `tools/agent_walk.py::run_ale_case`, station `tools/ale_leg.py::after_grant`, stub `apps/gale-web/src/screens/main/link.test.tsx` |
| Scan | Ten channels at both 2 and 5 channels per second | Partial (offline) — `tests/test_ale_scan_source.py::Source.test_jitc_ten_channel_scan`, `tests/control_socket_test.cpp::cue`, `tests/test_gale_rx.py::ScanCue.test_jitc_scan_release` |
| Group call | Each response in its assigned slot | GAP |
| AllCall | Reception without a keyed response | GAP |
| AnyCall | Slotted responses | GAP |

[The link analysis](../ale-link.md) relates Table B-1 references 135 and 136 to
Table C-35.1. Steps 5 and 6 provide the observation points. The result column
does not specify an alert, and the table lists 135 under step 16. These are
partial checks of Subtest 35. Both harness paths use `main_link_check` to
compare MAIN with the core. The stub checks display behavior only.

## Scan (unnumbered)

The [scan plan](../live-receive-plan.md) cites the JITC ten-channel runs.
The observations below use Appendix A where the checkout lacks JITC step text.

- **Scan at 2 and 5 channels/s** (A.4.2.1, Table A-XV). `test_jitc_ten_channel_scan`
  runs ale-scan on silent IQ with one channel per window. It checks each visit
  in plan order through two cycles, including wraparound. The expected dwell
  and cycle are 500 ms and 5 s at 2 channels/s, 200 ms and 2 s at 5 channels/s.
- **Stop on a call to self** (A.5.5.3.2). `cue` checks the scanner's decoded
  TO word against the first own address word, including padding, and rejects
  another address and a different preamble. `test_jitc_scan_release` starts
  with a matched cue and checks the controller orders a hold on that channel.
- **Resume** (Table A-XV, A.5.5.3.5). `test_jitc_scan_release` checks both
  rates. An unanswered cue expires after Twce (two cycles). An answer keeps
  the hold past Twce until the link claim ends. In `tests/test_gale_rx.py`,
  `ScanCue.test_a_call_heard_moves_the_transceiver_answers_and_resumes` and
  `ScanCue.test_no_call_to_this_station_ends_after_twce` check release at the
  scanner stub and return to the schedule.

Replay measures sample time. A station run is still needed for tuning and
settling time, signal acquisition within the dwell, and continuous operation
from a received call through the next physical tune. The CAT audio plan
refuses 5 channels/s because 200 ms cannot hold a full word.

## Remaining call procedures

The [stage 4 roadmap](../../ROADMAP.md) lists the three call procedures.
Refusing a call does not demonstrate the specified response.

Run `python3 -I tests/test_jitc_coverage.py` at T0 after changing a citation or mapping.
