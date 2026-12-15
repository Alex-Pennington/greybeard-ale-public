# gale-web

The operator screen as a kiosk web app: Vite, React 18 and TypeScript, with no UI kit. It
replaces gale-term on tty1. gale-term stays as the fallback on tty2, SSH and serial.

> **Correction, 2026-11-25 (Alex):** gale-web is the one operator interface. On Gangleri the
> kiosk takes tty1, and gale-term is frozen and has no place in the field build; the fallback
> line above is kept as it was written. The kiosk is W5: docs/gale-kiosk.md.

The build spec is phoenix_nest_mars `src/appliance-core/docs/gale-web-screens.md` (v1.1). W1 adds the
Message Machine screens: MSG-INBOX, MSG-VIEW, MSG-PENDING, MSG-OUTBOX and the full MSG-COMPOSE. W2
adds MSG-SEARCH, MSG-ACTIVITY, MSG-REPORTS and RESENDS, all in the Station layer. W3 adds BBS-SETUP,
BBS-GUARD, BBS-ROUTES and TUNER, also in the Station layer. W4 adds the guide on every screen and
training mode (TRAINING, Station layer). Screen
ids, keys, core calls and safety rules come from `gale-term-mm-bbs-screens.md` v1.2 and from
gale-term as built (`tools/gale_term.py`, `docs/gale-term.md`).

## Where it runs

- Builds and tests run on munin. Node never runs on the appliance.
- The image build runs `npm ci && npm run build` on munin and copies `dist/` into the image at
  `/opt/gale/web`.
- The core serves `/opt/gale/web` and the WebSocket `ws://127.0.0.1:4101/ws`, both on 127.0.0.1
  only (core flags `--web-port 4101 --web-root /opt/gale/web`). The kiosk opens
  `http://127.0.0.1:4101/`.
- Nothing loads from the internet. IBM Plex Mono is bundled in `src/assets/fonts`, under the SIL
  Open Font License (`src/assets/fonts/OFL.txt`).

## Node on munin

munin has no system Node. Use the user-local LTS under `~/.local/opt/node-v22.23.5/`, and put it
on `PATH` only for the commands that need it:

```
export PATH=$HOME/.local/opt/node-v22.23.5/bin:$PATH
export TMPDIR=<worktree>/.tmp     # never /tmp: build and browser temp files stay in the worktree
```

## Build

```
npm ci
npm run build          # tsc, vite build, then the offline check on dist/
```

`npm run build` fails when `dist/` could reach any host but the core
(`scripts/check-offline.mjs`). It reads every file as bytes, fonts included, as latin1, UTF-8
and UTF-16LE, and again with JS, JSON and HTML escapes undone. It parses every URL it finds:
- no http(s) URL at all, 127.0.0.1 included, because the app uses relative paths;
- ws may go to `ws://127.0.0.1:4101` only, with no user-info;
- these all fail the build:
  - any other `scheme://`;
  - a scheme with backslashes (`https:\\host`) or with no slashes (`https:host`);
  - a protocol-relative `//host` in `url()`, `import()`, `from`, `src=`, `srcset=`, `@import`,
    `fetch()`, `sendBeacon()` and the like, or in any string literal;
  - a scheme glued from pieces (`"https:"+"//"`).

It scans latin1, UTF-8, UTF-16LE and UTF-16BE.

One code shape is let through: a minified switch label on a scheme-named variable, as React's
bundle has it (`{case ws:return 1;`). Only that exact shape passes: lower-case `case` at the start
of a statement (after `{`, `}`, `;` or `:`), one space, the label, `:`, then a name not followed by
`.`, `/`, `\`, `@`, `:`, `?` or `#`. So `"case ws:host"` in a string, `CASE ws:`, `showcase ws:`
and `case ws:evil.example` all fail the build.

It does not chase URLs computed at run time (`join`, template literals, `fromCharCode`,
`atob`). The CSP below blocks them where it counts: no connection but
`ws://127.0.0.1:4101`, and no script, style, font or image from anywhere but the app itself.

Two exceptions:
- the W3C XML namespace names React DOM compares against (`http://www.w3.org/2000/svg` and its
  siblings), which are identifiers and never fetched;
- the licence's own FAQ line, in `dist/OFL.txt` only (that exact path).

React's error-decoder URL is replaced at build time (`vite.config.ts`).

The build also does two more things:
- It puts a Content-Security-Policy meta in `index.html`: `default-src 'self'; connect-src
  ws://127.0.0.1:4101 'self'; font-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'`,
  plus `object-src`, `base-uri` and `form-action` set to none. No `unsafe-inline` is needed. The
  dev server does not get it, because it injects inline scripts.
- It copies the font licence to `dist/OFL.txt`.

## Dev and the stub core

```
npm run dev            # http://127.0.0.1:5173/?stub=1
```

`?stub=1` selects the stub core (`src/core/stub.ts`) in dev builds only. It answers every call
in `src/core/api.ts` with made-up AAM49x data. For the W1 calls it answers in the real core's
shapes, as checked against appliance-core 76390b1 (see "Against the real core" below). A production build has no stub:
`import.meta.env.DEV` is false there, so the stub and the dev confirm screen are dropped.
`?stub=1&screen=DEV-CONFIRM` opens a dev-only screen with two protected acts, used by the walk.
`?stub=1&fresh=1` starts the stub as a box with no call. It is in setup mode, as the real core
is: it answers `setup_status`, `setup_station`, `status` (`setup_needed`) and the SETUP form
(`form_get`, `form_check`, `form_submit`). gale-web shows the first-start screen and nothing
else.

`?stub=1&resends=1` fills the stub's resend queue with practice requests (`core.practiceResends()`):
- AAM492 and AAM493 asked for the same part 2 of tape PRAC1, one pooled send to ALL;
- AAM494 asked for part 4 again after two resends (FLAGGED);
- AAM495's request was answered already (SENT).

`?stub=1&decodes=1` puts a practice modem decode in the in box (`core.practiceDecodes()`), as
appliance-core 80f5721 stores one: id `DEC-…`, from and to UNKNOWN, flagged unverified, every byte
escaped in its body.

The stub's W2 calls follow the real core's logic. `search` reads `%` wildcards and ORs the filters,
and its `filter` line is the core's. `log` streams and `activity_counters` read `core.logLines`. A
`report` has pages, and COMTRAFICSUM has a draft. The `parts_queue` calls pool, keep row states, cap
by the hour and hold for a net slot, as `api_server.cpp` does.

In dev, `window.__galeStub` is the stub link. Tests use these controls on it:
- `setDown(true)` takes the link down and fails every pending request at once, as the real
  client does, before the core sees it;
- `latencyMs` slows every reply;
- `muteReplies`, `muteMs` and `muteCmds` let the core act but lose its reply, as a timeout would;
- `core.modem` and `core.training` change the route and training mode. Setting `core.training`
  is the flag alone, one store. The `training` call (W4) also gives the stub a practice store
  (`core.practice`, TRAIN-NCS traffic), kept when training goes off and made new by `reload`.
  `core.failReload` makes the next reload fail, as the real core's can;
- `core.guide` (W4, `src/core/stub-guide.ts`) answers the guide calls in the real core's shapes,
  from practice pages in the core's page format. It answers in setup mode too;
- `core.emcon`, `core.partsPerHour`, `core.nets` and `core.partAsks` change EMCON, the resend
  cap, the net schedules and the resend queue, and `core.addLog(text, id, dir)` adds a log line;
- `core.radio` (`src/core/stub-radio.ts`) answers the radio-side calls in 80f5721's shapes:
  `socket` and `answering` take the scanner away, `storeMounted` false says the store drive is not
  mounted, `health` changes the health parts, `orders` lists every scanner order, `failNext`
  refuses the next one. The practice station (training on) has no scanner socket, as the real
  core's has none;
- `core.rx` (`src/core/stub-rx.ts`) answers `rx_log` and `receivers_status` in the shapes asked
  of the core (asks 18 and 19): `served` false answers "unknown cmd", `files` false says the
  modem-rx folder is not there, `ft897Status` false makes the 897 row not available, and
  `emit(line)` adds a line as a decoder would;
- `core.settings` (`src/core/stub-settings.ts`) answers the station settings calls (asks 24-31):
  `served` false answers "unknown cmd", `setClass(key, cls)` locks or unlocks a row as an
  appliance.conf line would (the floor holds), `records` holds each record kind's class,
  `refusals` lists every locked refusal, and `rxFileOk` false makes gale-rx's schedule file
  "not written". The practice station has its own. `core.radio.calls` holds each
  service's identity file by service (`[]` is listen only where its table says so; `?listen=1`
  starts that way), `core.radio.ownError` each file's `own_error`, `core.radio.worked` the
  services worked (`?services=a,b`), and `core.reloadIdentityOk` false makes identity_set's reload fail;
- `core.net` and `core.nextNet` are status's `net` and `next_net`; `core.expected` lists the store
  each request named (`expect_store`) beside `core.calls`; `core.exported` lists the report files
  `report_export` wrote.

## Test

```
npm test               # Vitest: reducer, keys, client, stub, confirm rules, frame, offline check
npx playwright install chromium   # once; browsers go to ~/.cache/ms-playwright
npm run test:e2e       # Playwright: the frame walk, the confirm, the section 8 send walk
```

Playwright starts two servers itself:
- the dev server on 127.0.0.1:5173, which drives headless chromium against the stub core;
- `npm run build && vite preview` on 127.0.0.1:4173. Against this one, a test loads the
  production build under its CSP with no core, and checks that there are no CSP violations,
  the fonts load, and no request goes anywhere but the app and the core's WebSocket.

### Trusted keys in the tests

A protected confirm takes only a `keydown` of `y` with `event.isTrusted === true`. The tests
tell the two kinds of key apart like this:

- `page.keyboard.press()` goes through the DevTools protocol's `Input.dispatchKeyEvent` into
  the browser's own input pipeline, which is the path a physical keyboard takes. The page sees
  `isTrusted === true`. `e2e/confirm.spec.ts` checks this flag on the event itself.
- `element.dispatchEvent(new KeyboardEvent(...))` and Playwright's `locator.dispatchEvent()`
  make the event from script, and the browser marks it `isTrusted === false`. jsdom's
  `fireEvent` in Vitest is the same.

So `keyboard.press` stands in for the operator's hand, and `dispatchEvent` for anything a page
script could forge. The kiosk opens no DevTools port. On Gangleri a trusted key comes from the
keyboard, and also from any client of the compositor's Wayland socket: W5 measured a `y` typed
through cage's virtual-keyboard protocol (`wtype`) passing a protected confirm. So the boundary
is the user that owns that socket, gale-kiosk (docs/gale-kiosk.md, Who can type a trusted
key).

## The Message Machine screens (W1)

| Screen | Layer | Keys | Core calls |
|---|---|---|---|
| Received (MSG-INBOX), `m` `F3` | Operate | Enter read, `k` QSL, `K` QSL and receipt, `x` done, `e` export, `u` undo, `r` reply, `n` new, `/` find, `M` `D` `P` toggles | `list` dir in, `after_id` paging |
| Read a message (MSG-VIEW) | Operate | Left/Right tabs, `k` `K` `x` `d` `t` tag `E` correct `r` reply (a message received only: the core keeps the in-box marks for those), `e`, `u` undo, `y` copy groups, `T` send again | `get` (read Y on open), `keys_list`. Traffic out: State is the link's, a Receipt (QSL) line is the far station's receipt (`receipted`, `receipt` by and at, its row). A receipt's row: Receipt for (`receipt_for`). Details tab: How it was heard (`reception`: channel label, waveform, mode, data rate, interleave, quality or its note, times; no frequency) |
| Waiting to send (MSG-OUTBOX), `o` `F5` | Operate | Enter read, `h` hold (a queued message), `l` release (a held one), `x` cancel, `R` send again, each offered only on a message in a state the core takes it from (`src/core/outbox-states.ts`), `e` export, `n` new, `/` find; a Receipt (QSL) column says who receipted it and when, apart from the State (the frame ACK) | `list` dir out, `queue` |
| Needs action (MSG-PENDING), `p` `F4` | Station | Enter read, `x` done, `X` all done, `d` discard, `D` discard all, `u` undo, Tab other list, `g` read again | `pending` |
| New message (MSG-COMPOSE), `c` `F2` | Operate | Ctrl+Enter send, Ctrl+Shift+V paste copied groups | `compose_form`, `compose_check`, `compose_send` |

Which keys ask a question (coordinator ruling on W1):
- **At once, no question** (`calls.ts` DIRECT, made only in `src/screens/msg/direct.ts`). These
  are reversible changes that send nothing: `k` QSL without send, `x` done and `d` discard of one
  message, `e` export, `t` tag, `E` correct and `h` hold. Each says one line on the help line, and
  `u` undoes the last done, discard, tag or correct.
  - The undo puts the message back exactly as it was (review N3). On the real core, read,
    processed and discarded are separate flags, and only `mark new` clears them (it keeps the
    QSL). So the undo marks new, then reviewed if it was read, then processed or discarded as it
    was. Read stays read, PROC stays PROC.
  - Hold is undone by `l` release, which asks. So `h` is refused wherever release would be,
    off the pinned route or in training (review N2), and a hold can never be a trap.
- **Asked, with a keyboard y:** `x` cancel (it drops traffic), `X` all done and `D` discard all
  (protected), and every traffic act: `K`, `T`, `l`, `R` and the compose send. The traffic acts
  keep the traffic gate.

- Lists move with Up, Down, PgUp, PgDn, Home and End. These keys are not drawn on the action bar.
  A click selects a row, a double click opens it, and the wheel scrolls. Down on the last row
  reads the next page (`after_id`).
- **The selection is the operator's, by message id** (W1 review, B1):
  - A list opens with nothing selected. Only a key, a click or opening a message selects one.
    The first Up, Down, PgUp, PgDn or Home selects the first row, and End the last.
  - The core lists newest first, and an arrival never moves the selection.
  - When the selected message leaves the list (done elsewhere, filtered out), nothing is
    selected, never its neighbour.
  - Every act on "the selected message" refuses with "pick a message first" until the operator
    selects one. MSG-VIEW acts only on the message the operator opened.
  - So a direct act always lands on a message the operator chose.
- **Mark all and discard all** (`X`, `D`) name exactly which messages they mark. The real core's
  `mark_all` takes no ids: 76390b1 ignores an `ids` field and marks whatever is pending at the
  time. So the question reads the list inside its own check and names the ids. After the y, the
  act marks each of those ids with `mark`. A message that arrives after the question is not
  touched. More than 1000 waiting is refused, to be marked in parts.
- A list reads itself again when the core's counters move (`received`, `queued`, `sent`,
  `failed` and so on), so a message that arrives shows without a key. It reads as many rows as
  it already holds, so pages already read stay.
- The tag, the corrected copy and the send-again values are typed in a panel on MSG-VIEW, in
  place. Ctrl+Enter asks the question, and one Esc closes the panel, from inside its field too.
- One Esc closes a box: the tag, corrected-copy and send-again panels, RADIO's hold and record
  boxes, the CALLS station filter, and the edit boxes of CHANNELS, SCHEDULE, BOOK and SETTINGS
  (`Action.closesBox`). Elsewhere Esc in a field only leaves the field: a find box, COMPOSE.
- `g`, read again, says what it read again, or what it could not read (`src/frame/read-again.ts`).
- Compose asks only To, Subject and Text. The real GENADMIN_SIMPLE wants the addressees twice
  (`routing` and the TO lines `to`), the subject as `subj` and the text as `remarks`. To fills
  both addressee fields, which the shown table lists as "from To". A template with no subject
  field (FREE_FORM) gets the subject as the text's first line. Leaving a field runs
  `compose_check`, and a problem shows beside its field in the member's words.
- `y` on MSG-VIEW copies the groups to the app's own paste buffer every time
  (`src/screens/msg/clip.ts`), and to the system clipboard when that takes them. In the kiosk
  it does: W5 measured it under cage with Mint's chromium, where `wl-paste` read the lines back
  and Ctrl+V pasted them (docs/gale-kiosk.md, Tests). Ctrl+Shift+V in Compose pastes from the app's buffer: every line into
  Text, the first line into To or Subject, and nothing into a hidden field.
- Send again (`T`) says which text goes: the core's retransmit sends the corrected copy when
  there is one (docs/api.md, correct), and the panel and the question say so (review N4).
- Compose's "Key:" line comes from the template's key field when it has one (a key name only, a
  secret one "set, not shown"), else "none (a plain message, signed by this station)" (N9).
- A reply (`r`) opens Compose headed "Reply to ID", with To set to the sender and the cursor in
  Subject. Compose also takes a draft with a template, precedence, subject and text, for W2's
  COMTRAFICSUM.

## The W2 screens

The four W2 screens require F8 first (spec section 8). F11 works in both layers.

| Screen | Keys | Core calls |
|---|---|---|
| Every screen | `F11` enters radio silence (EMCON) immediately. To leave, press it again or use SETTINGS `e`, then confirm with `y`. | `emcon` |
| Find a message (MSG-SEARCH), `s` `F6` | `/` the fields, Ctrl+Enter (or Enter in a field) search, Enter read, `n` new search | `search` |
| What happened (MSG-ACTIVITY), `a` `F7` | Left/Right tabs, `/` events of, `c` clear view, Up/Down/PgUp/PgDn/Home/End scroll | `log` with `stream` and `after`, `activity_counters` |
| Reports (MSG-REPORTS), `r` | `1` station log, `2` COMTRAFSTAT, `3` COMTRAFICSUM, `e` export, `/` the days, PgUp/PgDn | `report` |
| Parts asked for again (RESENDS), `e` | Enter read, `s` send, `A` send all, `d` drop, `w` when, `g` read again | `parts_queue`, `parts_queue_send`, `parts_queue_drop`, `book_list`, `services_list` |

- **Search, Activity and Reports only read.** `calls.ts` `W2_READS` gives the reason each call
  writes nothing, checked against the core's source.
  - `parts_queue` is also a read: it takes incoming requests into the queue once each, and that
    bookkeeping queues, keys and sends nothing.
- **MSG-SEARCH.**
  - It has the spec's fields: sender, serial, DTG, recipient, type, the four filter boxes, and the
    advanced expression, which the core parses.
  - The results use the in-box columns. Under them is the core's own effective filter.
  - A bad expression comes back in the core's words, with the character where it went wrong.
  - The last search is asked again when the screen comes back.
- **MSG-ACTIVITY.**
  - Each tab tails the core's log every 2 s with `after`, while the screen is shown. Lines it has
    already seen are dropped, and a slow reply never doubles a line.
  - EVENTS shows the lines of the messages that match the `/` box.
  - `c` clears the view only.
  - The view follows the newest line until the operator scrolls up, and End follows it again.
- **MSG-REPORTS: the days.** A day is typed as YYYY-MM-DD or moved in place:
  - Up is a day earlier and Down a day later;
  - PgUp and PgDn move a month;
  - the wheel moves one day per notch, up earlier, as gale-term's does;
  - a click on the month grid picks a day.

  The core takes 10 to 200 lines per page. Bad days and a first day after the last are refused
  before the core is asked.
- **MSG-REPORTS: COMTRAFICSUM** opens the core's draft (FREE_FORM, precedence, subject, text) in
  MSG-COMPOSE. It is checked and sent there like any message, after its own question. Nothing is
  sent from Reports.
- **MSG-REPORTS: `e` writes nothing, and says why** (`calls.ts` `NO_CORE_CALL`).
  > **Superseded 2026-11-25:** appliance-core 80f5721 added `report_export`, and `e` now writes
  > the report shown to the export folder through it; `NO_CORE_CALL` is gone. See "The radio side
  > (appliance-core 80f5721)" below. The text of this entry is kept as it was written.
  - The core has no call that writes a report. `report` returns text, and `export` takes a message
    id.
  - gale-term writes the report itself, on the box. gale-web runs in the browser, and a download
    would land outside the core's export area.
  - The message `export` stays DIRECT. It writes only `<store>/export/<id>.txt` and
    `<id>.corrected.txt`, with the id made safe (`api_inbox.cpp` `export_msg`), so nothing lands
    outside the core's export area.
- **RESENDS: the screen.**
  - One row per request a station sent, open ones first.
  - Line 3 is the core's summary and this hour's room. The cap is on the status strip, as on every
    screen.
  - The list is read again after every act (one pooled send can clear other rows), on `g`, and when
    the counters, EMCON or the cap move.
  - The selection is the operator's, by request id.
- **RESENDS: `s` and `A` are traffic** (`calls.ts` TRAFFIC).
  - Their ask carries `gate: 'traffic'` and writes first, so it is a send through the y dialog
    (`sendRoute`, see "The protected confirm"): the gale-tx WAV route, loopback, or the station
    controller's route, where the keyboard `y` hands it down over SIS and the controller keys the
    radio. Never in training, and the route is asked again after the y. A resend held for the net
    slot is asked as any change and keys nothing now; OUTBOX release keys it later.
  - `w` picks now or the next net slot, and the net box names one.
  - A resend carries its service (roadmap #18, stage 1; the core's `docs/api.md`, "Services": the
    parts calls take `service`, and a pooled send to ALL is refused without one). It is the
    service of the station that asked: its address book entry's (`book_list`), else the
    operator's pick in the Service box above the list (shown when the station sends in more than
    one service), else the one service it sends in. The list has a Service column, the question
    names it, and `parts_queue_send` carries it. A station with no service known is refused
    before any question. `A` refuses requests of two services: one send is one service.
  - Under EMCON a send now is refused before any question. A net-slot send is held for the slot.
  - The core sends up to this hour's room and keeps the rest (HELD-CAP), and the question says how
    many go now.
  - What the cap holds back does not go by itself (W3 review N5). The question, `A`'s headline and
    the result line say "N waits: press s or A again after HH:MMZ". The question takes the time
    from the core's status cap (`cap.sources` parts_resend `resets_at`), and the result line from
    the send's `room_at`.
  - With no flagged list from the core, `s` reads `parts_list` for each part's own state, so a part
    already sent or held is never counted as still to go.
- **RESENDS: `A` is protected and exact.** The core's send-all takes no ids, so `A` works the way
  W1's mark-all does:
  - Its question reads the queue and names exactly which requests go, how many pooled sends that
    is, and this hour's room.
  - After the y, the act sends each named request by its id. It reads the queue again before each
    one, so a request an earlier pooled send already answered is not sent twice.
  - A request that arrives after the question is not sent. A pooled send still answers every
    station asking for that same part, because it is one transmission.
  - FLAGGED requests are the operator's call. `A` leaves them out, along with a waiting request that
    also carries a flagged part, because sending it by id would send that part too. It names them,
    and `s` sends each.
  - A lost reply stops `A` with "unknown: check Waiting to send (OUTBOX) and RESENDS". Nothing more
    is sent blind.
- **RESENDS: `d`** drops a request's waiting or flagged parts after one question. It sends nothing,
  so it carries no traffic gate.

## The W3 screens

All four are Station screens (spec section 8): F8 first, then the letter or the F-key.

| Screen | Keys | Core calls |
|---|---|---|
| Answer by itself (BBS-SETUP), `b` | Up/Down pick a field, Enter or Space change it, `s` save, `P` purge, `g` read again | `bbs_get`, `bbs_set`, `purge` |
| Calls we deliver for (BBS-GUARD), `g` | Tab other pane, `a` add, Enter edit, Del remove, `g` read again | `guard_list`, `guard_set`, `alias_list`, `alias_set`, `alias_del` |
| Pass traffic on (BBS-ROUTES), `u` `F9` | `a` add, Enter edit, Del remove, `+` `-` move (at once), `u` move back, `R` re-run, `o` routing on/off, `B` broadcast RI | `route_list`, `route_set`, `route_del`, `route_move`, `route_rerun`, `bbs_set`, `keys_list`, `book_list`, `services_list` |
| Antenna tuner (TUNER), `l` | `r` recall, `b` bypass, `1` `2` antenna, `s` store, `t` tune (`m` memory, `f` full), `g` read again | `tuner_status`, `tuner_recall`, `tuner_bypass`, `tuner_antenna`, `tuner_store`, `tuner_tune` |

- **BBS-SETUP.**
  - A change is made on the screen only and marked `*`.
  - `s` sends the changed fields, and only those, in one `bbs_set`, after one question. The act
    reads `bbs_get` again first. It refuses when the settings can't be read, or when a changed
    field was changed elsewhere since the screen read it.
  - If `bbs_get` fails when the screen opens, nothing can be saved.
- **Machine mode ON and routing ON are protected** (`calls.ts` `PROTECTED_WHEN`):
  - the ask says `gate: 'traffic'`: keyboard y, the gale-tx WAV route or loopback, never in
    training, and the route asked again after the y. Each is a standing mode, not a send through
    the y dialog, so it stays refused on the station controller's route (`burstRoute`, see "The
    protected confirm");
  - the act reads `bbs_get` again after the y.

  An asked save never carries those two fields (their last word is `undefined`). The guard reads
  an object literal's last word on a field, so a later spread counts as on.
- **Machine mode OFF and routing OFF act at once** (coordinator ruling on W3; `DIRECT`, owned by
  `screens/bbs/direct.ts`), as gale-term's routing OFF does: Enter on Machine mode while it is
  ON, and `o` while routing is ON. Each says one line. A direct `bbs_set` may carry only
  `machine_mode` and `routing`, each the literal `false`: the guard refuses a spread, another key,
  a `true`, a variable or a choice, so the OFF lane can never turn anything ON.
- **A rule moves at once** (`+` `-`, `DIRECT`): one place per press, one line, and `u` moves it
  back (the same rule, by id). A move sends nothing; the re-run does, and asks.
- **Purge** (`P`) is protected (`PROTECTED`). Its question carries a `check`: the dry run, read
  inside the question's own flight, which names the count and what is kept back. The act runs
  the dry run again and refuses on a different count. A dry run is a read (`READ_WHEN_TRUE`). In
  training it purges the practice store only, so it is not refused, and the question and the
  result line say so.
  - The age is the one the question showed (W3 review N3). The core's dry run names the days it
    counted, and the second dry run and the purge both send exactly that number, so a
    `purge_days` changed meanwhile is never read.
  - The core has no purge by ids (W3 review N4), so the count check stays.
    - The ids must match too: every id, or the first 200 when there are more (the core's limit).
      Above 200 the question says so: "the ids for the first 200 only".
    - The second dry run must come from the same store as the first, by its `training` flag
      (W4 review N2).
    - Training flipping after the y is refused by the Confirmer, as for every act (W4 review B1).
- **The number ranges are the core's** (W3 review N6, `screens/bbs/fields.ts`, cited to
  `bbs.cpp` lines at 76390b1): `max_errors` 0 to 100, `auto_per_hour` 0 to 120, `data_rate_bps`
  50 to 9600, `duty_s` 5 to 3600, and `zee_max_bytes` 0 or 256 to 8192. The stub refuses the same
  values.
- **BBS-GUARD.** Every add, edit and remove asks. `guard_set` replaces the list whole, so its act
  reads the list again and refuses if it changed since the question.
- **BBS-ROUTES.**
  - It only stores each rule's ordered ALE address list, which the core hands to greybeard-ale's
    link controller. Nothing here calls, links or tunes.
  - The rule panel checks match, route, the ALE addresses, the key (this station's keys only,
    from `keys_list`) and the schedule (none or HHMMZ) before it asks.
  - Every rule has its service (roadmap #18, stage 1; the core's `docs/api.md`, "Services"): the
    core refuses a rule without one, and a rule with an ALE address of another service. The
    rule's service is its ALE addresses' (their address book entries', `book_list`), else the
    operator's pick from the services the core lists (`services_list`), else the one service the
    station sends in. ALE addresses of two services are refused before any question. The list,
    the panel and the question show it, and `route_set` carries it as `service`.
  - `R` reads the dry run's count first. The real run is traffic (`TRAFFIC_UNLESS_TRUE`).
- **TUNER** goes through the core's `tuner_*` calls (docs/ldg-tuner.md section 5). gale-web never
  opens the tuner's socket.
  - Requests go in section 5.2's `{cmd, args}` shape with JSON types, and wait 35 s.
  - A reply must say `ldg-tuner/1`. An error is `{code, reason}`, shown as it comes.
  - The screen draws the tuner block from the core's status (or the last reply): relays as sent,
    meter, last tune, last error, and why tuning or the relays are blocked now. The status strip
    names the tuner when the block is there.
  - `r`, `b`, `1` and `2` are plain keys (`DIRECT`, owned by `screens/tuner/direct.ts`). The
    tuner refuses a relay change while keyed.
  - `r` recalls nothing: gale-web doesn't know the FT-897D's channel, and says so, as gale-term
    does. It names the FT-897D's label from `receivers_status` when the core gives one; its help
    line says the same.
  - `s` asks.
  - `t` is a transmit (`TRAFFIC`): the traffic gate, then the tuner's own TX gate in the check
    and again after the y. Only that act sends `confirm: "Y"`.
  - In training every key that changes the tuner is refused: ldg-tuner/1 cannot tell a
    simulated tuner from the real one.
  - A core without the calls (76390b1) gets "tuner not available from this core".
- **TUNER: the channel view** (docs/ldg-tuner.md rule 7, sections 5.4 and 5.7, contract_rev 3;
  gale-term `tuner_lines` as built). A pane of its own above the tuner block, display only. It
  never shows a frequency: the block has none.
  - `Antenna  <port>, <who set it>`: `relays.antenna` and `relays.port_by` in plain words, rev 3 only.
  - `Channel antennas: RX <ant_rx> / TX <ant_tx>   tuner on antenna <port>   recalled on <n>`, or
    "none named yet", or "not served" with the daemon's revision when it is older than 2.
  - With `post_tx_pending`: "RX on antenna N (ant_tx): return to ant_rx pending since HH:MM:SSZ",
    and the error row says why. Otherwise, off ant_rx, the pane says whether it is the core's
    pre-transmit switch (rev 3: `port_by` `pre_tx`; rev 2: ant_tx with its recall run there) or
    an override that the next channel change undoes.
  - The tuner block lists refused-antenna under "Tuning blocked" when the tuner is off ant_tx. It
    gives the refusals rev 2 added in plain words under the error row. It reads the relays as
    refused while the meter's `fwd_w` is 0.1 W or more.
  - `1` and `2` stay the operator's override. Off the channel's ant_rx, the line says that the
    next channel change puts ant_rx back. The store question names ant_tx, read in its own check.
  - `tuner_channel`, `tuner_pre_tx` and `tuner_post_tx` are the core's calls. `api.ts` has no
    function for them, no key sends them, and the stub core neither answers nor forwards them
    from a client.
  - "Channel view" is the coordinator's reading of the brief's term: a display-only Channel pane
    matching gale-term's TUNER. The screen spec has no such word.
- **The stub tuner** (`src/core/stub-tuner.ts`) answers the seven calls in section 5's shapes.
  - `?stub=1&tuner=0` is a core without them.
  - `?stub=1&tuner=sim` forwards each call, as it came, to `window.__tunerForward`. The Playwright
    walk exposes that function over the real simulator (`e2e/tuner-sim.ts`:
    `python3 -I tools/ldg_tuner.py --conf <conf> serve --simulate --socket <short path>` under
    `.tmp/`), and so do the Vitest tuner tests.
  - It serves contract_rev 3: the channel block, `relays.port_by`, `post_tx_pending` and its
    since, and the meter's `fwd_w` (`core.tuner.fwdW`). Relays are refused at 0.1 W or more, and
    a tune above 25 W. `core.tuner.contractRev` set to 2 or `null` gives the older blocks.
  - Only a test drives `tuner_channel`, `tuner_pre_tx` and `tuner_post_tx`, through
    `core.tuner.request()`. `src/screens/tuner/tuner.test.ts` runs the same sequence against the
    real simulator, so the stub's fields match the daemon's.
  - "Training stub" is the coordinator's reading of the brief's term: contract_rev 3 in the stub
    tuner, driven only from test controls. TUNER still refuses every change in training.

The guard (W2 review N1) also checks:
- `ask` comes only from `useFrame()`, or from a parameter named `ask` that each caller feeds
  the frame's own `ask` by name;
- a screen may not define, import or take its own `ask`;
- a function that asks is only ever called directly;
- `gate: 'traffic'` must be the last word on `gate`, with no spread after it;
- no timer or microtask scheduler (`setTimeout`, `queueMicrotask` and the like) inside an act;
- the frame context is read by name only: a computed index, a rest or spread, `Object.values`,
  `Reflect.get` and the like are refused.

W4 adds these (W3 review N1 and N2):
- **Inside an act or a check**, nothing may start work that runs after it:
  - no timer or microtask scheduler;
  - no `addEventListener`, `.then`, `.catch` or `.finally`;
  - no `new Promise`;
  - no async function defined inside it;
  - every call that gives back a promise is awaited where it is made, or handed straight back
    by `return`. A promise kept in a variable or an array counts as not awaited.
- **Anywhere in a screen or frame file:**
  - a timer is called only by its own name. `const later = setTimeout`, `window.setTimeout`
    as a value, and destructuring a timer out of `window` are all refused;
  - no `WebSocket`, by name, through `window` or `globalThis`, or under another name;
  - no raw `request`: `x.request` or `x['request']`, read or called, or destructured, is refused
    when it can be called or the checker can't type it. A RESENDS row's `request` is a string id
    and passes;
  - `undefined`, `NaN` and `Infinity` may not be declared or bound, so the guard's "plainly off"
    reading of `undefined` always means the global. `false` is a keyword and can't be bound.

The W4 review (N1) adds:
- **Inside an act or a check:**
  - a function declared in a guarded file and called there is followed, through the functions it
    calls in turn. One that starts work running later (a timer, a listener, a then, an observer,
    an `on*` handler) is refused at the call;
  - a change call is made at the act's own level only, never in a callback (`forEach`, `map`,
    `filter`, `reduce`, or any nested function). A `for` loop with `await` passes;
  - no `on*` handler may be set, and no `MutationObserver`, `IntersectionObserver`,
    `ResizeObserver` or `PerformanceObserver` made.
- **Anywhere in a screen or frame file:**
  - no `window`, `globalThis`, `self` or `document` looked up by a computed name;
  - no `Reflect.get`, `apply` or `construct`, and no `Object.getOwnPropertyDescriptor(s)`;
  - no function read by a computed name: `x[k]` that can be called, or that is then called;
  - no `fetch`, `XMLHttpRequest`, `EventSource` or `sendBeacon`.
  - A raw `request` through a cast (`as any`, or a typed shape) is refused by the callable rule.
- Not followed: a function the act gets as a parameter (`after`). The guard can't see its body.
  Every screen passes one that reads again.

The W4 re-check adds:
- **Anywhere in a screen or frame file**, even where the CSP would block them at run time:
  - `eval` (direct or indirect), `Function`, any `.constructor` read, `Worker`, `SharedWorker` and
    `Image`;
  - `import()` of anything but a literal relative path (the dev-only lazy screen passes);
  - a `.src`, `.href`, `.action` or `.srcset` assigned, and `setAttribute` of those, or of a name
    the guard can't read;
  - anything named `request` called after a cast, a paren or a `!`, whatever its type, and any
    function named `request`. Compose's and Setup's field builders are now `fieldsToSend`.
- **Inside an act or a check:**
  - `.call`, `.apply` or `.bind` on a function (`api.call` is a method of the call list, not this);
  - `postMessage` and `Atomics.waitAsync`, which defer work.

The offline check (N4) lets the switch-label exception through only where the TypeScript parser
finds a real identifier token in a JavaScript file's raw bytes. A label inside a string,
template, regex or comment fails, and so does one that undoing escapes creates.

## The guide and training (W4)

| Screen | Layer | Keys | Core calls |
|---|---|---|---|
| Guide (GUIDE), `?` `F1` on every screen | both | Left/Right topic, Up/Down/PgUp/PgDn/Home/End, Enter open, `1`-`9` see also, `n` next step, Esc back; Station: `E` edit, `R` put back | `guide_help`, `guide_start`, `guide_list`, `guide_get`, `guide_page_get`, `guide_page_put`, `guide_page_reset` |
| Practice traffic (TRAINING), `t` | Station | `t` on/off, `R` start the practice over, `g` read again | `training_status`, `training` |

- **The guide holds no text of its own.** Every page is the core's `lines`, drawn as given.
  - `?` asks `guide_help` with the screen's id, by `screens.ts` `coreScreenId`: first start is
    `FORM-SETUP`, and every other id goes as it is.
  - A screen with no page of its own (STATION, TUNER) gets the core's MAIN page, found false,
    and the screen says so.
  - Topics: this screen; on MSG-COMPOSE, the page of the message type being written
    (`guide_help` `type`); first start, the seven steps of `guide_start` ticked as the core ticks
    them; and all pages, `guide_list`, with every form (`FORM-`) and message type (`TYPE-`) page.
    Enter opens a step or a page, `1` to `9` a see-also page, and Esc goes back through them.
  - Every topic leads with the next step (`guide_start` `next`), and `n` goes there: to the
    screen when gale-web has it in this layer (the first message, New message), else to its page.
  - F1 opens it from first start as well, on the walkthrough. The core answers the guide in setup
    mode from its built-in pages. From there only Esc leads anywhere: back to first start.
  - The section 8 walk still sends without the guide ever opening.
- **Editing a page** is Station-layer only (`screens/guide/acts.ts`).
  - `E` reads the page's source (`guide_page_get`) into a box. Ctrl+Enter asks one question, and
    a keyboard y writes it (`guide_page_put`).
  - The core takes the page id from the text's PAGE line, so a text naming another page, or
    none, is refused before the question.
  - `R` asks, then puts the page back as built (`guide_page_reset`). A page that is the built-in
    one has nothing to put back, and nothing is asked.
  - Form and message-type pages are made from their template and offer no edit.
  - Guide calls answer from the real station's pages even in training, so there the question
    says the change is used outside training too.
- **Training** is entered and left only from TRAINING, a Station screen (`screens/training/acts.ts`).
  - `t` asks once. The check reads `training_status`. If training moved after the question, the
    Confirmer refuses the y before the act (W4 review B1).
  - Leaving names what waits in the station's own store (`real`).
  - `R` asks, then sends `training {reload: Y}`: the practice store emptied and filled again.
    With training off the core turns it on as well, and the question says so. A reload that fails
    leaves training off on the real core, and the result line says where training stands.
- **Which store answered** (`core/training.ts`).
  - While training is on, every reply but the two training calls carries `"training": true`
    (`api_server.cpp` `mark_training`). The training calls answer `on` from the real station.
  - The frame follows the latest word from any reply: the TRAINING badge in the title bar and the
    magenta band, on every screen.
- **When training flips**, every open screen is shown afresh from the store now in use (frame
  `flipTraining`), the BBS screens among them.
  - MSG-VIEW goes back to the in box, and is dropped from the Esc stack. Compose's draft is
    dropped.
  - A question open or being checked closes, saying why (`Confirmer.storeChanged`). An act already
    running after its y is left to finish, and stays the one question in flight until it does.
  - The frame learns of a flip from the next reply, up to a second later. So the store is also
    checked after every y (W4 review B1, below).
- **Nothing is sent in training.** The traffic gate refuses every traffic question there, and
  again after the y (`confirm/gate.ts`).
- In training the BBS result lines end "(practice store)", from the act's own reply (W3 review
  N7). The purge result says "from the practice store".

## First start (SETUP)

A box with no call shows only the first-start screen (`src/screens/Setup.tsx`):
- It draws the core's SETUP form (`form_get`), whose one field is the station call (`upper`,
  checked as a station call). A secret field is never drawn (`fieldSecret`). On a core that serves
  no form, the screen asks for the call alone and sets it with `setup_station`.
- Leaving the field runs `form_check`, and a problem shows beside the field in the core's words.
- Enter (or Ctrl+Enter) asks one question, because the call can't be changed here once it is
  set. A keyboard y runs `form_submit`, and the core runs `setup_station`, makes the keys and
  card, and starts the station. The help line gives the call and the fingerprint to read to the
  keymaster. The card text is never drawn.
- The real core closes the port and reopens it as the new station. The screen reconnects, sees
  the call in `status` and lands on STATION, This station (review N6). STATION shows the call and
  the fingerprint from the core's `station_card` and stays until Enter. After that it is on the
  rail and on `i` from the start screen. A reply lost in that restart reads "unknown", never "not
  set".
- The walk from a fresh box takes 3 keystrokes for SETUP beyond typing the call (Enter, y, and
  Enter to leave the fingerprint). The send that follows takes its own 5 (F2, Tab, Tab,
  Ctrl+Enter, y). That holds on the stub and on the real core.

## The protected confirm

- `src/confirm/protected.ts` holds the rules and `src/confirm/ConfirmPanel.tsx` the panel. The
  route recheck lives in `src/confirm/controller.ts` and `src/confirm/gate.ts`.
- The panel replaces the action bar and help line in place, and takes focus.
- Yes comes only from a trusted `y` keydown on the panel, at least 300 ms after it opened. It
  must not be an autorepeat, have no Ctrl/Alt/Meta, and not be part of an IME composition.
- A `y` typed ahead of the question falls inside the 300 ms and is dropped. A paste never
  arrives as a keydown.
- Clicks and synthetic events never say yes. A click on Yes flashes "press y on the keyboard".
- Enter, Esc, `n`, any other key, a click on No and a right click all answer No.
- `ask()` is the only way a screen asks. A screen that must check with the core first (Compose's
  `compose_check`) passes that as `spec.check`. The Confirmer marks itself busy and records the
  screen, layer and showing before that first wait.
- One question at a time. A second ask while one is checking, waiting on the core, open, or
  running its act is refused with one line.
- **The store** (W4 review B1). Every question records which store answered when it was asked:
  the core's status says `"training": true` for the practice store.
  - After the y, before any act, the status is read again. If training was turned on or off
    meanwhile (another client, gale-term, or the lag before the frame hears of it), the act is
    refused, and the line names the store the question was about.
  - A status that can't be read after the y refuses too.
  - This is the one place: no act checks training itself.
- **The store, for keys that act at once** (W4 re-check, `confirm/store.ts` `inStore`). The same
  rule applies with no question:
  - Every DIRECT change (QSL without send, done, discard, tag, correct, hold, export, machine
    mode OFF, routing OFF, a rule move), each undo, the TUNER relays, and the read-on-open (`get`
    with `read`) each carry the frame's keypress: a frozen `{ training }` the frame hands the
    action's `run` as the key is taken (an undo, its own `u`). The read-on-open uses `shown`, the
    keypress of the screen's showing.
  - The status is read again just before the change. If training changed, or the status can't
    be read, nothing is done, and the line names the store the key was about.
  - The guard allows such a change only as the body of the arrow handed to `inStore`. The second
    argument must be exactly `k.training`, where `k` is a `Keypress` parameter with no default
    that is never reassigned, or `shown` from `useFrame()`. A `Keypress` parameter is fed only
    such a keypress, by name. Outside the frame, `Keypress` may only type a parameter, and no
    `training` is ever assigned. So a local, a literal, a cast or a value read from the status is
    refused.
- **What the store check does not close** (the core's gap, `confirm/store.ts` `CORE_STORE_GAP`).
  > **Closed 2026-11-25:** appliance-core 80f5721 takes `expect_store` on any request and refuses
  > one meant for the other store; every change gale-web sends after its store check carries it.
  > See "The radio side (appliance-core 80f5721)" below. The text of this entry is kept as it was
  > written.
  - A question, and a key that acts at once, refuse when training changed before the change is
    sent.
  - The check and the change are two requests. So a flip by another client in the milliseconds
    between the re-read and the change can still land the change in the other store. The W4
    re-check measured windows of 3 to 15 ms.
  - Closing it needs the core 76390b1 to refuse a request meant for the other store: a request
    that names the store it expects, or training per connection.
  - When the core has that, it slots in at one place, `sentFor` in `confirm/store.ts`. Every
    change made after a store check goes out through it: `inStore`'s, and every act
    `Confirmer.yes` runs. It is a TODO hook with no field name invented.
- An ask is dropped if, during any of its waits, the screen, the layer or the screen's showing
  changes. Leaving Compose and opening it again counts as a new showing.
- Every question is a new panel (`Question`, keyed on its seq), so its 300 ms window and its
  flash start fresh.
- First start closes any question, asked or asking.
- While a question is open, nothing underneath it changes the screen: not the rail, the
  counters, the F-keys or a right click. The text-size keys still work.
- A traffic act is offered only on the pinned gale-tx WAV route (or exactly `loopback`, or
  `loopback ` and its pair), never in training. The route and the link are asked again after
  the `y`, and a change sends nothing.
- A send through the y dialog (compose, QSL receipt, retransmit, release, requeue, resend, a form
  that queues traffic) and OUTBOX hold are offered on the station controller's route as well: the
  core's exact route name `greybeard-ale station controller over STANAG 5066 SIS (frames to the
  outbox)`, never a near match (roadmap #18, D11; `src/confirm/gate.ts` `sendRoute`). The core
  writes the frame, the question opens on its `key_prepare`, and only the keyboard `y`
  (`key_confirm`) hands it down over SIS. Every other traffic act (a tune, a standing mode, a
  routing re-run, a setting) stays refused on that route.
- The confirm says what the route does. The gale-tx route queues WAV and the radio is not
  keyed; loopback is practice; on the station controller's route the `y` keys the radio, through
  the controller and gale-key.
- A send whose reply is lost (a timeout, or the link dropped after it went out) reads
  `unknown: check Waiting to send (OUTBOX)`, never `not sent`. The core may have queued it.
- Nothing opens while the core is down.

## Layers and secrets

- The Operate layer is the default. F8 switches to Station setup. Going back to Operate closes
  any Station screen, drops Station screens from the Esc stack, and lands on MAIN. A Station
  screen never opens, and its keys never act, outside the Station layer.
- A field is secret by gale-term's `field_secret` rules (`src/core/secrets.ts`). Compose never
  draws a secret default. When a template cannot be read, every typed field is hidden. The
  client also drops every reply key holding `frequenc`, `passphrase` or `secret`, except a
  field's boolean `secret` flag. (2026-11-25: `freq` and `hz` now, which take in `frequenc` and
  `khz`, as appliance-core 80f5721 promises no reply key with them.)

## Calls that change something

`src/core/calls.ts` lists every core call as read-only (`READ_ONLY`) or change-making
(`CHANGING`). `get` counts as change-making when it carries `read`, since that marks the
message read. A new call goes into one list on purpose, or the tests fail.

W1 adds three lists to `calls.ts`:
- `DIRECT` (`qsl` without `send`, `mark`, `tag`, `correct`, `hold`, `export`): reversible changes that
  send nothing, made at once. Each entry names the files that own it (only
  `screens/msg/direct.ts`) and gives the reason ("queues, keys and deletes nothing; reversible").
  The guard lets a DIRECT call outside ask() only in an owning file, only through `api.name(...)`,
  and never `qsl` with `send`.

The guard covers `src/screens/`, `src/frame/`, `src/confirm/`, `src/state/` and `App.tsx`. It
reads them as one TypeScript program, so it can resolve calls between files.
- Property keys are normalised, so `send`, `'send'` and `["send"]` all count. A computed key it
  can't read counts as present.
- `(api)`, `api!`, `api as Api` and `ctx['api']` are seen through.
- It follows `api` and nothing else, so `api` may appear only where it can be followed (W1 review
  leftover). A read of `api` (the name, `x.api` or `x['api']`) is allowed only:
  - as the object of a direct call, `api.name(...)`;
  - as an argument to a function declared in a guarded file, whose parameter there is named
    `api`. The type checker resolves the call. A callback, a library function (`Reflect.get`,
    `Object.values`, `.call`, `.bind`) or anything it can't resolve is refused;
  - in the dependency list of `useEffect`, `useLayoutEffect`, `useCallback` or `useMemo`
    imported from `react`, which nothing reads;
  - as the value of a declaration named `api`, or as the target of an assignment;
  - as a property named `api` in an object literal, and only in `App.tsx`, which builds the
    frame's context and the Confirmer's deps.
- Everything else is refused: `[api][0]`, `{ a: api }.a`, `() => api`, `return api`, `(0, api)`,
  `c ? api : x`, `api || x`, a template, a spread, a JSX attribute, `const a = api`, `a = api`,
  `{ api: a }`, `import { api as a }`, and `api.x` not called directly (`.call`, `.apply`,
  `.bind`, `(api.x)(...)`, passing it on).
- A parameter by another name typed `Api` is refused, whether the type is named or resolved by the
  checker (`type A = Api`, `FrameCtx['api']`). So is any parameter typed `any`, and the string
  `'api'` anywhere but an index (`Reflect.get(ctx, 'api')`). Outside `App.tsx`, no other
  expression may have the type `Api`, alone or in a union.
- Anything it can't resolve fails.
- `TRAFFIC` (`compose_send`, `retransmit`, `release`, `requeue`, and W2's `parts_queue_send`) and `TRAFFIC_WHEN` (`qsl` with
  `send`) are the calls that queue traffic. The ask() around each must say `gate: 'traffic'` as a
  plain string, or the guard fails.
- `UNASKED` holds the one change made without a question: `get` with `read`, which marks a
  message read when it is opened. Only the function `markReadOnOpen` in
  `src/screens/msg/View.tsx` may make it. The guard checks that function's name, and the tests
  check that only one function has it. The reason is in `calls.ts`. The spec and gale-term
  mark a message read on open, and that change queues, keys and deletes nothing. A y on every
  open would put a question on the commonest Operate act.

`src/core/calls.guard.test.ts` parses every file under `src/screens/` and `src/frame/`, and
`App.tsx`. It fails when a change-making call on `api` sits anywhere but inside the `act`
passed to `ask()`. It also fails on:
- `api.call` with a non-literal name;
- destructuring or indexing `api`;
- an `api` function that is not in the list;
- a raw `request()`;
- `api.transport`.

A W1 screen asks the operator through `ask()`, or the test fails. Every W1 change asks one
question. Traffic acts carry the gate.

RESENDS after the W2 review:
- `s` and `d` read the queue in their own check, so the question shows the row as it is now (N3).
- With no room this hour, `s` says nothing goes now and it will wait for the hourly cap. A's
  headline says how many go now and how many wait (N2).
- `d` reads `parts_list` (a read: every request a station sent, each part's own state) in its
  check and names exactly the parts the core drops (waiting, flagged, unchecked, not ours), and the
  rest as not touched. It is right even when one station asked twice for the same part.
  `parts_list` on 76390b1: `{ok, hold_s, sets, requests: [{id, from, kind, tag, missing: [n],
  states: [s]}]}`, open requests only unless `all`.
- A's left-for-you names, per request, the parts that wait for the operator and the parts a
  named row's pooled send answers anyway (N6).

## The radio side (appliance-core 80f5721)

Five Station-setup screens read the core's radio-side calls (docs/api.md, "The radio side"). Each
id is the core's own guide page, so `?` and F1 open it. Each says when the store drive is not
mounted, when the scanner stops answering (the last reply stays, greyed), and when the core has
no such call ("unknown cmd": a core before 80f5721).

| Screen | Key | Call | Keys on it |
|---|---|---|---|
| The scanner (RADIO) | `d` | `scanner_status`, every 2 s | `h` hold the window shown, `H` hold a window typed, `r` release: at once. `c` record a channel: one question. No plan order: the scan plan comes from the service tables and the services worked (the core refuses `scanner_plan`) |
| Calls heard (CALLS) | `k` | `word_feed`, every 2 s | Enter details, `/` station filter, `x` all, `s` HEARD |
| Stations heard (HEARD) | `w` | `heard_stations`, every 10 s | Enter its calls (CALLS), `f` favourites only |
| Station health (HEALTH) | `h` | `station_health`, every 5 s | `g` read again |
| Recordings (CAPTURES) | `v` | `captures_list`, every 10 s | `g` read again, `A` plays the picked recording in the browser (on the box's speakers), `S` stops. Playback is ruled: "Play in the browser"; a row the core gives no id for says "not served by this core" (see "Captures playback") |

- **Channels by name only.** The core names every channel (a designator, a scan-plan label, a
  `W<w>C<c>` place, or `unlisted`) and promises no reply key with `khz`, `hz` or `freq`.
  `src/core/secrets.ts` drops any such key from every reply all the same. A recording's file
  name is never drawn: the engine puts the dial in it (greybeard-ale `src/ale_engine.cpp` names
  the tag `<dial>kHz`), and the core passes it through. CAPTURES reads only its leading time
  stamp. A typed channel (RADIO `c`) is a name; a number is refused.
- **Nothing transmits.** Hold and release go at once (calls.ts DIRECT, `screens/radio/direct.ts`,
  through `inStore`): they change only where the radio listens, every hold ends by itself, and the
  other key undoes it. Record and plan are asked: a recording is written to the store, and a plan
  switch changes every window and releases a hold.
- **Favourites are read only.** The core reads `favourites.txt` and has no call that changes it,
  so HEARD has no favourite edit.
- **In training** the practice station has no scanner socket (80f5721 `src/training.cpp` sets no
  link monitor), so RADIO says NO SCANNER and every order is refused; the files are the same.

What else 80f5721 brought, where gale-web had a place for it:
- **`expect_store` on every change.** `confirm/store.ts` `sentFor` runs each change (every act
  after its y, and every change made at once through `inStore`) inside `core/expect.ts`
  `withExpected`, and `api.ts` stamps each change-making call with the store it was meant for.
  The core refuses one for the other store (`store_mismatch`) and does nothing; the line says
  so. Reads are never stamped. `store_mode` on every reply tells the frame which store answered,
  a refusal included.
  - **Except `bbs_set`** (`core/expect.ts` `UNSTAMPED`). 80f5721 checks the field, then hands the
    whole line, the field still in it, to the call's handler (`src/api_server.cpp:2652`), and
    `bbs_set` refuses any field that is not a setting: "unknown setting expect_store"
    (`src/bbs.cpp:376-379`). So `bbs_set` goes out unstamped, with only the store re-read just
    before it, as every change went before 80f5721. The stub refuses a stamped `bbs_set` the same
    way. `compose_send` stays stamped: its handler keeps the field as a form value and only warns
    (`src/compose.cpp:1505-1508`), and the screen shows no warnings.
    > **Superseded 2026-11-25 for 0fb6c5b:** appliance-core 0fb6c5b (phoenix_nest_mars#3) takes
    > `expect_store` off the request once it is checked, for every call, before any handler sees
    > it (`src/api_server.cpp:2652-2666`, `docs/api.md:14-16`). So `bbs_set` is stamped like
    > every other change, `core/expect.ts` `UNSTAMPED` is empty, and the stub makes a stamped
    > `bbs_set` for the store in force and refuses one for the other. The compose calls no longer
    > warn either. The text above is kept as it was written.
- **MSG-REPORTS `e`** writes the report shown to the export folder (`report_export`), at once,
  as `export` does for a message. The file is `kind-from-to.txt` with the report's own kind in
  lower case, for example `comtrafstat-2026-11-26-2026-11-26.txt` (`src/api_inbox.cpp:1655`,
  gale-term's `tools/gale_term.py:4537`).
- **Modem decodes** (`unverified`) are labelled UNVERIFIED in the in box, and MSG-VIEW shows every
  byte as the core escaped it, with the byte count and nothing trimmed. They have no known sender,
  so `r` refuses.
- **`r` (Reply)** asks `reply_draft` and opens MSG-COMPOSE with To, Subject, urgency and the
  form's starting values filled in; the cursor goes to Text.
- **The status strip** shows received, acknowledged and no-frame-ACK counts (and unverified ones),
  the open or next net (`net`, `next_net`), and the scanner (`status.link`).
- **Mark all** still marks exactly the ids its question named, one `mark` each. `mark_all` now
  returns the ids it marked, but it still takes none, so it could mark a message that arrived
  after the question.

## gale-term parity (appliance-core 0fb6c5b)

What gale-term shows that gale-web did not, built so gale-term can come out (Alex, 2026-11-25).
Each row names the screen, the key that gets there, and the core calls it makes.

| # | gale-term | gale-web | Key | Core calls |
|---|---|---|---|---|
| 1 | header state (gale_term.py:1385-1431) | title bar state word: INCOMING, HOLD, SCANNING, NO DATA, NO RADIO, IDLE; a click opens DETAILS | every screen | `scanner_status` every 2 s, `station_health` every 5 s (App.tsx, `frame/radio-state.ts`) |
| 2 | Incoming / Scanning panel (1641-1690) | MAIN: the call to this station with SINAD and the favourite name, else the window by channel name, No radio or Idle and why | start screen | the frame's reads, `word_feed`, `heard_stations` |
| 3 | AMD in Messages (1432-1446) | MAIN Received: AMD from the word feed merged with the in box, marked AMD (modem decodes UNVERIFIED) | start screen | `word_feed`, `list` dir in |
| 4 | the core log line (1698-1700) | MAIN: the newest core log line | start screen | `log` (plain, tailed with `after`) |
| 5 | Signal strip (1801-1822) | MAIN: CH (by name), SINAD, SYNC | start screen | the frame's reads, `word_feed` |
| 6 | status line (1820-1858) | status strip: clock (WWV/GPS/not set), WWV sync, GPS, health, overloads and restarts, lost-sample words | every screen | `station_health` |
| 7 | Details view | DETAILS: clock, GPS, health, the newest calls, the stations heard best; h, k, w open HEALTH, CALLS, HEARD in Station setup | `n` on MAIN (both layers), the state word, any radio part of the strip | `word_feed`, `heard_stations`, `station_health` |
| 8 | F1 Help (1956-1980) | HELP: the keys of the screen it came from, the frame's keys, MAIN's letters, the state legend | `Shift+F1` on every screen, in a field too; the title bar's "Shift+F1 Keys" | none |
| 9 | No data, draw_data_error (8054-8068) | the red NO DATA band on every screen, and NO-DATA, a full-screen form opened by itself from MAIN only (nothing typed elsewhere is lost) | the band, or by itself | `store.mounted` on the radio replies |
| 10 | Settings (1981-2016) | SETTINGS, read only; a line the core serves nothing for says "not served by the core" | `x` on MAIN, Station setup | `status`, `word_feed`, `heard_stations`, `station_health`, `captures_list` |
| B | guided compose (2099, 2177-2180) | MSG-COMPOSE: the template picker, the procedure choice (the template's procedures that the service's formats allow, starting on its usual one) and the precedence choice, below Text | `Alt+T`, `Alt+R`, `Alt+P` (the send walk's keys are unchanged) | `compose_templates`, `compose_form`, `compose_check` |
| 11 | forms and the box file | FORMS (list, `E` template, `R` put back) and FORM-EDIT (every field in the browser; a block of text in a box on the screen) | `f` on MAIN, Station setup; Enter on a form | `form_list`, `form_get`, `form_check`, `form_submit`, `form_template_get`, `form_template_put`, `form_template_reset` |
| 12 | queued-traffic forms (2731-2741, 3277-3287) | FORM-EDIT Ctrl+Enter: the traffic gate for card_send, bundle_send, parts_request, parts_resend, parts_queue_send and net_tape (unless send goes as N) | Ctrl+Enter | `form_check` in the question, `form_submit` after the y |
| 13 | keymaster accept and refuse (3290-3300, 3532-3583) | KEYS: `a` accept with the fingerprint typed as read and how it was checked, `x` refuse, `c` check a card; one question each | `j` on MAIN, Station setup; `j` on FORMS | `keymaster_list`, `cards_list`, `rally_status`, `keymaster_accept`, `keymaster_refuse`, `card_check` (keymaster N) |
| - | captures playback (1964) | CAPTURES: `A` plays the picked recording on the box's speakers (Web Audio), `S` stops | `A`, `S` | `capture_audio` (the core serves it; the stub answers a practice tone) |

- **Which question a form gets** (`screens/forms/gates.ts`). form_submit runs at once, so every
  submit is one question with a keyboard y, after the core's `form_check` inside the question.
  - The call of a built-in form comes from 0fb6c5b's templates (`forms/<ID>.form:7`, the map
    `BUILT_IN_ACTION`), only while the form's origin is "built in", and only while the calls
    `form_get` names (`actions`, `src/forms.cpp:796-801`) agree. `e2e-real/parity.spec.ts`
    compares the map with every built-in form's `actions` and template ACTION lines.
  - A form asked with the traffic gate carries its service (roadmap #18, stage 1; the core's
    `docs/api.md`, "Services": `form_submit` passes its `service` to the call the form runs). It
    is the address book's for the stations the form names (its station picks and its To:
    `formDestinations`), else the operator's pick on FORM-EDIT, else the one service the station
    sends in. FORM-EDIT shows it under the fields and the question names it. With none known
    the form is refused before any question. A form that queues nothing carries none.
  - Any other form is asked as the strongest kind (review N10): the traffic gate, the core's
    check, and the question names the calls the core gives and says the form may queue traffic,
    accept a keymaster, purge or cancel. It also takes a typed check: the form's ID, typed on
    the keyboard on the confirm panel, then Enter, before a keyboard y counts (`ConfirmSpec`
    `typed`, `confirm/protected.ts` `judgeTyping`). Only trusted keydowns type; a paste, a click
    or a synthetic key types nothing, and the y is armed afresh after the Enter.
  - The deciding values (KEYMASTER `answer`, CARD_CHECK `keymaster`, NET_TAPE `send`) are read
    from what gale-web sends, and anything but the exact safe value takes the stricter question.
  - The guard counts form_submit as traffic unless its ask says why not (`calls.ts`
    `TRAFFIC_UNLESS_SAID`, `notTraffic`), and requires a check on it (review N7).
  - **What the question shows is what form_submit acts on** (review N6; `src/forms.cpp` at
    0fb6c5b): the template's own fields only (810-813); trimmed, in capitals for upper, choice and
    yes/no fields, YES and NO as Y and N, a default for an empty field left out (621-634); the
    first ACTION whose WHEN matches (833-837); the SET values first, winning over a field of the
    same key (843-844); no again= field, no WHEN field and no empty field sent (845-852). The
    question shows a fixed value in place of what was typed in that box, and says which fields go
    unsent. `form_get` does not say which fields are nosend, fill or as= (`src/forms.cpp:337-367`),
    so where a default could be filled in, the question says it is not served.
  - A fingerprint (`check=fingerprint`) is refused before any question when it is empty where
    one is needed, or not four groups of four (review N4), and its box takes no paste or drop
    (review N5), in KEYS as on a form.
  - A secret is never in a question; a block of text or a path in a result shows by its size or
    as "set, not shown".
- **No path in the page** (review B1). SETTINGS shows each source as "set", "not set" or "not
  served by the core", never its path, socket, plan file name or store root. NO DATA says "store
  not mounted" (or "store not writable"), and shows the core's own reason only when it holds no
  `/`. Everywhere else a text the core sends (a reason, an error, a form problem or result, a
  card's source) is shown with each path replaced by "(path not shown)" (`core/paths.ts`
  `hidePaths`): the radio screens (RADIO, CALLS, HEARD, HEALTH, CAPTURES), DETAILS, the start
  screen, FORMS, FORM-EDIT and KEYS. A path the operator typed may stay in a question. The stub's
  "no word log" reason carries a path, as the real core's does, so the tests see it hidden.
- **Keys** (review N3). No two screen keys differ only in case, so Caps Lock never opens the
  wrong screen: DETAILS is `n`, SETTINGS `x`, KEYS `j` (`keys.test.ts`).
- **No pick under a question** (review N12): Compose's template and precedence are locked while a
  question is open.
- **The guide.** FORM-EDIT opens the core's own `FORM-<ID>` page, and KEYS the core's KEYS page.
  MSG-COMPOSE's type page follows the template picked. The core has no page yet for DETAILS,
  SETTINGS, HELP, NO-DATA and FORMS, and its CAPTURES page says playback is not there
  (`guide/CAPTURES.page:16`). Those six pages, and RX-LOG's (v0.2), are in `guide/*.page`, in the core's page format, as
  a core ask: for the core's `guide/` folder, or to put on a box with the guide's `E`
  (`guide_page_put`). The stub serves them; a production build has no stub, so gale-web still
  draws only the core's pages, and on 0fb6c5b `?` on those five screens gives MAIN, found false.
- **Captures playback** (coordinator ruling 2026-11-25, Alex: "Play in the browser";
  `screens/radio/player.ts`). The core serves no recording's sound (`docs/api.md:738`), so the
  player is built against the stub's `capture_audio` (`core.radio.audio`, true by default; false
  is 0fb6c5b). A row the core gives no id is never asked for, and says "not served by this core".
  No capture file name or path is ever in the page, and none is sent: the engine puts the dial in
  the name. An id with anything but letters, digits, - and _, a run of 4 or more digits, or "hz"
  in any case is never used (review N9). The sound goes to the browser's audio output, never to
  the radio.
- **The stub never ships** (review N11): `scripts/check-offline.mjs` fails a build whose dist/
  holds the stub's station constant, "practice tone" or the stub's capture_audio marker.
- **The stub.** `core.forms` (`src/core/stub-forms.ts`) answers the forms, cards and keymaster
  calls with practice forms under the core's ids (CARD_SEND, CARD_CHECK, BOOK, BUNDLE_SEND,
  BACKUP, KEYMASTER, NET_TAPE) and one changed here (WX_NET); `core.forms.ran` lists every
  form_submit that ran. `core.radio.audio` gives captures an id and answers `capture_audio`.

### Core asks (for duet; file:line at 0fb6c5b)

1. **Guide pages** for DETAILS, SETTINGS, HELP, NO-DATA and FORMS, and CAPTURES with playback:
   `apps/gale-web/guide/*.page`. The core's built-in list has none of them (`docs/guide.md:56`),
   and its CAPTURES page says playback is not on the screen yet (`guide/CAPTURES.page:16-17`).
2. **Capture sound.** `captures_list` rows carry an opaque `id`, and `capture_audio {id, from_s,
   max_s}` answers `{ok, id, rate, channels, from_s, seconds, total_s, done, pcm}`: 16-bit
   little-endian PCM in base64, at most `max_s` seconds a reply (a frame holds 1 MiB:
   `docs/api.md:74`). No name, path, WAV header or sidecar crosses, so no dial can. Today
   playback "isn't ruled on and isn't offered" (`docs/api.md:738`), the web port serves only the
   web root (`docs/api.md:56-63`), and the list is the files' names (`src/station_view.cpp:879`).
3. **The resolved request of a form.** A read, for example `form_resolve {form, fields...}` ->
   `{action, request}`, naming the call a form would run for these values and the request the
   core would build, without running it.
   > **Corrected 2026-11-26:** the first text of this ask said `form_get` names no call. It
   > does: `actions`, each `cmd` and its `when` (`src/forms.cpp:796-801`, `docs/api.md:107`).
   > What it does not serve is which fields are nosend, fill or as= (`src/forms.cpp:337-367`),
   > so the request itself can't be shown exactly. The text of this ask is kept below as written.

   `form_get` names no call (`docs/api.md:100-108`); only `form_submit`
   does, after it ran (`src/forms.cpp:876`). With it, gale-web could show what will run and
   gate by it, and the fail-closed rule for changed templates could go.
4. **SETTINGS lines the core does not serve:** the own addresses (`word_feed` gives only
   `own_address_file`, `docs/api.md:699`), the audio device, the send queue folder, the stale
   limits as values (`station_health` gives only `stale` flags, `docs/api.md:715-722`), the scan
   plan's labels file and the captures folder (`docs/api.md:628-631` names them as settings, and
   no call serves them).

## RX LOG and the receivers (station design v0.2, phase 1)

Items 4 and 5 of the station design, gale-web side. None of the calls is in the core yet: they
are asks 18 to 20 on phoenix_nest_mars issue 3, and gale-web is built against the stub
(`src/core/stub-rx.ts`, `src/core/stub-radio.ts`). Every screen takes a missing call ("unknown
cmd"), a missing file (`available: false`) or a missing field and says "not available: <why>".
The call names are in `src/core/api.ts` (`CORE_CALLS`) and both are reads (`calls.ts`
`RX_READS`).

| Screen | Key | Call | Keys on it |
|---|---|---|---|
| Modem receive log (RX LOG) | `y` | `rx_log`, every 2 s, tailed by its cursor | Enter the burst, `s` stream filter, `r` result filter, `c` clear, `g` read again; in a burst `A` play, `S` stop, Esc back |

- **RX LOG** lists every receive stream, both receivers merged, newest first: time (`dd-hhmmZ`,
  UTC), stream, event, waveform and mode (`110A 600L`), quality (`N dB`), result and why. The
  result words are the frozen ones of `docs/rx-events.md`: real, UNVERIFIED, content wrong, no
  decode, not checked. Colours: heard orange, real green, UNVERIFIED amber; failed, content
  wrong, no decode and lost red (`screens/rxlog/rx.ts` `toneOf`). A failed burst is a line
  like any other: it never switches the screen and never opens anything.
- **y is RX LOG's key** (Alex's v0.2 design), though y is also the question's yes. The panel
  takes its own keys while open, and the screen only reads. After a question closes, a screen
  letter on MAIN as the first key taken within 500 ms is swallowed (`keys.ts`
  `QUESTION_SETTLE_MS`), so a double-tapped yes opens nothing. Any key taken ends the settle.
- **The burst** (Enter): `rx_log {ref}`, its lines with the time to the ms and why, the recording
  it came from (start, source, channel; never the file name), and playback through
  `capture_audio` when the core serves it, else "playback is not available yet".
- **MAIN** shows the newest line for each receiver (RSP2, 897) under the signal strip.
- **RADIO** shows a row for the RSP2 and one for the 897 from `receivers_status`: state (net,
  following, parked, scanning), label, why and since.
- **TUNER** `r` names the 897's label from `receivers_status` in place of TUNER_NO_CHANNEL, and
  still recalls nothing: gale-web never holds a channel's value.
- **CAPTURES** has a Source column, `rsp2` or `ft897` (`captures_list`'s `source`), "-" without.
- **No frequency.** Streams and labels are plan labels plus an index. Any value that looks like a
  frequency is drawn as "(not shown: it looked like a frequency)" (`rx.ts` `safeText`).
- **Tests.** `src/screens/rxlog/rxlog.test.tsx`, and `e2e/rxlog.spec.ts` at 1280x720: MAIN's strip
  on both layers, RX LOG with a burst, RADIO's rows and CAPTURES' column all on screen, checked
  as text and layout.

The shapes assumed (check them against the core when it lands):

```
rx_log {since?, limit?, stream?, result?}
  -> {ok, available, lines: [<docs/rx-events.md line>...] newest first, cursor, more}
     since: an earlier reply's cursor; stream: one stream, or rsp2 / ft897 for all of its streams
rx_log {ref}
  -> {ok, ref, lines: [...] oldest first, capture: {id?, name, source, start, seconds, channel} | null, why?}
receivers_status
  -> {ok, receivers: [{receiver: rsp2|ft897, available, state?, label?, why, since?}]}
     (an object keyed by receiver is read too)
captures_list -> each row gains source: rsp2|ft897
missing files -> {ok: true, available: false, why}
```

## Following the core at 4477ef6 (Application layer; stage 3)

> **Supersedes, in part, the RX LOG bullets above that name `rsp2`, `ft897`, "RSP2" and "897".**
> No screen assumes a radio name any more: Gangleri's radios are `ft897d` and `rsp2`, Har's is
> `draws857`, and a name is drawn as the core gives it. Old text kept per the rule against
> deleting superseded text.

The spec is appliance-core `docs/api.md` at 4477ef6. The stub follows it (`src/core/stub*.ts`).

- **CAPTURES.** Rows come from every service's capture folders and each radio's recordings. A row
  has `source` (the radio's name in the controller's table; null when two or more recordings
  folders exist, with the reply's `source_why`), `service` and `stream`. The Source, Service and
  Stream columns draw them as given; the note under the list is `source_why`; `folders[]` is
  listed (kind, service, radio, fallback, there; never a path). `sourceText` takes any name.
- **RX LOG Play.** `capture_audio` decodes FLAC radio recordings. `rx_log {ref}` gives
  `capture.radio`, `burst_start_s` and `burst_end_s`: the burst view names the radio and the place
  of the burst, and A starts at `burst_start_s` (a burst sits hundreds of seconds into an
  hour-long recording), from 0 when no listing places it. The stream filter's steps are the
  stream heads the lines carry, not a list here.
- **HEALTH** draws `radio_table.radios`, one row per controller radio (the RADIO screen's rows,
  `RadioRows`). The old `radio {...}` row is drawn only when the reply has no `radio_table`.
- **SETTINGS** "What this box runs with": Own addresses (`word_feed.own_addresses[]`, also on
  MAIN's Scanning panel), Stale after (`station_health.stale_after`), Send queue folder
  (`station_health.send_queue`) and Scan plan labels (`station_health.scan_plan`). Each says
  "not served by the core" from a core before 4477ef6. The Audio device row is gone: the core
  will not serve it.
- **MAIN's receiver strip** (`screens/main/strip.ts`): one line per radio of `receivers_status`
  `radios[]` (by its name, upper case), then a line for any stream head no radio took. A radio
  takes the head `receivers[]` gives it, else the head that is its name, a prefix of it or
  extends it (`ft897` for `ft897d`). A radio whose rx_log has no stream says "no decoder writes
  receive lines for this receiver", by no name. One whole `rx_log` read (100 lines) per tick,
  and one line's read for a head it did not reach. With no `radios` and no lines: one line.
  Why the scanner's lines are missing on Gangleri: its `ale-engine` unit never set
  `GALE_RX_EVENTS=1` (only `scripts/deploy_engine.sh` did, for munin, which runs no hook);
  `scripts/install_scan_unit.sh` sets it in the engine unit now (`docs/rx-events.md`).
- **`unacked`** (the operator's message went out, no frame ACK came; it stays until requeued):
  OUTBOX shows "No frame ACK (UNACKED)" with its help line (acked reads "Frame ACK received (ACKED)": the frame ACK is Data link, the QSL receipt is Transport and has its own Receipt column and line), the count in its header (No frame ACK N, from `status.unacked_not_receipted`, else `unacked`; Receipted N from `status.receipted`; the strip says the same), and R
  (requeue) takes it, the question saying no frame ACK came; MSG-VIEW gives the state its help; the
  status strip's count, TRAINING's real line and `confirm/controller.ts` know it. The stub's
  `requeue` takes unacked, failed, cancelled and held only; `cancel` also unacked; `noAck(id)`
  turns a sent message unacked; `status.unacked` counts it; COMTRAFSTAT lists WRITTEN and
  UNACKED among the outgoing not yet delivered; COMTRAFICSUM counts unacked as sent and not delivered.
- **Tests.** `rxlog.test.tsx`, `radio.test.tsx`, `parity.test.tsx`, `compose-capture.test.tsx`,
  `msg/unacked.test.tsx`; e2e `rxlog`, `parity`.

## Any radio: the second station (Application layer; stage 3, "Both stations")

> **Supersedes, in part, the RADIO, TUNER, STATION and status-strip text above that names a radio,
> a scanner, a tuner or gale-key as always there.** Old text kept per the rule against deleting
> superseded text.

Nothing above the Data link may care which radio is fitted. The first read-only walk of the second
station (the 857Draws unit: one radio that transmits and receives, keys itself, has no gale-key, no
scanner, no tuner, no WWV and no GPS) found screens built for the first station's radios. Every radio
thing is now drawn from the core: `receivers_status` `radios[]` (the controller's radio table) and
`station_health`'s blocks with their `fitted` and `why`. `src/frame/fit.ts` is the one place that says
what is fitted; the frame reads `receivers_status` and `tuner_status` every 5 s (a core without the call
is asked again every 60 s) beside the scanner, health and services.

- **What "fitted" means.** The core's own `fitted: false` and its `why` win (`station_health`
  `scanner`, `clock`, `clock.wwv`, `clock.gps`; `status.keying`; `tuner_status`). Otherwise: a
  scanner is fitted when `radios[]` has a scanner-driven row (a `driver` that does not transmit),
  and not when it is there and has none; a tuner is fitted when `status.tuner` or `tuner_status.tuner`
  carries a block, and not when `tuner_status` is ok with no block; the station keys through gale-key
  unless the transmit row's `ptt` names another program or `status.keying` says `none`. While the
  core says nothing (an older core, no reply yet) everything is fitted. "Not fitted" is how the
  station is built: it is never red.
- **RX LOG.** The fixed receiver list is gone (`rx.ts`). Streams, heads and the filter come from the
  log's lines; `receiverRows` draws whatever the older `receivers[]` names; `txRadioLabel` finds the
  transmit radio in `radios[]`.
- **RADIO.** One row per `radios[]` entry. The role is the core's word as sent ("transmit",
  "receive", "transmit and receive"), with the row's `ptt` ("keyed by ..."). The scanner part (its
  state, plan, window, hold, and the keys `h H r c T`) is drawn only with a scanner; without one RADIO
  says why and has `g` and Esc. The older `receivers[]` rows are drawn only when `radios[]` is absent.
  The radios table breaks at spaces only (`rxlog.module.css`, `radiosTable`; the Mode column used to take
  the width and State read "PARKE" and "D:").
- **TUNER.** On the rail only with a tuner fitted. Opened without one (`l`), it says "no tuner is
  fitted" with the core's why and has no tuner key. Its recall text names the transmit radio from
  `radios[]`, no radio by name.
- **STATION and SETTINGS.** "What gale-key sees", and SETTINGS' PTT line and "Key by CAT command" rows,
  only where the station keys through gale-key. Otherwise a line says how the radio keys, from the radio
  table's `ptt`.
- **The status strip.** The scanner, clock, GPS, WWV sync and gale-key items, and the scanner log in the
  health item, are left out where the core says they are not fitted.
- **CAPTURES and RX LOG playback.** `capture_audio`'s `from_s` is rounded to milliseconds
  (`player.ts` `roundS`, and `api.ts`): a float sum sent 76.80000000000001 and the core refuses more than
  16 characters.
- **CHANNELS.** A row's key is its name and its service: the core lists a channel held in another
  service once per service (core 40807ee).
- **SETTINGS "Data store".** Shows the core's `why` when the core gives one (`storeRow`).

### Core 23c80d4: radios by name (Application layer; stage 3, "Both stations")

> **Supersedes, in part, the "Any radio" text above where it reads a scanner as "a driver that does
> not transmit", reads `role` as the radio's roles, or keys `receivers[]` by `receiver`.**

The core (phoenix_nest_mars `src/appliance-core/docs/api.md`, 23c80d4) gives each radio its own
facts, and gale-web reads them, never infers them:

- **`radios[]`** carries `roles` (what the radio does, `transmit` then `receive`, with `roles_from`
  and `roles_why` when the roles are the controller's word alone), `receive`, `ptt`, `driver` and
  `scans`. A scanner is `scans: true`, not "a row with a driver that does not transmit": a
  receive-only radio the controller drives by CAT names a driver and does not scan. `role` is kept
  one release and says only whether the radio transmits; it is read only from a core with no
  `roles`. RADIO draws the roles ("transmit and receive", "receive; scans") and the `ptt`
  (`radios.ts`, `fit.ts` `radioFacts`). A core that never says `scans` leaves the scanner fitted.
- **`receivers[]`** is one row per receiving radio, keyed by `radio`, with its `streams`. `receiver`
  is kept one release and gale-web no longer keys on it: RX LOG's stream filter, MAIN's strip and
  RADIO's rows take the radio's name (`rx.ts` `receiverRows`, `strip.ts`).
- **`rx_log`** lines carry `radio` and `radio_stream`: RX LOG shows `radio_stream` (the stream
  headed by the radio's name) and its filter steps are radios, then their streams. MAIN's strip
  gives a radio the lines the core says are its own, and asks the core for one more line, filtered
  by the radio's name, when the whole read did not reach it. A log with no line yet reads
  available with a `why` ("no receive event has been written yet"): RX LOG and MAIN show the why.
- **`captures_list`** rows carry `radio_stream`.
- **`status`** gives `link {fitted, why}` and `clock {fitted, why}`; `keying` gives `fitted`,
  `gale_key_fitted` and `gale_key_why`, and `gale_key` reads `none` where no gale-key is fitted
  while `controller` is the station controller's state. An unfitted part is left out, never red.
  **`station_health`** `clock`, `clock.wwv` and `clock.gps` each carry `fitted`, with a `why` when
  false; `tuner_status` with no tuner carries `fitted: false` and a `why`.
- **SETTINGS "Data store".** With no `store-root` the core serves `store_why` and no `store`
  block; a `store` block always means a store is set. The row reads the `store` block and
  `store_why` from every radio reply it holds (`storeRow`).
- **The stub** (`core/stub-rx.ts`, `stub-radio.ts`, `stub.ts`) serves all of this for both
  profiles. The head profile is Har's: the 857Draws unit's recorder still heads its streams
  `ft897`, so its lines carry `radio: draws857` and `radio_stream: draws857:...` over `stream:
  ft897:...`, and its `receivers[]` row is `{radio: draws857, streams: [ft897], receiver: ft897}`.
- **The stub's second profile.** `?profile=head` (`StubCore.headProfile()`): one radio that transmits
  and receives and keys itself, `receivers_status` with that one row (`ptt` set), `fitted: false` on the
  scanner, clock and tuner, `status.keying` `none`, and the log, captures and folders of that radio.
  `head-profile.test.tsx` runs each screen against both profiles; e2e `s3-any-radio` walks them at 1280 and 1920 px.
- **Tests.** `frame/fit.test.ts`, `screens/head-profile.test.tsx`; e2e `s3-any-radio`.

## Station settings control (the design of 2026-11-26)

> **Superseded in part, 2026-11-26: the calls are now the core's own.** The call shapes, the
> "not in the core yet" lines and the Frequencies bullet below describe the stub of asks 24 to 31.
> gale-web now reads the core at phoenix_nest_mars 18d33ed: see "Settings on the real core"
> below. The rest of this section (rows, gates, floors, each service's calls, addresses, guide pages)
> still holds. Kept as written, per the rule against deleting superseded text.

Alex's rulings of 2026-11-26 (cc-dispatch-work `sandbox/greybeard-ale-settings-control-2026-11-26.md`),
gale-web side. None of the calls is in the core yet: they are asks 24 to 31 on
phoenix_nest_mars issue 3, unanswered when this was built, and gale-web is built against the
stub (`src/core/stub-settings.ts`). As with RX LOG, a missing call ("unknown cmd") is read
again only every 60 s and the screen says "not available: ... (core ask N)", and every core
text goes through `safeText`.

| Screen | Key | Calls | Keys on it |
|---|---|---|---|
| Settings (SETTINGS) | `x` | `settings_list`, `settings_set` | Enter change, `n` SCHEDULE, `c` CHANNELS, `b` BOOK, `g` read again |
| Net schedule (SCHEDULE) | SETTINGS `n`, the rail | `sched_list`, `sched_put`, `sched_remove` | `a` add, Enter edit (prefilled), Del remove, `g` |
| Channels (CHANNELS) | SETTINGS `c`, the rail | `channels_list`, `channel_put`, `channel_remove` | `a` add, Enter edit (prefilled), Del remove, `g` |
| Station book (BOOK) | SETTINGS `b`, the rail | `book_list`, `book_put`, `book_remove`, `settings_set` | `a`, Enter, Del, `t` add heard on/off, `g` |
| This station (STATION) | `i` | `station_card`, `settings_list`, `settings_set`, `services_list`, `identity_set` | Enter change (the call, own addresses), `a` a service's call, `g` |
| Keymasters and cards (KEYS) | `j` | `key_import`, `key_open`, `key_zeroize`, `keys_list`, `cipher_status`, `cipher_install`, `cipher_remove` | `L` load tape, `O` open tape, `Z` zeroize, `I` install cipher, `R` remove cipher, beside a, x, c, g |
| Start (MAIN) | | `services_list`, `identity_set` | while a service is listen only: LISTEN ONLY, and its call box (takes the keys once per load) |

MAIN has no free letter for SCHEDULE, CHANNELS and BOOK, so they open from SETTINGS and the rail.

- **Rows.** SETTINGS is built from `settings_list`'s rows, so a new setting needs a row in the
  core's table and no gale-web release. A class gale-web can't read is "locked"; a gate it can't
  read is "confirm". The word for the class is "locked": PROTECTED keeps its meaning.
- **"Only host plumbing"** (Alex, station design v1.9, 2026-11-26): the operator edits every
  setting, the station call (gate confirm) and the net schedule included. Store paths, ports and
  link plumbing are host files, not rows. "locked" is kept only for a row the core itself refuses:
  shown, never sent, and Enter says why. v1.9's rows: PTT line (RTS or DTR, matching S1001 in
  the SCU-17), CAT PTT (off), engineering readouts (off; another task hides the readouts
  themselves). The services worked are the row `services` (group Services), set on SETTINGS'
  services pick (see Services). The rows `world` and `tx-world` retired: gale-web neither shows
  nor reads either.
- **Own addresses** are a settings row (`own_addresses`, through `settings_set`). The
  alternative is ask 30's own writer, `own_address_set {addresses}`; gale-web would call it
  from the same row if duet prefers it.
- **Each service's own calls** (v1.9; the core's docs/api.md "identity_get, identity_set"): a
  worked service whose table names an identity file and that is `listen_only` in `services_list`
  shows LISTEN ONLY and asks for its call on MAIN at startup and on STATION `a`. It is saved by
  `identity_set {service, addresses}`, the call typed again on the question. The file's
  `own_error` is shown. When the services list can't be read, MAIN says "LISTEN ONLY? status
  unknown", never nothing. The box takes the keys only at startup (the first 20 s of
  a page load), never mid-session. The stub's call is N0CALL, a placeholder; no real call is
  anywhere here.
- **Addresses** (`src/core/addresses.ts`, the core's rules, one module): a station or ALE address
  is 1-16 of A-Z, 0-9 and -; an RI is 3-12 of A-Z, 0-9 and -, with a letter, not starting or ending
  with -. Every place gale-web checks an address uses it: first start, the forms' station fields
  (stub), identity_set and the call prompt, own addresses, the station call, the book, compose's
  To, retransmit's To and DE, and BBS's guard list (address or RI), alias map (RI, members address
  or RI), routes' ALE addresses and ack-to. Tests: `src/core/addresses.test.ts`.
- **Key tape and cipher slot** use the core's own shapes (its docs/api.md "Net keys" and "The
  cipher slot", read at phoenix_nest_mars fb1ec9f, older than the pinned 0fb6c5b: check them
  again). The tape's text is pasted into a box that never shows it, and no question or note
  draws it.
- **Guide pages** for the new screens are `GW-SCHEDULE`, `GW-CHANNELS`, `GW-BOOK` and
  `GW-STATION` (each `SCREENS` its screen), so none can take the id of a page the core builds in.
- **Gates** (`screens/settings/acts.ts`): none, one question; confirm, the value (or the
  designator, LOAD, OPEN, the indicator, INSTALL, REMOVE) typed first; traffic, the traffic gate as
  well. `settings_set` is `TRAFFIC_UNLESS_SAID` and carries a check that reads the row again.
  gale-web holds two floors of its own, whatever the core's table says (`screens/settings/rows.ts`):
  host plumbing (store_root, link, tx_cmd, s5066_*, api_port) is locked and never sent, and
  tx_mode, ptt_line, cat_ptt, station_call, expire_h and parts_hold_h are confirm
  at least. FORMS' built-in CHANNEL, KEY_OPEN, HANDOUT_LOAD and RESTORE take the same typed gate
  (`screens/forms/gates.ts` CONFIRM_ACTIONS), so a form can't get round it.
- **Frequencies.** No screen asks for, shows or sends a channel's frequency or mode, CHANNELS
  included: the core keeps channel labels only (appliance-core 34bf6ef docs/api.md, "Station
  files"), and the station controller's channel table holds them. CHANNELS edits each channel's
  label, use, ports and service (from the services the core lists) by `channel_put {name, label,
  service, use, ant_rx, ant_tx}`, and reads `channels_list`. A new channel or a new transmit
  antenna is typed first; any other change is one y. `src/core/secrets.ts` drops every frequency
  key from every reply. No question, note or error names one. A settings row whose key, label or unit names a
  frequency, or whose value, choices or range looks like one (alone or with its unit), is never
  drawn, and `safeText` (`screens/rxlog/rx.ts`) also takes a bare whole number of Hz and a short
  MHz value.
- **Tests.** `src/screens/settings/settings.test.tsx`: a walk of every screen against a stub that
  leaks made-up frequencies (`core.settings.leak`) into rows, records and refusals, opening every
  SETTINGS editor and question and SCHEDULE's and BOOK's, and finding none off CHANNELS. And
  `e2e/settings.spec.ts` at 1280x720, including KEYS' masked tape box.

The shapes assumed (proposals; **superseded 2026-11-26**: the core's own are in "Settings on the
real core" below):

```
settings_list {group?} -> {ok, rows: [{key, group, label, type: int|choice|bool|text, min?, max?,
  choices?, unit?, class: operator|locked, gate: none|confirm|traffic, guide?, value, why?}], groups: [{id, label}]}
settings_set {key, value} -> {ok, key, value, applied} | {ok: false, error, refused: locked|value|unknown}
sched_list -> {ok, schedules: [{name, days, time, minutes, plan, mode, channel, roster, auto_open}]}
sched_put {name, days, time, minutes, plan, mode, channel, roster?, auto_open?} -> {ok, name, result, rx_file}
sched_remove {name} -> {ok, name, rx_file}
channels_get_full -> {ok, channels: [{name, service, label, frequency_hz, mode, use, source, ant_rx, ant_tx}]}
channel_put {name, frequency?, unit, ant_rx?, ant_tx?} -> {ok, name, result, frequency_changed}
channel_remove {name}; book_list -> {ok, entries: [{name, call, note, source}]}; book_put {name, call, note?}; book_remove {name}
key_import {text} -> {ok, net, tape, added, already, expired}           (the core's own)
key_open {id | text} -> the same, plus from, from_checked                 (the core's own)
key_zeroize {which} -> {ok, zeroized}                                     (the core's own)
cipher_status -> {ok, usable, name, version, builtin, source, why?}       (the core's own)
cipher_install {path} / cipher_remove -> as cipher_status                 (the core's own)
identity_set {addresses: "CALL[,CALL...]" | ""} -> {ok, addresses, listen_only, reload: 'sent' | 'not sent: WHY'}
scanner_status scanner block gains (Tyr): own [..], listen_only, own_error?, channel_services
```

## Services (roadmap #18, stage 2; the core's docs/api.md, "Services")

**Layer: Application** (the operator's screens). The kiosk names no service and holds no
service's rule: every rule it applies is a column of the core's `services_list`
(`src/core/services.ts`), and a third service from that list shows and works with no kiosk
change. `tests/test_no_service_names.py` holds the kiosk's code (its tests aside) at no service
name. The frame reads `services_list` every 5 s (`state.radio.services`); while it can't be read,
every send is refused (fail closed).

- **No forward action; nothing crosses.** Every traffic question names the service of what it
  sends (`ConfirmSpec.service`). A send goes in its own service: there is no station-wide transmit
  service. The Confirmer reads `services_list` in the question's flight and refuses, before the
  question and again after the y, a send whose items are of two services (a crossing), one that
  names no service or one with no table (never read as a default), one of a service that is off
  ("the S service is off on this station (SETTINGS turns it on)"), receive-only (`transmit`
  false), LISTEN ONLY (`listen_only`) or that the core says cannot key (`keys`). A reply carries
  the service of the message it answers, and is drafted only while the station works it. An
  automatic sender (routing ON, a routing run, machine mode ON, auto-QSL) is allowed where a
  worked service's table lists the mode in `automatic_modes`, and its standing line names those
  services. `src/screens/services.test.tsx` has tests for every send path; a source check holds
  every `gate: 'traffic'` ask to name its service.
- **The keyboard y, at the send.** `src/core/api.ts` `sendGate` is the one place: a request that
  sends (`isSend`: TRAFFIC, qsl with send, a real route_rerun, bbs_set turning an automatic sender
  on, form_submit) is refused there, and never reaches the core, unless an act after a keyboard y
  runs (`src/core/yes.ts` `withYes`, opened only by `Confirmer.yes`). `src/core/yes.test.ts`.
- **Another service's private names** (`names_private`): a send in service S is checked against
  the names of every other service whose table sets it: its own calls (`addresses`, or the
  station's own address when its table names no identity file), its book's stations
  (`book_list`), its channels (`channels_list`, scanner `channel_services`) and its nets
  (`sched_list`; a net with no service is checked). A match leads the question
  (`src/confirm/other-names.ts`). The message center's `station` call belongs to no service.
- **Compose takes the service from the address.** COMPOSE reads `book_list` and `services_list`
  (`src/screens/compose/service.ts`). An address the book holds takes its entry's `service`; one
  it does not hold takes the operator's pick from the services worked that may transmit, or the
  only one. Addresses of two services are refused before any question. The form follows it:
  `compose_templates` gives each template its `services`.
- **Dual-use compose**: while the station works more than one service, each other worked
  service's word log (`word_feed {service}`) shows beside COMPOSE, read only, with an `old` mark
  past that service's `reference_old_s` (`src/screens/compose/reference.ts`, `ReferenceLog.tsx`).
- **The 15 s trim**: offered on MAIN and RADIO while `cycle_long` and `trim_available`, for the
  worked services whose table has a `trim` rule; T asks; the question names the services trimmed
  and those left alone, and sends `scanner_trim {on, service}` for each.
- **No plan order.** The scan plan comes from the service tables and the services worked; the
  core refuses `scanner_plan`, and RADIO has no `p`.
- **The status strip and MAIN**: the strip (`st-services`) shows the services worked, LISTEN
  ONLY after one that needs a call and has none; MAIN says "Services: ..." beside the call prompt.
- **Each service's own calls**: STATION has one row per worked service whose table names an
  identity file, LISTEN ONLY while it has none, and its file's `own_error`; `a` (and MAIN's prompt
  at startup) sets one with `identity_set {service, addresses}`, the call typed again.
- **SETTINGS: the services worked.** Every service the core lists, with its state (on, off, not
  worked on this station by its table, receives only, LISTEN ONLY). `s` (or Enter on the core's
  `services` row) opens the pick: Up and Down, Space turns one off or on, Ctrl+Enter asks one
  plain y (the row has no gate; nothing keys), then `settings_set {key: "services", value}`. The
  question checks the list again in its flight. A service whose table is not worked here
  (`can_turn_on` false) is shown and never picked on. The reply says what turned on and off and
  whether the station controller was told.
- **BOOK and CHANNELS**: each entry and channel has its service, picked from the services the core
  lists; a book entry moved between services is typed first. The book CSV has a `service` column.
- **Retired**: the settings rows `world` and `tx-world` (never drawn, whatever a core sends),
  keying's `world`, and scanner status's `world`.
- **The stub follows the core** (`src/core/stub.ts`): its practice tables are data
  (`src/core/stub-services.json`, read by `stub-tables.ts`), so the stub's code names no service
  either. It starts working its first table's service; `?services=a,b` sets the services worked,
  `?listen=1` works every one with no calls. Its refusals are the core's words.
- **Labels everywhere**: MAIN and RADIO draw `channel_labels` (null as `w<window>#<n>`) and
  `hold.record_channel`; `channels_khz` and `record_khz` are never read.
- **Engineering readouts** (RADIO Decoder and Visits, HEALTH's engine counters and decoder-link
  line) show only while the `engineering_readouts` row is on.

- **gale-key's send contract** (appliance-core 270063f, "Keying: the core asks gale-key"): a burst
  send writes first (the core writes on its own tick; gale-web waits for `written`, up to 10 s) (the request as today: the core writes the burst, `written`, and keys nothing;
  no y, `sendGate` lets only writes through inside `withWrite`), then `key_prepare {msg_id}` for
  each message written, its `confirm` summary shown in the one y question: the service, the
  channel the station controller chose (`confirm.channel`, a label, never a frequency) and
  whether a station ID goes out (`confirm.id`), with control and PTT when the core gives them.
  The question has no transmit-world line. The keyboard y sends `key_confirm`, never sooner than
  0.6 s after the prepare, and the controller's reason (`controller`, or `gale_key` for one
  release) is shown when it refuses. When the radio moved since the question the core answers
  `asked: false` with `channel_was`, `channel` and a new dialog (`prepare_id`, `expires_s`,
  `confirm`); nothing was keyed and the old dialog is spent. The kiosk asks the y again by itself,
  as the core's api.md says: a new question in place, saying the radio moved and showing the new
  channel, for the messages not sent. The first y is never carried over: only a new keyboard y
  keys, and No, Esc or a drop cancels the new dialog and leaves the message `written`. It is
  asked only where the first was; when the screen changed meanwhile, or the answer holds no new
  dialog, it is not asked and the message stays `written`. Anything else sends
  `key_cancel`, and the message stays `written`, "Waiting for the key". A mode turned on
  (machine, routing, auto-QSL) uses `standing_prepare {mode, service}` then `key_confirm`. The dialog
  belongs to the one WebSocket (`core/client.ts`, the only socket gale-web opens): a reconnect, or
  the core's "no such y dialog held" or "opened on another connection", closes the question with
  "connection lost, open it again", and nothing is retried. A core without the key calls refuses every burst send, and nothing
  is written (see Deploying). The status line shows gale-key's state
  (`status.keying`); BBS-SETUP and BBS-ROUTES show the standing grants.
- **appliance-core 18d33ed**: the status line shows the open net's channel and sitting end
  (`net_status`); BOOK shows and edits each entry's service, and exports (X) and imports (I) the
  book as CSV with a service column; MSG-VIEW shows a routed message's state, why and ALE address.
  No gale-web path changes the radio's channel (scanner orders move the RSP2 only; nets are not
  opened from gale-web), so nothing calls `tuner_channel`.

## Deploying

**Deploy this gale-web together with, or after, a core that has gale-key's key calls**
(phoenix_nest_mars feat/appliance-core 270063f or later: `key_prepare`, `key_confirm`,
`key_cancel`, `standing_prepare`). Alex, 2026-11-26: "there are no other units deployed and no
older cores". gale-web has no older-core path: against a core without the key calls every burst
send (compose, reply, retransmit, QSL receipt, release, requeue, resend, a form that queues
traffic) and every mode turned on is refused with "this core has no gale-key calls: update the
core", and nothing is written.

## Settings on the real core (phoenix_nest_mars 18d33ed)

gale-web's settings screens read and write the message core's own calls, as
phoenix_nest_mars `feat/appliance-core` at 18d33ed has them (`src/appliance-core/docs/api.md`,
and `src/api_ops.cpp`, `src/ops.cpp`, `src/channels.cpp` where the doc is short). The stub
(`src/core/stub-settings.ts`, `src/core/stub-optable.ts`) answers in the same shapes, and the
core's record rules sit in one module, `src/core/records.ts`, which the screens and the stub both
use. The core checks again, and its word stands.

| Screen | Calls (18d33ed) |
|---|---|
| SETTINGS, STATION | `settings_list {group?, all?}`, `settings_set {key, value, confirm?}`, `settings_reset {key}`, `keying_settings`, `identity_get`, `identity_set {addresses}` |
| SCHEDULE | `sched_list`, `sched_put`, `sched_remove {name}` |
| CHANNELS | `channels_list`, `channel_put`, `channel_remove {name}` |
| BOOK | `book_list`, `book_put`, `book_remove {name}` |
| KEYS | `key_import`, `key_open`, `key_zeroize`, `keys_list`, `cipher_status`, `cipher_install`, `cipher_remove` |

```
sched_list -> {ok, schedules: [{name, days, time, minutes, roster[], exercise, ncs, note,
  auto_open, channel, state: upcoming|due|open|none, start?, end?, net?}]}
sched_put {name, days, time, minutes?, roster?, exercise?, ncs?, note?, auto_open?, channel?}
  -> {ok, schedules: [the saved one]}
channels_list -> {ok, channels: [{name, mode, use, source, ant_rx, ant_tx}]}      never a frequency
channel_put {name, frequency, unit?, mode?, use?, ant_rx?, ant_tx?}
  -> {ok, name, result: added|replaced|same, frequency_changed, mode, use, ant_rx, ant_tx}
book_list -> {ok, entries: [{name, kind, call, ri, ale, members[], note, source, service, world}]}
book_put {name, kind?, call?, ri?, ale?, members?, note?, service} -> {ok}
sched_remove, channel_remove, book_remove {name} -> {ok}
keys_list -> {ok, keys: [{indicator, net, tape, from, until, state, check, cipher, usable}]}
cipher_status -> {ok, usable, name, version, builtin, output, key_bytes, source, set_hash, why?}
```

What changed from the stub of asks 24 to 31:

- **SCHEDULE.** A schedule is name, days, start (HHMM UTC), minutes (5 to 1440, default 60),
  channel, net control, roster, exercise, note and "opens by itself". Days take DAILY, WEEKDAYS,
  WEEKENDS or MON to SUN, with 1 to 5 or L in front for a week of the month (1SAT, LSUN). The
  channel is a designator from the plan, never a frequency, and a note that looks like one is
  refused before the question. There is no plan, mode or channel index. The Now column shows the
  sitting: upcoming, due (started and not opened) or open. The core writes no gale-rx schedule
  file (ask 28 is not in it), so no screen, help line or guide page claims one.
- **CHANNELS.** `channels_get_full` does not exist. `channels_list` gives each channel by its
  designator, with mode, use, source and the tuner antenna ports, and never a frequency.
  `channel_put` takes the channel's `service` (a service with a table; the core needs it) and no
  label, needs the frequency on every save, and never says it back. So CHANNELS lists no frequency, and a change
  to a channel means typing its frequency again. Every save is gate confirm: the designator typed,
  then y. The typed frequency stays in its box while the question is open, and goes when the
  panel closes. The question, the line after it and every error name the designator only. The
  line after says whether the frequency changed (the core's `frequency_changed`, a yes or no).
- **BOOK.** An entry is a station (call, defaulting to its name, 2 to 12 of A-Z, 0-9 and -; RI;
  ALE address) or a collective (members), with a note of at most 80 characters that may not look
  like a frequency, and its service, picked from the services the core lists: a message to the
  station goes in that service, and one of another service is refused as a crossing (the core's
  `docs/api.md`, "Services"); the question says so for the entry's own service. Moving an entry
  between services is typed first (its name). An entry whose service gale-web can't read needs a
  pick before it is saved. The add-heard row (ask 30) is not in the
  core's settings table: BOOK says so, and `t` sends nothing.
- **No record class.** The core puts no class on schedules, channels, the book, the key tape or
  the cipher slot (ask 26 is not in it): no record call is refused as locked.
- **No frequency in any reply.** `src/core/secrets.ts` lets no frequency through for any call;
  the one-call allowance (`FREQ_CALL`) is gone. `frequency_changed` passes only as true or false.
- **`link-gate` and `link-wait`** are the core's Traffic rows (class operator). gale-web's host
  plumbing rule took every `link-` key; these two are no longer caught by it.
- **Key tape and cipher slot** are unchanged from 6397d05 to 18d33ed. `keys_list` gains `from`,
  `until`, `check` and `cipher` in the stub, and the four key calls say `training: true` in
  training.
- **Outgoing state `written`** (18d33ed, the greybeard modem): a burst written to the outbox that
  gale-key has not keyed yet. OUTBOX shows it as "Written, not keyed yet (WRITTEN)".

The floors are unchanged: host plumbing locked and never sent, the least gates (tx-mode,
ptt-line, cat-ptt, station, expire-h, parts-hold-h confirm at least), no
frequency off CHANNELS (and now none on its list either), and every core text through the
hardened `safeText` with the joined-text checks.

Tests: `src/screens/settings/settings.test.tsx` (the record calls' shapes and refusals, each
screen, and the walk of every screen, CHANNELS included, against a stub that leaks made-up
frequencies), `src/core/stub.test.ts`, `src/core/calls.guard.test.ts`, `src/core/secrets.test.ts`,
`src/core/addresses.test.ts`, and `e2e/settings.spec.ts` at 1280x720.

## Against the real core

The W1 screens were run against appliance-core 76390b1 (phoenix_nest_mars feat/appliance-core),
built from its sources on munin in a scratch build dir under `$CLAUDE_JOB_DIR/tmp`. The core ran
as a `--loopback-pair AAM491,AAM492` with no `--link` setting, with `--api-port 4110
--web-port 4101 --web-root <this app>/dist --loopback-bps 0`. The pair is two stations wired back
to back in one process, so nothing reaches a radio. Then:

```
npm run build
GALE_API=4110 GALE_PEER_API=4111 npm run test:real   # playwright.real.config.ts, e2e-real/
```

The suite now runs against appliance-core 0fb6c5b (80f5721 plus the `expect_store` fix,
phoenix_nest_mars#3), in pair and fresh modes. `e2e-real/w3-bbs.spec.ts` checks that a BBS-SETUP
save goes out carrying `expect_store` and is made, and that a `bbs_set` stamped for the other
store is refused and changes nothing.

The parity screens (`e2e-real/parity.spec.ts`) ran against 0fb6c5b on a fresh pair, with the
rest of the suite: the state word and the start screen with no scanner (Idle and why), HELP,
DETAILS and SETTINGS reading only, the core's own forms with CARD_SEND to the peer after a y on
the loopback route (`form_submit` carrying `expect_store`), the peer's card checked by its real
fingerprint and a wrong one accepting no keymaster, the core's templates in Compose's picker, and
CAPTURES saying playback is not served while sending no `capture_audio`. The run showed one fault,
now fixed: the start screen is shown before the socket opens, so its first reads failed as not
sent; MAIN, DETAILS and SETTINGS read again when the link comes up.

The radio side and the rest of the suite were run against appliance-core 80f5721 the same way.
The core was built and run on a DigitalOcean on-demand host (code only, nice 19, idle I/O). Its
loopback ports were tunnelled over SSH to the same ports on munin, where Playwright ran.
`e2e-real/radio.spec.ts` uses a pair with an empty `--gale-dir` and no `--link-socket`. RADIO
says NO SCANNER. The core refuses H and r in its own words, and both go out carrying
`expect_store`. c and p are refused before any question. The core refuses a change for the other
store. CALLS, HEARD, HEALTH and CAPTURES only read, each with its core guide page. r opens
MSG-COMPOSE from `reply_draft`. To an SSH tunnel the core's replies come back a little later,
which showed two test races, both now waited out: BBS-ROUTES clicked a row the screen had not yet
re-read, and TRAINING pressed Ctrl+Enter before `compose_form` answered.

For first start, run `GALE_REAL_MODE=fresh npm run test:real` against a core started with no
call: `--tx-mode 600S --tx-cmd <stand-in named gale-tx> --captures <dir> --db-dir <empty dir>
--api-port 4110 --web-port 4101 --web-root <this app>/dist`. The stand-in is a script that
exits 0 and writes no audio, so its route reads "via gale-tx" and nothing is keyed. In setup
mode the real core answers `setup_status`, `status` (`setup_needed`), `setup_station` and the
SETUP form, and refuses everything else ("this box has no station call yet"). After setup,
`setup_status` answers "unknown cmd". In fresh mode the loopback-pair spec skips, and the other
way round.

The app must be loaded from the core's own port 4101, because the built app's CSP and client
name `ws://127.0.0.1:4101` and the core refuses a WebSocket from any other origin.

What the real core does:
- **rid** comes back exactly as sent: a number as a number, a string as a string. A frame
  without rid gets a reply without rid, and so does a frame that is not a flat object. The
  client sends numbers, and `ridOf` takes either.
- **Origin.** The `/ws` upgrade is refused (403) unless the Origin is `http://127.0.0.1:<port>`
  or `http://localhost:<port>`, so the Vite servers (5173, 4173) cannot reach it. A request with
  no Origin is let through. A Host other than `127.0.0.1` or `localhost` on the port gets 403
  for files too.
  > **Superseded 2026-11-26 for 80f5721:** the sentence "A request with no Origin is let through"
  > describes 76390b1. In 80f5721 a request with no Origin counts as a local program, not a page.
  > The core takes it only from a loopback peer on the box itself and refuses it with 403 from
  > anywhere else (appliance-core 80f5721 `docs/api.md:78-80`). A browser always sends Origin, so
  > gale-web is unaffected. The text above is kept as it was written.
- **Static files.** MIME types are right for html, js, css, woff2 and txt. The core sends
  `X-Content-Type-Options: nosniff` and, on files, `Cache-Control: no-cache`. It sends no CSP
  header, so the CSP meta in `index.html` is the policy, and the real-core test checks that it
  holds. `/` serves `index.html`. Hidden names (`.env`), `..` and directories get 404.
- Every value reaches the core's handler as a string, so booleans may be sent as booleans.

Where the stub differed and now matches:
- `list` rows carry no subject and no text, and processed or discarded messages are hidden
  unless `include_processed`. `mine` and `hide_delivered` filter. `limit`, `after_id`, `more` and
  `last_id` page. `limit` must be 1 to 1000, and an `after_id` the core does not hold is refused
  ("after_id: no message with that id"), so a list reads again at most 1000 rows.
- A received DTG is the heading's `DDDHHMM`, for example `3290411`. A message's text has `\r\r\n`
  line ends and trailing blank lines, and the screens undo both.
- `get` returns `inbox[0]` (the row), `events`, `props` (with `props_note`), `decoded`,
  `decoded_note` and `corrected_text`. An unknown id is "no message with that id".
- `mark` answers `{id, state: "PROC"}` and refuses an unknown state. `qsl` without `send` only
  marks it. `retransmit` without `confirm` Y is refused, and with it the core names its one
  pinned route itself, so gale-web sends no `route`. `hold`, `release`, `cancel` and `requeue`
  answer `{id, state}`, and an id that is not ours is "no message ID of ours".
- `compose_form GENADMIN_SIMPLE` has `prec`, `routing`, `originator`, `from`, `to`, `info`,
  `channel`, `to_station`, `wrap`, `exer`, `msgid_from`, `subj` and `remarks`. It has no
  `class` or `dtg` field, because the core stamps both. W0's stub had invented `to_station`,
  `subject` and `text`, which the real core would not have sent. `compose_send` with errors
  answers `ok: false` with the issues.
- The gale-tx route reads `greybeard-ale 110a <mode> via <tx program>` (lower-case `a`).

W2 against the same core (`e2e-real/w2.spec.ts`, one run of the whole `npm run test:real` on a
fresh pair):
- Search, Activity and Reports use the peer's real traffic. The core's own filter line, its
  expression errors, the IN/OUT, APP and EVENTS tails, the station log, COMTRAFSTAT and the
  COMTRAFICSUM draft are all checked. The outbox count is unchanged after the draft opens.
- **RESENDS rows are the real core's.** The spec gives the two stations each other's cards
  (`station_card`, `card_import text=`). AAM491 sends AAM492 a practice tape's parts, by name:
  ordinary messages carrying `PART n OF m PNA TAPE TAG` ... `END PART n OF m`. AAM492 then asks for
  parts again with signed `PNA PARTS REQUEST TAPE TAG` / `MISSING n` / `END REQUEST` messages.
- On those rows, `s`, `A` and `d` each run after a keyboard y. Under EMCON a send now is refused
  before any question. At the net slot the core answers "no net is scheduled".
- The real hourly cap is checked too. A request for one more part than the hour has room for makes
  `A` say how many go now and how many wait (HELD-CAP). The result names when room opens.
- The RESENDS walk needs 3 sends of room in the hour and skips with a plain reason without it. The
  cap walk runs whatever the room.
- Each run drops the open requests an earlier run left.

Where the stub differed and now matches (W2): the COMTRAFICSUM `draft.text` is the report without
its heading line, which is the draft's subject. Every line of `text` and of each page ends with a
newline.

Two W0 frame faults showed up only against the real core, and both are fixed in `App.tsx`:
- The socket can open before App subscribes to the link, which left the screen on "core:
  connecting". App now reads the link state again when it subscribes.
- App copied its deduplicated action state into the action ref on every render. That could put
  a screen's stale closures back, so a key acted on a list as it was before its rows arrived.

W3 against the same core, built from 76390b1 in a new scratch dir (a fresh loopback pair, no
link setting; `e2e-real/w3-bbs.spec.ts`, `e2e-real/w3-tuner.spec.ts`):
- BBS-SETUP: the changed fields alone are saved; machine mode ON (protected, on the pair's
  loopback route) and OFF again; the real purge dry run.
- BBS-GUARD: add, the alias map, and the refused `-CM` call.
- BBS-ROUTES: rules added, edited and removed; moved at once and back with `u`; routing ON
  (protected) and OFF (at once); the re-run on a real held message.

Each change is checked on the line API. `bbs_set` takes `Y`/`N`, and a bad value is refused
whole in the core's words. Rule ids come back as numbers. 76390b1 answers `tuner_status` with
"unknown cmd" and its status has no `tuner`, so TUNER says "tuner not available from this core".

W4 against the same core, built from 76390b1 in a new scratch dir (a fresh loopback pair, no link
setting; `e2e-real/w4.spec.ts`). The core and the tests ran under munin's CPU cap (systemd-run
`CPUQuota=200%`, nice 19, ionice idle).
- **Guide.** Each page drawn is exactly the core's `lines` for the screen id, and so are the type
  page on Compose, the walkthrough's START page and a form page from the contents. The contents
  list every page the core does. MSG-INBOX was edited from the Station layer after a y
  (`origin` "edited here") and put back after a y ("built in").
- **Training on the practice store.**
  - Entered after a y: the in box lists the practice station's rows.
  - A send is refused before any question. The practice outbox and the station's own queue are
    unchanged.
  - A BBS-SETUP save lands in the practice store and says so. The station's own `purge_days` is
    unchanged after training goes off.
  - The practice was started over after a y, training was left after a y, and the in box is the
    station's own again.
  - Purge's dry run runs on the practice store.
- **One connection while training is toggled.** The core 76390b1 segfaults when training is
  toggled while a second connection makes requests (`api_server.cpp:2608-2612`).
  - With a page open, a walk turns training on or off only on the page's own connection: through
    the app, or through `e2e-real/core.ts` `sameConnection`, which routes the page's WebSocket and
    puts the request on it as another client's would.
  - Otherwise it toggles with no page open.
- **The W4 re-check's DIRECT probe as a test.** BBS-ROUTES `-` in training, after another client
  turned training off: either the screen showed afresh with nothing selected, or the key's store
  check refused. Neither store's rules moved. The flip here lands before the key. A flip timed
  into the milliseconds between the check and the change can still move the other store's rule:
  that is the core's gap, above.
- **B1, the W4 review's probe as a test.** BBS-SETUP was saved in training, training was turned off
  on the line API while the question stood open, then y, four times. Each time either the
  question closed or the y was refused naming the practice store. Neither store's `purge_days`
  changed. Before the fix the y saved into the station's own store. As with the keys, a flip timed
  between the check and the act is the core's gap.
- **Shapes, as the real core returns them:**
  - `guide_help` gives `{ok, found, asked, training, page{id, title, kind, help, screens, keys[{key,
    what}], text, example, see, origin, source?, lines}, type?}`. A screen with no page gets
    found false with MAIN's page.
  - `guide_start` gives `{ok, training, done, of: 7, steps[{n, id, title, form, screen, how,
    done}], next, next_title, next_screen, page}`.
  - `guide_list` gives `{ok, training, pages[{id, title, kind, origin, screens}]}`.
  - `guide_page_get` gives `{ok, id, origin ("built in" | "edited here"), text}`, and refuses
    FORM- and TYPE- ids.
  - `guide_page_put` gives `{ok, id, result ("added" | "replaced" | "same")}`.
  - `guide_page_reset` gives `{ok, id, reset}`.
  - `training` and `training_status` give `{ok, on, since, samples, practice_station: "TRAIN-NCS",
    real{received, queued, unacked, emcon}}`, with no `training` flag. `on` other than Y or N is
    refused ("on is Y or N").
  - `training {reload: Y}` with training off turns it on.
  - Guide replies carry `training` both ways. In training their `lines` start with the core's
    TRAINING line.
- **In setup mode** the core answers `guide_help`, `guide_start` and `guide_list` from the
  built-in pages, with the walkthrough at SETUP. It refuses `guide_page_put` ("pages can't be
  changed here") and `training`.

