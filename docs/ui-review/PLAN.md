# MARSCOMAP operator interface: implementation plan

> For the session that carries this out: work task by task. Each task names its files, its steps, the command
> that proves it and its commit. Read `docs/ui-review/SUMMARY.md` first. Entry numbers below (E1 to E23) are its
> ranked entries.

**Goal.** Let operators other than the author use the interface. Fix what can be fixed in words first. Then put
every layout change through mockups and an alpha-tester round before it is built. Keep the current layout,
unchanged, as a profile the operator can select.

**Architecture.** One copy of every screen. ROADMAP §4.1 rule 2 holds Alex's ruling of 2026-11-30, "do not
maintain more then one copy of the screens" (`ROADMAP.md:353-356`, `:2137-2138`). So a profile is data, not a
second screen: key tables, labels, rail visibility and panel order, read by the same components. Each profile's
data is one screen style sheet (Phase 0). The UI shows only what the core backs, and copies no core logic. The
audits and the task walk become checks on every UI change.

**Order.** Phase 0 lands the style sheet with today's text unchanged. Phase 1's wording then goes into the `new`
profile's sheet, and `classic` keeps today's words, except corrections of fact, which go into both sheets. The
choices the review left open are made in "Choices made", below Phase 8.

**Tech.** gale-web (React, TypeScript, Vite, Vitest, Playwright) in `apps/gale-web`; the audit scripts in
`tools/ui_audit/` (Python, run with `-I`); the tier runner `tools/agent_walk.py`.

**What this plan is.** A proposal. It records no rule as Alex's unless he said it, and each ruling it relies on
is cited. ROADMAP.md is not edited by this plan (§8).

**Standing limits for every task.**
- Nothing in this plan keys a transmitter or touches a station.
- Do not add the engineering kiosk's controls to an operator screen. Alex, 2026-12-04, ruled that the
  onboarding and characterization tools are a separate engineering kiosk.
- Do not propose a control the core cannot back. Answer and Decline stay "not available": the core has no
  command for them.
- A term, field or behaviour a standard fixes is not changed. Help the operator around it with a definition or a
  guide line.
- Before a task removes or hides anything, it states what that thing is there for.
- Where a public source supports a point, cite it first (ACP 121, 126, 127, 131; AM 6 Net Plan, 4 Jan 2021). Cite FOUO
  documents by locator only: title, annex, section and page. Put no FOUO text, frequencies or call signs in any file.
- Scratch goes under the worktree's `.t/` or under `local/`. Never use `/tmp`. For the browser, set `TMPDIR` and
  `PLAYWRIGHT_BROWSERS_PATH` under the worktree.

**The check every task ends with** (until Phase 2 puts these into T0):

```
for s in vocab keymap naming simplecase editable; do python3 -I tools/ui_audit/$s.py; done
for s in vocab keymap naming simplecase editable; do python3 -I tools/ui_audit/$s.py --check || echo "$s STALE"; done
python3 -I -m unittest discover -s tests -p 'test_ui_*.py'
python3 -I -m unittest discover -s tools/ui_audit -p 'test_simplecase.py'
cd apps/gale-web && npx tsc -b && npx vitest run && npm run test:e2e -- e2e/walk.spec.ts
```

Expected: every `--check` exits 0, the tests pass, and the walk writes `walk-tasks.{classic,new}.{md,json}`, one record per profile. Read the diff of
the regenerated findings files. It should show the finding the task fixed going away, and nothing new.

Stage by explicit path. Never `git add -A`.

---

## Phase 0: the screen style sheet

Why: Alex, 2026-12-05, in the block "Beside the stages: the operator screens review" (`ROADMAP.md`). He expects the
screens to be changed many times. He pointed to the Qt style sheet that MSC's author uses to set them up, and asked
that a tag on each input and output keep the text the operator sees apart from what the system and the test agents
read. He also said to look at MSC's style for inspiration without copying it, because best practice still rules.

**How the walk finds an element, today and with tags.** Today the walk (`e2e/walk.spec.ts`, `e2e/task-walk.ts`)
finds an element by its `data-testid` and then checks the words in it, for example
`toContainText('Queued AAM491-17 to AAM492')` (`walk.spec.ts:72`), so a change of wording fails the walk even when
the screen works. With tags, the walk checks which style-sheet entry an output shows and the values in that entry's
slots, never the words, so a wording change breaks no test.

### The design

Each line is an engineering choice, made by the coordinator, with its reason.

1. **One sheet per profile.** `apps/gale-web/sheets/classic.json` and `apps/gale-web/sheets/new.json`. Each sheet
   has five sections, all keyed by stable tags:
   - `look`: each theme's colours and font (the values `src/theme.css` holds now);
   - `text`: every string the operator sees;
   - `keys`: each key table's key, label and help, by table and action;
   - `layout`: the rail per screen (on or off), rail order and panel order;
   - `formats`: value formats by kind, such as DTG and last heard.

   *Reason:* one file holds a whole profile, as one `.qss` holds a whole look for MSC.
2. **Format: canonical JSON.** Keys are sorted, with one entry per line, a two-space indent, UTF-8 and no
   comments. T0 fails a sheet that is not in this form. *Reason:* the browser, Node and Python all read JSON
   without an added parser. TOML or YAML would need a parser in the app bundle and in the audits. A canonical file
   gives one diff line per changed string. The cost is that a sheet holds no comments, so the tag names and the
   guide carry the meaning.
3. **Where the sheets live and load.** Vite imports both sheets at build time, so they are part of the bundle
   that the core serves from `/opt/gale/web`. Nothing is fetched at run time, and nothing comes from the internet.
   The offline check (`scripts/check-offline.test.mjs`) keeps covering the bundle. *Reason:* a sheet inside the
   bundle cannot fail to load on a station. The deploy manifest already hashes the bundle (`ROADMAP.md` §4.1 rule
   3), while a sheet edited on the box would be a changed running file, which preflight refuses.
4. **Every input and output carries a tag.** The tag is its `data-testid`. Existing ids keep their names, because
   the walk and the round trip use them. New ids follow the existing kebab-case form (`activity-pane`,
   `bbs-row-*`).
   - An output that shows sheet text also carries `data-text-id`, which names the entry it shows.
   - Text the core sends is drawn as the core sends it and marked `data-text-id="core"`. It is never in a sheet.
   - An element's own label is the sheet entry under its tag. Any other string it shows (help, a note, a
     question) is the entry `<tag>.<what>`.
   - A value goes into a string through a named slot, `{name}`.

   *Reason:* one name per element serves the screen, the tests and the agents. A separate text id lets a test
   check which message is shown without reading its words.
5. **The operator text comes only from the sheet.** Components call `t(tag, slots)` from a new
   `src/sheet.ts`. No operator string stays as a literal in a component. *Reason:* the text then has one home,
   and the T0 check in point 7 can prove it.
6. **Selecting a profile.** The core settings row `screen-profile` selects it (Task 4.1).
   - Until that row exists, the box shows the default, `new` (see "Choices made").
   - On the stub only (`?stub=1`), `&profile=classic` or `&profile=new` sets the profile, so the walk can run both
     profiles before the core row exists. Outside the stub the parameter does nothing.
   - If the row names an unknown profile, the box shows the default, and HEALTH says so.

   *Reason:* the UI draws no control that the core cannot back (Standing limits), and the walk needs both
   profiles.
7. **The checks.** Extend `scripts/gen-testids.mjs` rather than build a second generator. T0 already runs its
   `check` mode (`tools/agent_walk.py:1228`). It fails when:
   - a tag the code draws has no entry in a sheet (a missing tag);
   - a sheet entry is drawn by no code (an unused tag);
   - an operator-visible string literal in a component does not come from the sheet (a string not in the sheet).
     This means JSX text, and the `label`, `help`, `title`, `placeholder` and `aria-label` props;
   - the two sheets differ in their tag set, or in the slots of one text;
   - two keys collide on one screen in one profile;
   - a look's text and background colours fall below WCAG 2.2 AA contrast (4.5:1);
   - a sheet is not in canonical form.

   `testid.gen.ts` also records each tag's kind (input or output) and the `file:line` that draws it.
8. **The five audits read the sheet instead of scraping JSX.**
   - `vocab.py` and `naming.py` read the `text` section by tag.
   - `keymap.py` and `simplecase.py` read `keys` and `layout`.
   - `editable.py` reads each tag's kind from `testid.gen.ts`, and still reads `readOnly` and `disabled` from the
     source, because a sheet holds no behaviour.
   - Each audit runs once per profile and names the profile in its output. Each finding's `file:line` comes from
     `testid.gen.ts`.

   This removes the string scraping and the line drift that `naming.json` shows (Task 1.18).
9. **Agents address the screen by tag.** This covers the walk, the round trip, the audits, and any agentic
   operator, debug or test agent. They find an element by `data-testid`, check what it shows by `data-text-id`,
   and read values from slots and from the core's API, never from the visible words. *Reason:* a wording change
   then breaks no test, which is what Alex asked the tags to make possible.
10. **One copy of the screens holds.** Profiles are data (`ROADMAP.md:353-356`). One component tree reads the
    sheet, and no screen is copied. Where a layout cannot be data, the one component branches on the profile
    (Task 4.2).

### What we took from MSC's style sheet, and where best practice departs

Read for inspiration only, with no code or text copied: MSC's `Communications Processor-TCP-DMT/default.qss`,
`globals.h:270-271`, `dialogsettings.cpp` and `QSSEditor/mainwindow.h` (saga `~/MARS_SOURCE_CODE_LIBRARY`), and
Message Machine's ini, `[%General]`, lines 32-33 (munin `~/claude/messagemachine.ini`).

- **Taken: a named sheet, selected in settings.** MSC lists the `.qss` files in its QStyleSheets folder in a combo
  box (`dialogsettings.cpp:1259-1284`), and Message Machine names its sheet in `styleSheetFilename`. Here the core
  row `screen-profile` names the sheet. *Reason:* the operator picks the look by name, and the choice is stored
  with the station's settings.
- **Taken: a built-in default.** MSC falls back to its built-in `:/default.qss` (`loadDefaultStyleSheet`). Here an
  unknown profile shows the default. *Reason:* a station always draws a working screen.
- **Taken: elements styled by name.** MSC styles named widgets (`QLabel#labelClassification`). Here the tag plays
  that part. *Reason:* one stable name per element.
- **Departs: the sheet holds the words, keys and layout as well as the look.** MSC's sheet holds the look only,
  and its words are in its forms. *Reason:* Alex asked that the operator's text be kept apart from what agents
  read. That needs the text to be data, keyed by tag.
- **Departs: the look is CSS custom properties, not a selector style sheet.** The rules stay in `theme.css` and
  the frame's CSS modules, and a sheet sets only values. *Reason:* a value cannot hide an element or break a
  layout, and T0 can check every value for contrast. An arbitrary style sheet cannot be checked that way.
- **Departs: no look editing on the box, and no editor.** MSC shipped a style-sheet editor with a colour picker
  (`QSSEditor`). Here a sheet is edited in the repo, reviewed as a diff, and shipped through the deploy. *Reason:*
  preflight refuses a changed running file (`ROADMAP.md` §4.1 rule 3). An editor is not planned.
- **Departs: a broken sheet fails the build, not the screen.** MSC quietly turns its style sheet off when the file
  is missing (`dialogsettings.cpp:1082-1087`). Here T0 fails on any missing tag or entry. *Reason:* a broken sheet
  never reaches a station.
- **Departs: contrast and focus are checked, not judged by eye.** Every look must meet WCAG 2.2 AA contrast and
  show a visible focus. *Reason:* the predecessor's sheet name, "Black Orange Contrast Text", shows the same aim,
  and a check holds it on every change.
- **Not used:** phoenix_nest_mars `src/cp/default.qss` is the Qt CP's own sheet (a dark theme). It styles no
  gale-web screen.

### Task 0.1: a tag on every input and output

Files: `apps/gale-web/scripts/gen-testids.mjs`, `src/testid.gen.ts`, `src/testid.test.ts`, and the components
under `src/` that draw an input or an output without a `data-testid`.

1. `gen-testids.mjs` records each tag's kind (input or output) and the `file:line` that draws it.
2. Add `data-testid` to every input and output that has none. Do not rename an existing id.
3. Proof: `node scripts/gen-testids.mjs check`, `npx tsc -b`, `npx vitest run`, and the walk. Then
   `git diff --exit-code docs/ui-review/walk-tasks.classic.md docs/ui-review/walk-tasks.classic.json` must exit 0.
4. Commit: "UI Phase 0: a tag on every input and output".

### Task 0.2: the sheets, holding today's text

Files: new `apps/gale-web/sheets/classic.json`, `sheets/new.json` and `src/sheet.ts`; the components; the key
tables (`screens/msg/keys.ts` and the other `*_KEYS` tables); `screens.ts`; `frame/parts.tsx`; `src/theme.css`;
`core/stub.ts` (the stub's `profile` parameter).

1. Move every operator string, key table, rail and panel order, format and theme value into `classic.json`, keyed
   by tag. Components read them through `t()` and the sheet's other sections.
2. `new.json` starts byte-identical to `classic.json`.
3. Before the change, take a Vitest render of every screen's text on the stub. After the change, the render for
   each profile must be equal to it.
4. Proof: the check above, with `npm run test:e2e` green unchanged. The walk record must be unchanged on both
   profiles (`git diff --exit-code` as in Task 0.1). T1's round trip must give the same summary.
5. Commit: "UI Phase 0: the screen style sheets, classic and new, with today's text".

### Task 0.3: the sheet checks in T0

Files: `scripts/gen-testids.mjs`, `src/testid.test.ts`.

1. Add the seven checks of design point 7 to `check` mode.
2. Tests: one fault per check (a missing tag, an unused tag, a literal string, a slot mismatch, a key collision,
   a low-contrast pair, a non-canonical sheet), each expected to fail.
3. Proof: `node scripts/gen-testids.mjs check` exits 0, and `python3 tools/agent_walk.py t0` exits 0.
4. Commit.

### Task 0.4: the walk and the tests address the screen by tag

Files: `e2e/walk.spec.ts`, `e2e/task-walk.ts`, and the other `e2e/*.spec.ts` that match operator words.

1. Replace each `toContainText`/`getByText` of operator words with a check of `data-text-id` and of the slot
   values. Core text is checked against the core's reply, not the screen.
2. The round trip (`e2e-roundtrip`) belongs to the walk coordinator (`ROADMAP.md` §4.1 rule 1). Ask it for the
   same change. Do not make it by hand.
3. Proof: the walk and `npm run test:e2e` are green on both profiles, and the walk record is unchanged.
4. Commit.

### Task 0.5: the audits read the sheet

Files: `tools/ui_audit/vocab.py`, `naming.py`, `keymap.py`, `simplecase.py`, `editable.py`, their tests.

1. Read the sheet as design point 8 says, once per profile.
2. Proof: the five `--check` commands exit 0 after a regeneration. The regenerated findings name the same
   findings as before. Only their sources move, from JSX scraping to the sheet and `testid.gen.ts`.
3. Commit.

---

## Phase 1: wording, naming and value formats

These tasks change no layout. They correct stale text, apply standard spellings and remove internal names, and
none of that is layout.

With Phase 0 landed:
- Each text change is an edit to `apps/gale-web/sheets/new.json`, at the tag drawn at the `file:line` the task
  lists.
- `classic.json` keeps today's layout, keys and wording, because `classic` is today's screens unchanged.
- A correction of fact goes into both sheets. These are the tasks and steps marked **both profiles**: text that
  states something false about what the station does (Tasks 1.1, 1.5 and 1.16). A false statement keeps nothing
  that `classic` is for. This is the coordinator's choice ("Choices made").
- Task 1.14 step 2, the Practice traffic rename, also goes into both sheets. It is Alex's ruling on what the mode
  is called (Decision 1), not a layout preference ("Choices made").
- A value format (Tasks 1.6, 1.12) is added to the formatter and named in the new sheet's `formats`.
- A change to code that is not operator text is made as listed: an audit script, the walk's notes, or CSS.
- The proof runs on both profiles. Classic's walk record stays unchanged. New's record changes as the task says.
- Where the drafts gave two texts for one site or left a choice, the text is the one in "Choices made".

Each task ships on its own branch and merges on its own.

### Task 1.1: link-control text, and the two audit scripts that repeat it (E3) — both profiles

Steps 1 to 3 correct false statements: MAIN says a call is a future stage, and HELP says nothing keys a
transmitter. Both are edits to `classic.json` and `new.json`. Steps 4 to 6 are code and do not depend on a profile.

Files: `apps/gale-web/src/screens/Main.tsx:115`, `screens/main/panels.ts:155`, `screens/parity/Help.tsx:71`,
`tools/ui_audit/vocab.py:720-722`, `tools/ui_audit/editable.py:708`.

1. MAIN's Call panel: replace "stage 6" with the route to a call. The route is SETTINGS `b` to BOOK
   (`Settings.tsx:282`), then `l` on the picked station (`Book.tsx:283`). Proposed: "[ Call ] from the Station
   book: F8, x, b, then l". Keep it drawn as text, not a button: MAIN has no call of its own.
2. Incoming panel: replace "link control: not yet (nothing here calls or keys)" with "Answer and Decline: not
   available. The station answers by itself while ALE answers is on (SETTINGS, a)" (`Settings.tsx:305`; core
   `api_steps.cpp:26-33`).
3. HELP footer: replace both sentences. BOOK `l` keys the radio after the y (`Book.tsx:283`), so "Nothing on any
   screen keys a transmitter" is false. Proposed: "Nothing keys a transmitter without your y. An ALE call is
   placed and ended in the Station book (l, r). Answer and Decline are not available."
4. `vocab.py:720-722`: INCOMING's "what to do" says the station answers by itself while ALE answers is on, and
   that a call is placed from BOOK. "available" becomes "Answer / Decline: not available (no core command); Call:
   BOOK l".
5. `editable.py:708`: for [ Answer ] [ Decline ], the reason becomes "the core has no answer or decline command;
   answering is the standing ale_answer grant". [ Call ] gets a row saying the core backs it from BOOK. Update
   `tests/test_ui_audit_editable.py` and `tests/test_ui_audit_vocab.py` where they assert the old text.
6. Update the walk's task d notes in `apps/gale-web/e2e/walk.spec.ts`, which name `panels.ts:155` and
   `Help.tsx:71`.
7. Run the check. Commit: "UI review E3: MAIN and HELP say where a call is placed; audits stop calling link
   control unbuilt".

### Task 1.2: title-bar state word definitions (E7)

Files: `screens/parity/Help.tsx:16-21`.

1. Replace each legend line with the operator definition drafted in `vocab.md` ("Title-bar state words"): what
   the state means and what to do. INCOMING uses the corrected text from Task 1.1.
2. Keep the raw scanner words on HEALTH (`vocab.md`, rule `scanner-link`, "keep the raw words on HEALTH").
3. Run the check. Commit.

### Task 1.3: results and questions in operator words (E6)

Files: `confirm/controller.ts:751`, `screens/settings/acts.ts:531`. Other sites come from `vocab.md` "Internal
terms by screen", rows on Operate screens first.

1. The send result: the UI's own words become "Queued: it goes when the transmitter keys it; Waiting to send
   (OUTBOX) shows it sent". The core's `note` moves to the hover help line, unchanged. The UI does not rewrite
   it, because it is the core's text.
2. The EMCON question: "Every standing grant is revoked: machine mode, auto-QSL, routing and ALE answers."
   Drop "in the core and at the station controller and gale-key".
3. Work down the vocabulary audit's ranked internal terms (core, controller, grant, written, gale-key) on
   Operate screens. Each rule there says what the term is there for and what keeps that. Station setup screens
   and the guide keep their technical words.
4. Cross-repo: give the core's owner `api_key.cpp:281-282` ("BURST.key.json") as a wording item. This repository
   changes nothing in the core.
5. Run the check. Commit.

### Task 1.4: one name per screen in navigation (E8)

Files: `screens.ts:138`, `:148`, `:150`, `:149`; `screens/Main.tsx:176`; `frame/parts.tsx:51-52`.

1. F-key labels use the menu's plain words: "Find a message", "Pass traffic on", "Parts asked for again". Where
   the F-key bar is too narrow, shorten the menu label instead, so the two stay equal.
2. MAIN's heading is "Start". The layer name stays in the title bar's badge (`parts.tsx:53`).
3. The title bar draws the plain label first and the code second, as the rail already does
   ("Waiting to send (OUTBOX)"). The code stays, because the guide and the key help refer to it (`vocab.md`, rule
   `screen-code`). (deferred to the Phase 5 title-bar mockup: T1's agent walk reads the screen code first on the
   title bar, in `tools/agent_walk.py` `kiosk_state` (:524-529); the order changes with that harness)
4. Run the check (`naming.md` §B should lose these rows). Commit.

### Task 1.5: COMTRAFICSUM, which crosses into the core (E13) — both profiles

Once the core sends COMTRAFICSUM, a screen that says COMTRAFSUM names a report the station no longer sends. So
the UI change goes into both sheets, together with the core change.

Files, this repo: `screens.ts:39`; `screens/msg/Reports.tsx:24`, `:38`, `:142`, `:156`; `state/frame.ts:38`
(comment); `core/stub.ts:964`, `:968` (the stub mirrors the core). Core repo: phoenix_nest_mars
`src/appliance-core/src/api_inbox.cpp:1635`, `:1664`.

1. The report text and the draft subject are the core's, and the subject goes on the air. The core's owner
   changes `api_inbox.cpp:1635` and `:1664` to COMTRAFICSUM, per AM 6 Net Plan Annex I (SEP 2019), PDF p.1 and
   p.9. Hand them this task with the citation. This plan does not edit the core.
2. The UI and stub change lands with the core change, never before it. Otherwise the menu says COMTRAFICSUM
   while the draft the core builds says COMTRAFSUM.
3. COMTRAFSTAT is not changed. No standard in the munin set fixes it.
4. Proof: T0, then T1 with the core build that carries the change (`agent_walk.py t1 --core ...`). The
   round trip reads the draft's subject.
5. Commit: "UI review E13: COMTRAFICSUM, as AM 6 Annex I spells it (with core <ref>)".

### Task 1.6: DTG with its month (E14)

Files: `screens/msg/rows.ts:201-206`.

1. The fallback writes DDHHMMZ MON YY, the core's form (`api_inbox.cpp:303-311`) and ACP 167(I)'s definition
   (PDF p.89). The core's `dtg` still wins whenever it is sent.
2. Add a unit test beside the existing `rows` tests: a `created_at` gives DDHHMMZ MON YY.
3. Run the check. Commit.

### Task 1.7: precedence keeps its standard term (E15)

Files: `screens/Compose.tsx:484`, `:773`, and every other bare "Urgency" the naming audit lists.

1. Write "Urgency (PRECEDENCE)" wherever "Urgency" stands alone. The label at `Compose.tsx:771` already does.
   This follows spec section 8's plain words first, MARS terms second (`gale-web-screens.md:129`) and keeps the
   standard term.
2. Run the check. Commit.

### Task 1.8: one spelling for on/off and yes/no (E21)

Files: `screens/parity/Settings.tsx:304-305`, `screens/bbs/fields.ts:63`, `screens/settings/Schedule.tsx:100`,
and the rest of `naming.md` §C.

1. A mode's state is ON or OFF, in capitals both ways. A displayed answer is yes or no. A message form field
   keeps Y or N (no public source found; locator only, FOUO: AM 6 Annex I, Message Forms, PDF p.21). "by itself / by hand" stays, because it is not a
   yes/no.
2. A value the core sends is drawn as the core sends it (`naming.md`, NOT DETERMINABLE).
3. Run the check (`naming.md` "Mixed spellings on one screen" should be empty). Commit.

### Task 1.9: read-only rows say where they are set (E18)

Files: `screens/bbs/fields.ts:37`, `:47`, `:50`, `:51`.

1. Each fixed row's value says where it comes from: Machine call "set by the station call (STATION)"; ZEE size
   "worked out from ZEE max size, data rate and duty"; Allow remote sync "the core refuses it"; Duplicates
   "the core's rule". The rows stay, because each says something the operator would otherwise wait for or ask
   (`editable.md`, "There for").
2. Add a read-only style to `frame/frame.module.css` for `readOnly` and `disabled` controls, so a locked box no
   longer looks editable (`editable.md`, "Core facts").
3. Run the check (editable High goes to 0). Commit.

### Task 1.10: one wording for when a setting takes effect (E12)

Files: `screens/settings/acts.ts:61`, `screens/settings/parts.tsx:22`.

1. Use the same words in both places: "from the next start" or "now". Drop "RESTART NEEDED" in capitals.
2. Run the check, and the walk (task h's note about two wordings goes away). Commit.

### Task 1.11: show how to pick a row (E10)

Files: `screens/msg/common.ts:26-30`.

1. Add one bar item, "Up/Down Pick", on list screens. Up and Down stay as they are, and B1 stays: nothing is
   picked until the operator picks.
2. Run the check (simple case task a should show one more bar key). Commit.

### Task 1.12: last heard as a time (E20)

Files: `screens/radio/common.ts:18` and its callers on HEARD and MAIN's Contacts panel.

1. Write HH:MMZ for today, UTC, and DD HH:MMZ before that. The age goes to the hover text. `heard_stations` gives
   Unix seconds (simple case finding 10).
2. Run the check, and the walk (task f). Commit.

### Task 1.13: the strip's radio silence item names the route (E11)

Files: `frame/parts.tsx:317`.

1. The item's help reads "Radio silence (EMCON) is set under Station setup: F8, x, then e". No new control. The
   layer split stays as spec section 8 sets it.
2. Run the check. Commit.

### Task 1.14: one name per feature in body text (E22) — step 2 both profiles

Step 2, the Practice traffic rename, goes into both sheets: it is Alex's ruling on the mode's name. Steps 1 and 3
go into `new` only.

Files: the sites in `naming.md` §A, tiers B and C, and §D, including the two training rows of tier B ("Practice traffic / practice store" and "Training / TRAINING", starting at `screens.ts:45`).

1. Use the menu label's plain word in body text, with the code in parentheses where the menu has one ("Answer by
   itself (MACHINE MODE)"). "call sign" is two words (ACP 167(I) PDF p.59). "link" means the ALE link only; the
   connection to the core is "connection".
2. The practice mode becomes "Practice traffic" (E17; Alex chose that option, 2026-12-05, Decision 1). Use it in
   every site `naming.md` §A lists for training. The screen code TRAINING may stay as the code in parentheses, like
   the other screen codes. Keeping the code is the plan's engineering choice, not his ruling.
3. Run the check. Commit.

### Task 1.15: locked settings rows, no change (E19)

1. Keep the four `settings_list` calls without `all`. The operator screens then carry no host plumbing, which
   fits the separate engineering kiosk (Alex, 2026-12-04).
2. Keep `rows.ts:139`'s locked default. It is there so that a class the UI cannot read is shown locked.
3. No commit. The reason is recorded here and in `SUMMARY.md` E19.

### Task 1.16: the round-trip test's lines name no host — both profiles

On any station other than the two dev boxes, the current line names hosts the test does not use, so it is
false there.

Files: `screens/steps/Steps.tsx:98` (`RT_LINES`).

1. What it is there for: it tells the operator what the round-trip test does before the y. It names the two dev
   boxes, Gangleri and Har, in operator text.
2. Proposed: "This station sends to the far station, and the far station sends back, each answered with a
   receipt; the services are put back after." The far station is named only when the core reports it.
3. Run the check (the walk's STEPS reads). Commit.

### Task 1.17: the on-air step's question says what it checks

Files: `core/steps.ts:65` (`STEP_ATTEST.first_on_air`).

1. What it is there for: before the first on-air key, a person must confirm that the radio is on its antenna,
   because no agent and no software can see the coax. It asks for "Alex's word", which is dev wording.
2. Proposed: "This keys the radio ON AIR. Answer y only if you have checked, at the station, that the radio is on
   its antenna." The check by a person stays. Only the named person goes.
3. `dummy_load` (`core/steps.ts:62`) uses the same wording, and is a dev-only step (Alex, 2026-12-01). It is left
   as it is, and the engineering kiosk takes it with the other onboarding steps (Alex, 2026-12-04).
4. Run the check. Commit.

### Task 1.18: the naming audit cites the right lines

Files: `tools/ui_audit/naming.py`, `tests/test_ui_audit_naming.py`.

1. `naming.json` cites several sites at the wrong lines. Examples: `frame/parts.tsx` 49, 248, 286, 315, 316, 328
   and 335; `screens/bbs/BbsGuard.tsx:163`; `screens/radio/Calls.tsx:134`. The script records a line that does
   not hold the string.
2. Fix the script so that each site's line is the line holding the string. Add a test that every cited line
   contains its string's first characters. Phase 0's Task 0.5 then takes lines from `testid.gen.ts`, and this
   test stays.
3. This is an audit-script fix. No operator text changes. Run the check. Commit.

---

## Phase 2: the checks run on every UI change

### Task 2.1: pin the core the audits read

Files: `tools/ui_audit/editable.py:41`, `tools/ui_audit/keymap.py:68`.

Why: both read the working tree of `~/phoenix_nest_mars`, whatever it has checked out. When this plan was written
it was at 63a7bea, while `saga/feat/appliance-core` was at 84aa5dd. Two trees give two outputs.

1. Add `--core-ref <git ref>` to both. They read with `git -C <repo> show <ref>:<path>`, and the ref is written
   into the output. The default is the ref recorded in the committed JSON, so `--check` gives the same bytes
   whatever is checked out.
2. Changing the ref is a deliberate act: rerun with the new ref, read the diff, commit.
3. Tests: one per script, checking that the output names the ref.
4. Commit.

### Task 2.2: keep the churn down

Measured on main at 7ea9a456 (byte counts of the tracked JSON):

| File | Bytes | Largest part |
|---|---|---|
| `vocab.json` | 1,766,301 | `records`, 1,427,682 (81%) |
| `simplecase.json` | 483,785 | `tasks`, 350,206 |
| `keymap.json` | 404,802 | `screens`, 181,734 |
| `naming.json` | 324,720 | `features`, 124,885 |
| `editable.json` | 119,411 | `rows`, 89,234 |

Decision: each tracked JSON keeps the findings and the counts. The per-string and per-element detail moves to
`local/ui-audit/<name>.full.json`, which is untracked (`.gitignore:36`, `/local/`). The `.md` files stay tracked
and unchanged in content, because they are the readable record, and their diff is what a reviewer reads on a UI
change. `--check` compares the tracked files only.

1. Each script gets `--full-out` (default `local/ui-audit/`) and drops its detail keys from the tracked JSON.
2. Update the tests that read the moved keys.
3. Regenerate and commit. Expected: `vocab.json` loses about 1.4 MB, and later UI changes touch the `.md` files
   and small JSON summaries.

The `.md` files carry `file:line`, so an edit that moves lines also moves the citations below it. That is
accepted, because the citations are what makes each finding checkable.

### Task 2.3: the audits in T0

Files: `tools/agent_walk.py:1226` (`T0_CHECKS`), `tests/test_agent_walk_run.py` (if it lists the T0 steps).

Why T0 and not the npm path:
- T0 gates every merge (`ROADMAP.md:383-385`).
- The audits are Python, offline and deterministic, and each `--check` took under 1.4 s on saga.
- `npm test` is Vitest and does not run Python.

1. Add one T0 step per audit: `python3 -I tools/ui_audit/<name>.py --check`, cwd REPO. After Phase 0 each audit
   checks both profiles in one run. The sheet checks are already in T0 through `gen-testids.mjs check` (Task 0.3).
2. Add one T0 step for the audit tests: `tests/test_ui_audit_*.py`, `tests/test_ui_keymap.py` and
   `tools/ui_audit/test_simplecase.py`.
3. Run `python3 tools/agent_walk.py t0`. Expect exit 0 and the new steps in `local/test-results/T0/last.txt`.
4. Commit.

### Task 2.4: the task walk in T0

Files: `apps/gale-web/e2e/task-walk.ts:239` (`OUT_DIR`), `:279-294` (`writeRecord`), `tools/agent_walk.py`.

Why T0: the walk is the measurement the tester round and the tutorials rest on (`ROADMAP.md:744`). No tier runs
the stub Playwright suite today: T0 runs no Playwright, and T1 runs `playwright.roundtrip.config.ts`. `npm test`
cannot drive a browser.

1. Add a check mode to `task-walk.ts`: with `GALE_TASK_WALK_CHECK=1`, the record is written to `OUT_DIR` under
   `local/ui-audit/walk/` and compared byte for byte with `docs/ui-review/walk-tasks.{classic,new}.{md,json}`. A difference
   fails. The record was byte-identical over two runs when it landed (merge 7ea9a456).
2. T0 step: `npx playwright test e2e/walk.spec.ts` in `apps/gale-web` with that env, plus `TMPDIR` and
   `PLAYWRIGHT_BROWSERS_PATH` under `local/`. A step before it installs chromium there when it is absent (saga has
   no browser in `~/.cache`).
3. Time the step on saga, and put the time in the commit message. It is the slowest new T0 step.
4. Run `python3 tools/agent_walk.py t0`. Commit.

### Task 2.5: the walk on both profiles

After Phase 0, the walk runs tasks a to h once per profile, through the stub's `profile` parameter, and writes one
record per profile. Task 2.4's check compares both records.

---

## Phase 3: measure the two open facts on T1

T1 is one real appliance-core with `--loopback-pair` and made-up calls (`ROADMAP.md:385-386`; rule 10, `:398`). No radio
is used. The walk coordinator owns the harness (rule 1, `ROADMAP.md:350`), so these reads are asked of it, not added by hand.

### Task 3.1: does "linked" have one answer? (E2)

1. During T1's ALE case, read `status.link` and `ale_calls` at the same moment, at link up and after link end.
2. If they agree, the strip reads one source, `ale_calls`, the station controller's own view of the 141B linked
   state (standard, "Choices made"). Under the chosen MAIN layout (B), the strip is the one place that answers
   "linked".
3. If they disagree, file the disagreement to the core's owner, and the UI shows the station controller's view.

**Measured (T1, core `2337b27` = saga/feat/appliance-core; step "link up / link ended: status.link and ale_calls read at the
same moment on both stations", `tools/agent_walk.py` `link_sources`, in T1's ALE case; one full T1 run, exit 0).** Both
stations of the pair, `status` then `ale_calls` back to back:

| Moment | `status.link` (both stations) | `status.linked` | `ale_calls.linked` | Same? |
|---|---|---|---|---|
| Link up | `reachable` false, `source` "ale-scan", `links_reported` false, no station up | absent from `status` | caller side: one link, role `caller`; called side: one link, role `called` | No |
| Link ended | the same | absent | empty on both | Yes (both say no link) |

So the two disagree while a link is up: `status.link` is the scanner's link state read from ale-scan's control socket
(`--link-socket`, `docs/api.md` "status"), and T1's stand has no scanner (`reachable` false, `links_reported` false), so it
reports no link. `ale_calls.linked`, the station controller's view, reports the link on both stations, with the role.
What this does not show: `status.link` on a station whose scanner runs. T1 has no scanner, so it cannot answer that. Under
step 3 the UI shows the station controller's view (`ale_calls`).

### Task 3.2: does a loaded key come into "Keys now"? (E5)

1. T1 loads a made-up tape that is current today, then reads `rally_status.keys_now` and `keys_list`.
2. The result decides E5's fix. If the key comes into use, KEYS needs wording only. If it does not, KEYS needs the
   layout in Phase 5, with the rule for when a held key comes into use taken from the core's source.

**Measured (T1, core `2337b27`; step "a made-up key tape current today, loaded at A: rally_status.keys_now and keys_list
read", `tools/agent_walk.py` `key_tape_reads`, first step of T1's ALE case; one full T1 run, exit 0).** A made-up pna-aes
tape (3 daily keys, the first from 00:00Z today to 00:00Z tomorrow; secrets are hashes of a fixed phrase; the core's
`keys.cpp` `format_tape` format, with the `COMPLIANCE` line), loaded with `key_import` at 11:43Z the same day, then wiped
with `key_zeroize`:

- `key_import`: ok, added 3, already 0, expired 0, `compliance` "CNSA 2.0 compliant".
- `keys_list`: three keys; the first `state` "current", `usable` true; the other two `state` "next".
- `rally_status.keys_now`: one key, the tape's first (today's) key.

So a loaded key that is current today comes into "Keys now" at once. The core's rule (`api_server.cpp` `rally_status`) lists
the keyring's `for_sending()` keys. This reads only a tape current today; a tape starting later, or one already past, was not
loaded, so when a held key comes into use at its start time is not measured here. By step 2's own terms the result is "the key
comes into use": KEYS needs wording only for the key current today.

---

## Phase 4: the profile, and the key fixes

### Task 4.1: a core settings row selects the profile

The UI shows no control the core cannot back, so the switch is a core settings row. The core already has the
pattern: `engineering-readouts`, an operator bool in the Display group (core `settings.cpp:117`), which gale-web
reads (`screens/radio/engineering.ts`).

1. Ask the core's owner for one Display-group operator row, for example `screen-profile`, with choices `classic`
   and `new`. It defaults to `new` (Decision 2, decided as noted in "Choices made").
2. Until that row exists, no profile switch is drawn, and the box shows the default (Phase 0, design point 6).
   Phase 7 does not ship before it.

### Task 4.2: a profile is a sheet

Files: `screens.ts` (keys, labels, rail), the key tables (`screens/msg/keys.ts`, `COMPOSE_KEYS`, and the other
`*_KEYS` tables), the frame (`frame/parts.tsx`), and the sheets `apps/gale-web/sheets/classic.json` and
`new.json` (Phase 0). No `profiles.ts`: the sheets take its place.

1. Each sheet holds its profile's keys, rail on/off per screen and panel order per screen (Phase 0). `classic` is
   today's values, unchanged.
2. Components read the profile's sheet from the frame state. No component is copied (`ROADMAP.md:353-356`).
   Where a layout cannot be expressed as data, the component takes the profile as a prop and branches inside the
   one copy.
3. A profile differs in words (Phase 1, the new sheet only, except the corrections of fact marked both profiles),
   keys and arrangement.
4. Tests: Vitest checks that `classic` reproduces today's key tables exactly, and the walk record for `classic`
   equals the current record.
5. Run the check and T0. Commit.

### Task 4.3: key fixes in the new profile (E9, E23)

1. E9 case pairs: give Correct, Send again, Trim and Stop letters of their own, so no unrelated pair differs only
   by case. Send again keeps its question.
2. E23 K6: use mnemonic letters where the letter is free. The rail shows the label, so a weak letter costs less.
3. E23 K11: one key per action across screens (Release, Export, Send again, Done).
4. E23 K9: Esc always closes the box first, then goes back. Say "Back" or "Close" the same way everywhere.
5. E23 K10: put the hidden filter keys on the bar, or name them in the help line.
6. E23 K3 stays: F-keys that belong to Station setup answer in Operate as spec section 8 sets it.
7. These are edits to the new sheet's `keys`. `classic` keeps its keys. Run the check on both profiles (the
   keymap audit runs once per profile). Commit.

---

## Phase 5: mockups

For each screen that needs a layout change, build the chosen alternative as static HTML with fake data, not
wired to the core, and show it beside the current screen. The alternative for each screen is chosen in "Choices
made". The other one stays in the table below as the fallback if testers fail the chosen one. Build no screen
code in this phase.

Where: `docs/ui-review/mockups/<screen>/<a or b>.html`, and `docs/ui-review/mockups/index.html`.

Rules for every mockup:
- Fake data only, in the shapes the stub uses (made-up calls such as AAM491 and AAM492). No real calls,
  frequencies, keys or recordings.
- Keyboard first. Every key a mockup draws works, moving between static states with a small inline script. It
  makes no network request.
- The current screen is shown beside the alternatives by the real app on the dev server with the stub
  (`?stub=1`), in a frame on `index.html`. It is never a copy of the screen (`ROADMAP.md:353-356`), and never a
  screenshot.
- Mockups are never imported by the app and never run by a test. Each mockup is removed when its screen's layout
  is built (Phase 7).

| Screen | Entries | Alternative A | Alternative B |
|---|---|---|---|
| Frame: the rail | E1 | The rail is drawn on MAIN only. Other screens show their action bar and "q: Start". | The rail stays on every screen. Off MAIN it shows F-keys only, and letters belong to the screen. |
| MAIN: link and call | E2, E3 | One Link panel: linked or not, from one source; the call route; "Answer, Decline: not available". | The link state on the strip only. MAIN shows the last call and the call route. |
| MSG-OUTBOX and MSG-VIEW (sent) | E4 | Station receipt first. Link and delivery states fold into one detail line. | One "Arrived?" column with three labelled marks: frame ACK, delivery, station receipt. Values only from core fields. |
| KEYS | E5 | A "Just loaded" block names the tape and its keys, and when they come into use if the core says (Task 3.2). | The keys held table with an "in use" column. |
| SETTINGS | E11, E12 | Radio silence and ALE answers first, then the settings table with `/` to find a row by label. | Settings grouped by the core's group, one group per page; radio silence on its own top line. |
| MSG-COMPOSE | E15 | The 9 rows the standards set are shown. The other 8 fold under "8 more, filled in", opened by one key. | All 17 fold under one line. The 9 standard rows show as a preview of the message as it will go. |
| MSG-VIEW: head | E16 | Precedence added to the head; Record and Stored fold behind Enter. | The head written as the message's heading: precedence, DTG, from, to (ACP 127(G) Annex B, format lines 5 to 7: "Precedence; Date-Time Group", "Prosign FM; originator's designation", "Prosign TO"; locator only, FOUO: AM 6 Annex J, J.1.3, PDF p.6). |
| Title bar (Task 5.8) | E8 (Task 1.4 step 3) | The screen named once: its code first, as its own element, then the plain name without the code in parentheses. | The plain name first, then the code (Task 1.4 step 3). The agent walk would then find the screen by its tag, not by the first line of the page. |

SETTINGS' read-only table, "What this box runs with" (`Settings.tsx:316`), is there to show what the box runs
with, as gale-term's settings view did. Both SETTINGS alternatives move it to DETAILS rather than drop it.

### Task 5.1 to 5.8: one per row of the table

1. Build the chosen alternative's page. Add it to `index.html`, beside the current screen in the stub.
2. Check: open it with the keyboard only, and confirm every drawn key works and nothing makes a request (a
   static scan for `http`, `fetch` and `XMLHttpRequest` finds none).
3. Commit: "UI review mockups: <screen>, alternative <A or B>".

---

## Phase 6: the tester round

**Dropped.** Alex, 2026-12-06: "we are not ready for this yet, the app hasn't ever been used by human hands yet". No tester round until he raises it.

The tester round stays. It checks that the chosen layouts work for new operators. It is not the way the layouts
are chosen: they were chosen by the standards, else by the coordinator (Alex, 2026-12-05; "Choices made").

`docs/ui-review/tester-script.md` is the one-page script: tasks a to h, with places to record where a tester
hesitated or gave up. It has one column set, for the chosen layout of each screen.

1. Run it on the chosen mockups before any layout is built.
2. The current layout's baseline is the task walk's record (`walk-tasks.classic.md`: keys and screens per task), because
   the current screen runs only on the dev server with the stub.
3. The packet is static files and needs no network. How it reaches testers is the coordinator's choice.
4. Collect the sheets in the review's issue as counts and notes. No tester's name, call sign or station goes in
   the repo.
5. A chosen layout passes when no tester gives up on its task and it needs no more hesitations than the
   current layout's walk record suggests. A screen that fails comes back to the coordinator with the counts. The
   coordinator then fixes the chosen layout or takes the other alternative, and notes the change in "Choices
   made".

### Wording to read with the testers (left by Phase 1's rename)

Keys in `apps/gale-web/sheets/new/`, each with its current text in the new profile:

- `bbs-direct.machine-off` (bbs.json): "Answer by itself (MACHINE MODE) OFF: other stations can no longer pull traffic, and nothing answers by itself{practice}" ("by itself" twice)
- `compose-service-book` (compose.json): "{name} (from the Station book (BOOK))" (nested parentheses)
- `compose-service-label` (compose.json): "Service of {to} (not in the Station book (BOOK))" (nested parentheses)
- `gate.training-refused` (frame.json): "Practice traffic is on: nothing is queued for the air in Practice traffic" (the name twice)
- `guide-acts.training` (bbs.json): "Practice traffic is on, but guide pages are this box's own: the change is used outside Practice traffic too." (the name twice)
- `bbs-acts.save-title` (bbs.json): "Save Answer by itself settings (MACHINE MODE)"
- "in Practice traffic" as a place (classic says the same through Task 1.14 step 2):
  - `keys.bbs-routes.routing-on.help` (bbs.json): "Turn routing ON: traffic that matches is sent on by itself. Keyboard y only, on the pinned route, never in Practice traffic."
  - `keys.radio-TUNER.tune.help` (radio.json): "A tune puts RF on the antenna: pick memory or full, then one question, keyboard y only. Refused while TX is locked and in Practice traffic."
  - `tuner.line.relays.training` (radio.json): "  refused in Practice traffic"
  - `strip.scanner-training` (frame.json): "scanner: not read in Practice traffic"
  - `act.ident.training` (settings.json): "not set: in Practice traffic nothing is written{note}"
  - `settings.gate.traffic` (settings.json): "the traffic gate: typed, then one question, on the pinned route and never in Practice traffic"
- `setup-ask.needed` (settings.json): "call sign not set: Station call: this is needed" (the field label still says "Station call")
- `keys.steps.make.help` (settings.json): "Ask the picked step: its question, its typed answer, then y. A step that keys keys the radio." (not from the rename; unchanged since Phase 0)

New phrases from the mockups (Phase 5):

- MSG-OUTBOX: "Arrived?"
- MSG-COMPOSE: "8 more, filled in"; "Alt+M opens" and "Alt+M closes"
- MAIN: "Last call: none"
- KEYS: the column heads Tape, Until, In use and CNSA 2.0
- SETTINGS: "Find in Settings"; the trimmed help, "The station's settings: operator ones changed with Enter, locked ones shown."

Settings rows to place (operator or engineering):

- SETTINGS: Modem mode; Keep every burst heard.
- The moved DETAILS table: Scanner socket; Send queue folder; Message core; Read every; Stale after.

The mockups keep them all.

---

## Phase 7: build the chosen layouts

1. One branch per screen. Build only the chosen alternative ("Choices made", as confirmed by Phase 6), as data
   in the `new` sheet (Task 4.2). `classic` is unchanged.
2. Update the walk so it walks the task on both profiles, and regenerate the audits.
3. A feature is done only when its screen and its guide page ship (`ROADMAP.md:781-782`). The guide pages are the
   core's, so each screen's guide page change goes to the core's owner with the screen.
4. Remove the screen's mockup.
5. Run T0, then T1. Commit.

### Notes from the mockups (Phase 5)

- KEYS B: the stub's `rally_status` `keys_now` names PRA01 (`src/core/stub-forms.ts:280`), but `keys_list` names PRAC1 (`src/core/stub-settings.ts:150`). Against the stub, a built In use column reads "no" on every key, so the stub is fixed in the same task.
- SETTINGS A: `screen-SETTINGS.help` says "Below, what this box runs with.", which goes stale when the table moves to DETAILS. DETAILS gets no new key to reach it.
- MSG-OUTBOX B: today's State column repeats the Frame ACK mark on acked and unacked rows. `out-state-help-acked` names "the Receipt column", which becomes a mark under "Arrived?".
- MAIN B and Frame A: the new phrases "Last call: …", "Last call: none" and "q Start" go into the sheet when the screen is built.
- Title bar: with the code first, MSG-INBOX's short code (INBOX) leaves the title bar; the rail and the F-key help keep it.

---

## Phase 8: where this sits in ROADMAP.md (landed)

- Stage 8 starts only when stages 3 to 7 and the block beside the stages are done (`ROADMAP.md:726`). That block
  is "done before stage 8" (`ROADMAP.md:779-782`).
- Stage 8's done-when includes a first-time member sending from power-on on the Operate layer in under 10
  keystrokes (`ROADMAP.md:737-738`). Task b of the walk measures the same thing.
- Stage 9's tutorials follow the finished screens (`ROADMAP.md:742`), and each tutorial step names the walk step
  it matches (`ROADMAP.md:744`).

Proposed: add one more block beside the stages, "The operator screens review", done before stage 8, alongside
the block at `ROADMAP.md:779`. Its done-when is Phases 1 to 7 merged, with the walk green on both profiles.
Stage 9's tutorials are then written against the final screens and the walk's tasks a to h. Landing this text in
ROADMAP.md needs Alex's word (Decision 3). Alex chose "Add the block" on 2026-12-05, and the block is landed at
`ROADMAP.md:779`.

---

## Choices made (Alex, 2026-12-05: choose by the standards, else the coordinator chooses and notes it)

Alex's ruling is quoted in the block "Beside the stages: the operator screens review" (`ROADMAP.md`). Each choice
is tagged **standard**, with its citation, or **coordinator's choice**, with the reason. Citations put AM 6
first, then ACP, MIL-STD-188-141B and STANAG 5066. FOUO documents are cited by locator only (title, section and page), after the public source. The
standards were re-read for these choices in Alex's reference set on munin (`~/claude/references/`), in place,
with pdftotext. Page numbers are PDF page indexes. Phase 0's engineering choices are noted in Phase 0.

Totals: 59 choices. 16 are **standard** and 43 are **coordinator's choice**.

### The mockup screens (Phase 5)

| Screen | Choice | Tag | Basis |
|---|---|---|---|
| Frame: the rail (E1) | A: the rail on MAIN only | coordinator's choice | B's rail off MAIN repeats the F-key bar that every screen already draws. A ends every rail letter that means something else on the screen (K1, K2), and serves six of the walk's tasks to B's four. No standard bears on it (`SUMMARY.md` E1). |
| MAIN: link and call (E2, E3) | B: the link on the strip only | standard | MIL-STD-188-141B A.5.5.3.4 (PDF p.135): on a link, the ALE controller "shall alert its operator". The strip is on every screen, so the operator sees the link wherever he is, and one place answers "linked" from the one linked state (A.3.1, PDF p.55). |
| MSG-OUTBOX and MSG-VIEW, sent (E4) | B: one "Arrived?" column with three marks | standard | ACP 131(F), QSL, "I am acknowledging receipt" (PDF p.35), and STANAG 5066, Data Delivery Confirmation (PDF p.32), which separates node-to-node delivery (the frame ACK) from client-to-client delivery. B keeps the three facts apart, under their standard names. A folds two of them into one line. |
| KEYS (E5) | B: an "In use" column in the keys table | coordinator's choice | One table answers "which key is in use" for every key, from the core's `keys_now`. A's block covers only the last tape, and says when its keys come into use only if the core says so. No standard (`SUMMARY.md` E5). Task 3.2's result still decides whether wording alone is enough. |
| SETTINGS (E11, E12) | A: radio silence first, then a findable table | coordinator's choice | It keeps one table in the core's row order, finds a row with `/` instead of page turns (task h), and puts radio silence first on the one screen. No standard. |
| MSG-COMPOSE (E15) | A: the 9 standard rows shown, 8 folded | standard | ACP 127(G) para 150, Precedence (PDF p.27), and Annex B, format line 5 "Precedence; Date-Time Group"; locator only (FOUO): AM 6 Net Plan Annex J, J.1.3 The ACP Schematic, Table J-1 (PDF p.6). The parts the standards set stay in view as fields the operator fills. B hides them behind a preview that the core does not draw yet. |
| MSG-VIEW: head (E16) | B: the head written as the message heading | standard | ACP 127(G) Annex B, format lines 5 to 7 ("Precedence; Date-Time Group", "Prosign FM; originator's designation", "Prosign TO"); locator only (FOUO): AM 6 Net Plan Annex J, J.1.3, Table J-1 (PDF p.6). The head follows the order of the standard's heading. |
| Title bar (Task 5.8, E8) | A: the screen code first, as its own element, then the plain name | coordinator's choice | The agent walk takes the screen code from the first line of the page's text (`tools/agent_walk.py:524-529`, `kiosk_state`). With the code first, the walk needs no change. The screen is named once. The plain name is drawn bright and bold and the code dim, so the operator's eye goes to the name. The plain name is the label without its code in parentheses, as MAIN's action bar already writes it (`src/screens/Main.tsx:134`). No standard bears on it (`SUMMARY.md` E8). |

### Other open options

| Option | Choice | Tag | Basis |
|---|---|---|---|
| Decision 2: the profile a new box starts in | `new`. An existing box keeps whatever its `screen-profile` row holds. | coordinator's choice | The plan's goal is operators other than the author, and `classic` stays selectable through the core row (Task 4.1). No standard bears on it. |
| The placeholder key that opens COMPOSE's folded rows (Phase 5, MSG-COMPOSE A) | Alt+M ("more") | coordinator's choice | It is a mnemonic, and it is free in `COMPOSE_KEYS` (Alt+T, Alt+R and Alt+P are taken, `screens/msg/keys.ts:74-76`) and in the frame's keys. Alt+F ("filled in") would collide with Chromium's own menu key on the kiosk. |
| Task 3.1: the source of "linked" if `status.link` and `ale_calls` disagree | `ale_calls`, the station controller's view | standard | MIL-STD-188-141B A.3.1, Linked State (PDF p.55): the linked state is the ALE controller's. A.5.5.3.4 (PDF p.135): that controller alerts the operator. |
| Task 4.1: the core row's name and values | `screen-profile`, with values `classic` and `new` | coordinator's choice | It names what it selects, and it sits in the Display group beside `engineering-readouts`. |
| `classic` and Phase 1's corrections of fact | `classic` keeps today's layout, keys and wording. A correction of fact goes into both profiles: Tasks 1.1 (steps 1 to 3), 1.5 and 1.16, marked **both profiles**. Everything else in Phase 1 goes into `new` only. | coordinator's choice | A false statement about what the station does keeps nothing that `classic` is for. The other Phase 1 rows were checked: the HELP legend (Task 1.2), the strip's radio silence item (1.13) and the two restart wordings (1.10) say nothing false, so they stay `new` only. |
| Task 1.14 step 2: which profiles take the Practice traffic rename | Both profiles. `classic` says "Practice traffic" too. | coordinator's choice (the coordinator's reading of Alex's ruling) | Alex ruled what the mode is called (2026-12-05, Decision 1). That is a name, not a layout preference, so it holds in every profile. "Training" also collides with a defined term: ACP 167(I), Training, is modem equalization (PDF p.202). |
| Task 1.14: the screen code TRAINING | It stays as the code in parentheses: "Practice traffic (TRAINING)". | coordinator's choice | Screen codes stay where the guide and the key help use them (`vocab.md`, rule `screen-code`). Alex ruled the name only. |
| Task 1.3, `confirm/controller.ts:751`: the core's note after a send | The UI's words: "It goes when the transmitter keys it; Waiting to send (OUTBOX) shows it sent" (trimmed: the send result already says Queued). The core's `note` moves, unchanged, to the hover help line. | coordinator's choice | The note is the core's text, and the UI does not rewrite it. The wording item goes to the core's owner (Task 1.3 step 4). |
| Task 1.3, `screens/msg/rows.ts:128`: state codes after the plain word | Drop the code, except "Got it (QSL)". | standard | ACP 131(F), QSL (PDF p.35): QSL is the standard's word, and it stays beside the plain one. |
| Task 1.8, `screens/bbs/fields.ts:39`: auto-QSL's choices | `auto QSL` and `OFF` | coordinator's choice | The mode's off state is written OFF (Task 1.8 step 1), and "auto QSL" names the mode, not a state, so it keeps its case. |
| Task 1.16: the round-trip test's operator text | As drafted in Task 1.16 | coordinator's choice | It says what the test does without naming the dev hosts. |
| Task 1.17: the on-air step's question | As drafted in Task 1.17 | coordinator's choice | It keeps the person's check that the radio is on its antenna, and drops the named person. |
| Phase 6: when a chosen layout passes the tester round | No tester gives up, and the chosen layout needs no more hesitations than the walk record suggests. Otherwise the coordinator fixes it or takes the other alternative, and notes it here. | coordinator's choice | The round checks the choice and does not make it. |

MAIN spacing tightened (Task 1.1 follow-up): the longer Call and Incoming words wrapped and pushed the signal strip off a 1280x720 screen; the coordinator chose tighter spacing over trimming the words; MAIN's layout itself is for the Phase 5 mockups.

### Sites where the drafts gave two texts (Phase 1)

Two tasks drafted these sites differently. One text per site is chosen. Paths are under `apps/gale-web/src/`.
`${...}` is a value slot. Under Phase 0 it becomes a named slot `{name}` in the new sheet.

```
App.tsx:347
    NO CONNECTION: the station program is not answering. What is shown below is from before the connection was lost.
    [standard: "link" is the ALE link only (MIL-STD-188-141B A.3.1, Linked State, PDF p.55)]
confirm/controller.ts:197
    this station program cannot reach the keying service: it needs an update (tell the station technician)
    [coordinator's choice: one text per site, in the vocabulary audit's plain words]
confirm/controller.ts:411
    Ready to send: ${wr.ids.join(', ')} (in Waiting to send (OUTBOX), waiting for your y; nothing is on the air yet)
    [coordinator's choice: one text per site, in the vocabulary audit's plain words]
confirm/controller.ts:417
    ${refused}: the keying service did not get ${id} ready: ${coreText(p.error ?? 'no reply')}; ${written.join(', ')} ${WAITING_KEY}
    [coordinator's choice: one text per site, in the vocabulary audit's plain words]
confirm/controller.ts:437
    ${refused}: the keying service did not turn the automatic mode on: ${coreText(p.error ?? 'no reply')}
    [coordinator's choice: one text per site, in the vocabulary audit's plain words]
confirm/controller.ts:514
    ${id} is ${coreText(st)} in the station program, so it was not made ready to send: nothing is prepared; it stays in Waiting to send (OUTBOX)
    [coordinator's choice: one text per site, in the vocabulary audit's plain words]
confirm/controller.ts:515
    the station program did not confirm ${id} ready to send; it stays in Waiting to send (OUTBOX), and nothing is prepared
    [coordinator's choice: one text per site, in the vocabulary audit's plain words]
confirm/controller.ts:677
    ${done.text}; ${CONNECTION_LOST} (${k.text}): the mode is ON in the station program, but the keying service did not get your y for it, so it sends nothing yet
    [coordinator's choice: one text per site, in the vocabulary audit's plain words]
confirm/controller.ts:893
    that question has expired (a question stays open for 120 s): ask it again
    [coordinator's choice: one text per site, in the vocabulary audit's plain words]
confirm/controller.ts:901
    stays ready in Waiting to send (OUTBOX), waiting for your y (ask for it again there, cancel it, or Send again)
    [coordinator's choice: one text per site, in the vocabulary audit's plain words]
confirm/controller.ts:927
    Ready to send: it is keyed after your y.${exp}
    [coordinator's choice: one text per site, in the vocabulary audit's plain words]
confirm/controller.ts:930
    Turns on ${t(c.mode)} in ${service}: from then on it sends by itself, without asking each time.${exp}
    [coordinator's choice: one text per site, in the vocabulary audit's plain words]
confirm/gate.ts:55
    On your y the station sends it over STANAG 5066 SIS and the keying service keys the radio (radio silence (EMCON), the hourly limits and your approvals still apply). Nothing is keyed before the y.
    [coordinator's choice: one text per site, in the vocabulary audit's plain words]
frame/fit.ts:148
    This station does not key through the keying service. ${who} is keyed by ${k.ptt}, as the station's radio table says; no PTT line or CAT keying is set here.
    [coordinator's choice: one text per site, in the vocabulary audit's plain words]
frame/fit.ts:149
    This station does not key through the keying service: ${k.why}.
    [coordinator's choice: one text per site, in the vocabulary audit's plain words]
frame/fit.ts:150
    This station does not key through the keying service: the station program reports none for it, and its radio table names no other way to key.
    [coordinator's choice: one text per site, in the vocabulary audit's plain words]
frame/parts.tsx:288
    The station's health check and any problems it found, or whether the scanner is decoding. Opens Details (DETAILS).
    [coordinator's choice: one text per site, in the vocabulary audit's plain words]
frame/parts.tsx:311
    Messages waiting to send: queued, or ready and waiting for your y. Opens Waiting to send (OUTBOX).
    [coordinator's choice: one text per site, in the vocabulary audit's plain words]
frame/parts.tsx:319
    Keying: ${keying.state}${keying.held ? `, ${keying.held} waiting for your y` : ''}
    [coordinator's choice: one text per site, in the vocabulary audit's plain words]
frame/parts.tsx:321
    The keying service (gale-key), the one program that keys this station's transmitter: ${keying.state}${keying.why ? ` (${keying.why})` : ''}. Automatic modes on: ${keying.standing.join(', ') || 'none'}.
    [coordinator's choice: one text per site, in the vocabulary audit's plain words]
frame/parts.tsx:328
    Messages received, sent with a frame ACK, sent with no frame ACK (R in Waiting to send (OUTBOX) sends one again), and sent with the far station's QSL. Opens Received (INBOX).
    [standard: frame ACK and QSL kept apart (ACP 131(F), QSL, PDF p.35; STANAG 5066, Data Delivery Confirmation, PDF p.32)]
frame/parts.tsx:333
    While Practice traffic is ON, the practice station answers, and it has no scanner, so this station's own scanner can't be read here. It keeps receiving underneath.
    [coordinator's choice: one text per site, in the vocabulary audit's plain words]
frame/parts.tsx:343
    (state.link === 'connecting' ? 'connecting to the station program' : 'NO CONNECTION') : 'connected'
    [standard: "link" is the ALE link only (MIL-STD-188-141B A.3.1, Linked State, PDF p.55)]
frame/radio-state.ts:168
    decoder NOT CONNECTED
    [standard: "link" is the ALE link only (MIL-STD-188-141B A.3.1, Linked State, PDF p.55)]
frame/radio-state.ts:168
    decoder connected
    [standard: "link" is the ALE link only (MIL-STD-188-141B A.3.1, Linked State, PDF p.55)]
screens.ts:54
    The scanner's health: the clock (WWV, GPS), the health check, the decoder and the scanner log.
    [coordinator's choice: one text per site, in the vocabulary audit's plain words]
screens.ts:64
    The scanner at a glance: the clock, GPS and health, the newest calls, and the stations heard best.
    [coordinator's choice: one text per site, in the vocabulary audit's plain words]
screens/Station.tsx:181
    What the keying service (gale-key) uses
    [coordinator's choice: one text per site, in the vocabulary audit's plain words]
screens/bbs/acts.ts:102
    Its answers, auto-QSLs and routed sends obey radio silence (EMCON) and the hourly cap, and show in Waiting to send (OUTBOX) and What happened (ACTIVITY).
    [standard: auto-QSL keeps QSL (ACP 131(F), QSL, PDF p.35)]
screens/bbs/acts.ts:151
    They obey radio silence (EMCON) and the hourly cap, and show in Waiting to send (OUTBOX) and What happened (ACTIVITY).
    [coordinator's choice: one text per site, in the vocabulary audit's plain words]
screens/bbs/fields.ts:37
    This station's call sign with -CM: the address other stations send commands to. Set by the station call sign (This station, STATION); not changed here.
    [coordinator's choice: one text per site, in the vocabulary audit's plain words]
screens/msg/Reports.tsx:38
    COMTRAFICSUM RECEIVED counts traffic the station program read as messages; modem decodes, listed in Received (INBOX), are not counted.
    [standard: COMTRAFICSUM (AM 6 Net Plan Annex I, Text Message Formats and Reports, SEP 2019, PDF p.1, p.9); "the station program", which the draft left optional, is applied: coordinator's choice, one word for the core on every screen]
screens/msg/keys.ts:18
    A reply to its sender, in New message (COMPOSE): To, Subject and Urgency (PRECEDENCE) filled in for you.
    [standard: PRECEDENCE kept (ACP 127(G) para 150, PDF p.27, and Annex B, format line 5; locator only, FOUO: AM 6 Net Plan Annex J, J.1.3, Table J-1, PDF p.6)]
screens/msg/keys.ts:44
    A reply to its sender, in New message (COMPOSE): To, Subject and Urgency (PRECEDENCE) filled in for you.
    [standard: PRECEDENCE kept (ACP 127(G) para 150, PDF p.27, and Annex B, format line 5; locator only, FOUO: AM 6 Net Plan Annex J, J.1.3, Table J-1, PDF p.6)]
screens/msg/keys.ts:60
    Send it again (REQUEUE): puts a message back in Waiting to send (OUTBOX) if it got no frame ACK, failed, was cancelled, expired, is held, or is ready and not on the air. It goes on the air, so it asks first (press y).
    [standard: frame ACK (STANAG 5066, Data Delivery Confirmation, PDF p.32)]
screens/settings/acts.ts:61
    takes effect from the next start
    [coordinator's choice: one text per site, in the vocabulary audit's plain words]
screens/settings/acts.ts:532
    After radio silence is OFF, turn each one on again: each asks for its own y.
    [coordinator's choice: one text per site, in the vocabulary audit's plain words]
screens/settings/acts.ts:570
    It stays ON until a turns it OFF, radio silence (EMCON) goes ON, or the keying service restarts.
    [coordinator's choice: one text per site, in the vocabulary audit's plain words]
```

---

## Decisions for Alex

1. **RULED 2026-12-05: "Practice traffic" (option chosen).** **What the practice mode is called** (E17). What it is: a practice store of made-up traffic, where nothing goes
   on the air (`screens.ts:45`).
   - *Training*, as now: no standard basis. ACP 167(I) defines Training as modem equalization (PDF p.202).
   - *Practice traffic*: no standard basis found, and no collision.
   - *Exercise*: ACP 167(I), Exercise, Communications (PDF p.106); ACP 131(F), ZEU "Exercise (drill) message.";
     ACP 121(I) para 342a ("Exercise messages are identified by the word 'EXERCISE' followed by the exercise
     identification"); locator only (FOUO): AM 6 Annex J, J.1.1.4 (PDF p.2) and J.2 (PDF p.9). In the standards, exercise traffic goes on the air marked as exercise, while this
     mode keeps everything off the air. COMPOSE already has an "Exercise name" row for the EXER set.
   - *COMEX*: AM 6 Annex I (SEP 2019), "In MARS refer to exercises as MARS COMEX" (PDF p.3). The same
     on-the-air difference applies.
2. **DECIDED 2026-12-05 as noted: `new` (coordinator's choice, "Choices made"), under Alex's ruling of the same
   day to choose by the standards, else choose and note it.** **Which profile a new box starts in**, `classic` or
   `new`. No standard bears on it. It sets the default of the core row in Task 4.1.
3. **RULED 2026-12-05: "Add the block" (option chosen), landed in `ROADMAP.md:779`.** **Land the Phase 8 block in ROADMAP.md**, yes or no.

Not questions for him: COMTRAFICSUM, which the standard fixes; Answer and Decline, which have no core command;
the layer split, which is his spec section 8 and stays.

---

## Left alone by this plan

- Core changes are named for the core's owner (Tasks 1.3, 1.5, 3.1, 4.1, Phase 7 guide pages) and not made here.
- The Ctrl+K command line the spec promises is not planned (SUMMARY, Dropped).
- The engineering readouts switch and TUNER stay as they are. This plan neither adds engineering controls nor
  moves existing ones.
- No GitHub issue is filed. The core-side items go to the coordinator.
