#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""gale-term: the greybeard-ale terminal (milestones M1 and M2, in the concept layout).

The screen follows Alex's UI concept (https://alex-pennington.github.io/pcale-ui-concept/)
in curses text mode on the Linux console (no X): a header with the state (Idle,
Scanning, Incoming, No radio, No data; Linked only with stage 6), Incoming and Messages on the left,
Contacts and Call on the right, the Signal strip, a status line (clock, GPS, health,
WWV sync) and the key line. Help (?), Settings (o), Captures (v), Details (i, the
M1 panels), Send (t) and Voice (w) are views of their own. ?, on every screen, opens the
operator guide, which the message core serves (gale-term holds none of its text). With
--core-port, the main screen's m p o c s a r e b g u open the core's Message Machine screens
(MSG-INBOX ... BBS-ROUTES, its screen spec); Help is F1, Settings O. T asks the core to enter or leave training (made-up traffic in a store of its
own); while the core's status says training, TRAINING is on every screen and nothing is sent. It decodes nothing. It reads files the
chain already writes and never connects to ale-engine (the engine serves one front end
at a time). With --control it also gives ale-scan orders through its control socket
(tools/gale_ctl.py); without it, it sends no order. Send has gale-tx write a typed
message as a 110A WAV under --tx-dir, listed as "queued, not keyed: stage 6a". Only while
the gale-key service answers its status does Send offer the stage 6a action (k), a bench
key of the newest queued WAV into the dummy load on the radio's channel (the core's
radio_channel). k asks the service to prepare it, shows the service's summary in its y
question, and sends the key with the service's one-shot token on the operator's y alone.
gale-key holds every guard (the interlock, the maximum key time, PTT off on every exit);
gale-term never keys and shows the service's result or refusal.

  python3 -I tools/gale_term.py [--dir DIR] [source options] [--once [--size 80x25] [--view V]]

Sources (every one can be given by path; defaults are under --dir):
  --words PATH          word log: a file, or a prefix whose newest PREFIX-*.jsonl is
                        read (ale-scan via daylog.py writes local/words-YYYYMMDD.jsonl;
                        ale-engine's unit writes local/words.jsonl)
  --wwv-dir DIR         clock.json, clock_history.jsonl, anchor.json, wwv_live.log
  --gps PATH            tools/gps_pps.py status.json
  --lqa-db PATH         tools/lqa_db.py database, opened read only; when it is not
                        there Contacts is built from the word log in memory
  --health PATH         tools/ale_health.py health.json
  --engine-status PATH  ale-engine --status file
  --scan-log PATH       ale-scan.log (scripts/ale_scan_gangleri.sh): decoder link,
                        ADC overloads, timeline restarts. Raw lines are never shown.
  --radio PATH          radio.json, the image's scanner launcher's radio state
                        (image/mkosi.extra/opt/greybeard-ale/libexec/ale-scan-launch):
                        "no radio" there, with no scanner up, shows as No radio
  --plan PATH           ale-scan plan: channel labels from record/voice HZ:LABEL
  --captures DIR        ale-engine --captures directory: Captures, and the modem
                        verdicts beside the captures for Messages (CAPTURE.modems.json
                        with its payload files; the older CAPTURE.m110a.json)
  --own PATH            our own address(es) (default DIR/own_address.txt), for Incoming
  --favourites PATH     starred stations (default DIR/favourites.txt)
  --control PATH        ale-scan --control socket: enables the order keys
  --audio-device DEV    ALSA device captures are played to (aplay -D)
  --gale-tx PATH        gale-tx for Send (default gale-tx on PATH, else ~/.local/bin/gale-tx)
  --tx-dir DIR          where Send writes <UTC>-<MODE>.bin, .wav and .json (default DIR/tx)
  --key-socket PATH     gale-key's service socket for k (default: gale-key's host file's,
                        else /run/gale-key/key.sock)
  --unkey-socket PATH   gale-key's unkey socket (default: the host file's, else
                        /run/gale-key/unkey.sock)
  --gale-key PATH       gale-key, run only as `gale-key --unkey` when the unkey socket does not
                        answer (default tools/gale_key.py beside this file)
  --voice-dir DIR       Voice (w): speech WAVs to send are read from DIR/in, Codec2 voice
                        heard is decoded to DIR/rx for playing (default DIR/voice). Voice
                        sent goes to --tx-dir as <UTC>-<MODE>-voice.*, queued like Send's
  --core-port N         the message core (appliance-core, tools/gale_msg.py) on 127.0.0.1:N:
                        its messages, queue, log and net in Messages, and Send through the
                        core (c there for the file route), with guided compose (n: a
                        template, its form, the core's checks).
                        Without it the core is not asked anything.

The address files come with the unit's image; nothing is typed on the unit. Files
are polled at most once a second (--interval, never below 1 s), the LQA database
every 10 s. A missing source shows "no data", an old one "stale (age)". A --dir that is
missing or read-only shows as No data ("no data partition"), checked at every poll; the
terminal still starts and runs. --data-error TEXT shows only TEXT, full screen, and reads
nothing (the image's gale-term-launch passes it when the data partition is not mounted).
--once (or
--dump) prints one screen as plain text, no colour codes, and exits. In the terminal,
q quits and ? lists the keys. Standard library only.
"""
import argparse
import bisect
import calendar
import curses
import glob
import hashlib
import json
import os
import re
import signal
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import wave
from collections import deque

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)  # python3 -I leaves the script's directory off sys.path

import gale_ctl  # noqa: E402  (control socket, captures, playback)
import gale_msg  # noqa: E402  (the message core: queue, store, acks; --core-port only)
import lqa_db  # noqa: E402  (addresses, classify, messages: the database's own rules)
import gale_key  # noqa: E402  (stage 6a: the service's socket paths and limits; gale-term never keys)
import services  # noqa: E402  (the one loader of the service tables: a send carries its own service)
try:  # Codec2 voice (M7). A copy installed without it still runs; the Voice view says so.
    import gale_voice  # noqa: E402
except ImportError:
    gale_voice = None

MIN_INTERVAL_S = 1.0
LQA_DB_EVERY_S = 10.0
WORDS_BACKLOG = 512 * 1024     # bytes of word log read at start
LOG_BACKLOG = 256 * 1024       # bytes of ale-scan.log read at start
READ_CAP = 4 * 1024 * 1024     # most bytes read from one file in one poll
MAX_WORDS = 5000               # words kept in memory
WWV_LOG_LIVE_S = 60            # wwv_live.log written this recently: a block is running


# ---- small helpers -----------------------------------------------------------------

def fmt_age(s):
    if s is None:
        return "?"
    if s < 0:
        return "in the future"
    if s < 120:
        return f"{s:.0f} s"
    if s < 7200:
        return f"{s / 60:.0f} min"
    if s < 2 * 86400:
        return f"{s / 3600:.1f} h"
    return f"{s / 86400:.1f} d"


def hms(t):
    try:
        return time.strftime("%H:%M:%SZ", time.gmtime(t))
    except (OverflowError, OSError, ValueError):
        return "??:??:??Z"


def num(d, k):
    """d[k] if it is a real number (not bool), else None."""
    v = d.get(k) if isinstance(d, dict) else None
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def read_json(path):
    """(object or None, mtime or None, error text or None)."""
    try:
        st = os.stat(path)
    except OSError:
        return None, None, "no data"
    try:
        with open(path, "rb") as f:
            raw = f.read(1 << 20)
        obj = json.loads(raw)
    except (OSError, ValueError):
        return None, st.st_mtime, "unreadable"
    if not isinstance(obj, dict):
        return None, st.st_mtime, "unreadable"
    return obj, st.st_mtime, None


def dir_problem(d):
    """Why --dir cannot hold the terminal's data ("missing", "read-only"), or None."""
    if not os.path.isdir(d):
        return "missing"
    try:
        if os.statvfs(d).f_flag & os.ST_RDONLY:
            return "read-only"
    except OSError:
        return "unreadable"
    if not os.access(d, os.W_OK | os.X_OK):
        return "read-only"
    return None


class Tail:
    """New complete lines of a growing file. `resolve` returns the current path
    (or None); a new path (a new day's log) is read from its start, the first one
    from its last `backlog` bytes. Truncation starts it over."""

    def __init__(self, resolve, backlog):
        self.resolve = resolve
        self.backlog = backlog
        self.ident = None
        self.off = 0
        self.buf = b""
        self.path = None
        self.mtime = None
        self.size = None

    def poll(self):
        path = self.resolve()
        self.path = path
        if not path:
            self.mtime = self.size = None
            return []
        try:
            st = os.stat(path)
        except OSError:
            self.mtime = self.size = None
            return []
        self.mtime, self.size = st.st_mtime, st.st_size
        ident = (st.st_dev, st.st_ino)
        skip_partial = False
        if ident != self.ident:
            first = self.ident is None
            self.ident, self.buf = ident, b""
            self.off = max(0, st.st_size - self.backlog) if first else 0
            skip_partial = self.off > 0
        elif st.st_size < self.off:
            self.off, self.buf = 0, b""
        if st.st_size == self.off:
            return []
        try:
            with open(path, "rb") as f:
                f.seek(self.off)
                data = f.read(min(READ_CAP, st.st_size - self.off))
        except OSError:
            return []
        self.off += len(data)
        data = self.buf + data
        lines = data.split(b"\n")
        self.buf = lines.pop()
        if skip_partial and lines:
            lines = lines[1:]  # started mid-line
        return lines


def newest(prefix):
    """The word log for PREFIX: the file itself, else the newest PREFIX-*.jsonl,
    else PREFIX.jsonl."""
    if os.path.isfile(prefix):
        return prefix
    files = sorted(glob.glob(glob.escape(prefix) + "-*.jsonl"))
    if files:
        return files[-1]
    if os.path.isfile(prefix + ".jsonl"):
        return prefix + ".jsonl"
    return None


def valid_word(w):
    if not isinstance(w, dict):
        return False
    for k in ("unix", "khz", "sinad"):
        if num(w, k) is None:
            return False
    if not isinstance(w.get("type"), str) or not isinstance(w.get("chars"), str):
        return False
    try:
        int(w.get("word", ""), 16)
    except (TypeError, ValueError):
        return False
    return True


# ---- sources -----------------------------------------------------------------------

class Words:
    """The word log, read as it grows, and its words put back together into
    transmissions as lqa_db.Ingest does: per channel, a gap over GAP_S starts a new
    one. Grouping is incremental: a new word touches only its own transmission."""

    def __init__(self, spec):
        self.spec = spec
        self.tail = Tail(lambda: newest(spec), WORDS_BACKLOG)
        self.words = deque(maxlen=MAX_WORDS)
        self.txs = deque(maxlen=MAX_WORDS)
        self.cur = {}  # khz -> the transmission still growing on that channel
        self.by_khz = {}  # khz to 1 Hz -> ([start, ...], [transmission, ...]) in arrival order, for the sender join
        self.stations = Stations()  # per-caller figures over the closed transmissions kept, for LQA and Contacts
        self.nseq = 0  # transmissions made so far: each one's "seq", its place in arrival order
        self.nwords = 0  # words taken so far
        self._rows_key, self._rows = None, None
        self.seen = set()
        self.bad = 0
        self._hour_key, self._hour, self._hour_new = None, [0, 0, 0], []

    def poll(self):
        for line in self.tail.poll():
            if not line.strip():
                continue
            try:
                w = json.loads(line)
            except ValueError:
                self.bad += 1
                continue
            if not valid_word(w):
                self.bad += 1
                continue
            key = (w["khz"], round(w["unix"], 2), w["word"])
            if key in self.seen:  # one word logged twice (front end and engine)
                continue
            self.seen.add(key)
            if len(self.seen) > 4 * MAX_WORDS:
                self.seen = {(x["khz"], round(x["unix"], 2), x["word"]) for x in self.words}
            self.words.append(w)
            self.nwords += 1
            self._hour_new.append(w)
            self.group(w)

    def last_hour(self, now):
        """(words, with lost samples, decoded locally) in the last hour. Walking every
        word is the costly part, so the full count is made every 10 s and the words that
        arrive in between are added to it. A word ages out within 10 s of its hour."""
        bucket = int(now // 10)
        if bucket != self._hour_key:
            recent = [w for w in self.words if now - w["unix"] <= 3600]
            self._hour = [len(recent), sum(1 for w in recent if w.get("gap") is True),
                          sum(1 for w in recent if w.get("engine") == "local")]
            self._hour_key, self._hour_new = bucket, []
        else:
            for w in self._hour_new:
                if now - w["unix"] <= 3600:
                    self._hour[0] += 1
                    self._hour[1] += w.get("gap") is True
                    self._hour[2] += w.get("engine") == "local"
            self._hour_new = []
        return tuple(self._hour)

    def group(self, w):
        k = w["khz"]
        t = self.cur.get(k)
        if t and w["unix"] - t["end"] > lqa_db.GAP_S:
            t = None
        if not t:
            if len(self.txs) == self.txs.maxlen:  # the oldest ages out as this one is kept
                gone = self.txs[0]
                gone["_gone"] = True
                self.stations.remove(gone)
            old = self.cur.get(k)
            if old is not None and not old.get("_gone"):
                self.stations.add(old)  # its channel has moved on: it can no longer change
            t = {"khz": k, "start": w["unix"], "end": w["unix"], "words": [], "seq": self.nseq}
            self.nseq += 1
            self.cur[k] = t
            self.txs.append(t)
            starts, txs = self.by_khz.setdefault(round(k, 3), ([], []))
            starts.append(t["start"])
            txs.append(t)
            if len(txs) > 2 * MAX_WORDS:  # as the transmissions kept: the newest
                del starts[:-MAX_WORDS], txs[:-MAX_WORDS]
        t["words"].append(w)
        t["end"] = max(t["end"], w["unix"])
        analyse(t, w)

    def station_rows(self, now):
        """Stations.rows over the kept transmissions, made once per poll time."""
        key = (now, self.nwords)
        if key != self._rows_key:
            live = [t for t in self.cur.values() if not t.get("_gone")]
            self._rows_key, self._rows = key, self.stations.rows(now, live)
        return self._rows

    def transmissions(self, now):
        for t in self.txs:
            t["open"] = False
        for t in self.cur.values():
            t["open"] = now - t["end"] <= lqa_db.CLOSE_S
        return list(self.txs)


def analyse(t, w=None):
    """Caller, called, kind, message and mean SINAD of one transmission. With w, the word
    just added: only it is scanned (lqa_db.AddressScan, MessageScan), so a long
    transmission costs the same per word as a short one. Without w, from all its words."""
    sc = t.get("_scan")
    if w is None or sc is None:
        sc = t["_scan"] = [lqa_db.AddressScan(), lqa_db.MessageScan(), 0]
        new = t["words"]
    else:
        new = (w,)
    for x in new:
        sc[0].feed(x)
        sc[1].feed(x)
        sc[2] += x["sinad"]
    t["caller"], t["called"], t["kind"] = lqa_db.classify(sc[0].result())
    try:
        t["message"] = " | ".join(sc[1].result())
    except (KeyError, ValueError, TypeError):
        t["message"] = ""
    t["amd"] = sc[1].texts()
    t["sinad"] = sc[2] / len(t["words"])


def amd_texts(words):
    """The AMD text messages of a transmission, alone: lqa_db.messages' rule (a CMD word
    whose three characters are ASCII-64, continued by DATA/REP), without the binary
    commands it also lists (lqa_db.MessageScan.texts)."""
    s = lqa_db.MessageScan()
    for w in words:
        s.feed(w)
    return s.texts()


class Stations:
    """Per-caller figures for LQA and Contacts without the database, kept as the
    transmissions change instead of walking all of them each poll. A transmission is
    added when it is closed (its channel moved on to a new one) and removed when it ages
    out of the kept list; the few still growing are added at each query. rows() equals a
    full pass over Words.txs, rows in the same order (tests: Incremental)."""

    def __init__(self):
        self.by = {}  # caller -> sorted lists of seq, end, start and SINAD, and {khz: count}
        self.starts = []  # every added transmission's start, sorted: the oldest is "since"

    @staticmethod
    def eligible(x):
        return bool(x["caller"]) and x["start"] >= lqa_db.MIN_UNIX

    def add(self, x):
        if "_agg" in x or not self.eligible(x):
            return
        x["_agg"] = x["caller"]
        s = self.by.setdefault(x["caller"], {"seq": [], "end": [], "start": [], "sinad": [], "khz": {}})
        for k in ("seq", "end", "start", "sinad"):
            bisect.insort(s[k], x[k])
        s["khz"][x["khz"]] = s["khz"].get(x["khz"], 0) + 1
        bisect.insort(self.starts, x["start"])

    def remove(self, x):
        c = x.pop("_agg", None)
        if c is None:
            return
        s = self.by[c]
        for k in ("seq", "end", "start", "sinad"):
            drop(s[k], x[k])
        n = s["khz"][x["khz"]] - 1
        if n:
            s["khz"][x["khz"]] = n
        else:
            del s["khz"][x["khz"]]
        drop(self.starts, x["start"])
        if not s["seq"]:
            del self.by[c]

    def rows(self, now, live):
        """({caller: [first seq, last end, 24 h count, count, {khz}, best SINAD]}, oldest
        start or None) over the added transmissions and `live`, the ones still open."""
        cut = now - 86400
        out = {c: [s["seq"][0], s["end"][-1], len(s["start"]) - bisect.bisect_right(s["start"], cut),
                   len(s["seq"]), set(s["khz"]), s["sinad"][-1]] for c, s in self.by.items()}
        first = self.starts[0] if self.starts else None
        for x in live:
            if "_agg" in x or not self.eligible(x):
                continue
            first = x["start"] if first is None else min(first, x["start"])
            r = out.get(x["caller"])
            if r is None:
                out[x["caller"]] = [x["seq"], x["end"], int(x["start"] > cut), 1, {x["khz"]}, x["sinad"]]
            else:
                r[0], r[1], r[5] = min(r[0], x["seq"]), max(r[1], x["end"]), max(r[5], x["sinad"])
                r[2] += x["start"] > cut
                r[3] += 1
                r[4].add(x["khz"])
        return out, first


def drop(lst, v):
    """Take one v out of a sorted list."""
    i = bisect.bisect_left(lst, v)
    if i < len(lst) and lst[i] == v:
        del lst[i]


def load_labels(path):
    """Channel labels from a plan's record/voice HZ:LABEL tokens: {hz: label}."""
    labels = {}
    if not path:
        return labels
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                p = line.split()
                if len(p) < 2 or p[0] not in ("record", "voice"):
                    continue
                for tok in p[1:]:
                    hz, _, lab = tok.partition(":")
                    try:
                        if lab:
                            labels[int(float(hz))] = lab
                    except ValueError:
                        pass
    except OSError:
        pass
    return labels


class ScanLog:
    """State read from ale-scan.log: launcher start/stop, engine link, overloads,
    timeline restarts. Only counts and states are kept, never the lines."""

    SAY = re.compile(rb"^\[ale_scan_gangleri\] (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) (.*)$")
    VISIT = re.compile(rb", (engine|local), peak -?[0-9.]+ dBFS$")

    def __init__(self, path):
        self.tail = Tail(lambda: path if path and os.path.exists(path) else None, LOG_BACKLOG)
        self.since = None
        self.stopped = None
        self.link = None       # "up", "down" or None
        self.last_visit = None  # "engine" or "local"
        self.overloads = 0
        self.restarts = 0
        self.lines = 0

    def poll(self):
        for line in self.tail.poll():
            self.lines += 1
            m = self.SAY.match(line)
            if m:
                t = calendar.timegm(time.strptime(m.group(1).decode(), "%Y-%m-%dT%H:%M:%SZ"))
                msg = m.group(2)
                if msg.startswith(b"starting ale-scan") or msg.startswith(b"schedule mode"):
                    self.since, self.stopped = t, None
                    self.overloads = self.restarts = 0
                    self.link = self.last_visit = None
                elif msg.startswith(b"stopped"):
                    self.stopped = t
                continue
            if b"ale-scan: decoding on engine" in line:
                self.link = "up"
            elif b"; decoding here" in line or b"WWV block: engine link lost" in line:
                self.link = "down"
            elif b"ADC overload DETECTED" in line:
                self.overloads += 1
            elif b"rsp2 timeline restart" in line:
                self.restarts += 1
            else:
                v = self.VISIT.search(line.rstrip(b"\r"))
                if v:
                    self.last_visit = v.group(1).decode()


class LqaDb:
    """One service's rows only (tools/lqa_db.py; its service column is still named world): a
    database without the column (not yet migrated) is read as no data, and with no service named
    nothing is read."""

    def __init__(self, path, service=None):
        self.path, self.world = path, service
        self.next_at = 0
        self.rows = None
        self.err = None
        self.read_at = None

    def poll(self, now):
        if now < self.next_at:
            return
        self.next_at = now + LQA_DB_EVERY_S
        if not self.world:
            self.rows, self.err = None, "no service named (--lqa-service S)"
            return
        if not os.path.exists(self.path):
            self.rows, self.err = None, "no data"
            return
        try:
            db = sqlite3.connect(f"file:{self.path}?mode=ro", uri=True, timeout=0.2)
            try:
                if "world" not in {r[1] for r in db.execute("PRAGMA table_info(transmissions)")}:
                    self.rows, self.err = None, "no service column (lqa_db.py --migrate-service)"
                    return
                self.rows = db.execute(
                    "SELECT caller, MAX(end), SUM(start > ?), COUNT(*), COUNT(DISTINCT khz), MAX(sinad_mean) "
                    "FROM transmissions WHERE world = ? AND caller IS NOT NULL AND caller != '' "
                    "GROUP BY caller ORDER BY MAX(end) DESC LIMIT 200", (now - 86400, self.world)).fetchall()
            finally:
                db.close()
            self.err, self.read_at = None, now
        except sqlite3.Error as e:
            self.err = f"unreadable ({type(e).__name__})"


# ---- panels ------------------------------------------------------------------------
# Each returns a list of (text, style); style is "head", "warn" or None.

def head(name, note=""):
    return (f"== {name} " + (note + " " if note else "") + "=" * 4, "head")


def panel_clock(a, now, gps):
    out = []
    clock, cmt, cerr = read_json(os.path.join(a.wwv_dir, "clock.json"))
    wwv_ok = bool(clock and clock.get("confirmed") is True and num(clock, "t_unix") is not None
                  and num(clock, "utc_minus_anchor_s") is not None)
    gps_time = bool(gps and gps.get("_fresh") and gps.get("utc"))
    if wwv_ok:
        age = now - clock["t_unix"]
        state = f"clock set: WWV fix, age {fmt_age(age)}"
        if age > a.clock_max_h * 3600:
            state += f" (stale: older than {a.clock_max_h:g} h)"
    elif gps_time:
        state = f"clock set: GPS ({gps.get('source')})"
    else:
        state = "clock not set"
    a._clock = {"wwv": wwv_ok, "gps": gps_time and not wwv_ok, "set": wwv_ok or gps_time,
                "age": now - clock["t_unix"] if wwv_ok else None,
                "stale": wwv_ok and now - clock["t_unix"] > a.clock_max_h * 3600,
                "gps_src": gps.get("source") if gps_time else None, "sync_min": None}
    out.append(head("Clock", state))
    if wwv_ok:
        sig = num(clock, "sigma_ms")
        band = num(clock, "band_khz")
        s = f"WWV  offset {clock['utc_minus_anchor_s'] * 1e3:+.1f} ms"
        if sig is not None:
            s += f", sigma {sig:.1f} ms"
        if band is not None:
            s += f", band {band / 1e3:g} MHz"
        if num(clock, "count_ppm") is not None:
            s += f", TCXO {clock['count_ppm']:+.2f} ppm"
        out.append((s, "warn" if now - clock["t_unix"] > a.clock_max_h * 3600 else None))
    else:
        out.append((f"WWV  no fix ({cerr or 'not confirmed'})", "warn"))
    # A block in progress: anchor.json is written as it starts and wwv_live.log grows
    # while it runs; clock.json is replaced when it confirms.
    try:
        amt = os.stat(os.path.join(a.wwv_dir, "anchor.json")).st_mtime
        lmt = os.stat(os.path.join(a.wwv_dir, "wwv_live.log")).st_mtime
        if (cmt is None or amt > cmt) and now - lmt < WWV_LOG_LIVE_S:
            out.append((f"WWV sync: {(now - amt) / 60:.0f} min", None))
            a._clock["sync_min"] = (now - amt) / 60
    except OSError:
        pass
    hist = a._hist
    for line in hist.poll():
        try:
            r = json.loads(line)
        except ValueError:
            a._hist_bad += 1
            continue
        if isinstance(r, dict) and num(r, "t_unix") is not None:
            a._hist_last = r
            a._hist_n += 1
        else:
            a._hist_bad += 1
    r = a._hist_last
    if r is None:
        out.append(("WWV history  no data" if hist.mtime is None else "WWV history  no fix recorded", None))
    else:
        s = f"last fix {hms(r['t_unix'])} block {r.get('block', '?')}"
        if num(r, "count_err_ms") is not None:
            s += f", count_err {r['count_err_ms']:+.2f} ms"
            if num(r, "count_hours") is not None:
                s += f" after {r['count_hours']:.2f} h"
        else:
            s += ", count_err not recorded"
        if a._hist_bad:
            s += f" ({a._hist_bad} bad line(s) skipped)"
        out.append((s, None))
    return out


def read_gps(a, now):
    st, mt, err = read_json(a.gps)
    if st is None:
        return {"_err": err}
    hn = num(st, "host_ns")
    t = hn / 1e9 if hn is not None else mt
    st["_age"] = now - t
    st["_fresh"] = st["_age"] <= a.gps_stale_s
    return st


def panel_gps(a, now, st):
    if st.get("_err"):
        return [head("GPS", st["_err"])]
    note = "" if st["_fresh"] else f"stale ({fmt_age(st['_age'])})"
    out = [head("GPS", note)]
    warn = None if st["_fresh"] else "warn"
    sats = st.get("sats")
    s = f"fix {'yes' if st.get('fix') is True else 'no'}, sats {sats if isinstance(sats, int) else '-'}"
    dev = st.get("device") if isinstance(st.get("device"), dict) else {}
    if dev.get("connected") is False:
        s += ", device not connected"
    out.append((s, warn if st.get("fix") is True else "warn"))
    if num(st, "host_minus_utc_ms") is not None:
        s = f"host-UTC {st['host_minus_utc_ms']:+.3f} ms ({st.get('source')})"
        if num(st, "uncertainty_ms") is not None:
            s += f" +/- {st['uncertainty_ms']:.3f} ms"
    else:
        s = "host-UTC unknown (no PPS edge, no NMEA latency set)"
    if num(st, "pps_age_s") is not None:
        s += f", PPS {fmt_age(st['pps_age_s'])} ago"
    nm = st.get("nmea") if isinstance(st.get("nmea"), dict) else {}
    if num(nm, "host_minus_nmea_ms") is not None:
        s += f", host-NMEA {nm['host_minus_nmea_ms']:+.1f} ms"
    out.append((s, warn))
    return out


def panel_health(a, now, words):
    out = [head("Health")]
    hs = a._health = {"check": None, "problems": 0, "engine": None, "scanner": None, "link": None,
                      "overloads": 0, "gaps": 0}
    h, hmt, herr = read_json(a.health)
    if h is None:
        out.append((f"health check: {herr}", None))
    else:
        age = now - (num(h, "t") or hmt)
        stale = age > a.health_stale_s
        state = h.get("state") if isinstance(h.get("state"), str) else "?"
        out.append((f"health check: {state}" + (f", stale ({fmt_age(age)})" if stale else f", {fmt_age(age)} ago"),
                    "warn" if stale or state != "ok" else None))
        probs = h.get("problems") if isinstance(h.get("problems"), list) else []
        hs["check"], hs["problems"] = (state + (" (stale)" if stale else "")), len(probs)
        hs["check_ok"] = state == "ok" and not stale
        for p in probs[:4]:
            out.append(("  - " + str(p), "warn"))
    e, emt, eerr = read_json(a.engine_status)
    if e is not None:
        age = now - (num(e, "t") or emt)
        if age > a.engine_stale_s:
            out.append((f"engine: status stale ({fmt_age(age)})", "warn"))
        else:
            conn = e.get("connected") is True
            lf = num(e, "last_frame")
            s = "engine: front end " + ("connected" if conn else "NOT connected")
            if conn and lf is not None:
                s += f", last frame {fmt_age(now - lf)} ago"
            fe = e.get("front_end") if isinstance(e.get("front_end"), dict) else {}
            for k, lab in (("overloads_total", "overloads"), ("gap_visits", "lost-sample visits"),
                           ("local_visits", "local visits")):
                if num(fe, k) is not None:
                    s += f", {lab} {fe[k]:g}"
            out.append((s, None if conn else "warn"))
            hs["engine"] = conn
    elif a.engine_status_given:
        out.append((f"engine: {eerr}", None))
    sl = a._scan
    sl.poll()
    if sl.tail.mtime is None:
        out.append(("scanner log: no data", None))
    else:
        age = now - sl.tail.mtime
        if sl.stopped is not None:
            s = f"scanner: stopped {hms(sl.stopped)}"
            w = "warn"
        elif age > a.scan_stale_s:
            s = f"scanner: log stale ({fmt_age(age)})"
            w = "warn"
        else:
            s = "scanner: running" + (f" since {hms(sl.since)}" if sl.since else "")
            w = None
        hs["scanner"] = "stopped" if sl.stopped is not None else "stale" if age > a.scan_stale_s else "running"
        hs["scanner_text"] = s[len("scanner: "):]
        hs["link"], hs["overloads"] = sl.link, sl.overloads + sl.restarts
        link = {"up": "decoder link up", "down": "decoder link DOWN (decoding locally)"}.get(sl.link, "decoder link ?")
        if sl.last_visit:
            link += f", last visit {sl.last_visit}"
        out.append((f"{s}; {link}", w if sl.link != "down" else "warn"))
        out.append((f"ADC overloads {sl.overloads}, timeline restarts {sl.restarts}"
                    + (" since start" if sl.since else " in log tail"),
                    "warn" if sl.overloads or sl.restarts else None))
    n, gaps, local = words.last_hour(now)
    hs["gaps"] = gaps
    if n:
        out.append((f"last hour: {n} words, {gaps} with lost samples, {local} decoded locally",
                    "warn" if gaps else None))
    return out


def chan_label(khz, labels):
    """A channel by its plan label, else "unlisted"; never its frequency (v1.9: frequencies
    show only in the CHANNELS editor)."""
    try:
        return labels.get(int(round(float(khz) * 1000))) or gale_ctl.UNLISTED
    except (TypeError, ValueError):
        return gale_ctl.UNLISTED


def panel_calls(a, now, words, txs, labels):
    t = words.tail
    if t.path is None:
        return [head("Calls", "no data"), (f"no word log at {words.spec}", "warn")]
    note = f"{os.path.basename(t.path)}"
    if t.mtime is not None:
        note += f", written {fmt_age(now - t.mtime)} ago"
    out = [head("Calls", note)]
    if words.bad:
        out.append((f"{words.bad} malformed line(s) skipped", "warn"))
    if not txs:
        out.append(("no words yet", None))
        return out
    for x in reversed(txs[-a.calls:]):
        caller = x["caller"] or "?"
        called = ",".join(x["called"]) if x["called"] else "-"
        s = (f"{hms(x['start'])} {caller:>10} -> {called:<16} {x['kind']:<12} {chan_label(x['khz'], labels):>10}"
             f" {x['sinad']:5.1f} dB {len(x['words']):3d}w")
        if x["open"]:
            s += " (on air)"
        if x["message"]:
            s += "  " + x["message"]
        out.append((s, None))
    return out


def panel_lqa(a, now, txs):
    if a._lqa is not None:
        db = a._lqa
        db.poll(now)
        if db.rows is None:
            return [head("LQA", db.err or "no data")]
        note = os.path.basename(a.lqa_db)
        if db.err:
            note += f", {db.err}, last read {fmt_age(now - db.read_at)} ago"
        out = [head("LQA", note)]
        rows = db.rows
    else:
        by, first = a._words.station_rows(now)
        rows = [[c, max(0, r[1]), r[2], r[3], len(r[4]), max(-99.0, r[5]), r[0]] for c, r in by.items()]
        rows.sort(key=lambda r: (-r[1], r[6]))  # ties: first heard first, as a pass in order gives
        out = [head("LQA", "from the word log" + (f" since {hms(first)}" if first else ""))]
    if not rows:
        out.append(("no stations heard", None))
        return out
    out.append((f"{'station':<12} {'last heard':>10} {'24 h':>5} {'all':>5} {'ch':>3} {'best SINAD':>10}", None))
    for r in rows[:a.stations]:
        last = r[1] if isinstance(r[1], (int, float)) else 0
        best = f"{r[5]:.1f} dB" if isinstance(r[5], (int, float)) else "-"
        out.append((f"{str(r[0]):<12} {fmt_age(now - last) + ' ago':>10} {r[2] or 0:>5} {r[3] or 0:>5} "
                    f"{r[4] or 0:>3} {best:>10}", None))
    return out


def panel_control(a, now):
    """ale-scan's state from its control socket, and the last order's reply."""
    st = gale_ctl.send_command(a.control, "status", timeout=1.0)
    a._status = st
    a._shown_window = st.get("window") if st.get("ok") else None  # what `h` holds: the window on screen
    out = [head("Control", os.path.basename(a.control)), (gale_ctl.describe(st), None if st.get("ok") else "warn")]
    if a._msg:
        out.append((a._msg, None))
    return out


def panel_captures(a, now):
    """The newest captures; shown only when there are some. The pick follows its file
    as new captures push the list down."""
    caps = a._caplist.list(a.captures_n)
    a._caps = caps or []
    if not caps:
        a._sel_wav = None
        return []
    names = [c["wav"] for c in caps]
    if a._sel_wav in names:
        a._sel = names.index(a._sel_wav)
    else:
        a._sel = min(a._sel, len(caps) - 1)
        a._sel_wav = names[a._sel]
    out = [head("Captures", os.path.basename(a.captures.rstrip("/")))]
    for i, c in enumerate(caps):
        out.append((("> " if i == a._sel else "  ") + gale_ctl.capture_line(c), None))
    if a._play_msg:
        out.append((a._play_msg, None))
    return out


def help_line(a):
    """The M1 key line, kept for the Details view's layout."""
    if a.once and not a.control:
        return []  # a read-only dump has no keys to list
    keys = "q quit  j/k pick capture  a play  s stop"
    if a.control:
        keys += "  h hold here  H hold window  r release  c record  p plan"
    else:
        keys += "  (read only: no --control)"
    return [(keys, "head")]


def safe(fn, name, *args):
    try:
        return fn(*args)
    except Exception as e:  # a panel never takes the terminal down
        return [head(name, "error"), (f"panel error: {type(e).__name__}", "warn")]


def frame(a, now):
    """Poll every source once; returns the M1 panels (the Details view). The concept
    screen is built from the same poll by model()."""
    words = a._words
    words.poll()
    try:
        lmt = os.stat(a.plan).st_mtime if a.plan else None
    except OSError:
        lmt = None
    if lmt != a._plan_mtime:
        a._plan_mtime, a._labels = lmt, load_labels(a.plan)
    a._txs = words.transmissions(now)
    a._clock, a._health = {}, {}
    gps = safe(read_gps, "GPS", a, now)
    if isinstance(gps, list):
        gps = {"_err": "error"}
    a._gps = gps
    if not a.control:
        a._status = None
    panels = {
        "header": [(f"gale-term  {time.strftime('%Y-%m-%d %H:%M:%SZ', time.gmtime(now))} (host clock)  "
                    + ("control on" if a.control else "read only"), "head")],
        "clock": safe(panel_clock, "Clock", a, now, gps),
        "gps": safe(panel_gps, "GPS", a, now, gps),
        "health": safe(panel_health, "Health", a, now, words),
        "calls": safe(panel_calls, "Calls", a, now, words, a._txs, a._labels),
        "lqa": safe(panel_lqa, "LQA", a, now, a._txs),
        "control": safe(panel_control, "Control", a, now) if a.control else [],
        "captures": safe(panel_captures, "Captures", a, now),
        "help": help_line(a),
    }
    return panels


ORDER = ("header", "control", "clock", "gps", "health", "calls", "lqa", "captures", "help")


def layout(panels, height):
    """Lines that fit `height`: every panel but Calls in full (LQA cut to fit),
    Calls gets what is left. The key line is always the last."""
    help_ = panels.get("help", [])[:1]
    height = max(1, height - len(help_))
    fixed = sum(len(panels[k]) for k in ORDER if k not in ("calls", "lqa", "help"))
    lqa = panels["lqa"][:max(1, min(len(panels["lqa"]), (height - fixed) // 3))]
    room = max(1, height - fixed - len(lqa))
    calls = panels["calls"][:room]
    out = []
    for k in ORDER:
        if k != "help":
            out += calls if k == "calls" else lqa if k == "lqa" else panels[k]
    return out[:height] + help_


def dump(panels):
    return "\n".join(t for k in ORDER for t, _ in panels[k]) + "\n"


# ---- the concept screen ---------------------------------------------------------------
# Alex's UI concept (https://alex-pennington.github.io/pcale-ui-concept/), in text: a
# header with the state, Incoming and Messages on the left, Contacts and Call on the
# right, the Signal strip below, then a status line and the key line.



def load_addresses(path):
    """An address list: one ADDRESS [name ...] per line, # starts a comment. Returns
    ({address: name}, None), or ({}, "no file") / ({}, "unreadable"). Never typed on
    the unit: the file comes with the image."""
    out = {}
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                p = line.split("#", 1)[0].split(None, 1)
                if p and gale_msg.is_station(p[0].upper()):
                    out[p[0].upper()] = p[1].strip() if len(p) > 1 else ""
    except FileNotFoundError:
        return {}, "no file"
    except OSError:
        return {}, "unreadable"
    return out, None


class AddressFile:
    """An address list re-read when its file changes."""

    def __init__(self, path):
        self.path, self.key, self.addrs, self.err = path, None, {}, "no file"

    def poll(self):
        try:
            st = os.stat(self.path)
            key = (st.st_mtime_ns, st.st_size)
        except OSError:
            key = None
        if key != self.key:
            self.key = key
            self.addrs, self.err = load_addresses(self.path) if key else ({}, "no file")
        return self.addrs


NOT_PRINTABLE = re.compile(r"[^ -~]")


def printable(s):
    return NOT_PRINTABLE.sub("?", str(s))


CAP_NAME = re.compile(r"^(\d{8}T\d{6}Z)")
NOT_TEXT = re.compile(rb"[^\t\n\r -~]")
PAYLOAD_NAME = re.compile(r"^[^/]+\.m110[ad]\.\d+\.bin$")
PAYLOAD_CAP = 64 * 1024  # most payload bytes read to show one message
# Harris voice modes: the vocoder runs at the mode's own rate (tools/m110a_check.py:93-101).
HARRIS_VOICE_BPS = {"600H": 600, "1200H": 1200, "2400V": 2400}
MELPE1200_FRAME_S = 0.0675  # one MELPe 1200 frame (tools/m110a_check.py:99)
# What a modem message carries in place of a content verdict: its bytes passed the modem's
# probe-quality gate and nothing has compared them with what was sent (gale-rx's re-encode
# check runs on gale-rx's own recordings only, tools/gale_rx.py:2078-2083).
UNCHECKED = "UNVERIFIED: modem quality only, not content-checked"
SENDER_WINDOW_S = 30.0  # ale-engine captures for LINK_HOLD_S after a call (src/data_capture.h:42)
SENDER_SLACK_S = 2.0  # a call may end this much after the burst's measured start


def payload_text(data):
    """The payload as one line of text when every byte is printable ASCII (tab, CR and LF
    become spaces), else None. Bytes that are not text are never shown."""
    if not data or NOT_TEXT.search(data):
        return None
    return " ".join(data.decode("ascii").split()) or None


def read_payload(dirpath, name, sha=None):
    """(bytes, None) of a payload file beside a capture, or (None, why not)."""
    if not isinstance(name, str) or not PAYLOAD_NAME.match(name) or os.path.basename(name) != name:
        return None, "no payload file"
    try:
        with open(os.path.join(dirpath, name), "rb") as f:
            data = f.read(PAYLOAD_CAP + 1)
    except OSError:
        return None, "payload file missing"
    if len(data) > PAYLOAD_CAP:
        return None, "too long to show"
    if isinstance(sha, str) and hashlib.sha256(data).hexdigest() != sha:
        return None, "payload file does not match its verdict"
    return data, None


def voice_text(mode, bits=None, frames=None, nbytes=None):
    bps = HARRIS_VOICE_BPS.get(mode)
    if bits and bps:
        return f"voice, {bits / bps:.1f} s"
    if frames:
        return f"voice, {frames * MELPE1200_FRAME_S:.1f} s"
    return f"voice, {nbytes} bytes" if nbytes is not None else "voice"


def modem_body(v, dirpath):
    """What Messages shows of one decoded burst of CAPTURE.modems.json
    (tools/modem_verdict.py:7-19): its payload as text when it is text, else
    "N bytes binary", or "voice, N s" for Harris vocoder bits."""
    mode = str(v.get("mode", ""))
    n = num(v, "payload_bytes")
    n = num(v, "bytes") if n is None else n
    if v.get("payload_kind") == "harris vocoder":
        return voice_text(mode, bits=num(v, "payload_bits"), nbytes=n)
    data, why = read_payload(dirpath, v.get("payload_file"), v.get("sha256"))
    if data is None:
        return f"{n if n is not None else '?'} bytes, {why}"
    return data_text(data)


def codec2(data):
    """data when it is a Codec2 payload (gale_voice's .c2 header), else None."""
    return data if gale_voice is not None and data and gale_voice.parse_header(data) else None


def data_text(data):
    """A payload in one line: Codec2 voice, else text, else "N bytes binary"."""
    if codec2(data):
        return gale_voice.describe(data)
    t = payload_text(data)
    return t if t is not None else f"{len(data)} bytes binary"


def modem_voice(v, dirpath):
    """The Codec2 payload of one decoded burst, or None."""
    if v.get("payload_kind") != "user data":
        return None
    data, _ = read_payload(dirpath, v.get("payload_file"), v.get("sha256"))
    return codec2(data)


class Verdicts:
    """Modem verdicts beside the captures, for Messages. CAPTURE.modems.json with its
    payload files CAPTURE.m110a.N.bin / CAPTURE.m110d.N.bin (tools/modem_verdict.py, run by
    ale-engine --on-capture as each capture closes), and the older CAPTURE.m110a.json
    (tools/m110a_check.py) and CAPTURE.m110d.json. A capture with a modems.json is read from
    it alone: its m110a.json holds the same bursts. Re-read only when the directory or a
    file changes."""

    RESTAT_S = 10.0  # a verdict rewritten in place (same name) is seen within this
    SUFFIXES = (".modems.json", ".m110a.json", ".m110d.json")

    def __init__(self, cap_dir):
        self.dir, self.dkey, self.files, self.msgs = cap_dir, None, {}, []
        self.next_stat = 0.0

    def poll(self, now=None):
        now = time.time() if now is None else now
        try:
            st = os.stat(self.dir)
            dkey = st.st_mtime_ns
            names = [e.name for e in os.scandir(self.dir)
                     if e.name.endswith(self.SUFFIXES)] if dkey != self.dkey else None
        except OSError:
            self.dkey, self.files, self.msgs = None, {}, []
            return self.msgs
        if names is None and (not self.files or now < self.next_stat):
            return self.msgs
        self.next_stat = now + self.RESTAT_S
        if names is not None:
            self.dkey = dkey
            self.files = {n: self.files.get(n) for n in sorted(names)[-300:]}
        changed = False
        for n in list(self.files):
            p = os.path.join(self.dir, n)
            try:
                k = os.stat(p).st_mtime_ns
            except OSError:
                self.files.pop(n)
                changed = True
                continue
            old = self.files[n]
            if old is None or old[0] != k:
                self.files[n] = (k, self.read(p, n))
                changed = True
        if changed or names is not None:
            new = {n[:-len(".modems.json")] for n in self.files if n.endswith(".modems.json")}
            self.msgs = [m for n, v in self.files.items() if v
                         and (n.endswith(".modems.json") or n[:-len(".m110a.json")] not in new) for m in v[1]]
        return self.msgs

    @staticmethod
    def read(path, name):
        try:
            with open(path, "rb") as f:
                d = json.loads(f.read(1 << 20))
        except (OSError, ValueError):
            return []
        if not isinstance(d, dict):
            return []
        modems = name.endswith(".modems.json")
        base = path[: -len(".modems.json" if modems else ".m110a.json")]
        side, _, _ = read_json(base + ".json")
        t0 = num(side, "utc_start_unix") if side else None
        if t0 is None:
            m = CAP_NAME.match(name)
            t0 = calendar.timegm(time.strptime(m.group(1), "%Y%m%dT%H%M%SZ")) if m else None
        khz = num(side, "khz") if side else None
        out = []
        if modems:
            for v in d.get("verdicts") if isinstance(d.get("verdicts"), list) else ():
                if not isinstance(v, dict) or v.get("success") not in (1, True):
                    continue
                wave = v.get("waveform") if v.get("waveform") in ("110A", "110D") else "modem"
                r = Verdicts.msg(t0, num(v, "start_s"), wave, v.get("mode"), modem_body(v, os.path.dirname(path)), khz)
                c2 = modem_voice(v, os.path.dirname(path))
                if c2:
                    r["c2"], r["c2_from"] = c2, v.get("payload_file")
                out.append(r)
            return out
        if not isinstance(d.get("messages"), list):
            return []
        wave = "110D" if name.endswith(".m110d.json") else "110A"
        for m in d["messages"]:
            if not isinstance(m, dict) or m.get("success") not in (None, 1, True):
                continue
            mode = str(m.get("mode", ""))
            body, c2 = None, None
            if isinstance(m.get("hex"), str) and m["hex"]:
                try:
                    data = bytes.fromhex(m["hex"])
                except ValueError:
                    data = None
                if data is not None and mode in HARRIS_VOICE_BPS:
                    fr = re.match(r"MELPe 1200, (\d+) frames", str(m.get("voice", "")))
                    body = voice_text(mode, frames=int(fr.group(1)) if fr else None, nbytes=len(data))
                elif data is not None:
                    body, c2 = data_text(data), codec2(data)
            if body is None:
                if not isinstance(m.get("text"), str) or not m["text"].strip():
                    continue
                body = printable(m["text"].strip())
            r = Verdicts.msg(t0, num(m, "start_s"), wave, mode, body, khz)
            if c2:
                r["c2"], r["c2_from"] = c2, os.path.basename(path)
            out.append(r)
        return out

    @staticmethod
    def msg(t0, start_s, wave, mode, body, khz):
        """One modem message. "check" says how far its bytes are known to be right: the
        modem's success alone is its probe-quality gate, not a check of the bytes (110A has
        no CRC; a 110D verdict's success is m110d_rx's payload=decoded with wid_checksum=ok,
        and Inference: that checksum is the wave ID's), and no file gale-term reads carries
        a content verdict (tools/modem_verdict.py:7-19)."""
        w = wave + " " + printable(mode if mode else "?")
        return {"t": (t0 + (start_s or 0.0)) if t0 is not None else None, "sender": w, "wave": w,
                "text": body, "khz": khz, "src": wave, "check": UNCHECKED}


def join_sender(r, by_khz):
    """(the call r's sender is joined to or None, whether that can still change). It can
    only while the walk reached the channel's last transmission, which may still grow."""
    if r.get("t") is None or r.get("khz") is None:
        return None, False
    starts, txs = by_khz.get(round(r["khz"], 3), ((), ()))
    j = bisect.bisect_right(starts, r["t"] + SENDER_SLACK_S) - 1
    live = j >= len(txs) - 1
    for _ in range(64):  # the window holds a handful of transmissions on one channel
        if j < 0:
            break
        x = txs[j]
        if x["end"] < r["t"] - SENDER_WINDOW_S:
            break
        if x["kind"] == "call" and x["caller"] and x["end"] <= r["t"] + SENDER_SLACK_S:
            return x, live
        j -= 1
    return None, live


def infer_senders(msgs, by_khz, cache=None):
    """Modem messages with the sender joined from the ALE words: the caller of the last
    call on the capture's channel that ended at most SENDER_WINDOW_S before the burst (or
    SENDER_SLACK_S after it). The sender is shown with a trailing "?" (inferred, not
    decoded) and the waveform and mode move into the text. Without a match the sender
    column keeps the waveform and mode. by_khz: Words.by_khz, the transmissions per
    channel in arrival order. cache (a dict, kept by the caller) holds each message's
    result until its channel gets a new transmission or its last one grows."""
    out, keep = [], {}
    for r in msgs:
        ch = by_khz.get(round(r["khz"], 3)) if r.get("khz") is not None else None
        key = (len(ch[1]), ch[1][-1]["end"]) if ch and ch[1] else None
        c = cache.get(id(r)) if cache is not None else None
        if c is not None and c[0] is r and (not c[2] or c[3] == key):
            res = c[1]
        else:
            hit, live = join_sender(r, by_khz)
            res = dict(r, sender=hit["caller"] + "?", text=f"{r['wave']}: {r['text']}", inferred=True) if hit else r
            c = (r, res, live, key)
        keep[id(r)] = c
        out.append(res)
    if cache is not None:
        cache.clear()
        cache.update(keep)
    return out


class Sent:
    """Messages queued from the Send screen: TX_DIR/<UTC>-<MODE>.json beside its WAV and
    payload (gale_ctl.poll_send). Re-read only when the directory changes."""

    def __init__(self, tx_dir):
        self.dir, self.dkey, self.msgs = tx_dir, None, []

    def poll(self):
        try:
            dkey = os.stat(self.dir).st_mtime_ns
        except OSError:
            self.dkey, self.msgs = None, []
            return self.msgs
        if dkey == self.dkey:
            return self.msgs
        self.dkey = dkey
        try:
            names = sorted(e.name for e in os.scandir(self.dir) if e.name.endswith(".json")
                           and not e.name.startswith("."))[-100:]
        except OSError:
            names = []
        out = []
        for n in names:
            d, _, _ = read_json(os.path.join(self.dir, n))
            base = n[:-5]
            if not d or d.get("wav") != base + ".wav" or not os.path.isfile(os.path.join(self.dir, base + ".wav")):
                continue
            data, why = read_payload_tx(self.dir, d.get("payload_file"), base)
            body = data_text(data) if data is not None else why
            mode = printable(d.get("mode", "?"))
            r = {"t": num(d, "unix"), "sender": "sent", "wave": f"110A {mode}",
                 "text": f"110A {mode} {printable(d.get('state', gale_ctl.QUEUED))}: {body}",
                 "khz": None, "src": "TX"}
            if data is not None and codec2(data):
                r["c2"], r["c2_from"] = data, base + ".bin"
            out.append(r)
        self.msgs = out
        return out


CORE_PRECS = tuple(gale_msg.PRECS)  # Z, O, P, R: the Send screen's list, in this order


CORE_LOG_KEEP = 50       # core log lines kept for the screen
CORE_REFRESH_S = 30.0    # list and queue asked again at least this often, the log quiet or not


def core_state():
    """What gale-term keeps between polls of the core: the log since the last seen seq,
    and the list and queue as last fetched."""
    return {"after": 0, "log": deque(maxlen=CORE_LOG_KEEP), "list": None, "queue": [], "counts": None,
            "at": 0.0, "down": False}


def core_poll(a):
    """The message core's status, newest messages, queue and new log lines, or None
    without --core-port. Each poll asks status and the log after the last seen seq (two
    loopback requests); list and queue are asked again only when the log moved, the
    counts changed, or CORE_REFRESH_S passed. Messages: dicts in the Messages panel's
    shape, src CORE; a queued one carries its place in the sending order."""
    if not a.core_port:
        return None
    c = a._core
    st = gale_msg.status(a.core_port)
    if st.get("ok"):
        training_seen(a, st)  # may drop the cache: one store's messages never show in the other
    out = {"st": st, "msgs": [], "err": None, "queue": [], "log": c["log"]}
    if st.get("ok") and st.get("setup_needed") is True:  # first start: SETUP before anything else
        if not a._frm["first_run"]:
            first_run_open(a)
        out["setup"] = True
        return out
    if not st.get("ok"):
        c["down"] = True
        return out
    if c["down"]:  # back after a gap: it may have restarted, and its log seq with it
        c.update(core_state())
    lg = gale_msg.log(a.core_port, c["after"])
    new = []
    if lg.get("ok"):
        new = [e for e in (lg.get("events") or []) if isinstance(e, dict)]
        c["log"].extend(new)
        try:
            c["after"] = max(c["after"], int(lg.get("last", c["after"])))
        except (TypeError, ValueError):
            pass
    counts = tuple(st.get(k) for k in ("queued", "sent", "acked", "failed", "received"))
    t = time.monotonic()
    if c["list"] is None or new or counts != c["counts"] or t - c["at"] >= CORE_REFRESH_S:
        r = gale_msg.listing(a.core_port, a.core_n)
        q = gale_msg.queue(a.core_port, a.core_n)
        c["list"] = r if r.get("ok") else None
        c["queue"] = [m for m in (q.get("messages") or []) if isinstance(m, dict)] if q.get("ok") else []
        c["counts"], c["at"] = counts, t
        if not r.get("ok"):
            out["err"] = str(r.get("error", "no list"))
    out["queue"] = c["queue"]
    place = {m.get("id"): i + 1 for i, m in enumerate(c["queue"])}
    for m in ((c["list"] or {}).get("messages") or [])[:a.core_n]:
        if isinstance(m, dict):
            out["msgs"].append(core_message(m, place.get(m.get("id"))))
    return out


def core_message(m, place=None):
    inbound = m.get("direction") != "out"
    prec = str(m.get("prec", "?"))[:1]
    state = printable(m.get("state", "?")) + (f" #{place}" if place else "")
    try:
        t = float(m.get("updated_at"))
    except (TypeError, ValueError):
        t = None
    body = printable(" ".join(str(m.get("body", "")).split()))
    who = printable(m.get("from", "?")) if inbound else "to " + printable(m.get("to", "?"))
    flag = state.startswith("failed") or (inbound and prec in ("Z", "O"))
    return {"t": t, "sender": who, "text": f"core {gale_msg.PRECS.get(prec, prec)} {state}: {body}", "khz": None,
            "src": "CORE", "flag": flag}


def core_log_line(e):
    """One core log event on one line: time, message id, text."""
    try:
        t = float(e.get("ts"))
    except (TypeError, ValueError):
        t = None
    mid = printable(e.get("id") or "")
    return f"{hm(t)} " + (f"{mid} " if mid else "") + printable(" ".join(str(e.get("text", "")).split()))


def core_note(core):
    """The core's queue counts for the Messages header, or why there are none."""
    st = core["st"]
    if not st.get("ok"):
        err = str(st.get("error", ""))
        return "core " + ("not running" if "not running" in err else "no reply" if "reply" in err or "Timeout" in err
                          else "error")
    note = (f"core q{st.get('queued', 0)} s{st.get('sent', 0)} a{st.get('acked', 0)} "
            f"f{st.get('failed', 0)} in{st.get('received', 0)}")
    net = core_net(st)
    return note + "  " + net if net else note


def core_net(st):
    """The core's net in a few words: the open one, else a scheduled one due or coming
    (status "net" and "next_net", the core's docs/api.md), else None."""
    net = st.get("net")
    if net:
        return f"net {printable(net)[:12]} open"
    n = st.get("next_net")
    if not isinstance(n, dict) or not n.get("name"):
        return None
    when = "due " if n.get("state") == "due" else "next "
    return f"{when}{printable(n.get('name'))[:20]} {hm(n.get('start'))}"


def read_payload_tx(tx_dir, name, base):
    if name != base + ".bin":
        return None, "no payload file"
    try:
        with open(os.path.join(tx_dir, name), "rb") as f:
            data = f.read(PAYLOAD_CAP + 1)
    except OSError:
        return None, "payload file missing"
    return (data, None) if len(data) <= PAYLOAD_CAP else (None, "too long to show")


def model(a, now):
    """Everything the concept screen shows, from one poll of the sources."""
    panels = frame(a, now)
    m = {"now": now, "panels": panels}
    own = a._own.poll()
    favs = a._favs.poll()
    m["own"], m["favs"] = own, favs
    st = a._status if a.control else None
    m["ctl"] = st if st and st.get("ok") else None
    hs, ck, gps = a._health or {}, a._clock or {}, a._gps or {}
    # Scanning: ale-scan answers on its socket, or its log shows it running, or the
    # engine has a front end connected.
    up, why = False, "no scanner seen: no socket, scanner log or engine status"
    if m["ctl"]:
        up = m["ctl"].get("state") != "stopping"
        why = f"scanner {m['ctl'].get('state', '?')}"
    elif hs.get("scanner") == "running":
        up, why = True, "scanner log: running"
    elif hs.get("engine"):
        up, why = True, "engine: front end connected"
    elif hs.get("scanner"):
        why = "scanner " + hs.get("scanner_text", hs["scanner"])
    elif hs.get("engine") is False:
        why = "engine: front end not connected"
    elif st is not None and not st.get("ok"):
        why = gale_ctl.describe(st)
    m["up"], m["up_why"] = up, why
    # No radio: the launcher waits without a radio and says why in radio.json. A scanner
    # seen up wins over the file, which stays as it was last written.
    r, _, _ = read_json(a.radio)
    m["no_radio"] = None
    if not up and r is not None and r.get("radio") == "no radio":
        m["no_radio"] = printable(str(r.get("why") or "no reason given"))
    # Incoming: a call to one of our own addresses heard in the last --incoming-s.
    inc = None
    if own:  # the newest; transmissions on several channels interleave, so every one is looked at
        for x in a._txs:
            if (now - x["end"] <= a.incoming_s and x["kind"] in ("call", "call-partial")
                    and any(c in own for c in x["called"]) and (inc is None or x["end"] > inc["end"])):
                inc = x
    m["incoming"] = inc
    m["link"] = None  # link control is stage 6: never linked before it
    # No data: --dir (the data partition on the unit) is missing or read-only. Nothing
    # is logged there, so it wins over every state but Linked.
    m["no_data"] = dir_problem(a.dir)
    m["state"] = ("Linked" if m["link"] else "No data" if m["no_data"] else "Incoming" if inc
                  else "Scanning" if up else "No radio" if m["no_radio"] else "Idle")
    # Messages: AMD from the word log, modem verdicts beside the captures (sender joined
    # from the calls on their channel), and what the Send screen queued.
    msgs = []
    for x in a._txs:
        for t in x.get("amd") or ():
            msgs.append({"t": x["start"], "sender": x["caller"] or "?", "text": printable(t), "khz": x["khz"],
                         "src": "AMD", "to": x["called"]})
    msgs += infer_senders(a._verdicts.poll(now), a._words.by_khz, a._join_cache)
    send_poll(a)
    key6a_poll(a)
    voice_poll(a)
    msgs += a._sent.poll()
    m["core"] = core_poll(a)
    if m["core"]:
        msgs += m["core"]["msgs"]
    msgs.sort(key=lambda r: r["t"] or 0, reverse=True)
    m["messages"] = msgs
    # Contacts: stations heard (LQA database, else the word log), favourites starred.
    m["contacts"], m["contacts_src"] = contacts(a, now, favs)
    # Signal strip.
    last = a._words.words[-1] if a._words.words else None
    m["last_word"] = last
    m["clock"], m["gps"], m["health"] = ck, gps, hs
    return m


def contacts(a, now, favs):
    rows, src = [], ""
    lq = a._lqa
    if lq is not None and lq.rows is not None:
        src = os.path.basename(a.lqa_db)
        for r in lq.rows:
            rows.append({"addr": str(r[0]), "last": r[1] if isinstance(r[1], (int, float)) else None,
                         "q": r[5] if isinstance(r[5], (int, float)) else None, "n24": r[2] or 0})
    elif lq is not None:
        src = lq.err or "no data"
    else:
        src = "word log"
        by, _ = a._words.station_rows(now)
        rows = sorted(({"addr": c, "last": max(0, r[1]), "q": r[5], "n24": r[2], "_seq": r[0]}
                       for c, r in by.items()), key=lambda r: (-r["last"], r["_seq"]))
        for r in rows:
            del r["_seq"]
    heard = {r["addr"] for r in rows}
    for r in rows:
        r["fav"] = r["addr"] in favs
        r["name"] = favs.get(r["addr"], "")
    for addr, name in favs.items():
        if addr not in heard:
            rows.append({"addr": addr, "last": None, "q": None, "n24": 0, "fav": True, "name": name})
    return rows, src


# Box-drawing cells are kept as these characters, drawn with curses' ACS line set on the
# console and as ASCII in --once.
BOX_ASCII = {"─": "-", "│": "|", "┌": "+", "┐": "+", "└": "+", "┘": "+"}


class Canvas:
    """A w x h grid of (character, style) cells."""

    def __init__(self, w, h, style="normal"):
        self.w, self.h = w, h
        self.cells = [[(" ", style)] * w for _ in range(h)]
        self.hits = []  # (y, x0, x1, (kind, value), help): what a click there does (mouse)

    def put(self, y, x, text, style="normal", maxw=None):
        if not 0 <= y < self.h:
            return 0
        lim = self.w - x if maxw is None else min(maxw, self.w - x)
        if x < 0:
            text, lim, x = str(text)[-x:], lim + x, 0
        text = printable(str(text)[:max(0, lim)])
        if text:
            self.cells[y][x:x + len(text)] = [(ch, style) for ch in text]
        return len(text)

    def segs(self, y, x, segs, maxw=None):
        """Put [(text, style), ...] one after another; returns the width used."""
        lim = self.w - x if maxw is None else maxw
        used = 0
        for t, st in segs:
            if used >= lim:
                break
            used += self.put(y, x + used, t, st, lim - used)
        return used

    def box(self, y, x, h, w, title="", tstyle="title", note="", nstyle="dim"):
        if h < 2 or w < 2:
            return
        for i in range(1, w - 1):
            self._cell(y, x + i, "─")
            self._cell(y + h - 1, x + i, "─")
        for j in range(1, h - 1):
            self._cell(y + j, x, "│")
            self._cell(y + j, x + w - 1, "│")
        for (yy, xx), c in (((y, x), "┌"), ((y, x + w - 1), "┐"), ((y + h - 1, x), "└"), ((y + h - 1, x + w - 1), "┘")):
            self._cell(yy, xx, c)
        if title:
            n = self.put(y, x + 2, f" {title.upper()} ", tstyle, w - 4)
            if note and n < w - 6:
                self.put(y, x + 2 + n, f"{note} ", nstyle, w - 4 - n)

    def _cell(self, y, x, c):
        if 0 <= y < self.h and 0 <= x < self.w:
            self.cells[y][x] = (c, "border")

    def text(self):
        return "\n".join("".join(BOX_ASCII.get(c, c) for c, _ in row).rstrip() for row in self.cells) + "\n"

    def runs(self, y):
        """Row y as [(x, text, style)], cells of one style merged; border runs apart."""
        out, row = [], self.cells[y]
        x = 0
        while x < self.w:
            st = row[x][1]
            j = x
            while j < self.w and row[j][1] == st:
                j += 1
            out.append((x, "".join(c for c, _ in row[x:j]), st))
            x = j
        return out


def fit(segs, width, sep=" | ", sep_style="dim"):
    """Join (text, style) segments, in priority order of their place in the list,
    dropping the last ones that do not fit `width`."""
    keep = list(segs)
    while keep:
        n = sum(len(t) for t, _ in keep) + len(sep) * (len(keep) - 1)
        if n <= width or len(keep) == 1:
            break
        keep.pop()
    out = []
    for i, sg in enumerate(keep):
        if i:
            out.append((sep, sep_style))
        out.append(sg)
    return out


STATE_STYLE = {"Idle": "idle", "Scanning": "scanning", "Incoming": "incoming", "Linked": "linked",
               "No radio": "error", "No data": "error"}


def hm(t):
    try:
        return time.strftime("%H:%MZ", time.gmtime(t))
    except (OverflowError, OSError, ValueError, TypeError):
        return "--:--Z"


def wrap(text, width, lines):
    out, rest = [], text
    while rest and len(out) < lines:
        if len(rest) <= width:
            out.append(rest)
            break
        cut = rest.rfind(" ", 0, width + 1)
        cut = cut if cut > width // 2 else width
        out.append(rest[:cut].rstrip())
        rest = rest[cut:].lstrip()
    return out


def draw_header(c, a, m):
    c.put(0, 0, " " * c.w, "header")
    c.put(0, 1, "GALE-TERM", "brand")
    if c.w >= 100:
        c.put(0, 12, "Automatic Link Establishment", "header_dim")
    st = m["state"]
    right = [(f" * {st.upper()} ", STATE_STYLE[st]), ("  ", "header"), ("? Guide", "header_key"), ("  ", "header"),
             ("O Settings", "header_key"),
             ("  ", "header"), ("F1 Help", "header_key"), (" ", "header")]
    n = sum(len(t) for t, _ in right)
    x = max(11, c.w - n)
    if a.core_port:  # the spec's line 1: the station call (the core's status) and the UTC clock, before the state
        call = printable(((m.get("core") or {}).get("st") or {}).get("station") or "-")
        clock = time.strftime("%H:%M:%SZ", time.gmtime(m["now"]))
        left = 12 + (len("Automatic Link Establishment") + 1 if c.w >= 100 else 0)
        for t in (f"{call}  {clock}", clock):  # too narrow for both: the clock alone
            if x - len(t) - 1 >= left:
                c.put(0, x - len(t) - 1, t, "header_dim")
                break
    c.segs(0, x, right)
    for t, _ in right:  # the header's keys are clickable, as a key line's are
        if t in ("? Guide", "O Settings", "F1 Help"):
            k_, label = t.split(" ", 1)
            c.hits.append((0, x, x + len(t), ("key", k_), f"{k_}: {label.lower()}"))
        x += len(t)


UNLISTED = gale_ctl.UNLISTED  # a channel with no label: never its frequency (v1.9)


def window_labels(ctl):
    """The window's channels by name, from the scanner status's channel_labels (Tyr's
    fields; channels_khz is deprecated and never read for a name): a label, or "unlisted"
    for a channel with none. Without channel_labels, "unlisted" once per channel the status
    counts (channels), else none."""
    labs = ctl.get("channel_labels")
    if isinstance(labs, list):
        return [printable(x).strip() if isinstance(x, str) and x.strip() else UNLISTED for x in labs]
    n = ctl.get("channels")
    return [UNLISTED] * n if isinstance(n, int) and not isinstance(n, bool) and 0 < n <= 64 else []


def word_label(w, labels):
    """A word's channel by its plan label, else "unlisted"; never its frequency."""
    return chan_label(w.get("khz"), labels)


def window_line(a, m):
    ctl = m["ctl"]
    if ctl and ctl.get("state") == "wwv":
        return "WWV clock sync (ALE goes on alongside)"
    if ctl and isinstance(ctl.get("window"), int) and ctl.get("window"):
        names = ", ".join(window_labels(ctl))
        s = f"window {ctl['window']}/{ctl.get('windows', '?')}"
        if ctl.get("state") in ("held", "recording"):
            s += f" {ctl['state']}"
        return s + (f": {names}" if names else "")
    w = m["last_word"]
    if w:
        return f"last word: w{w.get('window', '?')} {word_label(w, a._labels)}, {fmt_age(m['now'] - w['unix'])} ago"
    return "window: not known (no --control, no words yet)"


def draw_incoming(c, a, m, y, x, h, w):
    inc = m["incoming"]
    title = "Incoming" if inc else "Scanning" if m["up"] else "Incoming"
    c.box(y, x, h, w, title, "incoming" if inc else "title")
    iw = w - 4
    rows = []
    if m["no_data"]:
        rows.append([(f"No data partition - --dir {m['no_data']}", "error")])
        rows.append([(a.dir, "dim")])
        rows.append([("nothing is logged; the panels show only what is already read", "dim")])
    if inc:
        to = ",".join(t for t in inc["called"] if t in m["own"]) or ",".join(inc["called"])
        rows.append([("INCOMING CALL  ", "incoming"), (inc["caller"] or "?", "bright"), (f" -> {to}", "normal")])
        name = m["favs"].get(inc["caller"] or "", "")
        rows.append([(f"{hms(inc['start'])} {chan_label(inc['khz'], a._labels)}, {inc['sinad']:.1f} dB, "
                      f"{fmt_age(m['now'] - inc['end'])} ago" + (f"  {name}" if name else ""), "normal")])
        rows.append([("[ Answer ]", "inactive"), ("  ", "normal"), ("[ Decline ]", "inactive"),
                     ("  link control: stage 6", "dim")])
    elif m["up"]:
        rows.append([("Scanning - waiting for incoming calls...", "accent")])
        rows.append([(window_line(a, m), "normal")])
    elif m["no_radio"]:
        rows.append([("No radio - " + m["no_radio"], "error")])
        rows.append([("the scanner waits for a radio; nothing is heard", "dim")])
    else:
        rows.append([("Idle - the scanner is not running", "idle")])
        rows.append([(m["up_why"], "dim")])
    if not inc:
        if m["own"]:
            rows.append([("own address " + ", ".join(sorted(m["own"])), "dim")])
        else:
            f = os.path.basename(a.own)
            rows.append([("no own address (" + (f"no {f}" if a._own.err == "no file" else f"{f} {a._own.err}")
                          + ")", "dim")])
    yy = y + 1
    for r in rows:
        # A row of one piece wraps; the last row keeps its place when the box is full.
        parts = wrap(r[0][0], iw, 2) if len(r) == 1 else [None]
        for ln in parts:
            if yy >= y + h - 1:
                break
            if ln is None:
                c.segs(yy, x + 2, r, iw)
            else:
                c.put(yy, x + 2, ln, r[0][1], iw)
            yy += 1


def draw_messages(c, a, m, y, x, h, w):
    msgs = m["messages"]
    note = f"{len(msgs)}" if msgs else ""
    if m.get("core"):
        note = (note + "  " if note else "") + core_note(m["core"])
    c.box(y, x, h, w, "Messages", "title", note)
    iw = w - 4
    room = h - 3  # the last inner row holds Send
    log = (m.get("core") or {}).get("log")
    if log and room >= 3:  # the core's newest log line, above Send
        room -= 1
        c.segs(y + h - 3, x + 2, [("core log ", "dim"), (core_log_line(log[-1]), "normal")], iw)
    yy = y + 1
    if not msgs:
        src = ("AMD in the word log" + (", modem verdicts" if os.path.isdir(a.captures) else "")
               + (", the message core" if a.core_port else ""))
        c.put(yy, x + 2, "no messages yet", "dim", iw)
        c.put(yy + 1, x + 2, f"from {src}", "dim", iw) if room > 1 else None
    for r in msgs:
        if yy >= y + 1 + room:
            break
        who = printable(r["sender"])[:12]
        headw = 7 + 13
        tw = max(10, iw - headw)
        left = y + 1 + room - yy
        most = 4 if r["src"] == "TX" else 3  # a queued send leads with its state, then the text
        style = "calling" if r.get("flag") else "bright"
        rows = []
        if r.get("check"):  # a modem message: the label leads, so no row of it reads as a verified receipt
            rows = [(ln, "calling") for ln in wrap(r["check"], tw, min(2, left))]
            most, style = 4, "normal"
        rows += [(ln, style) for ln in wrap(r["text"], tw, max(0, min(most, left) - len(rows)))]
        c.put(yy, x + 2, hm(r["t"]), "dim")
        c.put(yy, x + 9, f"{who:<12}", "accent")
        for i, (ln, st) in enumerate(rows):
            c.put(yy + i, x + 2 + headw, ln, st, iw - headw)
        yy += max(1, len(rows))
    if a._send_route == "core":  # with --core-port: the core queues it, acks and logs it
        up = ((m.get("core") or {}).get("st") or {}).get("ok")
        c.segs(y + h - 2, x + 2, [("[ Send ]", "key"), (" t", "key"),
                                  ("  through the message core", "dim") if up else ("  core not running", "error"),
                                  ("  m", "key"), (" inbox", "dim")], iw)
    elif gale_ctl.gale_tx_found(a.gale_tx):
        c.segs(y + h - 2, x + 2, [("[ Send ]", "key"), (" t", "key"), ("  file only, not keyed: stage 6a", "dim")], iw)
    else:
        c.segs(y + h - 2, x + 2, [("[ Send ]", "inactive"), ("  gale-tx not found", "error")], iw)


def draw_contacts(c, a, m, y, x, h, w):
    rows = m["contacts"]
    iw = w - 4
    note = m["contacts_src"]
    long_note = len(note) > iw - len(" CONTACTS ") - 1
    c.box(y, x, h, w, "Contacts", "title", "" if long_note else note)
    if long_note:  # an error too long for the title goes on the first rows
        for ln in wrap("LQA db " + note, iw, 2):
            c.put(y + 1, x + 2, ln, "error", iw)
            y, h = y + 1, h - 1
    if not rows:
        c.put(y + 1, x + 2, "no stations heard", "dim", iw)
        return
    # star 2, station 9, heard 7, SINAD 6, then the favourite's name where there is room
    namew = iw - 2 - 9 - 7 - 6 - 1
    hdr = f"  {'station':<9}{'heard':>7}{'SINAD':>6}" + (f" {'name'}" if namew >= 6 else "")
    c.put(y + 1, x + 2, hdr, "dim", iw)
    for i, r in enumerate(rows[:max(0, h - 3)]):
        yy = y + 2 + i
        c.put(yy, x + 2, "*" if r["fav"] else " ", "accent" if r["fav"] else "normal")
        c.put(yy, x + 4, f"{r['addr'][:9]:<9}", "bright")
        heard = fmt_age(m["now"] - r["last"]) if r["last"] else "-"
        c.put(yy, x + 13, f"{heard:>7}", "normal")
        q = f"{r['q']:.1f}" if r["q"] is not None else "-"
        c.put(yy, x + 20, f"{q:>6}", "normal")
        if namew >= 6 and r["name"]:
            c.put(yy, x + 27, r["name"], "dim", namew)


def draw_call(c, a, m, y, x, h, w):
    link = m["link"]
    iw = w - 4
    if link:  # stage 6: who, timer, quality, End Call
        c.box(y, x, h, w, "Active Call", "linked")
        c.segs(y + 1, x + 2, [("Connected to ", "dim"), (link["who"], "bright")], iw)
        secs = max(0, int(m["now"] - link["since"]))
        c.put(y + 2, x + 2, f"{secs // 60:02d}:{secs % 60:02d}", "linked", iw)
        c.put(y + 3, x + 2, "quality " + (f"{link['q']:.1f} dB" if link.get("q") is not None else "-"), "normal", iw)
        c.put(y + 4, x + 2, "[ End Call ]", "error", iw) if h > 5 else None
        return
    c.box(y, x, h, w, "Call", "title")
    c.segs(y + 1, x + 2, [("[ Call ]", "inactive"), ("  stage 6", "dim")], iw)
    c.put(y + 2, x + 2, "no call in progress", "dim", iw)
    c.put(y + 3, x + 2, "link control: stage 6", "dim", iw) if h > 4 else None


def sync_text(m):
    ck, ctl = m["clock"], m["ctl"]
    if (ctl and ctl.get("state") == "wwv") or ck.get("sync_min") is not None:
        mins = ck.get("sync_min")
        return ("SYNC WWV syncing" + (f" {mins:.0f} min" if mins is not None else ""), "calling")
    if ck.get("wwv"):
        return (f"SYNC WWV {fmt_age(ck['age'])}" + (" stale" if ck.get("stale") else ""),
                "error" if ck.get("stale") else "accent")
    if ck.get("gps"):
        return (f"SYNC GPS {ck.get('gps_src')}", "calling")
    return ("SYNC none", "error")


def draw_signal(c, a, m, y, x, h, w):
    c.box(y, x, h, w, "Signal", "title")
    iw = w - 4
    segs = []
    ctl, lw = m["ctl"], m["last_word"]
    if ctl and ctl.get("state") == "wwv":
        segs.append(("CH WWV block", "bright"))
    elif ctl and window_labels(ctl):
        ks = window_labels(ctl)
        segs.append((f"CH {ks[0]}" + (f" +{len(ks) - 1}" if len(ks) > 1 else "")
                     + f" w{ctl.get('window')}/{ctl.get('windows')}", "bright"))
    elif lw:
        segs.append((f"CH {word_label(lw, a._labels)}", "bright"))
    else:
        segs.append(("CH -", "dim"))
    segs.append((f"SINAD {lw['sinad']:.1f} dB" if lw else "SINAD -", "normal" if lw else "dim"))
    segs.append(sync_text(m))
    wf = ("waterfall: graphics later", "dim")
    room = iw - len(wf[0]) - 3
    c.segs(y + 1, x + 2, fit(segs, room) + [(" | ", "dim"), wf], iw)


def status_segs(a, m):
    ck, gps, hs, now = m["clock"], m["gps"], m["health"], m["now"]
    segs = [(time.strftime("%H:%M:%SZ", time.gmtime(now)), "bright")]
    if ck.get("wwv"):
        segs.append((f"clock set, WWV {fmt_age(ck['age'])}" + (" STALE" if ck.get("stale") else ""),
                     "error" if ck.get("stale") else "normal"))
    elif ck.get("gps"):
        segs.append((f"clock set, GPS {ck.get('gps_src')}", "normal"))
    else:
        segs.append(("clock not set", "error"))
    if ck.get("sync_min") is not None:
        segs.append((f"WWV sync {ck['sync_min']:.0f} min", "calling"))
    if gps.get("_err"):
        segs.append((f"GPS {gps['_err']}", "dim"))
    elif not gps.get("_fresh"):
        segs.append((f"GPS stale {fmt_age(gps.get('_age'))}", "error"))
    else:
        sats = gps.get("sats")
        segs.append((f"GPS {'fix' if gps.get('fix') is True else 'no fix'}"
                     + (f" {sats} sats" if isinstance(sats, int) else ""),
                     "normal" if gps.get("fix") is True else "error"))
    if hs.get("check"):
        h = f"health {hs['check']}" + (f", {hs['problems']} problem(s)" if hs.get("problems") else "")
        segs.append((h, "normal" if hs.get("check_ok") else "error"))
    elif m.get("no_data"):
        segs.append(("no data partition", "error"))
    elif m.get("no_radio"):
        segs.append(("no radio", "error"))
    elif hs.get("scanner"):
        link = {"up": "link up", "down": "link DOWN"}.get(hs.get("link"), "link ?")
        segs.append((f"scanner {hs['scanner']}, {link}",
                     "normal" if hs["scanner"] == "running" and hs.get("link") != "down" else "error"))
    else:
        segs.append(("health no data", "dim"))
    if hs.get("overloads"):
        segs.append((f"{hs['overloads']} overload/restart", "error"))
    if hs.get("gaps"):
        segs.append((f"{hs['gaps']} lost-sample words/h", "error"))
    return segs


def key_text(a, view):
    if view != "main":
        base = [("Esc", "key"), (" back  ", "dim"), ("?", "key"), (" guide  ", "dim"), ("q", "key"), (" quit", "dim")]
        if view == "captures":
            base = [("j/k", "key"), (" pick  ", "dim"), ("A", "key"), (" play  ", "dim"), ("S", "key"),
                    (" stop  ", "dim")] + base  # A and S: a and s are the spec's main-screen keys
        elif view == "voice":
            base = [("Tab", "key"), (" list  ", "dim"), ("j/k", "key"), (" pick  ", "dim"), ("a", "key"),
                    (" play  ", "dim"), ("s", "key"), (" stop  ", "dim"), ("1-3", "key"), (" mode  ", "dim"),
                    ("Enter", "key"), (" send  ", "dim")] + base
        elif view == "send":
            core = a._send_route == "core"
            if core and a._cmp["stage"]:
                return compose_keys(a)
            base = (([("n", "key"), (" new message  ", "dim")] if core else [])
                    + [("1-4" if core else "1-3", "key"), (" prec  " if core else " mode  ", "dim"), ("Enter", "key"),
                       (" type the message  ", "dim")] + ([("c", "key"), (" route  ", "dim")] if a.core_port else [])
                    + ([("k", "key"), (" key 6a  ", "dim")] if not core and key6a_visible(a) else [])
                    + base)
        return base
    return keyline(main_keys(a))


def main_keys(a):
    """The main screen's own keys after the screens': quit, guide, help, settings,
    training, the captures' play and stop, and with --control the scanner orders."""
    if not a.core_port:  # ? F1 O are on the header (clickable there too): one key row without the core
        ks = [("q", "quit"), ("v", "captures"), ("i", "details"), ("t", "send"), ("w", "voice")]
    else:
        ks = [("q", "quit"), ("?", "guide"), ("F1", "help"), ("O", "settings"), ("T", "training")]
    ks += [("A", "play"), ("S", "stop")]
    if a.control:
        ks += [("h/H", "hold"), ("R", "release"), ("C", "record"), ("P", "plan")]
    return ks


MAIN_MM_KEYS = [("m", "inbox"), ("p", "pending"), ("o", "outbox"), ("c", "new"), ("s", "search"), ("a", "activity"),
                ("r", "reports"), ("e", "resends")]
MAIN_MORE_KEYS = [("b", "bbs"), ("g", "guard"), ("u", "routes"), ("t", "send"), ("f", "forms"), ("w", "voice"),
                  ("v", "captures"), ("i", "details"), ("l", "tuner")]


def main_key_rows(a, width=78):
    """The main screen's key lines, top to bottom: every key, wrapped to as many rows as it
    takes (one without --core-port and --control)."""
    base = main_keys(a)
    rows = [keyline(r) for r in key_rows((MAIN_MM_KEYS + MAIN_MORE_KEYS if a.core_port else []) + base, width, 5)]
    if not a.control and sum(len(t) for t, _ in rows[-1]) + len("read only") <= width:
        rows[-1] = rows[-1] + [("read only", "dim")]  # no --control: no scanner orders (the header says it too)
    return rows


def draw_main(a, m, w, h):
    c = Canvas(w, h)
    draw_header(c, a, m)
    keys = main_key_rows(a, w - 2)
    bottom = 1 + len(keys) + 3  # status line, key lines; the Signal strip's box
    mh = max(4, h - 1 - bottom)
    rw = max(28, min(48, round(w * 0.36)))
    lw = max(10, w - rw)
    ih = 6 if mh >= 14 else max(3, mh // 3)
    ch = 6 if mh >= 14 else max(3, mh // 3)
    draw_incoming(c, a, m, 1, 0, ih, lw)
    draw_messages(c, a, m, 1 + ih, 0, max(3, mh - ih), lw)
    draw_contacts(c, a, m, 1, lw, max(3, mh - ch), w - lw)
    draw_call(c, a, m, 1 + max(3, mh - ch), lw, ch, w - lw)
    draw_signal(c, a, m, 1 + mh, 0, 3, w)
    sy = h - 1 - len(keys)
    c.segs(sy, 1, fit(status_segs(a, m), w - 2), w - 2)
    if a._msg:
        c.put(sy, 1, " " * (w - 2))
        c.put(sy, 1, a._msg, "calling", w - 2)
    for i, row in enumerate(keys):
        put_fit(c, sy + 1 + i, 1, row, w - 2)
    return c


def draw_lines(a, title, lines, w, h, view, note=""):
    """A full-screen view of text lines [(text, style)] under the header."""
    c = Canvas(w, h)
    c.put(0, 0, " " * w, "header")
    c.put(0, 1, "GALE-TERM", "brand")
    c.put(0, 12, title, "header_key")
    if note:
        c.put(0, 13 + len(title), note, "header_dim")
    keys = key_line_rows(key_text(a, view), w - 2)
    for i, (t, st) in enumerate(lines[:max(0, min(h - 3, h - 1 - len(keys)))]):
        c.put(1 + i, 1, t, st or "normal", w - 2)
    put_key_rows(c, keys, w - 2)
    return c


def help_lines(a):
    ro = "" if a.control else "  (needs --control: read only now)"
    return [("Keys", "accent"),
            ("  q        quit (stops a capture playing)   ?  the guide   T  training (asks)", None),
            ("  F1       help    O / F2   settings    Esc  back    F10  the main screen", None),
            ("  v        captures  i  details (M1)  w  voice (Codec2)  f  forms  t  send", None),
            ("  j / k    pick a capture     A   play it (aplay)     S   stop playing", None),
            ("  t        send: gale-tx writes a 110A WAV, not keyed; k: 6a, dummy load only", None),
            ("Message screens (--core-port; on each: ? guide, Esc back, q or F10 main)", "accent"),
            ("  m inbox  p pending  o outbox  c new  s search  a activity  r reports", None),
            ("  b machine mode (BBS)  g guard list  u routing rules  e resends  l tuner", None),
            ("Scanner orders" + ro, "accent"),
            ("  h  hold the window 600 s   H  hold a window: WINDOW [SECONDS], at most 900", None),
            ("  R  release the hold   P  switch plan: NAME", None),
            ("  C  record a channel: CHANNEL (kHz or label) SECONDS", None),
            ("Not yet, shown inactive", "accent"),
            ("  Answer, Decline, Call, End Call: link control, stage 6", "dim"),
            ("  the waterfall: graphics, later", "dim"),
            ("States", "accent"),
            ("  Idle      the scanner is not running    No radio  it waits for a radio", None),
            ("  Scanning  ale-scan is up (socket, scanner log or engine status)", None),
            (f"  Incoming  a call to our own address heard in the last {a.incoming_s:g} s", None),
            ("  Linked    stage 6, never before it    No data   --dir missing or read-only", None)]


def settings_lines(a):
    def src(path):
        return ("present" if os.path.exists(path) else "absent") + f"  {path}"
    own, fav = a._own, a._favs
    L = [("Settings (read only: they come with the unit, nothing is typed here)", "accent"),
         (f"  own address     {', '.join(sorted(own.addrs)) or 'not set'}  ({own.err or 'from'} {a.own})", None),
         (f"  favourites      {len(fav.addrs)} station(s)  ({fav.err or 'from'} {a.favourites})", None),
         (f"  incoming        a call to our address in the last {a.incoming_s:g} s", None),
         (f"  control socket  {a.control or 'none: read only'}", None),
         (f"  audio device    {a.audio_device or 'ALSA default'} (captures only; sends are never played)", None),
         (f"  gale-tx         {gale_tx_state(a)}", None),
         (f"  send queue      {a.tx_dir}", None),
         (f"  message core    {('127.0.0.1:' + str(a.core_port)) if a.core_port else 'none (no --core-port)'}", None),
         (f"  poll interval   {a.interval:g} s; LQA database every {LQA_DB_EVERY_S:g} s", None),
         (f"  stale after     clock {a.clock_max_h:g} h, GPS {a.gps_stale_s:g} s, health {a.health_stale_s:g} s,", None),
         (f"                  engine {a.engine_stale_s:g} s, scanner {a.scan_stale_s:g} s", None),
         ("Sources", "accent"),
         (f"  word log        {a._words.tail.path or 'none at ' + a.words}", None),
         (f"  WWV clock       {src(a.wwv_dir)}", None),
         (f"  GPS             {src(a.gps)}", None),
         (f"  LQA database    {src(a.lqa_db)}" + ("" if a._lqa is not None else "  (built from the word log)"), None),
         (f"  health          {src(a.health)}", None),
         (f"  engine status   {src(a.engine_status)}", None),
         (f"  scanner log     {src(a.scan_log)}", None),
         (f"  radio state     {src(a.radio)}", None),
         (f"  plan labels     {a.plan or 'none'}", None),
         (f"  captures        {src(a.captures)}", None),
         (f"  voice           {voice_state(a)}", None),
         (f"  voice to send   WAVs in {a.voice_in}", None)]
    return L


def gale_tx_state(a):
    if gale_ctl.gale_tx_found(a.gale_tx):
        return a.gale_tx
    return f"gale-tx not found ({a.gale_tx})"


def send_lines(a, m, w=80):
    """The Send screen: the mode list, where the file goes, the last result, the queue."""
    iw = max(20, w - 2)
    found = gale_ctl.gale_tx_found(a.gale_tx)
    modes = "   ".join((f"[{i + 1}] {md}" + (" <" if md == a._send_mode else "  "))
                       for i, md in enumerate(gale_ctl.TX_MODES))
    if a._send_route == "core":
        return key6a_now(a)[1] + core_send_lines(a, m, iw)
    k6 = key6a_visible(a) or key6a_now(a)[0] is not None
    L = [("Send a message as a 110A WAV file. Enter keys nothing." if k6
          else "Send a message as a 110A WAV file. Nothing is keyed.", "accent")]
    if a.core_port:
        L.append(("  route    file (gale-tx)  < c: core", None))
    if found:
        L.append((f"  gale-tx  {a.gale_tx}", None))
    else:
        L += [("  gale-tx not found: sending is off (give its path with --gale-tx)", "error"),
              (f"           looked for {a.gale_tx}", "error")]
    L += [(f"  mode     {modes}", None),
          (f"  level    {gale_ctl.SEND_LEVEL_DBFS:g} dBFS peak", None),
          ("           carrier, lead, tail: gale-tx's defaults", "dim"),
          (f"  file     {os.path.join(a.tx_dir, '<UTC>-<MODE>')}.wav .bin .json", None),
          (f"  then     {gale_ctl.QUEUED}", None),
          ("           Enter alone plays nothing and keys nothing; only k keys (6a)" if k6
           else "           nothing plays the file and no transmitter is keyed", "dim"),
          (f"  text     printable ASCII, at most {gale_ctl.TX_MAX_CHARS} characters (and the line)", None),
          (f"           starts with {gale_ctl.TEST_PREFIX}: added when missing, shown before y", "dim")]
    L += key6a_lines(a)
    if a._send_job:
        L.append((f"  now      gale-tx writing {os.path.basename(a._send_job['base'])}.wav ...", "accent"))
    elif a._send_msg:
        for i, ln in enumerate(wrap(a._send_msg, iw - 11, 3)):
            L.append((("  last     " if i == 0 else " " * 11) + ln, "error" if a._send_err else None))
    sent = [r for r in m["messages"] if r["src"] == "TX"]
    L.append(("Queued" + (f" ({len(sent)})" if sent else ": none"), "accent"))
    for r in sent:
        lines = wrap(r["text"], iw - 13, 3)
        for i, ln in enumerate(lines):
            L.append(((f"  {hms(r['t']) if r['t'] else '--:--:--Z'}  " if i == 0 else " " * 13) + ln, None))
    return L


def core_send_lines(a, m, iw):
    """The Send screen on the core route: the core queues the message and sends it."""
    precs = "   ".join((f"[{i + 1}] {gale_msg.PRECS[p]}" + (" <" if p == a._core_prec else "  "))
                       for i, p in enumerate(CORE_PRECS))
    core = m.get("core") or {"st": {}}
    L = [("Send a message through the message core (appliance-core).", "accent"),
         ("  route    core  < c: file (gale-tx)", None),
         (f"  core     127.0.0.1:{a.core_port}  " + core_note(core), None if core["st"].get("ok") else "error"),
         ("  new      n: pick a template; the core checks every field as it is filled", None),
         (f"  prec     {precs}", None),
         ("  then     Enter asks the station, the text, then y. The core queues it", None),
         ("           by precedence (gale-tx route only). Its state shows in Messages.", "dim"),
         ("           gale-term hands it to 127.0.0.1 only. The core runs its modem.", "dim")]
    if a._send_msg:
        for i, ln in enumerate(wrap(a._send_msg, iw - 11, 3)):
            L.append((("  last     " if i == 0 else " " * 11) + ln, "error" if a._send_err else None))
    q = core.get("queue") or []
    if q:
        L.append((f"Waiting to go, in sending order ({len(q)})", "accent"))
        for n, msg in enumerate(q[:4]):
            L.append((f"  {n + 1:>2}  " + gale_msg.message_line(msg, m["now"]), None))
    log = list(core.get("log") or ())
    if log:
        L.append(("Core activity (newest last)", "accent"))
        L += [("  " + core_log_line(e), "dim") for e in log[-3:]]
    out = [r for r in m["messages"] if r["src"] == "CORE" and r["sender"].startswith("to ")]
    L.append(("Sent through the core" + (f" ({len(out)})" if out else ": none listed"), "accent"))
    for r in out:
        for i, ln in enumerate(wrap(f"{r['sender']}  {r['text']}", iw - 13, 2)):
            L.append(((f"  {hms(r['t']) if r['t'] else '--:--:--Z'}  " if i == 0 else " " * 13) + ln, None))
    return L


# ---- guided compose: the core route of Send ---------------------------------------------
# The message core's compose calls (its docs/api.md): a template picked from
# compose_templates, its form from compose_form, compose_check after every change, the
# issues beside their fields, compose_advise on a field, compose_send only when clean.

CHOICE_KINDS = ("prec", "choice", "yn")      # picked from a list, never typed
MULTI_KINDS = ("lines", "strips", "addresses", "metars", "groups")
LEVEL_STYLE = {"error": "error", "warning": "calling", "tip": "dim"}
LEVEL_ORDER = {"error": 0, "warning": 1, "tip": 2}
WRAP_KEY = "wrap"                            # "Break lines at 69 characters", Y or N
REPLY_TO_KEYS = ("routing", "to_station")    # compose_form's addressee fields a reply fills with the sender
MAX_FIELD_LINES = 40                         # most lines typed into one several-line field


def compose_state():
    return {"stage": None, "templates": None, "procs": {}, "sel": 0, "form": None, "proc": None, "vals": {},
            "touched": set(), "fsel": 0, "check": None, "box": None, "pick": None, "confirm": None, "reply": None}


def compose_secret_keys(a):
    """The compose fields whose value is never shown (forms' field_secret, on compose_form's
    fields: a field marked secret, or one keyed or checked as a frequency or passphrase)."""
    fields = compose_fields(a)
    return {f["key"] for f in fields if field_secret(f, fields)}


def compose_redact(a, text):
    """Text from the core with every secret value typed in this draft replaced."""
    s = str(text)
    secrets = [a._cmp["vals"].get(k, "") for k in compose_secret_keys(a)]
    for v in sorted((v for v in secrets if v), key=len, reverse=True):
        s = s.replace(v, "****")
        if v.strip() and v.strip() != v:
            s = s.replace(v.strip(), "****")
    return printable(s)


def compose_close(a):
    """Close compose: the draft and every secret in it are dropped. A reply goes back to
    Messages, where it was started."""
    cm = a._cmp
    back = cm["reply"] is not None
    for k in compose_secret_keys(a):
        cm["vals"][k] = ""
    cm.update({"stage": None, "form": None, "vals": {}, "touched": set(), "check": None, "box": None, "pick": None,
               "confirm": None, "reply": None})
    if back and a.core_port:
        a._view = "mm" if a._mm["sid"] else "main"


def compose_fields(a):
    return [f for f in ((a._cmp["form"] or {}).get("fields") or []) if isinstance(f, dict) and f.get("key")]


def field_choices(f):
    ch = [str(c) for c in (f.get("choices") or [])]
    return ch or (["N", "Y"] if f.get("kind") == "yn" else [])


def compose_issues(a, key=None):
    """The last check's issues, errors first; only those for `key` when it is given."""
    ck = a._cmp["check"] or {}
    out = [i for i in (ck.get("issues") or []) if isinstance(i, dict)]
    if key is not None:
        out = [i for i in out if (i.get("field") or "") == key]
    return sorted(out, key=lambda i: LEVEL_ORDER.get(i.get("level"), 3))


def compose_errors(a):
    return [i for i in compose_issues(a) if i.get("level") == "error"]


def compose_ready(a):
    ck = a._cmp["check"] or {}
    return bool(ck.get("ok") and ck.get("ready") and not compose_errors(a))


def compose_say(a, text, err=False):
    a._send_msg, a._send_err = text, err
    a._msg = text


def compose_open(a):
    """n on the Send screen's core route: the template picker (compose_templates, once)."""
    cm = a._cmp
    if cm["templates"] is None:
        r = gale_msg.compose_templates(a.core_port)
        if not r.get("ok"):
            compose_say(a, "core: no templates: " + str(r.get("error", "no reply")), True)
            return
        cm["templates"] = [t for t in (r.get("templates") or []) if isinstance(t, dict) and t.get("id")]
        cm["procs"] = {p.get("id"): p for p in (r.get("procedures") or []) if isinstance(p, dict)}
        if not cm["templates"]:
            cm["templates"] = None
            compose_say(a, "core: no templates", True)
            return
    cm["stage"], cm["box"], cm["pick"] = "pick", None, None
    cm["sel"] = max(0, min(cm["sel"], len(cm["templates"]) - 1))


def compose_load(a, template, procedure=None):
    """The form for a template (compose_form). Defaults fill every field the operator
    has not set; what they set is kept when the procedure changes."""
    cm = a._cmp
    r = gale_msg.compose_form(a.core_port, template, procedure)
    if not r.get("ok"):
        compose_say(a, "core: no form: " + str(r.get("error", "no reply")), True)
        return False
    keep = {k: v for k, v in cm["vals"].items() if k in cm["touched"]} if cm["form"] and \
        cm["form"].get("template") == r.get("template", template) else {}
    cm["form"], cm["proc"] = r, procedure or None  # None: the template's usual one, not sent
    fields = compose_fields(a)
    cm["vals"] = {f["key"]: keep.get(f["key"], str(f.get("default", ""))) for f in fields}
    cm["touched"] = {k for k in keep if k in cm["vals"]}
    rp = cm["reply"]
    if rp and rp.get("to"):  # a reply: addressed back to the sender, as the member can see and change
        for k in REPLY_TO_KEYS:
            if k in cm["vals"] and k not in cm["touched"]:
                cm["vals"][k] = rp["to"]
                cm["touched"].add(k)
    if not keep:
        cm["fsel"] = 0
    cm["fsel"] = max(0, min(cm["fsel"], len(fields) - 1))
    cm["stage"], cm["box"], cm["pick"] = "form", None, None
    compose_check(a)
    return True


def compose_template(a):
    return (a._cmp["form"] or {}).get("template", "")


def compose_check(a):
    """compose_check on the draft as it stands; the issues and preview come from it."""
    cm = a._cmp
    r = gale_msg.compose_check(a.core_port, compose_template(a), cm["vals"], cm["proc"])
    cm["check"] = r
    if not r.get("ok"):
        compose_say(a, "core: not checked: " + str(r.get("error", "no reply")), True)


def compose_set(a, key, value):
    cm = a._cmp
    cm["vals"][key] = value
    cm["touched"].add(key)
    compose_check(a)


def compose_current(a):
    fields = compose_fields(a)
    return fields[a._cmp["fsel"]] if fields else None


def compose_fix(a):
    """f: the right value the check offers for the current field (errors first)."""
    f = compose_current(a)
    if not f:
        return
    for i in compose_issues(a, f["key"]):
        ex = i.get("example")
        if ex not in (None, "") and str(ex) != a._cmp["vals"].get(f["key"]):
            compose_set(a, f["key"], str(ex))
            compose_say(a, f"{f.get('label', f['key'])}: took the suggested value")
            return
    compose_say(a, f"{f.get('label', f['key'])}: no suggested value to take")


def compose_wrap(a):
    """w: Break lines at 69 characters, Y or N (off by default)."""
    if WRAP_KEY not in a._cmp["vals"]:
        compose_say(a, "this procedure has no line-break setting")
        return
    v = "N" if a._cmp["vals"][WRAP_KEY] == "Y" else "Y"
    compose_set(a, WRAP_KEY, v)
    compose_say(a, "break lines at 69 characters: " + ("on" if v == "Y" else "off"))


def compose_box(a, title, text_lines, kind="info"):
    a._cmp["box"] = {"title": title, "lines": list(text_lines), "top": 0, "kind": kind}


def message_lines(text):
    """A message as it goes (lines end CR CR LF) as screen lines."""
    return [printable(ln.rstrip("\r")) for ln in str(text).replace("\r\n", "\n").split("\n")]


def compose_advise(a, whole=False):
    """a: plain-word help on the current field (A: on the whole message), in a box."""
    f = None if whole else compose_current(a)
    cm = a._cmp
    r = gale_msg.compose_advise(a.core_port, compose_template(a), cm["vals"], f["key"] if f else None, cm["proc"])
    if not r.get("ok"):
        compose_say(a, "core: no advice: " + str(r.get("error", "no reply")), True)
        return
    lines = [compose_redact(a, r.get("text", ""))]
    if r.get("advisor_error"):
        lines.append("(the advisor did not answer: " + compose_redact(a, r["advisor_error"]) + ")")
    what = f.get("label", f["key"]) if f else (cm["form"] or {}).get("title", "this message")
    compose_box(a, f"Advice: {what} ({printable(r.get('source', 'builtin'))})", lines)


def compose_preview(a):
    """r: the whole message as it will go, once the check is clean."""
    if not compose_ready(a):
        compose_say(a, f"no preview yet: {len(compose_errors(a))} error(s) to fix first", True)
        return
    ck = a._cmp["check"]
    compose_box(a, f"Preview to {printable(ck.get('to_station', '?'))} "
                   f"({gale_msg.PRECS.get(str(ck.get('prec', '')), ck.get('prec', '?'))})",
                [compose_redact(a, ln) for ln in message_lines(ck.get("preview", ""))], "preview")


def compose_confirm_values(a):
    """The draft's values for the question, as the member reads them; a secret only as set."""
    secret = compose_secret_keys(a)
    out = []
    for f in compose_fields(a):
        v = a._cmp["vals"].get(f["key"], "")
        if not v:
            continue
        lab = printable(f.get("label", f["key"]))
        out.append(f"  {lab}: " + ("set, not shown" if f["key"] in secret else compose_redact(a, value_text(f, v))))
    return out


def compose_send(a):
    """s: when the check is clean, the one question (only on the gale-tx or loopback
    route); y sends compose_send. Nothing else sends."""
    cm = a._cmp
    if not compose_ready(a):
        n = len(compose_errors(a))
        compose_say(a, f"not sent: {n} error(s) to fix first" if n else "not sent: not checked yet", True)
        return
    ok, modem = burst_route(a, cm["reply"])
    if not ok:
        compose_say(a, "not sent: " + modem, True)
        return
    ck, form = cm["check"], cm["form"] or {}
    targets = " ".join(printable(t) for t in (ck.get("to_targets") or []) if t)
    what = "a reply to " + printable(cm["reply"]["id"]) if cm["reply"] else "a message"
    lines = [f"{printable(form.get('title', compose_template(a)))}: {what} queued for the air (compose_send).",
             WAV_NOT_KEYED + ".",
             f"  to {printable(ck.get('to_station', '?'))}" + (f" (goes to {targets})" if targets else ""),
             f"  precedence {gale_msg.PRECS.get(str(ck.get('prec', '')), printable(ck.get('prec', '?')))}, "
             f"procedure {printable(cm['proc'] or ck.get('procedure') or form.get('procedure') or '?')}"]
    flush_keys()
    cm["confirm"] = {"kind": "traffic", "title": "Queue traffic", "lines": lines + compose_confirm_values(a),
                     "question": "Queue it?", "modem": modem}


def compose_confirm_key(a, k):
    """A key on compose's question: y sends, after the route is asked again; any other is No."""
    cm = a._cmp
    c, cm["confirm"] = cm["confirm"], None
    if k not in (ord("y"), ord("Y")):
        compose_say(a, "not queued (No): nothing was sent")
        return
    ok, modem = burst_route(a, cm["reply"])
    if not ok or modem != c.get("modem"):
        compose_say(a, "not queued: the core's route changed since the question" if ok else "not queued: " + modem,
                    True)
        return
    compose_send_now(a)


def compose_send_now(a):
    """compose_send; the core's reply in a box."""
    cm = a._cmp
    r = gale_msg.compose_send(a.core_port, compose_template(a), cm["vals"], cm["proc"])
    if not r.get("ok"):
        if isinstance(r.get("issues"), list):  # refused with the issues: show them beside their fields
            cm["check"] = {"ok": True, "ready": False, "issues": r["issues"], "procedure": cm["proc"]}
        compose_say(a, "core refused: " + compose_redact(a, r.get("error", "")), True)
        return
    mid = printable(r.get("id", ""))
    compose_say(a, f"core queued {mid} ({printable(r.get('procedure', ''))})")
    compose_box(a, f"Queued {mid}: the core sends it by precedence",
                [compose_redact(a, ln) for ln in message_lines(r.get("message", ""))], "sent")


def compose_edit(a, ask, ask_secret=None):
    """Enter on a field: a list for choices; else typed (several lines: one at a time,
    an empty line ends). An empty first answer leaves the value as it was. A secret field
    is typed with the echo off (ask_secret), as on the forms, and never shown again."""
    f = compose_current(a)
    if not f:
        return
    if f["key"] in compose_secret_keys(a):
        if ask_secret is None:
            compose_say(a, "a hidden field: it needs the hidden prompt", True)
            return
        v = ask_secret(f"{str(f.get('label', f['key']))[:30]} (hidden): ", 200)
        if v:
            compose_set(a, f["key"], v)
            compose_say(a, f"{printable(f.get('label', f['key']))}: set, hidden")
        return
    ch = field_choices(f)
    if f.get("kind") in CHOICE_KINDS and ch:
        cur = a._cmp["vals"].get(f["key"], "")
        a._cmp["pick"] = {"key": f["key"], "choices": ch, "i": ch.index(cur) if cur in ch else 0}
        return
    label = str(f.get("label", f["key"]))[:30]
    if f.get("kind") in MULTI_KINDS:
        lines = []
        while len(lines) < MAX_FIELD_LINES:
            ln = ask(f"{label} line {len(lines) + 1} (empty ends): ", 200)
            if not ln:
                break
            lines.append(ln)
        if lines:
            compose_set(a, f["key"], "\n".join(lines))
        return
    v = ask(f"{label}: ", 200)
    if v:
        compose_set(a, f["key"], v)


UP_KEYS = (ord("k"), curses.KEY_UP)
DOWN_KEYS = (ord("j"), curses.KEY_DOWN)
ENTER_KEYS = (10, 13, curses.KEY_ENTER)
BACK_KEYS = (27, curses.KEY_BACKSPACE)
F5 = getattr(curses, "KEY_F5", -5)
SEND_KEYS = (ord("s"), F5)  # compose: s, and F5 as the core's MSG-COMPOSE guide page names it


def compose_key(a, k, ask, ask_secret=None):
    """A key while compose is open. ask(prompt, maxlen) reads a typed line, ask_secret
    one with the echo off. Returns False when compose is not open (the key is someone
    else's)."""
    cm = a._cmp
    if not cm["stage"]:
        return False
    if cm["confirm"]:  # one question; y is yes, every other key is No
        compose_confirm_key(a, k)
        return True
    if cm["box"]:
        b = cm["box"]
        if k in DOWN_KEYS:
            b["top"] = min(max(0, len(b["lines"]) - 1), b["top"] + 1)
        elif k in UP_KEYS:
            b["top"] = max(0, b["top"] - 1)
        else:  # any other key closes it; a sent message's box closes compose too
            cm["box"] = None
            if b["kind"] == "sent":
                compose_close(a)
        return True
    if cm["pick"]:
        p = cm["pick"]
        if k in DOWN_KEYS:
            p["i"] = min(len(p["choices"]) - 1, p["i"] + 1)
        elif k in UP_KEYS:
            p["i"] = max(0, p["i"] - 1)
        elif k in ENTER_KEYS:
            cm["pick"] = None
            compose_set(a, p["key"], p["choices"][p["i"]])
        elif k in BACK_KEYS:
            cm["pick"] = None
        return True
    if cm["stage"] == "pick":
        n = len(cm["templates"] or ())
        if k in DOWN_KEYS:
            cm["sel"] = min(n - 1, cm["sel"] + 1)
        elif k in UP_KEYS:
            cm["sel"] = max(0, cm["sel"] - 1)
        elif k in ENTER_KEYS and n:
            if cm["form"] and cm["form"].get("template") != cm["templates"][cm["sel"]]["id"]:
                cm["vals"], cm["touched"] = {}, set()
            compose_load(a, cm["templates"][cm["sel"]]["id"])
        elif k in BACK_KEYS:
            compose_close(a)
        return True
    n = len(compose_fields(a))
    if k in DOWN_KEYS:
        cm["fsel"] = min(max(0, n - 1), cm["fsel"] + 1)
    elif k in UP_KEYS:
        cm["fsel"] = max(0, cm["fsel"] - 1)
    elif k in ENTER_KEYS:
        compose_edit(a, ask, ask_secret)
    elif k == ord("f"):
        compose_fix(a)
    elif k == ord("a"):
        compose_advise(a)
    elif k == ord("A"):
        compose_advise(a, whole=True)
    elif k == ord("w"):
        compose_wrap(a)
    elif k == ord("r"):
        compose_preview(a)
    elif k in SEND_KEYS:  # either one: the same question, the same route check
        compose_send(a)
    elif k == ord("x"):
        f = compose_current(a)
        if f:
            compose_set(a, f["key"], "")
    elif k == ord("v"):  # paste what MSG-VIEW's y copied
        f = compose_current(a)
        if f and getattr(a, "_clip", "") and f["key"] not in compose_secret_keys(a):
            compose_set(a, f["key"], a._clip if f.get("kind") in MULTI_KINDS else a._clip.split("\n")[0])
            compose_say(a, f"{printable(f.get('label', f['key']))}: pasted")
        else:
            compose_say(a, "nothing copied to paste (y on MSG-VIEW copies)" if f else "no field", True)
    elif k == ord("d"):
        f = compose_current(a)
        if f:
            compose_set(a, f["key"], str(f.get("default", "")))
    elif k == ord("p"):
        compose_next_procedure(a)
    elif k in BACK_KEYS:
        cm["stage"] = "pick"
    return True


def compose_next_procedure(a):
    """p: the template's next procedure that this core can send."""
    cm = a._cmp
    t = next((t for t in cm["templates"] or () if t["id"] == compose_template(a)), None)
    procs = [p for p in (t or {}).get("procedures") or [] if cm["procs"].get(p, {}).get("available", True)]
    if len(procs) < 2:
        compose_say(a, "this template goes in one procedure only")
        return
    cur = cm["proc"] or (cm["form"] or {}).get("procedure")
    i = procs.index(cur) if cur in procs else -1
    if compose_load(a, compose_template(a), procs[(i + 1) % len(procs)]):
        compose_say(a, "procedure: " + str(cm["proc"]))


# ---- drawing compose --------------------------------------------------------------------

def compose_keys(a):
    cm = a._cmp
    if cm["confirm"]:
        ks = [("y", "yes"), ("any other key", "No")]
    elif cm["box"]:
        ks = [("j/k", "scroll"), ("?", "guide"), ("any other key", "close")]
    elif cm["pick"]:
        ks = [("j/k", "choose"), ("Enter", "take it"), ("Esc", "leave it"), ("?", "guide")]
    elif cm["stage"] == "pick":
        ks = [("j/k", "template"), ("Enter", "open its form"), ("?", "guide"), ("Esc", "back"), ("q", "main")]
    else:  # every key the form takes, on as many rows as key_line_rows needs
        ks = [("Enter", "edit"), ("f", "fix"), ("a", "advise"), ("w", "wrap"), ("r", "read"), ("s", "send"),
              ("F5", "send"), ("Esc", "back"), ("?", "guide"), ("j/k", "field"), ("x", "clear"), ("d", "default"),
              ("p", "procedure"), ("A", "advise all"), ("v", "paste"), ("q", "main")]
    out = []
    for k, t in ks:
        out += [(k, "key"), (f" {t}  ", "dim")]
    return out


def put_fit(c, y, x, segs, w):
    """Segments in order, stopping before the first [key, text] pair that would not fit.
    Each [key, text] pair drawn is a place a click presses that key (mouse)."""
    used = 0
    for i in range(0, len(segs), 2):
        pair = segs[i:i + 2]
        n = sum(len(t) for t, _ in pair)
        if used + n > w and used:
            break
        drawn = c.segs(y, x + used, pair, w - used)
        if len(pair) == 2 and pair[0][1] == "key":
            label = " ".join(pair[1][0].split())
            c.hits.append((y, x + used, x + used + len(pair[0][0]) + len(pair[1][0].rstrip()),
                           ("key", pair[0][0]), f"{pair[0][0]}: {label}"))
        used += drawn


def value_text(f, v):
    lines = str(v).split("\n")
    out = printable(lines[0])
    return out + (f"  (+{len(lines) - 1} lines)" if len(lines) > 1 else "")


def issue_text(i, sel=True):
    """An issue in one string: what is wrong, the right value, how to fix it."""
    lv = str(i.get("level", "")).upper() or "NOTE"
    t = f"{lv}: {printable(i.get('text', ''))}"
    if i.get("example") not in (None, ""):
        t += f"  Right: {printable(i['example'])}" + (" (f takes it)" if sel else "")
    if i.get("fix"):
        t += f"  Fix: {printable(i['fix'])}"
    return t


def compose_rows(a, iw):
    """The form as rows: (field index or None, [(text, style)]). The message-wide
    issues first, then each field on its line with its issues under it."""
    cm = a._cmp
    rows = []
    secret = compose_secret_keys(a)
    for i in compose_issues(a, ""):
        for ln in wrap(compose_redact(a, issue_text(i, False)), iw - 2, 2):  # f takes only the current field's
            rows.append((None, [("  " + ln, LEVEL_STYLE.get(i.get("level"), "dim"))]))
    lw = max(14, min(32, iw // 3))
    for n, f in enumerate(compose_fields(a)):
        sel = n == cm["fsel"]
        lab = printable(f.get("label", f["key"])) + ("*" if f.get("required") else "")
        lab = (lab[:lw - 1] + "~") if len(lab) > lw else lab
        v = cm["vals"].get(f["key"], "")
        ch = field_choices(f)
        segs = [("> " if sel else "  ", "key"), (f"{lab:<{lw}} ", "accent" if sel else "normal")]
        if f["key"] in secret:
            segs += [("(typed, hidden)" if v else "-", "dim")]
        elif f.get("kind") in CHOICE_KINDS and ch:
            segs += [(" ".join(f"[{c}]" if c == v else c for c in ch), "bright")]
        elif v:
            segs += [(value_text(f, v), "bright")]
        elif f.get("example"):
            segs += [("e.g. " + printable(f["example"]), "dim")]
        else:
            segs += [("-", "dim")]
        used = sum(len(t) for t, _ in segs)
        if f.get("hint") and iw - used > 12:
            segs += [("  " + printable(f["hint"]), "dim")]
        rows.append((n, segs))
        for i in compose_issues(a, f["key"]):
            for ln in wrap(compose_redact(a, issue_text(i, sel)), iw - 6, 3 if sel else 2):
                rows.append((n, [("     " + ln, LEVEL_STYLE.get(i.get("level"), "dim"))]))
    return rows


def draw_box(c, y, x, h, w, title, lines, top=0, style="bright"):
    """A bordered box over whatever is under it, lines wrapped to its width."""
    for yy in range(y, y + h):
        c.put(yy, x, " " * w)
    c.box(y, x, h, w, title, "accent")
    flat = []
    for ln in lines:
        flat += wrap(ln, w - 4, 999) or [""]
    for i, ln in enumerate(flat[top:top + h - 2]):
        c.put(y + 1 + i, x + 2, ln, style, w - 4)
    if len(flat) > top + h - 2:
        c.put(y + h - 1, x + w - 10, " more j ", "dim")


def draw_compose(a, m, w, h):
    cm = a._cmp
    c = Canvas(w, h)
    c.put(0, 0, " " * w, "header")
    c.put(0, 1, "GALE-TERM", "brand")
    c.put(0, 12, "Send", "header_key")
    c.put(0, 17, f"(reply to {printable(cm['reply']['id'])}, to the message core)" if cm["reply"]
          else "(new message, to the message core)", "header_dim")
    core = m.get("core") or {"st": {}}
    note = core_note(core)
    if w - len(note) - 2 > 52:
        c.put(0, w - len(note) - 1, note, "header_dim" if core["st"].get("ok") else "error")
    iw = w - 2
    keys = key_line_rows(compose_keys(a), iw, 3)  # the form: every key on three rows at 80 columns
    body_top, body_bot = 2, h - 3 - len(keys)  # rows body_top .. body_bot - 1; then the detail, status and keys
    if cm["stage"] == "pick":
        ts = cm["templates"] or []
        c.put(1, 1, f"New message: pick a template ({len(ts)})", "accent", iw)
        room = max(1, body_bot - body_top)
        top = max(0, min(cm["sel"] - room // 2, len(ts) - room))
        for i, t in enumerate(ts[top:top + room]):
            n = top + i
            sel = n == cm["sel"]
            c.segs(body_top + i, 1, [("> " if sel else "  ", "key"),
                                     (printable(t.get("title", t["id"])), "accent" if sel else "bright"),
                                     (f"  {printable(t['id'])}", "dim")], iw)
        if ts:
            t = ts[cm["sel"]]
            more = (f"usual procedure {printable(t.get('procedure', '?'))}, precedence "
                    f"{gale_msg.PRECS.get(str(t.get('prec', '')), t.get('prec', '?'))}")
            for i, ln in enumerate(wrap(printable(t.get("summary", "")) + "  " + more, iw, 2)):
                c.put(body_bot + i, 1, ln, "dim", iw)
    elif cm["stage"] == "form":
        form = cm["form"] or {}
        errs = compose_errors(a)
        ready = compose_ready(a)
        ck = cm["check"] or {}
        wrapv = cm["vals"].get(WRAP_KEY)
        state = (("ready to send", "accent") if ready else
                 (f"{len(errs)} error(s) to fix", "error") if ck.get("ok") else ("not checked", "error"))
        segs = [(printable(form.get("title", form.get("template", ""))), "accent"),
                (f"  {printable(cm['proc'] or form.get('procedure') or '')}  ", "dim"), state]
        if wrapv is not None:
            segs.append((f"  break lines at 69: {'Y' if wrapv == 'Y' else 'N'}", "dim"))
        c.segs(1, 1, segs, iw)
        rows = compose_rows(a, iw)
        room = max(1, body_bot - body_top)
        mine = [n for n, (fi, _) in enumerate(rows) if fi == cm["fsel"]]
        first, last = (mine[0], mine[-1]) if mine else (0, 0)
        top = 0 if last < room else min(first, last - room + 1)
        for i, (fi, segs) in enumerate(rows[top:top + room]):
            c.segs(body_top + i, 1, segs, iw)
        f = compose_current(a)
        if f:
            detail = printable(f.get("hint", ""))
            ex = f.get("example")
            if ready and not cm["box"]:
                detail = "Clean: r reads the whole message, s sends it."
            elif ex not in (None, ""):
                detail += f"  Example: {printable(ex)}"
            for i, ln in enumerate(wrap(detail, iw, 2)):
                c.put(body_bot + i, 1, ln, "accent" if ready else "dim", iw)
        if cm["pick"]:
            p = cm["pick"]
            bw = min(iw, max(24, max(len(x) for x in p["choices"]) + 8))
            bh = min(len(p["choices"]) + 2, body_bot - body_top)
            by = max(body_top, min(body_top + [fi for fi, _ in rows].index(cm["fsel"]) - top + 1, body_bot - bh))
            draw_box(c, by, 4, bh, bw, "pick one", [("> " if i == p["i"] else "  ") + x
                                                    for i, x in enumerate(p["choices"])])
    if cm["box"]:
        b = cm["box"]
        bw = min(iw, max(40, min(78, iw)))
        bh = max(4, body_bot - body_top + 1)
        if b["kind"] == "info":  # advice: as tall as its text
            bh = min(bh, 2 + sum(len(wrap(ln, bw - 4, 999) or [""]) for ln in b["lines"]))
        draw_box(c, 1, max(1, (w - bw) // 2), bh, bw, b["title"], b["lines"], b["top"])
    if cm["confirm"]:
        draw_confirm(c, cm["confirm"], w, max(1, body_bot - body_top))
    if a._send_msg:
        c.put(h - 1 - len(keys), 1, a._send_msg, "error" if a._send_err else "accent", iw)
    put_key_rows(c, keys, iw)
    k6 = key6a_now(a)[1]
    if k6:  # gale-key keying, or the alarm: over the header's notes, so it is never hidden
        c.put(0, 17, " " * max(0, w - 17), "header")
        t = " ".join(k6[0][0].split())
        c.put(0, 17, t if t.startswith("6a:") else "6a: " + t, "error", max(1, w - 18))
    return c


# ---- level-zero forms: the message core's form calls (its docs/forms.md, docs/api.md) ----
# Every form is drawn from form_get; gale-term has no code per form. A field is a label, a
# mask and help. The mask is enforced as the member types; form_check runs after every
# change and its problems show under their fields; form_submit runs only when it is clean.
#
# Secret fields (a frequency, a passphrase) are the fields form_get marks "secret": true
# (the template flag `secret`), and, as a second line of defence, any field whose named
# check, key or as= name is frequency or passphrase, or whose `again` names a secret field.
# Their values are read with the echo off, shown as stars while typed, never drawn again (the form shows
# "typed, hidden" or "held by the station"), never put on the status line, in a box or a
# confirm screen, and dropped when the form closes. Any text from the core that would show
# one is redacted before it is drawn.
#
# What gale-term asks the member before a submit, one question per submit, default No:
#  - a call that queues traffic for the air (bundle_send, card_send, parts_request,
#    parts_resend, net_tape with send=Y): only when the core's status names the gale-tx
#    burst route (or the loopback practice pair), and it says it is queued as a WAV, not
#    keyed;
#  - a keymaster acceptance (keymaster_accept; card_check with any value that reads as yes,
#    whatever its name), naming the one keymaster;
#  - a template change (form_template_put, form_template_reset).
# Each is decided on the request the core will build from the resolved values (the core's
# template reading and defaults, ported below), never on what was typed. Keys typed ahead
# are dropped before each question, and the route is asked again after a yes.

TRAFFIC_ACTIONS = ("bundle_send", "card_send", "parts_request", "parts_resend")
FREE_KINDS = ("text", "textblock", "time", "pattern")  # typed, not picked from a list
BLIND_NOTE = "Template unreadable: every typed field is hidden, as a secret."
TEMPLATE_ACTIONS = ("form_template_put", "form_template_reset")
SECRET_CHECKS = ("frequency", "passphrase")
HIDDEN_WORDS = ("frequenc", "passphrase", "secret")  # reply keys never drawn, in any reply
BLOB_KEYS = ("text", "backup")  # whole bundles and backups: their size, never their text
TIME_MASKS = ("HHMM", "DDHHMM", "YYYYMMDD", "YYYYMMDDHHMM")
WAV_NOT_KEYED = "queued on the core's outbox as WAV; not keyed"
NONE_CHOICE = "(none)"
MAX_TEMPLATE = 16 * 1024  # the core's own limit on one template
# The core's status "modem" (its driver's describe()): the gale-tx burst route, or loopback.
BURST_ROUTE = re.compile(r"^greybeard-ale \S+ \S+ via gale-tx$")


def forms_state():
    return {"stage": None, "forms": None, "sel": 0, "form": None, "vals": {}, "secrets": {}, "fsel": 0,
            "check": None, "box": None, "pick": None, "confirm": None, "tmpl": None, "km": None,
            "rally": None, "ksel": None, "first_run": False, "msg": "", "err": False}


def form_fields(a):
    return [f for f in ((a._frm["form"] or {}).get("fields") or []) if isinstance(f, dict) and f.get("key")]


def field_secret(f, fields=()):
    """True for a field whose value is never shown: secret in form_get; or, as a backstop,
    a frequency or passphrase check, a field key frequency or passphrase, a field the
    template sends as=frequency or as=passphrase (form_load marks it _as), or a field typed
    again to match a secret one."""
    if f.get("secret") is True or str(f.get("check") or "").lower() in SECRET_CHECKS:
        return True
    if str(f.get("key") or "") in SECRET_CHECKS or str(f.get("_as") or "") in SECRET_CHECKS:
        return True
    if f.get("_blind"):  # the template couldn't be read: every typed field is treated as secret
        return True
    again = f.get("again")
    return bool(again) and any(g.get("key") == again and field_secret(g) for g in fields)


# ---- the core's own rules, ported (phoenix_nest_mars src/appliance-core/src/forms.cpp at 5f05c5f) --
# gale-term decides what to ask on the request the core will run, not on what it typed. These
# port the core's template reading and value resolution line for line; the cited lines are
# the source. Where gale-term can't read a template the way the core does, it asks anyway.

CORE_SPACE = " \t\r\n"                     # forms.cpp:27-30 trim
CORE_CHECKS = ("station", "designator", "frequency", "hhmm", "date", "fingerprint", "passphrase", "number",
               "path", "stations")           # forms.cpp:67-68 kChecks
CORE_BARE = ("required", "optional", "upper", "secret", "nosend")  # forms.cpp:157
YES_WORDS = ("Y", "YES", "TRUE", "1")         # any value a call could read as yes


def core_trim(s):
    return s.strip(CORE_SPACE)


def core_words(s):
    """forms.cpp words(): what an istringstream >> reads, split on C isspace only."""
    return [w for w in re.split(r"[ \t\n\v\f\r]+", s) if w]


def core_upper(s):
    """forms.cpp:31-34: toupper byte by byte, ASCII only in the C locale."""
    return "".join(c.upper() if c.isascii() else c for c in s)


def core_lower(s):
    return "".join(c.lower() if c.isascii() else c for c in s)


def core_valid_key(k):
    """forms.cpp:46-52 valid_key."""
    return 0 < len(k) <= 32 and k not in ("cmd", "form") and all(
        ("a" <= c <= "z") or ("0" <= c <= "9") or c == "_" for c in k)


def core_parse_field(rest):
    """forms.cpp:124-193 parse_field: key, label, mask, suffix, then flags. Returns the
    flags the request depends on, or None where the core would refuse the line."""
    r = core_trim(rest)
    sp = r.find(" ")
    if sp < 0:
        return None
    key = r[:sp]
    if not core_valid_key(key):
        return None
    r = core_trim(r[sp + 1:])
    op = r.find("(")
    cl = r.find(")", op) if op >= 0 else -1
    if op < 0 or cl < 0:
        return None
    label = core_trim(r[:op])
    if not label:
        return None
    after = r[cl + 1:]
    end = after.find(" ")
    flags = "" if end < 0 else after[end + 1:]
    ws = []
    for w in core_words(flags):  # forms.cpp:158-162: a default runs on to the next flag
        flag = "=" in w or core_lower(w) in CORE_BARE
        if not flag and ws and core_lower(ws[-1]).startswith("default="):
            ws[-1] += " " + w
        else:
            ws.append(w)
    f = {"key": key, "label": label, "mask": core_trim(r[op + 1:cl]), "send": True, "as": "", "again": "",
         "def": "", "secret": False, "check": ""}
    for w in ws:  # forms.cpp:163-187
        k, _, v = w.partition("=")
        k = core_lower(k)
        if k in ("required", "optional", "upper"):
            pass
        elif k == "secret":
            f["secret"] = True
        elif k == "nosend":
            f["send"] = False
        elif k == "default":
            f["def"] = v
        elif k == "again":
            f["again"] = v
        elif k == "as" and (core_valid_key(v) or v == "form"):
            f["as"] = v
        elif k == "max" and v and v.isascii() and v.isdigit():
            pass
        elif k == "check" and v in CORE_CHECKS:
            f["check"] = v
        else:
            return None
    if f["secret"] and f["def"]:  # forms.cpp:188-191
        return None
    return f


def core_parse_template(text):
    """forms.cpp:395-516 parse, for what decides the request: FIELD, ACTION and SET lines,
    with the help block skipped as the core skips it. None where the core would refuse it."""
    out = {"fields": [], "actions": [], "sets": []}
    in_help = in_block = False
    for line in text.split("\n"):
        if line.endswith("\r"):
            line = line[:-1]
        if in_help:  # forms.cpp:414-436
            t = core_trim(line)
            if not in_block:
                if not t or t[0] == ";":
                    continue
                if t == "END_HELP":
                    in_help = False
                    continue
                if not t.endswith(":"):
                    return None
                in_block = True
            elif t == "END":
                in_block = False
            continue
        t = core_trim(line)
        if not t or t[0] == ";":
            continue
        sp = t.find(" ")
        word = core_upper(t if sp < 0 else t[:sp])
        rest = "" if sp < 0 else core_trim(t[sp + 1:])
        if word == "ACTION":  # forms.cpp:455-469
            ws = core_words(rest)
            if not ws:
                return None
            if len(ws) == 3 and core_upper(ws[1]) == "WHEN":
                k, eq, v = ws[2].partition("=")
                if not eq:
                    return None
                out["actions"].append((core_lower(ws[0]), k, core_upper(v)))
            elif len(ws) != 1:
                return None
            else:
                out["actions"].append((core_lower(ws[0]), "", ""))
        elif word == "SET":  # forms.cpp:470-475
            s2 = rest.find(" ")
            out["sets"].append((rest if s2 < 0 else rest[:s2], "" if s2 < 0 else core_trim(rest[s2 + 1:])))
        elif word == "FIELD":
            f = core_parse_field(rest)
            if f is None:
                return None
            out["fields"].append(f)
        elif word == "BEGIN_HELP":
            in_help = True
    return None if in_block else out


def form_template(a):
    """The open form's template as the core reads it, or None (not readable, refused, or
    not the form form_get drew): then every question is asked."""
    return a._frm["tmpl"]


def form_default(a, f):
    t = form_template(a)
    if t is not None:
        tf = next((x for x in t["fields"] if x["key"] == f["key"]), None)
        if tf is not None:
            return tf["def"]
    return "" if f.get("default") is None else str(f["default"])


def form_resolved(a):
    """{key: value} as the core resolves them (forms.cpp:619-631 check_values): trimmed
    (not a TEXT block), upper case for upper, choice and yes/no, YES and NO as Y and N, and
    a field the member left empty takes its default."""
    fr = a._frm
    given = {k: v for k, v in fr["vals"].items() if v != ""}
    given.update({k: v for k, v in fr["secrets"].items() if v != ""})
    out = {}
    for f in form_fields(a):
        kind = f.get("kind")
        present = f["key"] in given
        v = str(given.get(f["key"], ""))
        if kind != "textblock":
            v = core_trim(v)
        if f.get("upper") or kind in ("choice", "yesno"):
            v = core_upper(v)
        if kind == "yesno":
            v = {"YES": "Y", "NO": "N"}.get(v, v)
        if not v and not present:
            v = form_default(a, f)
        out[f["key"]] = v
    return out


def form_chosen_action(a, res=None):
    """(cmd, when key) the core runs (forms.cpp:829-834): the first action whose WHEN
    matches the resolved values."""
    res = form_resolved(a) if res is None else res
    t = form_template(a)
    if t is not None:
        acts = t["actions"]
    else:
        acts = []
        for act in (a._frm["form"] or {}).get("actions") or []:
            if isinstance(act, dict) and act.get("cmd"):
                k, _, v = str(act.get("when") or "").partition("=")
                acts.append((str(act["cmd"]), k, core_upper(v)))
    for cmd, k, v in acts:
        if not k or core_upper(res.get(k, "")) == v:
            return cmd, k
    return None, ""


def form_request(a):
    """The request the core will run (forms.cpp:838-850): the template's SET values first,
    then each sendable field (not nosend, not again=, not the WHEN field) under its as=
    name, empty ones left out. None when the template can't be read."""
    t = form_template(a)
    if t is None:
        return None
    res = form_resolved(a)
    cmd, when = form_chosen_action(a, res)
    rq, done = {}, {"cmd"}
    for k, v in t["sets"]:
        if k not in done:
            rq[k] = v
            done.add(k)
    for tf in t["fields"]:
        if not tf["send"] or tf["again"] or (when and tf["key"] == when):
            continue
        v = res.get(tf["key"], "")
        if not v:
            continue
        k = tf["as"] or tf["key"]
        if k not in done:
            rq[k] = v
            done.add(k)
    return rq


def field_label(f):
    return printable(f.get("label") or f.get("key") or "?")


def form_choices(f):
    """[(value, label)] for a choice or yes/no field, as form_get gives them."""
    out = []
    for c in f.get("choices") or []:
        if isinstance(c, dict) and str(c.get("value", "")):
            out.append((str(c["value"]), str(c.get("label") or c["value"])))
        elif isinstance(c, str) and c:
            out.append((c, c))
    return out


def fits_pattern(v, mask):
    """The core's pattern mask (forms.cpp fits_pattern): X anything, A a letter, N a letter
    or digit, # a digit, others as written; a shorter value fits."""
    if len(v) > len(mask):
        return False
    if "X" in mask:
        return True
    alpha = "A" in mask or "N" in mask
    digit = "N" in mask or "#" in mask
    lit = set(mask) - set("AN#")
    return all((c.isascii() and c.isalpha() and alpha) or (c.isascii() and c.isdigit() and digit) or c in lit
               for c in v)


def fits_time(v, mask):
    """The core's time masks (forms.cpp fits_time): HHMM, DDHHMM, YYYYMMDD, YYYYMMDDHHMM."""
    if len(v) != len(mask) or not v.isascii() or not v.isdigit():
        return False
    two = lambda p: int(v[p:p + 2])  # noqa: E731
    day, mon, hh, mm = 1, 1, 0, 0
    if mask == "HHMM":
        hh, mm = two(0), two(2)
    elif mask == "DDHHMM":
        day, hh, mm = two(0), two(2), two(4)
    else:
        mon, day = two(4), two(6)
        if len(mask) == 12:
            hh, mm = two(8), two(10)
    return 1 <= day <= 31 and 1 <= mon <= 12 and hh <= 23 and mm <= 59


def entry_problem(f, v):
    """What is wrong with a typed value for its mask, in words that never repeat it; None
    when it fits. The core checks again (form_check); this keeps a slip off the wire."""
    kind, mask = f.get("kind"), str(f.get("mask") or "")
    try:
        mx = int(f.get("max") or 0)
    except (TypeError, ValueError):
        mx = 0
    if kind != "textblock" and ("\n" in v or "\r" in v):
        return "one line"
    if any(not c.isprintable() for c in v.replace("\n", "")):
        return "printable characters only"
    if mx and len(v) > mx:
        return f"at most {mx} characters"
    if kind == "time" and not fits_time(v, mask):
        return f"a time as {mask}"
    if kind == "pattern" and not fits_pattern(v, mask):
        return f"it doesn't fit {mask}"
    return None


def form_values(a):
    """Every value to send, resolved as the core resolves it, so a default goes explicitly
    and never by leaving a field out. A secret goes exactly as typed. Empty values with no
    default are left out."""
    fr = a._frm
    out = {k: v for k, v in form_resolved(a).items() if v != ""}
    out.update({k: v for k, v in fr["secrets"].items() if v != ""})
    return out


def redact(a, text):
    """Text from the core or from gale-term with every secret value typed in this form
    replaced, so a reply that echoed one still never shows it."""
    s = str(text)
    for v in sorted((v for v in a._frm["secrets"].values() if v), key=len, reverse=True):
        s = s.replace(v, "****")  # any length: a one-character secret is still a secret
        if v.strip() and v.strip() != v:
            s = s.replace(v.strip(), "****")
    return printable(s)


def forms_say(a, text, err=False):
    a._frm["msg"], a._frm["err"] = text, err
    a._msg = text


def forms_wipe(a):
    """Drop every secret value this form held."""
    for k in list(a._frm["secrets"]):
        a._frm["secrets"][k] = ""
    a._frm["secrets"] = {}


def forms_open(a):
    """f: the list of forms (form_list)."""
    fr = a._frm
    r = gale_msg.form_list(a.core_port)
    if not r.get("ok"):
        forms_say(a, "core: no forms: " + printable(r.get("error", "no reply")), True)
        fr["forms"] = fr["forms"] or []
    else:
        fs = [f for f in (r.get("forms") or []) if isinstance(f, dict) and f.get("id")]
        fr["forms"] = sorted(fs, key=lambda f: (f.get("order") if isinstance(f.get("order"), int) else 999,
                                                str(f["id"])))
    fr["stage"], fr["box"], fr["pick"], fr["confirm"] = "list", None, None, None
    fr["sel"] = max(0, min(fr["sel"], len(fr["forms"]) - 1))
    a._view = "forms"


def form_load(a, form_id, prefill=None):
    """The form to draw (form_get). Its fields take the values the core gives (a default,
    or what the station holds); a secret field never has one."""
    fr = a._frm
    r = gale_msg.form_get(a.core_port, form_id, prefill)
    if not r.get("ok"):
        forms_say(a, "core: no form: " + printable(r.get("error", "no reply")), True)
        return False
    keep_secrets = fr["secrets"] if fr["form"] and fr["form"].get("form") == r.get("form") else {}
    if not keep_secrets:
        forms_wipe(a)
    fr["form"], fr["tmpl"] = r, None
    fields = form_fields(a)
    tr = gale_msg.form_template_get(a.core_port, r.get("form", form_id))
    t = core_parse_template(tr["text"]) if tr.get("ok") and isinstance(tr.get("text"), str) else None
    if t is not None and [x["key"] for x in t["fields"]] == [f["key"] for f in fields]:
        fr["tmpl"] = t
        for f, tf in zip(fields, t["fields"]):
            f["_as"] = tf["as"]
    else:  # fail closed: a field could be sent as=frequency or as=passphrase, unseen
        for f in fields:
            if f.get("kind") in FREE_KINDS:
                f["_blind"] = True
    fr["vals"] = {f["key"]: ("" if field_secret(f, fields) else str(f.get("value") if f.get("value") is not None
                                                                     else "")) for f in fields}
    fr["secrets"] = {k: v for k, v in keep_secrets.items() if any(f["key"] == k for f in fields)}
    fr["fsel"] = max(0, min(fr["fsel"], len(fields) - 1)) if keep_secrets else 0
    fr["stage"], fr["box"], fr["pick"], fr["confirm"], fr["check"] = "form", None, None, None, None
    form_check(a)
    return True


def form_id(a):
    return str((a._frm["form"] or {}).get("form", ""))


def form_check(a):
    r = gale_msg.form_check(a.core_port, form_id(a), form_values(a))
    a._frm["check"] = r
    if not r.get("ok"):
        forms_say(a, "core: not checked: " + redact(a, r.get("error", "no reply")), True)


def form_problems(a, key=None):
    ck = a._frm["check"] or {}
    out = [p for p in (ck.get("problems") or []) if isinstance(p, dict)]
    return out if key is None else [p for p in out if (p.get("field") or "") == key]


def form_ready(a):
    ck = a._frm["check"] or {}
    return bool(ck.get("ok") and ck.get("ready") and not form_problems(a))


def form_set(a, f, value):
    fr = a._frm
    if field_secret(f, form_fields(a)):
        fr["secrets"][f["key"]] = value
    else:
        fr["vals"][f["key"]] = value
    form_check(a)


def form_current(a):
    fields = form_fields(a)
    return fields[a._frm["fsel"]] if fields else None


def form_action(a):
    """The call this form runs for its resolved values."""
    return form_chosen_action(a)[0]


# ---- the service of a send (Network management; #18 section 2) ----------------------------
# A send carries its own service. There is no station transmit world: the tables say which
# services there are and which may send (the one loader, tools/services.py, read once). No
# service's name is in this code. docs/gale-term.md, Send, "The service of a send".

SERVICES_OWNER_UID = 0  # who must own the service tables (root; the tests set their own)


def tables_loaded(a):
    """Load the service tables once (--services-dir, else the loader's default)."""
    if not getattr(a, "_services_loaded", False):
        uid = os.getuid() if getattr(a, "services_unlocked", False) else SERVICES_OWNER_UID
        services.load_all(getattr(a, "services_dir", None), owner_uid=uid, caller="gale-term", quiet=True)
        a._services_loaded = True


def item_service(item):
    """The service an item (a message, a queued WAV's record) names: its "service", else its
    "world" for one release; None when it names none."""
    if not isinstance(item, dict):
        return None
    for k in ("service", "world"):
        v = item.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip().lower()
    return None


def service_refusal(a, svc):
    """None when svc names a service whose table may send; else the refusal. Never a default."""
    if not svc:
        return "it names no service"
    tables_loaded(a)
    try:
        table = services.get(svc)
    except services.ServiceError as e:
        return str(e)
    if not table["transmit"]:
        return f"service {table['service']} only receives"
    return None


def send_service(a):
    """(service, None) or (None, why): the service of the WAVs this terminal's Send and Voice
    write, --service S, when it may send."""
    svc = getattr(a, "service", None)
    if not svc:
        return None, "name the service of this terminal's sends: --service S"
    why = service_refusal(a, svc)
    return (None, why) if why else (svc, None)


def burst_route(a, item=None, world=True):
    """(True, modem) when the core sends through gale-tx burst WAVs (or the loopback
    practice pair); else (False, why). Every piece of core traffic asks this, before its
    question and again after the y. The core routes it, and its routing is the only guard
    between services (#18 section 2). With world (every caller but a tune, which carries no
    item) and an item given (a message replied to, retransmitted, receipted, requeued or
    resent), the item must name a service that may send (service_refusal)."""
    st = gale_msg.status(a.core_port)
    if not st.get("ok"):
        return False, "the core's status can't be read: " + printable(st.get("error", "no reply"))
    training_seen(a, st)
    if a._training:
        return False, TRAINING_REFUSED
    if world and item is not None:
        why = service_refusal(a, item_service(item))
        if why:
            return False, "not sent: " + why
    modem = str(st.get("modem") or "")
    if BURST_ROUTE.match(modem) or modem == "loopback" or modem.startswith("loopback "):
        return True, modem
    return False, ("the core's route is not gale-tx WAV files (" + (printable(modem) or "not named")
                   + "): gale-term queues no traffic on it")


def value_shown(a, f, fields=None):
    """A field's value as drawn: a secret never; a choice by its label."""
    fields = fields if fields is not None else form_fields(a)
    if field_secret(f, fields):
        if a._frm["secrets"].get(f["key"]):
            return "(typed, hidden)"
        return "(held by the station)" if f.get("has_value") else ""
    v = form_resolved(a).get(f["key"], "")  # what the core will take, a default included
    if not v:
        return ""
    labels = dict(form_choices(f))
    if f.get("multi"):
        return " ".join(printable(labels.get(x, x)) for x in v.split())
    if v in labels and labels[v] != v:
        return printable(f"{v} {labels[v]}")
    lines = v.split("\n")
    return printable(lines[0]) + (f"  (+{len(lines) - 1} lines)" if len(lines) > 1 else "")


def confirm_values(a):
    """Every value the submit sends, as the member reads it: labels, choice labels; a
    secret field says only that it is set."""
    fields = form_fields(a)
    out = []
    for fx in (a._frm["form"] or {}).get("fixed") or []:
        if isinstance(fx, dict) and fx.get("key") and not any(h in str(fx["key"]).lower() for h in HIDDEN_WORDS):
            out.append(f"  {printable(fx['key'])} (set by the form): {printable(fx.get('value', ''))}")
    for f in fields:
        shown = value_shown(a, f, fields)
        if field_secret(f, fields):
            if shown:
                out.append(f"  {field_label(f)}: set, not shown")
        elif shown:
            out.append(f"  {field_label(f)}: {shown}")
    return [redact(a, x) for x in out]


def form_submit_start(a):
    """s: check, then ask the one question this submit needs (if any), then submit."""
    fr = a._frm
    form_check(a)
    if not form_ready(a):
        n = len(form_problems(a))
        forms_say(a, f"not submitted: {n} field(s) need a look" if n else "not submitted: not checked", True)
        return
    act = form_action(a)
    if not act:
        forms_say(a, "not submitted: this form has nothing to do for those answers", True)
        return
    title = printable((fr["form"] or {}).get("title") or form_id(a))
    rq = form_request(a)  # None: the template can't be read as the core reads it; ask everything
    res = form_resolved(a)
    if act in TEMPLATE_ACTIONS:
        what = "put back as built" if act == "form_template_reset" else "changed"
        target = printable((rq or {}).get("form") or "")
        set_confirm(a, {"kind": "template", "title": "Change a form's template",
                        "lines": [f"Form {target or '?'} is {what} on this box ({act}).",
                                  "It takes effect at once."] + confirm_values(a),
                        "question": "Change it?"})
        return
    traffic = act in TRAFFIC_ACTIONS or (act == "net_tape" and (
        rq is None or core_upper(core_trim(str(rq.get("send", "")))) in YES_WORDS))
    if traffic:
        ok, modem = burst_route(a)
        if not ok:
            forms_say(a, "not submitted: " + modem, True)
            return
        lines = [f"{title}: {act} queues traffic for the air.", WAV_NOT_KEYED + "."]
        lines += confirm_values(a)
        lines.append("  parts: the core splits anything over 6000 bytes into numbered parts")
        set_confirm(a, {"kind": "traffic", "title": "Queue traffic", "lines": lines, "question": "Queue it?",
                        "modem": modem})
        return
    # card_check with keymaster=Y accepts a keymaster. Fail closed: any value the request
    # carries that reads as yes, under any name, takes the question; so does a template
    # gale-term can't read as the core does.
    keymaster = act == "keymaster_accept" or (act == "card_check" and (
        rq is None or any(core_upper(core_trim(str(v))) in YES_WORDS for v in rq.values())))
    if keymaster:
        st = printable((rq or {}).get("station") or res.get("station") or "?")
        lines = [f"You accept {st} as your keymaster: this box takes key tapes on its authority.",
                 f"Only for {st}. Nothing else is accepted."] + confirm_values(a)
        set_confirm(a, {"kind": "keymaster", "title": f"Keymaster {st}", "lines": lines,
                        "question": f"Accept {st} as your keymaster?"})
        return
    form_submit_now(a)


def flush_keys():
    """Drop keys typed ahead, so a question is answered by a key pressed after it shows."""
    try:
        curses.flushinp()
    except curses.error:
        pass


def set_confirm(a, c):
    flush_keys()
    a._frm["confirm"] = c


def form_submit_now(a):
    """form_submit; the reply in a box, secrets dropped after it."""
    fr = a._frm
    r = gale_msg.form_submit(a.core_port, form_id(a), form_values(a))
    if not r.get("ok"):
        if isinstance(r.get("problems"), list) and r["problems"]:
            fr["check"] = {"ok": True, "ready": False, "problems": r["problems"]}
            forms_say(a, "not done: " + redact(a, r.get("error", "some fields need a look")), True)
            return
        lines = result_lines(a, r)
        forms_say(a, "not done: " + redact(a, r.get("error", "the call failed")), True)
        fr["box"] = {"title": f"{printable(form_id(a))}: not done", "lines": lines, "top": 0, "kind": "result"}
        return
    lines = result_lines(a, r)
    nxt = [str(n.get("form")) for n in (r.get("next_forms") or []) if isinstance(n, dict) and n.get("form")]
    fr["box"] = {"title": f"{printable(form_id(a))}: done ({printable(r.get('action', ''))})", "lines": lines,
                 "top": 0, "kind": "done", "next": nxt}
    forms_say(a, f"{printable(form_id(a))} done")
    forms_wipe(a)
    if fr["first_run"] and form_id(a) == "SETUP":
        fr["first_run"] = False


def hidden_key(k, secret_keys=()):
    k = str(k).lower()
    return k in secret_keys or any(h in k for h in HIDDEN_WORDS)


def flat_text(a, v, secret_keys):
    """A value from a reply in one line, its hidden keys left out."""
    if isinstance(v, dict):
        return "  ".join(f"{printable(k)} {flat_text(a, x, secret_keys)}" for k, x in v.items()
                         if not hidden_key(k, secret_keys) and k not in BLOB_KEYS and k != "question")
    if isinstance(v, list):
        return ", ".join(flat_text(a, x, secret_keys) for x in v)
    if isinstance(v, bool):
        return "yes" if v else "no"
    return redact(a, " ".join(str(v).split()) if v is not None else "-")


def keymaster_choice_lines(a, choices):
    """handout_import's keymaster_choices: each one shown, none acted on."""
    out = []
    for c in choices:
        if not isinstance(c, dict):
            continue
        st, fp, ch = printable(c.get("station", "?")), printable(c.get("fingerprint", "")), printable(c.get("choice", "?"))
        out.append(f"  keymaster {st} {fp}: {ch}")
        if c.get("question"):
            out.append(f"    {redact(a, c['question'])}")
        if ch == "undecided":
            out.append("    Answer it yourself on the Keymasters screen (K). Nothing was accepted.")
    return out


def result_lines(a, r):
    """The submit's reply as lines: what ran, what it missed, then the call's own reply
    with every frequency, passphrase and secret key left out, bundles and backups as
    their size, and keymaster choices shown and never acted on."""
    fields = form_fields(a)
    secret_keys = {str(f["key"]).lower() for f in fields if field_secret(f, fields)}
    secret_keys |= {str(f.get("_as")).lower() for f in fields if f.get("_as") and field_secret(f, fields)}
    out = []
    if r.get("error"):
        out.append("not done: " + redact(a, r["error"]))
    if r.get("not_done"):
        out.append("missed: " + redact(a, r["not_done"]))
    if r.get("next"):
        out.append("next: " + redact(a, r["next"]))
    res = r.get("result") if isinstance(r.get("result"), dict) else {}
    for k, v in res.items():
        if k in ("ok", "next") or hidden_key(k, secret_keys):
            continue
        if k == "keymaster_choices" and isinstance(v, list):
            out.append("keymaster choices (yours to make, one by one):")
            out += keymaster_choice_lines(a, v)
            continue
        if k == "waiting_on_member":
            out.append("waiting on your answer: " + ("yes: nothing opens until you choose" if v else "no"))
            continue
        if k == "handouts" and isinstance(v, list):
            for h in v:
                if isinstance(h, dict):
                    out.append("handout: " + flat_text(a, {x: y for x, y in h.items() if x != "keymaster_choices"},
                                                       secret_keys))
                    out += keymaster_choice_lines(a, h.get("keymaster_choices") or [])
            continue
        if k in BLOB_KEYS and isinstance(v, str):
            out.append(f"{k}: {len(v)} characters, not shown")
            continue
        if k == "question":
            out.append("question: " + redact(a, v))
            continue
        if isinstance(v, str) and "\n" in v:
            ls = v.split("\n")
            out.append(f"{printable(k)}:")
            out += ["  " + redact(a, ln) for ln in ls[:12]]
            if len(ls) > 12:
                out.append(f"  ... {len(ls) - 12} more lines")
            continue
        out.append(f"{printable(k)}: {flat_text(a, v, secret_keys)}")
    if res.get("next"):
        out.append("next: " + redact(a, res["next"]))
    return out or ["(no reply)"]


def form_edit(a, ask, ask_secret):
    """Enter on a field: a list for a choice; else typed, the mask checked before it is
    kept. A secret field is read with the echo off. An empty answer leaves it as it was."""
    f = form_current(a)
    if not f:
        return
    fr = a._frm
    fields = form_fields(a)
    ch = form_choices(f)
    if f.get("kind") in ("choice", "yesno"):
        if not ch:
            forms_say(a, f"{field_label(f)}: there's nothing to pick from yet", True)
            return
        cur = fr["vals"].get(f["key"], "")
        if f.get("multi"):
            fr["pick"] = {"f": f, "choices": ch, "i": 0, "on": set(cur.split()), "multi": True}
        else:  # no default selection: the cursor starts on (none) unless a value is already chosen
            vals = [v for v, _ in ch]
            fr["pick"] = {"f": f, "choices": [("", NONE_CHOICE)] + ch,
                          "i": vals.index(cur) + 1 if cur in vals else 0, "multi": False}
        return
    label = field_label(f)[:30]
    mask = printable(f.get("mask") or "")
    if field_secret(f, fields):
        v = ask_secret(f"{label} (hidden): ", int(f.get("max") or 200))
    elif f.get("kind") == "textblock":
        lines = []
        while len(lines) < MAX_FIELD_LINES:
            ln = ask(f"{label} line {len(lines) + 1} (empty ends): ", 200)
            if not ln:
                break
            lines.append(ln)
        v = "\n".join(lines)
    else:
        v = ask(f"{label} ({mask}): ", 200)
    if not v:
        return
    if f.get("upper") and not field_secret(f, fields):  # a secret goes exactly as typed
        v = v.upper()
    why = entry_problem(f, v)
    if why:
        forms_say(a, f"{label}: not taken: {why}", True)
        return
    form_set(a, f, v)
    forms_say(a, f"{label}: " + ("set, hidden" if field_secret(f, fields) else "set"))


def form_pick_key(a, k):
    fr = a._frm
    p = fr["pick"]
    if k in DOWN_KEYS:
        p["i"] = min(len(p["choices"]) - 1, p["i"] + 1)
    elif k in UP_KEYS:
        p["i"] = max(0, p["i"] - 1)
    elif k == ord(" ") and p["multi"]:
        v = p["choices"][p["i"]][0]
        p["on"].symmetric_difference_update({v})
    elif k in ENTER_KEYS:
        fr["pick"] = None
        if p["multi"]:
            order = [v for v, _ in p["choices"]]
            form_set(a, p["f"], " ".join(v for v in order if v in p["on"]))
        else:
            form_set(a, p["f"], p["choices"][p["i"]][0])
    elif k in BACK_KEYS:
        fr["pick"] = None


def form_help(a):
    """?: the current field's help, its mask and what it is for, in a box."""
    f = form_current(a)
    if not f:
        return
    fields = form_fields(a)
    lines = [printable(ln) for ln in str(f.get("help") or "No help for this field.").split("\n")] + [
             f"Mask: {printable(f.get('mask') or '')}{'  (' + printable(f['suffix']) + ')' if f.get('suffix') else ''}"
             + ("  required" if f.get("required") else "")
             + (f"  at most {f['max']}" if f.get("max") else "")]
    if field_secret(f, fields):
        lines.append("A secret: typed with the echo off and never shown again.")
    a._frm["box"] = {"title": f"Help: {field_label(f)}", "lines": lines, "top": 0, "kind": "info"}


def first_run_probe(a):
    """At start: setup_status. When it says setup is needed, SETUP is the first screen
    and the only one until it is done."""
    if not a.core_port:
        return False
    r = gale_msg.setup_status(a.core_port)
    if r.get("ok") and r.get("setup_needed") is True:
        first_run_open(a)
        return True
    return False


def first_run_open(a):
    fr = a._frm
    fr["first_run"] = True
    a._view = "forms"
    if not form_load(a, "SETUP"):
        fr["stage"] = "list"
        fr["forms"] = fr["forms"] or []
    else:
        forms_say(a, "This box has no station call yet: fill in SETUP first")


# ---- keymasters: the member chooses each one -----------------------------------------------

def keymasters_open(a):
    fr = a._frm
    km = gale_msg.keymaster_list(a.core_port)
    fr["km"] = km
    fr["rally"] = gale_msg.rally_status(a.core_port)
    fr["stage"], fr["box"], fr["pick"], fr["confirm"], fr["ksel"] = "keymasters", None, None, None, None
    if not km.get("ok"):
        forms_say(a, "core: no keymaster list: " + printable(km.get("error", "no reply")), True)


def keymaster_rows(a):
    """[(kind, entry)] the screen can pick: undecided first, then accepted, then refused."""
    km = a._frm["km"] or {}
    rows = []
    for kind in ("undecided", "accepted", "refused"):
        rows += [(kind, e) for e in (km.get(kind) or []) if isinstance(e, dict) and e.get("station")]
    return rows


def keymaster_selected(a):
    rows = keymaster_rows(a)
    i = a._frm["ksel"]
    return rows[i] if i is not None and 0 <= i < len(rows) else None


def keymaster_accept_start(a, ask):
    """a: accept the keymaster picked with j/k. The fingerprint read to the member is
    typed (never filled in from the list), then how it was checked, then one question."""
    sel = keymaster_selected(a)
    if not sel:
        forms_say(a, "pick a keymaster first (j/k)", True)
        return
    st = printable(sel[1]["station"])
    flush_keys()
    fp = (ask(f"fingerprint {st} read to you: ", 40) or "").strip().upper()
    if not fp:
        forms_say(a, "not accepted: no fingerprint typed")
        return
    how = (ask("checked: v by voice, p in person: ", 1) or "").strip().lower()
    how = {"v": "by voice", "p": "in person"}.get(how)
    if not how:
        forms_say(a, "not accepted: say how you checked it (v or p)")
        return
    set_confirm(a, {"kind": "km_accept", "title": f"Keymaster {st}", "station": sel[1]["station"],
                    "fingerprint": fp, "how": how,
                    "lines": [f"You accept {st} as your keymaster: this box takes key tapes on its authority.",
                              f"  fingerprint read to you: {printable(fp)}", f"  checked: {how}",
                              f"Only for {st}. Nothing else is accepted."],
                    "question": f"Accept {st} as your keymaster?"})


def keymaster_refuse_start(a):
    sel = keymaster_selected(a)
    if not sel:
        forms_say(a, "pick a keymaster first (j/k)", True)
        return
    st = printable(sel[1]["station"])
    set_confirm(a, {"kind": "km_refuse", "title": f"Keymaster {st}", "station": sel[1]["station"],
                    "lines": [f"You refuse {st} as a keymaster. Handouts waiting on it are dropped."],
                    "question": f"Refuse {st}?"})


def keymaster_answer_lines(a, r, what):
    if not r.get("ok"):
        return ["not done: " + printable(r.get("error", "no reply"))]
    out = [what]
    for k in ("handouts_dropped", "next"):
        if r.get(k) not in (None, ""):
            out.append(f"{k}: {flat_text(a, r[k], set())}")
    for h in r.get("handouts") or []:
        if isinstance(h, dict):
            out.append("handout: " + flat_text(a, {x: y for x, y in h.items() if x != "keymaster_choices"}, set()))
            out += keymaster_choice_lines(a, h.get("keymaster_choices") or [])
    return out


def confirm_yes(a):
    """y on a confirm screen: the one thing it asked about, and nothing else."""
    fr = a._frm
    c, fr["confirm"] = fr["confirm"], None
    if c["kind"] == "traffic":  # the route again, now: unchanged and still gale-tx or loopback
        ok, modem = burst_route(a)
        if not ok or modem != c.get("modem"):
            forms_say(a, "not queued: the core's route changed since the question" if ok
                      else "not queued: " + modem, True)
            return
        form_submit_now(a)
    elif c["kind"] in ("keymaster", "template"):
        form_submit_now(a)
    elif c["kind"] == "km_accept":
        r = gale_msg.keymaster_accept(a.core_port, c["station"], c["fingerprint"], c["how"])
        st = printable(c["station"])
        fr["box"] = {"title": f"Keymaster {st}", "lines": keymaster_answer_lines(a, r, f"{st} accepted as keymaster"),
                     "top": 0, "kind": "km"}
        forms_say(a, f"{st} accepted" if r.get("ok") else "not accepted: " + printable(r.get("error", "")),
                  not r.get("ok"))
    elif c["kind"] == "km_refuse":
        r = gale_msg.keymaster_refuse(a.core_port, c["station"])
        st = printable(c["station"])
        fr["box"] = {"title": f"Keymaster {st}", "lines": keymaster_answer_lines(a, r, f"{st} refused"), "top": 0,
                     "kind": "km"}
        forms_say(a, f"{st} refused" if r.get("ok") else "not refused: " + printable(r.get("error", "")),
                  not r.get("ok"))
    elif c["kind"] in ("tmpl_put", "tmpl_reset"):
        r = (gale_msg.form_template_put(a.core_port, c["form"], c["text"]) if c["kind"] == "tmpl_put"
             else gale_msg.form_template_reset(a.core_port, c["form"]))
        forms_say(a, (f"form {printable(c['form'])}: {printable(r.get('result', 'done'))}" if r.get("ok")
                      else "not changed: " + printable(r.get("error", "no reply"))), not r.get("ok"))
        forms_open(a)


# ---- templates from the list: read one, change one from a file, put one back --------------

def template_show(a):
    f = (a._frm["forms"] or [None])[a._frm["sel"]] if a._frm["forms"] else None
    if not f:
        return
    r = gale_msg.form_template_get(a.core_port, f["id"])
    if not r.get("ok"):
        forms_say(a, "core: no template: " + printable(r.get("error", "no reply")), True)
        return
    lines = [f"origin {printable(r.get('origin', '?'))}" + ("  changed here" if r.get("changed") else "")]
    lines += [printable(ln) for ln in str(r.get("text", "")).split("\n")]
    a._frm["box"] = {"title": f"Template {printable(f['id'])} (read only)", "lines": lines, "top": 0, "kind": "info"}


def template_put_start(a, ask):
    """E: a new template for the picked form, read from a file on this box; asked before
    it is sent (form_template_put)."""
    f = (a._frm["forms"] or [None])[a._frm["sel"]] if a._frm["forms"] else None
    if not f:
        return
    path = (ask(f"template file for {printable(f['id'])}: ", 200) or "").strip()
    if not path:
        return
    try:
        with open(path, "rb") as fh:
            raw = fh.read(MAX_TEMPLATE + 1)
    except OSError as e:
        forms_say(a, f"not read: {type(e).__name__}", True)
        return
    if len(raw) > MAX_TEMPLATE:
        forms_say(a, f"not taken: a template is at most {MAX_TEMPLATE // 1024} KB", True)
        return
    text = raw.decode("utf-8", "replace")
    lines = text.split("\n")
    set_confirm(a, {"kind": "tmpl_put", "title": f"Change form {printable(f['id'])}", "form": f["id"],
                    "text": text,
                    "lines": [f"Form {printable(f['id'])} gets the template in {printable(path)}",
                              f"({len(lines)} lines). It takes effect at once on this box."]
                    + ["  " + printable(ln) for ln in lines[:6]],
                    "question": "Change it?"})


def template_reset_start(a):
    f = (a._frm["forms"] or [None])[a._frm["sel"]] if a._frm["forms"] else None
    if not f:
        return
    set_confirm(a, {"kind": "tmpl_reset", "title": f"Put form {printable(f['id'])} back", "form": f["id"],
                    "lines": [f"Form {printable(f['id'])}: this box's own copy is dropped (form_template_reset).",
                              "A built-in form is back as built; one that isn't built in goes."],
                    "question": "Put it back?"})


# ---- forms keys --------------------------------------------------------------------------

def forms_key(a, k, ask, ask_secret):
    """A key on the forms screens. Returns False when the member leaves them (Esc on the
    list), which only happens once the box is set up."""
    fr = a._frm
    if fr["confirm"]:  # one question; y is yes, every other key is No
        c = fr["confirm"]
        if k in (ord("y"), ord("Y")):
            confirm_yes(a)
        else:
            fr["confirm"] = None
            forms_say(a, {"traffic": "not queued", "km_accept": "not accepted", "keymaster": "not accepted",
                          "km_refuse": "not refused"}.get(c["kind"], "not changed") + " (No): nothing was sent")
        return True
    if fr["box"]:
        b = fr["box"]
        if k in DOWN_KEYS:
            b["top"] = min(max(0, len(b["lines"]) - 1), b["top"] + 1)
        elif k in UP_KEYS:
            b["top"] = max(0, b["top"] - 1)
        else:
            fr["box"] = None
            if b["kind"] == "done":  # back to the list, on the first form offered next
                forms_open(a)
                ids = [f["id"] for f in fr["forms"] or []]
                for n in b.get("next") or []:
                    if n in ids:
                        fr["sel"] = ids.index(n)
                        break
            elif b["kind"] == "km":
                keymasters_open(a)
        return True
    if fr["pick"]:
        form_pick_key(a, k)
        return True
    if fr["stage"] == "keymasters":
        n = len(keymaster_rows(a))
        if k in DOWN_KEYS and n:
            fr["ksel"] = 0 if fr["ksel"] is None else min(n - 1, fr["ksel"] + 1)
        elif k in UP_KEYS and n:
            fr["ksel"] = 0 if fr["ksel"] is None else max(0, fr["ksel"] - 1)
        elif k == ord("a"):
            keymaster_accept_start(a, ask)
        elif k == ord("r"):
            keymaster_refuse_start(a)
        elif k == ord("g"):
            keymasters_open(a)
        elif k in BACK_KEYS:
            forms_open(a)
        return True
    if fr["stage"] == "form":
        n = len(form_fields(a))
        if k in DOWN_KEYS:
            fr["fsel"] = min(max(0, n - 1), fr["fsel"] + 1)
        elif k in UP_KEYS:
            fr["fsel"] = max(0, fr["fsel"] - 1)
        elif k in ENTER_KEYS:
            form_edit(a, ask, ask_secret)
        elif k == ord("h"):  # ? is the guide on every screen
            form_help(a)
        elif k == ord("s"):
            form_submit_start(a)
        elif k == ord("x"):
            f = form_current(a)
            if f:
                form_set(a, f, "")
        elif k == ord("P"):  # fill from what the station holds (the form's PREFILL key)
            vals = {key: v for key, v in a._frm["vals"].items() if v}
            if form_load(a, form_id(a), vals):
                forms_say(a, "filled from what the station holds" if (fr["form"] or {}).get("prefilled")
                          else "nothing held to fill it from")
        elif k in BACK_KEYS and not fr["first_run"]:
            forms_wipe(a)
            forms_open(a)
        return True
    # the list
    n = len(fr["forms"] or ())
    if k in DOWN_KEYS and n:
        fr["sel"] = min(n - 1, fr["sel"] + 1)
    elif k in UP_KEYS and n:
        fr["sel"] = max(0, fr["sel"] - 1)
    elif k in ENTER_KEYS and n:
        form_load(a, fr["forms"][fr["sel"]]["id"])
    elif k == ord("K") and not fr["first_run"]:
        keymasters_open(a)
    elif k == ord("e") and n:
        template_show(a)
    elif k == ord("E") and n and not fr["first_run"]:
        template_put_start(a, ask)
    elif k == ord("R") and n and not fr["first_run"]:
        template_reset_start(a)
    elif k == ord("g"):
        forms_open(a)
    elif k in BACK_KEYS and not fr["first_run"]:
        fr["stage"] = None
        return False
    return True


# ---- drawing the forms screens ----------------------------------------------------------

def forms_keys(a):
    fr = a._frm
    if fr["confirm"]:
        ks = [("y", "yes"), ("any other key", "No")]
    elif fr["box"]:
        ks = [("j/k", "scroll"), ("?", "guide"), ("any other key", "close")]
    elif fr["pick"]:
        ks = [("j/k", "choose")] + ([("Space", "mark")] if fr["pick"]["multi"] else []) + \
             [("Enter", "take it"), ("Esc", "leave it"), ("?", "guide")]
    elif fr["stage"] == "keymasters":
        ks = [("j/k", "pick"), ("a", "accept"), ("r", "refuse"), ("g", "again"), ("?", "guide"), ("Esc", "forms"),
              ("q", "quit")]
    elif fr["stage"] == "form":
        ks = [("Enter", "edit"), ("h", "field help"), ("s", "submit"), ("?", "guide"), ("x", "clear"),
              ("P", "fill")] + ([] if fr["first_run"] else [("Esc", "forms")]) + [("q", "quit"), ("j/k", "field")]
    elif fr["first_run"]:
        ks = [("j/k", "form"), ("Enter", "open"), ("?", "guide"), ("q", "quit")]
    else:
        ks = [("j/k", "form"), ("Enter", "open"), ("?", "guide"), ("K", "keymasters"), ("e", "template"),
              ("E", "change"), ("R", "put back"), ("Esc", "back"), ("q", "quit")]
    out = []
    for k, t in ks:
        out += [(k, "key"), (f" {t}  ", "dim")]
    return out


def form_rows(a, iw):
    """The form as rows: (field index or None, [(text, style)]); the form's fixed values
    first, each field on its line, its problems under it."""
    fr = a._frm
    fields = form_fields(a)
    rows = []
    fixed = [fx for fx in (fr["form"] or {}).get("fixed") or [] if isinstance(fx, dict) and fx.get("key")]
    for fx in fixed:
        if not hidden_key(fx["key"]):
            rows.append((None, [("  set by the form: ", "dim"),
                                (f"{printable(fx['key'])} = {printable(fx.get('value', ''))}", "normal")]))
    lw = max(14, min(30, iw // 3))
    for n, f in enumerate(fields):
        sel = n == fr["fsel"]
        lab = field_label(f) + ("*" if f.get("required") else "")
        lab = (lab[:lw - 1] + "~") if len(lab) > lw else lab
        segs = [("> " if sel else "  ", "key"), (f"{lab:<{lw}} ", "accent" if sel else "normal")]
        shown = value_shown(a, f, fields)
        ch = form_choices(f)
        if f.get("kind") in ("choice", "yesno") and ch and not f.get("multi") and \
                sum(len(v) + 3 for v, _ in ch) <= iw - lw - 4:
            cur = form_resolved(a).get(f["key"], "")
            segs += [(" ".join(f"[{v}]" if v == cur else v for v, _ in ch), "bright")]
        elif shown:
            segs += [(shown, "dim" if field_secret(f, fields) else "bright")]
        else:
            segs += [("-", "dim")]
        tail = (printable(f.get("suffix") or "") + "  " if f.get("suffix") else "") + f"({printable(f.get('mask', ''))})"
        segs += [("  " + tail, "dim")]
        rows.append((n, segs))
        for p in form_problems(a, f["key"]):
            rows.append((n, [("     " + redact(a, p.get("problem", "")), "error")]))
    for p in form_problems(a):  # problems naming no field the form draws
        if not any(p.get("field") == f["key"] for f in fields):
            rows.append((None, [("  " + redact(a, f"{p.get('field', '')}: {p.get('problem', '')}"), "error")]))
    return rows


def keymaster_lines(a, iw):
    """The keymasters screen: rally_status's summary, then undecided, accepted and refused."""
    fr = a._frm
    L = []
    rally = fr["rally"] or {}
    if rally.get("ok"):
        keys = rally.get("keys_now") or []
        L.append((None, [(f"station {printable(rally.get('station', '?'))} {printable(rally.get('fingerprint', ''))}"
                          f"  keys now {len(keys) if isinstance(keys, list) else 0}"
                          f"  cards {printable(rally.get('cards', '?'))}", "normal")]))
        und = rally.get("undecided") or []
        if und:
            L.append((None, [(f"{len(und)} keymaster(s) wait for your answer", "calling")]))
        if rally.get("next"):
            L.append((None, [("next: " + printable(rally["next"]), "dim")]))
    else:
        L.append((None, [("rally status: " + printable(rally.get("error", "no reply")), "dim")]))
    rows = keymaster_rows(a)
    heads = {"undecided": "Undecided: each one is yours to answer", "accepted": "Accepted", "refused": "Refused"}
    last = None
    for i, (kind, e) in enumerate(rows):
        if kind != last:
            L.append((None, [(heads[kind], "accent")]))
            last = kind
        sel = i == fr["ksel"]
        segs = [("> " if sel else "  ", "key"), (printable(e.get("station", "?")), "accent" if sel else "bright"),
                ("  " + printable(e.get("fingerprint", "")), "normal")]
        if e.get("from_handout_by"):
            segs.append(("  handout by " + printable(e["from_handout_by"]), "dim"))
        if e.get("source"):
            segs.append(("  " + printable(e["source"]), "dim"))
        L.append((i, segs))
        if kind == "undecided" and e.get("question"):
            L.append((i, [("     " + printable(e["question"]), "dim")]))
    if not rows:
        L.append((None, [("No keymasters held, accepted or refused.", "dim")]))
    return L


def draw_confirm(c, cf, w, room):
    """A yes/No question in a box: its lines, then the question; No is the default."""
    bw = min(w - 2, 78)
    lines = list(cf["lines"]) + ["", cf["question"] + "  y: yes.  Any other key: No (the default)."]
    bh = min(max(4, room + 1), 2 + sum(len(wrap(ln, bw - 4, 999) or [""]) for ln in lines))
    draw_box(c, 2, max(1, (w - bw) // 2), bh, bw, cf["title"], lines)


def draw_forms(a, m, w, h):
    fr = a._frm
    c = Canvas(w, h)
    c.put(0, 0, " " * w, "header")
    c.put(0, 1, "GALE-TERM", "brand")
    title = "First start" if fr["first_run"] else "Keymasters" if fr["stage"] == "keymasters" else "Forms"
    c.put(0, 12, title, "header_key")
    c.put(0, 13 + len(title), "(the message core's level-zero forms)" if not fr["first_run"]
          else "(no station call yet: SETUP first)", "header_dim")
    iw = w - 2
    keys = key_line_rows(forms_keys(a), iw)
    body_top, body_bot = 2, h - 3 - len(keys)  # then the help (2 rows), the message and the keys
    room = max(1, body_bot - body_top)
    if fr["stage"] == "form":
        form = fr["form"] or {}
        ready = form_ready(a)
        n = len(form_problems(a))
        act = form_action(a)
        state = ("ready", "accent") if ready else (f"{n} to fix", "error") if (fr["check"] or {}).get("ok") \
            else ("not checked", "error")
        c.segs(1, 1, [(printable(form.get("title") or form_id(a)), "accent"), (f"  {printable(form_id(a))}", "dim"),
                      (f"  runs {printable(act or '?')}  ", "dim"), state,
                      (f"  {printable(form.get('origin', ''))}", "dim")], iw)
        rows = form_rows(a, iw)
        if fr["tmpl"] is None:
            rows.insert(0, (None, [("  " + BLIND_NOTE, "calling")]))
        if act == "net_tape":  # the core sends the sealed tapes unless told N: say so on the form
            rq = form_request(a)
            sv = "Y" if rq is None else core_upper(core_trim(str(rq.get("send", ""))))
            rows.insert(0, (None, [(("  Send now is Y: submitting queues the sealed tapes for the air (asked first)"
                                     if sv == "Y" else "  Send now is N: the tapes are sealed and kept, not queued"),
                                    "calling" if sv == "Y" else "dim")]))
        mine = [i for i, (fi, _) in enumerate(rows) if fi == fr["fsel"]]
        first, last = (mine[0], mine[-1]) if mine else (0, 0)
        top = 0 if last < room else min(first, last - room + 1)
        for i, (_, segs) in enumerate(rows[top:top + room]):
            c.segs(body_top + i, 1, segs, iw)
        f = form_current(a)
        if f:
            help_ = printable(" ".join(str(f.get("help") or form.get("summary") or "").split()))
            if ready:
                help_ = "Clean: s submits it." + ("  " + help_ if help_ else "")
            for i, ln in enumerate(wrap(help_, iw, 2)):
                c.put(body_bot + i, 1, ln, "accent" if ready else "dim", iw)
        if fr["pick"]:
            p = fr["pick"]
            labels = [(("[x] " if v in p["on"] else "[ ] ") if p["multi"] else "") + printable(lab if lab == v or not v
                                                                                                else f"{v} {lab}")
                      for v, lab in p["choices"]]
            bw = min(iw, max(26, max(len(x) for x in labels) + 6))
            bh = min(len(labels) + 2, room)
            vis = bh - 2
            top_i = max(0, min(p["i"] - vis // 2, len(labels) - vis))
            draw_box(c, body_top, 4, bh, bw, "pick one" if not p["multi"] else "mark with Space",
                     [("> " if top_i + i == p["i"] else "  ") + x for i, x in enumerate(labels[top_i:top_i + vis])])
    elif fr["stage"] == "keymasters":
        rows = keymaster_lines(a, iw)
        c.put(1, 1, "Whose key tapes this box takes: your own choice, one keymaster at a time.", "accent", iw)
        mine = [i for i, (ki, _) in enumerate(rows) if ki is not None and ki == fr["ksel"]]
        top = 0 if not mine or mine[-1] < room else min(mine[0], mine[-1] - room + 1)
        for i, (_, segs) in enumerate(rows[top:top + room]):
            c.segs(body_top + i, 1, segs, iw)
        c.put(body_bot, 1, "a asks the fingerprint read to you, then one question. Nothing is accepted for you.",
              "dim", iw)
    else:
        fs = fr["forms"] or []
        c.put(1, 1, f"Forms ({len(fs)}): each enters one level-zero document through the core", "accent", iw)
        top = max(0, min(fr["sel"] - room // 2, len(fs) - room))
        for i, f in enumerate(fs[top:top + room]):
            n = top + i
            sel = n == fr["sel"]
            c.segs(body_top + i, 1, [("> " if sel else "  ", "key"), (f"{printable(f['id']):<13}", "accent" if sel
                                                                       else "bright"),
                                     (printable(f.get("title", "")), "normal"),
                                     ("  " + printable(f.get("origin", "")) if f.get("changed") else "", "dim")], iw)
        if fs:
            for i, ln in enumerate(wrap(printable(fs[fr["sel"]].get("summary", "")), iw, 2)):
                c.put(body_bot + i, 1, ln, "dim", iw)
    if fr["box"]:
        b = fr["box"]
        bw = min(iw, 78)
        bh = max(4, room + 1)
        if b["kind"] == "info":
            bh = min(bh, 2 + sum(len(wrap(ln, bw - 4, 999) or [""]) for ln in b["lines"]))
        lines = list(b["lines"])
        if b.get("next"):
            lines.append("Next: " + " ".join(printable(x) for x in b["next"]) + " (any key: the list)")
        draw_box(c, 1, max(1, (w - bw) // 2), bh, bw, b["title"], lines, b["top"])
    if fr["confirm"]:
        draw_confirm(c, fr["confirm"], w, room)
    if fr["msg"]:
        c.put(h - 1 - len(keys), 1, redact(a, fr["msg"]), "error" if fr["err"] else "accent", iw)
    put_key_rows(c, keys, iw)
    return c


# ---- the Message Machine screens: MSG-* and BBS-* -------------------------------------------
# The message core's screen spec (phoenix_nest_mars src/appliance-core/docs/
# gale-term-mm-bbs-screens.md at 3bb2370) is authoritative here. Each screen has the spec's
# frame on 80x25: line 1 the screen id, the station call and the UTC clock; line 2 the
# TRAINING banner while training is on; line 23 the message or action bar; line 24 the help
# line; line 25 the status strip (queued, on air, failed, link, EMCON, the hourly cap). Up and
# Down move, PgUp and PgDn page, Enter opens, / filters, ? opens the guide on this screen's id,
# Esc goes back, q or F10 goes to the main screen. Every question defaults to No.
#
# Every core call goes through mm_call, which holds the spec's call names (MM_CALLS). A call
# the core does not have yet answers as a stub: the screen says "not in this core yet" and
# nothing else happens.

MSG_LIST_N = 200  # messages asked of the core's list for a box (the core allows 1000)
MM_TIMEOUT_S = 5.0  # search, report, a re-run and export read the whole store: more than the poll's 1 s

MM_CALLS = {  # op: the core's call name, exactly as the spec gives it
    "list": "list", "get": "get", "mark": "mark", "mark_all": "mark_all", "qsl": "qsl", "export": "export",
    "retransmit": "retransmit", "tag": "tag", "correct": "correct", "pending": "pending", "search": "search",
    "log": "log", "activity_counters": "activity_counters", "report": "report", "bbs_get": "bbs_get",
    "bbs_set": "bbs_set", "guard_list": "guard_list", "guard_set": "guard_set", "alias_list": "alias_list",
    "alias_set": "alias_set", "alias_del": "alias_del", "route_list": "route_list", "route_set": "route_set",
    "route_del": "route_del", "route_move": "route_move", "route_rerun": "route_rerun", "keys_list": "keys_list",
    "purge": "purge", "parts_queue": "parts_queue", "parts_queue_send": "parts_queue_send",
    "parts_queue_drop": "parts_queue_drop", "hold": "hold", "release": "release", "cancel": "cancel",
    "requeue": "requeue"}
MM_TRAFFIC = ("qsl", "retransmit")  # ops that may queue traffic: the route check and a question first

MM_SCREENS = ("MSG-INBOX", "MSG-PENDING", "MSG-OUTBOX", "MSG-VIEW", "MSG-SEARCH", "MSG-ACTIVITY", "MSG-REPORTS",
              "BBS-SETUP", "BBS-GUARD", "BBS-ROUTES", "RESENDS")
MM_MAIN_KEYS = {ord("m"): "MSG-INBOX", ord("p"): "MSG-PENDING", ord("o"): "MSG-OUTBOX", ord("s"): "MSG-SEARCH",
                ord("a"): "MSG-ACTIVITY", ord("r"): "MSG-REPORTS", ord("b"): "BBS-SETUP", ord("g"): "BBS-GUARD",
                ord("u"): "BBS-ROUTES", ord("e"): "RESENDS"}  # c (MSG-COMPOSE) opens compose, on the Send screen
F10 = getattr(curses, "KEY_F10", -10)
PAGE_DOWN = (curses.KEY_NPAGE,)
PAGE_UP = (curses.KEY_PPAGE,)
ARROW_UP, ARROW_DOWN = (curses.KEY_UP,), (curses.KEY_DOWN,)
DEL_KEYS = (curses.KEY_DC,)  # Delete; 127 is Backspace on the Linux console, so not this


def mm_call(a, op, **args):
    """One core call by the spec's name. A call the core doesn't have is a stub reply:
    {"ok": False, "stub": True, "error": "CALL: not in this core yet"}."""
    name = MM_CALLS[op]
    req = {"cmd": name}
    req.update({k: v for k, v in args.items() if v is not None})
    r = gale_msg.request(a.core_port, req, timeout=MM_TIMEOUT_S)
    if not r.get("ok") and (not a.core_port or not_served(r)):
        return {"ok": False, "stub": True, "error": f"{name}: not in this core yet"}
    return r


def mm_err(r):
    return printable(r.get("error", "no reply"))


def mm_state():
    return {"sid": None, "stack": [], "msg": "", "err": False, "confirm": None,
            "box": {"MSG-INBOX": box_state("in"), "MSG-OUTBOX": box_state("out")},
            "view": None, "pending": pending_state(), "search": search_state(), "activity": activity_state(),
            "reports": reports_state(), "bbs": bbs_state(), "guard": guard_state(), "routes": routes_state(),
            "resends": resends_state(), "tuner": tuner_state(), "st": None}


def box_state(direction):
    return {"dir": direction, "rows": None, "sel": 0, "filter": "", "mine": False, "hide_delivered": False,
            "include_processed": False, "at": None, "error": "", "more": False, "last_id": ""}


def mm_say(a, text, err=False):
    a._mm["msg"], a._mm["err"] = text, err
    a._msg = text


def mm_open(a, sid, push=True):
    """Open a spec screen. Esc comes back to the one it was opened from."""
    mm = a._mm
    if not a.core_port:
        a._msg = f"{sid} needs the message core (--core-port)"
        return
    if push and a._view == "mm" and mm["sid"]:
        mm["stack"].append(mm["sid"])
    elif push:
        mm["stack"] = []
    mm["sid"], mm["msg"], mm["confirm"] = sid, "", None
    a._view = "mm"
    opener = MM_OPEN.get(sid)
    if opener:
        opener(a)


def mm_back(a):
    """Esc: the screen this one was opened from, else the main screen."""
    mm = a._mm
    mm["confirm"] = None
    if mm["stack"]:
        mm["sid"] = mm["stack"].pop()
        mm["msg"] = ""
    else:
        mm_main(a)


def mm_main(a):
    """q or F10: the main screen."""
    a._mm.update({"sid": None, "stack": [], "confirm": None, "msg": ""})
    a._view = "main"


def mm_ask(a, title, lines, question, then, traffic=False, refused="not sent", item=None):
    """One question, default No: y runs then(); every other key, Enter included, is No.
    A question that may queue traffic is offered only on the gale-tx or loopback route
    (not in training), and the route is asked again after the y. item: the message the
    traffic carries, which must name a service that may send (burst_route)."""
    modem = None
    if traffic:
        ok, modem = burst_route(a, item)
        if not ok:
            mm_say(a, f"{refused}: " + modem, True)
            return
        lines = list(lines) + [WAV_NOT_KEYED + " (transmit is pinned to the gale-tx WAV route)."]
    flush_keys()
    a._mm["confirm"] = {"title": title, "lines": list(lines), "question": question, "then": then, "modem": modem,
                        "item": item}


def mm_answer(a, k):
    c, a._mm["confirm"] = a._mm["confirm"], None
    if k not in (ord("y"), ord("Y")):
        mm_say(a, "No: nothing was done")
        return
    if c["modem"] is not None:
        ok, modem = burst_route(a, c.get("item"), c.get("world", True))
        if not ok or modem != c["modem"]:
            mm_say(a, "not sent: the core's route changed since the question" if ok else "not sent: " + modem, True)
            return
    c["then"]()


def dtg_text(m):
    """A message's DTG: the core's dtg when it gives one, else the time filed, as DDHHMMZ."""
    if m.get("dtg"):
        return printable(m["dtg"])[:8]
    try:
        return time.strftime("%d%H%MZ", time.gmtime(float(m.get("created_at"))))
    except (TypeError, ValueError, OverflowError):
        return "-"


def inbox_state_text(m):
    """The spec's inbox state (NEW, READ, QSL, PROC, DISC, DELIV) when the core gives it;
    until then the core's own state, in capitals."""
    return printable(m.get("inbox_state") or m.get("state") or "?").upper()


def msg_cols(m, n):
    """# DTG PREC FROM TO MSG ID STATE, as one row of segments."""
    prec = str(m.get("prec", "?"))[:1]
    rec = m.get("record") if isinstance(m.get("record"), int) else n  # the core's record number (MM's #)
    return [(f"{rec:>4} ", "dim"), (f"{dtg_text(m):<8} ", "normal"),
            (f"{prec:<4} ", "calling" if prec in ("Z", "O") else "normal"),
            (f"{printable(m.get('from', '?'))[:10]:<11}", "bright"), (f"{printable(m.get('to', '?'))[:10]:<11}", "normal"),
            (f"{printable(m.get('id', '?'))[:16]:<17}", "accent"), (inbox_state_text(m)[:10], "normal")]


MSG_HEAD = "   #  DTG      PREC FROM       TO         MSG ID           STATE"


def row_text(m):
    return " ".join(printable(str(m.get(k, ""))) for k in ("id", "from", "to", "prec", "state", "body", "dtg", "serial",
                                                           "type", "tag"))


def box_fetch(a, sid, force=False, more=False):
    """The box's messages: list {dir, mine, hide_delivered, include_processed, limit}, newest
    first. more=True asks the next page (after_id: the last one held) and adds it."""
    b = a._mm["box"][sid]
    if not force and not more and b["rows"] is not None and b["at"] == a._core["at"]:
        return
    r = mm_call(a, "list", dir=b["dir"], mine=b["mine"], hide_delivered=b["hide_delivered"],
                include_processed=b["include_processed"], limit=MSG_LIST_N,
                after_id=b["last_id"] if more and b["last_id"] else None)
    b["at"] = a._core["at"]
    if not r.get("ok"):
        if not more:
            b["rows"] = []
        b["error"] = mm_err(r)
        return
    rows = [m for m in (r.get("messages") or []) if isinstance(m, dict) and m.get("id")]
    b["rows"] = (b["rows"] or []) + rows if more else rows
    b["more"], b["last_id"] = r.get("more") is True, str(r.get("last_id") or "")
    b["error"] = ""


def box_rows(a, sid):
    b = a._mm["box"][sid]
    rows = b["rows"] or []
    if b["filter"]:
        f = b["filter"].upper()
        rows = [m for m in rows if f in row_text(m).upper()]
    return rows


def box_selected(a, sid):
    rows = box_rows(a, sid)
    if not rows:
        return None
    b = a._mm["box"][sid]
    b["sel"] = max(0, min(b["sel"], len(rows) - 1))
    return rows[b["sel"]]


def list_move(st, k, n, room):
    """Up/Down/PgUp/PgDn on a list's "sel". True when the key was a move."""
    if k in ARROW_DOWN:
        st["sel"] = min(max(0, n - 1), st["sel"] + 1)
    elif k in ARROW_UP:
        st["sel"] = max(0, st["sel"] - 1)
    elif k in PAGE_DOWN:
        st["sel"] = min(max(0, n - 1), st["sel"] + room)
    elif k in PAGE_UP:
        st["sel"] = max(0, st["sel"] - room)
    else:
        return False
    return True


def mm_room(h):
    return max(1, h - 7)  # lines 1-3 and 23-25 are the frame's and the column heads'


def mm_mark(a, mid, state, then=None):
    r = mm_call(a, "mark", id=mid, state=state)
    mm_say(a, f"{printable(mid)} marked {state}" if r.get("ok") else f"not marked: {mm_err(r)}", not r.get("ok"))
    if r.get("ok") and then:
        then()


def mm_qsl(a, m, send=False):
    """k: mark it QSL by this station (qsl send=N): nothing goes on the air. K: QSL and
    queue the receipt to the sender (qsl send=Y): traffic, so the route check and its own
    question come first."""
    mid = m["id"]

    def go():
        r = mm_call(a, "qsl", id=mid, send="Y" if send else "N")
        if not r.get("ok"):
            mm_say(a, f"not QSLed: {mm_err(r)}", True)
        elif send and r.get("sent"):
            mm_say(a, f"QSL {printable(mid)}: receipt queued {printable(r.get('out_id', ''))}"
                   + (" (held: EMCON)" if r.get("emcon") else ""))
        elif send:
            mm_say(a, f"QSL {printable(mid)}: marked; no receipt sent: {printable(r.get('not_sent') or 'the core said no')}")
        else:
            mm_say(a, f"QSL {printable(mid)}: marked (nothing sent; K sends the receipt)")
        mm_refresh(a)
        if a._mm["view"] and a._mm["sid"] == "MSG-VIEW":
            view_reload(a)
    if not send:
        go()
        return
    mm_ask(a, "QSL and receipt", [f"QSL {printable(mid)} from {printable(m.get('from', '?'))}, and queue the receipt "
                                  "to its sender (plain ACP 127 traffic only)."], "Send the receipt?", go, traffic=True,
           item=m)


def mm_export(a, mid):
    r = mm_call(a, "export", id=mid)
    files = r.get("files") if isinstance(r.get("files"), list) else []
    mm_say(a, (f"{printable(mid)} exported: " + ", ".join(printable(f) for f in files)
               + (f" in {printable(r['folder'])}" if r.get("folder") else ""))
           if r.get("ok") else f"not exported: {mm_err(r)}", not r.get("ok"))


def mm_refresh(a):
    for sid in ("MSG-INBOX", "MSG-OUTBOX"):
        a._mm["box"][sid]["rows"] = None


def box_key(a, sid, k, ask):
    box_fetch(a, sid)
    b = a._mm["box"][sid]
    rows = box_rows(a, sid)
    at_end = rows and b["sel"] >= len(rows) - 1
    if k in ARROW_DOWN + PAGE_DOWN and at_end and b["more"] and not b["filter"]:  # the next page (after_id)
        box_fetch(a, sid, more=True)
        rows = box_rows(a, sid)
    if list_move(b, k, len(rows), mm_room(a._mm.get("h", 25))):
        return
    m = box_selected(a, sid)
    if k in ENTER_KEYS and m:
        view_open(a, m["id"])
    elif k == ord("/"):
        b["filter"] = (ask("filter (empty: all): ", 40) or "").strip()
        b["sel"] = 0
    elif sid == "MSG-INBOX" and k in (ord("M"), ord("D"), ord("P")):
        key_ = {ord("M"): "mine", ord("D"): "hide_delivered", ord("P"): "include_processed"}[k]
        b[key_] = not b[key_]
        box_fetch(a, sid, force=True)
    elif sid == "MSG-INBOX" and k == ord("k") and m:
        mm_qsl(a, m, send=False)
    elif sid == "MSG-INBOX" and k == ord("K") and m:
        mm_qsl(a, m, send=True)
    elif sid == "MSG-INBOX" and k == ord("x") and m:
        mm_mark(a, m["id"], "processed", lambda: mm_refresh(a))
    elif k == ord("e") and m:
        mm_export(a, m["id"])
    elif sid == "MSG-INBOX" and k == ord("r") and m:
        message_reply(a, m)
    elif sid == "MSG-OUTBOX" and m and k in (ord("h"), ord("l"), ord("x"), ord("R")):
        outbox_op(a, m, {ord("h"): "hold", ord("l"): "release", ord("x"): "cancel", ord("R"): "requeue"}[k])
    elif k == ord("n"):
        compose_new(a)


def toggles_line(b):
    return [("[M]" if b["mine"] else " M ", "accent" if b["mine"] else "dim"), ("ine only  ", "dim"),
            ("[D]" if b["hide_delivered"] else " D ", "accent" if b["hide_delivered"] else "dim"),
            ("elivered hidden  ", "dim"),
            ("[P]" if b["include_processed"] else " P ", "accent" if b["include_processed"] else "dim"),
            ("rocessed shown", "dim")] + ([(f"   filter: {b['filter']}", "calling")] if b["filter"] else [])


def draw_box_screen(a, c, sid, w, h):
    b = a._mm["box"][sid]
    box_fetch(a, sid)
    iw = w - 2
    if sid == "MSG-INBOX":
        c.segs(2, 1, toggles_line(b) + ([("   more: Down at the end loads them", "calling")] if b["more"] else []), iw)
    else:
        q = len(a._core.get("queue") or [])
        c.segs(2, 1, [(f"Waiting to go {q}", "dim")] + ([(f"   filter: {b['filter']}", "calling")]
                                                        if b["filter"] else []), iw)
    c.put(3, 0, MSG_HEAD, "title", w)
    rows = box_rows(a, sid)
    room = mm_room(h) - 1
    if b["error"]:
        c.put(4, 1, b["error"], "error", iw)
    elif not rows:
        c.put(4, 1, "no messages received" if sid == "MSG-INBOX" else "no messages sent or waiting", "dim", iw)
    sel = max(0, min(b["sel"], len(rows) - 1))
    top = max(0, min(sel - room // 2, len(rows) - room))
    place = {q.get("id"): i + 1 for i, q in enumerate(a._core.get("queue") or [])}
    for i, m in enumerate(rows[top:top + room]):
        n = top + i
        segs = msg_cols(m, n + 1)
        if place.get(m.get("id")):
            segs.append((f" #{place[m['id']]}", "dim"))
        if n == sel:
            c.put(4 + i, 0, " " * w, "selected")
            segs = [(t, "selected") for t, _ in segs]
        c.segs(4 + i, 0, segs, w)
        c.hits.append((4 + i, 0, w, ("row", (sid, n)), f"{printable(m.get('id', ''))}: click selects, "
                                                        "double click opens (Enter)"))


def box_help(a, sid):
    if sid == "MSG-INBOX":
        return [("Enter", "view"), ("k", "QSL"), ("K", "QSL+receipt"), ("x", "processed"), ("e", "export"),
                ("r", "reply"), ("/", "filter"), ("n", "new"), ("?", "guide"), ("Esc", "back"), ("q", "main")]
    return [("Enter", "view"), ("h", "hold"), ("l", "release"), ("x", "cancel"), ("R", "requeue"), ("e", "export"),
            ("/", "filter"), ("n", "new"), ("?", "guide"), ("Esc", "back"), ("q", "main")]


# ---- MSG-VIEW ---------------------------------------------------------------------------

VIEW_TABS = ("TEXT", "DECODED", "EVENTS", "PROPS")
# The props get documents (the core's docs/api.md, "get: MSG-VIEW"), in its order. Only these
# are drawn: an allowlist, so a key the core adds later (key material, a frequency) never is.
PROP_KEYS = (("precedence", "precedence"), ("compress", "compress"), ("encrypt", "encrypt"), ("key", "key name"),
             ("source", "source"), ("destination", "destination"), ("ale", "ALE address"),
             ("data_rate", "data rate"), ("interleave", "interleave"), ("checksum", "checksum"),
             ("props_note", "note"))
NO_KEY_TEXT = "No key for this message on this station."


def view_get(a, mid):
    """get {id, read: Y}: the message, its in-box row, events, props, decoded, corrected_text.
    Opening it in MSG-VIEW marks it read, as the core says."""
    r = mm_call(a, "get", id=mid, read="Y")
    ms = [m for m in (r.get("messages") or []) if isinstance(m, dict)] if r.get("ok") else []
    if not ms:
        return None, (mm_err(r) if not r.get("ok") else "no such message")
    m = dict(ms[0])
    row = next((x for x in (r.get("inbox") or []) if isinstance(x, dict)), {})
    m["row"] = row
    for k in ("events", "props", "decoded", "decoded_note", "corrected_text"):
        if k in r:
            m[k] = r[k]
    return m, ""


def view_open(a, mid):
    m, why = view_get(a, mid)
    if m is None:
        mm_say(a, "not opened: " + why, True)
        return
    a._mm["view"] = {"m": m, "tab": 0, "top": 0}
    mm_open(a, "MSG-VIEW")


def view_reload(a):
    v = a._mm["view"]
    m, _ = view_get(a, v["m"]["id"])
    if m is not None:
        v["m"] = m


def view_tab_lines(a, width):
    v = a._mm["view"]
    m = v["m"]
    tab = VIEW_TABS[v["tab"]]

    def text_lines(text, style="bright"):
        out = []
        for ln in message_lines(text):
            out += wrap(ln, width, 999) or [""]
        return [(x, style) for x in out]
    if tab == "TEXT":
        out = text_lines(m.get("body", ""))
        if m.get("corrected_text"):
            out += [("", None), ("--- the corrected copy (E); the original above is kept ---", "accent")]
            out += text_lines(m["corrected_text"], "normal")
        return out
    if tab == "DECODED":
        if "decoded" not in m:
            return [("get gives no decoded text: not in this core yet", "dim")]
        if not m.get("decoded"):
            return [(printable(m.get("decoded_note") or NO_KEY_TEXT), "calling")]
        return text_lines(m["decoded"])
    if tab == "EVENTS":
        ev = m.get("events")
        if ev is None:
            return [("get gives no events: not in this core yet", "dim")]
        out = []
        for e in ev:
            if isinstance(e, dict):
                out.append((f"{hms(e.get('ts')) if isinstance(e.get('ts'), (int, float)) else '--:--:--Z'}  "
                            + printable(e.get("text", "")), "normal"))
        return out or [("no events", "dim")]
    props = m.get("props")
    if not isinstance(props, dict):
        return [("get gives no props: not in this core yet", "dim")]
    out = []
    for k, label in PROP_KEYS:
        if k in props:
            val = props[k]
            val = ("yes" if val else "no") if isinstance(val, bool) else printable(val) or "-"
            out.append((f"{label:<14}{val}", "dim" if k == "props_note" else "normal"))
    return out


def view_header(m):
    row = m.get("row") or {}

    def when(k):
        try:
            return time.strftime("%Y-%m-%d %H:%MZ", time.gmtime(float(row.get(k, m.get(k)))))
        except (TypeError, ValueError, OverflowError):
            return "-"
    qsl = row.get("qsl", m.get("qsl"))
    qsl = ", ".join(printable(x) for x in qsl) if isinstance(qsl, list) and qsl else "-"
    deliv = row.get("delivered")
    return [[("record ", "dim"), (printable(row.get("record", "-")), "normal"), ("  DTG ", "dim"),
             (printable(row.get("dtg") or "-"), "normal"), ("  received ", "dim"), (when("created_at"), "normal"),
             ("  stored ", "dim"), (when("updated_at"), "normal")],
            [("id ", "dim"), (printable(m.get("id", "?")), "accent"), ("  from ", "dim"),
             (printable(m.get("from", "?")), "bright"), ("  to ", "dim"), (printable(m.get("to", "?")), "normal"),
             ("  tag ", "dim"), (printable(row.get("tag") or "-"), "normal")],
            [("QSL ", "dim"), (qsl, "normal"), ("  delivered ", "dim"),
             ("-" if deliv is None else "yes" if deliv else "no", "normal"),
             ("  state ", "dim"), (inbox_state_text(row or m), "normal")]
            + ([("  corrected copy kept", "accent")] if row.get("corrected") else [])]


def view_key(a, k, ask):
    v = a._mm["view"]
    m = v["m"]
    n = len(view_tab_lines(a, a._mm.get("iw", 78)))
    room = mm_room(a._mm.get("h", 25)) - 4
    if k == curses.KEY_RIGHT:
        v["tab"], v["top"] = (v["tab"] + 1) % len(VIEW_TABS), 0
    elif k == curses.KEY_LEFT:
        v["tab"], v["top"] = (v["tab"] - 1) % len(VIEW_TABS), 0
    elif k in ARROW_DOWN:
        v["top"] = min(max(0, n - room), v["top"] + 1)
    elif k in ARROW_UP:
        v["top"] = max(0, v["top"] - 1)
    elif k in PAGE_DOWN:
        v["top"] = min(max(0, n - room), v["top"] + room)
    elif k in PAGE_UP:
        v["top"] = max(0, v["top"] - room)
    elif k == ord("k"):
        mm_qsl(a, m, send=False)
    elif k == ord("K"):
        mm_qsl(a, m, send=True)
    elif k == ord("x"):
        mm_mark(a, m["id"], "processed", lambda: view_reload(a))
    elif k == ord("d"):
        mm_mark(a, m["id"], "discarded", lambda: view_reload(a))
    elif k == ord("e"):
        mm_export(a, m["id"])
    elif k == ord("y"):
        copy_groups(a, m)
    elif k == ord("t"):
        text = ask("operator tag (empty: unchanged): ", 60)
        if text:
            r = mm_call(a, "tag", id=m["id"], text=text)
            mm_say(a, "tag set" if r.get("ok") else f"tag not set: {mm_err(r)}", not r.get("ok"))
            view_reload(a)
    elif k == ord("E"):
        view_correct(a, ask)
    elif k == ord("T"):
        view_retransmit(a, ask)
    elif k == ord("r"):
        message_reply(a, m)


def copy_groups(a, m):
    """y: gale-term's own clipboard (the console has none): the message's cipher groups, or its
    text when it has none. v pastes it into a compose field."""
    lines = message_lines(m.get("body", ""))
    groups = [ln for ln in lines if ln.strip() and all(len(g) >= 4 and g.isalnum() for g in ln.split())
              and len(ln.split()) >= 3]
    a._clip = "\n".join(groups or [ln for ln in lines if ln.strip()])
    mm_say(a, f"copied {len(groups) or len(a._clip.splitlines())} line(s) of "
              f"{'groups' if groups else 'text'}: v pastes them into a compose field")


def report_export(a):
    """e: the report as shown, written to DIR/export (gale-term's data partition)."""
    rp = a._mm["reports"]
    if rp["out"] is None:
        mm_say(a, "no report to export: 1, 2 or 3 first", True)
        return
    folder = os.path.join(a.dir, "export")
    name = re.sub(r"[^A-Za-z0-9_.-]", "_", f"{rp.get('kind') or 'report'}-{rp['from']}-{rp['to']}.txt")
    try:
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, name), "w") as f:
            f.write("\n".join(rp["out"]) + "\n")
    except OSError as e:
        mm_say(a, f"not exported: {type(e).__name__}", True)
        return
    mm_say(a, f"exported to {os.path.join(folder, name)}")


def view_correct(a, ask):
    """E: a corrected copy, typed a line at a time (empty line ends); the original is kept."""
    lines = []
    while len(lines) < MAX_FIELD_LINES * 5:
        ln = ask(f"corrected line {len(lines) + 1} (empty ends): ", 200)
        if not ln:
            break
        lines.append(ln)
    if not lines:
        mm_say(a, "not corrected: nothing typed")
        return
    m = a._mm["view"]["m"]
    r = mm_call(a, "correct", id=m["id"], body="\n".join(lines))
    mm_say(a, "corrected copy saved; the original is kept" if r.get("ok") else f"not saved: {mm_err(r)}",
           not r.get("ok"))


def route_streams(a):
    r = mm_call(a, "route_list")
    seen = []
    for x in (r.get("rules") or []) if r.get("ok") else []:
        if isinstance(x, dict) and x.get("route") and x["route"] not in seen:
            seen.append(str(x["route"]))
    return seen


def view_retransmit(a, ask):
    """T: retransmit, after the panel's values and one question (default No). The route
    check comes first: nothing is offered off the pinned gale-tx WAV route or in training."""
    m = a._mm["view"]["m"]
    ok, why = burst_route(a, m)
    if not ok:
        mm_say(a, "not sent: " + why, True)
        return
    streams = route_streams(a)
    route = (ask(f"route ({', '.join(streams)[:30] or 'none listed'}; Enter: {streams[0] if streams else 'none'}): ",
                 30) or (streams[0] if streams else "")).strip()
    to = (ask(f"recipient (Enter: {printable(m.get('from', ''))}): ", 40) or str(m.get("from", ""))).strip().upper()
    st = gale_msg.status(a.core_port)
    de = (ask(f"DE (Enter: {printable(st.get('station', ''))}): ", 20) or str(st.get("station", ""))).strip().upper()
    ale = (ask("ALE address (Enter: none): ", 20) or "").strip().upper()
    key = (ask("key name (Enter: none; our cipher keys only): ", 16) or "").strip().upper()
    comp = (ask("compress? y/N: ", 1) or "").strip().lower() == "y"
    lines = (ask("lines (Enter: whole message; e.g. 3-7): ", 20) or "").strip()
    if not to:
        mm_say(a, "not sent: no recipient", True)
        return
    req = {"id": m["id"], "route": route or None, "to": to, "de": de or None, "ale": ale or None, "key": key or None,
           "compress": comp, "lines": lines or None, "confirm": "Y"}  # confirm=Y: sent only after the y below
    shown = [f"Retransmit {printable(m['id'])}", f"  route {printable(route or '-')}  to {printable(to)}  "
             f"DE {printable(de or '-')}", f"  ALE address {printable(ale or '-')}  key {printable(key or 'none')}  "
             f"compress {'Y' if comp else 'N'}", f"  {'lines ' + printable(lines) if lines else 'the whole message'}"]

    def go():
        r = mm_call(a, "retransmit", **req)
        mm_say(a, (f"queued {printable(r.get('out_id', ''))} on {printable(r.get('route', ''))}"
                   + (" (held: EMCON)" if r.get("emcon") else "")) if r.get("ok") else f"not sent: {mm_err(r)}",
               not r.get("ok"))
    mm_ask(a, "Transmit", shown, "Queue it?", go, traffic=True, item=m)


def draw_view_screen(a, c, w, h):
    v = a._mm["view"]
    if not v:
        return
    iw = w - 2
    for i, segs in enumerate(view_header(v["m"])):
        c.segs(2 + i, 1, segs, iw)
    tabs, x = [], 1
    for i, t in enumerate(VIEW_TABS):
        label = f"[{t}]" if i == v["tab"] else f" {t} "
        tabs += [(label, "accent" if i == v["tab"] else "dim"), (" ", "dim")]
        c.hits.append((5, x, x + len(label), ("tab", i), f"{t}: click shows this tab (Left/Right)"))
        x += len(label) + 1
    c.segs(5, 1, tabs + [("  Left/Right", "dim")], iw)
    lines = view_tab_lines(a, iw)
    room = mm_room(h) - 4
    top = max(0, min(v["top"], max(0, len(lines) - room)))
    for i, (t, st) in enumerate(lines[top:top + room]):
        c.put(6 + i, 1, t, st, iw)
    put_fit(c, h - 3, 1, keyline(VIEW_ACTIONS), iw)  # always: the result goes on line 22 here


VIEW_ACTIONS = [("k", "QSL"), ("K", "rcpt"), ("x", "proc"), ("d", "disc"), ("e", "export"), ("y", "copy"),
                ("T", "transmit"), ("t", "tag"), ("E", "edit")]  # the action bar, line 23: fits 78 columns


def view_help(a):
    return [("Left/Right", "tab"), ("Up/Down", "scroll"), ("r", "reply"), ("?", "guide"), ("Esc", "back"),
            ("q", "main")]


# ---- replying from MSG-INBOX or MSG-VIEW: compose, addressed back ------------------------

def message_reply(a, m):
    """R: a reply to a message received: compose's template picker, the form addressed back
    to its sender. It is sent, or not, like any new message."""
    if not m:
        mm_say(a, "pick a message first", True)
        return
    if m.get("direction") == "out":
        mm_say(a, "a reply answers a message received, not one sent", True)
        return
    sender = printable(m.get("from") or "").strip()
    if not sender:
        mm_say(a, "no sender to reply to", True)
        return
    why = service_refusal(a, item_service(m))  # a reply carries the service of what it answers
    if why:
        mm_say(a, "no reply: " + why, True)
        return
    if a._cmp["stage"]:
        compose_close(a)
    a._cmp["reply"] = {"id": printable(m.get("id", "")), "to": sender, "service": item_service(m)}
    a._view, a._send_route = "send", "core"
    compose_open(a)
    if a._cmp["stage"] != "pick":  # no templates: back where it came from, saying why
        a._cmp["reply"] = None
        a._view = "mm"
        mm_say(a, a._send_msg or "core: no templates", True)
        return
    compose_say(a, f"reply to {a._cmp['reply']['id']}: pick a template; it goes to {sender}")


def compose_new(a):
    """c on the main screen (MSG-COMPOSE), n on a message screen: a new message."""
    if not a.core_port:
        a._msg = "MSG-COMPOSE needs the message core (--core-port)"
        return
    if a._cmp["stage"]:
        compose_close(a)
    a._view, a._send_route = "send", "core"
    compose_open(a)


# ---- the frame -------------------------------------------------------------------------

def key_rows(ks, width, most):
    """[(key, text)] split into rows that fit `width` (2 spaces after each pair), at most
    `most` rows; the last row takes what is left (put_fit drops only past the last row)."""
    rows, cur, used = [], [], 0
    for k, t in ks:
        n = len(k) + 1 + len(t)
        if cur and used + n + 2 > width and len(rows) < most - 1:  # as put_fit counts: the pair and 2 spaces
            rows.append(cur)
            cur, used = [], 0
        cur.append((k, t))
        used += n + 2
    return rows + ([cur] if cur else [])


def keyline(ks):
    out = []
    for k, t in ks:
        out += [(k, "key"), (f" {t}  ", "dim")]
    return out


def key_line_rows(segs, width, most=2):
    """A key line's segments [(key, "key"), (text, "dim"), ...] as the rows it needs at
    `width`, every key shown (at most `most` rows): the forms, compose, guide and the
    other non-spec screens wrap their keys the way the spec screens do."""
    pairs = [(segs[i][0], " ".join(segs[i + 1][0].split())) for i in range(0, len(segs) - 1, 2)]
    return [keyline(r) for r in key_rows(pairs, width, most)]


def put_key_rows(c, rows, width):
    """Key rows on the screen's last rows, the last on the bottom line."""
    for i, row in enumerate(rows):
        y = c.h - len(rows) + i
        c.put(y, 0, " " * c.w)
        put_fit(c, y, 1, row, width)


def status_strip(a, m):
    """Line 25: queued, on air, failed, link, EMCON and the hourly airtime cap."""
    st = ((m or {}).get("core") or {}).get("st") or {}
    if not st.get("ok"):
        return [("core " + core_note({"st": st}).replace("core ", ""), "error")]
    link = st.get("link") if isinstance(st.get("link"), dict) else {}
    up = [x for x in link.get("stations") or [] if isinstance(x, dict) and x.get("state") == "linked"]
    segs = [(f"queued {st.get('queued', 0)}", "normal"),
            (f"on air {printable(st.get('sending') or '-')}", "calling" if st.get("sending") else "normal"),
            (f"failed {st.get('failed', 0)}", "error" if st.get("failed") else "normal"),
            (("link " + ", ".join(printable(x.get("station", "?")) for x in up)) if up else "link -", "normal"),
            ("EMCON ON" if st.get("emcon") else "EMCON off", "error" if st.get("emcon") else "normal"),
            cap_seg(st.get("cap"))]
    return segs


def cap_seg(cap):
    """status.cap, the one airtime cap over every automatic source: used of per_hour, or no
    cap (room -1); when full, when room opens again."""
    if not isinstance(cap, dict):
        return ("cap ?", "dim")
    room = cap.get("room")
    if room == -1:
        return ("cap none", "dim")
    text = f"cap {printable(cap.get('used', '?'))}/{printable(cap.get('per_hour', '?'))}"
    if room == 0:
        try:
            at = float(cap.get("resets_at") or 0)
        except (TypeError, ValueError):
            at = 0
        return (text + (" full until " + time.strftime("%H:%MZ", time.gmtime(at)) if at else " full"), "error")
    return (text, "normal")


MM_HELP = {}  # sid: function(a) -> [(key, text)]
MM_DRAW = {}  # sid: function(a, c, w, h)
MM_KEY = {}   # sid: function(a, k, ask)
MM_OPEN = {}  # sid: function(a), run on opening
MM_SELECT = {}  # sid: function(a, n): a click on row n selects it


def draw_mm(a, m, w, h):
    mm = a._mm
    sid = mm["sid"]
    c = Canvas(w, h)
    mm["iw"], mm["h"] = w - 2, h
    c.put(0, 0, " " * w, "header")
    c.put(0, 1, sid, "header_key")
    st = ((m.get("core") or {}).get("st")) or {}
    mm["st"] = st  # the screens that read the core's status as drawn (TUNER: its tuner block)
    right = f"{printable(st.get('station') or '-')}  {time.strftime('%H:%M:%SZ', time.gmtime(m['now']))}"
    c.put(0, max(len(sid) + 3, w - len(right) - 1), right, "header_dim")
    draw = MM_DRAW.get(sid)
    if draw:
        draw(a, c, w, h)
    if mm["confirm"]:
        draw_confirm(c, mm["confirm"], w, max(1, h - 6))
    if mm["confirm"]:
        ks = [("y", "yes"), ("any other key, Enter too", "No")]
    else:
        ks = MM_HELP.get(sid, lambda a: [("?", "guide"), ("Esc", "back"), ("q", "main")])(a)
    rows = key_rows(ks, w - 2, 2 if sid != "MSG-VIEW" else 1)  # every key shown: a second help row (line 23)
    for i, row in enumerate(rows):
        y = h - 1 - len(rows) + i
        c.put(y, 0, " " * w)
        put_fit(c, y, 1, keyline(row), w - 2)
    if mm["msg"]:  # line 23; line 22 when line 23 holds help or the action bar
        y = h - 3 if len(rows) == 1 and sid != "MSG-VIEW" else h - 4
        c.put(y, 0, " " * w)
        c.put(y, 1, mm["msg"], "error" if mm["err"] else "accent", w - 2)
    c.segs(h - 1, 1, fit(status_strip(a, m), w - 2, sep="  "), w - 2)
    return c


def mm_key(a, k, ask):
    """A key on a spec screen. The question first; then ? (the guide, taken before this),
    Esc, q and F10; then the screen's own keys."""
    mm = a._mm
    if mm["confirm"]:
        mm_answer(a, k)
        return
    if k in (27, curses.KEY_BACKSPACE):
        mm_back(a)
        return
    if k in (ord("q"), ord("Q"), F10):
        mm_main(a)
        return
    mm["msg"] = ""
    fn = MM_KEY.get(mm["sid"])
    if fn:
        fn(a, k, ask)


MM_DRAW.update({"MSG-INBOX": lambda a, c, w, h: draw_box_screen(a, c, "MSG-INBOX", w, h),
                "MSG-OUTBOX": lambda a, c, w, h: draw_box_screen(a, c, "MSG-OUTBOX", w, h),
                "MSG-VIEW": lambda a, c, w, h: draw_view_screen(a, c, w, h)})
MM_KEY.update({"MSG-INBOX": lambda a, k, ask: box_key(a, "MSG-INBOX", k, ask),
               "MSG-OUTBOX": lambda a, k, ask: box_key(a, "MSG-OUTBOX", k, ask),
               "MSG-VIEW": view_key})
MM_HELP.update({"MSG-INBOX": lambda a: box_help(a, "MSG-INBOX"), "MSG-OUTBOX": lambda a: box_help(a, "MSG-OUTBOX"),
                "MSG-VIEW": view_help})
MM_SELECT.update({"MSG-INBOX": lambda a, n: a._mm["box"]["MSG-INBOX"].update(sel=n),
                  "MSG-OUTBOX": lambda a, n: a._mm["box"]["MSG-OUTBOX"].update(sel=n)})
MM_OPEN.update({"MSG-INBOX": lambda a: box_fetch(a, "MSG-INBOX", force=True),
                "MSG-OUTBOX": lambda a: box_fetch(a, "MSG-OUTBOX", force=True)})


# ---- MSG-PENDING (p): the pending action queue, and messages that failed formatting ---------

def pending_state():
    return {"pending": [], "errors": [], "focus": 0, "sel": [0, 0], "error": "", "last": "", "fetched": False}


def pending_fetch(a):
    p = a._mm.setdefault("pending", pending_state())
    r = mm_call(a, "pending", limit=MSG_LIST_N)
    p["fetched"] = True
    if not r.get("ok"):
        p["pending"], p["errors"], p["error"] = [], [], mm_err(r)
        return
    p["pending"] = [m for m in (r.get("pending") or []) if isinstance(m, dict) and m.get("id")]
    p["errors"] = [e for e in (r.get("errors") or []) if isinstance(e, dict) and e.get("id")]
    p["last"] = printable(r.get("last_processed") or p["last"])
    p["counts"] = (r.get("pending_count", len(p["pending"])), r.get("errors_count", len(p["errors"])))
    p["error"] = ""
    for i, lst in enumerate((p["pending"], p["errors"])):
        p["sel"][i] = max(0, min(p["sel"][i], len(lst) - 1))


def pending_room(h):
    return max(1, (mm_room(h) - 3) // 2)


def pending_selected(a):
    p = a._mm["pending"]
    lst = (p["pending"], p["errors"])[p["focus"]]
    return lst[p["sel"][p["focus"]]] if lst else None


def pending_mark_all(a, lst, state, what):
    p = a._mm["pending"]
    n = len(p["pending"] if lst == "pending" else p["errors"])

    def go():
        r = mm_call(a, "mark_all", list=lst, state=state)
        mm_say(a, f"{what}: done" if r.get("ok") else f"not done: {mm_err(r)}", not r.get("ok"))
        pending_fetch(a)
    mm_ask(a, what, [f"{what}: all {n} in the {'pending action' if lst == 'pending' else 'formatting errors'} "
                     "list, at once."], f"{what}?", go)


def pending_key(a, k, ask):
    p = a._mm["pending"]
    lst = (p["pending"], p["errors"])[p["focus"]]
    st = {"sel": p["sel"][p["focus"]]}
    if list_move(st, k, len(lst), pending_room(a._mm.get("h", 25))):
        p["sel"][p["focus"]] = st["sel"]
        return
    m = pending_selected(a)
    if k == 9:
        p["focus"] = 1 - p["focus"]
    elif k in ENTER_KEYS and m:
        view_open(a, m["id"])
    elif k == ord("x") and m and p["focus"] == 0:
        mm_mark(a, m["id"], "processed", lambda: (p.update(last=printable(m["id"])), pending_fetch(a)))
    elif k == ord("X"):
        pending_mark_all(a, "pending", "processed", "Mark all processed")
    elif k == ord("d") and m and p["focus"] == 1:
        mm_mark(a, m["id"], "discarded", lambda: pending_fetch(a))
    elif k == ord("D"):
        pending_mark_all(a, "errors", "discarded", "Discard all errors")
    elif k == ord("g"):
        pending_fetch(a)


def draw_pending(a, c, w, h):
    p = a._mm["pending"]
    iw = w - 2
    np_, ne = p.get("counts") or (len(p["pending"]), len(p["errors"]))
    c.segs(2, 1, [(f"Pending: {np_}", "accent"), (f"   Errors: {ne}", "accent"),
                  (f"   Last processed: {p['last'] or '-'}", "dim")], iw)
    room = pending_room(h)
    y = 3
    for li, (title, lst) in enumerate((("Pending action", p["pending"]), ("Formatting errors", p["errors"]))):
        c.put(y, 1, title + ("  <" if p["focus"] == li else ""), "accent" if p["focus"] == li else "title", iw)
        y += 1
        if p["error"] and li == 0:
            c.put(y, 1, p["error"], "error", iw)
        elif not lst:
            c.put(y, 1, "none", "dim", iw)
        sel = p["sel"][li]
        top = max(0, min(sel - room // 2, len(lst) - room))
        for i, m in enumerate(lst[top:top + room]):
            n = top + i
            if li == 0:
                segs = msg_cols(m, n + 1)
            else:
                errs = m.get("errors") or []
                segs = [(f"{n + 1:>3} ", "dim"), (f"{printable(m['id'])[:16]:<17}", "accent"),
                        (printable("; ".join(str(e) for e in errs) if isinstance(errs, list) else errs), "error")]
            if n == sel and p["focus"] == li:
                c.put(y + i, 0, " " * w, "selected")
                segs = [(t, "selected") for t, _ in segs]
            c.segs(y + i, 0, segs, w)
            c.hits.append((y + i, 0, w, ("row", ("MSG-PENDING", (li, n))), f"{printable(m['id'])}: click selects, "
                                                                            "double click opens (Enter)"))
        y += room


def pending_help(a):
    focus = a._mm.get("pending", pending_state())["focus"]
    return ([("Enter", "view"), ("x", "processed"), ("X", "all processed")] if focus == 0 else
            [("Enter", "view"), ("d", "discard"), ("D", "discard all")]) + \
        [("Tab", "other list"), ("?", "guide"), ("Esc", "back"), ("q", "main"), ("g", "again")]


def pending_select(a, n):
    li, i = n
    p = a._mm["pending"]
    p["focus"], p["sel"][li] = li, i


# ---- MSG-SEARCH (s) -------------------------------------------------------------------

SEARCH_FIELDS = (("sender", "Sender contains"), ("serial", "Serial"), ("dtg", "DTG (% wildcard)"),
                 ("recipient", "Recipient contains"), ("types", "Type (USMTF, comma list)"))
SEARCH_FILTERS = ("delivered", "unprocessed", "processed", "discarded")
SEARCH_ROWS = [k for k, _ in SEARCH_FIELDS] + ["f:" + f for f in SEARCH_FILTERS] + ["expr", "go"]


def search_state():
    return {"vals": {k: "" for k, _ in SEARCH_FIELDS}, "expr": "", "filters": set(), "fsel": 0, "focus": "form",
            "rows": None, "sel": 0, "error": "", "effective": "", "more": False}


def search_effective(sr):
    """The filter as it will be asked, in one line (line 22): the core's own words once it
    answers with them."""
    parts = [f"{k} ~ {v}" if k in ("sender", "recipient") else f"{k} = {v}" for k, v in sr["vals"].items() if v]
    if sr["filters"]:
        parts.append("[" + "][".join(f for f in SEARCH_FILTERS if f in sr["filters"]) + "]")
    if sr["expr"]:
        parts.append(f"({sr['expr']})")
    return " AND ".join(parts) or "everything"


def search_run(a):
    sr = a._mm["search"]
    r = mm_call(a, "search", sender=sr["vals"]["sender"] or None, serial=sr["vals"]["serial"] or None,
                dtg=sr["vals"]["dtg"] or None, recipient=sr["vals"]["recipient"] or None,
                types=sr["vals"]["types"] or None,
                filters=",".join(f for f in SEARCH_FILTERS if f in sr["filters"]) or None,
                expr=sr["expr"] or None, limit=MSG_LIST_N)
    if not r.get("ok"):
        sr["rows"], sr["error"] = [], mm_err(r)
        sr["effective"] = search_effective(sr)
        return
    sr["rows"] = [m for m in (r.get("messages") or r.get("results") or []) if isinstance(m, dict) and m.get("id")]
    sr["error"], sr["sel"], sr["focus"] = "", 0, "results" if sr["rows"] else "form"
    sr["effective"] = printable(r.get("filter") or search_effective(sr))  # the core's own words, for line 22
    sr["more"] = r.get("more") is True


def search_key(a, k, ask):
    sr = a._mm["search"]
    if k == 9:
        sr["focus"] = "results" if sr["focus"] == "form" and sr["rows"] else "form"
        return
    if sr["focus"] == "results":
        if list_move(sr, k, len(sr["rows"] or []), max(1, a._mm.get("h", 25) - 18)):
            return
        if k in ENTER_KEYS and sr["rows"]:
            view_open(a, sr["rows"][sr["sel"]]["id"])
        return
    if k in ARROW_DOWN:
        sr["fsel"] = min(len(SEARCH_ROWS) - 1, sr["fsel"] + 1)
    elif k in ARROW_UP:
        sr["fsel"] = max(0, sr["fsel"] - 1)
    elif k in ENTER_KEYS or k == ord(" "):
        row = SEARCH_ROWS[sr["fsel"]]
        if row == "go":
            search_run(a)
        elif row.startswith("f:"):
            sr["filters"].symmetric_difference_update({row[2:]})
        elif k in ENTER_KEYS and row == "expr":
            sr["expr"] = (ask("filter expression (field op value, AND/OR, parentheses): ", 200) or "").strip()
        elif k in ENTER_KEYS:
            label = dict(SEARCH_FIELDS)[row]
            sr["vals"][row] = (ask(f"{label}: ", 60) or "").strip()
    elif k == ord("x"):
        row = SEARCH_ROWS[sr["fsel"]]
        if row in sr["vals"]:
            sr["vals"][row] = ""
        elif row == "expr":
            sr["expr"] = ""


def draw_search(a, c, w, h):
    sr = a._mm["search"]
    iw = w - 2
    for i, row in enumerate(SEARCH_ROWS):
        y = 2 + i
        on = sr["focus"] == "form" and i == sr["fsel"]
        if row == "go":
            segs = [("> " if on else "  ", "key"), ("[ Search ]", "accent")]
            hint = "[ Search ]: Enter or a double click runs it"
        elif row.startswith("f:"):
            f = row[2:]
            segs = [("> " if on else "  ", "key"), (("[x] " if f in sr["filters"] else "[ ] ") + f.capitalize(),
                                                    "bright")]
            hint = f"{f.capitalize()}: Enter, Space or a double click switches it"
        else:
            label = "Advanced (expression)" if row == "expr" else dict(SEARCH_FIELDS)[row]
            v = sr["expr"] if row == "expr" else sr["vals"][row]
            segs = [("> " if on else "  ", "key"), (f"{label:<26}", "accent" if on else "normal"),
                    (printable(v) or "-", "bright" if v else "dim")]
            hint = f"{label}: Enter types it, x clears it"
        c.segs(y, 1, segs, iw)
        c.hits.append((y, 0, w, ("row", ("MSG-SEARCH", ("form", i))), hint))
    y0 = 2 + len(SEARCH_ROWS)
    c.put(y0, 0, MSG_HEAD, "title", w)
    rows = sr["rows"] or []
    room = max(1, h - 4 - (y0 + 1))
    if sr["error"]:
        c.put(y0 + 1, 1, sr["error"], "error", iw)
    elif sr["rows"] is not None and not rows:
        c.put(y0 + 1, 1, "nothing found", "dim", iw)
    sel = max(0, min(sr["sel"], len(rows) - 1))
    top = max(0, min(sel - room // 2, len(rows) - room))
    for i, m in enumerate(rows[top:top + room]):
        n = top + i
        segs = msg_cols(m, n + 1)
        if n == sel and sr["focus"] == "results":
            c.put(y0 + 1 + i, 0, " " * w, "selected")
            segs = [(t, "selected") for t, _ in segs]
        c.segs(y0 + 1 + i, 0, segs, w)
        c.hits.append((y0 + 1 + i, 0, w, ("row", ("MSG-SEARCH", ("results", n))),
                       f"{printable(m['id'])}: click selects, double click opens (Enter)"))
    if sr["effective"]:
        c.put(h - 4, 1, "filter: " + sr["effective"] + (f"   ({len(rows)} shown; more match: narrow the search)"
                                                        if sr["more"] else ""), "dim", iw)


def search_select(a, n):
    sr = a._mm["search"]
    where, i = n
    if where == "form":  # a click puts the cursor there; Enter (or a double click) acts
        sr["focus"], sr["fsel"] = "form", i
    else:
        sr["focus"], sr["sel"] = "results", i


def search_help(a):
    sr = a._mm["search"]
    if sr["focus"] == "results":
        return [("Enter", "view"), ("Tab", "the fields"), ("?", "guide"), ("Esc", "back"), ("q", "main")]
    return [("Enter", "type / switch / search"), ("x", "clear"), ("Tab", "results"), ("?", "guide"), ("Esc", "back"),
            ("q", "main")]


MM_DRAW.update({"MSG-PENDING": draw_pending, "MSG-SEARCH": draw_search})
MM_KEY.update({"MSG-PENDING": pending_key, "MSG-SEARCH": search_key})
MM_HELP.update({"MSG-PENDING": pending_help, "MSG-SEARCH": search_help})
MM_OPEN.update({"MSG-PENDING": pending_fetch,
                "MSG-SEARCH": lambda a: a._mm.setdefault("search", search_state())})
MM_SELECT.update({"MSG-PENDING": pending_select, "MSG-SEARCH": search_select})


# ---- MSG-ACTIVITY (a): IN/OUT, APP, EVENTS, tailed live ------------------------------------

ACT_TABS = (("IN/OUT", "io"), ("APP", "app"), ("EVENTS", "msg"))
ACT_POLL_S = 2.0
ACT_KEEP = 2000  # lines kept per tab
# activity_counters (the core's docs/api.md, MSG-ACTIVITY), in the spec's order.
ACT_COUNTERS = (("watched_routes", "routes"), ("received_session", "received"), ("processed_session", "processed"),
                ("stored", "stored"), ("duplicates_session", "dups"), ("purged_session", "purged"))


def activity_state():
    return {"tab": 0, "lines": {s: [] for _, s in ACT_TABS}, "after": {s: 0 for _, s in ACT_TABS},
            "error": {s: "" for _, s in ACT_TABS}, "at": 0.0, "q": "", "top": None, "counters": None}


def activity_poll(a, force=False):
    """The tab's stream since the last line seen (log with stream and after), every 2 s. A
    core whose log has no streams answers only APP: IN/OUT and EVENTS are stubs there."""
    act = a._mm["activity"]
    t = time.monotonic()
    if not force and t - act["at"] < ACT_POLL_S:
        return
    act["at"] = t
    stream = ACT_TABS[act["tab"]][1]
    if stream == "msg" and not act["q"]:
        act["error"][stream] = "/ searches: the events of the messages that match"
        return
    r = mm_call(a, "log", stream=stream, after=act["after"][stream], limit=200, q=act["q"] or None)
    if r.get("ok") and stream != "app" and r.get("stream") != stream:  # today's log: one stream, the app's
        r = {"ok": False, "error": f"log stream {stream}: not in this core yet"}
    if not r.get("ok"):
        act["error"][stream] = mm_err(r)
        return
    act["error"][stream] = ""
    for e in r.get("events") or []:
        if isinstance(e, dict):
            act["lines"][stream].append(e)
    del act["lines"][stream][:-ACT_KEEP]
    try:
        act["after"][stream] = max(act["after"][stream], int(r.get("last", act["after"][stream])))
    except (TypeError, ValueError):
        pass
    c = mm_call(a, "activity_counters")
    act["counters"] = c if c.get("ok") else {"error": mm_err(c)}


def activity_line(e, stream):
    try:
        t = time.strftime("%H:%M:%SZ", time.gmtime(float(e.get("ts"))))
    except (TypeError, ValueError, OverflowError):
        t = "--:--:--Z"
    parts = [t]
    if stream == "io":
        parts += [printable(e.get("dir", "?")).upper()[:3], printable(e.get("route", "-"))]
    if e.get("id"):
        parts.append(printable(e["id"]))
    return "  ".join(parts + [printable(" ".join(str(e.get("text", "")).split()))])


def counters_text(cnt):
    if not cnt:
        return "counters: -"
    if cnt.get("error"):
        return "counters: " + printable(cnt["error"])
    known = [f"{label} {printable(cnt[k])}" for k, label in ACT_COUNTERS if k in cnt]
    return ("this session: " + "  ".join(known)) if known else "counters: none given"


def activity_key(a, k, ask):
    act = a._mm["activity"]
    stream = ACT_TABS[act["tab"]][1]
    n = len(act["lines"][stream])
    room = mm_room(a._mm.get("h", 25)) - 1
    end = max(0, n - room)
    top = end if act["top"] is None else act["top"]
    if k == curses.KEY_RIGHT:
        act["tab"], act["top"] = (act["tab"] + 1) % len(ACT_TABS), None
        activity_poll(a, force=True)
    elif k == curses.KEY_LEFT:
        act["tab"], act["top"] = (act["tab"] - 1) % len(ACT_TABS), None
        activity_poll(a, force=True)
    elif k in ARROW_UP + PAGE_UP:
        act["top"] = max(0, top - (1 if k in ARROW_UP else room))
    elif k in ARROW_DOWN + PAGE_DOWN:
        t2 = min(end, top + (1 if k in ARROW_DOWN else room))
        act["top"] = None if t2 >= end else t2  # at the end: follow the tail again
    elif k == ord("c"):  # clears the view only
        act["lines"][stream] = []
        act["top"] = None
        mm_say(a, "view cleared (the core's log is untouched)")
    elif k == ord("/"):
        act["q"] = (ask("events of the messages matching: ", 60) or "").strip()
        act["lines"]["msg"], act["after"]["msg"] = [], 0
        act["tab"], act["top"] = 2, None
        activity_poll(a, force=True)


def draw_activity(a, c, w, h):
    act = a._mm["activity"]
    activity_poll(a)
    iw = w - 2
    c.put(2, 1, counters_text(act["counters"]), "dim", iw)
    x = 1
    segs = []
    for i, (label, _) in enumerate(ACT_TABS):
        t = f"[{label}]" if i == act["tab"] else f" {label} "
        segs += [(t, "accent" if i == act["tab"] else "dim"), (" ", "dim")]
        c.hits.append((3, x, x + len(t), ("tab", ("MSG-ACTIVITY", i)), f"{label}: click shows this tab (Left/Right)"))
        x += len(t) + 1
    tail = "  live, every 2 s" + (f"   events of: {act['q']}" if act["q"] else "")
    c.segs(3, 1, segs + [(tail, "dim")], iw)
    stream = ACT_TABS[act["tab"]][1]
    lines = act["lines"][stream]
    room = mm_room(h) - 1
    if act["error"][stream]:
        c.put(4, 1, act["error"][stream], "dim" if stream == "msg" and not act["q"] else "error", iw)
        return
    if not lines:
        c.put(4, 1, "nothing yet", "dim", iw)
    end = max(0, len(lines) - room)
    top = end if act["top"] is None else min(act["top"], end)
    for i, e in enumerate(lines[top:top + room]):
        c.put(4 + i, 1, activity_line(e, stream), "normal", iw)


def activity_help(a):
    return [("Left/Right", "tab"), ("/", "events of"), ("c", "clear view"), ("Up/Down", "scroll"), ("?", "guide"),
            ("Esc", "back"), ("q", "main")]


def activity_open(a):
    a._mm["activity"]["top"] = None
    activity_poll(a, force=True)


# ---- MSG-REPORTS (r) ------------------------------------------------------------------

REPORT_KINDS = {ord("1"): ("station_log", "Station log"), ord("2"): ("comtrafstat", "COMTRAFSTAT (pending list)"),
                ord("3"): ("comtrafsum", "COMTRAFSUM (period summary, opens as a draft)")}
REPORT_FIELDS = ("from", "to", "lines")


def reports_state():
    today = time.strftime("%Y-%m-%d", time.gmtime())
    return {"from": today[:8] + "01", "to": today, "lines": 20, "fsel": 0, "out": None, "title": "", "top": 0,
            "error": ""}


def date_shift(d, days=0, months=0):
    try:
        t = time.strptime(d, "%Y-%m-%d")
    except ValueError:
        t = time.gmtime()
    y, m = t.tm_year, t.tm_mon + months
    y, m = y + (m - 1) // 12, (m - 1) % 12 + 1
    day = min(t.tm_mday, calendar.monthrange(y, m)[1])
    secs = calendar.timegm((y, m, day, 0, 0, 0)) + days * 86400
    return time.strftime("%Y-%m-%d", time.gmtime(secs))


def reports_key(a, k, ask):
    rp = a._mm["reports"]
    f = REPORT_FIELDS[rp["fsel"]]
    if k == 9:
        rp["fsel"] = (rp["fsel"] + 1) % len(REPORT_FIELDS)
    elif k in REPORT_KINDS:
        reports_run(a, *REPORT_KINDS[k])
    elif f in ("from", "to") and k in (curses.KEY_LEFT, curses.KEY_RIGHT) + ARROW_UP + ARROW_DOWN:
        step = {curses.KEY_LEFT: -1, curses.KEY_RIGHT: 1, curses.KEY_UP: -7, curses.KEY_DOWN: 7}[k]
        rp[f] = date_shift(rp[f], days=step)
    elif rp["out"] is not None and k in PAGE_DOWN + PAGE_UP:
        n, room = len(rp["out"]), max(1, int(rp["lines"]))
        rp["top"] = max(0, min(max(0, n - 1), rp["top"] + (room if k in PAGE_DOWN else -room)))
    elif f in ("from", "to") and k in PAGE_DOWN + PAGE_UP:
        rp[f] = date_shift(rp[f], months=1 if k in PAGE_DOWN else -1)
    elif k in ENTER_KEYS:
        v = (ask(f"{f} ({'YYYY-MM-DD' if f != 'lines' else 'lines per page'}): ", 10) or "").strip()
        if f == "lines" and v.isdigit() and 5 <= int(v) <= 200:
            rp["lines"] = int(v)
        elif f != "lines" and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
            try:
                time.strptime(v, "%Y-%m-%d")
                rp[f] = v
            except ValueError:
                mm_say(a, f"not a date: {printable(v)}", True)
        elif v:
            mm_say(a, f"{f}: not taken ({'5 to 200' if f == 'lines' else 'YYYY-MM-DD'})", True)
    elif k == ord("e"):
        report_export(a)


def reports_run(a, kind, title):
    rp = a._mm["reports"]
    if rp["from"] > rp["to"]:
        mm_say(a, "the begin date is after the end date", True)
        return
    r = mm_call(a, "report", kind=kind, lines_per_page=int(rp["lines"]), **{"from": rp["from"], "to": rp["to"]})
    if not r.get("ok"):
        rp["out"], rp["error"], rp["title"] = None, mm_err(r), title
        mm_say(a, f"{title}: {mm_err(r)}", True)
        return
    text = str(r.get("text") or "")
    if kind == "comtrafsum":  # the core's draft opens in MSG-COMPOSE; nothing is sent from here
        d = r.get("draft") if isinstance(r.get("draft"), dict) else {"text": text}
        compose_draft(a, d, title)
        return
    rp["out"], rp["top"], rp["title"], rp["error"], rp["kind"] = message_lines(text), 0, title, "", kind


def compose_draft(a, d, what):
    """COMTRAFSUM: the core's draft (template, prec, subject, text) as a new message in
    MSG-COMPOSE, to be checked and sent like any other, after its own question."""
    text = str(d.get("text") or "")
    compose_new(a)
    cm = a._cmp
    if cm["stage"] != "pick":
        a._view = "mm"
        mm_say(a, f"{what}: no template to put it in: " + (a._send_msg or "no reply"), True)
        return
    ids = [t["id"] for t in cm["templates"]]
    want = str(d.get("template") or "FREE_FORM")
    if not compose_load(a, want if want in ids else "FREE_FORM" if "FREE_FORM" in ids else ids[0]):
        return
    keys = {f["key"] for f in compose_fields(a)}
    if d.get("prec") and "prec" in keys:
        cm["vals"]["prec"] = str(d["prec"])
        cm["touched"].add("prec")
    subj = next((k for k in ("subj", "subject") if k in keys), None)
    if d.get("subject") and subj:
        cm["vals"][subj] = str(d["subject"])
        cm["touched"].add(subj)
    elif d.get("subject"):  # FREE_FORM has no subject field: the subject leads the text
        text = str(d["subject"]) + "\n" + text
    f = next((f for f in compose_fields(a) if f["key"] == "text"),
             next((f for f in compose_fields(a) if f.get("kind") in MULTI_KINDS), None))
    if f:
        compose_set(a, f["key"], text.replace("\r", ""))
        cm["fsel"] = compose_fields(a).index(f)
    compose_say(a, f"{what}: a draft; check it, then s sends it (after its question)")


def draw_reports(a, c, w, h):
    rp = a._mm["reports"]
    iw = w - 2
    labels = {"from": "Begin (UTC)", "to": "End (UTC)", "lines": "Lines per page"}
    for i, f in enumerate(REPORT_FIELDS):
        on = i == rp["fsel"]
        c.segs(2 + i, 1, [("> " if on else "  ", "key"), (f"{labels[f]:<16}", "accent" if on else "normal"),
                          (str(rp[f]), "bright")], iw)
        c.hits.append((2 + i, 0, 40, ("row", ("MSG-REPORTS", i)), f"{labels[f]}: Enter types it"
                       + ("; arrows move a day or a week, PgUp/PgDn a month" if f != "lines" else "")))
    f = REPORT_FIELDS[rp["fsel"]]
    if f in ("from", "to") and w >= 66:  # the month grid of the date being set
        try:
            t = time.strptime(rp[f], "%Y-%m-%d")
            y, m, d = t.tm_year, t.tm_mon, t.tm_mday
            c.put(2, 44, f"{calendar.month_abbr[m]} {y}".center(20), "accent", 20)
            c.put(3, 44, "Mo Tu We Th Fr Sa Su", "dim", 20)
            for r_, week in enumerate(calendar.monthcalendar(y, m)):
                for col, day in enumerate(week):
                    if day:
                        c.put(4 + r_, 44 + col * 3, f"{day:>2}", "selected" if day == d else "normal", 2)
        except ValueError:
            pass
    keys = [("1", "Station log"), ("2", "COMTRAFSTAT"), ("3", "COMTRAFSUM: a draft")]
    put_fit(c, 6, 1, keyline(keys), 42)
    top = 11 if w >= 66 else 8
    if rp["out"] is not None:
        c.put(top - 1, 1, rp["title"] + f"   {rp['from']} to {rp['to']}", "accent", iw)
        room = max(1, min(int(rp["lines"]), h - 4 - top))
        for i, ln in enumerate(rp["out"][rp["top"]:rp["top"] + room]):
            c.put(top + i, 1, ln, "normal", iw)
        if len(rp["out"]) > room:
            c.put(h - 4, 1, f"lines {rp['top'] + 1}-{min(len(rp['out']), rp['top'] + room)} of {len(rp['out'])}"
                  "   PgUp/PgDn", "dim", iw)


def reports_help(a):
    return [("1/2/3", "report"), ("Tab", "field"), ("Enter", "type"), ("e", "export"), ("?", "guide"),
            ("Esc", "back"), ("q", "main")]


MM_DRAW.update({"MSG-ACTIVITY": draw_activity, "MSG-REPORTS": draw_reports})
MM_KEY.update({"MSG-ACTIVITY": activity_key, "MSG-REPORTS": reports_key})
MM_HELP.update({"MSG-ACTIVITY": activity_help, "MSG-REPORTS": reports_help})
MM_OPEN.update({"MSG-ACTIVITY": activity_open})
MM_SELECT.update({"MSG-REPORTS": lambda a, n: a._mm["reports"].update(fsel=n)})


# ---- BBS-SETUP (b): machine mode --------------------------------------------------------
# bbs_get / bbs_set (the core's docs/api.md, BBS). Machine mode lets other stations pull
# traffic and the radio answer by itself. The save sends only the settings the member
# changed on this screen, never a value merely read, and it re-reads bbs_get when it
# commits. Turning machine mode ON is a protected question of its own: keyboard y only, on
# the pinned gale-tx WAV route, never in training, and the route and training are checked
# again after the last y, right before bbs_set. If bbs_get can't be read, nothing is saved.

MACHINE_ON_TEXT = "Other stations can pull traffic from you and your radio will answer them by itself."
# bbs_get's keys, as the core documents them: key, label, kind (bool, num, text, choice, fixed).
BBS_FIELDS = (
    ("machine_mode", "Machine mode", "bool", None),
    ("machine_call", "Machine call", "fixed", None),
    ("accept", "Accept from", "choice",
     (("calls", "Call signs only"), ("calls_ris", "Call signs and guarded RIs"), ("all", "All (relay node)"))),
    ("ack", "Acknowledge", "choice", (("auto", "auto QSL"), ("off", "off"))),
    ("ack_delay_ms", "  after ms", "num", None),
    ("ack_to", "  to (empty: the sender)", "text", None),
    ("commands_ct_only", "Commands only on encrypted circuits", "bool", None),
    ("max_errors", "Ignore a message with more errors than", "num", None),
    ("accept_malformed", "Accept malformed", "bool", None),
    ("zee_multi", "ZEE: allow multi-message", "bool", None),
    ("zee_max_bytes", "ZEE: max size, bytes (0: worked out)", "num", None),
    ("zee_limit", "  ZEE size used now", "fixed", None),
    ("data_rate_bps", "  from data rate, bps", "num", None),
    ("duty_s", "  and duty, s", "num", None),
    ("remote_sync", "Allow remote sync", "fixed", None),
    ("duplicates", "Duplicates", "fixed", None),
    ("purge_days", "Purge processed/discarded after days", "num", None),
    ("auto_mark_days", "Auto-mark old processed after days", "num", None),
    ("auto_per_hour", "Automatic sends an hour (0: none)", "num", None),
)
BBS_EDITABLE = tuple(k for k, _, kind, _ in BBS_FIELDS if kind != "fixed")


def bbs_state():
    return {"held": None, "draft": {}, "fsel": 0, "error": ""}


def bbs_read(a):
    """bbs_get, or None with the reason."""
    r = mm_call(a, "bbs_get")
    return (r, "") if r.get("ok") else (None, mm_err(r))


def bbs_fetch(a):
    b = a._mm["bbs"]
    r, why = bbs_read(a)
    b["held"], b["error"] = r, why
    b["draft"] = {k: r.get(k) for k in BBS_EDITABLE} if r else {}


def bbs_changes(a):
    """Only what the member changed on this screen since bbs_get: {key: value}."""
    b = a._mm["bbs"]
    held = b["held"] or {}
    return {k: v for k, v in b["draft"].items() if k in held and v != held.get(k)}


def bbs_turns_on(changes, fresh, key):
    return changes.get(key) is True and not (fresh or {}).get(key)


def bbs_commit(a, changes, protected):
    """The last y: re-read bbs_get, refuse on any doubt, check the route and training again
    when this turns machine mode ON, then bbs_set with the changed keys alone."""
    fresh, why = bbs_read(a)
    if fresh is None:
        mm_say(a, f"not saved: the settings can't be read now ({why})", True)
        return
    if protected and bbs_turns_on(changes, fresh, "machine_mode"):
        ok, why = burst_route(a)
        if not ok:
            mm_say(a, "machine mode not turned on: " + why, True)
            return
    elif bbs_turns_on(changes, fresh, "machine_mode"):  # never ON without its own question
        mm_say(a, "not saved: machine mode would come ON without its own question", True)
        return
    r = mm_call(a, "bbs_set", **changes)
    mm_say(a, "machine mode settings saved" if r.get("ok") else f"not saved: {mm_err(r)}", not r.get("ok"))
    bbs_fetch(a)


def bbs_save(a):
    """s: the changed settings, after the save's question; turning machine mode ON first
    takes its own protected question."""
    b = a._mm["bbs"]
    if b["held"] is None:
        mm_say(a, "not saved: bbs_get failed, so nothing is written over the core's settings", True)
        return
    changes = bbs_changes(a)
    if not changes:
        mm_say(a, "nothing changed")
        return
    labels = {k: lab.strip() for k, lab, _, _ in BBS_FIELDS}
    shown = [f"  {labels[k]}: {bbs_value_text(k, v)}" for k, v in changes.items()]

    def ask_save(protected=False):
        mm_ask(a, "Save", ["Save these machine mode settings (only these):"] + shown, "Save them?",
               lambda: bbs_commit(a, changes, protected))
    if bbs_turns_on(changes, b["held"], "machine_mode"):
        mm_ask(a, "Machine mode ON", [MACHINE_ON_TEXT, "Its answers, auto QSLs and routed sends obey EMCON and the "
                                      "hourly cap, and show in MSG-OUTBOX and IN/OUT."],
               "Turn Machine mode ON?", lambda: ask_save(True), traffic=True, refused="machine mode not turned on")
        return
    ask_save()


def bbs_value_text(k, v):
    choices = dict(next((c for key, _, _, c in BBS_FIELDS if key == k), None) or ())
    if isinstance(v, bool):
        return "ON" if v and k == "machine_mode" else "OFF" if k == "machine_mode" else "Y" if v else "N"
    return printable(choices.get(v, v)) if v not in (None, "") else "-"


def bbs_key(a, k, ask):
    b = a._mm["bbs"]
    if k in ARROW_DOWN:
        b["fsel"] = min(len(BBS_FIELDS) - 1, b["fsel"] + 1)
    elif k in ARROW_UP:
        b["fsel"] = max(0, b["fsel"] - 1)
    elif (k in ENTER_KEYS or k == ord(" ")) and b["held"] is not None:
        key_, label, kind, choices = BBS_FIELDS[b["fsel"]]
        v = b["draft"].get(key_)
        if kind == "bool":
            b["draft"][key_] = not v
        elif kind == "choice":
            vals = [c for c, _ in choices]
            b["draft"][key_] = vals[(vals.index(v) + 1) % len(vals)] if v in vals else vals[0]
        elif kind == "num" and k in ENTER_KEYS:
            t = (ask(f"{label.strip()}: ", 8) or "").strip()
            if t.isdigit():
                b["draft"][key_] = int(t)
            elif t:
                mm_say(a, f"{label.strip()}: digits only", True)
        elif kind == "text" and k in ENTER_KEYS:
            t = ask(f"{label.strip()} (a call, empty: the sender): ", 16)
            if t is not None:
                b["draft"][key_] = t.strip().upper()
        elif kind == "fixed":
            mm_say(a, f"{label.strip()}: shown, not set here")
    elif k == ord("s"):
        bbs_save(a)
    elif k == ord("P"):
        purge_start(a, ask)
    elif k == ord("g"):
        bbs_fetch(a)


def draw_bbs(a, c, w, h):
    b = a._mm["bbs"]
    iw = w - 2
    held = b["held"]
    if held is None:
        c.put(2, 1, f"{b['error'] or 'bbs_get: no reply'}: nothing can be saved until it can be read", "error", iw)
        return
    c.put(2, 1, f"{printable(held.get('version', ''))}   automatic sends: "
          + ("on" if held.get("auto_send") else printable(held.get("auto_send_why_not") or "off"))
          + f"   sent last hour {printable(held.get('auto_sent_last_hour', 0))}", "dim", iw)
    room = max(1, mm_room(h) - 1)
    top = max(0, min(b["fsel"] - room // 2, len(BBS_FIELDS) - room))
    for i, (k, label, kind, _) in enumerate(BBS_FIELDS[top:top + room]):
        n = top + i
        y = 3 + i
        on = n == b["fsel"]
        v = held.get(k) if kind == "fixed" else b["draft"].get(k)
        mark = "*" if kind != "fixed" and v != held.get(k) else " "
        c.segs(y, 1, [("> " if on else "  ", "key"), (f"{label[:40]:<41}", "accent" if on else "normal"),
                      (mark, "calling"), (bbs_value_text(k, v), "dim" if kind == "fixed" else "bright")], iw)
        c.hits.append((y, 0, w, ("row", ("BBS-SETUP", n)), f"{label.strip()}: " + (
            "shown, not set here" if kind == "fixed" else "Enter changes it; s saves")))
    if b["draft"].get("machine_mode"):
        for i, ln in enumerate(wrap(MACHINE_ON_TEXT, iw, 2)):
            c.put(3 + room + i, 1, ln, "calling", iw)


def bbs_help(a):
    return [("Enter", "change"), ("s", "save"), ("P", "purge"), ("g", "again"), ("?", "guide"), ("Esc", "back"),
            ("q", "main")]


# ---- BBS-GUARD (g): the guard list and the RI alias map ------------------------------------

def guard_state():
    return {"items": [], "aliases": [], "pane": 0, "sel": [0, 0], "error": ["", ""]}


def guard_fetch(a):
    g = a._mm["guard"]
    r = mm_call(a, "guard_list")
    items = r.get("items") if r.get("ok") else None
    g["items"] = [printable(x) for x in (items.split(",") if isinstance(items, str) else items or []) if str(x).strip()]
    g["error"][0] = "" if r.get("ok") else mm_err(r)
    r = mm_call(a, "alias_list")
    al = []
    for x in (r.get("aliases") or []) if r.get("ok") else []:
        if isinstance(x, dict) and x.get("ri"):
            mem = x.get("members") or []
            al.append({"ri": printable(x["ri"]), "members": [printable(m) for m in (
                mem.split(";") if isinstance(mem, str) else mem) if str(m).strip()]})
    g["aliases"] = al
    g["error"][1] = "" if r.get("ok") else mm_err(r)


def guard_key(a, k, ask):
    g = a._mm["guard"]
    lst = (g["items"], g["aliases"])[g["pane"]]
    st = {"sel": g["sel"][g["pane"]]}
    if list_move(st, k, len(lst), mm_room(a._mm.get("h", 25)) - 1):
        g["sel"][g["pane"]] = st["sel"]
        return
    sel = lst[st["sel"]] if lst and st["sel"] < len(lst) else None
    if k == 9:
        g["pane"] = 1 - g["pane"]
    elif g["pane"] == 0 and (k == ord("a") or (k in ENTER_KEYS and sel)):
        v = (ask("call or RI this station delivers for: " if k == ord("a") else f"{sel} becomes: ", 20)
             or "").strip().upper()
        if v:
            items = list(g["items"])
            if k == ord("a"):
                items.append(v)
            else:
                items[st["sel"]] = v
            guard_set(a, items)
    elif g["pane"] == 1 and (k == ord("a") or (k in ENTER_KEYS and sel)):
        ri = sel["ri"] if k in ENTER_KEYS else (ask("collective RI: ", 20) or "").strip().upper()
        if not ri:
            return
        mem = (ask(f"{ri} members, semicolons (A;B;C): ", 200) or "").strip().upper()
        if mem:
            r = mm_call(a, "alias_set", ri=ri, members=mem)
            mm_say(a, f"{ri} set" if r.get("ok") else f"not set: {mm_err(r)}", not r.get("ok"))
            guard_fetch(a)
    elif k in DEL_KEYS and sel:
        if g["pane"] == 0:
            items = [x for i, x in enumerate(g["items"]) if i != st["sel"]]
            mm_ask(a, "Remove", [f"Take {sel} off the guard list."], f"Remove {sel}?", lambda: guard_set(a, items))
        else:
            def go():
                r = mm_call(a, "alias_del", ri=sel["ri"])
                mm_say(a, f"{sel['ri']} removed" if r.get("ok") else f"not removed: {mm_err(r)}", not r.get("ok"))
                guard_fetch(a)
            mm_ask(a, "Remove", [f"Remove the alias {sel['ri']}."], f"Remove {sel['ri']}?", go)


def guard_set(a, items):
    r = mm_call(a, "guard_set", items=",".join(items))
    mm_say(a, "guard list saved" if r.get("ok") else f"not saved: {mm_err(r)}", not r.get("ok"))
    guard_fetch(a)


def draw_guard(a, c, w, h):
    g = a._mm["guard"]
    half = max(10, w // 3)
    room = mm_room(h) - 1
    for pane, (title, x, width) in enumerate((("Guard list", 1, half - 2), ("RI alias map", half, w - half - 1))):
        on = g["pane"] == pane
        c.put(2, x, title + ("  <" if on else ""), "accent" if on else "title", width)
        lst = (g["items"], g["aliases"])[pane]
        if g["error"][pane]:  # the whole width, under each other: a refusal is never cut short
            c.put(3 + pane, 1, g["error"][pane], "error", w - 2)
        elif not lst:
            c.put(3, x, "none", "dim", width)
        sel = g["sel"][pane]
        top = max(0, min(sel - room // 2, len(lst) - room))
        for i, item in enumerate(lst[top:top + room]):
            n = top + i
            text = item if pane == 0 else f"{item['ri']:<12} {';'.join(item['members'])}"
            c.put(3 + i, x, text, "selected" if on and n == sel else "normal", width)
            c.hits.append((3 + i, x, x + width, ("row", ("BBS-GUARD", (pane, n))),
                           f"{(item if pane == 0 else item['ri'])}: Enter edits, Del removes"))


def guard_help(a):
    return [("a", "add"), ("Enter", "edit"), ("Del", "remove"), ("Tab", "other pane"), ("?", "guide"),
            ("Esc", "back"), ("q", "main")]


def guard_select(a, n):
    pane, i = n
    a._mm["guard"]["pane"], a._mm["guard"]["sel"][pane] = pane, i


# ---- BBS-ROUTES (u): routing rules (first match wins) --------------------------------------
# route_list / route_set / route_del / route_move / route_rerun, and routing ON/OFF and the
# broadcast RI through bbs_set (the core's docs/api.md, Routing rules). gale-term only edits
# the ordered ALE address list; the core hands it to greybeard-ale's link controller. No
# screen calls, links or tunes. Routing ON is a protected question; a re-run that routes
# (dry_run false) is traffic, always: the route and training are checked when it is asked and
# again after the y, whatever this screen last read.

ROUTE_COLS = "  #  MATCH        ROUTE        ALE ADDRS          KEY      SCHED  COMP PROC"
HHMMZ = re.compile(r"^([01]\d|2[0-3])[0-5]\dZ$")


def routes_state():
    return {"enabled": False, "broadcast": "", "routes": [], "sel": 0, "error": "", "held": False, "why_not": ""}


def routes_fetch(a):
    rt = a._mm["routes"]
    r = mm_call(a, "route_list")
    if not r.get("ok"):
        rt.update(routes=[], error=mm_err(r), held=False)
        return
    rt["enabled"] = r.get("routing") is True
    rt["broadcast"] = printable(r.get("broadcast_ri") or "")
    rt["routes"] = [x for x in (r.get("rules") or []) if isinstance(x, dict)]
    rt["why_not"] = printable(r.get("auto_send_why_not") or "")
    rt["error"], rt["held"] = "", True
    rt["sel"] = max(0, min(rt["sel"], len(rt["routes"]) - 1))


def ale_text(x):
    v = x.get("ale") or []
    return ",".join(printable(i) for i in v) if isinstance(v, list) else printable(v)


def yn(v):
    return "Y" if v is True or str(v).upper() in YES_WORDS else "N"


def route_edit(a, ask, old=None):
    """The edit panel, field by field (Enter keeps a field as it was)."""
    old = old or {}
    kr = mm_call(a, "keys_list")
    keys = sorted({str(k.get(f)) for k in (kr.get("keys") or []) if isinstance(k, dict) for f in ("indicator", "net")
                   if k.get(f)})
    match = (ask(f"match: RI, part of one, or a call like UHE* ({printable(old.get('match', ''))}): ", 20)
             or old.get("match", "")).strip().upper()
    route = (ask(f"route, a name ({printable(old.get('route', ''))}): ", 20) or old.get("route", "")).strip()
    ale = (ask(f"ALE addresses, in calling order, commas ({ale_text(old)}): ", 80) or ale_text(old)).strip().upper()
    key = (ask(f"circuit key or net ({printable(old.get('key', '')) or 'none'}; ours: {' '.join(keys)[:24] or 'none'}): ",
               16) or old.get("key", "")).strip().upper()
    sched = (ask(f"schedule: none or HHMMZ ({printable(old.get('sched', '')) or 'none'}): ", 6)
             or old.get("sched", "") or "none").strip().upper()
    comp = (ask(f"compress y/n ({yn(old.get('compress'))}): ", 1) or yn(old.get("compress"))).strip().upper()
    proc = (ask(f"mark routed as processed y/n ({yn(old.get('mark_processed', True))}): ", 1)
            or yn(old.get("mark_processed", True))).strip().upper()
    ale = ",".join(x.strip() for x in ale.split(",") if x.strip())
    if not match or not route:
        return None, "match and route are both needed"
    if not ale:
        return None, "at least one ALE address"
    if key and key not in keys:
        return None, f"key {printable(key)}: not one of this station's cipher keys"
    if sched not in ("NONE", "") and not HHMMZ.match(sched):
        return None, "schedule: none or HHMMZ"
    return {"match": match, "route": route, "ale": ale, "key": key, "sched": "" if sched == "NONE" else sched,
            "compress": comp == "Y", "mark_processed": proc == "Y"}, None


def routes_key(a, k, ask):
    rt = a._mm["routes"]
    n = len(rt["routes"])
    if list_move(rt, k, n, mm_room(a._mm.get("h", 25)) - 3):
        return
    sel = rt["routes"][rt["sel"]] if n else None
    if k == ord("a") or (k in ENTER_KEYS and sel):
        rule, why = route_edit(a, ask, None if k == ord("a") else sel)
        if why:
            mm_say(a, "not saved: " + why, True)
            return
        if k in ENTER_KEYS:
            rule["id"] = sel.get("id")
        r = mm_call(a, "route_set", **rule)
        mm_say(a, f"rule {printable(r.get('id', ''))} saved" if r.get("ok") else f"not saved: {mm_err(r)}",
               not r.get("ok"))
        routes_fetch(a)
    elif k in DEL_KEYS and sel:
        rid = sel.get("id")

        def go():
            r = mm_call(a, "route_del", id=rid)
            mm_say(a, "rule removed" if r.get("ok") else f"not removed: {mm_err(r)}", not r.get("ok"))
            routes_fetch(a)
        mm_ask(a, "Remove", [f"Remove rule {printable(sel.get('pos', rt['sel'] + 1))}: "
                             f"{printable(sel.get('match', ''))}."], "Remove it?", go)
    elif k in (ord("+"), ord("-")) and sel:
        to = rt["sel"] + (-1 if k == ord("-") else 1)
        if 0 <= to < n:
            r = mm_call(a, "route_move", id=sel.get("id"), dir="up" if k == ord("-") else "down")
            if r.get("ok"):
                rt["sel"] = to
            mm_say(a, "moved: first match wins" if r.get("ok") else f"not moved: {mm_err(r)}", not r.get("ok"))
            routes_fetch(a)
    elif k == ord("R"):
        routes_rerun(a)
    elif k == ord("o"):
        routes_switch(a)
    elif k == ord("B"):
        v = ask("broadcast RI, struck from routed traffic (empty: none): ", 20)
        if v is None:
            return
        if v.strip() and not gale_msg.is_ri(v.strip().upper()):
            mm_say(a, "not set: an RI is 3-12 of A-Z, 0-9 and -, with a letter, not starting or ending with -", True)
            return
        r = mm_call(a, "bbs_set", broadcast_ri=v.strip().upper())
        mm_say(a, "broadcast RI set" if r.get("ok") else f"not set: {mm_err(r)}", not r.get("ok"))
        routes_fetch(a)


def routes_rerun(a):
    """R: the dry run first (route_rerun dry_run true), then, with its count, the question.
    Routing for real is traffic whatever this screen last read: the route and training are
    checked before the question and again after the y."""
    r = mm_call(a, "route_rerun", dry_run=True)
    if not r.get("ok"):
        mm_say(a, f"not re-run: {mm_err(r)}", True)
        return
    count = printable(r.get("count", "?"))
    why_not = printable(r.get("auto_send_why_not") or "")

    def go():
        r2 = mm_call(a, "route_rerun", dry_run=False)
        mm_say(a, f"re-run: {printable(r2.get('count', '?'))} routed" if r2.get("ok")
               else f"not re-run: {mm_err(r2)}", not r2.get("ok"))
        routes_fetch(a)
    mm_ask(a, "Re-run the rules", [f"The rules match {count} held message(s) not routed yet (a dry run).",
                                   "Each one routed may go on the air."]
           + ([f"Automatic sends now: {why_not}."] if why_not else []), f"Route all {count}?", go,
           traffic=True, refused="not re-run")


def routes_switch(a):
    """o: routing OFF at once; routing ON only after its own protected question, on the
    pinned route, never in training, re-checked (and bbs_get re-read) after the y."""
    rt = a._mm["routes"]
    if rt["enabled"]:
        r = mm_call(a, "bbs_set", routing=False)
        mm_say(a, "routing OFF" if r.get("ok") else f"not changed: {mm_err(r)}", not r.get("ok"))
        routes_fetch(a)
        return

    def go():
        fresh, why = bbs_read(a)
        if fresh is None:
            mm_say(a, f"routing not turned on: the settings can't be read now ({why})", True)
            return
        if fresh.get("routing"):
            mm_say(a, "routing is already ON")
            routes_fetch(a)
            return
        r = mm_call(a, "bbs_set", routing=True)
        mm_say(a, "routing ON" if r.get("ok") else f"not changed: {mm_err(r)}", not r.get("ok"))
        routes_fetch(a)
    mm_ask(a, "Routing ON", ["Messages that match a rule are sent on their route by themselves, in rule order.",
                             "They obey EMCON and the hourly cap, and show in MSG-OUTBOX and IN/OUT."],
           "Turn routing ON?", go, traffic=True, refused="routing not turned on")


def draw_routes(a, c, w, h):
    rt = a._mm["routes"]
    iw = w - 2
    c.segs(2, 1, [("Routing ", "dim"), ("ON" if rt["enabled"] else "OFF", "calling" if rt["enabled"] else "bright"),
                  ("   Broadcast RI ", "dim"), (rt["broadcast"] or "-", "bright"),
                  (f"   {rt['why_not']}" if rt["why_not"] else "", "dim")], iw)
    c.hits.append((2, 1, 13, ("key", "o"), "Routing: o (or a click) turns it OFF, or ON after its question"))
    c.put(3, 0, ROUTE_COLS, "title", w)
    room = mm_room(h) - 1
    if rt["error"]:
        c.put(4, 1, rt["error"], "error", iw)
    elif not rt["routes"]:
        c.put(4, 1, "no rules", "dim", iw)
    sel = rt["sel"]
    top = max(0, min(sel - room // 2, len(rt["routes"]) - room))
    for i, x in enumerate(rt["routes"][top:top + room]):
        n = top + i
        row = (f"{printable(x.get('pos', n + 1)):>3}  {printable(x.get('match', ''))[:12]:<13}"
               f"{printable(x.get('route', ''))[:12]:<13}{ale_text(x)[:18]:<19}{printable(x.get('key') or '-')[:8]:<9}"
               f"{printable(x.get('sched') or '-')[:6]:<7}{yn(x.get('compress')):<5}{yn(x.get('mark_processed'))}")
        c.put(4 + i, 0, row, "selected" if n == sel else "normal", w)
        c.hits.append((4 + i, 0, w, ("row", ("BBS-ROUTES", n)), f"rule {n + 1}: Enter edits, Del removes, +/- moves"))


def routes_help(a):
    return [("a", "add"), ("Enter", "edit"), ("Del", "remove"), ("+", "down"), ("-", "up"), ("R", "rerun"),
            ("o", "on/off"), ("B", "broadcast"), ("?", "guide"), ("Esc", "back"), ("q", "main")]


MM_DRAW.update({"BBS-SETUP": draw_bbs, "BBS-GUARD": draw_guard, "BBS-ROUTES": draw_routes})
MM_KEY.update({"BBS-SETUP": bbs_key, "BBS-GUARD": guard_key, "BBS-ROUTES": routes_key})
MM_HELP.update({"BBS-SETUP": bbs_help, "BBS-GUARD": guard_help, "BBS-ROUTES": routes_help})
MM_OPEN.update({"BBS-SETUP": bbs_fetch, "BBS-GUARD": guard_fetch, "BBS-ROUTES": routes_fetch})
MM_SELECT.update({"BBS-SETUP": lambda a, n: a._mm["bbs"].update(fsel=n), "BBS-GUARD": guard_select,
                  "BBS-ROUTES": lambda a, n: a._mm["routes"].update(sel=n)})


# ---- RESENDS (e, spec v1.2): the pooled resend queue of parts other stations asked for ------
# parts_queue / parts_queue_send / parts_queue_drop (the core's docs/api.md, parts). Every
# send is traffic: the route check and its own question first (No by default, keyboard y
# only), the route and training again after the y; the core obeys EMCON and the cap and keeps
# it pooled. Send all (A) is protected and shows the send count and this hour's room first.

RESEND_COLS = " MESSAGE              STATION      PARTS        AGE    STATE"


def resends_state():
    return {"q": None, "rows": [], "sel": 0, "error": ""}


def resends_fetch(a):
    rs = a._mm["resends"]
    r = mm_call(a, "parts_queue", limit=100)
    if not r.get("ok"):
        rs.update(q=None, rows=[], error=mm_err(r))
        return
    rs["q"], rs["error"] = r, ""
    rs["rows"] = [x for x in (r.get("rows") or []) if isinstance(x, dict) and x.get("request")]
    rs["sel"] = max(0, min(rs["sel"], len(rs["rows"]) - 1))


def room_text(q):
    room, per = (q or {}).get("room"), (q or {}).get("per_hour")
    if room == -1:
        return "Room this hour: no cap"
    return f"Room this hour: {printable(room if room is not None else '?')} of {printable(per if per is not None else '?')}"


def age_text(s):
    try:
        s = int(s)
    except (TypeError, ValueError):
        return "-"
    return f"{s // 86400}d" if s >= 86400 else f"{s // 3600}h" if s >= 3600 else f"{s // 60}m" if s >= 60 else f"{s}s"


def resend_result(r, what):
    if not r.get("ok"):
        return f"{what}: not sent: {mm_err(r)}", True
    parts = [f"{what}: {printable(r.get('sends', 0))} send(s) to {printable(r.get('stations', 0))} station(s)"]
    if r.get("held"):
        parts.append(f"{printable(r['held'])} held for the net slot" + (f" ({printable(r.get('net'))})"
                                                                         if r.get("net") else ""))
    if r.get("left_for_cap"):
        at = r.get("room_at")
        parts.append(f"{printable(r['left_for_cap'])} wait for the cap" + (
            " until " + time.strftime("%H:%MZ", time.gmtime(float(at))) if isinstance(at, (int, float)) and at else ""))
    if r.get("failed"):
        parts.append(f"{len(r['failed']) if isinstance(r['failed'], list) else printable(r['failed'])} failed")
    return "; ".join(parts), False


def resends_when(a, ask):
    """Now, or the next net slot (the core's next to sit, or one named)."""
    w = (ask("send now (Enter), or n: the next net slot: ", 1) or "").strip().lower()
    if w != "n":
        return "NOW", None
    net = (ask("net (Enter: the next to sit): ", 30) or "").strip()
    return "NET", net or None


def resends_send(a, ask, all_=False):
    rs = a._mm["resends"]
    row = rs["rows"][rs["sel"]] if rs["rows"] and not all_ else None
    if not all_ and not row:
        mm_say(a, "no request picked", True)
        return
    ok, why = burst_route(a, row)  # nothing offered off the pinned route, in training or of no service
    if not ok:
        mm_say(a, "not sent: " + why, True)
        return
    when, net = resends_when(a, ask)
    if all_:
        resends_fetch(a)  # the count and the room as they are now
        q = rs["q"] or {}
        lines = [f"Send every eligible resend: {printable(q.get('sends', '?'))} send(s) for "
                 f"{printable(q.get('stations', '?'))} station(s).", room_text(q) + ".",
                 "Each send is pooled: it answers every station that asked for that part."]
        args = {"when": when, "net": net}
        question, what = "Send them all?", "send all"
    else:
        lines = [f"Resend {printable(row.get('title') or row.get('tag'))} parts {printable(row.get('parts'))} "
                 f"asked by {printable(row.get('station'))}.",
                 "Pooled: it answers every station that asked for the same part.", room_text(rs["q"]) + "."]
        args = {"request": row["request"], "when": when, "net": net}
        question, what = "Send it?", f"request {printable(row['request'])}"
    lines.append("When: now." if when == "NOW" else f"When: the net slot ({printable(net or 'the next to sit')}).")

    def go():
        r = mm_call(a, "parts_queue_send", **args)
        text, err = resend_result(r, what)
        mm_say(a, text, err)
        resends_fetch(a)  # one send can clear other rows: redraw from the queue
    mm_ask(a, "Resend" + (" all" if all_ else ""), lines, question, go, traffic=True, item=row)


def resends_drop(a):
    rs = a._mm["resends"]
    row = rs["rows"][rs["sel"]] if rs["rows"] else None
    if not row:
        mm_say(a, "no request picked", True)
        return

    def go():
        r = mm_call(a, "parts_queue_drop", request=row["request"])
        mm_say(a, f"dropped {printable(r.get('dropped', ''))} for {printable(r.get('station', ''))}" if r.get("ok")
               else f"not dropped: {mm_err(r)}", not r.get("ok"))
        resends_fetch(a)
    mm_ask(a, "Drop", [f"Drop what {printable(row.get('station'))} asked for ({printable(row.get('parts'))}): "
                       "those parts won't be resent to it."], "Drop it?", go)


def resends_key(a, k, ask):
    rs = a._mm["resends"]
    if list_move(rs, k, len(rs["rows"]), mm_room(a._mm.get("h", 25)) - 1):
        return
    row = rs["rows"][rs["sel"]] if rs["rows"] else None
    if k in ENTER_KEYS and row and row.get("message"):
        view_open(a, row["message"])
    elif k == ord("s"):
        resends_send(a, ask)
    elif k == ord("A"):
        resends_send(a, ask, all_=True)
    elif k == ord("d"):
        resends_drop(a)
    elif k == ord("g"):
        resends_fetch(a)


def draw_resends(a, c, w, h):
    rs = a._mm["resends"]
    iw = w - 2
    q = rs["q"] or {}
    if rs["error"]:
        c.put(2, 1, rs["error"], "error", iw)
    else:
        c.segs(2, 1, [(printable(q.get("summary") or "Resend queue"), "accent"), ("   " + room_text(q), "dim")]
               + ([("   EMCON", "error")] if q.get("emcon") else []), iw)
    c.put(3, 0, RESEND_COLS, "title", w)
    rows = rs["rows"]
    room = mm_room(h) - 1
    if not rows and not rs["error"]:
        c.put(4, 1, "no resends asked for", "dim", iw)
    sel = max(0, min(rs["sel"], len(rows) - 1))
    top = max(0, min(sel - room // 2, len(rows) - room))
    for i, x in enumerate(rows[top:top + room]):
        n = top + i
        state = printable(x.get("state", "?"))
        segs = [(f" {printable(x.get('title') or x.get('tag', ''))[:20]:<21}", "accent"),
                (f"{printable(x.get('station', ''))[:12]:<13}", "bright"),
                (f"{printable(x.get('parts', ''))[:12]:<13}", "normal"), (f"{age_text(x.get('age_s')):<7}", "dim"),
                (state, "error" if state in ("FLAGGED", "DROPPED") else "calling" if state.startswith("HELD")
                 else "normal")]
        if n == sel:
            c.put(4 + i, 0, " " * w, "selected")
            segs = [(t, "selected") for t, _ in segs]
        c.segs(4 + i, 0, segs, w)
        c.hits.append((4 + i, 0, w, ("row", ("RESENDS", n)), f"{printable(x.get('request'))}: Enter opens the message"))


def resends_help(a):
    return [("Enter", "view"), ("s", "send"), ("d", "drop"), ("A", "send all"), ("g", "again"), ("?", "guide"),
            ("Esc", "back"), ("q", "main")]


MM_DRAW["RESENDS"], MM_KEY["RESENDS"], MM_HELP["RESENDS"] = draw_resends, resends_key, resends_help
MM_OPEN["RESENDS"] = resends_fetch
MM_SELECT["RESENDS"] = lambda a, n: a._mm["resends"].update(sel=n)


# ---- BBS-SETUP's purge (P): dry run first, delete only after a protected y ----------------

def purge_start(a, ask):
    b = a._mm["bbs"]
    days = (ask(f"purge after days (Enter: purge_days, {printable((b['held'] or {}).get('purge_days', '?'))}): ", 4)
            or "").strip()
    if days and not (days.isdigit() and 1 <= int(days) <= 3650):
        mm_say(a, "days: 1 to 3650", True)
        return
    args = {"days": int(days)} if days else {}
    r = mm_call(a, "purge", dry_run="Y", limit=200, **args)
    if not r.get("ok"):
        mm_say(a, f"no purge: {mm_err(r)}", True)
        return
    count = r.get("count", 0)
    kept = r.get("kept") if isinstance(r.get("kept"), dict) else {}
    if not count:
        mm_say(a, "nothing to purge" + (f" (kept: {', '.join(f'{k} {v}' for k, v in kept.items() if v)})"
                                        if any(kept.values()) else ""))
        return
    lines = [f"Delete {printable(count)} messages older than {printable(r.get('days', days))} days: "
             f"{printable(r.get('in', 0))} in, {printable(r.get('out', 0))} out. Their event lines stay.",
             "Kept back: " + (", ".join(f"{printable(k)} {printable(v)}" for k, v in kept.items() if v) or "none") + "."]
    lines += [f"  {printable(x.get('id'))}  {printable(x.get('state'))}  {printable(x.get('age_days'))} d"
              for x in (r.get("items") or [])[:5] if isinstance(x, dict)]

    def go():
        r2 = mm_call(a, "purge", dry_run="N", **args)
        mm_say(a, f"purged {printable(r2.get('purged', 0))}" if r2.get("ok") else f"not purged: {mm_err(r2)}",
               not r2.get("ok"))
    mm_ask(a, "Purge", lines, f"Delete {printable(count)} messages?", go)


# ---- MSG-OUTBOX: hold, release, cancel, requeue ----------------------------------------

def outbox_op(a, m, op):
    """h hold (at once); l release, R requeue (they put it back on the air: traffic, asked);
    x cancel (asked)."""
    mid = m["id"]

    def go():
        r = mm_call(a, op, id=mid)
        mm_say(a, f"{printable(mid)}: {printable(r.get('state', op))}" if r.get("ok") else f"not done: {mm_err(r)}",
               not r.get("ok"))
        mm_refresh(a)
    if op == "hold":
        go()
    elif op == "cancel":
        mm_ask(a, "Cancel", [f"Cancel {printable(mid)}: it never goes again."], "Cancel it?", go)
    else:
        mm_ask(a, op.capitalize(), [f"{op.capitalize()} {printable(mid)}: it goes back in the queue to be sent."],
               f"{op.capitalize()} it?", go, traffic=True, item=m)


# ---- TUNER (l): the LDG AT-200PC antenna tuner, through the message core --------------------
# The contract is docs/ldg-tuner.md section 5, protocol "ldg-tuner/1". gale-term never opens
# the tuner's socket: the core forwards the tuner_* calls to it, request and reply exactly as
# section 5 gives them, and carries the tuner's status block in its own status as "tuner"
# (absent when the tuner's socket is not there). TUNER_CALLS and tuner_call are the one adapter.
#
# Which keys ask first, from section 3:
# - r, b, 1, 2 switch relays. Rule 2 has the daemon refuse every relay command while the radio
#   is keyed, while the tuner reads forward power, or while it cannot tell, checked right
#   before each frame. Rule 4 allows RF-free relay changes now. So they are plain keys, and a
#   refusal is shown as the daemon gives it.
# - s writes the tuner's memory for the channel it is on. That replaces what it held, and only
#   a tune, which is a transmit, makes a new one. So s asks one question (No by default).
# - t is a tune. It puts RF on the antenna, so it is a transmit (rule 3): keyboard y only,
#   No by default, typeahead dropped, the route checked before the question and again after
#   the y, refused in training, and refused while the tuner's TX gate is shut (transmit
#   pinned to gale-tx/WAV). Only tuner_tune_now builds confirm "Y", and only mm_answer, on the
#   keyboard's y, calls it.
# - Training: the core routes a training reply to its simulator, but nothing in ldg-tuner/1
#   tells a simulated tuner from the real one. So in training every key that changes the
#   tuner (r, b, 1, 2, s, t) is refused, and the screen says why.
# - Rule 7 (contract_rev 2, section 5.7): each channel names ant_rx and ant_tx. The core sends
#   tuner_channel, tuner_pre_tx and tuner_post_tx; gale-term never does, and has no key for
#   them. It shows the channel block, and says when the daemon is older than contract_rev 2.
#   1 and 2 stay plain keys, an override the next channel change undoes. Tune and store go on
#   ant_tx: the daemon refuses them elsewhere (refused-antenna) and does not switch for them.
# - contract_rev 3 (section 5.7): relays.port_by says who sent the port, and the screen shows
#   it in plain words ("unknown" too, as at start). The channel's post_tx_pending shows why the
#   receiver is still on ant_tx. On rev 2 the screen keeps inferring a pre-transmit switch from
#   the port being ant_tx with this channel's recall run there.

TUNER_KEY = ord("l")            # the main screen's key: free in its key map (docs/gale-term.md, Keys)
TUNER_SID = "TUNER"
TUNER_PROTOCOL = "ldg-tuner/1"
TUNER_TIMEOUT_S = 35.0          # section 5.6: at least 30 s (lock 25 s; a full tune 20 s and a bypass 5 s)
TUNER_CALLS = {  # op: the core's call name, as section 5.3 names it
    "status": "tuner_status", "recall": "tuner_recall", "bypass": "tuner_bypass", "antenna": "tuner_antenna",
    "set": "tuner_set", "tune": "tuner_tune", "store": "tuner_store",
    "channel": "tuner_channel", "pre_tx": "tuner_pre_tx", "post_tx": "tuner_post_tx"}
# Rule 7 (contract_rev 2): the core sends these on a channel change and around each transmit
# (section 5.7). They are not operator calls: no key sends them, and tuner_call refuses them.
TUNER_CORE_CALLS = frozenset({"channel", "pre_tx", "post_tx"})
TUNER_OPERATOR_CALLS = frozenset(TUNER_CALLS) - TUNER_CORE_CALLS
TUNER_CONTRACT_REV = 2          # the revision inside ldg-tuner/1 that serves rule 7 (section 5.2)
TUNER_NO_RULE7 = ("the per-channel antenna rule is not served: this tuner daemon is contract_rev {rev}, "
                  "and rule 7 needs 2")
TUNER_RF_ON_W = 1.0             # rule 2: the daemon refuses a relay command at this forward power or more
                                # (ldg_tuner.RF_ON_CW / 100; tests/test_gale_term.py pins them equal)
TUNER_PORT_BY_REV = 3          # relays.port_by and the channel's post_tx_pending (section 5.7)
# relays.port_by (section 5.7), in plain words after "Antenna  <port>, ". Each fits one row.
TUNER_PORT_BY = {
    "channel": "set by the core's channel change (tuner_channel, ant_rx)",
    "pre_tx": "set by the core before a transmit (tuner_pre_tx, ant_tx)",
    "post_tx": "set by the core after a transmit (tuner_post_tx, ant_rx)",
    "operator": "set by the operator (tuner_antenna: keys 1 and 2)",
    "recall": "set by a recall: the memories table chose the port",
    "unknown": "set by: unknown (none sent since open, or the tuner said another)"}
# The refusals contract_rev 2 adds (section 5.5), in plain words beside the daemon's own text.
TUNER_PLAIN = {  # each fits the 80-column screen on one row, under the 9-column label
    "refused-antenna": "not on this channel's TX antenna: tune and store go only on ant_tx",
    "refused-power": "forward power over 25 W, or unread: a tune runs at 25 W or less",
    "refused-no-channel": "no channel named yet: the core must send tuner_channel first"}
TUNER_NOT_AVAILABLE = "tuner not available from this core"
TUNER_TRAINING = ("training: the tuner is not changed (ldg-tuner/1 cannot tell a simulated tuner from "
                  "the real one)")
TUNER_NO_CHANNEL = ("gale-term doesn't know the FT-897D's channel (gale-rx sets it from its private store; "
                    "the scanner's channels are the RSP2's): nothing recalled")
TUNER_KINDS = {"m": "memory", "f": "full"}


def tuner_state():
    return {"served": None, "reply_block": None, "error": ""}


def tuner_not_served(r):
    """True when the reply means the core has no such call: its own "unknown cmd", or
    section 5.5's unknown-cmd passed through."""
    err = r.get("error")
    if isinstance(err, dict):
        return err.get("code") == "unknown-cmd"
    return not_served(r)


def tuner_call(a, op, **args):
    """One tuner call through the core: {"cmd": name, "args": {...}} as section 5.2 gives the
    request, waiting up to TUNER_TIMEOUT_S. Returns the reply, or {"ok": False, "served":
    False, "error": TUNER_NOT_AVAILABLE} when the core has no such call. The core's own calls
    (TUNER_CORE_CALLS) are never sent from here."""
    if op not in TUNER_OPERATOR_CALLS:
        return {"ok": False, "error": f"{TUNER_CALLS.get(op, op)} is the core's call, not the operator's: "
                                      "gale-term never sends it"}
    req = {"cmd": TUNER_CALLS[op]}
    if args:
        req["args"] = args
    r = gale_msg.request(a.core_port, req, timeout=TUNER_TIMEOUT_S)
    if not r.get("ok") and (not a.core_port or tuner_not_served(r)):
        return {"ok": False, "served": False, "error": TUNER_NOT_AVAILABLE}
    if ("protocol" in r or r.get("ok")) and r.get("protocol") != TUNER_PROTOCOL:
        return {"ok": False, "error": f"the core's tuner reply is protocol {printable(r.get('protocol') or 'none')}, "
                                      f"not {TUNER_PROTOCOL}"}
    if isinstance(r.get("tuner"), dict):
        a._mm["tuner"]["reply_block"] = r["tuner"]
    return r


def tuner_err(r):
    """A reply's error as one line: section 5's {code, reason}, or the core's own text."""
    err = r.get("error")
    if isinstance(err, dict):
        return f"{printable(err.get('code') or '?')}: {printable(err.get('reason') or '')}".rstrip(": ")
    return printable(str(err or "no reply"))


def tuner_fetch(a):
    """tuner_status: whether the core serves the tuner calls, and the tuner's block."""
    t = a._mm["tuner"]
    r = tuner_call(a, "status")
    t["served"] = r.get("served") is not False
    t["error"] = "" if r.get("ok") else tuner_err(r)


def tuner_block(a):
    """(block, where): the tuner's status block from the core's status, else from the last
    tuner reply; (None, why) when neither has one."""
    st = a._mm.get("st") or {}
    if isinstance(st.get("tuner"), dict):
        return st["tuner"], "core status"
    rb = a._mm["tuner"]["reply_block"]
    if isinstance(rb, dict):
        return rb, "the last tuner reply (the core's status has no tuner block)"
    if not st.get("ok"):
        return None, "the core's status can't be read"
    return None, "no tuner block in the core's status (the tuner's socket is not there)"


def tuner_rule7(blk):
    """(served, rev, channel) from a status block: served when contract_rev is 2 or more;
    channel is {ant_rx, ant_tx, recalled_on} with each value 1, 2 or None, or None when no
    channel has been named (or the rule is not served). Never a frequency: the block has none."""
    rev = blk.get("contract_rev") if isinstance(blk, dict) else None
    if not (isinstance(rev, int) and not isinstance(rev, bool)):
        rev = None
    served = rev is not None and rev >= TUNER_CONTRACT_REV
    ch = blk.get("channel") if served else None
    if not isinstance(ch, dict):
        return served, rev, None

    def port(k):
        v = ch.get(k)
        return v if v in (1, 2) and not isinstance(v, bool) else None
    return served, rev, {"ant_rx": port("ant_rx"), "ant_tx": port("ant_tx"), "recalled_on": port("recalled_on")}


def tuner_port(blk):
    """The port the daemon last sent (relays.antenna): 1, 2 or None."""
    rl = blk.get("relays") if isinstance(blk, dict) and isinstance(blk.get("relays"), dict) else {}
    v = rl.get("antenna")
    return v if v in (1, 2) and not isinstance(v, bool) else None


def tuner_rev3(blk):
    """(port_by, pending, since) from a contract_rev 3 block, or None before rev 3. port_by is
    one of TUNER_PORT_BY's keys, "unknown" for anything else; pending is True only when the
    channel says so; since is its UTC text, or None."""
    _, rev, _ = tuner_rule7(blk)
    if rev is None or rev < TUNER_PORT_BY_REV:
        return None
    rl = blk.get("relays") if isinstance(blk.get("relays"), dict) else {}
    by = rl.get("port_by")
    by = by if isinstance(by, str) and by in TUNER_PORT_BY else "unknown"
    ch = blk.get("channel") if isinstance(blk.get("channel"), dict) else {}
    pending = ch.get("post_tx_pending") is True
    return by, pending, ch.get("post_tx_pending_since") if pending else None


def tuner_override_words(ch, port, port_by=None):
    """With a channel named and the tuner on a port that isn't its ant_rx: what that means.
    port_by (contract_rev 3) says who sent the port: the core's tuner_pre_tx onto ant_tx is the
    pre-transmit switch, and anything else is an override the next channel change undoes.
    Without it (rev 2) the pre-transmit switch is inferred: on ant_tx with this channel's
    recall run there. None when the tuner is on ant_rx."""
    if not ch or ch["ant_rx"] is None or port is None or port == ch["ant_rx"]:
        return None
    if port_by is None:
        transmit = port == ch["ant_tx"] and ch["recalled_on"] == port
    else:
        transmit = port == ch["ant_tx"] and port_by == "pre_tx"
    if transmit:
        return f"on ant_tx for a transmit: the core's tuner_post_tx puts ant_rx ({ch['ant_rx']}) back"
    return f"an override: the next channel change puts ant_rx ({ch['ant_rx']}) back"


def tuner_channel_hz(a):
    """(hz, None) for the channel the tuner's radio, munin's FT-897D, is on, or (None, why).
    gale-term does not know it: gale-rx tunes the FT-897D from its private store and publishes
    no channel (tools/gale_rx.py), and the scanner's channels (--control) are the RSP2's,
    another radio. So today this is always (None, TUNER_NO_CHANNEL). The value is never drawn."""
    return None, TUNER_NO_CHANNEL


def tuner_ready(a, what):
    """True when a key that changes the tuner may go on: served, and not in training."""
    t = a._mm["tuner"]
    if not t["served"]:
        tuner_fetch(a)
    if not t["served"]:
        mm_say(a, TUNER_NOT_AVAILABLE, True)
        return False
    if training_now(a):
        mm_say(a, f"{what}: {TUNER_TRAINING}", True)
        return False
    return True


def tuner_relay(a, op, what, **args):
    """r, b, 1, 2 and s (after its question): one call; the daemon's refusal shown as it is."""
    if not tuner_ready(a, what):
        return
    r = tuner_call(a, op, **args)
    if not r.get("ok"):
        mm_say(a, f"{what} refused: {tuner_err(r)}", True)
        return
    res = r.get("result") if isinstance(r.get("result"), dict) else {}
    if op == "recall":
        if res.get("applied") is True:
            src = {"tuner": "the tuner's memory", "memories": "the memories table"}.get(res.get("source"), "?")
            mm_say(a, f"recall: from {src}: L {printable(res.get('L', '?'))}  "
                      f"C {printable(res.get('C', '?'))}  {printable(res.get('hilo', '?'))}")
        else:
            mm_say(a, "recall: nothing held for this channel; the relays are as they were")
    elif op == "antenna":
        blk = r.get("tuner") if isinstance(r.get("tuner"), dict) else {}
        _, _, ch = tuner_rule7(blk)
        port = args.get("port")
        if ch and ch["ant_rx"] is not None and port != ch["ant_rx"]:
            mm_say(a, f"{what}: done; it isn't this channel's ant_rx ({ch['ant_rx']}), so the next "
                      "channel change puts ant_rx back")
        else:
            mm_say(a, f"{what}: done")
    else:
        mm_say(a, f"{what}: done")


def tuner_recall(a):
    """r: tuner_recall for the channel the FT-897D is on, when gale-term knows it."""
    if not tuner_ready(a, "recall"):
        return
    hz, why = tuner_channel_hz(a)
    if hz is None:
        mm_say(a, "recall: " + why, True)
        return
    tuner_relay(a, "recall", "recall", freq_hz=int(hz))


def tuner_store_start(a):
    if not tuner_ready(a, "store"):
        return
    lines = ["The tuner stores its relays as they are (L, C, Hi/Lo) in its memory for the channel it",
             "is on. That replaces what it held there, and only a tune, which is a transmit, makes",
             "a new one. Nothing goes on the air."]
    r = tuner_call(a, "status")  # afresh: the core may have named a channel since the screen was drawn
    blk = r.get("tuner") if isinstance(r.get("tuner"), dict) else tuner_block(a)[0]
    _, _, ch = tuner_rule7(blk)
    if ch and ch["ant_tx"] is not None:
        lines.append(f"Memories are per antenna port: a store goes on this channel's ant_tx ({ch['ant_tx']}), "
                     "and the daemon refuses it on any other port.")
    mm_ask(a, "Store", lines, "Store them?", lambda: tuner_relay(a, "store", "store"))


def tuner_gate(a):
    """(block, None) when a tune may be asked now by the tuner's own block (asked afresh), else
    (None, why): absent, or the TX gate shut (refused-tx-locked, with the tuner's reason)."""
    r = tuner_call(a, "status")
    blk = r.get("tuner") if isinstance(r.get("tuner"), dict) else None
    if not r.get("ok") or blk is None:
        return None, tuner_err(r) if not r.get("ok") else "no tuner block in the reply"
    if blk.get("tx_locked") is not False:
        return None, "refused-tx-locked: " + printable(blk.get("tx_why") or "TX is locked")
    if blk.get("present") is not True:
        return None, "tuner-absent: " + printable(blk.get("port_error") or blk.get("port") or "not present")
    return blk, None


def tuner_tune_start(a, ask):
    """t: a tune is a transmit. Training, the route and the tuner's TX gate first; then the
    kind; then the one question, keyboard y only."""
    if not tuner_ready(a, "tune"):
        return
    ok, modem = burst_route(a, world=False)  # a tune carries no traffic item
    if not ok:
        mm_say(a, "tune refused: " + modem, True)
        return
    blk, why = tuner_gate(a)
    if blk is None:
        mm_say(a, "tune refused: " + why, True)
        return
    flush_keys()
    kind = TUNER_KINDS.get((ask("tune: m memory, f full (anything else: No): ", 1) or "").strip().lower())
    if not kind:
        mm_say(a, "No: nothing was done")
        return
    lines = [f"A {kind} tune puts RF on the antenna: it is a transmit.",
             "The carrier comes from the keying side, at 25 W or less (docs/ldg-tuner.md, rule 3).",
             "A failed tune puts the tuner in bypass."]
    flush_keys()
    a._mm["confirm"] = {"title": "Tune: a transmit", "lines": lines, "question": f"Start a {kind} tune?",
                        "then": lambda: tuner_tune_now(a, kind), "modem": modem, "world": False}


def tuner_tune_now(a, kind):
    """After the keyboard's y (mm_answer has asked the route again): training and the TX gate
    again, then tuner_tune with confirm "Y"."""
    if training_now(a):
        mm_say(a, f"tune: {TUNER_TRAINING}", True)
        return
    blk, why = tuner_gate(a)
    if blk is None:
        mm_say(a, "tune refused: " + why, True)
        return
    r = tuner_call(a, "tune", kind=kind, confirm="Y")
    if r.get("ok"):
        mm_say(a, f"{kind} tune: ok")
        return
    mm_say(a, f"{kind} tune refused: {tuner_err(r)}", True)


def tuner_key(a, k, ask):
    t = a._mm["tuner"]
    if k == ord("g"):
        tuner_fetch(a)
        if not t["served"]:
            mm_say(a, TUNER_NOT_AVAILABLE, True)
        return
    if k not in (ord("r"), ord("b"), ord("1"), ord("2"), ord("s"), ord("t")):
        return
    if k == ord("r"):
        tuner_recall(a)
    elif k == ord("b"):
        tuner_relay(a, "bypass", "bypass")
    elif k in (ord("1"), ord("2")):
        tuner_relay(a, "antenna", f"antenna {chr(k)}", port=k - ord("0"))
    elif k == ord("s"):
        tuner_store_start(a)
    else:
        tuner_tune_start(a, ask)


def tuner_help(a):
    if a._mm["tuner"]["served"] is False:
        return [("g", "ask again"), ("?", "guide"), ("Esc", "back"), ("q", "main")]
    return [("r", "recall"), ("b", "bypass"), ("1", "antenna 1"), ("2", "antenna 2"), ("s", "store"),
            ("t", "tune (a transmit)"), ("g", "again"), ("?", "guide"), ("Esc", "back"), ("q", "main")]


def tuner_num(v, fmt):
    return format(v, fmt) if isinstance(v, (int, float)) and not isinstance(v, bool) else "-"


def tuner_at(v):
    """A block's UTC time (YYYY-MM-DDTHH:MM:SS.mmmZ) as HH:MM:SSZ."""
    s = printable(str(v or ""))
    return s[11:19] + "Z" if len(s) >= 19 and s[10] == "T" else (s or "-")


def tuner_lines(a):
    """[(text, style)] for the screen's body, from line 3."""
    t = a._mm["tuner"]
    out = [("LDG AT-200PC antenna tuner, through the message core (ldg-tuner/1)", "dim")]
    if t["served"] is False:
        return out + [(f"{TUNER_NOT_AVAILABLE} (core {core_version_words(a)})", "error")]
    blk, where = tuner_block(a)
    if blk is None:
        out.append((f"Tuner    absent: {where}", "error"))
        if t["error"]:
            out.append((f"         last reply: {t['error']}", "error"))
        out += [("", None), ("Tuning blocked", "accent"), ("  tuner absent: nothing to tune or switch", "error")]
        return out
    present = blk.get("present") is True
    port = printable(str(blk.get("port") or "?"))
    if present:
        ver = blk.get("version")
        vtext = (f"  version {printable(ver[0])} {printable(ver[1])} (raw)"
                 if isinstance(ver, list) and len(ver) == 2 else "")
        out.append((f"Tuner    present, port {port}{vtext}", "normal"))
    else:
        out.append((f"Tuner    ABSENT: port {port}" + (f" ({printable(blk['port_error'])})"
                                                       if blk.get("port_error") else ""), "error"))
    rl = blk.get("relays") if isinstance(blk.get("relays"), dict) else {}

    def rv(k):
        v = rl.get(k)
        return "-" if v is None else printable(str(v))
    byp = rl.get("bypass")
    out.append((f"Relays   L {rv('L')}   C {rv('C')}   Hi/Lo {rv('hilo')}   antenna {rv('antenna')}   bypass "
                f"{'yes' if byp is True else 'no' if byp is False else '-'}   (as sent)", "bright"))
    served7, rev, ch = tuner_rule7(blk)
    port = tuner_port(blk)
    r3 = tuner_rev3(blk)
    if r3:
        out.append((f"Antenna  {'-' if port is None else port}, {TUNER_PORT_BY[r3[0]]}",
                    "dim" if r3[0] == "unknown" else "normal"))
    if not served7:
        out.append(("Channel antennas: " + TUNER_NO_RULE7.format(rev="1 (absent)" if rev is None else rev), "error"))
    elif ch is None:
        out.append(("Channel antennas: none named yet (the core names them on a channel change)", "dim"))
    else:
        def pv(v):
            return "-" if v is None else str(v)
        ro = (f"recalled on {ch['recalled_on']}" if ch["recalled_on"] is not None
              else "not recalled there yet")
        out.append((f"Channel antennas: RX {pv(ch['ant_rx'])} / TX {pv(ch['ant_tx'])}   tuner on antenna "
                    f"{pv(port)}   {ro}", "bright"))
        if r3 and r3[1]:  # section 5.7's line: why the receiver is still on ant_tx; the Error row says why
            role = " (ant_tx)" if port is not None and port == ch["ant_tx"] else ""
            out.append((f"  RX on antenna {pv(port)}{role}: return to ant_rx pending since {tuner_at(r3[2])}",
                        "error"))
        else:
            ov = tuner_override_words(ch, port, r3[0] if r3 else None)
            if ov:
                out.append(("  " + ov, "calling"))
    mt = blk.get("meter") if isinstance(blk.get("meter"), dict) else None
    if mt:
        raw = mt.get("swr_raw")
        rawt = f"  raw {printable(raw[0])} {printable(raw[1])}" if isinstance(raw, list) and len(raw) == 2 else ""
        out.append((f"Meter    fwd {tuner_num(mt.get('fwd_w'), '.2f')} W  ref {tuner_num(mt.get('ref_w'), '.2f')} W  "
                    f"SWR {tuner_num(mt.get('swr_from_fwd_ref'), '.2f')} (fwd/ref){rawt}  "
                    f"at {tuner_at(mt.get('at'))}", "normal"))
    else:
        out.append(("Meter    no reading yet", "dim"))
    lt = blk.get("last_tune") if isinstance(blk.get("last_tune"), dict) else None
    if lt:
        res = "ok" if lt.get("ok") is True else f"failed: {printable(lt.get('reason') or '?')}"
        byp = f", bypass {printable(lt['bypass'])}" if lt.get("bypass") else ""
        out.append((f"Tune     last: {printable(lt.get('kind') or '?')} {res}{byp}, at {tuner_at(lt.get('at'))}",
                    "normal" if lt.get("ok") is True else "error"))
    else:
        out.append(("Tune     last: none since the daemon started", "dim"))
    le = blk.get("last_error") if isinstance(blk.get("last_error"), dict) else None
    if le:
        out.append((f"Error    last: {printable(le.get('code') or '?')}: {printable(le.get('reason') or '')}, "
                    f"at {tuner_at(le.get('at'))}", "error"))
        if le.get("code") in TUNER_PLAIN:
            out.append(("         " + TUNER_PLAIN[le["code"]], "error"))
    if blk.get("busy"):
        out.append((f"Busy     {printable(blk['busy'])}", "calling"))
    if not where.startswith("core"):
        out.append((f"         (from {where})", "dim"))
    keyed = blk.get("keyed") is not False
    blocked = []
    if a._training:
        blocked.append(("  training: " + TUNER_TRAINING.split(": ", 1)[1], "error"))
    if not present:
        blocked.append(("  tuner absent", "error"))
    if blk.get("tx_locked") is not False:
        why = printable(blk.get("tx_why") or "the TX gate is shut")
        blocked.append(("  " + (why if why.startswith("TX is locked") else "TX locked: " + why), "error"))
    if ch and ch["ant_tx"] is not None and port != ch["ant_tx"]:
        blocked.append((f"  tuner not on ant_tx ({ch['ant_tx']}): tune and store are refused (refused-antenna)",
                        "error"))
    out += [("", None), ("Tuning blocked" if blocked else "Tuning", "accent")]
    out += blocked or [("  not blocked by the tuner; t still checks the route, and asks", "normal")]
    out.append(("Relays (r b 1 2)", "accent"))
    if a._training:
        out.append(("  refused in training", "error"))
    elif keyed:
        out.append(("  refused now: keyed: " + printable(blk.get("keyed_why") or "can't tell"), "error"))
    elif mt and isinstance(mt.get("fwd_w"), (int, float)) and not isinstance(mt.get("fwd_w"), bool) \
            and mt["fwd_w"] >= TUNER_RF_ON_W:
        out.append((f"  refused now: the tuner reads forward power ({mt['fwd_w']:.2f} W at {tuner_at(mt.get('at'))}): "
                    "RF is on", "error"))
    else:
        out.append(("  allowed now: not keyed (" + printable(blk.get("keyed_why") or "") + "); the tuner checks "
                    "again before each relay", "normal"))
    return out


def draw_tuner(a, c, w, h):
    """The body on lines 3 to 22 (the frame has 1-2 and 23-25), each line wrapped under its
    own text, so a reason is never cut short at 80 columns."""
    rows = []
    for text, style in tuner_lines(a):
        ind = (9 if re.match(r"^[A-Z][a-z]+ +\S", text) and text[8:9] == " " or text.startswith(" " * 9)
               else 4 if text.startswith("  ") else 2)
        parts = wrap(text, max(1, w - 2), 99) or [""]
        rows.append((parts[0], style))
        for p in wrap(" ".join(parts[1:]), max(1, w - 2 - ind), 99) if len(parts) > 1 else []:
            rows.append((" " * ind + p, style))
    for i, (text, style) in enumerate(rows[:max(0, h - 6)]):
        c.put(2 + i, 1, text, style or "normal", w - 2)


MM_DRAW[TUNER_SID], MM_KEY[TUNER_SID], MM_HELP[TUNER_SID] = draw_tuner, tuner_key, tuner_help
MM_OPEN[TUNER_SID] = tuner_fetch


def draw_view(a, m, view, w, h):
    if view == "guide" and a._guide:
        return draw_guide(a, m, w, h)
    if a._frm["first_run"] or view == "forms" and a._frm["stage"]:
        return draw_forms(a, m, w, h)
    if view == "mm" and a.core_port and a._mm["sid"]:
        return draw_mm(a, m, w, h)
    if view == "help":
        return draw_lines(a, "Help", help_lines(a), w, h, view)
    if view == "settings":
        return draw_lines(a, "Settings", settings_lines(a), w, h, view)
    if view == "captures":
        p = m["panels"]
        lines = [(t, "error" if st == "warn" else "accent" if st == "head" else None) for t, st in
                 (p["control"] + (p["captures"] or [head("Captures", "none in " + a.captures)]))]
        return draw_lines(a, "Captures", lines, w, h, view)
    if view == "send" and a._send_route == "core" and a._cmp["stage"]:
        return draw_compose(a, m, w, h)
    if view == "send":
        note = key6a_now(a)[0] or ("(to the message core)" if a._send_route == "core" else
                                   "(file; k: 6a dummy load)" if key6a_visible(a) else "(file only, nothing is keyed)")
        return draw_lines(a, "Send", send_lines(a, m, w), w, h, view, note)
    if view == "voice":
        return draw_lines(a, "Voice", voice_lines(a, m, w, h), w, h, view, voice_key_state(a)[0])
    if view == "details":
        p = dict(m["panels"])
        p["header"], p["help"] = [], []
        lines = [(t, "error" if st == "warn" else "accent" if st == "head" else None) for t, st in layout(p, h - 3)]
        return draw_lines(a, "Details", lines, w, h, view, "(the M1 panels)")
    return draw_main(a, m, w, h)


VIEWS = ("main", "help", "settings", "captures", "details", "send", "voice", "forms", "guide", "messages")
# --view messages opens MSG-INBOX; the spec screens draw as the internal view "mm".


# ---- screen ids: one stable name per screen, for the core's context help -------------------
# docs/gale-term.md lists them. An id never changes once given: the core keys its context
# help by it. Overlays (a box, a list to pick from, a question) are not screens: they keep
# the id of the screen under them.

SCREEN_IDS = (
    ("first-run", "First start: the SETUP form, before anything else"),
    ("main", "the main screen: Incoming, Messages, Contacts, Call, Signal"),
    ("help", "Help (?): the keys"),
    ("settings", "Settings (o), read only"),
    ("captures", "Captures (v)"),
    ("details", "Details (i): the M1 panels"),
    ("voice", "Voice (w)"),
    ("send.file", "Send (t), file route: gale-tx writes a 110A WAV"),
    ("send.core", "Send (t), core route: the quick send and the queue"),
    ("MSG-COMPOSE", "Send, a new message (c on main, n): the template picker and its form"),
    ("forms.list", "Forms (f): the list"),
    ("forms.form", "Forms: one form"),
    ("forms.keymasters", "Forms, Keymasters (K)"),
    ("MSG-INBOX", "In Box (m): all received, newest first"),
    ("MSG-PENDING", "Pending action queue and formatting errors (p)"),
    ("MSG-OUTBOX", "Out Box (o): waiting to go, on air, failed"),
    ("MSG-VIEW", "One message: TEXT, DECODED, EVENTS, PROPS"),
    ("MSG-SEARCH", "Search (s)"),
    ("MSG-ACTIVITY", "Activity (a): IN/OUT, APP, EVENTS"),
    ("MSG-REPORTS", "Reports (r)"),
    ("BBS-SETUP", "Machine mode (BBS) settings (b)"),
    ("BBS-GUARD", "Guard list and RI alias map (g)"),
    ("BBS-ROUTES", "Routing rules (u)"),
    ("RESENDS", "Resend queue (e): parts other stations asked for"),
    ("TUNER", "The LDG AT-200PC antenna tuner (l), through the message core"),
    ("guide", "the guide viewer (?)"),
    ("data-error", "No data partition (--data-error): reads nothing, no keys but q"),
)


def screen_id(a, view=None):
    """The id of the screen drawn for `view` (default: the current one), as draw_view
    picks it."""
    if a.data_error:
        return "data-error"
    view = view or a._view
    if view == "guide" and a._guide:
        return "guide"
    fr = a._frm
    if fr["first_run"]:
        return "first-run"
    if view == "forms" and fr["stage"]:
        return {"form": "forms.form", "keymasters": "forms.keymasters"}.get(fr["stage"], "forms.list")
    if view == "send":
        if a._send_route == "core":
            return "MSG-COMPOSE" if a._cmp["stage"] else "send.core"
        return "send.file"
    if view == "mm" and a.core_port and a._mm["sid"]:
        return a._mm["sid"]
    if view in ("help", "settings", "captures", "details", "voice"):
        return view
    return "main"


# ---- training: made-up traffic in a store of the core's own, marked TRAINING ---------------
# The core loads sample traffic into a separate store and says so in its status. While its
# status says training, gale-term shows TRAINING on every screen, offers no question that
# would queue traffic, refuses every send (the core's, the file route's, Voice's and 6a's
# keying) with TRAINING_REFUSED, and drops what it holds from one store when the core
# changes to the other: drafts, the message list, the opened message, the log.

TRAINING_KEY = ord("T")
TRAINING_REFUSED = "training: nothing is sent"
TRAINING_NOT_AVAILABLE = "training is not available from this core (core {})"
TRAINING_BANNER = " TRAINING: nothing is sent "

# The core's training calls (its docs/api.md, Training; docs/guide.md, Training mode):
# training {on: Y|N} and training_status, both always answered by the real station. While
# training is on, every other reply carries "training": true; that flag drives the banner.
TRAINING_FLAG = "training"   # in every reply while the practice station answers
TRAINING_CALL, TRAINING_STATUS = "training", "training_status"
TRAINING_TIMEOUT_S = 30.0  # the first training {on:Y} plays the samples in (measured 2-4 s at 893ff06)


def training_on(st):
    """True when a reply says the practice station answered it."""
    return (st or {}).get(TRAINING_FLAG) is True


def core_training(a, on=None):
    """training {on} (on=True or False), or with on=None training_status. Returns {"ok":
    True, "on": bool, "samples"} or {"ok": False, "served": False} when the core has no such
    call, or {"ok": False, "served": True, "error"}."""
    req = {"cmd": TRAINING_STATUS} if on is None else {"cmd": TRAINING_CALL, "on": "Y" if on else "N"}
    r = gale_msg.request(a.core_port, req, timeout=TRAINING_TIMEOUT_S)
    if not r.get("ok"):
        if not a.core_port or not_served(r) or gale_msg.status(a.core_port).get("setup_needed") is True:
            return {"ok": False, "served": False}
        return {"ok": False, "served": True, "error": printable(r.get("error", "no reply"))}
    return {"ok": True, "on": r.get("on") is True, "samples": r.get("samples")}


def training_now(a):
    """Training, by the core's status asked now (a send's last check), else as last seen."""
    if a.core_port:
        st = gale_msg.status(a.core_port)
        if st.get("ok"):
            training_seen(a, st)
    return a._training


def training_seen(a, st):
    """A status read: when the core changed store, drop everything held from the other."""
    on = training_on(st)
    if on != a._training:
        a._training = on
        a._core.update(core_state())
        fresh = mm_state()
        for k in ("box", "pending", "search", "activity", "reports", "bbs", "guard", "routes", "resends",
                  "tuner"):  # none of the other
            a._mm[k] = fresh[k]
        a._mm["view"], a._mm["confirm"] = None, None
        if a._mm["sid"] == "MSG-VIEW":
            a._mm["sid"], a._mm["stack"] = "MSG-INBOX", []
        if a._cmp["stage"]:
            a._cmp["reply"] = None
            compose_close(a)
        if a._frm["stage"] == "form" and not a._frm["first_run"]:
            forms_wipe(a)
            a._frm["stage"], a._frm["form"], a._frm["confirm"], a._frm["box"] = "list", None, None, None
        a._send_msg, a._send_err = "", False


def training_start(a):
    """T: enter or leave training, after one question. Without the core's call: one line."""
    if not a.core_port:
        a._msg = TRAINING_NOT_AVAILABLE.format(core_version_words(a))
        return
    on = training_now(a)
    probe = core_training(a)
    if not probe["ok"]:
        a._msg = (TRAINING_NOT_AVAILABLE.format(core_version_words(a)) if not probe["served"]
                  else "training: " + probe["error"])
        return
    if on:
        lines = ["Leave training: back to the station's own store and its own traffic.",
                 "The made-up messages stay in the training store. Drafts open now are dropped."]
    else:
        lines = ["Enter training: the core uses a separate store of made-up traffic.",
                 "Nothing is sent and nothing keys while it is on. Drafts open now are dropped."]
    flush_keys()
    a._train_confirm = {"kind": "training", "title": "Training", "on": not on, "lines": lines,
                        "question": "Leave training?" if on else "Enter training?"}


def training_answer(a, k):
    c, a._train_confirm = a._train_confirm, None
    if k not in (ord("y"), ord("Y")):
        a._msg = "training unchanged (No)"
        return
    r = core_training(a, c["on"])
    if not r["ok"]:
        a._msg = (TRAINING_NOT_AVAILABLE.format(core_version_words(a)) if not r["served"]
                  else "training: " + r["error"])
        return
    on = training_now(a)
    a._msg = (f"training on: {printable(r.get('samples') or 0)} sample messages; {TRAINING_REFUSED}" if on
              else "training off: the station's own store")
    if on != c["on"]:
        a._msg = "training: the core's status still says " + ("on" if on else "off")


def draw_training(a, c, w, h, view):
    """The banner, on row 0 of every screen, and the training question when it is asked.
    On the main screen it sits left of the state; elsewhere at the right, after the title."""
    if a._training and view == "mm" and a._mm["sid"]:  # the spec screens: line 2, the whole width
        c.put(1, 0, " " * w, "error")
        c.put(1, max(0, (w - len(TRAINING_BANNER)) // 2), TRAINING_BANNER, "error", w)
    elif a._training:
        x = 11 if view == "main" and not a._frm["first_run"] else max(11, w - len(TRAINING_BANNER) - 1)
        c.put(0, x, TRAINING_BANNER, "error", max(1, w - x - 1))
    if a._train_confirm:
        draw_confirm(c, a._train_confirm, w, max(1, h - 6))
        c.put(h - 1, 0, " " * w)
        c.segs(h - 1, 1, [("y", "key"), (" yes  ", "dim"), ("any other key", "key"), (" No", "dim")], w - 2)


# ---- the mouse: a second way in (the screen spec v1.1, section 1a) ---------------------------
# The keyboard stays complete; nothing is mouse-only. Each screen, as it draws, records where
# a click does something (Canvas.hits): every key on a key line or action bar (put_fit), a
# list's rows, a tab. A left click there does what the key does, selects the row (a double
# click opens it), or switches the tab. A right click is Esc. The wheel moves 3 lines a notch.
# Hover puts the item's help on the help line. A click never says yes: on a question it can
# only answer No (or do nothing), and a click on "y" asks for the keyboard's y instead.

WHEEL_LINES = 3
PRESS_Y = "press y on the keyboard: a click never says yes"
KEY_NAMES = {"Enter": 10, "Esc": 27, "Tab": 9, "Space": 32, "F1": getattr(curses, "KEY_F1", -2), "F10": F10, "F5": F5,
             "Del": curses.KEY_DC}
BUTTON4 = getattr(curses, "BUTTON4_PRESSED", 0x10000)
BUTTON5 = getattr(curses, "BUTTON5_PRESSED", 0x200000)
CLICKS = curses.BUTTON1_CLICKED | curses.BUTTON1_PRESSED
DOUBLE = curses.BUTTON1_DOUBLE_CLICKED
RIGHT = curses.BUTTON3_CLICKED | curses.BUTTON3_PRESSED
MOVED = getattr(curses, "REPORT_MOUSE_POSITION", 0x10000000)


def keycode(name):
    """The key a key-line label stands for, or None (j/k, 1-4: several keys, no one click)."""
    if name.startswith("any other key"):
        return 27  # the question's No
    if name in KEY_NAMES:
        return KEY_NAMES[name]
    return ord(name) if len(name) == 1 else None


def hit_at(a, x, y):
    c = getattr(a, "_canvas", None)
    found = None
    for h in (c.hits if c else ()):
        if h[0] == y and h[1] <= x < h[2]:
            found = h  # the last one drawn is on top: overlays, the question's keys
    return found


def mouse(a, scr, x, y, bstate):
    """One mouse event at column x, row y of the screen last drawn."""
    if a.data_error:
        return True
    if bstate & RIGHT:
        return key(a, scr, 27)
    if bstate & (BUTTON4 | BUTTON5):
        up = bool(bstate & BUTTON4)
        if a._view == "mm" and a._mm["sid"] == "MSG-REPORTS" and not question_pending(a):
            rp = a._mm["reports"]  # a notch: one day on a date, a page of the report otherwise
            if REPORT_FIELDS[rp["fsel"]] in ("from", "to"):
                return key(a, scr, curses.KEY_LEFT if up else curses.KEY_RIGHT)
            return key(a, scr, curses.KEY_PPAGE if up else curses.KEY_NPAGE)
        for _ in range(WHEEL_LINES):
            key(a, scr, curses.KEY_UP if up else curses.KEY_DOWN)
        return True
    h = hit_at(a, x, y)
    if not bstate & (CLICKS | DOUBLE):
        if bstate & MOVED or not bstate:  # hover: the item's help on the help line
            a._hover = h[4] if h else ""
        return True
    if not h:
        return True
    kind, v = h[3]
    if kind == "key":
        code = keycode(v)
        if code in (ord("y"), ord("Y")) and question_pending(a):  # a click never says yes
            a._msg = PRESS_Y
            if a._mm["confirm"]:
                mm_say(a, PRESS_Y, True)
            if a._guide and a._guide.get("confirm"):
                a._guide["msg"] = PRESS_Y
            return True
        return key(a, scr, code) if code is not None else True
    if question_pending(a):  # a row or a tab under a question: nothing; the question waits for y or No
        return True
    if kind == "row":
        sid, n = v
        MM_SELECT.get(sid, lambda a, n: None)(a, n)
        if bstate & DOUBLE:
            return key(a, scr, 10)
    elif kind == "tab" and isinstance(v, tuple) and v[0] == "MSG-ACTIVITY":
        a._mm["activity"]["tab"], a._mm["activity"]["top"] = v[1], None
        activity_poll(a, force=True)
    elif kind == "tab" and a._mm["view"]:
        a._mm["view"]["tab"], a._mm["view"]["top"] = v, 0
    return True


def draw_hover(a, c, view):
    """The hovered item's help, on the help line: line 24 on a spec screen, the key line elsewhere."""
    if not getattr(a, "_hover", ""):
        return
    y = c.h - 2 if view == "mm" and a._mm["sid"] else c.h - 1
    c.put(y, 0, " " * c.w)
    c.put(y, 1, a._hover, "accent", c.w - 2)


# ---- the guide: served by the core, never written here ------------------------------------
# Every word of the operator guide comes from the message core. gale-term holds no guide
# text: it fetches a page through core_guide (the one adapter below: the call's name and
# shape are there and nowhere else) and pages through it. Until the core serves the guide,
# the viewer shows one line, GUIDE_NOT_SERVED, and nothing else.

GUIDE_KEY = ord("?")
GUIDE_NOT_SERVED = "the guide is not served by this core (core {})"
UNKNOWN_CALL = ("unknown cmd", "unknown command")  # the core's reply to a call it doesn't have


def core_version_words(a):
    """The core's version, or its state, in a few words, for a line saying what it lacks."""
    if not a.core_port:
        return "not given: no --core-port"
    st = gale_msg.status(a.core_port)
    if st.get("ok"):
        v = st.get("version")
        if v:
            return "version " + printable(v)
        return "in setup mode; no version in its status" if st.get("setup_needed") else \
            "running; no version in its status"
    err = str(st.get("error", ""))
    return "not running" if "not running" in err else "no reply" if "reply" in err or "Timeout" in err else \
        "error: " + printable(err)[:40]


def not_served(r):
    """True when a reply means the core lacks the call (or there is no core to ask)."""
    err = str(r.get("error", "")).strip().lower()
    return err.startswith(UNKNOWN_CALL) or err.startswith(("message core", "no message core", "no reply"))


# The core's guide calls (its docs/api.md, Guide; docs/guide.md): guide_help {screen, type}
# for ?, guide_start for the walkthrough, guide_page_get/put/reset to edit a written page.
# Every page comes with `lines`, laid out by the core for 80x25. These are the only places
# gale-term names them.
GUIDE_HELP, GUIDE_START = "guide_help", "guide_start"
GUIDE_PAGE_PUT, GUIDE_PAGE_RESET = "guide_page_put", "guide_page_reset"
MAX_GUIDE_PAGE = 16 * 1024
# gale-term's screen ids that the core names otherwise (docs/guide.md: MSG-*, BBS-*, MAIN,
# FORM-<id>, TYPE-<id>). Every other id goes as it is; the core answers MAIN, found false.
CORE_SCREEN = {"main": "MAIN", "first-run": "FORM-SETUP"}


def core_screen_id(a, sid):
    if sid == "forms.form" and form_id(a):
        return "FORM-" + form_id(a)
    return CORE_SCREEN.get(sid, sid)


def page_lines(page):
    lines = page.get("lines") if isinstance(page, dict) else None
    if not isinstance(lines, list):
        lines = str((page or {}).get("text") or "").split("\n")
    return [printable(str(ln).rstrip("\r")) for ln in lines]


def core_guide(a, topic, key=None):
    """One page of the guide. topic: "screen" (key: the core's screen id), "start" (the
    walkthrough), "form" (key: a form id) or "type" (key: a template id). Returns {"ok":
    True, "id", "title", "lines", "found", "kind"}, {"ok": False, "served": False} (no core,
    or a core without the guide), or {"ok": False, "served": True, "error"}."""
    if topic == "start":
        r = gale_msg.request(a.core_port, {"cmd": GUIDE_START})
    elif topic == "type":
        r = gale_msg.request(a.core_port, {"cmd": GUIDE_HELP, "screen": "MSG-COMPOSE", "type": key})
    else:
        r = gale_msg.request(a.core_port, {"cmd": GUIDE_HELP, "screen": "FORM-" + key if topic == "form" else key})
    if not r.get("ok"):
        if not a.core_port or not_served(r):
            return {"ok": False, "served": False}
        return {"ok": False, "served": True, "error": printable(r.get("error", "no reply"))}
    page = r.get("type") if topic == "type" and isinstance(r.get("type"), dict) else r.get("page") or {}
    lines = page_lines(page)
    found = r.get("found") is not False if topic != "type" else isinstance(r.get("type"), dict)
    if topic == "start":  # the steps, ticked from what the station holds, after the START page
        steps = [s for s in r.get("steps") or [] if isinstance(s, dict)]
        lines += ["", f"{printable(r.get('done', '?'))} of {printable(r.get('of', len(steps)))} done"]
        for s in steps:
            lines.append(f"  [{'x' if s.get('done') else ' '}] {printable(s.get('n', ''))} "
                         f"{printable(s.get('title', ''))}  ({printable(s.get('screen', ''))})")
        if r.get("next_title"):
            lines.append(f"next: {printable(r['next_title'])} ({printable(r.get('next_screen', ''))})")
    return {"ok": True, "id": printable(page.get("id", key or "")), "title": printable(page.get("title", "")),
            "kind": printable(page.get("kind", "")), "found": found, "asked": printable(r.get("asked") or key or ""),
            "lines": lines, "training": r.get("training") is True}


def guide_topics(a, sid):
    """[(label, topic, key)] the guide offers from screen `sid`: this screen, the first-start
    walkthrough, and the form or message type the member is on."""
    cid = core_screen_id(a, sid)
    out = [(f"this screen ({cid})", "screen", cid), ("first start", "start", None)]
    if sid == "forms.list" and a._frm["forms"]:
        fid = a._frm["forms"][max(0, min(a._frm["sel"], len(a._frm["forms"]) - 1))]["id"]
        out.append((f"form {printable(fid)}", "form", fid))
    elif sid == "MSG-COMPOSE" and a._cmp["stage"] == "form" and compose_template(a):
        out.append((f"type {printable(compose_template(a))}", "type", compose_template(a)))
    elif sid == "MSG-COMPOSE" and a._cmp["templates"]:
        tid = a._cmp["templates"][max(0, min(a._cmp["sel"], len(a._cmp["templates"]) - 1))]["id"]
        out.append((f"type {printable(tid)}", "type", tid))
    return out


def guide_open(a):
    """?: the guide, on this screen's help (on the first-start screen: the walkthrough)."""
    sid = screen_id(a)
    topics = guide_topics(a, sid)
    a._guide = {"from": a._view, "sid": sid, "topics": topics, "ti": 1 if sid == "first-run" else 0,
                "page": None, "top": 0, "confirm": None}
    a._view = "guide"
    guide_load(a)


def guide_load(a):
    g = a._guide
    _, topic, key = g["topics"][g["ti"]]
    g["page"], g["top"] = core_guide(a, topic, key), 0
    if not g["page"]["ok"] and not g["page"]["served"]:
        g["page"]["line"] = GUIDE_NOT_SERVED.format(core_version_words(a))


def guide_close(a):
    """Back to the screen the guide was opened from, as it was."""
    a._view = a._guide["from"] if a._guide else "main"
    a._guide = None


def guide_body(a, width):
    """The page as screen lines: the core's, wrapped only if the screen is narrower."""
    p = a._guide["page"]
    if not p["ok"]:
        return wrap(p["line"] if not p["served"] else "guide: " + p["error"], width, 999)
    out = []
    if not p["found"]:
        out += wrap(f"(no guide page for {p['asked']} yet: the core gives its {p['id'] or 'MAIN'} page)", width, 3)
    for ln in p["lines"]:
        out += wrap(ln, width, 999) or [""]
    return out


def guide_room(h):
    return max(1, h - 5)  # header, topics; status line, key line; one row spare


def guide_editable(p):
    """A written page (screen, topic, start) can be edited on the box; FORM- and TYPE- pages
    are made from their template, and the core refuses them."""
    return p["ok"] and p["found"] and p["id"] and not p["id"].startswith(("FORM-", "TYPE-"))


def guide_edit_start(a, ask):
    """E: this page's text from a file on this box (guide_page_put), after a question."""
    g = a._guide
    p = g["page"]
    if not guide_editable(p):
        g["msg"] = "this page is made from its form or template: change those instead"
        return
    path = (ask(f"page file for {p['id']}: ", 200) or "").strip()
    if not path:
        return
    try:
        with open(path, "rb") as fh:
            raw = fh.read(MAX_GUIDE_PAGE + 1)
    except OSError as e:
        g["msg"] = f"not read: {type(e).__name__}"
        return
    if len(raw) > MAX_GUIDE_PAGE:
        g["msg"] = f"not taken: a page is at most {MAX_GUIDE_PAGE // 1024} KB"
        return
    text = raw.decode("utf-8", "replace")
    flush_keys()
    g["confirm"] = {"kind": "put", "id": p["id"], "text": text, "title": f"Change guide page {p['id']}",
                    "lines": [f"Guide page {p['id']} gets the text in {printable(path)} "
                              f"({len(text.splitlines())} lines). It is used at once on this box."]
                    + ["  " + printable(ln) for ln in text.splitlines()[:6]],
                    "question": "Change it?"}


def guide_reset_start(a):
    """R: the page back as built (guide_page_reset), after a question."""
    g = a._guide
    p = g["page"]
    if not guide_editable(p):
        g["msg"] = "this page is made from its form or template: nothing to put back"
        return
    flush_keys()
    g["confirm"] = {"kind": "reset", "id": p["id"], "title": f"Put back guide page {p['id']}",
                    "lines": [f"Guide page {p['id']} goes back to the built-in text, if it was changed here."],
                    "question": "Put it back?"}


def guide_answer(a, k):
    g = a._guide
    c, g["confirm"] = g["confirm"], None
    if k not in (ord("y"), ord("Y")):
        g["msg"] = "not changed (No)"
        return
    if c["kind"] == "put":
        r = gale_msg.request(a.core_port, {"cmd": GUIDE_PAGE_PUT, "text": c["text"]})
    else:
        r = gale_msg.request(a.core_port, {"cmd": GUIDE_PAGE_RESET, "id": c["id"]})
    g["msg"] = (f"page {c['id']}: {printable(r.get('result') or ('put back' if r.get('reset') else 'done'))}"
                if r.get("ok") else f"not changed: {printable(r.get('error', 'no reply'))}")
    guide_load(a)


def guide_key(a, k, ask=None):
    """A key in the guide. Esc or ? goes back to the screen it came from."""
    g = a._guide
    if g.get("confirm"):
        guide_answer(a, k)
        return True
    g["msg"] = ""
    n = len(guide_body(a, g.get("iw", 78)))
    room = guide_room(g.get("h", 25))
    if k in DOWN_KEYS:
        g["top"] = min(max(0, n - room), g["top"] + 1)
    elif k in UP_KEYS:
        g["top"] = max(0, g["top"] - 1)
    elif k in (ord(" "), curses.KEY_NPAGE):
        g["top"] = min(max(0, n - room), g["top"] + room)
    elif k in (ord("b"), curses.KEY_PPAGE):
        g["top"] = max(0, g["top"] - room)
    elif k == 9 and (g["page"]["ok"] or g["page"]["served"]):  # Tab: the next topic
        g["ti"] = (g["ti"] + 1) % len(g["topics"])
        guide_load(a)
    elif k == ord("E") and ask is not None:
        guide_edit_start(a, ask)
    elif k == ord("R"):
        guide_reset_start(a)
    elif k in BACK_KEYS or k == GUIDE_KEY:
        guide_close(a)
    return True


def guide_keys(a):
    g = a._guide
    if g.get("confirm"):
        ks = [("y", "yes"), ("any other key", "No")]
    else:
        ks = [("Esc", "back"), ("j/k", "line"), ("Space/b", "page")]
        if g["page"]["ok"] or g["page"]["served"]:
            ks.append(("Tab", "topic"))
        if guide_editable(g["page"]):
            ks += [("E", "edit"), ("R", "put back")]
        ks.append(("q", "main"))
    out = []
    for k, t in ks:
        out += [(k, "key"), (f" {t}  ", "dim")]
    return out


def draw_guide(a, m, w, h):
    g = a._guide
    c = Canvas(w, h)
    c.put(0, 0, " " * w, "header")
    c.put(0, 1, "GALE-TERM", "brand")
    c.put(0, 12, "Guide", "header_key")
    p = g["page"]
    if p["ok"] and p["title"]:
        c.put(0, 18, p["title"], "header_dim", max(1, w - 19))
    iw = w - 2
    g["iw"], g["h"] = iw, h
    if p["ok"] or p["served"]:
        segs, x = [], 1
        for i, (label, _, _) in enumerate(g["topics"]):
            t = f"[{label}]" if i == g["ti"] else label
            segs += [(t, "accent" if i == g["ti"] else "dim"), ("  ", "dim")]
            x += len(t) + 2
        c.segs(1, 1, segs, iw)
    body = guide_body(a, iw)
    room = guide_room(h)
    top = max(0, min(g["top"], max(0, len(body) - room)))
    for i, ln in enumerate(body[top:top + room]):
        c.put(2 + i, 1, ln, "normal" if p["ok"] else "error" if p["served"] else "calling", iw)
    if g.get("msg"):
        c.put(h - 2, 1, g["msg"], "accent", iw)
    elif p["ok"] and len(body) > room:
        c.put(h - 2, 1, f"lines {top + 1}-{min(len(body), top + room)} of {len(body)}", "dim", iw)
    if g.get("confirm"):
        draw_confirm(c, g["confirm"], w, max(1, h - 6))
    put_key_rows(c, key_line_rows(guide_keys(a), iw), iw)
    return c


# ---- colour ---------------------------------------------------------------------------
# The concept's palette (CSS variables) and the console colour each style takes.

HEX = {"bg": "0a0f0c", "panel": "141c16", "text": "a0c0a5", "bright": "c5e5ca", "dim": "5a7a60",
       "border": "2a3a2e", "accent": "00dc8c", "idle": "6a8a70", "calling": "f0c040", "linked": "40d080",
       "incoming": "f08040", "error": "e05050", "white": "e8f5ea"}

# style: (foreground, background, 8-colour foreground, attribute without colour)
STYLES = {
    "normal": ("text", "bg", "green", 0),
    "bright": ("bright", "bg", "green+", "bold"),
    "dim": ("dim", "bg", "green", 0),
    "title": ("dim", "bg", "green", "bold"),
    "border": ("border", "bg", "green", 0),
    "accent": ("accent", "bg", "green+", "bold"),
    "key": ("accent", "bg", "green+", "bold"),
    "inactive": ("dim", "bg", "green", "dim"),
    "idle": ("idle", "bg", "green", 0),
    "scanning": ("accent", "bg", "green+", "bold"),
    "calling": ("calling", "bg", "yellow+", "bold"),
    "linked": ("linked", "bg", "green+", "bold"),
    "incoming": ("incoming", "bg", "yellow+", "reverse"),
    "error": ("error", "bg", "red+", "reverse"),
    "header": ("text", "panel", "green", 0),
    "header_dim": ("dim", "panel", "green", 0),
    "header_key": ("text", "panel", "green", "bold"),
    "brand": ("white", "panel", "white+", "bold"),
    "selected": ("bg", "accent", "green+", "reverse"),  # a list's selected row, inverse (the spec)
}


def xterm_rgb(i):
    if i < 232:
        i -= 16
        lv = (0, 95, 135, 175, 215, 255)
        return lv[i // 36], lv[i // 6 % 6], lv[i % 6]
    g = 8 + 10 * (i - 232)
    return g, g, g


def nearest_256(hexrgb):
    """The xterm-256 colour (16-255: the fixed cube and greys, not the terminal's own
    first 16) nearest to #hexrgb."""
    r, g, b = (int(hexrgb[i:i + 2], 16) for i in (0, 2, 4))
    return min(range(16, 256), key=lambda i: sum((p - q) ** 2 for p, q in zip(xterm_rgb(i), (r, g, b))))


EIGHT = {"black": 0, "red": 1, "green": 2, "yellow": 3, "blue": 4, "magenta": 5, "cyan": 6, "white": 7}


def palette_plan(ncolors, npairs):
    """How each style is drawn: {"mode": "256"|"8"|"mono", "styles": {style: (fg, bg, bold)}}.
    fg/bg are colour numbers (None in mono). 256 colours: the nearest xterm colour;
    8 (or 16): green, yellow, red on black, bright by bold; fewer colours or too few
    pairs for every style: attributes only."""
    need = len(STYLES) + 1
    if ncolors >= 256 and npairs >= need:
        return {"mode": "256", "styles": {k: (nearest_256(HEX[f]), nearest_256(HEX[b]), 0)
                                          for k, (f, b, _, _) in STYLES.items()}}
    if ncolors >= 8 and npairs >= need:
        return {"mode": "8", "styles": {k: (EIGHT[e.rstrip("+")], 0, e.endswith("+"))
                                        for k, (_, _, e, _) in STYLES.items()}}
    return {"mode": "mono", "styles": {k: (None, None, False) for k in STYLES}}


def curses_attrs(plan):
    """{style: curses attribute}; pairs are made here (curses must be started)."""
    out = {}
    named = {"bold": curses.A_BOLD, "reverse": curses.A_REVERSE, "dim": curses.A_DIM, 0: 0}
    for i, (k, (fg, bg, bold)) in enumerate(plan["styles"].items(), start=1):
        if plan["mode"] == "mono":
            out[k] = named[STYLES[k][3]]
            continue
        curses.init_pair(i, fg, bg)
        out[k] = curses.color_pair(i) | (curses.A_BOLD if bold else 0)
        if plan["mode"] == "8" and k in ("incoming", "error"):
            out[k] |= curses.A_REVERSE if k == "incoming" else 0
    return out


ACS = {"─": "ACS_HLINE", "│": "ACS_VLINE", "┌": "ACS_ULCORNER", "┐": "ACS_URCORNER", "└": "ACS_LLCORNER",
       "┘": "ACS_LRCORNER"}


def paint(scr, canvas, attrs, prev=None):
    """Draw the rows of `canvas` that differ from `prev` (the canvas last drawn, of the
    same size), or every row. Unchanged rows cost one list comparison."""
    for y in range(canvas.h):
        if prev is not None and prev.cells[y] == canvas.cells[y]:
            continue
        for x, text, st in canvas.runs(y):
            at = attrs.get(st, 0)
            try:
                if st == "border":
                    for i, ch in enumerate(text):
                        scr.addch(y, x + i, getattr(curses, ACS[ch]) if ch in ACS else ord(ch), at)
                else:
                    scr.addstr(y, x, text, at)
            except curses.error:
                pass  # the bottom-right cell: curses cannot move past it


# ---- keys -----------------------------------------------------------------------------

def cursor(n):
    """Show (1) or hide (0) the cursor where the terminal can (vt100 cannot)."""
    try:
        curses.curs_set(n)
    except curses.error:
        pass


def prompt(scr, text, interval_ms, maxlen=80):
    """Read one line on the bottom row, at most maxlen characters and the row's width;
    empty input (or Esc) cancels."""
    h, w = scr.getmaxyx()
    scr.timeout(-1)
    curses.echo()
    cursor(1)
    try:
        scr.move(h - 1, 0)
        scr.clrtoeol()
        scr.addnstr(h - 1, 0, text, max(1, w - 1))
        raw = scr.getstr(h - 1, min(len(text), w - 2), max(1, min(maxlen, w - 1 - len(text))))
    except curses.error:
        raw = b""
    finally:
        curses.noecho()
        cursor(0)
        scr.timeout(interval_ms)
    s = raw.decode("ascii", "replace")
    return "" if "\x1b" in s else s.strip()


def prompt_y(scr, text, interval_ms, timeout_s):
    """A y/N question on the bottom row, answered by one key: "y" only for a y pressed alone on
    the keyboard after the question shows. Any other key, Esc, a y with more input behind it
    (a paste, or keys typed ahead) or no key within timeout_s is No ("")."""
    h, w = scr.getmaxyx()
    flush_keys()
    try:
        scr.move(h - 1, 0)
        scr.clrtoeol()
        scr.addnstr(h - 1, 0, text, max(1, w - 1))
        scr.refresh()
    except curses.error:
        pass
    scr.timeout(max(1, int(timeout_s * 1000)))
    try:
        k = scr.getch()
    except curses.error:
        k = -1
    finally:
        scr.timeout(interval_ms)
    if k not in (ord("y"), ord("Y")):
        return ""
    return "" if burst_follows(scr, interval_ms) else "y"


def prompt_secret(scr, text, interval_ms, maxlen=80):
    """Read one secret line on the bottom row with the echo off: each character shows as
    *, Backspace takes one back, Enter ends, Esc cancels (empty). Returned exactly as
    typed: spaces and characters outside ASCII kept, nothing stripped. The value is drawn
    nowhere and returned only to the caller."""
    h, w = scr.getmaxyx()
    scr.timeout(-1)
    try:
        curses.noecho()
    except curses.error:
        pass
    cursor(1)
    flush_keys()
    got = []
    try:
        scr.move(h - 1, 0)
        scr.clrtoeol()
        scr.addnstr(h - 1, 0, text, max(1, w - 1))
        while True:
            ch = scr.get_wch()
            if ch in ("\n", "\r", curses.KEY_ENTER):
                break
            if ch == "\x1b":
                got = []
                break
            if ch in (curses.KEY_BACKSPACE, "\x7f", "\b"):
                if got:
                    got.pop()
            elif isinstance(ch, str) and ch.isprintable() and len(got) < maxlen:
                got.append(ch)
            x = min(len(text), w - 2)
            scr.move(h - 1, x)
            scr.clrtoeol()
            scr.addnstr(h - 1, x, "*" * len(got), max(1, w - 1 - x))
    except curses.error:
        got = []
    finally:
        scr.move(h - 1, 0)
        scr.clrtoeol()
        cursor(0)
        scr.timeout(interval_ms)
    return "".join(got)


def order(a, kind, text):
    """Send an order typed for `kind`; the reply shows on the status line."""
    method, args = gale_ctl.parse_input(kind, text, a._shown_window)
    if method is None:
        a._msg = args or ""
        return
    r = getattr(a._ctl, method)(*args)
    a._msg = ("ok: " + str(r.get("order", ""))) if r.get("ok") else ("refused: " + str(r.get("error", "")))


VIEW_KEYS = {ord("O"): "settings", ord("v"): "captures", ord("i"): "details", ord("t"): "send", ord("w"): "voice"}
# Moved for the screen spec's main-screen map (m p o c s a r b g u, and ? the guide):
# Help ? -> F1, Settings o -> O (F2 too), play a capture a -> A, stop s -> S, and the scanner
# orders release r -> R, record c -> C, plan p -> P. h and H (hold) stay.
MOVED_KEYS = (("?", "F1", "Help"), ("o", "O", "Settings"), ("a", "A", "play a capture"), ("s", "S", "stop playing"),
              ("r", "R", "release the hold"), ("c", "C", "record a channel"), ("p", "P", "switch plan"))


def question_pending(a):
    """True while a yes/No question is on screen: every key but y answers it No."""
    return bool(a._frm["confirm"] or a._cmp["confirm"] or a._train_confirm or a._mm["confirm"]
                or (a._guide or {}).get("confirm"))


def key(a, scr, k):
    """One key press. Returns False to quit."""
    a._hover = ""
    if a.data_error:  # one screen, no views, no orders
        return k not in (ord("q"), ord("Q"))
    ms = int(a.interval * 1000)
    ask = lambda text, n: prompt(scr, text, ms, n)  # noqa: E731
    ask_secret = lambda text, n: prompt_secret(scr, text, ms, n)  # noqa: E731
    if a._train_confirm:  # the training question: y, or No
        training_answer(a, k)
        return True
    if a._view == "mm" and a._mm["confirm"]:  # a spec screen's question: y, or No (q included)
        mm_key(a, k, ask)
        return True
    if a._view == "guide" and a._guide:
        if a._guide.get("confirm"):  # the page edit's question: y, or No (q included)
            return guide_key(a, k)
        if k in (ord("q"), ord("Q"), F10):  # q or F10: the main screen
            guide_close(a)
            mm_main(a) if a._view == "mm" else None
            a._view = "main" if not a._frm["first_run"] else a._view
            return True
        return guide_key(a, k, ask)
    if k == F10 and not question_pending(a):
        if a._view == "mm":
            mm_main(a)
        elif not a._frm["first_run"]:
            if a._cmp["stage"]:
                compose_close(a)
            a._view = "main"
            a._mm["sid"] = None
        return True
    if k in (ord("q"), ord("Q")):
        if a._view == "mm":
            mm_main(a)
            return True
        if a._view == "send" and a._send_route == "core" and a._cmp["stage"]:  # MSG-COMPOSE: q to main
            if a._cmp["confirm"]:
                return compose_key(a, k, ask, ask_secret) or True
            compose_close(a)
            a._view = "main"
            a._mm["sid"] = None
            return True
        return False
    if k == TRAINING_KEY and a._view == "main" and not question_pending(a):  # main only: MSG-VIEW's T transmits
        training_start(a)
        return True
    if k == GUIDE_KEY and not question_pending(a):  # every screen; a question takes ? as No
        guide_open(a)
        return True
    if a._frm["first_run"] or (a._view == "forms" and a._frm["stage"]):
        if not forms_key(a, k, ask, ask_secret):
            a._view = "main"
        return True
    if a._view == "mm" and a._mm["sid"]:
        mm_key(a, k, ask)
        return True
    if k == ord("f") and a.core_port and a._view == "main":
        forms_open(a)
        return True
    fkeys = {getattr(curses, "KEY_F1", -2): "help", getattr(curses, "KEY_F2", -3): "settings"}
    want = VIEW_KEYS.get(k) or fkeys.get(k)
    if a._view == "send" and a._send_route == "core" and a._cmp["stage"]:  # MSG-COMPOSE takes every key first:
        return compose_key(a, k, ask, ask_secret) or True  # no view key (w v t i O F1 F2) switches from under it
    if a._view == "main" and k in MM_MAIN_KEYS:
        mm_open(a, MM_MAIN_KEYS[k])
        return True
    if a._view == "main" and k == TUNER_KEY:
        mm_open(a, TUNER_SID)
        return True
    if a._view == "main" and k == ord("c"):
        compose_new(a)
        return True
    if want:
        a._view = "main" if a._view == want else want
        return True
    if k in (27, curses.KEY_BACKSPACE, ord("m")):
        a._view = "main"
        return True
    if a._view == "send":
        core = a._send_route == "core"
        if k == ord("c") and a.core_port:
            a._send_route, a._send_msg = ("file" if core else "core"), ""
        elif k == ord("n") and core:
            compose_open(a)
        elif core and ord("1") <= k < ord("1") + len(CORE_PRECS):
            a._core_prec = CORE_PRECS[k - ord("1")]
        elif not core and ord("1") <= k < ord("1") + len(gale_ctl.TX_MODES):
            a._send_mode = gale_ctl.TX_MODES[k - ord("1")]
        elif k == ord("k") and not core and key6a_visible(a):
            key6a_start(a, lambda text: prompt_y(scr, text, ms, KEY6A_ASK_S))
        elif k in (10, 13, curses.KEY_ENTER) and core:
            send_core(a, lambda: prompt(scr, "to STATION: ", ms, 16),
                      lambda: prompt(scr, f"message ({gale_msg.PRECS[a._core_prec]}): ", ms, gale_ctl.TX_MAX_CHARS),
                      lambda text: prompt(scr, text, ms, 1))
        elif k in (10, 13, curses.KEY_ENTER):
            send_start(a, lambda: prompt(scr, f"message ({a._send_mode}): ", ms, gale_ctl.TX_MAX_CHARS),
                       lambda text: prompt(scr, text, ms, 1))
        return True
    if a._view == "voice":
        return voice_key(a, k) or True
    if k in (ord("j"), curses.KEY_DOWN, ord("k"), curses.KEY_UP) and a._caps:
        down = k in (ord("j"), curses.KEY_DOWN)
        a._sel = max(0, min(len(a._caps) - 1, a._sel + (1 if down else -1)))
        a._sel_wav = a._caps[a._sel]["wav"]
    elif k == ord("A") and a._sel_wav:
        stop_play(a)  # plays the file picked on screen, wherever the list has moved it
        a._player, err = gale_ctl.play(a._sel_wav, a.audio_device)
        a._play_msg = err or f"playing {gale_ctl.capture_name(os.path.basename(a._sel_wav)[:-4])}"
        a._msg = a._play_msg
    elif k == ord("S"):
        stop_play(a)
        a._play_msg = a._msg = "stopped"
    elif not a.control:
        return True
    elif k == ord("h"):
        order(a, "hold", "")
    elif k == ord("H"):
        order(a, "hold", prompt(scr, "hold WINDOW [SECONDS]: ", ms))
    elif k == ord("R"):
        r = a._ctl.release()
        a._msg = "ok: release" if r.get("ok") else "refused: " + str(r.get("error", ""))
    elif k == ord("C"):
        order(a, "record", prompt(scr, "record CHANNEL(kHz or label) SECONDS: ", ms))
    elif k == ord("P"):
        order(a, "plan", prompt(scr, "plan NAME: ", ms))
    return True


def send_start(a, ask, confirm=None):
    """Enter on the Send screen: ask for the text (ask() returns it), add the test prefix
    (gale_ctl.prefixed_text), show the final text and ask y (confirm(question) returns
    the answer; None asks nothing), then start gale-tx. The message is an item of
    --service (send_service), tagged with it when queued (send_poll). A text naming the station's
    own calls, channel names or net names of another service that keeps its names private
    (private_ask) needs a keyboard y to its own question first; with no confirm it is not
    written."""
    tx, txwhy = send_service(a)
    if a._send_job:
        a._send_msg, a._send_err = "gale-tx is still writing the last message", True
    elif training_now(a):
        a._send_msg, a._send_err = "not written: " + TRAINING_REFUSED, True
    elif tx is None:
        a._send_msg, a._send_err = "not written: " + txwhy, True
    elif not gale_ctl.gale_tx_found(a.gale_tx):
        a._send_msg, a._send_err = f"gale-tx not found ({a.gale_tx})", True
    else:
        text = ask()
        if not text:
            return
        text, why = gale_ctl.prefixed_text(text)
        if why:
            a._send_msg, a._send_err = why, True
        elif (private_why := private_ask(a, tx, text, confirm)) is not None:
            a._send_msg, a._send_err = "not written: " + private_why, True
        elif confirm is not None and (flush_keys() or confirm(f"write {a._send_mode} \"{text}\"? y/N: ")
                                      or "").strip().lower() != "y":
            a._send_msg, a._send_err = "not written", False
        else:
            a._send_job, err = gale_ctl.start_send(a.gale_tx, a.tx_dir, text, a._send_mode)
            if a._send_job:
                a._send_job["service"] = tx
            a._send_msg, a._send_err = (err, True) if err else (f"gale-tx writing {a._send_mode}: {text}", False)
    a._msg = a._send_msg


# ---- private names (Network; the tables' messages.names_private, docs/services.md) ----------
# A send of service S is checked against the station's own names of every other service P whose
# table keeps its names private; a match needs a keyboard y before it sends. docs/gale-term.md,
# Send, "Private names", says where P's names come from. Nothing here is shown but the name the
# operator typed, and no service's name is in this code.

PRIVATE_NAME_MIN = 2  # a one-character name would match everything


def plan_names(path, service, all_labels):
    """Channel labels of service in one plan file: its chan lines that name service, and with
    all_labels the record/voice HZ:LABEL labels too."""
    out = set()
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                p = line.split("#", 1)[0].split()
                if len(p) >= 4 and p[0] == "chan" and p[3].lower() == service:
                    out.add(p[2])
                elif all_labels and len(p) >= 2 and p[0] in ("record", "voice"):
                    out.update(t.partition(":")[2] for t in p[1:] if ":" in t)
    except OSError:
        pass
    return out


def plan_service(path):
    """The service a plan names for itself: its one "service NAME" line (a "world NAME" line
    is read as it for one release); None with none, or with two that differ."""
    said = set()
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                p = line.split("#", 1)[0].split()
                if len(p) == 2 and p[0] in ("service", "world"):
                    said.add(p[1].lower())
    except OSError:
        return None
    return said.pop() if len(said) == 1 else None


def schedule_service(a):
    """The one service whose receive.scan_plan is a net schedule (.txt), or None: its nets are
    the station's net plans that name no service, and the core's nets."""
    tables_loaded(a)
    found = [n for n in services.names() if services.get(n)["receive"]["scan_plan"].endswith(".txt")]
    return found[0] if len(found) == 1 else None


def private_services(a, service):
    """The services other than service whose tables keep their names private."""
    tables_loaded(a)
    return [n for n in services.names() if n != service and services.get(n)["messages"]["names_private"]]


def display(name):
    try:
        return str(services.get(name)["display_name"])
    except services.ServiceError:
        return str(name)


def private_names(a, service):
    """{NAME: what it is}: this station's own calls, channel names and net names in service."""
    tables_loaded(a)
    table = services.get(service)
    out = {}

    def add(n, kind):
        n = str(n or "").strip().upper()
        if len(n) >= PRIVATE_NAME_MIN and not NOT_PRINTABLE.search(n):
            out.setdefault(n, kind)
    idf = table["keying"]["identity_file"]
    own = not idf  # with no identity file, the service keys with the station's own address
    for addr in load_addresses(os.path.join(a.dir, idf) if idf else a.own)[0]:
        add(addr, "call")
    is_schedule = schedule_service(a) == service
    nets = os.path.join(a.dir, "net_plans")
    try:
        files = sorted(e.path for e in os.scandir(nets) if e.is_file() and not e.name.startswith("."))
    except OSError:
        files = []
    for f in files:
        said = plan_service(f)
        if said == service or (said is None and is_schedule):
            add(os.path.splitext(os.path.basename(f))[0], "net name")
            for lab in plan_names(f, service, True):
                add(lab, "channel name")
    if a.plan:
        for lab in plan_names(a.plan, service, plan_service(a.plan) == service):
            add(lab, "channel name")
    st = a._status if isinstance(getattr(a, "_status", None), dict) else {}
    labs = st.get("channel_labels")
    svcs = st.get("channel_services") if isinstance(st.get("channel_services"), list) else st.get("channel_worlds")
    if isinstance(labs, list) and isinstance(svcs, list):
        for lab, w in zip(labs, svcs):
            if isinstance(lab, str) and str(w).lower() == service:
                add(lab, "channel name")
    if a.core_port and (own or is_schedule):
        cs = gale_msg.status(a.core_port)
        if cs.get("ok"):
            if own:
                add(cs.get("station"), "call")
            if is_schedule:
                add(cs.get("net"), "net name")
                if isinstance(cs.get("next_net"), dict):
                    add(cs["next_net"].get("name"), "net name")
    return out


def name_matches(text, names):
    """[(what, NAME)] for every name that text holds as a whole word (letters and digits
    either side do not count as a boundary), in name order."""
    up = str(text).upper()
    return [(kind, n) for n, kind in sorted(names.items())
            if re.search(r"(?<![A-Z0-9])" + re.escape(n) + r"(?![A-Z0-9])", up)]


def match_text(hits):
    if not hits:
        return "names"
    kind, n = hits[0]
    return f"{kind} {n}" + (f" (+{len(hits) - 1} more)" if len(hits) > 1 else "")


def private_ask(a, service, text, confirm):
    """None when text of service may go on: no other service's private name in it, or a keyboard
    y to each question that names a match; else why not. With no confirm, a match is never sent."""
    for p in private_services(a, service):
        hits = name_matches(text, private_names(a, p))
        if not hits:
            continue
        why = f"it names this station's {display(p)} {match_text(hits)}"
        if confirm is None:
            return why
        flush_keys()
        ans = confirm(f"{display(service)} send names this station's {display(p)} {match_text(hits)}: "
                      "send anyway? y/N: ") or ""
        if ans.strip().lower() != "y":
            return why
    return None


def tag_service(base, service):
    """Write service into BASE.json, the queued record gale_ctl.poll_send just wrote (and
    world, the same value, for one release); None, or why not. A record that can't be tagged
    is removed, so it is never keyed (newest_queued reads only a record beside its WAV)."""
    path = base + ".json"
    d, _, err = read_json(path)
    if d is not None:
        d["service"] = d["world"] = service
        tmp = os.path.join(os.path.dirname(base), "." + os.path.basename(base) + ".json.tmp")
        try:
            with open(tmp, "w") as f:
                f.write(json.dumps(d) + "\n")
            os.replace(tmp, path)
            return None
        except OSError as e:
            err = type(e).__name__
    try:
        os.remove(path)
    except OSError:
        pass
    return f"its record could not be tagged with its service ({err}): removed, not keyable"


def send_core(a, ask_to, ask_text, confirm=None):
    """Enter on the Send screen's core route: the station, then the text, checked as
    gale_msg.parse_send checks them; then, only on the gale-tx or loopback route, one
    question (confirm(question) returns the answer; y alone sends, and no confirm sends
    nothing); then the route again, and one send to the core with the picked precedence."""
    if not a.core_port:
        return
    to = (ask_to() or "").strip().upper()
    if not to:
        return
    text = ask_text()
    if not text:
        return
    why = gale_ctl.check_text(text)
    if why is None:
        to, prec, body, why = gale_msg.parse_send(f"{to} {a._core_prec} {text}")
    ok, modem = (False, "") if why else burst_route(a)
    if why:
        a._send_msg, a._send_err = "not sent: " + why, True
    elif not ok:
        a._send_msg, a._send_err = "not sent: " + modem, True
    elif (confirm(f"queue {gale_msg.PRECS[prec]} to {to} on the core's outbox as WAV, not keyed? y/N: ") if confirm is not None and
          not flush_keys() else "").strip().lower() != "y":
        a._send_msg, a._send_err = "not queued (No): nothing was sent", False
    elif burst_route(a) != (True, modem):
        a._send_msg, a._send_err = "not queued: the core's route changed since the question", True
    else:
        r = gale_msg.send(a.core_port, to, prec, body)
        a._send_msg, a._send_err = ((f"core queued {r.get('id', '')} to {to} ({gale_msg.PRECS[prec]})", False)
                                    if r.get("ok") else ("core refused: " + str(r.get("error", "")), True))
    a._msg = a._send_msg


def send_poll(a):
    """Finish a gale-tx run when it has exited; its result goes on the status line."""
    if not a._send_job:
        return
    r = gale_ctl.poll_send(a._send_job)
    if r is None:
        return
    job, a._send_job = a._send_job, None
    ok, a._send_msg = r
    if ok and job.get("service"):
        why = tag_service(job["base"], job["service"])
        ok, a._send_msg = (False, f"{os.path.basename(job['base'])}.wav: {why}") if why else (ok, a._send_msg)
    a._send_err = not ok
    a._msg = a._send_msg


def stop_send(a):
    """Quitting while gale-tx runs: stop it; it leaves no file (gale_ctl.poll_send)."""
    if a._send_job:
        a._send_job["proc"].kill()
        gale_ctl.poll_send(a._send_job, timeout_s=0)
        a._send_job = None


# ---- stage 6a: key the newest queued WAV into the dummy load, through gale-key -----------------
# gale-key (tools/gale_key.py, gale-key.service) is the station's one keying service and holds every
# keying guard (docs/gale-tx.md, "gale-key"). gale-term never keys and never runs gale-key as a
# keyer. k is a bench key into the dummy load. While its y question shows, k asks the service to
# prepare the send, and the question carries the service's summary. Only the operator's keyboard
# y sends the key, with the service's one-shot token. Any other key, Esc, or no answer within
# KEY6A_ASK_S is No, and the token is dropped unsent. Every refusal shows the service's own reason.
# When the service does not answer, k is hidden: "gale-key not answering". Nothing else keys.
# Whether k shows, and whether the station is ready for a bench key, come from the service's
# status over its socket. The station user cannot read gale-key's state directory, so the service
# is the only truthful source. Unkey goes to the service's unkey socket, which cuts a key in
# progress. Only when that socket does not answer does gale-term run `gale-key --unkey`, the
# documented fallback (CAT 88 with no service).

KEY6A_STOP_S = 5.0
KEY6A_UNKEY_S = 15.0
KEY6A_ASK_S = 60.0         # the y question's timeout: no answer is No, well inside the token's 120 s
KEY6A_PREPARE_S = 30.0     # the service runs every gate before it answers prepare
KEY6A_KEY_S = gale_key.MAX_KEY_CAP_S + 60  # the key's reply comes when the key has ended
KEY6A_STATUS_S = 2.0       # the service's status is asked at most this often
KEY6A_STATUS_TIMEOUT_S = 0.5
KEY6A_WARN = "6a: RADIO MAY BE KEYED"
KEY6A_NOT_ANSWERING = "gale-key not answering"
KEY6A_NO_SERVICE = "the gale-key service did not answer: not keyed (nothing else keys)"
KEY6A_NO_CHANNEL = "the radio's channel is not known to the station (not set since the core started)"
KEY6A_NO_CORE = "the radio's channel is not known: no message core (--core-port) to ask"


def key6a_sockets(a):
    """(key socket, unkey socket): --key-socket and --unkey-socket, else the host file's, else
    gale-key's defaults."""
    ks, us = a.key_socket, a.unkey_socket
    if not (ks and us):
        try:
            hc = gale_key.HostConf(gale_key.HOST_CONF)
            hs, hu = hc.socket, hc.unkey_socket
        except gale_key.Refused:
            hs, hu = gale_key.DEFAULT_SOCKET, gale_key.DEFAULT_UNKEY_SOCKET
        ks, us = ks or hs, us or hu
    return ks, us


def svc_ask(path, req, timeout):
    """One request to the gale-key service: (reply or None, sent). sent is False when the request
    never reached it (no socket, nothing listening): then nothing was keyed by it."""
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(timeout)
    sent = False
    try:
        s.connect(path)
        s.sendall(json.dumps(req).encode() + b"\n")
        sent = True
        buf = b""
        while b"\n" not in buf and len(buf) < (1 << 20):
            d = s.recv(65536)
            if not d:
                break
            buf += d
        rep = json.loads(buf.split(b"\n", 1)[0].decode("utf-8")) if b"\n" in buf else None
        return (rep if isinstance(rep, dict) else None), sent
    except (OSError, ValueError, UnicodeDecodeError):
        return None, sent
    finally:
        s.close()


def key6a_status(a, fresh=False):
    """The service's status reply, or None when it does not answer. Asked at most every
    KEY6A_STATUS_S. Not asked while a key runs: the service answers one request at a time."""
    c = a._key_status
    if a._key_job and c["t"] is not None:
        return c["rep"]
    now = time.monotonic()
    if fresh or c["t"] is None or now - c["t"] >= KEY6A_STATUS_S:
        rep, _ = svc_ask(key6a_sockets(a)[0], {"cmd": "status"}, KEY6A_STATUS_TIMEOUT_S)
        c["t"], c["rep"] = now, (rep if rep and rep.get("ok") else None)
    return c["rep"]


def key6a_bench_why(st):
    """Why the service's status says a bench key would be refused, from the fields that gate one
    (docs/gale-tx.md, "Guards"); [] when none does. The on-air markers (bench_confirmed,
    on_air_enabled) do not gate a bench key and are left out. The dummy-load interlock is not in
    the status of an older service: gale-key checks it at prepare, and its refusal shows then.
    A service whose status carries interlock.dummy_load (ok, why; the 1 h expiry included)
    has it judged here too."""
    why = []
    il = key6a_interlock(st)
    if il is not None and il.get("ok") is not True:
        why.append("dummy load: " + printable(str(il.get("why") or "not confirmed"))[:100])
    if st.get("ptt_port") != "held":
        why.append(printable(str(st.get("ptt_port_why") or "the PTT port is not held")))
    if st.get("keying"):
        why.append(printable(str(st["keying"])))
        return why
    if st.get("emcon") is None:
        why.append("the core does not answer: EMCON cannot be checked")
    elif st.get("emcon") is not False:
        why.append("EMCON is on")
    cap = st.get("cap") if isinstance(st.get("cap"), dict) else {}
    if isinstance(cap.get("used"), int) and isinstance(cap.get("per_hour"), int) and cap["used"] >= cap["per_hour"]:
        why.append("the hourly key cap is reached")
    if st.get("id_call_set") is not True:
        why.append("no ID call: listen only")
    return why


def key6a_interlock(st):
    """The service status's interlock.dummy_load ({ok, why}), or None from an older service
    whose status has no interlock field."""
    il = st.get("interlock") if isinstance(st, dict) else None
    dl = il.get("dummy_load") if isinstance(il, dict) else None
    return dl if isinstance(dl, dict) else None


def key6a_channel(a, fresh=False, service=None):
    """(label, None) for the channel the transmitting radio is on, as the station reports it, or
    (None, why): the core status's radio_channel ({label, service, since, source}, the station
    controller's report). The label only, never a frequency, never typed. A null or missing
    label refuses, and so, when service is given, does a channel of another service. Asked at
    most every KEY6A_STATUS_S."""
    c = a._key_chan
    now = time.monotonic()
    if fresh or c["t"] is None or now - c["t"] >= KEY6A_STATUS_S:
        c["t"], c["v"] = now, key6a_channel_now(a)
    label, why, *rest = c["v"]
    if label is not None and service is not None:
        cs = rest[0] if rest else None
        if cs != service:
            return None, (f"the radio's channel is a {printable(str(cs or 'no service'))[:16]} channel, and this "
                          f"WAV is of service {printable(str(service))[:16]}")
    return label, why


def key6a_channel_now(a):
    if not a.core_port:
        return None, KEY6A_NO_CORE
    st = gale_msg.status(a.core_port)
    if not st.get("ok"):
        return None, "the radio's channel is not known: the core's status can't be read"
    rc = st.get("radio_channel")
    label = rc.get("label") if isinstance(rc, dict) else None
    if not isinstance(label, str) or not label.strip():
        return None, KEY6A_NO_CHANNEL
    return label.strip(), None, item_service(rc)


def key6a_visible(a):
    """The 6a lines and k show when the gale-key service answers its status."""
    return key6a_status(a) is not None


def key6a_offered(a):
    """Send's k would key now: the file route, the service ready for a bench key, and the radio's
    channel known. Then it keys the newest queued WAV in --tx-dir, a voice one too."""
    if a._send_route == "core":
        return False
    st = key6a_status(a)
    return st is not None and not key6a_bench_why(st) and key6a_channel(a)[0] is not None


def key6a_cmd(a):
    exe = a.gale_key
    return [sys.executable, "-I", exe] if exe.endswith(".py") else [exe]


def wav_seconds(path):
    import wave
    try:
        with wave.open(path, "rb") as w:
            return w.getnframes() / float(w.getframerate())
    except (OSError, EOFError, wave.Error, ZeroDivisionError):
        return None


def newest_queued(tx_dir):
    """The newest complete queued WAV from the Send screen, as {"wav", "mode", "seconds"}, or
    None. Complete: <UTC>-<MODE>.json is there (gale_ctl.poll_send writes it only after
    gale-tx exits 0), names the WAV, is in the queued state, holds gale-tx's summary, and the
    WAV reads."""
    try:
        names = sorted(e.name for e in os.scandir(tx_dir) if e.name.endswith(".json") and not e.name.startswith("."))
    except OSError:
        return None
    for n in reversed(names):
        d, _, _ = read_json(os.path.join(tx_dir, n))
        wav = os.path.join(tx_dir, n[:-5] + ".wav")
        if (not d or d.get("wav") != n[:-5] + ".wav" or d.get("state") != gale_ctl.QUEUED
                or not isinstance(d.get("gale_tx"), dict) or not os.path.isfile(wav)):
            continue
        secs = wav_seconds(wav)
        if secs is None:
            continue
        return {"wav": wav, "mode": printable(str(d.get("mode", "?"))), "seconds": secs,
                "service": item_service(d) or item_service(d["gale_tx"])}
    return None


def key6a_now(a):
    """What gale-key is doing, whatever the route or the service's status do meanwhile: (header
    note, lines). Keying: KEYED; ended abnormally: the alarm; else (None, [])."""
    if a._key_job:
        return "(6a: KEYED now)", [
            (f"  KEYED    {os.path.basename(a._key_job['wav'])}: gale-key running (Ctrl-C unkeys)", "error")]
    if a._key_alarm:
        return "(6a: RADIO MAY BE KEYED)", [(a._key_alarm, "error")]
    return None, []


def key6a_lines(a):
    """The Send screen's 6a lines. On the core route only KEYED or the alarm (key6a_now). On the
    file route with the service not answering: that k is hidden, and why."""
    if a._send_route == "core":
        return key6a_now(a)[1]
    st = key6a_status(a)
    if st is None:
        return key6a_now(a)[1] + [(f"  6a       k is hidden: {KEY6A_NOT_ANSWERING}", "dim")]
    L = []
    if a._key_alarm:
        L.append((a._key_alarm, "error"))
    why = key6a_bench_why(st)
    label, ch_why = key6a_channel(a)
    q = newest_queued(a.tx_dir)
    L += [("Stage 6a: into the dummy load only, through gale-key (not on air)", "accent"),
          ("  6a       k: key the newest queued WAV into the dummy load (FT-897D)", None),
          ("  gale-key " + ("ready for a bench key" if not why else "not ready: " + "; ".join(why)),
           None if not why else "error"),
          (("  interlock checked by gale-key when k prepares the key", "dim") if key6a_interlock(st) is None
           else ("  interlock dummy load confirmed", None) if key6a_interlock(st).get("ok") is True
           else ("  interlock " + printable(str(key6a_interlock(st).get("why") or "not confirmed"))[:66], "error")),
          ("  channel  " + (printable(label)[:16] if label else ch_why), None if label else "error"),
          ("  next     " + (f"{os.path.basename(q['wav'])} ({q['mode']}, {q['seconds']:.1f} s, "
                             f"{printable(str(q['service'] or 'no service'))[:16]})" if q else "nothing queued"), None if q else "dim")]
    if a._key_job:
        L.append((f"  KEYED    {os.path.basename(a._key_job['wav'])}: gale-key running (Ctrl-C unkeys)", "error"))
    return L


def key6a_summary(c):
    """The prepare reply's summary for the y question: the channel's label, service, PTT method and
    whether the ID goes out. Never a frequency (the service's summary has none)."""
    return (f"{printable(str(c.get('channel', '?')))[:16]}, service {printable(str(c.get('service', '?')))[:16]}, "
            f"PTT {printable(str(c.get('ptt', '?')))[:4]}" + (", ID if due" if c.get("id") else ""))


def key6a_start(a, ask):
    """k on the Send screen. Checks, then the service's prepare for the newest queued WAV (a bench
    key on the radio's channel), then the y question with the service's summary (ask(text)
    returns the answer). Only y, no sooner than gale-key's CONFIRM_MIN_S and before the token
    expires, sends the key with the token, in a thread: the reply comes when the key ends."""
    a._key_status["t"] = None  # ask the service afresh
    a._key_chan["t"] = None
    if a._key_job:
        a._send_msg, a._send_err = "6a: gale-key is already keying", True
    elif training_now(a):
        a._send_msg, a._send_err = "6a: not keyed: " + TRAINING_REFUSED, True
    elif a._send_job or getattr(a, "_voice_job", None):  # Send and Voice both write into --tx-dir
        a._send_msg, a._send_err = "6a: not keyed: gale-tx is still writing a WAV", True
    else:
        q = newest_queued(a.tx_dir)
        label, ch_why = key6a_channel(a, service=q["service"] if q else None)
        if not q:
            a._send_msg, a._send_err = "6a: not keyed: nothing complete is queued (Enter writes a WAV first)", True
        elif service_refusal(a, q["service"]):
            a._send_msg, a._send_err = "6a: not keyed: the WAV " + service_refusal(a, q["service"]), True
        elif label is None:
            a._send_msg, a._send_err = "6a: not keyed: " + ch_why, True
        else:
            key6a_ask(a, ask, q, label)
    a._msg = a._send_msg


def key6a_ask(a, ask, q, label):
    """prepare, the y question, and on y the key with the token. The token lives only here: it is
    sent once, with the key, or dropped."""
    name = os.path.basename(q["wav"])
    req = {"kind": "bench", "wav": os.path.abspath(q["wav"]), "service": q["service"], "channel": label,
           "control": "local", "final": False}
    ksock = key6a_sockets(a)[0]
    prep, _ = svc_ask(ksock, dict(req, cmd="prepare"), KEY6A_PREPARE_S)
    if prep is None:
        a._send_msg, a._send_err = "6a: not keyed: " + KEY6A_NO_SERVICE, True
        return
    token, c = prep.get("token"), prep.get("confirm")
    if not prep.get("ok") or not isinstance(token, str) or not token or not isinstance(c, dict):
        why = printable(str(prep.get("reason") or "no token given"))[:160]
        a._send_msg, a._send_err = f"6a: not keyed: gale-key refused (exit {prep.get('exit', '?')}): {why}", True
        return
    if c.get("kind") != "bench":
        a._send_msg, a._send_err = "6a: not keyed: gale-key's summary is not a bench key", True
        return
    asked = time.monotonic()
    ans = (flush_keys() or ask(f"6a: key {name} ({q['mode']}, {q['seconds']:.1f} s) into the DUMMY LOAD, "
                               f"{key6a_summary(c)}? y/N: ") or "").strip()
    waited = time.monotonic() - asked
    if ans.lower() != "y":
        a._send_msg, a._send_err = "6a: not keyed", False
    elif training_now(a):  # the core went into training while the question was up
        a._send_msg, a._send_err = "6a: not keyed: " + TRAINING_REFUSED, True
    elif key6a_channel(a, fresh=True, service=q["service"])[0] != label:  # the radio moved during the question
        a._send_msg, a._send_err = "6a: not keyed: the radio's channel changed while the question was up", True
    elif waited < gale_key.CONFIRM_MIN_S:  # no person answers that fast: typed ahead, or not a person
        a._send_msg, a._send_err = (f"6a: not keyed: that y came under {gale_key.CONFIRM_MIN_S:g} s after the "
                                    "question; press k again"), True
    elif waited >= gale_key.CONFIRM_TTL_S:
        a._send_msg, a._send_err = (f"6a: not keyed: the question was open over {gale_key.CONFIRM_TTL_S:g} s; "
                                    "press k again"), True
    else:
        j = {"wav": q["wav"], "started": time.monotonic(), "done": threading.Event(), "reply": None, "sent": False}
        j["thread"] = threading.Thread(target=key6a_run, args=(j, ksock, dict(req, cmd="key", token=token)),
                                       name="gale-key-6a", daemon=True)
        a._key_job, a._key_alarm = j, ""
        j["thread"].start()
        a._send_msg, a._send_err = f"6a: keying {name} into the dummy load through gale-key ...", False


def key6a_run(j, path, req):
    """The key request, in its own thread: its reply comes when the key has ended."""
    try:
        j["reply"], j["sent"] = svc_ask(path, req, KEY6A_KEY_S)
    finally:
        j["done"].set()


def key6a_unkey(a):
    """Unkey through the service's unkey socket, which cuts a key in progress. Only when it does
    not answer: `gale-key --unkey`, the documented fallback (it tries the socket again, then CAT 88
    with no service). Returns a short result."""
    usock = key6a_sockets(a)[1]
    rep, _ = svc_ask(usock, {"cmd": "unkey"}, KEY6A_UNKEY_S)
    if rep is not None:
        if rep.get("ok"):
            return "gale-key unkeyed: PTT off sent"
        return f"gale-key unkey exit {rep.get('exit', '?')}: {printable(str(rep.get('reason') or 'not cleared'))[:80]}"
    try:
        r = subprocess.run(key6a_cmd(a) + ["--unkey", "--unkey-socket", usock], stdin=subprocess.DEVNULL,
                           capture_output=True, timeout=KEY6A_UNKEY_S)
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"the unkey socket did not answer; gale-key --unkey failed: {type(e).__name__}"
    if r.returncode == 0:
        return "the unkey socket did not answer; gale-key --unkey sent PTT off"
    return f"the unkey socket did not answer; gale-key --unkey exit {r.returncode}"


def key6a_finish(a, j):
    """Turn a finished key request into the status line. A key that reached the service and got no
    reply, exit 5 (PTT off could not be sent), or a key not ended with PTT off sent: unkey and
    raise the alarm."""
    rep, sent = j.get("reply"), j.get("sent")
    name = os.path.basename(j["wav"])
    code = rep.get("exit") if isinstance(rep, dict) else None
    why = printable(str((rep or {}).get("reason") or ""))[:120]
    if rep is None and not sent:
        a._send_msg, a._send_err = "6a: not keyed: " + KEY6A_NO_SERVICE, True
    elif (rep is None or not isinstance(code, int) or code == gale_key.EXIT_UNKEY
          or (rep.get("keyed") and rep.get("unkey") != "sent")):
        how = "gave no reply" if rep is None else f"exit {code}" + (f": {why}" if why else "")
        a._key_alarm = f"{KEY6A_WARN}: gale-key {how}; {key6a_unkey(a)}. Check the radio; switch it off if in doubt."
        a._send_msg, a._send_err = a._key_alarm, True
    elif code == 0 and rep.get("keyed"):
        a._send_msg, a._send_err = f"6a: keyed {name} for {rep.get('keyed_s', '?')} s, PTT off sent", False
    else:
        a._send_msg, a._send_err = f"6a: gale-key exit {code}: {why or 'no reason given'}", True
    a._msg = a._send_msg


def key6a_poll(a):
    """Finish a key request when its reply has come."""
    j = a._key_job
    done = j.get("done") if j else None
    if done is None or not done.is_set():
        return
    a._key_job = None
    key6a_finish(a, j)


def key6a_interrupt(a):
    """Ctrl-C while a key runs: unkey through the service, which cuts the key (exit 4)."""
    j = a._key_job
    if j and not (j.get("done") and j["done"].is_set()):
        a._send_msg, a._send_err = "6a: Ctrl-C: " + key6a_unkey(a), True
        a._msg = a._send_msg


def key6a_stop(a):
    """Quitting while a key runs: unkey, wait for the reply, then finish as usual (no reply raises
    the alarm and unkeys again). The result is kept and printed after the screen closes."""
    j = a._key_job
    if not j:
        return
    key6a_interrupt(a)
    if not (j.get("done") and j["done"].wait(KEY6A_STOP_S)):
        j = dict(j, reply=None, sent=True)
    a._key_job = None
    key6a_finish(a, j)
    a._exit_note = a._send_msg


def stop_play(a):
    if a._player and a._player.poll() is None:
        a._player.terminate()
        try:
            a._player.wait(timeout=2)
        except Exception:
            a._player.kill()
    a._player = None


# ---- Voice (M7, Codec2 over 110A) -------------------------------------------------------
# Voice heard: 110A messages whose payload is a Codec2 file (tools/gale_voice.py), from the
# modem verdicts beside the captures. a decodes the picked one with c2dec (gale_voice) to
# VOICE_DIR/rx and plays it with aplay, as a capture is played. Voice sent: a WAV picked
# from VOICE_DIR/in, encoded and written by gale-voice send (gale-tx) to --tx-dir, queued
# like Send's text. This view never plays or keys it; Send's k (stage 6a, key6a_start) keys
# the newest queued WAV, a voice one too, into the dummy load.

VOICE_MODES = gale_voice.MODES if gale_voice is not None else ("1200S", "1200L", "2400S")
VOICE_SRC_N = 20     # WAVs listed to send
VOICE_ROWS = 8       # rows of a list shown at once


class VoiceSources:
    """The WAV files in VOICE_DIR/in, by name, with their length and format. Listed again
    only when the directory changes."""

    def __init__(self, d):
        self.dir, self.dkey, self.rows = d, None, []

    def poll(self):
        try:
            dkey = os.stat(self.dir).st_mtime_ns
        except OSError:
            self.dkey, self.rows = None, []
            return self.rows
        if dkey == self.dkey:
            return self.rows
        self.dkey = dkey
        try:
            names = sorted(e.name for e in os.scandir(self.dir) if e.name.lower().endswith(".wav")
                           and not e.name.startswith(".") and e.is_file())[:VOICE_SRC_N]
        except OSError:
            names = []
        rows = []
        for n in names:
            p = os.path.join(self.dir, n)
            r = {"path": p, "name": printable(n)}
            try:
                with wave.open(p, "rb") as w:
                    r.update(secs=w.getnframes() / w.getframerate(), rate=w.getframerate(), ch=w.getnchannels(),
                             bits=8 * w.getsampwidth())
            except (OSError, EOFError, wave.Error, ZeroDivisionError):
                r["bad"] = "not a PCM WAV"
            rows.append(r)
        self.rows = rows
        return rows


def voice_state(a):
    """None when voice can be played and sent, else why not (also shown in Settings)."""
    if gale_voice is None:
        return "off: gale_voice.py is not installed beside gale_term.py"
    if not gale_voice.found():
        return "off: Codec2 not found (c2enc, c2dec: apt install codec2)"
    return f"Codec2 {gale_voice.CODEC2_MODE} ({gale_voice.coder('c2dec')[0]})"


def voice_key_state(a):
    """(header note, first lines) of the Voice view: what Send's k (stage 6a) is doing. The
    view keys nothing itself, but what it queues, k keys."""
    head = "Codec2 voice over 110A, between our own units: not MELPe."
    if a._key_job:
        return "(Codec2; 6a: KEYED now)", [
            (head + " gale-key is keying.", "accent"),
            (f"  KEYED    {os.path.basename(a._key_job['wav'])}: gale-key running (Ctrl-C unkeys)", "error")]
    if a._key_alarm:
        return "(Codec2; 6a: RADIO MAY BE KEYED)", [(head, "accent"), (a._key_alarm, "error")]
    if key6a_offered(a):
        return "(Codec2; Send's k: 6a dummy load)", [
            (head + " Enter keys nothing.", "accent"),
            ("  6a       Send's k keys the newest queued WAV, voice too, into the dummy load", None)]
    return "(Codec2, files only, nothing is keyed)", [(head + " Nothing is keyed.", "accent")]


def voice_ready(a):
    return gale_voice is not None and gale_voice.found()


def rx_key(r):
    return (r.get("c2_from"), r.get("t"))


def window(rows, sel, n):
    """The slice start that shows row sel among at most n rows."""
    return max(0, min(sel - n // 2, len(rows) - n)) if sel is not None else 0


def voice_lines(a, m, w=80, h=25):
    """The Voice view: voice heard (pick, play), WAVs to send (pick, mode, send), the queue."""
    iw = max(20, w - 2)
    rx = [r for r in m["messages"] if r.get("c2") and r["src"] != "TX"]
    tx = [r for r in m["messages"] if r.get("c2") and r["src"] == "TX"]
    srcs = a._vsrc.poll()
    a._voice_rx, a._voice_srcs = rx, srcs
    keys = [rx_key(r) for r in rx]
    if a._vsel_rx not in keys:
        a._vsel_rx = keys[0] if keys else None
    paths = [r["path"] for r in srcs]
    if a._vsel_src not in paths:
        a._vsel_src = paths[0] if paths else None
    ready = voice_ready(a)
    L = voice_key_state(a)[1]
    L.append(("  coder    " + voice_state(a), None if ready else "error"))
    mark = "  < j/k" if a._voice_focus == "rx" else ""
    L.append((f"Heard ({len(rx)})" + mark if rx else "Heard: none yet", "accent"))
    if any(r.get("check") for r in rx):
        L.append(("  " + UNCHECKED, "calling"))
    if not rx:
        L.append(("  a 110A message whose payload is Codec2 voice shows here; a plays it", "dim"))
    sel = keys.index(a._vsel_rx) if a._vsel_rx in keys else None
    s0 = window(rx, sel, VOICE_ROWS)
    for i, r in enumerate(rx[s0:s0 + VOICE_ROWS], s0):
        pick = ">" if i == sel else " "
        when = hms(r["t"]) if r["t"] else "--:--:--Z"
        L.append((f"{pick} {when}  {printable(r['sender'])[:11]:<11} {r['text']}"[:iw],
                  "accent" if i == sel and a._voice_focus == "rx" else None))
    mark = "  < j/k" if a._voice_focus == "src" else ""
    L.append((f"Send a WAV from {a.voice_in}" + mark, "accent"))
    modes = "   ".join((f"[{i + 1}] {md}" + (" <" if md == a._voice_mode else "  ")) for i, md in enumerate(VOICE_MODES))
    L.append((f"  mode     {modes}", None))
    if not srcs:
        L.append((f"  no WAV files there (16-bit PCM, at most "
                  f"{gale_voice.MAX_SECONDS if gale_voice else 120:g} s)", "dim"))
    sel = paths.index(a._vsel_src) if a._vsel_src in paths else None
    s0 = window(srcs, sel, max(1, min(VOICE_ROWS, h - 16)))
    for i, r in enumerate(srcs[s0:s0 + max(1, min(VOICE_ROWS, h - 16))], s0):
        pick = ">" if i == sel else " "
        what = r.get("bad") or f"{r['secs']:.1f} s, {r['rate']} Hz, {'mono' if r['ch'] == 1 else str(r['ch']) + ' ch'}"
        L.append((f"{pick} {r['name'][:40]:<40} {what}"[:iw], "accent" if i == sel and a._voice_focus == "src" else None))
    L.append((f"  writes   {os.path.join(a.tx_dir, '<UTC>-<MODE>-voice')}.wav .bin .json, {gale_ctl.QUEUED}"[:iw],
              "dim"))
    if a._voice_job:
        L.append((f"  now      gale-voice writing {os.path.basename(a._voice_job['base'])}.wav ...", "accent"))
    elif a._voice_msg:
        for i, ln in enumerate(wrap(a._voice_msg, iw - 11, 2)):
            L.append((("  last     " if i == 0 else " " * 11) + ln, "error" if a._voice_err else None))
    L.append((f"Queued voice ({len(tx)})" if tx else "Queued voice: none", "accent"))
    for r in tx[:3]:
        L.append((f"  {hms(r['t']) if r['t'] else '--:--:--Z'}  {r['text']}"[:iw], None))
    return L


def voice_key(a, k):
    """A key in the Voice view."""
    if k == 9:  # Tab: which list j/k moves in
        a._voice_focus = "src" if a._voice_focus == "rx" else "rx"
    elif k in (ord("j"), curses.KEY_DOWN, ord("k"), curses.KEY_UP):
        step = 1 if k in (ord("j"), curses.KEY_DOWN) else -1
        if a._voice_focus == "rx":
            keys = [rx_key(r) for r in a._voice_rx]
            if keys:
                i = keys.index(a._vsel_rx) if a._vsel_rx in keys else 0
                a._vsel_rx = keys[max(0, min(len(keys) - 1, i + step))]
        else:
            paths = [r["path"] for r in a._voice_srcs]
            if paths:
                i = paths.index(a._vsel_src) if a._vsel_src in paths else 0
                a._vsel_src = paths[max(0, min(len(paths) - 1, i + step))]
    elif ord("1") <= k < ord("1") + len(VOICE_MODES):
        a._voice_mode = VOICE_MODES[k - ord("1")]
    elif k in (10, 13, curses.KEY_ENTER):
        voice_send_start(a)
    elif k == ord("a"):
        voice_play(a)
    elif k == ord("s"):
        stop_play(a)
        a._play_msg = a._msg = "stopped"
    return True


def voice_play(a):
    """Decode the picked voice heard to VOICE_DIR/rx (once per payload) and play it."""
    r = next((r for r in a._voice_rx if rx_key(r) == a._vsel_rx), None)
    if r is None:
        a._msg = "no voice heard to play"
        return
    if not voice_ready(a):
        a._msg = "voice " + voice_state(a)
        return
    data = r["c2"]
    out = os.path.join(a.voice_dir, "rx", hashlib.sha256(data).hexdigest()[:20] + ".wav")
    if not os.path.isfile(out):
        try:
            os.makedirs(os.path.dirname(out), exist_ok=True)
            gale_voice.decode(data, out)
        except (gale_voice.Refused, gale_voice.Failed, OSError, subprocess.TimeoutExpired) as e:
            a._msg = f"voice not decoded: {e}"[:200]
            return
    stop_play(a)
    a._player, err = gale_ctl.play(out, a.audio_device)
    a._play_msg = a._msg = err or f"playing voice {hms(r['t']) if r['t'] else ''} {printable(r['sender'])}".strip()


def voice_send_start(a):
    """Enter in the Voice view: gale-voice send on the picked WAV, to --tx-dir. Finished by
    voice_poll through gale_ctl.poll_send, as a typed message is."""
    src = next((r for r in a._voice_srcs if r["path"] == a._vsel_src), None)
    tx, txwhy = send_service(a)
    if a._voice_job:
        a._voice_msg, a._voice_err = "gale-voice is still writing the last one", True
    elif training_now(a):
        a._voice_msg, a._voice_err = "not written: " + TRAINING_REFUSED, True
    elif tx is None:
        a._voice_msg, a._voice_err = "not written: " + txwhy, True
    elif not voice_ready(a):
        a._voice_msg, a._voice_err = "voice " + voice_state(a), True
    elif not gale_ctl.gale_tx_found(a.gale_tx):
        a._voice_msg, a._voice_err = f"gale-tx not found ({a.gale_tx})", True
    elif src is None:
        a._voice_msg, a._voice_err = f"no WAV to send in {a.voice_in}", True
    elif src.get("bad"):
        a._voice_msg, a._voice_err = f"{src['name']}: {src['bad']}", True
    else:
        now = time.time()
        try:
            os.makedirs(a.tx_dir, exist_ok=True)
            stem = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(now)) + "-" + a._voice_mode + "-voice"
            base, n = os.path.join(a.tx_dir, stem), 1
            while any(os.path.exists(base + s) for s in (".bin", ".wav", ".json")):
                n += 1
                base = os.path.join(a.tx_dir, f"{stem}-{n}")
            p = subprocess.Popen([sys.executable, "-I", os.path.join(HERE, "gale_voice.py"), "send", "--in", src["path"],
                                  "--mode", a._voice_mode, "--payload", base + ".bin", "--out", base + ".wav",
                                  "--gale-tx", a.gale_tx, "--service", tx]
                                 + gale_ctl.level_args(), stdin=subprocess.DEVNULL,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except OSError as e:
            a._voice_msg, a._voice_err = f"voice send: {type(e).__name__}: {e}", True
        else:
            a._voice_job = {"proc": p, "base": base, "mode": a._voice_mode, "unix": now, "started": time.monotonic(),
                            "service": tx}
            a._voice_msg, a._voice_err = f"gale-voice writing {src['name']} as {a._voice_mode} ...", False
    a._msg = a._voice_msg


def voice_poll(a):
    if not a._voice_job:
        return
    r = gale_ctl.poll_send(a._voice_job)
    if r is None:
        return
    job, a._voice_job = a._voice_job, None
    ok, msg = r
    if ok and job.get("service"):
        why = tag_service(job["base"], job["service"])
        ok, msg = (False, f"{os.path.basename(job['base'])}.wav: {why}") if why else (ok, msg)
    a._voice_msg, a._voice_err = ("voice " + msg if ok else "voice not sent: " + msg.split(": ", 1)[-1]), not ok
    a._msg = a._voice_msg


def stop_voice(a):
    """Quitting while gale-voice runs: stop it; it leaves no file."""
    if a._voice_job:
        a._voice_job["proc"].kill()
        gale_ctl.poll_send(a._voice_job, timeout_s=0)
        a._voice_job = None


def draw_data_error(a, now, w, h):
    """--data-error: the one screen there is without the data partition. Plain: the
    reason, what it means, the clock. Nothing is read."""
    c = Canvas(w, h)
    c.put(0, 0, " " * w, "header")
    c.put(0, 1, "GALE-TERM", "brand")
    st = " * NO DATA "
    c.put(0, max(11, w - len(st) - 1), st, "error")
    why = wrap(printable(a.data_error), max(1, w - 4), max(1, h - 6))
    lines = why + ["", "The terminal cannot scan, decode or log without it."]
    y = max(1, (h - len(lines)) // 2)
    for i, ln in enumerate(lines):
        c.put(y + i, 2, ln, "error" if i < len(why) else "normal", w - 4)
    c.put(h - 2, 1, time.strftime("%H:%M:%SZ", time.gmtime(now)) + " (host clock)", "dim", w - 2)
    c.segs(h - 1, 1, [("q", "key"), (" quit", "dim")], w - 2)
    return c


def render(a, now, w, h, view=None):
    """One screen as a Canvas (the same layout in curses and in --once)."""
    if a.data_error:
        return draw_data_error(a, now, max(1, w), max(1, h))
    m = model(a, now)
    c = draw_view(a, m, view or a._view, max(1, w), max(1, h))
    draw_training(a, c, max(1, w), max(1, h), view or a._view)
    draw_hover(a, c, view or a._view)
    a._canvas = c
    return c


def burst_follows(scr, timeout_ms):
    """True when more input is already waiting behind a key: a paste (gpm's on tty1, or a
    terminal's) arrives as a burst, a y pressed by hand alone. Drops the burst."""
    try:
        scr.nodelay(True)
        nxt = scr.getch()
    except curses.error:
        nxt = -1
    finally:
        scr.timeout(timeout_ms)  # back to the poll's own wait
    if nxt == -1:
        return False
    flush_keys()
    return True


def mouse_on():
    """Curses mouse events: gpm on the console, the terminal's own under xterm or ssh. With
    no mouse nothing changes. Moves are asked for too, for hover."""
    try:
        curses.mousemask(curses.ALL_MOUSE_EVENTS | MOVED)
        curses.mouseinterval(200)  # a double click within 0.2 s
    except curses.error:
        return
    if os.environ.get("TERM", "").startswith("xterm"):  # xterm reports moves only when asked
        sys.stdout.write("\033[?1003h")
        sys.stdout.flush()


def mouse_off():
    if os.environ.get("TERM", "").startswith("xterm"):
        sys.stdout.write("\033[?1003l")
        sys.stdout.flush()


def run_curses(a):
    os.environ.setdefault("ESCDELAY", "25")  # Esc returns at once, not after a second

    def main(scr):
        cursor(0)
        scr.timeout(int(a.interval * 1000))
        plan = {"mode": "mono", "styles": {k: (None, None, False) for k in STYLES}}
        if curses.has_colors():
            curses.start_color()
            plan = palette_plan(curses.COLORS, curses.COLOR_PAIRS)
        attrs = curses_attrs(plan)
        if plan["mode"] != "mono":
            scr.bkgd(" ", attrs["normal"])
        mouse_on()
        msg_at, last = None, None
        while True:
            try:
                if a._player and a._player.poll() is not None:
                    a._play_msg = a._msg = f"aplay exited {a._player.returncode}"
                    a._player = None
                now = time.time()
                if a._msg and msg_at is None:
                    msg_at = now
                elif a._msg and now - msg_at > 15:  # an order's reply stays 15 s on the status line
                    a._msg, msg_at = "", None
                h, w = scr.getmaxyx()
                c = render(a, now, w, h)
                same = last is not None and (last.w, last.h) == (w, h)
                if not same:
                    scr.erase()
                paint(scr, c, attrs, last if same else None)  # only the rows that changed
                scr.refresh()
                last = c
                k = scr.getch()  # waits up to --interval: the only pacing, no busy loop
                if k == curses.KEY_RESIZE:
                    last = None
                    continue
                if k == curses.KEY_MOUSE:  # a click, the wheel, hover: as the keys they stand for
                    try:
                        _, mx, my, _, bstate = curses.getmouse()
                    except curses.error:
                        continue
                    before = a._msg
                    if not mouse(a, scr, mx, my, bstate):
                        stop_play(a)
                        stop_send(a)
                        stop_voice(a)
                        key6a_stop(a)
                        return
                    if a._msg != before:
                        msg_at = None
                    continue
                if k in (ord("y"), ord("Y")) and question_pending(a) and burst_follows(scr, int(a.interval * 1000)):
                    k = ord("n")  # a y with more input behind it is pasted or typed ahead: No
                    a._msg = "No: that y came with other input (a paste?); press y alone"
                if k != -1:
                    before = a._msg
                    if not key(a, scr, k):
                        stop_play(a)
                        stop_send(a)
                        stop_voice(a)
                        key6a_stop(a)
                        return
                    if a._msg != before:
                        msg_at = None
            except KeyboardInterrupt:
                if a._key_job:  # Ctrl-C unkeys through gale-key's unkey socket; the terminal stays
                    key6a_interrupt(a)
                    continue
                stop_play(a)
                stop_send(a)
                stop_voice(a)
                return
    try:
        curses.wrapper(main)
    finally:
        mouse_off()


def parse_args(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", default=os.path.join(REPO, "local"), help="default home of every source")
    ap.add_argument("--service", metavar="S", help="the service of the WAVs Send and Voice write (a send carries "
                    "its own service)")
    ap.add_argument("--services-dir", metavar="DIR", help="the service tables (default: the loader's)")
    ap.add_argument("--services-unlocked", action="store_true",
                    help="take tables owned by this user, not only root's (a test stand only, as the core's)")
    ap.add_argument("--words")
    ap.add_argument("--wwv-dir")
    ap.add_argument("--gps")
    ap.add_argument("--lqa-db")
    ap.add_argument("--lqa-service", "--lqa-world", dest="lqa_service", metavar="S",
                    help="the service whose LQA rows Contacts reads (default --service; --lqa-world: the same, "
                         "for one release)")
    ap.add_argument("--health")
    ap.add_argument("--engine-status")
    ap.add_argument("--scan-log")
    ap.add_argument("--radio", help="the scanner launcher's radio.json (default DIR/radio.json)")
    ap.add_argument("--plan")
    ap.add_argument("--captures", help="capture directory (default DIR/captures)")
    ap.add_argument("--captures-n", type=int, default=6, help="most captures shown")
    ap.add_argument("--control", help="ale-scan --control socket; without it the terminal sends nothing")
    ap.add_argument("--audio-device", help="ALSA device for playing captures (aplay -D)")
    ap.add_argument("--gale-tx", help="gale-tx for the Send screen (default: gale-tx on PATH, else ~/.local/bin/gale-tx)")
    ap.add_argument("--tx-dir", help="where Send writes payload, WAV and JSON (default DIR/tx)")
    ap.add_argument("--gale-key", default=os.path.join(HERE, "gale_key.py"),
                    help="gale-key, run only as `gale-key --unkey` when the unkey socket does not answer")
    ap.add_argument("--key-socket", help="gale-key's service socket for k (default: gale-key's host file's, "
                                         "else /run/gale-key/key.sock)")
    ap.add_argument("--unkey-socket", help="gale-key's unkey socket (default: gale-key's host file's, else "
                                           "/run/gale-key/unkey.sock)")
    ap.add_argument("--voice-dir", help="Voice: speech WAVs to send in DIR/in, voice heard decoded to DIR/rx "
                                        "(default DIR/voice)")
    ap.add_argument("--core-port", type=int, help="message core on 127.0.0.1:PORT; without it the core is not asked")
    ap.add_argument("--core-n", type=int, default=20, help="most core messages listed")
    ap.add_argument("--interval", type=float, default=1.0, help="seconds between polls (at least 1)")
    ap.add_argument("--calls", type=int, default=20, help="most transmissions shown")
    ap.add_argument("--stations", type=int, default=12, help="most LQA stations shown")
    ap.add_argument("--clock-max-h", type=float, default=8, help="WWV fix older than this is stale")
    ap.add_argument("--gps-stale-s", type=float, default=10)
    ap.add_argument("--health-stale-s", type=float, default=900)
    ap.add_argument("--engine-stale-s", type=float, default=60)
    ap.add_argument("--scan-stale-s", type=float, default=120)
    ap.add_argument("--own", help="our own ALE address(es), one per line (default DIR/own_address.txt; "
                                  "loaded if present, never typed on the unit)")
    ap.add_argument("--favourites", help="starred stations, ADDRESS [name] per line (default DIR/favourites.txt; "
                                         "loaded if present)")
    ap.add_argument("--incoming-s", type=float, default=60, help="a call to us this recent shows as Incoming")
    ap.add_argument("--data-error", help="show only this text, full screen, and read nothing "
                                        "(no data partition: image/.../libexec/gale-term-launch)")
    ap.add_argument("--once", "--dump", dest="once", action="store_true", help="print one screen as plain text and exit")
    ap.add_argument("--size", default="80x25", help="--once: screen size COLSxROWS (default 80x25)")
    ap.add_argument("--view", default="main", choices=VIEWS, help="--once: which screen")
    a = ap.parse_args(argv)
    try:
        cols, rows = (int(v) for v in a.size.lower().split("x"))
        if cols < 1 or rows < 1:
            raise ValueError
    except ValueError:
        ap.error("--size: COLSxROWS, e.g. 80x25")
    a.cols, a.rows = cols, rows
    d = a.dir
    a.engine_status_given = a.engine_status is not None
    a.words = a.words or os.path.join(d, "words")
    a.wwv_dir = a.wwv_dir or os.path.join(d, "wwv")
    a.gps = a.gps or os.path.join(d, "gps", "status.json")
    a.health = a.health or os.path.join(d, "health.json")
    a.engine_status = a.engine_status or os.path.join(d, "engine_status.json")
    a.scan_log = a.scan_log or os.path.join(d, "ale-scan.log")
    a.radio = a.radio or os.path.join(d, "radio.json")
    lqa_given = a.lqa_db is not None
    a.lqa_db = a.lqa_db or os.path.join(d, "lqa.sqlite")
    a.interval = max(MIN_INTERVAL_S, a.interval)
    a._words = Words(a.words)
    a._scan = ScanLog(a.scan_log)
    a._lqa = LqaDb(a.lqa_db, a.lqa_service or a.service) if lqa_given or os.path.exists(a.lqa_db) else None
    a._hist = Tail(lambda: os.path.join(a.wwv_dir, "clock_history.jsonl")
                   if os.path.exists(os.path.join(a.wwv_dir, "clock_history.jsonl")) else None, 64 * 1024)
    a._hist_last, a._hist_n, a._hist_bad = None, 0, 0
    a._plan_mtime, a._labels = None, {}
    a._txs = []
    a.captures = a.captures or os.path.join(d, "captures")
    a._ctl = gale_ctl.Controller(a.control) if a.control else None
    a._status, a._msg, a._caps, a._sel, a._player, a._play_msg = None, "", [], 0, None, ""
    a._sel_wav, a._shown_window = None, None
    a.own = a.own or os.path.join(d, "own_address.txt")
    a.favourites = a.favourites or os.path.join(d, "favourites.txt")
    a._own, a._favs = AddressFile(a.own), AddressFile(a.favourites)
    a._verdicts = Verdicts(a.captures)
    a._caplist = gale_ctl.CaptureList(a.captures)
    a._join_cache = {}
    a.gale_tx = gale_ctl.gale_tx_path(a.gale_tx)
    a.tx_dir = a.tx_dir or os.path.join(d, "tx")
    if os.path.realpath(a.tx_dir) == os.path.realpath(a.captures):
        ap.error("--tx-dir must not be the captures directory: a queued WAV is never played")
    a._sent = Sent(a.tx_dir)
    a.voice_dir = a.voice_dir or os.path.join(d, "voice")
    if os.path.realpath(a.voice_dir) == os.path.realpath(a.captures):
        ap.error("--voice-dir must not be the captures directory")
    a.voice_in = os.path.join(a.voice_dir, "in")
    a._vsrc = VoiceSources(a.voice_in)
    a._voice_mode = VOICE_MODES[0]
    a._voice_job, a._voice_msg, a._voice_err, a._voice_focus = None, "", False, "rx"
    a._vsel_rx, a._vsel_src, a._voice_rx, a._voice_srcs = None, None, [], []
    a._send_mode, a._send_job, a._send_msg, a._send_err = gale_ctl.TX_MODES[0], None, "", False
    a._key_job, a._key_alarm, a._exit_note = None, "", ""
    a._key_status, a._key_chan = {"t": None, "rep": None}, {"t": None, "v": (None, None)}
    # With the message core, Send goes through it (queue, acks, log); c switches to the file route.
    a._send_route, a._core_prec = ("core" if a.core_port else "file"), "R"
    a._core, a._cmp, a._frm, a._mm = core_state(), compose_state(), forms_state(), mm_state()
    a._guide, a._training, a._train_confirm = None, False, None
    a._hover, a._canvas, a._clip = "", None, ""
    a._view = a.view if a.view not in ("guide", "messages") else "main"
    a._clock, a._health, a._gps = {}, {}, {}
    return a


def main(argv=None):
    a = parse_args(sys.argv[1:] if argv is None else argv)
    if not a.data_error:
        if not first_run_probe(a) and a.view == "forms" and a.core_port:  # a box with no call: SETUP first
            forms_open(a)
        elif a.view == "messages" and not a._frm["first_run"]:
            mm_open(a, "MSG-INBOX")
        if a.view == "guide":
            guide_open(a)
    if a.once:
        sys.stdout.write(render(a, time.time(), a.cols, a.rows).text())
        return 0
    try:
        run_curses(a)
    except KeyboardInterrupt:
        key6a_stop(a)
    if a._exit_note:
        print(a._exit_note, file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
