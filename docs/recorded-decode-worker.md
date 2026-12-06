# Recording decode worker

The live RTP receiver delivers bursts to the controller on the station. The recording worker
runs on the compute host and reads closed recordings on the data store. Its decoder reuses
the existing recording passes, with a wider, finer 110A offset search. The recording result
goes to the store's existing capture catalogue. Live SIS delivery, ARQ and ALE reply handling
continue through the station's live receiver.

## Enable and run

Set `recorded-decode-worker = yes` in the recorder's `gale-rx.conf`, with `decode = yes` and
`events = yes`. The recorder uses the service's existing `receive.overflow_engine` setting
to select recordings. Services without permission keep their local recording decode. The
mover transfers the selected FLAC and sidecar after the recording closes and settles. It
stamps the sidecar with the source digest as `decode_pending`. While the compute host is
unavailable, the recording waits on the store.

Expose the terminal's data store to the compute account through an approved mount. Give
that account read access to the recording tree and RX event log and write access to the
radio's `captures` directory. Create the capture directory if the account cannot create
directories at the radio folder. Use a dedicated account-owned mode-0700 scratch directory
outside `/tmp`, `/var/tmp` and `/dev/shm`. Keep the same scratch directory across invocations.
T2's `store` check reads Gangleri's side only; it does not check the munin compute account's own mount.

```sh
python3 -I tools/recorded_decode.py \
  --recordings "$RADIO_RECORDINGS_DIR" --scratch "$WORKER_SCRATCH" --bin-dir "$DECODER_BIN_DIR"
```

This command drains pending recordings in order. It runs at nice 19, pins the worker and
modem children to one CPU, handles one recording at a time, and allows one hour per decode.
A second invocation on the compute host exits while a worker is active, including
when it names a different scratch directory or radio folder. The worker reads the
committed FLAC through the mount. Intermediate
WAVs and decoder files are private and cleaned up after each job. A new invocation clears
private job directories left by an abrupt stop before starting more work.

## Results and retry

The worker checks the recording digest before and after decoding. It verifies returned
payloads and decoder artifacts on the data store and publishes `CAPTURE.modems.json` last
using an atomic rename. The listing records the source SHA-256, decoder profile, modem digest,
and returned artifacts. Publication completes the pending job. A retry with the same source
reuses that listing. A source mismatch or a conflicting listing fails without replacing the
listing. The worker exits nonzero if a job could not be verified or finished.

A complete live decode contributes its sample timestamp and full payload SHA-256 through the
RX event writer. Within a recording's radio and sample-time interval, waveform, mode and full
payload SHA-256 pair one recording verdict with at most one live observation. The resulting
verdict has both entries in `sources`. Different payloads remain separate, and unmatched live
observations appear in `live_only`. Before the mover commits a recording, it snapshots matching
live observations from the recorder's private fallback log in the recording sidecar. The
worker joins that evidence with the store's event log and counts an observation present in
both only once. Completed listings remain immutable. Observations that arrive after their
source has been read are outside the snapshot.

## T1

Build the three real modem executables outside the checkout and use a private bench data
directory outside the system temporary directories.

```sh
cmake -S third_party/m110-modem -B "$BENCH_BUILD_DIR" -DCMAKE_BUILD_TYPE=Release
cmake --build "$BENCH_BUILD_DIR" --target m110a_rx modem_tx_wav m110_lan
cmake -E copy third_party/m110-modem/test/rx/reencode_check.py "$BENCH_BUILD_DIR/bin/"
RECORDED_DECODE_BIN="$BENCH_BUILD_DIR/bin" RECORDED_DECODE_WORK="$BENCH_DATA_DIR" \
  python3 -I tests/test_recorded_decode.py
```

The bench sends generated bursts over simulated RTP air and saves the same audio as FLAC.
It checks live recovery of the first burst, recording recovery of both bursts, full-digest
correlation using private fallback evidence, idempotent publication and rejection of a source
hash mismatch. It interrupts a real decode and checks scratch cleanup and the absence of
a published result before retry. It also checks cleanup after successful and failed decodes.
