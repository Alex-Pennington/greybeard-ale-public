#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""The CAS-1 link between two s5066-node instances, over s5066-channel at HF rates.

  cmake --build build --target s5066-node s5066-channel
  python3 -I tests/test_s5066_link.py

Each case starts a fresh s5066-channel (600 bps, 50 ms one-way delay, 300 ms turnaround) and
two nodes, and drives them with SIS clients (tests/test_s5066_node.py):

  - set-up: the first ARQ U_PDU makes the link. A sends PHYSICAL LINK REQUEST, B answers
    ACCEPTED, A sends a FULL RESET CMD, B its ACK, then the data goes;
  - tear-down when idle: with link_idle_ms 4000 the caller breaks the link (PHYSICAL LINK
    BREAK, reason 4, and BREAK CONFIRM), and the next U_PDU makes a new one;
  - tear-down at shutdown: SIGTERM to A breaks the link (reason 6) before A exits;
  - restart of the receiver: B is killed mid-transfer and started again. A's next data draws
    a WARNING (reason 1) from the new B; A rejects the request (reason 3), makes a new link,
    and the U_PDU sent again arrives exact, once;
  - restart of the sender: A is killed mid-transfer and started again. B still holds the
    link and part of the old U_PDU; the new A's FULL RESET clears it, and B's client gets the
    new U_PDU and never the old one.

The nodes take 6-nibble addresses (0x100101 and 0x100102, made-up test values), so every
D_PDU is at least 15 bytes. Wireshark's s5066dts dissector skips a raw record shorter than
that (WS:895-899), and with 3-nibble addresses a RESET/WIN-RESYNC is 14 bytes and a WARNING
12. The last test runs tshark over every D_PDU of these cases and requires each one decoded,
0 malformed, both CRCs correct, and the RESET, WARNING and CAS fields as sent.

Test U_PDU text starts "DE AAM402". Scratch files go under $TMPDIR, else <repo>/.tmp.
"""
import os
import random
import shutil
import subprocess
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_s5066_arq as arq  # noqa: E402  Link, gather, unidata, pcap reading
import test_s5066_node as sis  # noqa: E402

A6, B6 = 0x100101, 0x100102
PCAPS = []
NOTES = []

# C_PDU first octets (Annex B, MX B-0117 to B-0161; corpus cpdu-codec.jsonl).
REQUEST, ACCEPTED, BREAK_4, BREAK_6, CONFIRM = 0x10, 0x20, 0x44, 0x46, 0x50


def fields(f):
    """The fields this test checks, read as Wireshark's packet-s5066dts.c lays them out:
    type (WS:779), m and h (WS:785, :860), addresses (WS:461-497), the RESET/WIN-RESYNC
    flags, FRAME ID (WS:591-601), WARNING (WS:722-728), and the first segment byte of an
    EXPEDITED-NON-ARQ-DATA (header h = 15, WS:707-718)."""
    d = arq.dpdu_fields(f)
    m, h = f[5] >> 5, f[5] & 0x1F
    t = 6 + m
    if d["type"] == 3:
        d.update(full_reset=bool(f[t] & 0x08), reset_ack=bool(f[t] & 0x01), new_rx_lwe=f[t + 1],
                 frame_id=f[t + 2])
    elif d["type"] == 15:
        d.update(warn_type=f[t] >> 4, warn_reason=f[t] & 0x0F)
    elif d["type"] == 8:
        d["cpdu"] = f[2 + m + h]
    return d


def sequence(frames):
    """(time, src, short name) for every D_PDU that is not data."""
    out = []
    for t, f in frames:
        d = fields(f)
        if d["type"] == 8:
            name = {REQUEST: "REQUEST", ACCEPTED: "ACCEPTED", BREAK_4: "BREAK 4", BREAK_6: "BREAK 6",
                    CONFIRM: "CONFIRM"}.get(d["cpdu"], f"C_PDU {d['cpdu']:#04x}")
        elif d["type"] == 3:
            name = "RESET CMD" if d["full_reset"] else "RESET ACK" if d["reset_ack"] else "RESET ?"
        elif d["type"] == 15:
            name = f"WARNING {d['warn_reason']}"
        else:
            continue
        out.append((t, d["src"], name))
    return out


def names(frames, src=None):
    return [n for _, s, n in sequence(frames) if src is None or s == src]


class LinkTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for prog, target in ((arq.NODE, "s5066-node"), (arq.CHANNEL, "s5066-channel")):
            if not os.path.exists(prog):
                raise unittest.SkipTest(f"{prog} not built (cmake --build build --target {target})")

    @classmethod
    def tearDownClass(cls):
        if NOTES:
            sys.stderr.write("\nCAS-1 link over s5066-channel, 600 bps, 50 ms delay, 300 ms turnaround:\n")
            for n in NOTES:
                sys.stderr.write(f"  {n}\n")

    def link(self, case, node_extra="", seed=1):
        return arq.Link(case, seed=seed, node_extra=node_extra, addrs=(A6, B6))

    def finish(self, link):
        link.close()
        PCAPS.append((link.case, link.pcap))

    def confirm(self, a, b, updu, timeout=240):
        ev = arq.gather({"a": a, "b": b},
                        lambda e: any(n == "a" for _, n, _ in e) and any(n == "b" for _, n, _ in e),
                        timeout=timeout)
        self.assertEqual([p["updu"] for _, n, p in ev if n == "b"], [updu], "delivered exact, once")
        self.assertEqual([p["type"] for _, n, p in ev if n == "a"], [sis.UNIDATA_CONFIRM])
        return max(t for t, _, _ in ev)

    def test_a_setup(self):
        link = self.link("setup")
        try:
            a, b = link.client("a", 3), link.client("b", 3)
            updu = b"DE AAM402 link set-up " + bytes(range(256)) + b" end"
            t0 = time.time()
            a.send(arq.unidata(3, B6, updu))
            t1 = self.confirm(a, b, updu)
            a.close()
            b.close()
        finally:
            self.finish(link)
        seq = sequence(link.frames)
        first = [(s, n) for _, s, n in seq][:4]
        self.assertEqual(first, [(A6, "REQUEST"), (B6, "ACCEPTED"), (A6, "RESET CMD"), (B6, "RESET ACK")],
                         "the set-up exchange, in order")
        data = [t for t, f in link.frames if fields(f)["type"] in (0, 2)]
        self.assertGreater(min(data), seq[3][0], "no data before the reset is acknowledged")
        cmd = [fields(f) for _, f in link.frames if fields(f)["type"] == 3 and fields(f)["full_reset"]][0]
        self.assertEqual((cmd["frame_id"], cmd["new_rx_lwe"]), (0, 0), "FULL RESET CMD: FRAME ID 0, NEW RX LWE 0")
        self.assertIn("link made (caller)", link.text["a"])
        self.assertIn("link made (called)", link.text["b"])
        NOTES.append(f"set-up: REQUEST to RESET ACK {seq[3][0] - seq[0][0]:.1f} s (pcap); "
                     f"{len(updu)}-byte U_PDU confirmed {t1 - t0:.1f} s after the request")

    def test_b_teardown_idle(self):
        link = self.link("teardown-idle", node_extra="link_idle_ms = 4000\n")
        try:
            a, b = link.client("a", 3), link.client("b", 3)
            u1, u2 = b"DE AAM402 first", b"DE AAM402 second, on a new link"
            a.send(arq.unidata(3, B6, u1))
            t1 = self.confirm(a, b, u1)
            time.sleep(9)  # link_idle_ms 4000, then the BREAK exchange
            t2 = time.time()
            a.send(arq.unidata(3, B6, u2))
            self.confirm(a, b, u2)
            a.close()
            b.close()
        finally:
            self.finish(link)
        self.assertEqual(names(link.frames), ["REQUEST", "ACCEPTED", "RESET CMD", "RESET ACK", "BREAK 4", "CONFIRM",
                                              "REQUEST", "ACCEPTED", "RESET CMD", "RESET ACK", "BREAK 6", "CONFIRM"])
        seq = sequence(link.frames)
        brk = [t for t, s, n in seq if n == "BREAK 4"][0]
        self.assertEqual([s for _, s, n in seq if n.startswith("BREAK")], [A6, A6], "the caller breaks")
        self.assertIn("link broken: BREAK CONFIRM", link.text["a"])
        self.assertIn("link broken: PHYSICAL LINK BREAK from peer, reason 4", link.text["b"])
        NOTES.append(f"tear-down when idle: BREAK {brk - t1:.1f} s after the confirm (link_idle_ms 4000); "
                     f"the next U_PDU made a new link")
        del t2

    def test_c_teardown_shutdown(self):
        link = self.link("teardown-shutdown")
        try:
            a, b = link.client("a", 3), link.client("b", 3)
            u = b"DE AAM402 before shutdown"
            a.send(arq.unidata(3, B6, u))
            self.confirm(a, b, u)
            a.close()
            b.close()
        finally:
            self.finish(link)  # SIGTERM to A first: it breaks the link, then exits 0
        self.assertEqual(names(link.frames)[-2:], ["BREAK 6", "CONFIRM"])
        self.assertIn("breaking links before stopping", link.text["a"])
        self.assertNotIn("not confirmed broken", link.text["a"])

    def test_d_restart_receiver(self):
        # Several transmissions per U_PDU (max_tx_ms 8000: about 2 D_PDUs each), so the
        # restart falls between them.
        link = self.link("restart-receiver", node_extra="max_tx_ms = 8000\n", seed=2)
        try:
            a, b = link.client("a", 3), link.client("b", 3)
            updu = b"DE AAM402 " + bytes(random.Random(7).randrange(256) for _ in range(2038))
            a.send(arq.unidata(3, B6, updu))
            time.sleep(14)
            self.assertIsNone(b.recv(timeout=0.1), "B has nothing yet: the restart is mid-transfer")
            b.close()
            t_restart = time.time()
            link.restart("b")
            b = link.client("b", 3)
            ev = arq.gather({"a": a}, lambda e: bool(e), timeout=120)
            rej = [p for _, n, p in ev if n == "a"]
            self.assertEqual([(p["type"], p["reason"]) for p in rej], [(sis.UNIDATA_REJECTED, 3)],
                             "the partly sent request is rejected, reason 3")
            t_rej = ev[0][0]
            a.send(arq.unidata(3, B6, updu))  # the client sends it again
            t_done = self.confirm(a, b, updu)
            a.close()
            b.close()
        finally:
            self.finish(link)
        after = [n for t, s, n in sequence(link.frames) if t > t_restart]
        self.assertIn("WARNING 1", after, "the new B warned: connection-related D_PDU while unconnected")
        w = [fields(f) for _, f in link.frames if fields(f)["type"] == 15][0]
        self.assertEqual((w["src"], w["warn_reason"]), (B6, 1))
        self.assertIn(w["warn_type"], (0, 1, 2), "a WARNING names the ARQ D_PDU type it answers")
        self.assertEqual(after[after.index("WARNING 1") + 1:][:4], ["REQUEST", "ACCEPTED", "RESET CMD", "RESET ACK"],
                         "then a new link")
        self.assertIn("peer has no connection", link.text["a"])
        NOTES.append(f"restart of the receiver: rejected (reason 3) {t_rej - t_restart:.1f} s after the restart; "
                     f"sent again, 2048 bytes confirmed {t_done - t_restart:.1f} s after the restart")

    def test_e_restart_sender(self):
        link = self.link("restart-sender", node_extra="max_tx_ms = 8000\n", seed=3)
        try:
            a, b = link.client("a", 3), link.client("b", 3)
            old = b"DE AAM402 old " + bytes(2034)
            new = b"DE AAM402 new " + bytes(range(256)) * 2
            a.send(arq.unidata(3, B6, old))
            time.sleep(14)
            self.assertIsNone(b.recv(timeout=0.1), "B has nothing yet: the restart is mid-transfer")
            a.close()
            t_restart = time.time()
            link.restart("a")
            a = link.client("a", 3)
            a.send(arq.unidata(3, B6, new))
            t_done = self.confirm(a, b, new)
            arq.gather({"b": b}, lambda e: bool(e), timeout=5)
            a.close()
            b.close()
        finally:
            self.finish(link)
        after = [n for t, s, n in sequence(link.frames) if t > t_restart]
        self.assertIn("RESET CMD", after)
        self.assertIn("RESET ACK", after)
        NOTES.append(f"restart of the sender: B's stale link reset; new U_PDU confirmed "
                     f"{t_done - t_restart:.1f} s after the restart; after it: {', '.join(after)}")

    # ---- Wireshark's s5066dts dissector over every D_PDU recorded above

    def test_z_wireshark_decodes_every_dpdu(self):
        tshark = os.environ.get("TSHARK") or shutil.which("tshark")
        if not tshark:
            self.skipTest("tshark not found ($TSHARK or PATH): s5066dts conformance not checked")
        self.assertTrue(PCAPS, "earlier cases recorded D_PDUs")
        want = ["frame.protocols", "s5066dts.type", "s5066dts.address.size", "s5066dts.header_size",
                "s5066dts.reset_win_resync.full_reset", "s5066dts.reset_win_resync.reset_ack",
                "s5066dts.reset_win_resync.new_rx_lwe", "s5066dts.reset_win_resync.reset_frame_id",
                "s5066dts.warning.frame_type", "s5066dts.warning.reason",
                "s5066dts.exp_non_arq_data.cpdu_size", "s5066dts.segmented_cpdu", "_ws.malformed"]
        total, by_type = 0, {}
        for case, path in PCAPS:
            frames = arq.read_pcap(path)
            cmd = [tshark, "-n", "-r", path, "-T", "fields", "-E", "occurrence=f"]
            for w in want:
                cmd += ["-e", w]
            out = subprocess.run(cmd, check=True, capture_output=True, text=True).stdout.splitlines()
            self.assertEqual(len(out), len(frames), f"{case}: tshark read every record")
            for i, (line, (_, f)) in enumerate(zip(out, frames), 1):
                v = dict(zip(want, (line.split("\t") + [""] * len(want))[:len(want)]))
                total += 1
                self.assertGreaterEqual(len(f), 15)
                self.assertIn("s5066dts", v["frame.protocols"], f"{case} frame {i} not dissected")
                self.assertEqual(v["_ws.malformed"], "", f"{case} frame {i}: malformed")
                d = fields(f)
                self.assertEqual((int(v["s5066dts.type"]), int(v["s5066dts.address.size"]),
                                  int(v["s5066dts.header_size"])), (d["type"], f[5] >> 5, f[5] & 0x1F))
                by_type[d["type"]] = by_type.get(d["type"], 0) + 1
                if d["type"] == 3:
                    flag = lambda x: x in ("1", "True", "true")
                    got = (flag(v["s5066dts.reset_win_resync.full_reset"]),
                           flag(v["s5066dts.reset_win_resync.reset_ack"]),
                           int(v["s5066dts.reset_win_resync.new_rx_lwe"]),
                           int(v["s5066dts.reset_win_resync.reset_frame_id"]))
                    self.assertEqual(got, (d["full_reset"], d["reset_ack"], d["new_rx_lwe"], d["frame_id"]),
                                     f"{case} frame {i}: RESET/WIN-RESYNC fields")
                elif d["type"] == 15:
                    self.assertEqual((int(v["s5066dts.warning.frame_type"]), int(v["s5066dts.warning.reason"])),
                                     (d["warn_type"], d["warn_reason"]))
                elif d["type"] == 8:
                    self.assertEqual(int(v["s5066dts.exp_non_arq_data.cpdu_size"]), 1, "one-octet C_PDU")
                    self.assertEqual(v["s5066dts.segmented_cpdu"].replace(":", ""), f"{d['cpdu']:02x}")
            verbose = subprocess.run([tshark, "-n", "-r", path, "-V"], check=True,
                                     capture_output=True, text=True).stdout
            self.assertNotIn("Incorrect", verbose, f"{case}: a CRC the dissector disagrees with")
            n_hdr = verbose.count("CRC on header: ")
            n_seg = verbose.count("CRC on C_PDU segment: ")
            self.assertEqual(n_hdr, len(frames), f"{case}: every header CRC checked")
            self.assertEqual(verbose.count("(Correct)"), n_hdr + n_seg)
        for t in (3, 8, 15):
            self.assertIn(t, by_type, f"D_PDU type {t} recorded and decoded")
        sys.stderr.write(f"\ntshark s5066dts, link cases: {total} of {total} D_PDUs decoded, both CRCs correct, "
                         f"0 malformed; by type {dict(sorted(by_type.items()))}\n")


if __name__ == "__main__":
    unittest.main(verbosity=2)
