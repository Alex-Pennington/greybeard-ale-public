# Agent walk report: Gangleri, 2026-11-28

Station A is Gangleri, with the FT-897D on its SCU-17. This was the first agent walk of gale-web,
run live against the installed core. Station B (Har) is not set up, so this walk covered A's
screens only.

Calls, frequencies, serials and the channel table are left out of this report. A channel is named
by its designator.

## How the walk was driven

- `tools/agent_walk.py` runs one headless Chromium and talks to it over the DevTools pipe (it
  opens no debugging port). It reads `innerText`, plus visible field values and the selected row,
  as text. Keys go in batches as `Input.dispatchKeyEvent`, so they are trusted events, and each
  batch returns only the lines that changed and any core command that answered `ok:false`. The
  driver masks frequencies, calls and device serials in everything it returns.
- Gangleri's kiosk policy (`/etc/chromium/policies/managed/gale-kiosk.json`) sets
  `RemoteDebuggingAllowed: false`, so a browser on the box cannot be driven. The policy was left
  alone. The browser ran on saga, at `http://127.0.0.1:4101/`, reached through
  `ssh -L 127.0.0.1:4101:127.0.0.1:4101 gangleri`. The core saw Host `127.0.0.1:4101`, Origin
  `http://127.0.0.1:4101` and a loopback peer, which is what it already accepts. Port, CSP and
  origin check were not changed.
- The viewport was 1280x1024, the mode of the kiosk's DP-1 display.

## On-air sends

No transmission went on the air. There were two attempts, each made once, and no y question ever
opened for either.

| Time (UTC) | Screen | Action | Result |
|---|---|---|---|
| 21:31:48Z | COMPOSE | Ctrl+Enter, To this station's own call, Subject WALK TEST, one line | Refused by gale-web before any question: "not sent: the core's route is not gale-tx WAV files (greybeard-ale station controller over STANAG 5066 SIS (frames to the outbox)): gale-web queues no traffic on it". gale-key was never asked. |
| 21:34:01Z | TUNER | t, then m (memory tune) | Refused before any question: "tune refused: the core's tuner reply is protocol none, not ldg-tuner/1". |

Through the walk the status strip read EMCON off, gale-key answering, and room 12 of 12 this
hour. Afterwards gale-rx, gale-key and appliance-core each showed `NRestarts=0`.

One y was pressed on a protected question that was not a transmission. At 21:37:16Z, RADIO c
recorded designator TVE for 30 s. CAPTURES then listed it as "30.8 s, operator-TVE". The
recording stays on Gangleri and in the store.

## Per-screen results

| Screen | Key | Result | What it showed |
|---|---|---|---|
| MAIN | F10, q | pass, with defects | world, scan window, Received list, core log line, Contacts, status strip; RX lines say "no rx_log call yet (core ask 18)"; no Call panel (#11); strip overflows (#9) |
| INBOX | m, F3 | pass | 28 records; M, D, P toggles work; / Find filters; r refuses a modem decode ("no known sender"); e Export wrote a log line "exported by the operator" |
| MSG-VIEW | Enter | pass | TEXT, DECODED, EVENTS, PROPS tabs move with Left and Right |
| COMPOSE | c, F2 | **fail** for its purpose | fields, templates, Alt+T, Alt+P and the empty-field checks work; sending is refused for every message on this core's route (above) |
| OUTBOX | o, F5 | pass, with a defect | one WRITTEN message from 2026-11-26 (a stage-zero dummy-load test, not keyed); its header reads "Waiting 0 Held 0 Failed 0" |
| STATION | i | pass, with defects | call, amateur call, fingerprint, the settings gale-key sees; g gives no sign it read again; a opens an empty box although an amateur call is set |
| DETAILS | n | pass | state, clock, GPS, health, newest calls, best heard |
| GUIDE | F1, ? | pass | falls back to the MAIN page and says so ("no guide page for DETAILS yet") |
| HELP | Shift+F1 | pass | the keys for the screen and the state words |
| Theme, scale | F12, Ctrl+=, Ctrl+0 | pass | no change to the text, as expected |
| Station setup layer | F8 | pass | the rail switches; letters for station screens work only after F8 |
| PENDING | p, F4 | pass | nothing needs action, no format errors |
| SEARCH | s, F6 | pass | fields drawn; their inputs have no accessible names |
| ACTIVITY | a, F7 | pass | IN/OUT, APP, EVENTS tabs; shows the 2026-11-26 sends of the outbox message |
| REPORTS | r | pass, with defects | 1 station log and 2 COMTRAFSTAT render; 3 COMTRAFSUM opens a FREE_FORM draft in COMPOSE; the counts disagree (defects 6, 7) |
| MACHINE MODE | b | pass | machine mode OFF, no standing grants |
| GUARD LIST | g | pass | empty |
| ROUTING | u | pass | routing OFF, no rules |
| TUNER | l | pass, with defects | "Tuner absent"; r, b, s, t refuse with reasons; 1 fails with a protocol error (defect 9) |
| RESENDS | e | pass | empty, room 12 of 12 |
| TRAINING | t | pass, with defects | on and off both asked with y and both worked; a practice send was refused ("training is on"); see defects 10, 11 |
| CALLS | k | pass | the list and Enter Details work; Enter pressed in the same batch as opening the screen gets "pick a transmission first", because the rows are not loaded yet |
| HEARD | w | pass | LQA table, "no favourites file" |
| RADIO | d | pass, #17 shown | "no receivers_status call yet (core ask 19)" on both receivers; h, H, r, c, p work; T (trim) is never offered |
| HEALTH | h | pass, with a defect | clock, WWV, GPS, health check, engine, scanner log, radio |
| CAPTURES | v | pass, #17 shown | 266 recordings, newest 50; A Play says "playback is not served by this core ... no capture_audio call (a core ask)" |
| RX LOG | y | pass, #17 shown | "not available: this core has no rx_log call yet (core ask 18)"; s and r filters change their labels |
| SETTINGS | x | pass, with defects | the settings table and "What this box runs with"; nothing was changed |
| SCHEDULE | x then n | pass | "no nets in the schedule" |
| CHANNELS | x then c | pass | designators only, no frequency column |
| BOOK | x then b | pass | the book is empty |
| FORMS, FORM-EDIT | f, Enter | pass | 21 built-in forms; CARD_SAVE opens; Ctrl+Enter on an empty field says "not run: out: this is needed" |
| KEYS | j | pass | no keymasters, no cards, cipher slot pna-aes v2 |
| NO-DATA | none | not reached | the store is mounted |

## The four #17 commands against the real core

| Command | What the screen did |
|---|---|
| rx_log | MAIN and RX LOG say "not available: this core has no rx_log call yet (core ask 18)". The page polls it on every screen, about every 2 s: 83 `unknown cmd` replies in about 12 minutes. |
| receivers_status | RADIO says "not available: this core has no receivers_status call yet (core ask 19)" for RSP2 and 897. |
| capture_audio | Never sent. CAPTURES A says playback is not served. |
| scanner_trim | Never sent. scanner_status carries no trim field, so MAIN and RADIO never offer T. |

One more call the core does not know: `setup_status` answers `unknown cmd` once on every page
load.

## Defects

1. **COMPOSE cannot send on this station's route.** Screen COMPOSE, action Ctrl+Enter. The screen
   showed "not sent: the core's route is not gale-tx WAV files (... STANAG 5066 SIS ...): gale-web
   queues no traffic on it". I expected the message to queue and the y question to open after
   `written`. On the installed core no gale-web message can reach the air.
2. **The world is reported three different ways.** MAIN says "World: MARS + AMATEUR". SETTINGS
   says "Worlds this station works: mars", and STATION says gale-key sees "Worlds worked: mars".
   COMPOSE, addressed to the station's own MARS-form call, said "Service: Amateur (the only service
   this station works; ... not in the address book)". It then switched the template to Plain text,
   because "the Amateur service does not offer General admin message". I expected one world
   everywhere. With mars worked, a MARS call should not be routed as amateur.
3. **#9: the status strip overflows at 1280 px.** On every screen, seven strip counters lie past
   the right edge: "in 0 acked 0 no receipt 0 written 1", "scanning", "clock set, WWV ...", "GPS
   no file", "health ok", "778 overload/restart" and "core up". At default scale the last one ends
   at x=2315 against a 1280 px viewport. The page does not scroll, so they are clipped and the
   operator cannot see them.
4. **#11: MAIN has no Call panel.** The right column shows Contacts, then the channel, SINAD and
   SYNC lines, with no "Call" or "no call in progress" panel. This holds in both layers.
5. **OUTBOX counts leave out a WRITTEN message.** The header reads "Waiting 0 Held 0 Failed 0"
   while the list holds one message "Waiting for the key (WRITTEN)", and the status strip says
   "waiting 1" and "written 1". I expected the header to count it.
6. **COMTRAFSTAT and COMTRAFSUM count the unkeyed message differently.** COMTRAFSTAT says
   "OUTGOING NOT YET DELIVERED: NONE". COMTRAFSUM says "SENT ... R 1 TOTAL 1" and "NOT DELIVERED
   0". The only outgoing message was WRITTEN and never keyed. I expected it under not yet
   delivered and not under sent.
7. **COMTRAFSUM says RECEIVED TOTAL 0, against 28 records in INBOX.** All 28 are UNVERIFIED modem
   decodes, so leaving them out may be by design. If so, the summary does not say that it leaves
   them out.
8. **TUNER offers a tune the screen has already blocked.** The screen says "Tuning blocked: tuner
   absent", yet t opens the m/f tune chooser, and the refusal comes only after a choice. I
   expected t to say at once that tuning is blocked.
9. **TUNER antenna 1 fails on a protocol error.** Key 1 gives "antenna 1 refused: request must be
   one flat JSON object" (core command `tuner_antenna`). The other tuner keys refuse with a
   reason about the absent tuner. This one says gale-web sent a request the core cannot parse.
10. **TRAINING shows "0 received, 0 waiting to send" for the station's own store.** The store
    holds 28 received and 1 written. The "Leave training" question says the same.
11. **The status strip says "scanner NOT ANSWERING" while training is on.** The training text
    says the station's own radio keeps receiving underneath. I expected the strip to keep showing
    the scanner's real state.
12. **SETTINGS and HEALTH disagree about GPS and the radio file.** SETTINGS ("What this box runs
    with") lists "GPS set" and "Radio state set". HEALTH says "GPS not available: no file" and
    "Radio not available: no file".
13. **STATION a opens an empty amateur-call box although a call is set.** STATION shows the
    amateur call. The editor that a opens is blank, so an operator who presses Enter there may
    clear it.
14. **STATION g gives no feedback.** "g Read again" changes nothing and shows nothing. Other
    screens say what they read.
15. **The clock age differs between screens.** In the same minute HEALTH said "set by WWV 27 min
    ago" and RADIO said "last reading 31 min ago".
16. **CAPTURES Source is always "-".** The column holds "-" in every row.
17. **The page polls rx_log on every screen.** It answers `unknown cmd` about every 2 s on every
    screen, not only on RX LOG and MAIN. That makes needless core traffic and a growing error log.
18. **The fields carry no accessible names.** Inputs on SEARCH, REPORTS, the INBOX find box and
    the STATION amateur-call box have no aria-label or name. A text reader sees only "input".
19. **COMPOSE drops a typed draft on Esc without a question.** Esc Esc out of COMPOSE with To,
    Subject and Text filled went straight to MAIN. I expected a question, or a kept draft.
20. **Screens with a question move it outside `<main>`.** This is a note for walk tooling, not an
    operator defect. The y questions and the help-line messages ("not run: out: this is needed")
    are drawn outside the `<main>` element, so a reader scoped to `<main>` misses them.

## Not exercised, on purpose

- **Every action that rewrites or deletes station records:** INBOX k, K, x and u; MSG-VIEW Done,
  Discard, Tag and Correct; PENDING x and X; machine-mode Save and Purge; guard-list Add and
  Remove; routing rule changes; TRAINING R (start over); every SETTINGS change, including the PTT
  line and key-by-CAT.
- **Sends to any station other than this one:** CARD_SEND, BUNDLE_SEND, PARTS_* and RESENDS Send.
  Machine mode and routing ON would allow automatic sends.
- **The 2026-11-26 WRITTEN message in OUTBOX:** I did not key it, Send again it or cancel it. Its
  text is a dummy-load keying test, and it is not this walk's traffic.
- **MSG-VIEW T (Send again) on a received decode.**
- **The two-station checks:** Har is not set up.
