# Where the live 110D legs stop: evidence from results, harness code and station logs

Worktree: `.claude/worktrees/110d-an-live`, detached at saga/main `b6808e64`. A = Gangleri (FT-897D, sound card), B = Har (FT-857D, 857Draws unit).
All times UTC, 2026-12-14 unless a date is given. No frequencies, channel names or call signs are quoted (`<call>` stands for a call).
Method: read-only `journalctl`, `grep`, `cat`, `xxd`, `ls`, `sha256sum` and small python for arithmetic on both stations. No lock taken, nothing keyed, restarted, written or built on a station. No capture was copied, and no modem binary was built or run (cancelled by Alex via the coordinator).

Code read at `b6808e64`, tests ran at `fa3e76f7` (D6, D7 legs) and `8ee6cdb5` (D8 on). Between those and `b6808e64`: `tools/live_110d.py`, `tools/gale_tx.py`, `third_party/m110-modem/src/m110d`, `m110d_rx`, `m110d_tx` and `payload-air.ts` are unchanged (`git diff --stat`, empty). `tools/gale_rx.py` and `tools/payload_modes_leg.py` did change; neither is in the chain below the harness' "row" check except `gale_rx.live_burst` (read at `b6808e64`).

## 1. What the harness did

Result files: `/home/rayven/greybeard-ale/.claude/worktrees/mode-matrix/local/test-results/modes/<hex>.jsonl` (all nine found). Each line holds mode, direction, result, utc, commits, the `log:line`, and `cause`. They hold nothing else (no audio, no levels): e.g. `c964bb66...jsonl:1` is 851 bytes for two lines.

Code: `tools/payload_modes_leg.py` runs the Playwright walk `apps/gale-web/e2e-roundtrip/payload-air.ts` once per direction. Cause string: `payload_modes_leg.py:131` (`AIR_WAIT`), produced at `payload-air.ts:147`.

- Payload: `PAYLOAD STEP <mode> <n> T<tag>` (`payload-air.ts:29`). 26 bytes for `D6..D9` modes, 27 bytes for `D10..D13` (4-character mode name). `n` is 1 (one mode per walk). Seen: `PAYLOAD STEP D7U 1 TMPPXLP` (the decoded bin), `PAYLOAD STEP D13L 1 TMXSYK4`.
- Start: sender's kiosk COMPOSE, PLAIN template, To, text, payload-mode select, y. The send is a SIS unidata through the sender's controller. The 180000 ms clock starts after the help line names the queued message (`payload-air.ts:143-147`), about 1 to 2 s before the key.
- Poll: every 100 ms (`station.ts:126`) the receiver core's `get {id: DEC-<first 12 hex of sha256 of the bytes sent>}` (`payload-air.ts:150`). `decodeCheck` returns null while the row is absent. For `C*` and `D*` modes a row alone is not enough: the controller's heard entry must also give waveform `110D` and the matching mode (`payload-air.ts:64-85`).
- On timeout the "last seen" probe is again `get {id}`; no row for that id prints `{"row":"none"}` (`payload-air.ts:154-155`). It does not say that the core holds no row at all. Only an exact-id match counts.
- The `utc` in the jsonl is the time the fail was written, that is the key time plus 180 s (D6L: key 03:21:30.6, record 03:24:31.1; D7U: key 03:24:58.0, record 03:27:58.6). The next direction starts at once, hence the "pass" 10-16 s later.

### Burst duration against the 180 s deadline
Computed from `appd_tx.h`: preamble = 4 TLC blocks x 32 + 3 superframes x 18 x 32 = 1856 symbols, plus the mini-probe K, plus frames x (U+K) per interleaver block, 2400 Bd (`appd_tables.h`). 26-27 bytes plus the 4-byte EOM is one interleaver block in every mode checked. gale-tx adds 200 ms lead and tail (`gale_tx.py:279-280`). Computed values equal the logged `KEY-UP planned` seconds (1.313 U, 1.673 S, 3.113 M, 8.873 L for WID 5-10; 11.430 for D12L), so the arithmetic is right.

| mode | constellation, rate | symbols | audio incl. lead/tail | 180 s / that |
|---|---|---|---|---|
| D5L, D6L, D7L, D8L, D13L | BPSK/QPSK/8PSK/16QAM/QPSK | 20320 | 8.87 s | 20x |
| D6U, D7U, D8U, D10U, D13U | | 2176 | 1.31 s | 138x |
| D12L | 256QAM 8/9, 16000 bps | 26456 | 11.42 s | 16x |

The longest failing burst is 11.4 s of air. A decodable burst reached the core 0.5 to 2.4 s after it ended (`live-burst lag_s`; every passing leg's row is in the core within 1 to 2 s of key-down). The deadline is not close to any failing mode. Timeouts are not a plausible cause.

## 2. Sender side

Command that builds the audio (`gale_rx.py` `build_burst_110a`, `gale_tx.py:158-175`): `gale-tx --waveform 110d --mode D<n><U|S|M|L> --in <payload> --out <wav>` (adds `--level-dbfs -6+gain` only on Har). It calls `m110d_tx --wid N --interleaver us|s|m|l --in <payload> --rate 48000 -o <wav>`; defaults M=3 superframes, N=4 TLC, EOM on, 1800 Hz carrier, peak 0.5. gale-tx then low-passes to 8 kHz (3.4 kHz Kaiser) and sets a -6 dBFS peak, plus lead and tail 200 ms.

- Gangleri: `gale-key` converts to 48 kHz, applies `gain_db` from the ALC state (`gale_key.py:2995-2998`), plays to the sound card, RTS PTT. The ALC state for 110D shows `gain_db` 0 on every send in the window (journal `alc-feedback`, and `/home/mint/.local/share/greybeard-ale/private/rx-sched/alc-gangleri.json`). Gain is capped at 0, so software cannot raise Gangleri's drive. ALC meter median 0 on every send that was measured. On many 1.3 s US bursts the meter read failed (`alc: null, why: "TX meter read failed"`, `gale-rx.log`): D7U A>B, D10U A>B, D9U. The ALC loop needs a proven middle half of the burst (`gale_rx.py:2564-2585`, `AlcFeedback.finish`).
- Har: gain is built into the wav (`-6 + gain` dBFS) and sent by the 857Draws unit. Gain moved by the ALC loop: -2 dB at the D7U B>A send, -1 dB at D8U B>A, 0 to -2 elsewhere (`alc-feedback old_db/gain_db`).
- Neither station's journal shows a CAT DIG GAIN or drive-level change (no `alc-dig-gain` events). DIG GAIN, mic and audio level at the radios cannot be read without CAT. NOT DETERMINABLE: the real audio level into either radio.

## 3. Receiver side: live chain and what it logs

- Har: `draws-rtprecv` gets the 857Draws RTP stream. `gale-live-110d.service` runs `tools/live_110d.py --modem .../m110d_rx --iface eno1 --radio draws857`, joining the RTP multicast group on `eno1` directly. `gale-rx` records 48 kHz mono FLAC. Inference, not read from the unit files: the recorder takes the stream after the Draws receiver (`draws-rtp` reports `latency_to_loopback_ms`), a different tap from the live decoder's.
- Gangleri: `gale-rtp-send-ft897d` sends the CODEC card as RTP L16 to a loopback group; `gale-live-110d-ft897d.service` joins that (`--iface lo`); `gale-rx` records from the same RTP (`audio-source = rtp:...:lo`).
- `live_110d.py`: 48 kHz RTP to 8 kHz mono by `resample_poly(1,6)` in 100 ms pieces (`live_110d.py:26-39`), written as a streamed WAV with zero data length to `m110d_rx --stream` (`:22-24`, `:122`).
- **The modem's stderr is thrown away**: `stderr=subprocess.DEVNULL` (`live_110d.py:122-123`). The live path therefore logs no preamble, WID, offset or SNR. What exists: a report only if `dcd=1` and the text is non-empty (`:44`); the feed line `{"event":"feed","burst":N,"ok":...,"why":...}`; and `gale-rx` `live-burst` with waveform, byte count, sha256 prefix, `lag_s`.
- `eom=0` becomes verdict `no-eom` (`live_110d.py:50-55`) and `gale_rx.live_burst` returns before SIS: logged `live-burst ok=False ... (no-eom)`, never sent to the core (`gale_rx.py:6659-6667`). A burst with `eom=1` goes to the core whatever its bytes are: there is no CRC, only the 32-bit EOM (`appd_tables.h:211`). The modem does not report quality (`quality_db: None`; core line "the modem does not report quality").
- So, for the live path, "the receiver detected nothing" and "detected, but no verdict" cannot be told apart from its own logs except by a `live-burst` line existing. Every failing leg here has one. The offline decode of the recording (stored with the FLAC) gives the detail below.

Offline results come from `results.json` written next to each recording: Har `.../har/rx857draws/rec/<date>/<stem>_park.results.json`; Gangleri `.../gangleri/rx897/captures/<stem>_park.recorded.results.json`. They hold per message: `acq_metric`, `acq_time_s` (in the segment), `freq_offset_hz`, `wid`, `interleaver`, `eom`, `bytes`, payload hash, and a payload `.m110d.1.bin`. These are the only quality figures that exist.

## 4. Chain-stop table

Station logs: `journalctl` (UTC) and `<station>:~/.local/share/greybeard-ale/private/rx-sched/gale-rx.log`. My extracted copies (git-ignored, not recordings, contain call signs): `local/analysis-110d/j/{g,h}.log`, `{g,h}_rx.json`.
Stop codes: (a) not keyed, (b) keyed, receiver detected nothing, (c) preamble detected, wrong or no WID, (d) WID right, data garbage or corrupt, (e) decoded but not delivered or not matched, (f) other.

### FAIL legs

| leg | sender keyed (journal) | ALC / gain | receiver live (gale-rx.log) | offline decode of the receiving recording | stop |
|---|---|---|---|---|---|
| D6L A>B | G `KEY-UP 03:21:30.633`, `KEY-DOWN 03:21:39.559` keyed_s 8.928 | alc 0, gain 0 dB (03:21:39.655Z) | H `03:21:40 live-burst ok=True`, 26 B, sha `ea707ae9b12a`; core row `DEC-ea707ae9b12a`, `110D D6L, 3200 bps, interleave L`. **Expected id `DEC-b480bc0224d9` (burst file `sis-b480bc0224d910ac`).** | H `032120Z`: acq 0.790, off +0.35 Hz, WID 6, long, eom 1, 26 B. Bytes: `PAYLOAD STEP D6L 1` then 4 wrong bytes (`2f 89 78 d9`) then `HGI9`, expected ` TMP` | **(d)** right WID, EOM found, 4 bytes wrong; core holds a different row, so the harness sees "row none". Not a timeout, not undetected. |
| D7U A>B | G `KEY-UP 03:24:58.021`, `KEY-DOWN 03:24:59.405`, keyed_s 1.385 | alc null ("TX meter read failed"), gain 0 | H `03:25:00 live-burst ok=False ... (no-eom)` 144 B sha `fee361a2aa3b7c9b`, lag 1.341 s; feed `burst 5, why "live modem did not verify the burst (no-eom)"` | H `032447Z`: acq 0.795, t 11.54 s, off +0.28 Hz, WID 7, ultra-short, eom 0, 144 B (2 blocks x 72 B), sha `fee361a2aa3b7c9b` (equal to the live one) | **(d)** right WID and interleaver, data garbage, no EOM; withheld before SIS |
| D8U A>B | G `KEY-UP 05:09:59.625`, `KEY-DOWN 05:10:01.023`, 1.399 s | alc 0, gain 0 | H `05:10:02 live-burst ok=False` no-eom, 96 B, sha `d9007dacd7f6`, lag 1.68 | H `050732Z`: acq 0.825, off +0.27, WID 8, ultra-short, eom 0, 96 B (1 block), same sha | **(d)** same |
| D8L A>B | G `KEY-UP 05:25:58`, keyed 8.928 (ends 05:26:07) | alc 0, gain 0 | H `05:26:09 live-burst ok=False` no-eom, 6144 B, lag 1.486 | H `052253Z`: acq 0.803, off +0.17, WID 8, long, eom 0, 6144 B | **(d)** |
| D8L B>A | H unit-send `ptt_on 05:29:07.431`, `ptt_off 05:29:16.422`, audio 8.873 s | alc 0, gain -1 dB | G `05:29:18 live-burst ok=False` no-eom, 6144 B, sha `0956fa60954e`, lag 2.01 | G `052607Z`: acq 0.842, off -0.23, WID 8, long, eom 0, 6144 B, sha `0956fa60954e2b19` (equal) | **(d)** |
| D10U A>B | G `KEY-UP 05:57:25`, keyed_s 1.383 | alc null (meter failed), gain 0 | H `05:57:29 live-burst ok=False` no-eom, 432 B, lag 2.133 | H `055426Z`: acq 0.807, off -0.00, WID 10, ultra-short, eom 0, 432 B (3 blocks x 144 B) | **(d)** |
| D10U B>A | H ptt `06:00:33.691`-`06:00:35.123`, audio 1.313 s | alc 0, gain -1 then 0 | G `06:00:37 live-burst ok=False` no-eom, 144 B, sha `7df82ac7ff14`, lag 2.249 | G `060000Z`: acq 0.847, off -0.23, WID 10, ultra-short, eom 0, 144 B, sha `7df82ac7ff1458e3` (equal) | **(d)** |
| D12L A>B | G `KEY-UP 07:06:35`, keyed 11.516 (ends 07:06:47) | alc 0, gain 0 | H `07:06:48 live-burst ok=False` no-eom, 20480 B, lag 1.927 | H `070331Z`: acq 0.805, off +0.18, WID 12, long, eom 0, 20480 B (1 block) | **(d)** |
| D12L B>A | H ptt `07:09:43.400`-`07:09:54.948`, audio 11.43 s | alc 0, gain -2 then -1 | G `07:09:56 live-burst ok=False` no-eom, 20480 B, sha `353059a9bbf1`, lag 1.961 | G `070647Z`: acq 0.844, off -0.25, WID 12, long, eom 0, 20480 B, sha `353059a9bbf10f3a` (equal) | **(d)** |

### CONTROL legs (pass)

| leg | sender keyed | ALC / gain | receiver live | offline decode | result |
|---|---|---|---|---|---|
| D6U A>B | G `KEY-UP 03:17:22`, keyed 1.399 | alc 0.0, gain 0 | H `03:17:24 live-burst ok=True`, 26 B, sha `f2d89514d2ce` = burst file `sis-f2d89514d2ce3d6c` | H `031414Z`: acq 0.792, off +0.16, WID 6, ultra-short, eom 1, 26 B, sha `f2d89514d2ce3d6c` | delivered, matched |
| D7U B>A | H ptt `03:28:07.054`-`03:28:08.485`, audio 1.313 s | alc 0 (gain -2 before, -1 after) | G `03:28:09 live-burst ok=True`, 26 B, sha `79bc7805265b`, lag 0.909; core row `DEC-79bc7805265b`, `110D D7U` | G `032459Z`: acq 0.830, off -0.26, WID 7, ultra-short, eom 1, 26 B. Bytes `PAYLOAD STEP D7U 1 TMPPXLP` | delivered, bytes intact |
| D8U B>A | H ptt `05:13:08.684`-`05:13:10.114`, 1.313 s | alc 0, gain -1 | G `05:13:10 live-burst ok=True`, 26 B, sha `1c712387886e`, lag 0.957; core `110D D8U, 6400 bps` | G `051001Z`: acq 0.852, off -0.31, WID 8, ultra-short, eom 1, 26 B. `PAYLOAD STEP D8U 1 TMTGZZT` | delivered, intact |
| D5L A>B (2026-12-13) | G `KEY-UP 15:24:25`, keyed 8.927 | gain 0 | H `15:24:36 live-burst ok=True`, 26 B, sha `d90351988b62` = burst `sis-d90351988b625006` | H `20261213T152414Z`: acq 0.796, off +1.16, WID 5, long, eom 1 | delivered, matched |
| D13L A>B | G `KEY-UP 07:14:05`, keyed 8.927 | alc 0.0, gain 0 | H `07:14:16 live-burst ok=True`, 27 B, sha `a6a11bc19bf0` = burst `sis-a6a11bc19bf05335` | H `071354Z`: acq 0.804, off +0.38, WID 13, long, eom 1, 27 B | matched |
| D13L B>A | H ptt `07:14:25.687`-`07:14:34.678` | alc 0, gain -1 | G `07:14:36 live-burst ok=True`, 27 B, sha `29a85f2555e9` | G `071414Z`: acq 0.848, off -0.68, WID 13, long, eom 1. `PAYLOAD STEP D13L 1 TMXSYK4` | intact |

Result: all 9 failing legs stop at (d): eight with garbage and no EOM, D6L with EOM found and 4 bytes wrong. In none of the 9 was the radio unkeyed (a), nothing detected (b) or the WID wrong (c): WID and interleaver were right in all 9. None stops at (e) in the sense "decoded fine but not delivered": the one delivered-but-wrong case (D6L) is bytes corrupted inside an EOM-terminated block.

The garbage is random-like: printable-byte share in the failing `.m110d.1.bin` files is 28-39% (95/256 = 37% is the random value; the shortest ones run lower by chance), e.g. Har D7U 53/144, D10U 152/432, D12L 7594/20480. The payload text is absent from them (`find "PAYLOAD STEP "` -1).

Block counts: the no-EOM outputs are whole interleaver blocks (D8L 6144 B = 1 block; D12L 20480 B = 1; D8U 96 B = 1). Some are more than the one block the transmitter sent: D7U 144 B (2 blocks of 72), D10U Har 432 B (3 of 144). So the receiver continues past the burst over noise when it finds no EOM (inference from the counts).

## 5. Pass versus fail direction: D7U and D8U

| | D7U A>B (fail) | D7U B>A (pass) | D8U A>B (fail) | D8U B>A (pass) |
|---|---|---|---|---|
| sender | Gangleri, sound card + SCU-17, gain 0 dB (peak -6 dBFS), ALC unmeasured | Har unit, gain -2 dB (peak -8 dBFS), ALC 0 | Gangleri, gain 0, ALC 0 | Har, gain -1 dB, ALC 0 |
| keyed | 1.385 s | ptt 1.431 s | 1.399 s | ptt 1.430 s |
| receiver | Har live + offline | Gangleri | Har | Gangleri |
| acq_metric | 0.795 | 0.830 | 0.825 | 0.852 |
| freq offset | +0.28 Hz | -0.26 Hz | +0.27 Hz | -0.31 Hz |
| WID / interleaver | 7 / US | 7 / US | 8 / US | 8 / US |
| EOM / bytes | 0 / 144 garbage | 1 / 26 intact | 0 / 96 garbage | 1 / 26 intact |
| level or SNR | not logged | not logged | not logged | not logged |

- Receive level and SNR are not logged anywhere. The recordings' `rx_status` has an S-meter sample every 60 s (Gangleri: `smeter 0, squelch_open true` at 49.7, 109.8, 169.8 s into the segment); no sample falls inside a burst. NOT DETERMINABLE from logs. Would need: the sample levels of the flac, or a replay with diagnostics (cancelled here).
- The acquisition metric and the frequency offset do not separate pass from fail. Har's D6U pass has 0.792; Har's D7U fail 0.795. Har is lower than Gangleri in every leg (0.79-0.83 against 0.83-0.85), pass or fail. Offsets are within +-0.5 Hz in both directions (Har +, Gangleri -).
- Direction ceiling, from the offline decodes of 2026-12-14: Har receiving Gangleri decodes D6U/S cleanly, D6M and D6L with bursts of wrong bytes, D7U upward garbage. Gangleri receiving Har decodes D6 and D7U/S/L cleanly, D7M with two bursts of wrong bytes, D8U with a 12-byte garbled span (`034127Z`), D8S upward garbage. In both directions the stops track the constellation: BPSK and QPSK (D5, D6, D13) decode; 8PSK (D7) is marginal; 16QAM and above fail (`appd_tables.h:130-147`: D7 3 bits/symbol, D8 4, D9 5, D10 and D11 6, D12 8). Only the direction's ceiling moves (Har RX or Gangleri TX path a step lower than the other direction). That is inference from the pattern.
- Flipping on the same mode: Har's D6U A>B failed on 2026-12-13 (`20261213T152454Z`: WID 6 US, eom 0, 192 B, off +1.08 Hz) and passed on 2026-12-14 03:17 (above). Also on 12-14 D6M and D6L at Har decode with a few wrong bytes while the mode's neighbours are clean. Inference: the A>B link is marginal at these constellations, not a hard decode defect at any one mode.
- Burst errors, not random bit errors, in the partly-corrupt decodes: D6L 4 contiguous bytes wrong (17 of 32 bits flipped), Har D6M the first 12 bytes wrong, Gangleri D7M two spans. Inference: a decoder error burst, consistent with marginal SNR.
- Live and offline decodes of the same samples: Gangleri 32 of 33 D bursts give identical bytes and sha; the one difference is 03:44:37 (D8U, live 96 B no-eom, offline eom 1, 26 B with 12 wrong bytes). Har: 12 identical (all the clean decodes and D7U, D8U, D9U) and 20 differ, all garbage decodes (e.g. D10U live `507b585c46ea`, offline `e2b21e725eee4dbb`). Har's live and recorded paths take different taps of the audio (direct RTP versus after the Draws loopback), Gangleri's the same tap. Where there is no signal to decode, the output differs between the taps; where it decodes, it is identical. Both fail the same way, so the live front end is not the cause (inference).
- Har's RTP transport during the D7U window is clean: `draws-rtp` once a minute, 03:15-03:30: `lost 0`, `late 0`, `resyncs 0`, `sink_underruns 8` and `sink_xruns 5` constant (no change across 03:24:58-03:25:00), `rate_shift_ppm` -4.8 to +19.9 (journal `draws-rtp`, copy `j/h_draws.log`).

## 6. Recordings of the receiving audio

The receive audio exists in each terminal's store for every leg, as continuous park segments, 48000 Hz, 1 channel, FLAC 16-bit (sidecar `<stem>.json`: `rate 48000`, `channels 1`). A segment ends at the next key of the same station, so each holds its leg's burst and about 200 s of quiet. Burst position in the segment is `acq_time_s` from section 4 (seconds from segment start). `sha256` is of the store copy, taken with `sha256sum`-equivalent read on the station. Nothing was copied.

Har store root: `/srv/greybeard-store/greybeard-ale/har/rx857draws/rec/<date>/`. Gangleri: `/srv/greybeard-store/greybeard-ale/gangleri/rx897/rec/<date>/`.

| leg (receiver) | file | bytes | frames / seconds | sha256 |
|---|---|---|---|---|
| D6U A>B pass (Har) | har/.../2026-12-14/20261214T031414Z_park.flac | 6772509 | 9624000 / 200.5 | 2dde65513f6b98bce61f48a26cf60b1cb5d540845005d7018fdfa07afc8fb231 |
| D6L A>B fail (Har) | har/.../2026-12-14/20261214T032120Z_park.flac | 6968795 | 9936000 / 207.0 | 72174e2fde43753f8733b4c68244c54fb731473ef3b72354bd97205504150dd1 |
| D7U A>B fail (Har) | har/.../2026-12-14/20261214T032447Z_park.flac | 6793176 | 9648000 / 201.0 | 380ddf21d9f7d4b96bdf5624124279fdee49a641c110542504930583db63c220 |
| D7U B>A pass (Gangleri) | gangleri/.../2026-12-14/20261214T032459Z_park.flac | 5838698 | 9631200 / 200.65 | a876464110fcb0f2bb6f3bce54be1260ad328b71a630b244dfbd8a3b5c027a06 |
| D8U A>B fail (Har) | har/.../2026-12-14/20261214T050732Z_park.flac | 11380944 | 16176000 / 337.0 | 880d19c9a9e8ab4c5ffb4499bea3d4677581f3499b19d83a4affede48ea57127 |
| D8U B>A pass (Gangleri) | gangleri/.../2026-12-14/20261214T051001Z_park.flac | 5847836 | 9643200 / 200.9 | 03329a183163e3cf89bce3fb20e5ee6520dc7dccd7b5bc7a9a569bc4b3566064 |
| D8L A>B fail (Har) | har/.../2026-12-14/20261214T052253Z_park.flac | 12928511 | 18408000 / 383.5 | 5aae78809837e9641104d8263d20f1b28fd5e691bb52e7a8d49a42daf334cc41 |
| D8L B>A fail (Gangleri) | gangleri/.../2026-12-14/20261214T052607Z_park.flac | 10818369 | 17776800 / 370.35 | c02dd71dbd98d12a0a242c0e6bd4a2b9e29f904c224232e5ab9edb51cf346403 |
| D10U A>B fail (Har) | har/.../2026-12-14/20261214T055426Z_park.flac | 11282415 | 16032000 / 334.0 | 38a1492ca9638200b1578cd0df92d5d9f78ca40da522709c35fc3444952afa92 |
| D10U B>A fail (Gangleri) | gangleri/.../2026-12-14/20261214T060000Z_park.flac | 6520144 | 10759200 / 224.15 | 9f11dd345b82c782f457b500fd7b2c24562af7a98b5c25c8559aa5da3895dbb4 |
| D12L A>B fail (Har) | har/.../2026-12-14/20261214T070331Z_park.flac | 12941378 | 18432000 / 384.0 | f1a582b0c1824b6721a72a4aae3aff3bdbcfc09f1f4374b7fce1894b323a5bfb |
| D12L B>A fail (Gangleri) | gangleri/.../2026-12-14/20261214T070647Z_park.flac | 10705523 | 17587200 / 366.4 | 6227cfc21f8767f911b1cdce0d8939d1dadecb1cdf548e8f96b8a3ccce64cd59 |
| D13L A>B pass (Har) | har/.../2026-12-14/20261214T071354Z_park.flac | 1328732 | 1920000 / 40.0 | 624524fffa8e77287d532dbbe007e5ce7c5084aa0c1b98b672caf70bee0c31c0 |
| D13L B>A pass (Gangleri) | gangleri/.../2026-12-14/20261214T071414Z_park.flac | 2364770 | 3829920 / 79.79 | ce2a5667de74ce2c8f54c1e6450d7e1d928045828029415c121f5e58472c68ea |
| D5L A>B pass (Har, 2026-12-13) | har/.../2026-12-13/20261213T152414Z_park.flac | 1329744 | 1872000 / 39.0 | 428d76ed9ca15111a72c49b9deabe3cf0d51008aedec76f45eb87f137a21c142 |

Each has a sidecar `<stem>.json` beside it. Offline results: Har `<stem>_park.results.json` and `<stem>_park.m110d.1.bin` beside the flac; Gangleri `.../gangleri/rx897/captures/<stem>_park.recorded.results.json` and `.m110d.1.bin` (decoded afterwards by the recorded-decode worker). Burst position (seconds into each segment) is the `acq_time_s` in the tables above.

## 7. Not determinable, and what would settle it

- Receive level and SNR at each receiver: no log has it (modem stderr is discarded, `quality_db` is None). Needs a replay of the flacs above with the modem's diagnostics, or the sample levels of the flacs.
- Transmit level at the radio (audio drive, DIG GAIN, ALC for the 1.3 s US bursts where the meter read failed): not in the logs; DIG GAIN needs a CAT read, not done.
- Why 8PSK and denser constellations fail A>B while D6 (QPSK) decodes: not established. The pattern is in section 5; the cause (transmit path, receive filter, equalizer, channel) is not in these logs.
- Whether Har's D6L result differs from the harness' point of view in the mode-table text: the table cause says "not within 180000 ms; last seen {row:none}" for D6L, although the receiver's core did hold a (corrupted) decode.
- Pass/fail runs are single samples, one burst per direction per mode, so a direction's margin is not measured.

## Left alone

- Nothing built, copied or replayed (step 7 cancelled). No station state touched. No file outside `local/analysis-110d/` written. Working copies in `local/analysis-110d/` (git-ignored): `j/` (journal extracts, gale-rx.log extracts, with call signs), `summ.py`, `summg.py`, `bins.py`, `inv.py`, `leg.py`, `h_rec.txt`, `g_rec.txt`, `h_bins.txt`, `g_bins.txt`, `inv_*.txt`. No recording or audio among them.
