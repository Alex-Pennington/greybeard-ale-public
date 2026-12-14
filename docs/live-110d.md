# Live Appendix D receive

The two station live-110a units want their matching live-110d unit and pass
`--no-110d` to avoid decoding twice. Standalone live_110a retains its combined
mode. Har uses draws857 and Gangleri uses ft897d. Each live-110d unit joins
the [same RTP/RTCP group](live-110a.md) independently, under the same
engineering takeover condition. A receiver exit fails only live-110d.
Systemd retries after five seconds.

The recorder's `gale_rx._start_passes` and live-110d both use the mapped
`m110d_rx --stream` and 8 kHz mono PCM. Live receive uses the same 1:6
polyphase filter with overlap and feeds a continuous WAV pipe. The modem
flushes a report per transmission. Install the matching modem build for the
preamble time, rate and blocking factor from the WID and interleaver.

The live socket receives the decoded bytes, radio, mode, completion verdict
and RTCP sample times. As in combined mode, blocks without EOM carry
`no-eom` and gale-rx withholds them from SIS. The existing controller selects
the service and checks for own transmissions. The receiver retains its
default 120 s message limit and adaptive decode retry interval.

The loopback test uses a fixed synthetic WAV generated with
`m110d_tx --wid 7 --interleaver s --text 'Appendix D loopback payload' --rate 8000 --lead 0.3 --tail 0.2 -o tests/fixtures/appd.wav`.

## Bug journal for #236, 2026-12-14

Both live receivers reported sync followed by `no-eom` on most 30-byte
D8–D12 bursts. All D13 bursts passed. No earlier successful live grid was
available. The send, modem and live receive sources match the reported revision.

Run `python3 -I tools/harness.py run unit:live-110d --no-reuse`.
`LiveD.test_gale_tx_grid` sends 30, 34 and 94 bytes through gale-tx,
the gale-key playback conversion, live-110d's audio filter and a continuous
`m110d_rx --stream` per size. It checks the reported mode, EOM verdict and
exact payload for U/S/M/L on every WID from 8 through 13. All 72 cases
passed, including EOM across a block boundary at 34 bytes for D13U and
94 bytes for D8U.

| Hypothesis | Check | Finding |
|---|---|---|
| RX search stops too early | Inspect `appd_rx.h::find_eom` and loop back 30 bytes | RX scans accumulated decoded bits. All 24 clean cases returned the exact payload and EOM. |
| TX truncates the marker | Inspect `appd_tx.h::tx_input_bits` and block lengths | TX appends 32 bits before rounding up and zero filling. All 272 bits fit even the smallest block in this grid (D13U, 288 bits). |
| Channel errors can explain the split | Add synthetic noise before the live filter | All 24 synced. D8S through D12L lacked EOM. D8U had EOM with corrupted data. All four D13 payloads were exact. |

For the noise control, send `bytes(range(30))` in ascending WID order,
U/S/M/L, one stream per burst. Use one NumPy `default_rng(236)` across
the grid. Add independent zero-mean Gaussian samples to gale-key's output
with standard deviation 1.15 times that of the gale-tx samples excluding
lead and tail. Round and saturate to signed 16-bit PCM, then append two
seconds of silence. This demonstrates a possible failure mechanism. The
live cause remains open pending a failing receive recording and matching
transmit WAV and payload. No verification rule changed.

MIL-STD-188-110D Appendix D references come from the vendored modem's
`docs/110d-appd-tx.md`, `docs/110d-appd.md` and `src/m110d/appd_tables.h`.
Tables D-XV and D-XVI identify WID and interleaver, D-XXXVII and D-LI
give block geometry and increments, and D-XLIX gives rates. WID 13 uses
QPSK at 2,400 bit/s. WIDs 8–12 use QAM at 6,400–16,000 bit/s. Sections
D.5.4.3 and D.5.4.5.1 cover EOM placement and detection. Direct PDF
verification of these citations is still needed.
