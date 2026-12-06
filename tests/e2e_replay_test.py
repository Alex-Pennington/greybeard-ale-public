#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""End-to-end replay test (integration plan, stage 2): one channel of made wideband I/Q
holding an ALE call, a 110A message carrying MELPe and a 110D burst, through
ale-scan --replay -> ale-engine (captures, --on-capture tools/modem_verdict.py) -> modems
-> MELPe, compared with what was sent. Off-air, no radio, test-only frequencies.

The station sits OFFSET_HZ (+120 Hz) above the dial, as an off-frequency station would: ALE
finds it on its offset grid, the engine writes that offset into the capture sidecar, and
the modems (which capture only a few tens of Hz) are told it. On the channel, in order:

  1. the ALE vector call_dl1abc (a TO call): the scanner's words must be the words
     ale-rx decodes from the clean vector, in order;
  2. 110A MODE_110A carrying MELPe 2400 of the chain test's speech (tests/chain_test.py):
     the payload must be bit-exact and m110a_check's MELPe audio identical to decoding the
     bits sent;
  3. a 110D Appendix D burst from T5 (waveform 7, 8PSK 4800 bps, ultra-short): waveform
     and interleaver as sent and the text matching T5's README.

The call opens a capture ("after-link") that the data keeps open, so both bursts are in
it; its verdict (CAPTURE.modems.json) must be written by the engine's hook, with each
decoded burst's payload beside it (CAPTURE.m110a.1.bin, CAPTURE.m110d.1.bin) named in its
verdict with the size and sha256 of the file.

  e2e_replay_test.py --build build --rx110a M110A_RX --rx110d M110D_RX
                     --modem-src DIR --t5 local/testdata/T5 [--keep DIR]

Needs the private tools on saga (the MELPe reference coder and m110a_tx_file under
~/.local/lib/greybeard-ale), numpy and scipy. Prints one line per check and
"e2e_replay_test: PASS (N checks)"; exit 0 when every check passes, 1 otherwise.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

import numpy as np
from scipy.io import wavfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
LIB = Path(os.environ.get("GALE_LIB") or os.path.expanduser("~/.local/lib/greybeard-ale"))
MELPE, TX = LIB / "melpe-build" / "melpe", LIB / "m110a_tx_file"
VECTORS = ROOT / "sources" / "external" / "wave-owl__ale-core" / "vectors"
RATE, CENTER_KHZ, DIAL_KHZ = 256000, 5000.0, 5050.0   # test-only frequencies
OFFSET_HZ = 120.0
MODE_110A, MELPE_RATE = "2400L", 2400
T5_FILE = "28_WID07_4800bps_8PSK_USHORT.wav"
LEVEL_DBFS, NOISE_DBFS = -30.0, -60.0


def run(cmd, **kw):
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, timeout=1800, **kw)


def secs_of(wav):
    with wave.open(str(wav)) as w:
        return w.getnframes() / w.getframerate()


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def load_score_py(modem_src):
    spec = importlib.util.spec_from_file_location("score110d", Path(modem_src) / "test" / "110d" / "score.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def make_110a(d):
    """MELPe bits of the chain test's speech, 110A-modulated, as 8 kHz audio. Returns
    (bits, wav path, MELPe audio of the bits sent)."""
    sys.path.insert(0, str(HERE))
    import chain_test
    b = ["-b", "56"]
    chain_test.speech().tofile(d / "speech.raw")
    for cmd in ([MELPE, *b, "-q", "-r", MELPE_RATE, "-m", "A", "-i", d / "speech.raw", "-o", d / "sent.bit"],
                [MELPE, *b, "-q", "-r", MELPE_RATE, "-m", "S", "-i", d / "sent.bit", "-o", d / "ref.raw"],
                [TX, MODE_110A, d / "sent.bit", d / "tx48.pcm"]):
        r = run(cmd)
        if r.returncode:
            raise RuntimeError(f"{Path(str(cmd[0])).name} failed")
    from scipy.signal import resample_poly
    audio = resample_poly(np.fromfile(d / "tx48.pcm", dtype="<i2").astype(float), 1, 6)
    wavfile.write(d / "m110a.wav", 8000, (audio / np.max(np.abs(audio)) * 20000).astype("<i2"))
    return (d / "sent.bit").read_bytes(), d / "m110a.wav", np.fromfile(d / "ref.raw", dtype="<i2")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--build", default=str(ROOT / "build"))
    ap.add_argument("--rx110a", required=True)
    ap.add_argument("--rx110d", required=True)
    ap.add_argument("--modem-src", required=True)
    ap.add_argument("--t5", required=True)
    ap.add_argument("--keep", help="copy the captures and verdicts here")
    a = ap.parse_args()
    build = Path(a.build)
    fails, n = [], [0]
    if not (ROOT / "sources").exists():  # the public tree has no sources/
        print("e2e_replay_test: NOT RUN: sources/ not present (the wave-owl vectors are under it)")
        return 2

    def check(what, ok):
        n[0] += 1
        print(f"{'ok  ' if ok else 'FAIL'} {what}", flush=True)
        if not ok:
            fails.append(what)
        return ok

    for p in (build / "ale-scan", build / "ale-engine", build / "ale-rx", a.rx110a, a.rx110d, MELPE, TX,
              Path(a.t5) / T5_FILE):
        if not Path(p).exists():
            print(f"e2e_replay_test: NOT RUN: missing {Path(p).name}")
            return 2
    score = load_score_py(a.modem_src)
    row = next(r for r in score.parse_readme(str(Path(a.t5) / "README.md")) if r["file"] == T5_FILE)

    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        caps = d / "captures"
        caps.mkdir()
        # The three signals, as 8 kHz audio.
        ale_wav = VECTORS / "call_dl1abc.wav"
        want = [json.loads(l)["word"] for l in run([build / "ale-rx", ale_wav]).stdout.splitlines() if l.startswith("{")]
        bits, a_wav, ref_speech = make_110a(d)
        d_wav = d / "m110d.wav"
        score.resample_wav(str(Path(a.t5) / T5_FILE), str(d_wav), 8000)
        t_ale = 1.0
        t_a = t_ale + secs_of(ale_wav) + 1.5
        t_d = t_a + secs_of(a_wav) + 2.5
        total = t_d + secs_of(d_wav) + 6.0
        iq = d / "e2e.cs16"
        dial = DIAL_KHZ + OFFSET_HZ / 1e3
        r = run([sys.executable, "-I", HERE / "make_iq.py", iq, "--rate", RATE, "--center-khz", CENTER_KHZ,
                 "--secs", f"{total:.2f}", "--noise-dbfs", NOISE_DBFS,
                 *(f"{w}:{dial:.6f}:{LEVEL_DBFS}:{t:.3f}" for w, t in ((ale_wav, t_ale), (a_wav, t_a), (d_wav, t_d)))])
        print(f"timeline: ALE {t_ale:.1f} s, 110A {t_a:.1f} s, 110D {t_d:.1f} s, end {total:.1f} s")
        if not check("wideband I/Q made", r.returncode == 0):
            print(r.stderr[-300:])
            return 1
        plan = d / "e2e.plan"
        plan.write_text(f"rate {RATE}\ndwell 4\nwindow {int(CENTER_KHZ * 1e3)} {int(DIAL_KHZ * 1e3)}\n")
        hook = f"{sys.executable} -I {ROOT / 'tools' / 'modem_verdict.py'} --m110a {a.rx110a} --m110d {a.rx110d}"
        port = free_port()
        eng = subprocess.Popen([build / "ale-engine", "--listen", f"127.0.0.1:{port}", "--threads", "2",
                                "--captures", caps, "--on-capture", hook],
                               stdout=subprocess.DEVNULL, stderr=open(d / "engine.log", "w"), text=True)
        try:
            for _ in range(100):
                try:
                    socket.create_connection(("127.0.0.1", port), timeout=1).close()
                    break
                except OSError:
                    time.sleep(0.05)
            # (that probe connection counts as a front end that hung up; the engine waits for the next)
            scan = run([build / "ale-scan", "--plan", plan, "--replay", f"{int(CENTER_KHZ * 1e3)}={iq}",
                        "--engine", f"127.0.0.1:{port}", "--hold-secs", "1", "--threads", "2", "-v",
                        # at the radio's pace: faster, the engine trails and ale-scan's 10 s
                        # wait for it at the end of input cuts the last visit short
                        "--replay-realtime"])
            (d / "scan.log").write_text(scan.stderr)
            check(f"ale-scan replay ran to the end of the file (exit {scan.returncode})", scan.returncode == 0)
            words = [json.loads(l) for l in scan.stdout.splitlines() if l.startswith("{")]
            got = [w["word"] for w in words]
            check(f"ALE: the scanner's words are ale-rx's on the clean vector ({len(got)} of {len(want)})", got == want)
            offs = sorted({w["offset_hz"] for w in words})
            check(f"ALE: station found at its offset (offsets {offs}, station {OFFSET_HZ:+g} Hz)",
                  bool(offs) and all(abs(o - OFFSET_HZ) <= 30 for o in offs))
            # The engine's hook writes each capture's verdict: wait for them.
            deadline = time.time() + 600
            while time.time() < deadline:
                sides = [p for p in caps.glob("*.json") if not p.name.endswith((".m110a.json", ".modems.json"))]
                if sides and all(p.with_suffix(".modems.json").exists() for p in sides):
                    break
                time.sleep(1)
        finally:
            eng.send_signal(signal.SIGTERM)
            try:
                eng.wait(timeout=30)
            except subprocess.TimeoutExpired:
                eng.kill()
                eng.wait()
        sides = sorted(p for p in caps.glob("*.json") if not p.name.endswith((".m110a.json", ".modems.json")))
        check(f"one capture, closed with its sidecar ({len(sides)})", len(sides) == 1)
        if a.keep:
            shutil.rmtree(a.keep, ignore_errors=True)
            shutil.copytree(caps, a.keep)
            for f in ("engine.log", "scan.log"):
                if (d / f).exists():
                    shutil.copy(d / f, Path(a.keep) / f)
        if not sides:
            print(f"e2e_replay_test: FAIL ({len(fails)} of {n[0]} checks)")
            return 1
        side = json.loads(sides[0].read_text())
        check(f"capture sidecar: trigger {side.get('trigger')}, ALE offset {side.get('ale_offset_hz')} Hz",
              side.get("trigger") == "after-link" and abs(side.get("ale_offset_hz", 1e9) - OFFSET_HZ) <= 30)
        vp = sides[0].with_suffix(".modems.json")
        if not check("verdict written by the engine's --on-capture hook", vp.exists()):
            print(f"e2e_replay_test: FAIL ({len(fails)} of {n[0]} checks)")
            return 1
        v = json.loads(vp.read_text())
        check(f"verdict uses the ALE offset ({v.get('offset_hz')} Hz, from {v.get('offset_source')})",
              v.get("offset_source") == "ale")
        # 110A: payload and speech.
        m110a = json.loads(sides[0].with_suffix(".m110a.json").read_text())
        ok_a = [m for m in m110a["messages"] if m.get("success")]
        check(f"110A: one message decoded, mode {ok_a[0].get('mode') if ok_a else '-'}",
              len(ok_a) == 1 and ok_a[0].get("mode") == MODE_110A)
        if ok_a:
            rx = bytes.fromhex(ok_a[0].get("hex", ""))
            check(f"110A payload bit-exact ({len(bits)} bytes sent, {len(rx)} received)", rx[:len(bits)] == bits)
            speech = [f for f in ok_a[0].get("melpe_audio", []) if f".melpe{MELPE_RATE}." in f]
            out = None
            if speech:
                _, out = wavfile.read(caps / speech[0])
            k = min(len(ref_speech), len(out)) if out is not None else 0
            check(f"MELPe {MELPE_RATE} speech identical to decoding the bits sent ({k} samples)",
                  out is not None and k > 0 and np.array_equal(ref_speech[:k], out[:k]))
        # 110D: waveform, interleaver, text.
        vd = [x for x in v["verdicts"] if x["waveform"] == "110D"]
        md = v.get("m110d", {})
        check(f"110D: waveform {md.get('wid')} {md.get('interleaver')} (sent {row['wid']} {row['il']})",
              len(vd) == 1 and md.get("wid") == str(row["wid"]) and md.get("interleaver") == row["il"])
        text = md.get("text", "")
        check(f"110D: message text as sent ({len(text)} chars)",
              bool(vd) and vd[0]["success"] == 1 and score.unescape(text).startswith(score.unescape(row["text"])))
        # Payload files: one per decoded burst, named in its verdict, size and sha256 of the file.
        def payload(wf):
            got = [x for x in v["verdicts"] if x["waveform"] == wf and x.get("success")]
            if len(got) != 1 or "payload_file" not in got[0]:
                return got[0] if got else {}, None
            f = sides[0].parent / got[0]["payload_file"]
            return got[0], f.read_bytes() if f.exists() else None
        stem = sides[0].stem
        va, pa = payload("110A")
        check(f"110A payload file {va.get('payload_file')}: the decoded bytes, bit-exact with those sent",
              va.get("payload_file") == f"{stem}.m110a.1.bin" and pa is not None and bool(ok_a)
              and pa == bytes.fromhex(ok_a[0].get("hex", "")) and pa[:len(bits)] == bits
              and va.get("payload_kind") == "user data")
        vd1, pd = payload("110D")
        check(f"110D payload file {vd1.get('payload_file')}: the message bytes as sent",
              vd1.get("payload_file") == f"{stem}.m110d.1.bin" and pd is not None
              and pd.decode("latin-1") == score.unescape(text)
              and pd.decode("latin-1").startswith(score.unescape(row["text"])))
        for wf, vx, px in (("110A", va, pa), ("110D", vd1, pd)):
            check(f"{wf} payload: size and sha256 in the verdict match the file",
                  px is not None and vx.get("payload_bytes") == len(px)
                  and vx.get("sha256") == hashlib.sha256(px).hexdigest())
        check("no payload temp files left", not list(caps.glob(".*.tmp")))
    print(f"e2e_replay_test: {'PASS' if not fails else f'FAIL ({len(fails)} of {n[0]} checks)'}"
          + (f" ({n[0]} checks)" if not fails else ""))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
