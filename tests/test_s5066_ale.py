#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Channel access through our ALE: two s5066-node instances, each the DTE of its own m110_lan
and the client of its own ale-link, each station's modem and ALE controller sharing one audio
path to the other station (tests/ale_station_relay.py). No radio.

  cmake --build build --target s5066-node ale-link
  M110_LAN=<modem build>/bin/m110_lan python3 -I tests/test_s5066_ale.py

  station A                                                station B
  node A --Appendix A--> m110_lan A --+                +--> m110_lan A <--Appendix A-- node B
         --control-----> ale-link A --+-- relay, noise -+--> ale-link B <--control----
                                       (one radio each side, half duplex)

Cases:
  - transfer (at each SNR in CASES): a client on A sends one 2048-byte U_PDU on SAP 3, ARQ, to
    B. Node A has no ALE link to B, so it asks ale-link A for one; the three-way handshake
    runs over the audio path; then the CAS-1 link and the data go over the modems. The U_PDU
    must arrive exact and once, and A's confirm must come after B's indication. With
    link_idle_ms 5000 the CAS-1 link is broken after the transfer, and node A then releases
    the ALE link: ale-link A sends TWAS, and both ale-links must report the link down.
  - absent: node A has a second peer, 0x103, whose ALE address nobody holds. A U_PDU for it
    must be rejected, reason 3 ("destination node not responding"), once the ALE link has
    failed, and nothing may go out on the modem.
  - drop: the transfer with max_tx_ms 12000, so it spans several transmissions, and the ALE
    link ended under it: once A's first data transmission has left the air (B's modem is
    still decoding it), the test sends RELEASE TSA to ale-link B, which sends TWAS at once
    (a far TWAS, as A sees it). Every D_PDU either node then has for the other (B's
    acknowledgements first) must wait for a new ALE link, and the transfer must still
    complete exact.

In every case no modem may key without an ALE link up at its station: each modem keying in
the relay's record (tests/ale_station_relay.py, per program) must start between a LINKED and
the next UNLINKED of its station's ale-link, as ale-link logs them with its own wall clock.

Each case reports: request to ALE link up (node A's log), the ALE handshake on the air, CAS-1
set-up, indication, confirm, idle to release, and the counts of the modem test (transmissions,
retransmissions, expired waits, lost bursts); written to $TMPDIR/s5066-ale-results.json.
m110_lan is found as in tests/test_s5066_modem.py and the test is skipped without it.

The U_PDU is the text "DE AAM402" and then binary bytes. Addresses are made-up test values.
"""
import json
import os
import random
import re
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import test_s5066_node as sis  # noqa: E402
from test_s5066_arq import free_ports, gather, unidata  # noqa: E402
import test_s5066_modem as tm  # noqa: E402
import ale_station_relay as srelay  # noqa: E402
from test_ale_link import spans  # noqa: E402

NODE = sis.NODE
ALE_LINK = os.environ.get("ALE_LINK") or os.path.join(REPO, "build", "ale-link")
M110_LAN = tm.M110_LAN
ADDR_A, ADDR_B, ADDR_ABSENT = 0x101, 0x102, 0x103
ALE_A, ALE_B, ALE_ABSENT = "TSA", "TSB", "TSD"
CASES = [("snr-10", 10.0)]
if os.environ.get("S5066_ALE_SNRS"):
    CASES = [(f"snr-{x}", float(x)) for x in os.environ["S5066_ALE_SNRS"].split(",")]
# The modem test's timers for m110_lan at 600S (docs/s5066-node.md, "Timers on this path"),
# a short CAS-1 idle so the release comes soon after the transfer, and the ALE link.
NODE_EXTRA = tm.NODE_EXTRA + "link_idle_ms = 5000\nale_release_ms = 0\n"
# The drop case: transmissions of at most 12 s, so the 2048 bytes take several.
DROP_EXTRA = NODE_EXTRA + "max_tx_ms = 12000\n"
# The relink case: both nodes want a CAS-1 link at once, and on a loaded host m110_lan took
# 12.7 s from carrier to decode a 392-byte burst; with 5 s waits a REQUEST repeat then keyed
# inside the far station's lead and preamble (docs/ale-link.md, "Measured, 2026-11-24 (radio
# prep)"). Waits long enough for that decode keep the rounds to the link-up they test.
RELINK_EXTRA = NODE_EXTRA + "link_wait_ms = 15000\nack_wait_ms = 15000\n"
RESULTS = []


class AleModemLink:
    def __init__(self, case, snr_db, seed=1, extra=NODE_EXTRA):
        self.extra = extra
        base = os.environ.get("TMPDIR") or os.path.join(REPO, ".tmp")
        os.makedirs(base, exist_ok=True)
        self.dir = tempfile.mkdtemp(prefix=f"s5066-ale-{case}.", dir=base)
        self.case, self.snr_db = case, snr_db
        ports = free_ports(10)
        self.sis = {"a": ports[0], "b": ports[1]}
        lan = {"a": ports[2:5], "b": ports[5:8]}
        self.ale = {"a": ports[8], "b": ports[9]}
        if snr_db is None:
            squelch = 0.02
        else:
            n = tm.REF / 10 ** (snr_db / 20)
            squelch = (n * (tm.REF ** 2 + n ** 2) ** 0.5) ** 0.5
        self.procs, self.logs, self.relay = {}, {}, None
        try:
            self._start(lan, snr_db, seed, squelch)
        except BaseException:
            if self.relay:
                self.relay.stop()
            for p in self.procs.values():
                p.kill()
                p.wait()
            raise

    def _start(self, lan, snr_db, seed, squelch):
        for name, me in (("a", ALE_A), ("b", ALE_B)):
            tcp, rci, udp = lan[name]
            self.procs[f"modem-{name}"] = p = subprocess.Popen(
                [M110_LAN, "--mode", "600S", "--tx-out", "-", "--rx-in", "-", "--rx-fast",
                 "--bind", "127.0.0.1", "--port", str(tcp), "--rci-port", str(rci), "--udp-port", str(udp),
                 "--rx-squelch", f"{squelch:.4f}"],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.logs[f"modem-{name}"] = tm.LineLog(p.stderr, os.path.join(self.dir, f"modem-{name}.log"))
            self.procs[f"ale-{name}"] = p = subprocess.Popen(
                [ALE_LINK, "--self", me, "--control", f"127.0.0.1:{self.ale[name]}", "-v"],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.logs[f"ale-{name}"] = tm.LineLog(p.stderr, os.path.join(self.dir, f"ale-{name}.log"))
        pm = {n: self.procs[f"modem-{n}"] for n in "ab"}
        pl = {n: self.procs[f"ale-{n}"] for n in "ab"}
        self.relay = srelay.StationRelay(
            [(pm["a"].stdout.fileno(), pm["a"].stdin.fileno()), (pl["a"].stdout.fileno(), pl["a"].stdin.fileno())],
            [(pm["b"].stdout.fileno(), pm["b"].stdin.fileno()), (pl["b"].stdout.fileno(), pl["b"].stdin.fileno())],
            snr_db=snr_db, seed=seed)
        self.relay.start()
        for name in ("a", "b"):
            # Never a probe connection to m110_lan's DTE port (tm.wait_modem_ready says why).
            tm.wait_modem_ready(self.logs[f"modem-{name}"], self.dir)
            wait_log(self.logs[f"ale-{name}"], r"ale-link: [\d.]+ self ", f"ale-link {name}", self.dir)
        for name, addr, peer, me, them in (("a", ADDR_A, ADDR_B, ALE_A, ALE_B), ("b", ADDR_B, ADDR_A, ALE_B, ALE_A)):
            path = os.path.join(self.dir, f"node-{name}.conf")
            extra = f"peer = {ADDR_ABSENT:#x}\nale_peer = {ADDR_ABSENT:#x} {ALE_ABSENT}\n" if name == "a" else ""
            with open(path, "w") as f:
                f.write(f"address = {addr:#x}\nlisten = 127.0.0.1:{self.sis[name]}\n"
                        f"modem = 127.0.0.1:{lan[name][0]}\npeer = {peer:#x}\ndata_rate = 600\n"
                        f"ale = 127.0.0.1:{self.ale[name]}\nale_peer = {peer:#x} {them}\n{extra}{self.extra}")
            self.procs[name] = p = subprocess.Popen([NODE, "--config", path, "-v"], stdout=subprocess.DEVNULL,
                                                    stderr=subprocess.PIPE)
            self.logs[name] = tm.LineLog(p.stderr, os.path.join(self.dir, f"node-{name}.log"))
        for name in ("a", "b"):
            tm.wait_port(self.sis[name])
            end = time.time() + 15
            while time.time() < end and not (self.logs[name].first(r"Appendix A connection up")
                                             and self.logs[name].first(r"ALE: controller .* connected")):
                time.sleep(0.05)
            if not self.logs[name].first(r"ALE: controller .* connected"):
                raise RuntimeError(f"node {name} never connected to its ale-link ({self.dir})")
            if not self.logs[name].first(r"Appendix A connection up"):
                raise RuntimeError(f"node {name} never brought its modem connection up ({self.dir})")
        self.startup = tm.startup_check(self.logs)

    def client(self, node, sap):
        c = sis.Client(self.sis[node])
        st = sis.service_byte(sis.ARQ, confirm=1)
        c.send(sis.frame(bytes([sis.BIND_REQUEST, sap << 4, st, 0])))
        r = c.recv()
        assert r and r["type"] == sis.BIND_ACCEPTED, r
        return c

    def close(self):
        codes = {}
        for name in ("a", "b"):
            p = self.procs[name]
            p.send_signal(signal.SIGTERM)
            try:
                codes[name] = p.wait(timeout=15)
            except subprocess.TimeoutExpired:
                p.kill()
                codes[name] = p.wait()
        time.sleep(0.5)
        for name in ("ale-a", "ale-b", "modem-a", "modem-b"):
            p = self.procs[name]
            p.terminate()
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
        self.relay.stop()
        for name in ("ale-a", "ale-b", "modem-a", "modem-b"):
            for f in (self.procs[name].stdin, self.procs[name].stdout):
                try:
                    f.close()
                except OSError:
                    pass
        for log in self.logs.values():
            log.close()
        for p in self.procs.values():
            if p.stderr:
                p.stderr.close()
        self.stats = self.relay.stats()
        with open(os.path.join(self.dir, "relay.json"), "w") as f:
            json.dump(self.stats, f, indent=1, default=float)
        for name, code in codes.items():
            if code != 0:
                raise AssertionError(f"{self.case}: node {name} exited {code} on SIGTERM ({self.dir})")


def wait_log(log, pattern, what, where, timeout=15):
    end = time.time() + timeout
    while time.time() < end:
        if log.first(pattern):
            return
        time.sleep(0.02)
    raise RuntimeError(f"{what} never logged {pattern!r} ({where})")


def both_keyed(link, t_from, t_to=None):
    """Blocks in which both stations were keyed at once, in [t_from, t_to)."""
    return sum(1 for t in link.stats["both_keyed_times"] if t >= t_from and (t_to is None or t < t_to))


def ale_spans(link, side, t0):
    """The ALE controller's transmissions, from its own log ('tx start' to 'tx end')."""
    log = link.logs[f"ale-{side}"]
    starts = [t for t, _ in log.all(r"tx start") if t >= t0]
    ends = [t for t, _ in log.all(r"tx end$") if t >= t0]
    return list(zip(starts, ends))


def ale_links(link, side):
    """The ALE links of a station, from its ale-link's log, timed by ale-link's own wall clock:
    [(LINKED time, UNLINKED time or None)]."""
    out, up = [], None
    for _, line in link.logs[f"ale-{side}"].all(r"^ale-link: [\d.]+ (LINKED|UNLINKED) "):
        m = re.match(r"^ale-link: ([\d.]+) (LINKED|UNLINKED) ", line)
        t = float(m.group(1))
        if m.group(2) == "LINKED" and up is None:
            up = t
        elif m.group(2) == "UNLINKED" and up is not None:
            out.append((up, t))
            up = None
    if up is not None:
        out.append((up, None))
    return out


def modem_keys(link, side, t0):
    """A station's modem keyings from t0, from the relay's record: [(on, off or None)]."""
    ev = [(t, k) for t, k in link.stats[side]["port_key_events"][0] if t >= t0]
    out, on = [], None
    for t, k in ev:
        if k:
            on = t
        elif on is not None:
            out.append((on, t))
            on = None
    if on is not None:
        out.append((on, None))
    return out


def keys_vs_links(link, side, t0):
    """Each modem keying against the station's ALE links: the count keyed with no link up, the
    count still keyed when the link it started in ended, and the least time from a LINKED to
    a keying that followed it."""
    links, keys = ale_links(link, side), modem_keys(link, side, t0)
    outside, past, margin = 0, 0, None
    for on, off in keys:
        inside = [(u, d) for u, d in links if u <= on and (d is None or on < d)]
        if not inside:
            outside += 1
            continue
        u, d = inside[0]
        margin = on - u if margin is None else min(margin, on - u)
        if d is not None and (off is None or off > d):
            past += 1
    return {"keys": len(keys), "outside": outside, "past_link_end": past, "min_margin_s": margin,
            "links": len(links)}


def dropped_unsent(log):
    """The node's stopping summary: D_PDUs dropped unsent for want of an ALE link."""
    hits = log.all(r"(\d+) dropped unsent")
    return int(re.search(r"(\d+) dropped unsent", hits[-1][1]).group(1)) if hits else None


class AleChannelAccessTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for path, how in ((NODE, "cmake --build build --target s5066-node"),
                          (ALE_LINK, "cmake --build build --target ale-link")):
            if not os.path.exists(path):
                raise unittest.SkipTest(f"{path} not built ({how})")
        if not os.path.exists(M110_LAN):
            raise unittest.SkipTest(f"{M110_LAN} not found: build m110_lan from the modem repo and set M110_LAN")

    @classmethod
    def tearDownClass(cls):
        if not RESULTS:
            return
        sys.stderr.write("\n5066 over the modems with channel access through ALE (s from the request):\n")
        for r in RESULTS:
            if r["case"] == "drop":
                sys.stderr.write(
                    f"  drop: SNR {r['measured_snr_db']:.1f} dB; ALE link up {r['ale_up_s']:.1f}; first data "
                    f"off the air {r['data_off_s']:.1f}; TWAS forced {r['release_s']:.1f}; A unlinked "
                    f"{r['a_unlinked_s']:.1f}, B {r['b_unlinked_s']:.1f}; new link {r['relink_s']:.1f} "
                    f"({r['relink_by']} called); indication {r['indication_s']:.1f}; confirm {r['confirm_s']:.1f}; "
                    f"modem keys A/B {r['keys_a']['keys']}/{r['keys_b']['keys']}, outside a link "
                    f"{r['keys_a']['outside']}/{r['keys_b']['outside']}, past a link's end "
                    f"{r['keys_a']['past_link_end']}/{r['keys_b']['past_link_end']}; ALE links A/B "
                    f"{r['keys_a']['links']}/{r['keys_b']['links']}; dropped unsent A/B "
                    f"{r['dropped_a']}/{r['dropped_b']}; retx {r['retx']}; waits {r['ack_timeouts']}; lost bursts "
                    f"{r['lost_bursts']}; overlap {r['overlap']}\n")
                continue
            if r["case"] == "relink":
                sys.stderr.write(
                    f"  relink: {r['rounds']} rounds; both stations keyed at once: in the link-up window "
                    f"{r['both_keyed_link_up']} blocks, in the rounds {r['both_keyed']} "
                    f"(per round {[x['both_keyed'] for x in r['per_round']]}); deaf {r['deaf']}; overlap "
                    f"{r['overlap']}; B's first key after its LINKED (s) "
                    f"{[None if x['b_first_key_s'] is None else round(x['b_first_key_s'], 2) for x in r['per_round']]}; "
                    f"A's {[None if x['a_first_key_s'] is None else round(x['a_first_key_s'], 2) for x in r['per_round']]}; "
                    f"retx {r['retx']}; CAS-1 crossing {r['crossed']}\n")
                continue
            if r["case"] == "release-under-modem":
                sys.stderr.write(
                    f"  release-under-modem: RELEASE {r['release_s']:.1f} s, A's modem keyed {r['modem_on_s']:.1f} to "
                    f"{r['modem_off_s']:.1f} s; TWAS keyed {r['twas_on_s']:.1f} s "
                    f"({r['twas_after_modem_s']:.2f} s after the modem); overlap A/B {r['overlap_a']}/{r['overlap_b']}; "
                    f"confirm {r['confirm_s']:.1f} s; both keyed {r['both_keyed']}\n")
                continue
            if r["case"] == "absent":
                sys.stderr.write(f"  absent: rejected reason {r['reason']} after {r['rejected_s']:.1f} s; "
                                 f"{r['ale_calls']} ALE calls; modem transmissions {r['modem_tx']}\n")
                continue
            sys.stderr.write(
                f"  {r['case']}: SNR {r['measured_snr_db']:.1f} dB; ALE link up {r['ale_up_s']:.1f} "
                f"(handshake on air {r['ale_handshake_s']:.1f}); CAS-1 set-up done {r['setup_s']:.1f}; "
                f"indication {r['indication_s']:.1f}; confirm {r['confirm_s']:.1f}; "
                f"ALE released {r['released_s']:.1f} (B down {r['b_down_s']:.1f}); "
                f"tx A/B {r['tx_a']}/{r['tx_b']}; retx {r['retx']}; waits {r['ack_timeouts']}; "
                f"lost bursts {r['lost_bursts']}; overlap {r['overlap']}\n")
        base = os.environ.get("TMPDIR") or os.path.join(REPO, ".tmp")
        with open(os.path.join(base, "s5066-ale-results.json"), "w") as f:
            json.dump(RESULTS, f, indent=1, default=float)

    def test_transfer(self):
        for case, snr in CASES:
            with self.subTest(case=case):
                self._transfer(case, snr)

    def _transfer(self, case, snr):
        link = AleModemLink(case, snr)
        try:
            a = link.client("a", 3)
            b = link.client("b", 3)
            time.sleep(2.5)  # the ALE controllers listen before they may call
            rnd = random.Random(case)
            head = b"DE AAM402 s5066 over ALE channel access, binary follows: "
            updu = head + bytes(rnd.randrange(256) for _ in range(2048 - len(head)))
            t0 = time.time()
            a.send(unidata(3, ADDR_B, updu))

            def done(e):
                res = [p for _, n, p in e if n == "a"]
                return bool(res) and (any(n == "b" for _, n, _ in e) or res[0]["type"] != sis.UNIDATA_CONFIRM)
            ev = gather({"a": a, "b": b}, done, timeout=600)
            # Then the CAS-1 link idles out (5 s), is broken, and node A releases the ALE link.
            la, lb = link.logs["ale-a"], link.logs["ale-b"]
            end = time.time() + 90
            while time.time() < end and not (la.first(r"UNLINKED TSB", after=t0) and lb.first(r"UNLINKED TSA", after=t0)):
                time.sleep(0.2)
            time.sleep(1.0)
            a.close()
            b.close()
        finally:
            link.close()
        ind = [(t, p) for t, n, p in ev if n == "b"]
        res = [(t, p) for t, n, p in ev if n == "a"]
        where = f"{case} ({link.dir})"
        self.assertEqual(len(res), 1, f"{where}: one result at A")
        self.assertEqual(res[0][1]["type"], sis.UNIDATA_CONFIRM, f"{where}: confirmed")
        self.assertEqual(len(ind), 1, f"{where}: one indication at B")
        self.assertEqual(ind[0][1]["updu"], updu, f"{where}: U_PDU arrives exact")
        self.assertLess(ind[0][0], res[0][0], f"{where}: confirm only after delivery")
        na, nb = link.logs["a"], link.logs["b"]
        t_up = na.first(r"ALE: 0x0000102 \(TSB\): link up in", after=t0)
        t_req = na.first(r"calling: PHYSICAL LINK REQUEST", after=t0)
        t_made = na.first(r"link made \(caller\)", after=t0)
        t_reset_ack = na.first(r"channel -> RESET/WIN-RESYNC", after=t_made or t0)
        t_rel = na.first(r"ALE: 0x0000102 \(TSB\): CAS-1 link gone", after=t0)
        t_a_down = link.logs["ale-a"].first(r"UNLINKED TSB", after=t0)
        t_b_down = link.logs["ale-b"].first(r"UNLINKED TSA", after=t0)
        t_b_up = nb.first(r"ALE: 0x0000101 \(TSA\): link up", after=t0)
        self.assertIsNotNone(t_up, f"{where}: node A got its ALE link")
        self.assertIsNotNone(t_b_up, f"{where}: node B heard of the ALE link")
        self.assertIsNotNone(t_req, f"{where}: CAS-1 called")
        self.assertLess(t_up, t_req, f"{where}: CAS-1 only after the ALE link")
        self.assertIsNotNone(t_reset_ack, f"{where}: A got the FULL RESET ACK")
        self.assertIsNotNone(t_rel, f"{where}: node A released the ALE link")
        self.assertIsNotNone(t_a_down, f"{where}: ale-link A reports the link down")
        self.assertIsNotNone(t_b_down, f"{where}: ale-link B reports the link down")
        self.assertTrue(link.logs["ale-b"].first(r"UNLINKED TSA terminated by peer \(TWAS\)", after=t0),
                        f"{where}: B's link ended by A's TWAS")
        st = link.stats
        self.assertEqual(st["a"]["overlap_blocks"] + st["b"]["overlap_blocks"], 0,
                         f"{where}: a station's modem and ALE never keyed at once")
        ka, kb = keys_vs_links(link, "a", t0), keys_vs_links(link, "b", t0)
        self.assertEqual(ka["outside"] + kb["outside"], 0, f"{where}: no modem keyed without an ALE link")
        sa = ale_spans(link, "a", t0)
        ca, cb = tm.dts_counts(na), tm.dts_counts(nb)
        r = {"case": case, "snr_db": snr, "measured_snr_db": st["b"].get("measured_snr_db"),
             "ale_up_s": t_up - t0, "b_up_s": t_b_up - t0,
             "ale_handshake_s": (sa[1][1] - sa[0][0]) if len(sa) >= 2 else None,
             "cas_request_s": t_req - t0, "setup_s": t_reset_ack - t0,
             "indication_s": ind[0][0] - t0, "confirm_s": res[0][0] - t0,
             "bps": len(updu) * 8 / (res[0][0] - t0),
             "release_s": t_rel - t0, "released_s": t_a_down - t0, "b_down_s": t_b_down - t0,
             "confirm_to_release_s": t_rel - res[0][0],
             "tx_a": st["a"]["transmissions"], "tx_b": st["b"]["transmissions"],
             "air_a_s": st["a"]["keyed_s"], "air_b_s": st["b"]["keyed_s"],
             "ale_air_a_s": st["a"]["port_keyed_s"][1], "ale_air_b_s": st["b"]["port_keyed_s"][1],
             "retx": ca.get("retx"), "ack_timeouts": (ca.get("ack_timeouts") or 0) + (cb.get("ack_timeouts") or 0),
             "lost_bursts": (tm.lost_bursts(na) or 0) + (tm.lost_bursts(nb) or 0),
             "overlap": st["a"]["overlap_blocks"] + st["b"]["overlap_blocks"],
             "deaf": st["a"]["deaf_blocks"] + st["b"]["deaf_blocks"], "late_blocks": st["late_blocks"],
             "keys_a": ka, "keys_b": kb, "both_keyed": st["both_keyed_blocks"], "startup": link.startup,
             "node_conf": NODE_EXTRA, "dir": link.dir}
        RESULTS.append(r)
        self.assertEqual(sum(link.startup.values()), 0, f"{where}: clean start-up: {link.startup}")

    def test_link_drop(self):
        link = AleModemLink("drop", 10.0, extra=DROP_EXTRA)
        try:
            a = link.client("a", 3)
            b = link.client("b", 3)
            time.sleep(2.5)
            rnd = random.Random("drop")
            head = b"DE AAM402 s5066 over ALE, the link dropped under it, binary follows: "
            updu = head + bytes(rnd.randrange(256) for _ in range(2048 - len(head)))
            t0 = time.time()
            a.send(unidata(3, ADDR_B, updu))
            # A's first data transmission: the first it hands the modem of more than 500 bytes.
            # Once it has left the air (A's modem unkeyed in the relay), B's modem is decoding
            # it, and B's ale-link is told to end the link: it sends TWAS at once.
            na, modem_a = link.logs["a"], link.relay.a.ports[0]
            t_data = t_off = None
            end = time.time() + 180
            while time.time() < end and t_off is None:
                if t_data is None:
                    for t, line in na.all(r"modem <- transmission of \d+ D_PDUs, \d+ bytes"):
                        if t >= t0 and int(re.search(r", (\d+) bytes", line).group(1)) > 500:
                            t_data = t
                            break
                if t_data is not None:
                    offs = [t for t, k in list(modem_a.key_events) if not k and t > t_data]
                    if offs:
                        t_off = offs[0]
                time.sleep(0.02)
            self.assertIsNotNone(t_off, f"drop ({link.dir}): A's first data transmission left the air")
            t_rel = time.time()
            with socket.create_connection(("127.0.0.1", link.ale["b"])) as s:
                s.sendall(b"RELEASE TSA\n")
                time.sleep(0.2)

            def done(e):
                res = [p for _, n, p in e if n == "a"]
                return bool(res) and (any(n == "b" for _, n, _ in e) or res[0]["type"] != sis.UNIDATA_CONFIRM)
            ev = gather({"a": a, "b": b}, done, timeout=900)
            # Then the CAS-1 link idles out and the new ALE link is released by whoever made it.
            t_res = max(t for t, _, _ in ev)
            la, lb = link.logs["ale-a"], link.logs["ale-b"]
            end = time.time() + 120
            while time.time() < end and not (la.first(r"UNLINKED TSB", after=t_res) and
                                             lb.first(r"UNLINKED TSA", after=t_res)):
                time.sleep(0.2)
            time.sleep(1.0)
            a.close()
            b.close()
        finally:
            link.close()
        ind = [(t, p) for t, n, p in ev if n == "b"]
        res = [(t, p) for t, n, p in ev if n == "a"]
        where = f"drop ({link.dir})"
        self.assertEqual(len(res), 1, f"{where}: one result at A")
        self.assertEqual(res[0][1]["type"], sis.UNIDATA_CONFIRM, f"{where}: confirmed")
        self.assertEqual(len(ind), 1, f"{where}: one indication at B")
        self.assertEqual(ind[0][1]["updu"], updu, f"{where}: U_PDU arrives exact")
        self.assertLess(ind[0][0], res[0][0], f"{where}: confirm only after delivery")
        na, nb = link.logs["a"], link.logs["b"]
        la, lb = link.logs["ale-a"], link.logs["ale-b"]
        t_a_down = la.first(r"UNLINKED TSB terminated by peer \(TWAS\)", after=t_rel)
        t_b_down = lb.first(r"UNLINKED TSA released", after=t_rel)
        self.assertIsNotNone(t_b_down, f"{where}: ale-link B ended the link")
        self.assertIsNotNone(t_a_down, f"{where}: A heard B's TWAS")
        relink = [(t, "a") for t, _ in la.all(r"LINKED TSB caller") if t > t_rel] + \
                 [(t, "b") for t, _ in lb.all(r"LINKED TSA caller") if t > t_rel]
        self.assertTrue(relink, f"{where}: a new ALE link after the drop")
        t_relink, by = min(relink)
        asked = [t for t, _ in na.all(r"asking for one \(D_PDUs waiting\)") + nb.all(r"asking for one \(D_PDUs waiting\)")
                 if t > t_rel]
        self.assertTrue(asked, f"{where}: a node asked for a link for its own D_PDUs")
        st = link.stats
        ka, kb = keys_vs_links(link, "a", t0), keys_vs_links(link, "b", t0)
        self.assertEqual(ka["outside"], 0, f"{where}: modem A keyed without an ALE link: {ka}")
        self.assertEqual(kb["outside"], 0, f"{where}: modem B keyed without an ALE link: {kb}")
        self.assertEqual(st["a"]["overlap_blocks"] + st["b"]["overlap_blocks"], 0,
                         f"{where}: a station's modem and ALE never keyed at once")
        ca = tm.dts_counts(na)
        cb = tm.dts_counts(nb)
        r = {"case": "drop", "snr_db": 10.0, "measured_snr_db": st["b"].get("measured_snr_db"),
             "ale_up_s": (na.first(r"ALE: 0x0000102 \(TSB\): link up in", after=t0) or t0) - t0,
             "data_off_s": t_off - t0, "release_s": t_rel - t0,
             "a_unlinked_s": t_a_down - t0, "b_unlinked_s": t_b_down - t0,
             "first_ask_s": min(asked) - t0, "relink_s": t_relink - t0, "relink_by": by,
             "indication_s": ind[0][0] - t0, "confirm_s": res[0][0] - t0,
             "keys_a": ka, "keys_b": kb,
             "dropped_a": dropped_unsent(na), "dropped_b": dropped_unsent(nb),
             "tx_a": st["a"]["transmissions"], "tx_b": st["b"]["transmissions"],
             "retx": ca.get("retx"), "ack_timeouts": (ca.get("ack_timeouts") or 0) + (cb.get("ack_timeouts") or 0),
             "lost_bursts": (tm.lost_bursts(na) or 0) + (tm.lost_bursts(nb) or 0),
             "overlap": st["a"]["overlap_blocks"] + st["b"]["overlap_blocks"],
             "deaf": st["a"]["deaf_blocks"] + st["b"]["deaf_blocks"], "late_blocks": st["late_blocks"],
             "ale_links_a": ale_links(link, "a"), "ale_links_b": ale_links(link, "b"),
             "both_keyed": st["both_keyed_blocks"], "startup": link.startup,
             "node_conf": DROP_EXTRA, "dir": link.dir}
        RESULTS.append(r)
        self.assertEqual(sum(link.startup.values()), 0, f"{where}: clean start-up: {link.startup}")

    def test_relink_both_ways(self):
        """Who keys first after LINKED. Each round, A sends a U_PDU to B; once ale-link B
        reports A's call (CALLED), B's client sends one to A, which node B holds for the link
        being made. Both ARQ. On LINKED the caller (A) keys its CAS-1 REQUEST at once, and B,
        told of the link about 0.5 s later, has its own CAS-1 REQUEST waiting: the two CAS-1
        calls cross. B must key nothing until A's first transmission has reached it, the
        crossing must leave one CAS-1 link (A, the lower address, keeps its call; B withdraws
        its own), both U_PDUs must arrive and be confirmed, and the link be released, every
        round; no block may have both stations keyed at once."""
        rounds = int(os.environ.get("S5066_ALE_RELINKS", "5"))
        link = AleModemLink("relink", 10.0, extra=RELINK_EXTRA)
        per = []
        try:
            a = link.client("a", 3)
            b = link.client("b", 3)
            time.sleep(2.5)
            la, lb = link.logs["ale-a"], link.logs["ale-b"]
            for i in range(rounds):
                rnd = random.Random(f"relink-{i}")
                head_a = f"DE AAM402 round {i} A to B, binary follows: ".encode()
                head_b = f"DE AAM402 round {i} B to A, binary follows: ".encode()
                ua = head_a + bytes(rnd.randrange(256) for _ in range(300 - len(head_a)))
                ub = head_b + bytes(rnd.randrange(256) for _ in range(300 - len(head_b)))
                t0 = time.time()
                a.send(unidata(3, ADDR_B, ua))
                end = time.time() + 60
                while time.time() < end and not lb.first(r"CALLED TSA", after=t0):
                    time.sleep(0.02)
                self.assertTrue(lb.first(r"CALLED TSA", after=t0), f"round {i} ({link.dir}): B called")
                t_b = time.time()
                b.send(unidata(3, ADDR_A, ub))

                def done(e):
                    res = [p for _, n, p in e if p["type"] != sis.UNIDATA_INDICATION]
                    if any(p["type"] != sis.UNIDATA_CONFIRM for p in res):
                        return True  # a rejection: the indications it stands for will not come
                    return (sum(1 for _, n, p in e if n == "a" and p["type"] == sis.UNIDATA_CONFIRM) >= 1 and
                            sum(1 for _, n, p in e if n == "b" and p["type"] == sis.UNIDATA_CONFIRM) >= 1 and
                            sum(1 for _, n, p in e if p["type"] == sis.UNIDATA_INDICATION) >= 2)
                ev = gather({"a": a, "b": b}, done, timeout=300)
                t_res = max([t for t, _, _ in ev] + [t0])
                end = time.time() + 120
                while time.time() < end and not (la.first(r"UNLINKED TSB", after=t_res) and
                                                 lb.first(r"UNLINKED TSA", after=t_res)):
                    time.sleep(0.2)
                t_end = time.time()
                time.sleep(2.5)  # both listen before the next call
                where = f"round {i} ({link.dir})"
                got = {(n, p["type"]): p for _, n, p in ev}
                self.assertEqual(got.get(("a", sis.UNIDATA_CONFIRM), {}).get("data"), ua, f"{where}: A confirmed")
                self.assertEqual(got.get(("b", sis.UNIDATA_CONFIRM), {}).get("data"), ub, f"{where}: B confirmed")
                self.assertEqual(got.get(("b", sis.UNIDATA_INDICATION), {}).get("updu"), ua, f"{where}: B got A's")
                self.assertEqual(got.get(("a", sis.UNIDATA_INDICATION), {}).get("updu"), ub, f"{where}: A got B's")
                self.assertTrue(la.first(r"UNLINKED TSB", after=t_res), f"{where}: A's link released")
                t_up_a = la.first(r"LINKED TSB caller", after=t0)
                t_up_b = lb.first(r"LINKED TSA called", after=t0)
                per.append({"round": i, "linked_a": t_up_a, "linked_b": t_up_b, "t0": t0, "t_b_request": t_b,
                            "t_end": t_end})
            a.close()
            b.close()
        finally:
            link.close()
        st = link.stats
        na, nb = link.logs["a"], link.logs["b"]
        for r in per:
            r["both_keyed"] = both_keyed(link, r["t0"], r["t_end"])
            r["deaf"] = sum(1 for side in "ab" for t in st[side]["deaf_times"] if r["t0"] <= t < r["t_end"])
            # The link-up window: from the caller's LINKED until each station's first modem
            # transmission after its LINKED has ended. Who keys first is decided in it.
            ka = modem_keys(link, "a", r["linked_a"] or r["t0"])
            kb = modem_keys(link, "b", r["linked_b"] or r["t0"])
            r["a_first_key_s"] = (ka[0][0] - r["linked_a"]) if ka and r["linked_a"] else None
            r["b_first_key_s"] = (kb[0][0] - r["linked_b"]) if kb and r["linked_b"] else None
            ends = [k[0][1] for k in (ka, kb) if k and k[0][1] is not None]
            r["window_end"] = max(ends) if len(ends) == 2 else r["t_end"]
            r["both_keyed_link_up"] = both_keyed(link, r["linked_a"] or r["t0"], r["window_end"])
            r["b_waited_for_caller"] = bool(nb.first(r"the caller has transmitted", after=r["t0"]))
        ka, kb = keys_vs_links(link, "a", per[0]["t0"]), keys_vs_links(link, "b", per[0]["t0"])
        crossed = {"a_kept": len(na.all(r"crossed PHYSICAL LINK REQUEST: our address is lower")),
                   "b_withdrew": len(nb.all(r"crossed PHYSICAL LINK REQUEST: our address is higher")),
                   "links_made_a": len(na.all(r"link 0x0000102: link made")),
                   "links_made_b": len(nb.all(r"link 0x0000101: link made")),
                   "rejected": len(na.all(r"rejected \(")) + len(nb.all(r"rejected \("))}
        total = sum(r["both_keyed"] for r in per)
        link_up = sum(r["both_keyed_link_up"] for r in per)
        RESULTS.append({"case": "relink", "rounds": rounds, "per_round": per, "both_keyed": total,
                        "both_keyed_link_up": link_up, "crossed": crossed,
                        "both_keyed_whole_run": st["both_keyed_blocks"],
                        "overlap": st["a"]["overlap_blocks"] + st["b"]["overlap_blocks"],
                        "deaf": sum(r["deaf"] for r in per), "keys_a": ka, "keys_b": kb,
                        "retx": (tm.dts_counts(na).get("retx") or 0) + (tm.dts_counts(nb).get("retx") or 0),
                        "late_blocks": st["late_blocks"], "startup": link.startup, "dir": link.dir})
        where = f"relink ({link.dir})"
        self.assertEqual(link_up, 0, f"{where}: both stations keyed at once after LINKED: "
                                     f"{[r['both_keyed_link_up'] for r in per]}")
        self.assertEqual(total, 0, f"{where}: both stations keyed at once: {[r['both_keyed'] for r in per]}")
        self.assertEqual(st["a"]["overlap_blocks"] + st["b"]["overlap_blocks"], 0,
                         f"{where}: a station's modem and ALE keyed at once")
        self.assertEqual(ka["outside"] + kb["outside"], 0, f"{where}: a modem keyed with no ALE link")
        self.assertEqual(crossed["links_made_a"], rounds, f"{where}: one CAS-1 link a round at A: {crossed}")
        self.assertEqual(crossed["links_made_b"], rounds, f"{where}: one CAS-1 link a round at B: {crossed}")
        self.assertEqual(crossed["rejected"], 0, f"{where}: a request rejected: {crossed}")

    def test_release_under_modem(self):
        """A TWAS asked for while the station's own modem transmits: once A's modem is keyed
        for its first data transmission, the test sends RELEASE TSB to ale-link A (as a client
        of its own). ale-link A holds the radio for the modem, so its TWAS must wait until the
        modem's audio has left the air (UNHOLD, ale_tx_tail_ms after FLUSHED). No block may
        have A's modem and ale-link keyed at once, and the transfer must still complete."""
        link = AleModemLink("release-under-modem", 10.0, extra=DROP_EXTRA)
        try:
            a = link.client("a", 3)
            b = link.client("b", 3)
            time.sleep(2.5)
            rnd = random.Random("release-under-modem")
            head = b"DE AAM402 s5066 over ALE, a TWAS asked for under the modem, binary follows: "
            updu = head + bytes(rnd.randrange(256) for _ in range(2048 - len(head)))
            t0 = time.time()
            a.send(unidata(3, ADDR_B, updu))
            na, modem_a = link.logs["a"], link.relay.a.ports[0]
            t_data = t_on = None
            end = time.time() + 180
            while time.time() < end and t_on is None:
                if t_data is None:
                    for t, line in na.all(r"modem <- transmission of \d+ D_PDUs, \d+ bytes"):
                        if t >= t0 and int(re.search(r", (\d+) bytes", line).group(1)) > 500:
                            t_data = t
                            break
                if t_data is not None:
                    ons = [t for t, k in list(modem_a.key_events) if k and t > t_data - 1]
                    if ons:
                        t_on = ons[0]
                time.sleep(0.02)
            self.assertIsNotNone(t_on, f"release-under-modem ({link.dir}): A's data transmission keyed")
            time.sleep(1.0)  # well inside the transmission (12 s at most)
            t_rel = time.time()
            with socket.create_connection(("127.0.0.1", link.ale["a"])) as sk:
                sk.sendall(b"RELEASE TSB\n")
                time.sleep(0.2)

            def done(e):
                res = [p for _, n, p in e if n == "a"]
                return bool(res) and (any(n == "b" for _, n, _ in e) or res[0]["type"] != sis.UNIDATA_CONFIRM)
            ev = gather({"a": a, "b": b}, done, timeout=900)
            t_res = max(t for t, _, _ in ev)
            la, lb = link.logs["ale-a"], link.logs["ale-b"]
            end = time.time() + 120
            while time.time() < end and not (la.first(r"UNLINKED TSB", after=t_res) and
                                             lb.first(r"UNLINKED TSA", after=t_res)):
                time.sleep(0.2)
            time.sleep(1.0)
            a.close()
            b.close()
        finally:
            link.close()
        ind = [(t, p) for t, n, p in ev if n == "b"]
        res = [(t, p) for t, n, p in ev if n == "a"]
        where = f"release-under-modem ({link.dir})"
        self.assertEqual(len(res), 1, f"{where}: one result at A")
        self.assertEqual(res[0][1]["type"], sis.UNIDATA_CONFIRM, f"{where}: confirmed")
        self.assertEqual(len(ind), 1, f"{where}: one indication at B")
        self.assertEqual(ind[0][1]["updu"], updu, f"{where}: U_PDU arrives exact")
        st = link.stats
        la = link.logs["ale-a"]
        # A's modem's transmission under which the RELEASE came, and A's TWAS.
        keys = modem_keys(link, "a", t_on - 0.5)
        m_off = keys[0][1] if keys else None
        twas = [t for t, k in st["a"]["port_key_events"][1] if k and t > t_rel]
        ka, kb = keys_vs_links(link, "a", t0), keys_vs_links(link, "b", t0)
        r = {"case": "release-under-modem", "release_s": t_rel - t0, "modem_on_s": t_on - t0,
             "modem_off_s": (m_off - t0) if m_off else None,
             "twas_on_s": (twas[0] - t0) if twas else None,
             "twas_after_modem_s": (twas[0] - m_off) if twas and m_off else None,
             "overlap_a": st["a"]["overlap_blocks"], "overlap_b": st["b"]["overlap_blocks"],
             "indication_s": ind[0][0] - t0, "confirm_s": res[0][0] - t0,
             "keys_a": ka, "keys_b": kb, "both_keyed": st["both_keyed_blocks"],
             "retx": tm.dts_counts(link.logs["a"]).get("retx"), "late_blocks": st["late_blocks"],
             "startup": link.startup, "dir": link.dir}
        RESULTS.append(r)
        self.assertTrue(la.first(r"UNLINKED TSB released", after=t_rel), f"{where}: ale-link A released")
        self.assertTrue(twas, f"{where}: ale-link A keyed its TWAS")
        self.assertIsNotNone(m_off, f"{where}: A's modem transmission ended")
        self.assertGreaterEqual(twas[0], m_off, f"{where}: the TWAS keyed after the modem's transmission")
        # Neither station keys over the other: B's answer to A's data waits for A's TWAS
        # (ale-link B grants HOLD only on a clear channel; B's node hears no ALE signalling).
        self.assertEqual(st["both_keyed_blocks"], 0, f"{where}: both stations keyed at once")
        self.assertEqual(st["a"]["overlap_blocks"] + st["b"]["overlap_blocks"], 0,
                         f"{where}: a station's modem and ALE keyed at once")
        self.assertEqual(ka["outside"] + kb["outside"], 0, f"{where}: a modem keyed with no ALE link")

    def test_absent(self):
        link = AleModemLink("absent", 10.0)
        try:
            a = link.client("a", 3)
            time.sleep(2.5)
            t0 = time.time()
            a.send(unidata(3, ADDR_ABSENT, b"DE AAM402 for a station that is not there"))
            ev = gather({"a": a}, lambda e: bool(e), timeout=60)
            a.close()
        finally:
            link.close()
        where = f"absent ({link.dir})"
        self.assertEqual(len(ev), 1, f"{where}: one result")
        t, _, p = ev[0]
        self.assertEqual(p["type"], sis.UNIDATA_REJECTED, f"{where}: rejected")
        self.assertEqual(p["reason"], 3, f"{where}: reason 3, destination node not responding")
        na = link.logs["a"]
        self.assertTrue(na.first(r"ALE: 0x0000103 \(TSD\): link failed: no response", after=t0),
                        f"{where}: node A logs the ALE failure")
        self.assertIsNone(na.first(r"calling: PHYSICAL LINK REQUEST", after=t0), f"{where}: no CAS-1 call")
        self.assertIsNone(na.first(r"modem <- transmission", after=t0), f"{where}: nothing on the modem")
        self.assertIsNone(link.logs["ale-b"].first(r"CALLED", after=t0), f"{where}: B did not answer")
        RESULTS.append({"case": "absent", "reason": p["reason"], "rejected_s": t - t0,
                        "ale_calls": len(ale_spans(link, "a", t0)),
                        "modem_tx": link.stats["a"]["port_keyed_s"][0], "dir": link.dir})


if __name__ == "__main__":
    unittest.main(verbosity=2)
