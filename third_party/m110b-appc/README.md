# m110b-appc

Receiver for the MIL-STD-188-110B Appendix C / STANAG 4539 HF serial waveform (3200, 4800, 6400,
8000, 9600 and 12800 bit/s; ultra short to very long interleavers). Modem layer only: it finds each
burst in a recording, equalizes it, decodes it and hands back the bytes with a per-burst report.

- Build, API, CLI and limits: [INTEGRATION.md](INTEGRATION.md)
- What was read from the standard and what was inferred: [docs/SPEC-NOTES.md](docs/SPEC-NOTES.md)
- Simulator results per 1000 trials: [docs/RESULTS.md](docs/RESULTS.md)

The transmitter in `src/appc_tx.*` exists only to write test WAV files for loopback and
channel-simulator tests. Nothing in this repository keys a radio or opens a sound device.
