#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage 8 exit test 3a, the split pass (STANAG 5066 into the dummy load, stage 6a): the offline harness.
docs/s5066-6a-test.md is the plan this serves. It runs on saga only, against recorded or
simulated captures. It never opens a radio, a sound card or a serial port, and keys nothing.

There is one transmitter (munin's FT-897D) and one receiver (Gangleri's RSP2), so the two
stations of a 5066 exchange cannot answer each other over the air in 6a. The harness splits
the exchange into what can cross the radio and what is checked offline:

  render    Run the whole exchange on saga with no radio: two stations, each a 5066 node
            driving its own m110_lan (600S) and ale-link, joined by a clean audio path
            (tests/ale_station_relay.py's relay, recording). Every transmission of each
            station's modem and ALE controller is kept as a burst. Station A's bursts are
            packed into the pass 1 key WAVs and station B's into the pass 2 key WAVs. Each
            key opens with a 600S identification burst from gale-tx, "DE AAM402 ...".
  simulate  Make the capture the RSP2 would record of the keys, through a channel model:
            clean, band-limited white noise, or the 6a radio path measured from a recorded
            6a capture (its magnitude response and its own noise). For testing this harness.
  split     Find each key in the RSP2 capture(s) and cut every burst out of it.
  check     The pass mark:
            1. bytes: each modem burst cut from the capture, decoded by m110a_rx, gives
               the bytes of the burst as rendered, and every D_PDU in it passes both CRCs;
               each ALE burst, decoded by ale-rx, gives the ALE words as rendered.
            2. replay B: station B runs live (node, m110_lan, ale-link) and hears station
               A's bursts as the RSP2 captured them, each played when the rendered exchange
               played it relative to B's own transmissions. B must deliver the U_PDU exact,
               and send the same bursts, sample for sample, that pass 2 keyed.
            3. replay A: station A runs live and hears station B's captured bursts the same
               way. A must have its confirm, and send the bursts that pass 1 keyed.
  keys      Print the key list of a rendered run.

  python3 -I tests/s5066_6a.py render   --run DIR
  python3 -I tests/s5066_6a.py keys     --run DIR
  python3 -I tests/s5066_6a.py simulate --run DIR --out CAP.wav [--model clean|awgn|sixa]
                                        [--snr DB] [--model-capture WAV] [--foff HZ]
                                        [--drop BURST] [--seed N]
  python3 -I tests/s5066_6a.py split    --run DIR CAPTURE.wav [...]
  python3 -I tests/s5066_6a.py check    --run DIR [--skip-replay]

Exit 0 when the step succeeds (check: the pass mark is met), 1 when it does not, 2 on bad use.

Needs build/s5066-node, build/ale-link and build/ale-rx (cmake --build build --target
s5066-node ale-link ale-rx), m110_lan and m110a_rx from the modem repo ($M110_LAN, $M110A_RX,
else <repo>/local/modem-build/bin/), and gale-tx's backend (tools/gale_tx.py) for the
identification bursts. Scratch goes under $TMPDIR, else <repo>/.tmp.

Addresses are made-up test values: nodes 0x101 and 0x102, ALE addresses TSA and TSB.
"""
import argparse
import hashlib
import json
import os
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, firwin2, hilbert, resample_poly, sosfilt, welch

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(REPO, "tools"))
import test_s5066_node as sis  # noqa: E402
from test_s5066_arq import free_ports, unidata  # noqa: E402
import test_s5066_modem as tm  # noqa: E402
import s5066_audio_relay as relay  # noqa: E402
import ale_station_relay as srelay  # noqa: E402
import m110a_check  # noqa: E402

NODE = sis.NODE
ALE_LINK = os.environ.get("ALE_LINK") or os.path.join(REPO, "build", "ale-link")
ALE_RX = os.environ.get("ALE_RX") or os.path.join(REPO, "build", "ale-rx")
M110_LAN = tm.M110_LAN
M110A_RX = os.environ.get("M110A_RX") or os.path.join(REPO, "local", "modem-build", "bin", "m110a_rx")
GALE_TX = os.path.join(REPO, "tools", "gale_tx.py")

RATE, BLOCK = relay.RATE, relay.BLOCK          # 48 kHz, 10 ms
CAP_RATE = 8000                                # the RSP2 capture: 8 kHz USB audio
ADDR = {"a": 0x101, "b": 0x102}
ALE_ADDR = {"a": "TSA", "b": "TSB"}
SAP = 3
MODE = "600S"
TEXT = b"DE AAM402 S5066 6A EXIT TEST 3. "
UPDU_LEN = 300                                 # two D_PDUs at max_segment 200
# The node timers of tests/test_s5066_ale.py (m110_lan at 600S, a short CAS-1 idle so the
# release follows the transfer).
NODE_EXTRA = tm.NODE_EXTRA + "link_idle_ms = 5000\nale_release_ms = 0\n"
ALE_OPTS = ["--no-lqa"]   # no CMD LQA word: the frames do not depend on the channel measured

KEY_MAX_S = 27.0          # gale-key: max-key-s 30, and the WAV must end 1 s before it
KEY_DBFS = -10.0          # the 6a level (docs/m8-dummy-load.md section 4, Run 6)
GAP_S = 1.5               # silence between bursts in a key
ID_GAP_S = 1.0            # after the identification burst
PAD_S = 0.2               # silence at each end of a key (gale-tx's lead and tail)
MARGIN_S = 0.25           # capture kept each side of a burst when it is cut out


def scratch(prefix):
    base = os.environ.get("TMPDIR") or os.path.join(REPO, ".tmp")
    os.makedirs(base, exist_ok=True)
    return tempfile.mkdtemp(prefix=prefix, dir=base)


def updu(n=UPDU_LEN):
    return (TEXT * (n // len(TEXT) + 1))[:n]


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 16), b""):
            h.update(b)
    return h.hexdigest()


def write_wav(path, rate, x):
    """x: float, full scale 1.0, or int16."""
    if x.dtype != np.int16:
        x = np.clip(np.round(np.asarray(x) * 32768.0), -32768, 32767).astype(np.int16)
    wavfile.write(path, rate, x)


def read_wav(path):
    sr, x = wavfile.read(path)
    if x.ndim > 1:
        x = x[:, 0]
    if x.dtype == np.int16:
        x = x.astype(np.float64) / 32768.0
    return sr, np.asarray(x, dtype=np.float64)


def to_cap_rate(x48):
    return resample_poly(x48, 1, RATE // CAP_RATE)


def to_relay_rate(x8):
    return resample_poly(x8, RATE // CAP_RATE, 1)


# ---------------------------------------------------------------- D_PDU deframer (Annex C)
# A port of src/s5066_dts.h's Deframer: sync 0x90 0xEB, m:3|h:5 in byte 5, the header CRC
# (0x9299, reflected, least significant byte first) over bytes 2 .. 2+m+h-2, and on types 0,
# 2, 4, 7 and 8 a segment of up to 1023 bytes with a 32-bit CRC (0xF3A4E550, reflected).

DPDU_TYPES = {0: "DATA-ONLY", 1: "ACK-ONLY", 2: "DATA-ACK", 3: "RESET/WIN-RESYNC", 4: "EXP-DATA-ONLY",
              5: "EXP-ACK-ONLY", 6: "MANAGEMENT", 7: "NON-ARQ-DATA", 8: "EXP-NON-ARQ-DATA", 15: "WARNING"}
SEGMENT_TYPES = (0, 2, 4, 7, 8)


def crc16(b):
    crc = 0
    for x in b:
        crc ^= x
        for _ in range(8):
            crc = (crc >> 1) ^ 0x9299 if crc & 1 else crc >> 1
    return crc


def crc32(b):
    crc = 0
    for x in b:
        crc ^= x
        for _ in range(8):
            crc = (crc >> 1) ^ 0xF3A4E550 if crc & 1 else crc >> 1
    return crc


def deframe(data):
    """Every D_PDU in data: [{type, name, offset, length, seg_ok}], and the bytes skipped."""
    out, i, skipped = [], 0, 0
    while i + 6 <= len(data):
        if not (data[i] == 0x90 and data[i + 1] == 0xEB):
            i += 1
            skipped += 1
            continue
        m, h = data[i + 5] >> 5, data[i + 5] & 0x1F
        hlen = 2 + m + h
        if m == 0 or h < 6 or i + hlen > len(data) or \
                crc16(data[i + 2:i + hlen - 2]) != (data[i + hlen - 2] | data[i + hlen - 1] << 8):
            i += 1
            skipped += 1
            continue
        t = data[i + 2] >> 4
        length, seg_ok = hlen, True
        if t in SEGMENT_TYPES:
            n = (data[i + 6 + m] & 0x03) << 8 | data[i + 7 + m]
            length = hlen + n + 4
            if i + length > len(data):
                break
            seg = data[i + hlen:i + hlen + n]
            c = data[i + hlen + n:i + length]
            seg_ok = crc32(seg) == (c[0] | c[1] << 8 | c[2] << 16 | c[3] << 24)
        out.append({"type": t, "name": DPDU_TYPES.get(t, str(t)), "offset": i, "length": length, "seg_ok": seg_ok})
        i += length
    return out, skipped + max(0, len(data) - i)


# ---------------------------------------------------------------- decoders

def decode_modem(x8, sr=CAP_RATE):
    """m110a_rx over one burst of 8 kHz audio: the first message, or {}."""
    code, text = m110a_check.run_rx(M110A_RX, np.round(x8 * 32768.0), sr)
    msgs = m110a_check.parse(text)
    return msgs[0] if msgs else {}


def payload_of(msg):
    """The burst's bytes up to the last D_PDU (m110_lan pads the last interleaver block)."""
    data = bytes.fromhex(msg.get("hex", "")) if msg.get("hex") else b""
    frames, _ = deframe(data)
    end = max((f["offset"] + f["length"] for f in frames), default=0)
    return data[:end], frames


def decode_ale(x8, sr=CAP_RATE):
    """ale-rx over one burst of 8 kHz audio: its words, as 24-bit hex, in order. Half a second
    of silence goes each side: ale-rx reports a word only once the audio after it is in."""
    pad = np.zeros(sr // 2)
    x8 = np.concatenate([pad, x8, pad])
    raw = np.clip(np.round(x8 * 32768.0), -32768, 32767).astype("<i2").tobytes()
    p = subprocess.run([ALE_RX, "--raw", "--offsets", "0", "-"], input=raw, capture_output=True, timeout=120)
    words = []
    for line in p.stdout.decode(errors="replace").splitlines():
        try:
            w = json.loads(line)
        except ValueError:
            continue
        if w.get("uncorrectable"):
            continue
        words.append({"t": w["t"], "word": w["word"], "type": w["type"], "chars": w["chars"]})
    return words


def ale_word_list(words):
    return [f'{w["type"]}:{w["chars"]}:{w["word"]}' for w in words]


# ---------------------------------------------------------------- relay with recording and scripts

class RecSide(srelay.StationSide):
    """A live station (its programs' stdout and stdin) whose every transmission is recorded,
    per program, with the relay block it began and ended in."""

    def __init__(self, name, ports, labels):
        super().__init__(name, ports, None, 1)
        self.labels = labels
        self.block = 0
        self.cur = [None] * len(ports)
        self.counts = {lab: 0 for lab in labels}
        self.bursts = []   # {program, k, start, end, samples}

    def _take(self, p):
        x = super()._take(p)
        i = self.ports.index(p)
        if x is not None:
            if self.cur[i] is None:
                lab = self.labels[i]
                self.counts[lab] += 1
                self.cur[i] = {"program": lab, "k": self.counts[lab], "start": self.block, "end": None,
                               "chunks": []}
                self.bursts.append(self.cur[i])
            self.cur[i]["chunks"].append(x)
        elif self.cur[i] is not None:
            self.cur[i]["end"] = self.block
            self.cur[i] = None
        return x

    def done(self, program, k):
        for b in self.bursts:
            if b["program"] == program and b["k"] == k and b["end"] is not None:
                return b
        return None

    def busy(self):
        return any(c is not None for c in self.cur)


def burst_samples(b):
    return np.concatenate(b["chunks"]) if b["chunks"] else np.zeros(0)


class ScriptSide:
    """The far station, played from captured bursts. Each burst starts when its anchor has
    happened: a burst of the live station ended (by program and number), a scripted burst
    ended, or the run started; then its gap, in relay blocks, as in the rendered exchange."""

    def __init__(self, name, script):
        self.name = name
        self.script = script          # [{id, anchor, gap, pre, audio(48 kHz), dur}]
        self.started = {}             # id -> block the burst itself starts (after its margin)
        self.active = []              # (first block of audio, samples)
        self.keyed = False
        self.key_events = []
        self.block = 0
        self.base = None              # the relay block of the request; set by arm()

    def arm(self, n):
        self.base = n

    def tick(self, n, live):
        if self.base is None:
            return
        for s in self.script:
            if s["id"] in self.started:
                continue
            kind = s["anchor"][0]
            if kind == "start":
                base = self.base
            elif kind == "live":
                b = live.done(s["anchor"][1], s["anchor"][2])
                if b is None:
                    break      # bursts go in order: none passes one still waiting
                base = b["end"]
            else:
                sid = s["anchor"][1]
                if sid not in self.started:
                    break
                prev = next(x for x in self.script if x["id"] == sid)
                base = self.started[sid] + prev["dur"]
            at = base + s["gap"]
            first = at - s["pre"]
            if n < first:
                break
            skip = max(0, n - first) * BLOCK
            self.active.append((n, s["audio"][skip:]))
            self.started[s["id"]] = at
        self.block = n

    def take_tx(self):
        n, acc, live = self.block, None, []
        for b0, a in self.active:
            i = (n - b0) * BLOCK
            if i < len(a):
                seg = a[i:i + BLOCK]
                if len(seg) < BLOCK:
                    seg = np.concatenate([seg, np.zeros(BLOCK - len(seg))])
                acc = seg if acc is None else acc + seg
                live.append((b0, a))
        self.active = live
        return acc

    def finished(self):
        return len(self.started) == len(self.script) and not self.active

    def give_rx(self, x):
        pass


class Relay:
    """Two sides, real time, one 10 ms block each way per tick; no noise (the channel is
    clean in a render, and is the capture itself in a replay). Half duplex: a keyed side's
    receiver gets silence."""

    def __init__(self, a, b, live=None, script=None):
        self.a, self.b, self.live, self.script = a, b, live, script
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self.n = 0
        self.late_blocks = 0
        self.both_keyed = 0
        self.t0 = None

    def start(self):
        self.t0 = time.monotonic()
        self._thread.start()

    def stop(self):
        self._stop.set()
        self._thread.join(timeout=5)

    def _run(self):
        while not self._stop.is_set():
            due = int((time.monotonic() - self.t0) / 0.01)
            if due - self.n > 5:
                self.late_blocks += due - self.n - 5
            while self.n < due:
                self._block()
                self.n += 1
            time.sleep(max(0.0, self.t0 + (self.n + 1) * 0.01 - time.monotonic()))

    def _block(self):
        for s in (self.a, self.b):
            s.block = self.n
        if self.script is not None:
            self.script.tick(self.n, self.live)
        xa, xb = self.a.take_tx(), self.b.take_tx()
        ka, kb = xa is not None, xb is not None
        for s, k in ((self.a, ka), (self.b, kb)):
            if k != s.keyed:
                s.keyed = k
                s.key_events.append((self.n, k))
        if ka and kb:
            self.both_keyed += 1
        self.a.give_rx(np.zeros(BLOCK) if ka or xb is None else xb)
        self.b.give_rx(np.zeros(BLOCK) if kb or xa is None else xa)


# ---------------------------------------------------------------- stations

class Stations:
    """One or two live stations, each m110_lan + ale-link + s5066-node, as tests/test_s5066_ale.py
    starts them, on a Relay. live: the station names to run; script: the far side's ScriptSide
    when only one runs."""

    def __init__(self, where, live=("a", "b"), script=None):
        self.dir = where
        self.live = live
        ports = free_ports(10)
        self.sis = {"a": ports[0], "b": ports[1]}
        lan = {"a": ports[2:5], "b": ports[5:8]}
        self.ale = {"a": ports[8], "b": ports[9]}
        self.procs, self.logs, self.relay, self.sides = {}, {}, None, {}
        try:
            self._start(lan, script)
        except BaseException:
            self._kill()
            raise

    def _start(self, lan, script):
        for name in self.live:
            tcp, rci, udp = lan[name]
            self.procs[f"modem-{name}"] = p = subprocess.Popen(
                [M110_LAN, "--mode", MODE, "--tx-out", "-", "--rx-in", "-", "--rx-fast",
                 "--bind", "127.0.0.1", "--port", str(tcp), "--rci-port", str(rci), "--udp-port", str(udp),
                 "--rx-squelch", "0.02"],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.logs[f"modem-{name}"] = tm.LineLog(p.stderr, os.path.join(self.dir, f"modem-{name}.log"))
            self.procs[f"ale-{name}"] = p = subprocess.Popen(
                [ALE_LINK, "--self", ALE_ADDR[name], "--control", f"127.0.0.1:{self.ale[name]}", "-v", *ALE_OPTS],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.logs[f"ale-{name}"] = tm.LineLog(p.stderr, os.path.join(self.dir, f"ale-{name}.log"))
            pm, pl = self.procs[f"modem-{name}"], self.procs[f"ale-{name}"]
            self.sides[name] = RecSide(name, [(pm.stdout.fileno(), pm.stdin.fileno()),
                                              (pl.stdout.fileno(), pl.stdin.fileno())], ["modem", "ale"])
        if script is not None:
            self.sides[script.name] = script
            live = self.sides[self.live[0]]
        else:
            live = None
        self.relay = Relay(self.sides["a"], self.sides["b"], live=live, script=script)
        self.relay.start()
        for name in self.live:
            tm.wait_modem_ready(self.logs[f"modem-{name}"], self.dir)
            end = time.time() + 15
            while time.time() < end and not self.logs[f"ale-{name}"].first(r"ale-link: [\d.]+ self "):
                time.sleep(0.02)
        for name in self.live:
            peer = "b" if name == "a" else "a"
            path = os.path.join(self.dir, f"node-{name}.conf")
            with open(path, "w") as f:
                f.write(f"address = {ADDR[name]:#x}\nlisten = 127.0.0.1:{self.sis[name]}\n"
                        f"modem = 127.0.0.1:{lan[name][0]}\npeer = {ADDR[peer]:#x}\ndata_rate = 600\n"
                        f"ale = 127.0.0.1:{self.ale[name]}\nale_peer = {ADDR[peer]:#x} {ALE_ADDR[peer]}\n"
                        f"{NODE_EXTRA}")
            self.procs[name] = p = subprocess.Popen([NODE, "--config", path, "-v"], stdout=subprocess.DEVNULL,
                                                    stderr=subprocess.PIPE)
            self.logs[name] = tm.LineLog(p.stderr, os.path.join(self.dir, f"node-{name}.log"))
        for name in self.live:
            tm.wait_port(self.sis[name])
            end = time.time() + 15
            while time.time() < end and not (self.logs[name].first(r"Appendix A connection up")
                                             and self.logs[name].first(r"ALE: controller .* connected")):
                time.sleep(0.05)
            if not self.logs[name].first(r"Appendix A connection up"):
                raise RuntimeError(f"node {name} never brought its modem connection up ({self.dir})")
            if not self.logs[name].first(r"ALE: controller .* connected"):
                raise RuntimeError(f"node {name} never connected to its ale-link ({self.dir})")
        time.sleep(3.0)  # every ale-link has listened Twt (2 s) before the first call

    def client(self, name):
        c = sis.Client(self.sis[name])
        c.send(sis.frame(bytes([sis.BIND_REQUEST, SAP << 4, sis.service_byte(sis.ARQ, confirm=1), 0])))
        r = c.recv()
        if not r or r["type"] != sis.BIND_ACCEPTED:
            raise RuntimeError(f"node {name}: bind refused: {r}")
        return c

    def _kill(self):
        if self.relay:
            self.relay.stop()
        for p in self.procs.values():
            if p.poll() is None:
                p.kill()
            p.wait()

    def close(self):
        codes = {}
        for name in self.live:
            p = self.procs.get(name)
            if p is None:
                continue
            p.send_signal(signal.SIGTERM)
            try:
                codes[name] = p.wait(timeout=15)
            except subprocess.TimeoutExpired:
                p.kill()
                codes[name] = p.wait()
        time.sleep(0.5)
        for name in self.live:
            for key in (f"ale-{name}", f"modem-{name}"):
                p = self.procs[key]
                p.terminate()
                try:
                    p.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait()
        self.relay.stop()
        for name in self.live:
            for key in (f"ale-{name}", f"modem-{name}"):
                for f in (self.procs[key].stdin, self.procs[key].stdout):
                    try:
                        f.close()
                    except OSError:
                        pass
        for log in self.logs.values():
            log.close()
        for p in self.procs.values():
            if p.stderr:
                p.stderr.close()
        return codes


def wait_events(clients, want, timeout, poll=None):
    """Primitives from the SIS clients until want(events), or the timeout. poll() is called
    each round and may end the wait by returning True."""
    events = []
    end = time.time() + timeout
    while time.time() < end:
        if want(events) and (poll is None or poll()):
            return events
        socks = {c.sock: (n, c) for n, c in clients.items()}
        r, _, _ = select.select(list(socks), [], [], 0.2)
        for s in r:
            n, c = socks[s]
            p = c.recv(timeout=0.2)
            if p:
                events.append((time.time(), n, p))
    return events


# ---------------------------------------------------------------- render

def render(run, n_bytes=UPDU_LEN, timeout=300):
    """Run the exchange with no radio and keep every burst. Writes RUN/ref/*.wav, RUN/keys/*.wav
    and RUN/manifest.json."""
    os.makedirs(run, exist_ok=True)
    logs = os.path.join(run, "render-logs")
    os.makedirs(logs, exist_ok=True)
    st = Stations(logs)
    data = updu(n_bytes)
    ca = cb = None
    try:
        ca, cb = st.client("a"), st.client("b")
        t_req = st.relay.n
        ca.send(unidata(SAP, ADDR["b"], data))

        def quiet_after_release():
            if not (st.logs["ale-a"].first(r" UNLINKED ") and st.logs["ale-b"].first(r" UNLINKED ")):
                return False
            last = max([b["end"] or st.relay.n for s in st.sides.values() for b in s.bursts] or [0])
            return not any(s.busy() for s in st.sides.values()) and st.relay.n - last > 300

        ev = wait_events({"a": ca, "b": cb},
                         lambda e: any(n == "a" and p["type"] == sis.UNIDATA_CONFIRM for _, n, p in e)
                         and any(n == "b" and p["type"] == sis.UNIDATA_INDICATION for _, n, p in e),
                         timeout, poll=quiet_after_release)
    finally:
        for c in (ca, cb):
            if c is not None:
                c.close()
        codes = st.close()
    ind = [p for _, n, p in ev if n == "b" and p["type"] == sis.UNIDATA_INDICATION]
    conf = [p for _, n, p in ev if n == "a" and p["type"] == sis.UNIDATA_CONFIRM]
    rej = [p for _, n, p in ev if p["type"] == sis.UNIDATA_REJECTED]
    if len(ind) != 1 or ind[0]["updu"] != data or len(conf) != 1 or rej:
        raise RuntimeError(f"render: the exchange did not complete clean (indications {len(ind)}, "
                           f"confirms {len(conf)}, rejects {len(rej)}); logs in {logs}")
    if st.relay.both_keyed:
        raise RuntimeError(f"render: {st.relay.both_keyed} blocks with both stations keyed; logs in {logs}")
    bursts = []
    for name in ("a", "b"):
        for b in st.sides[name].bursts:
            if b["end"] is None:
                raise RuntimeError(f"render: a burst of station {name} never ended")
            bursts.append({"station": name, "program": b["program"], "k": b["k"],
                           "start": b["start"] - t_req, "end": b["end"] - t_req, "x": burst_samples(b)})
    bursts.sort(key=lambda b: b["start"])
    ids = {"a": 0, "b": 0}
    ref = os.path.join(run, "ref")
    os.makedirs(ref, exist_ok=True)
    for b in bursts:
        ids[b["station"]] += 1
        b["id"] = f"{b['station'].upper()}{ids[b['station']]:02d}"
        b["file"] = f"ref/{b['id']}-{b['program']}.48k.wav"
        write_wav(os.path.join(run, b["file"]), RATE, b["x"])
        b["sha256"] = sha256_file(os.path.join(run, b["file"]))
        b["seconds"] = round(len(b["x"]) / RATE, 2)
    # What each burst carries, from the rendered audio itself, through the same decoders the
    # check uses on the capture.
    for b in bursts:
        x8 = to_cap_rate(b["x"])
        if b["program"] == "modem":
            msg = decode_modem(x8)
            pay, frames = payload_of(msg)
            if not msg.get("success") or not frames or not all(f["seg_ok"] for f in frames):
                raise RuntimeError(f"render: {b['id']} does not decode clean from its own audio: {msg}")
            b["expect"] = {"hex": pay.hex(), "dpdus": [f["name"] for f in frames]}
        else:
            words = decode_ale(x8)
            b["expect"] = {"words": ale_word_list(words)}
            if not words:
                raise RuntimeError(f"render: {b['id']} gives no ALE words from its own audio")
    # The ALE words as ale-link sent them must be what the decode gives (a check on the decoder).
    for name in ("a", "b"):
        sent = [ln for _, ln in st.logs[f"ale-{name}"].all(r"tx start: ")]
        mine = [b for b in bursts if b["station"] == name and b["program"] == "ale"]
        if len(sent) != len(mine):
            raise RuntimeError(f"render: ale-link {name} logged {len(sent)} frames, the relay saw {len(mine)}")
        for b, line in zip(mine, sent):
            b["ale_link_tx"] = line.split(" ms: ", 1)[1]
            dec = " ".join(w.split(":")[0] + ":" + w.split(":")[1] for w in b["expect"]["words"])
            if dec != b["ale_link_tx"]:
                raise RuntimeError(f"render: {b['id']}: ale-link sent {b['ale_link_tx']!r}, ale-rx reads {dec!r}")
    # Anchors: each burst follows the last burst of either station that ended before it began.
    for i, b in enumerate(bursts):
        prev = [p for p in bursts[:i] if p["end"] <= b["start"]]
        if not prev:
            b["anchor"], b["gap"] = ["start"], b["start"]
        else:
            p = max(prev, key=lambda q: q["end"])
            b["anchor"] = [p["station"], p["id"], p["program"], p["k"]]
            b["gap"] = b["start"] - p["end"]
    man = {"mode": MODE, "updu_hex": data.hex(), "ale": ALE_ADDR, "addresses": ADDR,
           "node_extra": NODE_EXTRA, "ale_opts": ALE_OPTS, "node_exit": codes,
           "bursts": [{k: v for k, v in b.items() if k != "x"} for b in bursts]}
    man["keys"] = pack_keys(run, bursts)
    with open(os.path.join(run, "manifest.json"), "w") as f:
        json.dump(man, f, indent=1)
    return man


def id_burst(text, where):
    """A 600S burst of text from gale-tx (8 kHz, KEY_DBFS peak), as 48 kHz samples."""
    pin, pout = os.path.join(where, "id.bin"), os.path.join(where, "id.wav")
    with open(pin, "wb") as f:
        f.write(text.encode())
    subprocess.run([sys.executable, "-I", GALE_TX, "--waveform", "110a", "--mode", "600S", "--in", pin,
                    "--out", pout, "--level-dbfs", str(KEY_DBFS), "--lead-ms", "0", "--tail-ms", "0"],
                   check=True, capture_output=True)
    sr, x = read_wav(pout)
    return to_relay_rate(x) if sr == CAP_RATE else x


def pack_keys(run, bursts):
    """Station A's bursts into the pass 1 keys and B's into pass 2, in order, each key at most
    KEY_MAX_S: PAD, the identification burst, ID_GAP, then bursts GAP_S apart, PAD."""
    keys_dir = os.path.join(run, "keys")
    os.makedirs(keys_dir, exist_ok=True)
    work = scratch("s5066-6a-id.")
    keys, n = [], 0
    try:
        for pas, station in ((1, "a"), (2, "b")):
            mine = [b for b in bursts if b["station"] == station]
            groups, cur, length = [], [], 0.0
            id_s = 4.0  # an upper bound on the 600S identification burst
            for b in mine:
                d = len(b["x"]) / RATE
                need = (GAP_S if cur else 0.0) + d
                if cur and 2 * PAD_S + id_s + ID_GAP_S + length + need > KEY_MAX_S:
                    groups.append(cur)
                    cur, length, need = [], 0.0, d
                cur.append(b)
                length += need
            if cur:
                groups.append(cur)
            for g in groups:
                n += 1
                name = f"K{n}"
                text = f"DE AAM402 S5066 6A {name} PASS {pas} {g[0]['id']}-{g[-1]['id']}"
                idx = id_burst(text, work)
                peak = max(float(np.max(np.abs(b["x"]))) for b in g)
                gain = 10 ** (KEY_DBFS / 20) / peak
                parts, offsets, t = [np.zeros(int(PAD_S * RATE)), idx, np.zeros(int(ID_GAP_S * RATE))], [], 0.0
                t = (len(parts[0]) + len(parts[1]) + len(parts[2])) / RATE
                for i, b in enumerate(g):
                    if i:
                        parts.append(np.zeros(int(GAP_S * RATE)))
                        t += GAP_S
                    offsets.append({"id": b["id"], "at_s": round(t, 4), "seconds": round(len(b["x"]) / RATE, 4)})
                    parts.append(b["x"] * gain)
                    t += len(b["x"]) / RATE
                parts.append(np.zeros(int(PAD_S * RATE)))
                x = np.concatenate(parts)
                if len(x) / RATE > KEY_MAX_S:
                    raise RuntimeError(f"{name}: {len(x) / RATE:.1f} s, over {KEY_MAX_S} s")
                f = f"keys/{name}-pass{pas}-{station.upper()}.48k.wav"
                write_wav(os.path.join(run, f), RATE, x)
                keys.append({"key": name, "pass": pas, "station": station, "file": f,
                             "sha256": sha256_file(os.path.join(run, f)), "seconds": round(len(x) / RATE, 2),
                             "peak_dbfs": round(20 * np.log10(np.max(np.abs(x))), 2), "text": text,
                             "id_seconds": round(len(idx) / RATE, 2), "id_at_s": PAD_S, "gain": gain,
                             "bursts": offsets})
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return keys


def print_keys(man):
    bursts = {b["id"]: b for b in man["bursts"]}
    total = 0.0
    for k in man["keys"]:
        total += k["seconds"]
        print(f"{k['key']}  pass {k['pass']}  station {k['station'].upper()}  {k['seconds']:5.1f} s  "
              f"peak {k['peak_dbfs']:.1f} dBFS  {k['file']}")
        print(f"     ID 600S: \"{k['text']}\"")
        for o in k["bursts"]:
            b = bursts[o["id"]]
            what = " ".join(b["expect"].get("dpdus", [])) if b["program"] == "modem" else \
                b.get("ale_link_tx", " ".join(w.split(":")[0] + ":" + w.split(":")[1] for w in b["expect"]["words"]))
            print(f"     {o['id']} at {o['at_s']:5.2f} s, {o['seconds']:5.2f} s, "
                  f"{'110A ' + MODE if b['program'] == 'modem' else '2G ALE'}: {what}")
    print(f"{len(man['keys'])} keys, {total:.1f} s keyed in all")


# ---------------------------------------------------------------- simulate a capture

def sixa_model(path, ref_x8):
    """The 6a radio path as a recorded 6a capture shows it: the magnitude response (the
    capture's 110A burst spectrum, less its noise, over the spectrum of a 110A burst as sent)
    and the capture's own noise. Returns (fir taps at 8 kHz, noise samples, SNR dB in 3 kHz)."""
    sr, x = read_wav(path)
    if sr != CAP_RATE:
        raise ValueError(f"{path}: {sr} Hz, want {CAP_RATE}")
    hop = CAP_RATE // 10
    e = np.array([np.mean(x[i:i + hop] ** 2) for i in range(0, len(x) - hop, hop)])
    db = 10 * np.log10(e + 1e-20)
    floor = np.percentile(db, 10)
    act = db > floor + 10
    quiet = db < floor + 1.5
    noise = np.concatenate([x[i * hop:(i + 1) * hop] for i in np.where(quiet)[0]])
    # The keyed spans, each taken whole; a test tone (one line holding most of the power) is
    # not a 110A burst and is left out.
    spans, i = [], 0
    while i < len(act):
        if act[i]:
            j = i
            while j < len(act) and act[j]:
                j += 1
            if j - i >= 10:
                spans.append(x[i * hop:j * hop])
            i = j
        else:
            i += 1
    keep = []
    for seg in spans:
        _, p = welch(seg, CAP_RATE, nperseg=512)
        if p.max() < 0.2 * p.sum():
            keep.append(seg)
    if not keep:
        raise ValueError(f"{path}: no 110A burst found")
    sig = np.concatenate(keep)
    f, ps = welch(sig, CAP_RATE, nperseg=512)
    _, pn = welch(noise, CAP_RATE, nperseg=512)
    _, pr = welch(ref_x8[np.abs(ref_x8) > 1e-4], CAP_RATE, nperseg=512)
    band = (f >= 400) & (f <= 3200)
    h = np.sqrt(np.clip(ps - pn, 1e-30, None) / np.clip(pr, 1e-30, None))
    h[~band] = 0.0
    h /= h[np.argmin(np.abs(f - 1800))]
    h = np.clip(h, 0, 4.0)
    taps = firwin2(255, f / (CAP_RATE / 2), h)
    snr = 10 * np.log10(np.sum((ps - pn)[band].clip(0)) / np.sum(pn[(f >= 300) & (f <= 3300)]))
    return taps, noise, float(snr)


def shift(x, hz):
    if not hz:
        return x
    z = hilbert(x) * np.exp(2j * np.pi * hz * np.arange(len(x)) / CAP_RATE)
    return z.real


def simulate(run, out, model="clean", snr=None, model_capture=None, foff=0.0, drop=None, seed=1,
             between_s=12.0):
    """The capture of the keys as the RSP2 would record them, at 8 kHz."""
    man = load(run)
    rng = np.random.default_rng(seed)
    pieces = [np.zeros(int(5 * CAP_RATE))]
    taps, noise_src, snr_used = None, None, snr
    for k in man["keys"]:
        _, x = read_wav(os.path.join(run, k["file"]))
        x8 = to_cap_rate(x)
        if drop:
            for o in k["bursts"]:
                if o["id"] == drop:
                    a = int(o["at_s"] * CAP_RATE)
                    x8[a:a + int(o["seconds"] * CAP_RATE)] = 0.0
        pieces.append(x8)
        pieces.append(np.zeros(int(between_s * CAP_RATE)))
    y = np.concatenate(pieces)
    if model == "sixa":
        first = next(b for b in man["bursts"] if b["program"] == "modem")
        _, rx48 = read_wav(os.path.join(run, first["file"]))
        taps, noise_src, snr_cap = sixa_model(model_capture, to_cap_rate(rx48))
        y = np.convolve(y, taps, mode="same")
        snr_used = snr_cap if snr is None else snr
    elif model == "awgn":
        sos = butter(6, [300, 3300], btype="bandpass", fs=CAP_RATE, output="sos")
        y = sosfilt(sos, y)
    y = shift(y, foff)
    if model in ("sixa", "awgn"):
        # Noise at snr_used in 3 kHz against the keys' active signal power.
        act = np.abs(y) > 1e-4
        p_sig = float(np.mean(y[act] ** 2))
        if model == "sixa":
            reps = int(np.ceil(len(y) / len(noise_src)))
            nz = np.tile(noise_src, reps)[:len(y)]
            nz = nz * rng.choice([-1.0, 1.0])
            start = int(rng.integers(0, len(noise_src)))
            nz = np.roll(nz, start)
        else:
            nz = sosfilt(butter(6, [300, 3300], btype="bandpass", fs=CAP_RATE, output="sos"),
                         rng.standard_normal(len(y)))
        nz *= np.sqrt(p_sig / 10 ** (snr_used / 10) / np.mean(nz ** 2))
        y = y + nz
    peak = float(np.max(np.abs(y)))
    if peak > 0.9:
        y *= 0.9 / peak
    write_wav(out, CAP_RATE, y)
    return {"out": out, "model": model, "snr_db": snr_used, "foff_hz": foff, "drop": drop,
            "seconds": round(len(y) / CAP_RATE, 1)}


# ---------------------------------------------------------------- split the capture

def env_db(x, sr=CAP_RATE):
    """RMS per 10 ms, dBFS."""
    hop = sr // 100
    n = len(x) // hop
    return 20 * np.log10(np.sqrt(np.mean(x[:n * hop].reshape(n, hop) ** 2, axis=1)) + 1e-9)


def ref_active(x):
    """10 ms blocks of a rendered (noise-free) signal that carry signal."""
    return (env_db(x) > -50).astype(float)


def cap_floor(x):
    """A capture's noise floor, dBFS per 10 ms: its 10th percentile."""
    return float(np.percentile(env_db(x), 10))


def cap_active(x, floor):
    """10 ms blocks of a capture more than 6 dB over its noise floor."""
    return (env_db(x) > floor + 6).astype(float)


def ncc(a, b):
    """Normalised cross-correlation of b against every window of a (valid lags)."""
    n = len(b)
    if len(a) < n:
        return np.zeros(0)
    bz = b - b.mean()
    nb = np.linalg.norm(bz)
    cs = np.concatenate([[0.0], np.cumsum(a)])
    cs2 = np.concatenate([[0.0], np.cumsum(a * a)])
    s1 = cs[n:] - cs[:-n]
    s2 = cs2[n:] - cs2[:-n]
    var = np.clip(s2 - s1 * s1 / n, 1e-12, None)
    return np.correlate(a, bz, mode="valid") / (nb * np.sqrt(var) + 1e-12)


def find_messages(x):
    """Every 110A message m110a_rx finds in a capture: [{start_s, text, success}], the whole
    capture in pieces as tools/m110a_check.py reads a long recording."""
    msgs = []
    step = (m110a_check.CHUNK_S - m110a_check.OVERLAP_S) * CAP_RATE
    for start in range(0, max(1, len(x) - m110a_check.OVERLAP_S * CAP_RATE), step):
        piece = x[start:start + m110a_check.CHUNK_S * CAP_RATE]
        if len(piece) < CAP_RATE:
            break
        _, text = m110a_check.run_rx(M110A_RX, np.round(piece * 32768.0), CAP_RATE)
        for m in m110a_check.parse(text):
            if "start_s" in m:
                m["start_s"] += start / CAP_RATE
                if not any(abs(m["start_s"] - o["start_s"]) < 1 for o in msgs):
                    msgs.append(m)
    return msgs


def split(run, captures):
    """Find every key in the captures and cut each of its bursts out at 8 kHz. A key is found
    by its identification burst, decoded by m110a_rx, its text exact; then placed to 10 ms by
    the key's envelope against the capture's (robust to a frequency offset). A key whose
    identification burst does not decode is looked for by its envelope alone, and marked so.
    Writes RUN/rx/ and RUN/split.json."""
    man = load(run)
    caps = []
    for c in captures:
        sr, x = read_wav(c)
        if sr != CAP_RATE:
            raise ValueError(f"{c}: {sr} Hz, want {CAP_RATE}")
        fl = cap_floor(x)
        caps.append((c, x, cap_active(x, fl), fl, find_messages(x)))
    rx = os.path.join(run, "rx")
    os.makedirs(rx, exist_ok=True)
    res = {"captures": captures, "keys": []}
    hop = CAP_RATE // 100
    for k in man["keys"]:
        _, kx = read_wav(os.path.join(run, k["file"]))
        kx8 = to_cap_rate(kx)
        ke = ref_active(kx8)
        entry = {"key": k["key"], "found": False}
        res["keys"].append(entry)
        hit = None
        for ci, cap in enumerate(caps):
            for m in cap[4]:
                if m.get("success") and m.get("text", "") == k["text"]:
                    hit = (ci, m)
                    break
            if hit:
                break
        if hit:
            ci, m = hit
            c, x, ca, floor, _ = caps[ci]
            guess = int(round((m["start_s"] - k["id_at_s"]) * 100))
            lo = max(0, guess - 100)
            corr = ncc(ca[lo:lo + len(ke) + 200], ke)
            if len(corr) and corr.max() > 0.3:
                at = lo + int(np.argmax(corr))
                cv = float(corr.max())
            else:
                at, cv = guess, None
            how = "id"
        else:
            best = None
            for ci, (c, x, ca, _, _) in enumerate(caps):
                corr = ncc(ca, ke)
                if len(corr) and (best is None or corr.max() > best[0]):
                    best = (float(corr.max()), ci, int(np.argmax(corr)))
            if best is None or best[0] < 0.5:
                entry["corr"] = None if best is None else round(best[0], 3)
                continue
            cv, ci, at = best
            c, x, _, floor, _ = caps[ci]
            how = "envelope"
        start = at * hop
        entry.update({"found": True, "by": how, "capture": os.path.basename(c), "at_s": round(start / CAP_RATE, 2),
                      "corr": None if cv is None else round(cv, 3), "bursts": []})
        a = start + int(k["id_at_s"] * CAP_RATE)
        idm = decode_modem(x[max(0, a - int(0.3 * CAP_RATE)):a + int((k["id_seconds"] + 0.6) * CAP_RATE)])
        entry["id_text"] = idm.get("text", "")
        entry["id_ok"] = bool(idm.get("success")) and idm.get("text", "") == k["text"]
        for o in k["bursts"]:
            # Fine alignment: the burst's own envelope, within 0.2 s of where the key puts it.
            b0 = start + int(o["at_s"] * CAP_RATE)
            seg = kx8[int(o["at_s"] * CAP_RATE):int((o["at_s"] + o["seconds"]) * CAP_RATE)]
            be = ref_active(seg)
            lo = max(0, b0 - int(0.2 * CAP_RATE))
            ce = cap_active(x[lo:b0 + len(seg) + int(0.2 * CAP_RATE)], floor)
            shift_s = 0.0
            cc = ncc(ce, be) if be.any() else np.zeros(0)
            if len(cc):
                b0 = lo + int(np.argmax(cc)) * (CAP_RATE // 100)
                shift_s = (b0 - (start + int(o["at_s"] * CAP_RATE))) / CAP_RATE
            m = int(MARGIN_S * CAP_RATE)
            cut = x[max(0, b0 - m):b0 + len(seg) + m]
            f = f"rx/{o['id']}.8k.wav"
            write_wav(os.path.join(run, f), CAP_RATE, cut)
            entry["bursts"].append({"id": o["id"], "file": f, "at_s": round(b0 / CAP_RATE, 3),
                                    "fine_shift_s": round(shift_s, 3), "pre_s": MARGIN_S})
    with open(os.path.join(run, "split.json"), "w") as f:
        json.dump(res, f, indent=1)
    return res


# ---------------------------------------------------------------- check

def load(run):
    with open(os.path.join(run, "manifest.json")) as f:
        return json.load(f)


def check_bytes(run, man, cut):
    """Pass mark 1: every burst from the capture decodes to what was rendered."""
    rows = []
    for b in man["bursts"]:
        row = {"id": b["id"], "program": b["program"]}
        rows.append(row)
        if b["id"] not in cut:
            row.update(ok=False, why="not found in the capture")
            continue
        _, x = read_wav(os.path.join(run, cut[b["id"]]["file"]))
        if b["program"] == "modem":
            msg = decode_modem(x)
            pay, frames = payload_of(msg)
            want = bytes.fromhex(b["expect"]["hex"])
            row.update(success=int(msg.get("success", 0)), eom=int(msg.get("eom", 0)),
                       snr_db=msg.get("snr_db"), quality_db=msg.get("quality_db"),
                       dpdus=[f["name"] for f in frames], crc_ok=all(f["seg_ok"] for f in frames),
                       bytes=len(pay), exact=pay == want)
            if pay != want:
                diff = [i for i in range(min(len(pay), len(want))) if pay[i] != want[i]]
                row["differ"] = {"got_bytes": len(pay), "want_bytes": len(want), "first_offsets": diff[:8]}
            row["ok"] = bool(row["exact"] and row["crc_ok"] and row["dpdus"] == b["expect"]["dpdus"])
        else:
            got = ale_word_list(decode_ale(x))
            row.update(words=got, exact=got == b["expect"]["words"])
            row["ok"] = row["exact"]
    return rows


def capture_script(run, man, cut, station):
    """The bursts of station, cut from the capture, as a ScriptSide script for a replay against
    the other station. Each is scaled to the rendered burst's level (the SNR is kept)."""
    out = []
    for b in man["bursts"]:
        if b["station"] != station:
            continue
        c = cut[b["id"]]
        _, x8 = read_wav(os.path.join(run, c["file"]))
        _, ref = read_wav(os.path.join(run, b["file"]))
        x = to_relay_rate(x8)
        pre = int(round(c["pre_s"] * RATE))
        core = x[pre:pre + len(ref)]
        p_ref = float(np.mean(ref[np.abs(ref) > 1e-4] ** 2))
        p_core = float(np.mean(core ** 2)) * len(core) / max(1, int(np.sum(np.abs(ref) > 1e-4)))
        x = x * np.sqrt(p_ref / max(p_core, 1e-20))
        a = b["anchor"]
        if a[0] == "start":
            anchor = ("start",)
        elif a[0] == station:
            anchor = ("script", a[1])
        else:
            anchor = ("live", a[2], a[3])
        out.append({"id": b["id"], "anchor": anchor, "gap": b["gap"], "pre": int(round(c["pre_s"] * 100)),
                    "audio": x, "dur": b["end"] - b["start"]})
    return out


def compare_bursts(run, man, live_bursts, station):
    """The live station's bursts against the rendered ones (the ones keyed): sample for sample,
    and for a modem burst that differs, by its decoded bytes."""
    want = [b for b in man["bursts"] if b["station"] == station]
    rows = []
    for b in want:
        got = next((g for g in live_bursts if g["program"] == b["program"] and g["k"] == b["k"]), None)
        row = {"id": b["id"], "program": b["program"]}
        rows.append(row)
        if got is None:
            row.update(ok=False, why="not sent")
            continue
        _, ref = read_wav(os.path.join(run, b["file"]))
        x = burst_samples(got)
        r16 = np.round(ref * 32768).astype(np.int32)
        x16 = np.round(x * 32768).astype(np.int32)
        r16, x16 = np.trim_zeros(r16), np.trim_zeros(x16)
        row["samples_equal"] = bool(len(r16) == len(x16) and np.array_equal(r16, x16))
        row["seconds"] = round(len(x) / RATE, 2)
        if row["samples_equal"]:
            row["ok"] = True
            continue
        if b["program"] == "modem":
            msg = decode_modem(to_cap_rate(x))
            pay, frames = payload_of(msg)
            want_b = bytes.fromhex(b["expect"]["hex"])
            diff = [i for i in range(min(len(pay), len(want_b))) if pay[i] != want_b[i]]
            row.update(dpdus=[f["name"] for f in frames], bytes_equal=pay == want_b,
                       differ_offsets=diff[:16], len_got=len(pay), len_want=len(want_b))
            row["ttd_only"] = bool(pay != want_b and len(pay) == len(want_b) and ttd_only(want_b, pay))
            row["ok"] = bool(pay == want_b or row["ttd_only"])
        else:
            got_w = ale_word_list(decode_ale(to_cap_rate(x)))
            row.update(words_equal=got_w == b["expect"]["words"])
            row["ok"] = row["words_equal"]
    extra = [g for g in live_bursts if not any(b["program"] == g["program"] and b["k"] == g["k"] for b in want)]
    if extra:
        rows.append({"id": "extra", "ok": False, "why": f"{len(extra)} burst(s) not in the rendered exchange: "
                     + ", ".join(f"{g['program']} {g['k']}" for g in extra)})
    return rows


def ttd_only(want, got):
    """want and got differ only in the DATA S_PDU's time to die (and the CRCs that cover it):
    the node stamps TTD from its own clock when the request arrives (src/s5066_node.cpp, MX
    A-0168), so a live run's first data segment can never match the render's."""
    fw, _ = deframe(want)
    fg, _ = deframe(got)
    if [f["name"] for f in fw] != [f["name"] for f in fg]:
        return False
    for a, b in zip(fw, fg):
        x = want[a["offset"]:a["offset"] + a["length"]]
        y = got[b["offset"]:b["offset"] + b["length"]]
        if x == y:
            continue
        if not b["seg_ok"] or a["type"] not in (0, 2):
            return False
        m = x[5] >> 5
        hlen = 2 + m + (x[5] & 0x1F)
        seg_x, seg_y = x[hlen:-4], y[hlen:-4]
        # C_PDU START: the segment opens with the C_PDU byte, then the S_PDU: type and
        # priority, SAPs, flags with TTD day, TTD half seconds (2 bytes).
        if x[:hlen] != y[:hlen] or len(seg_x) != len(seg_y) or len(seg_x) < 6:
            return False
        d = [i for i in range(len(seg_x)) if seg_x[i] != seg_y[i]]
        if any(i not in (3, 4, 5) for i in d) or (seg_x[3] & 0xF0) != (seg_y[3] & 0xF0):
            return False
    return True


def replay(run, man, cut, live, timeout_pad=90):
    """Run station `live` with the other station's captured bursts. Returns the result row."""
    other = "b" if live == "a" else "a"
    where = scratch(f"s5066-6a-replay-{live}.")
    script = ScriptSide(other, capture_script(run, man, cut, other))
    st = Stations(where, live=(live,), script=script)
    data = bytes.fromhex(man["updu_hex"])
    want_n = {p: sum(1 for b in man["bursts"] if b["station"] == live and b["program"] == p)
              for p in ("modem", "ale")}
    ref_len = max(b["end"] for b in man["bursts"]) / 100.0
    side = st.sides[live]
    c = None
    try:
        c = st.client(live)
        script.arm(st.relay.n)  # "start" anchors count from here, as from the request in the render
        if live == "a":
            c.send(unidata(SAP, ADDR["b"], data))

        def settled():
            if not script.finished() or side.busy():
                return False
            if any(side.counts[p] < want_n[p] for p in want_n):
                return False
            last = max([b["end"] for b in side.bursts if b["end"] is not None] + [script.block])
            return st.relay.n - last > 400

        if live == "a":
            want = lambda e: any(p["type"] in (sis.UNIDATA_CONFIRM, sis.UNIDATA_REJECTED) for _, _, p in e)
        else:
            want = lambda e: any(p["type"] == sis.UNIDATA_INDICATION for _, _, p in e)
        ev = wait_events({live: c}, want, ref_len + timeout_pad, poll=settled)
    finally:
        if c is not None:
            c.close()
        codes = st.close()
    row = {"live": live, "logs": where, "node_exit": codes.get(live), "late_blocks": st.relay.late_blocks,
           "both_keyed_blocks": st.relay.both_keyed, "scripted_played": len(script.started),
           "scripted_total": len(script.script)}
    if live == "a":
        conf = [p for _, _, p in ev if p["type"] == sis.UNIDATA_CONFIRM]
        rej = [p for _, _, p in ev if p["type"] == sis.UNIDATA_REJECTED]
        row["confirm"] = len(conf) == 1 and not rej
        row["confirm_echo_ok"] = bool(conf) and data.startswith(conf[0]["data"])
        if rej:
            row["rejected_reason"] = rej[0]["reason"]
        done = row["confirm"] and row["confirm_echo_ok"]
    else:
        ind = [p for _, _, p in ev if p["type"] == sis.UNIDATA_INDICATION]
        row["indications"] = len(ind)
        row["updu_exact"] = len(ind) == 1 and ind[0]["updu"] == data and ind[0]["src"] == ADDR["a"]
        done = row["updu_exact"]
    row["bursts"] = compare_bursts(run, man, side.bursts, live)
    row["ok"] = bool(done and all(r["ok"] for r in row["bursts"]) and row["scripted_played"] == row["scripted_total"]
                     and row["node_exit"] == 0)
    return row


def check(run, skip_replay=False):
    man = load(run)
    with open(os.path.join(run, "split.json")) as f:
        sp = json.load(f)
    cut = {b["id"]: b for k in sp["keys"] if k.get("found") for b in k["bursts"]}
    v = {"keys": [{"key": k["key"], "found": k.get("found"), "id_ok": k.get("id_ok"), "id_text": k.get("id_text"),
                   "corr": k.get("corr")} for k in sp["keys"]]}
    v["bytes"] = check_bytes(run, man, cut)
    v["bytes_ok"] = all(r["ok"] for r in v["bytes"]) and all(k["found"] and k["id_ok"] for k in v["keys"])
    if not skip_replay and all(b["id"] in cut for b in man["bursts"]):
        v["replay_b"] = replay(run, man, cut, "b")
        v["replay_a"] = replay(run, man, cut, "a")
        v["replay_ok"] = v["replay_b"]["ok"] and v["replay_a"]["ok"]
    else:
        v["replay_ok"] = None if skip_replay else False
    v["pass"] = bool(v["bytes_ok"] and v["replay_ok"])
    with open(os.path.join(run, "verdict.json"), "w") as f:
        json.dump(v, f, indent=1, default=float)
    return v


def print_verdict(v):
    for k in v["keys"]:
        print(f"{k['key']}: {'found' if k['found'] else 'NOT FOUND'} (corr {k['corr']}), ID "
              f"{'ok' if k['id_ok'] else 'NOT OK'}: \"{k['id_text']}\"")
    for r in v["bytes"]:
        if r["program"] == "modem":
            extra = f"{' '.join(r.get('dpdus', []))}; {r.get('bytes')} bytes; SNR {r.get('snr_db')} dB" \
                if "dpdus" in r else r.get("why", "")
        else:
            extra = f"{len(r.get('words', []))} words" if "words" in r else r.get("why", "")
        print(f"  {r['id']} {r['program']:5s} {'exact' if r['ok'] else 'FAIL '}  {extra}")
    print(f"bytes: {'PASS' if v['bytes_ok'] else 'FAIL'}")
    for name in ("replay_b", "replay_a"):
        r = v.get(name)
        if not r:
            continue
        what = (f"indication exact {r['updu_exact']}" if r["live"] == "b"
                else f"confirm {r['confirm']}, echo {r['confirm_echo_ok']}")
        print(f"{name}: {'PASS' if r['ok'] else 'FAIL'}: {what}; scripted {r['scripted_played']}/"
              f"{r['scripted_total']}; both keyed {r['both_keyed_blocks']}; late blocks {r['late_blocks']}")
        for b in r["bursts"]:
            how = "samples equal" if b.get("samples_equal") else \
                ("TTD only" if b.get("ttd_only") else ("bytes equal" if b.get("bytes_equal") or b.get("words_equal")
                                                       else b.get("why", "DIFFERS")))
            print(f"    {b['id']} {b.get('program', ''):5s} {'ok' if b['ok'] else 'FAIL'}: {how}")
    print(f"PASS MARK: {'MET' if v['pass'] else 'NOT MET'}")


def need(paths):
    missing = [p for p in paths if not os.path.exists(p)]
    if missing:
        sys.exit("missing: " + ", ".join(missing))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("render")
    p.add_argument("--run", required=True)
    p.add_argument("--bytes", type=int, default=UPDU_LEN)
    p = sub.add_parser("keys")
    p.add_argument("--run", required=True)
    p = sub.add_parser("simulate")
    p.add_argument("--run", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--model", choices=("clean", "awgn", "sixa"), default="clean")
    p.add_argument("--snr", type=float)
    p.add_argument("--model-capture")
    p.add_argument("--foff", type=float, default=0.0)
    p.add_argument("--drop")
    p.add_argument("--seed", type=int, default=1)
    p = sub.add_parser("split")
    p.add_argument("--run", required=True)
    p.add_argument("captures", nargs="+")
    p = sub.add_parser("check")
    p.add_argument("--run", required=True)
    p.add_argument("--skip-replay", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "render":
        need([NODE, ALE_LINK, ALE_RX, M110_LAN, M110A_RX])
        print_keys(render(a.run, a.bytes))
    elif a.cmd == "keys":
        print_keys(load(a.run))
    elif a.cmd == "simulate":
        if a.model == "sixa" and not a.model_capture:
            ap.error("--model sixa needs --model-capture")
        if a.model == "awgn" and a.snr is None:
            ap.error("--model awgn needs --snr")
        print(json.dumps(simulate(a.run, a.out, a.model, a.snr, a.model_capture, a.foff, a.drop, a.seed)))
    elif a.cmd == "split":
        need([M110A_RX])
        r = split(a.run, a.captures)
        for k in r["keys"]:
            print(f"{k['key']}: " + (f"{k['capture']} at {k['at_s']} s, corr {k['corr']}, ID \"{k['id_text']}\""
                                     if k["found"] else f"not found (corr {k.get('corr')})"))
        return 0 if all(k["found"] for k in r["keys"]) else 1
    elif a.cmd == "check":
        need([NODE, ALE_LINK, ALE_RX, M110_LAN, M110A_RX])
        v = check(a.run, a.skip_replay)
        print_verdict(v)
        return 0 if v["pass"] or (a.skip_replay and v["bytes_ok"]) else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
