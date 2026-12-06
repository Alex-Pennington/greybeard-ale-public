#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Score ale3g-gen (3G ALE transmit, stage 9 step 3; docs/ale3g.md) against our own receiver
and against the T9 recordings. Prints no file names and no on-air contents.

  ale3g_gen_score.py roundtrip GEN DETECT DECODE WORK [--snr clean,6,3] [--seeds 3]
                     [--channel awgn|good|moderate|poor] [--jobs 2]
      Each burst of SUITE (every type and PDU the generator makes) is generated, put through
      the channel at each SNR (white noise; SNR in 3 kHz), and run through ale3g-detect and
      ale3g-decode. A burst is found when a detection of its type starts within 0.1 s of its
      first symbol; decoded when ale3g-decode's line for it has verdict "pass" and every
      decoded field equals what was sent. Every other detection is mistyped when it starts
      within 0.1 s of a burst (of another type), false otherwise; a "pass" whose fields
      differ is a wrong decode. One line per type and condition, then
      "gen roundtrip CH SNR: found F/N, decoded D/N, wrong W, mistyped M, false X".
      good, moderate and poor are the CCIR Watterson channels (two equal paths, 0.5 ms /
      0.1 Hz, 1 ms / 0.5 Hz, 2 ms / 1 Hz), each seed a new fading draw.
  ale3g_gen_score.py retx GEN DETECT DECODE WORK [--snr 13,10,6] [--seeds 5] [--tx 4]
                     [--channel awgn|good|moderate|poor] [--jobs 2]
      Each BW2 datagram of SUITE is sent as --tx Forward Transmissions in one recording, FTcount
      counting up from SUITE's, each with Edition 1's coded block and rotation (13.6.5, 13.6.6),
      every packet in the position it held (7.1.5.2), 1.5 s apart where the HDL_ACK would be.
      Each BW3 packet of SUITE likewise, as LDL sends it again until it is acknowledged
      (7.2.5.2), FTcount from 0, so the coded block alternates (13.7.3).
      The channel and the noise (SNR in 3 kHz, from the first transmission's power) run over the
      whole recording. A packet is delivered once a transmission's decode has it passing its
      CRC-32 with the fields sent; a datagram once all its packets are. One line per condition:
      "gen retx CH SNR TYPE: datagrams after 1..T transmissions D1/N .. DT/N, wrong W, mistyped M,
      false X", W counting packets that pass with other fields.
  ale3g_gen_score.py noise GEN DETECT DECODE WORK [--mins 30] [--seed 7]
      White noise with SUITE's bursts mixed in at 12, 6, 3 and 0 dB in turn, 2 to 10 s apart:
      "gen noise: B bursts in M min: found F/B, decoded D/B, wrong W, mistyped M, false X".
  ale3g_gen_score.py zero GEN DECODE WORK
      The all-zero payloads of BW5, BW1 and BW0, and a near-zero BW5, clean, through
      ale3g-decode. Each passes its CRC (13.3: the register starts at zero). The all-zero BW5 is
      no FLSU or FTM PDU (5.3) and must fail; the all-NAK HDL_ACK (7.1.5.2) and the all-zero
      RLSU_Handshake (6.3.2) are PDUs and must pass with their fields. One line per case, then
      "gen zero: as the standard allows K/N".
  ale3g_gen_score.py silence GEN DECODE WORK
      BW0 and BW1 whose data carries no signal, beside real ones. Soft values that carry nothing
      decode to the all-zero payload, which passes every CRC (13.3) and is a PDU for both types.
      Real all-zero and non-zero BW0 and BW1, clean and at 6 and 0 dB (3 seeds), must pass with
      their fields, and so must a BW0 cut halfway through its data. A BW0 cut where its data
      starts, or whose data is replaced by digital silence or by noise, and a BW1 cut where its
      data starts, must not pass. One line per case, then "gen silence: as expected K/N".
  ale3g_gen_score.py interop GEN DECODE DIR [--truth tests/ale3g_truth.json]
      For each T9 burst that ale3g-decode decodes with its check passing (BW2: per packet),
      the decoded fields go back into ale3g-gen, and its channel symbols are compared with
      the decoder's hard decisions on the recording (ale3g-decode --symbols): one line per
      burst, then "T9 interop: data symbols A/T in K bursts (preamble P/Q), fields equal E/K".

Exit 0 when the scoring ran, 1 when a program failed or a truth file is missing from DIR.
"""
import argparse
import concurrent.futures
import hashlib
import json
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
FS = 8000
BAUD = 2400.0
TOL = 0.1
SHOW_FALSE = False

# Every burst the generator makes. Made-up test addresses; every text starts "DE AAM402".
SUITE = [
    ("BW5", ["dest=101", "src=202", "type=0", "arg1=63", "arg2=19"]),
    ("BW5", ["dest=101", "src=202", "type=3", "arg1=63", "arg2=24"]),
    ("BW5", ["protocol=ftm", "priority=1", "dest=303", "src=404", "type=1", "arg1=12", "arg2=20"]),
    ("BW5", ["dest=505", "src=606", "addr_type=1", "xn=1", "type=2", "arg1=0", "arg2=3"]),
    ("BW5", ["dest=1023", "src=0", "type=5", "arg1=12", "arg2=34"]),
    ("BW1", ["pdu=tm", "dest=101", "src=202", "type=0", "arg=19"]),
    ("BW1", ["pdu=eot", "case=eom"]),
    ("BW1", ["pdu=eot", "case=abort"]),
    ("BW1", ["pdu=ack", "mask=110011110000111100001010"]),
    ("BW0", ["pdu=call", "called_member=21", "caller_member=33", "call_type=2", "caller_group=6"]),
    ("BW0", ["pdu=handshake", "link_id=5", "command=2", "argument=17"]),
    ("BW0", ["pdu=broadcast", "countdown=3", "call_type=2", "channel=40"]),
    ("BW0", ["pdu=scanning", "member=21", "group=9"]),
    ("BW0", ["pdu=notification", "status=4", "member=33", "group=6", "xn=1"]),
    ("BW2", ["ftcount=0", "text=DE AAM402 BW2 TEST, ONE PACKET"]),
    ("BW2", ["ftcount=5", "text=" + "DE AAM402 BW2 TEST, A LONGER DATAGRAM IN FOUR PACKETS. " * 15]),
    ("BW2", ["ftcount=39", "block=0", "rotation=0", "text=DE AAM402 BW2 AS THE T9 FILE SENDS IT"]),
    ("BW3", ["n=64", "block=0", "text=DE AAM402 BW3 N=64"]),
    ("BW3", ["n=128", "block=1", "text=DE AAM402 BW3 N=128"]),
    ("BW3", ["n=256", "block=0", "text=DE AAM402 BW3 N=256"]),
    ("BW3", ["n=480", "block=1", "text=DE AAM402 BW3 N=480"]),
    ("BW3", ["n=512", "block=0", "text=DE AAM402 BW3 N=512"]),
    ("BW3", ["n=512", "block=1", "variant=t9file", "text=DE AAM402 BW3 N=512, THE T9 FILE VARIANT"]),
]
WATTERSON = {"good": (0.5, 0.1), "moderate": (1.0, 0.5), "poor": (2.0, 1.0)}  # delay ms, spread Hz


def run(cmd, timeout=1800):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, timeout=timeout)
    if r.returncode:
        raise RuntimeError(f"{Path(str(cmd[0])).name} exit {r.returncode}: {r.stderr.strip()[:200]}")
    return [json.loads(line) for line in r.stdout.splitlines() if line.strip()]


def gen(exe, typ, args, out=None, lead_ms=10, tail_ms=10):
    cmd = [exe, typ, *args, "--symbols", "--lead-ms", lead_ms, "--tail-ms", tail_ms]
    if out:
        cmd += ["--out", out]
    return run(cmd)[0]


def read_wav(p):
    with wave.open(str(p)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(float) / 32768.0


def write_wav(p, x):
    peak = np.max(np.abs(x)) if len(x) else 0
    y = x * (0.5 / peak) if peak > 0 else x
    with wave.open(str(p), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(FS)
        w.writeframes(np.clip(np.round(y * 32767), -32768, 32767).astype("<i2").tobytes())


def watterson(x, delay_ms, spread_hz, rng):
    """Two equal paths, each a complex Gaussian fading process with a Gaussian Doppler
    spectrum of the given spread (two sigma), applied to the analytic signal."""
    from scipy.signal import hilbert
    xa = hilbert(x)
    n = len(x)
    d = int(round(delay_ms * FS / 1000))
    fsl = 200.0  # the fading processes are made at 200 Hz, then interpolated
    sf = spread_hz / 2
    st = 1 / (2 * np.sqrt(2) * np.pi * sf)
    k = np.arange(-int(4 * st * fsl) - 1, int(4 * st * fsl) + 2) / fsl
    h = np.exp(-k ** 2 / (2 * st ** 2))
    m = int(n / FS * fsl) + len(h) + 4
    y = np.zeros(n, complex)
    for path in range(2):
        w = rng.standard_normal(m + len(h)) + 1j * rng.standard_normal(m + len(h))
        g = np.convolve(w, h, "valid")[:m]
        g /= np.sqrt(np.mean(np.abs(g) ** 2))
        t = np.arange(n) / FS * fsl
        gi = np.interp(t, np.arange(m), g.real) + 1j * np.interp(t, np.arange(m), g.imag)
        xs = xa if path == 0 else np.concatenate([np.zeros(d), xa[:n - d]])
        y += gi * xs
    return (y / np.sqrt(2)).real


def add_noise(x, sig_power, snr_db, rng):
    """White noise at snr_db in 3 kHz: of the noise power across 0..4 kHz, 3/4 falls in 3 kHz."""
    var = sig_power / 10 ** (snr_db / 10) / 0.75
    return x + rng.standard_normal(len(x)) * np.sqrt(var)


def seq_from(p):
    """The 17-bit Sequence Number from ale3g-decode's packet fields (Table 7.1.4.1-2)."""
    k = p["packet"]
    if k == "first":
        return 1 << 15
    s = (p["user_bytes"] - 1) << 6
    if k == "only":
        return (1 << 16) | (1 << 15) | s
    return ((1 << 16) if k == "last" else 0) | s | p.get("packet_number", 0)


def fields_equal(g, d):
    """True when every field ale3g-decode reports equals what ale3g-gen sent."""
    m = g["mode"]
    if m in ("BW0", "BW1", "BW5"):
        if d.get("bits") != g["bits"]:
            return False
        bits = g["bits"]
        if m == "BW0" and bits[:2] == "10" and int(bits[2:8], 2) < 60:
            return d.get("pdu") == {
                "pdu": "RLSU_Call",
                "called_member": int(bits[2:8], 2),
                "call_type": int(bits[8:11], 2),
                "caller_member": int(bits[11:17], 2),
                "caller_group": int(bits[17:22], 2),
            }
        return True
    p = d.get("pdu") or {}
    if m == "BW2":
        if p.get("ftcount_pn") != g["ftcount"] or p.get("num_packets") != g["num_packets"]:
            return False
        for gp, dp in zip(g["packets"], p["packets"]):
            if dp["crc"] != "pass" or dp["coded_block"] != g["coded_block"] or dp["rotation"] != g["rotation"]:
                return False
            if dp["payload_hex"] != gp["payload_hex"] or seq_from(dp) != gp["seq"]:
                return False
        return True
    if m == "BW3":
        return (p.get("n") == g["n"] and p.get("coded_block") == g["coded_block"] and p.get("control") == g["control"]
                and p.get("payload_hex") == g["packet"]["payload_hex"] and seq_from(p) == g["packet"]["seq"]
                and p.get("interleaver") == g["interleaver"])
    return False


def score(dets, decs, truth):
    """truth: [(mode, start_s, gen_json)]. Returns found, decoded, wrong, mistyped, false: a
    detection that matches no burst is mistyped when it starts within TOL of one (of another
    type), and false otherwise (nothing was sent there)."""
    used, found = set(), 0
    for typ, t0, _ in truth:
        for i, d in enumerate(dets):
            if i not in used and d["mode"] == typ and abs(d["start_s"] - t0) <= TOL:
                used.add(i)
                found += 1
                break
    mistyped = sum(1 for i, d in enumerate(dets)
                   if i not in used and any(abs(d["start_s"] - t[1]) <= TOL for t in truth))
    false = len(dets) - len(used) - mistyped
    if SHOW_FALSE:
        for i, d in enumerate(dets):
            if i not in used:
                near = min(truth, key=lambda t: abs(t[1] - d["start_s"]))
                print(f"  false: {d['mode']} at {d['start_s']:.2f} s, confidence {d['confidence']:.2f}; nearest burst "
                      f"{near[0]} at {near[1]:.2f} s", file=sys.stderr)
    dused, decoded, wrong = set(), 0, 0
    for typ, t0, g in truth:
        for i, d in enumerate(decs):
            if i not in dused and d["mode"] == typ and abs(d["start_s"] - t0) <= TOL:
                dused.add(i)
                if d["verdict"] == "pass":
                    if fields_equal(g, d):
                        decoded += 1
                    else:
                        wrong += 1
                break
    return found, decoded, wrong, mistyped, false


def roundtrip(a):
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    lead, tail = 1.0, 0.5
    clean = []
    for i, (typ, args) in enumerate(SUITE):
        p = work / f"gen_{i:02d}.wav"
        g = gen(a.gen, typ, args, p, lead_ms=lead * 1000, tail_ms=tail * 1000)
        x = read_wav(p)
        s0 = int(round(lead * FS))
        s1 = s0 + int(round(g["symbols_n"] / BAUD * FS))
        clean.append((typ, g, x, float(np.mean(x[s0:s1] ** 2))))
    conds = [s.strip() for s in a.snr.split(",") if s.strip()]
    jobs = []
    for c in conds:
        for seed in range(a.seeds if (c != "clean" or a.channel != "awgn") else 1):
            for i, (typ, g, x, pw) in enumerate(clean):
                jobs.append((c, seed, i))

    def one(job):
        c, seed, i = job
        typ, g, x, pw = clean[i]
        rng = np.random.default_rng(1000 * seed + i + 17)
        y = x
        if a.channel != "awgn":
            y = watterson(x, *WATTERSON[a.channel], rng)
        if c != "clean":
            y = add_noise(y, pw, float(c), rng)
        p = work / f"rt_{a.channel}_{c}_{seed}_{i:02d}.wav"
        write_wav(p, y)
        dets = run([a.detect, p])
        decs = run([a.decode, p])
        p.unlink()
        return job, score(dets, decs, [(typ, lead, g)])

    res = {}
    with concurrent.futures.ThreadPoolExecutor(max(1, a.jobs)) as ex:
        for job, r in ex.map(one, jobs):
            res[job] = r
    print(f"{'channel':9s} {'SNR':>5s} {'type':4s} {'bursts':>6s} {'found':>5s} {'decoded':>7s} {'wrong':>5s} "
          f"{'mistyped':>8s} {'false':>5s}")
    for c in conds:
        tot = [0, 0, 0, 0, 0, 0]
        for typ in ("BW0", "BW1", "BW2", "BW3", "BW5"):
            rows = [r for (cc, _, i), r in res.items() if cc == c and clean[i][0] == typ]
            if not rows:
                continue
            f, d, w, m, x = (sum(r[k] for r in rows) for k in range(5))
            print(f"{a.channel:9s} {c:>5s} {typ:4s} {len(rows):6d} {f:5d} {d:7d} {w:5d} {m:8d} {x:5d}")
            for k, v in enumerate((len(rows), f, d, w, m, x)):
                tot[k] += v
        n, f, d, w, m, x = tot
        print(f"gen roundtrip {a.channel} {c}: found {f}/{n}, decoded {d}/{n}, wrong {w}, mistyped {m}, false {x}")
    return 0


def retx(a):
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    lead, gap, tail = 1.0, 1.5, 0.5
    files = []
    for i, (typ, args) in enumerate(SUITE):
        if typ not in ("BW2", "BW3"):
            continue
        base = [x for x in args if not x.startswith(("ftcount=", "block=", "rotation="))]
        ft0 = next((int(x[8:]) for x in args if x.startswith("ftcount=")), 0)
        parts, truth, t, pw = [np.zeros(int(lead * FS))], [], lead, None
        for k in range(a.tx):
            p = work / f"retx_{i:02d}_{k}.wav"
            g = gen(a.gen, typ, base + [f"ftcount={ft0 + k}"], p, lead_ms=10, tail_ms=10)
            x = read_wav(p)
            p.unlink()
            s0 = int(round(0.010 * FS))
            n = int(round(g["symbols_n"] / BAUD * FS))
            if pw is None:
                pw = float(np.mean(x[s0:s0 + n] ** 2))
            truth.append((t + 0.010, g))
            parts += [x, np.zeros(int(gap * FS))]
            t += len(x) / FS + gap
        parts[-1] = np.zeros(int(tail * FS))
        files.append((i, typ, np.concatenate(parts), pw, truth))
    conds = [s.strip() for s in a.snr.split(",") if s.strip()]
    jobs = [(c, seed, j) for c in conds for seed in range(a.seeds if (c != "clean" or a.channel != "awgn") else 1)
            for j in range(len(files))]

    def one(job):
        c, seed, j = job
        i, typ, x, pw, truth = files[j]
        rng = np.random.default_rng(1000 * seed + i + 31)
        y = x
        if a.channel != "awgn":
            y = watterson(x, *WATTERSON[a.channel], rng)
        if c != "clean":
            y = add_noise(y, pw, float(c), rng)
        p = work / f"rx_{a.channel}_{c}_{seed}_{j}.wav"
        write_wav(p, y)
        dets = run([a.detect, p])
        decs = run([a.decode, p])
        p.unlink()
        npk = truth[0][1].get("num_packets", 1)
        have, after, wrong = set(), [], 0
        for t0, g in truth:
            d = next((d for d in decs if d["mode"] == typ and abs(d["start_s"] - t0) <= TOL), None)
            if typ == "BW3":
                if d is not None and d["verdict"] == "pass":
                    if fields_equal(g, d):
                        have.add(0)
                    else:
                        wrong += 1
                after.append(len(have) == npk)
                continue
            pk = ((d or {}).get("pdu") or {}).get("packets") or []
            for gp, dp in zip(g["packets"], pk):
                if dp.get("crc") != "pass":
                    continue
                if (dp["payload_hex"] == gp["payload_hex"] and seq_from(dp) == gp["seq"]
                        and dp["coded_block"] == g["coded_block"] and dp["rotation"] == g["rotation"]):
                    have.add(dp["index"])
                else:
                    wrong += 1
            after.append(len(have) == npk)
        used = {i for i, d in enumerate(dets) if d["mode"] == typ and any(abs(d["start_s"] - t0) <= TOL for t0, _ in truth)}
        near = sum(1 for i, d in enumerate(dets) if i not in used and any(abs(d["start_s"] - t0) <= TOL for t0, _ in truth))
        return job, after, wrong, near, len(dets) - len(used) - near

    res = {}
    with concurrent.futures.ThreadPoolExecutor(max(1, a.jobs)) as ex:
        for job, *r in ex.map(one, jobs):
            res[job] = r
    for c in conds:
        for typ in ("BW2", "BW3"):
            rows = [r for (cc, _, j), r in res.items() if cc == c and files[j][1] == typ]
            n = len(rows)
            d = [sum(r[0][k] for r in rows) for k in range(a.tx)]
            w, m, x = (sum(r[k] for r in rows) for k in (1, 2, 3))
            print(f"gen retx {a.channel} {c} {typ}: datagrams after 1..{a.tx} transmissions "
                  + " ".join(f"{v}/{n}" for v in d) + f", wrong {w}, mistyped {m}, false {x}")
    return 0


def noise(a):
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(a.seed)
    bursts = []
    for i, (typ, args) in enumerate(SUITE):
        p = work / f"nz_{i:02d}.wav"
        g = gen(a.gen, typ, args, p, lead_ms=10, tail_ms=10)
        x = read_wav(p)
        p.unlink()
        s0 = int(round(0.010 * FS))
        s1 = s0 + int(round(g["symbols_n"] / BAUD * FS))
        bursts.append((typ, g, x / np.sqrt(np.mean(x[s0:s1] ** 2))))  # unit power over the burst
    n = int(a.mins * 60 * FS)
    y = rng.standard_normal(n) * np.sqrt(1 / 0.75)  # unit noise power in 3 kHz
    truth, t, k = [], 2.0, 0
    snrs = [12, 6, 3, 0]
    while True:
        typ, g, x = bursts[k % len(bursts)]
        at = int(round(t * FS))
        if at + len(x) > n - FS:
            break
        y[at:at + len(x)] += x * np.sqrt(10 ** (snrs[k % len(snrs)] / 10))
        truth.append((typ, at / FS + 0.010, g))
        k += 1
        t = (at + len(x)) / FS + rng.uniform(2, 10)
    p = work / f"gen_noise_{a.mins}m.wav"
    write_wav(p, y)
    dets = run([a.detect, p])
    decs = run([a.decode, p])
    f, d, w, m, x = score(dets, decs, truth)
    print(f"gen noise: {len(truth)} bursts in {n / FS / 60:.1f} min: found {f}/{len(truth)}, decoded {d}/{len(truth)}, "
          f"wrong {w}, mistyped {m}, false {x}")
    return 0


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


# ale3g-decode's names (src/ale3g_decode.cpp), back to their codes.
FLSU_TYPES = ["REQUEST_2Way", "CONFIRM", "TERM", "FLSU_Async_REQUEST", "REQUEST_1Way", "TOD_Response"]
TRAFFIC = ["NO TRAFFIC TO SEND", "ANLG VOICE", "DGTL VOICE", "ANDVT", "S-4285 2400 long", "S-4285 2400 short",
           "S-4285 1200 long", "S-4285 1200 short", "S-4285 600 long", "S-4285 600 short", "S-4285 300 long",
           "S-4285 300 short", "S-4285 150 long", "S-4285 150 short", "S-4285 75 long", "S-4285 75 short", "S-4415",
           "S-4539 HDR", "SER 110B", "HDL 24", "HDL 12", "HDL 6", "HDL 3"]
REASONS = ["ABORT", "RELINK", "SIGNOFF", "UNLINK", "UNL_ACK", "UNL_NAK", "SUSPEND", "STATION NOT AVAILABLE",
           "END OF TRAFFIC"]


def traffic_code(name):
    if name in TRAFFIC:
        return TRAFFIC.index(name)
    if name.startswith("LDL "):
        return 22 + int(name[4:]) // 32
    if name == "TOD":
        return 63
    return None  # "vendor" or "reserved": the name does not give the code


def regen_args(d):
    """ale3g-gen arguments from a decode line's fields; None where the fields do not give them."""
    m, p = d["mode"], d.get("pdu") or {}
    if m == "BW5":
        a = ["protocol=" + p["protocol"].lower(), f"priority={p['priority']}", f"dest={p['dest']}", f"src={p['src']}",
             f"addr_type={1 if p['addr_type'] == 'point-to-multipoint' else 0}", f"xn={p['xn']}"]
        t = FLSU_TYPES.index(p["type"]) if p["type"] in FLSU_TYPES else None
        if t is None:
            return None
        a.append(f"type={t}")
        if t == 5:
            a += [f"arg1={p['tod_minutes']}", f"arg2={p['tod_seconds']}"]
        elif t == 2:
            a += [f"arg1={p['arg1']}", f"arg2={REASONS.index(p['reason'])}"]
        else:
            c = traffic_code(p["traffic"])
            if c is None:
                return None
            a += [f"arg1={p['channel'] if 'channel' in p else p['duration']}", f"arg2={c}"]
        return a
    if m == "BW3":
        return [f"n={p['n']}", f"block={p['coded_block']}", "variant=" + ("ed1" if d["variant"] == "Ed.1" else "t9file"),
                "hex=" + p["payload_hex"], f"seq={seq_from(p)}", f"control={p['control']}"]
    if m == "BW2":
        ok = [x for x in p["packets"] if x["crc"] == "pass"]
        if not ok:
            return None
        a = [f"ftcount={p['ftcount_pn']}", f"block={ok[0]['coded_block']}", f"rotation={ok[0]['rotation']}",
             f"packets={p['num_packets']}"]
        for x in p["packets"]:
            a.append(f"packet={x['payload_hex']}:{seq_from(x):x}" if x["crc"] == "pass" else "packet=00:0")
        return a
    return None


def interop(a):
    truth = json.loads(Path(a.truth).read_text())
    tol = truth["start_tolerance_s"]
    by_hash = {sha256(p): p for p in Path(a.dir).iterdir() if p.is_file() and p.suffix.lower() == ".wav"}
    bad = False
    tot = {"data": [0, 0], "pre": [0, 0], "bursts": 0, "fields": 0}
    print(f"{'file':40s} {'burst':>5s} {'type':4s} {'data symbols agree':>22s} {'preamble agree':>16s}  fields")
    for f in truth["files"]:
        p = by_hash.get(f["sha256"])
        if p is None:
            print(f"{f['label']:40s} not in the set")
            bad = True
            continue
        decs = run([a.decode, "--symbols", p])
        used = set()
        for bi, (typ, start) in enumerate(f["bursts"]):
            d = next((x for i, x in enumerate(decs) if i not in used and x["mode"] == typ
                      and abs(x["start_s"] - start) <= tol and not used.add(i)), None)
            if d is None or d["verdict"] not in ("pass", "partial") or "symbols" not in d:
                continue
            args = regen_args(d)
            if args is None:
                continue
            g = gen(a.gen, typ, args)
            gs, rs = g["symbols"], d["symbols"]
            if typ == "BW5":
                pre, data = range(32, 832), [range(832, len(gs))]
                same = g["bits"] == d["bits"]
            elif typ == "BW3":
                pre, data = range(32, 640), [range(640, len(gs))]
                same = fields_equal(g, d)
            else:  # BW2: the frames of the packets that passed
                pre = list(range(32, 304))
                data = [range(304 + 960 * i, 304 + 960 * (i + 1)) for i, x in enumerate(d["pdu"]["packets"])
                        if x["crc"] == "pass"]
                same = all(gp["payload_hex"] == x["payload_hex"] and gp["seq"] == seq_from(x)
                           for gp, x in zip(g["packets"], d["pdu"]["packets"]) if x["crc"] == "pass")
            if len(gs) != len(rs):
                print(f"{f['label']:40s} {bi:5d} {typ:4s} length {len(gs)} generated, {len(rs)} decoded")
                bad = True
                continue
            dn = sum(len(r) for r in data)
            da = sum(gs[k] == rs[k] for r in data for k in r)
            pa = sum(gs[k] == rs[k] for k in pre)
            pn = len(pre)
            tot["data"][0] += da
            tot["data"][1] += dn
            tot["pre"][0] += pa
            tot["pre"][1] += pn
            tot["bursts"] += 1
            tot["fields"] += same
            note = f" ({len(data)} packets)" if typ == "BW2" else ""
            print(f"{f['label']:40s} {bi:5d} {typ:4s} {da:>9d}/{dn:<6d} {100 * da / dn:5.1f}% {pa:>6d}/{pn:<4d} "
                  f"{100 * pa / pn:5.1f}%  {'equal' if same else 'DIFFER'}{note}")
    print(f"T9 interop: data symbols {tot['data'][0]}/{tot['data'][1]} in {tot['bursts']} bursts "
          f"(preamble {tot['pre'][0]}/{tot['pre'][1]}), fields equal {tot['fields']}/{tot['bursts']}")
    return 1 if bad else 0


# The all-zero payloads of the one-decode types, and a near-zero one beside them. Every CRC
# starts its register at zero (13.3), so each all-zero payload passes its check. Only BW5's is
# no PDU: Protocol 000 is neither FLSU (001) nor FTM (100) (5.3). BW1's is the all-NAK HDL_ACK,
# sent on every DataTimeout (7.1.5.2, S:HDL_ACK(naks)); BW0's is an RLSU_Handshake (6.3.2).
# (type, generator arguments, payload all zero, verdict the decoder must give)
ZERO = [
    ("BW5", ["bits=" + "0" * 42], True, "fail"),
    ("BW5", ["bits=001" + "0" * 39], False, "pass"),
    ("BW1", ["pdu=ack", "mask=" + "0" * 24], True, "pass"),
    ("BW0", ["pdu=handshake", "link_id=0", "command=0", "argument=0"], True, "pass"),
]


def zero(a):
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    lead, ok = 1.0, 0
    for i, (typ, args, allzero, want) in enumerate(ZERO):
        p = work / f"zero_{i}.wav"
        g = gen(a.gen, typ, args, p, lead_ms=lead * 1000, tail_ms=500)
        if ("1" not in g["bits"]) != allzero:
            raise RuntimeError(f"ale3g-gen {typ} {' '.join(args)}: payload is not as the case says")
        d = [d for d in run([a.decode, p]) if d["mode"] == typ and abs(d["start_s"] - lead) <= TOL]
        p.unlink()
        got = d[0]["verdict"] if d else "not found"
        good = got == want and (want == "fail" or fields_equal(g, d[0]))
        ok += good
        print(f"{typ} {'all-zero' if allzero else 'near-zero'} {' '.join(args)[:40]:40s} want {want:4s} "
              f"got {got:9s} {'ok' if good else 'WRONG'}")
    print(f"gen zero: as the standard allows {ok}/{len(ZERO)}")
    return 0


# (name, type, generator arguments)
SILENCE_PDUS = [
    ("BW0 all-zero", "BW0", ["pdu=handshake", "link_id=0", "command=0", "argument=0"]),
    ("BW0 handshake", "BW0", ["pdu=handshake", "link_id=5", "command=2", "argument=17"]),
    ("BW1 all-NAK", "BW1", ["pdu=ack", "mask=" + "0" * 24]),
    ("BW1 TM", "BW1", ["pdu=tm", "dest=101", "src=202", "type=0", "arg=19"]),
]
PRE = {"BW0": 384, "BW1": 576}  # preamble symbols after the 256 of the TLC (13.4, 13.5)


def silence(a):
    """Each case: (label, PDU index, what is done to the data, SNR, seed, the verdict wanted)."""
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    lead = 1.0
    clean = []
    for i, (_, typ, args) in enumerate(SILENCE_PDUS):
        p = work / f"sil_{i}.wav"
        g = gen(a.gen, typ, args, p, lead_ms=lead * 1000, tail_ms=500)
        x = read_wav(p)
        p.unlink()
        s0 = int(round(lead * FS))
        s1 = s0 + int(round(g["symbols_n"] / BAUD * FS))
        d0 = s0 + int(round((256 + PRE[typ]) / BAUD * FS))  # where the data starts
        clean.append((typ, g, x, float(np.mean(x[s0:s1] ** 2)), d0, s1))
    cases = [(i, "sent", snr, seed, "pass") for i in range(4) for snr in ("clean", "6", "0")
             for seed in (range(1) if snr == "clean" else range(3))]
    cases += [(i, "cut at the data", snr, 0, "no pass") for i in (0, 1, 2, 3) for snr in ("clean", "6")]
    cases += [(i, "cut halfway", snr, 0, "pass") for i in (0, 1) for snr in ("clean", "6")]
    cases += [(i, how, snr, 0, "no pass") for i in (0, 1) for how in ("silent data", "noise data")
              for snr in ("clean", "6")]
    ok = 0
    for k, (i, how, snr, seed, want) in enumerate(cases):
        typ, g, x, pw, d0, s1 = clean[i]
        rng = np.random.default_rng(100 * k + seed + 5)
        y = x.copy()
        if how == "silent data":
            y[d0:] = 0
        elif how == "noise data":
            y[d0:s1] = rng.standard_normal(s1 - d0) * np.sqrt(pw)
        if snr != "clean":
            y = add_noise(y, pw, float(snr), rng)
        if how == "cut at the data":
            y = y[:d0]
        elif how == "cut halfway":
            y = y[:(d0 + s1) // 2]
        p = work / f"sil_case_{k}.wav"
        write_wav(p, y)
        d = [d for d in run([a.decode, p]) if d["mode"] == typ and abs(d["start_s"] - lead) <= TOL]
        p.unlink()
        got = d[0]["verdict"] if d else "not found"
        if want == "pass":
            good = got == "pass" and fields_equal(g, d[0])
        else:
            good = got != "pass"
        ok += good
        share = f"{d[0]['data_share']:.3f}" if d and "data_share" in d[0] else "-"
        print(f"{SILENCE_PDUS[i][0]:14s} {how:16s} {snr:>5s} seed {seed}  want {want:7s} got {got:11s} "
              f"data share {share:>5s}  {'ok' if good else 'WRONG'}")
    print(f"gen silence: as expected {ok}/{len(cases)}")
    return 0


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("roundtrip")
    for k in ("gen", "detect", "decode", "work"):
        p.add_argument(k)
    p.add_argument("--snr", default="clean,6,3")
    p.add_argument("--seeds", type=int, default=3)
    p.add_argument("--channel", default="awgn", choices=["awgn", *WATTERSON])
    p.add_argument("--jobs", type=int, default=2)
    p = sub.add_parser("retx")
    for k in ("gen", "detect", "decode", "work"):
        p.add_argument(k)
    p.add_argument("--snr", default="13,10,6")
    p.add_argument("--seeds", type=int, default=5)
    p.add_argument("--tx", type=int, default=4)
    p.add_argument("--channel", default="awgn", choices=["awgn", *WATTERSON])
    p.add_argument("--jobs", type=int, default=2)
    p = sub.add_parser("noise")
    for k in ("gen", "detect", "decode", "work"):
        p.add_argument(k)
    p.add_argument("--mins", type=float, default=30)
    p.add_argument("--seed", type=int, default=7)
    p = sub.add_parser("zero")
    for k in ("gen", "decode", "work"):
        p.add_argument(k)
    p = sub.add_parser("silence")
    for k in ("gen", "decode", "work"):
        p.add_argument(k)
    p = sub.add_parser("interop")
    for k in ("gen", "decode", "dir"):
        p.add_argument(k)
    p.add_argument("--truth", default=str(HERE / "ale3g_truth.json"))
    ap.add_argument("--show-false", action="store_true", help="each false detection on stderr")
    a = ap.parse_args()
    global SHOW_FALSE
    SHOW_FALSE = a.show_false
    try:
        return {"roundtrip": roundtrip, "retx": retx, "noise": noise, "zero": zero, "silence": silence,
                "interop": interop}[a.cmd](a)
    except (RuntimeError, OSError, wave.Error, subprocess.TimeoutExpired) as e:
        print(f"ale3g_gen_score: {type(e).__name__}: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
