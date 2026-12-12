# SPDX-License-Identifier: GPL-3.0-or-later
"""Off-air interop of external recordings with the localhost RTP receiver and WAV writers."""
import concurrent.futures
import json
import math
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import wave

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_live_110a import free_rtp_modem_base, rtp, sr  # noqa: E402


ROOT = Path(__file__).resolve().parents[1]
RATE = 48000
# RapidM recording set in third_party/m110b-appc/docs/RESULTS.md. Seven
# matrix entries miss its first-burst clean gate, as does uncoded R05.1.
APPC_MISSES = {"3200S", "3200US", "3200VS", "4800US", "8000VS", "9600US", "9600VS", "12800US"}
APPC_MODES = {f"{rate}{il}" for rate in (3200, 4800, 6400, 8000, 9600)
              for il in ("US", "VS", "S", "M", "L", "VL")} | {"12800U"}
D_INTERLEAVE = {"ultra-short": "U", "short": "S", "medium": "M", "long": "L"}


def tool(name):
    directory = "MODE_INTEROP_APPC_BIN" if name.startswith("appc_") else "MODE_INTEROP_MODEM_BIN"
    path = Path(os.environ[directory]).resolve() / name
    if not os.access(path, os.X_OK):
        raise RuntimeError(f"{name} is missing or not executable in {directory}")
    return path


def run(name, args, **options):
    binary = tool(name) if name != "gale-tx" else sys.executable
    if name == "gale-tx":
        args = ["-I", ROOT / "tools/gale_tx.py", *args]
    result = subprocess.run([binary, *args], capture_output=True, timeout=900, **options)
    if result.returncode != 0 and not (name == "m110a_rx" and result.returncode == 1):
        raise RuntimeError(f"{name} exited {result.returncode}")
    return result.stdout.decode()


def key_values(output):
    return dict(line.split("=", 1) for line in output.splitlines() if "=" in line)


def appc_reports(path, *args):
    return [row for row in map(json.loads, run("appc_rx", [*args, path]).splitlines())
            if row.get("type") == "burst"]


def offline_a(path, work, mode="AUTO"):
    import numpy as np
    from scipy.signal import hilbert, resample_poly

    # m110a_rx accepts complex IQ. Follow test/rx/reencode_check.py's analytic
    # audio conversion, in overlapping chunks to bound memory for the RM6 WAVs.
    iq = work / "audio.cf32"
    with wave.open(str(path)) as wav, iq.open("wb") as out:
        rate, frames = wav.getframerate(), wav.getnframes()
        for start in range(0, frames, 8 * rate):
            stop = min(start + 8 * rate, frames)
            left, right = max(0, start - rate), min(frames, stop + rate)
            wav.setpos(left)
            pcm = np.frombuffer(wav.readframes(right - left), dtype="<i2")
            z = resample_poly(hilbert(pcm.astype(float) / 32768), 2, 1)
            z = z[2 * (start - left):2 * (stop - left)]
            z *= np.exp(2j * np.pi * 10000 * np.arange(2 * start, 2 * stop) / (2 * rate))
            z.astype("<c8").tofile(out)
    output = run("m110a_rx", ["--mode", mode, "--rate", str(2 * rate), "--offset", "10000",
                             "--max-secs", str(frames / rate), iq])
    iq.unlink()
    return [(dict(re.findall(r"(\w+)=([^\s]+)", head)), bytes.fromhex(data))
            for head, data in re.findall(r"^msg=(.*)\n  text=.*\n  hex=([0-9a-f]*)$", output, re.M)]


def offline_d(path):
    fields = key_values(run("m110d_rx", [path]))
    escaped = fields.pop("text", "").encode("ascii")
    data = re.sub(rb"\\x([0-9a-f]{2})", lambda m: bytes.fromhex(m[1].decode()), escaped)
    return fields, data


def live_receive(path, work, port, appc):
    from array import array

    out = work / "live"
    args = [sys.executable, "-I", ROOT / "tools/live_110a.py", "run",
            "--modem", tool("m110_lan"), "--out-dir", out, "--group", "127.0.0.1",
            "--port", str(port), "--modem-port", str(port + 2),
            "--appc-rx", tool("appc_rx") if appc else ""]
    status = out / "status.json"
    with subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as proc:
        try:
            deadline = time.monotonic() + 20
            while not (status.exists() and json.loads(status.read_text())["dte_up"]):
                if proc.poll() is not None or time.monotonic() >= deadline:
                    raise RuntimeError("live receiver did not connect to its modem")
                time.sleep(0.05)

            with wave.open(str(path)) as wav, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as tx:
                if (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) != (RATE, 1, 2):
                    raise RuntimeError("expected mono 48 kHz PCM16")
                duration = wav.getnframes() / RATE
                chunks = (wav.getnframes() + 479) // 480
                # Lead and tail establish idle power and allow both receivers to close.
                start = time.monotonic()
                epoch = time.time()
                tail = 300 if appc else 800
                for i in range(200 + chunks + tail):
                    due = start + i / 100
                    time.sleep(max(0, due - time.monotonic()))
                    if i % 100 == 0:
                        tx.sendto(sr(0x5151, epoch + i / 100, i * 480), ("127.0.0.1", port + 1))
                    raw = wav.readframes(480) if 200 <= i < 200 + chunks else b""
                    pcm = array("h", raw.ljust(960, b"\0"))
                    # The source is little endian and RTP L16 is big endian.
                    pcm.byteswap()
                    tx.sendto(rtp(i, i * 480, pcm.tobytes(), 0x5151), ("127.0.0.1", port))
            if not appc:
                deadline = time.monotonic() + 30
                events = out / "events.jsonl"
                while time.monotonic() < deadline:
                    if '"waveform": "110D"' in events.read_text():
                        break
                    time.sleep(0.1)
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    raise RuntimeError("live receiver did not stop after replay")

    events = list(map(json.loads, (out / "events.jsonl").read_text().splitlines()))
    return out, events, epoch + 2, duration


def summarize(path, wave_name, offline, live, errors, signal_end=None):
    out, events, origin, duration = live
    bursts = [r for r in events if r["event"] == "burst"]
    modem_log = (out / "modem.log").read_text(errors="replace")
    modem_a_ends = re.findall(r"rx: burst \d+ ends at \d+\.\d+ s of input \(([^)]+)\)", modem_log)
    # The scanner can close on signal level before the decoder sees the
    # actual EOM. Appendix A LAST describes transfer order, not the air marker.
    modem_a_eoms = re.findall(r"streamed, \d+ blocks, \d+ bytes delivered, (EOM found|no EOM)", modem_log)
    a_eom = None
    if len(modem_a_ends) == 1:
        if len(modem_a_eoms) == 1:
            a_eom = modem_a_eoms[0] == "EOM found"
        elif modem_a_ends[0] == "EOM":
            a_eom = True
    observed = [{
        "waveform": r["waveform"], "mode": r["mode"], "last": r["last_flag"],
        "eom": a_eom if r["waveform"] == "110A" else r.get("eom", r["last_flag"]),
        "verdict": r["modem_verdict"], "bytes": r["bytes"],
        "start": round(r["carrier_sample_utc"] - origin, 3) if r["carrier_sample_utc"] else None,
        "span": round(r["no_carrier_sample_utc"] - r["carrier_sample_utc"], 3)
        if r["no_carrier_sample_utc"] and r["carrier_sample_utc"] else None,
        "latency": round(r["wall"] - r["no_carrier_sample_utc"], 3)
        if r["no_carrier_sample_utc"] else None,
        "after_recorded_signal_s": round(r["wall"] - origin - signal_end, 3)
        if signal_end is not None else None,
    } for r in bursts]
    diagnostics = [{"event": r["event"], "why": r.get("why")} for r in events if r["event"] in
                   {"appc-drop", "appc-limit", "appc-error", "appc-unavailable"}]
    modem_d = [
        {"mode": mode, "bytes": int(size), "eom": eom == "EOM found"}
        for mode, size, eom in re.findall(
            r"rx: 110D (D\d+[USML]) \d+ bps at \d+\.\d+ s of input: (\d+) bytes, (EOM found|no EOM)",
            modem_log)
    ]
    status = next(r for r in reversed(events) if r["event"] == "stop")
    if status["lost"] or status["modem_queue_drops"] or status["resyncs"]:
        errors.append(f"loopback lost={status['lost']} queue={status['modem_queue_drops']} resyncs={status['resyncs']}")
    if not status["modem_alive"]:
        errors.append("live modem exited during replay")
    matched = set()
    for mode, eom, expected in offline:
        match = False
        for r, row in zip(bursts, observed):
            if r["waveform"] == wave_name and r["mode"] == mode:
                data = (out / r["file"]).read_bytes() if r["file"] else b""
                equal = data == expected
                row["equal"] = row.get("equal", False) or equal
                if not equal and len(data) == len(expected):
                    row["differing_bytes"] = sum(actual != wanted for actual, wanted in zip(data, expected))
                same_eom = row["eom"] == eom or (wave_name == "110A" and row["eom"] is None and not eom)
                expected_verdict = "no-eom" if wave_name == "110D" and not eom else "accepted"
                if equal and same_eom and row["verdict"] == expected_verdict:
                    match = True
                    matched.add(r["burst"])
                    if wave_name == "110B-AppC" and (row["latency"] is None or row["latency"] > 2):
                        errors.append(f"{mode} delivered outside the 2 s loopback budget ({row['latency']} s)")
        if not match:
            errors.append(f"live/offline mismatch {mode} EOM={eom} ({len(expected)} bytes)")
    for r in bursts:
        if r["waveform"] == wave_name and r["modem_verdict"] == "accepted" and r["burst"] not in matched:
            errors.append(f"live accepted unmatched {r['mode']} ({r['bytes']} bytes)")
    print(json.dumps({"file": path.name, "wav_s": round(duration, 3), "live": observed,
                      "diagnostics": diagnostics, "modem_appa_end": modem_a_ends,
                      "modem_appd": modem_d, "errors": errors}), flush=True)


def receive_case(path, work, family, live):
    errors = []
    signal_end = None
    if family == "110D":
        fields, data = offline_d(path)
        eom = fields.get("eom") == "1"
        mode = "D" + fields["wid"] + D_INTERLEAVE[fields["interleaver"]]
        number, wid, match = re.match(
            r"(\d+)_WID(\d+)_\d+bps_[^_]+_(USHORT|SHORT|MEDIUM|LONG)", path.name).groups()
        label = f"D{int(wid)}{match[0]}"
        if not data or fields.get("wid_checksum") != "ok" or mode != label or eom != (int(number) != 60):
            errors.append(f"offline Appendix D decode failed the expected {label} mode, EOM or payload check")
        offline = [(mode, eom, data)] if data else []
        meta = {k: fields.get(k) for k in ("acq_time_s", "reencode_agree", "probe_quality", "blocks")}
        rate, start, end = active_wav(path)
        signal_end = end / rate
        meta.update(mode=mode, eom=eom, bytes=len(data), signal_s=round((end - start) / rate, 3))
        reports = (fields, len(data), rate, start, end)
    elif family == "110B-AppC":
        label = path.name.split("_")[2]
        label = "12800US" if label == "12800U" else label
        reports = appc_reports(path, "--out-dir", work)
        first = reports[0] if reports else {}
        clean = first.get("clean") and first.get("eom")
        if label in APPC_MISSES and clean:
            errors.append(f"documented offline miss {label} now passes")
        if label not in APPC_MISSES and (not clean or first["mode"] != label):
            errors.append(f"offline first burst did not pass the documented baseline for {label}")
        offline = [("C" + r["mode"], True, Path(r["payload_file"]).read_bytes())
                   for r in reports if r["eom"] and r["clean"]]
        meta = [{k: r[k] for k in ("mode", "start_s", "end_s", "eom", "clean", "bytes", "frames",
                                  "probe_sign_errors", "reencode_errors", "reencode_compared",
                                  "variant", "variant_settled")}
                for r in reports]
        if first:
            signal_end = first["end_s"]
    else:
        # These captures use the §5.3 serial preamble. Zero interleave shares
        # the short designation in Table XI, as does fixed-frequency 4800.
        label = path.name.split("_")[2]
        preamble = label.removesuffix("Zero") + "S" if label.endswith("Zero") else label
        reports_a = offline_a(path, work, "4800S" if preamble == "4800U" else preamble)
        offline = [(r["mode"], r["eom"] == "1", data)
                   for r, data in reports_a if r["success"] == "1" and data]
        meta = [{k: r[k] for k in ("mode", "start_s", "end_s", "d1", "d2", "eom", "success", "bytes")}
                for r, _ in reports_a]
        reports = []
        if reports_a:
            signal_end = float(reports_a[0][0]["end_s"])

    print(json.dumps({"file": path.name, "offline": meta}), flush=True)
    summarize(path, family, offline, live, errors, signal_end)
    return errors, reports


class ModeInterop(unittest.TestCase):
    def matrix(self, files, classify, check_tx):
        jobs = int(os.environ.get("MODE_INTEROP_JOBS", "4"))
        configured_port = os.environ.get("MODE_INTEROP_PORT")
        port = int(configured_port) if configured_port else free_rtp_modem_base(len(files))
        # Use a unique consecutive RTP/RTCP and modem port range for each case.
        def one(item):
            index, path = item
            with tempfile.TemporaryDirectory(prefix="mode-interop-") as scratch:
                work = Path(scratch)
                family = classify(path)
                live = live_receive(path, work, port + 5 * index, family != "110D")
                try:
                    errors, reports = receive_case(path, work, family, live)
                except (OSError, RuntimeError, subprocess.TimeoutExpired):
                    summarize(path, family, [], live, ["offline comparison unavailable"])
                    raise
                return [*errors, *check_tx(path, work, reports)]

        with concurrent.futures.ThreadPoolExecutor(jobs) as pool:
            futures = {pool.submit(one, item): item[1] for item in enumerate(files)}
            for future in concurrent.futures.as_completed(futures):
                with self.subTest(recording=futures[future].name):
                    self.assertFalse(future.result())

    @unittest.skipUnless(os.environ.get("MODE_INTEROP_APPC_DIR"), "set MODE_INTEROP_APPC_DIR for RM6 recordings")
    def test_appc(self):
        directory = Path(os.environ["MODE_INTEROP_APPC_DIR"]).resolve()
        files = sorted(directory.glob("RM6_110[AB]_*_32kb.wav"))
        expected = {f"RM6_110B_{mode}_32kb.wav" for mode in APPC_MODES | {"600Zero", "1200Zero", "2400Zero", "1200L"}}
        expected.update(f"RM6_110A_{mode}_32kb.wav" for mode in ("2400L", "4800U"))
        self.assertEqual({p.name for p in files}, expected, "expected the 37 RM6 recordings")
        # All inputs are mono PCM at the same rate. Start the longest replays first.
        files.sort(key=lambda p: p.stat().st_size, reverse=True)
        self.matrix(files, lambda p: "110B-AppC" if p.name.split("_")[2] in APPC_MODES else "110A",
                    compare_c)

    @unittest.skipUnless(os.environ.get("MODE_INTEROP_MODEM_BIN"), "set MODE_INTEROP_MODEM_BIN")
    def test_appd_no_eom_loopback(self):
        with tempfile.TemporaryDirectory(prefix="mode-interop-") as scratch:
            work = Path(scratch)
            src, wav = work / "synthetic.bin", work / "synthetic.wav"
            payload = b"Appendix D without an end marker"
            src.write_bytes(payload)
            run("m110d_tx", ["--wid", "3", "--interleaver", "s", "--no-eom",
                             "--in", src, "-o", wav])
            fields, decoded = offline_d(wav)
            self.assertEqual(fields["eom"], "0")
            self.assertTrue(decoded.startswith(payload))
            configured_port = os.environ.get("MODE_INTEROP_PORT")
            port = int(configured_port) if configured_port else free_rtp_modem_base()
            out, events, _, _ = live_receive(wav, work, port, False)
            burst = next(r for r in events if r.get("waveform") == "110D")
            self.assertEqual((burst["mode"], burst["eom"], burst["modem_verdict"]),
                             ("D3S", False, "no-eom"))
            self.assertEqual((out / burst["file"]).read_bytes(), decoded)

    @unittest.skipUnless(os.environ.get("MODE_INTEROP_110D_DIR"), "set MODE_INTEROP_110D_DIR for T5 recordings")
    def test_appd(self):
        directory = Path(os.environ["MODE_INTEROP_110D_DIR"]).resolve()
        files = sorted(directory.glob("*.wav"))
        self.assertTrue({p.name[:2] for p in files} >= {f"{i:02d}" for i in range(1, 61)},
                        "expected T5 recordings 01 through 60")
        self.matrix(files, lambda _: "110D", compare_d)


def known_audio(path, tx, start, sections, group_delay=0):
    """Compare payload-independent windows with one timing and phase fit per window."""
    import numpy as np
    from scipy.io import wavfile
    from scipy.signal import correlate, hilbert, resample_poly

    with wave.open(str(path)) as source:
        rate = source.getframerate()
        source_start = max(0, round(start * rate) - rate // 100)
        end = round(start * rate) + (max(b + n for b, n in sections) + group_delay) * (rate // 2400)
        source.setpos(source_start)
        source_samples = np.frombuffer(source.readframes(end - source_start + rate // 100), dtype="<i2")
    tx_rate, local = wavfile.read(tx)
    if tx_rate != rate:
        local = resample_poly(local.astype(float), rate, tx_rate)
    sps = rate // 2400
    margin = 6 * sps
    scores = []
    for begin, length in sections:
        # Exclude the pulse-shaper overlap with adjacent unknown data.
        lo = (begin + group_delay + 8) * sps
        hi = (begin + group_delay + length - 8) * sps
        if hi > len(local):
            return 0.0
        ref = hilbert(local[lo:hi].astype(float))
        center = round(start * rate) - source_start + lo
        source_lo = max(0, center - margin)
        samples = source_samples[source_lo:center + len(ref) + margin]
        if len(samples) < len(ref):
            return 0.0
        obs = hilbert(samples.astype(float))
        dot = correlate(obs, ref, mode="valid", method="fft")
        cumulative = np.r_[0, np.cumsum(abs(obs)**2)]
        power = cumulative[len(ref):] - cumulative[:-len(ref)]
        norm = np.linalg.norm(ref) * np.sqrt(power)
        scores.append(float(np.max(abs(dot) / np.maximum(norm, 1))))
    return min(scores)


def compare_c(path, work, reports):
    label = path.name.split("_")[2]
    if label not in APPC_MODES:
        return []
    mode = "12800US" if label == "12800U" else label
    source = work / "synthetic.bin"
    tx = work / "gale.wav"
    reference = reports[0] if reports else {}
    rate = int(re.match(r"\d+", mode)[0])
    # Use enough synthetic data to cross the first periodic header.
    source.write_bytes(bytes(rate * 12 * 80 // 800))
    run("gale-tx", ["--waveform", "110b-appc", "--mode", "C" + label, "--in", source,
                    "--out", tx, "--lead-ms", "0", "--tail-ms", "0"],
        env={**os.environ, "GALE_APPC_TX": str(tool("appc_tx"))})
    rendered = next(iter(appc_reports(tx, "--out-dir", work)), {})
    errors = []
    details = {"mode": "C" + mode, "gale_eom": rendered.get("eom"), "rm6_eom": reference.get("eom")}
    if (rendered.get("mode"), rendered.get("eom"), rendered.get("clean")) != (mode, True, True):
        errors.append("gale-tx Appendix C render failed its mode, EOM or clean check")
    elif Path(rendered["payload_file"]).read_bytes() != source.read_bytes():
        errors.append("gale-tx Appendix C render did not decode to the synthetic bytes")
    if not reference or reference["mode"] != mode:
        details["structure"] = "not comparable without a matching acquisition"
        errors.append("RM6 filename and acquired mode differ")
    else:
        start = reference["start_sample"] / RATE
        agc_symbols = 184
        preamble_start = start - agc_symbols / 2400
        details["preceding_agc"] = round(known_audio(path, tx, preamble_start, [(0, agc_symbols)]), 3)
        details["sync"] = round(known_audio(path, tx, preamble_start, [(agc_symbols, 184)]), 3)
        details["header"] = round(known_audio(path, tx, preamble_start, [(agc_symbols + 184, 103)]), 3)
        details["early_probes"] = round(known_audio(path, tx, preamble_start,
                                                   [(agc_symbols + 287 + 256 + f * 287, 31) for f in range(8)]), 3)
        if reference["frames"] > 72 and rendered.get("frames", 0) > 72:
            details["reinserted_header"] = round(known_audio(
                path, tx, preamble_start, [(agc_symbols + 72 * 287 + 256, 103)]), 3)
        if details["preceding_agc"] < 0.85:
            errors.append("RM6 and gale-tx AGC blocks differ")
        details["rm6_probe_sign_errors"] = reference["probe_sign_errors"]
        frames_per_block = reference["interleaver_frames"]
        bits_per_block = rate * 12 // 100 * frames_per_block
        expected_frames = math.ceil((reference["bytes"] * 8 + 32) / bits_per_block) * frames_per_block
        burst_seconds = (287 + 287 * expected_frames + 72 * ((expected_frames - 1) // 72)) / 2400
        details["frames"] = [reference["frames"], expected_frames]
        details["seconds"] = [round(reference["end_s"] - reference["start_s"], 3), round(burst_seconds, 3)]
        details["interleaver_frames"] = frames_per_block
        if (not reference["mode_from_header"] or min(
                details["sync"], details["header"], details["early_probes"], details.get("reinserted_header", 1)) < 0.85):
            errors.append("RM6 and gale-tx sync/header/probe structure differs")
        if reference["eom"] and reference["clean"]:
            if details["frames"][0] != details["frames"][1]:
                errors.append("RM6 and gale-tx frame count differs")
            duration_delta = reference["end_s"] - reference["start_s"] - burst_seconds
            if mode == "3200L" and reference["slips"] == 1:
                # RESULTS.md documents a 48-symbol deletion in this recording.
                if abs(duration_delta + 48 / 2400) > 0.002:
                    errors.append("RM6 3200L duration does not match the measured 48-symbol deletion")
            elif abs(duration_delta) > 0.02:
                errors.append("RM6 and gale-tx duration differs by more than 20 ms")
            if reference["probe_sign_errors"]:
                errors.append("RM6 and gale-tx probe sign differs")

    # At 12800 only the EOM can distinguish the three scramblers. The
    # whole-file decode runs with variant 0 and reports its EOM already.
    auto = reference if mode == "12800US" and reference.get("eom") else variant_sample(path, work, reference)
    details["rm6_variant"] = auto.get("variant") if auto.get("variant_settled") and auto["mode"] == mode else None
    details["variant_errors"] = [auto.get("reencode_errors"), auto.get("reencode_compared")]
    # The four FEC settings share the same waveform at the uncoded rate.
    comparable_variant = details["rm6_variant"]
    if mode == "12800US" and comparable_variant is not None:
        comparable_variant %= 3
    if comparable_variant not in (None, 0):
        errors.append("RM6 selected a different data variant from gale-tx variant 0")
    if reference.get("eom") and not rendered.get("eom"):
        errors.append("RM6 and gale-tx EOM differs")
    print(json.dumps({"file": path.name, "tx": details, "tx_errors": errors}), flush=True)
    return errors


def variant_sample(path, work, reference):
    if not reference:
        return {}
    # Three complete interleavers give auto sufficient observations for a lock
    # without decoding the entire recording a second time.
    output = work / "variant.wav"
    start = max(0, reference["start_sample"] - RATE // 2)
    seconds = 1 + 3 * reference["interleaver_frames"] * 0.12
    with wave.open(str(path)) as source, wave.open(str(output), "wb") as target:
        source.setpos(start)
        target.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        target.writeframes(source.readframes(math.ceil(seconds * RATE)))
    return next(iter(appc_reports(output, "--variant", "auto")), {})


def active_wav(path):
    import numpy as np
    from scipy.io import wavfile

    rate, pcm = wavfile.read(path, mmap=True)
    power = np.abs(pcm.astype(float))
    active = np.flatnonzero(power > power.max() / 100)
    return rate, int(active[0]), int(active[-1])


def compare_d(path, work, reports):
    reference, size, rate, start, end = reports
    wid = int(reference["wid"])
    il = D_INTERLEAVE[reference["interleaver"]]
    number = int(path.name.split("_")[0])
    single = number == 58
    superframes, tlc = (8, 8) if number == 59 else (1 if single else 3, 4)
    eom = number != 60
    source, tx = work / "synthetic.bin", work / "local.wav"
    source.write_bytes(bytes(size))
    args = ["--wid", str(wid), "--interleaver", "us" if il == "U" else il.lower(),
            "--pn", "continuous" if number in (56, 57) else "restart",
            "--superframes", str(superframes), "--tlc", str(tlc), "--in", source, "-o", tx]
    run("m110d_tx", args + (["--single-fixed"] if single else []) + ([] if eom else ["--no-eom"]))
    rendered, decoded = offline_d(tx)
    fields = ("preamble", "pn", "superframes", "counts", "wid_raw", "wid_checksum",
              "interleaver", "constraint_length", "blocks", "boundary_probe_after_frames", "eom")
    differences = {k: [reference.get(k), rendered.get(k)] for k in fields
                   if reference.get(k) != rendered.get(k)}
    # T5 has clean lead/tail silence. The first and last above -40 dB relative
    # to peak give an independent check of the total keyed length.
    _, tx_start, tx_end = active_wav(tx)
    symbols = 32 * (tlc + superframes * (10 if single else 18))
    sections = {"tlc": [(0, tlc * 32)], "preamble": [(tlc * 32, symbols - tlc * 32)]}
    if number in (56, 57):
        fixed_ninth = [tlc * 32 + (18 * m + 8) * 32 for m in range(superframes)]
        sections["preamble"] = [(first, 8 * 32) for first in range(tlc * 32, symbols, 18 * 32)]
        sections["preamble"] += [(ninth + 32, 9 * 32) for ninth in fixed_ninth]
    if wid != 0:
        u, k = (48, 48) if wid <= 2 else (96, 32) if wid <= 4 else (360, 24) if wid in (11, 12) else (256, 32)
        # Sample the first five mini-probes, bounded by the generated waveform.
        sections["probes"] = [(symbols + q * (u + k), k) for q in range(5)
                              if (symbols + q * (u + k) + k) * (rate // 2400) <= tx_end]
    # m110d_tx writes the whole causal pulse with its eight-symbol group delay.
    scores = {name: round(known_audio(path, tx, (start - tx_start) / rate, windows, group_delay=8), 3)
              for name, windows in sections.items()}
    expected_min = min(scores.values())
    if number in (56, 57):
        # Table D-XVIII has 256 chips. T5's ninth continuous-PN fixed symbol
        # differs from the defined sequence wrapped at chip 256.
        scores["ninth_fixed"] = round(known_audio(path, tx, (start - tx_start) / rate,
                                                  [(ninth, 32) for ninth in fixed_ninth], group_delay=8), 3)
    span_delta = (end - start - tx_end + tx_start) / rate
    errors = []
    if differences or expected_min < 0.85 or abs(span_delta) > 0.02:
        errors.append("T5 and m110d_tx structure differs")
    if decoded != bytes(size) or (rendered.get("eom") == "1") != eom:
        errors.append("m110d_tx synthetic payload or EOM failed")
    print(json.dumps({"file": path.name, "tx": {"mode": f"D{wid}{il}", "differences": differences,
                                               "known": scores, "duration_delta": round(span_delta, 4),
                                               "eom": eom}, "tx_errors": errors}), flush=True)
    return errors


if __name__ == "__main__":
    unittest.main()
