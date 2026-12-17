# MSC roadmap

**This file is the roadmap.** It is the one roadmap for MARSCOMAP as an operator appliance, and every
session, from any repo, reads it first and works only from it. It lives at the root of greybeard-ale
`main`:

- on saga: `git --git-dir=/opt/repos/greybeard-ale.git show main:ROADMAP.md`
- from any host with `gh`: `gh api repos/Alex-Pennington/greybeard-ale/contents/ROADMAP.md -H 'Accept: application/vnd.github.raw'`
- in a browser: https://github.com/Alex-Pennington/greybeard-ale/blob/main/ROADMAP.md

Until 2026-11-29 the roadmap was GitHub issue #18: its body held the plan and its comments held the
record. Both are here in full and unchanged, apart from the depth of headings inside the record. The
plan was version 2.19 then; it is now version 2.20, below. The record follows it in date order. Where either says "#18" or "this
issue", it means this file.

**Change the roadmap by editing this file on main.** Do not add comments to issue #18; it only
points here. Do not keep a copy of this file elsewhere.

## Landing order (Alex, 2026-12-07)

Alex ruled the landing order for all remaining work on 2026-12-07. Codex is out for good. Tyr lands everything; nothing
is deferred. Develop on private greybeard-ale only, and snapshot to public. Choice 6 runs after each landing.

"Choice 6 runs after each landing" is superseded (Alex, 2026-12-10). His words: "now we're working on the harness more
than the appliance" and "this is an evolving test that can't be allowed to balloon into something that prevents project
progress". Asked "Run the project the way I just laid out: fast checks gate each landing, and the full test 6 runs daily
and at milestones?", he chose "Yes, go with it". The plan's wording below is Tyr's; the choice is his.

- Each landing gates on the fast checks only: T0 and T1, on saga, with no station. *Superseded by Alex on 2026-12-11;
  see the next item.*
- 2026-12-11, one landing rule (Alex): asked "replace ROADMAP's Dec 10 line \"T0 and T1 gate each landing\" with: a
  change merges when `harness.py gate --base saga/main` exits 0; full T0+T1 and full choice 6 run daily and before a
  milestone; the `landing` system is renamed `daily`?", he chose "Yes, write it". The question's wording is Tyr's;
  the choice is his.
- The full choice 6 runs daily and before a milestone, not after each landing. It stays one command.
- A red from the full run is triaged the same day. A product bug blocks and is fixed. A harness bug has its step marked
  known broken and logged, the run goes on, and the fix waits for a small fixed slot.
- The full run has a time budget. A step that waits on something it is not testing is a defect in that step.
- Each issue is tested at the cheapest level that proves it: a stub test first, and a live leg only when the radio path
  itself is under test.
- Item 9 closes on what is proven, with the open items named.
- 2026-12-10, after item 9: Alex chose "Harness slot" (the harness bugs #202 and #203, each landing on T0 and T1) as the
  next work, and "Skip it": a scanner restart made by a test skips its opening WWV block; real operation keeps every
  WWV block. The option wording is Tyr's; the choices are his.
- 2026-12-10: after the harness slot, while stage 8 waits on #167, a burn-down batch of #164, #168, #170, #171, #174,
  #184, #185, #191 and #192, each landing on T0 and T1 (Alex chose "Burn them down"; option wording Tyr's).
- 2026-12-10, the station records check in --fresh: Alex asked "are we protecting it from ourselves?" (yes: the
  threat is our own deploy code), then chose "Guard the code": a T0 test fails any deploy change that reaches into
  the store outside its database folder; each run keeps a seconds-long count and size check; the per-run sha256 of
  the whole store is dropped. Option wording Tyr's.
  Corrected by Alex the same day: recordings are not station records. The protected item is the station records
  only. The deploy guard and the before-and-after check cover only the station records, named from the code (the
  core's database and whatever else is a record) in the allow-list code and its T0 test. Recordings get no per-run
  check and never count as a breach.
- 2026-12-10/11, one test slot on saga (Alex): three choice 6 runs were lost to the harness's own parallel work (19:44Z
  #202, 23:25Z port 5173, 00:17Z T0 timeout under three T1 runs); one thing at a time by judgement is not enough, so
  the harness enforces it. One lock covers T0, T1 and the station legs, held by a run from start to finish; it
  replaces or wraps the T1 ports lock and the T0 e2e lock. Runs wait in a fixed order: 1) a full choice 6, 2) a
  landing gate (T0+T1 on a branch about to land), 3) worker branch tests; a lower run never starts while a higher one
  waits. Nobody stops a run by hand to let another go first. Unit tests on touched files stay outside the slot. Done
  when two runs cannot share T0 or T1 on saga and a T0 test shows a lower run waiting while a higher one is queued.
  Built after the current choice 6 and the harness-eff landing, gated like any branch.
  *Split by Alex on 2026-12-11; see the next item.*
- 2026-12-11, two locks (Alex): "Split the test slot into two locks. Saga's T0 and T1 keep the test slot, because every
  collision it was built for was bench against bench (ports 5173/4173, 4100/4101 and saga's CPU). Station legs (st:*
  and choice 6) take only the station lock, /home/rayven/t9-station.lock, and never wait on the test slot. A bench run
  must never hold up air time."

1. Choice 6 trust: #164, #161, #158, #162. Close #159, #146 and public #2 (a copy of #154). Check #43 and #124, and
   close them if done.
   Then the service-address fixes (a station sends, receipts and acknowledges from the service's own address), after
   #164, #158, #161 and #162, with the two-service T1 stand moved to AMARS, AFMARS and ARS before landing, and choice 6
   after (Alex, 2026-12-07).
   Done 2026-12-08 (choice 6 green on 919b5608).
2. #134, Gangleri's private data folder permissions. Done 2026-12-08 (16e8d853; choice 6 green).
3. The older test faults: #10, #15, #29-#42, #60, #61. Done 2026-12-08 (all closed; with #175; choice 6 green on 0eb4d8f4).
4. UI review phases 2-4, with #166 languages: one core screen-profile row picks the profile and the language.
   Done 2026-12-08 (choice 6 green on c387d925, core b325135). #166 stays open for its second language, #165 at item 6.
5. Member bugs: #127, #121, #163, #118, #126. Done 2026-12-08 (choice 6 green on d735812d, core c4e9837).
6. UI phase 7, then #165: STE as a second language sheet beside standard English. Done 2026-12-09 (choice 6 green on f34ab31b, core 235ec9b).
7. #154, the follow-on channel, then #155, AQC-ALE. Done 2026-12-09 (choice 6 green on 6a7da7b8, core c2021a0).
8. #151, 110D two-way interop. Done 2026-12-09 (choice 6 green on 06fed23a, core e2c0b9d).
9. Also before stage 8: Done 2026-12-10 on what is proven (the new gate): #88, #23, #99, #103, #116, #147, #122/#123, #115
   closed on their records; the WWV clock wired in (merge 4eb92324, on at both stations via --fresh in f9f9633d,
   docs/wwv-clock.md). Open: #125 deferred; #111 built, its live leg waits for the radio reconfigure; #129 built as the
   primitive, the rest waits for the plan's approval; #190 waits for the on-air test; Mercury held; on-air MARS waits
   for the frequency allocation; #167 held.
   - #88, #23, #99, #103, #125, #116, #147, #122/#123, #111, #129. #111 held (Alex, 2026-12-09: "the station is not configured this way currently and will need a reconfigure hold"). #129: build the primitive only (Alex, 2026-12-09: "the plan has not been approved yet"). #111 then: build for today's setup (Alex, 2026-12-09, chose "Build for today's setup": one tuner interface over the LDG on the dummy load and a simulator; on-air ANT2 tuning waits for the reconfigure). #125 (Ground Zero) deferred (Alex, 2026-12-10: "ok let's wrap up the work you have done on ground 0 and defer it until phase 8.1").
     *Superseded in part 2026-12-14.* UPS plan approved as written. (audit docs/appliance-ready-done-when.md, row 2.18)
   - #115, the receive split to munin: turn it on and prove it.
   - The WWV clock: the work exists; find it and wire it into the whole appliance.
   - On-air MARS: its on-air step waits for a frequency allocation. Alex, 2026-12-09: "wait for the freq alloc".
     *Superseded 2026-12-14.* "parked and after 8 are the same thing" (moved to Parked). (audit docs/appliance-ready-done-when.md, Also record fixes)
   - Mercury send and receive. Held (Alex, 2026-12-09: "hold this as it bears an interop question"). Kept held (Alex, 2026-12-09, chose "Keep it held": no Mercury work until he raises it; stage 8 does not wait on it).
     *Superseded 2026-12-14.* "parked and after 8 are the same thing" (moved to Parked). (audit docs/appliance-ready-done-when.md, Also record fixes)
   - #167, agent help in the GUIDE screen: question and answer only for now, with the details settled near the final
     language and tutorial work. It supersedes D18's "AI-guided operator out" for help only, not for operating. Held, and stage 8 waits on it (Alex, 2026-12-09: "stays held and stage 8 waits on it. I will create this plan with another agent.").
     *Superseded in part 2026-12-14.* Ask (#167) is done; refine in use. (audit docs/appliance-ready-done-when.md, row 3.10)
     Since then, on #167 (the repo is github.com/Alex-Pennington/greybeard-guide-agent):
     - Alex, 2026-12-11, his task: "your task now is to set up a repo for #167 that an agent will answer questions from... this is my idea for having an agent answer questions. it should be able to see the screen and highlight things... plan this out, first."
     - Alex, 2026-12-11, in the question dialog with ymir-ale-issue-167-1211-2227. These are options he chose, not sentences he typed:
       - For whether the new repo is a separate GitHub repo that is the help agent's home, he chose "Separate repo (Recommended)".
       - For how the agent sees the screen, he chose "Read screen text (Recommended)": the screen's text and element ids, not screenshots.
       - For the plan, he chose "Yes, go ahead". For the credential, he chose "Subscription".
     - Alex, 2026-12-11, on who answers: "1 for now" (one help agent).
     - Alex, 2026-12-11, on where Claude Code runs: "3, and it could be API or subscription driven with almost no change, right". Option 3 was "Dev boxes only for now": Gangleri and Har, on the host.
     - Alex, 2026-12-11, on building the runner: "1 but you build it", then "using regular workers".
     - Alex, 2026-12-12, on making #167 testable at the kiosk: "yes, and coordinate with looper and don't stop".
     - Alex, 2026-12-12, in the same dialog, chose "Build both (Recommended)" for follow-ups and choices. For step-by-step walkthroughs he answered "1", the option "Later, with tutorials".
     - Alex, 2026-12-12, on the helpdesk plan, greybeard-guide-agent PR #1 (merged at f32ba2b): "continue coordinating with looper and" PR #1. His helpdesk decisions D1-D6 are recorded in greybeard-guide-agent docs/helpdesk/roadmap.md, section 2 (PR #1, f32ba2b).
     - Alex, 2026-12-12: "I will also add a curated document library alongside the source". For where, he chose "Folder in mars-suite".
10. Radio and timing faults: #131, #130, #97, #98, #114, #120.
    Moved before stage 8 (Alex, 2026-12-13: "item 11 and 12 move before stage 8").
11. Stage 9: the tutorials, against the final screens and both languages. For tutorials, Alex's #167 rulings are under item 9 (step-by-step walkthroughs: the option he chose, "Later, with tutorials").
    Moved before stage 8 (Alex, 2026-12-13: "item 11 and 12 move before stage 8").
    Asked whether the lesson text moves up too, Alex answered "2" (2026-12-13), the option "Scaffolding only": the task list, template and walk mapping before stage 8, and the lesson text after stage 8, as D2 says. The option wording is Tyr's; the choice is his.
12. Stage 8: on hold (Alex, 2026-12-11: "stage 8 is on hold untill i say the appliance is ready.").
    Alex, 2026-12-14: "at this point the audit is the roadmap thats its function". The stage 8 done-when is docs/appliance-ready-done-when.md (draft 4, Dec 14). (audit docs/appliance-ready-done-when.md, row The rule)
    - only the current radios (the FT-897D and FT-857 families), with more as testers provide them (#160);
    - #169, the Icom IC-746PRO: "It will land after the radio is available and the preliminary testing and
      characterization are complete" (Alex, 2026-12-07);
    - the full spool, with a stated minimum RAM;
    - #150, the inventory;
    - the image, first boot, install, and a rollback rehearsal.

After the roadmap: #132, #133, #149 VoIP, and public #8, the AA-30 (engineering kiosk).

All services are templates with different values. Tests that need several services use AMARS, AFMARS and ARS.

Alex's kiosk walk and the Har M4 check run in parallel.

## Where things stand, 2026-12-07 — *Superseded by the audit 2026-12-14.* (audit docs/appliance-ready-done-when.md, row Also record fixes)

The plan below holds every ruling made so far. **A session works from the plan alone; the record is
history, and a session reads it only to trace why.** When a ruling is made, the Owner writes it into
the plan in the same change that adds it to the record.

- **Stage 0:** done 2026-11-26.
- **Stage 1:** done 2026-11-28, closed by Alex (record, 2026-11-28 22:53Z).
- **Stage 2, the sweep:** done 2026-11-29, closed by Alex (record, 2026-11-29 13:50Z).
- **Stage 3, the screens on the real station, both stations:** done 2026-11-30, closed by Alex (record,
  2026-11-30 18:25Z).
- **Stage 4, modem work finished: the standard stack into the dummy load:** done 2026-12-03, all five done-when
  items met on air (choice 6 exit 0, 121 PASS, main 62ff47da, core 6a275dc), closed by Alex in the question dialog.
- **Stage 5, the station runs itself:** done 2026-12-04, closed by Alex in the question dialog. Choice 6 on main
  4253fa7e, core b435c9f: stage 5 passed both directions, Har as a radio head included (#119), and the EMCON step
  revoked every grant on both stations. The walked grants meet the grants part of the done-when. The run's one red,
  MELPe 2400 Har to Gangleri (5 bit errors on uncoded 2400V at 10.7 dB through dummy-load leakage), Alex ruled a pass:
  the link, not the code, with a note to test it on the air later (Later). Routing through a third station moved to
  alpha testing (beside the stages).
- **Stage 6, single-channel 3G ALE:** done 2026-12-04, its done-when met on air both ways (choice 6 exit 0, 216 PASS,
  main ead22d13, core 8213c1c), closed by Alex in the question dialog.
- **Stage 7, voice: MELPe and Codec2:** done 2026-12-04, its done-when met on air both ways with every profile (choice 6
  exit 0, main ead22d13, core 8213c1c), closed by Alex in the question dialog.
- **Beside the stages, 2026-12-07:**
  - *The operator screens review:* phases 0, 1 and 5 merged; phase 6 (the tester round) dropped; phases 2, 3, 4 and 7
    open. Phases 2 to 4 go with #166 at item 4 of the landing order, and phase 7 at item 6. Issue #139, the station
    walker reading screens by tag (design point 9): done, landed on main 7434e39b (2026-12-07).
  - *The idle-CPU notice:* built. Its check is choice 10 on the test menu, out of choice 6 (Alex, 2026-12-06: "Idle CPU
    check on its own"). Har's threshold is retuned for its scanner. Gangleri's quiet baseline is 28% plus six points,
    measured on 2026-12-07; choice 10 green on both stations. #158 (a --fresh deploy raises a false notice) and #162
    (the baseline does not follow a change in the station's steady load) are in work, in item 1. Its done-when is not
    met yet.
  - *The second station:* both stations' characterization exports are in `results/station-characterization/`
    (2026-12-05 and 2026-12-06): the transmit passband passes on both, and drive level fails on both (#137: the e10
    onset rule misses a flat top). Har's M4 check is still incomplete (WWV and noise). phoenix_nest_mars
    `feat/draws-station` is 3 commits off `feat/appliance-core`, not landed or closed.
  - *The operator work the core already serves:* the screens exist. Its done-when, Alex's walk at the kiosk, is not
    recorded as met. It comes before stage 8.
    *Superseded 2026-12-14.* Agent kiosk run accepted; stage 4 stays done. (audit docs/appliance-ready-done-when.md, row 3.9)
  - *Guide:* the gale-web draft guide pages and their tutorial copies are deleted (Alex, 2026-12-06: "Delete them",
    "Delete the 13 copies"); the dev stub serves the core's guide. The keys the core's pages lack are phoenix_nest_mars
    #39, and COMTRAFICSUM (AM 6 Net Plan Annex I) is phoenix_nest_mars #40.
  - *Main:* Group A landed on 2a23f25d (2026-12-07): the closed-issue and feature test gaps, #159, #146, and the
    m110b-appc re-encode test. Choice 6 on it failed twice at one step, MELPe 2400 Har to Gangleri, where the voice step
    needs a bit-exact clip on air (#164, in item 1). Before that, main 98fd2b5c had choice 6 green on every leg on both
    stations. Since 76b485c4: Codex's Group 3 (core #32,
    #39, #40 on `feat/appliance-core` 6b54977; #28, #33 and #9 verified already fixed), Group 4 (#43's step 0 opt-in
    and service guard), #153 items 2-4, #156, and m110b-appc brought in from greybeard-ale-public (public #3 and #4;
    Alex, 2026-12-07: "Bring public's changes in"). #153 is closed; its item 1 goes with #151.
  - *The 110B recordings:* m110b-appc decoded the 37 RapidM recordings (public #3): 23 of 30 labelled recordings decode
    clean with EOM on their first burst, and 23 of 37 are clean whole files (third_party/m110b-appc/docs/RESULTS.md).
  - *Now:* the landing order above, from item 1.
  - *Languages:* #166, operator words in more than one language, where one core screen-profile row picks the profile
    and the language (item 4); #165, STE (ASD-STE100) as a second language sheet beside standard English (item 6).
  - *Feature requests, now in the landing order:* #154, the follow-on channel, then #155, AQC-ALE (item 7); #151, 110D
    two-way interop (item 8); #147, LQA polling and channel choice by LQA, and #167, agent help in the GUIDE (item 9).
  - *Codex:* out for good (Alex, 2026-12-07). Tyr lands everything.
  - *Repositories:* development happens on private greybeard-ale only, and greybeard-ale-public is a snapshot of it.
    Public issues are copies titled "[#N]", with the private issue's number.
- **Pacing, to ration tokens (Alex, 2026-12-06):** "we need to plan pauses into the dev work so we can ration our token
  usage". He chose "Batch, then pause" in the question dialog. The option read: "Collect ready work, land it together
  once, run one choice 6, report, then stop until you say go. Fewer runs and turns."
- **Dev protocol:** until Alex says the platform is stable, Gangleri and Har are dev boxes, not
  production (record, 2026-11-28 21:08Z).
- **The second station:** Har is set up as an alpha dev host and uses the 857Draws unit as its radio.
  Its live RTP receive path, live 110A and the authorised channel check are built and run on boot.
  D17's open points are closed as built (section 6). The receivers are swapped (Alex, 2026-12-05: "the sdrs are
  swapped, go ahead"): Gangleri has the SDRplay RSPdx-R2, on input A, and Har the RSP2. Both bring-ups are done
  (#124, closed 2026-12-07).
- **Gear:** the RF gear of both stations is listed in `~/msc-handoff/rf-gear-inventory.md` on saga.
- **Rulings of 2026-11-30 (Alex):** single-channel 3G ALE is a stated goal (stage 6); MELPe and Codec2 voice are included (stage 7); the AI-guided operator is out, and the operator tutorials come last (stage 9). Section 6. For help only, not for operating, #167 supersedes that (Alex, 2026-12-07).
- **From the capability check of 2026-11-30 (v2.20):** the operator work the core already serves but no
  screen or stage uses (nets, duty, the monthly report, MSC stations, real radio families) as a block beside
  the stages, done before stage 8; and three more checks in stage 8's done-when.

---

# The plan, version 2.20

The one roadmap for MARSCOMAP as an operator appliance. **Every session reads this first, and works only from it.** Version 2.20 (2026-11-30, landed on Alex's word, record 2026-11-30 09:20Z) adds the appliance's on-air requirements by name (section 1.1), the test rules (section 4.1), single-channel 3G ALE (stage 6), voice with MELPe and Codec2 (stage 7), the release once the system is finished (stage 8), the operator tutorials last (stage 9), and the operator work the core already serves as a block beside the stages, all on Alex's rulings of 2026-11-30, and folds the record's rulings into the plan. Version 2.19, agreed with Alex 2026-11-26 and 27: rewritten after a design pass with him, then given the HF standards' layer names at his direction, from MIL-STD-187-721D and MIL-STD-188-141B Appendix D, which he supplied. It replaces the first roadmap, which was built on two misreadings of the design (below).

Evidence is cited as `file:line` at phoenix_nest_mars `feat/appliance-core` 62ab4d7 (paths under `src/appliance-core/`, marked **core**) and greybeard-ale main a23b49b (marked **ale**).

## 1. The design, in Alex's words

These eleven statements are the design of record. Where code or an older document disagrees, the code or document is wrong.

1. "'the core' serves two worlds." (The core refusing every amateur send was a misunderstanding.)
2. "the routing table is what prevents amature messages from being broadcast onto mars networks and viceversa, no more complicated than that, one routing table, one address list, a flag for amature or mars etc."
3. "this shold really promulgate thru the entire system... its one system. with one, two or more serices. i.e. Amature, SHARES, MARS, CFARS each with a logic table that tel the controler whats allowed, defauly modes etc."
4. On who tunes the radio: "one master controller, this seemses to be missing." Alex's ruling: gale-rx grows into it.
5. On who gets a radio when two services want it: "priority in the table".
6. "we should probably use network layer terminology to keep thi layers clear". Alex's ruling: the layers of MIL-STD-187-721D. He then supplied MIL-STD-188-141B, whose Appendix D (HF Radio Networking) is the topology this roadmap follows.
7. "as part of the design we need to accomadate the fact that we have more than one transeiver/receiver the 897 and the RSP2 at this time." Alex's ruling: one station controller over a table of radios.
8. "note any gaps in the design that could be filled by a nato standard. like link protocol that CP used udp and xml for for instance". Section 3.4.
9. On the radio's mode: "the mods can be sat by cat so it should b part of the ch setup" and "sideband DIG/U setting is done by the operator. all digital traffic is upperside band we jus tneed to set DIG mode on this trx".
10. On the link from the core to the station controller (D11): STANAG 5066 SIS from stage 1, with nothing added to it. "maybe we dont need the extra fiels."
11. On radio drivers, after reviewing the planner's recommendation of protocol families in the controller and one data file per radio: "that seem slike a good plan".

Station design v1.9 still holds where it does not conflict: no automated route between services; each send path has a test that refuses a cross-service item; one keying service; PTT on a hardware line; never VOX; never 0xBE; EMCON, the hourly cap and the 10-minute ID are kept. v1.9 was never committed anywhere. It exists only as messages relayed between sessions, so this section stands in for it until the two design documents of stage 1 exist.

*Superseded 2026-12-15 (#254): Alex, "I never gave the core an airtime cap. I never gave any agent an instruction to limit the amount of airtime the appliance can use ... They were unauthorized." The cap is removed.*

### 1.1 The appliance's on-air requirements

Recorded in greybeard-ale `docs/integration-plan.md` ("Over-the-air requirements") at Alex's request, and
until v2.20 only partly carried here. Each now has a stage.

| # | Requirement | Given | Stage |
|---|---|---|---|
| R1 | STANAG 5066 with ARQ, as the data link the message center sends through | Alex, 2026-11-23 | 4 |
| R2 | MIL-STD-188-110D Appendix A, the modem's LAN interface (`m110_lan`) | Alex, 2026-11-23 | 4 |
| R3 | Single-channel 3G ALE, MIL-STD-188-141 Appendix C (STANAG 4538, less FLSU) | Alex, 2026-11-23; restated as a stated goal 2026-11-30 | 6 |
| R4 | MIL-STD-188-110A and STANAG 4415 at 75 bps, transmit and receive, and 75 bps over the Appendix A link | Alex, 2026-11-24, from Steve (AAM400) | 4 |

The message handling standards (ACP 127 with US SUP-1, ACP 126, ACP 201, ACP 117) are built in the core and
apply in every service (record, 2026-11-29 22:03Z and 22:04Z): a service locks mode and cipher; message
format is not a service check, and a format that needs encipherment is excluded where the cipher is locked
to plaintext. Departures are written in the core's `docs/api.md` (for example, a bare VZCZC for a service
whose table assigns no channel designator, 2026-11-29 23:52Z).
PN cipher with public key; agencies side-load; Y warning on ARS; service named ARS. (audit docs/appliance-ready-done-when.md, row 6.8)

## 2. Architecture

**One system, any number of services.** A service (amateur, MARS, later SHARES, CFARS) is a name plus a logic table. The table is data. No program carries service rules in code, and no program accepts only "mars" or "amateur".

**The layers.** Every program, rule and change is named by its layer. The topology is MIL-STD-188-141B Appendix D, figure D-1: user traffic goes to a **networking controller**, which uses one or more **link controllers** (the ALE controller, the data modem and its controller), which use the radio. The layer names are those of MIL-STD-187-721D's "Functional hierarchy of an automated HF station", with the sublayer names of MIL-STD-188-141 and STANAG 5066.

| Layer | Holds | Standard | Our programs |
|---|---|---|---|
| Application | Message formats (ACP 127, ACP 126, plain), compose, the in-box, nets, machine mode, the operator's screens | 187-721D 4.14 | the core, gale-web |
| Transport | End-to-end delivery of a whole message: QSL receipts, the resend queue, duplicates | 141B D.5.2.5 (retransmission belongs here, not in the network layer) | the core |
| Network | The networking controller. The address list. Route selection, with the routing table. Link selection (which link controller carries the traffic). Message store and forward. Connectivity tracking (stations heard). Each service is one network, and the station never forwards between networks | 141B D.4.2, D.5.2 | the core |
| Data link | The link controllers. The ALE sublayer (calls, links, LQA measurement), the protection sublayer, the FEC sublayer. STANAG 5066's SIS, CAS and DTS. Frames and their ACKs. Channel selection, link establishment and termination, LQA reporting. Access to each radio: the claim, priority, the receive schedule, the station ID. The channel table and the radio table | 141B Appendix A, D.4.2.8; 187-721D 4.1 | the station controller, the scanner (ale-scan, ale-engine), ale-link, the 5066 node |
| Physical | The radios: today the FT-897D (transmit and receive: frequency and mode by CAT, PTT) and the RSP2 (receive only). The tuner and antennas, the ALE modem, the data modem | 187-721D figure; 188-110 | the station controller, gale-key, the tuner daemon, the modems |
| Network management | The service tables (the station's data fill), settings, station status (EMCON is the standard's "radio silence"), the root-held approvals | 141B D.4.4, D.5.2.7 | read by every layer |

**Two controllers, as in the standard.**

- The **networking controller** is the core's Network layer. It owns the address list and the routing table and decides where traffic goes: which network (service), which destination, which link controller.
- The **link controller** is the station controller (gale-rx). It owns every radio the station has and decides how and when: which radio, channel, mode, the claim on that radio, and whether the service's table allows the key. This is the master controller of statement 4.
- gale-key is Physical only: the PTT line, under the link controller.

**The interface between them** is the standard's (D.4.2.8), in three parts:

1. *Link control.* The networking controller asks for a link to a destination by its link-level address and asks for its release. The link controller reports success or failure and who is linked.
2. *Link quality reporting.* The link controller reports link quality per station. Channel numbers and frequencies stay below the interface: they are "relevant only to the link controller".
3. *Network messages.* A message goes down as two parts: the message itself, carried unopened, and control information (the link-level addressee, the service, and any requirement on the transmission). The link controller takes custody of what it accepts and answers at once; the result follows when the key is over.

**The wire is STANAG 5066 SIS, and nothing else (D11).** SIS is the only link from the core to the station controller in stage 1, with no field added to it.

- **The service is the listener.** The controller serves one local socket per service. The core connects to the socket of the message's service, so no field has to carry it.
- **The SAP keeps its Annex F meaning,** the application. Operator sends bind SAP 13 and automatic sends SAP 14, from the range Annex F leaves for arbitrary use.
- **Local sockets, not TCP.** The controller accepts SIS only from the core's unit, and that check cannot be made on a TCP port. SIS framing is unchanged; the transport is the written departure.
- **The channel is the controller's choice** (D.4.2.8.2): the radio's current channel when it belongs to the service, otherwise the service's chosen channel. The core shows that choice on the y question from the controller's status.
- **The y stays in the kiosk and the core.** The core submits to SIS only after the operator's y. gale-key keys on the controller's order with no y token of its own. EMCON, the caps, maximum key time and the root-held approvals stay in gale-key.
  *Superseded 2026-12-15 (#254): Alex, "I never gave the core an airtime cap. I never gave any agent an instruction to limit the amount of airtime the appliance can use ... They were unauthorized." The caps are removed.*
- **The message goes down unopened.** The controller builds the 110A burst and keys it. Building the burst moves out of the core.
- **Non-ARQ, and the confirm means keyed.** Every message is submitted non-ARQ, which the standard calls broadcast. `S_UNIDATA_REQUEST_CONFIRM` means the burst was keyed, not delivered; `S_UNIDATA_REQUEST_REJECTED` means it was not keyed. The core's ack clock starts at the confirm.
  *Superseded 2026-12-14.* "Line 819 stays (Recommended)" (SIS-01). (audit docs/appliance-ready-done-when.md, contradiction 7)
- **Size.** The standard sets the largest message at 2048 bytes for a general-purpose node. Stage 1 refuses a larger frame before the y; cutting a frame into pieces is decided when tapes and bundles need SIS.

**What follows from the layers.**

- A program talks only to the layer next to it. The core never reaches CAT or PTT.
- The channel table belongs to the link controller. The core keeps channel labels only, for the screens and for nets; it does not hold or reason about frequency or mode. Stage 1 leaves the file where it is; stage 2 moves its ownership.
- The core holds three layers. Its route function is the Network layer and stays apart from the Transport and Application code that calls it.
- Second interface is a design goal; PC-ALE 2 implements the concept. (audit docs/appliance-ready-done-when.md, row 3.2)
- The core's own frame and ACK code is Data link work living in the core (its README calls the frame "a test stand-in for the link layer"). It stays where it is until the 5066 node carries traffic.
- The routing table follows D.4.2.1.1 and D.5.2.1.2: one entry per destination, operator entries kept and never overwritten by anything automatic. Ours adds the destination's network (service).
- A broadcast is a Network-layer address (D.5.2.8), so it needs a network named with it.
- Words that change: "world" becomes service, one network. Message Machine's "stream" is the interface from the networking controller to a link controller. A "channel" is Data link and Physical. A "route" is Network.
- We take the standard's structure and names, not its on-air protocols (AME headers, CONEX, relay management, HNMP). MARS traffic stays in its own formats.
- The standard's levels of networking controller (table D-I) mark the stages: stage 1 reaches Level 1 (controls the radio through the link controller, delivers to a named station, no automatic routing); stage 5 reaches Level 2 (a static routing table and store and forward). Level 3 (adaptive routing from path quality) is parked. Level 4 (a gateway to other media) is out.
- Read so far in 141B Appendix D: D.4, D.5.2.1 to D.5.2.3, D.5.2.5, D.5.2.7, D.5.2.8, and the opening of D.5.4 and D.5.5. Not read: D.5.2.4 (connectivity exchange), D.5.2.6 (relay management), D.5.3 (network management detail). The PDFs are in `/home/rayven/msc-handoff/standards/` on saga.

**The service table.** One file per service. It tells the controller, and everything else, what that service allows:

| Group | Columns |
|---|---|
| Identity | service name, display name, whether the station works it, whether it may transmit |
| Radio | allowed bands, allowed data segments, automatic-control segments, default mode, passband, waveforms offered. No sideband column: all digital traffic is upper sideband (statement 9) |
| Keying | station ID required, ID interval and form, identity file, call pattern, listen only without a call, maximum key time, keys per hour |
| Priority | the service's priority for a radio, for an operator's send and for an automatic send |
| Messages | message formats allowed, encryption allowed, key source, acknowledgement behaviour, automatic modes allowed (routing, machine answers, auto-QSL) |
| Receive | scan plan, schedule source, park channel, overflow engine allowed, trim rule |
| Data | word log, captures, spool and store folders |

*Superseded 2026-12-15 (#254): Alex, "I never gave the core an airtime cap. I never gave any agent an instruction to limit the amount of airtime the appliance can use ... They were unauthorized." The caps are removed.*

The amateur table is public and lives in the repo. A table whose values are restricted (MARS, SHARES, CFARS) keeps its structure in the repo and its values on the station only.

**The message center (the core).** One address list, one routing table, one message store. Every address, route, channel and message carries its service. Routing is the only guard between services: a message leaves only on a route of its own service. Nothing else refuses a message for being amateur, MARS or anything else.

- A message takes its service from its destination's flag in the address list. A broadcast, or an address not in the list, takes the service the operator picks at compose.
- Received traffic takes the service of the channel it was heard on.
- Every send path (operator send, reply, QSL, retransmit, routing, machine answers, ACKs) asks one function for its route. That function is the only place a crossing is refused.

**The station's radios.** Radios are data, like services: one row per radio, and nothing may assume there is only one.

| Radio today | Does | Driven by | Antenna |
|---|---|---|---|
| FT-897D | Transmits and receives on one channel at a time | The station controller's CAT code; PTT through gale-key | Its own, through the tuner |
| RSP2 | Receives only, many channels at once (the ALE scanner) | ale-scan and ale-engine | Its own; the two radios do not share an antenna |

- A radio's row says what it is, whether it receives and transmits, its frequency range, its modes, its antenna, which program drives it and what it is patched to (modem, audio). The column names follow the HF MIB's radio, antenna and patch groups (section 3.4).
- The station controller is master of all of them. It gives each radio its work (a service's scan plan, a net slot, a park, a send), keeps a claim and priority per radio, and moves a transceiver to a channel a receiver heard a call on.
- Each radio has a driver under the controller. The scanner becomes the RSP2's driver and takes its orders (plan, hold, record, trim) from the controller, not from the core.
- A request from the core names no radio. The controller picks the radio that can do it. Its reports say which radio heard or sent what.
- Adding a radio is a new row and a driver.

**The test stations.** There are two, so that a message sent by one can be received and answered by the other.

| Station | What it is | State, 2026-11-30 |
|---|---|---|
| Gangleri | The appliance: a Dell OptiPlex 5070 with the FT-897D and the RSP2 | Running from git checkouts. Live 110A on the FT-897D through the SCU-17 as an RTP source. Every stage's hands-on step is done here |
| Har | The second station's host: an HP EliteDesk 800 G5 Desktop Mini, Linux Mint 22.3 | Set up as an alpha dev host running the core and the kiosk from checkouts (`docs/har-dev-host.md`); its store is its USB SSD. Its wideband receiver is the RSP2, since the receivers were swapped (Alex, 2026-12-05) |
| The 857Draws unit | A Raspberry Pi 4 with the DRAWS hat, wired to the FT-857D, which has no optional filter and no TCXO; the FT-897D has the Collins 2.8 kHz filter and the TCXO (Alex, 2026-11-28). It is Har's radio head: the controller orders, the Pi writes CAT (Yaesu 5-byte family) and keys on the DRAWS hardware line, inside its authorised channel list. It sends its receive audio to Har over RTP (L16, GPS-timed). No modem, ALE or core runs on it | Live receive to Har and the channel check run on boot. Har's key is on it; Har is its upstream host |

- The second station is the far end of every two-station test. It adds nothing to the design above, and the appliance does not depend on it. What differs between the two stations is rows in the radio table and a driver, never code above the Data link (Alex, 2026-11-29).
- Its work is "Beside the stages" in section 7.
- The RF gear of both stations is listed, for reference, in `/home/rayven/msc-handoff/rf-gear-inventory.md` on saga. Alex adds to it.

**The station controller (gale-rx, grown).** The one master of the station's radios, the role the Communications Processor had behind Message Machine's streams. It owns:

- the CAT port: frequency and mode, set and read back on every tune. Mode is part of each channel's setup. The radio's DIG sideband is the operator's setting on the panel; no program writes it;
- the decision whether a send is allowed, read from the service's table (band, segment, mode, ID due, automatic control);
- each radio's time: the receive schedule, a send's claim on a radio, priority from the tables, and the return to the schedule;
- the channel table, the one table of record for channel label, frequency, mode and service;
- the radio table, and the report of where each radio is, which service that channel belongs to, and why a send waits or is refused.

**What the others become.**

| Program | Becomes |
|---|---|
| The core | The message center and the networking controller. It hands the link controller a message over STANAG 5066 SIS, on the socket of the message's service, and nothing else. It no longer builds the burst. It never talks to gale-key, and it no longer records the radio's channel from a label it was told. |
| gale-key | A small PTT gate under the controller: the hardware line, the kill switch, the root-held approvals, EMCON, the hourly cap and maximum key time. It takes orders only from the controller, holds no band or service rules of its own, and no longer checks a y token (D11). |
| The scanner (ale-scan, ale-engine) | The RSP2's driver, under the station controller. It reads each service's scan plan and folders from the tables. It never touches the FT-897D. |
| The kiosk (gale-web) | Shows the services the core lists. Compose shows the service of the address typed; the y question shows the service, the channel the controller chose and the station ID. It has no station-wide "transmit world" switch. |
| The tuner daemon | Unchanged: told the channel by the controller's sequence, locked out while keyed. |

*Superseded 2026-12-15 (#254): Alex, "I never gave the core an airtime cap. I never gave any agent an instruction to limit the amount of airtime the appliance can use ... They were unauthorized." The caps are removed.*

**Consequences that follow from the statements above.** They are part of this roadmap unless Alex says otherwise.

- The station-wide transmit world goes away. A send carries its own service; `tx-world`, `keying.json`'s `tx_world` and `LOCAL/tx_world` retire. This removes finding F1 instead of patching it.
- "both" goes away as a setting. The station has a list of services it works.
- `world` becomes `service` in every API and file. `world` is accepted as an alias for one release.
- The table is the only place a service is named. A value no table defines is refused, never treated as MARS.
- The service tables are shipped and locked. The kiosk shows them; it does not edit them.

**Background only.** The Message Machine manual and ini Alex supplied explain his terms (streams, routing rules, guard lists). They are not a specification and nothing is copied from them.

## 3. Design against what is built

### 3.1 The core refuses amateur instead of routing by flag

| Built today | Evidence | Design |
|---|---|---|
| Every message is stamped MARS; `submit` takes no service | core `src/core.cpp:150`, `src/core.h:110`, `src/store.h:38` | The message carries its destination's service. The column already exists (`src/store.cpp:22`, `:90`, `:162`) |
| Received traffic is always MARS | core `src/core.cpp:1044-1053`, `:1287-1296` | Takes the service of the channel it was heard on |
| Any API call carrying a world other than mars is refused | core `src/api_server.cpp:2709-2726` | Any service in the tables is accepted |
| A send to an amateur station is refused, in 19 places | core `world_refusal`, `src/core.cpp:164-182`; callers `core.cpp:146, 563, 607, 668, 767, 850, 867, 1181, 1198, 1237, 1257`, `bbs.cpp:376, 567, 660, 673, 748`, `api_server.cpp:409, 423, 2942` | One route function; refuse only a crossing |
| An amateur burst, or a burst written on an amateur channel, is never keyed | core `src/core.cpp:764-776`, `:848-851` | Keyed when burst, destination and channel are the same service |
| A route's flag is never saved, and is forced to MARS | core `src/bbs.cpp:577-578`, `:585-586`, `:561-565`; schema `src/bbs.h:96-105` | The route's service is stored and is the guard |
| Routing only handles received traffic the BBS holds; a route's stream name is only log text | core `src/bbs.cpp:996-1004`, `:583` | Every send path resolves its route the same way |
| `retransmit` and `qsl` do not carry the source message's service | core `src/api_inbox.cpp:894`, `:991-993` | They carry it, so a crossing is caught |
| No plain-text message format; all 10 procedures and 19 templates are MARS | core `src/compose.cpp:263-299`, `:524-1032`; `src/api_server.cpp:702-712` | Formats are listed per service in its table; amateur gets a plain one |
| Automatic modes are MARS only by name | core `src/gale_key.cpp:144`, `:387`, `:409-413` | Automatic modes allowed are a table column (stage 5) |
| The document says "Worlds: MARS only, never amateur" | core `docs/api.md:273-308`, `313-321`, `1165-1170`, `1559`, `1801-1824`, `1837-1841`, `1911-1922`; guide pages `GW-BOOK.page:13-16`, `GW-CHANNELS.page:12-13`, `GW-STATION.page:13-15` | Rewritten as "Services" before any code changes |
| Tests pin MARS-only | core `tests/test_worlds.cpp:150-249`, `tests/test_gale_key.cpp:485-582`, `:820-900`, `tests/test_bbs_worlds.cpp`, `tests/test_bbs_migrate.cpp:154` | Rewritten as crossing tests, one per send path |
| The kiosk stub copies the refusals; compose sends no service | ale `apps/gale-web/src/core/stub.ts:895, 940, 998, 1106, 1114, 1326-1337, 1457-1458, 1575-1577`; `screens/Compose.tsx:248-252, 291`; `core/worlds.ts:14-15, 188` | Stub and compose follow the core |

### 3.2 No master controller

| Built today | Evidence | Design |
|---|---|---|
| gale-rx is the only program that sets the radio's frequency and mode, and it follows the MARS receive schedule only | ale `tools/gale_rx.py:2126`, `:1391-1422`, `:160` | The controller tunes for any service, for receive and for a send |
| gale-rx refuses every amateur channel | ale `tools/gale_rx.py:1486-1488` | The table decides |
| Its control socket answers one read-only request | ale `tools/gale_rx.py:2527-2539` | Requests to tune, claim, key, release and report |
| The only way off the schedule is a hand-edited file that skips the service and sideband checks | ale `tools/gale_rx.py:657-667`, `:2072-2074` | No back door; every tune passes the table |
| gale-key never tunes; before PTT it compares only dial and "DIG" with what gale-rx reads | ale `tools/gale_key.py:2484-2494`; `docs/gale-tx.md:247-257` | The controller put the radio there and says so; gale-key checks label and service too |
| Nothing arbitrates between a schedule retune and a pending key; each side reads a 1 s silence as "busy", and a deferred retune is never retried | ale `tools/gale_rx.py:1455`, `:2146-2149`, `:2188`; `tools/gale_key.py:266` | The controller holds an explicit claim on the radio and applies table priority |
| The core's idea of the radio's channel is a label gale-rx told it, kept in memory | core `src/tuner.cpp:244-279`; ale `tools/gale_rx.py:2541`, `:4225` | The controller owns and reports it |
| A park is only ever named as a MARS channel | ale `tools/gale_rx.py:1441-1449` | Named in its own service |
| The transmit world has two sources that disagree, and one has no writer | ale `tools/gale_msg.py:87-121`, `tools/gale_key.py:1764`, `:2145`; `scripts/lib_world.sh:20-33`; core `src/settings.cpp:264-285` | Retired: the send carries its service |
| The sideband the radio uses in DIG is assumed, never confirmed; the installer does not write it | ale `tools/gale_key.py:2164-2167`, `:1751`; `tools/radio_mode.py:24` | Dropped (statement 9). All digital traffic is upper sideband; the controller sets DIG by CAT on every tune and reads it back; the DIG sideband is the operator's panel setting |
| The core waits 5 s for a reply that only comes when a 7 s burst ends | core `src/gale_key.h:49`, `src/gale_key.cpp:91-93` | The controller answers when it accepts the send; the result file reports the key |
| Eight copies of "channel label to frequency, mode and service" | core plan file; ale `local/net_plans/*.plan`, `plans/amateur/hfn`, the 8 HFN rows, `checkerboard.json`, gale-rx park files, tuner memories, `local/merged/*` | One table of record, owned by the link controller; the rest are imports or scan plans |
| `core_channels.py` loads no mode | ale `tools/core_channels.py:27-28` | Loads mode and service |
| A MARS key needs the amateur identity file | ale `tools/gale_key.py:2123-2125`, `:1612-1618` | Identity is per service, from its table |

### 3.3 Service rules written into code

| Rule | Evidence | Design |
|---|---|---|
| US amateur bands, data segments, automatic-control segments | ale `tools/gale_key.py:227-231`, `:302-306`, `:310-314`, `:2174-2182`; again in `tools/qrg_plan.py:68-79` | Amateur table |
| The 10-minute ID | ale `tools/gale_key.py:237-242`, `:2364` | Table |
| Amateur channels forced to DIG and USB | ale `tools/gale_key.py:1751` | Table default mode; all digital traffic is upper sideband |
| An unknown service silently becomes MARS | ale `tools/radio_mode.py:108`; core `src/store.cpp:40`, `src/ops.cpp:298`, `src/bbs.cpp:523`, `src/channels.cpp:105, 123`, `src/api_inbox.cpp:210`, `src/api_ops.cpp:261` | Refused |
| Only "mars" or "amateur" is valid | core `src/ops.cpp:317`, `src/channels.cpp:156-157`, `src/api_ops.cpp:304`, `src/station_view.cpp:503, 1067, 1302`, `src/settings.cpp:87, 96, 236, 256, 262`; ale `tools/gale_msg.py:71-74`, `tools/gale_key.py:221-222`, `tools/gale_tx.py:72`, `tools/lqa_db.py:59`, `scripts/lib_world.sh:34-37`, `src/ale_scan.cpp:209-221`; kiosk `core/worlds.ts:28-29, 49-50, 77, 151`, `screens/settings/Book.tsx:75, 87` | Valid means "has a table" |
| Amateur-only folders, plans, keys and overflow rules | ale `scripts/ale_scan_gangleri.sh:117-170`, `src/ale_scan.cpp:251-252`, `src/ale_engine.cpp:141-178`, `tools/merge_plan.py:65-68`, `tools/lqa_db.py:82-89`; core `src/station_view.h:58-63`, `src/main.cpp:161-163` | Table columns |
| Kiosk rules for amateur only (72 h mark, MARS-names check, listen only, trim) | ale `apps/gale-web/src/screens/compose/amateur.ts:16`, `confirm/mars-names.ts:40-66`, `core/worlds.ts:109, 197-204, 252-279` | Read from the service the core reports |

A third service is impossible today: the validators reject it and the readers turn it into MARS. About 45 places in the core, about 35 in the kiosk, and the tools above.

### 3.4 Gaps a standard already fills

Where the design would invent an interface or a table, these standards already define one. The Communications Processor it replaces used its own UDP discovery and XML documents between programs; this design does not repeat that. "Built" means code exists in our repos.

| What we would invent | Standard that fills it | State here |
|---|---|---|
| The interface from the networking controller to a link controller (the core to the station controller): link requests, link quality reports, messages handed down with custody | MIL-STD-188-141B D.4.2.8 for the three functions; D.5.4 for a wire format (station network message, D.5.4.1); STANAG 5066 Annex A (SIS) for traffic, with confirm, reject, priority and rank | SIS is built on both sides (ale `src/s5066_sis.h`, core `docs/stanag-5066-client.md`, "interface 7"). D11: SIS is the link from stage 1 |
| The radio table, antennas, and what is patched to what | 141B Appendix H (HF MIB): radio group (`radioChannel`, `radioKeyed`, `radioTxFreq`, `radioTxMode`, `radioRxFreq`, `radioRxMode`, `radioActiveAntenna`, `radioScanSet`), `antennaTable`, `patchConnectionsTable` | Not built; ours has no radio table |
| The channel table and scan sets | HF MIB `hfChannelTable`, `hfChannelSetTable` | Ours is eight copies (3.2) |
| The address list, own and other, with the channels, antenna and power valid for each address | HF MIB `aleSelfAddrTable`, `aleOtherAddrTable` (`aleOtherAddrValidChannels`, `aleOtherAddrAnt`, `aleOtherAddrPower`); 187-721D 4.13, "system parameters by address" | Ours is the core's book. An address's valid channel set is how the standard ties an address to its network |
| Which organisation an address belongs to, and how addresses are assigned without clashes | FTR 1047/3-1998, "HF Radio ALE Addressing and Registration": each organisation registers a three-letter unique identifier address (UIA) and puts it in one word of its stations' ALE addresses, with the station's own word first; the UIA alone can serve as a net address | Ours is the service flag on each address. The UIA word is the standard's form of that flag, and can check it |
| The columns of a service's table | FM 6-02.74 chapter III and its example communications plans (Appendices E and F). ALE parameters: address, net address, scan set, scan rate, maximum scan channels, maximum tune time, activity timeout, listen before transmit, ALL and ANY call, AMD allowed, LQA in call. Channel parameters: frequency, power, modulation type, bandwidth, receive only, sounding | Ours is `docs/services.md` and the amateur table. The field manual calls this a network's communications plan |
| Tests that show an interface meets its standard | The JITC conformance test procedures for MIL-STD-188-141B, MIL-STD-188-110B and STANAG 5066 | Ours are our own harness tests |
| The routing table | 141B D.5.2.1.2; HF MIB `ameRoutingTable` (destination, next hop, interface, status), `ameForwarding` | Ours is the core's rule table |
| Link quality reports | 141B Appendix A LQA; HF MIB `aleLqaMatrix`; 187-721D 4.4, 4.5 | Ours is the word log and the LQA database |
| Reading and changing station settings, the service tables' data fill, remote status | 141B D.5.3 and Appendix H: HNMP, which is SNMPv2 with the HF MIB | Ours is the core's settings calls and files |
| Announcing station status: radio silence, reduced power, another scan set, out of service | 141B D.5.2.7, the station status protocol | Ours is EMCON, local only |
| Frames and ARQ on the air | STANAG 5066 Annex C (DTS); 141B Appendix G (HF data link protocol) | The 5066 node is built and not yet on air; the core's frame is a stand-in |
| The modem's control and data interface | MIL-STD-188-110D Appendix A, a requirement since 2026-11-23 | `m110_lan` is built; the burst path plays a WAV instead |
| Precedence in queues and in the order links are made | 141B D.5.2.5.1 (3-bit precedence); 5066 priority and rank; ACP 127 precedence | Ours is "priority in the table" (statement 5) |
| Mail transfer, and retrieval by a station that calls in | 141B Appendix E (HMTP, E.4.2.2); 5066 Annex F | Ours is ACP 127 traffic and machine mode |
| Linking protection, time exchange | 141B Appendices B and A | Parked |
| 3G ALE | 141 Appendix C; STANAG 4538 | Requirement R3 (section 1.1). Detect, decode and generate on WAV files in greybeard-ale (`docs/ale3g.md`); not on a radio. Stage 6 |
| Routing over ALE networks | ACP 193 (A), "Ground Routing Protocol for ALE"; 141B D.5.2.4 (connectivity exchange), D.5.2.6 (relay management) | Unread. Read before stage 5's routing design |

- No standard was found for the operator's screen interface (the kiosk to the core) or for one radio's own CAT commands. **Radio drivers are protocol families plus one data file per radio (D16, Alex 2026-11-27).** radio.dll is not the core.
  - **Families, in the station controller's own code:** Yaesu 5-byte CAT (FT-817, FT-857, FT-897), Yaesu ASCII CAT (FT-991A, FTDX10, FT-891, FT-710), Icom CI-V and Kenwood ASCII. Each family sets frequency and mode, reads them back, and parses the radio's replies.
  - **One data file per radio:** its family, address and baud rate, mode codes, data-mode set-up commands, settle delays and quirks. Adding a radio is adding a file. The radio table of section 2 points at it.
  - **The FT-897D keeps the code it has.** gale-rx's CAT code, proven on the dummy load, becomes the Yaesu 5-byte family. Nothing is rewritten.
  - **Every byte goes through the one guarded send function,** so the 0xBE guard covers every radio. PTT stays the hardware line through gale-key.
  - **Why not radio.dll:** it only sends commands and cannot report what the radio is on, and the controller's safety is set, read back, compare; only one driver is held, for a radio not on the support list; compiled plug-ins would sit in the path that controls the transmitter; a member cannot add a radio without compiling one.
  - **The adviser's work is the source of per-radio knowledge:** his 41 MS-DMT command files and 10 MMI-RADIO macro sets. No channel macro, which carries frequencies, goes into a repo, and none of his program code is copied. A radio.dll adapter may be added later as one more family if he supplies drivers.
    *Superseded in part 2026-12-14.* N2CKH and G4GUO GPLv3 grants; only MELPe excluded. (audit docs/appliance-ready-done-when.md, row 6.10) Recorded in [docs/grants.md](docs/grants.md).
  - PC-ALE-PAL is not used.
  - Where the adviser's material is held is listed in `/home/rayven/msc-handoff/standards/pc-ale-radio-control/INVENTORY.md`.
- Most of these documents come from the technical reference library kept by Steve, N2CKH, who is helping with the effort: http://www.n2ckh.com/MARS_ALE_FORUM/tecref.html. Copies are in `/home/rayven/msc-handoff/standards/n2ckh-library/` on saga: STANAG 5066 version 1.2 complete (main body and Annexes A to I), FED-STD-1045A, FTR 1047/3, MIL-STD-188-141B Notice 1, the three conformance test procedures, FM 6-02.74, the NTIA ALE application handbook and STANAG 4285.
- STANAG 5066: Annexes A, B, C and F (version 1.2, Edition 1) and the Edition 4 draft main body are also in `/home/rayven/msc-handoff/standards/stanag-5066/`. Read so far in Annex A: the session types, bind, the unidata request, confirm and reject, the size rule, addresses, delivery modes, the management message and subnet availability; and Annex F's SAP table.
- The ACP publications, from Alex's ~/claude on munin, are in `/home/rayven/msc-handoff/standards/acp/` on saga: ACP 121 (I), 124 (D), 125 (G), 126 (C), 127 (G) with US SUP-1 (K) correction 1, 131 (F), 167 (I), 193 (A) "Ground Routing Protocol for ALE" and 201 (A), and an ACP 127 training guide. The folder mirrors that whole drop, so it also holds the three MIL-STDs, the NISP Baseline 16 catalogue, a user manual and a message machine settings file; it stays on saga, out of every repo. Message handling (formats, receipts, routing) follows them in every service.
- What Annex A adds to this table:
  - `S_BIND_REQUEST` carries a rank from 0 to 15, "a measure of the importance of a client" used to allocate resources. That is the standard's place for "priority in the table".
  - `S_MANAGEMENT_MSG_REQUEST`, from a client bound at rank 15, carries commands whose content the standard leaves to the implementation; its examples are "Go-To-EMCON" and "Go-Off-Air".
  - `S_SUBNET_AVAILABILITY` tells clients the node's state, such as EMCON or receive only.
  - `S_HARD_LINK_ESTABLISH` and its replies are link control.
  - The size limit is 2048 bytes for a general-purpose node, and configurable up to 4096 for a broadcast-only node.
  - "SAPs are equivalent to the 'ports' of the TCP protocol." Table F-1 (version 1.2) assigns 0 to 9 and leaves 12 to 15 "available for arbitrary use"; other sources put a file transfer client on 12, so we use 13 and 14.
- What 5066 Annexes D, E and H add: the longest single transmission is 127.5 seconds (H.3.1); expedited data is "strongly discouraged" for client traffic (H.2.2); the modem remote control interface of Annex E is information only and "has not been implemented or tested", so 110D Appendix A remains the modem interface to follow.
- Not read for this table: 5066 Annexes B, C, G and I, FED-STD-1045A, the NTIA handbook, the conformance test procedures beyond their titles, the rest of FM 6-02.74, 141B Appendices E, G and H beyond their contents and object names, and 110B.
- The standards are followed for structure, names and local interfaces. Where a standard defines an on-air protocol MARS does not use, it is not adopted (section 2).

## 4. Rules

- **One owner.** The Owner role holds this roadmap, the current stage and the deploy SHAs. Every other role takes items only from the current stage, through the Owner.
- **Work only on the current stage.** Anything found outside it goes in a comment under Later, not on a new branch. The one exception is the second station's hardware set-up ("Beside the stages", section 7), which changes no appliance code.
- **Design documents first.** A change to the service table, the controller's requests or the core's API lands in its document before the code: ale `docs/services.md`, ale `docs/station-controller.md`, core `docs/api.md`.
- **Services, not worlds.** After stage 1, no change may add a service's name or a service's rule to code. It goes in a table.
- **Name the layer.** Every design document, issue and branch says which layer it changes. A change that makes a program reach past the layer next to it is refused in review.
- **Standard first.** Before a design document invents an interface, a table or a field name, it checks section 3.4. It uses the standard's names, and the standard's interface where one is already built here. A departure is written down with its reason.
- **Never one radio.** No request, table or screen assumes a single radio. A radio is a row in the radio table.
- **One controller.** Only the controller writes CAT. Only gale-key asserts PTT, and only on the controller's order. The core talks to the controller only.
- **Routing is the only guard between services.** Each send path has a test that refuses a crossing.
- **Done means it worked against the real core, or on Gangleri**, not the stub.
- **Every stage ends with something Alex does on Gangleri.**
- **Alex never types terminal commands.** A step that needs one is a defect in the screen; agents do it meanwhile.
- **The briefs follow the roadmap.** Two pages are what Alex shows the adviser and leadership. The Owner brings them into line with this issue at the end of each stage and whenever a ruling changes the design. Each is shared by link, so every update is shown to Alex and published only on his yes. Narrowed by Alex 2026-11-28: an update that states what this issue and the evidence show is published without asking ("publish the truth whats to rule on?").
  - "MARS Operator Appliance", the leadership briefing: https://claude.ai/artifact/JyydE74upPhqv5FPWkkPNd
  - "Skywave to Bit Proofs", built by `tools/proofs_report.py`: https://claude.ai/artifact/ACGSa8J4gt6HiVLKiCRPs5
  - The Claude Docs roadmap document is retired (Alex, 2026-11-27). This issue is the only roadmap and the full record.
- **No real calls or frequencies in a public repo.** Restricted table values stay on the station.
- **The old manuals are background**, never a source.
- **Standards are followed, not reopened.** Message handling, receipts and routing follow the ACP and STANAG publications on file the same way in every service. A question the publications answer is not put to Alex (record, 2026-11-29 22:03Z, 22:04Z).
- **One plan, one issue per problem.** The roadmap lives only in this file on main; issue #18 is closed. Each piece of work or problem gets its own issue (as #34), never a running thread or a comment on the plan (Alex, 2026-11-30).

### 4.1 Test rules (Alex, 2026-11-29 and 2026-11-30)

"The reason we setup test harnesses is so we can run 1 script over and over again to test the system." Every
test of the appliance follows these. They replace how the round trip was run before 2026-11-30.

1. **One owner.** The walk coordinator owns the harness: the runner, the walks, the stub and the one test
   command. Other sessions fix what the harness names; they do not run legs, tail walk output or sequence
   workers by hand.
2. **Stub before radio.** A multi-step test (the full round trip: preflight, setup, leg 1, leg 2, restore,
   summary) passes end to end on the stub or loopback before it may run on Gangleri and Har The stub runs the same
   screen code as the deploy, built from the checkout; only the core and the air are stubbed. There is one copy of
   the screens (Alex, 2026-11-30 10:32Z; "it shouldnt be two codebases, use the actual modules as a unit test style": the harness drives the real modules and fakes only the boundary the station crosses (the core's line API, the air)).
3. **One deploy script.** Every deploy copies from the checkout and writes a manifest of file hashes.
   Preflight compares every running file against it, gale-key's installed copy in `/usr/local/lib`
   included (#34), and refuses to start on any difference. A check against the checkout alone never counts.
4. **One command, no agents.** A test is one command that lives on the station, started from the kiosk's
   "Run test" entry or a systemd unit. It writes one summary file: every step's pass or fail, timings, and
   the reason for the first failure. Agents read the summary, fix the named cause, and the same command runs
   again.
5. **Fail fast.** Every wait fails at once on refused, failed, cancelled or held. Every cap is 60 s.
6. **No agent-to-agent approvals for read-only steps.**
7. **From the operator's seat.** A test drives the station's own kiosk, so Alex can watch every key. It
   reads screen text and the core's API only, never screenshots. Anything a test needs besides the walk (an
   ssh step, a gate opened by hand, a seeded store, a config edit, a restart) is an appliance defect to fix,
   not a step to do around the test (record, 2026-11-29 17:59Z, 21:54Z, 21:56Z).
8. **Keying.** A test keys only into dummy loads, on Alex's word that each radio is on one, with EMCON, the
   caps and the authorised channel lists in force. His word is his DUMMY LOAD confirmation on each station's
   kiosk (SETTINGS > STEPS), held by root. It stays in force until the operator clears it or the antenna setup
   changes; it does not expire by time. A test only reads `steps.dummy_load.ok`, never renews or supplies it,
   and refuses with exit 2, "dummy load not confirmed", when it is not set (Alex, 2026-11-30 09:40Z). The one
   exception is `deploy_station.sh --fresh`, which sets it on both stations through the same root-held path as the
   kiosk's DUMMY LOAD step, and T2 checks it (Alex, 2026-11-30: "DUMMY LOAD needs to be set by the --fresh"; both
   stations are dev stations on dummy loads). `--fresh` grants `ale` (ALE answers) on the same terms: it walks
   SETTINGS > STEPS > ALE ANSWER after DUMMY LOAD, through the core's step, and T2 reads its row from `steps`
   (Alex, 2026-11-30: "it should grant ale like we grant dummy load"). Where the station's radio keys no ALE (the
   857Draws unit), the row says not applicable and T2 reports it without going red. The test menu turns `ale` off
   on both stations when its run ends, pass or fail (Alex, 2026-11-30: "The station is never left answering calls
   after a test").
9. **Tiers** (the MARS appliance test protocol, approved by Alex; record, 2026-11-30 09:11Z). Each tier is green
   at the same deploy manifest before the next: T0 offline (`python3 tools/agent_walk.py t0` on saga; a core
   change runs the core suite 3 times; it gates every merge); T1 the round trip on one real appliance-core
   `--loopback-pair` (`python3 tools/agent_walk.py t1` on saga, one command that finds or makes its own inputs,
   greybeard-ale PR #68, with the core built from phoenix_nest_mars `feat/appliance-core`; a core change under test
   gives its own build with `--core` and `--services-from`); T2 deploy and preflight (`scripts/deploy_station.sh`
   on each station, then the suite with `--preflight-only`, read-only); T3 on the air (`gale-roundtrip` on
   Gangleri, by systemctl or the kiosk's Run test, into the dummy loads). Tests run only through these commands,
   never by hand, and there is no code review: the tiers are the gate. A finished item runs t0 and t1 once on its
   final tip, opens one draft PR, and is merged when green; several merged items can share one T3; only red
   results go to Alex (Alex, 2026-11-30, the development process given to Tyr). The summary is `last.json`, `last.txt`
   (at most 40 lines) and `prev.json`; agents read `last.txt`, then `last.json`, and never tail outputs or
   journals mid-run. Agents never hand-run legs, redeploy or restart mid-run, approve each other, supply DUMMY
   LOAD, or run T3 without green T1 and T2 at the same manifest. Setup choices go in a root env file, not
   mid-run questions.
10. **The T1 stand mirrors the real stations** (Alex, 2026-11-30). T1's stations carry every service, call and
   address that Gangleri and Har carry, as made-up values of the same shapes (no real calls or addresses in the
   repo), including which service tables name an identity file. The test baseline is one amateur service on each
   station (Alex, 2026-11-30: "we should just start with an amature setup on both stations ... or at least for the
   test harnes"); MARS returns to the stand when it returns to the stations. Whatever T3 can catch about station identity and
   services, T1 catches first. A fix for a T3 failure first shows T1 failing on a station shaped like the real
   one, then passing.
11. **Stations conform to the core, checked by script** (Alex, 2026-11-30). T2's preflight checks each station,
   read-only, on every deploy, by the core's own rule for a service's address (phoenix_nest_mars
   `core.cpp:305-327`): every worked service resolves an address; no two worked services resolve to the same one;
   the address a run uses is its service's resolved address; a named identity file that is missing or holds no
   valid address is red (a file holding the station call conforms); and no service's file is the station's
   own-address file (`docs/api.md:1706`). A service whose table names none is reported, not red, since the core
   keys it from the station call by design. It goes red on any station whose setup does not conform. No
   agent checks a station's setup by looking.
12. **Every deploy sets the station up from blank** (Alex, 2026-11-30; draft wording, the station spec is written
   with Alex first). The deploy script (T2) takes Gangleri and Har from blank each time: a cold backup, then the
   station setup cleared, then written from one bare file set per station (services, calls, addresses, identity
   files), with no walk. The bare files live on saga outside any repo, in
   `~/.local/share/greybeard-ale/station-bare-files`, which is their master (Alex, 2026-11-30); station values never
   enter a repo. The script's exit code is the only gate. Rule 11's check runs on the result. The same bare files feed T1's
   stand's shape, so T1 and the stations cannot drift apart. The scanners are left alone, the DUMMY LOAD marker is never
   set by the deploy, and no agent runs T3. Both stations are dev stations on dummy loads; only the scanners
   listen to real traffic.

   *Superseded in part (record, 2026-12-01).* Three later rulings of Alex's replace clauses of the last two sentences
   above, and the draft wording stays as written. (a) "No agent runs T3": on 2026-11-30 at 21:58Z Alex told Tyr, "have
   it test T3". A worker now runs the menu's choice 6, T3 included, once and non-interactively, through the menu's own
   steps, on his word. (b) "The DUMMY LOAD marker is never set by the deploy": rule 8 and rule 13 have `--fresh` walk
   SETTINGS > STEPS > DUMMY LOAD, and that walk sets the marker (Alex, 2026-11-30: "DUMMY LOAD needs to be set by the
   --fresh"). (c) "The scanners are left alone": `--fresh` restarts a scanner only when its build changed (Alex,
   2026-12-01: "--fresh restarts it") or its launcher changed (Alex, 2026-12-03, in the question dialog); otherwise the scanners are left alone. A scanner `--fresh` restarts that way
   starts with no opening WWV block, so it scans ALE at once; its scheduled blocks are unchanged (Alex, 2026-12-01:
   "Skip WWV on --fresh restart").

   *Superseded in part again (record, 2026-12-01).* (d) WWV is off: `--fresh` turns WWV off on Gangleri's scanner and
   keeps it off (`local/scan/wwv-off` in the scanner's checkout; its launcher gives ale-scan `--no-wwv` on every start),
   until the WWV feature comes back (Alex, 2026-12-01: *"The wwv needs to be disabled while we proof the rest of the
   system."*). The one-start WWV skip of (c) is moot while WWV is off. (e) `--fresh` makes sure the scanner is
   scanning: the RSP2's sdrplay running, the scanner started where it is not running, restarted where `--fresh`
   turned WWV off or it does not read scanning, and the controller's `scan_status` read back as state `scan`, or the
   run fails naming the state it read (Alex, 2026-12-01: *"scanning should be part of the settings fresh, right? So
   don't run the T6 test and assume that it's going to be in a certain state. Make sure scanning's turned on."*). So
   "the scanners are left alone" no longer holds for Gangleri's scanner. (f) The amateur table's `keys_per_hour` is
   gale-key's ceiling, 120, in the one table both stations' maps copy and in the bare files (Alex, 2026-12-01:
   *"increase the cap to the max value with the settings fresh and dont bother about it"*; *"Have it set both keys per
   hour to maximum so we don't have to go through this twice."*).
   *Superseded 2026-12-15 (#254): Alex, "I never gave the core an airtime cap. I never gave any agent an instruction to limit the amount of airtime the appliance can use ... They were unauthorized." The cap is removed.*

13. **No user gates** (Alex, 2026-11-30). No tier, T1, T2, T3, `--fresh` or the menu's choice 6, ever stops to ask
   Alex anything: no y prompt, no consent flag, no question mid-run. Everything a run needs is set beforehand by
   script, through the station's own steps, as `--fresh` walks SETTINGS > STEPS > DUMMY LOAD, and T2 checks it read
   only. A precondition that is not met fails the run fast, with a non-zero exit and the reason. The exit code is
   the only gate (record, 2026-11-30 22:12Z).

## 5. Roles

- **Owner:** the MSC execution coordinator. Holds this issue, the stage, the deploy SHAs, and brings Alex the decisions in the question dialog.
- **Core:** phoenix_nest_mars `feat/appliance-core` (branch only, no merge to main). Asks go to phoenix_nest_mars issue 3.
- **Radio:** the controller (gale-rx), gale-key, the service tables and their loader, the scanner, the modems.
- **Kiosk and deploy:** gale-web, the installers, deploys to Gangleri.
- **Station build:** station-setup, the member stick, the second station (Har and the DRAWS Pi).
- **Adviser:** Steve, N2CKH, who wrote PC-ALE and keeps the reference library of section 3.4. He steers the effort through Alex, who speaks with him most mornings. His steering reaches this roadmap as Alex's rulings; no session contacts him.

## 6. Decisions

| # | Decision | Alex |
|---|---|---|
| D1 | How an amateur message is sent | Through the core. One address list, one routing table, a service flag. Routing is the guard. |
| D2 | Who tunes the FT-897D | One master controller: gale-rx grows into it. gale-key is its PTT gate. |
| D3 | How far the service idea goes | The whole system. Any number of services, each a logic table. |
| D4 | Order | One path first (stage 1), then the sweep (stage 2). |
| D5 | Who gets a radio | Priority in the service table. |
| D6 | Layer terms | The hierarchy of MIL-STD-187-721D and the topology of MIL-STD-188-141B Appendix D: a networking controller over link controllers. |
| D7 | Names for the plan dials with none (#14) | Moot, 2026-11-29: no plan dial on Gangleri is unnamed (all 49 are in the table of record and the core), so there was nothing to ask. #14 closed. |
| D8 | The first restricted service after MARS (SHARES or CFARS) and its rules | Pending. Stage 2 is done; the record shows it not yet asked. To be asked with the release stage (stage 8), since it decides what a shipped box carries. |
| D9 | More than one radio | One station controller over a table of radios. The scanner becomes the RSP2's driver under it. |
| D10 | Gaps a standard fills | Noted in section 3.4. Standard first; a departure needs a written reason. |
| D11 | The link from the core to the station controller | STANAG 5066 SIS from stage 1, lean: nothing added to it. Reached in three steps on 2026-11-27 (SIS, then one JSON link, then lean SIS); the comments on this issue record them. |
| D13 | Whether gale-key checks the y, now that Annex A's management message could carry it | No. Lean stays as ruled in D11: the y is checked in the kiosk and the core. |
| D14 | Where STANAG 5066 with ARQ, 110D Appendix A and 3G ALE join the roadmap | 5066 with ARQ and 110D Appendix A: stage 4. 3G ALE: Alex, 2026-11-30, *"single channel 3g ale is a stated goal"*. Stage 6. (Until then, 2026-11-27: parked.) |
| D15 | The briefs for the adviser and leadership | The leadership briefing and the proofs page; the coordinator updates them. The Claude Docs roadmap document is retired: this issue is the only roadmap. There is no relay between services; a member composes a fresh message. |
| D16 | Radio drivers | Protocol families in the station controller's own code and one data file per radio. radio.dll is not the core; an adapter may come later. The FT-897D keeps gale-rx's code as the first family. |
| D17 | How Har, the second station's host, reaches a radio | Har uses the 857Draws unit as its radio (Alex, 2026-11-29: "the 857Draws unit is the nomenclature we need to use"). Open points closed as built (2026-11-29 18:46Z): keying on the DRAWS hardware line; the controller orders and the radio head writes CAT; the Yaesu 5-byte family runs on the Pi as radio-table driver `draws-unit`; Har's root-owned channel table is the table of record and the Pi's authorised list is made from it; live receive to Har over RTP. STANAG 4203 is unread (no copy). |
| D18 | The AI-guided operator | **Out** (Alex, 2026-11-30). In its place: *"we developed github.com/Alex-Pennington/gale-web-tutorials to support the operators work these will be the last thing we do after the station is ready to deploy."* Stage 9. For help only, not for operating, #167 (agent help in the GUIDE screen, question and answer) supersedes this (Alex, 2026-12-07). |
| D19 | Voice | **In** (Alex, 2026-11-30): *"melpe and Codec2 should be included."* MELPe (STANAG 4591) and Codec2 (David Rowe, LGPL 2.1, kept with its licence). Stage 7. |
| D20 | Which STANAG 5066 client the core keeps | Settled in v2.20 (Alex landed it, 2026-11-30), for the Owner with *Core*: the station controller's lean SIS link (local socket per service, SAP 13 and 14, D11) is the one link. The older direct client (`link = s5066`: TCP port 5066, SAP 3, HMTP; core `src/s5066_client.h`, `docs/stanag-5066-client.md`) retires in stage 4, or is written down as a departure with its reason. |
| D12 | The radio's mode and sideband | Mode is part of each channel's setup, set by CAT. All digital traffic is upper sideband; the DIG sideband is the operator's panel setting. No confirmation step. |

## 7. Stages

**0. Hands on. DONE 2026-11-26.** Core 62ab4d7; gale-key, gale-rx and kiosk from ale 31e69ff. One MARS message keyed into the dummy load from compose and y. Since then, on Gangleri: 8 HFN rows in the core's channel table, gale-key reinstalled with the HFN plan.

**1. One path through services: an amateur message. DONE 2026-11-28.** Done-when passed on Gangleri into the dummy load, driven by an agent (alpha rules, Alex 2026-11-28); evidence in the comment of that date. Closed by Alex in the question dialog.
Builds the final shape along one path only. In order:

1. *Radio, Core:* the three documents.
   - First, read MIL-STD-188-141B Appendix D, sections D.4 and D.5.2.1 (`/home/rayven/msc-handoff/standards/`). Each document below names the layer of everything it defines, and the controller's requests follow the three parts of D.4.2.8.
   - ale `docs/services.md`: the table format, the columns of section 2, the amateur table, the MARS table's structure, the loader.
   - ale `docs/station-controller.md`: the radio table with both radios, the SIS interface to the core (D11), the controller's local requests (tune, claim, release, status) with no radio named by the caller, its sequence for a send, priority per radio, what gale-key keeps. For each interface and table it says which standard of section 3.4 it follows, or why not.
   - core `docs/api.md`: "Services" in place of "Worlds: MARS only"; `service` on addresses, routes, channels and messages; the one route function; STANAG 5066 SIS to the station controller in place of gale-key's socket (D11); a services list for the kiosk; the plain format.
   - The Owner checks all three against sections 1 and 2 before any code starts.
2. *Radio:* the service tables and one loader. The amateur table carries the rules now in `gale_key.py:227-314` and `:237`. An unknown service is refused.
3. *Radio:* the controller.
   - gale-rx tunes any service's channel from the table of record (drops `gale_rx.py:1486-1488`).
   - It takes the new requests, holds an explicit claim on the radio through a key, applies table priority, retries a deferred retune (`:2188`), and returns to the schedule.
   - It reads the radio table. Both radios are rows; the FT-897D's path is built now, and the RSP2 stays driven as it is until stage 2.
   - It reports each radio's channel and service to the core for any service (`:1441-1449`), and writes a status the kiosk can show.
   - It sets DIG by CAT on every tune and reads the mode back. The `dig-sideband` host setting and the sideband refusals go (statement 9).
4. *Radio:* gale-key as the gate.
   - Orders come from the controller only. The service comes with the order: no transmit world (`gale_msg.py:105-121`, `gale_key.py:1764`, `:2145`).
   - Band and ID rules come from the table through the loader.
   - Channels come from the table of record; the amateur-plan overlay goes (`:1751`).
   - Identity is per service (`:2123-2125`).
5. *Core:* the service flag on the operator's send path.
   - Messages, received traffic, the API gate, the keying checks and saved routes, as in 3.1.
   - The one route function replaces `world_refusal`.
   - A plain format for amateur.
   - The SIS client to the station controller, one socket per service, submitting only after the y. The core's own burst building goes.
   - Tests rewritten as crossing tests.
   - Automatic modes stay as they are until stage 5.
6. *Kiosk and deploy:* compose for an amateur address.
   - Compose shows the service and sends it in the request. The channel is the controller's choice, shown on the y question.
   - The y question shows service, channel and ID. The transmit-world row goes.
   - The stub follows the core.
7. *Kiosk and deploy:* installers.
   - #19, so HFN words reach the kiosk.
   - #21, because gale-rx is now the controller and its install must be clean.
   - `m110a_tx_file` shipped.
   - `core_channels.py` loads mode and service.
   - `ale-world.path` checked.
8. *Kiosk and deploy:* deploy to Gangleri. Receive first, then the dummy load, then on air.
9. *Owner:* close mars-suite #7 with the new answer (the core asks the controller; the controller orders gale-key).

*Done when:* Alex, at the kiosk only:
- sets the amateur call;
- composes a plain message to an amateur address (D11, lean SIS: the station controller chooses the HFN channel);
- sees the y question name the service, the channel the controller chose and the station ID;
- sees the radio move to that channel by itself, key into the dummy load, and go back to the schedule;
- sees the message end `sent`, with no "didn't answer" notice;
- repeats it on air;
- sends a MARS message into the dummy load as in stage 0, and it still works;
- tries a MARS address on an amateur channel, and an amateur address on a MARS channel, and each is refused on screen with the reason.

*Tests that must pass first:* one crossing test per send path in the core; the table loader's tests; the controller's claim and priority tests against a simulated radio; gale-key refusing an order that did not come from the controller; a check that fails the build when new code names a service outside a table.

**2. The sweep: every program on the tables. DONE 2026-11-29.** Done-when passed, run by agents under the alpha rules; evidence in the record entry of 2026-11-29 13:50Z. Closed by Alex in the question dialog.
- *Core:* the remaining sites of 3.1 and 3.3; `world` becomes `service` with the alias; settings hold a list of services worked; identity and word logs per service from the table.
- *Radio:* radio drivers (D16): gale-rx's FT-897D code becomes the Yaesu 5-byte family behind a per-radio data file; then the Icom CI-V, Kenwood ASCII and Yaesu ASCII families, each with set, read back and compare, and tests against a simulated radio. A radio with no one to test it on real hardware is marked untested in its file.
- *Radio:* the scanner as the RSP2's driver under the station controller, with the core's scanner calls passed through the controller; the scanner's launchers, plans, folders, overflow and trim from the tables (`ale_scan_gangleri.sh`, `ale_scan.cpp`, `ale_engine.cpp`, `merge_plan.py` for any number of plans); LQA by service; `lib_world.sh` and `gale_msg.py` resolvers replaced by the loader; the eight channel copies reduced to one table of record plus imports, owned by the link controller, with the core keeping labels only.
- *Kiosk and deploy:* the service type, the Book editor, settings, the status strip and the per-service rules read from the core's services list.
- *All:* the test harness runs traffic for every service end to end, including trim.
- *Radio, Core:* the service table's column names are checked against FM 6-02.74 chapter III, and the address list's service flag against the UIA word of FTR 1047/3 (section 3.4).

*Done when:*
- the harness adds a third service with a table file, addresses and channels only, with no code change, and its traffic flows and stays in its own logs;
- the build check finds no service name in code;
- the harness adds a second receiver as a row in the radio table with a simulated driver, with no change to the core or the kiosk;
- Alex, at the kiosk, sees the list of services, turns one off and on, and sees its channels leave and rejoin the scan and each service's traffic land in its own log.

**3. The screens work on the real station, both stations. DONE 2026-11-30.** Done-when passed: the round trip
command passed twice unchanged on both stations into the dummy loads, started by Alex (T3 runs 20261130T175909Z and
20261130T180628Z, exit 0), with T2 green (20261130T174542Z); evidence in the record entry of 2026-11-30 18:25Z.
Closed by Alex. Items 1 to 9 are done on both stations (record, 2026-11-29 21:46Z). Items 10 to 14 are what is left. Every broken or unconnected screen or key Alex hits is fixed. Half-built pieces are finished or removed. No operator step needs a terminal.
The item list below replaced the first one on 2026-11-29 (the plan of tyr-phoenix-nest-mars-orchestrator-1129-1408,
handed to the Owner on Alex's word; record 2026-11-29 14:24Z). It widens the list with items from Later that fall under
the aim, marked "added".

*Done before or early in stage 3:* #17 (core af9e956, gale-web ddffdeb); #11 (31f13c6); #19 part 2, the rollback check
(`install_core.sh` `core_old_conf_check`, 6361019); the core README's `--key-results` (documented since ee4a5d4); #9's
remainder and #12 (greybeard-ale 4cd1ec1, not yet on Gangleri); #14, with D7 moot because no plan dial is unnamed; #20
part 1, `docs/voror-station-build` merged (eaae037).

*Ruled by Alex, 2026-11-29* (question dialog of tyr-phoenix-nest-mars-orchestrator-1129-1408): the bench,
confirm-dummy-load, confirm-PTT and first-on-air steps are attested by an agent, by walk. He chose "An agent, by walk"
over "You, at the kiosk" and "Keep them as root steps"; those are that Tyr's option labels. `PTT_CONFIRMED` and
first-on-air then record that an agent saw it, not a person. `docs/gale-tx.md:482-486` changes first.

In order:
1. *Kiosk and deploy:* Gangleri's `~/greybeard-ale` becomes a git checkout from saga, and phoenix_nest_mars is cloned
   beside it; the units (gale-rx, gale-key, the kiosk, the core) run from the checkouts; the part-done stage 1 item 8
   install is finished that way; the stale `~/src/greybeard-ale-rx` clone is retired (Later 13; record 2026-11-28 21:08Z).
2. *Core:* the stage 2 leftovers that show on a screen: the strip's hourly room counts the keys the core hands to the
   station controller (Later 8); COMTRAFSUM no longer counts a written, unkeyed message as sent, and COMTRAFSTAT lists it
   as not delivered; TRAINING shows the real written count and the real scanner; outbox frames after a final result
   (Later 9); a MARS message that shows WRITTEN with one send recorded (Later 7); station_health's `words_last_hour`
   reads every service, and scanner_status's incoming merge drops duplicates (Later 3, 4); (added) whether the core's
   API needs its own client check on `confirm=Y` (record 2026-11-27 03:05Z).
3. *Kiosk and deploy, with Radio:* the bench, confirm-dummy-load, confirm-PTT and first-on-air steps on the screen, in
   place of `sudo gale-key --bench` and the rest (`docs/gale-tx.md:409-411`, `:482-486`), attested by an agent by walk.
   `docs/gale-tx.md` and `docs/station-controller.md` change first. The dummy-load interlock's renewal becomes one of
   those steps (Later 10). The FT-897D is on an antenna, receive only; bench work needs it back on the dummy load.
4. *Core, then Kiosk and deploy:* RADIO shows each radio-table row's channel, mode and claim from the controller's
   status. `receivers_status` lacks the mode, so api.md changes first, and its rows become one per radio as api.md
   already says.
5. *Kiosk and deploy:* the kiosk boot defects found on Har, which hit any host: first start dies with SIGHUP; no
   installer sets `multi-user.target`; ale-health fails on a host with no scanner; no `core.json` without the launcher,
   so the wait page gives no reason; `--services-unlocked` against the root-owned table rule; bundles built on saga
   linking `libsdrplay_api.so.3`; and #22 (added).
6. *Radio:* word rows carry the channel label from the scanner itself, in place of `channels.py names-plan` (Later 6,
   added). MARS scan plans get labelled lines on the station only; no MARS value goes in a repo.
7. *Radio:* #13, the store follow-ups (saga's archive timer is stopped; left: the archiver's code, and the WWV lines only
   in Gangleri's local copy). The WWV decode freeze seen on a WWV block with a decode running (Later 2).
8. *Core:* `test_parts:597`, the resend-drain timing race, and `test_inbox:439`, so the suite passes under load.
9. *Station build:* #20 part 2, the member stick refreshed (the payload is prepared; the stick is not plugged in).

Added 2026-11-29 and 2026-11-30, to close the stage (Alex: "Wait for a real QSL check ... but we run the test between
the two stations", 21:48Z; "Yes, K then y both ways", 00:35Z):

10. *Kiosk and deploy (the walk coordinator):* the test machinery of section 4.1.
    - One deploy script with a hash manifest, and a preflight that refuses on any difference, gale-key's installed
      copy included (#34). `scripts/deploy_station.sh` is on main (0197af8f); the preflight is T2 of rule 9.
    - The round trip as one command on Gangleri, started from the kiosk's "Run test" entry or a systemd unit,
      writing one summary file. Every wait fails at once on a final state, with 60 s caps (greybeard-ale 205ffd8 is
      the first part).
    - The full round trip passes on the stub or loopback first.
11. *Radio:* live receive on both stations' transceivers, brought forward from stage 4 (live receive plan P3).
    Done on Har (live-110a, 6039ecd) and merged for Gangleri's FT-897D (f45028a). The recorder stays for nets and
    debug and is never in the receive path.
12. *Core:* the round trip's fixes (record, 2026-11-29 23:44Z to 2026-11-30 00:57Z): a send's originator fields take
    the address of the message's own service; a bare VZCZC where a service's table assigns no channel designator; a
    received row carries its channel, waveform, data rate and interleave; K refuses overheard rows; the purge keeps
    framed rows that owe a receipt; a Data link frame ACK is kept apart from the Transport receipt. Each station's
    amateur identity is its call with a station digit (1 Gangleri, 2 Har), on the station only.
13. *Kiosk and deploy:* #30, Har's transmit gate from the operator's seat.
14. *All:* while there is no ALE call (stage 4), the round trip parks the receiving transceiver on the test channel by
    a walk on SETTINGS, and restores it after. This is a stand-in only: a scanning receiver is reached by an ALE call
    (Alex, 2026-11-30 08:47Z).

*Both stations, Alex 2026-11-29:* Har's configuration is part of this plan. Har is a dev box, the second station, and
uses the 857Draws unit (the DRAWS Pi as the radio head below the modem, with the FT-857D). The Gangleri/Har pair, each
keying into a dummy load, is the first on-air round trip test. So stage 3 passes on both configurations, Gangleri's
(FT-897D and RSP2) and Har's (857Draws), and the screens are walked on both. The layer splits stay clean (section 2) so
one system carries both configurations: what differs between them is rows in the radio table and a driver, never code
above the Data link. Alex authorised the screen walk of Har, and a second orchestrator.

Left out of stage 3: ARQ, ALE link control and 2G ALE on the transceivers stay in stage 4. Later 5, 11, 12 and 14 stay
in Later: no screen or key depends on them. (Later 1, received traffic as `S_UNIDATA_INDICATION`, is met for bare 110A
by item 11.)

Who: the Owner is greybeard-ale's orchestrator, which holds this file and updates the briefs at the stage's end. *Core*
items are the phoenix_nest_mars Tyr's (Alex, 2026-11-29). *Kiosk and deploy*, *Radio* and *Station build* are
greybeard-ale's. The walk coordinator owns the harness and the test command (section 4.1). The stage ends with the
done-when run on both stations.

*Done when:*
- the screen walks pass on both stations (met 2026-11-29 21:46Z): Alex operates receive, messages, settings and
  channels without "unknown cmd", a dead key or a terminal;
- the round trip command passes on the stub, then, started from Gangleri's kiosk, on both stations into the dummy
  loads, with preflight's hash check passed: Gangleri sends to Har, Har's operator presses K then y, Har keys the
  receipt, and Gangleri hears it live and shows its message acknowledged; then the same from Har to Gangleri;
- the summary file shows every step passed, and the same command passes a second time unchanged.

**4. Modem work finished: the standard stack into the dummy load. DONE 2026-12-03.** All five done-when items met on air. Evidence: choice 6 exit 0, 121 PASS, on main 62ff47da with core 6a275dc (2026-12-03). Closed by Alex in the question dialog.

*Carried from stage 3 (2026-11-30), as they stood, each one held change per T3 (section 4.1):*
- *Kiosk and deploy:* the DUMMY LOAD persist fix (branch `fix/s3-map-gaps`): the confirmation holds until cleared
  (section 4.1 rule 8), retiring Har's one-hour gate; `gale-roundtrip.path` so the kiosk's Run test starts the unit;
  #38 and #39.
- *Core:* phoenix_nest_mars PR 12 (#9, core test flakes).

Dummy load only for MARS until the frequency allocation. This is where requirements R1, R2 and R4 (section 1.1) are met: STANAG 5066 with ARQ, MIL-STD-188-110D Appendix A, and 110A and STANAG 4415 at 75 bps. Built already and not yet in the path: the 5066 node (link set-up, ARQ, modem back end, channel access through ALE; keyed twice into the dummy load on 2026-11-25), the Appendix A modem program (`m110_lan`), and 2G ALE link control on simulated audio.
- *Radio:* the 5066 node goes behind the station controller, in place of the controller's own burst builder. The core's SIS link does not change: it is the lean link of D11, and the core's older direct client retires (D20). Traffic goes with ARQ (Data link: DTS) through the Appendix A modem (Physical), and 2G ALE makes and releases the link (Data link: link control, by `S_HARD_LINK_ESTABLISH` or the controller's own choice). The confirm then means delivered, and messages over the size limit go as pieces.
- *Radio:* the harness tests for the 5066 node, the modem interface, 2G ALE and the serial-tone waveforms are drawn from the JITC conformance test procedures for STANAG 5066, MIL-STD-188-141B and MIL-STD-188-110B (section 3.4). They run under the test rules of section 4.1.
  - *Radio:* the JITC conformance tests for ALE calls (added 2026-11-30, record 21:40Z), each a roadmap entry only, no build now:
    - group call: slotted responses, each slot on time;
    - AllCall: received, no response keyed;
    - AnyCall: slotted responses.
  - Each of the three, when built, widens the `ale` grant to that call type. Until it is built, the refusal of that call type under `ale` stays tested.
  - The standing mode `ale` is ruled (Alex, 2026-11-30): a station answers ALE calls automatically. The grant covers answering individual calls addressed to the station's own self-address only, never group or all-station calls. Every per-key gate stays.
- *Radio:* 2G ALE link control on the transceivers: a station reaches a scanning receiver by an ALE call (141B Appendix A), the caller links it onto the channel, the traffic follows on the link, and the link holds the channel for the reply (Alex, 2026-11-30 08:47Z). This retires stage 3's parking stand-in.
- *Radio:* R4, 110A and STANAG 4415 at 75 bps (75S and 75L) on a radio, transmit and receive, and over the Appendix A link (integration plan stage 11, step 6; steps 1 to 5 are done in the modem).
- *Radio:* the 110D waveforms the tables offer pass their table SNRs (#23).
- *Core:* the Transport layer takes its delivery from the ARQ confirm; received traffic comes up as `S_UNIDATA_INDICATION`; a plain burst stays available for a station that does not run 5066.
  - *Core, SIS-01 (Alex, 2026-12-01; Codex audit, RC-06 beside it):* today the core sends non-ARQ and treats
    `S_UNIDATA_REQUEST_CONFIRM` as "sent locally". In STANAG 5066 Annex A that confirm means delivered, and it is
    ARQ-only. With ARQ the confirm becomes real delivery, and non-ARQ gets its own local "sent" signal. This starts
    only after the ALE timing milestone (Har's answer within Twr, choice 6).
- *Radio:* the re-encode verdict deployed to Gangleri (#15); the decode lag (#10); the 907a484 re-decode read, and its branch merged or closed (keep the FLAC); gale-term's `k` path removed or put through the controller.
- *Kiosk and deploy:* compose offers each waveform the message's service lists in its table.
- *Radio:* live receive on every radio (added 2026-11-29, record 18:09Z). Each radio's receive audio is decoded in near
  real time, ALE and the 110A modem, so the reply windows of MIL-STD-188-141B (Tw, Twr) and STANAG 5066 Annex C (EOT,
  link turnaround, ARQ timeouts) can be met. The FT-897D and the 857Draws unit are included, and the RSP2 scanner is one
  more radio, not a special case. The recorder stays beside the live path, for nets and debug, and is never in the
  receive path. The layers stay split at the same place in the API for every radio, so radios remain interchangeable.
  The plan is greybeard-ale `docs/live-receive-plan.md`. Its P3 (live 110A on the transceivers) moved to stage 3
  (item 11); what stays here is live ALE on every radio and the reply windows. Recorded decode for nets and debug may
  run on a big brain (munin or another compute server), never in the receive path.

*Short audit list, after the ALE timing milestone (Har's answer within Twr, choice 6)* (Alex, 2026-12-01, from the
Codex audit, `docs/audits/mars-procedural-findings-register.md` on phoenix_nest_mars `main` at GitHub (origin),
merged by PR #19; it is not on saga's main). Alex: *"Add these to ROADMAP v2.20; don't adopt Codex's 9-phase plan."*
Alex: *"None of this starts before the ALE timing milestone (Har answer within Twr, choice 6) is done."* Each finding
is checked by a test when it's picked up. If the test passes, the finding drops. No separate review step.
- *Core, RC-06 and RC-07:* "Delivered" shows for queued forwarding and for a next-hop receipt. Fix the wording and
  the state. RC-06 ties to SIS-01 above.
- *Core, RC-E01:* a receipt may attach to the wrong resent copy. Write a T0 test first; fix only if it fails.
- *Kiosk and deploy, ALE-01:* show the 141B quality scale (0 to 30, 31 = unknown) beside SINAD.

*Done when:*
- Alex keys each offered waveform from compose into the dummy load, 75S and 75L included, and the station's own receiver shows each with a content mark;
- one station reaches the other, which is scanning, by an ALE call, and the message follows on the link (met
  2026-12-01, choice 6 at greybeard-ale 45ddc2ef, log `local/test-menu/20261201T140441Z-6.log`; marked done by Alex):
  Har called on 03DALE, off Gangleri's 14BALE park; Gangleri's RSP2 cued in 682 ms; the FT-897D retuned in 892 ms;
  the answer came inside Twr with 169.8 ms to spare. Gangleri's `status.scan_cue` and `status.ale.last` back it up.
  A Twa end of the idle link is a valid 141B end (Alex, 2026-12-01);
- the harness passes a message with ARQ between two stations through the 5066 node, the Appendix A modem and an ALE link, with a lost frame resent (met
  2026-12-02, choice 6 at greybeard-ale 35ffa452, log `local/test-menu/20261202T013033Z-6.log`; marked done by Alex):
  the test drop took the message's 3rd data frame and Har's node resent it 22.6 s after it first went; the text arrived
  whole and in order, the receipt went back by ARQ, and both screens show "delivered by the link (5066 ARQ)";
- a burst sent by either station is decoded live by the other inside the 141B and 5066 reply windows, on both stations;
- Alex sends a message with ARQ from the kiosk to a second station (the second station of "Beside the stages" when it is ready; otherwise a second receiver or the harness's far end) with Gangleri keying into the dummy load, and sees it end delivered.

**5. The station runs itself. DONE 2026-12-04, closed by Alex.** T1 proof green on Codex's branch test/stage5-standing-routing (3678ffc3); marked "needs station" until its dummy-load walk runs. Read first: ACP 193 (A), "Ground Routing Protocol for ALE", and MIL-STD-188-141B D.5.2.4 and D.5.2.6 (section 3.4), so routing follows the standard before a design is written. Routing, automatic acknowledgements and standing grants, per service, as each table allows, with Alex watching. Automatic sends follow table priority and each stays inside its own service. A call to this station heard on the RSP2 moves the FT-897D to that channel (station design v0.2's cue). *Core* with *Radio* and *Kiosk and deploy*.

*Done when:* each mode is granted with one y on the kiosk, given by the test harness walk, which stands in for the operator (Alex, 2026-12-04); the station answers and routes on its own; EMCON on revokes every grant, checked by a step of choice 6 that is proved on T1 first; the grants show on screen by service. Routing through a third station is not part of this done-when: it is shown in alpha testing, beside the stages, as new stations are onboarded (Alex, 2026-12-04).

**6. Single-channel 3G ALE (requirement R3). DONE 2026-12-04, closed by Alex.** Alex, 2026-11-30: *"single channel 3g ale is a stated goal."* The 3G ALE work in greybeard-ale (`docs/ale3g.md`: detect, decode and generate BW0 to BW6 on files) is put on a radio as a link controller under the station controller, beside 2G ALE, with STANAG 4538's single-channel link set-up and the reply windows met live. Which revision of 141 (B, C or D) the requirement means is settled from the standards first. *Radio*, with *Core* only if the link control interface (D.4.2.8) needs it.

*Done when:* one station links to the other by single-channel 3G ALE into the dummy loads, and a message follows with ARQ and ends delivered.

**7. Voice: MELPe and Codec2. DONE 2026-12-04, closed by Alex.** T1 proof green on Codex's branch test/stage7-voice-t1 (2228909c); marked "needs station" until its dummy-load walk runs. Alex, 2026-11-30: *"melpe and Codec2 should be included."* The integration plan's chain, ALE to the serial-tone modem to voice, receive and transmit (greybeard-ale `docs/integration-plan.md`, its definition of done and stage 4), comes onto the station.
- *Radio:* MELPe (STANAG 4591, from the modem repo) and Codec2 (kept with its licence, LGPL 2.1, David Rowe) as the two vocoders, carried on the waveforms the standards set for digital voice; which modes carry which vocoder is planned from the standards before code.
- *Radio:* receive and transmit on every radio, through the same Data link and Physical split as data (section 2), never through VOX.
- *Kiosk and deploy:* voice on the operator's screens, offered per service from its table (formats and modes are table columns).
- *Radio:* the harness tests voice end to end on files, then into the dummy loads, under section 4.1.

*Done when:* each station sends a voice transmission with each vocoder into the dummy load, and the other decodes it live and plays it.

**8. The release: a box a member can use.** Alex, 2026-11-30: *"we should wait until the system is finished before we start finalizing the image work, testing upgrade and roll back on a dev box was really time consuming because every code change cost a deployment run."* So this stage starts only when stages 3 to 7, and the block beside the stages on the operator work the core already serves, are done. Until then, no session finalizes the factory image or rehearses upgrade and rollback on Gangleri or Har; dev deploys follow section 4.1 only.
- *Kiosk and deploy:* the factory image (greybeard-ale `docs/factory-image.md`) finished as the one image; greybeard-ale owns it.
- *Kiosk and deploy:* first boot. Settings come on a USB stick, mailed encrypted, with the passphrase sent separately. With no settings USB the box starts in amateur with no prompt, on the public amateur table and public default keys.
- *Kiosk and deploy:* install, upgrade and rollback rehearsed on a clean box, once, against the finished system.
- *Owner:* the public repo. A new, fresh-history, sanitized repository built by allow-list. Agents list and flag every candidate item; *"the agent cannot make the cui/fufo decision"*: Alex rules on each. No keys, rosters, CUI, real calls or frequencies, no MARS cipher, and nothing of brain_core.
  *Superseded in part 2026-12-14.* Keep the public repo; approved call signs KY4OLB, N2CKH, G4GUO; only US amateur frequencies; rest REDACTED. (audit docs/appliance-ready-done-when.md, row 5.4)
- *Owner:* how boxes reach members: Alex ships them, or installs over the MARS VPN. *"we dont update ppl."* Leadership cannot recommend or push software.
- *Owner:* D8 (the first restricted service after MARS) is asked, since it decides what a shipped box carries.
- *Radio* with *Owner:* what the release carries (Alex, 2026-12-04). The MELPe reference code was given to Alex through his MARS/DoD chain of command to include in the application, so it ships. The SDRplay API is installed by hand from the terminal by Alex until legal determines the emergent need for this application to be Level 0 ready. The installation never needs internet access, even when a user acknowledges the SDRplay licence.
  *Superseded in part 2026-12-14.* MELPe never ships; works once the member adds it; Codec2 ships. (audit docs/appliance-ready-done-when.md, row 5.2)

*Done when:* a box built only from the image and a mailed settings USB starts, with no terminal step, into a working station; the same box with no USB starts in amateur; Alex approves the public repo's contents item by item.
From the capability check (v2.20), also
- a first-time member, from power-on, sends one message using only the Operate layer, in under 10 keystrokes beyond
  the text, with no guide page opened (gale-web spec section 8, the member complaint about MSC's complexity);
- a station backup restored onto a rebuilt box keeps the station's card, and a member handout loads at first start;
- the box offers only the radio families walked on a real radio (the block beside the stages, item 5).

**9. The operator tutorials. The last stage.** Alex, 2026-11-30: *"we developed github.com/Alex-Pennington/gale-web-tutorials to support the operators work these will be the last thing we do after the station is ready to deploy."* This takes the AI-guided operator's place (D18: out). It starts when stage 8 has the station ready to deploy. The tutorials follow the finished screens; a screen that changes after this stage starts brings its tutorial with it.

*Idea (Alex, 2026-11-30): tutorials tested by the walks.* Alex: *"when I comes time to create the tutorials we will be able to use the walks scrits fullduplex, testing the tutorials and the kiosk match."* A walk is already a tutorial in script form: a key, then the screen expected. Each tutorial step names the walk step it matches, so one run checks both ways. The walk proves the kiosk still does what the tutorial says, and a kiosk change that breaks a tutorial fails the run, so tutorials can't drift. Walks start where an operator would, bringing the kiosk to MAIN first, the same start a tutorial assumes. Walks must be written against the real kiosk's screen, not the stub's.

*Done when:* each operator task on the finished station has its tutorial, walked against the station from the operator's seat.

**Beside the stages: the second station.** Alex, 2026-11-27: "issue 18 was done in parallel to the draws work. also the second test host 'har' has arrived". This is hardware set-up by Alex's hands, with *Station build*. It runs beside the current stage and changes no appliance code. What it finds wrong in the appliance goes under Later.

Where it stands, 2026-11-30:
- Har is set up as an alpha dev host from checkouts (`docs/har-dev-host.md`), with the kiosk on tty1 and its store on its
  USB SSD. Its arrival check (M4) passed on CPU (37.5 % of 8 CPUs) and is incomplete: WWV and noise were not measured.
- The 857Draws unit is Har's radio: live RTP receive to Har, the authorised channel check and live 110A run on boot. It
  has keyed into its dummy load in the first two-station round trips (2026-11-29 17:54Z).
- The Pi's plan is `stations/draws-pi/` on phoenix_nest_mars `feat/draws-station`, still not merged (7 commits ahead
  of `feat/appliance-core` on 2026-11-30; `feat/draws-txmeter` 4 ahead).

Left, in order:
1. *Station build:* the passband sweep of both radios (checklist step 16), with the RSP2 as receiver, so a one-way
   failure can be told apart from a radio's filter.
2. *Owner* with *Core:* `feat/draws-station` and `feat/draws-txmeter` landed or closed, so the plan does not stay on a
   side branch.
3. *Station build:* Har's M4 check finished (WWV and noise).
4. *Station build:* the SDRplay RSPdx-R2 added as a radio-table row when it arrives (whether ale-scan's SDRplay API
   version drives it is not established).
5. Har installed by the installers alone moves to stage 8, with the image (Alex, 2026-11-30).

*Done when:* the passband sweep is recorded for both radios, and Har's M4 check is complete.

Where it joins the stages: stage 4's last test uses it as the far end.
**The second station as one terminal (D17).** Alex's summary "for the use of the har/rpi/draws/ft-857 when it comes time to use them in concert as a terminal" is kept whole in `/home/rayven/msc-handoff/second-station-rf-terminal-2026-11-27.md` on saga. It is built: the Pi is the radio head at the Physical layer, below the modem and ALE; it takes a channel designation, never a raw frequency; it does not choose a link, run ARQ, queue or decode; one order is one transaction; and its safety list (receive on start-up, no keying when state is uncertain, authorised channels only, one transmit at a time, a longest key time, state read back by CAT, radio control apart from any operator program) holds. Its open points are closed as built (D17, 2026-11-29 18:46Z). Har runs everything above the radio head.

**Beside the stages: alpha testing.** Alex, 2026-12-04: routing through a third station moves out of stage 5 into alpha testing. It is shown as new stations are onboarded, once a third station is on the air. It runs beside the stages and holds up none of them.

**Next after stage 5's gaps: the kiosk's idle-CPU notice.** Alex, 2026-12-04: when CPU stays high while the station is idle, the kiosk tells the operator on screen and names the busy process, because high CPU in an idle period can be a sign of malware. It is built in order, once stage 5's last gaps (#119 and choice 6's EMCON check) are closed, and not ahead of them. It reads the light health monitoring installed on the dev boxes the same day (per-process CPU, memory, temperature and fan, about once a minute, kept locally, read-only). What counts as "idle" and "stays high" is set from those measurements before code. *Kiosk and deploy* with *Radio*.

*Done when:* on a station with no key, send, decode or recording move in progress, a process held busy past the threshold brings a notice on the kiosk naming it, the notice clears when the load ends, and a test walks both on T1 and on the stations.

**Beside the stages: the operator screens review.** Alex, 2026-12-05, chose "Add the block" in the coordinator's question dialog. The option text read: "I land the block as drafted. It is done when plan phases 1-7 are merged and the walk is green on both layouts." That is an option he chose, not a sentence he typed. The review of the operator screens is in `docs/ui-review/` (`SUMMARY.md`, `PLAN.md`, `tester-script.md`). It runs beside the stages and is done before stage 8, so stage 9's tutorials are written against the final screens.
**Screens review done.** (audit docs/appliance-ready-done-when.md, row Screens review)

The practice mode is named "Practice traffic" (option chosen in the same dialog, 2026-12-05).

Alex, 2026-12-05, typed in the coordinator's session. His spelling is corrected, as he instructed the same day: "always correct my spelling". His ruling on the review's choices: "So... choose the option that fits the standards best and when there isn't a clear one choose yourself and note it." On the screens' style: "Also I have a feeling that this will be something that gets changed many times. The original author of the MSC suite uses a Qt Style config to set all this up let's roll that into the roadmap, I'm not sure how the walk works but letting the UI/style sheet tag each input output could make the walk easier and allow the text the operator sees to be distinct from what the system and agentic operator/debug/testing agent wants." And: "OK also look at the MSC style for inspiration but no need to copy it, best practices still rule". So the review's choices are made by the standards, else by the coordinator, and each is noted. The screens get a style sheet, every input and output gets a tag, and tests and agents read the tags, not the operator's text. The choices and the design are in `docs/ui-review/PLAN.md`, "Choices made" and Phase 0.

*Done when:* `docs/ui-review/PLAN.md` Phases 1 to 7 are merged, with the task walk (`apps/gale-web/e2e/walk.spec.ts`, tasks a to h) green on both profiles.

**Beside the stages: the operator work the core already serves (v2.20).** From the capability check of
2026-11-30. The core has the calls and their tests; the kiosk has no screen
for them, and no stage's done-when uses them. It is kiosk work, under the rule that a feature is done only when its
screen and its guide page ship, and it touches no radio code, so it runs beside stage 4. It is done before stage 8.

1. *Kiosk and deploy:* run a net. Open a net from the schedule or by hand, with its roster and channel; check stations
   in by hand and see the ones the core checks in by radio; send the net call-up (ACP 126, to ALL, through the y);
   see who is missing; close it. Core: `net_open`, `net_checkin`, `net_checkout`, `net_status`, `net_list`,
   `net_close`, `net_callup` (core `docs/api.md`, "Nets" and "Net call-up").
2. *Kiosk and deploy:* duty and the station log. On and off duty with a turnover note for the next operator; a note,
   COMSPOT or BEADWINDOW entry (`duty_on`, `duty_off`, `duty_status`, `log_add`).
3. *Kiosk and deploy:* the monthly report, shown and sent as a message from MSG-REPORTS (`report_monthly`). Its layout
   is the appliance's own, because MARS's form was not available to copy; Alex says whether a MARS form replaces it.
4. *Core, then Kiosk and deploy:* working a station that still runs MSC. The core already speaks MSC's plain traffic,
   CP's chat form and its ack and resend rules (core `docs/cp-link.md`); the kiosk has no way to set a station's link
   format (`link_format`) or send a CP chat (`send_chat`). Plain text only: the MARS cipher stays out by any route.
5. *Radio:* each radio family a member box offers is walked on a real radio, not only the simulated radio of stage 2:
   the Icom CI-V family first, on an IC-7300 when one is on the bench; the LDG AT-200PC through its own daemon when it
   arrives (Later, carried item 11).

*Done when:* at the kiosk only, Alex opens a net from the schedule, Har is checked in by radio when it is heard and
another station by hand, the call-up keys into the dummy load through the y, and the net closes with its check-ins in
the station log; Alex goes off duty with a turnover note and sends the month's report as a message; a message and a
chat go both ways with a station set to plain (a station running MSC if one is available, else the harness's far end
set to plain).

**Parked: on-air MARS.** After the frequency allocation. Then Alex sends a MARS message on air from compose and y.
Alex, 2026-12-09: "wait for the freq alloc".
**Parked:** a real SHARES or CFARS table (D8, asked in stage 8); Mercury receive; the big-brain compute server (it may take recorded decode for nets and debug, stage 4).
Mercury send and receive. Alex, 2026-12-09: "hold this as it bears an interop question". Alex, 2026-12-09, chose "Keep it held".
**Out:** the AI-guided operator (D18, Alex 2026-11-30). The operator tutorials take its place, last (stage 9). For
help only, not for operating, #167 (agent help in the GUIDE screen) supersedes this (Alex, 2026-12-07).

*Superseded 2026-12-14.* "Item 9 stays (Recommended)". (audit docs/appliance-ready-done-when.md, contradiction 13)
**After the roadmap: WWV clock (engineering, debug, user feature).** Alex, 2026-12-01: *"The wwv needs to be disabled
while we proof the rest of the system. It is just for engineering, development, debug and as a feature for the user
added after the current road map items."* Until this item is taken up, `--fresh` keeps WWV off on Gangleri's scanner
(section 4.1, rule 12, (d)). Found while it ran, and left as found:
- *Radio:* back-to-back WWV blocks while unconfirmed. ale-scan sets the counter fix's next try 15 min after a block
  starts (`src/ale_scan.cpp` around line 2508, `count_retry_at`), and a block is due while the stream has no counter fix
  and that time has passed (around line 2490, `need_count_now`). A block runs up to 25 min, so one that ends
  unconfirmed makes the next due at once, though the log says "next try in 15.0 min" (around line 2750,
  `wwv_retry_at`). On 2026-12-01 Gangleri ran a 20 MHz block from 14:19:58Z to 14:44:58Z, unconfirmed, and a 15 MHz
  block from 14:45:18Z; during a block only the plan channels inside the WWV tuning span are decoded, so a call on
  03DALE went unheard (choice 6 at 3f08028d).
- *Core:* `scanner_status` loses digits on Unix times: it gave `last_wwv_unix` and `stream_unix` as 1796140000.0
  (15:46:40Z) where the controller's `scan_status` gave 1796136298.806 (14:44:58Z) and 1796136303.793.

## 8. Duet's handoff, reconciled

| Handoff item | Now | Left |
|---|---|---|
| Core asks 37 and 40 | Built as "MARS only", against the design | Stage 1, item 5 |
| Core ask 39, outbox write-back | Done, on Gangleri (62ab4d7) | README `--key-results`, two tests (stage 3) |
| gale-key review items | Done, on Gangleri | Becomes the gate under the controller (stage 1) |
| gale-rx on Gangleri | Running, MARS receive only | Becomes the controller (stage 1); #21 |
| Settings and worlds in gale-web | Done, on Gangleri | Transmit world retires (stage 1); services list (stage 2); #17 (stage 3) |
| HFN plan, world-file restart unit | Merged (8d2df96) | Read from tables (stage 2); HFN words on the kiosk (#19, stage 1) |
| `tuner_channel` on each tune, core ask 38 | Done | The controller owns the channel report (stage 1) |
| Re-encode follow-up, 907a484 re-decode | Hold stands; running on munin | Stage 4 |
| Station build docs | Not merged | #20 (stage 3) |
| DRAWS Pi second-station plan (phoenix_nest_mars `feat/draws-station`), written 2026-11-25 | Checklist run to step 17 by Alex, 2026-11-27. Branch not merged | Beside the stages |
| The HP of `docs/terminal-plan.md` | That plan is stale since 2026-11-25: the terminal is Gangleri. An HP EliteDesk 800 G5 arrived 2026-11-27 as Har, the second test host | Beside the stages; D17 |
| mars-suite #7 | Open | Stage 1, item 9 |

## Later
Items wait here until their stage is current. Later items written before 2026-11-29 are in the record
below, as they were written.

### A USB recovery and engineering tool (idea, Alex, 2026-11-29)

A separate bootable USB stick that makes an RF engineer's bench, used by hand with nothing automated, to
diagnose this station or a remote signal: *"akin to a communications monitor"*. In Alex's words, *"a usb
recovery tool"*.

From Alex, 2026-11-29:
- **It is a desktop with engineering tools, and also a recovery or safe mode.** Nothing records what is
  transmitted or received.
- **Hand keying is allowed.** The engineer may key the radio by hand from a tool, into the dummy load or
  an antenna, at a power they set, with no y question, schedule or caps. ("Hand keying allowed" is the
  planner's option text, which he chose.)
- **The tools are prebuilt,** including the SDRplay API tools (*"i meant prebuilt, yes since we are
  already unsing the sdrplay api"*), for spectrum and waterfall displays of the radio stream.
- **The RigExpert AA-30.ZERO is mounted on an Arduino Uno,** which can run code written for it or pass
  its serial line through.
- **The tool selection is the key work.** In his words: *"what tools have i needed in the past. o8stn and
  the raspberrypi ham community alsready have some great lists as to what tools are avaliable usefull
  and how to use them."* Places to start:
  - OH8STN's Off-Grid Ham Radio, https://oh8stn.org ("o8stn", the planner's reading);
  - HamPi, https://github.com/dslotter/HamPi;
  - the OARC wiki's Pi software list, https://wiki.oarc.uk/pi_software.

### MELPe 2400 on the air (Alex, 2026-12-04)

Test MELPe 2400 (110A 2400V, uncoded) on the air. Through dummy-load leakage it is marginal: every 2400V burst at 10.8 dB
or better was bit-exact on 2026-12-04, and those at 9.3 and 10.7 dB were not. Alex ruled the 10.7 dB result in choice 6 a
pass ("the link is the problem not the code"), with this note to test it on air.

### SSB voice nets (idea, Alex, 2026-11-30)

Alex, 2026-11-30: "the operator will also use the appliance durning voice (ssb) nets." He wants it recorded as an idea only: "we dont want to distract from the work at hand." No stage takes it yet.

Why it's a gap: stage 7 covers digital voice only (MELPe and Codec2). The radio table has no sideband column ("all digital traffic is upper sideband"). The net item beside the stages assumes a data call-up.

During an analog SSB net, the appliance might:
- **Tune:** set the net channel and its voice sideband by CAT, from the channel table. This needs a voice-mode column in the radio and channel tables.
- **Bring the net up:** make an ALE call to the net, then the operator talks on the radio's mic. Never VOX. The 10-minute ID still applies.
  ~~*Superseded in part 2026-12-14.* No ID on the dummy load. On air the ID is the ALE sounding with the call sign, every 10 min and at end of contact.~~ *Correction 2026-12-17:* that line was not Alex's ruling. Alex, 2026-12-17 (question dialog): "I never made a ruling other than to stick to the standards. The STANAG standards!" (audit docs/appliance-ready-done-when.md, row 2.7)
- **Net control:** keep the roster, log check-ins by hand as stations are heard, and keep a traffic list.
- **Afterward:** the net log feeds the station log and the monthly report.

### MIL-STD-188-110A under FCC Part 97 (notes, Alex, 2026-11-29)

Alex added notes on using the 110A serial-tone waveform in the amateur service: `docs/m110a-part97.md`.
In brief, they say all its data rates, 75 to 4800 bps, short and long interleave, may be usable on HF
under Part 97 since the 2024 change from a 300-baud limit to a 2.8 kHz bandwidth limit. That holds
provided the emission stays within 2.8 kHz, nothing is encrypted, and frequency privileges are kept.
They also recommend a Part 97 profile and bandwidth measurements for the USB recovery and engineering
tool above.

They are a chat assistant's answer and have not been checked against 47 CFR. Read them as unverified
until they are. They concern the amateur service only.

### Carried out of stage 2 (2026-11-29)

*v2.20 note:* stage 3's items 1 to 9 closed items 2, 3, 4, 6, 7, 8, 9, 10 and 13 below (record, 2026-11-29 16:59Z and
21:46Z). Items 1 (for bare 110A, by stage 3 item 11), 5, 11, 12 and 14 stay open. The list is kept as written.

Found in the sweep or at its close, and not fixed. Item 1 goes to stage 4. For items 2 to 14 the
sources name no stage. Items 8 to 12 were already in the record; they are carried here and are still
open.

1. **The core takes no FT-897D decode in as received traffic.** The core watches only the RSP2's
   captures folder. gale-rx publishes the 897's listing to `rx897/captures`, and that listing carries no
   service and no label. Stage 4, where received traffic comes up as `S_UNIDATA_INDICATION` (section 7).
2. **The WWV decode freeze is deployed but not yet shown.** gale-rx freezes park and net decodes during
   the scanner's WWV clock block (greybeard-ale 2f4519c, on Gangleri). It has not yet been seen on a WWV
   block with a decode running.
3. **station_health's `words_last_hour` still counts only the station log.**
4. **scanner_status's incoming merge has no dedupe.**
5. **There is no `--SERVICE-lqa` host override.**
6. **Word rows carry no channel label.** The interim is a written departure: `tools/channels.py
   names-plan` writes the core's station-only names file from the table of record, set as `scan-plan`
   in `appliance.conf` (greybeard-ale 2d6a57b, `docs/station-controller.md`). The lasting fix is for the
   scanner to write the label into each word row. Related, from the 2026-11-29 04:12Z entry: MARS scan
   plans have no labelled channel lines, so a capture cannot be ordered on a MARS channel by label.
7. **A walk MARS message shows WRITTEN with one send recorded,** while the walk reported it sent.
8. **The strip's hourly room does not count controller keys.** Carried from stage 1 (record,
   2026-11-28 22:53Z: "That's a core change") and again at 2026-11-29 04:12Z. Still open.
9. **Outbox frames.** The core's outbox keeps frames that gale-key has moved to sent (record,
   2026-11-29 04:12Z). Still open.
10. **The dummy-load interlock dates from 2026-11-26 and is untouched.** Bench and first-on-air
    prepares need it renewed by the root step (record, 2026-11-29 04:12Z). Still open.
    *Note, 2026-11-29 (stage 3 item 3, branch feat/s3-bench-steps-on-screen): the bench, dummy-load, confirm-PTT and first-on-air steps are on the kiosk's screen now, ordered through the core and the controller, with the markers written by gale-key's root approver; the sudo steps are retired (`docs/gale-tx.md`, "The steps on the screen").*
11. **No LDG tuner daemon on Gangleri (tuner-via-core).** gale-rx can tell the tuner itself, but
    Gangleri has no LDG daemon, so `tuner-via-core = yes` is set there and the core keeps forwarding the
    frequency to the tuner for one release (record, 2026-11-29 04:12Z). Still open.
12. **INVENTORY.md against section 3.4, and the `scan_set` and `uia` proposals** (record, 2026-11-29
    04:12Z). Still open.
    - PC-ALE-PAL is read for framing only, cited and never copied, and the adviser's files are not
      opened. That follows the INVENTORY.md white-room ruling. Section 3.4 still calls his files "the
      source", so the two records disagree.
      *Superseded 2026-12-14.* N2CKH and G4GUO GPLv3 grants; only MELPe excluded. (audit docs/appliance-ready-done-when.md, row 6.10) Recorded in [docs/grants.md](docs/grants.md).
    - Proposed renames: `receive.scan_plan` to `scan_set` (FM's Scan Set, the MIB's radioScanSet), and
      an optional `messages.uia` column (FTR 1047/3). Whether MARS addresses carry a registered UIA is
      NOT DETERMINABLE from the library.
13. **Gangleri's `~/greybeard-ale` is a copied tree, not a git checkout.** greybeard-ale `CLAUDE.md`,
    "Alpha: develop on the host", calls for real git checkouts there, cloned from saga (and the record,
    2026-11-28 21:08Z, names it the first step). Its `DEPLOYED_COMMIT` reads 4128528, which is stale.
14. **The proofs page's on-air counts stay at 24 Nov.** `tools/proofs_onair.py`'s default engine host is
    munin.internal, which returns no MARS LQA rows since the records moved to Gangleri (2026-11-26). So
    the proofs inbox's `onair.json` stays at its 24 Nov counts until the tool reads Gangleri.

### Added in v2.20 (2026-11-30, from the roadmap review)

1. **The core's `docs/stanag-5066-client.md` describes the pre-D11 link** (TCP port 5066, SAP 3). Rewritten or retired
   with D20 in stage 4.
2. **STANAG 4203** (radio control, named in Alex's D17 summary): no copy in the library. Read it when one comes in.
3. **MIL-STD-188-110B Appendix C (STANAG 4539)** was heard on a net on 2026-11-25 and there is no decoder. No stage.
4. **Mail retrieval by a station that calls in** (141B Appendix E, HMTP; 5066 Annex F): no stage. Read with stage 5.
5. **Unread standards** that may bear on later stages: 141B D.5.3, 5066 Annexes G and I, FED-STD-1045A, the NTIA ALE
   handbook.
6. **Propagation prediction and the Station Mapper** (phoenix_nest_mars `src/propagation`, VOACAP; `src/smlinux`, the
   NCS map) are not in the plan. Alex says whether the appliance carries either; "were only building one thing".
7. **The RFI collector at the message center:** Alex undecided (amateur task). No stage until he rules.

### From the Codex audit (2026-12-01)

Alex, 2026-12-01. Source: `docs/audits/mars-procedural-findings-register.md` on phoenix_nest_mars `main` at GitHub
(origin), merged by PR #19; it is not on saga's main. The audit's short list is in stage 4, after the ALE timing
milestone. The rule in stage 4's audit list applies.

1. **Dual precedence and duplicate counting** (the audit's MF-02, MF-03, PQ-05 and RR-03; MI-E01). Backlog, no stage.

🤖 Generated with [Claude Code](https://claude.com/claude-code)

---

# The record

Each entry was a comment on issue #18, in the order they were written. Times are UTC. An entry edited after it was written gives both times.

### Carried out of stage 3 (2026-11-29)

Found during stage 3 and not fixed. No stage is named for them.

1. **K then n on a real received message is not yet walked on a station.** Neither station holds a message that takes a
   QSL receipt (Gangleri's in-box holds only modem decodes; Har's is empty). The stub walk proves the undo
   (`tools/walks/stage3-stub-only.walk`, `stage3-qsl-n.walk` waits on a plain ACP 127 message).
2. **messages-received is not walked on Har,** whose in-box is empty.
3. **One Esc and the "read again" line cover only the stage 3 screens.** Keys, Forms, Station, Guide, BBS, Tuner,
   Resends and Details keep two-Esc boxes and a silent g.
4. **After a lost connection the kiosk says a message "stays written"**: it cannot read what the core undid.
5. **The stub does not model PNA1 traffic "acknowledged on the air"**, which takes no receipt.
6. **heard_stations names a channel from the scan plan on the LQA path**: LQA records carry no label. HEARD and CALLS
   agree on Gangleri today because both read the same scan plan; gale-rx would have to write the label into its LQA
   records for HEARD to follow the label everywhere.
7. **Har's names-file is an interim** (`docs/har-dev-host.md`): remove it once a new word on Har shows its label.
8. **Two Har recordings (18:00Z, 19:00Z) gave no 110A burst candidates at all**, against 186 on 17:16:49Z. Not looked
   into.
9. **Send A's sample time on Har is 1.3 s before Gangleri's key time**: a clock or recording-stamp difference, not
   explained. Corrected 22:39Z: the burst's start_s gives 17:49:55.5Z, about 0.5 s before the key, within the
   recording's ±3.3 s sample-to-wall-time uncertainty.
10. **The 110A content check reads Gangleri's and Har's decoded bursts "content not verifiable"** (window check).
    Fixed 2026-12-08 (#15, 3b464cce): the check equalizes on the known probe symbols, so a decode through a radio's
    SSB passband gets an honest verdict.
11. **Har's rx-sched install still ships the modem set from tree 9f7330916c27**; Gangleri's engine moved to
    c36083754684 (#26).
12. **`repair_captures.tests_ok` has no baseline row** in `tests/baseline.json` until `tests/run_all.sh --record` runs.
13. **Gangleri's OUTBOX holds four written messages from before the stage 3 walks** (`<id>-1, -4, -5, -7`), untouched.
14. **MARS traffic is built UNCLAS only.** The ACP-127 training guide on file shows MARS using EFTO plaindress
    (ZNY EEEEE). The core builds ZNR UUUUU, and treats EFTO as a marking (ACP 127 US SUP-1(K) 203.A), not a format.
    Core ee0b898 makes no change.
15. **BBS auto_qsl still answers plain traffic only** (core 7a715fc): K's receipt rule now covers framed traffic, but
    the BBS's automatic receipt does not.
16. **Receipts queued before core 7a715fc have no inbox_receipts row**, so K does not count them as already sent.
17. **Live 110A reports no decode quality** (greybeard-ale#33): m110_lan gives it only in free-text logs.
18. **One station keypair, not one per service** (core): the keypair is named by the station call. Until each service
    has its own, a send whose service address is not the keypair's call goes unsigned with a stated reason, and the
    card, bundle and tape sends are refused in that service (interim on the core's address-fix line).
19. **Station cards cannot be exchanged from the screens** (core card_send, card_import, card_check; gale-web).
20. **Whether a real MSC station ends its ACP 201 chat lines is unknown** (core ad907ab ends ours with CR LF). If it does
    not, its back-to-back receipts would merge into one row on our side.

## 2026-11-26 18:37Z

Later: #17 (four gale-web calls the real core lacks) belongs to stage 1. Core-side features 3487c30 has that gale-web doesn't show yet (channel world/label and frequencies, schedule plan/index/mode, record classes, add-heard row) also stage 1, only if Alex needs them to operate.

## 2026-11-26 18:43Z

Later (stage 1): core test_parts fails at test_parts.cpp:594 (resend queue never empties) on 3487c30 and on 62ab4d7; test_inbox:439 intermittent. Not deploy-blocking.

## 2026-11-26 19:31Z

Later (stage 2, from the stage 0 deploy):
1. The core's --gale-key-timeout-ms default (5000 ms) is shorter than a normal burst (7.3 s), so every send shows "gale-key didn't answer within 5000 ms" even when it keyed cleanly. Raise the timeout or have gale-key answer before playing.
2. No installer ships m110a_tx_file now that gale-term is off Gangleri (built by hand from 9f73309).
3. core_channels.py loads no mode: all 40 channel rows had none (set to USB by hand via channel_put).
4. The bench/confirm/first-on-air steps need a terminal (sudo gale-key ...). Alex must never type commands: move them to the screen.
   *Note, 2026-11-29 (stage 3 item 3, branch feat/s3-bench-steps-on-screen): the bench, dummy-load, confirm-PTT and first-on-air steps are on the kiosk's screen now, ordered through the core and the controller, with the markers written by gale-key's root approver; the sudo steps are retired (`docs/gale-tx.md`, "The steps on the screen").*

## 2026-11-26 19:44Z

Stage 1 findings (Tyr, 2026-11-26). Items (a)-(c) done on Gangleri: the 8 HFN rows are in the core's channel table (world amateur, mode USB; the 40 MARS rows are unchanged), gale-key is reinstalled with `--amateur-plan plans/amateur/hfn` and reads ready, and the dry 97.305(c)/97.301/97.221 checks pass on all 8 (01BALE is refused under automatic control only, as it should be). PROGRESS a23b49b. Nothing keyed; tx_world, world and keying.json are untouched.

Held for the design pass (Alex 2026-11-26: the core serves two worlds; one master radio controller is missing). No branches, workers or station changes until the plan is agreed.

- **F1, the transmit world has two sources.** The core's settings write tx_world only into keying.json and operator-settings (worker-read, core 62ab4d7 settings.cpp; I have not checked that half). `tools/gale_msg.py:105-120` `transmit_world` reads only `LOCAL/tx_world`, and Gangleri has no such file. So once the kiosk sets amateur, gale-key refuses every key ("the keying file's tx_world is not the station's transmit world"). One source must own it. Setting world to both also restarts the scanner (ale-world.path).
- **F2, the core's world rule.** phoenix_nest_mars `src/appliance-core/docs/api.md` at 62ab4d7, lines 273-320, refuses every send in world amateur and never passes gale-key a burst written on an amateur channel. Alex: the core serves two worlds, and the rule is no crossing between them, so these lines misread ask 37. The api.md and Core::submit both need revising.
- **F3, no radio controller for amateur.** gale-rx refuses amateur channels for its schedule (`tools/gale_rx.py:1486-1488`). Its control socket answers only `{"cmd":"radio"}` (`:2528-2529`). A park skips the world check (`:2072-2074`), but nothing writes `park.override`, and a park skips the sideband check. The core's `tuner_channel` drives the antenna tuner, not the dial. gale-key opens CAT only with cat_ptt on (`gale_key.py:2504-2506`). Alex: one master controller is missing.
- **Not a blocker, mode.** gale-key's HFN plan reads every channel as DIG (`gale_key.py:1751`), and the pre-PTT check compares against that (`:2490`). The check depends on the host file's `dig-sideband` (`:2165`) matching the radio's DIG MODE menu, and nothing reads the radio for it.
- **F4.** The core's gale-key timeout is still the default 5000 ms, with no override in appliance.conf. This repeats the stage 2 item.
- **F5.** kiosk 31e69ff has no amateur compose template.
- On Gangleri, ~mint/stage1-amateur-1126 (dumps, mode 600) and ~mint/gale-key-src-017bb74 (the install source) are left in place.

## 2026-11-26 19:47Z

F1 corrected (Tyr, tyr-msc-1126-2e05, read-only on Gangleri, nothing changed).

`gale_msg.transmit_world` (`tools/gale_msg.py:103-120`) reads `LOCAL/tx_world` only when the station world is `both`. The station world comes first from `GALE_WORLD`, then `LOCAL/world`, then `mars` when `LOCAL/net_plans` exists (`:85-100`).

On Gangleri now:
- gale-key (system unit, `/etc/greybeard-ale/gale-key.conf`, station-dir `~mint/greybeard-ale`) has no `GALE_WORLD`. `local/world` and `local/tx_world` are absent, and `local/net_plans` exists. **gale-key resolves station world mars, transmit world mars.**
- ale-scan, ale-engine and ale-catchup (user units) run with `GALE_WORLD=both`.

So the receive side and the transmit side already disagree on the world. Until one source owns it, every amateur item is refused at `gale_key.py:2149` ("this station transmits in the mars world only"), and a kiosk write of `tx_world: amateur` to keying.json is refused at `:2145`. Three places hold the world today (`GALE_WORLD` in unit files, `local/world` + `local/tx_world`, keying.json `world`/`tx_world`). The master-controller design should pick one of them, and the others should read it.

🤖 Generated with [Claude Code](https://claude.com/claude-code)

## 2026-11-26 20:12Z, edited 2026-11-26 20:15Z

Draft v2 of the roadmap was posted here for review. Alex agreed it on 2026-11-26 and it is now this issue's body. A copy is at `/home/rayven/msc-handoff/roadmap-18-v2.md` on saga.

## 2026-11-26 20:30Z

Later (stage 5, Tyr): today's routing rules are match patterns (an RI prefix with `*`, core `bbs.cpp:996-1004`), not one entry per destination as 141B D.4.2.1.1 / D.5.2.1.2 and api.md "Services" now describe. Reconcile when stage 5 builds the Level 2 static routing table.

🤖 Generated with [Claude Code](https://claude.com/claude-code)

## 2026-11-26 20:37Z

Alex's ruling, 2026-11-26 (stage 1 item 3, the DIG sideband), in his words: "the mods can be sat by cat so it should b part of the ch setup" and "sideband DIG/U setting is done by the operator. all digital traffic is upperside band we jus tneed to set DIG mode on this trx".

What follows (Tyr, Owner):
- Mode is part of each channel's setup: the controller sets DIG by CAT on every tune and reads the mode back.
- All digital traffic is upper sideband. The radio's DIG MODE menu (USER-U) is the operator's setting on the panel. No program writes it, and there is no one-time confirmation step.
- The `dig-sideband` host setting, the per-service `default_sideband` column and the sideband refusals drop out of the design. `docs/services.md` and `docs/station-controller.md` are corrected with item 3. This removes the open DIG-sideband decision from stage 1.

🤖 Generated with [Claude Code](https://claude.com/claude-code)

## 2026-11-27 00:31Z

Alex's ruling, 2026-11-27 (decision D11, the core-to-controller wire protocol): **STANAG 5066 SIS from stage 1.** He was asked to choose between keeping a JSON socket in stage 1 (D.4.2.8 shape, with SIS later) and using SIS from stage 1, and chose SIS.

What follows (Tyr, Owner):
- The core reaches the station controller through STANAG 5066 Annex A (SIS), already built on both sides: core `docs/stanag-5066-client.md` (interface 7) and ale `src/s5066_sis.h` / `docs/s5066-node.md`. The JSON socket on the core's side (feat/core-services) and the controller's core-facing requests (feat/station-controller) become interim and are replaced.
- Design documents first: `docs/station-controller.md` and core `docs/api.md` are amended with the SIS mapping before the code changes. It covers what carries the service, the operator's channel pick and the y confirmation, which program builds the 110A burst, and how a SIS confirm or reject maps onto custody and the result.
- Unchanged: the controller-to-gale-key interface (Physical, internal), the service tables, the route function, claims and priority.

🤖 Generated with [Claude Code](https://claude.com/claude-code)

## 2026-11-27 00:47Z

D11 revised by Alex, 2026-11-27: **one JSON link now.** The SIS design (branch docs/sis-interface, kept as a record) found that SIS carries the message but has no field for the operator's y, the service or the channel pick, so SIS in stage 1 meant two links. Alex chose the single JSON link already built, shaped and named to 141B D.4.2.8's three parts. The message moves onto STANAG 5066 SIS when the 5066 node carries traffic on air. docs/station-controller.md records this as a departure from SIS, with that reason.

🤖 Generated with [Claude Code](https://claude.com/claude-code)

## 2026-11-27 00:53Z

D11 revised again by Alex, 2026-11-27: **lean SIS now.** STANAG 5066 SIS is the only link from the core to the station controller in stage 1, with no fields added to it. Alex: "maybe we dont need the extra fiels."

What follows (Tyr, Owner):
- **Service = SAP.** The core binds one SAP per service, with the SAP number a column in each service table. The controller takes the service from the SAP a message came in on.
- **The channel is the controller's choice** (141B D.4.2.8.2): the radio's current channel when it belongs to the service, otherwise the service's chosen channel. The core shows that choice from the controller's status on the y screen.
- **The y stays in the kiosk and the core.** The core submits to SIS only after the operator's y. The controller accepts SIS only from the core's unit, by the same peer check gale-key makes on the controller. gale-key keys on the controller's order without a y token bound to the burst bytes. EMCON, the caps, maximum key time and the root-held approvals stay in gale-key, and the bench and first-on-air root steps are unchanged.
  *Superseded 2026-12-15 (#254): Alex, "I never gave the core an airtime cap. I never gave any agent an instruction to limit the amount of airtime the appliance can use ... They were unauthorized." The caps are removed.*
  *Note, 2026-11-29 (stage 3 item 3, branch feat/s3-bench-steps-on-screen): the bench, dummy-load, confirm-PTT and first-on-air steps are on the kiosk's screen now, ordered through the core and the controller, with the markers written by gale-key's root approver; the sudo steps are retired (`docs/gale-tx.md`, "The steps on the screen").*
- **The message goes down unopened.** The controller builds the 110A burst (gale-tx and m110a_tx_file) and keys it. S_UNIDATA_REQUEST_CONFIRM or REJECTED reports the outcome.
- **Stage 1 done-when changes:** in place of "picks an HFN channel", Alex sees on the y question which channel the controller chose, and its service.
- Design documents first (docs/station-controller.md, core docs/api.md), then the code, on top of items 3 to 5 once they are reviewed and merged.

🤖 Generated with [Claude Code](https://claude.com/claude-code)

## 2026-11-27 01:01Z

Later (Tyr, from the lean-SIS design): the core's existing `link = s5066` client binds SAP 3, which is HMTP under 5066 Annex F Table F-1, although its frames are not HMTP. Under lean SIS the core binds SAP 13 for operator sends and SAP 14 for automatic ones, from the 13-15 range Table F-1 leaves for arbitrary use. Move the s5066 link off SAP 3 when that link is next opened. Also recorded: the gale-key standing gate for SAP 14 sends is per service, not per mode, for stage 1 (the 13-15 range has too few numbers for one SAP per mode).

🤖 Generated with [Claude Code](https://claude.com/claude-code)

## 2026-11-27 01:07Z

Later (Tyr): we now hold STANAG 5066 Annexes A, B, C and F (v1.2) and the Edition 4 draft main body, in msc-handoff/standards/stanag-5066/. When the SIS code is written (stage 1, after Alex rules on S_MANAGEMENT_MSG_REQUEST), cite Annex A for every SIS layout, in place of the Wireshark dissector and the open5066 header. Checked so far: the core's `src/s5066.h` and `src/s5066.cpp` name Wireshark only as a description of the layout (`s5066.h:6`, `s5066.cpp:157`); I found no copied code. phoenix_nest_mars has no LICENSE file.

🤖 Generated with [Claude Code](https://claude.com/claude-code)

## 2026-11-27 01:56Z

Alex's rulings, 2026-11-27, in the question dialog:
- **The Claude Docs roadmap document is retired.** #18 is the only roadmap and full record, and the leadership briefing is the leadership page. The document (last at version 2.2) gets no more updates. When a session with the Claude Docs connector next opens it, its top line should say it is superseded by #18; nothing else in it changes.
- **The cross-world relay is dropped.** That document described a member asking on the amateur band and passing the answers on under their MARS call. There is no relay feature. A member who wants to pass information on composes a fresh MARS message.

Also done (D15): the leadership briefing was republished on Alex's yes, with a new section "The design is set" (six cards), the STANAG 5066 card now reading "Works in test", and the footer citing the project roadmap, version 2.8.

🤖 Generated with [Claude Code](https://claude.com/claude-code)

## 2026-11-27 01:59Z

Later (Tyr, finding, from the D16 white-room ruling): greybeard-ale carries the adviser's own radio source under `sources/alex/MARS_SOURCE_CODE_LIBRARY/`, so only a worker's brief keeps a driver worker out of it. Every brief for radio-driver work (stage 2, the PC-ALE-PAL drivers) must name PAL and forbid that path, `~/MARS_SOURCE_CODE_LIBRARY` and the mars-relations archive's radio files. Whether to move that source out of greybeard-ale is Alex's decision; I'll raise it when stage 2's driver work is current.

🤖 Generated with [Claude Code](https://claude.com/claude-code)

## 2026-11-27 02:05Z

Later (Tyr, on D16 as settled in body v2.12, stage 2): hosting radio.dll exactly (Steve's EntryPoint, command numbers and channel record) needs that interface written down for a white-room worker, because the header that defines it is Steve's own file. Plan for stage 2: one session that is not white-room writes an interface specification from the header (names, numbers, record layout and calling rules only, no code) into a doc. The host and driver workers read only that doc and PC-ALE-PAL. Which header version is current (11 or about 48 commands) is for Alex to ask Steve first.

🤖 Generated with [Claude Code](https://claude.com/claude-code)

## 2026-11-27 02:08Z

Correction (Tyr): D16, the radio drivers, is **not decided**. Alex has not ruled, and the body (v2.13) now says so. My two Later comments that assumed a decision (the white-room source-path finding and the radio.dll interface-spec plan) stand only as notes for whenever Alex rules. Nothing is built on D16 until he does. Stage 1 is unaffected.

🤖 Generated with [Claude Code](https://claude.com/claude-code)

## 2026-11-27 03:05Z

Later (Tyr, from the lean-SIS review): under D13 the y lives only in the kiosk and the core. The core's y is a `confirm=Y` field on its loopback API, which has no authentication, so any process running as the station user can confirm a send. The same is true today of standing grants through the controller's local socket. This is within the station's stated threat model (station-user software is trusted), and the review fixes close the cgroup spoof that made it a one-message key from outside the core. Whether the core's API needs its own client check belongs to stage 3 (the screens work on the real station).

🤖 Generated with [Claude Code](https://claude.com/claude-code)

## 2026-11-27 14:55Z

**Later (stage 1 lean SIS, review notes left unfixed):**

- **Resend identity.** The controller's `status.last` keys an outcome only by the frame's sha256. A resend of identical bytes can be settled from an earlier key of the same message. Fix needs a per-request identity carried through SIS and back in `status.last`.
- **Requeue while asked.** The core still lets a row in `key_asked` be requeued, so a message that may already have keyed can go twice. Block requeue until the row settles.
- **Doc line.** `docs/station-controller.md` still says the core waits TTL+30 s. The core now waits TTL+270 s; the controller's worst case is TTL+300 s. Correct the line.

The four review fixes (bytes checked at the y are the bytes sent, restart/drop/timeout settle from `status.last`, late answer settles its own request) are merged to phoenix_nest_mars `feat/appliance-core`.

## 2026-11-27 16:59Z

**Stage 1 item 6 merged** (ale main 7d4c52d; core feat/appliance-core c252544). Compose takes the service from the address; routes, forms and resends carry service; the y shows service, controller channel and ID, and is asked again when the radio moved; no transmit world; the stub follows the core. Core output now carries `service` on book entries, export, messages and the in-box row.

**Left for item 7 / stage 1 close:**
- The core's built-in `BOOK.form` has no service field, while `book_put` needs `service`: adding a station through that form may be refused by the real core. On the done-when path if the amateur station is added to the book first.
- `channels_list`, `channels_get_full` and the `channel_put` reply still write only `world`, and `channels_list` maps any non-amateur value to `mars` (fits with item 7's `core_channels` mode+service).

**Later:** a NET_TAPE send writes its tapes without a y question (`formIds` does not read `sealed[].ids`); they wait in OUTBOX. Predates this work.

## 2026-11-27 19:52Z

#### Handoff: stage 1, 2026-11-27 (Tyr session tyr-msc-1126-2e05 stops here)

**Where stage 1 stands**

| Item | State |
|---|---|
| 1–5 design, loader, controller SIS, gale-key, core SIS client | merged: ale saga main; core `feat/appliance-core` |
| 6 kiosk compose | merged: ale main (7d4c52d, plus the suite fix 8c5a40b); core `service` on book, messages, in-box (c252544) |
| 7 installers | **open, not merged.** Branches on saga: `feat/install-rx-sis`, `feat/install-core-sis`. Core side merged (`feat/appliance-core` 06e936a: BOOK.form service, channel replies carry service) |
| 8 deploy to Gangleri | not started |
| 9 close mars-suite #7 | not started |

**Next, in order**
1. Fix the item 7 review findings below (M1–M7, then the minors worth doing) on the two branches, via SDK workers. Also: `scripts/build_image.sh` copies `gale_key.py` without `services.py`; `apps/gale-web/src/screens/settings/acts.ts:230` names a service in code; a real SCU-17 serial already sits in docs/tests from before (`docs/gale-tx.md`, `docs/rx-scheduler.md`, `tests/test_gale_rx.py`, `PROGRESS.md`): replace with a placeholder.
2. Merge both branches `--no-ff` to saga main once a worker's run of every suite passes.
3. Rehearsal on saga: the real core (feat/appliance-core) and the real controller over SIS against a dummy radio, one amateur message to "keyed". SDK worker. Saga has no libsqlite3-dev; a worker unpacked headers under phoenix_nest_mars `.claude/worktrees/core-book/.wt-tmp/sqlite-dev`.
4. Deploy to Gangleri with Alex at the kiosk: receive, then dummy load, then on air. On the station: load channel rows with `core_channels.py --service`/`--park`, keep the existing `scu17-serial`, supply the MARS table from a private station file (`--service-table`), restart gale-rx after `install_core.sh` so it reads `core-unit`.
5. Close mars-suite #7.

**Alex's working rules for this work (2026-11-27)**
- SDK workers only (`~/bin/sdk-worker`, API credits), never ordinary in-session workers. If that route is blocked, ask him in the dialog.
- The coordinator does not do the final review or re-run suites itself; SDK workers review and test, the coordinator briefs, merges and pushes. Stop when a step no longer fits an SDK worker (the Gangleri deploy) and bring it to him in the dialog.
- Briefs used this session (format reference): the coordinator's job dir `offload/*.txt` — `common.txt` holds the standing worker rules.

**Item 7 full review (SDK worker, read only, on a scratch merge of both branches)**

### Adversarial review: roadmap #18 stage 1 item 7 (installers), `git diff HEAD~2 HEAD`

Read only: nothing edited, nothing committed. Nothing in the diff keys the radio by itself, so there is no severe finding. Seven moderate findings leave a gate stale, weaken the peer check after a failed install, or leave a station unable to send while the installer says "done". Four of them I reproduced in a test root.

#### Moderate

**M1. A table that was written is never put into force if the restart did not happen.** `scripts/install_rx_root_gangleri.sh:222` (with `:192-201`)
- Step 10 restarts only when this run wrote a table (`CHANGED`).
- Scenario: a new table lowers `keys_per_hour`, shrinks `bands_hz` or sets `transmit: false`. The first run writes it, then `sudo systemctl try-restart` fails, or `--no-restart` was given. That run exits 1 with no line of its own.
  *Superseded 2026-12-15 (#254): Alex, "I never gave the core an airtime cap. I never gave any agent an instruction to limit the amount of airtime the appliance can use ... They were unauthorized." The cap is removed.*
- The rerun prints "10. the tables are already current: nothing restarted" and "done: the tables". gale-key and gale-rx keep keying under the old table until someone restarts them by hand.
- Reproduced for both the failed restart and `--no-restart`.
- Fix: decide the restart per reader, by comparing each running unit's `ActiveEnterTimestamp` with the newest table's mtime, or keep a restart-pending stamp that only a successful step 10 removes. Say so when the restart fails.

**M2. The install refuses after it has written.** `scripts/install_rx_root_gangleri.sh:173-189`, `:204-217`
- The pre-check covers only the staged copy. A table already in `/etc/greybeard-ale/services` that is not given again is first seen by the post-check, after the new tables are in place.
- Scenario: an earlier restricted table no longer passes the loader. `--tables-only` writes the public tables, then dies with "a table as installed is refused: nothing restarted". Every rerun does the same.
- Running programs hold the old tables. At the next boot the new ones load and the refused service is gone, with no rollback from the backup.
- Reproduced. `tests/test_install_rx_root.py:209` asserts this behaviour as intended.
- Fix: stage the union (the installed tables not being replaced, plus the new ones) and check that before any write. If a post-check still fails, restore from `tables-<STAMP>`.

**M3. The three readers are restarted in one transaction and never checked.** `scripts/install_rx_root_gangleri.sh:227-235`
- gale-key asks systemd for the controller's control group once, at start. `docs/gale-tx.md:198-201` says the controller must be running then, or gale-key refuses every order until it is restarted again.
- Scenario: `try-restart gale-rx gale-key appliance-core` races. Or gale-rx does not come back (its preflight exits 2, and `RestartPreventExitStatus=2` stops retries). Either way the installer prints "done".
- Result: no controller, or a gale-key that takes no order. It fails closed, but the station cannot send and nothing says so.
- Fix: restart gale-rx first, wait for `is-active`, then gale-key, then the core. Check each afterwards and exit non-zero naming any unit that is not active, and gale-key's `controller_cgroup: unresolved`.

**M4. `core-unit` is written before the switch and survives a rollback.** `scripts/install_core.sh:1643` (`controller_write`, `:973-996`); rollback at `:1294-1339`
- Scenario: a first install on a host fails and rolls back ("there was no core before this run; its unit is removed again"). `core-unit = appliance-core.service` stays in `gale-rx.conf`.
- With no system unit of that name, `tools/sis.py:268-289` falls through to the user manager. Any process of the station user that starts a user unit `appliance-core.service` is then served SIS.
- SAP 13 there is "the operator's send, made after the y", and D13 checks the y only in the kiosk and core. Before this run the file had no `core-unit` and every client was refused.
- Fix: write the line inside the switch after the new core is active, and remove it in `rollback()` when this run added it.

**M5. A successful core install leaves the send path dead until gale-rx is restarted, and "done" does not say so.** `scripts/install_core.sh:994`, `:1703`
- The run retires the core's old route and starts `--link controller`. gale-rx reads `core-unit` only at start and is not restarted.
- Until someone restarts it, `status.sis.why` is "no core-unit is set: every SIS client is refused". The only notice is one line before the switch log.
- The same holds for `nodir`. A host with no controller is moved to `--link controller` with no way to keep the burst path (`:1590-1596`), although the core's api.md keeps `link = burst` for practice and test stands.
- Fix: end the run with a plain "SEND PATH NOT LIVE until gale-rx is restarted" when the state was `absent` or `nodir`. Add `--no-controller` to keep the burst path.

**M6. The two core installers disagree on the route.** `scripts/install_gale_term.sh:474`; `scripts/install_core.sh:557`, `:612`
- `install_gale_term.sh --core` installs the same unit from the same functions. It never sets `SIS_ARGS` and never calls `core_old_conf_check`, `core_route_conf_check` or `controller_check`.
- Scenario: run after `install_core.sh` on a station, it silently puts a link-capable core back on `--tx-cmd`. The controller refuses that core's retired requests, so every send dies.
- It also records the core's commit in `~/gale-term/DEPLOYED_COMMIT`, not `LIB/appliance-core.DEPLOYED`. A later `install_core.sh` with no `--core-ref` then builds the stale commit: the downgrade `:1058-1074` says can never happen.
- Fix: one shared function derives the link arguments and runs the checks for both installers, and both write `appliance-core.DEPLOYED`.

**M7. `core_channels.py --apply --service S` moves rows the core already holds in another service, and says only "replaced".** `tools/core_channels.py:324-326`, `:304-316`
- The service decides the transmit rules: bands, station ID, caps, automatic modes.
- Scenario: a wrong `--service` over a directory re-homes every row whose source names none. An amateur row moved into a table with `bands_hz: null` and `station_id: null` keys with no ID.
- Reproduced with the test's stand-in core: a held `amateur` row became `test-svc`, exit 0, output "channel_put: replaced 1".
- `--check` also exits 0 for a held row with no service, which the controller never tunes. Reproduced.
- Fix: compare the held service. Name "service changed from what the core held" and refuse unless a flag asks for it. Make `--check` exit 3 on a missing or different service.

#### Minor

- **Restricted tables are world-readable.** `install_rx_root_gangleri.sh:111`, `:197-200`. They are installed 0644 in a 0755 directory, and every replaced copy is kept 0644 under `/var/backups/greybeard-ale/tables-*`. Any local user, such as `gale-kiosk`, can read restricted frequencies. The design doc only says root-owned and not writable by others. Fix: 0640 with a readers' group that the three units take, and backups 0600 in a 0700 directory.
- **The "never the repo's" check sees only this checkout.** `install_rx_root_gangleri.sh:128-135`. A table in another clone or worktree of the repo passes. Fix: also refuse any file git tracks (`git -C "$(dirname f)" ls-files --error-unmatch`).
- **Refusals after staging leave a full copy of the new core behind.** `install_core.sh:1624-1631`. The three new refusals each leave `LIB/.incoming.XXXXXX`. The tests filter `.incoming.` out of their "nothing changed" comparison. Fix: run the three checks before `mktemp -d`, since they need nothing from it.
- **The DEPLOYED record is written last.** `install_core.sh:1419-1421`. A kill or power loss after the new binary is in place leaves a record naming the old commit, which the next run without `--core-ref` builds. Fix: store the binary's sha256 in the record and refuse on mismatch.
- **The new core is never checked against the station's own `appliance.conf`.** `install_core.sh:895-902` checks only the default file. A key the new core dropped costs a stop, a failed start and a rollback. Fix: mirror `core_old_conf_check` for the staged binary.
- **The unit comment overstates the peer check.** `install_core.sh:847-851`, `:863`. It says "to this unit alone", but `ExecStart` is a file the station user owns, and `core-cgroup` sits in a file that user writes. The check guards against mistakes only, as the design says for user units; the comment should say the same.
- **The spool is made only on an exact string match.** `install_gale_key.sh:278`. `--outbox /var/lib/gale-rx/outbox/` writes the host file and makes no spool. Fix: normalise the path first.
- **A reinstall silently moves an existing station's outbox.** `install_gale_key.sh:80`, `:200`. A rerun with no `--outbox` changes it from the core's outbox to the spool, and it takes effect at gale-key's next start. With a core from before the link still installed, sends stop at the next boot. Fix: name the change in the output.
- **Stale and leftover bits in `install_rx_sched.sh`:**
  - `:243` still describes the unit as "RECEIVE ONLY" (also `install_rx_root_gangleri.sh:248`), though it is now the controller that orders keys.
  - `:296-301` leaves `.gale-rx.conf.XXXXXX` behind on failure, with no trap.
  - `:310` reads the modem pin from `$REPO/tests/baseline.json`, not from `--source`.
  - A user unit (no `--system-unit`) gets no control socket and so no SIS, while `install_core.sh` assumes `/run/gale-rx`.
  - Nothing checks numpy and scipy, which `gale_tx.py` now imports beside gale-rx.
- **Both installers rewrite `gale-rx.conf` by read, copy and rename with no lock.** `install_rx_sched.sh:296-301`, `install_core.sh:980-993`. Concurrent runs lose a line. Unlikely.
- **A real serial is in the repo, from before this diff.** the serial is in `docs/gale-tx.md:509` (a paragraph this diff edits), `docs/rx-scheduler.md:82,794,824`, `tests/test_gale_rx.py:4023,4246,4261` and `PROGRESS.md:1639`. The same change treats the serial as private (0600, "no profile carries a serial").

#### Tests that pass without proving the claim

- `scripts/test_install_gale_key.sh:138-140`: the spool's owner on a real host is "proved" by grepping the installer's own source. The non-`--root` branch never runs.
- `tests/test_install_rx_root.py:136-142`: the same, for root ownership of the tables.
- `tests/test_install_core.py`, `test_unit_is_the_one_the_controller_serves`: it asserts a string that is in a comment of the unit, plus the absence of `Delegate=` and `Slice=`. No test puts a real peer through `sis.peer_refusal`.
- `tests/test_install_rx_root.py:221`: the test is named "…is refused by the loader" and asserts exit 0.
- `tests/test_install_rx_root.py:296-305`: it runs the real script on the host with no `--root`. It fails on a host with a `gale-kiosk` user (line 293 of the installer calls `sudo -n test` even in a dry run), and exits 2 on a host whose card `CODEC` is not the SCU-17.
- Missing: a failed restart then a rerun (M1), restart order (M3), rollback of `core-unit` (M4), a service move (M7).

#### Areas where I found nothing

- **Secrets, call signs, frequencies:** none added by the diff. Test values are placeholders, and `plans/radios.json` holds public radio facts only.
- **gale-key's gates:** EMCON, caps, markers, `cat-ptt` and the outbox test are unchanged. The host file stays root:root 0644, so the station user cannot redirect the outbox. The spool is 0700 and swept at controller start.
- **Socket permissions:** unchanged (`/run/gale-rx` 0700, sockets 0600).
- **Launcher against the code:** `--link controller`, `--controller-socket` and `--controller-sis-dir` match the core's `main.cpp`. `sis-<service>.sock` beside the control socket matches `gale_rx.py:3268`. The `core-unit` value matches `sis.UNIT_RE` and the unit's name. The refused-keys regex matches the core's parser, and `--services-unlocked` cannot be set from the file.
- **Table printing:** the loaders' output carries names and reasons only.
- **Quoting and `set -e`:** I found no bug in the new code beyond the items above.

## 2026-11-27 21:45Z

#### Handoff update: item 7 landed, 2026-11-27 (supersedes the item 7 rows of the handoff above)

**Item 7 installers: merged**, saga main 367107b (feat/install-sis = feat/install-rx-sis + feat/install-core-sis + final pass). Review M1–M7 and the minors are fixed. The SDK final pass found two more problems and fixed them (`--remove` left `core-unit` behind; the placeholder serials disagreed). Its verdict was MERGE, with eleven suites OK. #19 and #21 are closed.

**Stage 1 now: items 1–7 done. Next:**
1. Rehearsal on saga (SDK worker): the real core (phoenix_nest_mars `feat/appliance-core` 06e936a) and the real controller over SIS against a dummy radio, one amateur message to "keyed". Saga has no libsqlite3-dev; use the headers at phoenix_nest_mars `.claude/worktrees/core-book/.wt-tmp/sqlite-dev`.
2. Deploy to Gangleri with Alex at the kiosk: receive, then the dummy load, then on air. Notes for the deploy:
   - the first `install_core.sh` needs `--core-ref`, because the old DEPLOYED record has no sha256;
   - restart gale-rx after the core install (`SEND PATH NOT LIVE` until then), then gale-key, because gale-key resolves the controller's control group only at its start;
   - the MARS table comes from a private station file (`--service-table`);
   - load the channel rows with `core_channels.py --service` and `--park`;
   - the existing `scu17-serial` is kept.
3. Close mars-suite #7.
4. Later, reported and not fixed:
   - gale-key and gale-rx have no start order at boot, so gale-key refuses orders until it is restarted (fails closed);
   - a user unit of gale-rx has no control socket;
   - `install_gale_term.sh --core` has no rollback;
   - the image launcher (`image/mkosi.extra/.../appliance-core-launch`) is still on the burst path.
5. Har (#18 v2.15): the appliance goes on by the installers alone, now that item 7 has landed.

Rules unchanged: SDK workers only, no ordinary workers; the coordinator briefs, merges and pushes, and does not re-review.

## 2026-11-28 00:27Z

#### Rehearsal passed, 2026-11-27 (on hold at Alex's word)

saga main 49c06b4: `scripts/rehearse_sis.sh` and `tests/test_rehearse_sis.py` run the real core (feat/appliance-core 06e936a), the real gale-rx and gale-key, and the real modem burst (9f73309), with fakes for the radio, PTT and audio. Peer checks are real, through `systemd-run --user` units. Results: one amateur message keyed on the fake PTT, CONFIRM, the core marks it sent; the burst equals gale-tx of the core's frame. A send before the PTT and on-air approvals ends REJECTED, and the core marks it failed with gale-key's reason. VERDICT PASS, 6 tests OK.

**Before the Gangleri deploy, fix:**
1. The gale-rx and gale-key units have no start order (`After=local-fs.target` / `sound.target`). gale-key resolves the controller's control group only at its start, so after a reboot every send is REJECTED until gale-rx and then gale-key are restarted. The controller's first tune is also deferred when gale-key does not answer.
2. The amateur table has no `park_channel`, so `send_channel` is null unless the radio already sits on an amateur channel, and the y says "no channel for service amateur".

**Smaller notes:**
- With EMCON on, the core refuses at `key_prepare` and the message stays `written` (as api.md says).
- The controller re-reads the channel table every 60 s.
- No log carries the order's `wav_sha256`.

Next: an SDK worker fixes 1 and 2, then the deploy (receive, then the dummy load with Alex at the kiosk), when Alex lifts the hold.

## 2026-11-28 00:32Z

#### HANDOFF, 2026-11-28 — the Tyr session tyr-msc-1126-2e05 is stopped (this comment supersedes its earlier handoff comments)

**Stage 1 state:** items 1–7 are done and merged. The rehearsal passed. **Item 8, the Gangleri deploy, is ON HOLD on Alex's word.** Nothing is running and nothing was deployed.

| | Where |
|---|---|
| Controller SIS, gale-key, loader, installers, kiosk, rehearsal | greybeard-ale saga main (latest 9a6bdf7) |
| Core SIS client, `service` on records, BOOK.form service, channel replies | phoenix_nest_mars `feat/appliance-core` 06e936a (GitHub, branch only) |
| Closed | #19, #21 |

**Next, in order (when Alex lifts the hold):**
1. An SDK worker fixes the two pre-deploy findings from the rehearsal:
   - **Start order:** order the gale-rx and gale-key units (`scripts/install_rx_sched.sh`, `scripts/install_gale_key.sh`; today `After=local-fs.target` / `sound.target`). gale-key resolves the controller's control group only at start, so after a reboot every send is refused until gale-rx and then gale-key are restarted.
   - **Park channel:** give the amateur table a `park_channel` (`plans/services/amateur.json`, `receive.park_channel`), or another rule the controller can choose from. Without one, a send gets no channel unless the radio already sits on an amateur channel ("no channel for service amateur").
   - Re-run `scripts/rehearse_sis.sh`.
2. Deploy to Gangleri with Alex at the kiosk: receive, then the dummy load, then on air.
   - The first `install_core.sh` needs `--core-ref`, because the old DEPLOYED record has no sha256 and is refused.
   - After the core install, restart gale-rx, then gale-key; until then the installer says `SEND PATH NOT LIVE`.
   - The MARS table comes from a private file on the station (`--service-table`). The existing `scu17-serial` is kept.
   - Load the channel rows with `tools/core_channels.py --service S --apply`, then `--park`.
   - Sends are refused until the root approvals are given (`gale-key --bench`, then `sudo gale-key --confirm-ptt-line`, and on-air enable). The rehearsal showed this refusal path working.
     *Note, 2026-11-29 (stage 3 item 3, branch feat/s3-bench-steps-on-screen): the bench, dummy-load, confirm-PTT and first-on-air steps are on the kiosk's screen now, ordered through the core and the controller, with the markers written by gale-key's root approver; the sudo steps are retired (`docs/gale-tx.md`, "The steps on the screen").*
3. Close mars-suite #7 (the core asks the controller; the controller orders gale-key).
4. Stage end: bring the three briefing pages in line with #18 (D15), shown to Alex and published only on his yes.
5. Har (#18 v2.15): install the appliance by the installers alone, now that item 7 has landed.

**Rehearse:** `scripts/rehearse_sis.sh --core-repo /home/rayven/phoenix_nest_mars --sqlite-include DIR --sqlite-library FILE`. Saga has no libsqlite3-dev; unpacked headers are at phoenix_nest_mars `.claude/worktrees/core-book/.wt-tmp/sqlite-dev` (see that worktree's `.wt-tmp/b/CMakeCache.txt`).

**Later, reported and not fixed:**
- Same-bytes resend identity: `status.last` is keyed only by sha256, so a resend needs a per-request id.
- Requeue is allowed while a row is `key_asked`.
- `install_gale_term.sh --core` has no rollback.
- A user unit of gale-rx has no control socket.
- The image launcher (`image/mkosi.extra/.../appliance-core-launch`) is still on the burst path.
- The core still validates services against a hard-coded mars/amateur (stage 2 sweep).
- A NET_TAPE send has no y question.
- With EMCON on, the message stays `written`.
- No log carries the order's `wav_sha256`.
- The real SCU-17 serial remains in old commits (history not rewritten).

**Alex's working rules for this work (2026-11-27):**
- Run work only on SDK workers, `~/bin/sdk-worker "<brief>"`, in a worktree of its own on its own branch. Never ordinary in-session workers. If that route is blocked, ask Alex in the dialog.
- The coordinator does not do the final review or re-run suites itself. SDK workers review and test; the coordinator briefs, merges `--no-ff` on their reported results, and pushes: greybeard-ale to saga, phoenix_nest_mars to GitHub `feat/appliance-core`.
- Stop when a step no longer fits an SDK worker (the deploy) and bring it to Alex in the dialog.
- Every question goes through the dialog. Keep it simple, don't sprawl, and never hand Alex a command.
- Use no real call signs, frequencies or serials in the repos.
- **Brief format:** each brief ends with the standing rules. Work only in your own worktree, stage by path, never push or merge, scratch and TMPDIR under `./.t`, white-room (never open `MARS_SOURCE_CODE_LIBRARY` or `~/.local/share/mars-relations`), one commit per item with a test watched failing first, end with the tip, commits, diffstat and test lines.
- **Watching an SDK worker:** don't `pgrep -f` the brief text from a shell whose own command line contains it, because it matches itself and never ends. Wait on the worker's pid, or run the worker in the foreground of a background shell.

**Left on disk:**
- greybeard-ale worktrees: fix-suites, inst-core, inst-int, inst-rx, kiosk-compose, rehearse, review7, sis-server. All merged; each holds only `.t/` scratch.
- phoenix_nest_mars worktrees: core-book (keep it, it holds the SQLite headers), core-chan, core-services, sis-api, sis-client. All merged, scratch only.
- The guard won't remove a worktree holding untracked scratch; whoever cleans up must clear `.t/` and `.wt-tmp/` first.
- The main checkout has a pre-existing uncommitted `.ai-rules` change and an untracked `.claude/`. Neither is this session's work.

## 2026-11-28 01:52Z

**Later: what the RF gear inventory means for the radio table.** From the roadmap planner, 2026-11-28. Not for the current stage. Alex listed the station's RF gear for reference; the list is `/home/rayven/msc-handoff/rf-gear-inventory.md` on saga, with the makers' manuals in `manuals/` beside it (`manuals/INDEX.md`). Nothing below is decided or built.

Points the radio table and the controller's send sequence do not cover today (layer: Physical, and its edge to the Data link):

- **An HF power amplifier is on hand.** Nothing in this roadmap or the station documents covers one. The dummy-load runs were at 5 W.
- **An antenna switch is on hand** (7 positions, relays, an Arduino on USB), beside the tuner's own antenna ports. The radio table's antenna column, and the "antenna port" step of the second station's transaction (D17), would both have to name it. The board itself does not stop two relays being on at once and does not report its position.
- **A power limit can belong to an antenna.** One antenna on hand is rated 50 W at most for digital modes. The antenna column has no place for a limit, and the FT-897D's RF power is a front-panel setting that no CAT command sets.
- **A noise canceller and the amplifier would each sit in the transmit path.** Anything in that path has to be in a known state before the radio is keyed.
- **A transmit/receive switch for an SDR receiver is on hand.** It would let the RSP2 share a transceiver's antenna; section 2 says today that the two radios do not share one. With it in line the RSP2 hears nothing while the transceiver is keyed.
- **The two transceivers are not alike.** The FT-897D has the Collins 2.8 kHz filter and the TCXO; the FT-857D has neither. A failure in one direction only may be the radio and not the modem. The passband sweep (the second station's checklist step 16) is still not done.
- **An antenna analyser that a computer can read is on hand** (serial, 38400 baud). It makes its own test signal, so it is for an antenna with no transmitter on it.

## 2026-11-28 19:10Z, edited 2026-11-28 20:18Z

*2026-11-28, revised.* **Later: the agent walk.** An agent drives the live on-air test through the gale-web terminal, driving two appliances: Gangleri with the FT-897D, and Har with the FT-857D and the DRAWS. Alex: *"the walk is intended for live on ait testing no other harness, just the agents ability to drive the test."*

- Approved by Alex (2026-11-28): the agent reads the screen as text, not screenshots; a real browser only to press keys; keys in batches, only changes come back; station B through its line API; no second screen for B.
- The first version of the plan added a loopback test pair, keying refusals, a command allow-list, phases, scenarios and a stage 3 placement that Alex had not asked for. They are withdrawn.
- Needs both stations on the air. Har has arrived and is not set up.
- Alex's answers (2026-11-28): the agent presses y on air itself; Har is driven through its API. Further open points go to him in the question dialog. The page is `docs/agent-walk-plan.md`.

## 2026-11-28 20:39Z

**Open item for the next agent: find a faster development protocol.** Alex, 2026-11-28, said *"WE cannot waste 15 to 60min of time on every edit. again this is wastefull for a development process"*. On the item 8 install dry runs he also asked *"why are we doing all these dry runs and roll back test on a dev project"*. He asked for this note.

What costs time now:
- Every edit runs the full suites. The install_core suite alone takes 11–12 minutes.
- Coordinators repeat suites that a worker has already run on DO.
- Each deploy gets a full fresh-install, upgrade and rollback rehearsal on a do-compute droplet, which takes hours.

Questions to settle, and bring to Alex as a proposal before anything changes:
- Which tests gate a dev edit: only those for the touched area, with the full suites saved for a merge to main or for a release?
- Should install rehearsals (fresh, upgrade, rollback) happen only when a release is cut, rather than on every dev deploy to Gangleri?
- One gate run per change, made by whoever makes the change. This is already ruled: no repeat runs before a merge.

## 2026-11-28 21:08Z

**Dev protocol, ruled by Alex 2026-11-28. This replaces the open item "find a faster development protocol".**

Until Alex says the platform is stable, **Gangleri and Har are dev boxes, not production.** The rule lives in greybeard-ale `CLAUDE.md`, section "Alpha: develop on the host" (.ai-rules e0589d0, main 50e1d1c).

- Work on the host itself. Make real git checkouts there (greybeard-ale and phoenix_nest_mars, cloned from saga) and run the services from them. A change is: edit, build on the host, restart the one service, test it live. Commit and push to saga as you go.
- No installers, install rehearsals, droplet dry runs or full suites for dev work. Run only the tests for what you touched.
- No adversarial review and no deployment review for dev work. ymir and tyr say so too (greybeard-claude-workspace 4bea418).
- **No waiting for Alex at the kiosk.** His words: *"you or any agent can use ssh or the planned webwalk to test every feature and action"*. Every "with Alex at the kiosk", "bring the deploy to Alex" and "on hold until the deploy" above is withdrawn for dev work.
- Install any build `-dev` package with apt (libsqlite3-dev first, on saga and Gangleri). Never ask about it, and never work around it.
- **Protected:** only the station records (Gangleri's `/srv/greybeard-store` and the data store). Never delete or rewrite them, and copy before migrating.
- Installers, rehearsals and full suites come back when an alpha is cut for someone else to install.

First step for whoever picks this up: on Gangleri, turn `~/greybeard-ale` (today a copied tree at 4128528, not a git repository) into a clone from saga, clone phoenix_nest_mars beside it, install libsqlite3-dev, and point the units at the checkouts. Tyr's item 8 install is part-done on Gangleri (rx_sched, gale_key and rx_root are in; core and kiosk are not). Finish it this way, not with the installers.

`feat/dev-loop` (`scripts/dev_push.sh`, a copy-over tool) is superseded by developing on the host. Leave it unmerged.

## 2026-11-28 22:53Z

**Stage 1 DONE, 2026-11-28. Stage 2 (the sweep) is now current.** Alex closed stage 1 in the question dialog of `ymir-ale-coordinator-1128-2115`, on this evidence. Every step was run by an agent through the walk driver (`tools/agent_walk.py`) on Gangleri, with the FT-897D on the dummy load. Alex ruled that the 897 stays on the load, and that the RSP2, 897D and 857D are close enough for dummy-load testing to be enough.

- **Amateur call:** set.
- **Amateur plain message:** the y question named service AMATEUR, the controller's channel and the station ID. On the operator's y the core handed it down over SIS SAP 13. gale-rx claimed the radio and tuned it, with frequency and mode read back, and gale-key keyed it for 7.5 s with the ID sent. Claim released; the message ended `sent`, with no "didn't answer" notice.
- **MARS message into the dummy load:** the y question named service MARS, the controller's channel and "no station ID". It keyed and ended `sent`.
- **Crossings refused on screen, before any y:** a MARS message to an amateur station, an amateur message to a MARS station, and one To line that names both services. Under lean SIS (D11) a send cannot name a channel, so crossings are refused by address and route.
- **Return to the schedule:** with both tables loaded, the schedule moved the radio to its park and resumed after each send.
- **No refusal** came from EMCON, the caps or the approvals.

What it took:
- **gale-web sends on the station controller's route** (greybeard-ale main d36f1a9).
- **Gangleri had no MARS service table,** so everything worked amateur only. On Alex's ruling ("Copy stage-0 MARS") a station-only `mars.json` was written, with its values taken from the stage-0 MARS behaviour.
- **The core serves #17's five commands:** phoenix_nest_mars feat/appliance-core af9e956.
- **Gangleri's walk defects 3 to 19** fixed in gale-web (main 1814d87), with the follow-ups at main ddffdeb.

Item 9: mars-suite #7 is closed with the new answer.

Carried into Later:
- The strip's hourly room does not count keys made by the station controller. That's a core change.
- COMTRAFSTAT and COMTRAFSUM count a written, unkeyed message as sent (core `api_inbox.cpp`).
- TRAINING has no written count, and in training it can't show the scanner's state (core).
- STATION and SETTINGS still show the retired `world` field. The sweep removes it.
- `captures_list` names still carry the frequency.
- The second station, Har, is not set up yet.

## 2026-11-29 04:12Z

**Stage 2 (the sweep): built and on Gangleri, 2026-11-29. One check waits on MARS traffic.** Run by agents under the alpha rules, with the FT-897D on the dummy load.

Landed:
- **greybeard-ale saga/main 8505132**: radio drivers (D16), the scanner under the station controller, tables and loader, kiosk on the services list, the harness, the sweep leftovers, gale-key on the controller's channel, the walk mask.
- **phoenix_nest_mars feat/appliance-core 63a7bea**: services from the tables, services worked, scan through the controller, labels-only channels, and the identity and drain fixes.
- **On Gangleri**: core f1315fb, ale bc8c524, and gale-web 6fdb798. The channel table of record is on: amateur from the repo, MARS station-only.

Done-when:
- **A third service from data alone.** `tests/test_harness_services.py` adds a made-up service, `drill`, from data files only, with no code change. Each of three services keys on its own channel, and all six crossings are refused before the y. Words, word feed and LQA stay in each service's own store, trim works, and a service turned off leaves the scan. 6/6, twice. The service needs five data files, not three: a table, channels and addresses, plus a scan plan and a call file, because the scan plan is a required column.
- **The build check finds no service name in code.** `tests/test_no_service_names.py` passes in both repos. The ale baseline is empty, and proper names (repo names, document titles, a share folder, retired option names) are an exact allow-list with reasons.
- **A second receiver as a radio-table row with a simulated driver.** `tests/test_radio_drivers.py` SecondReceiver uses a simulated CI-V radio on a pty, with no core or kiosk change.
- **On the kiosk**, walked by an agent:
  - The services are listed.
  - MARS turned off took its channels out of the scan and off the strip. Turned on, it put them back, to the same plan as before.
  - An amateur message and a MARS message were each keyed once into the dummy load from compose and ended sent. gale-key's log names the service and channel the controller reported.
  - Amateur traffic lands in its own log, with service-tagged sidecars.
  - **Open:** no MARS word or capture has arrived since the second deploy, 03:09Z. The band has been quiet, and our own key into the dummy load is not heard by the RSP2. The first deploy showed a MARS word tagged mars, and the harness shows MARS receive in its own store.
- **FM 6-02.74 and FTR 1047/3 check:** done, in docs/services.md, as a mapping table.

Decisions made in the sweep, as engineering:
- `reference_old_s` and `names_private` are Messages columns.
- Turning a service off or on applies at once, with no y gate.
- MARS's station table runs its net schedule, as stage 0 did.
- PC-ALE-PAL is read for framing only, cited and never copied, and the adviser's files are not opened. That follows the INVENTORY.md white-room ruling. Section 3.4 still calls his files "the source", so the two records disagree.
- The core keeps forwarding the frequency to the tuner for one release. gale-rx can now tell the tuner itself, but Gangleri has no LDG daemon, so `tuner-via-core = yes` is set there.

Carried into Later:
- Proposed renames: `receive.scan_plan` to `scan_set` (FM's Scan Set, the MIB's radioScanSet), and an optional `messages.uia` column (FTR 1047/3). Whether MARS addresses carry a registered UIA is not determinable from the library.
- MARS scan plans have no labelled channel lines, so a capture cannot be ordered on a MARS channel by label.
- The core's outbox keeps frames that gale-key has moved to sent.
- The strip's hourly room still does not count controller keys (carried from stage 1).
- `test_parts:597` is a timing race on base too: 3 of 6 base runs were over 60 s.
- The dummy-load interlock on Gangleri is dated 2026-11-26. Bench and first-on-air prepares need it renewed by the root step.
  *Note, 2026-11-29 (stage 3 item 3, branch feat/s3-bench-steps-on-screen): the bench, dummy-load, confirm-PTT and first-on-air steps are on the kiosk's screen now, ordered through the core and the controller, with the markers written by gale-key's root approver; the sudo steps are retired (`docs/gale-tx.md`, "The steps on the screen").*
- Gangleri has no LDG tuner daemon.
- Internal `world` field names (C++, the DB column, lqa_db's column) are not renamed. Only the APIs and files changed.

## 2026-11-29 09:13Z

Later (idea, Alex, 2026-11-29): the appliance should be able to clone itself onto a USB drive, to create installation media for another appliance.

Recorded as an idea only; no stage, design or plan yet. Related work already in the repo: the factory image (`docs/factory-image.md`) and the member stick (#20).

## 2026-11-29 09:39Z

**D17, the second station: Har set up, and Alex's rulings of 2026-11-29** (ymir-har-coordinator-1129-0831)

Har:
- Linux Mint 22.3. Saga reaches it as `ssh har`, and Har reaches Saga with its own key. Both added on Alex's word.
- It runs as an alpha dev host from checkouts: the core, and the gale-web kiosk on tty1 with no terminal step. Its radio services are left off. See `docs/har-dev-host.md` (saga main 48b574d).
- M4 CPU check: PASS, 37.5 % of 8 CPUs. INCOMPLETE, because WWV and noise were not measured (`docs/m4-measure.md`, 14f22a3).

Alex's rulings in the dialog, 2026-11-29:
- His words: *"har will use the 857Draws unit as its radio"*. Also: *"the 857Draws unit is the nomenclature we need to use its not just a radio."*
- On the interface, his words: *"how this radio will interface with the system is defined ... this is all mil standard, stanag, nato opensource driven so were following standards"*. Sessions read the documentation and do not reopen the interface as a roadmap question.
- Channels, his words: *"presumed to be on a closed lan so at this time security is for our own saftey, to avoid transmitting on the wrong freq, but it need to be a simple surgical check, the API is frozen because other workers are developing against it."*
- Live receive from the 857Draws unit to Har: he chose "RTP, harness next". That is the coordinator's option label, not his sentence. The transport is RTP over UDP with L16 audio: lossless, multicast, and timestamped against the Pi's GPS PPS. It lands in an ALSA loopback on Har, so gale-rx and the modems see a sound card. Transmit stays as a file moved whole and played on the Pi.
- Nothing is built until the test harness framework has been discussed (his words: *"testing is an option after we discuss a test harnes framework"*).

**Later: found while setting up Har.** Each is described here and not fixed:
1. gale-kiosk's first start at boot dies with SIGHUP. Its `ExecStartPre` stops getty@tty1, which hangs up tty1. `Restart=always` brings it back in about 5 s.
2. No installer sets `multi-user.target`. On a stock Mint desktop, an install by the installers alone leaves lightdm in front of the kiosk.
3. ale-health shows failed every 5 min on a host with no scanner, and its message hardcodes "Gangleri ale-scan".
4. The core accepts `--services-unlocked`, but `tools/services.py` refuses tables that are group-writable or not owned by root. A dev host therefore needs a copy in /etc, which can go stale.
5. Without `install_core.sh`'s launcher there is no core.json, so the kiosk's wait page shows no reason.
6. Saga has no bare for phoenix_nest_mars, and Saga's checkout of it is 26 commits behind `origin/feat/appliance-core`.
7. Building on Saga links `libsdrplay_api.so.3` from /usr/local, so bundles built on Saga for other hosts need a replay-only build.

## 2026-11-29 09:56Z

**Correction to the comment above (D17, 2026-11-29).** The line "Nothing is built until the test harness framework has been discussed" no longer holds. Alex clarified it in the dialog of ymir-har-coordinator-1129-0831. His words: *"i was refering to the test you would need to preform for your code. the gale-wab-walk on gangleri is set, on har the harness was planning to use the backend.  that works and when we want to walk har well just flip the test."* So the harness for the 857Draws unit's work is that work's own tests. The RTP receive path and the draws-setfreq channel check are now being built, on greybeard-ale `feat/857draws-rx-rtp` and phoenix_nest_mars `feat/draws-chancheck-rtp`. Also on Alex's word, 2026-11-29: Har's key is on the 857Draws unit, and Har is its upstream host in place of munin.

## 2026-11-29 09:57Z

Beside the stages, the second station (Alex, 2026-11-29): an SDRplay RSPdx-R2 is ordered for the second station, as its wideband receiver. Not arrived. Recorded in `~/msc-handoff/rf-gear-inventory.md` on saga. Whether ale-scan and its SDRplay API version drive it is not established.

## 2026-11-29 12:40Z

Beside the stages, the second station (ymir-har-coordinator-1129-0831). The 857Draws unit's live receive and its authorised channel check are built, tested live, and run on boot. Nothing keyed: transmit is unchanged.

- **Landed:**
  - greybeard-ale saga main c76bff6, `tools/channels.py draws-list` and `docs/har-dev-host.md`;
  - phoenix_nest_mars `feat/draws-station` cc09bfb, which merges `feat/draws-chancheck-rtp` 509af35: `bin/draws-rtp`, `bin/draws-chanload`, the `draws-setfreq` check, and CHECKLIST steps 22-25.
- **Receive (Alex's ruling, RTP over UDP with L16):**
  - The Pi sends on eth0 by multicast, 48 kHz mono, with timestamps from GPS PPS and RTCP sender reports.
  - Har plays it into an ALSA loopback, `hw:CARD=Draws857,DEV=0`, the form gale-rx records in.
  - 10 min multicast: 60,096 packets, 0 lost, 0 late. On the final code, 245 s with 0 lost and 0 underruns.
  - 20 s of synthetic audio came through bit for bit.
  - Network latency: median 21.5 ms, max 42.8. Into the loopback: about 105 ms.
  - On the Pi the sender takes 1.4 % of one core and 16 MB.
- **Timing:** WWV at S9+ (Alex, with the proper antenna on). The tick was found in 230 of 237 s, 10.71 ms after the UTC second, sd 0.14 ms. How much of that is propagation and how much is radio delay is NOT DETERMINABLE here.
- **The channel check (Alex: "a simple surgical check, the API is frozen"):**
  - `draws-setfreq` refuses any frequency that is not on `/etc/draws-station/channels` on the Pi, with the new exit code 8. A missing list also fails closed.
  - The list is made on Har by `draws-list` from the amateur channel table: 9 channels, none near a WWV carrier. `draws-chanload` installs it.
  - The live test passed, and the dial did not move.
- **Access (Alex's word):** Har is the 857Draws unit's upstream host in place of munin, and Har's key is on the Pi.
- **Ten defects** were found in the live runs and fixed on the branch. The 11:05Z packet loss was Alex's cable work.
- **Later, found and not fixed:**
  1. The checklist's install block never enables gpsd. `draws-rtpsend` pulls it in instead.
  2. The kiosk user's WirePlumber holds the Draws857 control device.
  3. rayven on Har is not in the audio group.
  4. The Pi has two routes on its LAN (eth0 at metric 100, wlan0 at 600).
  5. `feat/draws-station` is still not landed into `feat/appliance-core`. That is the Owner with Core's, per section 7.

## 2026-11-29 13:27Z

Beside the stages, the second station (ymir-har-coordinator-1129-0831). Har's first ALE sounding went out from the 857Draws unit into the dummy load, and Gangleri heard it.

- **Landed:** greybeard-ale saga main, the merge of `feat/har-unit-id-emcon-archive`. The 857Draws unit's send path in gale-rx gets what gale-key does on the FT-897D:
  - the station ID in the burst file the Pi plays;
  - an EMCON check with the core just before the key, refusing when the core does not answer;
  - a key count that survives a restart.

  Each of the new tests fails on the old code. Also landed: `tests/make_ale_wav.cpp --sound`.
- **Alex's rulings, 2026-11-29:**
  - The amateur table is approved, with 2G ALE added: waveforms `110a` and `ale`.
  - 110A is plaintext only.
  - Har's ALE address is OLBKY4, beside the call. The station call and ID stay the call.
  - Gangleri's FT-897D stays on its antenna for this test ("Go, 897 on antenna").
- **The sounding, 12:59:50Z to 13:00:13Z, 22.8 s:** 22 pairs of TIS / DATA words from OLBKY4, then the CW ID. Gangleri's RSP2 caught the last 24 of the 44 words, with fec 0 and SINAD about 21, and its core lists one sounding from OLBKY4. The scan reached the channel about 8 s into the key, so the sounding is longer than one scan cycle, as 141B's scanning call is.
- **Station ID, open for discussion with Alex.** His words, 2026-11-29: *"wait, i did not ask for a CWID. that need to be disxcussed wit hme!"*, then *"in testing perhaps a CDID is ok"*. The unit path follows the documented rule: the 10-minute ID of 47 CFR 97.119(a), with every SIS order marked `final` (`docs/services.md`, `station_id`; `docs/station-controller.md`, "The ID"). Still to discuss with him: whether the 2G ALE address identifies the station on amateur, and what the ID's form is. Then Alex: *"but it was never paret of any protocol"*. That is correct. MIL-STD-188-141B, 110B and STANAG 5066 define no CW ID. 141B names automatic sounding itself as "station-identifiable transmissions" (section 4, the essential adaptive features, item c). The CW ID came into the design from 47 CFR 97.119, through gale-key and the agent-written amateur table, never from a protocol. Until the discussion, a CW ID is allowed in testing only, on his words.
  ~~*Superseded in part 2026-12-14.* No ID on the dummy load. On air the ID is the ALE sounding with the call sign, every 10 min and at end of contact.~~ *Correction 2026-12-17:* that line was not Alex's ruling. Alex, 2026-12-17 (question dialog): "I never made a ruling other than to stick to the standards. The STANAG standards!" (audit docs/appliance-ready-done-when.md, row 2.7)
- **Later, found and not fixed:**
  1. Neither the core nor the station controller can make an ALE call or link (`S_HARD_LINK_ESTABLISH`). That is stage 4. Today's sounding was a file made by `make_ale_wav` and played by `draws-send`.
  2. Har has no data store. Alex, 2026-11-29: *"uror is no longer being used by stations. Har is the terminal appliance and shold be providing the data store."* Gangleri's store is its own 1.8 TB disk at `/srv/greybeard-store`. Har has one NVMe disk and no store volume, so gale-rx's mover holds its recordings in the private buffer (92 MB, 47 files, at 13:10Z). The rule "The data store is uror" in greybeard-ale `CLAUDE.md`, "Hosts and recordings", disagrees with his words.
  3. Gangleri's book has no entry for Har.
  4. Har's `dev/har` checkout holds a local merge of the branch that is not pushed. A dry-run test message is left failed in Har's core.

## 2026-11-29 13:50Z

**Stage 2 DONE, 2026-11-29. Stage 3 (the screens on the real station) is now current.** Alex closed
stage 2 at about 13:50Z in the question dialog of `ymir-ale-coordinator-1128-2315`, choosing "Close
now", on this evidence. The work was run by agents under the alpha rules.

- **A third service from data alone:** a third service, its addresses and channels, was added from a
  table file with no code change (`tests/test_harness_services.py`, entry of 04:12Z).
- **No service name in code:** the build check finds none, in both repos.
- **A second receiver:** added as one radio-table row with a simulated driver.
- **On the kiosk:** the services are listed. MARS was turned off and on, and its channels left and
  rejoined the scan. Each service's words landed in its own log.
- **HEARD and CALLS read every service,** fixed 2026-11-29: phoenix_nest_mars `feat/appliance-core`
  merge 97668be, live on Gangleri. CALLS went from 5 to 33 transmissions, and HEARD from 42 to 51
  stations.
- **The 110A Alex heard at about 11:49Z** was decoded from the FT-897D's park recording: 2 messages,
  both UNVERIFIED by the content check. They show on RX LOG and on MAIN's strip.
- **The FT-897D is now on an antenna** (Alex, 2026-11-29). It receives only.

Landed since the 04:12Z entry: greybeard-ale saga/main 2f4519c (`fix/s2-897-rx`: the 897 strip shows a
line's age, `channels.py names-plan`, and the WWV decode freeze), and phoenix_nest_mars
`feat/appliance-core` 97668be (HEARD and CALLS on every service).

Carried into Later: the section "Carried out of stage 2 (2026-11-29)" above.

## 2026-11-29 13:55Z

Beside the stages, the second station (ymir-har-coordinator-1129-0831). This entry supersedes the station-ID points of the 13:27Z entry.

- **Alex's ruling, 2026-11-29: "Now, drop the CW ID".** Landed on greybeard-ale saga main, the merge of `feat/unit-no-cw-id`. The amateur table's `keying.station_id` is `null`, and the 857Draws unit's send path adds nothing to the burst. The 2G ALE sounding identifies the station (141B). The EMCON check at the key and the persisted hourly count stay. gale-key's ID code stays for any table that sets one. It is installed on Har, where a dry run was ordered with no ID and nothing keyed. Gangleri's installed table is left to its own coordinator.
- **Har's data store (Alex: "uror is no longer being used by stations"; "a usb SSD"; "Wipe it, make the store").** A 250 GB USB SSD is ext4, labelled `greybeard-store`, and mounted at `/srv/greybeard-store` by UUID with `nofail`. It holds `greybeard-ale/har/`. gale-rx found the store usable at 13:39Z, and its mover landed 11 sets, 109 MB, at `greybeard-ale/har/rx897/`. This closes item 2 of the 13:27Z Later list.
- **Later, found and not fixed:**
  1. The recordings' sidecars and gale-rx's log keep no sha256. Once the mover has unlinked a buffer copy, a moved recording cannot be checked against a recorded hash.
  2. The unit path adds an ID for no service. A future table that sets `station_id` and keys the unit would get none.
  3. `flac` is not installed on Har.
  4. The dry-run test messages KY4OLB-4 and KY4OLB-5 are left failed in Har's core.

## 2026-11-29 14:17Z

Stage 3 (tyr-ale-orchestrator-1129-1412, taking over from ymir-ale-coordinator-1128-2315).

- **Alex's ruling, 2026-11-29, in this session's question dialog:** stage 3's *Core* items
  (`test_parts:594`, `test_inbox:439` and the README's `--key-results`) are done and merged by the
  phoenix_nest_mars orchestrator (Tyr), on `feat/appliance-core`. He chose "Core Tyr does them". The
  greybeard-ale orchestrator does not touch that branch, except to agree an interface with the core
  Tyr when a screen fix needs a core command.
- Already closed before stage 3 began: #11 (2026-11-28), #17 (2026-11-28) and #19 (2026-11-27). A
  live walk of Gangleri's screens checks that they still hold.

## 2026-11-29 14:20Z

Stage 3 (tyr-ale-orchestrator-1129-1412).

- **#20, part 1, landed:** `docs/voror-station-build` merged on main (eaae037), with its stale launcher
  test and galeterm step brought to `install_core.sh`. Part 2, the member stick, waits for the stick:
  it is in neither Gangleri nor saga. The payload is prepared.
- **#14 closed, D7 moot:** every one of the 49 plan dials on Gangleri is named in the table of record and
  the core, and every heard word lands on a named dial.
- **#13:** saga's `gale-archive.timer` is stopped and disabled, because it still copied Gangleri's logs to
  uror against the ruling of 13:55Z. `CLAUDE.md` "Hosts and recordings" follows that ruling. Left open:
  the archiver's code, and the WWV lines that exist only in Gangleri's local copy.

## 2026-11-29 14:24Z

Stage 3's item list replaced, on Alex's word in tyr-phoenix-nest-mars-orchestrator-1129-1408's dialog ("Hand it to the
Owner"). That Tyr wrote the plan, had it adversarially reviewed, and handed it to this file's Owner
(tyr-ale-orchestrator-1129-1412), which put it in section 7 and struck what was already done. The aim and done-when are
unchanged. D7 is not asked: no plan dial on Gangleri is unnamed (record 14:20Z).

## 2026-11-29 14:27Z

Beside the stages, the second station (ymir-har-coordinator-1129-0831). DRAWS checklist step 16 is done for the FT-857D, and the 857Draws unit can read its TX meters.

- **Passband (Alex: "Passband sweep (step 16)").** One 20 s sweep was keyed into the dummy load on 07DALE, 14:05:42Z to 14:06:02Z, and Gangleri's RSP2 recorded it. The -6 dB edges are 105 Hz (the sweep's start; Gangleri's receive chain rolls off below 300 Hz) and 2690 Hz audio. It is flat within 0.2 dB from 500 to 2000 Hz. Merged to greybeard-ale saga main as `docs/har-dev-host.md`, "857Draws passband (step 16)". Step 16's sox command makes an exponential sweep, not a linear one.
- **TX meters (Alex: "Yes, build the meter read").** phoenix_nest_mars `feat/draws-station` 662ea81 merges `feat/draws-txmeter`. `draws-txmeter` sends only two reads through rigctld, F7 (Read TX Status, in the manual) and 0xBD (the TX meter, not in the manual). It refuses 0xBE and every other opcode in code, with tests. Unkeyed, the 857D answers 0xBD with one byte, 0xFF, and frequency and mode did not change. Keyed into the dummy load, SWR reads 0, so Hamlib ft897.c's byte layout holds for the 857D: byte 0 is PWR and ALC, byte 1 is SWR and MOD. At the panel's power setting it read PWR 2 of 15, ALC 3-6, MOD 2-5, with HI SWR off.
- **Two meter keys of 20 s went into the dummy load.** The first, 14:23:43Z, read nothing, because a launch error held the send until the meter had finished. The second, 14:25:26Z, read 20 samples.
- **Later, found and not fixed:**
  1. For the first 9 s of the metered key, F7 showed PTT on with zero power, and then power rose to 2 bars over 2 s. The tone was steady from its first sample. It is unexplained, and nothing on the receive side recorded that key. Against it, Gangleri's recording of the sweep shows the audio from 179 ms after PTT on. Gangleri's first word of the 12:59:50Z ALE sounding came 8.6 s after PTT on, which was put down to its scan.
  2. rigctld 4.6.2 prints a raw reply below 0x80 as text, which ends at the first 0x00, so a 0xBD reply that starts with 00 loses its second byte.
  3. The checklist's step 15 still writes to /tmp, and the README and the step 18 install list do not name draws-txmeter.
  4. Hamlib's ft817.c decodes MOD from the SWR nibble. The manual and Hamlib's ft857.c disagree on the sense of F7's split bit.

## 2026-11-29 14:29Z

Correction to item 1 of the 14:27Z Later list (ymir-har-coordinator-1129-0831). The 9 s at zero power is explained. Alex: *"i was sweeping the dig gain to make sure you had movement"*. Power read 0 while his DIG gain was still low, and rose as he brought it up. The meter readings track his gain sweep, so they are not settled values. Through the whole sweep the SWR nibble held at 0, while ALC and MOD moved with the drive, which confirms Hamlib ft897.c's layout for the 857D. The DIG gain on the radio may now differ from the value step 15 recorded. That setting is his, on the panel. phoenix_nest_mars `feat/draws-station` 0763020 corrects the checklist note.

## 2026-11-29 14:49Z

Alex, 2026-11-29, in tyr-ale-orchestrator-1129-1412's session: Har's configuration stays in the plan; Har is a dev
box, the second station; the Gangleri/Har pair on dummy loads is the first on-air round trip test, so both
configurations must pass; the 857Draws configuration needs the clean network layer splits kept, so the system
supports several configurations. He authorised a screen walk of Har and a second orchestrator. Section 7 stage 3
carries it as "Both stations".

## 2026-11-29 15:18Z

Resolution note: item 2 of the Later list in the 13:27Z entry ("Har has no data store") is closed. Har's store is its
USB SSD at `/srv/greybeard-store` (13:55Z entry), and `docs/har-dev-host.md` and `CLAUDE.md` now say so. Core 4477ef6
runs on both stations, with CAPTURES listing each radio's recordings; on Har it lists the 857Draws unit's.

## 2026-11-29 15:46Z

Alex, 2026-11-29, in tyr-ale-orchestrator-1129-1412's session: *"the 897 is on the dummy load now"*. Gangleri's FT-897D is on
the dummy load; the antenna entry of 13:50Z no longer holds. The bench, confirm-dummy-load, confirm-PTT and first-on-air
steps (stage 3 item 3) can be attested by an agent on this word: an agent types DUMMY LOAD on the strength of it.

## 2026-11-29 15:48Z

Alex, 2026-11-29, in tyr-ale-orchestrator-1129-1412's session: *"the 857 is on the dummy load too"*. Har's FT-857D (the
857Draws unit) is on a dummy load, as Gangleri's FT-897D is (15:46Z). Both stations of the round trip are on dummy loads.

## 2026-11-29 16:08Z

Stage 3, both stations (tyr-ale-orchestrator-1129-1412). Landed since 15:18Z: gale-rx answers services_on with no
scanner and parks from the table (05b5c04); CHANNELS shows and reloads the table of record with no terminal (38eed82);
the kiosk works with any radio, from radios[] and each part's fitted/why (e59bce7, 988f58e); each radio's recordings
folder and listing source come from its radio-table row, and the words gale-rx decodes reach the service's word log
(this entry's merge). Gangleri runs main 265f4b6 and core 40807ee; Har runs main 265f4b6 and core 40807ee.

Later, found and not fixed: a station with no scanner (Har) shows no call as INCOMING. Its words come only from
recordings, after the segment closes, so a call is never inside the core's 60 s window. That needs a live ALE decode of
the radio's audio in the station controller.

## 2026-11-29 16:59Z

Stage 3 item 3, walked on Gangleri by an agent (Alex's ruling "An agent, by walk"; his word "the 897 is on the dummy load
now"). From the kiosk's STEPS screen, through the core, the station controller, gale-key and the root approver:
- dummy load confirmed 16:55:51Z, attested agent (the interlock renewed: Later item 10);
- bench key 16:56:25Z into the dummy load, amateur 14BALE, a 1000 Hz tone for 5.56 s, PTT off sent, the radio back on its
  schedule at once, cap 1 of 120;
- PTT line confirmed 16:58:53Z on the station's own report of that key, attested agent.
First on air was not walked: ON AIR needs Alex's word that the radio is on its antenna. No terminal step was used.
Gangleri ran greybeard-ale main 937364f and core a022277.

## 2026-11-29 17:35Z

Alex's ruling, 2026-11-29, in tyr-ale-orchestrator-1129-1412's question dialog: agents run the Gangleri/Har round trip
into the dummy loads. He chose "Yes, agents run it" over "Yes, but ask before each key" and "Not yet"; those are that
Tyr's option labels. The option was put to him as: an agent turns off Har's dry-run and puts the DRAWS Pi's tx-enabled
file in place for the round trip only, sends Gangleri to Har and Har to Gangleri pressing y on each, removes tx-enabled,
and reports; EMCON, the caps and the Pi's channel list and watchdog stay in force.

Both stations run core dbbece9; Gangleri runs greybeard-ale main 6d47048 and Har dev/har with main 07573de merged.

## 2026-11-29 17:57Z

The first Gangleri/Har round trip into the dummy loads, run by agents on Alex's ruling of 17:35Z.
- Send A, Gangleri to HAR, from COMPOSE: the y named amateur, 14BALE and "Station ID: none goes out"; the controller
  claimed, tuned and read back 14BALE and ordered gale-key; the FT-897D keyed 1.809 s at 17:49:56Z and went back to its
  schedule; the message ended `sent`.
- Send B, Har to GANGLERI, from COMPOSE: the 857Draws unit keyed at 17:54:10Z (unit-send exit 0) and went back to its
  park; the message ended `sent`. Har's gate (tx-enabled on the Pi) was open 17:48:56Z to 17:55:26Z; dry-run is back on.
- Heard: Har's decode of send A was pending at this entry. Gangleri did not hear send B: the RSP2 captures on an ALE call
  and the sends carry none (bare 110A), and the FT-897D was on its MARS schedule, not 14BALE. Neither message reached the
  other station's inbox; that is Later item 1 (stage 4).

Later, found and not fixed:
1. The y question shows the message ID, and the core names a message after the station's own call.
2. gale-web cannot prepare a written message again after its y question expires (120 s), so a stopped send leaves a
   written message to cancel.
3. For a receiving station to hear a bare burst, its receiving radio must be on the sending channel; with ALE (stage 4)
   the call moves it there.

## 2026-11-29 17:59Z

Alex, 2026-11-29, in tyr-ale-orchestrator-1129-1412's question dialog, asked how to close stage 3: *"i need to flag a
problem I explressy forbid screenshots as a method of walking the text screens.  i beleive its wastefull and have not
been proven otherwise yet.  pause testng"*.

- Testing is paused on both stations until he resumes it. Stage 3 is not closed.
- A walk of the text screens reads the page's text and never captures images. Today's walks (the Gangleri and Har
  screen walks, the step walk and the round trip) saved Playwright screenshots alongside their text checks, against his
  rule. Those images stay local in the walk worktrees' scratch and are in no commit.

## 2026-11-29 18:01Z

Alex, 2026-11-29: *"so, you have my rule you may proceed"*. Testing resumes under the rule of 17:59Z: no screenshots;
walks read screen text and the core's API only.

## 2026-11-29 18:09Z

Live receive (tyr-ale-orchestrator-1129-1412). Alex, in ymir-har-coordinator-1129-0831's session, as that session
relayed his words: *"the 'recording' was intended to be for nets and dev/debug it's fine to keep recording and its
intended activity but this need to work realt time if you look at the specifications which i have repetedly reminded you
of youl see that 5066(?) requires the appliance to decode in near real time."* Then: *"note, this aplites to the entire
appliance so does the 897D have the same path, and remember we are mantaining strick hf network layering topology so the
devices remain interchangable or divided at the same places in the api"*, and *"we just need the roadmap to reflext this
at the appropriate stage"*. Asked in this session where it goes, he answered: *"again your asking me a question that will
directly bear on the functioning of the appliance, the anser is either in the road map, or we need to research our
stanag documents and crete the plan."*

The roadmap places it: stage 4 brings the 5066 node with ARQ and received traffic as `S_UNIDATA_INDICATION`, whose reply
windows a decode queue cannot meet. It is added to stage 4 as a *Radio* item, with a done-when line. Today neither
station decodes a transceiver's audio live: the FT-897D and the 857Draws unit are heard only through the recorder's
after-the-fact decode queue, and only the RSP2 decodes ALE live. Today's round trip receive check is the recorder path
only and does not count as live receive. The plan, drawn from the standards, is being written for Alex.

## 2026-11-29 18:13Z

Alex, 2026-11-29, in tyr-ale-orchestrator-1129-1412's session, on live receive: *"right and note that the 'big'brain'
idea for minin or another compute server could be the engine for processing the recording to keep from bogging the
appliance's host"*. "minin" is read as munin. So the after-the-fact decode of recordings (nets, debug) may move off the
station to a big brain (munin, or another compute server), leaving the station's own CPU for live receive. It joins the
parked "big-brain compute server" item and the live receive plan of stage 4. CLAUDE.md "Hosts and recordings" still
holds: recordings live in the terminal's store, a job reads them from there, and its scratch is deleted when it ends.

## 2026-11-29 18:16Z

Alex, 2026-11-29, in tyr-ale-orchestrator-1129-1412's session: *"while your working on that i'm going to spin up an agent
to work specificall on the gale-web-walk, it needs to be so simple a script can drive it."* The gale-web walk
(`tools/agent_walk.py`, `apps/gale-web/e2e/walk.spec.ts`, `docs/agent-walk-plan.md`) is that agent's lane (ymir-gale-web-walk-coordinator-1129-1818): it is made
simple enough that a script drives it. Stage 3 workers leave those files to it, and later walks use what it lands.

## 2026-11-29 18:46Z

D17's open points are closed as built. In tyr-ale-orchestrator-1129-1412's question dialog, asked whether to record them
closed by what Har runs, Alex chose "Record as built (Recommended)" over "Go point by point" and "Leave them open"; those
are Tyr's option labels. As built (`docs/har-dev-host.md`, `docs/station-controller.md` "A radio head: the 857Draws
unit"):
- Keying: the 857Draws unit keys on the DRAWS hardware line, inside his summary's "by CAT or GPIO".
- Who writes CAT: the station controller orders, the radio head writes.
- The driver: the Yaesu 5-byte family runs on the Pi; the controller's radio-table row is driver `draws-unit`.
- The channel table: Har's root-owned `/etc/greybeard-ale/channels/` copy is the table of record; the Pi's authorised
  list is made from it (`channels.py draws-list`).
- Names: the roadmap's core (Network layer) and station controller (Data link) stand.
- STANAG 4203: not in the standards library and unread. Later: read it when a copy comes in.

The live receive plan for stage 4 (`docs/live-receive-plan.md`, merged to main after an independent adversarial review)
leaves one choice for Alex: a big brain off the VPN for a restricted service's recordings. It is not asked until one is
proposed; munin needs no question, and the services' `overflow_engine` column already says which recordings may leave
the station. Every other open choice in it is the coordinator's engineering.

## 2026-11-29 20:54Z

Send A of the 17:57Z round trip, on the recorder path only (not live receive): Har's 17:42:39Z park recording, decoded
after #27 was fixed, holds one 110A message, 600S, 23 bytes, decoded with EOM at SNR 2.3 dB. No ALE word, 110D or
110B Appendix C was decoded from it. Its sample time (17:49:54.7Z) is 1.3 s before Gangleri's key time (17:49:56Z): the
two clocks or the recording's start stamp differ, not yet explained. The content check reads it "content not
verifiable". So Gangleri's 110A burst crossed to Har through the dummy loads and decoded, but no ALE call did, and
neither inbox received it: received traffic is stage 4. Har's decode queue (#27) and Gangleri's capture verdict hook
(#25, #26) are fixed on both stations.

## 2026-11-29 21:46Z

Stage 3, both stations (tyr-ale-orchestrator-1129-1412). Every item of the list is done:
1. Gangleri runs from git checkouts; 2. the core's screen leftovers (core 68b36a7, 62c4d50); 3. the bench steps on
STEPS, walked by an agent into the dummy load; 4. RADIO by radio-table row; 5. the boot defects and #22; 6. word rows
carry their channel label (greybeard-ale #29, core 9e4c3c9, both stations); 7. #13 closed: the uror archiver retired,
Gangleri's local-only WWV lines in the store, the WWV decode freeze shown on Gangleri; 8. the core's test races
(core 50b1bc5); 9. #20 closed: Gangleri's Ventoy member stick refreshed and verified.

The done-when, as `.walk` files run by the walk runner (`tools/walks/stage3-*.walk`), with nothing keyed and every
test message cancelled: on Gangleri receive 80/80, receive-lists 64/64, messages 188/188, messages-received 36/36,
channels 61/61, settings 158/158; on Har receive 80/80, receive-lists 64/64, messages 188/188, channels 61/61, settings
158/158. Found and fixed on the way: #25, #26 (Gangleri's capture verdicts), #27 (Har's decode queue), #28 and core #4
(keys that changed state on n, two-Esc boxes, keys the core refuses, STEPS on a radio head), Har's core
`--terminal-dir`. Not walked: K then n on a real received message, and messages-received on Har, for want of a
message (Later, "Carried out of stage 3"). Stage 3 closes on Alex's word.

## 2026-11-29 21:48Z

Alex, 2026-11-29, in tyr-ale-orchestrator-1129-1412's question dialog, asked whether to close stage 3: he chose "Wait
for a real QSL check" (Tyr's option label) and added *"but we run the test between the two stations"*. So stage 3
stays open until K then n is walked on a real received message, and that message is made by sending it between
Gangleri and Har into the dummy loads, as in the 17:57Z round trip, run by agents on his 17:42Z ruling.

## 2026-11-29 21:54Z

Alex, 2026-11-29, in tyr-ale-orchestrator-1129-1412's session, on the 21:48Z test: *"We are testing the fucntionality
of the appliance.  the reson we use the walk is to test it from the operators seat.  anything that the test requires
besides the walk script violates the test protocol"*. So the two-station QSL test is walks only. The sending station's
walk writes and sends the message from the screens; the receiving station's walk finds it in the inbox, presses K and
answers n. No ssh step, no gate opened by a coordinator, no seeded store, no config edit, no service restart and no
gale-key run by hand. A step the screens cannot do is an appliance defect to fix in stage 3, not a step to do around
the walk.

## 2026-11-29 21:56Z

Alex, 2026-11-29, in tyr-ale-orchestrator-1129-1412's question dialog, asked why the station's screen does not change
while a walk runs (the runner drives its own headless Chromium on saga, in a session of its own): he chose "Drive the
kiosk screen" (Tyr's option label). So a walk drives the station's own kiosk browser, and he can watch every key from
the operator's seat. A walk takes over the kiosk while it runs. The runner is ymir-gale-web-walk-coordinator-1129-1818's
lane (18:16Z).

## 2026-11-29 22:03Z

Alex, 2026-11-29, in tyr-ale-orchestrator-1129-1412's question dialog, on the amateur table (agent-set, offering only
PLAIN, which is why K could not take a receipt there). On formats he wrote: *"what about 127 or 201 is not allowed on
the amature band?  amature os mode locked and cypher{plaintext} locked but message format is not one of those checks.
so CODRESS, EFTO, ect cannot be send on the amature service because the table must exlude it, am i making sence. we
are follow ing stanag and nato publications on file so the exact way we set this up comes from them."* On whether
amateur takes QSL receipts he wrote: *"this question reaks of drift.  AMATURE and MARS are two of many services.  you've
not read the specification on message handling that we are building twards.  this question should have been
obvious"*. And: *"amature is just a service"*. He kept the keying limits, listen-only without a call and no
encryption ("They stand").

So a service locks mode and cipher, and the message format is not a service check. Message handling, receipts
included, follows the ACP and STANAG publications on file the same way in every service. A service with cipher locked
to plaintext excludes the formats that need encipherment (CODRESS, EFTO and the like), and those exclusions come from
the publications. Amateur therefore offers ACP 127 plaindress and the ACP 201 receipt, and K works on a received
amateur message as it does on MARS. The stage 3 two-station QSL test runs in amateur, the one service both stations
hold.

## 2026-11-29 22:04Z

Correction to 22:03Z. Alex, 2026-11-29: *"the service ruling was part of the roadmap and didnt need another ruling.
this is part of the standards.  the routing protocol etc."* So 22:03Z records no new ruling. It restates what this
roadmap already held: section 3's "One system, any number of services" (a service is a name plus a logic table, and no
program carries service rules in code); the message center's "Routing is the only guard between services ... Nothing
else refuses a message for being amateur, MARS or anything else"; and D1 and D3. The amateur table's PLAIN-only
format list, and the core's refusal of the receipt format in amateur, are defects against those lines and the
standards, not a gap in the design. They are fixed in stage 3 as defects.

## 2026-11-29 22:28Z

The format rule lands in the core (phoenix_nest_mars ee0b898, both stage 3 core asks): the core no longer gates on a
table's messages.formats, which it ignores. Whether a format is enciphered by definition is a property of the
format, cited to ACP 127(G) 146.a, 144.a and 222.a, ACP 126(C) 106-108 and ACP 201(A) 313 (compose.cpp
needs_encipherment, format_refusal). It is checked against the table's cipher lock, messages.encryption, at submit,
compose offers, compose send, the training net and reply drafts. With it, MARS also takes PLAIN, and services_list's
`formats` and compose_templates' `services` are computed under the same names. The same merge has each core read every
radio's captures folder. Restarts: Gangleri 22:30Z, Har 22:35Z. EFTO goes to Later, "Carried out of stage 3", 14.

## 2026-11-29 22:39Z

Correction to 20:54Z (read by ymir-har-coordinator-1129-0831 from Har's 20261129T174239Z_park results and listing).
Send A decoded at quality 16.3 dB, the decoder's pass figure (probe_snr_db on the known probe symbols,
third_party/m110-modem/api/modem_rx.cpp:368, :381). The 2.3 dB in 20:54Z is the raw estimate on the unknown data
symbols (:388), not the decode figure. The burst starts at start_s 435.665, so 17:49:55.5Z from the sidecar's
start_utc: about 0.5 s before Gangleri's 17:49:56Z key, not 1.3 s. No field was found that holds 20:54Z's 17:49:54.7Z.
Any wall time from this recording holds only to about ±3.3 s: the sidecar counts 691.0 s of samples over 694.26 s of
wall time, with no overruns logged. Har's RX LOG lines for it are the documented decoded-then-checked pair
(docs/rx-events.md:103), not a duplicate.

## 2026-11-29 22:46Z

Alex, 2026-11-29, in tyr-ale-orchestrator-1129-1412's session, on a 90-minute wait for Har's recorder to decode the QSL
test's message: *"we are not going to wait 90min for this recording business."* Asked in the question dialog how the
test should run instead, he chose "Bring live 110A on Har forward" (Tyr's option label) over a manual RSP2 capture on
Gangleri, and added: *"do you understand that that is not how this station shouild operate"*. A station decodes live,
on every radio, as the signal arrives, inside the reply windows (docs/live-receive-plan.md section 2.5). It never waits
for a recording to close or for an operator to start a capture. Recordings are for nets and debug. So the live receive
plan's P3 (a live data modem on the radio's stream), for Har's 857Draws unit, is brought into stage 3. The two-station
QSL test runs on it: Gangleri sends, and Har decodes live and makes the inbox row K takes.

## 2026-11-29 23:12Z

Live 110A on Har (stage 3, by the record after e6372d2's parent): greybeard-ale 6039ecd adds live-110a, a second
receiver on the 857Draws unit's RTP stream feeding m110_lan's streaming receiver. gale-rx sends each decoded burst
whole to the core as S_UNIDATA_INDICATION on the SIS socket of the radio's channel's service, SAP 13, never while the
radio is keyed (docs/live-110a.md). Measured on Har: 10 min of the real stream with 0 of 60001 packets lost, about 9 %
of one core; a 600S ACP 127 test burst on a private loopback decoded exactly 3 of 3 times, its last data 0.47 s before
its audio ended. The core takes the indication into DEC- and PLAIN- rows (phoenix_nest_mars cdd4c7f, on Har 23:15Z).

Correction to the core's ask 2 (22:28Z): reading the recorders' capture folders put the recorder in the receive path,
against section 4.1 of the live receive plan and stage 4 ("never in the receive path"). The coordinator asked for it
in error. The core stops making rows from recorder listings. They stay beside the recordings for nets and debug. The
RSP2's capture folder, the scanner's live path, is still read. Until the FT-897D has its live path, Gangleri's
transceiver receives nothing into the in-box. That is correct by the design, and its P3 follows Har's.

## 2026-11-29 23:34Z

Alex, 2026-11-29, in tyr-ale-orchestrator-1129-1412's question dialog, asked whether Gangleri's FT-897D is on the
dummy load now and cleared for one COMSPOT burst of about 8 s on amateur 14BALE (the interlock lapsed 18:49Z): he
chose "Yes, on the dummy load" (Tyr's option label). On that word the QSL send walk renews the interlock on STEPS and
keys the one burst. Har does not key: its walk answers n.

## 2026-11-29 23:44Z

The two-station QSL run, walks only, driving both kiosks (worker on review/s3-qsl-trip, 8f2f0b1). Gangleri's
stage3-qsl-send.walk passed 68/68. It renewed the dummy-load interlock on STEPS on Alex's word, and keyed one COMSPOT
on amateur 14BALE for 9.7 s (gale-key 23:40:17.4Z to 23:40:27.1Z). Har received it live: live-110a's last data came at
23:40:27.116Z, gale-rx sent it up over SIS at 23:40:27.368Z (lag 0.01 s), and Har's core made the row in the same
second, about 0.3 s after Gangleri's key ended (two hosts' clocks, not cross-checked). The 580-byte burst decoded with
its ZCZC...NNNN unit whole. This is the first live receive of traffic on a station.

Har's stage3-qsl-n.walk failed 3/36, before K. The send went inside a PNA1 frame (compose_send makes only the PLAIN
procedure plain), and the core gives K's receipt only to a PLAIN- id, on the reading that framed traffic was
acknowledged on the air. Har's core refused that frame ACK because the amateur table allows no automatic ACK, so the
message got neither. That conflates a Data link frame ACK with the Transport receipt (section 3's layer table). It
goes to the core as a stage 3 fix, and the run repeats after it. Nothing else keyed. Gangleri's row stands unacked
and is not requeued.

## 2026-11-29 23:52Z

Alex, 2026-11-29, in tyr-ale-orchestrator-1129-1412's question dialog, on ACP 127's transmission identification for
amateur (202.a requires one; 112.a's station and channel letters are the network's to assign; MARS's come from MARS
practice; nothing on file assigns amateur's): he chose "Bare VZCZC for amateur" (Tyr's option label). Where a
service's table assigns no channel designator, ACP 127 goes out with a bare VZCZC, as 16L does. That is a departure
from 202.a, recorded in the core's api.md, on the reading that a point-to-point circuit with no relay needs no TI
letters. Also in flight for stage 3 (core): a send's originator fields (DE, FM, MSGID signer, the PNA1 source) take
the address of the message's own service, not one station-wide address, from Alex's note that the 23:40Z row's source
was not Gangleri's amateur address. And a received row's details carry its channel, waveform, data rate and
interleave, from his note that the live row had none.

## 2026-11-30 00:21Z

Gangleri's core was down from 00:18:01Z to 00:21:20Z. The receipt-only build (core 7a715fc, cut from 24e4b51) refused
Gangleri's mars.json, which had gained originator_prefix and channel_designator at 23:53:47Z, so the core found no mars
table and did not start. It now runs core 833e937 (the receipt fix plus the form identity), whose loader takes both
keys, and the table is unchanged. Har runs 7a715fc. From now on, each core build is loaded against the station's live
tables before its restart. Until the address and bare-VZCZC change ships, amateur ACP 127 on Gangleri asks for channel
letters.

## 2026-11-30 00:32Z

The two-station QSL check is walked. On Har, stage3-qsl-n.walk (saga main 4afba0c) ran against the row Har received
live at 23:40Z from Gangleri's send through the dummy loads, under core 7a715fc's receipt rule. It passed 51/56 steps
(5 skipped, the no-ID branch), driving the kiosk. K's question named the row and its sender. n cancelled the receipt
(out row cancelled, never keyed, the QSL mark cleared), and the row takes a receipt again. Nothing keyed. This meets
Alex's 21:48Z condition for stage 3: K then n on a real received message, sent between Gangleri and Har.

Still in flight from the run, all stage 3: the per-service originator address and bare VZCZC (core), reception details
on received rows (core f102d62 with gale-rx a459dc6), K refusing overheard rows and the purge keeping framed rows that
owe a receipt (core).

## 2026-11-30 00:35Z

Alex, 2026-11-30, in tyr-ale-orchestrator-1129-1412's question dialog, asked "why was hars reply cancled?" (the walk
answered n, by the 21:48Z framing, so Har would not key). Asked whether stage 3 includes the real receipt round trip,
he chose "Yes, K then y both ways" (Tyr's option label). So stage 3 closes only after Har's walk presses K then y, Har
keys the receipt into its dummy load, and Gangleri hears it live and shows its message acknowledged, together with the
five fixes in flight (c7ea6ac). That brings two items into stage 3: #30 (Har's transmit gate from the screens) and live
110A on Gangleri's FT-897D (live receive plan P3 for the second transceiver).

## 2026-11-30 00:36Z

Alex, 2026-11-30, in tyr-ale-orchestrator-1129-1412's question dialog, on the two stations' amateur identity (Gangleri's
file held one address, Har's two, the first shared with Gangleri): *"append a 1 and a 2 to th ecallsign and address"*.
So each station runs under the call with a station digit appended, 1 for Gangleri and 2 for Har, in its call and its
address alike. Each identity file holds only its own station's form, the books name the other station by its form, and
the values live on the stations only, never in a repo. The core's per-service address fix ships once both files are
right.

## 2026-11-30 00:57Z

Alex, 2026-11-30, in tyr-ale-orchestrator-1129-1412's question dialog, on Har's second amateur identity entry (a separate
ALE self address, not derived from the call): he chose "Drop it, use <call>2" (Tyr's option label). So each station's
amateur identity holds one entry, its call with the station digit, serving as call and ALE address alike: <call>1 on
Gangleri and <call>2 on Har. The amateur call_pattern takes the one trailing station digit (greybeard-ale 6e345a6). Live
110A on Gangleri's FT-897D is merged (f45028a): the SCU-17 card becomes an RTP source on Gangleri only, the recorder
reads that stream with every gap logged as an overrun, and live-110a decodes it as on Har.

## 2026-11-30 08:41Z

Alex, 2026-11-30, in tyr-ale-orchestrator-1129-1412's question dialog, asked whether both radios (Gangleri's FT-897D and
Har's 857Draws unit) are on their dummy loads and cleared for the real QSL round trip's 4 bursts on amateur 14BALE,
each under 10 s: he chose "Yes, both on dummy loads" (Tyr's option label). On that word, agents answer each station's
STEPS dummy-load step and run the walks: Gangleri to Har with K then y, then Har to Gangleri with K then y. A failed
step stops the run, and nothing more keys. Gangleri's kiosk had no display connected (every output disconnected, so
the kiosk never loaded); Alex reconnected a monitor, and both kiosks drive (two tours 138/138 at 08:33Z and 08:35Z).

## 2026-11-30 08:44Z

The round trip's preflight found Gangleri's FT-897D parked on its MARS schedule; after a send it returns there, so it
would hear neither Har's receipt nor Har's message. Alex, 2026-11-30, in tyr-ale-orchestrator-1129-1412's question
dialog, chose "Yes, amateur for the run" (Tyr's option label): a walk sets Gangleri's receive world to amateur on
SETTINGS, so the 897 parks on 14BALE, both legs run, then a walk sets it back. MARS receive and net recording pause for
the run, about 10 to 15 min. That a station returns to its schedule straight after a send, missing the reply, is noted
for the ALE work of stage 4, where a link holds the channel.

## 2026-11-30 08:47Z

Alex, 2026-11-30, in tyr-ale-orchestrator-1129-1412's session, watching the kiosks during the round trip: *"note that
the way you send a messageto a scanning receiver is to use ALE Call, we will try this in another test"*. So turning a
service off to park a scanning receiver is this run's stand-in only. The way to reach a scanning receiver is an ALE call
(141B Appendix A): the caller links the receiver onto the channel, and the traffic follows on the link. A later test
sends to the scanning station by ALE call.

## 2026-11-30 08:59Z

Alex, 2026-11-30, in tyr-ale-orchestrator-1129-1412's session, set working rules for the round-trip test. They replace
how it was run so far:
1. One owner. ymir-gale-web-walk-coordinator owns the harness. Tyr stops running legs, tailing walk output or
   sequencing workers by hand, and fixes what the harness names.
2. Stub before radio. The full round trip (preflight, setup, leg 1, leg 2, restore, summary) passes end to end on the
   stub or loopback before it may run on Gangleri and Har.
3. One deploy script. Every deploy copies from the checkout and records file hashes. Preflight compares every running
   file, gale-key's installed copy in /usr/local/lib included (#34), against the recorded hashes and refuses to start
   on any difference. A check against the checkout alone never counts as passed.
4. Runs without agents. The round trip is one command that lives on Gangleri, started from a kiosk "Run test" entry
   or a systemd unit, not by an agent. It writes one summary file with every step's pass or fail, timings, and the
   reason for the first failure. Agents read that summary, fix the named cause, and the same command runs again.
5. Fail fast. Every wait fails at once on refused, failed, cancelled or held, with 60-second caps.
6. No agent-to-agent approvals for read-only steps. Workers do read-only checks without waiting for a yes.

## 2026-11-30 09:11Z

The MARS appliance test protocol, approved by Alex for use now (full text: https://claude.ai/artifact/AnSYmqRFshHwsTq1inzcJ4).
A test is one command that writes one summary. Agents read the summary, fix the named cause, and rerun the same
command; nobody hand-runs a leg. Each tier is green at the same deploy manifest before the next:
- T0 offline, tests/ci.sh on saga: core ctest, unittest, vitest, walk tests. A core change runs the core suite 3 times.
- T1 the stub round trip: agent_walk.py suite tools/walks/stage3-roundtrip.suite --stub-pair on saga.
- T2 deploy and preflight: scripts/deploy_station.sh on each station, then suite --preflight-only, read-only. It checks
  the manifest against what systemd runs, the tables with every running loader (gale-key's installed copy included,
  #34), the display and kiosk relay, SIS, live-110a, the park, the interlock and the book rows.
- T3 on the air: gale-roundtrip on Gangleri, by systemctl or the kiosk's Run test, into the dummy loads.
The summary is last.json, last.txt (at most 40 lines) and prev.json: run_id, tier, result, first_failure, versions,
phases, timings, restore, and log paths. Agents read last.txt, then last.json, and never tail outputs or journals mid-run.
Agents never hand-run legs, redeploy or restart mid-run, approve each other, supply DUMMY LOAD, or run T3 without
green T1 and T2 at the same manifest. Setup choices go in a root env file, not mid-run questions. Items: 1-4 the walk
coordinator's (T1); 5-7 to T2 (Tyr: 6 deploy_station.sh, 7 #34); then 9 for T3 (Tyr: gale-roundtrip.service and the
root env file; the kiosk entry is the walk coordinator's); 8 (Tyr with the core orchestrator: tests/ci.sh) gates every
merge.

## 2026-11-30 09:21Z

Plan version 2.20 landed, on Alex's word "Land it" (09:20Z), from the roadmap review and the capability check of
2026-11-30. What changed from 2.19:
- The plan now holds every ruling; a session works from the plan alone and reads the record only to trace why.
- Section 1.1 names the on-air requirements R1 to R4. Section 4.1 holds the test rules, with the test protocol of
  09:11Z as rule 9 (tiers T0 to T3).
- Stage 6 is single-channel 3G ALE (R3, "a stated goal"); stage 7 is voice with MELPe and Codec2; stage 8 is the
  release, started only when the system is finished; stage 9, last, is the operator tutorials (gale-web-tutorials).
  The AI-guided operator is out (D18). D20: the core keeps the lean SIS link only.
- A block beside the stages, done before stage 8: nets, duty and the station log, the monthly report, MSC stations
  in plain text, and a real-radio walk of each radio family. The core serves all of these; the kiosk had no screen.
- Stage 8's done-when adds the first-time member walk (under 10 keystrokes from power-on), a backup restored onto a
  rebuilt box with a member handout loaded at first start, and only radio families walked on a real radio.
- Later notes VOACAP propagation, the Station Mapper and the RFI collector for Alex to rule.

## 2026-11-30 09:40Z

Alex ruled on the round trip's dummy load (relayed to the Owner and the walk coordinator the same hour): the test uses
the kiosk's root-held approval, and there is no dummy-load word in `gale-roundtrip.env`, the units or the docs. He
confirms DUMMY LOAD once on each station's kiosk (SETTINGS > STEPS); it stays in force until the operator clears it
or the antenna setup changes. Under `gale-roundtrip.service` the suite checks only `steps.dummy_load.ok`, and refuses
with exit 2, "dummy load not confirmed", when it is not set. The 1 h expiry in gale-key and the same-UTC-day rule of
Har's gate (#30) go. Setup choices are made by section 4.1 rule 9, not asked mid-run; open questions go to Alex in one
message at the end of a report. Section 4.1 rule 8 now says so.

## 2026-11-30 10:32Z

Alex, after T3 run 20261130T102957Z failed on a walk written against the stub's services table: "the stub should be the
same code as the deploy, do not maintain more then one copy of the screens." Section 4.1 rule 2 now says so.
Alex, same hour: "it shouldnt be two codebases, use the actual modules as a unit test style." Rule 2 says so.

## 2026-11-30 15:20Z

Alex, with the new test framework merged (greybeard-ale PR 44, phoenix_nest_mars PR 10): "From now on, run tests only
through agent_walk.py t0 and t1, and read the results from last.txt (last.json and prev.json for detail). No hand-run
tests and no code review: the tests are the gate, and Alex decides merges." Section 4.1 rule 9 now names
`agent_walk.py t0` for T0 and `agent_walk.py t1` for T1, in place of `tests/ci.sh` and the `--stub-pair` suite.

## 2026-11-30 17:05Z

Alex's T3 run 20261130T162549Z stopped in SETUP: Gangleri's station name is not its amateur address. A station has
more than one call and address; the standard addresses each service on its own, and the core's own rule says a
source is the service's address, never a station-wide one. The core's receipt used the station-wide call, and no
test station had a call that differed from its address, so the drift reached T3. Alex: "Make that a rule"; "also we
may need to check each stations setup still confirms to the core". Section 4.1 rules 10 and 11 now say so.
Alex, the same hour: "the station setup has been kinda haphazardly evolving so I think the script needs to start
with a blank station and set it up. This step could use bare files to skip the walk"; "there are no real stations
both of these stations are dev stations and on dummy loads. only the scanners are listineg to real traffic". Rule
12, as draft wording until the station spec is written with him.

## 2026-11-30 18:25Z

Alex: "Close stage 3". Stage 3's done-when passed: the round trip command, started by Alex on Gangleri, passed twice
unchanged on both stations into the dummy loads, with preflight's hash check passed (T3 runs 20261130T175909Z and
20261130T180628Z, exit 0; T2 20261130T174542Z, exit 0). Gangleri sent to Har, Har's operator pressed K then y, Har
keyed the receipt and Gangleri showed its message acknowledged, then the same from Har to Gangleri. Both stations ran
the amateur service only, set up from blank by `deploy_station.sh --fresh`. The screen walks passed on both stations
on 2026-11-29 21:46Z. Stage 4 is current. Carried into it as they stood: the DUMMY LOAD persist fix
(`fix/s3-map-gaps`), phoenix_nest_mars PR 12 (#9) and greybeard-ale #55. MARS returns after them (core PR 13, the
harness station-name fix, and MARS in the station setup files).

## 2026-11-30 20:00Z

Alex, the development process given to Tyr: "Development process (Alex: "so we dont test every line change"): One
roadmap item at a time, on one branch. ... While building: write code and its unit tests together, and run only the
unit tests for the files you touched. No t0, t1, --fresh or station access while building. When the item is complete:
run t0 and t1 once, on the final tip, then open one draft PR. If t0 or t1 fails, fix and rerun once; still red goes to
Alex. Merge on green. Several merged items can share one T3. Stations: no agent touches them. They change only when
Alex picks T3 in the menu. Report to Alex only: PR ready, red, or a question only he can answer."
Alex, the same day, on T1: "A test harness sets up its own inputs." Section 4.1 rule 9 now says so, and no longer says
that Alex decides merges.

## 2026-11-30 21:40Z

Alex, on stage 4 under JITC conformance: "Add to ROADMAP stage 4, under JITC conformance: group call (slotted responses, each slot on time), AllCall (received, no response keyed) and AnyCall (slotted responses). Each widens the `ale` grant to that call type, and its refusal stays tested until then. Roadmap entries only; no build now."
Alex, the ALE answer ruling, the same day: "ALE answer ruling: A. Add a standing mode `ale`. ... Every per-key gate stays. The grant covers only answering calls addressed to the station's own self-address, never group or all-station calls."
Stage 4 now carries both.

## 2026-11-30 22:12Z

Alex, on granting `ale` for the tests: "it should grant ale like we grant dummy load", and "we used the steps walk
that the whole point of the fucking test harness". `--fresh` walks SETTINGS > STEPS > ALE ANSWER after DUMMY LOAD,
T2 reads its row from `steps`, and the test menu turns `ale` off on both stations when its run ends, pass or fail
("The station is never left answering calls after a test"). Section 4.1 rule 8 now says so.
Alex, the same day: "The test protocol has no user gates. No tier (T1, T2, T3, --fresh, choice 6) ever stops to ask
Alex anything: no y prompt, no consent flag, no question mid-run, no "worker stops and tells me". Everything a run
needs is set beforehand by script through the station's own steps, the way --fresh walks SETTINGS > STEPS > DUMMY
LOAD, and T2 checks it read-only. If a precondition isn't met, the run fails fast with a non-zero exit and the reason.
The exit code is the only gate." Section 4.1 rule 13 records it.

## 2026-12-04

Alex closed stages 6 and 7 in the question dialog (choice 6 exit 0, 216 PASS, main ead22d13, core 8213c1c). For stage 5
he ruled three changes:
1. The walked grants meet the grants part of stage 5's done-when. The walk stands in for the operator, and the done-when
   now says so.
2. Routing through a third station moves out of stage 5 into alpha testing, where it is shown as new stations are
   onboarded ("Beside the stages: alpha testing").
3. Choice 6 gets a check that EMCON revokes every grant, proved on T1 first.
That leaves #119 (machine mode and auto-QSL on Har, a radio head) and the EMCON check as stage 5's last gaps.

Alex, the same day: light health monitoring on the dev boxes, Har and Gangleri first (per-process CPU, memory,
temperature and fan, about once a minute, kept locally, read-only, no effect on the station's services). Changed the
same day: no agent watches the dev boxes; the service is installed, confirmed logging, and runs on its own, its log
there when it is needed. And a kiosk notice naming the busy process when CPU stays high while the station is idle, a
possible sign of malware: on the roadmap, built in order, not ahead of stage 5's gaps ("Next after stage 5's gaps").

Alex, the same day, on the alpha-tester app's needs (put to him one at a time): the cipher slot gets no lock on alpha
dev boxes; Level 0 is baked into the appliance and its definition, the public default keys (all zero) and the unit's
level go in phoenix_nest_mars #29; a member's startup pack carries the member's frequencies sealed on every route,
stick, air or paper, the dev route included (phoenix_nest_mars #30, against the stage 2 rule that the core holds
labels only); the enrolment pieces are not assigned and come from the first alpha enrolments; what ships is in stage 8.

Alex, the same day: stage 5 closed in the question dialog on choice 6 at main 4253fa7e, core b435c9f (stage 5 both
directions with Har as a radio head, the EMCON step on both stations). He ruled the run's one red, MELPe 2400 Har to
Gangleri (5 bit errors, uncoded 2400V, 10.7 dB through dummy-load leakage), a pass: "the link is the problem not the
code ... a pass with a note to test on the air later" (Later, "MELPe 2400 on the air").
