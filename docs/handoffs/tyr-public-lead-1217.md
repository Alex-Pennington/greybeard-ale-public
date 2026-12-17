# Handoff: greybeard-ale-public lead, 2026-12-17

From `tyr-ale-public-lead-installer-1217-1123`, which started in the private greybeard-ale
checkout and could not move its start folder. Alex chose a successor started in this repo
("Hand off after the run").

## Your standing

- Alex, 2026-12-17: "the greybeard-ale-public repo is now under your lead".
- Alex, same day: "nothing is going back to the private repo we're only working on public from
  t6 green and forward." No sync branches into private, no asks to the private lead to merge
  public changes.
- Public `main` changes land by pull request. A merge needs Alex's explicit word in the dialog.
- mars-suite (public) holds the user install path: `install/build.sh`, `install/pins`,
  `install/README.md`, `docs/install-report.md` and the root README's install and bug-report
  steps. Its `saga` remote mirrors to GitHub; merge `--no-ff` and push `saga`.
- Another agent works on the user hardware walks (`docs/user-hardware-walks.md`,
  `tools/walk_collect.py`, `tools/radio_walk.py`, `tools/eng_gates.py`). Do not touch its files.
- Alex, 2026-12-17, relayed by an envoy: stop using KC9NYM, a test address, in any config, test,
  installer or doc. None of this session's work used it.

## Done

- #93 filed; plan `docs/proposals/93-member-radio-install.md` merged (PR #94), with Alex's
  rulings in its section 6.
- Radio-side installer `tools/radio_install.py`, its tests (44) and `docs/radio-install.md`
  merged (PR #97), after an adversarial review whose findings were fixed.
- mars-suite PR #42 merged: `build.sh --radio MODEL --ptt-line rts|dtr`, `--radio-list`, pin
  greybeard-ale-public c58a18f. Bare-box run on fresh Ubuntu 24.04.5, 4 cores, 8 GB: plain run
  exit 0 in 1035 s; `--radio ft897d` with no radio stopped at the radio step (installer exit 3,
  nothing changed). Not yet run on a real radio.
- mars-suite #41 (multiple SDRs and radios, later, through the STANAG standards).

## Open

- The radio step has not run on a real radio. Our stations stay on their own scripts: moving
  them onto the installer is deferred by Alex until the T6 work is green.
- Step headers in `build.sh` still count "/10" when step 11 runs (noted in mars-suite PR #42).
- mars-suite #29-#38: install fixes owned by the component repos (the core installer's
  unlimited `-j`, the stand-in steps in `build.sh`, and others).
- Open public PR #84 (power primitive roadmap) is not this session's; it was left alone.
- Droplet ondemand-6 expires on its own 3 h limit. Alex: let a droplet run at least an hour;
  never destroy one early.
