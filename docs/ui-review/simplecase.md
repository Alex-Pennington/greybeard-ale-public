# UI review, audit 4: the simple case

Sheet profiles read: classic, new; they differ, so each profile's findings follow in turn.

Written by `tools/ui_audit/simplecase.py` from the gale-web source. Do not edit by hand: change the script's data and run it again. Source digest `ec49886bf5dfc469`.

For each routine task: the route a new operator takes, and on each screen of it what is visible before the operator can act, beside what the routine case needs. Every element in the JSON carries its file:line, why it is needed or not, and its standard basis.

## How the counts are made

- **keys**: buttons that take a key: key-rail entries, action-bar keys, F-key bar keys, question buttons.
- **fields**: labelled values and boxes: inputs, pickers, label-value pairs, table columns, status-strip counters, title-bar items.
- **rows**: lines of the screen body: list or table data rows, and each line of fixed text.
- **words**: whitespace-separated words of the visible text, keys and labels included; data values (calls, DTGs, message text) are not counted.
- **needed**: what the routine case reads or presses to finish the task; each element says why, and its standard basis.
- **routine fixture**: the stub core's seed data (apps/gale-web/src/core/stub*.ts): 3 messages in, the one message sent out, scanner up, no call, EMCON off; status-strip values representative, not measured.
- **not counted**: status-strip items drawn only when fitted (st-gale-key, st-services, st-net, st-scanner, st-<radio strip part>, st-tuner); the TUNER rail entry; COMPOSE's payload-mode and voice pickers (shown only when the service's table offers them).

## Per task

| Task | Keys pressed (beyond typing) | Screens | Keys offered (needed) | Fields (needed) | Rows (needed) | Words (needed) | Available |
|---|---|---|---|---|---|---|---|
| a. read a received message | 3 | 3 | 87 (3) | 69 (7) | 42 (10) | 525 (35) | yes |
| b. send a routine message to one station | 5 | 3 | 52 (3) | 58 (3) | 41 (5) | 512 (91) | yes |
| c. confirm a sent message arrived | 1 | 2 | 53 (1) | 44 (4) | 35 (2) | 364 (27) | yes |
| d. see whether the station is linked | 0 | 1 | 27 (0) | 19 (1) | 30 (2) | 207 (9) | yes; part not available |
| e. turn radio silence (EMCON) on | 4 | 4 | 157 (4) | 58 (1) | 118 (4) | 1008 (63) | yes |
| f. find a station heard today | 0 | 1 | 27 (0) | 19 (0) | 30 (11) | 207 (3) | yes |
| g. load or replace a key, and confirm on screen that it is the one in use | 6 | 5 | 212 (5) | 84 (4) | 75 + 2 list(s) of unknown length (6) | 1224 (83) | yes |
| h. change a setting, and confirm on screen that it was saved and when it takes effect | 6 | 5 | 159 (4) | 60 (4) | 121 (9) | 993 (55) | yes |

Counts add every step of the route, the frame included (title bar, key rail, action bar, help line, status strip, F-key bar), because the frame is on screen before the operator acts.

### a. read a received message

Keys: `m Down Enter`. Nothing is picked when INBOX opens (Inbox.tsx B1): Enter alone says 'pick a message first'. Down is not on the action bar (common.ts moveActions bar:false). F3 opens INBOX from any screen.

What the core backs:

- `list {dir:'in'}` (apps/gale-web/src/screens/msg/Inbox.tsx:54)
- `get {id, read:true} (opening marks it read)` (apps/gale-web/src/screens/msg/View.tsx:45)

| Step | Layer | Press | Keys | Fields | Rows | Words |
|---|---|---|---|---|---|---|
| MAIN | operate | m | 27 (1) | 19 (0) | 30 (6) | 207 (23) |
| MSG-INBOX | operate | Down, Enter | 27 (1) | 26 (4) | 7 (3) | 152 (7) |
| MSG-VIEW | operate | (read) | 33 (1) | 24 (3) | 5 (1) | 166 (5) |

Needed on this route, with standard basis:

- MAIN / body / operate hint: tells the new operator the key for reading, sending and the outbox. `apps/gale-web/src/screens/Main.tsx:274`. Standard: none found
- MAIN / body / received panel: title, one row per message (stub: 3 in, apps/gale-web/src/core/stub.ts:642; at most 8), core log line. `apps/gale-web/src/screens/Main.tsx:216`. Standard: none found
- MAIN / action bar / action:m: the key the route takes. `apps/gale-web/src/screens.ts:48`. Standard: none found
- MSG-INBOX / body / column DTG: identifies the message with its originator. `apps/gale-web/src/screens/msg/Inbox.tsx:28`. Standard: ACP 127(G) para 113, Date-Time Group, p. 1-4
- MSG-INBOX / body / column Urgency (PREC): precedence orders handling. `apps/gale-web/src/screens/msg/Inbox.tsx:29`. Standard: ACP 127(G) paras 150-151, Section VII Precedence, p. 1-17: precedence designations indicate the relative order in which messages are handled (FLASH, IMMEDIATE, PRIORITY, ROUTINE)
- MSG-INBOX / body / column From: the originator. `apps/gale-web/src/screens/msg/Inbox.tsx:30`. Standard: ACP 127(G) Annex B, schematic diagram of message format, pp. B-1 to B-4: format line 3 (DE, station serial number, filing time), 5 (precedence, date-time group), 6 (FM, originator), 7 (TO, action addressees), 12 (text, classification first)
- MSG-INBOX / body / column State: New, Read, Got it: which ones still need reading. `apps/gale-web/src/screens/msg/Inbox.tsx:33`. Standard: none found
- MSG-INBOX / body / message rows: one row per message received; the operator picks one. `apps/gale-web/src/core/stub.ts:642`. Standard: none found
- MSG-INBOX / action bar / action:Enter: opens the picked message. `apps/gale-web/sheets/classic/msg.json:110`. Standard: none found
- MSG-VIEW / body / head DTG: the date-time group. `apps/gale-web/src/screens/msg/View.tsx:374`. Standard: ACP 127(G) para 113, Date-Time Group, p. 1-4
- MSG-VIEW / body / head From: the originator. `apps/gale-web/src/screens/msg/View.tsx:378`. Standard: ACP 127(G) Annex B, schematic diagram of message format, pp. B-1 to B-4: format line 3 (DE, station serial number, filing time), 5 (precedence, date-time group), 6 (FM, originator), 7 (TO, action addressees), 12 (text, classification first)
- MSG-VIEW / body / head To: the action addressee. `apps/gale-web/src/screens/msg/View.tsx:379`. Standard: ACP 127(G) Annex B, schematic diagram of message format, pp. B-1 to B-4: format line 3 (DE, station serial number, filing time), 5 (precedence, date-time group), 6 (FM, originator), 7 (TO, action addressees), 12 (text, classification first)
- MSG-VIEW / body / tabs: four tabs; the routine case reads the first, open by default. `apps/gale-web/src/screens/msg/View.tsx:449`. Standard: none found
- MSG-VIEW / body / message text: the message as received (data rows: its lines); classification is its first element. `apps/gale-web/src/screens/msg/View.tsx:459`. Standard: ACP 127(G) Annex B, schematic diagram of message format, pp. B-1 to B-4: format line 3 (DE, station serial number, filing time), 5 (precedence, date-time group), 6 (FM, originator), 7 (TO, action addressees), 12 (text, classification first)

### b. send a routine message to one station

Keys: `c (type To) Tab (type Subject) Tab (type Text) Ctrl+Enter y`. Five keys beyond typing: c, Tab, Tab, Ctrl+Enter, y. COMPOSE opens with the cursor in To (Compose.tsx refs[firstField] focus). Core spec section 8's bar: under 10.

What the core backs:

- `compose_form / compose_check / compose_send` (apps/gale-web/src/screens/Compose.tsx:515)
- `the send question's y, then the controller keys` (apps/gale-web/src/confirm/gate.ts:65)

| Step | Layer | Press | Keys | Fields | Rows | Words |
|---|---|---|---|---|---|---|
| MAIN | operate | c | 27 (1) | 19 (0) | 30 (1) | 207 (20) |
| MSG-COMPOSE | operate | type To, Tab, Subject, Tab, Text, Ctrl+Enter | 23 (1) | 39 (3) | 5 (0) | 223 (7) |
| send question | operate | y | 2 (1) | 0 (0) | 6 (4) | 82 (64) |

Needed on this route, with standard basis:

- MAIN / body / operate hint: tells the new operator the key for reading, sending and the outbox. `apps/gale-web/src/screens/Main.tsx:274`. Standard: none found
- MAIN / action bar / action:c: the key the route takes. `apps/gale-web/src/screens.ts:50`. Standard: none found
- MSG-COMPOSE / body / input To (call sign): asked of the member (spec section 8). `apps/gale-web/src/screens/Compose.tsx:717`. Standard: ACP 127(G) Annex B, schematic diagram of message format: format line 5 'Precedence; Date-Time Group', line 6 'Prosign FM; originator's designation', line 7 'Prosign TO'; para 142b: 'All format lines do not necessarily appear in every message.'; locator only (FOUO): AM 6 Net Plan Annex J, Message Procedures (MAR 2016), Table J-1, Contrast of ACP-125, ACP-126 and ACP-127 Schematic Diagrams, p. J-5; J.1.3 The ACP Schematic, p. J-3; core spec gale-web-screens.md section 8 (phoenix_nest_mars saga/feat/appliance-core): a member sends by filling only To, Subject and Text; the rest is filled in and shown, not asked
- MSG-COMPOSE / body / input Subject: asked of the member (spec section 8). `apps/gale-web/src/screens/Compose.tsx:745`. Standard: AM 6 Net Plan Annex I, Text Message Formats and Reports (SEP 2019, Distribution A), Table 1 GENADMIN Schematic, p. I-3: Security Warning (Mandatory), MSGID (Mandatory; names the originator's PLA or RI), SUBJ (Mandatory for GENADMIN), GENTEXT (Mandatory); EXER or OPER, REF, POC and AKNLDG optional; core spec gale-web-screens.md section 8 (phoenix_nest_mars saga/feat/appliance-core): a member sends by filling only To, Subject and Text; the rest is filled in and shown, not asked
- MSG-COMPOSE / body / input Text: asked of the member (spec section 8). `apps/gale-web/src/screens/Compose.tsx:753`. Standard: AM 6 Net Plan Annex I, Text Message Formats and Reports (SEP 2019, Distribution A), Table 1 GENADMIN Schematic, p. I-3: Security Warning (Mandatory), MSGID (Mandatory; names the originator's PLA or RI), SUBJ (Mandatory for GENADMIN), GENTEXT (Mandatory); EXER or OPER, REF, POC and AKNLDG optional; core spec gale-web-screens.md section 8 (phoenix_nest_mars saga/feat/appliance-core): a member sends by filling only To, Subject and Text; the rest is filled in and shown, not asked
- MSG-COMPOSE / action bar / action:Ctrl+Enter: sends; one question with y. `apps/gale-web/sheets/classic/compose.json:45`. Standard: none found
- send question / body / question title: names subject and addressee. `apps/gale-web/src/screens/msg/text.ts:14`. Standard: ACP 127(G) Annex B, schematic diagram of message format, pp. B-1 to B-4: format line 3 (DE, station serial number, filing time), 5 (precedence, date-time group), 6 (FM, originator), 7 (TO, action addressees), 12 (text, classification first)
- send question / body / keying line: says the y keys the radio (core spec section 4). `apps/gale-web/src/confirm/gate.ts:69`. Standard: none found
- send question / body / to and urgency line: addressee and precedence checked before the y. `apps/gale-web/src/screens/Compose.tsx:529`. Standard: ACP 127(G) Annex B, schematic diagram of message format, pp. B-1 to B-4: format line 3 (DE, station serial number, filing time), 5 (precedence, date-time group), 6 (FM, originator), 7 (TO, action addressees), 12 (text, classification first)
- send question / body / question: the question. `apps/gale-web/src/screens/msg/text.ts:7`. Standard: none found
- send question / body / yes button: the answer the task gives. `apps/gale-web/src/confirm/ConfirmPanel.tsx:106`. Standard: none found

### c. confirm a sent message arrived

Keys: `o`. o or F5 from MAIN; the status strip's counters open OUTBOX by a click. The receipt shows in the row with nothing picked.

What the core backs:

- `list {dir:'out'}: receipted, receipt {by, at, receipt_id}, core_state, delivery_state` (apps/gale-web/src/core/core-api.json:7)
- `status.receipted (the strip's 'receipted N')` (apps/gale-web/src/frame/parts.tsx:222)

| Step | Layer | Press | Keys | Fields | Rows | Words |
|---|---|---|---|---|---|---|
| MAIN | operate | o | 27 (1) | 19 (0) | 30 (1) | 207 (21) |
| MSG-OUTBOX | operate | (read the row) | 26 (0) | 25 (4) | 5 (1) | 157 (6) |

Needed on this route, with standard basis:

- MAIN / body / operate hint: tells the new operator the key for reading, sending and the outbox. `apps/gale-web/src/screens/Main.tsx:274`. Standard: none found
- MAIN / action bar / action:o: the key the route takes. `apps/gale-web/src/screens.ts:55`. Standard: none found
- MSG-OUTBOX / body / column DTG: identifies the message with its originator. `apps/gale-web/src/screens/msg/Outbox.tsx:82`. Standard: ACP 126(C) para 201.bb(4), p. 2-19: 'A call followed by R and identification data means, I have received the message(s) indicated' (identification: originator and DTG, or NR)
- MSG-OUTBOX / body / column To: who it was sent to. `apps/gale-web/src/screens/msg/Outbox.tsx:84`. Standard: ACP 126(C) para 201.bb(4), p. 2-19: 'A call followed by R and identification data means, I have received the message(s) indicated' (identification: originator and DTG, or NR)
- MSG-OUTBOX / body / column State: the link's state: sent, frame ACK, delivered by 5066 ARQ. `apps/gale-web/src/screens/msg/Outbox.tsx:87`. Standard: ACP 126(C) para 401.b, p. 4-1: a station receiving a message is responsible for it until a receipt is obtained or delivery is accomplished
- MSG-OUTBOX / body / column Station receipt (QSL): the far station's receipt, who and when. `apps/gale-web/src/screens/msg/Outbox.tsx:99`. Standard: ACP 126(C) para 201.bb(4), p. 2-19: 'A call followed by R and identification data means, I have received the message(s) indicated' (identification: originator and DTG, or NR)
- MSG-OUTBOX / body / message rows: the routine case: the one message sent (the stub's outbox starts empty). `apps/gale-web/src/screens/msg/Outbox.tsx:156`. Standard: none found

### d. see whether the station is linked

Keys: `(none)`. No key: MAIN's ALE link line and the status strip both say it. They read two sources: the strip status.link.stations (ale-scan's socket, core api.md 'link'), MAIN ale_calls (the station controller).

What the core backs:

- `ale_calls.linked (MAIN's link line)` (apps/gale-web/src/screens/main/link.ts:63)
- `status.link.stations[].state 'linked' (status strip)` (apps/gale-web/src/frame/parts.tsx:341)
- **Not available:** Answer and Decline on an incoming call. MAIN says 'Answer and Decline: not available' (panels.ts). The core's command list has ale_call_prepare/confirm/cancel/release and no answer or decline command; answering is the standing 'ale' grant (SETTINGS a). ROADMAP.md names no Answer/Decline item as not built: NOT DETERMINABLE from the roadmap which stage owns them. (apps/gale-web/src/screens/main/panels.ts:166, apps/gale-web/src/core/core-api.json:36, ROADMAP.md:811)

| Step | Layer | Press | Keys | Fields | Rows | Words |
|---|---|---|---|---|---|---|
| MAIN | operate | (read) | 27 (0) | 19 (1) | 30 (2) | 207 (9) |

Needed on this route, with standard basis:

- MAIN / status strip / strip:st-link: stations linked now: the new profile reads ale_calls (the station controller's view), classic reads status.link (ale-scan's socket); the task reads it. `apps/gale-web/src/frame/parts.tsx:362`. Standard: MIL-STD-188-141B A.5.5.3.4, p. 130: the calling station's ALE controller 'shall alert its operator that a correct response has been received' and enter the linked state
- MAIN / body / call panel: no call: says no link or call is in progress. `apps/gale-web/src/screens/Main.tsx:122`. Standard: MIL-STD-188-141B A.5.5.3.4, p. 130: the calling station's ALE controller 'shall alert its operator that a correct response has been received' and enter the linked state
- MAIN / body / call panel: ALE link line: the ALE link line from ale_calls: link up, calling, ended or failed. `apps/gale-web/src/screens/main/link.ts:32`. Standard: MIL-STD-188-141B A.5.5.3.4, p. 130: the calling station's ALE controller 'shall alert its operator that a correct response has been received' and enter the linked state

### e. turn radio silence (EMCON) on

Keys: `F8 x e y`. x on the Operate layer is refused: 'Settings (SETTINGS) is under Station setup: press F8 first' (App.tsx). The strip's EMCON counter shows the state on every screen but opens nothing (parts.tsx: no screen prop).

What the core backs:

- `emcon {on}` (apps/gale-web/src/core/api.ts:269)
- `status.emcon (strip and SETTINGS line)` (apps/gale-web/src/frame/parts.tsx:363)

| Step | Layer | Press | Keys | Fields | Rows | Words |
|---|---|---|---|---|---|---|
| MAIN | operate | F8 | 27 (1) | 19 (0) | 30 (1) | 207 (6) |
| MAIN | station | x | 73 (1) | 19 (0) | 30 (0) | 372 (2) |
| SETTINGS | station | e | 55 (1) | 20 (1) | 53 (0) | 359 (23) |
| EMCON question | station | y | 2 (1) | 0 (0) | 5 (3) | 70 (32) |

Needed on this route, with standard basis:

- MAIN / key rail / rail-head:F8: station setup: says how to reach Station setup. `apps/gale-web/src/frame/parts.tsx:141`. Standard: none found
- MAIN / F-key bar / fkey:F8: the key the route takes. `apps/gale-web/src/screens.ts:159`. Standard: none found
- MAIN / action bar / action:x: the key the route takes. `apps/gale-web/src/screens.ts:86`. Standard: none found
- SETTINGS / body / EMCON line: radio silence state and its key. `apps/gale-web/src/screens/parity/Settings.tsx:323`. Standard: ACP 167(I), Emission Control (EMCON), p. 2-65
- SETTINGS / action bar / action:e: turns radio silence on, one question. `apps/gale-web/src/screens/parity/Settings.tsx:298`. Standard: none found
- EMCON question / question / question title: names the act. `apps/gale-web/src/screens/settings/acts.ts:538`. Standard: ACP 167(I), Emission Control (EMCON), p. 2-65
- EMCON question / question / question lines: what EMCON does; the first line is what the routine case needs. `apps/gale-web/src/screens/settings/acts.ts:533`. Standard: ACP 121(I) paras 379-380, p. 2-1: an acknowledgement says the message was received and understood; electronic silence is not broken to send it
- EMCON question / question / question: the question. `apps/gale-web/src/screens/settings/acts.ts:543`. Standard: none found
- EMCON question / question / yes button: the answer. `apps/gale-web/src/confirm/ConfirmPanel.tsx:106`. Standard: none found

### f. find a station heard today

Keys: `(none)`. MAIN's Contacts shows the 10 heard last, each 'N s/min/h/days ago' (radio/common.ts agoText: hours up to 36 h). No screen gives the UTC date of last heard, so 'today' is worked out against the title-bar clock. Beyond 10 stations: F8, w (HEARD).

What the core backs:

- `heard_stations: address, last_heard (Unix s), heard_24h` (apps/gale-web/src/screens/radio/Heard.tsx:28)

| Step | Layer | Press | Keys | Fields | Rows | Words |
|---|---|---|---|---|---|---|
| MAIN | operate | (read Contacts) | 27 (0) | 19 (0) | 30 (11) | 207 (3) |
| HEARD (alternative) | station | F8, w | 48 (0) | 25 (2) | 6 + 1? (1) | 263 (3) |

Needed on this route, with standard basis:

- MAIN / body / contacts panel: title and up to 10 stations heard, newest first, each with how long ago (panels.ts contactRows max 10). `apps/gale-web/src/screens/Main.tsx:252`. Standard: none found

### g. load or replace a key, and confirm on screen that it is the one in use

Keys: `F8 j L (paste) Ctrl+Enter LOAD Enter y`. The result line 'loaded: tape T for NET: n key(s) added' is on the help line and goes at the next key. KEYS reads again after (Keys.tsx after()): 'Keys now' and 'Keys held' then show it. Which key a send uses is the template's key field (COMPOSE's Key row), not KEYS: whether 'Keys now' is the key a given send uses is NOT DETERMINABLE from KEYS alone.

What the core backs:

- `key_import {text}: tape, net, added, already, expired` (apps/gale-web/src/core/core-api.json:109)
- `rally_status.keys_now (current now)` (apps/gale-web/src/core/core-api.json:148)
- `keys_list (held, usable)` (apps/gale-web/src/core/core-api.json:118)

| Step | Layer | Press | Keys | Fields | Rows | Words |
|---|---|---|---|---|---|---|
| MAIN | operate | F8 | 27 (1) | 19 (0) | 30 (1) | 207 (6) |
| MAIN | station | j | 73 (1) | 19 (0) | 30 (0) | 372 (4) |
| KEYS | station | L | 54 (1) | 22 (0) | 5 + 1? (0) | 292 (3) |
| KEYS load box and question | station | paste, Ctrl+Enter, LOAD, Enter, y | 4 (2) | 2 (2) | 5 (5) | 61 (56) |
| KEYS after | station | (read Keys now) | 54 (0) | 22 (2) | 5 + 1? (0) | 292 (14) |

Needed on this route, with standard basis:

- MAIN / key rail / rail-head:F8: station setup: says how to reach Station setup. `apps/gale-web/src/frame/parts.tsx:141`. Standard: none found
- MAIN / F-key bar / fkey:F8: the key the route takes. `apps/gale-web/src/screens.ts:159`. Standard: none found
- MAIN / action bar / action:j: the key the route takes. `apps/gale-web/src/screens.ts:98`. Standard: none found
- KEYS / action bar / action:L: opens the paste box. `apps/gale-web/src/screens/keys/Keys.tsx:148`. Standard: none found
- KEYS load box and question / body / paste box title: says what to do. `apps/gale-web/src/screens/keys/Keys.tsx:185`. Standard: none found
- KEYS load box and question / body / paste box: the tape's text, masked. `apps/gale-web/src/screens/keys/Keys.tsx:191`. Standard: none found
- KEYS load box and question / action bar / action:Ctrl+Enter: asks. `apps/gale-web/src/screens/keys/Keys.tsx:139`. Standard: none found
- KEYS load box and question / question / question title: the question's title. `apps/gale-web/src/screens/settings/acts.ts:342`. Standard: none found
- KEYS load box and question / question / question lines: what is loaded, and that its keys go into use. `apps/gale-web/src/screens/settings/acts.ts:344`. Standard: none found
- KEYS load box and question / question / typed line: the typed word. `apps/gale-web/src/confirm/ConfirmPanel.tsx:98`. Standard: none found
- KEYS load box and question / question / question: the question. `apps/gale-web/src/screens/settings/acts.ts:345`. Standard: none found
- KEYS load box and question / question / yes button: the answer. `apps/gale-web/src/confirm/ConfirmPanel.tsx:106`. Standard: none found
- KEYS after / body / keys now line: the keys current now (rally_status keys_now): what confirms the loaded key is in use. `apps/gale-web/src/screens/keys/Keys.tsx:177`. Standard: none found
- KEYS after / body / keys held and cipher slot: keys held (keys_list) shows the tape loaded; the cipher slot is not needed to load a tape. `apps/gale-web/src/screens/keys/Keys.tsx:179`. Standard: none found

### h. change a setting, and confirm on screen that it was saved and when it takes effect

Keys: `F8 x Down x n Enter (type) Enter y`. Nothing is picked when SETTINGS opens; Down picks the first row, Up and Down are not on the action bar. 'When it takes effect' shows in the question ('The core applies it at once' / 'from the next start'), in the result on the help line (goes at the next key), and for the picked row in the detail line ('applies at once' / 'at the next start'; '(next start)' in Value while pending).

What the core backs:

- `settings_list rows: value, source, applies, pending_restart` (apps/gale-web/src/screens/settings/rows.ts:143)
- `settings_set reply: changed, applies, restart_needed` (apps/gale-web/src/screens/settings/acts.ts:62)

| Step | Layer | Press | Keys | Fields | Rows | Words |
|---|---|---|---|---|---|---|
| MAIN | operate | F8 | 27 (1) | 19 (0) | 30 (1) | 207 (6) |
| MAIN | station | x | 73 (1) | 19 (0) | 30 (0) | 372 (2) |
| SETTINGS | station | Down x n, Enter | 55 (1) | 20 (2) | 53 (1) | 359 (5) |
| SETTINGS editor and question | station | type, Enter, y | 4 (1) | 1 (1) | 6 (5) | 42 (29) |
| SETTINGS after | station | (read) | 0 (0) | 1 (1) | 2 (2) | 13 (13) |

Needed on this route, with standard basis:

- MAIN / key rail / rail-head:F8: station setup: says how to reach Station setup. `apps/gale-web/src/frame/parts.tsx:141`. Standard: none found
- MAIN / F-key bar / fkey:F8: the key the route takes. `apps/gale-web/src/screens.ts:159`. Standard: none found
- MAIN / action bar / action:x: the key the route takes. `apps/gale-web/src/screens.ts:86`. Standard: none found
- SETTINGS / body / settings columns: Setting and Value are read to change a setting; May be and Class, gate say what it takes. `apps/gale-web/src/screens/settings/parts.tsx:22`. Standard: none found
- SETTINGS / body / settings rows: one row per operator setting (stub: 16); the task needs the one it changes. `apps/gale-web/src/core/stub-optable.ts:266`. Standard: none found
- SETTINGS / action bar / action:Enter: opens the picked setting's box. `apps/gale-web/src/screens/parity/Settings.tsx:291`. Standard: none found
- SETTINGS editor and question / body / editor title: the setting and its value now. `apps/gale-web/src/screens/settings/parts.tsx:71`. Standard: none found
- SETTINGS editor and question / body / new value box: the value typed. `apps/gale-web/src/screens/settings/parts.tsx:72`. Standard: none found
- SETTINGS editor and question / question / question title: names the setting. `apps/gale-web/src/screens/settings/acts.ts:78`. Standard: none found
- SETTINGS editor and question / question / question lines: the change and when it takes effect (applies); the gate line is not needed. `apps/gale-web/src/screens/settings/acts.ts:41`. Standard: none found
- SETTINGS editor and question / question / question: the question. `apps/gale-web/src/screens/settings/acts.ts:95`. Standard: none found
- SETTINGS editor and question / question / yes button: the answer. `apps/gale-web/src/confirm/ConfirmPanel.tsx:106`. Standard: none found
- SETTINGS after / help line / result note: settings_set's reply on the help line: saved, and in force now or at the next start. It goes at the next key (App.tsx clearNote). `apps/gale-web/src/screens/settings/acts.ts:62`. Standard: none found
- SETTINGS after / body / value column: the row's value as settings_list reads it again; '(next start)' while pending_restart. `apps/gale-web/src/screens/settings/parts.tsx:23`. Standard: none found
- SETTINGS after / body / detail line: for the picked row: where the value came from (operator = saved) and when it applies. `apps/gale-web/src/screens/settings/parts.tsx:53`. Standard: none found

## Findings, ranked by how badly they block a new operator

| # | Task | Screen | Finding | What it is there for | Suggestion | Source | Standard basis |
|---|---|---|---|---|---|---|---|
| 1 | a, c, h | MSG-INBOX, MSG-OUTBOX, SETTINGS (every list) | A list opens with nothing picked, and the keys that pick (Up, Down) are not on the action bar. Enter, the bar's first key, answers 'pick a message first'. A new operator reading the bar has no visible way to pick a row by keyboard. | B1: an arrival never moves the selection, so a key never acts on a message the operator did not pick (Inbox.tsx comment). Up/Down are declared bar:false in common.ts; the source gives no reason (NOT DETERMINABLE why). | Keep B1. Show one bar item 'Up/Down Pick' on list screens; it adds a hint, not a control, and needs nothing from the core. | `apps/gale-web/src/screens/msg/common.ts:34`<br>`apps/gale-web/src/screens/msg/Inbox.tsx:82`<br>`apps/gale-web/src/screens/msg/Inbox.tsx:93` | none found |
| 2 | e, f, g, h | MAIN (Operate) -> Station setup | Four of the eight tasks (radio silence, stations heard beyond MAIN's ten, keys, settings) are only on the Station setup layer. Their letters on Operate MAIN answer 'is under Station setup: press F8 first'. Radio silence's state is on every screen's strip, but the strip item opens nothing. | Core spec section 8 keeps Operate to inbox, read, compose, send, outbox and status, and puts everything else behind F8 so a member is not shown it. | No layout change proposed here (the layer split is the spec's). Candidate for the plan: let the strip's EMCON item open SETTINGS as the other counters open their screens; the core already backs emcon and status.emcon. | `apps/gale-web/src/App.tsx:258`<br>`apps/gale-web/src/frame/parts.tsx:363`<br>`apps/gale-web/src/screens.ts:86` | ACP 167(I), Emission Control (EMCON), p. 2-65; ACP 121(I) paras 379-380, p. 2-1: an acknowledgement says the message was received and understood; electronic silence is not broken to send it (EMCON is an operating condition the operator must be able to set and see; neither says where) |
| 4 | d | every screen (status strip) and MAIN (link line) | 'Is the station linked' has two answers from two sources: the strip's 'linked X / no link' from status.link (ale-scan's socket) and MAIN's 'ALE link up / ALE link: none' from ale_calls (the station controller). Inference, not measured: they can disagree, and a new operator has no way to know which one rules. | MAIN's line is the stage 4 141B operator alert, read from ale_calls as BOOK reads it (link.ts header). Why the strip reads status.link instead is not stated in the source: NOT DETERMINABLE. | Measure first (the walk can read both). If they can disagree, the plan names one source for 'linked' and the other screen shows it from the same field. No new control. | `apps/gale-web/src/frame/parts.tsx:341`<br>`apps/gale-web/src/screens/main/link.ts:63` | MIL-STD-188-141B A.5.5.3.4, p. 130: the calling station's ALE controller 'shall alert its operator that a correct response has been received' and enter the linked state |
| 5 | c | MSG-OUTBOX and MSG-VIEW (out) | Arrival is shown in three terms in one row: the link's state ('Frame ACK received (ACKED)', 'Delivered by 5066 ARQ'), a delivery state ('Delivered', 'Next hop receipted', 'Queued for forwarding') and the 'Station receipt (QSL)' column. Only the last is the far station's receipt. A new operator has to know which one answers 'did it arrive'. | Each is a different layer's fact the core reports (frame ACK, 5066 ARQ confirm, ACP receipt). ROADMAP RC-06/RC-07: 'Delivered' shows for queued forwarding and for a next-hop receipt; fix the wording and the state (core). | Not a removal: all three are core facts. Candidate: order the row so 'Station receipt (QSL)' reads first, and put the help line's state meaning on the row (outStateHelp exists). | `apps/gale-web/src/screens/msg/rows.ts:141`<br>`apps/gale-web/src/screens/msg/Outbox.tsx:99`<br>`ROADMAP.md:836` | ACP 126(C) para 201.bb(4), p. 2-19: 'A call followed by R and identification data means, I have received the message(s) indicated' (identification: originator and DTG, or NR); ACP 126(C) para 401.b, p. 4-1: a station receiving a message is responsible for it until a receipt is obtained or delivery is accomplished; ACP 131(F), Q-code QSL, p. 2-25: 'I am acknowledging receipt' |
| 6 | b | MSG-COMPOSE | To send, the member fills 3 fields; the screen also shows 4 pickers and a 'Filled in for you' table of 17 rows. 9 of them are elements the standards make part of the message and are not reduction candidates (Addressees (heading line), To (TO lines), Precedence, Your call sign (after DE), From (FM line), Originator in the MSGID line, Classification, Date-time group, Serial); 8 are not (Info copies (INFO lines), Channel letters, Station to send to over the air, Break lines at 69 characters, Exercise name, Route, Service, Key). | Section 8: everything not asked is shown, so the member sees what the core will send. | Keep the 9 standard rows shown. The other 8 could fold under one line ('8 more, filled in') in a mockup, opened by a key; no core change. Annex I's own note that full plaindress is no longer needed supports showing less of the envelope. | `apps/gale-web/src/screens/Compose.tsx:1006`<br>`apps/gale-web/src/core/stub.ts:2167` | AM 6 Net Plan Annex I, Text Message Formats and Reports (SEP 2019, Distribution A), Table 1 GENADMIN Schematic, p. I-3: Security Warning (Mandatory), MSGID (Mandatory; names the originator's PLA or RI), SUBJ (Mandatory for GENADMIN), GENTEXT (Mandatory); EXER or OPER, REF, POC and AKNLDG optional; ACP 127(G) Annex B, schematic diagram of message format: format line 5 'Precedence; Date-Time Group', line 6 'Prosign FM; originator's designation', line 7 'Prosign TO'; para 142b: 'All format lines do not necessarily appear in every message.'; locator only (FOUO): AM 6 Net Plan Annex J, Message Procedures (MAR 2016), Table J-1, Contrast of ACP-125, ACP-126 and ACP-127 Schematic Diagrams, p. J-5; J.1.3 The ACP Schematic, p. J-3; ACP 127(G) Annex B, schematic diagram of message format, pp. B-1 to B-4: format line 3 (DE, station serial number, filing time), 5 (precedence, date-time group), 6 (FM, originator), 7 (TO, action addressees), 12 (text, classification first); AM 6 Net Plan Annex I, Text Message Formats and Reports (SEP 2019), p. I-2: full 16-line plaindress 'no longer necessary or desirable in the modern environment'; core spec gale-web-screens.md section 8 (phoenix_nest_mars saga/feat/appliance-core): a member sends by filling only To, Subject and Text; the rest is filled in and shown, not asked |
| 7 | e, h | SETTINGS | Turning radio silence on needs one line and one key on a screen that first shows a services table, a settings table with 4 columns, notes, and a read-only table of what the box runs with: about 60 rows before the EMCON line's neighbours are read. | SETTINGS is the station's one settings screen, built from settings_list so a new setting needs no gale-web release; the read-only table is gale-term's settings view. | Candidate for a mockup: the EMCON line first on SETTINGS (it is already first after Services). The read-only table belongs with DETAILS or HEALTH; the vocabulary/read-only audits decide. | `apps/gale-web/src/screens/parity/Settings.tsx:323`<br>`apps/gale-web/src/screens/parity/Settings.tsx:381` | ACP 167(I), Emission Control (EMCON), p. 2-65 |
| 8 | a | MSG-VIEW | The message head shows 9 label-value pairs but not its precedence; precedence is only in the PROPS tab and INBOX's column. Received and Stored times sit beside the DTG. | The head is gale-term's view head; precedence lives in the core's props block. | Add precedence to the head from the in-box row the screen already has (row.prec); no core change. Candidates to fold: Record (#), Stored. | `apps/gale-web/src/screens/msg/View.tsx:373`<br>`apps/gale-web/src/screens/msg/rows.ts:293` | ACP 127(G) Annex B, schematic diagram of message format: format line 5 'Precedence; Date-Time Group', line 6 'Prosign FM; originator's designation', line 7 'Prosign TO'; para 142b: 'All format lines do not necessarily appear in every message.'; locator only (FOUO): AM 6 Net Plan Annex J, Message Procedures (MAR 2016), Table J-1, Contrast of ACP-125, ACP-126 and ACP-127 Schematic Diagrams, p. J-5; J.1.3 The ACP Schematic, p. J-3; ACP 127(G) Annex B, schematic diagram of message format, pp. B-1 to B-4: format line 3 (DE, station serial number, filing time), 5 (precedence, date-time group), 6 (FM, originator), 7 (TO, action addressees), 12 (text, classification first); ACP 127(G) paras 150-151, Section VII Precedence, p. 1-17: precedence designations indicate the relative order in which messages are handled (FLASH, IMMEDIATE, PRIORITY, ROUTINE) |
| 9 | h, g | help line | The result of a change ('in force now', 'RESTART NEEDED', 'loaded: n key(s) added') is a note on the help line and goes at the next key. For settings the screen keeps it (Value column, detail line for the picked row); for a key tape KEYS keeps 'Keys now' and 'Keys held' but not which tape was just loaded. | The help line carries act results as notes, cleared on the next key (App.tsx); the reason for clearing is not stated in the source (inference: so an old result is not read as new). | No change to the note. KEYS could mark the keys of the tape just loaded in 'Keys held' (keys_list has tape and from); no core change. | `apps/gale-web/src/App.tsx:316`<br>`apps/gale-web/src/screens/settings/acts.ts:350` | none found |
| 10 | f | MAIN Contacts, HEARD | 'Heard today' is not shown as a date: last heard is 'N h ago' up to 36 h, then days. HEARD's 'Last day' column counts the last 24 h, not the UTC day. HEARD's source comment calls it 'An Operate screen' while screens.ts puts it on Station setup. | Ago text reads fast for recent stations (gale-term's Contacts). | Show last heard as HH:MMZ for today and DD HH:MMZ before (heard_stations gives Unix seconds). Fix the comment or the layer; the naming audit decides which. | `apps/gale-web/src/screens/radio/common.ts:19`<br>`apps/gale-web/src/screens/radio/Heard.tsx:2`<br>`apps/gale-web/src/screens.ts:73` | none found |

## Standards read

- ACP 121(I) paras 379-380, p. 2-1: an acknowledgement says the message was received and understood; electronic silence is not broken to send it
- ACP 126(C) para 201.bb(4), p. 2-19: 'A call followed by R and identification data means, I have received the message(s) indicated' (identification: originator and DTG, or NR)
- ACP 126(C) para 401.b, p. 4-1: a station receiving a message is responsible for it until a receipt is obtained or delivery is accomplished
- ACP 127(G) Annex B, format line 1 (transmission identification), p. B-1; the core's own note (compose.cpp envelope()) that 16L traffic leaves the channel letters empty
- ACP 127(G) Annex B, format line 8 (INFO), p. B-3, and para 144.b, p. 1-15: line 8 left out when there are no INFO addressees
- ACP 127(G) Annex B, schematic diagram of message format, pp. B-1 to B-4: format line 3 (DE, station serial number, filing time), 5 (precedence, date-time group), 6 (FM, originator), 7 (TO, action addressees), 12 (text, classification first)
- ACP 127(G) Annex B, schematic diagram of message format: format line 5 'Precedence; Date-Time Group', line 6 'Prosign FM; originator's designation', line 7 'Prosign TO'; para 142b: 'All format lines do not necessarily appear in every message.'; locator only (FOUO): AM 6 Net Plan Annex J, Message Procedures (MAR 2016), Table J-1, Contrast of ACP-125, ACP-126 and ACP-127 Schematic Diagrams, p. J-5; J.1.3 The ACP Schematic, p. J-3
- ACP 127(G) para 113, Date-Time Group, p. 1-4
- ACP 127(G) para 145.b, p. 1-15: format lines 1, 2, 3, 11, 12, 13 and 16 are mandatory in abbreviated plaindress; 6 to 9 omitted only when lines 2 and 3 identify addressee and originator
- ACP 127(G) paras 150-151, Section VII Precedence, p. 1-17: precedence designations indicate the relative order in which messages are handled (FLASH, IMMEDIATE, PRIORITY, ROUTINE)
- ACP 131(F), Q-code QSL, p. 2-25: 'I am acknowledging receipt'
- ACP 167(I), Emission Control (EMCON), p. 2-65
- AM 6 Net Plan Annex I, Text Message Formats and Reports (SEP 2019), p. I-2: full 16-line plaindress 'no longer necessary or desirable in the modern environment'
- AM 6 Net Plan Annex I, Text Message Formats and Reports (SEP 2019, Distribution A), Table 1 GENADMIN Schematic, p. I-3: Security Warning (Mandatory), MSGID (Mandatory; names the originator's PLA or RI), SUBJ (Mandatory for GENADMIN), GENTEXT (Mandatory); EXER or OPER, REF, POC and AKNLDG optional
- MIL-STD-188-141B A.5.5.3.4, p. 130: the calling station's ALE controller 'shall alert its operator that a correct response has been received' and enter the linked state
- MIL-STD-188-141B A.5.5.3.5 and A.5.5.3.5.1, p. 131: link termination; 'A means shall be provided for operators to manually reset a station'
- NISP Baseline 16 (5 Sep 2024): names CCEB ACP 127(G) for message text formats (p. 77) and AComP-5066 (STANAG 5066) for BLOS transmission services (p. 51); it names no operator-interface or human-factors standard (searched: human factor, usability, operator interface, MIL-STD-1472, ISO 9241)
- core spec gale-web-screens.md section 8 (phoenix_nest_mars saga/feat/appliance-core): a member sends by filling only To, Subject and Text; the rest is filled in and shown, not asked

ACP 127 US SUP-1 (K) in the library is the one-page correction message only (its text says the ACP 127 format is no longer used within the DoD); the supplement itself is not in the library, so nothing here cites it. Message Machine's manual (UserManual.pdf) was read for context only and is not a basis.


---

# Profile new

# UI review, audit 4: the simple case

Written by `tools/ui_audit/simplecase.py` from the gale-web source. Do not edit by hand: change the script's data and run it again. Source digest `7edb4ed6d080d767`.

For each routine task: the route a new operator takes, and on each screen of it what is visible before the operator can act, beside what the routine case needs. Every element in the JSON carries its file:line, why it is needed or not, and its standard basis.

## How the counts are made

- **keys**: buttons that take a key: key-rail entries, action-bar keys, F-key bar keys, question buttons.
- **fields**: labelled values and boxes: inputs, pickers, label-value pairs, table columns, status-strip counters, title-bar items.
- **rows**: lines of the screen body: list or table data rows, and each line of fixed text.
- **words**: whitespace-separated words of the visible text, keys and labels included; data values (calls, DTGs, message text) are not counted.
- **needed**: what the routine case reads or presses to finish the task; each element says why, and its standard basis.
- **routine fixture**: the stub core's seed data (apps/gale-web/src/core/stub*.ts): 3 messages in, the one message sent out, scanner up, no call, EMCON off; status-strip values representative, not measured.
- **not counted**: status-strip items drawn only when fitted (st-gale-key, st-services, st-net, st-scanner, st-<radio strip part>, st-tuner); the TUNER rail entry; COMPOSE's payload-mode and voice pickers (shown only when the service's table offers them).

## STALE anchors

These anchors are no longer in the source; their elements are counted as written in the script.

- `apps/gale-web/src/screens/keys/Keys.tsx`: `data-testid="keys-now">Keys now:` (keys now line)

## Per task

| Task | Keys pressed (beyond typing) | Screens | Keys offered (needed) | Fields (needed) | Rows (needed) | Words (needed) | Available |
|---|---|---|---|---|---|---|---|
| a. read a received message | 3 | 3 | 87 (3) | 69 (7) | 42 (10) | 525 (35) | yes |
| b. send a routine message to one station | 5 | 3 | 52 (3) | 58 (3) | 41 (5) | 513 (91) | yes |
| c. confirm a sent message arrived | 1 | 2 | 53 (1) | 44 (4) | 35 (2) | 364 (27) | yes |
| d. see whether the station is linked | 0 | 1 | 27 (0) | 19 (1) | 30 (2) | 207 (9) | yes; part not available |
| e. turn radio silence (EMCON) on | 4 | 4 | 157 (4) | 58 (1) | 118 (4) | 1020 (63) | yes |
| f. find a station heard today | 0 | 1 | 27 (0) | 19 (0) | 30 (11) | 207 (3) | yes |
| g. load or replace a key, and confirm on screen that it is the one in use | 6 | 5 | 212 (5) | 84 (4) | 75 + 2 list(s) of unknown length (6) | 1244 (83) | yes |
| h. change a setting, and confirm on screen that it was saved and when it takes effect | 6 | 5 | 159 (4) | 60 (4) | 121 (9) | 1005 (55) | yes |

Counts add every step of the route, the frame included (title bar, key rail, action bar, help line, status strip, F-key bar), because the frame is on screen before the operator acts.

### a. read a received message

Keys: `m Down Enter`. Nothing is picked when INBOX opens (Inbox.tsx B1): Enter alone says 'pick a message first'. Down is not on the action bar (common.ts moveActions bar:false). F3 opens INBOX from any screen.

What the core backs:

- `list {dir:'in'}` (apps/gale-web/src/screens/msg/Inbox.tsx:54)
- `get {id, read:true} (opening marks it read)` (apps/gale-web/src/screens/msg/View.tsx:45)

| Step | Layer | Press | Keys | Fields | Rows | Words |
|---|---|---|---|---|---|---|
| MAIN | operate | m | 27 (1) | 19 (0) | 30 (6) | 207 (23) |
| MSG-INBOX | operate | Down, Enter | 27 (1) | 26 (4) | 7 (3) | 152 (7) |
| MSG-VIEW | operate | (read) | 33 (1) | 24 (3) | 5 (1) | 166 (5) |

Needed on this route, with standard basis:

- MAIN / body / operate hint: tells the new operator the key for reading, sending and the outbox. `apps/gale-web/src/screens/Main.tsx:274`. Standard: none found
- MAIN / body / received panel: title, one row per message (stub: 3 in, apps/gale-web/src/core/stub.ts:642; at most 8), core log line. `apps/gale-web/src/screens/Main.tsx:216`. Standard: none found
- MAIN / action bar / action:m: the key the route takes. `apps/gale-web/src/screens.ts:48`. Standard: none found
- MSG-INBOX / body / column DTG: identifies the message with its originator. `apps/gale-web/src/screens/msg/Inbox.tsx:28`. Standard: ACP 127(G) para 113, Date-Time Group, p. 1-4
- MSG-INBOX / body / column Urgency (PREC): precedence orders handling. `apps/gale-web/src/screens/msg/Inbox.tsx:29`. Standard: ACP 127(G) paras 150-151, Section VII Precedence, p. 1-17: precedence designations indicate the relative order in which messages are handled (FLASH, IMMEDIATE, PRIORITY, ROUTINE)
- MSG-INBOX / body / column From: the originator. `apps/gale-web/src/screens/msg/Inbox.tsx:30`. Standard: ACP 127(G) Annex B, schematic diagram of message format, pp. B-1 to B-4: format line 3 (DE, station serial number, filing time), 5 (precedence, date-time group), 6 (FM, originator), 7 (TO, action addressees), 12 (text, classification first)
- MSG-INBOX / body / column State: New, Read, Got it: which ones still need reading. `apps/gale-web/src/screens/msg/Inbox.tsx:33`. Standard: none found
- MSG-INBOX / body / message rows: one row per message received; the operator picks one. `apps/gale-web/src/core/stub.ts:642`. Standard: none found
- MSG-INBOX / action bar / action:Enter: opens the picked message. `apps/gale-web/sheets/new/msg.json:110`. Standard: none found
- MSG-VIEW / body / head DTG: the date-time group. `apps/gale-web/src/screens/msg/View.tsx:374`. Standard: ACP 127(G) para 113, Date-Time Group, p. 1-4
- MSG-VIEW / body / head From: the originator. `apps/gale-web/src/screens/msg/View.tsx:378`. Standard: ACP 127(G) Annex B, schematic diagram of message format, pp. B-1 to B-4: format line 3 (DE, station serial number, filing time), 5 (precedence, date-time group), 6 (FM, originator), 7 (TO, action addressees), 12 (text, classification first)
- MSG-VIEW / body / head To: the action addressee. `apps/gale-web/src/screens/msg/View.tsx:379`. Standard: ACP 127(G) Annex B, schematic diagram of message format, pp. B-1 to B-4: format line 3 (DE, station serial number, filing time), 5 (precedence, date-time group), 6 (FM, originator), 7 (TO, action addressees), 12 (text, classification first)
- MSG-VIEW / body / tabs: four tabs; the routine case reads the first, open by default. `apps/gale-web/src/screens/msg/View.tsx:449`. Standard: none found
- MSG-VIEW / body / message text: the message as received (data rows: its lines); classification is its first element. `apps/gale-web/src/screens/msg/View.tsx:459`. Standard: ACP 127(G) Annex B, schematic diagram of message format, pp. B-1 to B-4: format line 3 (DE, station serial number, filing time), 5 (precedence, date-time group), 6 (FM, originator), 7 (TO, action addressees), 12 (text, classification first)

### b. send a routine message to one station

Keys: `c (type To) Tab (type Subject) Tab (type Text) Ctrl+Enter y`. Five keys beyond typing: c, Tab, Tab, Ctrl+Enter, y. COMPOSE opens with the cursor in To (Compose.tsx refs[firstField] focus). Core spec section 8's bar: under 10.

What the core backs:

- `compose_form / compose_check / compose_send` (apps/gale-web/src/screens/Compose.tsx:515)
- `the send question's y, then the controller keys` (apps/gale-web/src/confirm/gate.ts:65)

| Step | Layer | Press | Keys | Fields | Rows | Words |
|---|---|---|---|---|---|---|
| MAIN | operate | c | 27 (1) | 19 (0) | 30 (1) | 207 (20) |
| MSG-COMPOSE | operate | type To, Tab, Subject, Tab, Text, Ctrl+Enter | 23 (1) | 39 (3) | 5 (0) | 224 (7) |
| send question | operate | y | 2 (1) | 0 (0) | 6 (4) | 82 (64) |

Needed on this route, with standard basis:

- MAIN / body / operate hint: tells the new operator the key for reading, sending and the outbox. `apps/gale-web/src/screens/Main.tsx:274`. Standard: none found
- MAIN / action bar / action:c: the key the route takes. `apps/gale-web/src/screens.ts:50`. Standard: none found
- MSG-COMPOSE / body / input To (call sign): asked of the member (spec section 8). `apps/gale-web/src/screens/Compose.tsx:717`. Standard: ACP 127(G) Annex B, schematic diagram of message format: format line 5 'Precedence; Date-Time Group', line 6 'Prosign FM; originator's designation', line 7 'Prosign TO'; para 142b: 'All format lines do not necessarily appear in every message.'; locator only (FOUO): AM 6 Net Plan Annex J, Message Procedures (MAR 2016), Table J-1, Contrast of ACP-125, ACP-126 and ACP-127 Schematic Diagrams, p. J-5; J.1.3 The ACP Schematic, p. J-3; core spec gale-web-screens.md section 8 (phoenix_nest_mars saga/feat/appliance-core): a member sends by filling only To, Subject and Text; the rest is filled in and shown, not asked
- MSG-COMPOSE / body / input Subject: asked of the member (spec section 8). `apps/gale-web/src/screens/Compose.tsx:745`. Standard: AM 6 Net Plan Annex I, Text Message Formats and Reports (SEP 2019, Distribution A), Table 1 GENADMIN Schematic, p. I-3: Security Warning (Mandatory), MSGID (Mandatory; names the originator's PLA or RI), SUBJ (Mandatory for GENADMIN), GENTEXT (Mandatory); EXER or OPER, REF, POC and AKNLDG optional; core spec gale-web-screens.md section 8 (phoenix_nest_mars saga/feat/appliance-core): a member sends by filling only To, Subject and Text; the rest is filled in and shown, not asked
- MSG-COMPOSE / body / input Text: asked of the member (spec section 8). `apps/gale-web/src/screens/Compose.tsx:753`. Standard: AM 6 Net Plan Annex I, Text Message Formats and Reports (SEP 2019, Distribution A), Table 1 GENADMIN Schematic, p. I-3: Security Warning (Mandatory), MSGID (Mandatory; names the originator's PLA or RI), SUBJ (Mandatory for GENADMIN), GENTEXT (Mandatory); EXER or OPER, REF, POC and AKNLDG optional; core spec gale-web-screens.md section 8 (phoenix_nest_mars saga/feat/appliance-core): a member sends by filling only To, Subject and Text; the rest is filled in and shown, not asked
- MSG-COMPOSE / action bar / action:Ctrl+Enter: sends; one question with y. `apps/gale-web/sheets/new/compose.json:51`. Standard: none found
- send question / body / question title: names subject and addressee. `apps/gale-web/src/screens/msg/text.ts:14`. Standard: ACP 127(G) Annex B, schematic diagram of message format, pp. B-1 to B-4: format line 3 (DE, station serial number, filing time), 5 (precedence, date-time group), 6 (FM, originator), 7 (TO, action addressees), 12 (text, classification first)
- send question / body / keying line: says the y keys the radio (core spec section 4). `apps/gale-web/src/confirm/gate.ts:69`. Standard: none found
- send question / body / to and urgency line: addressee and precedence checked before the y. `apps/gale-web/src/screens/Compose.tsx:529`. Standard: ACP 127(G) Annex B, schematic diagram of message format, pp. B-1 to B-4: format line 3 (DE, station serial number, filing time), 5 (precedence, date-time group), 6 (FM, originator), 7 (TO, action addressees), 12 (text, classification first)
- send question / body / question: the question. `apps/gale-web/src/screens/msg/text.ts:7`. Standard: none found
- send question / body / yes button: the answer the task gives. `apps/gale-web/src/confirm/ConfirmPanel.tsx:106`. Standard: none found

### c. confirm a sent message arrived

Keys: `o`. o or F5 from MAIN; the status strip's counters open OUTBOX by a click. The receipt shows in the row with nothing picked.

What the core backs:

- `list {dir:'out'}: receipted, receipt {by, at, receipt_id}, core_state, delivery_state` (apps/gale-web/src/core/core-api.json:7)
- `status.receipted (the strip's 'receipted N')` (apps/gale-web/src/frame/parts.tsx:222)

| Step | Layer | Press | Keys | Fields | Rows | Words |
|---|---|---|---|---|---|---|
| MAIN | operate | o | 27 (1) | 19 (0) | 30 (1) | 207 (21) |
| MSG-OUTBOX | operate | (read the row) | 26 (0) | 25 (4) | 5 (1) | 157 (6) |

Needed on this route, with standard basis:

- MAIN / body / operate hint: tells the new operator the key for reading, sending and the outbox. `apps/gale-web/src/screens/Main.tsx:274`. Standard: none found
- MAIN / action bar / action:o: the key the route takes. `apps/gale-web/src/screens.ts:55`. Standard: none found
- MSG-OUTBOX / body / column DTG: identifies the message with its originator. `apps/gale-web/src/screens/msg/Outbox.tsx:82`. Standard: ACP 126(C) para 201.bb(4), p. 2-19: 'A call followed by R and identification data means, I have received the message(s) indicated' (identification: originator and DTG, or NR)
- MSG-OUTBOX / body / column To: who it was sent to. `apps/gale-web/src/screens/msg/Outbox.tsx:84`. Standard: ACP 126(C) para 201.bb(4), p. 2-19: 'A call followed by R and identification data means, I have received the message(s) indicated' (identification: originator and DTG, or NR)
- MSG-OUTBOX / body / column State: the link's state: sent, frame ACK, delivered by 5066 ARQ. `apps/gale-web/src/screens/msg/Outbox.tsx:87`. Standard: ACP 126(C) para 401.b, p. 4-1: a station receiving a message is responsible for it until a receipt is obtained or delivery is accomplished
- MSG-OUTBOX / body / column Station receipt (QSL): the far station's receipt, who and when. `apps/gale-web/src/screens/msg/Outbox.tsx:99`. Standard: ACP 126(C) para 201.bb(4), p. 2-19: 'A call followed by R and identification data means, I have received the message(s) indicated' (identification: originator and DTG, or NR)
- MSG-OUTBOX / body / message rows: the routine case: the one message sent (the stub's outbox starts empty). `apps/gale-web/src/screens/msg/Outbox.tsx:156`. Standard: none found

### d. see whether the station is linked

Keys: `(none)`. No key: MAIN's ALE link line and the status strip both say it. They read two sources: the strip status.link.stations (ale-scan's socket, core api.md 'link'), MAIN ale_calls (the station controller).

What the core backs:

- `ale_calls.linked (MAIN's link line)` (apps/gale-web/src/screens/main/link.ts:63)
- `status.link.stations[].state 'linked' (status strip)` (apps/gale-web/src/frame/parts.tsx:341)
- **Not available:** Answer and Decline on an incoming call. MAIN says 'Answer and Decline: not available' (panels.ts). The core's command list has ale_call_prepare/confirm/cancel/release and no answer or decline command; answering is the standing 'ale' grant (SETTINGS a). ROADMAP.md names no Answer/Decline item as not built: NOT DETERMINABLE from the roadmap which stage owns them. (apps/gale-web/src/screens/main/panels.ts:166, apps/gale-web/src/core/core-api.json:36, ROADMAP.md:811)

| Step | Layer | Press | Keys | Fields | Rows | Words |
|---|---|---|---|---|---|---|
| MAIN | operate | (read) | 27 (0) | 19 (1) | 30 (2) | 207 (9) |

Needed on this route, with standard basis:

- MAIN / status strip / strip:st-link: stations linked now: the new profile reads ale_calls (the station controller's view), classic reads status.link (ale-scan's socket); the task reads it. `apps/gale-web/src/frame/parts.tsx:362`. Standard: MIL-STD-188-141B A.5.5.3.4, p. 130: the calling station's ALE controller 'shall alert its operator that a correct response has been received' and enter the linked state
- MAIN / body / call panel: no call: says no link or call is in progress. `apps/gale-web/src/screens/Main.tsx:122`. Standard: MIL-STD-188-141B A.5.5.3.4, p. 130: the calling station's ALE controller 'shall alert its operator that a correct response has been received' and enter the linked state
- MAIN / body / call panel: ALE link line: the ALE link line from ale_calls: link up, calling, ended or failed. `apps/gale-web/src/screens/main/link.ts:32`. Standard: MIL-STD-188-141B A.5.5.3.4, p. 130: the calling station's ALE controller 'shall alert its operator that a correct response has been received' and enter the linked state

### e. turn radio silence (EMCON) on

Keys: `F8 x e y`. x on the Operate layer is refused: 'Settings (SETTINGS) is under Station setup: press F8 first' (App.tsx). The strip's EMCON counter shows the state on every screen but opens nothing (parts.tsx: no screen prop).

What the core backs:

- `emcon {on}` (apps/gale-web/src/core/api.ts:269)
- `status.emcon (strip and SETTINGS line)` (apps/gale-web/src/frame/parts.tsx:363)

| Step | Layer | Press | Keys | Fields | Rows | Words |
|---|---|---|---|---|---|---|
| MAIN | operate | F8 | 27 (1) | 19 (0) | 30 (1) | 207 (6) |
| MAIN | station | x | 73 (1) | 19 (0) | 30 (0) | 378 (2) |
| SETTINGS | station | e | 55 (1) | 20 (1) | 53 (0) | 365 (23) |
| EMCON question | station | y | 2 (1) | 0 (0) | 5 (3) | 70 (32) |

Needed on this route, with standard basis:

- MAIN / key rail / rail-head:F8: station setup: says how to reach Station setup. `apps/gale-web/src/frame/parts.tsx:141`. Standard: none found
- MAIN / F-key bar / fkey:F8: the key the route takes. `apps/gale-web/src/screens.ts:159`. Standard: none found
- MAIN / action bar / action:x: the key the route takes. `apps/gale-web/src/screens.ts:86`. Standard: none found
- SETTINGS / body / EMCON line: radio silence state and its key. `apps/gale-web/src/screens/parity/Settings.tsx:323`. Standard: ACP 167(I), Emission Control (EMCON), p. 2-65
- SETTINGS / action bar / action:e: turns radio silence on, one question. `apps/gale-web/src/screens/parity/Settings.tsx:298`. Standard: none found
- EMCON question / question / question title: names the act. `apps/gale-web/src/screens/settings/acts.ts:538`. Standard: ACP 167(I), Emission Control (EMCON), p. 2-65
- EMCON question / question / question lines: what EMCON does; the first line is what the routine case needs. `apps/gale-web/src/screens/settings/acts.ts:533`. Standard: ACP 121(I) paras 379-380, p. 2-1: an acknowledgement says the message was received and understood; electronic silence is not broken to send it
- EMCON question / question / question: the question. `apps/gale-web/src/screens/settings/acts.ts:543`. Standard: none found
- EMCON question / question / yes button: the answer. `apps/gale-web/src/confirm/ConfirmPanel.tsx:106`. Standard: none found

### f. find a station heard today

Keys: `(none)`. MAIN's Contacts shows the 10 heard last, each 'N s/min/h/days ago' (radio/common.ts agoText: hours up to 36 h). No screen gives the UTC date of last heard, so 'today' is worked out against the title-bar clock. Beyond 10 stations: F8, w (HEARD).

What the core backs:

- `heard_stations: address, last_heard (Unix s), heard_24h` (apps/gale-web/src/screens/radio/Heard.tsx:28)

| Step | Layer | Press | Keys | Fields | Rows | Words |
|---|---|---|---|---|---|---|
| MAIN | operate | (read Contacts) | 27 (0) | 19 (0) | 30 (11) | 207 (3) |
| HEARD (alternative) | station | F8, w | 48 (0) | 25 (2) | 6 + 1? (1) | 270 (3) |

Needed on this route, with standard basis:

- MAIN / body / contacts panel: title and up to 10 stations heard, newest first, each with how long ago (panels.ts contactRows max 10). `apps/gale-web/src/screens/Main.tsx:252`. Standard: none found

### g. load or replace a key, and confirm on screen that it is the one in use

Keys: `F8 j L (paste) Ctrl+Enter LOAD Enter y`. The result line 'loaded: tape T for NET: n key(s) added' is on the help line and goes at the next key. KEYS reads again after (Keys.tsx after()): 'Keys now' and 'Keys held' then show it. Which key a send uses is the template's key field (COMPOSE's Key row), not KEYS: whether 'Keys now' is the key a given send uses is NOT DETERMINABLE from KEYS alone.

What the core backs:

- `key_import {text}: tape, net, added, already, expired` (apps/gale-web/src/core/core-api.json:109)
- `rally_status.keys_now (current now)` (apps/gale-web/src/core/core-api.json:148)
- `keys_list (held, usable)` (apps/gale-web/src/core/core-api.json:118)

| Step | Layer | Press | Keys | Fields | Rows | Words |
|---|---|---|---|---|---|---|
| MAIN | operate | F8 | 27 (1) | 19 (0) | 30 (1) | 207 (6) |
| MAIN | station | j | 73 (1) | 19 (0) | 30 (0) | 378 (4) |
| KEYS | station | L | 54 (1) | 22 (0) | 5 + 1? (0) | 299 (3) |
| KEYS load box and question | station | paste, Ctrl+Enter, LOAD, Enter, y | 4 (2) | 2 (2) | 5 (5) | 61 (56) |
| KEYS after | station | (read Keys now) | 54 (0) | 22 (2) | 5 + 1? (0) | 299 (14) |

Needed on this route, with standard basis:

- MAIN / key rail / rail-head:F8: station setup: says how to reach Station setup. `apps/gale-web/src/frame/parts.tsx:141`. Standard: none found
- MAIN / F-key bar / fkey:F8: the key the route takes. `apps/gale-web/src/screens.ts:159`. Standard: none found
- MAIN / action bar / action:j: the key the route takes. `apps/gale-web/src/screens.ts:98`. Standard: none found
- KEYS / action bar / action:L: opens the paste box. `apps/gale-web/src/screens/keys/Keys.tsx:148`. Standard: none found
- KEYS load box and question / body / paste box title: says what to do. `apps/gale-web/src/screens/keys/Keys.tsx:185`. Standard: none found
- KEYS load box and question / body / paste box: the tape's text, masked. `apps/gale-web/src/screens/keys/Keys.tsx:191`. Standard: none found
- KEYS load box and question / action bar / action:Ctrl+Enter: asks. `apps/gale-web/src/screens/keys/Keys.tsx:139`. Standard: none found
- KEYS load box and question / question / question title: the question's title. `apps/gale-web/src/screens/settings/acts.ts:342`. Standard: none found
- KEYS load box and question / question / question lines: what is loaded, and that its keys go into use. `apps/gale-web/src/screens/settings/acts.ts:344`. Standard: none found
- KEYS load box and question / question / typed line: the typed word. `apps/gale-web/src/confirm/ConfirmPanel.tsx:98`. Standard: none found
- KEYS load box and question / question / question: the question. `apps/gale-web/src/screens/settings/acts.ts:345`. Standard: none found
- KEYS load box and question / question / yes button: the answer. `apps/gale-web/src/confirm/ConfirmPanel.tsx:106`. Standard: none found
- KEYS after / body / keys now line: the keys current now (rally_status keys_now): what confirms the loaded key is in use. `apps/gale-web/src/screens/keys/Keys.tsx:STALE`. Standard: none found
- KEYS after / body / keys held and cipher slot: keys held (keys_list) shows the tape loaded; the cipher slot is not needed to load a tape. `apps/gale-web/src/screens/keys/Keys.tsx:179`. Standard: none found

### h. change a setting, and confirm on screen that it was saved and when it takes effect

Keys: `F8 x Down x n Enter (type) Enter y`. Nothing is picked when SETTINGS opens; Down picks the first row, Up and Down are not on the action bar. 'When it takes effect' shows in the question ('The core applies it at once' / 'from the next start'), in the result on the help line (goes at the next key), and for the picked row in the detail line ('applies at once' / 'at the next start'; '(next start)' in Value while pending).

What the core backs:

- `settings_list rows: value, source, applies, pending_restart` (apps/gale-web/src/screens/settings/rows.ts:143)
- `settings_set reply: changed, applies, restart_needed` (apps/gale-web/src/screens/settings/acts.ts:62)

| Step | Layer | Press | Keys | Fields | Rows | Words |
|---|---|---|---|---|---|---|
| MAIN | operate | F8 | 27 (1) | 19 (0) | 30 (1) | 207 (6) |
| MAIN | station | x | 73 (1) | 19 (0) | 30 (0) | 378 (2) |
| SETTINGS | station | Down x n, Enter | 55 (1) | 20 (2) | 53 (1) | 365 (5) |
| SETTINGS editor and question | station | type, Enter, y | 4 (1) | 1 (1) | 6 (5) | 42 (29) |
| SETTINGS after | station | (read) | 0 (0) | 1 (1) | 2 (2) | 13 (13) |

Needed on this route, with standard basis:

- MAIN / key rail / rail-head:F8: station setup: says how to reach Station setup. `apps/gale-web/src/frame/parts.tsx:141`. Standard: none found
- MAIN / F-key bar / fkey:F8: the key the route takes. `apps/gale-web/src/screens.ts:159`. Standard: none found
- MAIN / action bar / action:x: the key the route takes. `apps/gale-web/src/screens.ts:86`. Standard: none found
- SETTINGS / body / settings columns: Setting and Value are read to change a setting; May be and Class, gate say what it takes. `apps/gale-web/src/screens/settings/parts.tsx:22`. Standard: none found
- SETTINGS / body / settings rows: one row per operator setting (stub: 16); the task needs the one it changes. `apps/gale-web/src/core/stub-optable.ts:266`. Standard: none found
- SETTINGS / action bar / action:Enter: opens the picked setting's box. `apps/gale-web/src/screens/parity/Settings.tsx:291`. Standard: none found
- SETTINGS editor and question / body / editor title: the setting and its value now. `apps/gale-web/src/screens/settings/parts.tsx:71`. Standard: none found
- SETTINGS editor and question / body / new value box: the value typed. `apps/gale-web/src/screens/settings/parts.tsx:72`. Standard: none found
- SETTINGS editor and question / question / question title: names the setting. `apps/gale-web/src/screens/settings/acts.ts:78`. Standard: none found
- SETTINGS editor and question / question / question lines: the change and when it takes effect (applies); the gate line is not needed. `apps/gale-web/src/screens/settings/acts.ts:41`. Standard: none found
- SETTINGS editor and question / question / question: the question. `apps/gale-web/src/screens/settings/acts.ts:95`. Standard: none found
- SETTINGS editor and question / question / yes button: the answer. `apps/gale-web/src/confirm/ConfirmPanel.tsx:106`. Standard: none found
- SETTINGS after / help line / result note: settings_set's reply on the help line: saved, and in force now or at the next start. It goes at the next key (App.tsx clearNote). `apps/gale-web/src/screens/settings/acts.ts:62`. Standard: none found
- SETTINGS after / body / value column: the row's value as settings_list reads it again; '(next start)' while pending_restart. `apps/gale-web/src/screens/settings/parts.tsx:23`. Standard: none found
- SETTINGS after / body / detail line: for the picked row: where the value came from (operator = saved) and when it applies. `apps/gale-web/src/screens/settings/parts.tsx:53`. Standard: none found

## Findings, ranked by how badly they block a new operator

| # | Task | Screen | Finding | What it is there for | Suggestion | Source | Standard basis |
|---|---|---|---|---|---|---|---|
| 1 | a, c, h | MSG-INBOX, MSG-OUTBOX, SETTINGS (every list) | A list opens with nothing picked, and the keys that pick (Up, Down) are not on the action bar. Enter, the bar's first key, answers 'pick a message first'. A new operator reading the bar has no visible way to pick a row by keyboard. | B1: an arrival never moves the selection, so a key never acts on a message the operator did not pick (Inbox.tsx comment). Up/Down are declared bar:false in common.ts; the source gives no reason (NOT DETERMINABLE why). | Keep B1. Show one bar item 'Up/Down Pick' on list screens; it adds a hint, not a control, and needs nothing from the core. | `apps/gale-web/src/screens/msg/common.ts:34`<br>`apps/gale-web/src/screens/msg/Inbox.tsx:82`<br>`apps/gale-web/src/screens/msg/Inbox.tsx:93` | none found |
| 2 | e, f, g, h | MAIN (Operate) -> Station setup | Four of the eight tasks (radio silence, stations heard beyond MAIN's ten, keys, settings) are only on the Station setup layer. Their letters on Operate MAIN answer 'is under Station setup: press F8 first'. Radio silence's state is on every screen's strip, but the strip item opens nothing. | Core spec section 8 keeps Operate to inbox, read, compose, send, outbox and status, and puts everything else behind F8 so a member is not shown it. | No layout change proposed here (the layer split is the spec's). Candidate for the plan: let the strip's EMCON item open SETTINGS as the other counters open their screens; the core already backs emcon and status.emcon. | `apps/gale-web/src/App.tsx:258`<br>`apps/gale-web/src/frame/parts.tsx:363`<br>`apps/gale-web/src/screens.ts:86` | ACP 167(I), Emission Control (EMCON), p. 2-65; ACP 121(I) paras 379-380, p. 2-1: an acknowledgement says the message was received and understood; electronic silence is not broken to send it (EMCON is an operating condition the operator must be able to set and see; neither says where) |
| 4 | d | every screen (status strip) and MAIN (link line) | 'Is the station linked' has two answers from two sources: the strip's 'linked X / no link' from status.link (ale-scan's socket) and MAIN's 'ALE link up / ALE link: none' from ale_calls (the station controller). Inference, not measured: they can disagree, and a new operator has no way to know which one rules. | MAIN's line is the stage 4 141B operator alert, read from ale_calls as BOOK reads it (link.ts header). Why the strip reads status.link instead is not stated in the source: NOT DETERMINABLE. | Measure first (the walk can read both). If they can disagree, the plan names one source for 'linked' and the other screen shows it from the same field. No new control. | `apps/gale-web/src/frame/parts.tsx:341`<br>`apps/gale-web/src/screens/main/link.ts:63` | MIL-STD-188-141B A.5.5.3.4, p. 130: the calling station's ALE controller 'shall alert its operator that a correct response has been received' and enter the linked state |
| 5 | c | MSG-OUTBOX and MSG-VIEW (out) | Arrival is shown in three terms in one row: the link's state ('Frame ACK received (ACKED)', 'Delivered by 5066 ARQ'), a delivery state ('Delivered', 'Next hop receipted', 'Queued for forwarding') and the 'Station receipt (QSL)' column. Only the last is the far station's receipt. A new operator has to know which one answers 'did it arrive'. | Each is a different layer's fact the core reports (frame ACK, 5066 ARQ confirm, ACP receipt). ROADMAP RC-06/RC-07: 'Delivered' shows for queued forwarding and for a next-hop receipt; fix the wording and the state (core). | Not a removal: all three are core facts. Candidate: order the row so 'Station receipt (QSL)' reads first, and put the help line's state meaning on the row (outStateHelp exists). | `apps/gale-web/src/screens/msg/rows.ts:141`<br>`apps/gale-web/src/screens/msg/Outbox.tsx:99`<br>`ROADMAP.md:836` | ACP 126(C) para 201.bb(4), p. 2-19: 'A call followed by R and identification data means, I have received the message(s) indicated' (identification: originator and DTG, or NR); ACP 126(C) para 401.b, p. 4-1: a station receiving a message is responsible for it until a receipt is obtained or delivery is accomplished; ACP 131(F), Q-code QSL, p. 2-25: 'I am acknowledging receipt' |
| 6 | b | MSG-COMPOSE | To send, the member fills 3 fields; the screen also shows 4 pickers and a 'Filled in for you' table of 17 rows. 9 of them are elements the standards make part of the message and are not reduction candidates (Addressees (heading line), To (TO lines), Precedence, Your call sign (after DE), From (FM line), Originator in the MSGID line, Classification, Date-time group, Serial); 8 are not (Info copies (INFO lines), Channel letters, Station to send to over the air, Break lines at 69 characters, Exercise name, Route, Service, Key). | Section 8: everything not asked is shown, so the member sees what the core will send. | Keep the 9 standard rows shown. The other 8 could fold under one line ('8 more, filled in') in a mockup, opened by a key; no core change. Annex I's own note that full plaindress is no longer needed supports showing less of the envelope. | `apps/gale-web/src/screens/Compose.tsx:1006`<br>`apps/gale-web/src/core/stub.ts:2167` | AM 6 Net Plan Annex I, Text Message Formats and Reports (SEP 2019, Distribution A), Table 1 GENADMIN Schematic, p. I-3: Security Warning (Mandatory), MSGID (Mandatory; names the originator's PLA or RI), SUBJ (Mandatory for GENADMIN), GENTEXT (Mandatory); EXER or OPER, REF, POC and AKNLDG optional; ACP 127(G) Annex B, schematic diagram of message format: format line 5 'Precedence; Date-Time Group', line 6 'Prosign FM; originator's designation', line 7 'Prosign TO'; para 142b: 'All format lines do not necessarily appear in every message.'; locator only (FOUO): AM 6 Net Plan Annex J, Message Procedures (MAR 2016), Table J-1, Contrast of ACP-125, ACP-126 and ACP-127 Schematic Diagrams, p. J-5; J.1.3 The ACP Schematic, p. J-3; ACP 127(G) Annex B, schematic diagram of message format, pp. B-1 to B-4: format line 3 (DE, station serial number, filing time), 5 (precedence, date-time group), 6 (FM, originator), 7 (TO, action addressees), 12 (text, classification first); AM 6 Net Plan Annex I, Text Message Formats and Reports (SEP 2019), p. I-2: full 16-line plaindress 'no longer necessary or desirable in the modern environment'; core spec gale-web-screens.md section 8 (phoenix_nest_mars saga/feat/appliance-core): a member sends by filling only To, Subject and Text; the rest is filled in and shown, not asked |
| 7 | e, h | SETTINGS | Turning radio silence on needs one line and one key on a screen that first shows a services table, a settings table with 4 columns, notes, and a read-only table of what the box runs with: about 60 rows before the EMCON line's neighbours are read. | SETTINGS is the station's one settings screen, built from settings_list so a new setting needs no gale-web release; the read-only table is gale-term's settings view. | Candidate for a mockup: the EMCON line first on SETTINGS (it is already first after Services). The read-only table belongs with DETAILS or HEALTH; the vocabulary/read-only audits decide. | `apps/gale-web/src/screens/parity/Settings.tsx:323`<br>`apps/gale-web/src/screens/parity/Settings.tsx:381` | ACP 167(I), Emission Control (EMCON), p. 2-65 |
| 8 | a | MSG-VIEW | The message head shows 9 label-value pairs but not its precedence; precedence is only in the PROPS tab and INBOX's column. Received and Stored times sit beside the DTG. | The head is gale-term's view head; precedence lives in the core's props block. | Add precedence to the head from the in-box row the screen already has (row.prec); no core change. Candidates to fold: Record (#), Stored. | `apps/gale-web/src/screens/msg/View.tsx:373`<br>`apps/gale-web/src/screens/msg/rows.ts:293` | ACP 127(G) Annex B, schematic diagram of message format: format line 5 'Precedence; Date-Time Group', line 6 'Prosign FM; originator's designation', line 7 'Prosign TO'; para 142b: 'All format lines do not necessarily appear in every message.'; locator only (FOUO): AM 6 Net Plan Annex J, Message Procedures (MAR 2016), Table J-1, Contrast of ACP-125, ACP-126 and ACP-127 Schematic Diagrams, p. J-5; J.1.3 The ACP Schematic, p. J-3; ACP 127(G) Annex B, schematic diagram of message format, pp. B-1 to B-4: format line 3 (DE, station serial number, filing time), 5 (precedence, date-time group), 6 (FM, originator), 7 (TO, action addressees), 12 (text, classification first); ACP 127(G) paras 150-151, Section VII Precedence, p. 1-17: precedence designations indicate the relative order in which messages are handled (FLASH, IMMEDIATE, PRIORITY, ROUTINE) |
| 9 | h, g | help line | The result of a change ('in force now', 'RESTART NEEDED', 'loaded: n key(s) added') is a note on the help line and goes at the next key. For settings the screen keeps it (Value column, detail line for the picked row); for a key tape KEYS keeps 'Keys now' and 'Keys held' but not which tape was just loaded. | The help line carries act results as notes, cleared on the next key (App.tsx); the reason for clearing is not stated in the source (inference: so an old result is not read as new). | No change to the note. KEYS could mark the keys of the tape just loaded in 'Keys held' (keys_list has tape and from); no core change. | `apps/gale-web/src/App.tsx:316`<br>`apps/gale-web/src/screens/settings/acts.ts:350` | none found |
| 10 | f | MAIN Contacts, HEARD | 'Heard today' is not shown as a date: last heard is 'N h ago' up to 36 h, then days. HEARD's 'Last day' column counts the last 24 h, not the UTC day. HEARD's source comment calls it 'An Operate screen' while screens.ts puts it on Station setup. | Ago text reads fast for recent stations (gale-term's Contacts). | Show last heard as HH:MMZ for today and DD HH:MMZ before (heard_stations gives Unix seconds). Fix the comment or the layer; the naming audit decides which. | `apps/gale-web/src/screens/radio/common.ts:19`<br>`apps/gale-web/src/screens/radio/Heard.tsx:2`<br>`apps/gale-web/src/screens.ts:73` | none found |

## Standards read

- ACP 121(I) paras 379-380, p. 2-1: an acknowledgement says the message was received and understood; electronic silence is not broken to send it
- ACP 126(C) para 201.bb(4), p. 2-19: 'A call followed by R and identification data means, I have received the message(s) indicated' (identification: originator and DTG, or NR)
- ACP 126(C) para 401.b, p. 4-1: a station receiving a message is responsible for it until a receipt is obtained or delivery is accomplished
- ACP 127(G) Annex B, format line 1 (transmission identification), p. B-1; the core's own note (compose.cpp envelope()) that 16L traffic leaves the channel letters empty
- ACP 127(G) Annex B, format line 8 (INFO), p. B-3, and para 144.b, p. 1-15: line 8 left out when there are no INFO addressees
- ACP 127(G) Annex B, schematic diagram of message format, pp. B-1 to B-4: format line 3 (DE, station serial number, filing time), 5 (precedence, date-time group), 6 (FM, originator), 7 (TO, action addressees), 12 (text, classification first)
- ACP 127(G) Annex B, schematic diagram of message format: format line 5 'Precedence; Date-Time Group', line 6 'Prosign FM; originator's designation', line 7 'Prosign TO'; para 142b: 'All format lines do not necessarily appear in every message.'; locator only (FOUO): AM 6 Net Plan Annex J, Message Procedures (MAR 2016), Table J-1, Contrast of ACP-125, ACP-126 and ACP-127 Schematic Diagrams, p. J-5; J.1.3 The ACP Schematic, p. J-3
- ACP 127(G) para 113, Date-Time Group, p. 1-4
- ACP 127(G) para 145.b, p. 1-15: format lines 1, 2, 3, 11, 12, 13 and 16 are mandatory in abbreviated plaindress; 6 to 9 omitted only when lines 2 and 3 identify addressee and originator
- ACP 127(G) paras 150-151, Section VII Precedence, p. 1-17: precedence designations indicate the relative order in which messages are handled (FLASH, IMMEDIATE, PRIORITY, ROUTINE)
- ACP 131(F), Q-code QSL, p. 2-25: 'I am acknowledging receipt'
- ACP 167(I), Emission Control (EMCON), p. 2-65
- AM 6 Net Plan Annex I, Text Message Formats and Reports (SEP 2019), p. I-2: full 16-line plaindress 'no longer necessary or desirable in the modern environment'
- AM 6 Net Plan Annex I, Text Message Formats and Reports (SEP 2019, Distribution A), Table 1 GENADMIN Schematic, p. I-3: Security Warning (Mandatory), MSGID (Mandatory; names the originator's PLA or RI), SUBJ (Mandatory for GENADMIN), GENTEXT (Mandatory); EXER or OPER, REF, POC and AKNLDG optional
- MIL-STD-188-141B A.5.5.3.4, p. 130: the calling station's ALE controller 'shall alert its operator that a correct response has been received' and enter the linked state
- MIL-STD-188-141B A.5.5.3.5 and A.5.5.3.5.1, p. 131: link termination; 'A means shall be provided for operators to manually reset a station'
- NISP Baseline 16 (5 Sep 2024): names CCEB ACP 127(G) for message text formats (p. 77) and AComP-5066 (STANAG 5066) for BLOS transmission services (p. 51); it names no operator-interface or human-factors standard (searched: human factor, usability, operator interface, MIL-STD-1472, ISO 9241)
- core spec gale-web-screens.md section 8 (phoenix_nest_mars saga/feat/appliance-core): a member sends by filling only To, Subject and Text; the rest is filled in and shown, not asked

ACP 127 US SUP-1 (K) in the library is the one-page correction message only (its text says the ACP 127 format is no longer used within the DoD); the supplement itself is not in the library, so nothing here cites it. Message Machine's manual (UserManual.pdf) was read for context only and is not a basis.

