# MARSCOMAP pre-stage-8 evaluation list

Source: the Claude Doc "MARSCOMAP pre-stage-8 evaluation list" (https://claude.ai/artifact/DmP5Pf9gATKKhxDnuFe8xb). Agents read this repo copy.

Dec 9, 2026 · Alex

This list has 89 claims, standards and design goals for the appliance. The repos show full evidence for 34 and part of the evidence for 39. I found no evidence for 16. Sources disagree on 20 points, and 13 claims go further than the evidence.

## How to read the list

- **Shown:** a test file and a recorded result (a commit, a roadmap record or a results file) cover the claim.
- **Partly:** the evidence covers less than the claim. Examples: a simulated bench only, one station only, a document only, or a run whose log is not in the repo.
- **None found:** I found no test and no result.
- **Flag C:** the claim disagrees with another source (see Contradictions). **Flag O:** the claim goes further than the evidence (see Claims beyond the evidence).

Sources: ROADMAP = greybeard-ale ROADMAP.md at f9f9633d. README = greybeard-ale README.md. Core = phoenix\_nest\_mars, branch feat/appliance-core at 9365266. Site = the marscom.app pages read on 9 Dec (home, /roadmap v2.20, /skywaves v30, /why-a-terminal, /devices). Proofs v28 = the public Skywave to Bit Proofs page of 2 Dec. Briefing = the MARS Operator Appliance briefing of 2 Dec. Dec 9 update = the MARSCOMAP update doc for the web admin.

Limits: the choice 6 run logs stay on the station host, not in the repo, so I did not read them. Station values, frequencies, keys and CUI are not in this doc.

## 1. Standards and waveforms

| # | Claim or goal | Where stated | Standard | Evidence in the repo | Status |
| --- | --- | --- | --- | --- | --- |
| 1.1 | 110A transmit and receive, 75S and 75L included | README:16; ROADMAP:172 (R4) | MIL-STD-188-110A | tests/test\_m110a\_check.py, test\_live\_110a.py, test\_payload\_modes\_leg.py. The two-station payload mode walk is not confirmed passed on the stations (Dec 9 update). | Partly, O |
| 1.2 | STANAG 4415 at 75 bps | ROADMAP:172 (R4) | STANAG 4415 | Site /skywaves: 4 of 6 targets met. The targets come from public descriptions, not from the standard. | Partly, O |
| 1.3 | 110D Appendix D receiver, waveforms 0 to 13 | README:16; Site /skywaves | MIL-STD-188-110D App D | 60 of 60 outside recordings decode; tests/test\_m110d\_wid0\_poor.py; f9f9633d: waveform 0 meets Table D-LXIV Poor. | Shown, C |
| 1.4 | 110D transmitter and two-way interop (landing item 8) | ROADMAP:37 (done); Site /roadmap (item 8 "Now") | MIL-STD-188-110D App D | 5926d93d and third\_party/m110-modem/docs/110d-appd-tx.md. The run used a cloud host. No choice 6 log for 5926d93d or fefa5ad2 is in the repo. No other maker's receiver decoded our signal. 110D is not keyed between the stations. | Partly, C, O |
| 1.5 | 110D Appendix A LAN interface (m110\_lan) | ROADMAP:170 (R2) | MIL-STD-188-110D App A | tests/s5066\_appa\_test.cpp; fefa5ad: LAN test 108 of 108 for every 110D waveform. The stations run 110A through it. | Shown |
| 1.6 | 110B Appendix C receiver | README:16; Proofs (mark "Passed on our two stations") | MIL-STD-188-110B App C; STANAG 4539 | third\_party/m110b-appc/docs/RESULTS.md (simulator); 23 of 30 labelled recordings clean. Not in the send path. | Partly, C, O |
| 1.7 | STANAG 5066 with ARQ | ROADMAP:169 (R1) | STANAG 5066 | tests/test\_s5066\_arq.py, test\_s5066\_node.py, test\_s5066\_link.py; the Dec 2 two-station run with a lost frame resent; stage 4 closed. | Shown |
| 1.8 | SIS lean: one local socket per service, 2048-byte limit | ROADMAP section 2; D11 | STANAG 5066 Annex A | tests/test\_sis.py, s5066\_sis\_test.cpp. Section 2 says the confirm means keyed. SIS-01 (ROADMAP:754) says it means delivered with ARQ. | Shown, C |
| 1.9 | 2G ALE scan, call and link inside the reply windows | README:15 | MIL-STD-188-141B App A | tests/test\_ale\_link.py, ale\_link\_test.cpp, scan\_retune\_test.py; the Dec 1 two-station run. | Shown |
| 1.10 | AQC-ALE as a per-service option | Dec 9 update; Site /skywaves | 141B A.4.5, A.5.8 | tests/ale\_aqc\_test.cpp, ale\_aqc\_audio\_test.cpp. Simulated bench only. No choice 6 step runs it between the stations. | Partly, O |
| 1.11 | Single-channel 3G ALE with RLSU (stage 6) | ROADMAP:171 (R3) | 141B App C; STANAG 4538 less FLSU | tests/test\_ale\_rlsu.py, test\_rlsu\_leg.py; choice 6 at ead22d13, 216 PASS (ROADMAP record). | Shown, C |
| 1.12 | Follow-on traffic channel after an ALE link | Dec 9 update | 141B | Simulated two-station bench (T1); #154 closed. No choice 6 step between the stations. | Partly, O |
| 1.13 | LQA polling and channel choice by LQA (#147) | ROADMAP item 9 | 141B App A | tests/test\_lqa\_service\_leg.py covers the per-service LQA step only. Polling is not built. | None found |
| 1.14 | ALE group call, AllCall and AnyCall | Proofs not-yet list | 141B App A | Address packing on the AQC bench only. No call test. | None found |
| 1.15 | MELPe voice | ROADMAP stage 7; README:17 | STANAG 4591 | tests/melpe\_codec\_test.py, melpe\_stream\_test.py, melpe\_modem\_test.py, test\_gale\_voice.py; stage 7 closed at ead22d13. A MELPe 2400 red was ruled a pass. | Partly, C |
| 1.16 | Codec2 700C voice | README:17 | none named | tests/voice\_chain\_test.py, voice\_stand\_test.py, test\_gale\_voice.py. | Shown |
| 1.17 | ACP 127 with US SUP-1 | ROADMAP:174 | ACP 127(G), Nov 1988 | Core tests/test\_acp127.cpp, test\_acp127\_ops.cpp and sample fixtures. The core uses the frozen 1988 edition, not the current series. Two departures are written down (format line 3, TI letters). | Shown |
| 1.18 | ACP 126 forms | ROADMAP:174 | ACP 126(C) | Core tests/test\_compose.cpp; the forms are drawn from samples. | Partly, C |
| 1.19 | ACP 201 chat lines and receipts | ROADMAP:174; Core docs/api.md | ACP 201(A) para 313 | Core tests/test\_compose.cpp; receipt walks. ROADMAP open item 20: it is not known if a real MSC station ends its chat lines the same way. | Partly |
| 1.20 | ACP 117 routing indicators | ROADMAP:174 ("built in the core") | ACP 117 | Only a code comment names it (Core src/acp127.cpp:110). | None found, O |
| 1.21 | Ground routing request and routing through a third station | ROADMAP stage 5; docs/stages5-6-standards.md | ACP 193(A); 141B D.5.2.4, D.5.2.6 | No test. Moved to alpha testing as a stage 5 gap. | None found |
| 1.22 | Mercury send and receive | ROADMAP item 9 (held) | none named | Held on an interop question. | None found, C, O |
| 1.23 | Layers from 187-721D on the 141B Appendix D topology | ROADMAP section 1; Site /why-a-terminal | MIL-STD-187-721D; 141B App D | ROADMAP section 3 maps each layer and lists the gaps. Each layer has its own tests. No test of the layering itself. | Partly |

## 2. Station behavior and safety

| # | Claim or goal | Where stated | Standard | Evidence in the repo | Status |
| --- | --- | --- | --- | --- | --- |
| 2.1 | PTT on a hardware line, never VOX | ROADMAP:160; docs/gale-tx.md:174; Site /devices | none named | tests/test\_gale\_key.py; gale-key has no VOX path. | Shown |
| 2.2 | Every radio byte goes through the one guarded send; never 0xBE | ROADMAP:386 | none named | tests/test\_radio\_drivers.py, test\_radio\_frontend.py, test\_gale\_key.py. | Shown |
| 2.3 | One keying service; the core never reaches CAT or PTT | ROADMAP:213; Site /why-a-terminal | none named | tests/test\_gale\_key.py, test\_sis.py. | Shown |
| 2.4 | No automated route between services; a crossing test per send path | ROADMAP:160 | none named | tests/rt\_services.py, test\_harness\_services.py; Core tests/test\_route\_next.cpp; stage 1 record. | Shown |
| 2.5 | Hourly key cap and longest key | ROADMAP:289 | none named | tests/test\_eng\_gates.py, test\_gale\_rx.py. Test stations run with the cap raised. ROADMAP:1013: the strip's hourly room does not count controller keys. | Shown |
| 2.6 | EMCON (radio silence) | ROADMAP:193, :289 | 141B D.5.2.7 | tests/test\_emcon\_leg.py, e2e/emcon.spec.ts; the stage 5 EMCON step. The EMCON revoke is not in choice 6. | Partly |
| 2.7 | Station identification every 10 minutes | ROADMAP:348, :973 | none named | tests/test\_gale\_key.py. Line 479 says the amateur table carries no station ID (ruling of 29 Nov: the ALE sounding identifies the station). | Partly, C |
| 2.8 | Tests key only into dummy loads; nothing is sent on air | ROADMAP:453; every proofs page | none named | tests/test\_fresh\_station.py (dummy load step, exit 2), test\_air\_steps\_leg.py. | Shown |
| 2.9 | The scanner cues the transceiver to retune in time to answer | Briefing (Dec 1) | 141B reply window | tests/scan\_retune\_test.py, test\_scanner\_lag.py; the Dec 1 run; retune retries at f34ab31. | Shown |
| 2.10 | Idle-CPU notice as a sign of malware | ROADMAP:89, :858; Site /skywaves ("Tested") | none named | tests/test\_idle\_cpu\_leg.py. Its check is choice 10, outside choice 6. ROADMAP says its done-when is not met. | Partly, C, O |
| 2.11 | Drive level set per station | ROADMAP:95 (#137) | none named | tools/drive\_level.py; results/station-characterization. Drive level fails on both stations. | None found |
| 2.12 | LDG AT-200PC tuner | Site /devices ("Tested on a dev station") | none named | tests/test\_ldg\_tuner.py, test\_ldg\_tune\_walk.py. No keyed tune is recorded as passing. | Partly, C, O |
| 2.13 | Radio families: Yaesu 5-byte, Yaesu ASCII, Icom CI-V, Kenwood | ROADMAP section 3 | none named | tests/test\_radio\_drivers.py, radio\_sims.py. Only the Yaesu 5-byte family is walked on a real radio. The other three run on simulated radios. | Partly, C, O |
| 2.14 | WWV time clock | ROADMAP (after the roadmap, and landing item 9) | none named | tests/wwv\_clock\_leg.py, wwv\_block\_test.py, test\_wwv\_timecode.py; f9f9633d turns it on at both stations through --fresh. | Shown, C |
| 2.15 | Recorded decode on munin; the big brain is never in the live receive path (#115) | Site /devices; ROADMAP item 9 | none named | tests/test\_recorded\_decode.py; the T2 recorded-decode checks; f9f9633d says it is proven live. | Shown, C |
| 2.16 | Store first; the engine stops without its data store | Briefing | none named | tests/test\_store\_first\_run.py, test\_store\_catchup.py. | Shown |
| 2.17 | Station time from GPS and PPS | docs/gps-pps.md | none named | tests/test\_gps\_pps\_host.py, test\_gps\_pps\_firmware.py. | Shown |
| 2.18 | Power status primitive (#129) | ROADMAP item 9; f9f9633d | none named | tests/test\_power\_primitive.py (simulator and no-UPS providers). Primitive only, as ruled. | Partly |
| 2.19 | Install needs no internet | ROADMAP stage 8 | none named | The QEMU image test has no network device (docs/factory-image.md:94). | Partly, C |
| 2.20 | Both stations characterized: passband sweep and Har's M4 check | ROADMAP:835, :851 | none named | results/station-characterization (both stations); tests/test\_m4\_measure.py. Har's M4 check is incomplete (WWV and noise). | Partly |
| 2.21 | Supported receivers: RSP2 and RSPdx-R2; Pi 5 preliminary; RTL-SDR not supported | Site /devices | none named | tests/rsp2\_stream\_test.cpp, rtlsdr\_test.cpp. The Pi 5 timing result is on the site only. | Partly |

## 3. Operator interface

| # | Claim or goal | Where stated | Standard | Evidence in the repo | Status |
| --- | --- | --- | --- | --- | --- |
| 3.1 | The web screens are the only operator interface; the kiosk opens at power-on | README:18; Briefing | none named | tests/test\_kiosk\_walk.py; the apps/gale-web/e2e specs; docs/gale-kiosk.md. | Shown |
| 3.2 | The screen talks only to the core API; another interface could use the same API | Site /why-a-terminal; Core docs/api.md | none named | The core's api/core-api.json contract file. No second interface is tested. | Partly |
| 3.3 | A first-time member sends one message from power-on in under 10 keystrokes, with no guide | ROADMAP:820; Briefing | none named | No test found. | None found |
| 3.4 | Screens review phases 1 to 7 done; walk.spec.ts tasks a to h green on both profiles | ROADMAP (beside the stages); Dec 9 update | none named | apps/gale-web/e2e/walk.spec.ts, task-walk.ts; commits per phase; choice 6 green at c387d925 and f34ab31b. Alex's kiosk walk is not recorded. | Shown |
| 3.5 | STE as the second language, picked by one core row | ROADMAP:35; Site /skywaves | ASD-STE100 | tests/test\_ste\_check.py; tools/ste. The core text and the guide pages are not in a second language (#166 item 7), and that work has no place on the roadmap. | Partly, O |
| 3.6 | A feature is done only when its screen and guide page ship | ROADMAP (beside the stages) | none named | No check matches features to guide pages. | None found |
| 3.7 | The operator's y before every send; the y question names the service, the channel and the ID | ROADMAP:213; Briefing | none named | e2e/confirm.spec.ts and the compose specs. | Shown |
| 3.8 | Operator work: nets, duty, monthly report, MSC plain link, Practice traffic | ROADMAP (beside the stages) | none named | Core tests/test\_ops.cpp; e2e/duty-log.spec.ts, chat-plain.spec.ts. The real-radio walk per family is not done. | Partly |
| 3.9 | Stage 4 done-when: Alex keys each offered waveform from compose and sends by ARQ from the kiosk | ROADMAP stage 4; Briefing | none named | tools/agent\_walk.py walks it for him. The roadmap's operator-work block does not record Alex's kiosk walk as met. | Partly, C |
| 3.10 | Agent help in the GUIDE screen, question and answer only (#167) | ROADMAP:44 | none named | Not built. | None found |
| 3.11 | Operator tutorials (stage 9) | ROADMAP:825 | none named | Not started. | None found |

## 4. Test protocol

| # | Claim or goal | Where stated | Standard | Evidence in the repo | Status |
| --- | --- | --- | --- | --- | --- |
| 4.1 | One command, no agents; the exit code is the only gate; no user gates | ROADMAP section 4.1 | none named | tests/test\_test\_menu.py, test\_run\_all\_harness.py. | Shown |
| 4.2 | Tiers T0 to T3; the T1 stand mirrors the stations; a read-only T2 preflight on each deploy | ROADMAP section 4.1 | none named | tests/rt\_stand.py, test\_agent\_walk\_tiers.py, test\_station\_setup.py. | Shown |
| 4.3 | Every deploy sets the station up from blank (--fresh); one deploy script with a hash manifest | ROADMAP section 4.1 | none named | tests/test\_fresh\_station.py, test\_deploy\_station.py. The rule is changed in part (WWV, key cap). | Shown |
| 4.4 | Fail fast, with 60-second caps | ROADMAP section 4.1 | none named | Caps in tools/air\_steps\_leg.py, ale\_leg.py, emcon\_leg.py, deploy\_station.py. No test of the caps found. | Partly |
| 4.5 | Tests read screen text and the core API, never screenshots | ROADMAP:450 | none named | tools/agent\_walk.py; tests/test\_agent\_walk\_run.py. | Shown |
| 4.6 | Conformance checks drawn from the JITC test procedures | ROADMAP section 4.1; Briefing (Dec 1) | JITC procedures | Cited in tools/ale\_leg.py, agent\_walk.py and docs/test-procedure.md. No list shows which procedures are covered. | Partly |
| 4.7 | Choice 6 pass counts at each landing | ROADMAP status block and landing order | none named | Commit messages and roadmap lines only. The Dec 9 update could not find the 371 PASS count or the runs at 5926d93d and fefa5ad2. | Partly, O |
| 4.8 | Done means against the real core or on Gangleri | ROADMAP section 4 | none named | Several results are bench or cloud-host only (1.4, 1.10, 1.12). | Partly |

## 5. Release and licensing

| # | Claim or goal | Where stated | Standard | Evidence in the repo | Status |
| --- | --- | --- | --- | --- | --- |
| 5.1 | greybeard-ale is GPL-3.0; third-party code keeps its own licence | README:62 | GPL-3.0 | LICENSE; third\_party/m110-modem/LICENSE (GPL-3.0); third\_party/openALE/LICENSE (MIT). third\_party/m110b-appc and third\_party/melpe have no licence file. | Partly |
| 5.2 | The MELPe reference code ships in the release | ROADMAP:816 | STANAG 4591 | third\_party/melpe/README.md says the import carries no added redistribution grant. The public export excludes it. | None found, C |
| 5.3 | The core (phoenix\_nest\_mars) licence | Core README ("varying licenses") | none named | No LICENSE file on feat/appliance-core. The site names no licence. | None found |
| 5.4 | The public repo: fresh history, built by allow-list, no real calls or frequencies | ROADMAP:813, :423 | none named | tools/public\_export.sh, tests/test\_public\_export.py. | Partly, C |
| 5.5 | The CUI and FOUO call is Alex's, never an agent's | ROADMAP:813; docs/public-sync.md | none named | Rule text in both. The export refuses an exclude entry that does not exist (tests/test\_public\_export.py). | Partly |
| 5.6 | The image boots, takes a settings USB at first boot, and rolls back | ROADMAP stage 8, :818 | none named | docs/factory-image.md: a QEMU prototype, with a rollback test that passed in QEMU. It was never on real hardware, and it names the old HP plan. | Partly, O |
| 5.7 | With no settings USB the box starts in amateur, with the public default keys | ROADMAP record (4 Dec) | none named | tests/test\_amateur\_world.py; core #29. The public default keys are the same on every box, so they give no secrecy. | Partly |
| 5.8 | A full spool with a stated minimum RAM | ROADMAP:50 | none named | No figure is stated yet. | None found |
| 5.9 | The box offers only radio families walked on a real radio (#160) | ROADMAP item 10 | none named | Not built. | None found, C |
| 5.10 | A backup restored onto a rebuilt box keeps the station card; a member handout loads at first start | ROADMAP:822 | none named | Core tests/test\_groundzero.cpp; tests/rt\_groundzero.py; the #125 T1 case. The live leg is still to run. | Partly |
| 5.11 | Boxes are not updated after they ship; a box sealed for years rallies with what is on it | ROADMAP:814; Briefing (ground zero) | none named | Core tests/test\_groundzero.cpp: a box sealed four years, with every tape expired, rallies. | Shown |
| 5.12 | An amateur-only appliance, not an official product of any MARS branch | Site home | none named | The test baseline is amateur only, and on-air MARS is parked. Stage 8 adds MARS through the settings USB. | Partly |
| 5.13 | Alpha install: one command, then hands-off; an outward tunnel only | Site home; README:25 | none named | Described in docs/test-procedure.md. No test of the install path found. | Partly |
| 5.14 | The briefs and proofs pages follow the roadmap | ROADMAP section 4 | none named | The Briefing (2 Dec) shows 3 of 5 stages done. Proofs v28 (2 Dec) stops at stage 4. ROADMAP shows stages 0 to 7 of 10 done. | None found, C |

## 6. Design goals

| # | Claim or goal | Where stated | Standard | Evidence in the repo | Status |
| --- | --- | --- | --- | --- | --- |
| 6.1 | The core serves two worlds: one routing table, one address list, a service flag | ROADMAP section 1 | none named | Core tests/test\_route\_next.cpp; tests/test\_services.py; stage 2 record. | Shown |
| 6.2 | Services are tables; no service name in code; a third service needs no code change | ROADMAP section 1 | none named | tests/test\_no\_service\_names.py (both repos), make\_test\_services.py; stage 2 record. | Shown |
| 6.3 | One master controller (gale-rx); radios are a table; more than one radio | ROADMAP section 1 | 141B App D | tests/test\_gale\_rx.py; a second receiver added as one row (stage 2). | Shown |
| 6.4 | Priority in the table | ROADMAP section 1, :376 | 141B D.5.2.5.1; 5066 priority; ACP 127 precedence | ROADMAP:376 maps it as a gap. No test found for link order by priority. | Partly |
| 6.5 | Mode set by CAT; DIG/U is the operator's setting | ROADMAP section 1 | none named | tools/radio\_mode.py; tests/test\_radio\_drivers.py. | Partly |
| 6.6 | The standards gaps are written down | ROADMAP section 3 | none named | The section 3 gap table. | Shown |
| 6.7 | Service tables ship locked; the amateur table is public; restricted values stay on the station | ROADMAP section 2; rule 4 | none named | tests/test\_services.py, test\_deploy\_station.py. | Shown |
| 6.8 | Gangleri and Har are dev boxes; no cipher-slot lock on alpha dev boxes | ROADMAP (dev protocol; record of 4 Dec) | none named | Rule text only. | Partly |
| 6.9 | No MSC cipher is rebuilt; our own encryption is appliance to appliance; codress is refused in a plaintext service | Briefing; Core docs/api.md | ACP 127(G) 146.a | Core tests/test\_crypto.cpp, test\_compose.cpp. | Shown |
| 6.10 | White room: the adviser's source code is not used | ROADMAP:1026 | none named | No check found. ROADMAP:388 still calls his files the source of per-radio knowledge. | None found, C |
| 6.11 | The station runs itself, routing and answering within each service (stage 5) | ROADMAP stage 5 | none named | Choice 6 at 4253fa7e, both directions. Gaps: third-station routing, EMCON revoke, Har machine mode (#119). | Partly |
| 6.12 | Ground zero: forms, not files; the member chooses the keymaster | Briefing | none named | Core tests/test\_groundzero.cpp. | Shown |

## Contradictions

| # | Subject | One source says | Another source says | Items |
| --- | --- | --- | --- | --- |
| 1 | 3G ALE decoding | README:15: bursts are recognized and typed, not decoded | ROADMAP: stage 6 done; Proofs: 19 of 39 decoded; docs/ale3g.md calls it stage 9 | 1.11 |
| 2 | MELPe in the release | README:17: not included, members add it | ROADMAP:816: it ships; third\_party/melpe: no redistribution grant, held from the public repo | 1.15, 5.2 |
| 3 | MELPe 2400 result | ROADMAP stage 5 record: the red was ruled a pass | Site /roadmap: failed twice at item 1 (Dec 8) | 1.15 |
| 4 | 110D two-way (item 8) | ROADMAP:37: done | Site /roadmap: "Now", no result; Site /skywaves: not yet tested | 1.4 |
| 5 | 110D waveform 0 on Poor (#23) | f9f9633d: met | Site /skywaves and Dec 9 update: open, 2 of 10 | 1.3 |
| 6 | 110B Appendix C | Proofs mark: passed on our two stations | The same page: not in the send path, not keyed between the stations | 1.6 |
| 7 | Meaning of the SIS confirm | ROADMAP section 2: keyed | ROADMAP:754 (SIS-01): delivered with ARQ | 1.8 |
| 8 | ACP 126 source | Core README: no ACP 126 edition could be read | Core docs/api.md cites ACP 126(C) paras 106-107; ROADMAP:393 lists ACP 126(C) on file | 1.18 |
| 9 | Deferred work | Site /roadmap: nothing is deferred | ROADMAP item 9: Mercury and #111 are held | 1.22 |
| 10 | Station ID on amateur | tests/test\_gale\_key.py:479: the amateur table carries no station ID | ROADMAP:973: the 10-minute ID still applies; Briefing: amateur sends carry the ID | 2.7 |
| 11 | LDG tuner | Site /devices: tested on a dev station | Proofs: no keyed tune recorded as passing | 2.12 |
| 12 | Idle-CPU notice | Site /skywaves: tested | ROADMAP:89: done-when not met | 2.10 |
| 13 | WWV clock | f9f9633d: on at both stations (landing item 9) | Site /skywaves: not wired; ROADMAP section after the roadmap: later work | 2.14 |
| 14 | Receive split (#115) | f9f9633d: proven live | Site /skywaves: not proven | 2.15 |
| 15 | Internet at install | ROADMAP stage 8: no internet needed | Site /devices: an internet connection is a minimum | 2.19 |
| 16 | Stage 4 done-when | ROADMAP stage 4: Alex keys and sends from the kiosk | Stage 4 closed on the agent walk; Alex's kiosk walk not recorded | 3.9 |
| 17 | Public repo rules | ROADMAP:813, :423: allow-list, no real calls or frequencies | docs/public-sync.md: an exclude list on a snapshot; call signs and frequencies ruled public (#150) | 5.4 |
| 18 | Radio support | Briefing: Icom, Kenwood and more Yaesu radios on the support list | ROADMAP item 10 (#160): the FT-897D and FT-857 families only | 2.13, 5.9 |
| 19 | Briefs follow the roadmap | ROADMAP section 4 rule | Briefing and Proofs v28 (2 Dec) do not show stages 5 to 7 | 5.14 |
| 20 | White room | ROADMAP:1026: the white-room ruling | ROADMAP:388: the adviser's files are the source | 6.10 |

## Claims beyond the evidence

| # | Claim | What the evidence shows | Items |
| --- | --- | --- | --- |
| 1 | STANAG 4415 at 75 bps is met | 4 of 6 targets, and the targets are not from the standard | 1.2 |
| 2 | 110D works with other equipment | Our transmitter matches outside recordings. No other receiver decoded our signal. | 1.4 |
| 3 | 110B Appendix C passed on our two stations | Simulator and recordings only | 1.6 |
| 4 | AQC-ALE and the follow-on channel pass | Simulated bench only | 1.10, 1.12 |
| 5 | ACP 117 is built in the core | A code comment only | 1.20 |
| 6 | The idle-CPU notice is tested | Its done-when is not met | 2.10 |
| 7 | The LDG tuner is tested | No keyed tune pass is recorded | 2.12 |
| 8 | Four radio families are supported | Three run on simulated radios only | 2.13 |
| 9 | STE ships as the second language | The screens only; not the core text or the guide pages | 3.5 |
| 10 | Choice 6 green at each landing | The run logs are not in the repo | 4.7 |
| 11 | 75S and 75L pass between the stations | The payload mode walk is not confirmed on the stations | 1.1 |
| 12 | Nothing is deferred | Mercury and #111 are held | 1.22 |
| 13 | The image boots and rolls back | QEMU only, never on real hardware | 5.6 |
