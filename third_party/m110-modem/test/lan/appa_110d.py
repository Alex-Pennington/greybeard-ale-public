"""m110_lan with MIL-STD-188-110D Appendix D waveforms (ctest appa_lan_110d).

A DTE sends a message through one m110_lan configured for a 110D waveform; its transmit WAV is
the receive input of a second m110_lan, which delivers the message to a second DTE. Offline:
the audio goes by file. Appendix A has no field to choose the waveform, so the modem is
configured with --mode D<wid><U|S|M|L> (docs/110d-appa-lan.md) and the DTE reads the rate and
the blocking factor from Transmit Setup.

Per case
  tx    Transmit Setup carries the WID's data rate (Table D-XLIX) and the interleaver's input bits
        (Table D-XVII) as Tx rate and Tx blocking factor; the message (1.5 interleaver blocks
        for a long interleaver, 2.5 for a short one, 14000 bytes at most) is accepted and a WAV
        is written
  rx    the second modem (configured for D3S, which starts its 110D receiver; the waveform is read from
        the preamble) raises CARRIER DETECTED with the Rx data rate and Rx blocking factor of
        the waveform, delivers the same bytes FIRST ... LAST in packets of at most 4072 bytes,
        then NO CARRIER
The cases take every modulation (Walsh, BPSK, QPSK, 8PSK, 16-QAM, 32-QAM, 64-QAM, 256-QAM) with
a short interleaver, and a long one for five of them. The expected rate and blocking factor
are written here from the standard's tables, not read from the modem.

Also: a waveform the standard does not define (D14S, D0U) and 4800L are refused with exit 2.

Usage: python3 -I -B test/lan/appa_110d.py --server BUILD/bin/m110_lan --work DIR [--cases D3S,D3L]
"""
import argparse
import os
import struct
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import appa_dte as A  # noqa: E402  packets, CRC, handshake, server process

# name: (data rate bit/s, blocking factor bits), Tables D-XLIX and D-XVII at 3 kHz
EXPECT = {
    "D0S": (75, 40), "D0L": (75, 576),
    "D1S": (150, 96),
    "D3S": (600, 256), "D3L": (600, 4096),
    "D5S": (1600, 768),
    "D6S": (3200, 1536), "D6L": (3200, 24576),
    "D7S": (4800, 2304), "D7L": (4800, 36864),
    "D8S": (6400, 3072),
    "D9S": (8000, 3840),
    "D10S": (9600, 4608), "D10L": (9600, 73728),
    "D12S": (16000, 10240),
    "D13S": (2400, 1152),
}
DEFAULT = ",".join(["D0S", "D0L", "D1S", "D3S", "D3L", "D6S", "D6L", "D7S", "D8S", "D9S", "D10S", "D10L", "D12S"])
MAX_PACKET = 4072


def message(name, bf):
    blocks = 1.5 if name.endswith("L") else 2.5
    n = min(14000, int(bf / 8 * blocks))
    head = f"DE AAM402 {name} OVER APPENDIX A 110D ".encode()
    r = bytearray(head)
    seed = 12345 + len(name) * 7 + bf
    while len(r) < n:  # printable, so a failure reads in the log
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        r.append(32 + seed % 95)
    return bytes(r[:n])


def transmit_setup(pkts):
    for p in pkts:
        if p is not None and A.payload(p)[:1] == b"\x09":
            return struct.unpack(">II", A.payload(p)[1:9])
    return None


def case(a, name):
    rate, bf = EXPECT[name]
    tx = A.Server(a.server, a.work, f"d110_tx_{name}", ["--mode", name, "--rx-fast"])
    d = A.TcpDte(tx.tcp)
    try:
        setup = transmit_setup(A.handshake(d))
        A.check(setup == (rate, bf), "A.5.1.2.1 item 2, A.5.1.1.9, Tables D-XLIX, D-XVII",
                f"{name}: Transmit Setup gives Tx rate {rate} bps, Tx blocking factor {bf} bits ({setup})")
        msg = message(name, bf)
        A.send_message(d, msg)
        p, _ = A.wait_tx_state(d, 1, 180)
        wav = tx.wav_n(1)
        ok = p is not None and A.wait_file(wav, 120)
        A.check(ok, "A.5.1.2.5", f"{name}: {len(msg)} bytes transmitted to a WAV")
    finally:
        d.close()
        tx.stop()
    if not ok:
        return
    A.check(A.wav_ok(wav)[0], "brief", f"{name}: the WAV is 16-bit mono 48 kHz")

    rx = A.Server(a.server, a.work, f"d110_rx_{name}", ["--mode", "D3S", "--rx-fast", "--rx-in", wav])
    d = A.TcpDte(rx.tcp)
    try:
        A.handshake(d)  # the modem reads the file once a DTE is connected
        cds, data = A.collect_rx(d, 300)
        cd = [A.payload(p) for p in cds]
        up = [c for c in cd if c[1] == 1]
        A.check(len(up) == 1 and struct.unpack(">II", up[0][2:10]) == (rate, bf), "A.5.1.2.6 step 2, Figure A-6",
                f"{name}: one CARRIER DETECTED with Rx rate {rate} and Rx blocking factor {bf} "
                f"({[struct.unpack('>II', c[2:10]) for c in up]})")
        got = b"".join(A.payload(p)[14:] for p in data)
        orders = [A.payload(p)[1] for p in data]
        sizes = [len(A.payload(p)) - 14 for p in data]
        A.check(got == msg, "A.5.1.2.6 steps 3-5", f"{name}: the {len(msg)} bytes delivered exact ({len(got)} received)")
        A.check(orders and orders[0] in (1, 2) and orders[-1] in (2, 4) and all(o == 3 for o in orders[1:-1]),
                "A.5.1.2.6 steps 3-6", f"{name}: FIRST ... LAST in {len(data)} packet(s)")
        A.check(sizes and max(sizes) <= MAX_PACKET, "A.5.1.1.5", f"{name}: no packet over {MAX_PACKET} bytes (largest {max(sizes or [0])})")
        A.check(bool(cd) and A.payload(cds[-1])[1] == 0, "A.5.1.2.6 step 7", f"{name}: NO CARRIER after the last packet")
    finally:
        d.close()
        rx.stop()


def refused(a, mode):
    p = subprocess.run([a.server, "--mode", mode, "--tx-out", os.path.join(a.work, "refused_%d.wav")],
                       capture_output=True, text=True, timeout=30)
    A.check(p.returncode == 2, "brief: a waveform without a data path is refused", f"--mode {mode}: exit {p.returncode}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--server", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--cases", default=DEFAULT)
    a = ap.parse_args()
    os.makedirs(a.work, exist_ok=True)
    for mode in ("D14S", "D0U", "D3X", "4800L"):
        refused(a, mode)
    for name in a.cases.split(","):
        print(f"--- {name}", flush=True)
        case(a, name)
    print(f"\n{A.PASSED}/{A.PASSED + A.FAILED} 110D Appendix A LAN checks passed")
    return 0 if A.FAILED == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
