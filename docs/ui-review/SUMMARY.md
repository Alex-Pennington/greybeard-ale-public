# MARSCOMAP operator interface: ranked findings

The end of Phase 1 of the operator-interface review (the brief: munin `~/claude/MARSCOMAPP_REVIEW_BRIEF.txt`).
It joins the five audits and the task walk into one list, with one entry per root cause. Each entry names every
audit that found it. Entries are ranked by how badly they block a new operator: a wrong answer or a wrong action
first, then a task that cannot be finished, then a task that is slow or unclear.

Sources, all in this repository:

| Source | Made by | Findings file |
|---|---|---|
| Audit 1, vocabulary | `tools/ui_audit/vocab.py` | `docs/ui-review/vocab.md` |
| Audit 2, key map | `tools/ui_audit/keymap.py` | `docs/ui-review/keymap.md` |
| Audit 3, naming | `tools/ui_audit/naming.py` | `docs/ui-review/naming.md` |
| Audit 4, simple case | `tools/ui_audit/simplecase.py` | `docs/ui-review/simplecase.md` |
| Audit 5, editable versus read-only | `tools/ui_audit/editable.py` | `docs/ui-review/editable.md` |
| Task walk, tasks a to h | `apps/gale-web/e2e/walk.spec.ts`, `e2e/task-walk.ts` | `docs/ui-review/walk-tasks.classic.md`, `walk-tasks.new.md` |

How this list was checked:

- Every `file:line` below was opened again for this summary. Paths without a prefix are under
  `apps/gale-web/src/`.
- Core citations are to phoenix_nest_mars `saga/feat/appliance-core` at 84aa5dd, read with `git show`.
- Standards were read again in Alex's reference set on munin (`~/claude/references/`) with pdftotext. Page
  numbers are PDF page indexes in those files. The AM 6 Net Plan and its annexes come first. AM 6 Annex J
  (Message Procedures, MAR 2016) and Annex I (Message Forms, DEC 2017) are FOUO. Where a public source supports a
  point (ACP 121, 126, 127, 131; AM 6 Net Plan, 4 Jan 2021), it is cited first; the FOUO annexes are cited by
  locator only: title, section and page. AM 6 Annex I (Text Message Formats and Reports, SEP 2019) is Distribution Statement A
  (its PDF p.1), so it is quoted.
- The audits read their standards from copies in `~/msc-handoff/standards` on saga (for example
  `docs/ui-review/vocab.md:7`). Where this summary cites a standard, the page was re-read in the munin copy.
- The file `STANAG_5066_v2.pdf` in the munin set carries "V1.0.2" in its page headers (PDF p.32). It is cited
  as STANAG 5066 (file `STANAG_5066_v2.pdf`).

Fix class: **direct** means wording, naming, a value format or a key binding, with no layout change. **Layout**
means a screen arrangement changes, so it goes through the mockup and tester steps in `PLAN.md`. **Core** means
the cause is in phoenix_nest_mars. That repository's owner makes the change, and this repository reports it.

## Ranked findings

### 1. A letter on the key rail does something else on the screen you are on

- **Screen:** every screen that draws the rail. The key-map audit counts 107 rail letter and layer pairs on 34
  screens where the letter is also a screen action.
- **Source:** the rail draws each start-screen letter beside its screen name on every screen (`frame/parts.tsx:91`).
  A letter opens a screen only on MAIN (`keys.ts:112`). Example: the rail shows `x` for Settings, while `x` on
  MSG-INBOX is "Done (PROCESSED)", which marks the message dealt with "at once" (`screens/msg/keys.ts:16`, bound
  at `screens/msg/Inbox.tsx:103`). On MSG-OUTBOX, `x` is Cancel, which asks first (`screens/msg/keys.ts:59`).
- **Found by:** key map K1 and K2 (`keymap.md` §3, §3.1); simple case (task a offers 89 keys, and 3 are needed,
  `simplecase.md` per-task table); vocabulary (the KEY-RAIL surface).
- **Standard basis:** none found. No standard in the library defines a key or a key mnemonic for an operator
  terminal (`keymap.md` §2).
- **Fix class:** layout (the frame).

### 2. "Is the station linked?" has two answers, from two sources

- **Screen:** the status strip on every screen, and MAIN.
- **Source:** the strip reads the core's `status.link` (`frame/parts.tsx:297`). MAIN's link line reads
  `ale_calls`, the station controller's view (`screens/main/link.ts:60`). On the stub they disagree: the strip
  says "linked AAM492" and MAIN says "ALE link: none" (`walk-tasks.classic.md`, task d).
- **NOT DETERMINABLE:** whether they disagree on a real core. On the stub they are separate fixtures. A T1 run that
  reads both during a link would answer it (`walk-tasks.classic.md`, task d).
- **Found by:** simple case finding 4; task walk, task d.
- **Standard basis:** MIL-STD-188-141B A.3.1, "Linked State" (PDF p.55); A.5.5.3.4 Acknowledgment: the calling
  station's controller "shall alert its operator" (PDF p.135).
- **Fix class:** direct, after the measurement. One source answers "linked", and both places show it.

### 3. MAIN and HELP say the station cannot place a call or key, and it can

- **Screen:** MAIN (the Call and Incoming panels) and HELP.
- **Source:** MAIN draws "[ Call ] stage 6" (`screens/Main.tsx:115`) and
  "[ Answer ] [ Decline ] link control: not yet (nothing here calls or keys)" (`screens/main/panels.ts:155`).
  HELP says "Nothing on any screen keys a transmitter. Link control (Answer, Decline, Call) is not here yet"
  (`screens/parity/Help.tsx:71`). BOOK's own help for `l` says "It keys the radio"
  (`screens/settings/Book.tsx:283`), so HELP's first sentence is stale too.
- **What the core backs:** call, confirm, cancel and release (core `src/appliance-core/src/api_ale.cpp:405-416`).
  BOOK places a call with `l` and ends it with `r` (`screens/settings/Book.tsx:283-284`). BOOK opens from
  SETTINGS with `b` (`screens/parity/Settings.tsx:282`). Answering is the standing `ale_answer` grant (core
  `src/appliance-core/src/api_steps.cpp:26-33`), which SETTINGS turns on and off with `a`
  (`screens/parity/Settings.tsx:305`). The core has no command for Answer or Decline as operator controls, so
  those two stay "not available".
- **ROADMAP:** ALE link control is stage 4 (`ROADMAP.md:633`), marked DONE (`ROADMAP.md:650`). Stage 6 is also
  DONE (`ROADMAP.md:714`). The UI text is stale.
- **Found by:** simple case finding 3; task walk, task d; editable (INERT_CONTROL rows); vocabulary (state word
  INCOMING). Two audit scripts repeat the stale claim (see Corrections).
- **Standard basis:** MIL-STD-188-141B A.5.5.3.4 (PDF p.135); A.5.5.3.5.1 Manual termination: "A means shall be
  provided for operators to manually reset a station" (PDF p.136).
- **Fix class:** direct (wording, and the two audit scripts).

### 4. "Did it arrive?" is answered in three terms, and one of them overstates

- **Screen:** MSG-OUTBOX, MSG-VIEW for a sent message, and the status strip's counts.
- **Source:** a sent message's row carries a link state, a delivery state (`screens/msg/rows.ts:133`,
  `OUT_STATE_WORDS`) and the "Station receipt (QSL)" column (`screens/msg/Outbox.tsx:88`). Only the last is the
  far station's receipt. The strip shows "in 4 acked 0 no frame ACK 0 receipted 1" on MAIN (`walk-tasks.classic.md`,
  task c, step 1).
- **Core:** "Delivered" shows for queued forwarding and for a next-hop receipt. That is ROADMAP's RC-06 and RC-07
  (`ROADMAP.md:691-692`), a core item.
- **Found by:** simple case finding 5; naming (receipt and acknowledgement, tier B); vocabulary (`unacked`); task
  walk, task c.
- **Standard basis:** ACP 131(F), QSL, "I am acknowledging receipt" (PDF p.35); ACP 167(I), Acknowledgement
  (PDF p.39); STANAG 5066 (file `STANAG_5066_v2.pdf`), Data Delivery Confirmation: none, node-to-node or
  client-to-client (PDF p.32).
- **Fix class:** core (RC-06, RC-07); layout (the row puts the station receipt first).

### 5. A loaded key cannot be confirmed as the key in use

- **Screen:** KEYS (Station setup).
- **Source:** after a load, "Keys held" lists the new key and "Keys now" still names the old one
  (`walk-tasks.classic.md`, task g, stopped). KEYS draws "Keys now" from the core's `rally_status`
  (`screens/keys/Keys.tsx:178`). The load result is a note (`screens/settings/acts.ts:351`), and the note clears
  on the next key (`App.tsx:277`). Nothing on KEYS says which tape was just loaded, or when a held key comes into
  use.
- **NOT DETERMINABLE:** whether a real core lists a just-loaded key in "Keys now". The stub answers a fixed
  `keys_now` (`core/stub-forms.ts:280`). A T1 load of a made-up tape current today would answer it.
- **Found by:** task walk, task g; simple case finding 9.
- **Standard basis:** none found.
- **Fix class:** measure first. Then layout (KEYS marks the keys of the tape just loaded, from `keys_list`, as
  simple case finding 9 proposes), or wording if the real core answers it.

### 6. Results and questions use the station's internal names

- **Screen:** every screen that sends or asks. Examples: the first send (task b) and the radio silence question
  (task e).
- **Source:** after a send, the help line reads "asked of gale-key; the message stays written until gale-key's
  BURST.key.json says keyed (sent) or refused (failed)" (`walk-tasks.classic.md`, task b, step 9). The UI writes
  "asked of gale-key" (`confirm/controller.ts:751`). The rest is the core's own note (core
  `src/appliance-core/src/api_key.cpp:281-282`). The EMCON question names "the station controller and gale-key"
  (`screens/settings/acts.ts:531`).
- **Scale:** the vocabulary audit ranks the internal terms an operator meets. "core" has 185 hits (80 on
  Operate screens), "controller" 31, "grant" 30, "written" 24 and "gale-key" 22 (`vocab.md`, ranked table). The
  naming audit finds "key" used in four senses: a keyboard key, keying the transmitter, a cryptographic key and
  the gale-key service (`naming.md` §D).
- **Found by:** vocabulary; naming (§A "The keying service", §D); task walk, tasks b and e.
- **Standard basis:** none found.
- **Fix class:** direct (the UI's own words); core (the note text).

### 7. The title-bar state words are defined in internal terms

- **Screen:** the title bar on every screen, and HELP (Shift+F1), which holds the legend.
- **Source:** `screens/parity/Help.tsx:16-21`. For example, SCANNING is "the scanner is up: its socket answers,
  its log says running, or the decoder has the radio" (`Help.tsx:18`).
- **Found by:** vocabulary (`vocab.md`, "Title-bar state words", with a drafted operator definition for each
  word).
- **Standard basis:** SCANNING: MIL-STD-188-141B A.3.1, Available State (PDF p.55). None found for INCOMING,
  HOLD, NO RADIO, NO DATA or IDLE.
- **Fix class:** direct (wording). Use the drafted definitions, with INCOMING corrected as in entry 3.

### 8. One feature has several names in navigation

- **Screen:** the title bar, the F-key bar, the rail and MAIN.
- **Source:**
  - The F-key bar says "Find", "Routing" and "Resends" (`screens.ts:138`, `:148`, `:150`). The menu says "Find
    a message (SEARCH)", "Pass traffic on (ROUTING)" and "Parts asked for again (RESENDS)" (`screens.ts:37`,
    `:42`, `:44`).
  - MAIN is "Start (MAIN)" in the menu (`screens.ts:26`) and "Start" on F10 (`screens.ts:149`), and its heading
    is the layer name, "Operate" or "Station setup" (`screens/Main.tsx:176`).
  - Settings goes by "Settings (SETTINGS)", "Station setup" (the layer) and "First start" (the rail head during
    first start, `frame/parts.tsx:103`).
  - The title bar draws the screen code before the label (`frame/parts.tsx:51-52`).
- **Found by:** naming §A (tier A) and §B; vocabulary (rule `screen-code`).
- **Standard basis:** none found.
- **Fix class:** direct (naming).

### 9. Two actions differ only in letter case, and the pair is unrelated

- **Screen:** MSG-VIEW, MAIN, RX-LOG.
- **Source:** MSG-VIEW `e` Export and `E` Correct, `t` Tag and `T` Send again (`screens/msg/keys.ts:39`,
  `:41-43`). MAIN `t` Practice traffic and `T` Trim (`screens/Main.tsx:140`). RX-LOG `s` Stream and `S` Stop
  (`screens/rxlog/RxLog.tsx:210`, `:215`). With Caps Lock on, one key does the other's job. Send again asks
  before it sends (`screens/msg/keys.ts:41`).
- **Found by:** key map K5.
- **Standard basis:** none found.
- **Fix class:** direct (keys), in the new profile (`PLAN.md`, Phase 4).

### 10. A list opens with nothing picked, and the keys that pick are not on the bar

- **Screen:** MSG-INBOX, MSG-OUTBOX, MSG-PENDING and the other message lists.
- **Source:** Up and Down are bound with `bar: false` (`screens/msg/common.ts:26-30`). Nothing is selected until
  the operator selects, by design B1 (`screens/msg/Inbox.tsx:79-82`). Enter with nothing picked answers "pick a
  message first: Up and Down move, a click selects" (`screens/msg/Inbox.tsx:90`). The walk needs `ArrowDown`
  before `Enter` (`walk-tasks.classic.md`, task a, step 3).
- **Found by:** simple case finding 1; task walk, task a.
- **Standard basis:** none found.
- **Fix class:** direct (one bar hint, "Up/Down Pick"). B1 stays.

### 11. Radio silence is reached only through Station setup, and the strip does not say how

- **Screen:** the status strip on every screen, and SETTINGS.
- **Source:** the strip shows "EMCON off" or "radio silence ON (EMCON)" (`frame/parts.tsx:317`). The control is
  one line on SETTINGS (`screens/parity/Settings.tsx:304`), under the Station setup layer. An Operate F-key
  that belongs to Station setup answers "is under Station setup: press F8 first" (`App.tsx:219`). The walk needs
  `F8` `x` `e` `y` (`walk-tasks.classic.md`, task e). Simple case counts about 60 rows on SETTINGS before the operator
  can act (simple case finding 7).
- **Why the layer is there:** the core spec keeps the Operate layer to "inbox, read, compose, send, outbox,
  status" and puts the rest behind F8 (phoenix_nest_mars `src/appliance-core/docs/gale-web-screens.md:123-125`,
  section 8, headed "Alex, Nov 25").
- **Found by:** simple case findings 2 and 7; task walk, task e; naming (radio silence and EMCON, tier B).
- **Standard basis:** ACP 167(I), Emission Control (EMCON) (PDF p.102) and Radio Silence (PDF p.170). They are
  two defined terms, and the UI pairs them.
- **Fix class:** direct (the strip's help names the route); layout (SETTINGS puts the radio silence line first).

### 12. Changing a setting takes ten Downs, and "when it takes effect" is said two ways

- **Screen:** SETTINGS.
- **Source:** the walk presses `ArrowDown` ten times to reach "Tries before a message fails", 16 keys in all
  (`walk-tasks.classic.md`, task h). The help line says "RESTART NEEDED: it takes effect at the next start"
  (`screens/settings/acts.ts:61`). The row says "(next start)" (`screens/settings/parts.tsx:22`).
- **Found by:** task walk, task h; simple case finding 9.
- **Standard basis:** none found.
- **Fix class:** direct (one wording); layout (reaching a row on SETTINGS).

### 13. COMTRAFSUM is misspelt, in the UI and on the air: AM 6 spells it COMTRAFICSUM

- **Screen:** MSG-REPORTS, the menu help, and the draft the core puts in MSG-COMPOSE.
- **Source:** UI: `screens.ts:39`; `screens/msg/Reports.tsx:24`, `:38`, `:142`, `:156`. Core: the report's
  first line and the draft's subject (core `src/appliance-core/src/api_inbox.cpp:1635`, `:1664`). The subject
  goes on the air, so the fix crosses into the core repository. The stub mirrors the core (`core/stub.ts:964`,
  `:968`).
- **Found by:** vocabulary (standard terms); this summary (the core lines).
- **Standard basis:** AM 6 Net Plan Annex I, Text Message Formats and Reports (SEP 2019), "COMMUNICATIONS
  TRAFFIC SUMMARY (COMTRAFICSUM)", contents PDF p.1 and PDF p.9; locator only (FOUO): AM 6 Net Plan Annex I, Message Forms (DEC 2017),
  PDF p.1, p.2, p.9, p.10. COMTRAFSTAT: no standard basis found in the munin set, and none fixes it, so it
  is not changed.
- **Fix class:** direct (UI); core (the report text and subject).

### 14. The UI's fallback DTG has no month

- **Screen:** every message list and MSG-VIEW, when a reply carries no `dtg`.
- **Source:** `dtgText()` builds DDHHMMZ from `created_at` (`screens/msg/rows.ts:201-206`). The core's own
  builder writes DDHHMMZ MON YY (core `src/appliance-core/src/api_inbox.cpp:303-311`). Inference: the fallback
  runs only for a reply without `dtg`, because the core sets `dtg` on the rows it lists
  (`api_inbox.cpp:378`, `:393`).
- **Found by:** vocabulary (standard term DTG); the coordinator's verification.
- **Standard basis:** ACP 167(I), Date-time Group: six digits, a zone suffix "and the standardised abbreviation
  for the month" (PDF p.89); ACP 127(G) para 113 (PDF p.14): "six digits followed by a zone suffix and the month expressed by the first three
  letters"; Annex B, format line 5, "Precedence; Date-Time Group"; locator only (FOUO): AM 6 Net Plan Annex J,
  J.1.3 (PDF p.6).
- **Fix class:** direct (value format).

### 15. COMPOSE shows 17 filled-in rows, and "Urgency" appears without its standard term

- **Screen:** MSG-COMPOSE.
- **Source:** the member fills 3 fields, and the screen shows 4 pickers and a "Filled in for you" table of 17
  rows. 9 of the 17 are parts of the message the standards set, and 8 are not (simple case finding 6). The field
  label is "Urgency (PRECEDENCE)" (`screens/Compose.tsx:771`). The summary line and the hover help say "Urgency"
  alone (`screens/Compose.tsx:484`, `:773`).
- **Why "Urgency" is there:** the core spec puts plain words first and MARS terms second, for example
  "Waiting to send (OUTBOX)" (`gale-web-screens.md:129`, section 8). "Urgency (PRECEDENCE)" follows that rule and
  keeps the standard term. The defect is only where the standard term is dropped.
- **Found by:** simple case finding 6; naming (precedence, tier B).
- **Standard basis:** ACP 127(G) para 150, Precedence (PDF p.27), and Annex B, format line 5, "Precedence; Date-Time Group"; ACP 167(I),
  Precedence (PDF p.160); locator only (FOUO): AM 6 Net Plan Annex J, J.1.3 (PDF p.6).
- **Fix class:** direct (keep the standard term beside "Urgency" everywhere); layout (fold the 8 rows the
  standards do not set).

### 16. The message head on MSG-VIEW does not show precedence

- **Screen:** MSG-VIEW.
- **Source:** the head shows 9 label and value pairs, among them Record (`screens/msg/View.tsx:360`), and no
  precedence. Precedence is on the PROPS tab and in INBOX's column (simple case finding 8).
- **Found by:** simple case finding 8.
- **Standard basis:** ACP 127(G) Annex B, format line 5, "Precedence; Date-Time Group"; locator only (FOUO): AM 6 Net Plan Annex J,
  J.1.3 (PDF p.6).
- **Fix class:** layout (MSG-VIEW head).

### 17. The practice mode is named TRAINING, which a standard defines as something else

- **Screen:** TRAINING ("Practice traffic (TRAINING)", `screens.ts:45`), the title bar and every message about
  the practice store.
- **What it is:** "a practice store of made-up traffic where nothing goes on the air" (`screens.ts:45`).
- **Found by:** naming §A (training, tier B) and §D; vocabulary (standard terms: exercise, ZEU).
- **Standard basis:** ACP 167(I), Training: modem equalization (PDF p.202); Exercise, Communications (PDF
  p.106); ACP 131(F), ZEU "Exercise (drill) message."; ACP 121(I) para 342a; AM 6 Net Plan Annex I (SEP 2019), the
  EXER set: "In MARS refer to exercises as MARS COMEX" (PDF p.3); locator only (FOUO): AM 6 Net Plan Annex J,
  J.1.1.4 Exercise Messages (PDF p.2), and J.2 (PDF p.9).
- **Fix class:** a decision for Alex (`PLAN.md`, Decisions for Alex).

### 18. Read-only rows on BBS-SETUP are marked by colour alone

- **Screen:** BBS-SETUP (Station setup).
- **Source:** four rows of kind `fixed` (`screens/bbs/fields.ts:37`, `:47`, `:50`, `:51`) are drawn dim. Enter
  on one says "shown, not set here" in the help line only (`screens/bbs/BbsSetup.tsx:74`).
  `frame/frame.module.css` has no rule for a read-only or disabled control, so one is drawn exactly like an
  editable one (`editable.md`, "Core facts").
- **Found by:** editable (High, 4 rows).
- **Standard basis:** none found.
- **Fix class:** direct (the row text says where each value is set, for example "set by the station call" for
  Machine call).

### 19. Locked settings rows never reach the UI

- **Screen:** SETTINGS, BOOK, STATION, and the engineering readouts switch.
- **Source:** the core's `settings_list` leaves out locked rows unless the request carries `all` (core
  `src/appliance-core/src/settings.cpp:331`, `:336`). The stub does the same (`core/stub-optable.ts:216-217`).
  All four UI call sites omit `all` (`screens/settings/acts.ts:27`, `screens/settings/parts.tsx:16`,
  `confirm/other-names.ts:78`, `screens/radio/engineering.ts:33`). So the UI's locked marking
  (`screens/settings/rows.ts:139`, `screens/settings/parts.tsx:23-25`, `:34`) never runs against the real core.
- **What the marking is there for:** a row whose class the UI cannot read is shown locked, so an unknown class
  errs safe (`screens/settings/rows.ts:118`, `:139`).
- **Effect on a new operator:** none visible. The host plumbing rows are left off SETTINGS rather than shown
  locked.
- **Found by:** editable ("Core facts"); the coordinator's verification.
- **Standard basis:** none needed.
- **Fix class:** no change proposed (`PLAN.md`, Task 1.15).

### 20. HEARD gives last heard as an age, so "heard today" has to be worked out

- **Screen:** HEARD and MAIN's Contacts panel.
- **Source:** last heard is "N h ago" up to 36 h, then days (`screens/radio/common.ts:18`). HEARD's "Last day"
  column counts the last 24 h, not the UTC day (simple case finding 10). The walk records that no column says
  "today" (`walk-tasks.classic.md`, task f).
- **Found by:** simple case finding 10; task walk, task f.
- **Standard basis:** none found for the display. ACP 167(I), DTG, gives the zone suffix (PDF p.89).
- **Fix class:** direct (value format: HH:MMZ for today, DD HH:MMZ before).

### 21. Yes/no and on/off are spelt several ways, sometimes on one line

- **Screen:** SETTINGS, BBS-SETUP, BBS-ROUTES, SCHEDULE, TUNER, STATION.
- **Source:** SETTINGS draws "ON" against "off" (`screens/parity/Settings.tsx:304-305`). One BBS-SETUP line mixes
  ON/OFF with Y/N (`screens/bbs/fields.ts:63`). SCHEDULE mixes "yes / no" with "by itself / by hand"
  (`screens/settings/Schedule.tsx:100`). The naming audit lists 24 value spellings (`naming.md` §C).
- **Found by:** naming §C.
- **Standard basis:** none for a display value. Form fields keep Y/N; for message form fields, no public source found; locator only (FOUO): AM 6 Net Plan Annex I,
  Message Forms (DEC 2017), PDF p.21.
- **Fix class:** direct.

### 22. Body text gives one feature several names

- **Screen:** the screens named below.
- **Source:** "Answer by itself", "Machine mode" and "BBS" (BBS-SETUP, `screens.ts:40`); "Calls we deliver for"
  and "Guard list"; "Received (INBOX)" and "Received messages"; "Stations heard" and "Contacts" (MAIN);
  "Recordings" and "CAPTURES"; "Station book" and "address book"; "call" for a call sign, an ALE call and the
  act of calling; "link" for the ALE link and the connection to the core (`naming.md` §A, tiers B and C, and §D).
- **Found by:** naming.
- **Standard basis:** ACP 167(I), Call Sign, two words (PDF p.59). None found for the others.
- **Fix class:** direct (naming).

### 23. Other key-map findings

- **Screen:** MAIN and the screens named in `keymap.md`.
- **Source:**
  - K6: 14 of MAIN's 28 letters pass no mnemonic test, for example `m` for Received and `x` for Settings
    (`keymap.md` §3).
  - K3: in Operate, five F-keys answer "press F8 first" (`App.tsx:219`). That is the layer split of spec section 8.
  - K10: keys that work but are not on the action bar (`screens/msg/Inbox.tsx:109-111`, `screens/bbs/BbsSetup.tsx:113`).
  - K11: one action has different keys on different screens. Release is `l` on MSG-OUTBOX and `r` on RADIO.
  - K9: Esc means Back, Close, Stay or "Close, not saved", depending on the screen.
  - K4: `q` and `?` are global (`keys.ts:110-111`), and `y` is both "yes" in a question and a screen letter.
    `QUESTION_SETTLE_MS` exists for that clash (`keys.ts:82`).
- **Found by:** key map.
- **Standard basis:** none found.
- **Fix class:** direct (keys), in the new profile. K3 stays as spec section 8 sets it.

## Corrections to the audits

These audit statements do not hold. The entries above carry the corrected facts. `PLAN.md` Task 1.1 fixes the
scripts that print them.

- **Vocabulary, INCOMING:** `vocab.md:76` says link control "is not built", and `vocab.md:78` says "Answer /
  Decline / Call: not available (roadmap)". This comes from `tools/ui_audit/vocab.py:720-722`. Call and release
  are built and backed (entry 3). Only Answer and Decline as operator controls are not available.
- **Editable, INERT_CONTROL:** `editable.md:99` and `:124` say link control "is a roadmap item that is not built;
  no core call is behind it". This comes from `tools/ui_audit/editable.py:708`. That is wrong for [ Call ]: the
  core backs the call (entry 3). For [ Answer ] and [ Decline ], the outcome holds (no core command) and the
  reason given does not.
- **Simple case, finding 1:** it says a new operator "has no visible way to pick a row by keyboard". After the
  first Enter, the help line names Up and Down (`screens/msg/Inbox.tsx:90`). The finding stands in that weaker
  form (entry 10).
- **Simple case, finding 2:** it suggests letting the strip's EMCON item open SETTINGS from Operate. SETTINGS is
  a Station setup screen, and opening it from Operate would cross the layer split that spec section 8 sets. Here
  it becomes a wording fix and a SETTINGS mockup (entry 11).
- **Naming, precedence:** "Urgency (PRECEDENCE)" follows spec section 8's rule, plain words first and MARS terms
  second, and keeps the standard term. The finding is narrowed to the places that drop "PRECEDENCE" (entry 15).

## Dropped

- **HEARD's source comment calls it "An Operate screen"** (`screens/radio/Heard.tsx:2`), while `screens.ts:52`
  puts it on Station setup. Simple case finding 10 raises it. It is a code comment, and no operator sees it, so it
  is not ranked.
- **The Ctrl+K command line** is promised by the core spec (`gale-web-screens.md:58`) and is not in the source
  (`keymap.md` §1). It is a feature the spec lists, not a defect in what is drawn. It is not ranked, and no change
  is planned here.

## Outside this repository

These causes are in phoenix_nest_mars. This summary reports them, and the core's owner decides them.

- The send note names `BURST.key.json` (core `api_key.cpp:281-282`); entry 6.
- The report text and draft subject spell COMTRAFSUM, and the subject goes on the air (core `api_inbox.cpp:1635`,
  `:1664`); entry 13.
- "Delivered" for queued forwarding and a next-hop receipt, RC-06 and RC-07, which ROADMAP already carries
  (`ROADMAP.md:691-692`); entry 4.
- The guide pages are the core's (`vocab.md`, "Strings that come from the core"). A screen that changes needs
  its guide page changed with it (`ROADMAP.md:781-782`).
