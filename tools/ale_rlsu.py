#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fixed-channel 141B Appendix C RLSU link endpoint, subordinate to gale-rx."""

import argparse
import collections
import json
import math
import os
from pathlib import Path
import re
import select
import signal
import socket
import subprocess
import sys
import time

# MIL-STD-188-141B Notice 1 §§C.5.2.4.2.1, .3, .10 and .10.2.
# §C.5.2.4.2.1: listen before transmit binds a scanning call or a sound, never a response. §C.5.2.4.2.3: the responder
# listens on a traffic channel for about 800 ms "to determine occupancy" and keys its response at §C.5.2.4.2.10.2's
# time; Table C-XXXII's AsyncTrafCheck sends the LE_Handshake on FinishedListening, with no branch that withholds it.
# So the reply keys in its slot whatever the traffic listen reads, and the listen decides its content: the table's
# R_Listen state (Table C-XXXI in the standard's own copy) sends COMMENCE with the traffic channel when it reads vacant and
# CONTINUE with NO_TRAF_CHAN (Table C-XXIV reason 2) when it reads occupied, and that reply returns to scanning: no link.
CALL_LISTEN_S = 2.0
TRAFFIC_LISTEN_S = 0.8
# The traffic listen's report covers the 40 ms blocks from the call's end to this after it: the listen and the reply's
# keying, short of its audio at REPLY_S.
LISTEN_REPORT_S = 0.9
# Block levels kept for that report: the call's end is decoded after its last block, so a little over the report's span.
LEVELS_KEPT_S = 3.0
REPLY_S = 0.920
# Table C-XXIII command 0 (Continue Handshake) and Table C-XXIV reason 2 (NO_TRAF_CHAN).
CONTINUE, NO_TRAF_CHAN = 0, 2
REPLY_MIN_S = REPLY_S * 0.9
REPLY_MAX_S = REPLY_S * 1.1
# Appendix C Table C-XLII. The caller observes both propagation legs.
PROPAGATION_MAX_S = 192 / 2400
BW0_PROCESS_S = 128 / 2400
CALLER_REPLY_MAX_S = REPLY_MAX_S + 2 * PROPAGATION_MAX_S
# The live decoder reads one 40 ms block at a time.
BW0_READ_BLOCK_S = 0.040
# MIL-STD-188-141B §5.3.5.2 limits PTT release to 10 ms. Both stations exceeded it after the
# audio-end fix (15–32 ms, docs/briefs/2026-12-11-tyr-ale-orchestrator-1211-0136-handoff.md §2).
# Allow the measured worst case so neither station's tail counts as traffic. The first wholly
# quiet block can start one receive block later (src/ale3g_decode.cpp:1113), so 32 + 40 = 72 ms.
CALL_TAIL_S = 0.032 + BW0_READ_BLOCK_S
CALL_MARGIN_DB = 4.0  # ale-link --busy-db default (docs/ale-link.md)
# Without --prepare-reply (a radio head), the answer is ordered no earlier than the traffic listen has run to within one
# read block of TRAFFIC_LISTEN_S after the call's end (tick), whatever it read, and its audio must start by REPLY_MAX_S.
# The order lead can be at most the difference; past it the reply can never start inside its window. With
# --prepare-reply (gale-key) the reply is scheduled to REPLY_S by gale-key itself and the lead is not used.
ORDER_LISTEN_S = TRAFFIC_LISTEN_S - BW0_READ_BLOCK_S
ORDER_LEAD_MAX_MS = round((REPLY_MAX_S - ORDER_LISTEN_S) * 1000, 3)
# §C.5.2.4.2.3: commence traffic 4 slots after the start of LE_Call.
TRAFFIC_START_S = 3.6
BW0_CONTINUATION_S = 1216 / 2400
ADDRESS = re.compile(r"[A-Z0-9]{1,15}")
HERE = Path(__file__).resolve().parent


def link_id(caller, responder):
    # §C.5.2.2.2, using 32-bit unsigned products.
    return (((caller * 0x13C6EF & 0xFFFFFFFF) >> 4)
            + ((responder * 0x13C6EF & 0xFFFFFFFF) >> 15)) & 63


class Endpoint:
    def __init__(self, args):
        self.args = args
        self.addresses = json.loads(Path(args.addresses).read_text())
        if (not isinstance(self.addresses, dict) or args.self not in self.addresses or
                any(not ADDRESS.fullmatch(k) or type(v) is not int or not 0 <= v < 60 * 32
                    for k, v in self.addresses.items()) or
                len(set(self.addresses.values())) != len(self.addresses)):
            raise ValueError("invalid RLSU address table")
        self.mine = self.addresses[args.self]
        self.peers = {number: name for name, number in self.addresses.items()}
        self.client = None
        self.frame = None
        self.attempt = None
        self.linked = None
        self.sequence = 0
        self.hold = False
        self.scan = None
        self.quiet_since = None
        self.quiet_end = None
        self.local_tx = False
        self.learn_after = 0.0
        self.call_busy = args.busy_dbfs
        self.call_quiet = None
        self.noise = collections.deque(maxlen=round(1 / BW0_READ_BLOCK_S))
        self.levels = collections.deque()  # (start, end, level_dbfs) of the last LEVELS_KEPT_S of 40 ms blocks
        self.feed = None
        self.metadata = None
        self.scan_start = None
        if getattr(args, "metadata_socket", None):
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            from live_110a import Feed
            self.metadata = Feed(args.metadata_socket, args.radio, lambda event: None)

    def say(self, line):
        if self.client is not None:
            self.client.sendall((line + "\n").encode("ascii"))

    def clock(self, sample):
        try:
            rec = json.loads(Path(self.args.clock_file).read_text())
            if rec["pid"] == self.feed.pid and rec["rate"] == self.args.rate:
                stamp = rec["utc_end"] + (sample - rec["sample_end"]) / rec["rate"]
                return stamp if math.isfinite(stamp) else None
        except (OSError, KeyError, TypeError, ValueError):
            pass
        return None

    def render(self, arguments, path):
        command = [self.args.generator, "BW0", *arguments, "--lead-ms", "10", "--tail-ms", "10",
                   "--out", str(path)]
        return json.loads(subprocess.check_output(command, timeout=1))

    def tx(self, peer, state, arguments, alt=None):
        """Render and announce a frame. alt: the arguments of the reply the other listen result would send, rendered
        now and announced with it (alt=), so the controller can bind and prepare both and release the one the listen
        selects at the go."""
        self.sequence += 1
        path = Path(self.args.tx_dir) / f"ale-{os.getpid()}-{self.sequence}.wav"
        alt_path = Path(self.args.tx_dir) / f"ale-{os.getpid()}-{self.sequence}-alt.wav" if alt else None
        try:
            metadata = self.render(arguments, path)
            if alt:
                self.render(alt, alt_path)
        except (OSError, ValueError, subprocess.SubprocessError):
            self.fail(peer, "could not render RLSU waveform")
            return
        self.frame = {"number": str(self.sequence), "peer": peer, "state": state, "wav": path,
                      "lead": metadata["start_s"], "pdu_s": metadata["symbols_n"] / 2400,
                      "timeout": time.monotonic() + metadata["seconds"] + 20, "busy": None}
        self.tx_changed()
        self.say(f"TX {self.sequence} {state} {peer} {path} {round(metadata['seconds'] * 1000)} at={time.time():.3f}"
                 + (f" alt={alt_path}" if alt else ""))

    def fail(self, peer, reason):
        self.attempt = None
        self.hold = False
        self.say(f"FAILED {peer} {reason}")

    def linked_at(self, peer, role, ready, reply_ms):
        self.attempt = None
        self.linked = {"peer": peer, "role": role, "ready": ready, "reply_ms": reply_ms,
                       "until": ready + self.args.idle_s, "reported": False}

    def tx_changed(self):
        # Match ale-link Level::local_tx (3b6af2e4). LOCAL-TX can end before TXDONE.
        # Start a fresh median 250 ms after both clear, still listening during recovery.
        self.noise.clear()
        self.call_quiet = None
        if not self.local_tx and self.frame is None:
            self.learn_after = time.time() + 0.250

    def command(self, line):
        fields = line.split()
        if not fields:
            return
        verb, *values = fields
        if verb == "LINK" and values:
            peer = values[0]
            if peer not in self.addresses or peer == self.args.self:
                self.say(f"FAILED {peer} no RLSU address for peer")
            elif self.attempt or self.frame or self.linked or self.hold:
                self.say(f"FAILED {peer} RLSU endpoint is busy")
            else:
                self.attempt = {"peer": peer, "role": "caller", "phase": "listen",
                                "until": time.time() + 15}
        elif verb == "LOCAL-TX" and values in (["ON"], ["OFF"]):
            active = values[0] == "ON"
            if active != self.local_tx:
                self.local_tx = active
                self.tx_changed()
        elif verb == "STATUS":
            link = self.linked
            peers = f"{link['peer']}({link['role']})" if link and link["reported"] else "-"
            self.say(f"STATUS ready links={peers}")
        elif verb == "HOLD":
            if self.frame is None and self.attempt is None:
                self.hold = True
                self.say("HELD")
        elif verb == "UNHOLD":
            self.hold = False
        elif verb == "ACTIVITY" and self.linked and values and values[0] == self.linked["peer"]:
            # Same optional data ACK wait as ale-link's ACTIVITY command.
            if len(values) == 1:
                preset = 0
            elif len(values) == 2 and values[1].isdigit() and len(values[1]) <= 10 and 0 < int(values[1]) <= 2147483647:
                preset = int(values[1]) / 1000
            else:
                return
            self.linked["until"] = time.time() + max(self.args.idle_s, preset)
        elif verb == "RELEASE" and values:
            peer = values[0]
            if self.linked and self.linked["peer"] == peer:
                self.linked = None
                self.hold = False
                # Appendix C permits omitting the asynchronous release PDU.
                self.say(f"UNLINKED {peer} operator released fixed-channel link")
            elif self.attempt and self.attempt["peer"] == peer and self.frame is None:
                self.fail(peer, "operator cancelled RLSU call")
        elif verb in ("TXDONE", "TXFAIL") and self.frame and values and values[0] == self.frame["number"]:
            self.tx_done(verb, dict(x.split("=", 1) for x in values[1:] if "=" in x))

    def tx_done(self, verb, terms):
        frame, self.frame = self.frame, None
        self.tx_changed()
        peer = frame["peer"]
        attempt = self.attempt
        if verb != "TXDONE" or attempt is None:
            self.fail(peer, "RLSU frame was not keyed")
            return
        try:
            audio_start = float(terms["start"]) + frame["lead"]
        except (KeyError, ValueError):
            self.fail(peer, "no measured RLSU playback start")
            return
        if not math.isfinite(audio_start):
            self.fail(peer, "invalid RLSU playback start")
            return
        if frame["state"] == "calling":
            attempt["phase"] = "reply"
            attempt["call_end"] = audio_start + frame["pdu_s"]
            attempt["until"] = (attempt["call_end"] + CALLER_REPLY_MAX_S + 1472 / 2400
                                + BW0_PROCESS_S + BW0_READ_BLOCK_S)
        else:
            interval = audio_start - attempt["call_end"]
            if not REPLY_MIN_S <= interval <= REPLY_MAX_S:
                self.fail(peer, f"RLSU reply started at {interval * 1000:.1f} ms outside its response window")
                return
            if frame.get("busy"):
                # CONTINUE, NO_TRAF_CHAN went out: the responder returns to scanning, it is not linked.
                self.fail(peer, "RLSU traffic channel busy: CONTINUE, NO_TRAF_CHAN sent")
                return
            self.linked_at(peer, "called", attempt["call_end"] - BW0_CONTINUATION_S + TRAFFIC_START_S,
                           interval * 1000)

    def receive(self, record):
        if "level_dbfs" in record:
            end = self.clock(record["end_sample"])
            if end is not None:
                self.levels.append((end - record["samples"] / self.args.rate, end, record["level_dbfs"]))
                while self.levels and self.levels[0][1] < end - LEVELS_KEPT_S:
                    self.levels.popleft()
            # Caller only: follow ale-link's one-second median down and rise at most 0.5 dB/s
            # (src/ale_link.h:368-380). Freeze at LINK so a busy listen cannot raise its own threshold.
            level = record["level_dbfs"]
            if end is None or self.local_tx or self.frame or self.hold or self.linked or level <= -120:  # stream_bw0 silence
                self.noise.clear()
                self.call_quiet = None
            else:
                # Compare sample starts so queued and straddling blocks cannot seed the median.
                if not self.attempt and end - record["samples"] / self.args.rate >= self.learn_after:
                    self.noise.append(level)
                    if len(self.noise) == self.noise.maxlen:
                        floor = sorted(self.noise)[len(self.noise) // 2]
                        self.call_busy = min(floor + CALL_MARGIN_DB, self.call_busy + 0.5 * BW0_READ_BLOCK_S)
                if level >= self.call_busy:
                    self.call_quiet = None
                elif self.call_quiet is None:
                    self.call_quiet = end - record["samples"] / self.args.rate
            if end is not None and level < self.args.busy_dbfs:
                if self.quiet_since is None:
                    self.quiet_since = end - record["samples"] / self.args.rate
                self.quiet_end = end
            else:
                self.quiet_since = self.quiet_end = None
            return
        if record.get("verdict") != "pass" or not self.client:
            return
        pdu = record["pdu"]
        start, end = self.clock(record["start_sample"]), self.clock(record["end_sample"])
        if start is None or end is None:
            return
        kind = pdu["pdu"]
        if kind == "RLSU_Scanning_Call":
            self.scan_start = start
            self.scan = end if pdu["called_address"] == self.mine else None
            return
        if self.metadata is not None:
            # A scan followed by the call is one continuous keyed transmission.
            first = (self.scan_start if kind == "RLSU_Call" and self.scan_start is not None
                     and self.scan is not None and abs(start - self.scan) < 0.04 else start)
            self.metadata.put(dict(metadata_only=True, decoded=True, mode="RLSU", snr_db=record.get("snr_db"),
                                   carrier_sample_utc=first, no_carrier_sample_utc=end))
        attempt = self.attempt
        if kind == "RLSU_Call" and not (attempt or self.frame or self.linked or self.hold):
            sender = pdu["caller_member"] * 32 + pdu["caller_group"]
            peer = self.peers.get(sender)
            if (peer and sender != self.mine and pdu["called_member"] == self.mine // 32 and
                    pdu["call_type"] == 1 and self.scan is not None and abs(start - self.scan) < 0.04):
                self.scan = None
                self.say(f"CALLED {peer} to={self.args.self} end={end:.6f}")
                self.attempt = {"peer": peer, "role": "called", "phase": "answer",
                                "call_end": end, "until": end + REPLY_MAX_S}
        elif kind == "RLSU_Handshake" and attempt and attempt["phase"] == "reply":
            peer = attempt["peer"]
            interval = start - attempt["call_end"]
            if (pdu["link_id"] == link_id(self.mine, self.addresses[peer]) and
                    pdu["command"] == 1 and pdu["argument"] == self.args.channel):
                if not REPLY_MIN_S <= interval <= CALLER_REPLY_MAX_S:
                    self.fail(peer, f"RLSU reply arrived at {interval * 1000:.1f} ms outside its response window")
                    return
                self.linked_at(peer, "caller", attempt["call_end"] - BW0_CONTINUATION_S + TRAFFIC_START_S,
                               interval * 1000)
            elif (pdu["link_id"] == link_id(self.mine, self.addresses[peer]) and
                  pdu["command"] == CONTINUE and pdu["argument"] == NO_TRAF_CHAN):
                # Table C-XXXI, ListenForResponse: a correct link id with a command other than Commence or Abort
                # records the call failure; the call has no traffic channel (LE_Link_Fail_Ind NO_TRAF_CHAN).
                if not REPLY_MIN_S <= interval <= CALLER_REPLY_MAX_S:
                    self.fail(peer, f"RLSU reply arrived at {interval * 1000:.1f} ms outside its response window")
                    return
                self.fail(peer, "RLSU responder has no traffic channel (CONTINUE, NO_TRAF_CHAN)")

    def listen_max(self, end):
        """The highest 40 ms block level heard from the call's end to LISTEN_REPORT_S after it, or None. Only blocks
        that start at or after the end count: the block that holds the end holds the call's last samples."""
        got = [level for start, _stop, level in self.levels if end <= start < end + LISTEN_REPORT_S]
        return max(got) if got else None

    def listen_verdict(self, end, now):
        """(final, busy) for the traffic listen of the reply to the call that ended at end. final: blocks reached
        ORDER_LISTEN_S or the empty listen expired on the wall clock. busy: sampled traffic without a quiet
        run from within CALL_TAIL_S of the call end through that bound."""
        final = bool(self.levels) and self.levels[-1][1] >= end + ORDER_LISTEN_S
        # Local policy treats an empty listen as VACANT. App C §C.5.2.4.2.3,
        # Table C-XXXI (Notice 1 C-XXXII), R_Listen sends COMMENCE for vacant traffic.
        if not final and now >= end + ORDER_LISTEN_S and self.listen_max(end) is None:
            return True, False
        clear = (self.quiet_since is not None and self.quiet_since <= end + CALL_TAIL_S
                 and self.quiet_end >= end + ORDER_LISTEN_S)
        return final, not clear

    def reply_arguments(self, peer, busy):
        lid = link_id(self.addresses[peer], self.mine)
        if busy:
            return ["pdu=handshake", f"command={CONTINUE}", f"link_id={lid}", f"argument={NO_TRAF_CHAN}"]
        return ["pdu=handshake", "command=1", f"link_id={lid}", f"argument={self.args.channel}"]

    def listen_line(self, end, now):
        """The traffic listen's state for the reply to the call that ended at end: RLSU_CLEAR's fields. until is the
        time the channel reads clear to (0 while it does not), quiet_since and quiet_end the quiet run's span ("-"
        with none), max_dbfs the highest block from the call's end to LISTEN_REPORT_S after it, busy_dbfs the
        threshold. The reply does not wait on it (§C.5.2.4.2.3)."""
        clear = (self.quiet_since is not None and self.quiet_since <= end + CALL_TAIL_S
                 and self.quiet_end >= max(end + TRAFFIC_LISTEN_S, now - 0.12))
        until = min(self.quiet_end + 0.12, end + REPLY_MAX_S) if clear else 0.0
        top = self.listen_max(end)

        def stamp(t):
            return "-" if t is None else f"{t:.6f}"
        final, busy = self.listen_verdict(end, now)
        if self.frame is not None and self.frame.get("busy") is not None:
            final, busy = True, self.frame["busy"]   # decided once: the reply selected on it is the one keyed
        elif final and self.frame is not None:
            self.frame["busy"] = busy
        return (f"until={until:.6f} quiet_since={stamp(self.quiet_since)} quiet_end={stamp(self.quiet_end)} "
                f"max_dbfs={'-' if top is None else f'{top:.1f}'} busy_dbfs={self.args.busy_dbfs:.1f} "
                f"busy={int(busy)} final={int(final)}")

    def tick(self):
        now = time.time()
        if self.frame is not None:
            if (self.args.prepare_reply and self.frame["state"] == "responding" and self.attempt):
                line = self.listen_line(self.attempt["call_end"], now)
                if line != self.frame.get("listen"):
                    self.frame["listen"] = line
                    self.say(f"RLSU_CLEAR {self.frame['number']} {line}")
            if time.monotonic() >= self.frame["timeout"]:
                peer = self.frame["peer"]
                self.frame = None
                self.tx_changed()
                self.fail(peer, "RLSU key result timed out")
            return
        attempt = self.attempt
        if attempt:
            peer = attempt["peer"]
            if now >= attempt["until"]:
                reason = f"RLSU channel or response window elapsed ({attempt['phase']})"
                if attempt["phase"] == "listen":
                    if self.levels:
                        _, end, level = self.levels[-1]
                        quiet = end - self.call_quiet if self.call_quiet is not None else 0
                        reason += (f" age_ms={(now - end) * 1000:.0f} quiet_ms={quiet * 1000:.0f}"
                                   f" last_dbfs={level:.1f} busy_dbfs={self.call_busy:.1f}")
                    else:
                        reason += " no timed levels"
                self.fail(peer, reason)
            elif attempt["phase"] == "listen" and self.call_quiet is not None and self.levels[-1][1] >= now - 0.12:
                if self.levels[-1][1] - self.call_quiet >= CALL_LISTEN_S:
                    member, group = divmod(self.addresses[peer], 32)
                    own_member, own_group = divmod(self.mine, 32)
                    self.tx(peer, "calling", ["pdu=call", "call_type=1", "channels=1",
                                              f"called_member={member}", f"called_group={group}",
                                              f"caller_member={own_member}", f"caller_group={own_group}"])
            elif attempt["phase"] == "answer":
                end = attempt["call_end"]
                lead = self.args.order_lead_ms / 1000
                order_at = end + REPLY_S - lead
                if self.args.prepare_reply:
                    # Both replies are rendered now; the listen's verdict (RLSU_CLEAR busy=, final=) selects one at the go.
                    self.tx(peer, "responding", self.reply_arguments(peer, False), self.reply_arguments(peer, True))
                elif now > end + REPLY_MAX_S - lead:
                    self.fail(peer, "RLSU reply can no longer start inside its response window")
                elif now >= order_at and self.listen_verdict(end, now)[0]:
                    # Ordered at its time once the traffic listen has run, whatever it read: no busy check holds a
                    # response (§§C.5.2.4.2.1, C.5.2.4.2.3); what it read selects the reply's content.
                    busy = self.listen_verdict(end, now)[1]
                    self.tx(peer, "responding", self.reply_arguments(peer, busy))
                    if self.frame is not None:
                        self.frame["busy"] = busy
        link = self.linked
        if link and now >= link["until"]:
            self.linked = None
            self.hold = False
            self.say(f"UNLINKED {link['peer']} RLSU link idle")
        elif link and not link["reported"] and now >= link["ready"]:
            link["reported"] = True
            self.say(f"LINKED {link['peer']} {link['role']} protocol=rlsu reply_ms={link['reply_ms']:.1f}")

    def run(self):
        a = self.args
        cat = [sys.executable, "-I", str(HERE / "live_110a.py"), "cat", "--group", a.group,
               "--port", str(a.rtp_port), "--sample-clock-file", a.clock_file]
        if a.iface:
            cat += ["--iface", a.iface]
        pass_fds = ()
        if a.copy_fd is not None:
            cat += ["--copy-fd", str(a.copy_fd), "--lag-file", a.lag_file]
            pass_fds = (a.copy_fd,)
        with socket.socket() as server:
            server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            server.bind(("127.0.0.1", a.port))
            server.listen(1)
            self.feed = subprocess.Popen(cat, stdout=subprocess.PIPE, pass_fds=pass_fds)
            for fd in pass_fds:
                os.close(fd)
            try:
                decode = subprocess.Popen([a.decoder, "--bw0-stream", str(a.rate), "--bw0-levels"],
                                          stdin=self.feed.stdout, stdout=subprocess.PIPE)
                self.feed.stdout.close()
                try:
                    return self.loop(server, decode)
                finally:
                    if decode.poll() is None:
                        decode.terminate()
                    decode.wait(timeout=3)
                    decode.stdout.close()
            finally:
                if self.feed.poll() is None:
                    self.feed.terminate()
                self.feed.wait(timeout=3)
                if self.client:
                    self.client.close()
                if self.frame:
                    self.frame["wav"].unlink(missing_ok=True)

    def loop(self, server, decode):
        pending = {decode.stdout: b""}
        while self.feed.poll() is None and decode.poll() is None:
            readable, _, _ = select.select([server, *pending], [], [], 0.01)
            for stream in readable:
                if stream is server:
                    client, _ = server.accept()
                    if self.client:
                        client.close()
                    else:
                        self.client = client
                        client.settimeout(0.2)
                        pending[client] = b""
                    continue
                data = os.read(stream.fileno(), 4096)
                if not data:
                    return 0 if stream is self.client else 1
                pending[stream] += data
                if len(pending[stream]) > 65536:
                    raise ValueError("RLSU input line is too long")
                while b"\n" in pending[stream]:
                    line, pending[stream] = pending[stream].split(b"\n", 1)
                    if stream is self.client:
                        self.command(line.decode("ascii"))
                    else:
                        self.receive(json.loads(line))
            self.tick()
        return 1


def order_lead_valid(lead_ms, prepare_reply):
    """True when --order-lead-ms can be used: finite and not negative, and at most ORDER_LEAD_MAX_MS where the reply
    is ordered after the listen (no --prepare-reply)."""
    return math.isfinite(lead_ms) and 0 <= lead_ms and (prepare_reply or lead_ms <= ORDER_LEAD_MAX_MS)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self", required=True)
    for key in ("addresses", "decoder", "generator", "group", "clock-file", "tx-dir"):
        parser.add_argument("--" + key, required=True)
    for key in ("port", "rtp-port", "channel"):
        parser.add_argument("--" + key, type=int, required=True)
    parser.add_argument("--iface", default="")
    parser.add_argument("--metadata-socket")
    parser.add_argument("--radio")
    parser.add_argument("--copy-fd", type=int, help="inherited pipe to the station's 2G decoder")
    parser.add_argument("--lag-file", default="")
    parser.add_argument("--rate", type=int, choices=[48000], default=48000)
    parser.add_argument("--busy-dbfs", type=float, required=True)
    parser.add_argument("--order-lead-ms", type=float, required=True)
    parser.add_argument("--idle-s", type=float, default=30)
    parser.add_argument("--prepare-reply", action="store_true")
    a = parser.parse_args()
    if not (0 <= a.channel <= 127 and -120 <= a.busy_dbfs <= 0 and
            order_lead_valid(a.order_lead_ms, a.prepare_reply) and 0 < a.idle_s <= 300):
        parser.error("invalid channel, occupancy threshold, order lead or idle timeout")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        return Endpoint(a).run()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"ale-rlsu: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
