# SPDX-License-Identifier: GPL-3.0-or-later
"""ALE link control under the station controller (docs/station-controller.md, "ALE link control").

The station controller (tools/gale_rx.py) runs ale-link (src/ale_link.cpp), RLSU
(tools/ale_rlsu.py), or both on one radio. ale-link makes, holds and ends 2G ALE
links (MIL-STD-188-141B Appendix A). It never writes CAT, never asserts PTT and never talks to the
core. Each frame it makes comes here as a WAV (ale-link --tx-dir) and goes on the air only as one
gale-key order under a claim of the controller's, through every gate a burst passes.

  - its receive audio: the radio's RTP stream (audio-source, or ale-audio-source), read by
    tools/live_110a.py cat, beside the recorder and live-110a, never in their path;
  - a link asked for: `claim` with `to`; tuned and read back; then LINK; reported in status.linked;
  - the called station's answer: control automatic, under the operator's standing grant of `ale`
    (Alex, 2026-11-30), on the channel the radio is on, under an answer claim taken at once;
  - a SIS message whose service is a linked claim's rides that claim, with ale-link held (HOLD).

Nothing here touches CAT or PTT: tuning is the controller's (claim_tune), keying is gale-key's.

On a radio head (the 857Draws unit, Alex, 2026-12-01) there is no gale-key: with the held-open ssh
connection configured, ale-link runs the same way, its frames go to the controller's unit spool, and
two kinds of frame key there through unit_ale_order: an individual or selected slotted response
and termination of the resulting link under the grant of ale, and the frames of an operator's call
(the call, the acknowledgment, the TWAS), under the operator's y and EMCON. No
automatic claim places a call from a radio head, and the DUMMY LOAD attestation is not on the call's path
(Alex, 2026-12-01: "a dev only hook").

A call opens with a scanning call (Tsc, MIL-STD-188-141B A.5.5.3.1) when the service's scan plan gives a
scan rate: its network scans (tools/scan_set.py scan_call_ms).
"""
import datetime
import errno
import json
import math
import os
import re
import signal
import socket
import subprocess
import sys
import threading
import time

from services import matches_station, ale_slot_fits, ALE_FOLLOW_ON_MODE, ALE_WAVEFORM, AQC_ALE_WAVEFORM

try:
    import channels
except ImportError:  # a legacy controller may still read the core's plan
    channels = None

try:
    import scan_set  # the network's scan plan: the scanning call's length (Tsc)
except ImportError:  # pragma: no cover - a host without it calls single-channel
    scan_set = None

HERE = os.path.dirname(os.path.abspath(__file__))
ADDR_RE = re.compile(r"[A-Z0-9?]{1,15}")  # an ALE address (141B A.5.2.4.4): ale-link's valid_address
INDIVIDUAL_RE = re.compile(r"[A-Z0-9]{1,15}")


def call_kind(to):
    """Core ALE address grammar (141B A.5.2.4). None means invalid."""
    if not isinstance(to, str):
        return None
    if INDIVIDUAL_RE.fullmatch(to):
        return "individual"
    if to in ("@?@", "@@?"):
        return "allcall" if to == "@?@" else "anycall"
    members = to.split(",")
    if (len(set(members)) != len(members) or len({a[:3] for a in members}) > 5
            or sum((len(a) + 2) // 3 for a in members) > 12):
        return None
    if all(INDIVIDUAL_RE.fullmatch(a) for a in members):
        return "group"
    if all(re.fullmatch(r"@[A-Z0-9]@", a) for a in members):
        return "allcall"
    if all(re.fullmatch(r"@[@A-Z0-9][A-Z0-9]", a) for a in members):
        return "anycall"
    return None


def selects(to, peer):
    return (peer in to.split(",") if call_kind(to) == "group" else
            any(a == "@@?" or peer.endswith(a.lstrip("@")) for a in to.split(",")))



# end=: the call's end as ale-link decoded it, and at=: when it announced a frame, each on the wall clock (docs/ale-link.md,
# "The answer's timing"); an older ale-link gives neither.
CALLED_RE = re.compile(r"^CALLED (\S+) to=(\S+)(?: end=(\d+(?:\.\d+)?))?$")
# ale_rlsu.py's traffic listen for a prepared reply (its listen_line): until the time the channel reads clear to (0
# while it does not), the quiet run's span ("-" with none), the highest 40 ms block from the call's end to 0.9 s after
# it and the busy threshold. Logged, never waited on: no busy check holds a response (141B Notice 1 C.5.2.4.2.1,
# C.5.2.4.2.3).
RLSU_CLEAR_RE = re.compile(r"^until=(\d+\.\d+) quiet_since=(-|\d+\.\d+) quiet_end=(-|\d+\.\d+) "
                           r"max_dbfs=(-|-?\d+(?:\.\d+)?) busy_dbfs=(-?\d+(?:\.\d+)?)(?: busy=([01]) final=([01]))?$")
CALLED_FRESH_S = 5.0  # a response answers the call ale-link reported this recently
TX_RE = re.compile(r"^TX (\d+) (calling|acknowledging|responding|terminating|channel-offer|channel-reply) (\S+) (\S+) (\d+)(?: at=(\d+(?:\.\d+)?))?(?: alt=(\S+))?$")
# A caller's LINKED: where the response started, after the call's end, and Twr (docs/ale-link.md, "The reply's start")
REPLY_RE = re.compile(r"(?:^| )reply=(-?\d+(?:\.\d+)?) twr=(\d+(?:\.\d+)?) early=(\d+(?:\.\d+)?|unbounded) "
                      r"unmeasured=([a-z_]+(?:,[a-z_]+)*)(?: |$)")
LQA_MEMORY_MAX = 1024
ANSWER_MODE = "ale"           # the standing mode the called station's answer keys under (tools/services.py)
# A link lives until MIL-STD-188-141B ends it (Alex, 2026-12-01: "Remove the hard limit that cuts an ALE link at about
# 110 s. A link should stay up as long as traffic is flowing, and end only on Twa idle or an end key, per 141B."): Twa
# (A.5.5.3.5.2), the operator's release and its TWAS, or the peer's TWAS (A.5.5.3.5). A claim in LINK_STATES is bound by
# none of the claim's hold_s: its age is never a reason to end it. What bounds a stuck link is ale-link's liveness. While
# such a claim is held the controller asks ale-link STATUS every STATUS_EVERY_S; with no line from ale-link for
# SILENT_MAX_S (3 Twa), ale-link is stopped, every claim held for a link is released, and ale-link is started again. A
# linked claim whose peer ale-link's STATUS does not list, STATUS_MISSING_MAX replies running, is ended too: ale-link
# holds no such link.
LINK_STATES = ("linking", "answering", "linked", "moving", "releasing", "ending")
FOLLOW_ON_TIMEOUT_S = 60
TWA_S = 30.0                  # Twa, ale-link's --twa-ms default (Table A-XV)
STATUS_EVERY_S = 5.0
SILENT_MAX_S = 3 * TWA_S
STATUS_MISSING_MAX = 2
STATUS_RE = re.compile(r"^STATUS (\S+) links=(\S+)")
# A link ended on Twa (MIL-STD-188-141B A.5.5.3.5.2): ale-link reports UNLINKED with this why, then keys a courtesy
# TWAS (src/ale_link.h, twas_on_twa, on by default). The link's claim is kept for that frame (state "ending") and
# released when it is done, so the radio is not retuned under it; a TWAS that is not asked for within TWAS_WAIT_S
# releases the claim anyway (choice 6, 2026-12-01).
TWA_WHY = "no activity for Twa"
TWAS_WAIT_S = 10.0
AQC_UNDECLARED_RESOURCE = 15  # MIL-STD-188-141B Appendix A, Table A-XXXIX

CONNECT_S = 5.0               # ale-link's control socket must answer within this of its start
RESTART_S = 10.0              # after ale-link ends or fails to start, the next try
FEED_RESTART_S = 2.0          # after the receive feed ends (no packets for 2 s), the next try
HELD_WAIT_S = 10.0            # a message riding a link waits this long for ale-link's HELD
LAST_MAX = 20
# Each far frame's level over our noise floor, as ale-link's busy test compares them (docs/ale-link.md, "Listen before
# transmit and the floor"): a far station under busy_db reads clear, and our modem's HELD could key over it. status.ale
# rx_level, newest first, for the ALE leg's check (tools/ale_leg.py).
LEVEL_RE = re.compile(r"^LEVEL (\S+) over=(-?\d+(?:\.\d+)?) level=(-?\d+(?:\.\d+)?) floor=(-?\d+(?:\.\d+)?) "
                      r"busy_db=(\d+(?:\.\d+)?) blocks=(\d+) at=(\d+(?:\.\d+)?)$")
LEVEL_MAX = 40
LAG_FILE = "ale-rx-lag.json"  # live_110a.py cat --lag-file: the receive path's lag to ale-link (in the controller's dir)
LAG_FRESH_S = 3.0             # a lag file older than this is not read
START_UP_MAX_S = 5.0          # gale-key's start_up_s past this is not taken
LEADS_MAX = 40                # status.ale.key_leads: the ALE frames' PTT leads kept, newest first
# The called station's answer, phase by phase (docs/ale-link.md, "The answer's timing"): each a duration in ms from the
# stamp before it that was taken, on status.ale.last's called outcomes. tx: the call's decoded end to ale-link's TX;
# order: to the controller's order; gate: to the DUMMY LOAD attestation read back (a radio head); send: to draws-send's
# start (a radio head); ptt: to the Pi's PTT on (a radio head, the Pi's clock); play: to gale-key's player start, or
# on a radio head to the Pi's play start (draws-txwav's play_start, the Pi's clock);
# sum: the call's decoded end to the last of them; rx: the receive path's lag to ale-link, at least (the sender's clock).
ANSWER_KEYS = ("answer_tx_ms", "answer_order_ms", "answer_gate_ms", "answer_send_ms", "answer_ptt_ms",
               "answer_play_ms", "answer_sum_ms", "answer_rx_ms")


def utc_s(text):
    """gale-rx's and draws-txwav's UTC to the millisecond (YYYY-MM-DDTHH:MM:SS.mmmZ) as Unix seconds; None otherwise."""
    if not isinstance(text, str):
        return None
    try:
        return datetime.datetime.strptime(text, "%Y-%m-%dT%H:%M:%S.%fZ").replace(
            tzinfo=datetime.timezone.utc).timestamp()
    except ValueError:
        return None


def number(x):
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def listen_fields(m, end):
    """An RLSU_CLEAR line's fields (RLSU_CLEAR_RE match m): clear (the channel read clear to a later time), and until,
    quiet_since and quiet_end in ms after the call's end (Unix seconds end; absolute Unix seconds when None, and None
    where the line has none), max_dbfs (None: no block) and busy_dbfs."""
    def at(x):
        if x == "-":
            return None
        t = float(x)
        return round((t - end) * 1000.0, 1) if end is not None else t
    until = float(m.group(1))
    return {"clear": until > 0, "until_ms": at(m.group(1)) if until > 0 else None,
            "quiet_since_ms": at(m.group(2)), "quiet_end_ms": at(m.group(3)),
            "max_dbfs": None if m.group(4) == "-" else float(m.group(4)), "busy_dbfs": float(m.group(5)),
            "busy": None if m.group(6) is None else m.group(6) == "1",
            "final": m.group(7) == "1"}


def key_lead(rep=None, unit_times=None, what=None):
    """One key's PTT lead (docs/test-procedure.md, "The PTT lead"), or None when the key gave no PTT on or no audio
    start: {"at": PTT on (UTC, ms), "what", "ptt_on" and "audio_start" (Unix seconds), "lead_ms" (the audio's start
    less PTT on), "lead_set_ms" (the lead the keyer was set to wait; None: not told), "start_up_ms" (gale-key's player
    start-up to its sound card's start, taken into the audio's start; None: not read or not gale-key), "stamp"}.
    stamp: "ptt_up" when PTT on was stamped once the line was up; "before_ptt" when a radio head's draws-txwav
    stamped it before PTT was asked on (its tx line has no ptt_order), so the lead reads long by draws-ptt's run.
    A radio head (unit_times given): draws-txwav's ptt_on, play_start (the held player's first frame at the DAC) and
    lead_ms, on the Pi's clock. gale-key (rep): its ptt_on, its player's start (played_end less seconds) plus its
    start_up_s when read, and its lead_set_ms, on this host's clock."""
    ut = unit_times or {}
    su = None
    if ut:
        ptt, start = utc_s(ut.get("ptt_on")), utc_s(ut.get("play_start"))
        lead_set = number(ut.get("lead_set_ms"))
        stamp = "ptt_up" if ut.get("ptt_order") else "before_ptt"
    else:
        r = rep if isinstance(rep, dict) else {}
        ptt, lead_set, stamp = number(r.get("ptt_on")), number(r.get("lead_set_ms")), "ptt_up"
        end, secs = number(r.get("played_end")), number(r.get("seconds"))
        start = end - secs if end is not None and secs is not None else None
        su = number(r.get("start_up_s"))
        su = su if su is not None and 0 <= su <= START_UP_MAX_S else None
        if start is not None and su is not None:
            start += su
    if ptt is None or start is None:
        return None
    at = datetime.datetime.fromtimestamp(ptt, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
    return {"at": at, "what": what, "ptt_on": round(ptt, 4), "audio_start": round(start, 4),
            "lead_ms": round((start - ptt) * 1000.0, 1), "lead_set_ms": lead_set,
            "start_up_ms": None if su is None else round(su * 1000.0, 1), "stamp": stamp}


def answer_times(at, unit_times=None, rx_ms=None):
    """The called station's answer, phase by phase (ANSWER_KEYS), from at (on_tx's stamps: call_end, tx, order, and
    play, gale-key's player start) and a radio head's unit_times (order, gate_end, send_start, ptt_on, play_start: the
    held player's first frame at the DAC, or aplay's start). Each phase runs from the stamp before it that was taken;
    one not taken is None. Times are Unix seconds on this host's clock but the Pi's PTT on and play start."""
    ut = unit_times or {}
    stamps = (("call_end", number(at.get("call_end"))), ("tx", number(at.get("tx"))),
              ("order", utc_s(ut.get("order")) or number(at.get("order"))), ("gate", utc_s(ut.get("gate_end"))),
              ("send", utc_s(ut.get("send_start"))), ("ptt", utc_s(ut.get("ptt_on"))),
              ("play", number(at.get("play")) or utc_s(ut.get("play_start"))))
    out = dict.fromkeys(ANSWER_KEYS)
    prev = last = None
    for name, t in stamps:
        if t is None:
            continue
        if prev is not None:
            out[f"answer_{name}_ms"] = round((t - prev) * 1000.0, 1)
        prev = last = t
    end = stamps[0][1]
    if end is not None and last is not None and last != end:
        out["answer_sum_ms"] = round((last - end) * 1000.0, 1)
    out["answer_rx_ms"] = rx_ms
    return out


def address_of(table, local_dir):
    """The service's ALE address by the core's rule: the first address in its identity file (under
    the station's local/) that fully matches its call_pattern and is a valid ALE address. (address,
    None) or (None, why). The address is never logged to the journal."""
    k, svc = table["keying"], table["service"]
    rel = k.get("identity_file")
    if not rel or not local_dir or os.path.isabs(rel) or ".." in rel.split("/"):
        return None, f"service {svc} names no identity file under local/: it has no ALE address"
    try:
        with open(os.path.join(local_dir, rel), encoding="utf-8") as f:
            text = f.read(65536)
    except (OSError, UnicodeDecodeError):
        return None, f"service {svc}'s identity file cannot be read: it has no ALE address"
    try:
        call_re = re.compile(k["call_pattern"])
    except (re.error, TypeError):
        return None, f"service {svc}: its call_pattern does not compile"
    for ln in text.splitlines():
        for word in ln.split("#", 1)[0].replace(",", " ").split():
            w = word.upper()
            if matches_station(svc, call_re, w) and ADDR_RE.fullmatch(w):
                return w, None
    return None, f"service {svc}: no address in its identity file matches its call pattern"


class Proc:
    """One modem control socket and process. A standalone 2G feed can restart
    independently. In dual mode the RLSU feed also writes the 2G stdin pipe."""

    def __init__(self, service, address, link_argv, feed_argv, log_path):
        self.service, self.address = service, address
        self.link_argv, self.feed_argv, self.log_path = link_argv, feed_argv, log_path
        self.link = self.feed = self.sock = None
        self.stdin = subprocess.DEVNULL
        self.pass_fds = ()
        self.w = None
        self.buf = b""
        self.out = b""
        self.connect_by = 0.0
        self.feed_at = 0.0
        self.feed_ends = 0
        self.local_tx = False
        self.lag_path = None  # the feed's --lag-file

    def _log_fd(self):
        return os.open(self.log_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)

    def start(self, mono):
        if self.feed_argv is None:
            lf = self._log_fd()
            try:
                self.link = subprocess.Popen(self.link_argv, stdin=self.stdin, pass_fds=self.pass_fds,
                                             stdout=subprocess.DEVNULL, stderr=lf, start_new_session=True)
            finally:
                os.close(lf)
            self.connect_by = mono + CONNECT_S
            return
        r, self.w = os.pipe()
        lf = self._log_fd()
        try:
            self.link = subprocess.Popen(self.link_argv, stdin=r, stdout=subprocess.DEVNULL, stderr=lf,
                                         start_new_session=True)
        finally:
            os.close(r)
            os.close(lf)
        self.connect_by = mono + CONNECT_S
        self.start_feed(mono)

    def start_feed(self, mono):
        lf = self._log_fd()
        try:
            self.feed = subprocess.Popen(self.feed_argv, stdin=subprocess.DEVNULL, stdout=self.w, stderr=lf,
                                         start_new_session=True)
        except OSError:
            self.feed = None
            self.feed_at = mono + FEED_RESTART_S
        finally:
            os.close(lf)

    def poll(self, mono, port):
        """None while well; else why it is not (ale-link ended, or its socket did not answer)."""
        if self.link is None or self.link.poll() is not None:
            return f"ale-link ended (exit {self.link.returncode if self.link else '-'})"
        if self.feed is not None and self.feed.poll() is not None:
            self.feed_ends += 1
            self.feed = None
            self.feed_at = mono + FEED_RESTART_S
        if self.feed_argv is not None and self.feed is None and mono >= self.feed_at:
            self.start_feed(mono)
        if self.sock is None:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(0.2)
            try:
                s.connect(("127.0.0.1", port))
            except OSError:
                s.close()
                if mono > self.connect_by:
                    return "ale-link's control socket did not answer"
                return None
            s.setblocking(False)
            self.sock = s
        self.flush()
        return None

    def connected(self):
        return self.sock is not None

    def send(self, line):
        self.out += (line + "\n").encode()
        self.flush()

    def flush(self):
        while self.out and self.sock is not None:
            try:
                n = self.sock.send(self.out)
            except BlockingIOError:
                return
            except OSError:
                self.out = b""
                return
            self.out = self.out[n:]

    def lines(self):
        """What ale-link said since the last call; [] when nothing, None when its socket closed."""
        try:
            chunk = self.sock.recv(65536)
        except BlockingIOError:
            return []
        except OSError:
            return None
        if not chunk:
            return None
        self.buf += chunk
        out = []
        while b"\n" in self.buf:
            ln, self.buf = self.buf.split(b"\n", 1)
            out.append(ln.decode("utf-8", "replace").rstrip("\r"))
        return out

    def fileno(self):
        return self.sock.fileno() if self.sock is not None else None

    def stop(self):
        for p in (self.feed, self.link):
            if p is not None and p.poll() is None:
                try:
                    p.send_signal(signal.SIGTERM)
                except OSError:
                    pass
        for p in (self.feed, self.link):
            if p is not None:
                try:
                    p.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait(timeout=3)
        if self.sock is not None:
            self.sock.close()
            self.sock = None
        if self.w is not None:
            os.close(self.w)
            self.w = None


class Manager:
    """The controller's ALE link control: one claim for the radio gale-key keys. r is the
    gale_rx Runner; this reads its tables, claims and radio position and calls its claim, tune,
    release and log, from its loop alone (threads only ask gale-key)."""

    def __init__(self, r):
        self.r = r
        self.proc = None  # selected modem for this claim, including asynchronous key completions
        self.generation = None
        self.modems = {}
        self.calls = {}
        self.why = "not started"
        self.next_try = 0.0
        self.alts = {}     # frame number: the other reply's WAV, announced with a prepared RLSU reply (TX alt=)
        self.frames = {}   # frame number: {"claim", "file", "peer", "state"} while gale-key keys it
        # claim: an ALE frame that waits for the ARQ frame withdrawn for it (on_tx, arq_over): {"arq", "tx", "since"}
        self.after_arq = {}
        self.lqa_memory = {}  # (service, peer, channel): (monotonic time, directional measurements or failed)
        self.links = {}    # peer: {"role", "since", "rx", "tx", "claim"}
        self.last = []     # the last link outcomes, newest first
        self.levels = []   # ale-link's LEVEL lines: each far frame's level over our floor, newest first
        self.answer_keys = 0
        self.leads = []    # each keyed ALE frame's PTT lead (key_lead), newest first: status.ale.key_leads
        self.held = False  # ale-link answered HELD to our HOLD
        self.holding = False
        self.hold_proc = None
        self.local_tx_active = False
        self.called = {}  # peer: (the address its call was to, time.monotonic()), from ale-link's CALLED
        self.heard_mono = None  # the last line from ale-link (time.monotonic()), while a claim holds a link
        self.status_at = 0.0    # the next STATUS asked of ale-link while a claim holds a link
        self.missing = {}       # peer: STATUS replies running that did not list a linked claim's peer
        self.clock = time.monotonic  # the liveness bound's clock (the tests give their own)

    # -- settings
    def program(self):
        return (self.r.conf.get("ale-link") or "").strip()

    def default_generation(self):
        return "3g" if self.r.conf.get("ale-rlsu-addresses") else "2g"

    def generations(self):
        return (["3g"] if self.r.conf.get("ale-rlsu-addresses") else []) + (["2g"] if self.program() else [])

    def has_2g(self):
        return self.default_generation() == "2g" or bool(self.program())

    def select(self, generation):
        if self.modems:
            self.generation = generation
            self.proc = self.modems[generation]
            self.called = self.calls[generation]

    def rlsu(self):
        return (self.generation or self.default_generation()) == "3g"

    def channel_refusal(self, row, generation):
        if row.get("ale_" + generation, True) is not True:
            return f"{generation.upper()} ALE is disabled on this channel"
        return None

    def aqc_enabled(self, service):
        """Whether the station works the service with AQC-ALE: its table lists aqc-ale beside ale among its
        waveforms (a per-service option, docs/ale-aqc.md), and the station runs the 2G ale-link."""
        table = (getattr(self.r, "tables", None) or {}).get(service)
        waveforms = (table or {}).get("radio", {}).get("waveforms") or []
        return (self.has_2g()
                and ALE_WAVEFORM in waveforms and AQC_ALE_WAVEFORM in waveforms)

    def lqa_poll_enabled(self):
        return (self.has_2g()
                and self.r.conf.get("ale-lqa-poll") == "yes")

    def radio_tx(self, radio, active):
        """Report the controller's outstanding key order to each modem's level detector."""
        if self.r.unit() and radio != self.r.cat_radio():
            return
        self.local_tx_active = active
        self.sync_local_tx()

    def sync_local_tx(self):
        for proc in self.modems.values() or (self.proc,):
            if proc is not None and proc.connected() and self.local_tx_active != getattr(proc, "local_tx", False):
                proc.send("LOCAL-TX ON" if self.local_tx_active else "LOCAL-TX OFF")
                proc.local_tx = self.local_tx_active

    def port(self):
        return int(self.r.conf.get("ale-port") or 4790)

    def source(self):
        text = self.r.conf.get("ale-audio-source") or self.r.conf.get("audio-source") or ""
        if not text.startswith("rtp:") and self.r.unit():
            return self.r.unit_rtp_source()  # a radio head: the unit's own stream, from its rtp.env here
        return text if text.startswith("rtp:") else ""

    def outbox(self):
        if self.r.unit():
            return self.r.unit_spool()  # a radio head: the controller's own spool, no gale-key outbox
        o = self.r.host.get("outbox")
        return os.path.expanduser(o) if o else None

    def tx_dir(self):
        """Only 2G ALE may use the controller's private frame directory without an outbox."""
        return self.outbox() or os.path.join(self.r.pdir, "ale-tx")

    def radio(self):
        """(the radio name, None) for the radio ALE runs on, or (None, why)."""
        if not (self.program() or self.r.conf.get("ale-rlsu-addresses")):
            return None, "ale-link is not set in gale-rx.conf: this station makes no ALE link"
        name = self.r.cat_radio()
        row = (self.r.radios or {}).get(name)
        if self.r.unit():
            why = self.r.unit_ale_refusal()  # the held-open ssh connection, configured
            if why:
                return None, why
            if not row or not row.get("transmit"):
                return None, "the 857Draws unit's row does not transmit"
        elif not row or row.get("ptt") != "gale-key" or not row.get("transmit"):
            return None, "no radio this controller keys through gale-key"
        if not self.source():
            return None, "the radio has no RTP receive stream (audio-source or ale-audio-source rtp:GROUP:PORT)"
        if self.r.conf.get("ale-rlsu-addresses") and not self.outbox():
            return None, "no outbox in gale-key's host file"
        return name, None

    def service_refusal(self, svc):
        """None when service svc may run ALE on this station, else why (its table, its address)."""
        table = self.r.tables.get(svc)
        if table is None:
            return f"no table for service `{svc}`"
        if ALE_WAVEFORM not in (table["radio"].get("waveforms") or []):
            return f"service {svc} does not list ale among its waveforms (its table)"
        return address_of(table, self.r.local_dir())[1]

    def wanted(self):
        """(service, address) ale-link should run as now, or (None, why). A link claim's service
        first (it tunes the radio there), else the service of the channel the radio is on."""
        name, why = self.radio()
        if why:
            return None, why
        held = self.r.claims.get(name)
        svc = held["service"] if held and held.get("to") else (self.r.at or {}).get("service")
        if not svc:
            return None, "the radio is on no channel of a service"
        why = self.service_refusal(svc)
        if why:
            return None, why
        return (svc, address_of(self.r.tables[svc], self.r.local_dir())[0]), None

    # -- the loop
    def fds(self):
        return [p.fileno() for p in self.modems.values() if p.fileno() is not None]

    def handle(self, readable):
        for generation, proc in self.modems.items():
            if proc.fileno() not in readable:
                continue
            lines = proc.lines()
            if lines is None:
                self.fail_proc("ALE modem closed its control socket")
                return
            for line in lines:
                self.dispatch(generation, proc, line)

    def dispatch(self, generation, proc, line):
        # Modem-local peer names and frame numbers can coincide. Never let a
        # second modem complete, cancel or refresh the first modem's claim.
        held = self.r.claims.get(self.r.cat_radio())
        if held and held.get("to") and held.get("generation", self.default_generation()) != generation:
            m = TX_RE.match(line)
            if m:
                proc.send(f"TXFAIL {m[1]} radio claimed by another ALE generation")
                for path in (m[4], m[7]):
                    if path:
                        self.r.remove_spool(path)
            elif line.startswith("LINKED "):
                proc.send("RELEASE " + line.split()[1])
            return
        self.select(generation)
        self.heard_mono = self.clock()
        self.on_line(line)

    def poll(self, mono):
        want, why = self.wanted()
        busy = bool(self.frames) or bool(self.links) or any(c.get("ale") for c in self.r.claims.values())
        if self.proc is not None and (want is None or (self.proc.service, self.proc.address) != want) and not busy:
            self.stop("not wanted now: " + (why or "the radio's service changed"))
        if want is None:
            self.why = why
        elif self.proc is None and mono >= self.next_try:
            self.start(want, mono)
        for generation, proc in self.modems.items():
            bad = proc.poll(mono, self.modem_port(generation))
            if bad:
                self.fail_proc(bad)
                break
        self.sync_local_tx()
        self.claims(mono)
        arq = getattr(self.r, "arq", None)
        for c in list(self.r.claims.values()):  # the end key's BREAK over: its TWAS now
            if c.get("ale") == "moving":
                self.poll_follow_on(c, mono)
            if c.get("arq_break") is not None and (arq is None or arq.break_over(c, mono)):
                self.release(c, c.pop("arq_break"))
        self.endings(mono)
        self.liveness(mono)
        if self.proc is not None and self.proc.connected():
            held = {c["claim"] for c in self.r.claims.values()}
            for peer, l in self.links.items():  # a link whose claim has ended: ended too
                if l["claim"] not in held and not l.get("released") and not l.get("broadcast"):
                    l["released"] = True
                    self.proc.send(f"RELEASE {peer}")
                    self.r.log("ale-release", why="its claim has ended")

    def link_claims(self):
        """The claims held for a link now: each one's lifetime is the link's (LINK_STATES), never its hold_s."""
        return [c for c in self.r.claims.values() if c.get("to") and c.get("ale") in LINK_STATES]

    def holds_link(self, c):
        """True when claim c holds a link: 141B ends it, or the liveness bound, never its age (gale_rx's hold_s)."""
        return bool(c.get("to")) and c.get("ale") in LINK_STATES

    def liveness(self, mono):
        """The bound on a stuck link (LINK_STATES): while a claim holds one, STATUS every STATUS_EVERY_S, and with no
        line from ale-link for SILENT_MAX_S, ale-link is stopped (every such claim released) and started again."""
        if self.proc is None or not self.proc.connected() or not self.link_claims():
            self.heard_mono = None
            self.missing.clear()
            return
        if self.heard_mono is None:
            self.heard_mono, self.status_at = mono, mono
        if mono - self.heard_mono > SILENT_MAX_S:
            self.fail_proc(f"ale-link sent no state report for {SILENT_MAX_S:g} s (3 Twa) while a link was held")
            return
        if mono >= self.status_at:
            self.status_at = mono + STATUS_EVERY_S
            self.proc.send("STATUS")

    def on_status(self, ln):
        """ale-link's STATUS: a linked (or releasing) claim whose peer it does not list, STATUS_MISSING_MAX replies
        running, ends (ale-link holds no such link: it reports UNLINKED when a link ends, so this is a lost end). Lines are in ale-link's order, so a reply follows every UNLINKED before it."""
        m = STATUS_RE.match(ln)
        if not m:
            return
        if self.holding and not self.held:
            wait = re.search(r" hold-asked wait=(tx|audio|busy|frame-or-handshake)$", ln)
            if wait:
                self.r.log("ale-hold-wait", why=wait[1])
        peers = set() if m.group(2) == "-" else {x.split("(", 1)[0] for x in m.group(2).split(",")}
        for c in self.link_claims():
            peer = c["to"]
            if c.get("ale") not in ("linked", "moving", "releasing") or peer in peers or peers.intersection(self.claim_linked(c)):
                self.missing.pop(peer, None)
                continue
            self.missing[peer] = self.missing.get(peer, 0) + 1
            if self.missing[peer] >= STATUS_MISSING_MAX:
                self.missing.pop(peer, None)
                self.r.log("ale-link-gone", ok=False, kind=c["kind"], why="ale-link's STATUS lists no such link")
                self.on_ended("FAILED", peer, "ale-link's STATUS lists no such link")

    def modem_port(self, generation):
        if generation == "2g" and self.r.conf.get("ale-rlsu-addresses"):
            base = self.port()
            return int(self.r.conf.get("ale-2g-port") or (base + 10000 if base <= 55535 else base - 10000))
        return self.port()

    def start(self, want, mono):
        pipe = None
        if len(self.generations()) == 2:
            try:
                port = self.modem_port("2g")
                if not 1 <= port <= 65535 or port == self.port():
                    raise ValueError
            except ValueError:
                self.fail_start("ale-2g-port must be a distinct TCP port", mono)
                return
            # C.5.2 ListenForCalls: the RLSU capture writes identical PCM to
            # ale-link. Only the children keep their respective pipe ends.
            try:
                pipe = os.pipe()
            except OSError as e:
                self.fail_start(f"cannot share ALE receive audio ({e.strerror})", mono)
                return
        try:
            for generation in self.generations():
                if not self.start_modem(want, mono, generation, pipe):
                    self.stop(self.why, ok=False)
                    return
            self.select(self.default_generation())
        finally:
            for fd in pipe or ():
                os.close(fd)

    def start_modem(self, want, mono, generation, pipe):
        svc, addr = want
        src = self.source()[4:].split(":")
        lag = os.path.join(self.r.pdir, LAG_FILE)
        iface = ["--iface", src[2]] if len(src) > 2 and src[2] else []
        feed = None
        if generation == "2g":
            link = [self.program(), "--self", addr, "--control", f"127.0.0.1:{self.modem_port(generation)}",
                    "--tx-dir", self.tx_dir(), "--rate", "48000"]
            if self.aqc_enabled(svc):
                link.extend(("--aqc-resource", str(AQC_UNDECLARED_RESOURCE)))
            if self.lqa_poll_enabled():
                link.append("--lqa-poll")
            if not pipe:
                feed = [sys.executable, "-I", os.path.join(HERE, "live_110a.py"), "cat", "--group", src[0],
                        "--port", src[1], "--lag-file", lag] + iface
        else:
            conf = self.r.conf
            link = [sys.executable, "-I", os.path.join(HERE, "ale_rlsu.py"), "--self", addr,
                    "--port", str(self.port()), "--tx-dir", self.outbox(), "--addresses", conf["ale-rlsu-addresses"],
                    "--generator", conf["ale-rlsu-generator"], "--decoder", conf["ale-rlsu-decoder"],
                    "--group", src[0], "--rtp-port", src[1],
                    "--clock-file", os.path.join(self.r.pdir, "ale-rlsu-clock.json"),
                    "--channel", conf["ale-rlsu-channel"], "--busy-dbfs", conf["ale-rlsu-busy-dbfs"],
                    "--order-lead-ms", conf["ale-rlsu-order-lead-ms"], "--prepare-reply"]
            # Every reply is prepared: ordered at once and keyed at its time (920 ms after the call's end) whatever the
            # traffic listen reads. gale-key holds it at its PTT (rlsu_gate); a radio head holds it at draws-txwav's go?
            # (gale_rx unit_rlsu_release).
            link.extend(iface)
            if conf.get("live-socket") and getattr(self.r, "metadata", None):
                link.extend(("--metadata-socket", conf["live-socket"], "--radio", self.r.cat_radio()))
            if pipe:
                link.extend(("--copy-fd", str(pipe[1]), "--lag-file", lag))
        self.proc = Proc(svc, addr, link, feed, os.path.join(self.r.pdir, "ale-link.log"))
        if pipe:
            if generation == "3g":
                self.proc.pass_fds = (pipe[1],)
            else:
                self.proc.stdin = pipe[0]
        self.modems[generation] = self.proc
        self.calls[generation] = {}
        self.proc.lag_path = lag
        try:
            if not self.outbox():
                os.makedirs(self.tx_dir(), mode=0o700, exist_ok=True)
            self.proc.start(mono)
        except OSError as e:
            self.fail_start(f"ale-link could not start ({e.strerror})", mono)
            return
        self.why = ""
        self.r.log("ale-link-start", ok=True, service=svc, generation=generation)
        return True

    def fail_start(self, why, mono):
        self.why = why
        self.next_try = mono + RESTART_S
        self.r.log("ale-link-ended", ok=False, why=why)

    def fail_proc(self, why):
        self.stop(why, ok=False)
        self.next_try = time.monotonic() + RESTART_S

    def stop(self, why, ok=True):
        """ale-link stops: every frame not answered is not keyed, every link ends at this end, and
        every claim held for one is released."""
        self.unhold("modem-stop")
        if self.proc is not None:
            for proc in self.modems.values() or (self.proc,):
                proc.stop()
            self.generation = None
            self.modems.clear()
            self.calls.clear()
            self.called = {}
            self.proc = None
            self.r.log("ale-link-stop", ok=ok, why=why)
        self.why = why
        self.frames.clear()
        self.alts.clear()
        self.after_arq.clear()
        self.links.clear()
        self.missing.clear()
        self.heard_mono = None
        for c in list(self.r.claims.values()) + [e for e in self.r.line if e.get("to")]:
            if c.get("ale"):
                self.cancel_unkeyed(c)
                if c.get("send"):
                    c.update(ale="ending", release_pending=True)
                    continue
                self.note(c, "failed", f"ale-link stopped: {why}")
                self.r.release(c, "ALE: ale-link stopped")

    def stop_all(self):
        self.stop("the station controller stopped")

    # -- claims: a link asked for (claim with `to`), its set-up and its release
    def claim_refusal(self, svc, kind, to):
        """None when a claim with `to` may be taken, else why (the claim's refusal)."""
        if kind not in ("operator", "automatic"):
            return "a claim with to is an operator or automatic claim: it keys ALE frames"
        if self.r.unit() and kind != "operator":
            return (f"no automatic ALE call to {to} from the 857Draws unit: only the operator places a call "
                    "there (Alex, 2026-12-01)")
        if not call_kind(to):
            return "to must be an individual ALE address, group, AllCall or AnyCall"
        why = self.radio()[1] or self.service_refusal(svc)
        if why:
            return f"no ALE link to {to}: {why}"
        if kind == "automatic" and not self.outbox():
            return "only an operator may place an ALE call without an outbox"
        if kind == "automatic" and self.link_mode(svc) is None:
            return (f"no standing grant for service {svc} that covers a call: an automatic claim keys under one, "
                    f"and the {ANSWER_MODE} grant covers only the answer to a call")
        return None

    def link_mode(self, svc):
        """The standing mode an automatic link claim's frames key under: the first granted mode of
        svc other than ale (Alex, 2026-11-30: ale covers the answer to a call alone), or None."""
        modes = sorted(m for m in self.r.grants.get(svc, ()) if m not in (ANSWER_MODE, ALE_FOLLOW_ON_MODE))
        return modes[0] if modes else None

    def claims(self, mono):
        name = self.radio()[0]
        c = self.r.claims.get(name) if name else None
        if c is None or not c.get("to") or not c.get("caller"):
            return
        self.select(c.get("generation", self.default_generation()))
        state = c.get("ale")
        if state is None:
            self.set_up(c)
        elif state == "tuner":
            if not self.r.tuner_busy():
                c["ale"] = "start"
        if c.get("ale") == "start" and self.proc is not None and self.proc.connected() \
                and self.proc.service == c["service"]:
            if c.get("call") == "anycall" and len(self.proc.address) > 6:
                self.note(c, "failed", "AnyCall caller exceeds two ALE words")
                self.r.release(c, "ALE: AnyCall caller exceeds two ALE words")
                return
            c["ale"] = "linking"
            c["scan_call_ms"] = self.scan_call_ms(c["service"])
            verb = "POLL" if c.get("lqa_poll") else "LINK"
            command = f"{verb} {c['to']}"
            if c["scan_call_ms"]:
                command += f" SCAN {c['scan_call_ms']:.0f}"
            if c.get("amd"):
                # 141B A.5.5.3, Figure A-29: ale-link puts AMD in the message section before TIS.
                command += " AMD " + c["amd"]
            elif verb == "LINK" and not c.get("call") and not self.rlsu() and self.aqc_enabled(c["service"]):
                command += f" AQC {AQC_UNDECLARED_RESOURCE}"
            self.proc.send(command)
            self.r.log("ale-link-asked", kind=c["kind"], service=c["service"], channel=c["ale_channel"],
                       scan_call_ms=c["scan_call_ms"])
        if c.get("ale") == "start" and mono - c["since_mono"] > CONNECT_S + RESTART_S + 5:
            self.note(c, "failed", self.why or "ale-link did not start")
            self.r.release(c, "ALE: " + (self.why or "ale-link did not start"))

    def endings(self, mono):
        """A claim kept for its courtesy TWAS after a Twa end (on_ended): released once that frame is done
        (order_done), or here when none came within TWAS_WAIT_S. A frame under way waits for its key's end."""
        for c in list(self.r.claims.values()):
            if (c.get("ale") == "ending" and not c.get("send") and not c.get("keyed")
                    and mono > c.get("ending_until", 0.0)):
                self.r.release(c, c.get("ending_why") or "ALE: unlinked")

    def scan_call_ms(self, svc):
        """The scanning call a call in service svc opens with (Tsc, ms; 0: single channel): from the service's
        scan plan, which is its network's scan set (tools/scan_set.py scan_call_ms)."""
        table = self.r.tables.get(svc)
        if scan_set is None or table is None or not self.r.local_dir():
            return 0
        ms, _ = scan_set.scan_call_ms(table, os.path.dirname(self.r.local_dir()))
        return ms

    def remember_lqa(self, c, pair, kind="call"):
        if not c.get("ale_channel") or self.rlsu():
            return
        key = (c["service"], c["to"], c["ale_channel"])
        if pair is not None:
            if getattr(self.r, "metadata", None):
                self.r.metadata.lqa(*key, pair, kind)
            if any(None in direction for direction in pair):
                return  # Only complete bilateral reports participate in channel ranking.
        self.lqa_memory.pop(key, None)
        self.lqa_memory[key] = (self.clock(), pair)
        if len(self.lqa_memory) > LQA_MEMORY_MAX:
            del self.lqa_memory[next(iter(self.lqa_memory))]

    def remember_link_quality(self, c, rx, tx, kind="call"):
        measures = []
        for value in (rx, tx):
            match = re.fullmatch(r"(\d{1,2})/(\d{1,2})", value or "")
            if not match:
                measures.append((None, None))
                continue
            # Table A-XIII's no-measurement sentinel is per field.
            measures.append(tuple(n if n < 31 else None for n in map(int, match.groups())))
        if any(direction != (None, None) for direction in measures):
            self.remember_lqa(c, tuple(measures), kind)

    def lqa_max_age(self):
        try:
            age = float(self.r.conf.get("ale-lqa-max-age-s") or 0)
        except ValueError:
            return 0.0
        return age if math.isfinite(age) and age > 0 and self.has_2g() else 0.0

    def lqa_channel(self, c, table):
        age = self.lqa_max_age()
        if not age or c.get("generation", self.default_generation()) != "2g":
            return None
        now = self.clock()
        ranked = []
        for (service, peer, label), (stamp, pair) in self.lqa_memory.items():
            if (service, peer) != (c["service"], c["to"]) or pair is None or now - stamp > age:
                continue
            (rx_ber, rx_sinad), (tx_ber, tx_sinad) = pair
            # 141B A.5.4.5.1: weigh both directions, then prefer balance.
            score = (rx_ber + tx_ber, max(rx_ber, tx_ber),
                     -(rx_sinad + tx_sinad), -min(rx_sinad, tx_sinad))
            ranked.append((score, -stamp, label))
        for _, _, label in sorted(ranked):
            row, why = self.r.channel_of(c["service"], label)
            if (why is None and not self.channel_refusal(row, "2g") and self.r.pick_radio(row)[0] == c["radio"]
                    and not self.r.table_refusal(table, row, self.control(c))):
                return label
        return None

    def set_up(self, c):
        """A link claim is granted: the channel (the one it names, else the service's send channel),
        tuned and read back as a send's (send sequence steps 1 and 3 to 5); then ale-link."""
        svc = c["service"]
        table = self.r.tables.get(svc)
        label = c.get("channel") or (not c.get("call") and self.lqa_channel(c, table)) or self.r.send_channel(svc)
        row, why = self.r.channel_of(svc, label) if label else (None, f"no channel for service {svc}")
        if why is None:
            why = self.channel_refusal(row, c.get("generation", self.default_generation()))
        if why is None:
            why = self.r.table_refusal(table, row, self.control(c))
        if why is None and c.get("follow_on_role") and not self.follow_on_candidates(c, label):
            why = "no eligible follow-on traffic channel"
        if why is None:
            why = self.r.claim_tune(c, row)
        if why:
            self.note(c, "failed", why)
            self.r.release(c, "ALE: " + why)
            return
        c["ale_channel"] = row["label"]
        c["ale"] = "tuner"
        if not self.r.tuner_busy():
            c["ale"] = "start"

    def release(self, c, why, break_first=False):
        """End the claim's link: RELEASE (ale-link keys a TWAS under the claim); the claim ends at
        UNLINKED. A claim not yet linking ends at once. break_first (the end key, r, at the station that called):
        with a 5066 physical link made on the link, its PHYSICAL LINK BREAK, reason 1, goes first, and the RELEASE
        waits for its CONFIRM or one link wait (tools/arq_ctl.py break_first, break_over; issue #90)."""
        if c.get("generation") in self.modems:
            self.select(c["generation"])
        if c.get("arq_break") is not None:
            return False  # the BREAK is under way: the RELEASE follows it (poll)
        arq = getattr(self.r, "arq", None)
        if break_first and c.get("ale") == "linked" and self.proc is not None and arq is not None \
                and arq.break_first(c):
            c["arq_break"] = why
            self.r.log("ale-release-after-break", kind=c["kind"], why=why)
            return False
        if c.get("ale") in ("linking", "linked", "moving") and self.proc is not None:
            c["ale"] = "releasing"
            for peer in self.claim_linked(c) or [c["to"]]:
                self.proc.send(f"RELEASE {peer}")
            self.r.log("ale-release", kind=c["kind"], why=why)
            return False
        if c.get("ale") != "releasing":
            self.r.release(c, why)
            return True
        return False

    def control(self, c, *, state=None):
        """The control and standing mode a claim's frames key under: an operator's claim, local; an
        automatic link claim, its service's first granted mode other than ale; the answer claim,
        ale, which covers the answer and termination of that link."""
        if state == "channel-reply":
            return {"control": "automatic", "standing": ALE_FOLLOW_ON_MODE}
        if c["kind"] == "operator":
            return {"control": "local", "standing": None}
        if c.get("owner") == "ale":
            return {"control": "automatic", "standing": ANSWER_MODE}
        return {"control": "automatic", "standing": self.link_mode(c["service"])}

    def note(self, c, result, why):
        """One outcome in status.ale.last, newest first. role: caller for a claim with to (a call this
        station placed), called for the answer claim; at: when (the kiosk shows both). A call this station
        placed that linked carries, on this and every later outcome, where the response started after the
        call's end (reply_ms), Twr (twr_ms), the most it can read early (reply_early_ms; None: not bounded) and
        the terms not in it (reply_unmeasured), as ale-link
        reported them on LINKED (docs/ale-link.md, "The reply's start")."""
        e = {"claim": c["claim"], "to": c.get("to"), "service": c["service"], "channel": c.get("ale_channel"),
             "role": "called" if c.get("owner") == "ale" else "caller", "result": result, "why": why,
             "at": self.r.now_text()}
        if c.get("slotted"):
            e.update(call=c["slotted"]["call"], slot=c["slotted"]["slot"], addresses=c["slotted"]["addresses"],
                     in_slot=c.get("in_slot"))
        if c.get("call"):
            e["call"] = c["call"]
        if "generation" in c:
            e["generation"] = c["generation"]
        if c.get("ale_protocol"):
            e["protocol"] = c["ale_protocol"]
            e["reply_ms"] = c.get("ale_rlsu_reply_ms")
        if "ale_aqc_resource" in c:
            e["aqc_resource"] = c["ale_aqc_resource"]
        if e["role"] == "caller" and c.get("ale_reply"):
            e.update(c["ale_reply"])
        if e["role"] == "caller" and c.get("scan_call_ms") is not None:
            e["scan_call_ms"] = c["scan_call_ms"]  # the call's scanning call, Tsc (0: single channel)
        if e["role"] == "called" and c.get("unit_times"):
            e["unit_times"] = c["unit_times"]  # a radio head's answer frame: its phase times (T3's order to air)
        if e["role"] == "called" and c.get("answer_at") is not None:
            e.update(self.answer_view(c))
        self.last.insert(0, e)
        del self.last[LAST_MAX:]

    def answer_view(self, c):
        """The answer claim's answer, phase by phase (answer_times), with the receive path's lag to ale-link over a
        window reaching back to the call's decoded end. Kept on the claim once its frame's key is over."""
        if c.get("answer_ms") is not None:
            return c["answer_ms"]
        at = c["answer_at"]
        lag = self.rx_lag(at.get("call_end"))
        out = answer_times(at, c.get("unit_times"), lag[0] if lag else None)
        if at.get("done"):
            c["answer_ms"] = out
        return out

    def rx_lag(self, since):
        """(the receive path's least lag to ale-link, in ms, over a window that reaches back to `since`; whether its
        sender is on this host, so that both clocks are one), from the feed's lag file (live_110a.py Lag). None when the
        file is not there, is older than LAG_FRESH_S, does not reach back to `since`, or reads below 0."""
        path = getattr(self.proc, "lag_path", None) if self.proc is not None else None
        if not path or number(since) is None:
            return None
        try:
            with open(path, encoding="utf-8") as f:
                rec = json.load(f)
        except (OSError, ValueError):
            return None
        if not isinstance(rec, dict):
            return None
        at, first, low = number(rec.get("at")), number(rec.get("since")), number(rec.get("min_ms"))
        if at is None or first is None or low is None or time.time() - at > LAG_FRESH_S or first > since or low < 0:
            return None
        return round(float(low), 1), rec.get("same_host") is True

    def note_refused_answer(self, c, peer, why):
        """A call to this station it did not answer (no ale grant, or any other refusal of the answer):
        result refused, role called, with why, so the kiosk shows the call it did not answer."""
        self.last.insert(0, {"claim": c["claim"] if c is not None else None, "to": peer,
                             "service": self.proc.service if self.proc else None, "channel": None, "role": "called",
                             "result": "refused", "why": why, "at": self.r.now_text()})
        del self.last[LAST_MAX:]

    # -- what ale-link says
    def on_line(self, ln):
        m = TX_RE.match(ln)
        if m:
            if m.group(7):
                self.alts[m.group(1)] = m.group(7)
            self.on_tx(m.group(1), m.group(2), m.group(3), m.group(4), ms=int(m.group(5)),
                       at=float(m.group(6)) if m.group(6) else None)
            return
        parts = ln.split(" ", 2)
        word = parts[0]
        peer = parts[1] if len(parts) > 1 else ""
        rest = parts[2] if len(parts) > 2 else ""
        if word == "LINKED":
            self.on_linked(peer, rest)
        elif word == "CHANNEL_OFFER":
            self.on_channel_offer(peer, rest)
        elif word == "CHANNEL_RESULT":
            self.on_channel_result(peer, rest)
        elif word == "POLLED":
            self.on_polled(peer, rest)
        elif word in ("FAILED", "UNLINKED"):
            self.on_ended(word, peer, rest)
        elif word == "SILENT" and rest == "anycall":
            self.note(dict(claim=None, owner="ale", to=peer, call="anycall", service=self.proc.service),
                      "silent", "AnyCall response exceeds five address words")
        elif word == "CALLED":
            m = CALLED_RE.match(ln)
            if m:
                self.called[m.group(1)] = (m.group(2), time.monotonic(), float(m.group(3)) if m.group(3) else None,
                                           time.time())
            self.r.log("ale-called", ok=True, service=self.proc.service if self.proc else None)
        elif word == "RLSU_CLEAR" and self.rlsu():
            frame = self.frames.get(peer)
            m = RLSU_CLEAR_RE.match(rest)
            if frame and frame.get("rlsu_latest") and m:
                was = frame.get("rlsu_listen")
                frame["rlsu_listen"] = listen = listen_fields(m, frame.get("rlsu_end"))
                if was is None or was["clear"] != listen["clear"]:
                    self.r.log("ale-rlsu-listen", frame=peer, **listen)
        elif word == "HELD":
            self.held = self.holding and self.proc is self.hold_proc
        elif word == "STATUS":
            self.on_status(ln)
        elif word == "LEVEL":
            m = LEVEL_RE.match(ln)
            if m:
                self.levels.insert(0, {"from": m.group(1), "over_db": float(m.group(2)), "level_db": float(m.group(3)),
                                       "floor_db": float(m.group(4)), "busy_db": float(m.group(5)),
                                       "blocks": int(m.group(6)), "at": float(m.group(7))})
                del self.levels[LEVEL_MAX:]
                if getattr(self.r, "metadata", None):
                    level = self.levels[0]
                    at = self.r.at or {}
                    service = self.proc.service if self.proc else at.get("service")
                    # ale-link accumulates squared signed 16-bit samples in 100 ms blocks.
                    self.r.metadata.heard(dict(mode="RLSU" if self.rlsu() else "ALE",
                                               input_level_dbfs=level["level_db"] - 90.309,
                                               floor_dbfs=level["floor_db"] - 90.309,
                                               carrier_sample_utc=level["at"] - level["blocks"] * 0.1,
                                               no_carrier_sample_utc=level["at"]), True,
                                          service, at.get("channel") if at.get("service") == service else None,
                                          self.r.tuned[0] if self.r.tuned else None)
        elif word == "ERROR":
            self.r.log("ale-link-error", ok=False, why=ln[6:200])

    def claim_for(self, peer):
        name = self.radio()[0]
        c = self.r.claims.get(name) if name else None
        if c is not None and c.get("ale") and (c.get("to") == peer or
                (c.get("call") and peer in self.claim_linked(c))):
            return c
        return None

    def on_tx(self, n, state, peer, path, ms=None, at=None):
        slotted = None
        if peer.startswith("slotted/"):
            # The modem issues this only when take_tx reaches the selected slot.
            match = re.fullmatch(r"slotted/([A-Z0-9]{1,15})/(group|anycall)/([0-9]{1,2})/([01])/([A-Z0-9@?,]+)/([0-9.]+)", peer)
            if (not match or not re.fullmatch(r"\d+\.\d+", match[6]) or state != "responding"
                    or self.rlsu() or not ms):
                self.refuse_frame(n, None, state, peer, path, "invalid slotted response")
                return
            peer = match[1]
            slotted = dict(to=self.proc.address, peer=peer, call=match[2], slot=int(match[3]),
                           lqa=match[4] == "1", addresses=match[5], end=float(match[6]))
            if not ale_slot_fits(slotted, time.time(), ms / 1000) or self.claim_for(peer):
                self.refuse_frame(n, None, state, peer, path, "invalid or missed ALE response slot")
                return
        why, c = None, self.claim_for(peer)
        if c is None and state == "responding":
            c, why = self.answer_claim(peer)
            if slotted and c:
                c["slotted"] = slotted
        elif c is None:
            why = f"no claim of this controller asks for a link to {peer}"
        if why is None and c.get("owner") == "ale" and state != "channel-reply":
            why = self.answer_refusal(c, state, peer)
        follow_on = state in ("channel-offer", "channel-reply")
        transaction = c.get("follow_on") if c is not None and follow_on and c.get("ale") == "moving" else None
        if why is None and follow_on and (not transaction or transaction.get("frame") != state):
            why = "no authorized follow-on transaction for this frame"
        if why is None and state == "channel-reply" and (
                c.get("owner") != "ale" or ALE_FOLLOW_ON_MODE not in self.r.grants.get(c["service"], ())):
            why = "no standing grant for the follow-on reply"
        if why is None and not follow_on and self.arq_first(c):
            # ALE link frames first (docs/station-controller.md, "ALE frames before a held ARQ frame"): the ARQ
            # frame the PTT owner holds under the claim, not yet on the air, is withdrawn, and this frame waits
            # only for the owner's answer to it (arq_over). Its other checks are made now and again then.
            why = self.frame_refusal(c, path, arq_held_ok=True)
            if why is None:
                withdraw = getattr(self.r, "arq_withdraw", None)
                arq = withdraw(c) if callable(withdraw) else None
                if arq is not None:
                    self.after_arq[c["claim"]] = {"arq": arq, "tx": (n, state, peer, path, ms, at),
                                                  "since": time.monotonic()}
                    self.r.log("ale-frame-waits", kind=c["kind"], state=state, channel=c.get("ale_channel"),
                               why="the ARQ frame held under the claim, not on the air, is withdrawn for it")
                    return
        if why is None:
            why = self.frame_refusal(c, path, state=state) if follow_on else self.frame_refusal(c, path)
        if why:
            self.refuse_frame(n, c, state, peer, path, why)
            return
        if transaction is not None:
            transaction.pop("frame")
        self.order_frame(n, c, state, peer, path, ms, at)

    def arq_first(self, c):
        """True when c is keyed only by an ARQ frame its PTT owner holds and has not put on the air (arq_held), and
        no ALE frame waits on it yet: an ALE frame then goes first."""
        return bool(c is not None and c.get("keyed") and c.get("arq_held") is not None
                    and c.get("claim") not in self.after_arq)

    def arq_over(self, arq, keyed):
        """The PTT owner's answer to ARQ frame arq (gale_rx arq_key_done, after the claim's key off): the ALE frame
        that waits on it is ordered now, its checks made again, or refused when the ARQ frame went on the air before
        its withdrawal took (two frames are never on the air at once) or its claim ended meanwhile."""
        for cid, w in list(self.after_arq.items()):
            if w["arq"] != arq:
                continue
            del self.after_arq[cid]
            n, state, peer, path, ms, at = w["tx"]
            c = self.r.claim_by_id(cid)
            if keyed:
                why = "the radio is keyed under the claim: the ARQ frame was on the air before its withdrawal took"
            elif c is None or self.claim_for(peer) is not c:
                why = "the claim ended while the frame waited for the ARQ frame's withdrawal"
            else:
                why = self.answer_refusal(c, state, peer) if state == "terminating" and c.get("owner") == "ale" else None
                why = why or self.frame_refusal(c, path)
            self.r.log("ale-frame-waited", ok=why is None, state=state,
                       wait_ms=round((time.monotonic() - w["since"]) * 1000.0, 1))
            if why:
                self.refuse_frame(n, c, state, peer, path, why)
            else:
                self.order_frame(n, c, state, peer, path, ms, at)

    def refuse_frame(self, n, c, state, peer, path, why):
        self.proc.send(f"TXFAIL {n} {why}")
        self.r.log("ale-frame-refused", ok=False, why=why, state=state)
        if state == "responding" and (c is None or c.get("owner") == "ale"):
            self.note_refused_answer(c, peer, why)
        self.r.remove_spool(path)
        if n in self.alts:
            self.r.remove_spool(self.alts.pop(n))
        if c is not None and c.get("ale") == "answering":
            self.r.release(c, "ALE: the answer was not keyed")

    def order_frame(self, n, c, state, peer, path, ms, at):
        """The frame passed every check: ordered from the PTT owner under claim c."""
        digest = self.r.sha256_of(path)
        ctl = self.control(c, state=state) if state == "channel-reply" else self.control(c)
        order = {"cmd": "key", "kind": "air", "wav": path, "wav_sha256": digest, "service": c["service"],
                 "channel": c["ale_channel"], "control": ctl["control"], "final": False, "claim": c["claim"]}
        if ctl["standing"]:
            order["standing"] = ctl["standing"]
        if ctl["standing"] == ANSWER_MODE:
            order["ale_answer"] = {"to": self.proc.address, "peer": peer}
            if state == "responding" and c.get("slotted"):
                order["ale_answer"] = c["slotted"]
        elif ctl["standing"] == ALE_FOLLOW_ON_MODE:
            order["ale_follow_on"] = {"to": self.proc.address, "peer": peer}
        self.frames[n] = {"claim": c["claim"], "file": path, "peer": peer, "state": state, "ms": ms}
        if state == "responding" and self.rlsu():
            got = self.called.get(peer) or ()
            end = got[2] if len(got) > 2 else None
            if end is None:
                self.frames.pop(n, None)
                self.refuse_frame(n, c, state, peer, path, "RLSU reply has no call end time")
                return
            order["rlsu_reply"] = {"frame": n, "target": end + 0.920, "latest": end + 1.012}
            self.frames[n].update(rlsu_latest=order["rlsu_reply"]["latest"], rlsu_end=end,
                                  rlsu_target=order["rlsu_reply"]["target"])
            alt = self.alts.get(n)
            digest_alt = self.r.sha256_of(alt) if alt and not self.r.unit() else None
            if digest_alt:
                # The reply the listen selects when it reads busy: bound by its own sha256, released at the go.
                order["rlsu_reply"]["alt"] = {"wav": alt, "wav_sha256": digest_alt}
                self.frames[n]["alt"] = alt
        if state == "responding" and c.get("owner") == "ale":
            # The answer's stamps (docs/ale-link.md, "The answer's timing"): the call's end as ale-link decoded it, its
            # TX, and the order, each on this host's wall clock.
            got = self.called.get(peer) or ()
            c["answer_at"] = {"call_end": got[2] if len(got) > 2 else None, "tx": at, "order": time.time()}
            if c.get("slotted"):
                c["answer_at"]["call_end"] = c["slotted"]["end"]
        self.key(c, True)
        if getattr(self.r, "metadata", None):
            self.r.metadata.start(("ale", n), "RLSU" if self.rlsu() else "ALE", c["service"], path,
                                  observe=True, claim=c["claim"], channel=c["ale_channel"])
        self.r.log("ale-frame-ordered", kind=c["kind"], state=state, channel=c["ale_channel"])
        if self.r.unit():
            self.r.unit_ale_order(n, c, order)  # draws-send under the controller's gates, or refused
            return
        threading.Thread(target=self.r.ask_thread, args=("ale", n, order, self.r.order_timeout()), daemon=True).start()

    def rlsu_ready(self, n, claim):
        """A prepared RLSU reply's go at its PTT: True while frame n under claim is ordered, the claim and the ale grant
        hold and its latest start has not passed. False waits for the verdict, None refuses. §C.5.2.4.2.3 has
        the responder listen about 800 ms "to determine occupancy" and then key its response at §C.5.2.4.2.10.2's
        time, and Table C-XXXII sends it on FinishedListening with no branch that withholds it; listen before transmit
        (§C.5.2.4.2.1) binds a scanning call or a sound. The first go logs what the listen read (ale-rlsu-ready)."""
        frame = self.frames.get(n)
        if frame is None or frame["claim"] != claim or not frame.get("rlsu_latest"):
            return None
        c = self.r.claim_by_id(claim)
        if (c is None or c.get("release_after_key") is not None or
                ANSWER_MODE not in self.r.grants.get(c["service"], ()) or
                time.time() >= frame["rlsu_latest"]):
            return None
        listen = frame.get("rlsu_listen") or {}
        # A radio head can have an announced alternative without binding it to the order.
        # Only the endpoint can finalize a vacant listen, even when it received no blocks.
        if n in self.alts or frame.get("alt"):
            if not listen.get("final"):
                return False if time.time() < frame["rlsu_target"] else None
            if listen.get("busy") and not frame.get("alt"):
                return None
        if not frame.get("rlsu_ready_logged"):
            frame["rlsu_ready_logged"] = True
            self.r.log("ale-rlsu-ready", frame=n, **self.rlsu_listen(n))
        return True

    def rlsu_busy(self, n):
        """True when prepared reply n's traffic listen read occupied and its other waveform (CONTINUE, NO_TRAF_CHAN) is
        bound to the order: Table C-XXXI R_Listen. False otherwise: COMMENCE."""
        frame = self.frames.get(n)
        listen = (frame or {}).get("rlsu_listen") or {}
        return bool(frame and frame.get("alt") and listen.get("final") and listen.get("busy"))

    def rlsu_listen(self, n):
        """What the traffic listen read for prepared reply n, for the logs and gale-key's refusal: the last RLSU_CLEAR
        (listen_fields), or {"rlsu_clear": "absent"} when ale_rlsu.py sent none; None for no such frame."""
        frame = self.frames.get(n)
        if frame is None:
            return None
        return dict(frame.get("rlsu_listen") or {"rlsu_clear": "absent"})

    def called_link(self, c, peer):
        link = self.links.get(peer)
        return (c.get("ale") in ("linked", "releasing") and link is not None
                and link["role"] == "called" and link["claim"] == c["claim"])

    def answer_refusal(self, c, state, peer):
        """An addressed answer or the termination of its own established link."""
        # 141B A.5.8.1.5.9.1–2, Table A-XLIV. Twa can report UNLINKED before TX.
        if state == "terminating":
            ending = c.get("ale") == "ending" and time.monotonic() <= c.get("ending_until", 0)
            if (c.get("owner") != "ale" or c.get("to") != peer or not INDIVIDUAL_RE.fullmatch(peer)
                    or not (self.called_link(c, peer) or ending)):
                return "the answer grant can terminate only its own established called link"
            if ANSWER_MODE not in self.r.grants.get(c["service"], ()):
                return f"no standing grant for {ANSWER_MODE} in service {c['service']}"
            return None
        if state != "responding":
            return (f"the {ANSWER_MODE} grant covers only the answer to a call to this station's own address: "
                    f"no {state} frame keys under it")
        if c.get("slotted"):
            if c["slotted"]["peer"] != peer or c["slotted"]["to"] != self.proc.address:
                return "wrong station for slotted response"
            return None
        got = self.called.get(peer)
        if not INDIVIDUAL_RE.fullmatch(peer) or got is None or time.monotonic() - got[1] > CALLED_FRESH_S:
            return f"the {ANSWER_MODE} grant covers only the answer to an individual call that ale-link reported"
        if self.proc is None or got[0] != self.proc.address:
            return (f"the {ANSWER_MODE} grant covers only the answer to a call to this station's own "
                    f"{c['service']} address")
        return None

    def answer_claim(self, peer):
        """The called station's answer (Alex, 2026-11-30): control automatic under the operator's
        standing grant of ale for the service ale-link runs as, on the channel the radio is on, under
        a claim of its own taken now or not at all (the reply window cannot wait in line)."""
        svc = self.proc.service
        table = self.r.tables.get(svc)
        if ANSWER_MODE not in self.r.grants.get(svc, ()):
            return None, f"no standing grant for {ANSWER_MODE} in service {svc}: the operator turns ALE answers on with a y"
        name = self.radio()[0]
        held = self.r.claims.get(name)
        if held is not None:
            return None, f"the radio is claimed by a {held['service']} {held['kind']} claim"
        at = self.r.at or {}
        if at.get("service") != svc:
            return None, f"the radio is not on a {svc} channel"
        row, why = self.r.channel_of(svc, at.get("channel"))
        if why:
            return None, why
        generation = "3g" if self.rlsu() else "2g"
        why = self.channel_refusal(row, generation)
        if why:
            return None, why
        c = self.r.add_claim(name, "ale", svc, "automatic", table["priority"]["automatic"],
                             float(self.r.conf["claim-max-s"]), False, channel=row["label"], to=peer)
        if not c["granted"]:
            if c in self.r.line:
                self.r.line.remove(c)
            return None, f"the radio is not free ({c['why']})"
        c.update(generation=generation, ale="answering", ale_channel=row["label"])
        self.r.log("ale-answer-claim", kind="automatic", service=svc, channel=row["label"])
        return c, None

    def frame_refusal(self, c, path, arq_held_ok=False, *, state=None):
        """The controller's own check of each frame, before gale-key's: the claim is granted and not
        keying, the radio is on the claim's channel in its service, the service's table allows the
        key there (send sequence step 1, the automatic segments for an automatic one), the tuner has
        answered, and the frame is in the transmit directory. arq_held_ok: an ALE frame's check while the claim is keyed
        only by an ARQ frame its PTT owner holds and has not put on the air (on_tx withdraws that one first)."""
        if not c.get("granted"):
            return "the claim is not granted"
        if c.get("keyed") and not (arq_held_ok and c.get("arq_held") is not None):
            return "the radio is keyed under the claim"
        at = self.r.at or {}
        if at.get("channel") != c.get("ale_channel") or at.get("service") != c["service"]:
            return "the radio is not on the claim's channel"
        row, why = self.r.channel_of(c["service"], c.get("ale_channel"))
        if why:
            return why
        if c.get("ale") != "moving":
            why = self.channel_refusal(row, c.get("generation", self.default_generation()))
            if why:
                return why
        control = self.control(c, state=state) if state == "channel-reply" else self.control(c)
        why = self.r.table_refusal(self.r.tables[c["service"]], row, control)
        if why:
            return why
        if self.r.tuner_busy():
            return "the tuner has not answered: nothing keys yet"
        if os.path.dirname(os.path.abspath(path)) != os.path.abspath(self.tx_dir()):
            return "the frame is not in the ALE transmit directory"
        return None

    def key(self, c, on, audio_start=None):
        """The claim's key on or off, through the controller's key_on and key_off (its own transmission's air time)."""
        f = getattr(self.r, "key_on" if on else "key_off", None)
        if not callable(f):
            c["keyed"] = on
        elif on:
            f(c)
        else:
            f(c, audio_start)

    @staticmethod
    def audio_start(rep, unit_times):
        """When a frame's audio began (Unix seconds): gale-key's played_end less what it played, or the Pi's
        play_start; None when neither was told."""
        if isinstance(rep, dict):
            end, secs = number(rep.get("played_end")), number(rep.get("seconds"))
            if end is not None and secs is not None:
                return end - secs
        return utc_s((unit_times or {}).get("play_start"))

    def order_done(self, n, sent, rep, why, unit_times=None):
        """gale-key's answer to a frame's order, when its key is over. unit_times: a radio head's answer frame's
        phase times (gale_rx.unit_times), kept on its claim for status.ale.last."""
        if getattr(self.r, "metadata", None):
            self.r.metadata.finish(("ale", n), rep, unit_times)
        f = self.frames.pop(n, None)
        if f is None:
            return
        c = self.r.claim_by_id(f["claim"])
        if c is not None:
            self.key(c, False, self.audio_start(rep, unit_times))
            if unit_times is not None and f["state"] != "terminating":
                c["unit_times"] = unit_times
        keyed = sent and rep is not None and rep.get("exit") == 0 and rep.get("keyed") is True
        lead = key_lead(rep, unit_times, f["state"]) if keyed else None
        if keyed and f["state"] == "responding":
            self.answer_keys += 1
        if c and c.get("slotted") and f["state"] == "responding" and lead and f.get("ms"):
            c["in_slot"] = ale_slot_fits(c["slotted"], lead["audio_start"], f["ms"] / 1000)
        if lead is not None:
            self.leads.insert(0, lead)
            del self.leads[LEADS_MAX:]
        # gale-key's played_end (its player's start plus the burst's length, Unix seconds): relayed to ale-link as
        # the frame's end, so its reply window is timed from the audio, not the key's tail (docs/ale-link.md, "The
        # reply's start"). Relayed as gale-key gave it; the controller adds nothing to it.
        end = rep.get("played_end") if keyed else None
        end = end if isinstance(end, (int, float)) and not isinstance(end, bool) else None
        if keyed and c is not None and f["state"] == "calling":
            # The call's player start-up to its sound card's start, as gale-key measured it (start_up_s), and when its
            # key ended: the reply start's measured late terms are read from them on LINKED.
            su = number(rep.get("start_up_s"))
            c["ale_call_start_up_ms"] = round(su * 1000.0, 1) if su is not None and 0 <= su <= START_UP_MAX_S else None
            c["ale_call_done_at"] = time.time()
            c["ale_call_audio_end"] = None if end is None else end + (c["ale_call_start_up_ms"] or 0) / 1000
        if c is not None and f["state"] == "responding" and c.get("answer_at") is not None:
            # gale-key's player start: played_end less what it played (its seconds, which hold an ID it added), else
            # less the frame's length
            length = number(rep.get("seconds")) if keyed else None
            length = length if length is not None else (f["ms"] / 1000.0 if f.get("ms") else None)
            if keyed and end is not None and length is not None:
                c["answer_at"]["play"] = end - length
            c["answer_at"]["done"] = True
        if self.proc is not None:
            if keyed:
                start = self.audio_start(rep, unit_times) if self.rlsu() else None
                self.proc.send(f"TXDONE {n}" + (f" end={end:.3f}" if end is not None else "") +
                               (f" start={start:.6f}" if start is not None else ""))
            else:
                reason = (rep or {}).get("reason") or f"gale-key did not answer ({why})"
                self.proc.send(f"TXFAIL {n} {' '.join(str(reason).split())[:300]}")
        self.r.log("ale-frame-done", ok=keyed, state=f["state"],
                   **({} if keyed else {"why": str((rep or {}).get("reason") or why)[:200]}),
                   **({"played_end": end} if end is not None else {}))
        self.r.remove_spool(f["file"])
        if n in self.alts:
            self.r.remove_spool(self.alts.pop(n))
        if keyed and c and c.get("call") == "allcall" and f["state"] == "calling":
            self.note(c, "released", "AllCall sent")
            self.r.release(c, "ALE: AllCall sent")
        elif c is not None and c.get("ale") == "ending":
            self.r.release(c, c.get("ending_why") or "ALE: unlinked")  # its courtesy TWAS is done: keyed or not

    def fail_follow_on(self, c, why):
        c.pop("follow_on", None)
        self.note(c, "failed", why)
        self.release(c, why)

    def follow_on_candidates(self, c, calling):
        if channels is None:
            return []
        svc = c["service"]
        rows = (self.r.channel_tables or {}).get(svc, [])
        return channels.follow_on(rows, self.r.tables[svc], calling, c["follow_on_role"],
                                  automatic=c["kind"] == "automatic")

    def begin_follow_on(self, c):
        candidates = self.follow_on_candidates(c, c["ale_channel"])
        if "ale_aqc_resource" not in c or not candidates:
            self.fail_follow_on(c, "follow-on requires an AQC link and an eligible traffic channel")
            return
        row = candidates[0]
        units = row["dial_hz"] // channels.ALE_DIAL_UNIT_HZ
        mode = row["mode"]
        c["ale"] = "moving"
        c["follow_on"] = {"channel": row["label"], "frame": "channel-offer", "phase": "offer",
                          "wire": (units, units, mode, mode),
                          "deadline": self.clock() + FOLLOW_ON_TIMEOUT_S}
        self.note(c, "moving", "")
        self.proc.send(f"CHANNEL {c['to']} {units} {units} {mode} {mode}")

    def on_channel_offer(self, peer, offer):
        def refused(reason):
            self.r.log("ale-offer-refused", ok=False, why=reason)

        c = self.claim_for(peer)
        if (c is None or c.get("ale") not in ("linked", "moving") or c.get("owner") != "ale" or
                "ale_aqc_resource" not in c or not self.aqc_enabled(c["service"])):
            return refused("no matching called AQC link")
        svc = c["service"]
        if ALE_FOLLOW_ON_MODE not in self.r.grants.get(svc, ()):
            return refused("no standing grant for the follow-on reply")
        if c.get("keyed") or c.get("send"):
            return refused("radio keyed or send in progress")
        match = re.fullmatch(r"([0-9]{1,7}) ([0-9]{1,7}) (USB|LSB) (USB|LSB)", offer)
        if channels is None:
            return refused("channel tables unavailable")
        if match is None:
            refused("invalid channel definition")
            if offer != "invalid-command":
                return
        wire = None
        if match is not None:
            rx, tx, rx_mode, tx_mode = match.groups()
            wire = (int(rx), int(tx), rx_mode, tx_mode)
        if c["ale"] == "moving":
            transaction = c["follow_on"]
            if (transaction["phase"] == "listen" and c["ale_channel"] == transaction["channel"] and
                    not self.r.tuner_busy() and (wire is None or wire == transaction["wire"])):
                transaction.update(frame="channel-reply", phase="verify")
                self.proc.send(f"CHANNEL-REPLY {peer} " + ("NAK" if wire is None else "ACK"))
            elif wire is not None:
                refused("traffic channel not ready or verification offer differs")
            return
        rows = (self.r.channel_tables or {}).get(svc, [])
        candidates = [
            row for role in ("data", "voice") if wire is not None
            for row in channels.follow_on(rows, self.r.tables[svc], c["ale_channel"], role,
                                          automatic=role == "data", wire=wire)
        ]
        target = candidates[0]["label"] if len(candidates) == 1 else None
        if target is None and wire is not None:
            refused("no unique eligible traffic channel")
        c["ale"] = "moving"
        c["follow_on"] = {"channel": target, "frame": "channel-reply", "phase": "offer",
                          "wire": wire, "deadline": self.clock() + FOLLOW_ON_TIMEOUT_S}
        self.note(c, "moving", "")
        self.proc.send(f"CHANNEL-REPLY {peer} " + ("ACK" if target else "NAK"))

    def poll_follow_on(self, c, mono):
        transaction = c["follow_on"]
        if mono >= transaction["deadline"]:
            self.fail_follow_on(c, "follow-on channel exchange timed out")
        elif transaction["phase"] == "wait-tuner" and not self.r.tuner_busy():
            rx, tx, rx_mode, tx_mode = transaction["wire"]
            transaction.update(phase="verify", frame="channel-offer")
            self.proc.send(f"CHANNEL {c['to']} {rx} {tx} {rx_mode} {tx_mode}")

    def on_channel_result(self, peer, result):
        c = self.claim_for(peer)
        if c is None or c.get("ale") != "moving":
            return
        transaction = c["follow_on"]
        phase = transaction["phase"]
        if phase not in ("offer", "verify"):
            return
        called = c.get("owner") == "ale"
        accepted_result = "reply sent" if called else "accepted"
        if result != accepted_result or "frame" in transaction or not transaction["channel"]:
            self.fail_follow_on(c, "follow-on channel offer failed: " + result[:120])
            return
        if phase == "verify":
            at = self.r.at or {}
            if at.get("service") != c["service"] or at.get("channel") != transaction["channel"]:
                self.fail_follow_on(c, "the radio left the follow-on channel")
                return
            c.pop("follow_on")
            c["ale"] = "linked"
            self.note(c, "linked", "")
            return

        label = transaction["channel"]
        row, why = self.r.channel_of(c["service"], label)
        if why is None and row["mode"] is None:
            why = "this station cannot tune the follow-on channel mode"
        if why is None and c.get("keyed"):
            why = "the radio is still keyed"
        if why is None:
            why = self.r.claim_tune(c, row)
        if why is not None:
            self.fail_follow_on(c, why)
            return
        c["ale_channel"] = label
        transaction["phase"] = "listen" if called else "wait-tuner"

    def on_polled(self, peer, rest):
        c = self.claim_for(peer)
        report = re.fullmatch(r"(caller|called) rx=([0-9]{1,2}/[0-9]{1,2}) tx=([0-9]{1,2}/[0-9]{1,2})", rest)
        if c is None or report is None:
            return
        role, rx, tx = report.groups()
        if not ((role == "caller" and c.get("lqa_poll") and c.get("ale") == "linking") or
                (role == "called" and c.get("owner") == "ale" and c.get("ale") == "answering")):
            return
        self.remember_link_quality(c, rx, tx, "poll")
        self.note(c, "polled", "")
        self.last[0]["lqa"] = {"rx": rx, "tx": tx}
        self.r.release(c, "ALE: individual LQA poll complete")

    def on_linked(self, peer, rest):
        role = rest.split(" ", 1)[0]
        lqa = dict(x.split("=", 1) for x in rest.split()[1:] if "=" in x)
        c = self.claim_for(peer)
        if lqa.get("call") == "allcall" and role == "called":
            # A.5.5.4.4: local alert and Twa, no key order or transmit claim.
            self.links[peer] = dict(role=role, broadcast=True, claim=None, since=self.r.now_text(),
                                    rx=lqa.get("rx"), tx=lqa.get("tx"))
            self.note(dict(claim=None, owner="ale", to=peer, call="allcall", service=self.proc.service),
                      "received", "AllCall received")
            return
        if c is None and role == "caller" and INDIVIDUAL_RE.fullmatch(peer):
            held = self.r.claims.get(self.radio()[0])
            if (held and held.get("call") in ("group", "anycall") and held.get("ale") in ("linking", "linked")
                    and selects(held["to"], peer)):
                c = held
        if c is not None and c.get("ale") == "ending":
            self.proc.send(f"RELEASE {peer}")
            return
        self.links[peer] = {"role": role, "since": self.r.now_text(), "rx": lqa.get("rx"), "tx": lqa.get("tx"),
                            "claim": c["claim"] if c else None}
        resource = lqa.get("aqc_resource")
        if resource is not None and re.fullmatch(r"(?:[0-9]|1[0-5])", resource):
            self.links[peer]["aqc_resource"] = int(resource)
            if c is not None:
                c["ale_aqc_resource"] = int(resource)
        if c is not None and not c.get("call") and c.get("ale") != "releasing" and role in ("caller", "called"):
            self.remember_link_quality(c, lqa.get("rx"), lqa.get("tx"))
        m = REPLY_RE.search(rest)
        if c is not None and self.rlsu() and lqa.get("protocol") == "rlsu":
            c["ale_protocol"] = "rlsu"
            try:
                c["ale_rlsu_reply_ms"] = float(lqa["reply_ms"])
            except (KeyError, ValueError):
                c["ale_rlsu_reply_ms"] = None
        if c is not None and role == "caller" and m:
            # reply_early_ms: the most the start can read early; None when that is not bounded (the call's end
            # was the key's, not the player's).
            not_in = m.group(4).split(",")
            # The late terms measured here, each only for a term ale-link names (docs/ale-link.md, "The reply's start"):
            # the call's player start-up to its sound card's start (gale-key's start_up_s), and the receive path's least
            # lag to ale-link from the response's capture, with the sender on this host (one clock), over a window
            # that reaches back to the call's key's end. None: not measured.
            lag = self.rx_lag(c.get("ale_call_done_at")) if "rx_path" in not_in else None
            c["ale_reply"] = {"reply_ms": float(m.group(1)), "twr_ms": float(m.group(2)),
                              "tune_ms": float(lqa["tune"]) if re.fullmatch(r"\d+(?:\.\d+)?", lqa.get("tune", "")) else None,
                              "reply_early_ms": None if m.group(3) == "unbounded" else float(m.group(3)),
                              "reply_unmeasured": not_in,
                              "call_audio_end_utc": c.get("ale_call_audio_end"),
                              "reply_tx_start_ms": c.get("ale_call_start_up_ms") if "tx_start" in not_in else None,
                              "reply_rx_path_ms": lag[0] if lag and lag[1] else None}
        if c is not None:
            if c.get("ale") in ("moving", "releasing"):
                return
            if role == "caller" and c.get("follow_on_role"):
                self.begin_follow_on(c)
                return
            c["ale"] = "linked"
            self.note(c, "linked", "")
        self.r.log("ale-linked", ok=True, kind=role, service=self.proc.service if self.proc else None)
        if c is None:  # a link no claim holds (its claim ended): end it
            self.proc.send(f"RELEASE {peer}")

    def cancel_unkeyed(self, c):
        """A late HELD must never order a message on a link that has ended."""
        s = getattr(self.r, "sends", {}).get(c.get("send"))
        if s and s["state"] in ("waiting", "tuner", "ale-hold"):
            self.r.finish(s, "refused", "ALE link ended before the message was keyed")
            c["send"] = None

    def on_ended(self, word, peer, rest):
        c = self.claim_for(peer)
        can_end = c is not None and (c.get("owner") != "ale" or self.called_link(c, peer))
        link = self.links.pop(peer, None)
        if c and c.get("call") and link and self.claim_linked(c):
            return  # the other acknowledged stations still own their links
        arq = getattr(self.r, "arq", None)
        if link is not None and arq is not None:
            # Stamp the end before status can show the unlink (141B A.5.5.3.5.2).
            arq.end_watch()
        if c is not None:
            c.pop("arq_break", None)  # the link ended under the end key's BREAK: nothing left to release
        self.r.log("ale-unlinked" if word == "UNLINKED" else "ale-failed", ok=word == "UNLINKED", why=rest[:200])
        if c is None:
            # A delayed end from another peer must not free the current ride.
            if not self.link_claims():
                self.unhold("orphan-" + word.lower(), terminal=True)
            return
        path = ("failed" if word == "FAILED" else "twa" if rest.startswith(TWA_WHY)
                else "rlsu-idle" if rest.startswith("RLSU link idle")
                else "release" if c.get("ale") == "releasing" else "peer")
        self.cancel_unkeyed(c)
        if c.get("send") and c.get("keyed"):
            c["unhold_path"] = path
        else:
            self.unhold(path, terminal=True)
        if c.get("ale") == "ending" or c.get("release_after_key") is not None:
            return  # the link's end is noted already; this is ale-link's word on its courtesy TWAS
        if word == "FAILED" and c.get("ale") == "linking" and rest.startswith("no response"):
            self.remember_lqa(c, None)
        self.note(c, "released" if word == "UNLINKED" else "failed", rest)
        why = f"ALE: {word.lower()} ({rest[:120]})"
        if c.get("send"):
            # Keep the ride through UNHOLD. None would restart a caller and skip
            # ride_done on an answer. The claim ends when the send finishes.
            c["ale"] = "ending"
            c["release_pending"] = True
        elif word == "UNLINKED" and rest.startswith(TWA_WHY) and can_end and not c.get("keyed"):
            # a Twa end: ale-link keys its courtesy TWAS next; the claim waits for that frame (endings, order_done)
            c.update(ale="ending", ending_why=why, ending_until=time.monotonic() + TWAS_WAIT_S)
            self.r.log("ale-twas-wait", kind=c["kind"], why=f"Twa ended the link: its TWAS keys under the claim")
        else:
            # a frame under way (a TWAS ordered before the UNLINKED): the controller keeps the release until its
            # key is over (gale_rx release, release_deferred)
            self.r.release(c, why)

    # -- a message on the link (send sequence, with the link's claim)
    def link_for(self, svc, radio, label):
        """The linked claim on radio in service svc on channel label, free or carrying a message now; None without one."""
        c = self.r.claims.get(radio)
        if c is not None and c.get("ale") == "linked" and c["service"] == svc and c.get("ale_channel") == label:
            return c
        return None

    def ride(self, svc, radio, label):
        """The linked claim a message of svc on channel label rides, or None."""
        c = self.r.claims.get(radio)
        if c is not None and c.get("ale") == "linked" and c["service"] == svc and c.get("ale_channel") == label \
                and not c.get("send") and not c.get("keyed") and c.get("arq_break") is None:
            return c
        return None

    def hold(self):
        """True once ale-link holds the radio for the message (HELD): nothing of its keys over it."""
        if self.proc is None:
            return True
        if not self.holding:
            self.holding, self.held = True, False
            self.hold_proc = self.proc
            self.proc.send("HOLD")
        return self.held

    def unhold(self, path, *, terminal=False):
        """Release only our socket's request, including one still awaiting HELD."""
        proc = self.hold_proc or self.proc
        if proc is not None and (self.holding or terminal):
            proc.send("UNHOLD")
        self.r.log("ale-unhold", path=path, requested=self.holding, granted=self.held)
        self.holding = self.held = False
        self.hold_proc = None

    def ride_done(self, c):
        if self.proc is not None and c.get("to") and c.get("ale") != "ending":
            self.proc.send(f"ACTIVITY {c['to']}")
        self.unhold(c.pop("unhold_path", "send-over"))

    def heard(self, svc):
        """A burst heard on the radio while linked in svc: traffic on the link (Twa starts over)."""
        if self.proc is None or self.proc.service != svc:
            return
        for peer in self.links:
            self.proc.send(f"ACTIVITY {peer}")

    # -- status
    def linked_view(self):
        name = self.radio()[0]
        c = self.r.claims.get(name) if name else None
        out = []
        for peer, l in sorted(self.links.items()):
            if c and c["claim"] == l["claim"] and c.get("ale") == "moving":
                continue
            svc = self.proc.service if self.proc else None
            arq = getattr(self.r, "arq", None)
            addresses = arq.peer_addresses(svc, peer) if arq is not None else [peer]
            out.append({"radio": name, "service": svc,
                        "channel": c.get("ale_channel") if c and c["claim"] == l["claim"] else (self.r.at or {}).get("channel"),
                        "to": addresses[0], "addresses": addresses,
                        "role": l["role"], "claim": l["claim"], "since": l["since"],
                        "lqa": {"rx": l["rx"], "tx": l["tx"]}})
            if "aqc_resource" in l:
                out[-1]["aqc_resource"] = l["aqc_resource"]
        return out

    def follow_on_choices(self):
        if channels is None:
            return []
        choices = []
        for svc, rows in (getattr(self.r, "channel_tables", None) or {}).items():
            if not self.aqc_enabled(svc) or svc not in self.r.tables:
                continue
            for row in rows:
                if row.get("ale_role") != "calling" or self.channel_refusal(row, "2g"):
                    continue
                for role in ("data", "voice"):
                    if channels.follow_on(rows, self.r.tables[svc], row["label"], role, automatic=False):
                        choices.append({"service": svc, "channel": row["label"], "role": role})
        return choices

    def view(self):
        name, why = self.radio()
        running = self.proc is not None and all(p.connected() for p in self.modems.values() or (self.proc,))
        return {"radio": name, "running": running,
                "service": self.proc.service if self.proc else None, "why": self.why if self.proc is None else "",
                "generations": [g for g, p in self.modems.items() if p.connected()],
                "lqa_poll": bool(name and self.lqa_poll_enabled()),
                "lqa_select": bool(name and self.lqa_max_age()),
                "lqa_max_age_s": self.lqa_max_age(),
                "lqa": self.lqa_view(),
                "last": list(self.last), "follow_on": self.follow_on_choices() if name else [],
                "call_handoffs": [{"from": peer, "to": got[0], "controller_utc": got[3]}
                                  for calls in self.calls.values() or (self.called,)
                                  for peer, got in calls.items() if len(got) == 4 and got[2] is not None],
                "answer_keys": self.answer_keys, "rx_level": list(self.levels), "key_leads": list(self.leads)}

    def lqa_view(self):
        """The LQA memory (remember_lqa), read only, oldest first: per service, peer and channel label, its age and
        the pair of measurements (rx: this station's of the peer, tx: the peer's of this station; BER and SINAD
        codes, Table A-XIII), or failed for a recent no-response outcome. With choice by LQA on, an entry older than
        ale-lqa-max-age-s is left out: the ranking (lqa_channel) no longer uses it, and the pick shows what it uses."""
        now = self.clock()
        age = self.lqa_max_age()
        out = []
        for (svc, peer, label), (stamp, pair) in self.lqa_memory.items():
            if age and now - stamp > age:
                continue
            e = {"service": svc, "to": peer, "channel": label, "age_s": round(now - stamp, 1)}
            if pair is None:
                e["failed"] = True
            else:
                e["rx"] = {"ber": pair[0][0], "sinad": pair[0][1]}
                e["tx"] = {"ber": pair[1][0], "sinad": pair[1][1]}
            out.append(e)
        return out

    def claim_linked(self, c):
        if c.get("ale") == "moving":
            return []
        return [p for p, l in self.links.items() if l["claim"] == c["claim"]]
