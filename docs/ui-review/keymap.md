# Key map of the MARSCOMAP operator interface

Written by `tools/ui_audit/keymap.py` from `apps/gale-web/src`; do not edit by hand. Rerun: `python3 -I tools/ui_audit/keymap.py` (`--check` compares). Data: `keymap.json`. Source locations are file:line in the repository.

Sheet profiles read: classic, new; they differ, so each profile's findings follow in turn.

Core spec read at phoenix_nest_mars 84aa5dd3e3d3a89eb6201117f5a8654857bf80e2 (src/appliance-core/docs, with git show).

## 1. The rule and where it is stated

Rule (from the review brief): function keys are global; letter keys belong to the screen.

**NOT DETERMINABLE:** that sentence is not written in the repository or the core spec as such. Searched: ROADMAP.md, docs/*.md, apps/gale-web/README.md, apps/gale-web/guide, apps/gale-web/src, the core spec gale-web-screens.md and gale-term-mm-bbs-screens.md for: function keys are global, letter keys, F-keys. It is stated in pieces:

- F-keys open a screen 'from any screen' (`apps/gale-web/src/screens.ts:14`)
- Core spec section 3: 'F-keys as in section 2'; letters 'from the main screen'; 'Letters go to the focused text field when one has focus' (`gale-web-screens.md:53-54`)
- Letters open screens on MAIN only (c.screen === 'MAIN' && e.key.length === 1) (`apps/gale-web/src/keys.ts:113`)
- HELP lists the frame's keys 'On every screen' (FRAME_KEYS) (`apps/gale-web/src/screens/parity/Help.tsx:20`)
- Ctrl+K command line (core spec section 3): NOT in the source (keys.ts has no Ctrl+K); the spec promises it (gale-web-screens.md:58).

## 2. Standards check (Alex's addendum)

No standard in the library defines a key, a function key or a key mnemonic for an operator terminal. Searched (text of the PDFs): MIL-STD-188-141B, MIL-STD-187-721D, MIL-STD-188-110B, FED-STD-1045A/1047, ACP 121, 124, 125, 126, 127 (G) and its expanded training guide, ACP 131 (F), 167, 193, 201, STANAG 5066 v1.2 Main and Annexes A, B, C, F, G, H, I and STANAG 5066 v2, the NTIA ALE handbook, the NISP Baseline 16 catalogue, and the Army MARS AM 6 set (Net Plan SEP 2019 and the 4 Jan 2021 final; Annexes A, B Joint MARS Enterprise, B Sup 3, C, E, G, I Message Forms, I Text Message Formats and Reports, J Message Procedures; the TTP 60 m operations; the Region 4 appendix), for: function key, keystroke, hotkey, key binding, soft key, keyboard shortcut, mnemonic, keyboard, user interface. AM 6 Annex I Text Message Formats and Reports says members enter data into the supplied software and names no key or screen (introduction). AM 6 Annex J Message Procedures (FOUO, PDF p.1-3) was read for the same terms. Hits: MIL-STD-188-141B PDF p.246 and p.510 (operator interface for entering time of day and for a traffic request: no keys named); Appendix D Figure D-19 (a conceptual pop-up menu user interface for remote control, mouse-oriented: no keys); ACP 167 'Function Key' (teletypewriter CR, LF, FIGS: not a screen key); NISP: no terminal key standard. NOT SEARCHED, no text layer: ACP 127 US SUP-1 (K) Correction 1, STANAG 5066 v1.2 Annexes D and E, STANAG 4285 (scanned). Not searched, not about operator terms: AM 6 Annex D (frequencies). The FOUO AM 6 annexes are cited by locator only (title and page); no text of them is copied here.

Terms that do have a standard basis: **QSL**: ACP 131(F), signal QSL 'Can you acknowledge receipt? / I am acknowledging receipt' (PDF p.35, printed page 2-25): the term 'QSL', not the key k. **Receipt** (Got it + receipt): AM 6 Net Plan Annex I, Text Message Formats and Reports, the ACKNOWLEDGE MESSAGE (AKNLDG) form, PDF p.5-6, and ACP 131(F), signal ZEV 'Request you acknowledge message.'; locator only (FOUO): AM 6 Net Plan Annex I, Message Forms, the same form, PDF p.5-6: the term, not the key. **Cancel**: ACP 127(G) para 424 'Method of cancelling transmissions' (PDF p.74): the term 'cancel', not the key x. Every key in this audit is therefore marked `none found` for standard basis; the start-screen letters and message-screen keys named in the core spec are marked with that spec as their derivation (it is not a standard).

Predecessor context only (Message Machine Operator Instruction Manual, GRSS 2020, UserManual.pdf; not a standard): it is a mouse and button program; it names no key, function key or shortcut. MARSCOMAP kept its terms Machine Mode (PDF p.4, 13), Guard (p.9), Alias (p.9), Routing (p.4, 9), Pending (p.6, 12), Search (p.4, 10), QSL (p.9, 13), Processed (p.6, 10), Discard (p.11, 12), Retransmit (p.17) and Export (p.22), but none of the keys.

## 3. Findings, worst for a new operator first

| # | Severity | Finding | Where | What it says | What it is there for | Standard basis |
|---|---|---|---|---|---|---|
| K1 | high | A letter drawn on the key rail does something else on the screen you are on | all screens with a rail ; apps/gale-web/src/screens/Station.tsx:139, apps/gale-web/src/screens/bbs/BbsGuard.tsx:113, apps/gale-web/src/screens/bbs/BbsRoutes.tsx:181, apps/gale-web/src/screens/bbs/BbsRoutes.tsx:190 | The rail draws each start-screen letter beside its screen on every screen, but a letter opens a screen only on MAIN (keys.ts frameKey, MAIN only). On 34 screens, 112 rail letter and layer pairings are also a different action there; 59 of them change state at once (examples: BBS-GUARD: rail 'What happened (ACTIVITY)' = a, here 'Add'; BBS-ROUTES: rail 'What happened (ACTIVITY)' = a, here 'Add'; BBS-ROUTES: rail 'Waiting to send (OUTBOX)' = o, here 'Routing OFF \| Routing ON'; BBS-SETUP: rail 'Find a message (SEARCH)' = s, here 'Save'). | The rail is the click-and-learn map of the start screen (gale-web-screens.md:40 section 2 item 2: the key map is always visible); its letters are the gale-term start-screen keys (gale-term-mm-bbs-screens.md section 2). | none found |
| K2 | high | Rail letters that do nothing off the start screen | all screens with a rail ; apps/gale-web/src/keys.ts:113 | Across 50 screen and layer pairs the rail draws 993 letters that are bound to nothing on that screen (on average 20 per screen of the 9-28 letters drawn); pressed there the key does nothing and says nothing (frameKey returns none). Press q first, then the letter. | Same as K1. | none found |
| K8 | medium | One command shown in more than one place, under different keys | CALLS, DETAILS, FORMS, MAIN, MSG-INBOX, MSG-OUTBOX ; see json: duplicates | 46 screen and layer pairs show a command on the action bar and again on the rail or F-key bar; 15 of them under different keys. Examples: MSG-INBOX (operate): MSG-COMPOSE = rail c, F-key bar F2, action bar n; MSG-INBOX (station): MSG-COMPOSE = rail c, F-key bar F2, action bar n; MAIN (operate): MSG-COMPOSE = rail c, F-key bar F2, action bar c. On MAIN every letter is drawn twice, on the rail and on the action bar, and five are drawn a third time in the sentence under the title. | The rail and F-key bar are the frame (gale-web-screens.md:36-46 section 2 items 2 and 6); the action bar is the screen's own. | none found |
| K6 | medium | Start-screen letters with no mnemonic | MAIN (and the rail) ; apps/gale-web/src/screens/Main.tsx:132 | 14 of MAIN's 28 letters pass no mnemonic test: m (Received), z (Run a net), 0 (Duty and station log), 1 (Monthly station report), 2 (Plain chat), b (Answer by itself), l (Antenna tuner), k (Calls heard), w (Stations heard), v (Recordings), y (Modem receive log), n (Details), x (Settings), j (Keymasters and cards). Weak: i (This station), u (Pass traffic on), e (Parts asked for again), d (The scanner). | screens.ts comments say several are free letters picked for gale-term parity (v recordings, x settings, f forms, n details); the core spec lists only m p o c s a r b g u e for the start screen (gale-web-screens.md:53-54). | none found; the start-screen letters m p o c s a r b g u e come from the core spec (gale-term-mm-bbs-screens.md section 2), not a standard |
| K5 | high | Two actions differ only in letter case, and the pair is unrelated | MAIN, MSG-VIEW, RX-LOG, guide ; apps/gale-web/src/screens/Main.tsx:146, apps/gale-web/src/screens/msg/View.tsx:304, apps/gale-web/src/screens/msg/View.tsx:299, apps/gale-web/src/screens/rxlog/RxLog.tsx:214 | MAIN: t 'Practice traffic' / T 'Trim off \| Trim the scan'; MSG-VIEW: e 'Export' / E 'Correct'; MSG-VIEW: t 'Tag' / T 'Send again'; RX-LOG: s 'Stream' / S 'Stop'; guide: n 'Next step' / N 'New conversation'. With Caps Lock on, one does the other's job. screens.ts says no two start-screen keys differ only in case; MAIN has t (TRAINING) and T (trim the scan). | MAIN t: Practice traffic (TRAINING): Practice traffic: a practice store of made-up traffic where nothing goes on the air. Turn it on or off, or start the practice over. \| MAIN T: <dynamic: trim.help>; MSG-VIEW e: The core writes it to the station's export folder, at once. \| MSG-VIEW E: Type a corrected copy. The message as received is kept.; MSG-VIEW t: Set or clear the operator tag (one line). \| MSG-VIEW T: Send it again (RETRANSMIT): pick the values, then one question (press y). Traffic.; RX-LOG s: Show one radio or one of its streams; again for the next, round to all. \| RX-LOG S: Stop playing.; guide n: <dynamic: `The next first-start step: ${nextTitle}.`> \| guide N: Start a new conversation: forget the answers so far and ask a fresh question. | none found |
| K3 | medium | 4 F-keys require Station setup | all screens ; apps/gale-web/src/screens.ts:154, apps/gale-web/src/screens.ts:156, apps/gale-web/src/screens.ts:157, apps/gale-web/src/screens.ts:160 | F-keys F4, F6, F7, F9 are drawn only in the Station layer. Pressed in Operate each says 'is under Station setup: press F8 first' (frame/guards.ts fkeyCommand; screens.ts fkeyBar). HELP lists 'On every screen' F-keys by the layer in view. F8 changes its own label by layer, F1 is the guide and Shift+F1 is HELP. | The layers keep Operate to inbox, read, compose, send, outbox and status (screens.ts header; gale-web-screens.md section 8). | none found |
| K10 | medium | Keys that work but are not drawn on the action bar | BBS-SETUP, MSG-INBOX ; apps/gale-web/src/screens/bbs/BbsSetup.tsx:124, apps/gale-web/src/screens/msg/Inbox.tsx:112, apps/gale-web/src/screens/msg/Inbox.tsx:113, apps/gale-web/src/screens/msg/Inbox.tsx:114 | BBS-SETUP   'Flip'; MSG-INBOX M 'Mine only'; MSG-INBOX D 'Hide confirmed delivery'; MSG-INBOX P 'Show done' | Filters and toggles kept off the bar to keep it short (screens/msg/keys.ts: bar false); the help line shows them on hover only. | none found |
| K7 | low | Action keys on other screens with no mnemonic | see list ; apps/gale-web/src/screens/Compose.tsx:681, apps/gale-web/src/screens/Compose.tsx:682, apps/gale-web/src/screens/Compose.tsx:686, apps/gale-web/src/screens/Compose.tsx:689 | MSG-COMPOSE y 'Leave, drop it'; MSG-COMPOSE n 'Stay'; MSG-COMPOSE Ctrl+V 'Paste copied'; MSG-COMPOSE Alt+p 'Urgency'; DEV-CONFIRM X 'Mark all done'; BBS-ROUTES - 'Up'; DUTY o 'On duty'; FORMS R 'Put back'; FORMS j 'Keymasters'; guide R 'Put back as built'; KEYS x 'Refuse'; MSG-INBOX k 'Got it (QSL)'; MSG-INBOX x 'Done (PROCESSED)'; MSG-INBOX P 'Show done'; MONTHLY g 'Read report'; MSG-OUTBOX x 'Cancel'; MSG-OUTBOX R 'Send again'; MSG-PENDING x 'Done'; MSG-VIEW k 'Got it (QSL)'; MSG-VIEW x 'Done'; MSG-VIEW T 'Send again'; NET i 'Check in'; NET x 'Close net'; DETAILS k 'Calls'; DETAILS w 'Stations'; SETTINGS n 'Schedule'; CALLS x 'All stations'; RADIO a 'Pick a level'; RADIO ] 'Level up'; RADIO [ 'Level down'; BOOK t 'Address'; BOOK r 'End link'; BOOK t 'Add heard' | Each is an action of its screen; the label says what. | none found for the keys; terms: QSL (ACP 131(F) PDF p.35), Cancel (ACP 127(G) para 424 PDF p.74) |
| K9 | low | Esc means Back, Close, Stay or Close, not saved depending on the screen | many | 'back' on 27 screens; 'close \| back' on 9 screens; 'close' on 8 screens; 'back a page' on 1 screens; 'back a page \| back' on 1 screens; 'back to nets \| back' on 1 screens; 'check, leave the field; again: back' on 1 screens; 'close, not saved' on 1 screens; 'done' on 1 screens; 'stay' on 1 screens | A box closes first, then the screen goes back (gale-web-screens.md:57; keys.ts escClosesBox). | none found |
| K4 | low | Two letter keys are global, which the rule gives to the screen: q and ? | all screens ; apps/gale-web/src/keys.ts:111, apps/gale-web/src/keys.ts:110 | keys.ts takes q (start screen) and ? (guide) on every screen when the screen's own action list does not bind them. Also y is the only yes in a question (confirm/protected.ts), and it is RX LOG's key on MAIN and 'Copy groups' on MSG-VIEW and 'Leave, drop it' on COMPOSE; keys.ts QUESTION_SETTLE_MS exists because of that clash. | q and ? are the escape routes a new operator needs; y is the keyboard-only yes of the safety rule (gale-web-screens.md section 4). | none found |
| K11 | low | The same action has different keys on different screens | many | done: Escape on CALLS, x on MSG-INBOX/MSG-PENDING/MSG-VIEW; export: X on BOOK, e on MSG-INBOX/MSG-OUTBOX/MSG-REPORTS/MSG-VIEW; import: Ctrl+Enter on BOOK, I on BOOK; release: l on MSG-OUTBOX, r on RADIO; schedule: n on SETTINGS, s on NET; send: Ctrl+Enter on MSG-COMPOSE, s on RESENDS; send again: R on MSG-OUTBOX, T on MSG-VIEW | Each screen's keys were chosen with its own gale-term view (gale-term-mm-bbs-screens.md). | none found |

### 3.1 Rail letters against screen actions that change state (K1)

| Screen | Layer | Key | Rail says | The screen's own action | Changes state | file:line |
|---|---|---|---|---|---|---|
| BBS-GUARD | station | a | What happened (ACTIVITY) | Add | yes | apps/gale-web/src/screens/bbs/BbsGuard.tsx:113 |
| BBS-ROUTES | station | a | What happened (ACTIVITY) | Add | yes | apps/gale-web/src/screens/bbs/BbsRoutes.tsx:181 |
| BBS-ROUTES | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/bbs/BbsRoutes.tsx:193 |
| BBS-ROUTES | station | o | Waiting to send (OUTBOX) | Routing OFF \| Routing ON | yes | apps/gale-web/src/screens/bbs/BbsRoutes.tsx:190 |
| BBS-SETUP | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/bbs/BbsSetup.tsx:127 |
| BBS-SETUP | station | s | Find a message (SEARCH) | Save | yes | apps/gale-web/src/screens/bbs/BbsSetup.tsx:125 |
| BOOK | station | a | What happened (ACTIVITY) | Add | yes | apps/gale-web/src/screens/settings/Book.tsx:337 |
| BOOK | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/settings/Book.tsx:345 |
| BOOK | station | l | Antenna tuner (TUNER) | ALE call | yes | apps/gale-web/src/screens/settings/Book.tsx:342 |
| BOOK | station | r | Reports (REPORTS) | End link | yes | apps/gale-web/src/screens/settings/Book.tsx:343 |
| BOOK | station | t | Practice traffic (TRAINING) | Add heard | yes | apps/gale-web/src/screens/settings/Book.tsx:344 |
| BOOK | station | t | Practice traffic (TRAINING) | Address | no | apps/gale-web/src/screens/settings/Book.tsx:326 |
| CALLS | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/radio/Calls.tsx:86 |
| CALLS | station | s | Find a message (SEARCH) | Stations heard | no | apps/gale-web/src/screens/radio/Calls.tsx:83 |
| CALLS | station | x | Settings (SETTINGS) | All stations | no | apps/gale-web/src/screens/radio/Calls.tsx:85 |
| CAPTURES | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/radio/Captures.tsx:222 |
| CHANNELS | station | a | What happened (ACTIVITY) | Add | yes | apps/gale-web/src/screens/channels/Channels.tsx:187 |
| CHANNELS | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/channels/Channels.tsx:191 |
| CHANNELS | station | r | Reports (REPORTS) | Reload | yes | apps/gale-web/src/screens/channels/Channels.tsx:190 |
| CHAT | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/chat/Chat.tsx:67 |
| DETAILS | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/parity/Details.tsx:44 |
| DUTY | station | a | What happened (ACTIVITY) | Add log entry | yes | apps/gale-web/src/screens/duty/Duty.tsx:106 |
| DUTY | station | f | Forms (FORMS) | Off duty | yes | apps/gale-web/src/screens/duty/Duty.tsx:105 |
| DUTY | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/duty/Duty.tsx:107 |
| DUTY | station+operate | o | Waiting to send (OUTBOX) | On duty | yes | apps/gale-web/src/screens/duty/Duty.tsx:102 |
| FORMS | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/forms/Forms.tsx:99 |
| HEALTH | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/radio/Health.tsx:74 |
| HEARD | station | f | Forms (FORMS) | All stations \| Favourites only | no | apps/gale-web/src/screens/radio/Heard.tsx:72 |
| HEARD | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/radio/Heard.tsx:73 |
| KEYS | station | a | What happened (ACTIVITY) | Accept | yes | apps/gale-web/src/screens/keys/Keys.tsx:145 |
| KEYS | station | c | New message (COMPOSE) | Check a card | yes | apps/gale-web/src/screens/keys/Keys.tsx:147 |
| KEYS | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/keys/Keys.tsx:154 |
| KEYS | station | x | Settings (SETTINGS) | Refuse | yes | apps/gale-web/src/screens/keys/Keys.tsx:146 |
| MONTHLY | station | g | Calls we deliver for (GUARD LIST) | Read report | no | apps/gale-web/src/screens/msg/MonthlyReport.tsx:44 |
| MSG-ACTIVITY | station | c | New message (COMPOSE) | Clear view | no | apps/gale-web/src/screens/msg/Activity.tsx:176 |
| MSG-COMPOSE | station+operate | n | Details (DETAILS) | Stay | no | apps/gale-web/src/screens/Compose.tsx:682 |
| MSG-COMPOSE | station | y | Modem receive log (RX LOG) | Leave, drop it | no | apps/gale-web/src/screens/Compose.tsx:681 |
| MSG-INBOX | station | e | Parts asked for again (RESENDS) | Export | yes | apps/gale-web/src/screens/msg/Inbox.tsx:107 |
| MSG-INBOX | station | k | Calls heard (CALLS) | Got it (QSL) | yes | apps/gale-web/src/screens/msg/Inbox.tsx:102 |
| MSG-INBOX | station+operate | n | Details (DETAILS) | New | no | apps/gale-web/src/screens/msg/Inbox.tsx:110 |
| MSG-INBOX | station | r | Reports (REPORTS) | Reply | no | apps/gale-web/src/screens/msg/Inbox.tsx:109 |
| MSG-INBOX | station | u | Pass traffic on (ROUTING) | Undo | yes | apps/gale-web/src/screens/msg/Inbox.tsx:108 |
| MSG-INBOX | station | x | Settings (SETTINGS) | Done (PROCESSED) | yes | apps/gale-web/src/screens/msg/Inbox.tsx:106 |
| MSG-OUTBOX | station | e | Parts asked for again (RESENDS) | Export | yes | apps/gale-web/src/screens/msg/Outbox.tsx:133 |
| MSG-OUTBOX | station | h | Station health (HEALTH) | Hold | yes | apps/gale-web/src/screens/msg/Outbox.tsx:129 |
| MSG-OUTBOX | station | l | Antenna tuner (TUNER) | Release | yes | apps/gale-web/src/screens/msg/Outbox.tsx:130 |
| MSG-OUTBOX | station+operate | n | Details (DETAILS) | New | no | apps/gale-web/src/screens/msg/Outbox.tsx:134 |
| MSG-OUTBOX | station | x | Settings (SETTINGS) | Cancel | yes | apps/gale-web/src/screens/msg/Outbox.tsx:131 |
| MSG-PENDING | station | d | The scanner (RADIO) | Discard | yes | apps/gale-web/src/screens/msg/Pending.tsx:98 |
| MSG-PENDING | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/msg/Pending.tsx:103 |
| MSG-PENDING | station | u | Pass traffic on (ROUTING) | Undo | yes | apps/gale-web/src/screens/msg/Pending.tsx:102 |
| MSG-PENDING | station | x | Settings (SETTINGS) | Done | yes | apps/gale-web/src/screens/msg/Pending.tsx:95 |
| MSG-REPORTS | station | e | Parts asked for again (RESENDS) | Export | yes | apps/gale-web/src/screens/msg/Reports.tsx:162 |
| MSG-SEARCH | station | n | Details (DETAILS) | New search | no | apps/gale-web/src/screens/msg/Search.tsx:126 |
| MSG-VIEW | station | d | The scanner (RADIO) | Discard | yes | apps/gale-web/src/screens/msg/View.tsx:294 |
| MSG-VIEW | station | e | Parts asked for again (RESENDS) | Export | yes | apps/gale-web/src/screens/msg/View.tsx:296 |
| MSG-VIEW | station | k | Calls heard (CALLS) | Got it (QSL) | yes | apps/gale-web/src/screens/msg/View.tsx:290 |
| MSG-VIEW | station | r | Reports (REPORTS) | Reply | no | apps/gale-web/src/screens/msg/View.tsx:306 |
| MSG-VIEW | station | t | Practice traffic (TRAINING) | Tag | no | apps/gale-web/src/screens/msg/View.tsx:303 |
| MSG-VIEW | station | u | Pass traffic on (ROUTING) | Undo | yes | apps/gale-web/src/screens/msg/View.tsx:297 |
| MSG-VIEW | station | x | Settings (SETTINGS) | Done | yes | apps/gale-web/src/screens/msg/View.tsx:293 |
| MSG-VIEW | station | y | Modem receive log (RX LOG) | Copy groups | no | apps/gale-web/src/screens/msg/View.tsx:298 |
| NET | station | a | What happened (ACTIVITY) | Open by hand | yes | apps/gale-web/src/screens/net/Net.tsx:207 |
| NET | station+operate | c | New message (COMPOSE) | Call missing | yes | apps/gale-web/src/screens/net/Net.tsx:213 |
| NET | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/net/Net.tsx:203 |
| NET | station+operate | i | This station (STATION) | Check in | yes | apps/gale-web/src/screens/net/Net.tsx:209 |
| NET | station+operate | o | Waiting to send (OUTBOX) | Check out | yes | apps/gale-web/src/screens/net/Net.tsx:210 |
| NET | station | s | Find a message (SEARCH) | Schedule | no | apps/gale-web/src/screens/net/Net.tsx:208 |
| NET | station | x | Settings (SETTINGS) | Close net | yes | apps/gale-web/src/screens/net/Net.tsx:215 |
| RADIO | station | a | What happened (ACTIVITY) | Pick a level | no | apps/gale-web/src/screens/radio/Radio.tsx:111 |
| RADIO | station | c | New message (COMPOSE) | Record | yes | apps/gale-web/src/screens/radio/Radio.tsx:166 |
| RADIO | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/radio/Radio.tsx:169 |
| RADIO | station | h | Station health (HEALTH) | Hold | yes | apps/gale-web/src/screens/radio/Radio.tsx:163 |
| RADIO | station | r | Reports (REPORTS) | Release | yes | apps/gale-web/src/screens/radio/Radio.tsx:165 |
| RESENDS | station | d | The scanner (RADIO) | Drop | yes | apps/gale-web/src/screens/resends/Resends.tsx:150 |
| RESENDS | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/resends/Resends.tsx:166 |
| RESENDS | station | s | Find a message (SEARCH) | Send | yes | apps/gale-web/src/screens/resends/Resends.tsx:137 |
| RESENDS | station | w | Stations heard (HEARD) | When: now \| When: net slot | no | apps/gale-web/src/screens/resends/Resends.tsx:158 |
| RX-LOG | station | c | New message (COMPOSE) | Clear filters | no | apps/gale-web/src/screens/rxlog/RxLog.tsx:221 |
| RX-LOG | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/rxlog/RxLog.tsx:222 |
| RX-LOG | station | r | Reports (REPORTS) | Result | no | apps/gale-web/src/screens/rxlog/RxLog.tsx:220 |
| RX-LOG | station | s | Find a message (SEARCH) | Stream | no | apps/gale-web/src/screens/rxlog/RxLog.tsx:219 |
| SCHEDULE | station | a | What happened (ACTIVITY) | Add | yes | apps/gale-web/src/screens/settings/Schedule.tsx:144 |
| SCHEDULE | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/settings/Schedule.tsx:147 |
| SETTINGS | station | a | What happened (ACTIVITY) | ALE answers OFF \| ALE answers ON | yes | apps/gale-web/src/screens/parity/Settings.tsx:293 |
| SETTINGS | station | b | Answer by itself (MACHINE MODE) | Book | no | apps/gale-web/src/screens/parity/Settings.tsx:301 |
| SETTINGS | station | c | New message (COMPOSE) | Channels | no | apps/gale-web/src/screens/parity/Settings.tsx:300 |
| SETTINGS | station | e | Parts asked for again (RESENDS) | Radio silence OFF \| Radio silence ON | yes | apps/gale-web/src/screens/parity/Settings.tsx:296 |
| SETTINGS | station | f | Forms (FORMS) | ALE follow-on replies OFF \| ALE follow-on replies ON | yes | apps/gale-web/src/screens/parity/Settings.tsx:294 |
| SETTINGS | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/parity/Settings.tsx:303 |
| SETTINGS | station | n | Details (DETAILS) | Schedule | no | apps/gale-web/src/screens/parity/Settings.tsx:299 |
| SETTINGS | station | p | Needs action (PENDING) | Steps | no | apps/gale-web/src/screens/parity/Settings.tsx:302 |
| SETTINGS | station | r | Reports (REPORTS) | Reset | yes | apps/gale-web/src/screens/parity/Settings.tsx:290 |
| SETTINGS | station | s | Find a message (SEARCH) | Services | yes | apps/gale-web/src/screens/parity/Settings.tsx:292 |
| STATION | station | a | What happened (ACTIVITY) | Service call | yes | apps/gale-web/src/screens/Station.tsx:139 |
| STATION | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/Station.tsx:140 |
| STEPS | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/steps/Steps.tsx:183 |
| STEPS | station | r | Reports (REPORTS) | Run test | yes | apps/gale-web/src/screens/steps/Steps.tsx:182 |
| STEPS | station | v | Recordings (CAPTURES) | Service | no | apps/gale-web/src/screens/steps/Steps.tsx:181 |
| TRAINING | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/training/Training.tsx:54 |
| TUNER | station | 1 | Monthly station report (MONTHLY) | Antenna 1 | yes | apps/gale-web/src/screens/tuner/Tuner.tsx:184 |
| TUNER | station | 2 | Plain chat (CHAT) | Antenna 2 | yes | apps/gale-web/src/screens/tuner/Tuner.tsx:185 |
| TUNER | station | b | Answer by itself (MACHINE MODE) | Bypass | yes | apps/gale-web/src/screens/tuner/Tuner.tsx:183 |
| TUNER | station | f | Forms (FORMS) | Full tune | yes | apps/gale-web/src/screens/tuner/Tuner.tsx:177 |
| TUNER | station | g | Calls we deliver for (GUARD LIST) | Ask again \| Read again | no | apps/gale-web/src/screens/tuner/Tuner.tsx:170 |
| TUNER | station | m | Received (INBOX) | Memory tune | yes | apps/gale-web/src/screens/tuner/Tuner.tsx:176 |
| TUNER | station | r | Reports (REPORTS) | Recall | yes | apps/gale-web/src/screens/tuner/Tuner.tsx:182 |
| TUNER | station | s | Find a message (SEARCH) | Store | yes | apps/gale-web/src/screens/tuner/Tuner.tsx:186 |
| TUNER | station | t | Practice traffic (TRAINING) | Tune (a transmit) | yes | apps/gale-web/src/screens/tuner/Tuner.tsx:187 |
| guide | station | a | What happened (ACTIVITY) | AUXFOG 1.1 | no | apps/gale-web/src/screens/guide/Guide.tsx:354 |
| guide | station | f | Forms (FORMS) | NIFOG 2.02 | no | apps/gale-web/src/screens/guide/Guide.tsx:353 |
| guide | station+operate | n | Details (DETAILS) | Next step | no | apps/gale-web/src/screens/guide/Guide.tsx:363 |

### 3.2 Case pairs (K5)

| Screen | Key | Lower | Upper | Related | file:line |
|---|---|---|---|---|---|
| MAIN | t | Practice traffic | Trim off \| Trim the scan | NO | apps/gale-web/src/screens/Main.tsx:146 |
| MSG-INBOX | k | Got it (QSL) | Got it + receipt | yes | apps/gale-web/src/screens/msg/Inbox.tsx:105 |
| MSG-PENDING | d | Discard | Discard all | yes | apps/gale-web/src/screens/msg/Pending.tsx:99 |
| MSG-PENDING | x | Done | All done | yes | apps/gale-web/src/screens/msg/Pending.tsx:96 |
| MSG-VIEW | e | Export | Correct | NO | apps/gale-web/src/screens/msg/View.tsx:304 |
| MSG-VIEW | k | Got it (QSL) | Got it + receipt | yes | apps/gale-web/src/screens/msg/View.tsx:292 |
| MSG-VIEW | t | Tag | Send again | NO | apps/gale-web/src/screens/msg/View.tsx:299 |
| NET | c | Call missing | Call full roster | yes | apps/gale-web/src/screens/net/Net.tsx:214 |
| RADIO | h | Hold | Hold a window | yes | apps/gale-web/src/screens/radio/Radio.tsx:164 |
| RX-LOG | s | Stream | Stop | NO | apps/gale-web/src/screens/rxlog/RxLog.tsx:214 |
| guide | n | Next step | New conversation | NO | apps/gale-web/src/screens/guide/Guide.tsx:359 |

### 3.3 One command, several places (K8)

| Screen | Layer | Command | Shown as |
|---|---|---|---|
| MAIN | operate | MSG-COMPOSE | rail c, F-key bar F2, action bar c |
| MAIN | operate | MSG-INBOX | rail m, F-key bar F3, action bar m |
| MAIN | operate | MSG-OUTBOX | rail o, F-key bar F5, action bar o |
| MAIN | station | BBS-ROUTES | rail u, F-key bar F9, action bar u |
| MAIN | station | MSG-ACTIVITY | rail a, F-key bar F7, action bar a |
| MAIN | station | MSG-COMPOSE | rail c, F-key bar F2, action bar c |
| MAIN | station | MSG-INBOX | rail m, F-key bar F3, action bar m |
| MAIN | station | MSG-OUTBOX | rail o, F-key bar F5, action bar o |
| MAIN | station | MSG-PENDING | rail p, F-key bar F4, action bar p |
| MAIN | station | MSG-SEARCH | rail s, F-key bar F6, action bar s |
| MSG-INBOX | operate | MSG-COMPOSE | rail c, F-key bar F2, action bar n |
| MSG-INBOX | station | MSG-COMPOSE | rail c, F-key bar F2, action bar n |
| MSG-OUTBOX | operate | MSG-COMPOSE | rail c, F-key bar F2, action bar n |
| MSG-OUTBOX | station | MSG-COMPOSE | rail c, F-key bar F2, action bar n |
| CALLS | station | HEARD | rail w, action bar s |
| DETAILS | station | CALLS | rail k, action bar k |
| DETAILS | station | HEALTH | rail h, action bar h |
| DETAILS | station | HEARD | rail w, action bar w |
| FORMS | station | KEYS | rail j, action bar j |
| MAIN | operate | CHAT | rail 2, action bar 2 |
| MAIN | operate | DETAILS | rail n, action bar n |
| MAIN | operate | DUTY | rail 0, action bar 0 |
| MAIN | operate | MONTHLY | rail 1, action bar 1 |
| MAIN | operate | NET | rail z, action bar z |
| MAIN | operate | STATION | rail i, action bar i |
| MAIN | station | BBS-GUARD | rail g, action bar g |
| MAIN | station | BBS-SETUP | rail b, action bar b |
| MAIN | station | CALLS | rail k, action bar k |
| MAIN | station | CAPTURES | rail v, action bar v |
| MAIN | station | CHAT | rail 2, action bar 2 |
| MAIN | station | DETAILS | rail n, action bar n |
| MAIN | station | DUTY | rail 0, action bar 0 |
| MAIN | station | FORMS | rail f, action bar f |
| MAIN | station | HEALTH | rail h, action bar h |
| MAIN | station | HEARD | rail w, action bar w |
| MAIN | station | KEYS | rail j, action bar j |
| MAIN | station | MONTHLY | rail 1, action bar 1 |
| MAIN | station | MSG-REPORTS | rail r, action bar r |
| MAIN | station | NET | rail z, action bar z |
| MAIN | station | RADIO | rail d, action bar d |
| MAIN | station | RESENDS | rail e, action bar e |
| MAIN | station | RX-LOG | rail y, action bar y |
| MAIN | station | SETTINGS | rail x, action bar x |
| MAIN | station | STATION | rail i, action bar i |
| MAIN | station | TRAINING | rail t, action bar t |
| MAIN | station | TUNER | rail l, action bar l |

### 3.4 Letters whose meaning changes between screens

| Key | Meanings (screens) |
|---|---|
|   | flip: BBS-SETUP; off / on: SETTINGS |
| / | days: MSG-REPORTS; events of: MSG-ACTIVITY; fields: MSG-SEARCH; find: MSG-INBOX/MSG-OUTBOX/SETTINGS; station: CALLS |
| 1 | MAIN opens monthly station report: MAIN; antenna 1: TUNER |
| 2 | MAIN opens plain chat: MAIN; antenna 2: TUNER |
| A | play: CAPTURES/RX-LOG; send all: RESENDS |
| D | discard all: MSG-PENDING; hide confirmed delivery: MSG-INBOX |
| E | correct: MSG-VIEW; edit page: guide; edit template: FORMS |
| I | import: BOOK; install cipher: KEYS |
| P | purge: BBS-SETUP; show done: MSG-INBOX |
| R | put back: FORMS; put back as built: guide; re-run: BBS-ROUTES; remove cipher: KEYS; send again: MSG-OUTBOX; start the practice over: TRAINING |
| T | send again: MSG-VIEW; transmit: DEV-CONFIRM; trim off \| trim: RADIO |
| X | all done: MSG-PENDING; export: BOOK; mark all done: DEV-CONFIRM |
| a | MAIN opens what happened: MAIN; accept: KEYS; add: BBS-GUARD/BBS-ROUTES/BOOK/CHANNELS/SCHEDULE; add log entry: DUTY; ale answers off \| ale answers on: SETTINGS; auxfog 1.1: guide; open by hand: NET; pick a level: RADIO; service call: STATION |
| b | MAIN opens answer by itself: MAIN; book: SETTINGS; bypass: TUNER |
| c | MAIN opens new message: MAIN; call missing: NET; channels: SETTINGS; check a card: KEYS; clear filters: RX-LOG; clear view: MSG-ACTIVITY; record: RADIO |
| d | MAIN opens the scanner: MAIN; discard: MSG-PENDING/MSG-VIEW; drop: RESENDS |
| e | MAIN opens parts asked for again: MAIN; export: MSG-INBOX/MSG-OUTBOX/MSG-REPORTS/MSG-VIEW; radio silence off \| radio silence on: SETTINGS |
| f | MAIN opens forms: MAIN; ale follow-on replies off \| ale follow-on replies on: SETTINGS; all stations \| favourites only: HEARD; full tune: TUNER; nifog 2.02: guide; off duty: DUTY |
| g | MAIN opens calls we deliver for: MAIN; ask again \| read again: TUNER; read again: BBS-GUARD/BBS-ROUTES/BBS-SETUP/BOOK/CALLS/CAPTURES/CHANNELS/CHAT/DETAILS/DUTY/FORMS/HEALTH/HEARD/KEYS/MSG-PENDING/NET/RADIO/RESENDS/RX-LOG/SCHEDULE/SETTINGS/STATION/STEPS/TRAINING; read report: MONTHLY |
| h | MAIN opens station health: MAIN; health: DETAILS; hold: MSG-OUTBOX/RADIO |
| i | MAIN opens this station: MAIN; check in: NET |
| j | MAIN opens keymasters and cards: MAIN; keymasters: FORMS |
| k | MAIN opens calls heard: MAIN; calls: DETAILS; got it: MSG-INBOX/MSG-VIEW |
| l | MAIN opens antenna tuner: MAIN; ale call: BOOK; release: MSG-OUTBOX |
| m | MAIN opens received: MAIN; memory tune: TUNER |
| n | MAIN opens details: MAIN; new: MSG-INBOX/MSG-OUTBOX; new search: MSG-SEARCH; next step: guide; schedule: SETTINGS; stay: MSG-COMPOSE |
| o | MAIN opens waiting to send: MAIN; check out: NET; on duty: DUTY; routing off \| routing on: BBS-ROUTES |
| p | MAIN opens needs action: MAIN; steps: SETTINGS |
| r | MAIN opens reports: MAIN; end link: BOOK; recall: TUNER; release: RADIO; reload: CHANNELS; reply: MSG-INBOX/MSG-VIEW; reset: SETTINGS; result: RX-LOG; run test: STEPS |
| s | MAIN opens find a message: MAIN; save: BBS-SETUP; schedule: NET; send: RESENDS; services: SETTINGS; stations heard: CALLS; store: TUNER; stream: RX-LOG |
| t | MAIN opens practice traffic: MAIN; add heard: BOOK; address: BOOK; leave practice traffic \| enter practice traffic: TRAINING; tag: MSG-VIEW; tune: TUNER |
| u | MAIN opens pass traffic on: MAIN; undo: BBS-ROUTES/MSG-INBOX/MSG-PENDING/MSG-VIEW |
| v | MAIN opens recordings: MAIN; service: STEPS |
| w | MAIN opens stations heard: MAIN; stations: DETAILS; when: now \| when: net slot: RESENDS |
| x | MAIN opens settings: MAIN; all stations: CALLS; cancel: MSG-OUTBOX; close net: NET; done: MSG-INBOX/MSG-PENDING/MSG-VIEW; refuse: KEYS |
| y | MAIN opens modem receive log: MAIN; copy groups: MSG-VIEW; leave, drop it: MSG-COMPOSE |

### 3.5 Keys with no mnemonic, or a weak one

Rule: pass: a conventional key name (Enter, Esc, Delete, Tab, arrows, Page keys, Home, End, /, ?, F-keys); strong: the key is the first letter of the label's first word; ok: the first letter of a later word, or a digit that is in the label, or a Shift variant of a lowercase key whose action shares a word; weak: the letter is inside a word but is no word's first letter; none: otherwise. Words come from the label as drawn plus its code in brackets; stop words (a, the, of, to, by, for, and, ...) are ignored.

| Screen | Key | Action | Level | Why | file:line |
|---|---|---|---|---|---|
| MAIN | m | Received | none | only the first letter of 'MSG' in the internal screen id MSG-INBOX, which the operator does not see | apps/gale-web/src/screens/Main.tsx:132 |
| MAIN | z | Run a net | none | no word of the label starts with or holds 'z' | apps/gale-web/src/screens/Main.tsx:132 |
| MAIN | 0 | Duty and station log | none | a digit with no digit in the label | apps/gale-web/src/screens/Main.tsx:132 |
| MAIN | 1 | Monthly station report | none | a digit with no digit in the label | apps/gale-web/src/screens/Main.tsx:132 |
| MAIN | 2 | Plain chat | none | a digit with no digit in the label | apps/gale-web/src/screens/Main.tsx:132 |
| MAIN | b | Answer by itself | none | only the first letter of 'BBS' in the internal screen id BBS-SETUP, which the operator does not see | apps/gale-web/src/screens/Main.tsx:132 |
| MAIN | l | Antenna tuner | none | no word of the label starts with or holds 'l' | apps/gale-web/src/screens/Main.tsx:132 |
| MAIN | k | Calls heard | none | no word of the label starts with or holds 'k' | apps/gale-web/src/screens/Main.tsx:132 |
| MAIN | w | Stations heard | none | no word of the label starts with or holds 'w' | apps/gale-web/src/screens/Main.tsx:132 |
| MAIN | v | Recordings | none | no word of the label starts with or holds 'v' | apps/gale-web/src/screens/Main.tsx:132 |
| MAIN | y | Modem receive log | none | no word of the label starts with or holds 'y' | apps/gale-web/src/screens/Main.tsx:132 |
| MAIN | n | Details | none | no word of the label starts with or holds 'n' | apps/gale-web/src/screens/Main.tsx:132 |
| MAIN | x | Settings | none | no word of the label starts with or holds 'x' | apps/gale-web/src/screens/Main.tsx:132 |
| MAIN | j | Keymasters and cards | none | no word of the label starts with or holds 'j' | apps/gale-web/src/screens/Main.tsx:132 |
| MSG-COMPOSE | y | Leave, drop it | none | no word of the label starts with or holds 'y' | apps/gale-web/src/screens/Compose.tsx:681 |
| MSG-COMPOSE | n | Stay | none | no word of the label starts with or holds 'n' | apps/gale-web/src/screens/Compose.tsx:682 |
| MSG-COMPOSE | Ctrl+Shift+V | Paste copied | none | no word of the label starts with or holds 'V' | apps/gale-web/src/screens/Compose.tsx:686 |
| MSG-COMPOSE | Alt+P | Urgency | none | no word of the label starts with or holds 'p' | apps/gale-web/src/screens/Compose.tsx:689 |
| DEV-CONFIRM | X | Mark all done | none | no word of the label starts with or holds 'X' | apps/gale-web/src/screens/DevConfirm.tsx:15 |
| BBS-ROUTES | - | Up | none | no word of the label starts with or holds '-' | apps/gale-web/src/screens/bbs/BbsRoutes.tsx:184 |
| DUTY | o | On duty | none | no word of the label starts with or holds 'o' | apps/gale-web/src/screens/duty/Duty.tsx:102 |
| FORMS | R | Put back | none | no word of the label starts with or holds 'R' | apps/gale-web/src/screens/forms/Forms.tsx:97 |
| FORMS | j | Keymasters | none | no word of the label starts with or holds 'j' | apps/gale-web/src/screens/forms/Forms.tsx:98 |
| guide | R | Put back as built | none | no word of the label starts with or holds 'R' | apps/gale-web/src/screens/guide/Guide.tsx:366 |
| KEYS | x | Refuse | none | no word of the label starts with or holds 'x' | apps/gale-web/src/screens/keys/Keys.tsx:146 |
| MSG-INBOX | k | Got it (QSL) | none | no word of the label starts with or holds 'k' | apps/gale-web/src/screens/msg/Inbox.tsx:102 |
| MSG-INBOX | x | Done (PROCESSED) | none | no word of the label starts with or holds 'x' | apps/gale-web/src/screens/msg/Inbox.tsx:106 |
| MSG-INBOX | P | Show done | none | no word of the label starts with or holds 'P' | apps/gale-web/src/screens/msg/Inbox.tsx:114 |
| MONTHLY | g | Read report | none | no word of the label starts with or holds 'g' | apps/gale-web/src/screens/msg/MonthlyReport.tsx:44 |
| MSG-OUTBOX | x | Cancel | none | no word of the label starts with or holds 'x' | apps/gale-web/src/screens/msg/Outbox.tsx:131 |
| MSG-OUTBOX | R | Send again | none | no word of the label starts with or holds 'R' | apps/gale-web/src/screens/msg/Outbox.tsx:132 |
| MSG-PENDING | x | Done | none | no word of the label starts with or holds 'x' | apps/gale-web/src/screens/msg/Pending.tsx:95 |
| MSG-VIEW | k | Got it (QSL) | none | no word of the label starts with or holds 'k' | apps/gale-web/src/screens/msg/View.tsx:290 |
| MSG-VIEW | x | Done | none | no word of the label starts with or holds 'x' | apps/gale-web/src/screens/msg/View.tsx:293 |
| MSG-VIEW | T | Send again | none | no word of the label starts with or holds 'T' | apps/gale-web/src/screens/msg/View.tsx:299 |
| NET | i | Check in | none | no word of the label starts with or holds 'i' | apps/gale-web/src/screens/net/Net.tsx:209 |
| NET | x | Close net | none | no word of the label starts with or holds 'x' | apps/gale-web/src/screens/net/Net.tsx:215 |
| DETAILS | k | Calls | none | no word of the label starts with or holds 'k' | apps/gale-web/src/screens/parity/Details.tsx:41 |
| DETAILS | w | Stations | none | no word of the label starts with or holds 'w' | apps/gale-web/src/screens/parity/Details.tsx:42 |
| SETTINGS | n | Schedule | none | no word of the label starts with or holds 'n' | apps/gale-web/src/screens/parity/Settings.tsx:299 |
| CALLS | x | All stations | none | no word of the label starts with or holds 'x' | apps/gale-web/src/screens/radio/Calls.tsx:85 |
| RADIO | a | Pick a level | none | no word of the label starts with or holds 'a' | apps/gale-web/src/screens/radio/Radio.tsx:111 |
| RADIO | ] | Level up | none | no word of the label starts with or holds ']' | apps/gale-web/src/screens/radio/Radio.tsx:112 |
| RADIO | [ | Level down | none | no word of the label starts with or holds '[' | apps/gale-web/src/screens/radio/Radio.tsx:113 |
| BOOK | t | Address | none | no word of the label starts with or holds 't' | apps/gale-web/src/screens/settings/Book.tsx:326 |
| BOOK | r | End link | none | no word of the label starts with or holds 'r' | apps/gale-web/src/screens/settings/Book.tsx:343 |
| BOOK | t | Add heard | none | no word of the label starts with or holds 't' | apps/gale-web/src/screens/settings/Book.tsx:344 |
| MAIN | i | This station | weak | 'i' is inside 'station' | apps/gale-web/src/screens/Main.tsx:132 |
| MAIN | u | Pass traffic on | weak | 'u' is inside 'ROUTING' | apps/gale-web/src/screens/Main.tsx:132 |
| MAIN | e | Parts asked for again | weak | 'e' is inside 'asked' | apps/gale-web/src/screens/Main.tsx:132 |
| MAIN | d | The scanner | weak | 'd' is inside 'RADIO' | apps/gale-web/src/screens/Main.tsx:132 |
| MSG-COMPOSE | Alt+R | Procedure | weak | 'r' is inside 'Procedure' | apps/gale-web/src/screens/Compose.tsx:688 |
| (unrouted: Placeholder) | q | Start | weak | q is the usual quit key; the label says Start | apps/gale-web/src/screens/Placeholder.tsx:13 |
| STATION | a | Service call | weak | 'a' is inside 'call' | apps/gale-web/src/screens/Station.tsx:139 |
| STATION | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/Station.tsx:140 |
| BBS-GUARD | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/bbs/BbsGuard.tsx:117 |
| BBS-GUARD | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/bbs/BbsGuard.tsx:128 |
| BBS-ROUTES | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/bbs/BbsRoutes.tsx:193 |
| BBS-SETUP | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/bbs/BbsSetup.tsx:127 |
| CHANNELS | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/channels/Channels.tsx:191 |
| CHAT | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/chat/Chat.tsx:67 |
| DUTY | f | Off duty | weak | 'f' is inside 'Off' | apps/gale-web/src/screens/duty/Duty.tsx:105 |
| DUTY | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/duty/Duty.tsx:107 |
| FORMS | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/forms/Forms.tsx:99 |
| guide | f | NIFOG 2.02 | weak | 'f' is inside 'NIFOG' | apps/gale-web/src/screens/guide/Guide.tsx:353 |
| guide | q | Start | weak | q is the usual quit key; the label says Start | apps/gale-web/src/screens/guide/Guide.tsx:372 |
| KEYS | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/keys/Keys.tsx:154 |
| MSG-OUTBOX | l | Release | weak | 'l' is inside 'Release' | apps/gale-web/src/screens/msg/Outbox.tsx:130 |
| MSG-PENDING | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/msg/Pending.tsx:103 |
| MSG-VIEW | y | Copy groups | weak | 'y' is inside 'Copy' | apps/gale-web/src/screens/msg/View.tsx:298 |
| MSG-VIEW | E | Correct | weak | 'E' is inside 'Correct' | apps/gale-web/src/screens/msg/View.tsx:304 |
| NET | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/net/Net.tsx:203 |
| NET | a | Open by hand | weak | 'a' is inside 'hand' | apps/gale-web/src/screens/net/Net.tsx:207 |
| NET | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/net/Net.tsx:216 |
| DETAILS | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/parity/Details.tsx:44 |
| SETTINGS | e | Radio silence OFF \| Radio silence ON | weak | 'e' is inside 'silence' | apps/gale-web/src/screens/parity/Settings.tsx:296 |
| SETTINGS | p | Steps | weak | 'p' is inside 'Steps' | apps/gale-web/src/screens/parity/Settings.tsx:302 |
| SETTINGS | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/parity/Settings.tsx:303 |
| CALLS | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/radio/Calls.tsx:86 |
| CAPTURES | A | Play | weak | 'A' is inside 'Play' | apps/gale-web/src/screens/radio/Captures.tsx:220 |
| CAPTURES | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/radio/Captures.tsx:222 |
| HEALTH | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/radio/Health.tsx:74 |
| HEARD | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/radio/Heard.tsx:73 |
| RADIO | c | Record | weak | 'c' is inside 'Record' | apps/gale-web/src/screens/radio/Radio.tsx:166 |
| RADIO | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/radio/Radio.tsx:169 |
| RADIO | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/radio/Radio.tsx:172 |
| RESENDS | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/resends/Resends.tsx:166 |
| RX-LOG | A | Play | weak | 'A' is inside 'Play' | apps/gale-web/src/screens/rxlog/RxLog.tsx:213 |
| RX-LOG | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/rxlog/RxLog.tsx:222 |
| BOOK | X | Export | weak | 'X' is inside 'Export' | apps/gale-web/src/screens/settings/Book.tsx:340 |
| BOOK | l | ALE call | weak | 'l' is inside 'ALE' | apps/gale-web/src/screens/settings/Book.tsx:342 |
| BOOK | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/settings/Book.tsx:345 |
| SCHEDULE | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/settings/Schedule.tsx:147 |
| STEPS | v | Service | weak | 'v' is inside 'Service' | apps/gale-web/src/screens/steps/Steps.tsx:181 |
| STEPS | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/steps/Steps.tsx:183 |
| TRAINING | R | Start the practice over | weak | 'R' is inside 'Start' | apps/gale-web/src/screens/training/Training.tsx:51 |
| TRAINING | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/training/Training.tsx:54 |
| TUNER | g | Ask again \| Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/tuner/Tuner.tsx:170 |

## 4. Frame keys (every screen)

| Key | What it does | file:line |
|---|---|---|
| Ctrl+= / Ctrl++ | text bigger | apps/gale-web/src/keys.ts:86 |
| Ctrl+- | text smaller | apps/gale-web/src/keys.ts:87 |
| Ctrl+0 | text size as it was | apps/gale-web/src/keys.ts:88 |
| Shift+F1 | Keys and states (HELP) | apps/gale-web/src/keys.ts:91 |
| F1..F12 | frame F-key (the screen's own F-key, see the F-key bar) | apps/gale-web/src/keys.ts:92 |
| Ctrl+R/W/L/P/S/F | swallowed (browser keys), unless the screen binds it | apps/gale-web/src/keys.ts:95 |
| Esc | back one screen (in a field: leave the field; with a box open: close it) | apps/gale-web/src/keys.ts:109 |
| ? | the guide page for this screen | apps/gale-web/src/keys.ts:110 |
| q | the start screen (MAIN) | apps/gale-web/src/keys.ts:111 |
| screen letters (MAIN only) | open the screen the letter names | apps/gale-web/src/keys.ts:113 |

### F-key bar, operate layer

| F-key | Label | file:line |
|---|---|---|
| F1 | Guide | apps/gale-web/src/screens.ts:151 |
| F2 | New message | apps/gale-web/src/screens.ts:152 |
| F3 | Received | apps/gale-web/src/screens.ts:153 |
| F5 | Waiting to send | apps/gale-web/src/screens.ts:155 |
| F8 | Station setup | apps/gale-web/src/screens.ts:159 |
| F10 | Start | apps/gale-web/src/screens.ts:161 |
| F11 | EMCON | apps/gale-web/src/screens.ts:162 |
| F12 | Theme | apps/gale-web/src/screens.ts:163 |

### F-key bar, station layer

| F-key | Label | file:line |
|---|---|---|
| F1 | Guide | apps/gale-web/src/screens.ts:151 |
| F2 | New message | apps/gale-web/src/screens.ts:152 |
| F3 | Received | apps/gale-web/src/screens.ts:153 |
| F4 | Needs action | apps/gale-web/src/screens.ts:154 |
| F5 | Waiting to send | apps/gale-web/src/screens.ts:155 |
| F6 | Find | apps/gale-web/src/screens.ts:156 |
| F7 | What happened | apps/gale-web/src/screens.ts:157 |
| F8 | Back to operate | apps/gale-web/src/screens.ts:159 |
| F9 | Routing | apps/gale-web/src/screens.ts:160 |
| F10 | Start | apps/gale-web/src/screens.ts:161 |
| F11 | EMCON | apps/gale-web/src/screens.ts:162 |
| F12 | Theme | apps/gale-web/src/screens.ts:163 |

### Key rail, operate layer (drawn on every screen; a letter opens its screen on MAIN only)

| Rail key | Screen | Label |
|---|---|---|
| F10 | MAIN | Start (MAIN) |
| m | MSG-INBOX | Received (INBOX) |
| c | MSG-COMPOSE | New message (COMPOSE) |
| z | NET | Run a net (NET) |
| 0 | DUTY | Duty and station log (DUTY) |
| 1 | MONTHLY | Monthly station report (MONTHLY) |
| 2 | CHAT | Plain chat (CHAT) |
| o | MSG-OUTBOX | Waiting to send (OUTBOX) |
| i | STATION | This station (STATION) |
| n | DETAILS | Details (DETAILS) |

### Key rail, station layer (drawn on every screen; a letter opens its screen on MAIN only)

| Rail key | Screen | Label |
|---|---|---|
| F10 | MAIN | Start (MAIN) |
| m | MSG-INBOX | Received (INBOX) |
| c | MSG-COMPOSE | New message (COMPOSE) |
| z | NET | Run a net (NET) |
| 0 | DUTY | Duty and station log (DUTY) |
| 1 | MONTHLY | Monthly station report (MONTHLY) |
| 2 | CHAT | Plain chat (CHAT) |
| o | MSG-OUTBOX | Waiting to send (OUTBOX) |
| i | STATION | This station (STATION) |
| p | MSG-PENDING | Needs action (PENDING) |
| s | MSG-SEARCH | Find a message (SEARCH) |
| a | MSG-ACTIVITY | What happened (ACTIVITY) |
| r | MSG-REPORTS | Reports (REPORTS) |
| b | BBS-SETUP | Answer by itself (MACHINE MODE) |
| g | BBS-GUARD | Calls we deliver for (GUARD LIST) |
| u | BBS-ROUTES | Pass traffic on (ROUTING) |
| l | TUNER | Antenna tuner (TUNER) |
| e | RESENDS | Parts asked for again (RESENDS) |
| t | TRAINING | Practice traffic (TRAINING) |
| k | CALLS | Calls heard (CALLS) |
| w | HEARD | Stations heard (HEARD) |
| d | RADIO | The scanner (RADIO) |
| h | HEALTH | Station health (HEALTH) |
| v | CAPTURES | Recordings (CAPTURES) |
| y | RX-LOG | Modem receive log (RX LOG) |
| n | DETAILS | Details (DETAILS) |
| x | SETTINGS | Settings (SETTINGS) |
| None | SCHEDULE | Net schedule (SCHEDULE) |
| None | CHANNELS | Channels (CHANNELS) |
| None | BOOK | Station book (BOOK) |
| None | STEPS | Station steps (STEPS) |
| f | FORMS | Forms (FORMS) |
| j | KEYS | Keymasters and cards (KEYS) |

## 5. Bindings per screen

`Where shown` is what the script can see (action bar, body text); every action's help line shows on hover. `Key in spec list` = that key letter is in the core spec's list (gale-web-screens.md:53-54; the letter only, not the action); `Std` = standard basis. Layer: `op` Operate, `st` Station, `both` is on MAIN's letters.

### MAIN (Start (MAIN))

Layer: both. File: apps/gale-web/src/screens/Main.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| 0 | Duty and station log [op+st] |  | action bar: 0 Duty and station log | none (a digit with no digit in the label) | no | none found | apps/gale-web/src/screens/Main.tsx:132 |
| 1 | Monthly station report [op+st] |  | action bar: 1 Monthly station report | none (a digit with no digit in the label) | no | none found | apps/gale-web/src/screens/Main.tsx:132 |
| 2 | Plain chat [op+st] |  | action bar: 2 Plain chat | none (a digit with no digit in the label) | no | none found | apps/gale-web/src/screens/Main.tsx:132 |
| a | What happened [st] |  | action bar: a What happened | ok (first letter of 'ACTIVITY') | yes | none found | apps/gale-web/src/screens/Main.tsx:132 |
| b | Answer by itself [st] |  | action bar: b Answer by itself | none (only the first letter of 'BBS' in the internal screen id BBS-SETUP, which the operator does not see) | yes | none found | apps/gale-web/src/screens/Main.tsx:132 |
| c | New message [op+st] |  | action bar: c New message; body text apps/gale-web/src/screens/Main.tsx:274 | ok (first letter of 'COMPOSE') | yes | none found | apps/gale-web/src/screens/Main.tsx:132 |
| d | The scanner [st] |  | action bar: d The scanner | weak ('d' is inside 'RADIO') | no | none found | apps/gale-web/src/screens/Main.tsx:132 |
| e | Parts asked for again [st] |  | action bar: e Parts asked for again | weak ('e' is inside 'asked') | yes | none found | apps/gale-web/src/screens/Main.tsx:132 |
| f | Forms [st] |  | action bar: f Forms | strong (first letter of 'Forms') | no | none found | apps/gale-web/src/screens/Main.tsx:132 |
| g | Calls we deliver for [st] |  | action bar: g Calls we deliver for | ok (first letter of 'GUARD') | yes | none found | apps/gale-web/src/screens/Main.tsx:132 |
| h | Station health [st] |  | action bar: h Station health | ok (first letter of 'health') | no | none found | apps/gale-web/src/screens/Main.tsx:132 |
| i | This station [op+st] |  | action bar: i This station | weak ('i' is inside 'station') | no | none found | apps/gale-web/src/screens/Main.tsx:132 |
| j | Keymasters and cards [st] |  | action bar: j Keymasters and cards | none (no word of the label starts with or holds 'j') | no | none found | apps/gale-web/src/screens/Main.tsx:132 |
| k | Calls heard [st] |  | action bar: k Calls heard | none (no word of the label starts with or holds 'k') | no | none found | apps/gale-web/src/screens/Main.tsx:132 |
| l | Antenna tuner [st] |  | action bar: l Antenna tuner | none (no word of the label starts with or holds 'l') | no | none found | apps/gale-web/src/screens/Main.tsx:132 |
| m | Received [op+st] |  | action bar: m Received; body text apps/gale-web/src/screens/Main.tsx:274 | none (only the first letter of 'MSG' in the internal screen id MSG-INBOX, which the operator does not see) | yes | none found | apps/gale-web/src/screens/Main.tsx:132 |
| n | Details [op+st] |  | action bar: n Details; body text apps/gale-web/src/screens/Main.tsx:274 | none (no word of the label starts with or holds 'n') | no | none found | apps/gale-web/src/screens/Main.tsx:132 |
| o | Waiting to send [op+st] |  | action bar: o Waiting to send; body text apps/gale-web/src/screens/Main.tsx:274 | ok (first letter of 'OUTBOX') | yes | none found | apps/gale-web/src/screens/Main.tsx:132 |
| p | Needs action [st] |  | action bar: p Needs action | ok (first letter of 'PENDING') | yes | none found | apps/gale-web/src/screens/Main.tsx:132 |
| r | Reports [st] |  | action bar: r Reports | strong (first letter of 'Reports') | yes | none found | apps/gale-web/src/screens/Main.tsx:132 |
| s | Find a message [st] |  | action bar: s Find a message | ok (first letter of 'SEARCH') | yes | none found | apps/gale-web/src/screens/Main.tsx:132 |
| t | Practice traffic [st] |  | action bar: t Practice traffic | ok (first letter of 'traffic') | no | none found | apps/gale-web/src/screens/Main.tsx:132 |
| u | Pass traffic on [st] |  | action bar: u Pass traffic on | weak ('u' is inside 'ROUTING') | yes | none found | apps/gale-web/src/screens/Main.tsx:132 |
| v | Recordings [st] |  | action bar: v Recordings | none (no word of the label starts with or holds 'v') | no | none found | apps/gale-web/src/screens/Main.tsx:132 |
| w | Stations heard [st] |  | action bar: w Stations heard | none (no word of the label starts with or holds 'w') | no | none found | apps/gale-web/src/screens/Main.tsx:132 |
| x | Settings [st] |  | action bar: x Settings | none (no word of the label starts with or holds 'x') | no | none found | apps/gale-web/src/screens/Main.tsx:132 |
| y | Modem receive log [st] |  | action bar: y Modem receive log | none (no word of the label starts with or holds 'y') | no | none found | apps/gale-web/src/screens/Main.tsx:132 |
| z | Run a net [op+st] |  | action bar: z Run a net | none (no word of the label starts with or holds 'z') | no | none found | apps/gale-web/src/screens/Main.tsx:132 |
| ? | Guide [] |  | action bar: ? Guide | pass (conventional key name) | no | none found | apps/gale-web/src/screens/Main.tsx:142 |
| T | Trim off \| Trim the scan [] | yes | action bar: T Trim off \| Trim the scan | strong (first letter of 'Trim') | no | none found | apps/gale-web/src/screens/Main.tsx:146 |
| Escape | Close [] |  | action bar: Escape Close | pass (conventional key name) | no | none found | apps/gale-web/src/screens/Main.tsx:191 |
| Enter | Open in MSG-VIEW [] |  | action bar: Enter Open in MSG-VIEW | pass (conventional key name) | no | none found | apps/gale-web/src/screens/Main.tsx:192 |
| Up/Down | Pick a Received row [] |  | not drawn on the action bar | pass (conventional key name) | no | none found | apps/gale-web/src/screens/Main.tsx:195 |
| ArrowUp | Previous Received row [] |  | not drawn on the action bar | pass (conventional key name) | no | none found | apps/gale-web/src/screens/Main.tsx:196 |
| Enter | Details [] |  | not drawn on the action bar | pass (conventional key name) | no | none found | apps/gale-web/src/screens/Main.tsx:197 |

### (unrouted: Placeholder)

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/Placeholder.tsx:12 |
| q | Start |  | action bar: q Start | weak (q is the usual quit key; the label says Start) | no | none found | apps/gale-web/src/screens/Placeholder.tsx:13 |
| ? | Guide |  | action bar: ? Guide | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/Placeholder.tsx:14 |

### BBS-GUARD (Calls we deliver for (GUARD LIST))

Layer: station. File: apps/gale-web/src/screens/bbs/BbsGuard.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Esc | Close \| Back |  | action bar: Esc Close \| Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/bbs/BbsGuard.tsx:106 |
| Ctrl+Enter | Save | yes | action bar: Ctrl+Enter Save | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/bbs/BbsGuard.tsx:109 |
| a | Add | yes | action bar: a Add; body text apps/gale-web/src/screens/bbs/BbsGuard.tsx:5 | strong (first letter of 'Add') | no | none found | apps/gale-web/src/screens/bbs/BbsGuard.tsx:113 |
| Enter | Edit | yes | action bar: Enter Edit | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/bbs/BbsGuard.tsx:114 |
| Del | Remove | yes | action bar: Del Remove | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/bbs/BbsGuard.tsx:115 |
| Tab | Alias map |  | action bar: Tab Alias map | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/bbs/BbsGuard.tsx:116 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/bbs/BbsGuard.tsx:117 |
| a | Add | yes | action bar: a Add; body text apps/gale-web/src/screens/bbs/BbsGuard.tsx:5 | strong (first letter of 'Add') | no | none found | apps/gale-web/src/screens/bbs/BbsGuard.tsx:124 |
| Enter | Edit | yes | action bar: Enter Edit | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/bbs/BbsGuard.tsx:125 |
| Del | Remove | yes | action bar: Del Remove | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/bbs/BbsGuard.tsx:126 |
| Tab | Guard list |  | action bar: Tab Guard list | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/bbs/BbsGuard.tsx:127 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/bbs/BbsGuard.tsx:128 |

### BBS-ROUTES (Pass traffic on (ROUTING))

Layer: station. File: apps/gale-web/src/screens/bbs/BbsRoutes.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Esc | Close \| Back |  | action bar: Esc Close \| Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/bbs/BbsRoutes.tsx:176 |
| Ctrl+Enter | Save the rule \| Set it | yes | action bar: Ctrl+Enter Save the rule \| Set it | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/bbs/BbsRoutes.tsx:178 |
| a | Add | yes | action bar: a Add | strong (first letter of 'Add') | no | none found | apps/gale-web/src/screens/bbs/BbsRoutes.tsx:181 |
| Enter | Edit | yes | action bar: Enter Edit; body text apps/gale-web/src/screens/bbs/BbsRoutes.tsx:168 | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/bbs/BbsRoutes.tsx:182 |
| Del | Remove | yes | action bar: Del Remove | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/bbs/BbsRoutes.tsx:183 |
| - | Up | yes | action bar: - Up | none (no word of the label starts with or holds '-') | no | none found | apps/gale-web/src/screens/bbs/BbsRoutes.tsx:184 |
| + | Down | yes | action bar: + Down | pass (named key) | no | none found | apps/gale-web/src/screens/bbs/BbsRoutes.tsx:186 |
| u | Undo | yes | action bar: u Undo; named in help strings apps/gale-web/src/screens/msg/keys.ts:39,45,78 | strong (first letter of 'Undo') | no | none found | apps/gale-web/src/screens/bbs/BbsRoutes.tsx:188 |
| R | Re-run | yes | action bar: R Re-run | strong (first letter of 'Re') | yes | none found | apps/gale-web/src/screens/bbs/BbsRoutes.tsx:189 |
| o | Routing OFF \| Routing ON | yes | action bar: o Routing OFF \| Routing ON | ok (first letter of 'OFF') | no | none found | apps/gale-web/src/screens/bbs/BbsRoutes.tsx:190 |
| B | Broadcast RI | yes | action bar: B Broadcast RI | strong (first letter of 'Broadcast') | no | none found | apps/gale-web/src/screens/bbs/BbsRoutes.tsx:192 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/bbs/BbsRoutes.tsx:193 |

### BBS-SETUP (Answer by itself (MACHINE MODE))

Layer: station. File: apps/gale-web/src/screens/bbs/BbsSetup.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Esc | Close \| Back |  | action bar: Esc Close \| Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/bbs/BbsSetup.tsx:117 |
| Ctrl+Enter | Set it |  | action bar: Ctrl+Enter Set it | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/bbs/BbsSetup.tsx:119 |
| Ctrl+Enter | Count, then ask | yes | action bar: Ctrl+Enter Count, then ask | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/bbs/BbsSetup.tsx:121 |
| Enter | Change |  | action bar: Enter Change | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/bbs/BbsSetup.tsx:123 |
| Space | Flip |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/bbs/BbsSetup.tsx:124 |
| s | Save | yes | action bar: s Save | strong (first letter of 'Save') | yes | none found | apps/gale-web/src/screens/bbs/BbsSetup.tsx:125 |
| P | Purge | yes | action bar: P Purge | strong (first letter of 'Purge') | no | none found | apps/gale-web/src/screens/bbs/BbsSetup.tsx:126 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/bbs/BbsSetup.tsx:127 |

### BOOK (Station book (BOOK))

Layer: station. File: apps/gale-web/src/screens/settings/Book.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Esc | Close \| Back |  | action bar: Esc Close \| Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/settings/Book.tsx:324 |
| t | Address |  | action bar: t Address | none (no word of the label starts with or holds 't') | yes | none found | apps/gale-web/src/screens/settings/Book.tsx:326 |
| Enter | Call on it | yes | action bar: Enter Call on it | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/settings/Book.tsx:327 |
| Esc | Close |  | action bar: Esc Close | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/settings/Book.tsx:328 |
| Ctrl+Enter | Import (conditional) | yes | action bar: Ctrl+Enter Import | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/settings/Book.tsx:331 |
| Ctrl+Enter | Save | yes | action bar: Ctrl+Enter Save | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/settings/Book.tsx:334 |
| a | Add | yes | action bar: a Add; body text apps/gale-web/src/screens/settings/Book.tsx:1 | strong (first letter of 'Add') | no | none found | apps/gale-web/src/screens/settings/Book.tsx:337 |
| Enter | Edit | yes | action bar: Enter Edit | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/settings/Book.tsx:338 |
| Del | Remove | yes | action bar: Del Remove | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/settings/Book.tsx:339 |
| X | Export |  | action bar: X Export | weak ('X' is inside 'Export') | yes | none found | apps/gale-web/src/screens/settings/Book.tsx:340 |
| I | Import | yes | action bar: I Import | strong (first letter of 'Import') | no | none found | apps/gale-web/src/screens/settings/Book.tsx:341 |
| l | ALE call | yes | action bar: l ALE call | weak ('l' is inside 'ALE') | no | none found | apps/gale-web/src/screens/settings/Book.tsx:342 |
| r | End link | yes | action bar: r End link | none (no word of the label starts with or holds 'r') | no | none found | apps/gale-web/src/screens/settings/Book.tsx:343 |
| t | Add heard | yes | action bar: t Add heard | none (no word of the label starts with or holds 't') | yes | none found | apps/gale-web/src/screens/settings/Book.tsx:344 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/settings/Book.tsx:345 |

### CALLS (Calls heard (CALLS))

Layer: station. File: apps/gale-web/src/screens/radio/Calls.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Esc | Done |  | action bar: Esc Done | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/radio/Calls.tsx:80 |
| Enter | Details |  | action bar: Enter Details | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/radio/Calls.tsx:82 |
| s | Stations heard |  | action bar: s Stations heard; body text apps/gale-web/src/screens/radio/Calls.tsx:9 | strong (first letter of 'Stations') | yes | none found | apps/gale-web/src/screens/radio/Calls.tsx:83 |
| / | Station |  | action bar: / Station | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/radio/Calls.tsx:84 |
| x | All stations (conditional) |  | action bar: x All stations | none (no word of the label starts with or holds 'x') | yes | none found | apps/gale-web/src/screens/radio/Calls.tsx:85 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/radio/Calls.tsx:86 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/radio/Calls.tsx:87 |

### CAPTURES (Recordings (CAPTURES))

Layer: station. File: apps/gale-web/src/screens/radio/Captures.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| A | Play |  | action bar: A Play | weak ('A' is inside 'Play') | yes | none found | apps/gale-web/src/screens/radio/Captures.tsx:220 |
| S | Stop |  | action bar: S Stop; body text apps/gale-web/src/screens/radio/Captures.tsx:265; body text apps/gale-web/src/screens/radio/Captures.tsx:266 | strong (first letter of 'Stop') | no | none found | apps/gale-web/src/screens/radio/Captures.tsx:221 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/radio/Captures.tsx:222 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/radio/Captures.tsx:223 |

### CHANNELS (Channels (CHANNELS))

Layer: station. File: apps/gale-web/src/screens/channels/Channels.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Esc | Close \| Back |  | action bar: Esc Close \| Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/channels/Channels.tsx:182 |
| Ctrl+Enter | Save | yes | action bar: Ctrl+Enter Save | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/channels/Channels.tsx:184 |
| a | Add | yes | action bar: a Add | strong (first letter of 'Add') | no | none found | apps/gale-web/src/screens/channels/Channels.tsx:187 |
| Enter | Edit | yes | action bar: Enter Edit | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/channels/Channels.tsx:188 |
| Del | Remove | yes | action bar: Del Remove | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/channels/Channels.tsx:189 |
| r | Reload | yes | action bar: r Reload; body text apps/gale-web/src/screens/channels/Channels.tsx:10 | strong (first letter of 'Reload') | no | none found | apps/gale-web/src/screens/channels/Channels.tsx:190 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/channels/Channels.tsx:191 |

### CHAT (Plain chat (CHAT))

Layer: operate. File: apps/gale-web/src/screens/chat/Chat.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Ctrl+Enter | Send chat | yes | action bar: Ctrl+Enter Send chat | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/chat/Chat.tsx:66 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/chat/Chat.tsx:67 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/chat/Chat.tsx:68 |

### DETAILS (Details (DETAILS))

Layer: both. File: apps/gale-web/src/screens/parity/Details.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| h | Health (conditional) |  | action bar: h Health | strong (first letter of 'Health') | no | none found | apps/gale-web/src/screens/parity/Details.tsx:40 |
| k | Calls (conditional) |  | action bar: k Calls | none (no word of the label starts with or holds 'k') | yes | none found | apps/gale-web/src/screens/parity/Details.tsx:41 |
| w | Stations (conditional) |  | action bar: w Stations | none (no word of the label starts with or holds 'w') | no | none found | apps/gale-web/src/screens/parity/Details.tsx:42 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/parity/Details.tsx:44 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/parity/Details.tsx:45 |

### DEV-CONFIRM

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| X | Mark all done | yes | action bar: X Mark all done | none (no word of the label starts with or holds 'X') | yes | none found | apps/gale-web/src/screens/DevConfirm.tsx:15 |
| T | Transmit | yes | action bar: T Transmit | strong (first letter of 'Transmit') | yes | none found | apps/gale-web/src/screens/DevConfirm.tsx:28 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/DevConfirm.tsx:44 |

### DUTY (Duty and station log (DUTY))

Layer: operate. File: apps/gale-web/src/screens/duty/Duty.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/duty/Duty.tsx:97 |
| Ctrl+Enter | Save | yes | action bar: Ctrl+Enter Save | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/duty/Duty.tsx:99 |
| Esc | Close |  | action bar: Esc Close | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/duty/Duty.tsx:100 |
| o | On duty | yes | action bar, greyed with its reason | none (no word of the label starts with or holds 'o') | no | none found | apps/gale-web/src/screens/duty/Duty.tsx:102 |
| f | Off duty | yes | action bar, greyed with its reason | weak ('f' is inside 'Off') | no | none found | apps/gale-web/src/screens/duty/Duty.tsx:105 |
| a | Add log entry | yes | action bar: a Add log entry | strong (first letter of 'Add') | no | none found | apps/gale-web/src/screens/duty/Duty.tsx:106 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/duty/Duty.tsx:107 |

### FORM-EDIT (Fill in a form (FORM))

Layer: station. File: apps/gale-web/src/screens/forms/FormEdit.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Ctrl+Enter | Queue it \| Run it | yes | action bar: Ctrl+Enter Queue it \| Run it; body text apps/gale-web/src/screens/forms/FormEdit.tsx:119 | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/forms/FormEdit.tsx:144 |
| Esc | Check, leave the field; again: Back |  | action bar: Esc Check, leave the field; again: Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/forms/FormEdit.tsx:146 |

### FORMS (Forms (FORMS))

Layer: station. File: apps/gale-web/src/screens/forms/Forms.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Ctrl+Enter | Keep the template | yes | action bar: Ctrl+Enter Keep the template | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/forms/Forms.tsx:92 |
| Esc | Close |  | action bar: Esc Close | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/forms/Forms.tsx:93 |
| Enter | Fill in |  | action bar: Enter Fill in | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/forms/Forms.tsx:95 |
| E | Edit template |  | action bar: E Edit template | strong (first letter of 'Edit') | yes | none found | apps/gale-web/src/screens/forms/Forms.tsx:96 |
| R | Put back | yes | action bar: R Put back | none (no word of the label starts with or holds 'R') | yes | none found | apps/gale-web/src/screens/forms/Forms.tsx:97 |
| j | Keymasters |  | action bar: j Keymasters | none (no word of the label starts with or holds 'j') | no | none found | apps/gale-web/src/screens/forms/Forms.tsx:98 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/forms/Forms.tsx:99 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/forms/Forms.tsx:100 |

### HEALTH (Station health (HEALTH))

Layer: station. File: apps/gale-web/src/screens/radio/Health.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/radio/Health.tsx:74 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/radio/Health.tsx:75 |

### HEARD (Stations heard (HEARD))

Layer: station. File: apps/gale-web/src/screens/radio/Heard.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Enter | Its calls |  | action bar: Enter Its calls | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/radio/Heard.tsx:71 |
| f | All stations \| Favourites only |  | action bar: f All stations \| Favourites only; body text apps/gale-web/src/screens/radio/Heard.tsx:7 | ok (first letter of 'Favourites') | no | none found | apps/gale-web/src/screens/radio/Heard.tsx:72 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/radio/Heard.tsx:73 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/radio/Heard.tsx:74 |

### HELP (Keys and states (HELP))

Layer: both. File: apps/gale-web/src/screens/parity/Help.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/parity/Help.tsx:28 |

### KEYS (Keymasters and cards (KEYS))

Layer: station. File: apps/gale-web/src/screens/keys/Keys.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Ctrl+Enter | <dynamic: { install: 'Install', load: 'Load', open: 'Open', > | yes | action bar: Ctrl+Enter <dynamic: { install: 'Install', load: 'Load', open: 'Open', > | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/keys/Keys.tsx:139 |
| Esc | Close |  | action bar: Esc Close | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/keys/Keys.tsx:140 |
| Ctrl+Enter | Accept \| Check | yes | action bar: Ctrl+Enter Accept \| Check | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/keys/Keys.tsx:142 |
| Esc | Close |  | action bar: Esc Close | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/keys/Keys.tsx:143 |
| a | Accept | yes | action bar: a Accept | strong (first letter of 'Accept') | no | none found | apps/gale-web/src/screens/keys/Keys.tsx:145 |
| x | Refuse | yes | action bar: x Refuse | none (no word of the label starts with or holds 'x') | yes | none found | apps/gale-web/src/screens/keys/Keys.tsx:146 |
| c | Check a card | yes | action bar: c Check a card | strong (first letter of 'Check') | no | none found | apps/gale-web/src/screens/keys/Keys.tsx:147 |
| L | Load tape | yes | action bar: L Load tape | strong (first letter of 'Load') | no | none found | apps/gale-web/src/screens/keys/Keys.tsx:148 |
| O | Open tape | yes | action bar: O Open tape | strong (first letter of 'Open') | no | none found | apps/gale-web/src/screens/keys/Keys.tsx:149 |
| Z | Zeroize | yes | action bar: Z Zeroize | strong (first letter of 'Zeroize') | no | none found | apps/gale-web/src/screens/keys/Keys.tsx:150 |
| I | Install cipher | yes | action bar: I Install cipher | strong (first letter of 'Install') | no | none found | apps/gale-web/src/screens/keys/Keys.tsx:151 |
| R | Remove cipher | yes | action bar: R Remove cipher | strong (first letter of 'Remove') | yes | none found | apps/gale-web/src/screens/keys/Keys.tsx:152 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/keys/Keys.tsx:154 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/keys/Keys.tsx:155 |

### MONTHLY (Monthly station report (MONTHLY))

Layer: operate. File: apps/gale-web/src/screens/msg/MonthlyReport.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| g | Read report |  | action bar, greyed with its reason | none (no word of the label starts with or holds 'g') | no | none found | apps/gale-web/src/screens/msg/MonthlyReport.tsx:44 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/MonthlyReport.tsx:45 |

### MSG-ACTIVITY (What happened (ACTIVITY))

Layer: station. File: apps/gale-web/src/screens/msg/Activity.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Right | Next tab |  | action bar: Right Next tab | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Activity.tsx:173 |
| Left | Last tab |  | action bar: Left Last tab | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Activity.tsx:174 |
| / | Events of |  | action bar: / Events of; body text apps/gale-web/src/screens/msg/Activity.tsx:208 | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Activity.tsx:175 |
| c | Clear view |  | action bar: c Clear view | strong (first letter of 'Clear') | no | none found | apps/gale-web/src/screens/msg/Activity.tsx:176 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Activity.tsx:180 |
| ArrowUp | Up |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Activity.tsx:181 |
| ArrowDown | Down |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Activity.tsx:182 |
| PageUp | Page up |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Activity.tsx:183 |
| PageDown | Page down |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Activity.tsx:184 |
| Home | First |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Activity.tsx:185 |
| End | Newest |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Activity.tsx:186 |

### MSG-COMPOSE (New message (COMPOSE))

Layer: operate. File: apps/gale-web/src/screens/Compose.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| y | Leave, drop it |  | action bar: y Leave, drop it; body text apps/gale-web/src/screens/Compose.tsx:992 | none (no word of the label starts with or holds 'y') | yes | none found | apps/gale-web/src/screens/Compose.tsx:681 |
| n | Stay |  | action bar: n Stay; body text apps/gale-web/src/screens/Compose.tsx:992 | none (no word of the label starts with or holds 'n') | no | none found | apps/gale-web/src/screens/Compose.tsx:682 |
| Esc | Stay |  | action bar: Esc Stay; body text apps/gale-web/src/screens/Compose.tsx:992 | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/Compose.tsx:683 |
| Ctrl+Enter | Send | yes | action bar: Ctrl+Enter Send; body text apps/gale-web/src/screens/Compose.tsx:482; body text apps/gale-web/src/screens/Compose.tsx:489 | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/Compose.tsx:685 |
| Ctrl+Shift+V | Paste copied |  | action bar: Ctrl+Shift+V Paste copied | none (no word of the label starts with or holds 'V') | no | none found | apps/gale-web/src/screens/Compose.tsx:686 |
| Alt+T | Template |  | action bar: Alt+T Template | strong (first letter of 'Template') | no | none found | apps/gale-web/src/screens/Compose.tsx:687 |
| Alt+R | Procedure |  | action bar: Alt+R Procedure | weak ('r' is inside 'Procedure') | no | none found | apps/gale-web/src/screens/Compose.tsx:688 |
| Alt+P | Urgency |  | action bar: Alt+P Urgency | none (no word of the label starts with or holds 'p') | no | none found | apps/gale-web/src/screens/Compose.tsx:689 |
| Esc | Back |  | action bar: Esc Back; body text apps/gale-web/src/screens/Compose.tsx:992 | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/Compose.tsx:691 |

### MSG-INBOX (Received (INBOX))

Layer: operate. File: apps/gale-web/src/screens/msg/Inbox.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Enter | Read |  | action bar: Enter Read | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Inbox.tsx:101 |
| k | Got it (QSL) | yes | action bar: k Got it (QSL) | none (no word of the label starts with or holds 'k') | yes | ACP 131(F) QSL, PDF p.35 (term only) | apps/gale-web/src/screens/msg/Inbox.tsx:102 |
| K | Got it + receipt (conditional) | yes | action bar: K Got it + receipt | ok (Shift variant of k 'Got it (QSL)') | no | ACP 131(F) QSL, PDF p.35 (term only) ; AM 6 Annex I AKNLDG, PDF p.5-6; ACP 131(F) ZEV (term only) | apps/gale-web/src/screens/msg/Inbox.tsx:105 |
| x | Done (PROCESSED) | yes | action bar: x Done (PROCESSED) | none (no word of the label starts with or holds 'x') | yes | none found | apps/gale-web/src/screens/msg/Inbox.tsx:106 |
| e | Export | yes | action bar: e Export | strong (first letter of 'Export') | yes | none found | apps/gale-web/src/screens/msg/Inbox.tsx:107 |
| u | Undo | yes | action bar: u Undo; named in help strings apps/gale-web/src/screens/msg/keys.ts:39,45,78 | strong (first letter of 'Undo') | no | none found | apps/gale-web/src/screens/msg/Inbox.tsx:108 |
| r | Reply |  | action bar: r Reply | strong (first letter of 'Reply') | no | none found | apps/gale-web/src/screens/msg/Inbox.tsx:109 |
| n | New |  | action bar: n New | strong (first letter of 'New') | no | none found | apps/gale-web/src/screens/msg/Inbox.tsx:110 |
| / | Find |  | action bar: / Find; body text apps/gale-web/src/screens/msg/Inbox.tsx:136 | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Inbox.tsx:111 |
| M | Mine only |  | not drawn on the action bar | strong (first letter of 'Mine') | no | none found | apps/gale-web/src/screens/msg/Inbox.tsx:112 |
| D | Hide confirmed delivery |  | not drawn on the action bar | ok (first letter of 'delivery') | yes | none found | apps/gale-web/src/screens/msg/Inbox.tsx:113 |
| P | Show done |  | not drawn on the action bar; named in help strings apps/gale-web/src/screens/msg/keys.ts:39 | none (no word of the label starts with or holds 'P') | no | none found | apps/gale-web/src/screens/msg/Inbox.tsx:114 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Inbox.tsx:115 |

### MSG-OUTBOX (Waiting to send (OUTBOX))

Layer: operate. File: apps/gale-web/src/screens/msg/Outbox.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Enter | Read |  | action bar: Enter Read | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Outbox.tsx:128 |
| h | Hold (conditional) | yes | action bar: h Hold | strong (first letter of 'Hold') | no | none found | apps/gale-web/src/screens/msg/Outbox.tsx:129 |
| l | Release (conditional) | yes | action bar: l Release; named in help strings apps/gale-web/src/screens/msg/keys.ts:53 | weak ('l' is inside 'Release') | no | none found | apps/gale-web/src/screens/msg/Outbox.tsx:130 |
| x | Cancel (conditional) | yes | action bar: x Cancel | none (no word of the label starts with or holds 'x') | yes | ACP 127(G) para 424, PDF p.74 (term only) | apps/gale-web/src/screens/msg/Outbox.tsx:131 |
| R | Send again (conditional) | yes | action bar: R Send again | none (no word of the label starts with or holds 'R') | yes | ACP 127(G) para 424, PDF p.74 (term only) | apps/gale-web/src/screens/msg/Outbox.tsx:132 |
| e | Export | yes | action bar: e Export | strong (first letter of 'Export') | yes | none found | apps/gale-web/src/screens/msg/Outbox.tsx:133 |
| n | New |  | action bar: n New | strong (first letter of 'New') | no | none found | apps/gale-web/src/screens/msg/Outbox.tsx:134 |
| / | Find |  | action bar: / Find; body text apps/gale-web/src/screens/msg/Outbox.tsx:149 | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Outbox.tsx:135 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Outbox.tsx:136 |

### MSG-PENDING (Needs action (PENDING))

Layer: station. File: apps/gale-web/src/screens/msg/Pending.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Enter | Read |  | action bar: Enter Read | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Pending.tsx:93 |
| x | Done (conditional) | yes | action bar: x Done | none (no word of the label starts with or holds 'x') | yes | none found | apps/gale-web/src/screens/msg/Pending.tsx:95 |
| X | All done (conditional) | yes | action bar: X All done | ok (Shift variant of x 'Done') | yes | none found | apps/gale-web/src/screens/msg/Pending.tsx:96 |
| d | Discard (conditional) | yes | action bar: d Discard | strong (first letter of 'Discard') | yes | none found | apps/gale-web/src/screens/msg/Pending.tsx:98 |
| D | Discard all (conditional) | yes | action bar: D Discard all | strong (first letter of 'Discard') | yes | none found | apps/gale-web/src/screens/msg/Pending.tsx:99 |
| Tab | Other list |  | action bar: Tab Other list | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Pending.tsx:101 |
| u | Undo | yes | action bar: u Undo; named in help strings apps/gale-web/src/screens/msg/keys.ts:39,45,78 | strong (first letter of 'Undo') | no | none found | apps/gale-web/src/screens/msg/Pending.tsx:102 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/msg/Pending.tsx:103 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Pending.tsx:104 |

### MSG-REPORTS (Reports (REPORTS))

Layer: station. File: apps/gale-web/src/screens/msg/Reports.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| e | Export | yes | action bar: e Export | strong (first letter of 'Export') | yes | none found | apps/gale-web/src/screens/msg/Reports.tsx:162 |
| / | Days |  | action bar: / Days | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Reports.tsx:165 |
| PageDown | Page down |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Reports.tsx:166 |
| PageUp | Page up |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Reports.tsx:167 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Reports.tsx:168 |

### MSG-SEARCH (Find a message (SEARCH))

Layer: station. File: apps/gale-web/src/screens/msg/Search.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Ctrl+Enter | Search |  | action bar: Ctrl+Enter Search | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Search.tsx:123 |
| Enter | Read |  | action bar: Enter Read | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Search.tsx:124 |
| / | Fields |  | action bar: / Fields | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Search.tsx:125 |
| n | New search |  | action bar: n New search | strong (first letter of 'New') | no | none found | apps/gale-web/src/screens/msg/Search.tsx:126 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Search.tsx:127 |

### MSG-VIEW (Read a message (MSG-VIEW))

Layer: operate. File: apps/gale-web/src/screens/msg/View.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Ctrl+Enter | Set the tag | yes | action bar: Ctrl+Enter Set the tag | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/View.tsx:274 |
| Esc | Close |  | action bar: Esc Close | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/View.tsx:275 |
| Ctrl+Enter | Save the copy | yes | action bar: Ctrl+Enter Save the copy | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/View.tsx:279 |
| Esc | Close |  | action bar: Esc Close | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/View.tsx:280 |
| Ctrl+Enter | Send it again | yes | action bar: Ctrl+Enter Send it again | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/View.tsx:284 |
| Esc | Close |  | action bar: Esc Close | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/View.tsx:285 |
| k | Got it (QSL) (conditional) | yes | action bar: k Got it (QSL) | none (no word of the label starts with or holds 'k') | yes | ACP 131(F) QSL, PDF p.35 (term only) | apps/gale-web/src/screens/msg/View.tsx:290 |
| K | Got it + receipt (conditional) | yes | action bar: K Got it + receipt | ok (Shift variant of k 'Got it (QSL)') | no | ACP 131(F) QSL, PDF p.35 (term only) ; AM 6 Annex I AKNLDG, PDF p.5-6; ACP 131(F) ZEV (term only) | apps/gale-web/src/screens/msg/View.tsx:292 |
| x | Done (conditional) | yes | action bar: x Done | none (no word of the label starts with or holds 'x') | yes | none found | apps/gale-web/src/screens/msg/View.tsx:293 |
| d | Discard (conditional) | yes | action bar: d Discard | strong (first letter of 'Discard') | yes | none found | apps/gale-web/src/screens/msg/View.tsx:294 |
| e | Export | yes | action bar: e Export | strong (first letter of 'Export') | yes | none found | apps/gale-web/src/screens/msg/View.tsx:296 |
| u | Undo | yes | action bar: u Undo; named in help strings apps/gale-web/src/screens/msg/keys.ts:39,45,78 | strong (first letter of 'Undo') | no | none found | apps/gale-web/src/screens/msg/View.tsx:297 |
| y | Copy groups |  | action bar: y Copy groups | weak ('y' is inside 'Copy') | yes | none found | apps/gale-web/src/screens/msg/View.tsx:298 |
| T | Send again | yes | action bar: T Send again | none (no word of the label starts with or holds 'T') | yes | none found | apps/gale-web/src/screens/msg/View.tsx:299 |
| t | Tag (conditional) |  | action bar: t Tag | strong (first letter of 'Tag') | yes | none found | apps/gale-web/src/screens/msg/View.tsx:303 |
| E | Correct (conditional) |  | action bar: E Correct | weak ('E' is inside 'Correct') | yes | none found | apps/gale-web/src/screens/msg/View.tsx:304 |
| r | Reply (conditional) |  | action bar: r Reply | strong (first letter of 'Reply') | no | none found | apps/gale-web/src/screens/msg/View.tsx:306 |
| ArrowRight | Next tab |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/View.tsx:307 |
| ArrowLeft | Previous tab |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/View.tsx:308 |
| ArrowDown | Down |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/View.tsx:309 |
| ArrowUp | Up |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/View.tsx:310 |
| PageDown | Page down |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/View.tsx:311 |
| PageUp | Page up |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/View.tsx:312 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/View.tsx:313 |

### NET (Run a net (NET))

Layer: operate. File: apps/gale-web/src/screens/net/Net.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Esc | Back to nets \| Back |  | action bar: Esc Back to nets \| Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/net/Net.tsx:158 |
| Ctrl+Enter | Save | yes | action bar: Ctrl+Enter Save | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/net/Net.tsx:199 |
| Enter | Open scheduled net | yes | action bar: Enter Open scheduled net | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/net/Net.tsx:202 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/net/Net.tsx:203 |
| a | Open by hand | yes | action bar: a Open by hand | weak ('a' is inside 'hand') | no | none found | apps/gale-web/src/screens/net/Net.tsx:207 |
| s | Schedule |  | action bar: s Schedule | strong (first letter of 'Schedule') | yes | none found | apps/gale-web/src/screens/net/Net.tsx:208 |
| i | Check in | yes | action bar, greyed with its reason | none (no word of the label starts with or holds 'i') | no | none found | apps/gale-web/src/screens/net/Net.tsx:209 |
| o | Check out | yes | action bar, greyed with its reason | ok (first letter of 'out') | no | none found | apps/gale-web/src/screens/net/Net.tsx:210 |
| c | Call missing | yes | action bar, greyed with its reason | strong (first letter of 'Call') | no | none found | apps/gale-web/src/screens/net/Net.tsx:213 |
| C | Call full roster | yes | action bar, greyed with its reason | strong (first letter of 'Call') | no | none found | apps/gale-web/src/screens/net/Net.tsx:214 |
| x | Close net | yes | action bar, greyed with its reason | none (no word of the label starts with or holds 'x') | yes | none found | apps/gale-web/src/screens/net/Net.tsx:215 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/net/Net.tsx:216 |

### NO-DATA (No data (NO DATA))

Layer: both. File: apps/gale-web/src/screens/parity/NoData.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Enter | Go on |  | action bar: Enter Go on | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/parity/NoData.tsx:24 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/parity/NoData.tsx:25 |

### RADIO (The scanner (RADIO))

Layer: station. File: apps/gale-web/src/screens/radio/Radio.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| a | Pick a level |  | action bar: a Pick a level | none (no word of the label starts with or holds 'a') | no | none found | apps/gale-web/src/screens/radio/Radio.tsx:111 |
| ] | Level up | yes | action bar: ] Level up | none (no word of the label starts with or holds ']') | no | none found | apps/gale-web/src/screens/radio/Radio.tsx:112 |
| [ | Level down | yes | action bar: [ Level down | none (no word of the label starts with or holds '[') | no | none found | apps/gale-web/src/screens/radio/Radio.tsx:113 |
| Esc | Close \| Back |  | action bar: Esc Close \| Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/radio/Radio.tsx:158 |
| Ctrl+Enter | Hold it \| Record, after a question | yes | action bar: Ctrl+Enter Hold it \| Record, after a question | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/radio/Radio.tsx:160 |
| h | Hold | yes | action bar: h Hold | strong (first letter of 'Hold') | no | none found | apps/gale-web/src/screens/radio/Radio.tsx:163 |
| H | Hold a window | yes | action bar: H Hold a window | strong (first letter of 'Hold') | no | none found | apps/gale-web/src/screens/radio/Radio.tsx:164 |
| r | Release | yes | action bar: r Release; body text apps/gale-web/src/screens/radio/Radio.tsx:163 | strong (first letter of 'Release') | no | none found | apps/gale-web/src/screens/radio/Radio.tsx:165 |
| c | Record | yes | action bar: c Record | weak ('c' is inside 'Record') | no | none found | apps/gale-web/src/screens/radio/Radio.tsx:166 |
| T | Trim off \| Trim (conditional) | yes | action bar: T Trim off \| Trim | strong (first letter of 'Trim') | yes | none found | apps/gale-web/src/screens/radio/Radio.tsx:167 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/radio/Radio.tsx:169 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/radio/Radio.tsx:172 |

### RESENDS (Parts asked for again (RESENDS))

Layer: station. File: apps/gale-web/src/screens/resends/Resends.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Enter | Read |  | action bar: Enter Read | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/resends/Resends.tsx:136 |
| s | Send | yes | action bar: s Send | strong (first letter of 'Send') | yes | none found | apps/gale-web/src/screens/resends/Resends.tsx:137 |
| A | Send all | yes | action bar: A Send all | ok (first letter of 'all') | yes | none found | apps/gale-web/src/screens/resends/Resends.tsx:146 |
| d | Drop | yes | action bar: d Drop | strong (first letter of 'Drop') | yes | none found | apps/gale-web/src/screens/resends/Resends.tsx:150 |
| w | When: now \| When: net slot |  | action bar: w When: now \| When: net slot | strong (first letter of 'When') | no | none found | apps/gale-web/src/screens/resends/Resends.tsx:158 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/resends/Resends.tsx:166 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/resends/Resends.tsx:167 |

### RX-LOG (Modem receive log (RX LOG))

Layer: station. File: apps/gale-web/src/screens/rxlog/RxLog.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| A | Play |  | action bar: A Play | weak ('A' is inside 'Play') | yes | none found | apps/gale-web/src/screens/rxlog/RxLog.tsx:213 |
| S | Stop |  | action bar: S Stop; body text apps/gale-web/src/screens/rxlog/RxLog.tsx:322 | strong (first letter of 'Stop') | no | none found | apps/gale-web/src/screens/rxlog/RxLog.tsx:214 |
| Esc | Close |  | action bar: Esc Close | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/rxlog/RxLog.tsx:215 |
| Enter | Open burst |  | action bar: Enter Open burst | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/rxlog/RxLog.tsx:218 |
| s | Stream |  | action bar: s Stream | strong (first letter of 'Stream') | yes | none found | apps/gale-web/src/screens/rxlog/RxLog.tsx:219 |
| r | Result |  | action bar: r Result | strong (first letter of 'Result') | no | none found | apps/gale-web/src/screens/rxlog/RxLog.tsx:220 |
| c | Clear filters |  | action bar: c Clear filters | strong (first letter of 'Clear') | no | none found | apps/gale-web/src/screens/rxlog/RxLog.tsx:221 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/rxlog/RxLog.tsx:222 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/rxlog/RxLog.tsx:223 |

### SCHEDULE (Net schedule (SCHEDULE))

Layer: station. File: apps/gale-web/src/screens/settings/Schedule.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Esc | Close \| Back |  | action bar: Esc Close \| Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/settings/Schedule.tsx:138 |
| Ctrl+Enter | Save | yes | action bar: Ctrl+Enter Save | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/settings/Schedule.tsx:141 |
| a | Add | yes | action bar: a Add; body text apps/gale-web/src/screens/settings/Schedule.tsx:2 | strong (first letter of 'Add') | no | none found | apps/gale-web/src/screens/settings/Schedule.tsx:144 |
| Enter | Edit | yes | action bar: Enter Edit | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/settings/Schedule.tsx:145 |
| Del | Remove | yes | action bar: Del Remove | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/settings/Schedule.tsx:146 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/settings/Schedule.tsx:147 |

### SETTINGS (Settings (SETTINGS))

Layer: station. File: apps/gale-web/src/screens/parity/Settings.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Esc | Close \| Back |  | action bar: Esc Close \| Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/parity/Settings.tsx:278 |
| Space | Off / on |  | action bar: Space Off / on | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/parity/Settings.tsx:281 |
| Ctrl+Enter | Set | yes | action bar: Ctrl+Enter Set | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/parity/Settings.tsx:282 |
| Ctrl+Enter | Set | yes | action bar: Ctrl+Enter Set | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/parity/Settings.tsx:286 |
| Enter | Change | yes | action bar: Enter Change | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/parity/Settings.tsx:289 |
| r | Reset | yes | action bar: r Reset | strong (first letter of 'Reset') | no | none found | apps/gale-web/src/screens/parity/Settings.tsx:290 |
| s | Services | yes | action bar: s Services | strong (first letter of 'Services') | yes | none found | apps/gale-web/src/screens/parity/Settings.tsx:292 |
| a | ALE answers OFF \| ALE answers ON | yes | action bar: a ALE answers OFF \| ALE answers ON | strong (first letter of 'ALE') | no | none found | apps/gale-web/src/screens/parity/Settings.tsx:293 |
| f | ALE follow-on replies OFF \| ALE follow-on replies ON (conditional) | yes | action bar: f ALE follow-on replies OFF \| ALE follow-on replies ON | ok (first letter of 'follow') | no | none found | apps/gale-web/src/screens/parity/Settings.tsx:294 |
| e | Radio silence OFF \| Radio silence ON | yes | action bar: e Radio silence OFF \| Radio silence ON | weak ('e' is inside 'silence') | yes | none found | apps/gale-web/src/screens/parity/Settings.tsx:296 |
| / | Find (conditional) |  | action bar: / Find; body text apps/gale-web/src/screens/parity/Settings.tsx:326 | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/parity/Settings.tsx:298 |
| n | Schedule |  | action bar: n Schedule | none (no word of the label starts with or holds 'n') | no | none found | apps/gale-web/src/screens/parity/Settings.tsx:299 |
| c | Channels |  | action bar: c Channels | strong (first letter of 'Channels') | no | none found | apps/gale-web/src/screens/parity/Settings.tsx:300 |
| b | Book |  | action bar: b Book | strong (first letter of 'Book') | no | none found | apps/gale-web/src/screens/parity/Settings.tsx:301 |
| p | Steps |  | action bar: p Steps | weak ('p' is inside 'Steps') | no | none found | apps/gale-web/src/screens/parity/Settings.tsx:302 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/parity/Settings.tsx:303 |

### STATION (This station (STATION))

Layer: both. File: apps/gale-web/src/screens/Station.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Enter | Done: to the start screen |  | action bar: Enter Done: to the start screen | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/Station.tsx:131 |
| Esc | Close |  | action bar: Esc Close | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/Station.tsx:133 |
| Ctrl+Enter | Set | yes | action bar: Ctrl+Enter Set | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/Station.tsx:135 |
| Esc | Close |  | action bar: Esc Close | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/Station.tsx:136 |
| Enter | Change | yes | action bar: Enter Change | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/Station.tsx:138 |
| a | Service call | yes | action bar: a Service call | weak ('a' is inside 'call') | no | none found | apps/gale-web/src/screens/Station.tsx:139 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/Station.tsx:140 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/Station.tsx:141 |

### STEPS (Station steps (STEPS))

Layer: station. File: apps/gale-web/src/screens/steps/Steps.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Enter | Make the step | yes | action bar: Enter Make the step | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/steps/Steps.tsx:180 |
| v | Service (conditional) |  | action bar: v Service | weak ('v' is inside 'Service') | no | none found | apps/gale-web/src/screens/steps/Steps.tsx:181 |
| r | Run test (conditional) | yes | action bar: r Run test | strong (first letter of 'Run') | no | none found | apps/gale-web/src/screens/steps/Steps.tsx:182 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/steps/Steps.tsx:183 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/steps/Steps.tsx:184 |

### TRAINING (Practice traffic (TRAINING))

Layer: station. File: apps/gale-web/src/screens/training/Training.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| t | Leave Practice traffic \| Enter Practice traffic | yes | action bar: t Leave Practice traffic \| Enter Practice traffic | ok (first letter of 'traffic') | yes | none found | apps/gale-web/src/screens/training/Training.tsx:50 |
| R | Start the practice over | yes | action bar: R Start the practice over | weak ('R' is inside 'Start') | yes | none found | apps/gale-web/src/screens/training/Training.tsx:51 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/training/Training.tsx:54 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/training/Training.tsx:55 |

### TUNER (Antenna tuner (TUNER))

Layer: station. File: apps/gale-web/src/screens/tuner/Tuner.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Esc | Close \| Back |  | action bar: Esc Close \| Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/tuner/Tuner.tsx:169 |
| g | Ask again \| Read again |  | action bar: g Ask again \| Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/tuner/Tuner.tsx:170 |
| m | Memory tune | yes | action bar: m Memory tune | strong (first letter of 'Memory') | no | none found | apps/gale-web/src/screens/tuner/Tuner.tsx:176 |
| f | Full tune | yes | action bar: f Full tune | strong (first letter of 'Full') | no | none found | apps/gale-web/src/screens/tuner/Tuner.tsx:177 |
| r | Recall | yes | action bar: r Recall | strong (first letter of 'Recall') | no | none found | apps/gale-web/src/screens/tuner/Tuner.tsx:182 |
| b | Bypass | yes | action bar: b Bypass | strong (first letter of 'Bypass') | no | none found | apps/gale-web/src/screens/tuner/Tuner.tsx:183 |
| 1 | Antenna 1 | yes | action bar: 1 Antenna 1 | ok (first letter of '1') | no | none found | apps/gale-web/src/screens/tuner/Tuner.tsx:184 |
| 2 | Antenna 2 | yes | action bar: 2 Antenna 2 | ok (first letter of '2') | no | none found | apps/gale-web/src/screens/tuner/Tuner.tsx:185 |
| s | Store | yes | action bar: s Store | strong (first letter of 'Store') | yes | none found | apps/gale-web/src/screens/tuner/Tuner.tsx:186 |
| t | Tune (a transmit) | yes | action bar: t Tune (a transmit) | strong (first letter of 'Tune') | yes | none found | apps/gale-web/src/screens/tuner/Tuner.tsx:187 |

### first-run

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Ctrl+Enter | Set the call | yes | action bar: Ctrl+Enter Set the call | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/Setup.tsx:166 |

### guide (Guide (GUIDE))

Layer: both. File: apps/gale-web/src/screens/guide/Guide.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Esc | Back a page |  | action bar: Esc Back a page | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/guide/Guide.tsx:330 |
| Ctrl+Enter | Save the page | yes | action bar: Ctrl+Enter Save the page | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/guide/Guide.tsx:333 |
| Esc | Close, not saved |  | action bar: Esc Close, not saved | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/guide/Guide.tsx:340 |
| ArrowLeft | Topic |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/guide/Guide.tsx:344 |
| ArrowRight | Topic |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/guide/Guide.tsx:345 |
| ArrowUp | Up |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/guide/Guide.tsx:346 |
| ArrowDown | Down |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/guide/Guide.tsx:347 |
| PageUp | Page up |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/guide/Guide.tsx:348 |
| PageDown | Page down |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/guide/Guide.tsx:349 |
| Home | Top |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/guide/Guide.tsx:350 |
| End | End |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/guide/Guide.tsx:351 |
| f | NIFOG 2.02 (conditional) |  | action bar: f NIFOG 2.02 | weak ('f' is inside 'NIFOG') | no | none found | apps/gale-web/src/screens/guide/Guide.tsx:353 |
| a | AUXFOG 1.1 (conditional) |  | action bar: a AUXFOG 1.1; body text apps/gale-web/src/screens/guide/Guide.tsx:449 | strong (first letter of 'AUXFOG') | no | none found | apps/gale-web/src/screens/guide/Guide.tsx:354 |
| Enter | Open (conditional) |  | action bar: Enter Open; body text apps/gale-web/src/screens/guide/Guide.tsx:418; body text apps/gale-web/src/screens/guide/Guide.tsx:457 | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/guide/Guide.tsx:356 |
| Enter | Ask more (conditional) |  | action bar: Enter Ask more; body text apps/gale-web/src/screens/guide/Guide.tsx:418; body text apps/gale-web/src/screens/guide/Guide.tsx:457 | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/guide/Guide.tsx:358 |
| N | New conversation (conditional) |  | action bar: N New conversation; body text apps/gale-web/src/screens/guide/Guide.tsx:457 | strong (first letter of 'New') | no | none found | apps/gale-web/src/screens/guide/Guide.tsx:359 |
| n | Next step (conditional) |  | action bar: n Next step; body text apps/gale-web/src/screens/guide/Guide.tsx:397 | strong (first letter of 'Next') | no | none found | apps/gale-web/src/screens/guide/Guide.tsx:363 |
| E | Edit page (conditional) | yes | action bar: E Edit page | strong (first letter of 'Edit') | yes | none found | apps/gale-web/src/screens/guide/Guide.tsx:365 |
| R | Put back as built (conditional) | yes | action bar: R Put back as built; body text apps/gale-web/src/screens/guide/Guide.tsx:511 | none (no word of the label starts with or holds 'R') | yes | none found | apps/gale-web/src/screens/guide/Guide.tsx:366 |
| Esc | Back a page \| Back |  | action bar: Esc Back a page \| Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/guide/Guide.tsx:368 |
| q | Start (conditional) |  | action bar: q Start | weak (q is the usual quit key; the label says Start) | no | none found | apps/gale-web/src/screens/guide/Guide.tsx:372 |

## 6. Field handlers (keys inside a box, not on the action bar)

| Screen | Key | Code | file:line |
|---|---|---|---|
| first-run | Enter | `if (e.key === 'Enter' && !e.ctrlKey && !e.altKey) {` | apps/gale-web/src/screens/Setup.tsx:191 |
| BBS-GUARD | Enter | `if (e.key === 'Enter' && !e.ctrlKey) {` | apps/gale-web/src/screens/bbs/BbsGuard.tsx:136 |
| BBS-ROUTES | Enter | `if (e.key === 'Enter' && !e.ctrlKey) {` | apps/gale-web/src/screens/bbs/BbsRoutes.tsx:200 |
| BBS-SETUP | Enter | `if (e.key === 'Enter' && !e.ctrlKey) {` | apps/gale-web/src/screens/bbs/BbsSetup.tsx:135 |
| CHANNELS | Enter | `if (e.key === 'Enter' && !e.ctrlKey) {` | apps/gale-web/src/screens/channels/Channels.tsx:197 |
| guide | Enter | `if (e.key === 'Enter') return e.preventDefault(), void send(question);` | apps/gale-web/src/screens/guide/Guide.tsx:462 |
| KEYS | Enter | `onKeyDown={(e) => { if (e.key === 'Enter' && !e.ctrlKey) { e.preventDefault(); tapeGo(); } }} />` | apps/gale-web/src/screens/keys/Keys.tsx:196 |
| MSG-ACTIVITY | Enter | `onChange={(e) => setTyped(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && (e.preventDefault(), search(` | apps/gale-web/src/screens/msg/Activity.tsx:210 |
| MSG-INBOX | Enter | `onChange={(e) => setFilter(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()} />` | apps/gale-web/src/screens/msg/Inbox.tsx:138 |
| MONTHLY | Enter | `if (event.key === 'Enter') {` | apps/gale-web/src/screens/msg/MonthlyReport.tsx:56 |
| MSG-OUTBOX | Enter | `onChange={(e) => setFilter(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()} />` | apps/gale-web/src/screens/msg/Outbox.tsx:151 |
| MSG-REPORTS | Enter | `} else if (e.key === 'Enter') {` | apps/gale-web/src/screens/msg/Reports.tsx:188 |
| MSG-REPORTS | Enter | `onChange={(e) => setPer(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && (e.preventDefault(), e.current` | apps/gale-web/src/screens/msg/Reports.tsx:214 |
| MSG-SEARCH | Enter | `if (e.key === 'Enter' && !e.ctrlKey && !e.altKey && !e.metaKey) {` | apps/gale-web/src/screens/msg/Search.tsx:134 |
| MSG-VIEW | Enter | `if (e.key === 'Enter' && !e.ctrlKey) {` | apps/gale-web/src/screens/msg/View.tsx:409 |
| SETTINGS | Enter | `onChange={(e) => setFilter(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()} />` | apps/gale-web/src/screens/parity/Settings.tsx:328 |
| CALLS | Enter | `onKeyDown={(e) => e.key === 'Enter' && (e.preventDefault(), setFiltering(false), (e.currentTarget as HTMLInput` | apps/gale-web/src/screens/radio/Calls.tsx:125 |
| RADIO | Enter | `if (e.key === 'Enter' && !e.ctrlKey) {` | apps/gale-web/src/screens/radio/Radio.tsx:176 |
| RESENDS | Enter | `onChange={(e) => setWhen({ when: 'NET', net: e.target.value })} onKeyDown={(e) => e.key === 'Enter' && (e.prev` | apps/gale-web/src/screens/resends/Resends.tsx:185 |
| BOOK | Enter | `if (e.key === 'Enter') {` | apps/gale-web/src/screens/settings/Book.tsx:380 |
| (shared: screens/settings/Identity.tsx) | Enter | `onKeyDown={(e) => { if (e.key === 'Enter' && !e.ctrlKey) { e.preventDefault(); go(); } }} />` | apps/gale-web/src/screens/settings/Identity.tsx:121 |
| (shared: screens/settings/parts.tsx) | Enter | `if (e.key === 'Enter' && !e.ctrlKey) {` | apps/gale-web/src/screens/settings/parts.tsx:64 |
| (shared: screens/settings/parts.tsx) | Enter | `if (e.key === 'Enter' && !e.ctrlKey) {` | apps/gale-web/src/screens/settings/parts.tsx:105 |

## 7. Blind spots

- Dynamic keys the script cannot read: apps/gale-web/src/screens/Main.tsx:133 (key = `s.key!`); apps/gale-web/src/screens/forms/FormEdit.tsx:145 (key = `String(i + 1)`); apps/gale-web/src/screens/guide/Guide.tsx:360 (key = `String(c.n)`); apps/gale-web/src/screens/guide/Guide.tsx:362 (key = `String(i + 1)`); apps/gale-web/src/screens/msg/Reports.tsx:160 (key = `k.key`).
- Key table entries no screen spreads: none.
- Conditional actions are listed whether or not they are on offer; a screen with several modes lists all modes' keys.
- Help strings are the source's, not the core's. Keys of the confirm panel (y, Esc, Tab; confirm/protected.ts, ConfirmPanel.tsx) are not screen bindings.

---

# Profile new

# Key map of the MARSCOMAP operator interface

Written by `tools/ui_audit/keymap.py` from `apps/gale-web/src`; do not edit by hand. Rerun: `python3 -I tools/ui_audit/keymap.py` (`--check` compares). Data: `keymap.json`. Source locations are file:line in the repository.

Core spec read at phoenix_nest_mars 84aa5dd3e3d3a89eb6201117f5a8654857bf80e2 (src/appliance-core/docs, with git show).

## 1. The rule and where it is stated

Rule (from the review brief): function keys are global; letter keys belong to the screen.

**NOT DETERMINABLE:** that sentence is not written in the repository or the core spec as such. Searched: ROADMAP.md, docs/*.md, apps/gale-web/README.md, apps/gale-web/guide, apps/gale-web/src, the core spec gale-web-screens.md and gale-term-mm-bbs-screens.md for: function keys are global, letter keys, F-keys. It is stated in pieces:

- F-keys open a screen 'from any screen' (`apps/gale-web/src/screens.ts:14`)
- Core spec section 3: 'F-keys as in section 2'; letters 'from the main screen'; 'Letters go to the focused text field when one has focus' (`gale-web-screens.md:53-54`)
- Letters open screens on MAIN only (c.screen === 'MAIN' && e.key.length === 1) (`apps/gale-web/src/keys.ts:113`)
- HELP lists the frame's keys 'On every screen' (FRAME_KEYS) (`apps/gale-web/src/screens/parity/Help.tsx:20`)
- Ctrl+K command line (core spec section 3): NOT in the source (keys.ts has no Ctrl+K); the spec promises it (gale-web-screens.md:58).

## 2. Standards check (Alex's addendum)

No standard in the library defines a key, a function key or a key mnemonic for an operator terminal. Searched (text of the PDFs): MIL-STD-188-141B, MIL-STD-187-721D, MIL-STD-188-110B, FED-STD-1045A/1047, ACP 121, 124, 125, 126, 127 (G) and its expanded training guide, ACP 131 (F), 167, 193, 201, STANAG 5066 v1.2 Main and Annexes A, B, C, F, G, H, I and STANAG 5066 v2, the NTIA ALE handbook, the NISP Baseline 16 catalogue, and the Army MARS AM 6 set (Net Plan SEP 2019 and the 4 Jan 2021 final; Annexes A, B Joint MARS Enterprise, B Sup 3, C, E, G, I Message Forms, I Text Message Formats and Reports, J Message Procedures; the TTP 60 m operations; the Region 4 appendix), for: function key, keystroke, hotkey, key binding, soft key, keyboard shortcut, mnemonic, keyboard, user interface. AM 6 Annex I Text Message Formats and Reports says members enter data into the supplied software and names no key or screen (introduction). AM 6 Annex J Message Procedures (FOUO, PDF p.1-3) was read for the same terms. Hits: MIL-STD-188-141B PDF p.246 and p.510 (operator interface for entering time of day and for a traffic request: no keys named); Appendix D Figure D-19 (a conceptual pop-up menu user interface for remote control, mouse-oriented: no keys); ACP 167 'Function Key' (teletypewriter CR, LF, FIGS: not a screen key); NISP: no terminal key standard. NOT SEARCHED, no text layer: ACP 127 US SUP-1 (K) Correction 1, STANAG 5066 v1.2 Annexes D and E, STANAG 4285 (scanned). Not searched, not about operator terms: AM 6 Annex D (frequencies). The FOUO AM 6 annexes are cited by locator only (title and page); no text of them is copied here.

Terms that do have a standard basis: **QSL**: ACP 131(F), signal QSL 'Can you acknowledge receipt? / I am acknowledging receipt' (PDF p.35, printed page 2-25): the term 'QSL', not the key k. **Receipt** (Got it + receipt): AM 6 Net Plan Annex I, Text Message Formats and Reports, the ACKNOWLEDGE MESSAGE (AKNLDG) form, PDF p.5-6, and ACP 131(F), signal ZEV 'Request you acknowledge message.'; locator only (FOUO): AM 6 Net Plan Annex I, Message Forms, the same form, PDF p.5-6: the term, not the key. **Cancel**: ACP 127(G) para 424 'Method of cancelling transmissions' (PDF p.74): the term 'cancel', not the key x. Every key in this audit is therefore marked `none found` for standard basis; the start-screen letters and message-screen keys named in the core spec are marked with that spec as their derivation (it is not a standard).

Predecessor context only (Message Machine Operator Instruction Manual, GRSS 2020, UserManual.pdf; not a standard): it is a mouse and button program; it names no key, function key or shortcut. MARSCOMAP kept its terms Machine Mode (PDF p.4, 13), Guard (p.9), Alias (p.9), Routing (p.4, 9), Pending (p.6, 12), Search (p.4, 10), QSL (p.9, 13), Processed (p.6, 10), Discard (p.11, 12), Retransmit (p.17) and Export (p.22), but none of the keys.

## 3. Findings, worst for a new operator first

| # | Severity | Finding | Where | What it says | What it is there for | Standard basis |
|---|---|---|---|---|---|---|
| K1 | high | A letter drawn on the key rail does something else on the screen you are on | all screens with a rail ; apps/gale-web/src/screens/Station.tsx:139, apps/gale-web/src/screens/bbs/BbsGuard.tsx:113, apps/gale-web/src/screens/bbs/BbsRoutes.tsx:181, apps/gale-web/src/screens/bbs/BbsRoutes.tsx:190 | The rail draws each start-screen letter beside its screen on every screen, but a letter opens a screen only on MAIN (keys.ts frameKey, MAIN only). On 34 screens, 118 rail letter and layer pairings are also a different action there; 61 of them change state at once (examples: BBS-GUARD: rail 'What happened (ACTIVITY)' = a, here 'Add'; BBS-ROUTES: rail 'What happened (ACTIVITY)' = a, here 'Add'; BBS-ROUTES: rail 'Waiting to send (OUTBOX)' = o, here 'Routing OFF \| Routing ON'; BBS-SETUP: rail 'Find a message (SEARCH)' = s, here 'Save'). | The rail is the click-and-learn map of the start screen (gale-web-screens.md:40 section 2 item 2: the key map is always visible); its letters are the gale-term start-screen keys (gale-term-mm-bbs-screens.md section 2). | none found |
| K2 | high | Rail letters that do nothing off the start screen | all screens with a rail ; apps/gale-web/src/keys.ts:113 | Across 50 screen and layer pairs the rail draws 986 letters that are bound to nothing on that screen (on average 20 per screen of the 9-28 letters drawn); pressed there the key does nothing and says nothing (frameKey returns none). Press q first, then the letter. | Same as K1. | none found |
| K8 | medium | One command shown in more than one place, under different keys | CALLS, DETAILS, FORMS, MAIN, MSG-INBOX, MSG-OUTBOX ; see json: duplicates | 46 screen and layer pairs show a command on the action bar and again on the rail or F-key bar; 15 of them under different keys. Examples: MSG-INBOX (operate): MSG-COMPOSE = rail c, F-key bar F2, action bar n; MSG-INBOX (station): MSG-COMPOSE = rail c, F-key bar F2, action bar n; MAIN (operate): MSG-COMPOSE = rail c, F-key bar F2, action bar c. On MAIN every letter is drawn twice, on the rail and on the action bar, and five are drawn a third time in the sentence under the title. | The rail and F-key bar are the frame (gale-web-screens.md:36-46 section 2 items 2 and 6); the action bar is the screen's own. | none found |
| K6 | medium | Start-screen letters with no mnemonic | MAIN (and the rail) ; apps/gale-web/src/screens/Main.tsx:132 | 14 of MAIN's 28 letters pass no mnemonic test: m (Received), z (Run a net), 0 (Duty and station log), 1 (Monthly station report), 2 (Plain chat), b (Answer by itself), l (Antenna tuner), k (Calls heard), w (Stations heard), v (Recordings), y (Modem receive log), n (Details), x (Settings), j (Keymasters and cards). Weak: i (This station), u (Pass traffic on), e (Parts asked for again), d (The scanner). | screens.ts comments say several are free letters picked for gale-term parity (v recordings, x settings, f forms, n details); the core spec lists only m p o c s a r b g u e for the start screen (gale-web-screens.md:53-54). | none found; the start-screen letters m p o c s a r b g u e come from the core spec (gale-term-mm-bbs-screens.md section 2), not a standard |
| K5 | high | Two actions differ only in letter case, and the pair is unrelated | guide ; apps/gale-web/src/screens/guide/Guide.tsx:359 | guide: n 'Next step' / N 'New conversation'. With Caps Lock on, one does the other's job. screens.ts says no two start-screen keys differ only in case; MAIN has t (TRAINING) and T (trim the scan). | guide n: <dynamic: `The next first-start step: ${nextTitle}.`> \| guide N: Start a new conversation: forget the answers so far and ask a fresh question. | none found |
| K3 | medium | 4 F-keys require Station setup | all screens ; apps/gale-web/src/screens.ts:154, apps/gale-web/src/screens.ts:156, apps/gale-web/src/screens.ts:157, apps/gale-web/src/screens.ts:160 | F-keys F4, F6, F7, F9 are drawn only in the Station layer. Pressed in Operate each says 'is under Station setup: press F8 first' (frame/guards.ts fkeyCommand; screens.ts fkeyBar). HELP lists 'On every screen' F-keys by the layer in view. F8 changes its own label by layer, F1 is the guide and Shift+F1 is HELP. | The layers keep Operate to inbox, read, compose, send, outbox and status (screens.ts header; gale-web-screens.md section 8). | none found |
| K10 | medium | Keys that work but are not drawn on the action bar | BBS-SETUP, MSG-INBOX ; apps/gale-web/src/screens/bbs/BbsSetup.tsx:124, apps/gale-web/src/screens/msg/Inbox.tsx:112, apps/gale-web/src/screens/msg/Inbox.tsx:113, apps/gale-web/src/screens/msg/Inbox.tsx:114 | BBS-SETUP   'Flip'; MSG-INBOX M 'Mine only'; MSG-INBOX D 'Hide confirmed delivery'; MSG-INBOX P 'Show done' | Filters and toggles kept off the bar to keep it short (screens/msg/keys.ts: bar false); the help line shows them on hover only. | none found |
| K7 | low | Action keys on other screens with no mnemonic | see list ; apps/gale-web/src/screens/Compose.tsx:681, apps/gale-web/src/screens/Compose.tsx:682, apps/gale-web/src/screens/Compose.tsx:686, apps/gale-web/src/screens/DevConfirm.tsx:15 | MSG-COMPOSE y 'Leave, drop it'; MSG-COMPOSE n 'Stay'; MSG-COMPOSE Ctrl+V 'Paste copied'; DEV-CONFIRM X 'Mark all done'; BBS-ROUTES - 'Up'; DUTY o 'On duty'; FORMS R 'Put back'; FORMS j 'Keymasters'; guide R 'Put back as built'; KEYS x 'Refuse'; MSG-INBOX k 'Got it (QSL)'; MSG-INBOX x 'Done (PROCESSED)'; MSG-INBOX P 'Show done'; MONTHLY g 'Read report'; MSG-OUTBOX x 'Cancel'; MSG-PENDING x 'Done'; MSG-VIEW k 'Got it (QSL)'; MSG-VIEW x 'Done'; NET i 'Check in'; NET x 'Close net'; DETAILS k 'Calls'; DETAILS w 'Stations'; SETTINGS n 'Schedule'; CALLS x 'All stations'; RADIO a 'Pick a level'; RADIO ] 'Level up'; RADIO [ 'Level down'; BOOK t 'Address'; BOOK r 'End link'; BOOK t 'Add heard' | Each is an action of its screen; the label says what. | none found for the keys; terms: QSL (ACP 131(F) PDF p.35), Cancel (ACP 127(G) para 424 PDF p.74) |
| K9 | low | Esc means Back, Close, Stay or Close, not saved depending on the screen | many | 'back' on 30 screens; 'close' on 11 screens; 'close \| back' on 9 screens | A box closes first, then the screen goes back (gale-web-screens.md:57; keys.ts escClosesBox). | none found |
| K4 | low | Two letter keys are global, which the rule gives to the screen: q and ? | all screens ; apps/gale-web/src/keys.ts:111, apps/gale-web/src/keys.ts:110 | keys.ts takes q (start screen) and ? (guide) on every screen when the screen's own action list does not bind them. Also y is the only yes in a question (confirm/protected.ts), and it is RX LOG's key on MAIN and 'Copy groups' on MSG-VIEW and 'Leave, drop it' on COMPOSE; keys.ts QUESTION_SETTLE_MS exists because of that clash. | q and ? are the escape routes a new operator needs; y is the keyboard-only yes of the safety rule (gale-web-screens.md section 4). | none found |
| K11 | low | The same action has different keys on different screens | many | import: Ctrl+Enter on BOOK, I on BOOK; schedule: n on SETTINGS, s on NET; send: Ctrl+Enter on MSG-COMPOSE, s on RESENDS | Each screen's keys were chosen with its own gale-term view (gale-term-mm-bbs-screens.md). | none found |

### 3.1 Rail letters against screen actions that change state (K1)

| Screen | Layer | Key | Rail says | The screen's own action | Changes state | file:line |
|---|---|---|---|---|---|---|
| BBS-GUARD | station | a | What happened (ACTIVITY) | Add | yes | apps/gale-web/src/screens/bbs/BbsGuard.tsx:113 |
| BBS-ROUTES | station | a | What happened (ACTIVITY) | Add | yes | apps/gale-web/src/screens/bbs/BbsRoutes.tsx:181 |
| BBS-ROUTES | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/bbs/BbsRoutes.tsx:193 |
| BBS-ROUTES | station | o | Waiting to send (OUTBOX) | Routing OFF \| Routing ON | yes | apps/gale-web/src/screens/bbs/BbsRoutes.tsx:190 |
| BBS-SETUP | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/bbs/BbsSetup.tsx:127 |
| BBS-SETUP | station | s | Find a message (SEARCH) | Save | yes | apps/gale-web/src/screens/bbs/BbsSetup.tsx:125 |
| BOOK | station | a | What happened (ACTIVITY) | Add | yes | apps/gale-web/src/screens/settings/Book.tsx:337 |
| BOOK | station | e | Parts asked for again (RESENDS) | Export | no | apps/gale-web/src/screens/settings/Book.tsx:340 |
| BOOK | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/settings/Book.tsx:345 |
| BOOK | station | l | Antenna tuner (TUNER) | ALE call | yes | apps/gale-web/src/screens/settings/Book.tsx:342 |
| BOOK | station | r | Reports (REPORTS) | End link | yes | apps/gale-web/src/screens/settings/Book.tsx:343 |
| BOOK | station | t | Practice traffic (TRAINING) | Add heard | yes | apps/gale-web/src/screens/settings/Book.tsx:344 |
| BOOK | station | t | Practice traffic (TRAINING) | Address | no | apps/gale-web/src/screens/settings/Book.tsx:326 |
| CALLS | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/radio/Calls.tsx:86 |
| CALLS | station | s | Find a message (SEARCH) | Stations heard | no | apps/gale-web/src/screens/radio/Calls.tsx:83 |
| CALLS | station | x | Settings (SETTINGS) | All stations | no | apps/gale-web/src/screens/radio/Calls.tsx:85 |
| CAPTURES | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/radio/Captures.tsx:222 |
| CAPTURES | station | t | Practice traffic (TRAINING) | Stop | no | apps/gale-web/src/screens/radio/Captures.tsx:221 |
| CHANNELS | station | a | What happened (ACTIVITY) | Add | yes | apps/gale-web/src/screens/channels/Channels.tsx:187 |
| CHANNELS | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/channels/Channels.tsx:191 |
| CHANNELS | station | r | Reports (REPORTS) | Reload | yes | apps/gale-web/src/screens/channels/Channels.tsx:190 |
| CHAT | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/chat/Chat.tsx:67 |
| DETAILS | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/parity/Details.tsx:44 |
| DUTY | station | a | What happened (ACTIVITY) | Add log entry | yes | apps/gale-web/src/screens/duty/Duty.tsx:106 |
| DUTY | station | f | Forms (FORMS) | Off duty | yes | apps/gale-web/src/screens/duty/Duty.tsx:105 |
| DUTY | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/duty/Duty.tsx:107 |
| DUTY | station+operate | o | Waiting to send (OUTBOX) | On duty | yes | apps/gale-web/src/screens/duty/Duty.tsx:102 |
| FORMS | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/forms/Forms.tsx:99 |
| HEALTH | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/radio/Health.tsx:74 |
| HEARD | station | f | Forms (FORMS) | All stations \| Favourites only | no | apps/gale-web/src/screens/radio/Heard.tsx:72 |
| HEARD | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/radio/Heard.tsx:73 |
| KEYS | station | a | What happened (ACTIVITY) | Accept | yes | apps/gale-web/src/screens/keys/Keys.tsx:145 |
| KEYS | station | c | New message (COMPOSE) | Check a card | yes | apps/gale-web/src/screens/keys/Keys.tsx:147 |
| KEYS | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/keys/Keys.tsx:154 |
| KEYS | station | x | Settings (SETTINGS) | Refuse | yes | apps/gale-web/src/screens/keys/Keys.tsx:146 |
| MONTHLY | station | g | Calls we deliver for (GUARD LIST) | Read report | no | apps/gale-web/src/screens/msg/MonthlyReport.tsx:44 |
| MSG-ACTIVITY | station | c | New message (COMPOSE) | Clear view | no | apps/gale-web/src/screens/msg/Activity.tsx:176 |
| MSG-COMPOSE | station+operate | n | Details (DETAILS) | Stay | no | apps/gale-web/src/screens/Compose.tsx:682 |
| MSG-COMPOSE | station | y | Modem receive log (RX LOG) | Leave, drop it | no | apps/gale-web/src/screens/Compose.tsx:681 |
| MSG-INBOX | station | e | Parts asked for again (RESENDS) | Export | yes | apps/gale-web/src/screens/msg/Inbox.tsx:107 |
| MSG-INBOX | station | k | Calls heard (CALLS) | Got it (QSL) | yes | apps/gale-web/src/screens/msg/Inbox.tsx:102 |
| MSG-INBOX | station+operate | n | Details (DETAILS) | New | no | apps/gale-web/src/screens/msg/Inbox.tsx:110 |
| MSG-INBOX | station | r | Reports (REPORTS) | Reply | no | apps/gale-web/src/screens/msg/Inbox.tsx:109 |
| MSG-INBOX | station | u | Pass traffic on (ROUTING) | Undo | yes | apps/gale-web/src/screens/msg/Inbox.tsx:108 |
| MSG-INBOX | station | x | Settings (SETTINGS) | Done (PROCESSED) | yes | apps/gale-web/src/screens/msg/Inbox.tsx:106 |
| MSG-OUTBOX | station | a | What happened (ACTIVITY) | Send again | yes | apps/gale-web/src/screens/msg/Outbox.tsx:132 |
| MSG-OUTBOX | station | e | Parts asked for again (RESENDS) | Export | yes | apps/gale-web/src/screens/msg/Outbox.tsx:133 |
| MSG-OUTBOX | station | h | Station health (HEALTH) | Hold | yes | apps/gale-web/src/screens/msg/Outbox.tsx:129 |
| MSG-OUTBOX | station+operate | n | Details (DETAILS) | New | no | apps/gale-web/src/screens/msg/Outbox.tsx:134 |
| MSG-OUTBOX | station | r | Reports (REPORTS) | Release | yes | apps/gale-web/src/screens/msg/Outbox.tsx:130 |
| MSG-OUTBOX | station | x | Settings (SETTINGS) | Cancel | yes | apps/gale-web/src/screens/msg/Outbox.tsx:131 |
| MSG-PENDING | station | d | The scanner (RADIO) | Discard | yes | apps/gale-web/src/screens/msg/Pending.tsx:98 |
| MSG-PENDING | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/msg/Pending.tsx:103 |
| MSG-PENDING | station | u | Pass traffic on (ROUTING) | Undo | yes | apps/gale-web/src/screens/msg/Pending.tsx:102 |
| MSG-PENDING | station | x | Settings (SETTINGS) | Done | yes | apps/gale-web/src/screens/msg/Pending.tsx:95 |
| MSG-REPORTS | station | e | Parts asked for again (RESENDS) | Export | yes | apps/gale-web/src/screens/msg/Reports.tsx:162 |
| MSG-SEARCH | station | n | Details (DETAILS) | New search | no | apps/gale-web/src/screens/msg/Search.tsx:126 |
| MSG-VIEW | station | a | What happened (ACTIVITY) | Send again | yes | apps/gale-web/src/screens/msg/View.tsx:299 |
| MSG-VIEW | station+operate | c | New message (COMPOSE) | Correct | no | apps/gale-web/src/screens/msg/View.tsx:304 |
| MSG-VIEW | station | d | The scanner (RADIO) | Discard | yes | apps/gale-web/src/screens/msg/View.tsx:294 |
| MSG-VIEW | station | e | Parts asked for again (RESENDS) | Export | yes | apps/gale-web/src/screens/msg/View.tsx:296 |
| MSG-VIEW | station | k | Calls heard (CALLS) | Got it (QSL) | yes | apps/gale-web/src/screens/msg/View.tsx:290 |
| MSG-VIEW | station | r | Reports (REPORTS) | Reply | no | apps/gale-web/src/screens/msg/View.tsx:306 |
| MSG-VIEW | station | t | Practice traffic (TRAINING) | Tag | no | apps/gale-web/src/screens/msg/View.tsx:303 |
| MSG-VIEW | station | u | Pass traffic on (ROUTING) | Undo | yes | apps/gale-web/src/screens/msg/View.tsx:297 |
| MSG-VIEW | station | x | Settings (SETTINGS) | Done | yes | apps/gale-web/src/screens/msg/View.tsx:293 |
| MSG-VIEW | station | y | Modem receive log (RX LOG) | Copy groups | no | apps/gale-web/src/screens/msg/View.tsx:298 |
| NET | station | a | What happened (ACTIVITY) | Open by hand | yes | apps/gale-web/src/screens/net/Net.tsx:207 |
| NET | station+operate | c | New message (COMPOSE) | Call missing | yes | apps/gale-web/src/screens/net/Net.tsx:213 |
| NET | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/net/Net.tsx:203 |
| NET | station+operate | i | This station (STATION) | Check in | yes | apps/gale-web/src/screens/net/Net.tsx:209 |
| NET | station+operate | o | Waiting to send (OUTBOX) | Check out | yes | apps/gale-web/src/screens/net/Net.tsx:210 |
| NET | station | s | Find a message (SEARCH) | Schedule | no | apps/gale-web/src/screens/net/Net.tsx:208 |
| NET | station | x | Settings (SETTINGS) | Close net | yes | apps/gale-web/src/screens/net/Net.tsx:215 |
| RADIO | station | a | What happened (ACTIVITY) | Pick a level | no | apps/gale-web/src/screens/radio/Radio.tsx:111 |
| RADIO | station | c | New message (COMPOSE) | Record | yes | apps/gale-web/src/screens/radio/Radio.tsx:166 |
| RADIO | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/radio/Radio.tsx:169 |
| RADIO | station | h | Station health (HEALTH) | Hold | yes | apps/gale-web/src/screens/radio/Radio.tsx:163 |
| RADIO | station | r | Reports (REPORTS) | Release | yes | apps/gale-web/src/screens/radio/Radio.tsx:165 |
| RESENDS | station | d | The scanner (RADIO) | Drop | yes | apps/gale-web/src/screens/resends/Resends.tsx:150 |
| RESENDS | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/resends/Resends.tsx:166 |
| RESENDS | station | s | Find a message (SEARCH) | Send | yes | apps/gale-web/src/screens/resends/Resends.tsx:137 |
| RESENDS | station | w | Stations heard (HEARD) | When: now \| When: net slot | no | apps/gale-web/src/screens/resends/Resends.tsx:158 |
| RX-LOG | station | c | New message (COMPOSE) | Clear filters | no | apps/gale-web/src/screens/rxlog/RxLog.tsx:221 |
| RX-LOG | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/rxlog/RxLog.tsx:222 |
| RX-LOG | station | r | Reports (REPORTS) | Result | no | apps/gale-web/src/screens/rxlog/RxLog.tsx:220 |
| RX-LOG | station | s | Find a message (SEARCH) | Stream | no | apps/gale-web/src/screens/rxlog/RxLog.tsx:219 |
| RX-LOG | station | t | Practice traffic (TRAINING) | Stop | no | apps/gale-web/src/screens/rxlog/RxLog.tsx:214 |
| SCHEDULE | station | a | What happened (ACTIVITY) | Add | yes | apps/gale-web/src/screens/settings/Schedule.tsx:144 |
| SCHEDULE | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/settings/Schedule.tsx:147 |
| SETTINGS | station | a | What happened (ACTIVITY) | ALE answers OFF \| ALE answers ON | yes | apps/gale-web/src/screens/parity/Settings.tsx:293 |
| SETTINGS | station | b | Answer by itself (MACHINE MODE) | Book | no | apps/gale-web/src/screens/parity/Settings.tsx:301 |
| SETTINGS | station | c | New message (COMPOSE) | Channels | no | apps/gale-web/src/screens/parity/Settings.tsx:300 |
| SETTINGS | station | e | Parts asked for again (RESENDS) | Radio silence OFF \| Radio silence ON | yes | apps/gale-web/src/screens/parity/Settings.tsx:296 |
| SETTINGS | station | f | Forms (FORMS) | ALE follow-on replies OFF \| ALE follow-on replies ON | yes | apps/gale-web/src/screens/parity/Settings.tsx:294 |
| SETTINGS | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/parity/Settings.tsx:303 |
| SETTINGS | station | n | Details (DETAILS) | Schedule | no | apps/gale-web/src/screens/parity/Settings.tsx:299 |
| SETTINGS | station | p | Needs action (PENDING) | Steps | no | apps/gale-web/src/screens/parity/Settings.tsx:302 |
| SETTINGS | station | r | Reports (REPORTS) | Reset | yes | apps/gale-web/src/screens/parity/Settings.tsx:290 |
| SETTINGS | station | s | Find a message (SEARCH) | Services | yes | apps/gale-web/src/screens/parity/Settings.tsx:292 |
| STATION | station | a | What happened (ACTIVITY) | Service call | yes | apps/gale-web/src/screens/Station.tsx:139 |
| STATION | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/Station.tsx:140 |
| STEPS | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/steps/Steps.tsx:183 |
| STEPS | station | r | Reports (REPORTS) | Run test | yes | apps/gale-web/src/screens/steps/Steps.tsx:182 |
| STEPS | station | v | Recordings (CAPTURES) | Service | no | apps/gale-web/src/screens/steps/Steps.tsx:181 |
| TRAINING | station | g | Calls we deliver for (GUARD LIST) | Read again | no | apps/gale-web/src/screens/training/Training.tsx:54 |
| TUNER | station | 1 | Monthly station report (MONTHLY) | Antenna 1 | yes | apps/gale-web/src/screens/tuner/Tuner.tsx:184 |
| TUNER | station | 2 | Plain chat (CHAT) | Antenna 2 | yes | apps/gale-web/src/screens/tuner/Tuner.tsx:185 |
| TUNER | station | b | Answer by itself (MACHINE MODE) | Bypass | yes | apps/gale-web/src/screens/tuner/Tuner.tsx:183 |
| TUNER | station | f | Forms (FORMS) | Full tune | yes | apps/gale-web/src/screens/tuner/Tuner.tsx:177 |
| TUNER | station | g | Calls we deliver for (GUARD LIST) | Ask again \| Read again | no | apps/gale-web/src/screens/tuner/Tuner.tsx:170 |
| TUNER | station | m | Received (INBOX) | Memory tune | yes | apps/gale-web/src/screens/tuner/Tuner.tsx:176 |
| TUNER | station | r | Reports (REPORTS) | Recall | yes | apps/gale-web/src/screens/tuner/Tuner.tsx:182 |
| TUNER | station | s | Find a message (SEARCH) | Store | yes | apps/gale-web/src/screens/tuner/Tuner.tsx:186 |
| TUNER | station | t | Practice traffic (TRAINING) | Tune (a transmit) | yes | apps/gale-web/src/screens/tuner/Tuner.tsx:187 |
| guide | station | a | What happened (ACTIVITY) | AUXFOG 1.1 | no | apps/gale-web/src/screens/guide/Guide.tsx:354 |
| guide | station | f | Forms (FORMS) | NIFOG 2.02 | no | apps/gale-web/src/screens/guide/Guide.tsx:353 |
| guide | station+operate | n | Details (DETAILS) | Next step | no | apps/gale-web/src/screens/guide/Guide.tsx:363 |

### 3.2 Case pairs (K5)

| Screen | Key | Lower | Upper | Related | file:line |
|---|---|---|---|---|---|
| MSG-INBOX | k | Got it (QSL) | Got it + receipt | yes | apps/gale-web/src/screens/msg/Inbox.tsx:105 |
| MSG-PENDING | d | Discard | Discard all | yes | apps/gale-web/src/screens/msg/Pending.tsx:99 |
| MSG-PENDING | x | Done | All done | yes | apps/gale-web/src/screens/msg/Pending.tsx:96 |
| MSG-VIEW | k | Got it (QSL) | Got it + receipt | yes | apps/gale-web/src/screens/msg/View.tsx:292 |
| NET | c | Call missing | Call full roster | yes | apps/gale-web/src/screens/net/Net.tsx:214 |
| RADIO | h | Hold | Hold a window | yes | apps/gale-web/src/screens/radio/Radio.tsx:164 |
| guide | n | Next step | New conversation | NO | apps/gale-web/src/screens/guide/Guide.tsx:359 |

### 3.3 One command, several places (K8)

| Screen | Layer | Command | Shown as |
|---|---|---|---|
| MAIN | operate | MSG-COMPOSE | rail c, F-key bar F2, action bar c |
| MAIN | operate | MSG-INBOX | rail m, F-key bar F3, action bar m |
| MAIN | operate | MSG-OUTBOX | rail o, F-key bar F5, action bar o |
| MAIN | station | BBS-ROUTES | rail u, F-key bar F9, action bar u |
| MAIN | station | MSG-ACTIVITY | rail a, F-key bar F7, action bar a |
| MAIN | station | MSG-COMPOSE | rail c, F-key bar F2, action bar c |
| MAIN | station | MSG-INBOX | rail m, F-key bar F3, action bar m |
| MAIN | station | MSG-OUTBOX | rail o, F-key bar F5, action bar o |
| MAIN | station | MSG-PENDING | rail p, F-key bar F4, action bar p |
| MAIN | station | MSG-SEARCH | rail s, F-key bar F6, action bar s |
| MSG-INBOX | operate | MSG-COMPOSE | rail c, F-key bar F2, action bar n |
| MSG-INBOX | station | MSG-COMPOSE | rail c, F-key bar F2, action bar n |
| MSG-OUTBOX | operate | MSG-COMPOSE | rail c, F-key bar F2, action bar n |
| MSG-OUTBOX | station | MSG-COMPOSE | rail c, F-key bar F2, action bar n |
| CALLS | station | HEARD | rail w, action bar s |
| DETAILS | station | CALLS | rail k, action bar k |
| DETAILS | station | HEALTH | rail h, action bar h |
| DETAILS | station | HEARD | rail w, action bar w |
| FORMS | station | KEYS | rail j, action bar j |
| MAIN | operate | CHAT | rail 2, action bar 2 |
| MAIN | operate | DETAILS | rail n, action bar n |
| MAIN | operate | DUTY | rail 0, action bar 0 |
| MAIN | operate | MONTHLY | rail 1, action bar 1 |
| MAIN | operate | NET | rail z, action bar z |
| MAIN | operate | STATION | rail i, action bar i |
| MAIN | station | BBS-GUARD | rail g, action bar g |
| MAIN | station | BBS-SETUP | rail b, action bar b |
| MAIN | station | CALLS | rail k, action bar k |
| MAIN | station | CAPTURES | rail v, action bar v |
| MAIN | station | CHAT | rail 2, action bar 2 |
| MAIN | station | DETAILS | rail n, action bar n |
| MAIN | station | DUTY | rail 0, action bar 0 |
| MAIN | station | FORMS | rail f, action bar f |
| MAIN | station | HEALTH | rail h, action bar h |
| MAIN | station | HEARD | rail w, action bar w |
| MAIN | station | KEYS | rail j, action bar j |
| MAIN | station | MONTHLY | rail 1, action bar 1 |
| MAIN | station | MSG-REPORTS | rail r, action bar r |
| MAIN | station | NET | rail z, action bar z |
| MAIN | station | RADIO | rail d, action bar d |
| MAIN | station | RESENDS | rail e, action bar e |
| MAIN | station | RX-LOG | rail y, action bar y |
| MAIN | station | SETTINGS | rail x, action bar x |
| MAIN | station | STATION | rail i, action bar i |
| MAIN | station | TRAINING | rail t, action bar t |
| MAIN | station | TUNER | rail l, action bar l |

### 3.4 Letters whose meaning changes between screens

| Key | Meanings (screens) |
|---|---|
|   | flip: BBS-SETUP; off / on: SETTINGS |
| / | days: MSG-REPORTS; events of: MSG-ACTIVITY; fields: MSG-SEARCH; find: MSG-INBOX/MSG-OUTBOX/SETTINGS; station: CALLS |
| 1 | MAIN opens monthly station report: MAIN; antenna 1: TUNER |
| 2 | MAIN opens plain chat: MAIN; antenna 2: TUNER |
| A | play: CAPTURES/RX-LOG; send all: RESENDS |
| D | discard all: MSG-PENDING; hide confirmed delivery: MSG-INBOX |
| E | edit page: guide; edit template: FORMS |
| I | import: BOOK; install cipher: KEYS |
| P | purge: BBS-SETUP; show done: MSG-INBOX |
| R | put back: FORMS; put back as built: guide; re-run: BBS-ROUTES; remove cipher: KEYS; start the practice over: TRAINING |
| X | all done: MSG-PENDING; mark all done: DEV-CONFIRM |
| a | MAIN opens what happened: MAIN; accept: KEYS; add: BBS-GUARD/BBS-ROUTES/BOOK/CHANNELS/SCHEDULE; add log entry: DUTY; ale answers off \| ale answers on: SETTINGS; auxfog 1.1: guide; open by hand: NET; pick a level: RADIO; send again: MSG-OUTBOX/MSG-VIEW; service call: STATION |
| b | MAIN opens answer by itself: MAIN; book: SETTINGS; bypass: TUNER |
| c | MAIN opens new message: MAIN; call missing: NET; channels: SETTINGS; check a card: KEYS; clear filters: RX-LOG; clear view: MSG-ACTIVITY; correct: MSG-VIEW; record: RADIO |
| d | MAIN opens the scanner: MAIN; discard: MSG-PENDING/MSG-VIEW; drop: RESENDS |
| e | MAIN opens parts asked for again: MAIN; export: BOOK/MSG-INBOX/MSG-OUTBOX/MSG-REPORTS/MSG-VIEW; radio silence off \| radio silence on: SETTINGS |
| f | MAIN opens forms: MAIN; ale follow-on replies off \| ale follow-on replies on: SETTINGS; all stations \| favourites only: HEARD; full tune: TUNER; nifog 2.02: guide; off duty: DUTY |
| g | MAIN opens calls we deliver for: MAIN; ask again \| read again: TUNER; read again: BBS-GUARD/BBS-ROUTES/BBS-SETUP/BOOK/CALLS/CAPTURES/CHANNELS/CHAT/DETAILS/DUTY/FORMS/HEALTH/HEARD/KEYS/MSG-PENDING/NET/RADIO/RESENDS/RX-LOG/SCHEDULE/SETTINGS/STATION/STEPS/TRAINING; read report: MONTHLY |
| h | MAIN opens station health: MAIN; health: DETAILS; hold: MSG-OUTBOX/RADIO |
| i | MAIN opens this station: MAIN; check in: NET |
| j | MAIN opens keymasters and cards: MAIN; keymasters: FORMS |
| k | MAIN opens calls heard: MAIN; calls: DETAILS; got it: MSG-INBOX/MSG-VIEW |
| l | MAIN opens antenna tuner: MAIN; ale call: BOOK |
| m | MAIN opens received: MAIN; memory tune: TUNER |
| n | MAIN opens details: MAIN; new: MSG-INBOX/MSG-OUTBOX; new search: MSG-SEARCH; next step: guide; schedule: SETTINGS; stay: MSG-COMPOSE |
| o | MAIN opens waiting to send: MAIN; check out: NET; on duty: DUTY; routing off \| routing on: BBS-ROUTES |
| p | MAIN opens needs action: MAIN; steps: SETTINGS |
| r | MAIN opens reports: MAIN; end link: BOOK; recall: TUNER; release: MSG-OUTBOX/RADIO; reload: CHANNELS; reply: MSG-INBOX/MSG-VIEW; reset: SETTINGS; result: RX-LOG; run test: STEPS |
| s | MAIN opens find a message: MAIN; save: BBS-SETUP; schedule: NET; send: RESENDS; services: SETTINGS; stations heard: CALLS; store: TUNER; stream: RX-LOG |
| t | MAIN opens practice traffic: MAIN; add heard: BOOK; address: BOOK; leave practice traffic \| enter practice traffic: TRAINING; stop: CAPTURES/RX-LOG; tag: MSG-VIEW; tune: TUNER |
| u | MAIN opens pass traffic on: MAIN; undo: BBS-ROUTES/MSG-INBOX/MSG-PENDING/MSG-VIEW |
| v | MAIN opens recordings: MAIN; service: STEPS |
| w | MAIN opens stations heard: MAIN; stations: DETAILS; when: now \| when: net slot: RESENDS |
| x | MAIN opens settings: MAIN; all stations: CALLS; cancel: MSG-OUTBOX; close net: NET; done: MSG-INBOX/MSG-PENDING/MSG-VIEW; refuse: KEYS |
| y | MAIN opens modem receive log: MAIN; copy groups: MSG-VIEW; leave, drop it: MSG-COMPOSE |

### 3.5 Keys with no mnemonic, or a weak one

Rule: pass: a conventional key name (Enter, Esc, Delete, Tab, arrows, Page keys, Home, End, /, ?, F-keys); strong: the key is the first letter of the label's first word; ok: the first letter of a later word, or a digit that is in the label, or a Shift variant of a lowercase key whose action shares a word; weak: the letter is inside a word but is no word's first letter; none: otherwise. Words come from the label as drawn plus its code in brackets; stop words (a, the, of, to, by, for, and, ...) are ignored.

| Screen | Key | Action | Level | Why | file:line |
|---|---|---|---|---|---|
| MAIN | m | Received | none | only the first letter of 'MSG' in the internal screen id MSG-INBOX, which the operator does not see | apps/gale-web/src/screens/Main.tsx:132 |
| MAIN | z | Run a net | none | no word of the label starts with or holds 'z' | apps/gale-web/src/screens/Main.tsx:132 |
| MAIN | 0 | Duty and station log | none | a digit with no digit in the label | apps/gale-web/src/screens/Main.tsx:132 |
| MAIN | 1 | Monthly station report | none | a digit with no digit in the label | apps/gale-web/src/screens/Main.tsx:132 |
| MAIN | 2 | Plain chat | none | a digit with no digit in the label | apps/gale-web/src/screens/Main.tsx:132 |
| MAIN | b | Answer by itself | none | only the first letter of 'BBS' in the internal screen id BBS-SETUP, which the operator does not see | apps/gale-web/src/screens/Main.tsx:132 |
| MAIN | l | Antenna tuner | none | no word of the label starts with or holds 'l' | apps/gale-web/src/screens/Main.tsx:132 |
| MAIN | k | Calls heard | none | no word of the label starts with or holds 'k' | apps/gale-web/src/screens/Main.tsx:132 |
| MAIN | w | Stations heard | none | no word of the label starts with or holds 'w' | apps/gale-web/src/screens/Main.tsx:132 |
| MAIN | v | Recordings | none | no word of the label starts with or holds 'v' | apps/gale-web/src/screens/Main.tsx:132 |
| MAIN | y | Modem receive log | none | no word of the label starts with or holds 'y' | apps/gale-web/src/screens/Main.tsx:132 |
| MAIN | n | Details | none | no word of the label starts with or holds 'n' | apps/gale-web/src/screens/Main.tsx:132 |
| MAIN | x | Settings | none | no word of the label starts with or holds 'x' | apps/gale-web/src/screens/Main.tsx:132 |
| MAIN | j | Keymasters and cards | none | no word of the label starts with or holds 'j' | apps/gale-web/src/screens/Main.tsx:132 |
| MSG-COMPOSE | y | Leave, drop it | none | no word of the label starts with or holds 'y' | apps/gale-web/src/screens/Compose.tsx:681 |
| MSG-COMPOSE | n | Stay | none | no word of the label starts with or holds 'n' | apps/gale-web/src/screens/Compose.tsx:682 |
| MSG-COMPOSE | Ctrl+Shift+V | Paste copied | none | no word of the label starts with or holds 'V' | apps/gale-web/src/screens/Compose.tsx:686 |
| DEV-CONFIRM | X | Mark all done | none | no word of the label starts with or holds 'X' | apps/gale-web/src/screens/DevConfirm.tsx:15 |
| BBS-ROUTES | - | Up | none | no word of the label starts with or holds '-' | apps/gale-web/src/screens/bbs/BbsRoutes.tsx:184 |
| DUTY | o | On duty | none | no word of the label starts with or holds 'o' | apps/gale-web/src/screens/duty/Duty.tsx:102 |
| FORMS | R | Put back | none | no word of the label starts with or holds 'R' | apps/gale-web/src/screens/forms/Forms.tsx:97 |
| FORMS | j | Keymasters | none | no word of the label starts with or holds 'j' | apps/gale-web/src/screens/forms/Forms.tsx:98 |
| guide | R | Put back as built | none | no word of the label starts with or holds 'R' | apps/gale-web/src/screens/guide/Guide.tsx:366 |
| KEYS | x | Refuse | none | no word of the label starts with or holds 'x' | apps/gale-web/src/screens/keys/Keys.tsx:146 |
| MSG-INBOX | k | Got it (QSL) | none | no word of the label starts with or holds 'k' | apps/gale-web/src/screens/msg/Inbox.tsx:102 |
| MSG-INBOX | x | Done (PROCESSED) | none | no word of the label starts with or holds 'x' | apps/gale-web/src/screens/msg/Inbox.tsx:106 |
| MSG-INBOX | P | Show done | none | no word of the label starts with or holds 'P' | apps/gale-web/src/screens/msg/Inbox.tsx:114 |
| MONTHLY | g | Read report | none | no word of the label starts with or holds 'g' | apps/gale-web/src/screens/msg/MonthlyReport.tsx:44 |
| MSG-OUTBOX | x | Cancel | none | no word of the label starts with or holds 'x' | apps/gale-web/src/screens/msg/Outbox.tsx:131 |
| MSG-PENDING | x | Done | none | no word of the label starts with or holds 'x' | apps/gale-web/src/screens/msg/Pending.tsx:95 |
| MSG-VIEW | k | Got it (QSL) | none | no word of the label starts with or holds 'k' | apps/gale-web/src/screens/msg/View.tsx:290 |
| MSG-VIEW | x | Done | none | no word of the label starts with or holds 'x' | apps/gale-web/src/screens/msg/View.tsx:293 |
| NET | i | Check in | none | no word of the label starts with or holds 'i' | apps/gale-web/src/screens/net/Net.tsx:209 |
| NET | x | Close net | none | no word of the label starts with or holds 'x' | apps/gale-web/src/screens/net/Net.tsx:215 |
| DETAILS | k | Calls | none | no word of the label starts with or holds 'k' | apps/gale-web/src/screens/parity/Details.tsx:41 |
| DETAILS | w | Stations | none | no word of the label starts with or holds 'w' | apps/gale-web/src/screens/parity/Details.tsx:42 |
| SETTINGS | n | Schedule | none | no word of the label starts with or holds 'n' | apps/gale-web/src/screens/parity/Settings.tsx:299 |
| CALLS | x | All stations | none | no word of the label starts with or holds 'x' | apps/gale-web/src/screens/radio/Calls.tsx:85 |
| RADIO | a | Pick a level | none | no word of the label starts with or holds 'a' | apps/gale-web/src/screens/radio/Radio.tsx:111 |
| RADIO | ] | Level up | none | no word of the label starts with or holds ']' | apps/gale-web/src/screens/radio/Radio.tsx:112 |
| RADIO | [ | Level down | none | no word of the label starts with or holds '[' | apps/gale-web/src/screens/radio/Radio.tsx:113 |
| BOOK | t | Address | none | no word of the label starts with or holds 't' | apps/gale-web/src/screens/settings/Book.tsx:326 |
| BOOK | r | End link | none | no word of the label starts with or holds 'r' | apps/gale-web/src/screens/settings/Book.tsx:343 |
| BOOK | t | Add heard | none | no word of the label starts with or holds 't' | apps/gale-web/src/screens/settings/Book.tsx:344 |
| MAIN | i | This station | weak | 'i' is inside 'station' | apps/gale-web/src/screens/Main.tsx:132 |
| MAIN | u | Pass traffic on | weak | 'u' is inside 'ROUTING' | apps/gale-web/src/screens/Main.tsx:132 |
| MAIN | e | Parts asked for again | weak | 'e' is inside 'asked' | apps/gale-web/src/screens/Main.tsx:132 |
| MAIN | d | The scanner | weak | 'd' is inside 'RADIO' | apps/gale-web/src/screens/Main.tsx:132 |
| MSG-COMPOSE | Alt+R | Procedure | weak | 'r' is inside 'Procedure' | apps/gale-web/src/screens/Compose.tsx:688 |
| (unrouted: Placeholder) | q | Start | weak | q is the usual quit key; the label says Start | apps/gale-web/src/screens/Placeholder.tsx:13 |
| STATION | a | Service call | weak | 'a' is inside 'call' | apps/gale-web/src/screens/Station.tsx:139 |
| STATION | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/Station.tsx:140 |
| BBS-GUARD | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/bbs/BbsGuard.tsx:117 |
| BBS-GUARD | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/bbs/BbsGuard.tsx:128 |
| BBS-ROUTES | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/bbs/BbsRoutes.tsx:193 |
| BBS-SETUP | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/bbs/BbsSetup.tsx:127 |
| CHANNELS | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/channels/Channels.tsx:191 |
| CHAT | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/chat/Chat.tsx:67 |
| DUTY | f | Off duty | weak | 'f' is inside 'Off' | apps/gale-web/src/screens/duty/Duty.tsx:105 |
| DUTY | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/duty/Duty.tsx:107 |
| FORMS | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/forms/Forms.tsx:99 |
| guide | f | NIFOG 2.02 | weak | 'f' is inside 'NIFOG' | apps/gale-web/src/screens/guide/Guide.tsx:353 |
| guide | q | Start | weak | q is the usual quit key; the label says Start | apps/gale-web/src/screens/guide/Guide.tsx:372 |
| KEYS | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/keys/Keys.tsx:154 |
| MSG-PENDING | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/msg/Pending.tsx:103 |
| MSG-VIEW | y | Copy groups | weak | 'y' is inside 'Copy' | apps/gale-web/src/screens/msg/View.tsx:298 |
| NET | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/net/Net.tsx:203 |
| NET | a | Open by hand | weak | 'a' is inside 'hand' | apps/gale-web/src/screens/net/Net.tsx:207 |
| NET | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/net/Net.tsx:216 |
| DETAILS | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/parity/Details.tsx:44 |
| SETTINGS | e | Radio silence OFF \| Radio silence ON | weak | 'e' is inside 'silence' | apps/gale-web/src/screens/parity/Settings.tsx:296 |
| SETTINGS | p | Steps | weak | 'p' is inside 'Steps' | apps/gale-web/src/screens/parity/Settings.tsx:302 |
| SETTINGS | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/parity/Settings.tsx:303 |
| CALLS | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/radio/Calls.tsx:86 |
| CAPTURES | A | Play | weak | 'A' is inside 'Play' | apps/gale-web/src/screens/radio/Captures.tsx:220 |
| CAPTURES | t | Stop | weak | 't' is inside 'Stop' | apps/gale-web/src/screens/radio/Captures.tsx:221 |
| CAPTURES | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/radio/Captures.tsx:222 |
| HEALTH | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/radio/Health.tsx:74 |
| HEARD | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/radio/Heard.tsx:73 |
| RADIO | c | Record | weak | 'c' is inside 'Record' | apps/gale-web/src/screens/radio/Radio.tsx:166 |
| RADIO | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/radio/Radio.tsx:169 |
| RADIO | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/radio/Radio.tsx:172 |
| RESENDS | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/resends/Resends.tsx:166 |
| RX-LOG | A | Play | weak | 'A' is inside 'Play' | apps/gale-web/src/screens/rxlog/RxLog.tsx:213 |
| RX-LOG | t | Stop | weak | 't' is inside 'Stop' | apps/gale-web/src/screens/rxlog/RxLog.tsx:214 |
| RX-LOG | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/rxlog/RxLog.tsx:222 |
| BOOK | l | ALE call | weak | 'l' is inside 'ALE' | apps/gale-web/src/screens/settings/Book.tsx:342 |
| BOOK | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/settings/Book.tsx:345 |
| SCHEDULE | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/settings/Schedule.tsx:147 |
| STEPS | v | Service | weak | 'v' is inside 'Service' | apps/gale-web/src/screens/steps/Steps.tsx:181 |
| STEPS | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/steps/Steps.tsx:183 |
| TRAINING | R | Start the practice over | weak | 'R' is inside 'Start' | apps/gale-web/src/screens/training/Training.tsx:51 |
| TRAINING | g | Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/training/Training.tsx:54 |
| TUNER | g | Ask again \| Read again | weak | 'g' is inside 'again' | apps/gale-web/src/screens/tuner/Tuner.tsx:170 |

## 4. Frame keys (every screen)

| Key | What it does | file:line |
|---|---|---|
| Ctrl+= / Ctrl++ | text bigger | apps/gale-web/src/keys.ts:86 |
| Ctrl+- | text smaller | apps/gale-web/src/keys.ts:87 |
| Ctrl+0 | text size as it was | apps/gale-web/src/keys.ts:88 |
| Shift+F1 | Keys and states (HELP) | apps/gale-web/src/keys.ts:91 |
| F1..F12 | frame F-key (the screen's own F-key, see the F-key bar) | apps/gale-web/src/keys.ts:92 |
| Ctrl+R/W/L/P/S/F | swallowed (browser keys), unless the screen binds it | apps/gale-web/src/keys.ts:95 |
| Esc | back one screen (in a field: leave the field; with a box open: close it) | apps/gale-web/src/keys.ts:109 |
| ? | the guide page for this screen | apps/gale-web/src/keys.ts:110 |
| q | the start screen (MAIN) | apps/gale-web/src/keys.ts:111 |
| screen letters (MAIN only) | open the screen the letter names | apps/gale-web/src/keys.ts:113 |

### F-key bar, operate layer

| F-key | Label | file:line |
|---|---|---|
| F1 | Guide | apps/gale-web/src/screens.ts:151 |
| F2 | New message | apps/gale-web/src/screens.ts:152 |
| F3 | Received | apps/gale-web/src/screens.ts:153 |
| F5 | Waiting to send | apps/gale-web/src/screens.ts:155 |
| F8 | Station setup | apps/gale-web/src/screens.ts:159 |
| F10 | Start | apps/gale-web/src/screens.ts:161 |
| F11 | EMCON | apps/gale-web/src/screens.ts:162 |
| F12 | Theme | apps/gale-web/src/screens.ts:163 |

### F-key bar, station layer

| F-key | Label | file:line |
|---|---|---|
| F1 | Guide | apps/gale-web/src/screens.ts:151 |
| F2 | New message | apps/gale-web/src/screens.ts:152 |
| F3 | Received | apps/gale-web/src/screens.ts:153 |
| F4 | Needs action | apps/gale-web/src/screens.ts:154 |
| F5 | Waiting to send | apps/gale-web/src/screens.ts:155 |
| F6 | Find a message | apps/gale-web/src/screens.ts:156 |
| F7 | What happened | apps/gale-web/src/screens.ts:157 |
| F8 | Back to operate | apps/gale-web/src/screens.ts:159 |
| F9 | Pass traffic on | apps/gale-web/src/screens.ts:160 |
| F10 | Start | apps/gale-web/src/screens.ts:161 |
| F11 | EMCON | apps/gale-web/src/screens.ts:162 |
| F12 | Theme | apps/gale-web/src/screens.ts:163 |

### Key rail, operate layer (drawn on every screen; a letter opens its screen on MAIN only)

| Rail key | Screen | Label |
|---|---|---|
| F10 | MAIN | Start (MAIN) |
| m | MSG-INBOX | Received (INBOX) |
| c | MSG-COMPOSE | New message (COMPOSE) |
| z | NET | Run a net (NET) |
| 0 | DUTY | Duty and station log (DUTY) |
| 1 | MONTHLY | Monthly station report (MONTHLY) |
| 2 | CHAT | Plain chat (CHAT) |
| o | MSG-OUTBOX | Waiting to send (OUTBOX) |
| i | STATION | This station (STATION) |
| n | DETAILS | Details (DETAILS) |

### Key rail, station layer (drawn on every screen; a letter opens its screen on MAIN only)

| Rail key | Screen | Label |
|---|---|---|
| F10 | MAIN | Start (MAIN) |
| m | MSG-INBOX | Received (INBOX) |
| c | MSG-COMPOSE | New message (COMPOSE) |
| z | NET | Run a net (NET) |
| 0 | DUTY | Duty and station log (DUTY) |
| 1 | MONTHLY | Monthly station report (MONTHLY) |
| 2 | CHAT | Plain chat (CHAT) |
| o | MSG-OUTBOX | Waiting to send (OUTBOX) |
| i | STATION | This station (STATION) |
| p | MSG-PENDING | Needs action (PENDING) |
| s | MSG-SEARCH | Find a message (SEARCH) |
| a | MSG-ACTIVITY | What happened (ACTIVITY) |
| r | MSG-REPORTS | Reports (REPORTS) |
| b | BBS-SETUP | Answer by itself (MACHINE MODE) |
| g | BBS-GUARD | Calls we deliver for (GUARD LIST) |
| u | BBS-ROUTES | Pass traffic on (ROUTING) |
| l | TUNER | Antenna tuner (TUNER) |
| e | RESENDS | Parts asked for again (RESENDS) |
| t | TRAINING | Practice traffic (TRAINING) |
| k | CALLS | Calls heard (CALLS) |
| w | HEARD | Stations heard (HEARD) |
| d | RADIO | The scanner (RADIO) |
| h | HEALTH | Station health (HEALTH) |
| v | CAPTURES | Recordings (CAPTURES) |
| y | RX-LOG | Modem receive log (RX LOG) |
| n | DETAILS | Details (DETAILS) |
| x | SETTINGS | Settings (SETTINGS) |
| None | SCHEDULE | Net schedule (SCHEDULE) |
| None | CHANNELS | Channels (CHANNELS) |
| None | BOOK | Station book (BOOK) |
| None | STEPS | Station steps (STEPS) |
| f | FORMS | Forms (FORMS) |
| j | KEYS | Keymasters and cards (KEYS) |

## 5. Bindings per screen

`Where shown` is what the script can see (action bar, body text); every action's help line shows on hover. `Key in spec list` = that key letter is in the core spec's list (gale-web-screens.md:53-54; the letter only, not the action); `Std` = standard basis. Layer: `op` Operate, `st` Station, `both` is on MAIN's letters.

### MAIN (Start (MAIN))

Layer: both. File: apps/gale-web/src/screens/Main.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| 0 | Duty and station log [op+st] |  | action bar: 0 Duty and station log | none (a digit with no digit in the label) | no | none found | apps/gale-web/src/screens/Main.tsx:132 |
| 1 | Monthly station report [op+st] |  | action bar: 1 Monthly station report | none (a digit with no digit in the label) | no | none found | apps/gale-web/src/screens/Main.tsx:132 |
| 2 | Plain chat [op+st] |  | action bar: 2 Plain chat | none (a digit with no digit in the label) | no | none found | apps/gale-web/src/screens/Main.tsx:132 |
| a | What happened [st] |  | action bar: a What happened | ok (first letter of 'ACTIVITY') | yes | none found | apps/gale-web/src/screens/Main.tsx:132 |
| b | Answer by itself [st] |  | action bar: b Answer by itself | none (only the first letter of 'BBS' in the internal screen id BBS-SETUP, which the operator does not see) | yes | none found | apps/gale-web/src/screens/Main.tsx:132 |
| c | New message [op+st] |  | action bar: c New message; body text apps/gale-web/src/screens/Main.tsx:274 | ok (first letter of 'COMPOSE') | yes | none found | apps/gale-web/src/screens/Main.tsx:132 |
| d | The scanner [st] |  | action bar: d The scanner | weak ('d' is inside 'RADIO') | no | none found | apps/gale-web/src/screens/Main.tsx:132 |
| e | Parts asked for again [st] |  | action bar: e Parts asked for again | weak ('e' is inside 'asked') | yes | none found | apps/gale-web/src/screens/Main.tsx:132 |
| f | Forms [st] |  | action bar: f Forms | strong (first letter of 'Forms') | no | none found | apps/gale-web/src/screens/Main.tsx:132 |
| g | Calls we deliver for [st] |  | action bar: g Calls we deliver for | ok (first letter of 'GUARD') | yes | none found | apps/gale-web/src/screens/Main.tsx:132 |
| h | Station health [st] |  | action bar: h Station health | ok (first letter of 'health') | no | none found | apps/gale-web/src/screens/Main.tsx:132 |
| i | This station [op+st] |  | action bar: i This station | weak ('i' is inside 'station') | no | none found | apps/gale-web/src/screens/Main.tsx:132 |
| j | Keymasters and cards [st] |  | action bar: j Keymasters and cards | none (no word of the label starts with or holds 'j') | no | none found | apps/gale-web/src/screens/Main.tsx:132 |
| k | Calls heard [st] |  | action bar: k Calls heard | none (no word of the label starts with or holds 'k') | no | none found | apps/gale-web/src/screens/Main.tsx:132 |
| l | Antenna tuner [st] |  | action bar: l Antenna tuner | none (no word of the label starts with or holds 'l') | no | none found | apps/gale-web/src/screens/Main.tsx:132 |
| m | Received [op+st] |  | action bar: m Received; body text apps/gale-web/src/screens/Main.tsx:274 | none (only the first letter of 'MSG' in the internal screen id MSG-INBOX, which the operator does not see) | yes | none found | apps/gale-web/src/screens/Main.tsx:132 |
| n | Details [op+st] |  | action bar: n Details; body text apps/gale-web/src/screens/Main.tsx:274 | none (no word of the label starts with or holds 'n') | no | none found | apps/gale-web/src/screens/Main.tsx:132 |
| o | Waiting to send [op+st] |  | action bar: o Waiting to send; body text apps/gale-web/src/screens/Main.tsx:274 | ok (first letter of 'OUTBOX') | yes | none found | apps/gale-web/src/screens/Main.tsx:132 |
| p | Needs action [st] |  | action bar: p Needs action | ok (first letter of 'PENDING') | yes | none found | apps/gale-web/src/screens/Main.tsx:132 |
| r | Reports [st] |  | action bar: r Reports | strong (first letter of 'Reports') | yes | none found | apps/gale-web/src/screens/Main.tsx:132 |
| s | Find a message [st] |  | action bar: s Find a message | ok (first letter of 'SEARCH') | yes | none found | apps/gale-web/src/screens/Main.tsx:132 |
| t | Practice traffic [st] |  | action bar: t Practice traffic | ok (first letter of 'traffic') | no | none found | apps/gale-web/src/screens/Main.tsx:132 |
| u | Pass traffic on [st] |  | action bar: u Pass traffic on | weak ('u' is inside 'ROUTING') | yes | none found | apps/gale-web/src/screens/Main.tsx:132 |
| v | Recordings [st] |  | action bar: v Recordings | none (no word of the label starts with or holds 'v') | no | none found | apps/gale-web/src/screens/Main.tsx:132 |
| w | Stations heard [st] |  | action bar: w Stations heard | none (no word of the label starts with or holds 'w') | no | none found | apps/gale-web/src/screens/Main.tsx:132 |
| x | Settings [st] |  | action bar: x Settings | none (no word of the label starts with or holds 'x') | no | none found | apps/gale-web/src/screens/Main.tsx:132 |
| y | Modem receive log [st] |  | action bar: y Modem receive log | none (no word of the label starts with or holds 'y') | no | none found | apps/gale-web/src/screens/Main.tsx:132 |
| z | Run a net [op+st] |  | action bar: z Run a net | none (no word of the label starts with or holds 'z') | no | none found | apps/gale-web/src/screens/Main.tsx:132 |
| ? | Guide [] |  | action bar: ? Guide | pass (conventional key name) | no | none found | apps/gale-web/src/screens/Main.tsx:142 |
| Alt+t | Trim off \| Trim the scan [] | yes | action bar: Alt+t Trim off \| Trim the scan | strong (first letter of 'Trim') | no | none found | apps/gale-web/src/screens/Main.tsx:146 |
| Escape | Close [] |  | action bar: Escape Close | pass (conventional key name) | no | none found | apps/gale-web/src/screens/Main.tsx:191 |
| Enter | Open in MSG-VIEW [] |  | action bar: Enter Open in MSG-VIEW | pass (conventional key name) | no | none found | apps/gale-web/src/screens/Main.tsx:192 |
| Up/Down | Pick a Received row [] |  | not drawn on the action bar | pass (conventional key name) | no | none found | apps/gale-web/src/screens/Main.tsx:195 |
| ArrowUp | Previous Received row [] |  | not drawn on the action bar | pass (conventional key name) | no | none found | apps/gale-web/src/screens/Main.tsx:196 |
| Enter | Details [] |  | not drawn on the action bar | pass (conventional key name) | no | none found | apps/gale-web/src/screens/Main.tsx:197 |

### (unrouted: Placeholder)

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/Placeholder.tsx:12 |
| q | Start |  | action bar: q Start | weak (q is the usual quit key; the label says Start) | no | none found | apps/gale-web/src/screens/Placeholder.tsx:13 |
| ? | Guide |  | action bar: ? Guide | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/Placeholder.tsx:14 |

### BBS-GUARD (Calls we deliver for (GUARD LIST))

Layer: station. File: apps/gale-web/src/screens/bbs/BbsGuard.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Esc | Close \| Back |  | action bar: Esc Close \| Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/bbs/BbsGuard.tsx:106 |
| Ctrl+Enter | Save | yes | action bar: Ctrl+Enter Save | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/bbs/BbsGuard.tsx:109 |
| a | Add | yes | action bar: a Add; body text apps/gale-web/src/screens/bbs/BbsGuard.tsx:5 | strong (first letter of 'Add') | no | none found | apps/gale-web/src/screens/bbs/BbsGuard.tsx:113 |
| Enter | Edit | yes | action bar: Enter Edit | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/bbs/BbsGuard.tsx:114 |
| Del | Remove | yes | action bar: Del Remove | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/bbs/BbsGuard.tsx:115 |
| Tab | Alias map |  | action bar: Tab Alias map | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/bbs/BbsGuard.tsx:116 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/bbs/BbsGuard.tsx:117 |
| a | Add | yes | action bar: a Add; body text apps/gale-web/src/screens/bbs/BbsGuard.tsx:5 | strong (first letter of 'Add') | no | none found | apps/gale-web/src/screens/bbs/BbsGuard.tsx:124 |
| Enter | Edit | yes | action bar: Enter Edit | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/bbs/BbsGuard.tsx:125 |
| Del | Remove | yes | action bar: Del Remove | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/bbs/BbsGuard.tsx:126 |
| Tab | Guard list |  | action bar: Tab Guard list | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/bbs/BbsGuard.tsx:127 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/bbs/BbsGuard.tsx:128 |

### BBS-ROUTES (Pass traffic on (ROUTING))

Layer: station. File: apps/gale-web/src/screens/bbs/BbsRoutes.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Esc | Close \| Back |  | action bar: Esc Close \| Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/bbs/BbsRoutes.tsx:176 |
| Ctrl+Enter | Save the rule \| Set it | yes | action bar: Ctrl+Enter Save the rule \| Set it | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/bbs/BbsRoutes.tsx:178 |
| a | Add | yes | action bar: a Add | strong (first letter of 'Add') | no | none found | apps/gale-web/src/screens/bbs/BbsRoutes.tsx:181 |
| Enter | Edit | yes | action bar: Enter Edit; body text apps/gale-web/src/screens/bbs/BbsRoutes.tsx:168 | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/bbs/BbsRoutes.tsx:182 |
| Del | Remove | yes | action bar: Del Remove | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/bbs/BbsRoutes.tsx:183 |
| - | Up | yes | action bar: - Up | none (no word of the label starts with or holds '-') | no | none found | apps/gale-web/src/screens/bbs/BbsRoutes.tsx:184 |
| + | Down | yes | action bar: + Down | pass (named key) | no | none found | apps/gale-web/src/screens/bbs/BbsRoutes.tsx:186 |
| u | Undo | yes | action bar: u Undo; named in help strings apps/gale-web/src/screens/msg/keys.ts:39,45,78 | strong (first letter of 'Undo') | no | none found | apps/gale-web/src/screens/bbs/BbsRoutes.tsx:188 |
| R | Re-run | yes | action bar: R Re-run | strong (first letter of 'Re') | yes | none found | apps/gale-web/src/screens/bbs/BbsRoutes.tsx:189 |
| o | Routing OFF \| Routing ON | yes | action bar: o Routing OFF \| Routing ON | ok (first letter of 'OFF') | no | none found | apps/gale-web/src/screens/bbs/BbsRoutes.tsx:190 |
| B | Broadcast RI | yes | action bar: B Broadcast RI | strong (first letter of 'Broadcast') | no | none found | apps/gale-web/src/screens/bbs/BbsRoutes.tsx:192 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/bbs/BbsRoutes.tsx:193 |

### BBS-SETUP (Answer by itself (MACHINE MODE))

Layer: station. File: apps/gale-web/src/screens/bbs/BbsSetup.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Esc | Close \| Back |  | action bar: Esc Close \| Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/bbs/BbsSetup.tsx:117 |
| Ctrl+Enter | Set it |  | action bar: Ctrl+Enter Set it | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/bbs/BbsSetup.tsx:119 |
| Ctrl+Enter | Count, then ask | yes | action bar: Ctrl+Enter Count, then ask | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/bbs/BbsSetup.tsx:121 |
| Enter | Change |  | action bar: Enter Change | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/bbs/BbsSetup.tsx:123 |
| Space | Flip |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/bbs/BbsSetup.tsx:124 |
| s | Save | yes | action bar: s Save | strong (first letter of 'Save') | yes | none found | apps/gale-web/src/screens/bbs/BbsSetup.tsx:125 |
| P | Purge | yes | action bar: P Purge | strong (first letter of 'Purge') | no | none found | apps/gale-web/src/screens/bbs/BbsSetup.tsx:126 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/bbs/BbsSetup.tsx:127 |

### BOOK (Station book (BOOK))

Layer: station. File: apps/gale-web/src/screens/settings/Book.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Esc | Close \| Back |  | action bar: Esc Close \| Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/settings/Book.tsx:324 |
| t | Address |  | action bar: t Address | none (no word of the label starts with or holds 't') | yes | none found | apps/gale-web/src/screens/settings/Book.tsx:326 |
| Enter | Call on it | yes | action bar: Enter Call on it | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/settings/Book.tsx:327 |
| Esc | Close |  | action bar: Esc Close | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/settings/Book.tsx:328 |
| Ctrl+Enter | Import (conditional) | yes | action bar: Ctrl+Enter Import | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/settings/Book.tsx:331 |
| Ctrl+Enter | Save | yes | action bar: Ctrl+Enter Save | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/settings/Book.tsx:334 |
| a | Add | yes | action bar: a Add; body text apps/gale-web/src/screens/settings/Book.tsx:1 | strong (first letter of 'Add') | no | none found | apps/gale-web/src/screens/settings/Book.tsx:337 |
| Enter | Edit | yes | action bar: Enter Edit | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/settings/Book.tsx:338 |
| Del | Remove | yes | action bar: Del Remove | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/settings/Book.tsx:339 |
| e | Export |  | action bar: e Export | strong (first letter of 'Export') | yes | none found | apps/gale-web/src/screens/settings/Book.tsx:340 |
| I | Import | yes | action bar: I Import | strong (first letter of 'Import') | no | none found | apps/gale-web/src/screens/settings/Book.tsx:341 |
| l | ALE call | yes | action bar: l ALE call | weak ('l' is inside 'ALE') | no | none found | apps/gale-web/src/screens/settings/Book.tsx:342 |
| r | End link | yes | action bar: r End link | none (no word of the label starts with or holds 'r') | no | none found | apps/gale-web/src/screens/settings/Book.tsx:343 |
| t | Add heard | yes | action bar: t Add heard | none (no word of the label starts with or holds 't') | yes | none found | apps/gale-web/src/screens/settings/Book.tsx:344 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/settings/Book.tsx:345 |

### CALLS (Calls heard (CALLS))

Layer: station. File: apps/gale-web/src/screens/radio/Calls.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Esc | Close |  | action bar: Esc Close | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/radio/Calls.tsx:80 |
| Enter | Details |  | action bar: Enter Details | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/radio/Calls.tsx:82 |
| s | Stations heard |  | action bar: s Stations heard; body text apps/gale-web/src/screens/radio/Calls.tsx:9 | strong (first letter of 'Stations') | yes | none found | apps/gale-web/src/screens/radio/Calls.tsx:83 |
| / | Station |  | action bar: / Station | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/radio/Calls.tsx:84 |
| x | All stations (conditional) |  | action bar: x All stations | none (no word of the label starts with or holds 'x') | yes | none found | apps/gale-web/src/screens/radio/Calls.tsx:85 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/radio/Calls.tsx:86 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/radio/Calls.tsx:87 |

### CAPTURES (Recordings (CAPTURES))

Layer: station. File: apps/gale-web/src/screens/radio/Captures.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| A | Play |  | action bar: A Play | weak ('A' is inside 'Play') | yes | none found | apps/gale-web/src/screens/radio/Captures.tsx:220 |
| t | Stop |  | action bar: t Stop | weak ('t' is inside 'Stop') | yes | none found | apps/gale-web/src/screens/radio/Captures.tsx:221 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/radio/Captures.tsx:222 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/radio/Captures.tsx:223 |

### CHANNELS (Channels (CHANNELS))

Layer: station. File: apps/gale-web/src/screens/channels/Channels.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Esc | Close \| Back |  | action bar: Esc Close \| Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/channels/Channels.tsx:182 |
| Ctrl+Enter | Save | yes | action bar: Ctrl+Enter Save | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/channels/Channels.tsx:184 |
| a | Add | yes | action bar: a Add | strong (first letter of 'Add') | no | none found | apps/gale-web/src/screens/channels/Channels.tsx:187 |
| Enter | Edit | yes | action bar: Enter Edit | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/channels/Channels.tsx:188 |
| Del | Remove | yes | action bar: Del Remove | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/channels/Channels.tsx:189 |
| r | Reload | yes | action bar: r Reload; body text apps/gale-web/src/screens/channels/Channels.tsx:10 | strong (first letter of 'Reload') | no | none found | apps/gale-web/src/screens/channels/Channels.tsx:190 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/channels/Channels.tsx:191 |

### CHAT (Plain chat (CHAT))

Layer: operate. File: apps/gale-web/src/screens/chat/Chat.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Ctrl+Enter | Send chat | yes | action bar: Ctrl+Enter Send chat | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/chat/Chat.tsx:66 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/chat/Chat.tsx:67 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/chat/Chat.tsx:68 |

### DETAILS (Details (DETAILS))

Layer: both. File: apps/gale-web/src/screens/parity/Details.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| h | Health (conditional) |  | action bar: h Health | strong (first letter of 'Health') | no | none found | apps/gale-web/src/screens/parity/Details.tsx:40 |
| k | Calls (conditional) |  | action bar: k Calls | none (no word of the label starts with or holds 'k') | yes | none found | apps/gale-web/src/screens/parity/Details.tsx:41 |
| w | Stations (conditional) |  | action bar: w Stations | none (no word of the label starts with or holds 'w') | no | none found | apps/gale-web/src/screens/parity/Details.tsx:42 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/parity/Details.tsx:44 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/parity/Details.tsx:45 |

### DEV-CONFIRM

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| X | Mark all done | yes | action bar: X Mark all done | none (no word of the label starts with or holds 'X') | yes | none found | apps/gale-web/src/screens/DevConfirm.tsx:15 |
| T | Transmit | yes | action bar: T Transmit | strong (first letter of 'Transmit') | yes | none found | apps/gale-web/src/screens/DevConfirm.tsx:28 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/DevConfirm.tsx:44 |

### DUTY (Duty and station log (DUTY))

Layer: operate. File: apps/gale-web/src/screens/duty/Duty.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/duty/Duty.tsx:97 |
| Ctrl+Enter | Save | yes | action bar: Ctrl+Enter Save | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/duty/Duty.tsx:99 |
| Esc | Close |  | action bar: Esc Close | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/duty/Duty.tsx:100 |
| o | On duty | yes | action bar, greyed with its reason | none (no word of the label starts with or holds 'o') | no | none found | apps/gale-web/src/screens/duty/Duty.tsx:102 |
| f | Off duty | yes | action bar, greyed with its reason | weak ('f' is inside 'Off') | no | none found | apps/gale-web/src/screens/duty/Duty.tsx:105 |
| a | Add log entry | yes | action bar: a Add log entry | strong (first letter of 'Add') | no | none found | apps/gale-web/src/screens/duty/Duty.tsx:106 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/duty/Duty.tsx:107 |

### FORM-EDIT (Fill in a form (FORM))

Layer: station. File: apps/gale-web/src/screens/forms/FormEdit.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Ctrl+Enter | Queue it \| Run it | yes | action bar: Ctrl+Enter Queue it \| Run it; body text apps/gale-web/src/screens/forms/FormEdit.tsx:119 | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/forms/FormEdit.tsx:144 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/forms/FormEdit.tsx:146 |

### FORMS (Forms (FORMS))

Layer: station. File: apps/gale-web/src/screens/forms/Forms.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Ctrl+Enter | Keep the template | yes | action bar: Ctrl+Enter Keep the template | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/forms/Forms.tsx:92 |
| Esc | Close |  | action bar: Esc Close | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/forms/Forms.tsx:93 |
| Enter | Fill in |  | action bar: Enter Fill in | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/forms/Forms.tsx:95 |
| E | Edit template |  | action bar: E Edit template | strong (first letter of 'Edit') | yes | none found | apps/gale-web/src/screens/forms/Forms.tsx:96 |
| R | Put back | yes | action bar: R Put back | none (no word of the label starts with or holds 'R') | yes | none found | apps/gale-web/src/screens/forms/Forms.tsx:97 |
| j | Keymasters |  | action bar: j Keymasters | none (no word of the label starts with or holds 'j') | no | none found | apps/gale-web/src/screens/forms/Forms.tsx:98 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/forms/Forms.tsx:99 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/forms/Forms.tsx:100 |

### HEALTH (Station health (HEALTH))

Layer: station. File: apps/gale-web/src/screens/radio/Health.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/radio/Health.tsx:74 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/radio/Health.tsx:75 |

### HEARD (Stations heard (HEARD))

Layer: station. File: apps/gale-web/src/screens/radio/Heard.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Enter | Its calls |  | action bar: Enter Its calls | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/radio/Heard.tsx:71 |
| f | All stations \| Favourites only |  | action bar: f All stations \| Favourites only; body text apps/gale-web/src/screens/radio/Heard.tsx:7 | ok (first letter of 'Favourites') | no | none found | apps/gale-web/src/screens/radio/Heard.tsx:72 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/radio/Heard.tsx:73 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/radio/Heard.tsx:74 |

### HELP (Keys and states (HELP))

Layer: both. File: apps/gale-web/src/screens/parity/Help.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/parity/Help.tsx:28 |

### KEYS (Keymasters and cards (KEYS))

Layer: station. File: apps/gale-web/src/screens/keys/Keys.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Ctrl+Enter | <dynamic: { install: 'Install', load: 'Load', open: 'Open', > | yes | action bar: Ctrl+Enter <dynamic: { install: 'Install', load: 'Load', open: 'Open', > | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/keys/Keys.tsx:139 |
| Esc | Close |  | action bar: Esc Close | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/keys/Keys.tsx:140 |
| Ctrl+Enter | Accept \| Check | yes | action bar: Ctrl+Enter Accept \| Check | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/keys/Keys.tsx:142 |
| Esc | Close |  | action bar: Esc Close | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/keys/Keys.tsx:143 |
| a | Accept | yes | action bar: a Accept | strong (first letter of 'Accept') | no | none found | apps/gale-web/src/screens/keys/Keys.tsx:145 |
| x | Refuse | yes | action bar: x Refuse | none (no word of the label starts with or holds 'x') | yes | none found | apps/gale-web/src/screens/keys/Keys.tsx:146 |
| c | Check a card | yes | action bar: c Check a card | strong (first letter of 'Check') | no | none found | apps/gale-web/src/screens/keys/Keys.tsx:147 |
| L | Load tape | yes | action bar: L Load tape | strong (first letter of 'Load') | no | none found | apps/gale-web/src/screens/keys/Keys.tsx:148 |
| O | Open tape | yes | action bar: O Open tape | strong (first letter of 'Open') | no | none found | apps/gale-web/src/screens/keys/Keys.tsx:149 |
| Z | Zeroize | yes | action bar: Z Zeroize | strong (first letter of 'Zeroize') | no | none found | apps/gale-web/src/screens/keys/Keys.tsx:150 |
| I | Install cipher | yes | action bar: I Install cipher | strong (first letter of 'Install') | no | none found | apps/gale-web/src/screens/keys/Keys.tsx:151 |
| R | Remove cipher | yes | action bar: R Remove cipher | strong (first letter of 'Remove') | yes | none found | apps/gale-web/src/screens/keys/Keys.tsx:152 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/keys/Keys.tsx:154 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/keys/Keys.tsx:155 |

### MONTHLY (Monthly station report (MONTHLY))

Layer: operate. File: apps/gale-web/src/screens/msg/MonthlyReport.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| g | Read report |  | action bar, greyed with its reason | none (no word of the label starts with or holds 'g') | no | none found | apps/gale-web/src/screens/msg/MonthlyReport.tsx:44 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/MonthlyReport.tsx:45 |

### MSG-ACTIVITY (What happened (ACTIVITY))

Layer: station. File: apps/gale-web/src/screens/msg/Activity.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Right | Next tab |  | action bar: Right Next tab | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Activity.tsx:173 |
| Left | Last tab |  | action bar: Left Last tab | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Activity.tsx:174 |
| / | Events of |  | action bar: / Events of; body text apps/gale-web/src/screens/msg/Activity.tsx:208 | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Activity.tsx:175 |
| c | Clear view |  | action bar: c Clear view | strong (first letter of 'Clear') | no | none found | apps/gale-web/src/screens/msg/Activity.tsx:176 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Activity.tsx:180 |
| ArrowUp | Up |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Activity.tsx:181 |
| ArrowDown | Down |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Activity.tsx:182 |
| PageUp | Page up |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Activity.tsx:183 |
| PageDown | Page down |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Activity.tsx:184 |
| Home | First |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Activity.tsx:185 |
| End | Newest |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Activity.tsx:186 |

### MSG-COMPOSE (New message (COMPOSE))

Layer: operate. File: apps/gale-web/src/screens/Compose.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| y | Leave, drop it |  | action bar: y Leave, drop it; body text apps/gale-web/src/screens/Compose.tsx:992 | none (no word of the label starts with or holds 'y') | yes | none found | apps/gale-web/src/screens/Compose.tsx:681 |
| n | Stay |  | action bar: n Stay; body text apps/gale-web/src/screens/Compose.tsx:992 | none (no word of the label starts with or holds 'n') | no | none found | apps/gale-web/src/screens/Compose.tsx:682 |
| Esc | Close |  | action bar: Esc Close; body text apps/gale-web/src/screens/Compose.tsx:992 | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/Compose.tsx:683 |
| Ctrl+Enter | Send | yes | action bar: Ctrl+Enter Send; body text apps/gale-web/src/screens/Compose.tsx:482; body text apps/gale-web/src/screens/Compose.tsx:489 | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/Compose.tsx:685 |
| Ctrl+Shift+V | Paste copied |  | action bar: Ctrl+Shift+V Paste copied | none (no word of the label starts with or holds 'V') | no | none found | apps/gale-web/src/screens/Compose.tsx:686 |
| Alt+T | Template |  | action bar: Alt+T Template | strong (first letter of 'Template') | no | none found | apps/gale-web/src/screens/Compose.tsx:687 |
| Alt+R | Procedure |  | action bar: Alt+R Procedure | weak ('r' is inside 'Procedure') | no | none found | apps/gale-web/src/screens/Compose.tsx:688 |
| Alt+P | Urgency (PRECEDENCE) |  | action bar: Alt+P Urgency (PRECEDENCE) | ok (first letter of 'PRECEDENCE') | no | none found | apps/gale-web/src/screens/Compose.tsx:689 |
| Alt+M | More, filled in (conditional) |  | action bar: Alt+M More, filled in | strong (first letter of 'More') | no | none found | apps/gale-web/src/screens/Compose.tsx:690 |
| Esc | Back |  | action bar: Esc Back; body text apps/gale-web/src/screens/Compose.tsx:992 | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/Compose.tsx:691 |

### MSG-INBOX (Received (INBOX))

Layer: operate. File: apps/gale-web/src/screens/msg/Inbox.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Enter | Read |  | action bar: Enter Read | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Inbox.tsx:101 |
| k | Got it (QSL) | yes | action bar: k Got it (QSL) | none (no word of the label starts with or holds 'k') | yes | ACP 131(F) QSL, PDF p.35 (term only) | apps/gale-web/src/screens/msg/Inbox.tsx:102 |
| K | Got it + receipt (conditional) | yes | action bar: K Got it + receipt | ok (Shift variant of k 'Got it (QSL)') | no | ACP 131(F) QSL, PDF p.35 (term only) ; AM 6 Annex I AKNLDG, PDF p.5-6; ACP 131(F) ZEV (term only) | apps/gale-web/src/screens/msg/Inbox.tsx:105 |
| x | Done (PROCESSED) | yes | action bar: x Done (PROCESSED) | none (no word of the label starts with or holds 'x') | yes | none found | apps/gale-web/src/screens/msg/Inbox.tsx:106 |
| e | Export | yes | action bar: e Export | strong (first letter of 'Export') | yes | none found | apps/gale-web/src/screens/msg/Inbox.tsx:107 |
| u | Undo | yes | action bar: u Undo; named in help strings apps/gale-web/src/screens/msg/keys.ts:39,45,78 | strong (first letter of 'Undo') | no | none found | apps/gale-web/src/screens/msg/Inbox.tsx:108 |
| r | Reply |  | action bar: r Reply | strong (first letter of 'Reply') | no | none found | apps/gale-web/src/screens/msg/Inbox.tsx:109 |
| n | New |  | action bar: n New | strong (first letter of 'New') | no | none found | apps/gale-web/src/screens/msg/Inbox.tsx:110 |
| / | Find |  | action bar: / Find; body text apps/gale-web/src/screens/msg/Inbox.tsx:136 | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Inbox.tsx:111 |
| M | Mine only |  | not drawn on the action bar | strong (first letter of 'Mine') | no | none found | apps/gale-web/src/screens/msg/Inbox.tsx:112 |
| D | Hide confirmed delivery |  | not drawn on the action bar | ok (first letter of 'delivery') | yes | none found | apps/gale-web/src/screens/msg/Inbox.tsx:113 |
| P | Show done |  | not drawn on the action bar; named in help strings apps/gale-web/src/screens/msg/keys.ts:39 | none (no word of the label starts with or holds 'P') | no | none found | apps/gale-web/src/screens/msg/Inbox.tsx:114 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Inbox.tsx:115 |

### MSG-OUTBOX (Waiting to send (OUTBOX))

Layer: operate. File: apps/gale-web/src/screens/msg/Outbox.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Enter | Read |  | action bar: Enter Read | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Outbox.tsx:128 |
| h | Hold (conditional) | yes | action bar: h Hold | strong (first letter of 'Hold') | no | none found | apps/gale-web/src/screens/msg/Outbox.tsx:129 |
| r | Release (conditional) | yes | action bar: r Release | strong (first letter of 'Release') | no | none found | apps/gale-web/src/screens/msg/Outbox.tsx:130 |
| x | Cancel (conditional) | yes | action bar: x Cancel | none (no word of the label starts with or holds 'x') | yes | ACP 127(G) para 424, PDF p.74 (term only) | apps/gale-web/src/screens/msg/Outbox.tsx:131 |
| a | Send again (conditional) | yes | action bar: a Send again | ok (first letter of 'again') | no | ACP 127(G) para 424, PDF p.74 (term only) | apps/gale-web/src/screens/msg/Outbox.tsx:132 |
| e | Export | yes | action bar: e Export | strong (first letter of 'Export') | yes | none found | apps/gale-web/src/screens/msg/Outbox.tsx:133 |
| n | New |  | action bar: n New | strong (first letter of 'New') | no | none found | apps/gale-web/src/screens/msg/Outbox.tsx:134 |
| / | Find |  | action bar: / Find; body text apps/gale-web/src/screens/msg/Outbox.tsx:149 | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Outbox.tsx:135 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Outbox.tsx:136 |

### MSG-PENDING (Needs action (PENDING))

Layer: station. File: apps/gale-web/src/screens/msg/Pending.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Enter | Read |  | action bar: Enter Read | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Pending.tsx:93 |
| x | Done (conditional) | yes | action bar: x Done | none (no word of the label starts with or holds 'x') | yes | none found | apps/gale-web/src/screens/msg/Pending.tsx:95 |
| X | All done (conditional) | yes | action bar: X All done | ok (Shift variant of x 'Done') | yes | none found | apps/gale-web/src/screens/msg/Pending.tsx:96 |
| d | Discard (conditional) | yes | action bar: d Discard | strong (first letter of 'Discard') | yes | none found | apps/gale-web/src/screens/msg/Pending.tsx:98 |
| D | Discard all (conditional) | yes | action bar: D Discard all | strong (first letter of 'Discard') | yes | none found | apps/gale-web/src/screens/msg/Pending.tsx:99 |
| Tab | Other list |  | action bar: Tab Other list | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Pending.tsx:101 |
| u | Undo | yes | action bar: u Undo; named in help strings apps/gale-web/src/screens/msg/keys.ts:39,45,78 | strong (first letter of 'Undo') | no | none found | apps/gale-web/src/screens/msg/Pending.tsx:102 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/msg/Pending.tsx:103 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Pending.tsx:104 |

### MSG-REPORTS (Reports (REPORTS))

Layer: station. File: apps/gale-web/src/screens/msg/Reports.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| e | Export | yes | action bar: e Export | strong (first letter of 'Export') | yes | none found | apps/gale-web/src/screens/msg/Reports.tsx:162 |
| / | Days |  | action bar: / Days | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Reports.tsx:165 |
| PageDown | Page down |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Reports.tsx:166 |
| PageUp | Page up |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Reports.tsx:167 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Reports.tsx:168 |

### MSG-SEARCH (Find a message (SEARCH))

Layer: station. File: apps/gale-web/src/screens/msg/Search.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Ctrl+Enter | Search |  | action bar: Ctrl+Enter Search | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Search.tsx:123 |
| Enter | Read |  | action bar: Enter Read | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Search.tsx:124 |
| / | Fields |  | action bar: / Fields | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Search.tsx:125 |
| n | New search |  | action bar: n New search | strong (first letter of 'New') | no | none found | apps/gale-web/src/screens/msg/Search.tsx:126 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/Search.tsx:127 |

### MSG-VIEW (Read a message (MSG-VIEW))

Layer: operate. File: apps/gale-web/src/screens/msg/View.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Ctrl+Enter | Set the tag | yes | action bar: Ctrl+Enter Set the tag | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/View.tsx:274 |
| Esc | Close |  | action bar: Esc Close | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/View.tsx:275 |
| Ctrl+Enter | Save the copy | yes | action bar: Ctrl+Enter Save the copy | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/View.tsx:279 |
| Esc | Close |  | action bar: Esc Close | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/View.tsx:280 |
| Ctrl+Enter | Send it again | yes | action bar: Ctrl+Enter Send it again | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/View.tsx:284 |
| Esc | Close |  | action bar: Esc Close | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/View.tsx:285 |
| k | Got it (QSL) (conditional) | yes | action bar: k Got it (QSL) | none (no word of the label starts with or holds 'k') | yes | ACP 131(F) QSL, PDF p.35 (term only) | apps/gale-web/src/screens/msg/View.tsx:290 |
| K | Got it + receipt (conditional) | yes | action bar: K Got it + receipt | ok (Shift variant of k 'Got it (QSL)') | no | ACP 131(F) QSL, PDF p.35 (term only) ; AM 6 Annex I AKNLDG, PDF p.5-6; ACP 131(F) ZEV (term only) | apps/gale-web/src/screens/msg/View.tsx:292 |
| x | Done (conditional) | yes | action bar: x Done | none (no word of the label starts with or holds 'x') | yes | none found | apps/gale-web/src/screens/msg/View.tsx:293 |
| d | Discard (conditional) | yes | action bar: d Discard | strong (first letter of 'Discard') | yes | none found | apps/gale-web/src/screens/msg/View.tsx:294 |
| e | Export | yes | action bar: e Export | strong (first letter of 'Export') | yes | none found | apps/gale-web/src/screens/msg/View.tsx:296 |
| u | Undo | yes | action bar: u Undo; named in help strings apps/gale-web/src/screens/msg/keys.ts:39,45,78 | strong (first letter of 'Undo') | no | none found | apps/gale-web/src/screens/msg/View.tsx:297 |
| y | Copy groups |  | action bar: y Copy groups | weak ('y' is inside 'Copy') | yes | none found | apps/gale-web/src/screens/msg/View.tsx:298 |
| a | Send again | yes | action bar: a Send again | ok (first letter of 'again') | no | none found | apps/gale-web/src/screens/msg/View.tsx:299 |
| t | Tag (conditional) |  | action bar: t Tag | strong (first letter of 'Tag') | yes | none found | apps/gale-web/src/screens/msg/View.tsx:303 |
| c | Correct (conditional) |  | action bar: c Correct | strong (first letter of 'Correct') | no | none found | apps/gale-web/src/screens/msg/View.tsx:304 |
| r | Reply (conditional) |  | action bar: r Reply | strong (first letter of 'Reply') | no | none found | apps/gale-web/src/screens/msg/View.tsx:306 |
| ArrowRight | Next tab |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/View.tsx:307 |
| ArrowLeft | Previous tab |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/View.tsx:308 |
| ArrowDown | Down |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/View.tsx:309 |
| ArrowUp | Up |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/View.tsx:310 |
| PageDown | Page down |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/View.tsx:311 |
| PageUp | Page up |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/View.tsx:312 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/msg/View.tsx:313 |

### NET (Run a net (NET))

Layer: operate. File: apps/gale-web/src/screens/net/Net.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/net/Net.tsx:158 |
| Ctrl+Enter | Save | yes | action bar: Ctrl+Enter Save | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/net/Net.tsx:199 |
| Enter | Open scheduled net | yes | action bar: Enter Open scheduled net | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/net/Net.tsx:202 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/net/Net.tsx:203 |
| a | Open by hand | yes | action bar: a Open by hand | weak ('a' is inside 'hand') | no | none found | apps/gale-web/src/screens/net/Net.tsx:207 |
| s | Schedule |  | action bar: s Schedule | strong (first letter of 'Schedule') | yes | none found | apps/gale-web/src/screens/net/Net.tsx:208 |
| i | Check in | yes | action bar, greyed with its reason | none (no word of the label starts with or holds 'i') | no | none found | apps/gale-web/src/screens/net/Net.tsx:209 |
| o | Check out | yes | action bar, greyed with its reason | ok (first letter of 'out') | no | none found | apps/gale-web/src/screens/net/Net.tsx:210 |
| c | Call missing | yes | action bar, greyed with its reason | strong (first letter of 'Call') | no | none found | apps/gale-web/src/screens/net/Net.tsx:213 |
| C | Call full roster | yes | action bar, greyed with its reason | strong (first letter of 'Call') | no | none found | apps/gale-web/src/screens/net/Net.tsx:214 |
| x | Close net | yes | action bar, greyed with its reason | none (no word of the label starts with or holds 'x') | yes | none found | apps/gale-web/src/screens/net/Net.tsx:215 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/net/Net.tsx:216 |

### NO-DATA (No data (NO DATA))

Layer: both. File: apps/gale-web/src/screens/parity/NoData.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Enter | Go on |  | action bar: Enter Go on | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/parity/NoData.tsx:24 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/parity/NoData.tsx:25 |

### RADIO (The scanner (RADIO))

Layer: station. File: apps/gale-web/src/screens/radio/Radio.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| a | Pick a level |  | action bar: a Pick a level | none (no word of the label starts with or holds 'a') | no | none found | apps/gale-web/src/screens/radio/Radio.tsx:111 |
| ] | Level up | yes | action bar: ] Level up | none (no word of the label starts with or holds ']') | no | none found | apps/gale-web/src/screens/radio/Radio.tsx:112 |
| [ | Level down | yes | action bar: [ Level down | none (no word of the label starts with or holds '[') | no | none found | apps/gale-web/src/screens/radio/Radio.tsx:113 |
| Esc | Close \| Back |  | action bar: Esc Close \| Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/radio/Radio.tsx:158 |
| Ctrl+Enter | Hold it \| Record, after a question | yes | action bar: Ctrl+Enter Hold it \| Record, after a question | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/radio/Radio.tsx:160 |
| h | Hold | yes | action bar: h Hold | strong (first letter of 'Hold') | no | none found | apps/gale-web/src/screens/radio/Radio.tsx:163 |
| H | Hold a window | yes | action bar: H Hold a window | strong (first letter of 'Hold') | no | none found | apps/gale-web/src/screens/radio/Radio.tsx:164 |
| r | Release | yes | action bar: r Release; body text apps/gale-web/src/screens/radio/Radio.tsx:163 | strong (first letter of 'Release') | no | none found | apps/gale-web/src/screens/radio/Radio.tsx:165 |
| c | Record | yes | action bar: c Record | weak ('c' is inside 'Record') | no | none found | apps/gale-web/src/screens/radio/Radio.tsx:166 |
| Alt+t | Trim off \| Trim (conditional) | yes | action bar: Alt+t Trim off \| Trim | strong (first letter of 'Trim') | no | none found | apps/gale-web/src/screens/radio/Radio.tsx:167 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/radio/Radio.tsx:169 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/radio/Radio.tsx:172 |

### RESENDS (Parts asked for again (RESENDS))

Layer: station. File: apps/gale-web/src/screens/resends/Resends.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Enter | Read |  | action bar: Enter Read | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/resends/Resends.tsx:136 |
| s | Send | yes | action bar: s Send | strong (first letter of 'Send') | yes | none found | apps/gale-web/src/screens/resends/Resends.tsx:137 |
| A | Send all | yes | action bar: A Send all | ok (first letter of 'all') | yes | none found | apps/gale-web/src/screens/resends/Resends.tsx:146 |
| d | Drop | yes | action bar: d Drop | strong (first letter of 'Drop') | yes | none found | apps/gale-web/src/screens/resends/Resends.tsx:150 |
| w | When: now \| When: net slot |  | action bar: w When: now \| When: net slot | strong (first letter of 'When') | no | none found | apps/gale-web/src/screens/resends/Resends.tsx:158 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/resends/Resends.tsx:166 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/resends/Resends.tsx:167 |

### RX-LOG (Modem receive log (RX LOG))

Layer: station. File: apps/gale-web/src/screens/rxlog/RxLog.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| A | Play |  | action bar: A Play | weak ('A' is inside 'Play') | yes | none found | apps/gale-web/src/screens/rxlog/RxLog.tsx:213 |
| t | Stop |  | action bar: t Stop | weak ('t' is inside 'Stop') | yes | none found | apps/gale-web/src/screens/rxlog/RxLog.tsx:214 |
| Esc | Close |  | action bar: Esc Close | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/rxlog/RxLog.tsx:215 |
| Enter | Open burst |  | action bar: Enter Open burst | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/rxlog/RxLog.tsx:218 |
| s | Stream |  | action bar: s Stream | strong (first letter of 'Stream') | yes | none found | apps/gale-web/src/screens/rxlog/RxLog.tsx:219 |
| r | Result |  | action bar: r Result | strong (first letter of 'Result') | no | none found | apps/gale-web/src/screens/rxlog/RxLog.tsx:220 |
| c | Clear filters |  | action bar: c Clear filters | strong (first letter of 'Clear') | no | none found | apps/gale-web/src/screens/rxlog/RxLog.tsx:221 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/rxlog/RxLog.tsx:222 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/rxlog/RxLog.tsx:223 |

### SCHEDULE (Net schedule (SCHEDULE))

Layer: station. File: apps/gale-web/src/screens/settings/Schedule.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Esc | Close \| Back |  | action bar: Esc Close \| Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/settings/Schedule.tsx:138 |
| Ctrl+Enter | Save | yes | action bar: Ctrl+Enter Save | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/settings/Schedule.tsx:141 |
| a | Add | yes | action bar: a Add; body text apps/gale-web/src/screens/settings/Schedule.tsx:2 | strong (first letter of 'Add') | no | none found | apps/gale-web/src/screens/settings/Schedule.tsx:144 |
| Enter | Edit | yes | action bar: Enter Edit | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/settings/Schedule.tsx:145 |
| Del | Remove | yes | action bar: Del Remove | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/settings/Schedule.tsx:146 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/settings/Schedule.tsx:147 |

### SETTINGS (Settings (SETTINGS))

Layer: station. File: apps/gale-web/src/screens/parity/Settings.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Esc | Close \| Back |  | action bar: Esc Close \| Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/parity/Settings.tsx:278 |
| Space | Off / on |  | action bar: Space Off / on | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/parity/Settings.tsx:281 |
| Ctrl+Enter | Set | yes | action bar: Ctrl+Enter Set | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/parity/Settings.tsx:282 |
| Ctrl+Enter | Set | yes | action bar: Ctrl+Enter Set | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/parity/Settings.tsx:286 |
| Enter | Change | yes | action bar: Enter Change | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/parity/Settings.tsx:289 |
| r | Reset | yes | action bar: r Reset | strong (first letter of 'Reset') | no | none found | apps/gale-web/src/screens/parity/Settings.tsx:290 |
| s | Services | yes | action bar: s Services | strong (first letter of 'Services') | yes | none found | apps/gale-web/src/screens/parity/Settings.tsx:292 |
| a | ALE answers OFF \| ALE answers ON | yes | action bar: a ALE answers OFF \| ALE answers ON | strong (first letter of 'ALE') | no | none found | apps/gale-web/src/screens/parity/Settings.tsx:293 |
| f | ALE follow-on replies OFF \| ALE follow-on replies ON (conditional) | yes | action bar: f ALE follow-on replies OFF \| ALE follow-on replies ON | ok (first letter of 'follow') | no | none found | apps/gale-web/src/screens/parity/Settings.tsx:294 |
| e | Radio silence OFF \| Radio silence ON | yes | action bar: e Radio silence OFF \| Radio silence ON | weak ('e' is inside 'silence') | yes | none found | apps/gale-web/src/screens/parity/Settings.tsx:296 |
| / | Find (conditional) |  | action bar: / Find; body text apps/gale-web/src/screens/parity/Settings.tsx:326 | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/parity/Settings.tsx:298 |
| n | Schedule |  | action bar: n Schedule | none (no word of the label starts with or holds 'n') | no | none found | apps/gale-web/src/screens/parity/Settings.tsx:299 |
| c | Channels |  | action bar: c Channels | strong (first letter of 'Channels') | no | none found | apps/gale-web/src/screens/parity/Settings.tsx:300 |
| b | Book |  | action bar: b Book | strong (first letter of 'Book') | no | none found | apps/gale-web/src/screens/parity/Settings.tsx:301 |
| p | Steps |  | action bar: p Steps | weak ('p' is inside 'Steps') | no | none found | apps/gale-web/src/screens/parity/Settings.tsx:302 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/parity/Settings.tsx:303 |

### STATION (This station (STATION))

Layer: both. File: apps/gale-web/src/screens/Station.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Enter | Done: to the start screen |  | action bar: Enter Done: to the start screen | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/Station.tsx:131 |
| Esc | Close |  | action bar: Esc Close | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/Station.tsx:133 |
| Ctrl+Enter | Set | yes | action bar: Ctrl+Enter Set | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/Station.tsx:135 |
| Esc | Close |  | action bar: Esc Close | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/Station.tsx:136 |
| Enter | Change | yes | action bar: Enter Change | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/Station.tsx:138 |
| a | Service call | yes | action bar: a Service call | weak ('a' is inside 'call') | no | none found | apps/gale-web/src/screens/Station.tsx:139 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/Station.tsx:140 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/Station.tsx:141 |

### STEPS (Station steps (STEPS))

Layer: station. File: apps/gale-web/src/screens/steps/Steps.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Enter | Make the step | yes | action bar: Enter Make the step | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/steps/Steps.tsx:180 |
| v | Service (conditional) |  | action bar: v Service | weak ('v' is inside 'Service') | no | none found | apps/gale-web/src/screens/steps/Steps.tsx:181 |
| r | Run test (conditional) | yes | action bar: r Run test | strong (first letter of 'Run') | no | none found | apps/gale-web/src/screens/steps/Steps.tsx:182 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/steps/Steps.tsx:183 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/steps/Steps.tsx:184 |

### TRAINING (Practice traffic (TRAINING))

Layer: station. File: apps/gale-web/src/screens/training/Training.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| t | Leave Practice traffic \| Enter Practice traffic | yes | action bar: t Leave Practice traffic \| Enter Practice traffic | ok (first letter of 'traffic') | yes | none found | apps/gale-web/src/screens/training/Training.tsx:50 |
| R | Start the practice over | yes | action bar: R Start the practice over | weak ('R' is inside 'Start') | yes | none found | apps/gale-web/src/screens/training/Training.tsx:51 |
| g | Read again |  | action bar: g Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/training/Training.tsx:54 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/training/Training.tsx:55 |

### TUNER (Antenna tuner (TUNER))

Layer: station. File: apps/gale-web/src/screens/tuner/Tuner.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Esc | Close \| Back |  | action bar: Esc Close \| Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/tuner/Tuner.tsx:169 |
| g | Ask again \| Read again |  | action bar: g Ask again \| Read again | weak ('g' is inside 'again') | no | none found | apps/gale-web/src/screens/tuner/Tuner.tsx:170 |
| m | Memory tune | yes | action bar: m Memory tune | strong (first letter of 'Memory') | no | none found | apps/gale-web/src/screens/tuner/Tuner.tsx:176 |
| f | Full tune | yes | action bar: f Full tune | strong (first letter of 'Full') | no | none found | apps/gale-web/src/screens/tuner/Tuner.tsx:177 |
| r | Recall | yes | action bar: r Recall | strong (first letter of 'Recall') | no | none found | apps/gale-web/src/screens/tuner/Tuner.tsx:182 |
| b | Bypass | yes | action bar: b Bypass | strong (first letter of 'Bypass') | no | none found | apps/gale-web/src/screens/tuner/Tuner.tsx:183 |
| 1 | Antenna 1 | yes | action bar: 1 Antenna 1 | ok (first letter of '1') | no | none found | apps/gale-web/src/screens/tuner/Tuner.tsx:184 |
| 2 | Antenna 2 | yes | action bar: 2 Antenna 2 | ok (first letter of '2') | no | none found | apps/gale-web/src/screens/tuner/Tuner.tsx:185 |
| s | Store | yes | action bar: s Store | strong (first letter of 'Store') | yes | none found | apps/gale-web/src/screens/tuner/Tuner.tsx:186 |
| t | Tune (a transmit) | yes | action bar: t Tune (a transmit) | strong (first letter of 'Tune') | yes | none found | apps/gale-web/src/screens/tuner/Tuner.tsx:187 |

### first-run

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Ctrl+Enter | Set the call sign | yes | action bar: Ctrl+Enter Set the call sign | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/Setup.tsx:166 |

### guide (Guide (GUIDE))

Layer: both. File: apps/gale-web/src/screens/guide/Guide.tsx.

| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |
|---|---|---|---|---|---|---|---|
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/guide/Guide.tsx:330 |
| Ctrl+Enter | Save the page | yes | action bar: Ctrl+Enter Save the page | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/guide/Guide.tsx:333 |
| Esc | Close |  | action bar: Esc Close | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/guide/Guide.tsx:340 |
| ArrowLeft | Topic |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/guide/Guide.tsx:344 |
| ArrowRight | Topic |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/guide/Guide.tsx:345 |
| ArrowUp | Up |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/guide/Guide.tsx:346 |
| ArrowDown | Down |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/guide/Guide.tsx:347 |
| PageUp | Page up |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/guide/Guide.tsx:348 |
| PageDown | Page down |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/guide/Guide.tsx:349 |
| Home | Top |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/guide/Guide.tsx:350 |
| End | End |  | not drawn on the action bar | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/guide/Guide.tsx:351 |
| f | NIFOG 2.02 (conditional) |  | action bar: f NIFOG 2.02 | weak ('f' is inside 'NIFOG') | no | none found | apps/gale-web/src/screens/guide/Guide.tsx:353 |
| a | AUXFOG 1.1 (conditional) |  | action bar: a AUXFOG 1.1; body text apps/gale-web/src/screens/guide/Guide.tsx:449 | strong (first letter of 'AUXFOG') | no | none found | apps/gale-web/src/screens/guide/Guide.tsx:354 |
| Enter | Open (conditional) |  | action bar: Enter Open; body text apps/gale-web/src/screens/guide/Guide.tsx:418; body text apps/gale-web/src/screens/guide/Guide.tsx:457 | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/guide/Guide.tsx:356 |
| Enter | Ask more (conditional) |  | action bar: Enter Ask more; body text apps/gale-web/src/screens/guide/Guide.tsx:418; body text apps/gale-web/src/screens/guide/Guide.tsx:457 | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/guide/Guide.tsx:358 |
| N | New conversation (conditional) |  | action bar: N New conversation; body text apps/gale-web/src/screens/guide/Guide.tsx:457 | strong (first letter of 'New') | no | none found | apps/gale-web/src/screens/guide/Guide.tsx:359 |
| n | Next step (conditional) |  | action bar: n Next step; body text apps/gale-web/src/screens/guide/Guide.tsx:397 | strong (first letter of 'Next') | no | none found | apps/gale-web/src/screens/guide/Guide.tsx:363 |
| E | Edit page (conditional) | yes | action bar: E Edit page | strong (first letter of 'Edit') | yes | none found | apps/gale-web/src/screens/guide/Guide.tsx:365 |
| R | Put back as built (conditional) | yes | action bar: R Put back as built; body text apps/gale-web/src/screens/guide/Guide.tsx:511 | none (no word of the label starts with or holds 'R') | yes | none found | apps/gale-web/src/screens/guide/Guide.tsx:366 |
| Esc | Back |  | action bar: Esc Back | pass (conventional key name) | yes | none found | apps/gale-web/src/screens/guide/Guide.tsx:368 |
| q | Start (conditional) |  | action bar: q Start | weak (q is the usual quit key; the label says Start) | no | none found | apps/gale-web/src/screens/guide/Guide.tsx:372 |

## 6. Field handlers (keys inside a box, not on the action bar)

| Screen | Key | Code | file:line |
|---|---|---|---|
| first-run | Enter | `if (e.key === 'Enter' && !e.ctrlKey && !e.altKey) {` | apps/gale-web/src/screens/Setup.tsx:191 |
| BBS-GUARD | Enter | `if (e.key === 'Enter' && !e.ctrlKey) {` | apps/gale-web/src/screens/bbs/BbsGuard.tsx:136 |
| BBS-ROUTES | Enter | `if (e.key === 'Enter' && !e.ctrlKey) {` | apps/gale-web/src/screens/bbs/BbsRoutes.tsx:200 |
| BBS-SETUP | Enter | `if (e.key === 'Enter' && !e.ctrlKey) {` | apps/gale-web/src/screens/bbs/BbsSetup.tsx:135 |
| CHANNELS | Enter | `if (e.key === 'Enter' && !e.ctrlKey) {` | apps/gale-web/src/screens/channels/Channels.tsx:197 |
| guide | Enter | `if (e.key === 'Enter') return e.preventDefault(), void send(question);` | apps/gale-web/src/screens/guide/Guide.tsx:462 |
| KEYS | Enter | `onKeyDown={(e) => { if (e.key === 'Enter' && !e.ctrlKey) { e.preventDefault(); tapeGo(); } }} />` | apps/gale-web/src/screens/keys/Keys.tsx:196 |
| MSG-ACTIVITY | Enter | `onChange={(e) => setTyped(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && (e.preventDefault(), search(` | apps/gale-web/src/screens/msg/Activity.tsx:210 |
| MSG-INBOX | Enter | `onChange={(e) => setFilter(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()} />` | apps/gale-web/src/screens/msg/Inbox.tsx:138 |
| MONTHLY | Enter | `if (event.key === 'Enter') {` | apps/gale-web/src/screens/msg/MonthlyReport.tsx:56 |
| MSG-OUTBOX | Enter | `onChange={(e) => setFilter(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()} />` | apps/gale-web/src/screens/msg/Outbox.tsx:151 |
| MSG-REPORTS | Enter | `} else if (e.key === 'Enter') {` | apps/gale-web/src/screens/msg/Reports.tsx:188 |
| MSG-REPORTS | Enter | `onChange={(e) => setPer(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && (e.preventDefault(), e.current` | apps/gale-web/src/screens/msg/Reports.tsx:214 |
| MSG-SEARCH | Enter | `if (e.key === 'Enter' && !e.ctrlKey && !e.altKey && !e.metaKey) {` | apps/gale-web/src/screens/msg/Search.tsx:134 |
| MSG-VIEW | Enter | `if (e.key === 'Enter' && !e.ctrlKey) {` | apps/gale-web/src/screens/msg/View.tsx:409 |
| SETTINGS | Enter | `onChange={(e) => setFilter(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()} />` | apps/gale-web/src/screens/parity/Settings.tsx:328 |
| CALLS | Enter | `onKeyDown={(e) => e.key === 'Enter' && (e.preventDefault(), setFiltering(false), (e.currentTarget as HTMLInput` | apps/gale-web/src/screens/radio/Calls.tsx:125 |
| RADIO | Enter | `if (e.key === 'Enter' && !e.ctrlKey) {` | apps/gale-web/src/screens/radio/Radio.tsx:176 |
| RESENDS | Enter | `onChange={(e) => setWhen({ when: 'NET', net: e.target.value })} onKeyDown={(e) => e.key === 'Enter' && (e.prev` | apps/gale-web/src/screens/resends/Resends.tsx:185 |
| BOOK | Enter | `if (e.key === 'Enter') {` | apps/gale-web/src/screens/settings/Book.tsx:380 |
| (shared: screens/settings/Identity.tsx) | Enter | `onKeyDown={(e) => { if (e.key === 'Enter' && !e.ctrlKey) { e.preventDefault(); go(); } }} />` | apps/gale-web/src/screens/settings/Identity.tsx:121 |
| (shared: screens/settings/parts.tsx) | Enter | `if (e.key === 'Enter' && !e.ctrlKey) {` | apps/gale-web/src/screens/settings/parts.tsx:64 |
| (shared: screens/settings/parts.tsx) | Enter | `if (e.key === 'Enter' && !e.ctrlKey) {` | apps/gale-web/src/screens/settings/parts.tsx:105 |

## 7. Blind spots

- Dynamic keys the script cannot read: apps/gale-web/src/screens/Main.tsx:133 (key = `s.key!`); apps/gale-web/src/screens/forms/FormEdit.tsx:145 (key = `String(i + 1)`); apps/gale-web/src/screens/guide/Guide.tsx:360 (key = `String(c.n)`); apps/gale-web/src/screens/guide/Guide.tsx:362 (key = `String(i + 1)`); apps/gale-web/src/screens/msg/Reports.tsx:160 (key = `k.key`).
- Key table entries no screen spreads: none.
- Conditional actions are listed whether or not they are on offer; a screen with several modes lists all modes' keys.
- Help strings are the source's, not the core's. Keys of the confirm panel (y, Esc, Tab; confirm/protected.ts, ConfirmPanel.tsx) are not screen bindings.
