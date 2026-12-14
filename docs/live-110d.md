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
