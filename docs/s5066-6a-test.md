# Stage 8 exit test 3a (split pass): the 5066 exchange into the dummy load (stage 6a)

Exit test 3 of stage 8 [1] is "the same exchange [as exit test 2], into the dummy load, with
the RSP2 as the monitor receiver". This is the plan for **exit test 3a, the split pass**, and
its harness, `tests/s5066_6a.py`. 3a is a step toward exit test 3, not exit test 3 itself.
Exit test 3 proper is a live two-way exchange, and it needs a second transmitter.

**The limit.** Stage 6a has one transmitter, munin's FT-897D into a dummy load, and one
receiver, Gangleri's RSP2 [2]. A 5066 ARQ exchange needs two stations that each transmit and
each hear the other. That cannot happen over the air in 6a. Neither node can hear the other's
answer as it comes, so there is no live turnaround and no real ARQ timing.

**What this test does instead.** Every transmission of a complete exchange goes through the
real 6a radio path once. Each node then runs live on what the RSP2 heard:

1. The exchange is rendered on saga with no radio, and every burst of both stations is
   recorded. Station A (the caller) has its ALE call and acknowledgment, CAS-1 link set-up,
   D_PDUs at 600S, acknowledgements, BREAK and TWAS. Station B has the matching answers.
2. **Pass 1** keys A's bursts into the dummy load and **pass 2** keys B's. Both passes use
   the terminal's existing 6a keying path, gale-key with `--wav` [2, §5, §7], and the RSP2
   captures them.
3. Offline on saga, B's receivers (m110_lan, ale-link) and node B run live. The A bursts
   they hear are the ones the RSP2 captured. Each burst is played at the point in B's own
   transmissions where the rendered exchange had it. B must deliver the U_PDU exact. It must
   also send, sample for sample, the bursts that pass 2 keyed.
4. The same is done the other way. Node A runs live on B's captured bursts. It must get its
   confirm, and send the bursts that pass 1 keyed.

Steps 3 and 4 close the loop. Each station's answers to the real-path audio are the bursts
that were keyed for it, so the exchange the radio carried is the one the nodes make.

## The exchange

Two nodes, 0x101 (A) and 0x102 (B), with ALE addresses TSA and TSB (made-up test values),
and 600S through m110_lan. A's client sends one ARQ U_PDU of 300 bytes on SAP 3. The U_PDU
is the text "DE AAM402 S5066 6A EXIT TEST 3. " repeated. It takes two D_PDUs at
`max_segment` 200. The node timers are those of `tests/test_s5066_ale.py`: m110_lan's timers
at 600S, `link_idle_ms` 5000 and `ale_release_ms` 0 [3, "Timers on this path"].

Three things differ from exit test 2 [1, 3]:

- The U_PDU is 300 bytes, not 2048. This keeps every key under the 30 s maximum key time,
  and the run short.
- ale-link runs with `--no-lqa` [4]. A frame then does not carry the channel the station
  measured, so a station's answers are the same whatever the path did to the audio it
  heard. Without it the replays could not match the keyed bursts.
- Channel access is through our ALE, as in `tests/test_s5066_ale.py` [4, "Channel access in
  s5066-node"]. Exit test 2 ran without ALE.

The rendered exchange, measured on saga on 2026-11-25, in seconds from the request:

| Burst | Station | What | On the air | Length |
|---|---|---|---|---|
| A01 | A | ALE call: TO TSB, TO TSB, TIS TSA | 0.00 | 1.18 s |
| B01 | B | ALE response: TO TSA, TO TSA, TIS TSB | 1.97 | 1.18 s |
| A02 | A | ALE acknowledgment: TO TSB, TO TSB, TIS TSA | 3.94 | 1.18 s |
| A03 | A | 600S: PHYSICAL LINK REQUEST (EXP-NON-ARQ-DATA) | 5.17 | 3.31 s |
| B02 | B | 600S: PHYSICAL LINK ACCEPTED (EXP-NON-ARQ-DATA) | 9.42 | 3.31 s |
| A04 | A | 600S: FULL RESET CMD (RESET/WIN-RESYNC) | 13.65 | 2.71 s |
| B03 | B | 600S: FULL RESET ACK (RESET/WIN-RESYNC) | 17.10 | 2.71 s |
| A05 | A | 600S: the U_PDU, DATA-ONLY x 2 (342 bytes) | 20.56 | 7.51 s |
| B04 | B | 600S: ACK-ONLY, and DATA-ACK carrying DATA DELIVERY CONFIRM | 30.52 | 3.31 s |
| A06 | A | 600S: ACK-ONLY x 2 (the CONFIRM acknowledged) | 34.76 | 3.31 s |
| A07 | A | 600S: PHYSICAL LINK BREAK (EXP-NON-ARQ-DATA) | 39.76 | 3.31 s |
| B05 | B | 600S: BREAK CONFIRM (EXP-NON-ARQ-DATA) | 43.98 | 3.31 s |
| A08 | A | ALE TWAS: TO TSB, TO TSB, TWAS TSA | 47.69 | 1.18 s |

Each 600S length includes m110_lan's 0.5 s lead and 1.0 s tail of silence [3, "Timers on
this path"].

## The keys

Three keys, 62.5 s keyed in all. Every key is 48 kHz mono 16-bit PCM with a -9.8 dBFS peak,
the 6a level [2, §4, *Run 6*]. Every key opens with a 600S identification burst from gale-tx
that starts "DE AAM402" [2, §7 step 11]. The burst marks the key in the capture, and the
harness finds the key by its text. Bursts in a key are 1.5 s apart, and the key starts and
ends with 0.2 s of silence. The radio mode is DIG throughout (`gale-key.conf`, `mode = DIG`).

| Key | Pass | WAV (in the run folder) | Length | Identification text | Then, at s into the key |
|---|---|---|---|---|---|
| K1 | 1 (A) | `keys/K1-pass1-A.48k.wav` | 16.2 s | `DE AAM402 S5066 6A K1 PASS 1 A01-A04` | A01 ALE 3.13, A02 ALE 5.81, A03 600S 8.49, A04 600S 13.30 |
| K2 | 1 (A) | `keys/K2-pass1-A.48k.wav` | 23.1 s | `DE AAM402 S5066 6A K2 PASS 1 A05-A08` | A05 600S 3.13, A06 600S 12.14, A07 600S 16.95, A08 ALE 21.76 |
| K3 | 2 (B) | `keys/K3-pass2-B.48k.wav` | 23.1 s | `DE AAM402 S5066 6A K3 PASS 2 B01-B05` | B01 ALE 3.13, B02 600S 5.81, B03 600S 10.62, B04 600S 14.83, B05 600S 19.64 |

The table is from the run rendered on 2026-11-25. A new render gives the same lengths and
offsets. Its keys are the files to key, and `s5066_6a.py keys` prints them. `manifest.json`
in the run folder holds each key's SHA-256. gale-key's own limits are met:

- Each key is under the 30 s maximum key time less gale-key's 1 s margin [2, §5].
- The peaks are under its -6 dBFS cap [2, §5].
- The longest key is under the radio's 1 min time-out timer (menu 084) [2, §5, §7 step 4].

**Run time.** 62.5 s on the air in three keys. With gale-key's CAT set-up and read-back
before each key, and the terminal coordinator starting each one, the keying takes about
3 minutes (inference: no 6a run has keyed three WAVs back to back).

## The RSP2 hold window

- **Book 20 minutes**, outside the net slots 16:01-17:01 and 20:01-21:01 UTC [2, §7 step 1].
  That covers the tone check, the three keys, and a margin either side.
- The capture has to cover the whole window. It must hold K1's identification burst and the
  end of K3. Keys may fall in different capture files. The harness searches them all, but a
  key that straddles two files is not found and has to be keyed again.
- The window costs one ale-scan restart each way, as every 6a run does [2, §7 step 1].

## Who does what

**Tyr, on saga, before the window:**

1. Build: `cmake --build build --target s5066-node ale-link ale-rx`. Build m110_lan and
   m110a_rx from the modem repo's `master` out of tree into `local/modem-build`, as the 5066
   tests do [3, "Tests"].
2. Self-test: `python3 -I tests/test_s5066_6a.py` must pass (about 8 minutes).
3. Render once: `python3 -I tests/s5066_6a.py render --run local/s5066-6a/<run>`. It prints
   the key list. Keep that folder. Its keys are what gets keyed, and its manifest is what the
   check compares against. Never render again between the keying and the check.
4. Send the three key WAVs and their SHA-256 to the terminal coordinator.
5. Book the window with the terminal coordinator.

**Tyr, during the window:** hold the RSP2 on the 6a channel by writing
`local/override.txt` on Gangleri and restarting ale-scan. Tell the terminal coordinator when
the RSP2 is on the channel. When the terminal coordinator reports the last key down,
release the RSP2 (remove the override and restart ale-scan).

**The terminal coordinator, on munin, with Alex at the radio:** the existing procedure,
`docs/m8-dummy-load.md` §7 [2]:

1. Steps 2-10 as in every 6a run: dummy load connected, menus checked (084 first), interlock
   confirmed by Alex in the dialog, the `--check`, and the 1500 Hz tone (the RSP2 shows it
   near 1500 Hz). gale-rx stays stopped for the window, as on the 6a runs [5, 2026-11-24
   00:30Z].
2. Check the three WAVs' SHA-256 against Tyr's, then run
   `gale-key --dummy-load --check --wav <key>` on each. All three must exit 0.
3. In place of steps 11-13, key the three WAVs **in this order**, each after the last has
   ended: `gale-key --dummy-load --wav K1-pass1-A.48k.wav`, then the K2 WAV, then the K3 WAV.
   This is the path runs 3-5 used [5]. A key that exits other than 0 is keyed again; the
   others stand.
4. Step 15: radio off or back to its normal state, and the interlock removed.
5. Send Tyr the RSP2 capture WAVs of the window (8 kHz) and the three key-up and key-down
   records from `keylog.jsonl`.

**Tyr, on saga, after the window:**

```
python3 -I tests/s5066_6a.py split --run local/s5066-6a/<run> CAPTURE.wav [CAPTURE2.wav ...]
python3 -I tests/s5066_6a.py check --run local/s5066-6a/<run>
```

`split` finds each key by its identification burst, places it to 10 ms by its envelope, and
cuts every burst out into `rx/`. `check` writes `verdict.json`, prints the result and takes
about 5 minutes: two real-time replays of about 2 minutes each, then the decodes.

## The pass mark

`check` exits 0 and prints `PASS MARK: MET` when all of these hold:

1. **Keys.** All three keys are found in the capture, and each identification burst decodes
   to its text, starting "DE AAM402".
2. **Every D_PDU byte-exact.** Each of the 9 600S bursts, cut from the capture and decoded
   by m110a_rx [6], gives the bytes the rendered burst carries, up to its last D_PDU. Every
   D_PDU in it passes its header CRC and, where it has one, its segment CRC. The D_PDU types
   are the rendered ones in order. That is 12 D_PDUs.
3. **Every ALE word exact.** Each of the 4 ALE bursts, cut from the capture and decoded by
   ale-rx, gives the rendered words: type, address and the 24-bit word. That is 12 words.
   The rendered words are the ones ale-link logged as sent.
4. **Replay B.** Node B, with its m110_lan and ale-link running live on station A's captured
   bursts:
   - has all 8 of A's bursts played to it;
   - delivers the U_PDU exact, once, from 0x101;
   - sends 5 bursts, each sample-equal to the one keyed in pass 2;
   - exits 0.
5. **Replay A.** Node A, with its m110_lan and ale-link running live on station B's captured
   bursts:
   - has all 5 of B's bursts played to it;
   - gets its S_UNIDATA_REQUEST_CONFIRM, with the U_PDU's first bytes echoed;
   - sends 8 bursts, each sample-equal to the one keyed in pass 1, except one. The data burst
     A05 differs only in the DATA S_PDU's time to die and the segment CRC that covers it.
     The node stamps TTD from its clock when the request arrives
     (`src/s5066_node.cpp:723-724`), so a later run cannot reproduce it. The harness checks
     that nothing else differs;
   - exits 0.

Anything else is a fail. That includes a retransmission, an extra burst, a lost burst or a
reject. One clean exchange carried exactly is the test. Recovery over the air is not.

## What it proves, and what it does not

**Proves:**

- Every transmission of a whole 5066 ARQ exchange crosses munin's FT-897D, the dummy load
  and the RSP2, and arrives byte-exact through our receivers. The exchange covers ALE channel
  access, CAS-1 link set-up and FULL RESET, the U_PDU in D_PDUs at 600S, acknowledgement,
  DATA DELIVERY CONFIRM, BREAK and TWAS.
- Each node, run live on that audio through its own modem and ALE receivers, completes its
  half of the transfer, and answers exactly as keyed: B delivers, A is confirmed.

**Does not prove:**

- **No live turnaround.** No node hears the other as it transmits. Transmit-to-receive
  switching, transmitter attack time and the tuner are not in the loop. Twr's equipment
  terms (Ttd, Trd) and `ale_called_wait_ms`'s margin for them stay inferred [4, "Measured,
  2026-11-24 (radio prep)"].
- **No real ARQ timing.** The gaps between bursts are the saga render's, played back. No 5066
  timer, answer wait or ALE reply window was timed against a radio. The decode times that
  set `ack_wait_tx_pct` are saga's, not the radio host's [3, "Timers on this path"].
- **No ARQ recovery on air.** A burst lost on the path fails the test. Selective repeat over
  the radio is not exercised.
- **One radio path, one direction.** Both stations' bursts go through the same transmitter
  and receiver. Two stations' radios, and an FT-897D receiving, are not tested.
- **Not on the air.** A dummy load has no fading, multipath or other traffic (stage 6b, after
  the ATO).
- **Two narrower gaps.** ALE runs without LQA (`--no-lqa`), and only 600S is used.

## Offline results, 2026-11-25

These ran on saga with no radio. The fresh build of this branch was used, with m110_lan
and m110a_rx from the modem repo's `master` at 5de9f3f, built out of tree.

- **Render:** the exchange completed clean, with 0 blocks having both stations keyed. It
  took 68.8 s wall.
- **The 6a path as a channel model.** The run 3 RSP2 capture of the 6a channel
  (2026-11-24 [5]) gives:
  - its 110A bursts' magnitude response, against a 110A burst as sent: 0 dB at 1800 Hz,
    -1.9 dB at 2300 Hz, -4.9 dB at 2500 Hz, -23 dB at 2800 Hz;
  - its own noise, at 23 dB SNR in 3 kHz;
  - a 10 Hz frequency offset (the tone landed at 1510 Hz [2, §7, *Run 2*]).

  The run 2 and run 4 captures give the same response within 1.5 dB from 500 to 2500 Hz. Through
  this model, all 3 keys were found by their identification bursts. Every burst was exact.
  Replay B delivered the U_PDU exact, and every B burst was sample-equal. Replay A was
  confirmed, with every A burst sample-equal except A05, which differed in TTD only.
  **Pass mark met.**
- **A clean capture** (no channel): the pass mark was met the same way.
- **Negative, a burst missing:** the same model with A05 left off the air. Only A05 failed
  (0 bytes decoded), so the pass mark was not met.
- **Negative, white noise at 0 dB SNR:** the keys were still found by their identification
  bursts. A06 did not decode, and every other burst was exact. The pass mark was not met.
- The model has no phase distortion. The 2400S failures on the radio came from phase
  distortion [2, §7, *2400S passband analysis*], and at 600S it was not measured.
  Inference: the 6a runs decoded 600S exact on the radio [5], so it should not matter here.

## References

[1] `docs/integration-plan.md`, Stage 8 (exit tests) and Stage 6 (6a, 6b).

[2] `docs/m8-dummy-load.md`: §4 the transmit WAV format, §5 gale-key and its limits, §7 the
6a procedure and its runs.

[3] `docs/s5066-node.md`: the node, its configuration, "The modem back end" and "Timers on
this path".

[4] `docs/ale-link.md`: options, "Channel access in s5066-node", and "Measured, 2026-11-24
(radio prep)".

[5] `PROGRESS.md`, "2026-11-24, 00:30Z: stage 6a into the dummy load" and its run 4 entry.

[6] A. Pennington, *pennington_m110a_demod*, `m110a_rx/` and `m110_lan/`,
https://github.com/Alex-Pennington/pennington_m110a_demod. The decoder is called through
`tools/m110a_check.py`.
