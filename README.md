# greybeard-ale

A headless 2G ALE (MIL-STD-188-141B) server. Receive only, first.

The receive chain is tested with the SDRplay RSP2 on saga, through the phoenix-wwv
codebase.

## Build and run

```
cmake -S . -B build && cmake --build build
build/ale-rx recording.wav              # 8 kHz mono 16-bit WAV
some-source | build/ale-rx              # raw s16le 8 kHz mono on stdin
```

One JSON line per decoded word:
`{"t":0.904,"sample":7232,"type":"TO","chars":"DL1","word":"512631","offset_hz":0,"fec":0,"votes":48,"sinad":30.0,"uncorrectable":false}`

It searches ±500 Hz of frequency offset by default (`--offsets`), and drops words
needing more than 3 Golay corrections (`--max-fec`). `ale-rx --help` lists the options.

`docs/rx-baseline.md` has the current scores on the test vectors.

## Many channels at once from the RSP2

`ale-multi` takes one wideband I/Q stream (CS16 on stdin, as phoenix-wwv's
`rsp2_stream.py` writes it), cuts out each USB channel, and decodes them all at the same
time, one thread per channel. No scanning.

```
scripts/ale_rsp2_live.sh --wwv --out ale.jsonl 5330.5 5346.5 5357 5371.5 5403.5
```

- The tuner sits at WWV − 100 kHz, as `rsp2_stream.py` sets it. At the default
  2 MS/s the span is 3900–5900 kHz (60 m and WWV 5 MHz). `--rate 6000000` spans about
  1900–7900 kHz. A channel outside the span is refused at start.
- `--wwv` runs `wwv_live` on the same stream through `tee`, so WWV timing comes from
  the same samples.
- Each word line carries `khz`, `in_sample` (the I/Q sample the word ended at) and
  `utc`. UTC comes from `rsp2_stream.py --anchor-out` once it is written (about 10 s in),
  marked `"time_from":"anchor"`; before that from the arrival clock (`"clock"`).
- Needs phoenix-wwv checked out (`--phoenix DIR` or `$PHOENIX_WWV`, default
  `~/phoenix-wwv`), SoapySDR with the SDRplay module, and `sdrplay.service`. The script
  starts the service and stops it on exit; `--no-service` leaves it alone.

**CPU, measured on saga:** a channel at 2 MS/s with the full ±500 Hz search costs about
42 % of one core; with `--offsets 0,-125,125` about 18 %. Memory is about 9 MB in all.
Watch the `ale-multi:` status line on stderr: if busy per channel times channels
approaches the core count, the stream will back up and rsp2_stream will drop samples.

Test without a radio: `tests/make_iq.py` builds a CS16 file with ALE WAVs placed on any
dial frequencies, plus noise and a carrier.

## Scanning a channel matrix (.qrg scan groups)

`ale-scan` owns the RSP2 (SDRplay API directly, no SoapySDR) and scans a MARS-ALE scan
group. Channels close together share one tuning window and are decoded at the same time;
the scanner hops only between windows.

```
python3 tools/qrg_plan.py FILE.qrg --list                       # scan groups
python3 tools/qrg_plan.py FILE.qrg --group 5 -o local/g5.plan   # plan one group
build/ale-scan --plan local/g5.plan -v > local/g5.jsonl
```

- **.qrg files and plans carry CUI frequencies.** `.gitignore` covers `*.qrg` in any
  case and the `local/` folder; keep plans and logs there. Nothing with a frequency
  from a .qrg goes into a commit.
- **Plan:** windows of 7 MHz IF bandwidth at 8 MS/s (12-bit), channels kept 15 kHz
  clear of the tuner's DC spot. NVIS groups fit in one window (no hopping); the wide
  groups need 2–4 windows.
- **Hop:** each window gets `dwell` seconds (default 2). A window holds while any of its
  channels shows ALE traffic (tones, a word, or word sync), until 1 s after it stops
  (`--hold-secs`), at most `--max-hold-secs` (120). A station joined mid-call is
  decoded from its next address word on.
- **Gain:** fixed, AGC off: `--lna 2 --ifgr 50` by default. Input defaults to the
  Hi-Z port (`--antenna H`), where Gangleri's fan dipole is connected through a balun.
  ADC overload is reported on stderr.
- **Sample-exact stream:** losses are read from the SDRplay API's own sample counter
  (`firstSampleNum`, reset flag) and filled with zeros of the same length; a reader that
  falls behind turns the oldest samples into fill too. Arrival times are never used to
  size a loss. A loss over 10 s restarts the timeline.
- **WWV clock sync:** `qrg_plan.py --wwv-khz auto --wwv-every-min 240 --wwv-mins 25`
  adds a WWV block; with `--wwv-live …/phoenix-wwv/build/wwv_live` ale-scan tunes
  WWV −100 kHz, decimates to 500 kS/s, writes an `--anchor-in` file (UTC of the first
  sample, from the API callback clock) and runs `wwv_live -f s16 -r 500000 -s 100000
  -g 32 --band-khz N` for the block, logging to `local/wwv/wwv_live.log`.
  The block ends on wwv_live's first `CLOCK {"confirmed":true,…}` line (phoenix-wwv
  `docs/WWV_LIVE.md`, "Clock"), or after `--wwv-first-mins` (40) the first time and the
  plan's minutes after that. The fix is kept in `local/wwv/clock.json` across restarts.
- **Word time:** with a fix, every word is stamped host time + `utc_minus_anchor_s`
  and carries `"clock":"wwv"`, the offset, its sigma and `clock_age_s`. Without one,
  `"clock":"host"`. Not corrected (wwv_live documents them as biases): the radio TCXO
  drift between fixes (about +3.9 ms/hour), the radio path delay and the callback
  latency.
- **Test without a radio:** `--replay CENTER_HZ=FILE` per window (CS16 from
  `tests/make_iq.py`, all on one timeline).

**CPU:** at 8 MS/s with `--offsets 0`, one channel costs about 12 % of a saga core
(i5-8600). Gangleri's Celeron N2930 is several times slower per core, so expect about
5–7 channels per window to keep up there. More channels in a window than that will drop
samples (marked `"gap":true` on words).

## On air: Gangleri + munin

- **Decoding runs on Gangleri first; munin takes the overflow** (`docs/decode-routing.md`).
- **Gangleri** (RSP2, Hi-Z fan dipole) runs `scripts/ale_scan_gangleri.sh PLAN` as user
  unit `ale-scan`: the radio, the hops, channel cutting and WWV blocks. Its own
  `ale-engine` (user unit `ale-engine`, `scripts/ale_engine_station.sh`, 127.0.0.1:7373)
  decodes every visit, makes the captures and runs their modem verdicts, into the data
  store. Deploy with `scripts/deploy_gangleri.sh`.
- **Everything of record stays on Gangleri; munin is only extra compute** (Alex,
  2026-11-26). munin runs `ale-engine` as the overflow engine (unit `ale-engine`, nice 19,
  idle I/O). Deploy it with `scripts/deploy_engine.sh`. It takes new visits while
  Gangleri's engine cannot keep up and sends their captures and verdicts back to
  Gangleri's store. Its words go back over the link. It keeps no audio and no records.
  `scripts/migrate_munin_records.sh` moves what munin held before into Gangleri's store,
  once.
- **Link:** Gangleri reaches munin over the LAN with its own ssh key, which munin
  accepts only for forwarding to 127.0.0.1:7373 (no shell); Host `munin-ale` in
  Gangleri's ssh config. User unit `ale-engine-link` holds that forward open on
  Gangleri's 127.0.0.1:7374 and systemd reopens it 10 s after it drops; `ale-scan` Wants
  and starts After it and `ale-engine`. All of them, with `ale-lqa` and `ale-health`, are
  installed by `scripts/install_scan_unit.sh`. `GALE_OWN_LINK=1` makes the launcher open a one-shot
  forward of its own instead, for running without the unit.
  `scripts/engine_tunnel.sh` is a relay through saga instead.
- **LQA database** on Gangleri: unit `ale-lqa` (`scripts/ale_records_station.sh lqa`)
  follows the day word logs into `lqa.sqlite` on the store (`install_scan_unit.sh --lqa`).
  Summary: `python3 -I tools/lqa_db.py --db DIR/lqa.sqlite --report` on Gangleri.
- **Health:** timer `ale-health` on Gangleri, every 5 min, writes `health.json` and,
  on any change, a line to `health.log`, both on the store (`install_scan_unit.sh
  --health`). It checks for: front end silent or not connected, decoding in ale-scan
  itself, ADC overloads, lost samples, a missing or stale WWV fix, and peaks over −3 dBFS.
- **Data captures (110A) for the m110a modem:** ale-engine records data transmissions
  on any scanned channel, as 8 kHz WAV plus a JSON
  sidecar (UTC start, length, trigger, channel, clock). Triggers: a flat wide block
  over 900–2700 Hz well above 200–450 Hz for 1 s (110A's 8-PSK at 2400 baud on
  1800 Hz), not while ALE is active on the channel; and 30 s after any ALE call. A
  capture holds the window (`--max-hold-secs 600` on Gangleri). File names carry the
  channel: they stay in the data store (or `local/fallback/` while it is down), never in a
  repo. Test signal: `tests/make_psk_wav.py`.
- **Archive to uror: retired 2026-11-29.** Alex ruled that uror is not used by stations:
  each terminal holds its own data store. saga's `gale-archive` timer and
  `tools/archive_to_uror.py` are gone (#13; `docs/rx-scheduler.md` section 8 keeps what it
  did, for the records already on uror). The health check warns when captures wait on a
  host over 3 h or it gets short of space. saga's dev gale-tx and modem build:
  `scripts/install_dev_modem.sh`.
- `docs/improvement-plan.md`: what to do next.

## Licence

GPL-3.0-or-later (`LICENSE`). Code under `sources/` keeps its own licence; see
`sources/SOURCES.md`.

## Layout

- `sources/` — reference ALE code: Alex's own, forks of it, and other ALE receivers on
  GitHub. `sources/SOURCES.md` lists where each tree came from, its commit and its licence.
- `docs/rx-comparison.md` — what each of those trees does on receive, and which to use.
- `src/` — greybeard-ale's own code. `ale-rx` is the headless receiver.
- `third_party/openALE/` — openALE's receive path, vendored.
- `tests/score_vectors.py` — scores a receiver on ale-core's test vectors.
