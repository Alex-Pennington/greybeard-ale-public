#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""gale-tx: turn a payload file into a MIL-STD-188-110A burst as 8 kHz audio.

It writes a WAV file and nothing else: no radio is keyed, no audio device is opened.

  gale-tx --waveform 110a --mode MODE --in PAYLOAD.bin --out BURST.wav
          [--carrier 1800] [--level-dbfs -6] [--lead-ms 200] [--tail-ms 200]
          [--service S]
  gale-tx --waveform 110d ...      refused: there is no 110D transmitter (exit 2)

MODE: 75S 75L 150S 150L 300S 300L 600S 600L 1200S 1200L 2400S 2400L 4800S, and the
Harris modes 600H 1200H. The output is 8000 Hz mono 16-bit PCM: lead silence, the whole
message (preamble, data, EOM, flush), tail silence. The payload bytes go out LSB first,
as m110a_rx prints them in hex=, and m110a_rx returns exactly them with eom=1.

Backends, both from the modem source in this repo (third_party/m110-modem):
  standard modes  m110a_tx_file (tools/m110a_tx/), 48 kHz. Built against the modem at
                  6014ff1 or later it sends the 110A EOM 4B65A5B2 and the 144-bit flush
                  itself (m110a_tx_file --ending answers eom+flush), and gale-tx gives it
                  the payload only. An older m110a_tx_file has no --ending, and gale-tx
                  appends the EOM and flush to the payload for it. Either way the message
                  has one EOM. 75S and 75L need the modem at d787ae9 or later: the
                  75 bps Walsh-set waveform, the same EOM, flush and zeros to the
                  interleaver block end as the modem's m110a_tx --mode 75S/75L.
  600H, 1200H     m110a_tx, 48 kHz; it sends its own 110C EOM and flush.
Both are resampled 48 kHz -> 8 kHz through a 3.4 kHz low-pass FIR.

--service S tags the burst with the service of the item it carries: a send carries its own
service (#18 section 2; docs/gale-tx.md, "The service"). --world is read as --service for one
release. The station-wide transmit world, and --tx-world with it, is retired. gale-tx is
installed alone and reads no table: whether a service may key is the station controller's
decision. The JSON line carries "service", and "world" with the same value for one release.
Without --service gale-tx writes the WAV as before, untagged.

On success: exit 0 and one JSON line on stdout,
  {"out": ..., "mode": ..., "bytes": N, "seconds": S, "sha256": "<of the WAV>"[, "service": S, "world": S]}.
On failure: a message on stderr, no output file. Exit 2 for a refused request (bad
argument, unsupported waveform or mode), 1 when a backend is missing or fails.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile

import numpy as np
from scipy.io import wavfile
from scipy.signal import firwin, hilbert, resample_poly

LIB = os.path.expanduser("~/.local/lib/greybeard-ale")
TX_FILE = os.environ.get("GALE_M110A_TX_FILE", f"{LIB}/m110a_tx_file")
HARRIS_TX = os.environ.get("GALE_M110A_TX", f"{LIB}/m110a-build/bin/m110a_tx")

STANDARD = ("75S", "75L", "150S", "150L", "300S", "300L", "600S", "600L", "1200S", "1200L", "2400S", "2400L",
            "4800S")
HARRIS = ("600H", "1200H")
DIGITAL_VOICE = ("600V", "1200V", "2400V")
REFUSED = {
    "4800L": "110A 4800 bps is uncoded and has no long interleaver; use 4800S",
    "2400V": "2400V (digital voice) is not offered: not a data mode",
}
# 110A EOM 4B65A5B2 as LSB-first bytes (m110a_rx find_eom), then the 144-bit flush.
EOM = bytes([0xD2, 0xA6, 0xA5, 0x4D])
FLUSH = bytes(18)
TX_RATE, RATE = 48000, 8000
DEFAULT_CARRIER = 1800.0  # both backends and m110a_rx's default
CARRIER_RANGE = (1200.0, 2800.0)  # the 2400-baud main lobe stays inside 0-4 kHz


# A service's name by the tables' rule (tools/services.py NAME_RE; gale-tx is installed alone,
# so the rule is repeated here). Valid means "has a table", which the controller checks.
SERVICE_NAME = re.compile(r"^[a-z][a-z0-9-]{0,15}$")
NOT_SERVICES = ("both",)


class Refused(Exception):
    """A request gale-tx will not carry out (exit 2)."""


class Failed(Exception):
    """A backend missing or failing (exit 1)."""


def lowpass_to_8k(x):
    """48 kHz -> 8 kHz: 3.4 kHz low-pass, Kaiser beta 8.6 (about 85 dB stop band by 4 kHz)."""
    taps = firwin(481, 3400, window=("kaiser", 8.6), fs=TX_RATE)
    return resample_poly(x, 1, TX_RATE // RATE, window=taps * (TX_RATE // RATE))


def first_eom_bit(data):
    """Bit position of the first EOM in the LSB-first bit stream of data, at any bit offset,
    as m110a_rx's find_eom searches it; len(data) * 8 when there is none."""
    bits = np.unpackbits(np.frombuffer(data, dtype=np.uint8), bitorder="little")
    pat = np.unpackbits(np.frombuffer(EOM, dtype=np.uint8), bitorder="little")
    if len(bits) < len(pat):
        return len(bits)
    hit = np.flatnonzero((np.lib.stride_tricks.sliding_window_view(bits, len(pat)) == pat).all(1))
    return int(hit[0]) if len(hit) else len(bits)


def need(path, what):
    if not os.access(path, os.X_OK):
        raise Failed(f"{what} not found at {path}")


def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if p.returncode != 0:
        tail = (p.stderr or p.stdout).strip().splitlines()[-1:] or ["(no output)"]
        raise Failed(f"{os.path.basename(cmd[0])} exited {p.returncode}: {tail[0]}")


def backend_ends_message():
    """True when m110a_tx_file sends the 110A EOM and flush itself (--ending answers
    eom+flush); False for an older build, which has no --ending and exits 2."""
    p = subprocess.run([TX_FILE, "--ending"], capture_output=True, text=True, timeout=60)
    return p.returncode == 0 and p.stdout.strip() == "eom+flush"


def standard_48k(mode, payload, work, carrier):
    need(TX_FILE, "m110a_tx_file (tools/m110a_tx/build.sh)")
    src, pcm = os.path.join(work, "in.bin"), os.path.join(work, "tx48.pcm")
    with open(src, "wb") as f:
        f.write(payload if backend_ends_message() else payload + EOM + FLUSH)
    run([TX_FILE, mode, src, pcm])
    x = np.fromfile(pcm, dtype="<i2").astype(float) / 32768.0
    if carrier != DEFAULT_CARRIER:  # m110a_tx_file sends at 1800 Hz: shift the analytic signal
        x = np.real(hilbert(x) * np.exp(2j * np.pi * (carrier - DEFAULT_CARRIER) * np.arange(len(x)) / TX_RATE))
    return x


def harris_48k(mode, payload, work, carrier):
    need(HARRIS_TX, "m110a_tx (the modem repo's Harris transmitter)")
    src, wav = os.path.join(work, "in.bin"), os.path.join(work, "tx48.wav")
    with open(src, "wb") as f:
        f.write(payload)
    run([HARRIS_TX, "--mode", mode, "--bytes", src, "--lead", "0", "--tail", "0",
         "--carrier", f"{carrier:g}", wav])
    sr, x = wavfile.read(wav)
    if sr != TX_RATE:
        raise Failed(f"m110a_tx wrote {sr} Hz, expected {TX_RATE}")
    return x.astype(float) / 32768.0


def build(a):
    service = getattr(a, "service", None)
    if service is not None and (not SERVICE_NAME.match(service) or service in NOT_SERVICES):
        raise Refused("--service: a service's name (a-z, 0-9 and -, starting with a letter, at most 16; "
                      "never both)")
    if a.waveform == "110d":
        raise Refused("110D is not supported: the modem repo (pennington_m110a_demod) has a 110D "
                      "receiver (m110d_rx) and no 110D transmitter")
    mode = (a.mode or "").upper()
    if not mode:
        raise Refused("--mode is required for --waveform 110a")
    if getattr(a, "digital_voice", False):
        if mode not in DIGITAL_VOICE:
            raise Refused(f"choose a digital voice mode: {' '.join(DIGITAL_VOICE)}")
    elif mode in REFUSED:
        raise Refused(f"mode {mode}: {REFUSED[mode]}")
    elif mode not in STANDARD + HARRIS:
        raise Refused(f"unknown mode {a.mode}; one of {' '.join(STANDARD + HARRIS)}")
    if not CARRIER_RANGE[0] <= a.carrier <= CARRIER_RANGE[1]:
        raise Refused(f"--carrier {a.carrier:g} Hz is outside {CARRIER_RANGE[0]:g}-{CARRIER_RANGE[1]:g} Hz")
    if not -60.0 <= a.level_dbfs <= 0.0:
        raise Refused(f"--level-dbfs {a.level_dbfs:g} is outside -60..0")
    if a.lead_ms < 0 or a.tail_ms < 0 or a.lead_ms > 60000 or a.tail_ms > 60000:
        raise Refused("--lead-ms and --tail-ms must be 0..60000")
    try:
        with open(a.inp, "rb") as f:
            payload = f.read()
    except OSError as e:
        raise Refused(f"cannot read --in: {e.strerror}: {a.inp}")
    if not payload:
        raise Refused(f"empty payload: {a.inp}")
    at = first_eom_bit(payload + EOM)
    if at < 8 * len(payload):
        raise Refused(f"the payload holds the 110A EOM bit pattern at bit {at}; the receiver would end the "
                      "message there")

    out_dir = os.path.dirname(os.path.abspath(a.out))
    if not os.path.isdir(out_dir):
        raise Refused(f"no such directory for --out: {out_dir}")
    # Scratch beside the output: never a shared temp directory.
    with tempfile.TemporaryDirectory(prefix=".gale-tx.", dir=out_dir) as work:
        x48 = (harris_48k if mode in HARRIS else standard_48k)(mode, payload, work, a.carrier)
        y = lowpass_to_8k(x48)
        peak = np.max(np.abs(y))
        if not peak > 0:
            raise Failed("the backend wrote silence")
        y *= 10 ** (a.level_dbfs / 20) / peak
        y = np.concatenate([np.zeros(round(a.lead_ms * RATE / 1000)), y, np.zeros(round(a.tail_ms * RATE / 1000))])
        pcm = np.clip(np.round(y * 32767), -32768, 32767).astype("<i2")
        tmp = os.path.join(work, "out.wav")
        wavfile.write(tmp, RATE, pcm)
        os.replace(tmp, a.out)
    with open(a.out, "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()
    res = {"out": a.out, "mode": mode, "bytes": len(payload), "seconds": round(len(pcm) / RATE, 3),
           "sha256": digest}
    if service is not None:
        res["service"] = res["world"] = service  # world: the same value, for one release
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(prog="gale-tx", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--waveform", required=True, choices=("110a", "110d"))
    ap.add_argument("--mode", help="110A mode, e.g. 2400S, 600L, 1200H")
    ap.add_argument("--digital-voice", action="store_true",
                    help="enable 110D Table XI digital voice designations on the serial-tone bearer")
    ap.add_argument("--wid", type=int, help="110D waveform ID (110D is refused)")
    ap.add_argument("--interleaver", choices=("S", "M", "L", "VL"), help="110D interleaver (110D is refused)")
    ap.add_argument("--in", dest="inp", required=True, metavar="PAYLOAD.bin")
    ap.add_argument("--out", required=True, metavar="BURST.wav")
    ap.add_argument("--carrier", type=float, default=DEFAULT_CARRIER, help="Hz (default 1800)")
    ap.add_argument("--level-dbfs", type=float, default=-6.0, help="peak level, dBFS (default -6)")
    ap.add_argument("--lead-ms", type=float, default=200.0, help="silence before the burst (default 200)")
    ap.add_argument("--tail-ms", type=float, default=200.0, help="silence after the burst (default 200)")
    ap.add_argument("--service", "--world", dest="service", metavar="S",
                    help="the service of the item the burst carries (--world: the same, for one release)")
    a = ap.parse_args(argv)
    try:
        res = build(a)
    except Refused as e:
        print(f"gale-tx: {e}", file=sys.stderr)
        return 2
    except (Failed, OSError, subprocess.TimeoutExpired) as e:
        print(f"gale-tx: {e}", file=sys.stderr)
        return 1
    print(json.dumps(res))
    return 0


if __name__ == "__main__":
    sys.exit(main())
