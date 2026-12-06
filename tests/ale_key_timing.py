#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Measures what one key order costs gale-key, for ALE link control under the station controller
(docs/station-controller.md, "ALE link control", "Keying inside 141B timing").

  python3 -I tests/ale_key_timing.py [N]

Two measurements, printed as one JSON object:

1. gale-key's order, end to end: the real tools/gale_key.py --serve, under the device guard,
   against the fakes of tests/test_gale_key.py (a fake core status, a fake controller answering
   `radio` at once, a fake aplay that lasts as long as the frame, a fake PTT port). N air orders
   of a 1.568 s WAV, the length of a four-word ALE frame (docs/ale-link.md), one after another, as
   the controller orders them: kind air, control local, with the claim and wav_sha256. For each:
   lead, from the order sent to the player started (the audio's start on the air, less the
   player's own start-up); tail, from the player's end to the reply (PTT off, unkey and the log).
2. The controller's `radio` answer: the FT-897D driver (tools/radio_drivers.py, plans/radios/
   ft897d.json) reading frequency and mode from tests/test_gale_rx.py's FakeFT897 on a pty, N
   times. gale-key asks `radio` twice per order (its gates and just before PTT on); the fake
   controller of part 1 answers at once, so this is added to the lead on a station.

Nothing here opens a device, keys or leaves this host. Every value is the tests' fakes'.
"""
import json
import os
import statistics
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))

import radio_drivers  # noqa: E402
import test_gale_key as tk  # noqa: E402
from test_gale_rx import FakeFT897  # noqa: E402

FRAME_S = 1.568  # four ALE words: 4 Trw (docs/ale-link.md, "Measured")
N = int(sys.argv[1]) if len(sys.argv) > 1 else 10
RESULT = {}


def stats(xs):
    xs = [round(x * 1000, 1) for x in xs]
    return {"n": len(xs), "min_ms": min(xs), "median_ms": statistics.median(xs), "max_ms": max(xs)}


class Measure(tk.Service):
    def test_order_cost(self):
        self.put_table(tk.shipped_table("amateur"))  # no station ID: an ALE frame carries none
        self.enable_air()
        wav = os.path.join(self.d, "frame.wav")
        tk.write_wav(wav, FRAME_S, rate=48000, amp=9900)
        self.start(FAKE_APLAY_SLEEP=str(FRAME_S))
        order = tk.hashed({"cmd": "key", "kind": "air", "control": "local", "final": False, "wav": wav,
                           "service": "amateur", "channel": "TEST1A", "claim": tk.CLAIM})
        lead, tail, total = [], [], []
        for i in range(N):
            before = len(self.aplay_records())
            t0 = time.time()
            rep = self.ctl(dict(order), 60)
            t1 = time.time()
            self.assertTrue(rep and rep.get("ok") and rep.get("keyed"), rep)
            recs = self.aplay_records()[before:]
            start = next(r["start"] for r in recs if "start" in r)
            end = next(r["end"] for r in recs if "end" in r)
            lead.append(start - t0)
            tail.append(t1 - end)
            total.append(t1 - t0)
        RESULT["gale_key_order"] = {"lead": stats(lead), "tail": stats(tail), "total": stats(total),
                                    "frame_s": FRAME_S}

    def test_radio_answer(self):
        spec = json.load(open(os.path.join(tk.REPO, "plans", "radios", "ft897d.json")))
        radio = FakeFT897(freq=tk.AUTO_FREQ, mode=0x0A)
        self.addCleanup(radio.close)
        drv = radio_drivers.open_driver(spec, path=radio.path)
        self.addCleanup(drv.close)
        drv.read()  # the first read waits out the resync idle of a fresh open
        xs = []
        for _ in range(N):
            t0 = time.monotonic()
            drv.read()
            xs.append(time.monotonic() - t0)
        RESULT["cat_read"] = stats(xs)


if __name__ == "__main__":
    # Only the two measurements: Measure inherits every test of tests/test_gale_key.py's Service.
    suite = unittest.TestSuite([Measure("test_order_cost"), Measure("test_radio_answer")])
    r = unittest.TextTestRunner(stream=sys.stderr, verbosity=1).run(suite)
    print(json.dumps(RESULT, indent=1))
    sys.exit(0 if r.wasSuccessful() else 1)
