# JITC ALE coverage for MIL-STD-188-141B

This inventory covers the procedures identified in this checkout. The full JITC
Appendix C is absent. **GAP** means there is no verified mapping. The four
unnumbered cases need their subtest numbers checked against the original.

| Subtest / step or case | Observation | Harness evidence |
|---|---|---|
| 35 / 5 | Protocols, individual call, both operators see `up` (A.5.5.3.4) | T1 `tools/agent_walk.py::run_ale_case`, station `tools/ale_leg.py::after_grant`, stub `apps/gale-web/src/screens/main/link.test.tsx` |
| 35 / 6 | Manual release, both operators see `ended` (A.5.5.3.5) | T1 `tools/agent_walk.py::run_ale_case`, station `tools/ale_leg.py::after_grant`, stub `apps/gale-web/src/screens/main/link.test.tsx` |
| Scan | Ten channels at both 2 and 5 channels per second | GAP |
| Group call | Each response in its assigned slot | GAP |
| AllCall | Reception without a keyed response | GAP |
| AnyCall | Slotted responses | GAP |

[The link analysis](../ale-link.md) relates Table B-1 references 135 and 136 to
Table C-35.1. Steps 5 and 6 provide the observation points. The result column
does not specify an alert, and the table lists 135 under step 16. These are
partial checks of Subtest 35. Both harness paths use `main_link_check` to
compare MAIN with the core. The stub checks display behavior only.

The [scan plan](../live-receive-plan.md) describes the two rates. The
[stage 4 roadmap](../../ROADMAP.md) lists the three call procedures.
Refusing a call does not demonstrate the specified response.

Run `python3 -I tests/test_jitc_coverage.py` at T0 after changing a citation or mapping.
