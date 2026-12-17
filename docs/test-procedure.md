# The test procedure: fresh stations, T2, T3

The commands Alex runs, in order, and where each one runs. Roles only. `docs/deploy-station.md`
("A fresh station") says what `--fresh` does, step by step. ROADMAP section 4.1 holds the rules.

`SAGA-CHECKOUT` is the greybeard-ale checkout on saga at the commit under test: `~/greybeard-ale` once the
branch is merged, or the worktree that holds the branch until then.

`scripts/test-menu.sh` (saga, in `SAGA-CHECKOUT`) runs each step below from a menu. Each choice ends with its exit
code and its log in `local/test-menu/`. `scripts/test-menu.sh N` runs choice N once.

Before it runs anything, the menu brings its own checkout to saga's main. Alex ruled this on 2026-11-30, after a
run from a stale worktree tested a commit without that day's merges. The menu fetches saga. On `main` it
fast-forwards; on a detached checkout it moves to `saga/main`. Then it runs the menu as saga's main has it, and
sets `.ai-rules` to the commit main records. It refuses with exit 2, and runs nothing, when a tracked file is
changed, the checkout holds a commit that is not on saga's main, it is on another branch, or saga cannot be
fetched. An untracked file does not count. A moved `.ai-rules` pointer (` M .ai-rules`) does not count either:
the menu runs nothing from it, and its commits stay in its own repository. A changed file inside `.ai-rules`
is refused when the pointer has to move.

For an on-air bisect only, use
`GALE_DEPLOY_COMMIT="$reviewed_sha" scripts/test-menu.sh steps fresh-gangleri fresh-har t2-both ale`.
The current menu checks a unique SHA against fetched saga/main, uses a temporary
detached checkout and labels the log and steps `PINNED`. Pinned fresh keeps the
running core, setup and data store intact. Unknown service interfaces and
migration or schema changes refuse before deployment. Numbered choices
(including 6), daily, gate and mode-table publication refuse the pin.
Run `scripts/test-menu.sh steps fresh-gangleri fresh-har` without the
variable to restore both stations to main. See [the harness limits](harness.md#pinned-station-bisect).

For the batch 52 alpha comparison, the historical batch 48 pin fails preflight.
The external core's schema history is unavailable here. Use the reviewed two-revert
control on saga with the current menu. Keep the branch available through restoration.

```sh
branch=test/b52-revert-0b3105a2-b22db760
scripts/test-menu.sh steps --dev-branch "$branch" fresh-gangleri fresh-har t2-both ale
scripts/test-menu.sh steps --dev-branch "$branch" --restore-main fresh-gangleri fresh-har
```

Both operations use pinned fresh and leave the core and store in place. The first
requires the exact reviewed branch tip and rejects changes to station code on main
since batch 52. The second permits that tip as the starting checkout and targets
fetched main. Ordinary fresh requires a fast-forward and cannot return from this branch.

Choice 6 checks T0 and T1 before taking the station lock and reuses whole-tier passes from any worktree on saga
for the exact clean commit. It runs missing tiers in order, T0 locally and T1 remotely with a local station-table
check, so only T0 takes saga's test slot.

Choice 6 then runs `--fresh` Gangleri, `--fresh` Har (section 1; each runs T2 on its own
station), T2 on both stations (section 2), T3 (section 4), the ALE leg (section 4a), the station runs itself
("Choice 6: the station runs itself"), RLSU (docs/ale3g.md, "The choice 6 RLSU step") and the voice step (Alex,
2026-12-04: "Run 5 and 6 first"). It stops at
the first step that is not 0 and exits with that step's code. Whatever happens, its last steps turn ALE answers and
the standing grants off on both stations (Alex, 2026-11-30: "The station is never left answering calls after a test"). Its log ends with each
step and its exit, or `not run`. The stations are updated from saga's main before the round trip. It asks nothing
(ROADMAP 4.1 rule 13, "No user gates"): a precondition that is not met is a non-zero exit with the reason.

Choice 9 is the ALE leg alone, then EMCON, ALE answers and the standing grants off on both stations.

The off step sends `standing_off` (mode `ale`) through each station's core, then reads that core's `steps`
ALE ANSWER row back. While grants remain, it polls every quarter second for up to five seconds per station
to allow the controller to refresh its grant list. It prints `ALE answers OFF` when the row reads false and
no service remains granted. A non-applicable row counts as off. A partial grant still permits answers even
though the row reads false. If any grant remains, the step prints `<station>: ALE answers still granted after
standing_off`. Both a persistent grant and an unconfirmed readback fail the step and the run.

## First send on the real kiosk (row 3.3)

**Never queue first-send-live.** Choice 6, mode-matrix and daily skip it. The harness and named
step chains refuse it. On an encrypted station, reboot needs a person at the host to enter the
disk passphrase. Only that person enters it at the disk prompt. Agents never hold, store or send it.

1. Before a test reboot, run `python3 -I tools/first_send_live.py --check-disk gangleri` on Saga
   (use `har` for Har). This reads the root device and its parents on the station. Har uses LUKS.
   Check Gangleri each time too. If the check fails, stop.
2. Arrange an attended reboot. Leave the kiosk on its initial MAIN screen in OPERATE.
3. In an interactive terminal on Saga run `scripts/test-menu.sh first-send-live --station gangleri`
   or `scripts/test-menu.sh first-send-live --station har` alone. Neither command reboots a station.

[Row 3.3](appliance-ready-done-when.md) calls for “A run on the real kiosk from power-on”.
The [keyboard test](../apps/gale-web/e2e/first-send.spec.ts) starts at boot MAIN. The step requires
`boot_age_s` strictly below 300 seconds. On encrypted roots it counts from systemd activation of the
root mount (`-.mount`) after unlock, excluding the passphrase wait. On plain roots it uses kernel
uptime. Restarting the kiosk or core cannot restart the clock. Both services must be active.

## 0. Before you start

- No test is running. `--fresh` refuses while `gale-roundtrip` or `gale-roundtrip-preflight` is running on
  either station. A `--fresh` run during a T3 stops a core mid-test.
- Both radios are on their dummy loads.

## 1. Set both stations up from blank (saga)

```
cd SAGA-CHECKOUT
scripts/deploy_station.sh --fresh --host gangleri
scripts/deploy_station.sh --fresh --host har
```

- Run Gangleri first and Har second.
- Each run backs up the station, sets it up from the setup files, and deploys. It deploys the greybeard-ale
  commit `SAGA-CHECKOUT` is at, and the core at saga's `feat/appliance-core`, built on the station. Then it
  confirms the DUMMY LOAD and runs T2 on that station alone. Alex ruled this on 2026-11-30.
- The setup files are the master on saga, `~/.local/share/greybeard-ale/station-bare-files/`. `MINIMAL.md`
  there names each one. Use `--bare-from DIR` for another folder.
- `--dry-run` only reads, and says what a run would do.

| Exit | Meaning |
|---|---|
| 0 | Set up, records held, T2 passed on this station |
| 1 | A step failed after a change, the station records were breached (`RECORDS BREACH`), or T2 failed. Read the log |
| 2 | Refused: nothing was changed. The log's REFUSED line says why |
| 3 | T2 could not drive a station (a driver error) |

- Log: `SAGA-CHECKOUT/local/fresh/<station>-<UTC>.log`
- T2 summary: `SAGA-CHECKOUT/local/fresh/<station>-<UTC>-t2/last.txt`
- Backup on the station: `/srv/greybeard-store/greybeard-ale/<station>/core-backups/<UTC>-fresh/`

## 2. T2 on both stations

Once both stations are fresh, and before T3 (choice 6 runs it):

```
cd SAGA-CHECKOUT
python3 -I tools/fresh_station.py t2
```

- Exit 0 pass, 1 fail, 2 refused, 3 a driver error.
- Log: `SAGA-CHECKOUT/local/fresh/both-<UTC>.log`.
- Summary: `SAGA-CHECKOUT/local/fresh/both-<UTC>-t2/last.txt`.

Choice 5 runs the same checks on Gangleri, through its unit:

```
sudo systemctl start gale-roundtrip-preflight      # on Gangleri
cat /var/lib/gale-roundtrip/preflight.txt
```

T2 only reads. After `--fresh` it checks that station alone; here it checks both stations:

- verify (deploy manifest);
- kiosk, core, SIS, live receive and tables;
- identity and book;
- the channel plan holds each worked service's park and send channel;
- the PTT line;
- the DUMMY LOAD.

## 3. DUMMY LOAD timing

- **Both stations:** the confirmation does not expire. It holds until the operator clears it (the clear
  step, typed CLEAR) or the antenna setup changes (ROADMAP 4.1 rule 8; docs/gale-tx.md, "The dummy-load
  interlock"). gale-key holds Gangleri's and gale-rx holds Har's (the 857Draws unit's gate on the Pi).
- A confirmation written before this rule records no antenna setup, so it reads as not confirmed until
  `--fresh` confirms it again.
- **Har's Pi:** a draws-txwav installed before phoenix_nest_mars#6 still refuses a gate file over 1 hour old
  or not written today (UTC) (docs/station-controller.md). Choice 1 of `scripts/test-menu.sh` shows Har's
  DUMMY LOAD as the core reads it.
- `--fresh` confirms both through the kiosk's own step. T3 only reads them.

## 4. T3 (Gangleri)

Choice 6 runs this after sections 1 and 2. By hand, with nothing updated first:

```
sudo systemctl start gale-roundtrip                # on Gangleri; it returns when the run ends
systemctl show -p Result -p ExecMainStatus gale-roundtrip
cat /var/lib/gale-roundtrip/last.txt
```

| Exit (ExecMainStatus) | Meaning |
|---|---|
| 0 | Pass |
| 1 | A step failed |
| 2 | Refused before the trip. "dummy load not confirmed" means section 3 |
| 3 | Driver error or interrupted |

The kiosk's Run test entry starts the same unit.

**Har's order to air.** After the round trip, T3 reads Har's gale-rx `status.last` and records the phase
times of each send the run made through the 857Draws unit (`unit_times`, `docs/station-controller.md`). It
does this inside the run, from the run's own frames, with no extra key. Each send is one phase in the
summary, `Har's order to air`, and it always passes: it measures and gates nothing. Each line is one phase,
in milliseconds from the order:
- the DUMMY LOAD attestation read back from the Pi's marker (gale-rx's `gate_sync`);
- draws-send started;
- PTT on (the Pi's clock);
- draws-send ended, after the mv and draws-txwav order and PTT off;
- the Pi's PTT off against draws-send's end (a negative value means the Pi's clock runs ahead of Har's);
- the Pi's play start, and PTT on to audio, from draws-txwav's tx line (`play_start`, Alex 2026-12-01). With
  the held player it is when the file's first frame reached the DAC. With aplay, the fallback, it is when
  aplay was started, and the line says which. A draws-txwav from before the stamp gives none, and the line
  says so;
- the total, order to PTT on and order to audio start;
- what is not logged: the end of draws-send's copy. The Pi's `PTT_LEAD_MS` is about 100 ms (Alex,
  2026-12-01, `docs/station-controller.md`, "ALE on a radio head: the timing"). `--fresh har` sets it in the
  Pi's own `/etc/draws-station/station.env` (`docs/deploy-station.md`, "The DRAWS Pi").

Har's ALE answer frames go in the same phase, one line each, with the same phases in milliseconds from the order,
and PTT on to audio when the tx line carries the play start.
They are read from Har's `status.ale.last`, where each answer carries its frame's `unit_times`. Choice 6 runs the
ALE leg after T3, so T3 shows no answer frame from that run. It then says so, and shows the newest answer frame
Har still holds, marked `before this run`.

The lines go to `last.txt` and the choice 6 menu log.

## 4a. The ALE leg

`tools/ale_leg.py`, run by choice 6 after T3 and by choice 9. Gangleri calls Har by 2G ALE, into the dummy loads
(`docs/station-controller.md`, "ALE link control"). The leg is a walk. Alex, 2026-11-30: *"The ALE leg is a walk,
the same way --fresh walks SETTINGS > STEPS > DUMMY LOAD: the walk drives the gale-web kiosk keys to grant ALE
ANSWER in STEPS, place the ALE call from the screen, and read the result from the screen text. No direct API or
socket calls for the act under test; API reads only where a walk step checks what the screen showed."*

Every act is a key on a station's kiosk, through its walk relay as T3 keys it, and every result is read from the
screen's text. The core's `steps` and `ale_calls` are read only to confirm what a screen showed. gale-rx's control
socket is not forwarded. A failure names its reason; a tunnel that does not come up names ssh's last stderr line.
A step that fails writes the screen text the walk last read, masked, to `local/ale-leg/<run>/<station>/screen-<step>.txt`
and names that file in its FAIL line.
Every address is masked.

1. Each station's kiosk, SETTINGS (F8, F10, x from MAIN): its `ALE answers: ON|off` line. SETTINGS shows the line
   only where the controller's ALE ANSWER row applies. Where it shows none and `steps` confirms the row does not
   apply, the leg is `not run: <station>: <the row's reason>` for each such station, nothing is granted, and the
   menu counts it as 0. `--fresh` builds ale-link on both stations and sets `ale-link` in each `gale-rx.conf`
   (`docs/deploy-station.md`, "The map"), so Gangleri's row applies. Har's applies when `--fresh` has also set
   `draws-ssh-hold = yes` there: the 857Draws unit answers over the held-open ssh connection (`docs/station-controller.md`, "The called station's answer on a radio head"). Without them the
   leg reads `not run: har: ...` with the row's reason.
2. Har's ALE ANSWER, granted in STEPS as `--fresh` walks DUMMY LOAD: Har's kiosk, SETTINGS > STEPS (`p`), the ALE
   ANSWER row (Home, ArrowDown), Enter, the controller's question, the typed answer `ALE ANSWER` and Enter, then
   y. The screen's line must say `done`, the row must read `granted`, and `steps` must confirm it. Where step 1
   read `ON` (`--fresh` granted it), nothing is pressed.
3. Gangleri's kiosk places the ALE call to Har's address: SETTINGS > BOOK (`b`), Har's row, `l`, the question
   `Place an ALE call to <address>?`, then y. The core sends the controller an operator claim with `to`, keyed
   through gale-key under the operator's control, never under the `ale` grant. BOOK's line for the call is read
   until it is `linked` (pass) or `failed` (fail, with the screen's why, for example `no response`).
   The linked line shows where Har's reply started, beside Twr and the most it can read early: `reply started
   <N> ms after the call (Twr <M> ms; reads early by at most <E> ms; measured late: ...; not counted: ...)`.
   Gangleri's ale-link measures it from Har's first reply word as decoded, less that word's length on the air and
   the decoder lag the code knows, after the call's end as gale-key's player gave it (`docs/ale-link.md`, "The
   reply's start"). `measured late` lists the late terms Gangleri's controller measured, each with its value L:
   the call's player start-up to its sound card's start, and the receive path from its capture to ale-link. It
   is absent when neither was measured.
   The next line passes only when N, less every L, plus E is within Twr, and names each L and E. A term that is
   not measured is never taken off. A start that `may read early, not bounded` is unproven and fails. A line that
   shows no start fails, naming what is missing. The core's `ale_calls` is read only to confirm the value the
   screen showed; a value it does not confirm fails. Each L is then printed as a `MEASURED gangleri:` line. The
   link is ended (step 5) whatever this line says.
4. MAIN on both kiosks, read only, shows the link up (`docs/ale-link.md`, "MAIN's link line"; MIL-STD-188-141B
   A.5.5.3.4, the operator alerted on the link at both ends; JITC Subtest 35): Gangleri's `ALE link up: <Har's
   address> (this station called) on <channel> (<service>) since <time>`, and Har's `ALE link up: <Gangleri's
   address> (it called this station) ...`. `ale_calls` is read only to confirm each one's link, channel and service.
   Then Har's kiosk, BOOK, read only: it shows `Linked to <Gangleri's address> (it called this station)`. Har's line
   for the call it answered shows the answer phase by phase (`docs/ale-link.md`, "The answer's timing"): ale-link's
   answer frame after Har decoded the call's end, the order, draws-send's start, and the Pi's PTT on (on the
   Pi's clock), each after the phase before it. The answer reads no DUMMY LOAD attestation back (Alex,
   2026-12-01: *"Drop the DUMMY LOAD Attestetion READBACK and see if that works. Its a gimic anyway"*); the ALE
   ANSWER grant still does. Then the sum, from the call's
   decoded end to PTT on, and the receive path's least lag to Har's ale-link (on the Pi's clock against Har's).
   The leg prints each one as a `MEASURED har:` line. These lines never gate: they never change the exit code.
   A Har whose BOOK shows no timing prints one line saying so.
5. Gangleri's kiosk ends the link: BOOK, `r`, the question, then y. The station keys its TWAS.
6. MAIN on both kiosks, read only, shows the link ended (A.5.5.3.5): `ALE link ended: <peer> (<who called>) on
   <channel> (<service>) at <time>: <why>`, and `ale_calls` confirms each end. Har's end waits up to 45 s, past
   Twa, in case Har missed the TWAS and its own Twa ends the link.

**The way round, since 2026-12-01.** Alex: *"make the test go the other way today"*. The menu runs the leg with
`--caller har --called gangleri --scanning` (`GALE_ALE_CALLER`, `GALE_ALE_CALLED` and `GALE_ALE_SCANNING` still set
it). So in the steps above Har is the caller and Gangleri the called station: Gangleri's ALE ANSWER is granted in
its STEPS, Har's kiosk places the call from BOOK through the 857Draws unit, and the call opens with a scanning call
that covers Gangleri's scan cycle (`docs/station-controller.md`, "A call heard on the scanner"). Gangleri's RSP2
hears the call, the controller moves the FT-897D to its channel, and the FT-897D answers. With `--scanning`:

2b. Gangleri's station controller, read only (Alex, 2026-12-01: station reads are allowed): its scan plan's
    automatic-control channels and the FT-897D's park. Har calls on the first of those that is not the park, so
    the cue must move the FT-897D (Alex, 2026-12-01: "BOOK picks the channel"). Har's BOOK `l` opens the pick of
    channel, and the walk picks that row; without `--scanning` it takes the first row, the radio's channel as now.
    A scanner whose `scan_status` state is not `scan` (a WWV block, say) fails here, naming the state, and nothing
    is called. `--fresh` has already made sure it scans; this is the second guard, one read, no wait.

**Traffic on the link, the end, and the end key, since 2026-12-01.** Alex: *"once linked, send traffic over the
link (a short message), then end it. That's what a real MARS link does, and the traffic keeps Twa reset. Have the
leg run every check to the end instead of returning at the first failure. Test the kiosk end key on its own,
outside the timed window."* After step 3 the leg checks the live alerts (4) before releasing traffic (3t).
The reply check, both MAIN reads and the called station’s BOOK share 15 seconds from the caller’s BOOK result.
If that budget expires the proof fails and the runner gets the relays. This reserves time for MSG-COMPOSE
within the typical 30-second Twa (MIL-STD-188-141B Appendix A, Table A-XV, A.5.5.2.4 and A.5.5.3.4).
The controller still terminates an idle link under A.5.5.3.5.2.

3t. The message on the link. Har's kiosk sends one message to Gangleri from MSG-COMPOSE (Ctrl+Enter, y), Gangleri's
    MSG-INBOX shows it, Gangleri opens it and sends its receipt (K, y), and Har's MSG-OUTBOX shows the receipt. It is
    the round trip T1 and T3 walk (`e2e-roundtrip/roundtrip.ts`), one way, through both kiosks' relays, with the env
    T3's `t3_env` builds (`roundtrip.spec.ts`, "ALE leg: the caller sends to the called station on the link"). Its
    Playwright run starts before the call and waits for the leg's go file; it touches no relay until BOOK shows the
    call linked, and the leg touches no kiosk until it ends. Each round-trip step is a `PASS` or `FAIL` line, then a
    `MEASURED` line for how long it took. Where saga's checkout has no `apps/gale-web/node_modules`, the leg runs
    `npm ci` there first, as T0 does.
4.  MAIN on both stations shows the link up, and Gangleri's BOOK shows `Linked to <Har>` with the answer's phases,
    as above. A `MEASURED` line says how long those reads took.
5.  Har's BOOK `r`, y. Where the link has already ended on Twa (30 s with no traffic, MIL-STD-188-141B
    A.5.5.3.5.2), that is a valid 141B end (Alex, 2026-12-01): BOOK says nothing to end, and Har's `ale_calls`
    reads the call `ended`, why `no activity for Twa` (or ended by Gangleri's TWAS, where Gangleri's `ale_calls`
    reads its own end as Twa's). The line says so and passes. Anything else fails.
6.  MAIN on both stations shows the link ended. This also waits for Gangleri to be free for the next call.
6b. The link past the old bound. Alex, 2026-12-01: *"Remove the hard limit that cuts an ALE link at about 110 s. A
    link should stay up as long as traffic is flowing, and end only on Twa idle or an end key, per 141B."* Har's
    kiosk places a third call the same way, on the same channel. Once BOOK shows it linked, Har sends Gangleri a
    short message from MSG-COMPOSE and Gangleri receipts it from its screens, strictly alternating, as an ARQ
    exchange does: Har sends its next message only once Gangleri's receipt for the last one is in at Har, or the
    exchange is known lost (the message not in at Gangleri 10 s after it went out, Gangleri's receipt in a final
    state, or its receipt out 8 s and not in at Har), or 25 s after the message went out, whichever comes first
    (`roundtrip.spec.ts`, "ALE leg: traffic keeps the link up past the old bound"; `roundtrip.ts` `keepLink`). One
    station keys at a time. Each message starts from a fresh COMPOSE: Har's kiosk goes to OUTBOX after each send,
    since COMPOSE puts the cursor in To only when it opens. Each receipt is made from the MSG-VIEW of its own message,
    and a step that fails saves both kiosks' screens, as the round trip's do. The exchanges go on for 130 s, the last
    one finishing past it; at once after it the test lets the kiosks go, so `r` follows the last frame with no idle
    wait, and it reads each station's core on until `r`. A frame goes on the link at each station about every 12 to
    15 s (its own key or one it heard, and either starts Twa over, MIL-STD-188-141B A.5.5.3.5.2, "sent or received"),
    so the worst gap is expected under 20 s, and under Twa (30 s) with one exchange lost.
    Har's `ale_calls`, read only, must read the call still `linked`, at least 120 s after BOOK showed it: the
    controller used to cut a link 10 s before its claim's 120 s. Har's BOOK `r`, y then ends it at once with its
    TWAS. A link Twa ended first fails here. Then one `PASS` line says how many messages went and were receipted, a
    `FAIL` line names any step that failed (a lost exchange is a `FAIL`, and the next goes on; a `FAIL` line then
    lists which were receipted and which not). Per station, the air (issue #92): a `MEASURED` line gives the longest
    time with nothing on the air there, from the link up to `r`, or to the first end in its `status.arq.ale_ends`
    after the link up when that was stamped before `r` (issue #94: quiet after the link has ended is not the link's;
    the line then says "to its end, before r"), read from its controller's `status.arq`: its own
    keys (each from its key's end less its air time to its end) and each burst it heard (its carrier, by sample time,
    to its hand-over). A `PASS` line says it stayed under Twa (30 s) while the link held, and a `FAIL` line says it
    reached Twa, or could not be read. Then, apart, a `MEASURED` line gives the core's message states' longest gap,
    named as what it is: each core is read every second, and a message with ARQ reads sent when its node confirms
    delivery, so this is never air time (choice 6 on 2026-12-02 read 33 s there against 8.2 s on the air). A row in a
    final state is noted and named in the last step's `FAIL`, and never stops the reading. MAIN on both stations then
    shows it ended, as 6.
    **Open, not fixed by this:** two stations ordering their keys within their order-to-audio start-up (0.3 to
    0.5 s) both read the channel clear and key over each other. Choice 6 on 2026-12-01 showed it: Gangleri's receipt
    and Har's message 10 were ordered 0.09 s apart. Listen before transmit cannot close a window shorter than that
    start-up. The alternation avoids the case in this test; it does not fix it, and the ARQ above the link must
    recover from it next.
    Keys: an exchange takes about 25 to 30 s, so about 5 or 6 messages: Har keys about 9 (the call, the
    acknowledgment, the messages, the TWAS) and Gangleri about 7 (the answer and the receipts). With 3t and the
    end-key call, the leg keys about 16 from Har and 10 from Gangleri.
6c. A message by STANAG 5066 ARQ on the link. Alex, 2026-12-01: ARQ goes through MIL-STD-188-110D Appendix A in
    both directions, and the resend is proven deterministically: the receiver drops the 3rd data frame of the first
    message after demodulation and before 5066. Set `T6_ARQ_MODE=600L` for choice 6, or pass `--arq-mode 600L`
    to `tools/ale_leg.py`. Before each ARQ call the leg sets the fixed transmit mode on both controllers and
    verifies `status.arq.tx_mode`. It includes the selected mode in its verdicts and measurements and clears
    the request override on both controllers on exit. With no selection the leg leaves the node's transmit
    mode alone. The 5066 modes are 75, 150, 300, 600, 1200 and 2400 bps, each with S or L interleaving. In order:
    - Both controllers' `status.arq.refused`, read only: nothing refused at either station since 6b's `r` (issue
      #90: a BREAK or a frame of the old link, refused once its ALE link was gone). Each is a `PASS` or `FAIL` line.
    - Both controllers' `status.arq`, read only: the 5066 node ready, its air the radio (`s5066-air radio`, the
      Appendix A transmitter) and ready. Not so fails, and the case still runs.
    - Gangleri's test drop set to `data3` on its gale-rx control socket (`arq_test_drop`), and read back from its
      `status.arq.test_drop`. A drop refused fails, and no call is placed for this case.
    - Har's kiosk places a fourth call the same way, on the same channel. Once BOOK shows it linked, the walk
      (`roundtrip.spec.ts`, "ALE leg: a message by ARQ on the link"; `roundtrip.ts` `arqTrip`), through both
      kiosks' relays, each step a `PASS` or `FAIL` line:
      - Har sends from MSG-COMPOSE a text of 539 characters (`ARQ_REMARKS`), at least 3 data frames of the node's
        200 bytes at 600S, and Har's MSG-VIEW, EVENTS, shows `goes with ARQ`.
      - Gangleri's MSG-INBOX shows it, and its MSG-VIEW, TEXT, holds the text whole and in order (spaces and line
        ends aside).
      - Gangleri receipts it at once (K, y), so the link never idles toward Twa (30 s) while a screen is read.
      - Har's MSG-VIEW, EVENTS, shows `5066 ARQ confirmed the link transfer`: the node's confirm of the next-hop
        transfer only; delivery is proved by the receipt below. MSG-VIEW reads the message once, on opening, so the walk opens it again until the line shows.
      - Gangleri's MSG-VIEW of the receipt, EVENTS, shows the same confirm for the receipt, and Har's
        MSG-OUTBOX shows the receipt, which proves delivery.
      Each wait is capped at 60 s and fails at once on a final state.
    - Har's BOOK `r`, y ends the link. Its controller sends PHYSICAL LINK BREAK (reason 1) first, and the TWAS
      follows the BREAK CONFIRM or one link wait ("The physical link's life", `docs/station-controller.md`).
    - Alex's resend gate, from both controllers' `status.arq`, read only, each a `PASS` or `FAIL` line:
      - Har keyed at least 3 data frames.
      - Gangleri's drop took exactly one, the message's 3rd.
      - Har's node resent it (`status.arq.resent`).
      - Gangleri heard it twice: dropped by the test drop, then to the node.
      - Every data frame reached Gangleri's node. The node puts them in order; a frame after the dropped one comes
        first, as ARQ allows.
      - Har's request confirmed `delivered`, and Gangleri's receipt's too.
      - Choice 6 checks the ALE response start against configured Twr, or configured Twr plus tune time (Twrt)
        when there is a scanning call. It checks the linked exchange on the caller and the call's live handoff on
        the called controller. After the first leg, it runs another ARQ exchange with caller and called reversed.
        The reverse exchange runs the same steps and gate as the first: the received text, the protocol ACK, the
        called station's receipt (K, y) back by ARQ and confirmed `delivered`, and the caller's outbox showing it.
      - In each ARQ exchange, for the message's data and then the receipt's, choice 6 matches the transmitted
        data D_PDU and the positive ACK to their live controller records. The ACK must start after the data's
        advertised EOT and within the sending node's configured ACK wait. An ACK timeout can account only for the deliberately dropped frame. Missing evidence
        fails the step. The log reports both timing margins and burst-end-to-controller latency for ALE and 5066.
      - On the local bench, every `python3 tools/agent_walk.py t1` exercises these checks in its reply-windows
        stand, using simulated audio between the real Appendix A transmitters, live decoders, ALE and 5066
        controllers. The ALE check uses the timer reported for the call the service's scan plan configured.
        `t1 --use-running` cannot run that stand, so it records it as a failed step and exits 1.
    - `MEASURED` lines, which never gate:
      - CAS-1's set-up (PHYSICAL LINK REQUEST to its FULL RESET ACK), broken down burst by burst from both
        controllers' `status.arq` (below, "CAS-1's set-up"), and one line per burst.
      - Each station's turnarounds on this link, its key's end to the far burst's carrier by sample time, against
        the configured ACK wait (`docs/station-controller.md`, "The radio path's turnaround").
      - The resend's wait, from the frame's first hand-over and from that key's end; each confirm's latency; and the
        ARQ transmissions each station keyed on this link, from its up to its `r`.
    - MAIN on both stations shows it ended, as 6.
    - Gangleri's test drop cleared (`arq_test_drop` with an empty spec) and read back cleared, whatever happened
      before, even when the call did not link. A drop left set fails the leg loudly: T2 fails a deploy with it on.
    Keys: the CAS-1 set-up and break, the data and its resend, the ACKs and the receipt, about 6 to 8 from each
    station, and the call and the TWAS from Har.
7.  The end key on its own. First, both controllers' `status.arq.refused`, read only: nothing refused since 6c's `r`,
    each a `PASS` or `FAIL` line, as at 6c's start. Har's kiosk places a fifth call the same way, on the same
    channel. The moment BOOK
    shows it linked, Har's BOOK `r`, y ends it, with no read in between, so the end never waits on a screen read.
    That costs Har about three more keys (the call and the TWAS). A link
    that is not up to end fails.

After that, every check runs, whatever came before:

8a. Gangleri's kiosk, MAIN, read only (home first: Escape, F10, F8 only): the frame shows `Incoming`, the call to
    this station heard on its scanner. It holds 60 s, so this read comes first after the end key's call. The line
    says whether the caller's address shows too. No `Incoming` fails.
8b. MAIN on both stations shows the end key's link ended.
8c. Gangleri's `status.scan_cue`: the cue followed on the picked channel, and the answer went out on it (the
    FT-897D moved from its park). No cue there fails. `MEASURED` lines give the cue's latency (the first
    scanning-call word heard to the retune ordered) and the tune's finish, after that word, against Tsc.
8d. Each station's controller, read only (`status.ale.rx_level`): how far over its noise floor each ALE frame
    from the other station read in this leg, as its ale-link's level detector compares them (`docs/ale-link.md`,
    "Listen before transmit and the floor"), at the radios' settings as they are now. A `MEASURED` line per
    station gives the least and the median, and how long a burst at the least reads busy before the floor's rise
    (0.5 dB a second) reads it clear. A frame under the busy threshold (4 dB) fails, named as what it means: that
    station reads the channel clear under the other's bursts, and its modem can key over them (MIL-STD-188-141B
    A.5.4.7). No frame measured fails too. The other's 110A comes from the same radio; whether at the same level
    as its ALE is not measured.
8e. Each station's controller, read only (`status.arq.tx` and `status.ale.key_leads`): the PTT lead of every key in
    the leg that told it, the audio's start less PTT on. A `MEASURED` line per station gives the keys, the least,
    the median, the most and the setting. The leg fails when a station's median lies more than 8 ms off its setting,
    when its keys do not report one setting, or when no key told its lead (below, "The PTT lead").

Every check after the call prints its line, and a failure stops none of them. A call that does not link fails, and
so do the checks that need it (the message, the link-up reads and the end); the later calls, `Incoming`, MAIN's
end and `scan_cue` still run. Steps 1 to 2b come before anything goes on the air, and still stop the leg at their
first failure. The exit is 1 when any check failed.

A run shows, per station: Har's BOOK `linked` on the picked channel with the reply's start and its verdict, the
message's round-trip steps, MAIN's link lines up and ended on both, Gangleri's BOOK `Linked to <Har> (it called
this station)` with the answer's phases, Har's BOOK `ended` (or the Twa end), the link past the old bound (its rounds,
`linked` past 120 s, and `r`), the message by ARQ (the walk's steps, the resend gate, the `MEASURED` lines, and the
drop cleared), the end key's call and its `ended`,
Gangleri's MAIN `Incoming`, the cue's check and its two `MEASURED` lines, each station's level of the other's
frames with its `MEASURED` line, and each station's PTT lead with its `MEASURED` line. Keys go only into the dummy
loads.

**The PTT lead** (8e; Alex, 2026-12-02: "gate it in choice 6: fail when the median lead is off the setting by more
than a tolerance you derive from the 141B and 5066 timing budgets. Fix the cause; don't widen the tolerance to
pass"). The lead is the time from PTT on to the first audio frame at the sound card. Each keyer is set to one:

- Har: the Pi's `PTT_LEAD_MS`, 100 ms (`--fresh har` sets it). draws-txplay starts the file that long after
  draws-txwav's GO, counted on the device's own queue. draws-txwav's tx line gives `ptt_on`, stamped once
  `draws-ptt on` has returned with the PTT line up; `ptt_order`, stamped before it asked; `play_start`; and
  `lead_ms`, the setting.
- Gangleri: gale-key's `PTT_SETTLE_S`, 50 ms. gale-key stamps `ptt_on` once the PTT line reads back high, and starts
  the player 50 ms after that stamp. Its reply gives `ptt_on` and `lead_set_ms`, and the audio's start is its
  player's start plus the player's start-up to the card's start (`start_up_s`), when it read that.

The controller puts each key's lead on `status.arq.tx` (ARQ) and `status.ale.key_leads` (ALE frames).

The tolerance is 8 ms, either way, on each station's median. A lead E off its setting moves every burst E from where
the station meant it, so the tolerance is the tightest budget E eats into:

- 141B, Twr. Twr = 10 Tw = 1306.7 ms (`docs/ale-link.md`). ale-link announces Har's answer frame at the word phase,
  802 ms after the call's decoded end, and Har decodes that end about 105 ms late. That leaves about
  1306.7 - 802 - 105 = 400 ms from the order to the audio (`docs/station-controller.md`, "ALE on a radio head: the
  timing"). Choice 6 of 2026-12-02 measured Har's ALE frames at a median of 363 ms from the order to the audio, so
  37 ms spare at the median. E must stay well under 37 ms.
- 141B, the word phase. Alex holds the answer on the received word phase (2026-12-01, Trwp). One tone is
  Ttone = 8 ms (Table A-XV), so an E under 8 ms keeps every tone inside its own symbol period.
- 5066, the ACK wait. 9000 ms less the longest turnaround measured (2699 ms, choice 6 of 2026-12-02) leaves 6301 ms.
  A lead off by tens of ms is under 1 % of that, so 5066 sets no tighter bound.

So the tolerance is 8 ms, one 141B tone period. The keys' jitter was ±1 ms at both stations in that run.

What it found (choice 6, 2026-12-02): Har's keys read 113 to 115 ms against 100. The extra 14 ms was draws-ptt's
own run, timed on the Pi: bash, `station.env`, flock and `pinctrl`. The PTT line goes up only at the end of that
run, and the old `ptt_on` was stamped before it, so the radio was keyed about 100 ms before the audio. T3's plain
sends read 209 to 214 ms. Those add draws-ptt's second run of the DUMMY LOAD attestation check, 101 to 103 ms on
the Pi, which an ordinary send keeps (Alex, 2026-12-01). The stamp now follows `draws-ptt on`, so all of that lies
before `ptt_on`, and none of it counts in the lead. Gangleri read 53 to 55 ms, plus about 2 ms of player start-up,
against 50. gale-key started its 50 ms wait only after the key-up line's write and fsync. It now waits to a
deadline counted from `ptt_on`.

**CAS-1's set-up** (6c's `MEASURED` line). Each of the four bursts runs from the far station's delivery of the one
before to its own delivery to the far node. The first runs from its own hand to the air. Each burst is made of:

- the node's rx_guard (1500 ms) before it is passed to the air;
- the build and the controller's checks, up to the order;
- the order to PTT on;
- the PTT lead;
- the 200 ms of silence that opens every Appendix A transmission;
- the 600S preamble (600 ms);
- 0.6 s per interleaver block. A block carries 45 bytes, and a burst carries its bytes, the 32-bit EOM and the
  144-bit flush;
- the modem's 5 ms filter tail;
- the signal's end to the far node. The far receiver hands the burst over at NO CARRIER, m110_lan's `--rx-gap`
  (500 ms) after the signal ends.

Choice 6 of 2026-12-02 accounted for all 15378 ms:

| Part | ms |
|---|---|
| On the air: 4 x 600 preamble, 2+2+1+1 blocks x 600, 20 of tails | 6020 |
| Silence, 4 x 200 | 800 |
| rx_guard, 3 x 1502 | 4506 |
| End of burst and hand-over to the node | 2169 |
| Key order to audio: 951 to PTT on, 337 PTT on to audio | 1288 |
| Build and checks to the order | 595 |
| **Total** | **15378** |

There was no retry, no extra exchange and no core hold. Cross-station terms carry the two clocks' offset (about
20 ms).

Two T1 runs on one host take turns: `agent_walk.py t1` holds an exclusive flock on `~/.local/state/greybeard-ale/t1-ports.lock` from stand-up to teardown (not the build) and says when it waits.

**T1's ALE case and the link past the old bound.** The stand's controllers run with `claim-max-s` 30
(`tests/rt_stand.py` `CLAIM_MAX_S`), so the message on the stand's link keeps it up past its claims' `hold_s`
within the case's own time. T1 checks that the link was up longer than that at B's `r`, and that neither controller
released a claim for `hold_s` on the way.

**T1's ARQ case and the physical link's life** (issues #90, #91; `tools/agent_walk.py` `run_arq_case`). On the
stand's two gale-rx and their nodes, with the stand's ACK wait (3 s), after the forced drop, the lost ACKs, the
repeated losses and the third station:

- *The end key (r)*, with a message under way: the caller keys at most one PHYSICAL LINK BREAK, the called station
  only its answers under `ale`, and neither station keys anything after its own ALE end.
- *Twa*: a message, then nothing; Twa ends the link at both stations, and no BREAK goes on the air.
- *The far TWAS*: the called station drops the end key's BREAK (`break1`), and the caller's TWAS goes one link wait
  after it.
- In each, both nodes are idle within 1 s of their own ALE end, and nothing is refused.
- *A new link after an end*: its first frame is a new PHYSICAL LINK REQUEST, nothing is refused, and no turnaround
  reaches back across the end or past the ACK wait.

**T1's LQA case** (#147; `tools/agent_walk.py` `run_lqa_case`, after the ARQ case; `t1 --lqa` runs it alone). The
controller stand's controllers run with `ale-lqa-poll = yes` and `ale-lqa-max-age-s` set (`tests/rt_stand.py`
`LQA_STAND`). The called station is parked where the caller calls: A's park is moved between P, the service's park
channel, and X, the first other channel of the service where an answer may key, by its service table and a
controller restart. The stand's air adds noise to every burst on P (`tests/rt_air.py` `--noise-file`) and leaves X
clean. Every act is a key on a station's page, BOOK `l` with the pick and `y`:

- Both cores advertise polling and choice by LQA, and ALE ANSWER is granted on both stations.
- A polls B on P. The question says the call measures and ends. BOOK's line is the poll's (`ale.call-polled`, by
  the element's tag) on P, and the measurement it shows both ways (`ale.lqa`) is A's stored LQA for B on P.
  `ale_calls` reads it polled on P. A's LQA store holds B on P, and B's holds A on P, each measured both ways.
  Each later poll checks the same of the caller's BOOK and store.
- A is parked on X, and B polls A on X. Both stores hold the other on X.
- A is parked on P, and B polls A on P again, so B's newest measurement is P's. B's store ranks X above P
  (141B A.5.4.5.1).
- A is parked on X, and B calls A with the pick's best channel by LQA. The pick offers that row and a poll on each
  named channel, and no poll on the radio's channel as now or on the best channel by LQA. Beside P and X it shows
  the LQA B's controller held for A there before the call (`ale.lqa`, by each cell's tag). The question names X
  with the ranked line, X ranks best in B's store, and X is not B's send channel. The call links on X on BOOK and
  in `ale_calls`, and B ends it with `r`.

The LQA store is read from each controller's `status.ale.lqa`, and the call from `ale_calls`; both reads only
confirm. At the end the air is quiet, and A parks on P again.

**T1 does not cover scanning yet.** T1's ALE case runs on the stand: two stations of the real modules with only
the air faked (ROADMAP 4.1 rule 2). The stand has no scanner, and a fake scanner is not allowed under that rule.
So T1 shows the call and the link with the called station parked on the channel, not the scanning call heard on
a scan. The real ale-scan on the stand, fed live IQ from the stand's air, is its own item, queued after this one.

| Exit | Meaning |
|---|---|
| 0 | Pass |
| 1 | A step failed |
| 2 | Refused before anything was asked of a station |
| 4 | Not run: a station's ALE ANSWER row does not apply |

## 5. Reading the summary

- **`last.txt`** (at most 40 lines): read this first.
  - The first line is `PASS` or `FAIL`, the tier and the run id.
  - The `first failure:` line names the phase, the step and the reason.
  - Then one line per phase and its checks.
  - Then `restore:`, which records each station's services before and after. Nothing is put back.
- **`last.json`**:
  - `result` and `first_failure` (`phase`, `step`, `reason`);
  - `phases[].steps[]`, each with `label`, `result`, `seconds` and `evidence`;
  - `versions.manifest`, each station's manifest id;
  - `logs`, the run's directory.
- **`prev.json`**: the run before.

## 6. On a red

| What | Do |
|---|---|
| `--fresh` 2, "a round trip is running" | Wait for it to end, then run the same command again |
| `--fresh` 2, a setup file named (missing, no place, not the station call, a book or channel row) | Fix that file in the master folder on saga, then run again |
| `--fresh` 2, "the peer's deploy did not bring its record up" | Run `--fresh` on that other station first |
| `--fresh` 2, a station refusal (sudo, store not mounted, core processes, launcher) | Fix the named cause on the station, then run again |
| `--fresh` 1, `FAILED step` | The line names the step and the backup. Nothing was undone or deleted. Fix the cause, then run `--fresh` again; it starts a new backup |
| `--fresh` 1, `RECORDS BREACH <path>` and `FAILED records` in the log | Something else changed that file during the run (a test that was running?). Nothing is deleted or undone. The station records are the one protected thing, so a breach fails the run and T2 is not run. Read the path, then run `--fresh` again |
| `--fresh` 2, a phoenix_nest_mars checkout "not behind saga's feat/appliance-core" | That station's core checkout holds a commit the branch does not. Move it by hand, then run again |
| Menu 2, `refused:` before any choice | The line names it: a changed tracked file, a local commit, another branch, or no fetch. Fix that in `SAGA-CHECKOUT` and run the menu again |
| T2 `manifest` | Run `--fresh` on that station (it deploys) |
| T2 `plan` | A service's park or send channel is missing from the core's plan: check `core-channels.csv` and run `--fresh` |
| T2 `ptt` | The core's PTT line is not gale-key's: check `core-settings.conf` and `gale-key.conf`, then run `--fresh` |
| T2 `dummy` | Run `--fresh` on that station (section 3) |
| T2 `identity` or `book` | Check `identity/` and `book.csv` in the master folder, then run `--fresh` |
| T2 `core`, `sis`, `tables`, `kiosk`, `live110a` | A service is down or refused its tables: read that station's journal for the unit named |
| T3 2 | Section 3, then T3 again |
| T3 1 | Read `first failure:` in `last.txt`, then the core's journal on each station at that time (`journalctl -u appliance-core`) |
| T3 3 | Read `last.json` `first_failure.reason`. Was the run interrupted or a relay busy? |


### Choice 6 SIS delivery check

After the ALE and 5066 link checks, read both kiosks in both directions. Compose
a message using Require 5066 ARQ on the live link. Verify the far inbox shows
the complete text, send its receipt from MSG-VIEW, and verify both outboxes
show Delivered by 5066 ARQ for their respective sends. The original outbox
must also show the receipt. After the link is down, compose with Non-ARQ and
verify the far inbox shows the text and the source outbox shows Sent (SENT),
and that neither the core's row nor the OUTBOX row claims Delivered for 10 s
after it shows Sent. Choice 6 runs these checks as part of the same walk, and the
leg fails a walk that did not run and pass each check by name
(`tools/ale_leg.py`, `SIS_STEP_*`), so a check the spec skips fails the run.
T1's reply-windows stand runs the same checks one way, with the ARQ send after
the link is dropped (#108) failing in MSG-OUTBOX with no plain frame sent.

## Choice 6: link quality, to test on air

Alex, 2026-12-10: *"file the failure as link quality to be tested but not failed until tested on air."* The
Gangleri-Har dummy-load link is thin (#190: Gangleri's FT-897D receive margin fell from about 20 dB to 9-12 dB while its
SDR showed no change). A step on the air that misses because the far end could not decode what was sent prints one line
and does not fail the run:

```
LINK QUALITY (to test on air, #190): har to gangleri: <what missed>: <sender> keyed (<its record>); <receiver>: <what its decoder logged>
```

The rule is one module, `tools/link_quality.py`, and a step uses it only after its own retries (ALE calls are retried
by the standard inside the core; 5066 ARQ retransmits). A miss is link quality only with both of these, read from the
stations and never from the step's own failure:

1. **The sender keyed.** gale-key's last key timestamp (`status.last_key_ns`) rose on the sender, or the sender's
   857Draws unit logged a PTT on for a send of the window (`status.last[].unit_times.ptt_on`). For a payload mode,
   a new `status.last` send marked `keyed` whose SHA-256 prefix uniquely matches the awaited DEC id also proves
   keying.
2. **The receiver had nothing decodable for it.** Its live 110A decoder (`local/live-110a/*/events.jsonl`, with the
   modem's `modem.log` gate line for a rejected burst) delivered fewer bursts than the step sent in the window: a
   quality-gate rejection, a sync with no delivery, or no burst at all. For an ALE call that never linked: the
   called station's controller logged no called-side outcome in `status.ale.last` since the call.

Anything else still fails exactly as before: the sender did not key, the stations cannot be read, a refusal, a wrong
content check, a burst delivered for every send, a crash, a screen step failing. The run's exit does not change for a
logged miss; choice 6 lists every such line, or none, under `== link quality, to test on air (#190)` just before its
steps list. #190 stays open until the on-air test.

The steps that use it, each at its own wait only:

- **T3** (`tools/agent_walk.py`, `t3_link_quality`): `B's inbox shows it` (A's message heard at B) and `A's outbox shows
  the receipt` (B's receipt heard at A), in leg 1 or 2. The line is in `last.txt` and `last.json` (`link_quality`); the
  step, its phase and the Playwright check read as passed, and leg 2 does not run after a leg 1 miss.
- **The voice step** (`tools/voice_leg.py`, `link_misses`): a no-decode (the far core has no decoded clip) of any
  profile, with the evidence; MELPe 2400 either way stays logged on its own (`KNOWN_LINK_FAILS`).
- **Payload modes** (`tools/payload_modes_leg.py`): the wait for the far core's decode of a mode.
- **The station runs itself** (`tools/standing_leg.py`): the message heard at the far core, and the far station's QSL
  heard at the sender's core.
- **ALE, RLSU and LQA calls** (`tools/ale_leg.py`, `tools/rlsu_leg.py`, `tools/lqa_service_leg.py`): a BOOK call that
  ends not linked (the ALE leg's call, its ARQ call, the end key's call, the RLSU call, the LQA poll and the call on
  the LQA-ranked channel, and the LQA by service step's call). Nothing after an unlinked call can run, so the leg
  stops there with exit 0.

Not covered: the ARQ message and its receipt on a link that came up (a miss there still fails; a frame is sent more
than once, so one delivered burst cannot show which was missed), and every miss in a step that did not key.

## Choice 6: the station runs itself

Choice 6 runs `tools/standing_leg.py` after the ALE leg and before the
RLSU and voice steps (Alex, 2026-12-03: "Script both"; 2026-12-04: "Run 5
and 6 first"). It asks nothing, and nobody acts at the far
station. For each direction (Gangleri sends to Har, then back):

1. The far station's service table must list `machine` and `auto_qsl` in
   its `automatic_modes`. The step reads both tables before any grant, and
   a table without them is refused (exit 2).
2. The far kiosk's BBS-SETUP (F8, F10, b) turns Machine mode ON and
   Acknowledge to auto QSL, each with its own save and y. The standing
   grants line and the core's `status.keying` must show both in the
   run's service.
3. The sender's link format to the peer is set to plain, because auto-QSL
   answers only plain traffic.
4. The sending kiosk sends from COMPOSE (Ctrl+Enter, y). The far core must
   hold it in, then key its own QSL under the auto-QSL grant. The receipt
   must reach the sender's core, and its MSG-OUTBOX must show the message
   receipted.
5. Whatever happened, the step turns the grants off, puts the far
   station's BBS settings back as they were, and reads them back. It also
   puts the sender's link format back. Anything not back fails the step.

At the run's end, after ALE answers go off, choice 6 sends `standing_off`
for machine, auto_qsl and routing through each station's core. It then
reads `status.keying` back. A mode still on fails the run, and the
station is named.

Routing over a third station cannot be shown with two stations: the step
does not try it. T1's reply-windows stand runs the same step after its
live reply windows, the sender through a stand-in relay. Both stand
stations run the shipped tables. The step runs one way only, B sends and
A receipts, because B is the stand's radio head, a fake Pi with no
gale-key, and the stand runs the step toward its gale-key station only.
The step names the other way as not run.
`python3 tools/agent_walk.py t1 --standing-routing` still runs the bench
cases the step does not: forwarding by a routing grant, and EMCON clearing
every grant.

## Choice 6: EMCON revokes every grant

Choice 6 runs `tools/emcon_leg.py` after stage 5's step and before the
RLSU step (ROADMAP stage 5's done-when, Alex, 2026-12-04: "EMCON on
revokes every grant, checked by a step of choice 6 that is proved on T1
first"). It asks nothing, and nothing keys. It gives its own grants,
because stage 5's step puts its grants back off. The RLSU step after it
grants ALE answers again itself. On each station in turn, Gangleri then
Har:

1. EMCON must read off. The station must be idle, with nothing queued,
   written, sending or held, so that no grant made here keys anything.
   The modes are the service table's `automatic_modes`. A radio head's
   controller grants machine, auto_qsl and ale, and never routing, so a
   radio head has routing named as not granted.
2. The kiosk grants each mode with its own y: machine mode and auto-QSL
   in BBS-SETUP, routing in BBS-ROUTES (o), and ALE answers in SETTINGS >
   STEPS > ALE ANSWER. Each must be held in the core's `status.keying`,
   at the station controller (the core's `status.keying.grants`)
   and, where fitted, at gale-key's own status.
3. Press F11 once on the station's own kiosk from the current screen
   (#170). Within 30 s, `status.emcon` must read true and
   no grant may be left in the core, at the station controller or at
   gale-key. SETTINGS must read radio silence ON and ALE answers off, and
   BBS-SETUP's standing grants line must read none. The time it took is a
   MEASURED line.
   While EMCON is on, prepare one ALE call to the other station in the
   run's service. Never confirm it. The core must refuse the prepare
   because EMCON is on. Where fitted, gale-key must read unkeyed before
   and after, with the same last key timestamp.
4. Press F11 again. The off question (`act.emcon.off.ask`) must appear
   and `status.emcon` must still read true before answering y. After y,
   `status.emcon` must read false and every grant must still be off in
   the core, at the controller, at gale-key where fitted and on screen.
   Then use SETTINGS e, y once to turn EMCON on and once to turn it off,
   checking the SETTINGS line and `status.emcon` each time.
5. Whatever happened, EMCON goes off, every mode goes off, and machine
   mode, Acknowledge and routing go back as step 1 read them, each read
   back. Anything not back fails the step.

At the run's end, before ALE answers and the standing grants go off,
choice 6 sends `emcon` `N` through each station's core and reads `status`
back. A station still in EMCON fails the run, and is named. The exit trap
runs the same path.

T1 proves the step first: `python3 tools/agent_walk.py t1 --emcon` runs
`station_check` on the controller stand's two pages (the real core,
gale-rx and gale-key; B a radio head on a fake Pi). The reply-windows
stand runs it after its stage 5 step.

## Choice 6: services leave and rejoin the scan

The voice step folds its known 2400 bps leg into the link quality rule above ("Choice 6: link quality, to test on
air"): MELPe 2400 with no decoded clip at the far core, either way, is logged as a `LINK QUALITY (to test on air, #190)`
line on Alex's 2026-12-10 ruling without the stations' evidence, and every other profile's no-decode is logged the same
way only with that evidence. Every other failure and every other leg fails the step as before (docs/gale-voice.md,
"The station voice step").

Choice 6 runs `tools/scan_services_leg.py` after the voice step. It asks nothing, and nothing keys. T3's SETUP turns
services off and never back on, and it checks the park, not the scan. On each station in turn:

1. The station controller's `scan_status`, read only. A station with no scanner is not run, and the step says so.
   The scanner must read state `scan` within 60 s. The step keeps the plan it runs, the services it scans and each
   one's channel count (`service_channels`).
2. The service to move is a scanned service other than the run's, where there is one. With two or more services
   worked, it goes off and then on again. With only one worked, another that its table allows goes on and then off.
   With only one worked and no other table, the step brings in a test service (below), and that service goes on and
   then off.
3. Off, from the kiosk, as T3's SETUP turns a service off (SETTINGS, `s`, its row, Ctrl+Enter, y). Within 60 s the
   scanner must no longer name the service or count its channels, and every other service it scanned must still be
   scanned.
4. On again, the same way. The scanner must name the service with as many channels as before, on the plan it ran
   before the off. Each change has a MEASURED line.
5. Whatever happened, the services worked go back to what step 1 read, and the scanner must run the plan it ran in
   step 1. Anything not back fails the step.

No station checked fails the step. Exit 0 pass, 1 fail, 3 driver error.

### The test service

Alex, 2026-12-07: "All services are templates with different values; tests needing several services use AMARS,
AFMARS, ARS". A station that works one service, with no other table, gets one of these for the check, and loses it
again before the next station is run.

- **Which one.** The first of the template's fixtures (`tests/fixtures/test-services`, written by
  `tests/make_test_services.py`) that the station has no table of. Its plan takes the receiver lines (rate,
  bandwidth, dwell, scan rate) of the plan the station scans, and it must merge with that plan before anything is
  installed.
- **Receive and scan only.** The table is changed before it is sent: `transmit` false, no automatic mode, not a
  Step 0 service, no identity file, and no park channel, so the transceiver is never moved for it. Its scan plan and
  data folders are under `local/scan-services-test` in the station's checkout, never in the store. The step checks on
  saga, and again on the station with the station's own loader, that the table refuses a key on every one of its
  channels as receive only. gale-key is not restarted, so it has no table for the service either.
- **The snapshot.** Before anything changes, the station records the sha256 of every file in its service table
  directory, its channel table directory and `local/scan`, and copies its built scan plans. They go in
  `local/scan-services-test`, and that folder is the marker a later run finds.
- **The install.** The deploy's way: the table and its channel table go into `/etc/greybeard-ale/services` and
  `/etc/greybeard-ale/channels` by `sudo -n install`, root:root 0644. The station's loader must load it with nothing
  newly refused, and the running core's own `--check-services` must pass. If either check fails, the files come
  out and nothing is restarted. Then gale-rx and the core are restarted, and the step waits for both, for the kiosk,
  and for the scanner to read state `scan`. The step does not restart the scanner. The scanner was started without
  the new service, and the product must bring it in when the service is turned on. The controller restarts the
  scanner when it refuses a plan for that reason (`docs/station-controller.md`, "Services on and off"). So the check
  also tests that path.
- **The removal and restore**, whatever happened in the check. The service is turned off on the kiosk if it is on,
  while the core still lists it. Each file the install put in place comes out, but only while it is byte for byte
  what was installed. gale-rx, the core and the scanner (`ale-scan.service`, the station user's own unit) are
  restarted, so that the scanner runs with the station's own services again. The scanner must be back on the plan and
  services it ran before the install, and the services worked as they were. Built plans the test added are taken away, and any it
  pruned are put back from their copies. Then every file is compared with the snapshot. Only when all of them match
  is `local/scan-services-test` removed. Anything that differs fails the step and is named, and the folder stays.
- **A killed run.** TERM, HUP and INT end the step through the removal. A run killed outright leaves the marker
  folder, so choice 6's first step, before the deploys, is `tools/scan_services_leg.py --cleanup`. It takes out a
  test service it finds there, with the same removal and read-back. With nothing left, it only reads. A failure
  stops the run there. The scan step also runs this cleanup itself before it checks any station.

## Choice 6: LQA polling

Set `GALE_LQA_REUSE_S` to a positive number of seconds no greater than either station’s `ale-lqa-max-age-s` to let
this step and the payload walk reuse the stored ranking when both stations have younger two-way measurements on every
automatic-control channel in the called station’s plan. Otherwise the enabled option runs a full sweep, and leaving it
unset preserves the usual polling behavior.

Choice 6 runs `tools/ale_leg.py --lqa` before the LQA-by-service step: the walk T1's LQA case makes on its stand
(`tools/agent_walk.py` `run_lqa_case`), on the stations, into the dummy loads (#147; MIL-STD-188-141B A.5.6.3.4, the
individual LQA poll, and A.5.4.5, the channel chosen by LQA). The caller is `GALE_ALE_CALLER` (Har), the called station
`GALE_ALE_CALLED` (Gangleri), which scans. In order:

1. LQA polling is opt-in. A station whose core does not advertise polling and choice by LQA (`ale_calls`, `ale.lqa_poll`
   and `ale.lqa_select`) gets `ale-lqa-poll = yes` and `ale-lqa-max-age-s = 3600` in its `gale-rx.conf`, and gale-rx is
   restarted; the step takes both lines out again, and restarts gale-rx, when it ends. Nothing else in the file is
   touched.
2. ALE ANSWER is granted on the called station from its kiosk, as the ALE leg grants it. The channel to poll is a channel
   of its scan plan that is not its transceiver's park.
3. The caller's BOOK, `l`, the pick's poll on that channel, `y`. The question says the call measures and ends. BOOK's
   line is the poll's, with the measurement both ways (rx and tx BER and SINAD codes), and it equals the caller's
   controller's stored LQA for the called station on that channel (`status.ale.lqa`). `ale_calls` reads the call polled on
   that channel. The called station's store holds the caller on it, measured both ways.
4. The caller's BOOK, `l`, the pick's best channel by LQA, `y`. The question says the channel was selected from link
   quality measurements and names the stored best; the call links on it, and the caller's controller's stored LQA for the called station on that channel (`status.ale.lqa`)
   is measured both ways and newer than the call, so it holds the call's own rx and tx values (`ale_calls` carries a
   measurement for a poll only). BOOK `r`, `y` ends it.

A station with no ALE link control is "not run" with the core's reason. No address, call or frequency is printed.

## Choice 6: LQA by service

Choice 6 runs `tools/lqa_service_leg.py` last, after the bench key and first on-air step, so the other steps run
whatever it does (Tyr, 2026-12-08). It first takes out a test service an earlier run left on a station. Then, on each
station whose core reads an LQA database of two or more services:

1. Each service's `heard_stations` must say that service, and every station in it must be scored in that service.
2. Every row of the read with no service must be in its own service's read, heard at the same time. A row scored in a
   service with no table now, last heard over 3 h ago, is history and is counted; one heard within 3 h fails.
3. No station may be heard at the same moment in two services: that would be one transmission scored twice.
4. The far station, by its address in the run's service, must be heard in the run's service, and in no other
   service, within 3 h (or since the step's own call, below).

A station whose core lists one service has nothing to keep apart. On the run's scanning station (Gangleri, which the
ALE leg's scanning call reaches), the step makes the second service itself (Alex, 2026-12-07: "tests needing several
services use AMARS, AFMARS, ARS"; the setup can grow with the test):

1. Read only: the scanner scanning, the services worked, and the channel Har calls on, as the ALE leg picks it.
2. A test service (`tools/test_service.py`, the scan step's machinery: the first template fixture whose name sorts
   before the run's service, receive and scan only) is installed through the station's table path. It holds two
   channels of the run's service's own channel table on the station, taken at run time, never the call's channel or
   the park. The merged plan gives a shared dial to the first service by name, so the test service holds those two
   while it is on. The station snapshots its tables, channel tables and scan folder (sha256) first. gale-rx, the core
   and the LQA writer (`ale-lqa`) restart.
3. The test service is turned on from the kiosk where the core did not turn it on. The scanner must name it with its
   two channels, and the call's channel must still be the run's service's.
4. Gangleri's ALE ANSWER is granted from its kiosk as the ALE step grants it (SETTINGS, then STEPS where it reads
   off). With answers off, the controller refuses the scanner's cue and the call goes unanswered. Har then keys one ALE
   call to Gangleri in the run's service, into the dummy loads, and ends it the moment BOOK shows it linked (the ALE
   leg's own walk). After the reads, ALE answers go back off through the core and are read back, when they were off
   before. The test service keys nothing.
5. Once Gangleri's core reads Har in the run's service since the call (up to 180 s), checks 1 to 4 run on the two
   services.
6. Whatever happened: the services worked are set back from the kiosk, the test service is taken out, the readers,
   the scanner and the LQA writer restart, and the tables, channel tables and scan folder must match the snapshot file
   by file. The lent channels go back to the run's service with them.

Har, working one service as well, is not run and says so. No address is printed, only counts, services and channel
labels. No station checked fails the step. Exit 0 pass, 1 fail, 2 refused, 3 driver error.

## Choice 6: the radio front end

Alex, 2026-12-03 (#116): "Read, and set by BC". Choice 6 runs `tools/frontend_leg.py` after T2 on both stations and
before T3, so nothing keys before the radios are set. On each station it asks gale-rx's control socket for `frontend`:
gale-rx reads the radio's EEPROM (the global bytes and the VFO in use's band records), writes with the radio's BC
command only the pairs whose front-end bits differ, with the neighbour byte exactly as read, and reads each written pair
again. A radio that is right is never written. What it sets, the same on both radios (`tools/frontend_set.py`
`FRONT_END`): IPO, ATT and NB as the doc's "Setting the front end" gives them, and AGC on. BE is refused in every form,
BC at any address outside the front end's (0000-0003 among them), and any write while a frame is ordered or keyed or the
radio is in memory mode. It keys and tunes nothing, so it asks for no DUMMY LOAD confirmation. The report
names addresses and counts, never a dial.

Exit 0 pass, 1 fail (a pair still differs after its write: the radio did not take it), 2 refused (a read failed, the
radio is in memory mode or keyed, or gale-rx did not answer: nothing was written), 3 driver error. T2 runs the same read
with no write (`frontend` check of `tools/agent_walk.py`): it fails naming the pairs that differ. gale-rx also sets the
front end at its start, and the tuner protocol (`tools/ldg_tuner_protocol.py`) sets it before anything else and refuses
(exit 2) or fails (exit 1) before it keys. T1 runs the case on the controller stand
(`python3 -I tools/agent_walk.py t1 --frontend`): the simulated FT-897D holds an EEPROM with IPO, ATT and NB wrong; the
case checks the set at start, no write to a right radio, a panel change set again, the neighbour byte kept, a write the
radio does not take (exit 1) and a read that fails (exit 2, nothing written). The radio head's write is tested against a
fake rigctld (`tests/test_frontend_set.py`), since the stand's fake Pi holds no EEPROM.

## Choice 6: word rows carry the channel label

Choice 6 runs `tools/word_label_leg.py` after the scan step. On each station, from its own checkout and read only, it
reads every ALE word row in each service's word log received in the last 3 h and since the scanner first ran the
build it runs now (its unit's first start at or after its `build/ale-scan` was written): rows an earlier build wrote
before this run's deploy are not this run's. Each row must carry `label`, and the label must be one of its service's
channel table labels; ale-scan puts its chan line's label on every word it prints. A station with no row in that time
is not run. The report
gives counts, services, engines and labels, and never a dial. No station checked fails the step. Exit 0 pass, 1 fail,
3 driver error.

## Choice 6: payload modes on the air

Choice 6 runs `tools/payload_modes_leg.py` after the word label step. T1 keys the payload modes on its self-receive
stand only. This step keys them between the two stations, in the service the tables opt in for Step 0, each into
the dummy load:

1. Each station's own checkout reads the service its tables opt in for Step 0 (`keying.step0_bench`, through
   `tools/services.py` `step0_service`). The step names no service. It is refused, exit 2, and nothing keys, when a
   station opts in no service or more than one, the two stations opt in different services, or a table or core lists
   no payload mode for it. The shipped tables opt in one service only.
2. Both stations must be idle.
3. `e2e-roundtrip/payload-air.spec.ts`'s T3 test, through both kiosks' relays, Gangleri to Har and then Har to
   Gangleri. For each selected mode in the requested order, the sender's COMPOSE takes the PLAIN template, the far address, a
   short body carrying the run's tag, and the mode, each by keys. The y question must name the mode, or no y is
   given. The far core must not hold the body's decode before the send. Within 180 s it must hold `DEC-` and the
   sha256 of the body's bytes, with its decode line giving that full sha256 and byte count, and the receiver must report the requested
   waveform and mode. For 110A, the core supplies the reception report. A live decode's row reads `report: none`, waveform
   `110A (assumed)`, until the core has read the controller's status, so the step waits through that state. That is the content check: every byte against the bytes sent. The receive path decodes live (ROADMAP
   §3). It writes `rx_log` lines for a far station's burst, a `decoded` line and then the re-encode check's verdict
   (`docs/rx-events.md`, "What the live path writes"), but those are not this step's check. Neither they, the modem's
   quality nor a recording decoded minutes later stands in for the check. A failure stops that direction.
4. Whatever happened, both kiosks go home. Any of the walk's own messages still waiting to go on the sender are
   cancelled through its kiosk.

The default order is `600S,75S,75L,1200S`. To try 600L, set `T6_PAYLOAD_MODES=600L` for choice 6 or
pass `--modes 600L` to `tools/payload_modes_leg.py`. Use commas to request several modes in order, for
example `T6_PAYLOAD_MODES=600L,300L`. A requested mode must appear in both stations' Step 0 service tables
and in both cores' `services_list` before the payload step can key.

For an Appendix C payload mode such as `C3200L` or an 110D mode such as `D7S`, the harness checks the core's byte count and SHA-256
and looks up that same digest in the receiver controller's `status.heard`. The controller's
entry supplies the waveform and the mode read from the preamble. The core's reception
display needs support for `D<wid><U|S|M|L>` and should use the reported bit rate rather than
interpreting the WID as a bit rate.

The amateur table lists all 31 Appendix C modes after the Appendix D modes.
Choice 6 still defaults to `600S,75S,75L,1200S`. T8 provides receive interop
evidence for 3200L and 3200VL. The local 31-mode transmit and receive check is
a loopback with our own modems.

On saga, preview the queue with `python3 -I tools/mode_table.py pick`.
Run `scripts/test-menu.sh mode-matrix` for the selected payload and 5066 directions,
and `scripts/test-menu.sh mode-steps` for the remaining runnable steps.
Untried Gate rows come first, followed by failures with a relevant build change.
Later rows wait for an empty Gate queue. The preview identifies missing runners.
The [harness guide](harness.md) explains the path checks and deferrals.

The matrix takes the station lock and uses choice 6's preflight, setup through T3
and end steps. Each payload mode runs separately. Step 6c runs the selected 5066
directions. The matrix prints a verdict per direction, including `LINK QUALITY (#190)`
when applicable. A mode failure leaves later modes available. The exit code
preserves the first failure and includes end-step failures.

When there is no eligible work, passed directions repeat as `soak`. Check
`changed` in the run summary for differences. Soak leaves the ledger intact.
The menu pushes the generated results and a summary naming the local log to
`results/<run-id>` on saga. Publication failure returns exit 5.

Setting either `T6_MATRIX_PAYLOAD` or `T6_MATRIX_ARQ` to a nonempty value
overrides the picker for both groups and runs both directions. An unset or empty
companion list means all modes in that group. Use `none` to skip a group or
give a comma-separated list in run order.
Payload modes must appear in the Step 0 service table and 5066 modes in `tools/appa_tx.py`'s `MODES`.
An invalid entry in either list refuses the run with exit 2 before setup.

For example, set `T6_MATRIX_ARQ=none` for payload only or `T6_MATRIX_PAYLOAD=none` for 5066 only.
To run a subset of both groups together, use
`T6_MATRIX_PAYLOAD=D7S,600S T6_MATRIX_ARQ=600L,75S scripts/test-menu.sh mode-matrix`.

Exit 0 pass,
1 fail, 2 refused before anything keyed, 3 driver error.

## Local modem interop recordings

Run the interop audit on 48 kHz mono PCM recordings with Python, NumPy and SciPy.
Build `appc_rx` and `appc_tx` from the repository root and `m110_lan`,
`m110a_rx`, `m110d_rx` and `m110d_tx` from `third_party/m110-modem`.
Point each binary directory at the directory containing the executables.

```sh
MODE_INTEROP_APPC_BIN=/path/to/appc/build \
MODE_INTEROP_MODEM_BIN=/path/to/modem/build/bin \
MODE_INTEROP_APPC_DIR=/path/to/RM6-recordings \
MODE_INTEROP_110D_DIR=/path/to/T5-recordings \
python3 -I tests/test_mode_interop.py -v
```

An unset recording directory skips that set. The audit replays each WAV at recording speed over
localhost RTP and RTCP, compares live and offline bytes in scratch space, and prints mode,
EOM, verdict and timing metadata. Transmit comparisons use synthetic data and compare the
known waveform sections and framing. The audit fails on unexpected offline misses, live/offline
disagreements or transmit differences. Use `TMPDIR` for scratch, `MODE_INTEROP_JOBS` to set
concurrency (default 4), and `MODE_INTEROP_PORT` to change the first localhost port (default 23000).
Allow time for the longest recordings and their offline decodes.

## Choice 6: the radio's TX state and meters on receive

Choice 6 runs `tools/tx_read_leg.py` after the payload mode step (issue #88). It asks nothing, and nothing keys.
On each station, over ssh, from the ssh session's own process, one `tx_read` goes to gale-rx's control socket,
the only CAT writer, which reads opcodes 10, F7 and BD of an FT-857 or FT-897 on its CAT port, read only
(`docs/yaesu-cat-undocumented.md`, "Opcode 10 and BD on the FT-897D"). A station with no control socket, or a
radio that offers no TX read (a radio head), is not run, and said so; at least one station must answer. The step
passes when F7 answers one byte with its PTT bit not transmitting, BD answers one byte, and opcode 10 is silent
(as the FT-897D is) or reads 00, never F0. Exit 0 pass, 1 fail, 3 driver error.

## Choice 6: gale-key takes orders from the controller only

Choice 6 runs `tools/key_order_leg.py` after the payload mode step. It asks nothing, and nothing keys. ROADMAP stage 2
lists "gale-key refusing an order that did not come from the controller" among its tests. gale-key takes a
prepare, key, grant or step only from a peer in the station controller's systemd unit (`tools/gale_key.py`,
`Service.handle`). On each station, over ssh, from the ssh session's own process, which is a user session and
never the controller's unit:

1. gale-key's status, read only. A station with no gale-key socket is not run, and the step says so: a radio
   head keys itself through its station controller. gale-key must read ok and not keyed, with its PTT lines low.
   The controller's control group must be resolved: with none, gale-key refuses every order whoever sends it, so
   a refusal would prove nothing. Read its last key timestamp.
2. A key order and a prepare, each sent once. Neither names a WAV, a channel or a token, so no gate behind the
   controller check could key either, even with that check gone. Each must be refused, keyed false, with
   gale-key's own reason for an order that is not the controller's, not a later gate's.
3. gale-key's status again: not keyed, the PTT lines low, and the last key timestamp unchanged.

No station with gale-key fails the step. Exit 0 pass, 1 fail, 3 a station that cannot be read.

## Choice 6: the bench key and the first on-air step

Choice 6 runs `tools/air_steps_leg.py` after the controller-only step. The ROADMAP entry of 2026-11-29 walked the
bench key and the PTT line once, and never the first on-air step. On each station, from its own checkout, through
the core's `step_prepare` and `step_confirm`, the station controller and gale-key:

1. The core's steps, read only. On a radio head the bench row does not apply, and the step is not run there,
   with the row's why. The service is the station's opted-in Step 0 service: the one service table with
   `keying.step0_bench`. With none opted in, or two, the step refuses before anything keys.
2. The bench key, then the PTT line, as e12 makes them (`tools/bench_steps.py both`). DUMMY LOAD must be
   confirmed, and gale-key idle with its dummy-load interlock holding. The bench key is the 1000 Hz tone for 5 s,
   ended with PTT off sent, and its row must read done. The PTT line step is answered on that key, typed
   IT KEYED, and its row must read done on the line in use.
3. The first on-air step. It is made once on a station: once gale-key's `ON_AIR_ENABLED` marker is written,
   gale-key refuses it again, and a station that keys on air holds that marker.
   - Recorded: its prepare must be refused as recorded already, in gale-key's own words. Nothing may key:
     gale-key not keyed, its lines low, and its last key timestamp as before. The row must still read done. The
     marker is never cleared.
   - Not recorded: the step is walked. The preconditions are checked again, then its prepare in the service, with
     the typed answer ON AIR, then the answer. The key must end with PTT off sent, and the row must read done.

Each key goes into the dummy load the station's own DUMMY LOAD step confirmed, and lasts 5 s.
No station where the steps apply fails the step. Exit 0
pass, 1 fail, 2 refused before anything keyed, 3 driver error.
