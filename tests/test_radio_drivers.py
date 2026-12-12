#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for tools/radio_drivers.py, the station controller's radio drivers (D16), against
simulated radios (tests/radio_sims.py), and the harness test of stage 2's done-when: a second
receiver added as a row in the radio table with a simulated driver, with no change to the core or
the kiosk.

  cd tests && python3 -m unittest test_radio_drivers

No radio is touched: every port is a simulator in memory or on a pty. The frequencies are
made-up test values, not anyone's channel.
"""
import json
import os
import pathlib
import random
import re
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, "tools"))
sys.path.insert(0, HERE)

import radio_drivers as rd  # noqa: E402
from radio_sims import SIMS, PtyRadio, SimCIV, SimPort  # noqa: E402
import test_gale_rx as T  # noqa: E402  (the gale-rx harness: fixtures, fakes, the tool runner)

FILES = os.path.join(REPO, "plans", "radios")
NET_HZ = 14_234_560
NET2_HZ = 7_123_450
BAD_08_HZ = 10_850_000  # 5-byte packed BCD 01 08 50 00: carries byte 08
KEYING = {"icom-civ": lambda f: len(f) > 4 and f[4] == 0x1C,
          "kenwood-ascii": lambda f: f[:2] in (b"TX", b"RX", b"VX"),
          "yaesu-ascii": lambda f: f[:2] in (b"TX", b"RX", b"VX"),
          "yaesu-5byte": lambda f: 0x08 in f}


def spec(name):
    return rd.parse_radio_file(pathlib.Path(FILES, name).read_bytes(), name)


def all_specs():
    return {n: spec(n) for n in sorted(os.listdir(FILES))}


def drv_on(s, **sim_kw):
    sim = SIMS[s["family"]](**sim_kw)
    if s["family"] == "icom-civ":
        sim.addr = int(s["address"], 16)
    port = SimPort(sim)
    d = rd.open_driver(s, port=port)
    d._idle_until = 0.0
    return d, sim, port


class DataFiles(unittest.TestCase):
    """One data file per radio: each parses, names its family, and holds no frequency, call or serial."""

    def test_every_file_parses_and_every_family_has_one(self):
        specs = all_specs()
        self.assertEqual({s["family"] for s in specs.values()}, set(rd.FAMILIES))
        for n, s in specs.items():
            self.assertEqual(set(s["modes"]), {"DIG"}, n)

    def test_only_the_ft897d_is_tested(self):
        for n, s in all_specs().items():
            self.assertEqual(s["tested"], n == "ft897d.json", n)
            if not s["tested"]:
                self.assertIsNone(s["tested_on"])
                self.assertTrue(any(x.startswith("Untested") for x in s["sources"]), n)

    def test_ft897d_matches_gale_keys_dig_byte_and_the_old_constants(self):
        import radio_mode
        s = spec("ft897d.json")
        self.assertEqual(int(s["modes"]["DIG"]["code"], 16), radio_mode.MODES["DIG"])
        self.assertEqual((s["baud"], s["stop_bits"], s["tune_order"]), (4800, 2, ["freq", "mode", "freq"]))
        self.assertEqual(s["settle_s"], {"resync_idle": 0.3, "ack": 0.3, "reply_quiet": 0.05, "reply": 0.5,
                                         "write": 0.5, "after_set": 0})
        self.assertEqual(s["quirks"], {"ack_byte": True, "mode_mask": "7F"})

    def test_no_frequency_call_or_serial(self):
        """No number of four or more digits standing alone (a frequency in Hz, kHz or MHz, or a
        serial), no decimal, and no call sign shape, in any data file. A model name such as
        IC-7300 is not standing alone."""
        for n in os.listdir(FILES):
            text = pathlib.Path(FILES, n).read_text()
            obj = json.loads(text)
            nums = [v for v in _walk(obj) if isinstance(v, (int, float)) and not isinstance(v, bool)]
            self.assertTrue(all(v in rd.BAUDS or v <= 11 for v in nums), (n, "a number outside the schema"))
            for v in _walk(obj):
                if isinstance(v, str):
                    self.assertNotRegex(v, r"(?<![A-Za-z0-9-])\d{4,}(?![A-Za-z0-9])", n)
                    self.assertNotRegex(v, r"\d+\.\d+", n)
                    self.assertNotRegex(v, r"\b[AKNW][A-Z]?\d[A-Z]{1,3}\b", n)

    def test_refused_files(self):
        base = json.loads(pathlib.Path(FILES, "ic7300.json").read_text())
        y5 = json.loads(pathlib.Path(FILES, "ft897d.json").read_text())
        kw = json.loads(pathlib.Path(FILES, "ts590sg.json").read_text())
        cases = [(dict(base, address="BE"), "address"), (dict(base, address="E0"), "address"),
                 (dict(base, extra=1), "exactly the fields"), (dict(base, family="radio.dll"), "family"),
                 (dict(base, tested=True), "tested_on"), (dict(base, baud=4801), "baud"),
                 (dict(base, modes={"USB": base["modes"]["DIG"]}), "modes"),
                 (dict(base, tune_order=["freq", "mode"]), "tune_order"),
                 (dict(base, tune_order=["freq", "data", "mode"]), "tune_order"),
                 (dict(base, modes={"DIG": {"code": "01", "data": [{"set": "1C0001", "read": "1A06",
                                                                     "expect": "00"}]}}), "modes.DIG"),
                 (dict(kw, modes={"DIG": {"code": "2", "data": [{"set": "TX", "read": "DA", "expect": "DA1"}]}}),
                  "modes.DIG"),
                 (dict(y5, modes={"DIG": {"code": "08", "data": []}}), "PTT on"),
                 (dict(y5, address="01"), "address"), (dict(base, quirks={}), "quirks"),
                 (dict(base, settle_s=dict(base["settle_s"], reply=60)), "settle_s")]
        for obj, why in cases:
            with self.assertRaisesRegex(rd.Refused, why, msg=why):
                rd.parse_radio_file(json.dumps(obj).encode(), "x.json")
        with self.assertRaisesRegex(rd.Refused, "not JSON"):
            rd.parse_radio_file(b"{", "x.json")


def _walk(o):
    if isinstance(o, dict):
        for v in o.values():
            yield from _walk(v)
    elif isinstance(o, list):
        for v in o:
            yield from _walk(v)
    else:
        yield o


class Families(unittest.TestCase):
    """Each family against its simulated radio: set, read back, compare; refusals; the guard."""

    def test_tune_sets_and_reads_back_every_radio(self):
        for n, s in all_specs().items():
            d, sim, port = drv_on(s)
            self.assertEqual(d.tune(NET_HZ, "DIG"), (NET_HZ, "DIG"), n)
            self.assertEqual(sim.freq, NET_HZ, n)
            want = s["modes"]["DIG"]["code"]
            self.assertEqual(f"{sim.mode:02X}" if isinstance(sim.mode, int) else sim.mode, want, n)
            if s["modes"]["DIG"]["data"]:
                self.assertTrue(sim.data, f"{n}: data mode set up")
            for f in sim.frames:
                self.assertNotIn(0xBE, f, n)
                self.assertFalse(KEYING[s["family"]](f), (n, f))

    def test_tune_order_is_the_files(self):
        d, sim, _ = drv_on(spec("ic7300.json"))
        d.tune(NET_HZ, "DIG")
        cmds = [f[4] for f in sim.frames if f[2] == sim.addr]
        self.assertEqual(cmds[:3], [0x05, 0x06, 0x1A], "frequency, mode, then data mode")
        d, sim, _ = drv_on(spec("ft897d.json"))
        d.tune(NET_HZ, "DIG")
        self.assertEqual([f[4] for f in sim.frames], [0x01, 0x07, 0x01, 0x03])

    def test_data_mode_off_reads_back_as_usb(self):
        """A CI-V mode set turns data mode off; read back without it is USB, not DIG."""
        d, sim, _ = drv_on(spec("ic7300.json"))
        d.set_freq(NET_HZ)
        d.set_mode("DIG")
        self.assertEqual(d.read(), (NET_HZ, "USB"))
        d.data_setup("DIG")
        self.assertEqual(d.read(), (NET_HZ, "DIG"))
        d, sim, _ = drv_on(spec("ts590sg.json"))
        d.set_freq(NET_HZ)
        d.set_mode("DIG")
        self.assertEqual(d.read(), (NET_HZ, "USB"))

    def test_wrong_readback_is_returned_for_the_caller_to_compare(self):
        for n, s in all_specs().items():
            d, sim, _ = drv_on(s, fault="wrong-readback")
            hz, mode = d.tune(NET_HZ, "DIG")
            self.assertNotEqual(hz, NET_HZ, n)

    def test_a_silent_radio_is_a_cat_error(self):
        for n, s in all_specs().items():
            d, sim, _ = drv_on(s, mute=True)
            with self.assertRaises(rd.CatError, msg=n):
                d.read()

    def test_refusals_by_the_radio(self):
        d, sim, _ = drv_on(spec("ic7300.json"), fault="nak-data")
        with self.assertRaisesRegex(rd.CatError, "NAK"):
            d.tune(NET_HZ, "DIG")
        d, sim, port = drv_on(spec("ts590sg.json"))
        port.pending += b"?;"
        with self.assertRaisesRegex(rd.CatError, "refused"):
            d.set_freq(NET_HZ)

    def test_settable(self):
        for n, s in all_specs().items():
            self.assertIsNone(rd.settable(s, NET_HZ, "DIG"), n)
            for hz, mode in ((NET_HZ, "USB"), (NET_HZ, "FM"), (1_000_000, "DIG"), (31_000_000, "DIG")):
                self.assertIsNotNone(rd.settable(s, hz, mode), (n, hz, mode))
            self.assertEqual(rd.settable(s, BAD_08_HZ, "DIG") is None, s["family"] != "yaesu-5byte", n)

    def test_keying_refused_in_code_and_nothing_written(self):
        frames = {"icom-civ": [bytes.fromhex("FEFE94E01C0001FD"), bytes.fromhex("FEFE94E01C00FD"),
                               bytes.fromhex("FEFE94E01A0501FD"), bytes.fromhex("FEFE94E00701FD"),
                               bytes.fromhex("FEFE00E00501FD"), bytes.fromhex("FEFE94E0BEFD")],
                  "kenwood-ascii": [b"TX;", b"TX0;", b"RX;", b"VX1;", b"FA00014234560;TX;", b"EX0010000;"],
                  "yaesu-ascii": [b"TX1;", b"TX;", b"VX1;", b"EX0620;", b"MD0C;TX1;"],
                  "yaesu-5byte": [bytes([0, 0, 0, 0, 0x08]), bytes([0x08, 0, 0, 0, 0x03]), bytes([0, 0, 0, 0, 0x88]),
                                  bytes([0x0A, 0, 0, 0, 0xBE])]}
        for n, s in all_specs().items():
            d, sim, port = drv_on(s)
            for f in frames[s["family"]]:
                with self.assertRaises(rd.Refused, msg=(n, f)):
                    d._write_frame(f)
            self.assertEqual(bytes(port.written), b"", n)

    def test_fuzz_nothing_keying_and_no_be_reaches_any_radio(self):
        rnd = random.Random(16)
        for n, s in all_specs().items():
            d, sim, port = drv_on(s)
            fam = s["family"]
            for _ in range(4000):
                if fam in ("kenwood-ascii", "yaesu-ascii"):
                    f = (rnd.choice(["TX", "RX", "VX", "FA", "MD", "DA", "EX", "IF", "AI"])
                         + "".join(rnd.choice("0123456789ABC") for _ in range(rnd.randrange(0, 12))) + ";").encode()
                elif fam == "icom-civ":
                    f = bytes([0xFE, 0xFE, d.addr, 0xE0, rnd.choice([0x03, 0x04, 0x05, 0x06, 0x1A, 0x1C, 0x07, 0xBE])]
                              + [rnd.randrange(256) for _ in range(rnd.randrange(0, 6))] + [0xFD])
                else:
                    f = bytes(rnd.randrange(256) for _ in range(5))
                try:
                    d._write_frame(f)
                except rd.Refused:
                    pass
                port.pending.clear()
            self.assertNotIn(0xBE, bytes(port.written), n)
            for f in sim.frames:
                self.assertFalse(KEYING[fam](f), (n, f))

    def test_the_guard_runs_on_every_family(self):
        import cat_guard
        seen, orig = [], cat_guard.check_frame

        def spy(b):
            seen.append(bytes(b))
            return orig(b)
        cat_guard.check_frame = spy
        try:
            for n, s in all_specs().items():
                seen.clear()
                d, sim, port = drv_on(s)
                d.tune(NET_HZ, "DIG")
                self.assertEqual(bytes(port.written), b"".join(seen), f"{n}: every byte written went through the guard")
        finally:
            cat_guard.check_frame = orig

    def test_the_moved_code_sends_what_gale_rx_sent(self):
        """The FT-897D's frames are the ones gale-rx's own code built (OM p.65 examples)."""
        d, sim, port = drv_on(spec("ft897d.json"))
        d.set_freq(NET_HZ)
        d.set_mode("DIG")
        d.read_freq_mode()
        d.read_rx_status()
        self.assertEqual(bytes(port.written), bytes.fromhex("0142345601" "0A00000007" "0000000003" "00000000E7"))
        self.assertEqual(d.acks, 2)


class TxMeter(unittest.TestCase):
    """The FT-857/897 TX meter read (docs/yaesu-cat-undocumented.md, "The TX meters"): F7, then BD
    only while F7 says transmitting; the two frames exact, and for those two radios only."""

    F7, BD = bytes.fromhex("00000000F7"), bytes.fromhex("00000000BD")

    def test_only_the_exact_frames_and_only_on_the_857_and_897(self):
        for n, s in all_specs().items():
            if s["family"] != "yaesu-5byte":
                continue
            d, sim, port = drv_on(s)
            meter = n in ("ft857d.json", "ft897d.json")
            self.assertEqual(d.offers_tx_meter, meter, n)
            for f in (self.F7, self.BD):
                if meter:
                    self.assertEqual(d.check_frame(f), f, n)
                else:
                    with self.assertRaisesRegex(rd.Refused, "FT-857 or FT-897", msg=n):
                        d._write_frame(f)
            for f in (bytes.fromhex("01000000F7"), bytes.fromhex("000000FFBD"), bytes.fromhex("00000000BE"),
                      bytes.fromhex("00000000BC"), bytes.fromhex("00000000BA"), bytes.fromhex("0000000008"),
                      bytes.fromhex("0000000088"), bytes.fromhex("00950000BC")):
                with self.assertRaises(rd.Refused, msg=(n, f)):
                    d._write_frame(f)
            self.assertEqual(bytes(port.written), b"", n)

    def test_unkeyed_f7_alone_and_no_hi_swr(self):
        d, sim, port = drv_on(spec("ft857d.json"))
        m = d.read_tx_meter()  # the radio reads ff unkeyed: every bit, HI SWR included
        self.assertEqual(bytes(port.written), self.F7, "BD is not sent while F7 says not transmitting")
        self.assertEqual((m["ptt_tx"], m["hi_swr"], m["alc"], m["hex"]), (False, None, None, "ff"))

    def test_keyed_reads_bd_and_decodes_hamlibs_layout(self):
        """A keyed read as draws-txmeter recorded on Har's FT-857D: F7 PO 2, HI SWR off; BD b0 high (PWR)
        with PO, b1 high (SWR) 0 into the dummy load."""
        d, sim, port = drv_on(spec("ft897d.json"))
        sim.tx_status, sim.tx_meter = 0x02, bytes([0x24, 0x03])
        m = d.read_tx_meter()
        self.assertEqual(bytes(port.written), self.F7 + self.BD)
        self.assertEqual({k: m[k] for k in ("ptt_tx", "po", "hi_swr", "pwr", "alc", "swr", "mod", "hex")},
                         {"ptt_tx": True, "po": 2, "hi_swr": False, "pwr": 2, "alc": 4, "swr": 0, "mod": 3,
                          "hex": "02 2403"})
        sim.tx_status = 0x42  # HI SWR, transmitting
        self.assertIs(d.read_tx_meter()["hi_swr"], True)

    def test_a_short_bd_reply_is_a_cat_error(self):
        d, sim, port = drv_on(spec("ft857d.json"))
        sim.tx_status, sim.tx_meter = 0x02, b"\xff"  # unkeyed between the two reads
        with self.assertRaisesRegex(rd.CatError, "Read TX metering"):
            d.read_tx_meter()

    def test_the_817_offers_none(self):
        d, sim, port = drv_on(spec("ft817.json"))
        with self.assertRaises(rd.Refused):
            d.read_tx_meter()
        self.assertEqual(bytes(port.written), b"")

    def test_the_literals(self):
        self.assertEqual((rd.OP_READ_TX_STATUS, rd.OP_READ_TX_METER), (0xF7, 0xBD))
        self.assertNotIn(0xBE, rd.ALLOWED_OPCODES)
        # BC, the EEPROM write, is in the allow-list for an FT-857 or FT-897 at the front-end addresses only (#116;
        # tests/test_frontend_set.py); BE, the factory reset, is in none
        self.assertEqual(rd.OP_WRITE_EEPROM, 0xBC)
        self.assertEqual(rd.OP_WRITE_EEPROM + 2, 0xBE)
        self.assertNotIn(0x08, rd.ALLOWED_OPCODES)


class TxKeyedAndGuard(unittest.TestCase):
    """Issue #88: opcode 10 (TX keyed state) beside F7 and BD, read only, and the 0xBE guard in every
    position of every frame the 5-byte family sends. BC and BE stay refused."""

    K = bytes.fromhex("0000000010")

    def test_decode_tx_keyed(self):
        self.assertIs(rd.decode_tx_keyed(0xF0), True)
        self.assertIs(rd.decode_tx_keyed(0x00), False)
        for b in (0x01, 0x0F, 0x80, 0xFF):  # not the documented form: recorded, never a state
            self.assertIsNone(rd.decode_tx_keyed(b))

    def test_the_literals_and_the_frame(self):
        self.assertEqual((rd.OP_READ_TX_KEYED, rd.OP_READ_TX_METER, rd.OP_READ_TX_STATUS), (0x10, 0xBD, 0xF7))
        self.assertEqual(rd.FRAME_READ_TX_KEYED, self.K)
        self.assertEqual(rd.FRAME_READ_TX_METER, bytes.fromhex("00000000BD"))
        for op in (0xBE, 0xBA, 0xA7):   # BC is in, for the front end's addresses only (#116)
            self.assertNotIn(op, rd.ALLOWED_OPCODES)

    def test_10_takes_four_zero_bytes_and_only_for_the_857_and_897(self):
        for n, s in all_specs().items():
            if s["family"] != "yaesu-5byte":
                continue
            d, sim, port = drv_on(s)
            if n in ("ft857d.json", "ft897d.json"):
                self.assertEqual(d.check_frame(self.K), self.K, n)
                for bad in ("0100000010", "0000000110", "FF00000010", "0800000010"):
                    with self.assertRaises(rd.Refused, msg=(n, bad)):
                        d._write_frame(bytes.fromhex(bad))
            else:
                with self.assertRaisesRegex(rd.Refused, "FT-857 or FT-897", msg=n):
                    d._write_frame(self.K)
            self.assertEqual(bytes(port.written), b"", n)

    def test_the_guard_refuses_0xBE_in_every_position_of_every_frame(self):
        d, sim, port = drv_on(spec("ft897d.json"))
        for op in sorted(rd.ALLOWED_OPCODES):
            for pos in range(5):
                f = bytearray([0, 0, 0, 0, op])
                f[pos] = 0xBE
                with self.subTest(op=op, pos=pos):
                    with self.assertRaisesRegex(rd.Refused, "cat_guard"):
                        d._write_frame(bytes(f))
        for f in ("00000000BE", "BE00000010", "00BE0000BB", "0000BE00F7", "000000BEBD", "00BE000000"):
            with self.assertRaisesRegex(rd.Refused, "cat_guard"):
                d._write_frame(bytes.fromhex(f))
        for f in ("00950000BC", "00000000BC"):
            with self.assertRaises(rd.Refused):
                d._write_frame(bytes.fromhex(f))
        self.assertEqual(bytes(port.written), b"", "nothing reached the port")

    def test_the_guard_function_alone(self):
        self.assertEqual(rd.guard(bytes.fromhex("0000000010")), self.K)
        with self.assertRaises(rd.Refused):
            rd.guard(b"\x00\x00\x00\x00\xbe")
        with self.assertRaises(rd.Refused):
            rd.guard("0000000010")

    def test_unkeyed_probe_reads_10_f7_and_a_one_byte_bd(self):
        d, sim, port = drv_on(spec("ft897d.json"))
        sim.tx_keyed, sim.tx_status, sim.tx_meter = 0x00, 0xFF, b"\x00"
        r = d.read_tx_probe()
        self.assertEqual(bytes(port.written), self.K + bytes.fromhex("00000000F7" "00000000BD"))
        self.assertIs(r["keyed"], False)
        self.assertEqual((r["keyed_hex"], r["f7"]["hex"], r["f7"]["ptt_tx"], r["bd"]), ("00", "ff", False, {"hex": "00"}))

    def test_keyed_probe_reads_a_two_byte_bd_and_decodes_it(self):
        d, sim, port = drv_on(spec("ft897d.json"))
        sim.tx_keyed, sim.tx_status, sim.tx_meter = 0xF0, 0x02, bytes([0x24, 0x03])
        r = d.read_tx_probe()
        self.assertIs(r["keyed"], True)
        self.assertEqual((r["f7"]["ptt_tx"], r["f7"]["po"]), (True, 2))
        self.assertEqual(r["bd"], {"hex": "2403", "pwr": 2, "alc": 4, "swr": 0, "mod": 3})

    def test_an_odd_10_reply_is_recorded_not_taken(self):
        d, sim, port = drv_on(spec("ft897d.json"))
        sim.tx_keyed = 0x5A
        r = d.read_tx_probe()
        self.assertIsNone(r["keyed"])
        self.assertEqual(r["keyed_hex"], "5a")

    def test_a_radio_silent_to_10_still_has_f7_and_bd_read(self):
        """The FT-897D does not answer 10 (issue #88): the silence is recorded, F7 and BD are still read."""
        d, sim, port = drv_on(spec("ft897d.json"))
        sim.tx_keyed, sim.tx_status, sim.tx_meter = None, 0x02, bytes([0x24, 0x03])
        r = d.read_tx_probe()
        self.assertEqual((r["keyed"], r["keyed_hex"]), (None, ""))
        self.assertEqual((r["f7"]["ptt_tx"], r["bd"]["hex"]), (True, "2403"))
        self.assertEqual(bytes(port.written), self.K + bytes.fromhex("00000000F7" "00000000BD"))

    def test_f7_silent_reads_bd_as_one_byte_and_names_no_state(self):
        d, sim, port = drv_on(spec("ft897d.json"))
        sim.tx_keyed = None
        sim.tx_status = None
        sim.tx_meter = b"\x00"
        r = d.read_tx_probe()
        self.assertEqual((r["f7"]["hex"], r["f7"]["ptt_tx"], r["bd"]["hex"]), ("", None, "00"))

    def test_the_817_offers_none(self):
        d, sim, port = drv_on(spec("ft817.json"))
        with self.assertRaises(rd.Refused):
            d.read_tx_probe()
        self.assertEqual(bytes(port.written), b"")


class SecondReceiver(T.Base):
    """Stage 2's done-when (roadmap #18): the harness adds a second receiver as a row in the radio
    table, with a simulated driver (a simulated IC-7300 on the CI-V family, on a pty), and the
    station controller drives it, with no change to the core or the kiosk: the requests are the
    ones station tools and the core already make (claim, tune, release, status), and the radio's
    status row has the shape every row has."""

    ROW = {"radio": "rx2", "hfPortDescr": "a second receiver: a simulated Icom IC-7300", "hfChannelType": "listen",
           "transmit": False, "receive": True, "freq_range_hz": [1800000, 29999990], "modes": ["DIG"],
           "driver": "gale-rx", "ptt": None, "driver_file": "ic7300.json", "radioActiveAntenna": 2,
           "radioScanSet": None}

    def setUp(self):
        super().setUp()
        self.radio = T.FakeFT897()
        self.civ = SimCIV()
        self.rx2 = PtyRadio(self.civ)
        table = json.loads(pathlib.Path(REPO, "plans", "radios.json").read_text())
        table["radios"].append(self.ROW)  # the one change: a row
        T.write(self.radio_table, json.dumps(table), 0o644)
        self.sock = os.path.join(self.d, "ctl.sock")
        self.proc = None

    def tearDown(self):
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()
            self.proc.communicate(timeout=30)
        self.rx2.close()
        super().tearDown()

    def ask(self, obj):
        return T.ask_unix(self.sock, obj)

    def wait(self, cond, what, timeout=40):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if cond():
                return
            time.sleep(0.2)
        self.fail(f"timed out waiting for {what}")

    def row(self, name):
        return next(r for r in self.ask({"cmd": "status"})["radios"] if r["radio"] == name)

    def test_a_second_receiver_is_a_row_and_a_data_file(self):
        self.conf(**{"control-socket": self.sock, "cat-port.rx2": self.rx2.path})
        self.assertEqual(self.run_tool("refresh-schedule").returncode, 0)
        p = self.run_tool("check")
        self.assertIn('"rx2"', p.stdout)
        self.proc = self.start_tool("run", env=dict(self.env, GALE_RX_TEST_CLOCK="2026-11-23T01:00:00Z,1"))
        self.wait(lambda: os.path.exists(self.sock) and self.ask({"cmd": "radio"}).get("ok"), "the controller")
        self.wait(lambda: self.radio.freq == T.NET_HZ, "the schedule tunes the FT-897D")
        self.wait(lambda: self.row("rx2")["why"] == "", "rx2's driver open")
        st = self.ask({"cmd": "status"})
        self.assertEqual([r["radio"] for r in st["radios"]], ["ft897d", "rsp2", "rx2"])
        rx2, rsp2 = self.row("rx2"), self.row("rsp2")
        self.assertEqual(set(rx2) - {"since", "source"}, set(rsp2) - {"services"}, "the shape the core already reads")  # services: ale-scan rows only
        self.assertEqual((rx2["radioChannel"], rx2["claim"], rx2["transmit"]), (None, None, False))
        self.assertEqual(self.civ.sets, 0, "nothing is set before a claim")

        # A receive claim takes the receive-only radio; a send's claim still takes the transmitter.
        c = self.ask({"cmd": "claim", "owner": "tool", "service": T.SVC_A, "kind": "receive", "hold_s": 60,
                      "channel": "A"})
        self.assertEqual((c["ok"], c["granted"], c["radio"]), (True, True, "rx2"), c)
        k = self.ask({"cmd": "claim", "owner": "tool", "service": T.SVC_A, "kind": "operator", "hold_s": 60})
        self.assertEqual(k["radio"], "ft897d", k)
        self.assertTrue(self.ask({"cmd": "release", "claim": k["claim"]})["ok"])

        r = self.ask({"cmd": "tune", "claim": c["claim"], "service": T.SVC_A, "channel": "A"})
        self.assertEqual(r, {"ok": True, "channel": "A", "service": T.SVC_A})
        self.assertEqual((self.civ.freq, self.civ.mode, self.civ.data), (T.NET2_HZ, 0x01, True),
                         "USB with data mode on: DIG, set and read back")
        self.assertEqual(self.radio.freq, T.NET_HZ, "the FT-897D did not move")
        rx2 = self.row("rx2")
        self.assertEqual((rx2["radioChannel"], rx2["service"], rx2["source"], rx2["claim"]["claim"]),
                         ("A", T.SVC_A, "claim", c["claim"]))
        self.assertTrue(self.ask({"cmd": "release", "claim": c["claim"]})["released"])
        self.assertIsNone(self.row("rx2")["claim"])
        self.assertEqual(self.radio.freq, T.NET_HZ)

        self.proc.terminate()
        out, err = self.proc.communicate(timeout=30)
        self.assertEqual(self.proc.returncode, 0, err[-2000:])
        self.assertEqual(self.bad_opens(), [])
        for f in self.civ.frames:
            self.assertFalse(len(f) > 4 and f[2] == self.civ.addr and f[4] == 0x1C, "never a transmit command")
            self.assertNotIn(0xBE, f)
        text = pathlib.Path(self.priv, "gale-rx.log").read_text()
        self.assert_no_frequency([("log", text), ("stdout", out), ("stderr", err)])
        ev = [json.loads(x) for x in text.splitlines() if x.strip()]
        self.assertTrue(any(e["event"] == "tune" and e.get("radio") == "rx2" and e["ok"] for e in ev))

    def test_a_receiver_that_reads_back_wrong_is_stopped(self):
        self.civ.fault = "wrong-readback"
        self.conf(**{"control-socket": self.sock, "cat-port.rx2": self.rx2.path})
        self.assertEqual(self.run_tool("refresh-schedule").returncode, 0)
        self.proc = self.start_tool("run", env=dict(self.env, GALE_RX_TEST_CLOCK="2026-11-23T01:00:00Z,1"))
        self.wait(lambda: os.path.exists(self.sock) and self.ask({"cmd": "radio"}).get("ok"), "the controller")
        self.wait(lambda: self.row("rx2")["why"] == "", "rx2's driver open")
        c = self.ask({"cmd": "claim", "owner": "tool", "service": T.SVC_A, "kind": "receive", "hold_s": 60,
                      "channel": "A"})
        r = self.ask({"cmd": "tune", "claim": c["claim"], "service": T.SVC_A, "channel": "A"})
        self.assertEqual((r["ok"], r["reason"]), (False, "read back differs"))
        self.assertIn("CAT-DESYNC", self.row("rx2")["why"])
        n = len(self.civ.frames)
        r = self.ask({"cmd": "tune", "claim": c["claim"], "service": T.SVC_A, "channel": "A"})
        self.assertFalse(r["ok"])
        self.assertEqual(len(self.civ.frames), n, "no CAT on that radio after CAT-DESYNC")

    def test_no_port_no_driver(self):
        self.conf(**{"control-socket": self.sock})
        self.assertEqual(self.run_tool("refresh-schedule").returncode, 0)
        self.proc = self.start_tool("run", env=dict(self.env, GALE_RX_TEST_CLOCK="2026-11-23T01:00:00Z,1"))
        self.wait(lambda: os.path.exists(self.sock) and self.ask({"cmd": "radio"}).get("ok"), "the controller")
        self.wait(lambda: "CAT is not open" in self.row("rx2")["why"], "rx2's reason")
        self.assertTrue(self.ask({"cmd": "radio"})["ok"], "the FT-897D is driven as before")


if __name__ == "__main__":
    unittest.main()
