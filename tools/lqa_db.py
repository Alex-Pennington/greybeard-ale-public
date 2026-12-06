#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep an ALE LQA (link quality) database from ale-scan / ale-engine word logs.

Reads the JSON word lines (words.jsonl), puts consecutive words heard on one channel
back together into transmissions, decodes their addresses, and stores:

  words          every decoded word (deduplicated on channel + time + word)
  transmissions  one row per transmission: channel, start/end, caller, called,
                 kind (sounding / call / call-response / unknown), word count,
                 mean and min SINAD, mean and min unanimous votes, Golay corrections
  lqa            view: per station and channel, how often and how well it is heard
                 (last heard, transmissions in 24 h and 7 d, best/median SINAD)

Station addresses are the ALE address words: TO / TIS / TWAS / FROM / THRU give the
first three characters, the DATA / REP words after them continue it; '@' is padding.

  lqa_db.py --db local/lqa.sqlite --words local/words.jsonl [--follow]
  lqa_db.py --db STORE/lqa/lqa.sqlite --words-prefix STORE/words/words [--follow]
  lqa_db.py --db local/lqa.sqlite --report [--hours 24]
  lqa_db.py --db STORE/lqa/lqa.sqlite --merge-from OTHER.sqlite

--follow keeps reading new lines as they are written (the log offset is kept in the
database, so a restart resumes). --words-prefix follows day files PREFIX-YYYYMMDD.jsonl
(the scanner's word log, tools/daylog.py), each with its own offset, moving to the next
day's file once one is there; a day file replaced whole (the store catch-up merges into it)
is read again from its start. Reading a word twice changes nothing: words are kept once,
and a transmission already there (same channel and start) is not added again.
Services (docs/services.md, docs/station-controller.md "Link quality"): every row carries its
service, from the word's "service" (ale-scan tags each word; "world" is read the same for one
release). The column is named world in the database, as before services, so no station's records
are rewritten; it holds the service. A word with no service is kept with none and read by no
service. Each service has its own database (its table's data.store/lqa/lqa.sqlite), and every
reader asks for one service's rows only. --migrate-service tags the rows with no service: a row
whose dial is in the scan plan of exactly one worked service (tools/scan_set.py) gets that
service; any other is left untagged and counted, never guessed. It first copies the database
whole, beside it (DB.pre-service-YYYYMMDDTHHMMSSZ), when any row would change; a second run
changes nothing.

  lqa_db.py --db STORE/lqa/lqa.sqlite --migrate-service --station-dir ~/greybeard-ale
  lqa_db.py --db local/lqa.sqlite --report --service S

--merge-from adds another LQA database's rows (words, transmissions, LQA reports) that
this one does not have, each once, and prints the counts: for the station's fallback
database and for munin's (scripts/migrate_munin_records.sh). The database holds channel frequencies from the
.qrg plans (CUI): keep it under local/, which git ignores.
"""
import argparse
import json
import os
import re
import sqlite3
import sys
import time

GAP_S = 1.2          # words further apart than this start a new transmission
CLOSE_S = 5.0        # a transmission is complete once nothing came for this long
MIN_UNIX = 1.75e9    # older stamps are replay tests (t0 1700000000), not air
ADDR_TYPES = {"TO", "TIS", "TWAS", "FROM", "THRU"}
EXT_TYPES = {"DATA", "REP"}

NAME_RE = re.compile(r"^[a-z][a-z0-9-]{0,15}$")  # a service name, as the tables have one


def is_service(t):
    return isinstance(t, str) and bool(NAME_RE.match(t)) and t != "both"


def world_of(w):
    """A word's service: its "service" tag, else its "world" tag (one release); None without one."""
    for k in ("service", "world"):
        t = w.get(k)
        if is_service(t):
            return t
    return None


SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS words (
  unix REAL, khz REAL, type TEXT, chars TEXT, word TEXT, fec INT, votes INT, sinad REAL,
  clock TEXT, offset_hz REAL, window INT, engine TEXT, tx INT, world TEXT,
  PRIMARY KEY (khz, unix, word));
CREATE TABLE IF NOT EXISTS transmissions (
  id INTEGER PRIMARY KEY, khz REAL, start REAL, end REAL, caller TEXT, called TEXT,
  kind TEXT, words INT, sinad_mean REAL, sinad_min REAL, votes_mean REAL, votes_min INT,
  fec_sum INT, clock TEXT, sequence TEXT, message TEXT, world TEXT);
CREATE INDEX IF NOT EXISTS tx_caller ON transmissions (caller, khz, start);
CREATE INDEX IF NOT EXISTS tx_start ON transmissions (start);
CREATE TABLE IF NOT EXISTS lqa_reports (
  tx INT, unix REAL, khz REAL, sender TEXT, receiver TEXT, reply INT, mp INT, sinad INT, ber INT, world TEXT);
"""
# Per world, station and channel: read it with WHERE world = ? (one world's rows only).
VIEW = """
CREATE VIEW IF NOT EXISTS lqa AS
  SELECT world, caller AS station, khz,
         MAX(end) AS last_heard,
         SUM(start > strftime('%s','now') - 86400) AS tx_24h,
         SUM(start > strftime('%s','now') - 7 * 86400) AS tx_7d,
         COUNT(*) AS tx_all,
         MAX(sinad_mean) AS sinad_best,
         AVG(sinad_mean) AS sinad_avg,
         AVG(votes_mean) AS votes_avg
  FROM transmissions WHERE caller IS NOT NULL AND caller != '' AND world IS NOT NULL
  GROUP BY world, caller, khz;
"""


def _address(t, a):
    return t, a.rstrip("@").replace("@", "")


class AddressScan:
    """addresses() a word at a time, for a transmission that is still growing: feed()
    each word, and result() at any point equals addresses() of the words fed so far.
    addresses() is this scan over a whole list, so the rule exists once."""

    def __init__(self):
        self.cur, self.prev, self.out = None, None, []

    def _close(self, g):
        t, a = _address(*g)
        if a and (not self.out or self.out[-1] != (t, a)):
            self.out.append((t, a))

    def feed(self, w):
        t, c = w["type"], w["chars"]
        # Extension words alternate DATA/REP; the same DATA twice in a row is one word
        # decoded twice (seen on air: "VE3WHZWHZ"), not more address.
        if t in EXT_TYPES and self.prev == (t, c):
            return
        self.prev = (t, c)
        if t in ADDR_TYPES:
            if self.cur:
                self._close(self.cur)
            self.cur = [t, c]
        elif t in EXT_TYPES and self.cur:
            self.cur[1] += c
        else:
            if self.cur:
                self._close(self.cur)
            self.cur = None

    def result(self):
        out = list(self.out)
        if self.cur:
            t, a = _address(*self.cur)
            if a and (not out or out[-1] != (t, a)):
                out.append((t, a))
        return out


def addresses(words):
    """Split a transmission's words into (type, address) groups, in order."""
    s = AddressScan()
    for w in words:
        s.feed(w)
    return s.result()


# Binary command words (MIL-STD-188-141B Table A-XIII), by their first character.
CMD_NAMES = {'"': "ALQA", "a": "LQA", "b": "DATA-BLOCK", "c": "CHANNEL", "d": "DTM", "f": "FREQ",
             "m": "MODE", "n": "NOISE", "p": "POWER", "r": "LQA-REPORT", "t": "SCHEDULE", "v": "VERSION"}


def cmd_payload(w):
    """(a, b, c) 7-bit characters of a word from its 24-bit value."""
    v = int(w["word"], 16) & 0x1FFFFF
    return v >> 14, (v >> 7) & 0x7F, v & 0x7F


def decode_cmd(w):
    """A binary command word as text; LQA fields per Table A-XIV (as ale-core/Kiwi)."""
    a, b, c = cmd_payload(w)
    name = CMD_NAMES.get(chr(a), f"CMD-0x{a:02x}")
    if name == "LQA":
        d = (b << 7) | c
        return name, {"reply": d >> 13 & 1, "mp": d >> 10 & 7, "sinad": d >> 5 & 31, "ber": d & 31}
    return name, {}


def is_ascii64(chars):
    return all(0x20 <= ord(ch) <= 0x5F for ch in chars)


class MessageScan:
    """messages() a word at a time: feed() each word; result() at any point equals
    messages() of the words fed so far, and texts() the AMD texts alone (the same rule
    without the binary commands, deduplicated among themselves). When a binary command
    cannot be decoded, `error` holds the exception messages() raises; the AMD texts go on.
    messages() is this scan over a whole list, so the rule exists once."""

    def __init__(self):
        self.cur, self.error = None, None
        self.uniq, self.seen, self.text_uniq, self.text_seen = [], set(), [], set()

    @staticmethod
    def _clean(m):
        return m.replace("@", "").rstrip()

    def _close(self, m, text):
        m = self._clean(m)
        if not m:
            return
        if m not in self.seen:
            self.seen.add(m)
            self.uniq.append(m)
        if text and m not in self.text_seen:
            self.text_seen.add(m)
            self.text_uniq.append(m)

    def feed(self, w):
        t, c = w["type"], w["chars"]
        if t == "CMD":
            if self.cur is not None:
                self._close(self.cur, True)
                self.cur = None
            if len(c) == 3 and is_ascii64(c):
                self.cur = c
            elif self.error is None:
                try:
                    name, f = decode_cmd(w)
                except (KeyError, ValueError, TypeError) as e:
                    self.error = e
                    return
                self._close(name + ("(" + " ".join(f"{k}={v}" for k, v in f.items()) + ")" if f else ""), False)
        elif t in EXT_TYPES and self.cur is not None:
            self.cur += c
        else:
            if self.cur is not None:
                self._close(self.cur, True)
            self.cur = None

    def _pending(self, uniq, seen):
        m = self._clean(self.cur) if self.cur is not None else ""
        return uniq + [m] if m and m not in seen else list(uniq)

    def result(self):
        if self.error is not None:
            raise self.error
        return self._pending(self.uniq, self.seen)

    def texts(self):
        return self._pending(self.text_uniq, self.text_seen)


def messages(words):
    """AMD text (a CMD whose three characters are all ASCII-64, continued by DATA/REP)
    and binary commands (decoded by their first character), in order."""
    s = MessageScan()
    for w in words:
        s.feed(w)
    return s.result()


def classify(groups):
    types = [t for t, _ in groups]
    caller = next((a for t, a in reversed(groups) if t in ("TIS", "TWAS", "FROM")), None)
    called = {a for t, a in groups if t == "TO"}
    # The scanning part of a call repeats only the first word (e.g. "DL1" before
    # "DL1ABC"): drop addresses that are a prefix of a longer one.
    called = sorted(a for a in called if not any(b != a and b.startswith(a) for b in called))
    if caller and not called:
        kind = "sounding"
    elif called and caller:
        kind = "call"
    elif called:
        kind = "call-partial"
    else:
        kind = "unknown"
    if "TWAS" in types and called:
        kind = "call-end"
    return caller, called, kind


class Ingest:
    def __init__(self, db):
        self.db = db
        self.open = {}  # khz -> list of word dicts not yet closed into a transmission

    def add(self, w):
        k = w["khz"]
        cur = self.open.get(k)
        if cur and w["unix"] - cur[-1]["unix"] > GAP_S:
            self.close(k)
            cur = None
        self.open.setdefault(k, []).append(w)

    def close(self, k):
        ws = self.open.pop(k, [])
        if not ws:
            return
        if self.db.execute("SELECT 1 FROM transmissions WHERE khz=? AND abs(start-?)<1e-6",
                           (k, ws[0]["unix"])).fetchone():
            return  # read before (a day file read again): kept once
        groups = addresses(ws)
        caller, called, kind = classify(groups)
        msg = " | ".join(messages(ws))
        s = [w["sinad"] for w in ws]
        v = [w["votes"] for w in ws]
        world = world_of(ws[0])   # one channel, one service
        cur = self.db.execute(
            "INSERT INTO transmissions (khz,start,end,caller,called,kind,words,sinad_mean,sinad_min,"
            "votes_mean,votes_min,fec_sum,clock,sequence,message,world) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (k, ws[0]["unix"], ws[-1]["unix"], caller, ",".join(called), kind, len(ws),
             sum(s) / len(s), min(s), sum(v) / len(v), min(v), sum(w["fec"] for w in ws),
             ws[0].get("clock", ""), " ".join(f"{t}:{a}" for t, a in groups), msg, world))
        tx = cur.lastrowid
        for w in ws:
            if w["type"] == "CMD" and not is_ascii64(w["chars"]):
                name, f = decode_cmd(w)
                if name == "LQA":
                    self.db.execute("INSERT INTO lqa_reports (tx,unix,khz,sender,receiver,reply,mp,sinad,ber,world) "
                                    "VALUES (?,?,?,?,?,?,?,?,?,?)",
                                    (tx, w["unix"], k, caller, ",".join(called), f["reply"], f["mp"], f["sinad"], f["ber"],
                                     world))
        for w in ws:
            self.db.execute(
                f"INSERT OR IGNORE INTO words ({WORD_COLS}) VALUES ({','.join('?' * 14)})",
                (w["unix"], k, w["type"], w["chars"], w["word"], w["fec"], w["votes"], w["sinad"],
                 w.get("clock", ""), w.get("offset_hz", 0), w.get("window", 0), w.get("engine", ""), tx, world))

    def close_stale(self, now):
        for k in [k for k, ws in self.open.items() if now - ws[-1]["unix"] > CLOSE_S]:
            self.close(k)

    def close_all(self):
        for k in list(self.open):
            self.close(k)


WORD_COLS = "unix,khz,type,chars,word,fec,votes,sinad,clock,offset_hz,window,engine,tx,world"
TX_COLS = "khz,start,end,caller,called,kind,words,sinad_mean,sinad_min,votes_mean,votes_min,fec_sum,clock,sequence,message,world"
REPORT_COLS = "tx,unix,khz,sender,receiver,reply,mp,sinad,ber,world"


def open_db(path):
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    cols = {r[1] for r in db.execute("PRAGMA table_info(transmissions)")}
    if "message" not in cols:  # database from before messages were kept
        db.execute("ALTER TABLE transmissions ADD COLUMN message TEXT")
    # A database from before worlds: the column, empty (NULL) until --migrate-service tags it.
    # A row with no service is read by no service.
    for t in ("words", "transmissions", "lqa_reports"):
        if "world" not in {r[1] for r in db.execute(f"PRAGMA table_info({t})")}:
            db.execute(f"ALTER TABLE {t} ADD COLUMN world TEXT")
    v = db.execute("SELECT sql FROM sqlite_master WHERE type='view' AND name='lqa'").fetchone()
    if v and "world" not in v[0]:
        db.execute("DROP VIEW lqa")
    db.executescript(VIEW)
    db.commit()
    return db


def migrate_service(path, dial_services, now=None):
    """Tag the rows with no service by their dial: dial_services is {Hz: {service, ...}} (the
    scan plans of the worked services). A dial in exactly one service gets it; any other row is
    left untagged and counted. The database is copied whole, beside it, before any row changes.
    Returns {"copy": path or None, table: {service: n, "left": n}}."""
    def place(khz):
        hz = int(round(khz * 1000))
        found = set()
        for d in (hz - 1, hz, hz + 1):
            found |= dial_services.get(d, set())
        return next(iter(found)) if len(found) == 1 else None
    db = open_db(path)
    plan = {}
    for t in ("words", "transmissions", "lqa_reports"):
        plan[t] = [(rowid, place(khz)) for rowid, khz in db.execute(f"SELECT rowid, khz FROM {t} WHERE world IS NULL")]
    out = {"copy": None}
    if any(sv for rows in plan.values() for _, sv in rows):
        stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(now))
        copy = f"{path}.pre-service-{stamp}"
        bk = sqlite3.connect(copy)
        db.backup(bk)
        bk.close()
        out["copy"] = copy
    for t, rows in plan.items():
        c = {"left": 0}
        for rowid, sv in rows:
            if sv is None:
                c["left"] += 1
                continue
            db.execute(f"UPDATE {t} SET world=? WHERE rowid=?", (sv, rowid))
            c[sv] = c.get(sv, 0) + 1
        out[t] = c
    db.commit()
    return out


def word_ok(w):
    return w.get("unix", 0) >= MIN_UNIX and "khz" in w


def run_days(a):
    """Follow day files PREFIX-YYYYMMDD.jsonl, each from its own offset."""
    import glob
    db = open_db(a.db)
    ing = Ingest(db)
    seen = set()
    d, base = os.path.split(a.words_prefix)

    def meta(k, default=None):
        r = db.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
        return r[0] if r else default

    while True:
        files = sorted(f for f in glob.glob(os.path.join(d or ".", base + "-*.jsonl"))
                       if re.fullmatch(re.escape(base) + r"-\d{8}\.jsonl", os.path.basename(f)))
        done = meta("days_done", "")
        todo = [f for f in files if os.path.basename(f) > done]
        for i, path in enumerate(todo):
            name = os.path.basename(path)
            try:
                st = os.stat(path)
            except OSError:
                continue
            off = int(meta("offset:" + name, "0"))
            if meta("inode:" + name) != str(st.st_ino) or st.st_size < off:
                off = 0  # new, or replaced whole: read it again
            with open(path, "rb") as f:
                f.seek(off)
                data = f.read()
            if data and not data.endswith(b"\n"):
                data = data[:data.rfind(b"\n") + 1]  # the last line is still being written
            for line in data.split(b"\n"):
                try:
                    w = json.loads(line)
                except ValueError:
                    continue
                if not word_ok(w):
                    continue
                key = (w["khz"], round(w["unix"], 2), w["word"])
                if key in seen:  # read twice (a day file read again, or logged twice)
                    continue
                seen.add(key)
                if len(seen) > 100000:
                    seen.clear()
                ing.add(w)
            off += len(data)
            db.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", ("offset:" + name, str(off)))
            db.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", ("inode:" + name, str(st.st_ino)))
            if i < len(todo) - 1:  # a later day's file is there: this one is finished
                db.execute("INSERT OR REPLACE INTO meta VALUES ('days_done', ?)", (name,))
        ing.close_stale(time.time())
        db.commit()
        if not a.follow:
            break
        time.sleep(2)
    ing.close_all()
    db.commit()


def merge_from(dst_path, src_path):
    """Add the rows of src that dst does not have, each once. Returns counts."""
    dst, src = open_db(dst_path), open_db(src_path)
    n = dict(transmissions=0, words=0, lqa_reports=0, skipped=0)
    ids = {}
    tcols = TX_COLS

    def tagged(vals, khz_at):  # a row's service comes over as it is; a row with none stays so
        vals = list(vals)
        if not is_service(vals[-1]):
            vals[-1] = None
        return vals
    for row in src.execute(f"SELECT id,{tcols} FROM transmissions ORDER BY id"):
        sid, vals = row[0], tagged(row[1:], 0)
        have = dst.execute("SELECT id FROM transmissions WHERE khz=? AND abs(start-?)<1e-6", (vals[0], vals[1])).fetchone()
        if have:
            ids[sid] = have[0]
            n["skipped"] += 1
            continue
        cur = dst.execute(f"INSERT INTO transmissions ({tcols}) VALUES ({','.join('?' * 16)})", vals)
        ids[sid] = cur.lastrowid
        n["transmissions"] += 1
    for row in src.execute(f"SELECT {WORD_COLS} FROM words"):
        row = tagged(row, 1)
        row[12] = ids.get(row[12], row[12])
        cur = dst.execute(f"INSERT OR IGNORE INTO words ({WORD_COLS}) VALUES ({','.join('?' * 14)})", row)
        n["words"] += cur.rowcount
    for row in src.execute(f"SELECT {REPORT_COLS} FROM lqa_reports"):
        row = tagged(row, 2)
        row[0] = ids.get(row[0], row[0])
        if dst.execute("SELECT 1 FROM lqa_reports WHERE abs(unix-?)<1e-6 AND khz=? AND sender IS ? AND receiver IS ?",
                       (row[1], row[2], row[3], row[4])).fetchone():
            continue
        dst.execute(f"INSERT INTO lqa_reports ({REPORT_COLS}) VALUES ({','.join('?' * 10)})", row)
        n["lqa_reports"] += 1
    dst.commit()
    # Every row of src is now in dst.
    missing = 0
    for khz, unix, word in src.execute("SELECT khz, unix, word FROM words"):
        missing += not dst.execute("SELECT 1 FROM words WHERE khz=? AND unix=? AND word=?", (khz, unix, word)).fetchone()
    for khz, start in src.execute("SELECT khz, start FROM transmissions"):
        missing += not dst.execute("SELECT 1 FROM transmissions WHERE khz=? AND abs(start-?)<1e-6", (khz, start)).fetchone()
    n["missing"] = missing
    return n


def run_ingest(a):
    db = open_db(a.db)
    row = db.execute("SELECT v FROM meta WHERE k='offset'").fetchone()
    offset = int(row[0]) if row else 0
    if os.path.getsize(a.words) < offset:
        offset = 0  # log was rotated or truncated
    ing = Ingest(db)
    seen = set()
    f = open(a.words, "rb")
    f.seek(offset)
    buf = b""
    while True:
        chunk = f.read(1 << 16)
        if chunk:
            buf += chunk
            *lines, buf = buf.split(b"\n")
            for line in lines:
                try:
                    w = json.loads(line)
                except ValueError:
                    continue
                if w.get("unix", 0) < MIN_UNIX or "khz" not in w:
                    continue
                key = (w["khz"], round(w["unix"], 2), w["word"])
                if key in seen:  # the same word logged twice (front end and engine)
                    continue
                seen.add(key)
                if len(seen) > 100000:
                    seen.clear()
                ing.add(w)
            offset = f.tell() - len(buf)
        else:
            ing.close_stale(time.time())
            # Record progress only up to the oldest word still open, so a restart
            # rebuilds an unfinished transmission rather than losing it.
            db.execute("INSERT OR REPLACE INTO meta VALUES ('offset', ?)",
                       (str(offset if not ing.open else offset_for_open(a.words, ing, offset)),))
            db.commit()
            if not a.follow:
                break
            time.sleep(2)
    ing.close_all()
    db.execute("INSERT OR REPLACE INTO meta VALUES ('offset', ?)", (str(offset),))
    db.commit()


def offset_for_open(path, ing, offset):
    """Byte offset of the line holding the oldest word still open (scan back)."""
    oldest = min(ws[0]["unix"] for ws in ing.open.values())
    with open(path, "rb") as f:
        pos = max(0, offset - (1 << 20))
        f.seek(pos)
        data = f.read(offset - pos)
    best = offset
    p = len(data)
    for line in reversed(data.split(b"\n")):
        p -= len(line) + 1
        try:
            if json.loads(line).get("unix", 0) >= oldest - 0.001:
                best = pos + max(p + 1, 0)
        except ValueError:
            pass
    return best


def report(a):
    db = open_db(a.db)
    since = time.time() - a.hours * 3600
    w = a.service
    print(f"Service {w}: transmissions in the last {a.hours:g} h by station:")
    for r in db.execute(
            "SELECT caller, COUNT(*), COUNT(DISTINCT khz), MAX(sinad_mean), "
            "datetime(MAX(end),'unixepoch') FROM transmissions WHERE world = ? AND start > ? AND caller != '' "
            "GROUP BY caller ORDER BY COUNT(*) DESC", (w, since)):
        print(f"  {r[0]:16s} {r[1]:4d} tx on {r[2]} channel(s), best SINAD {r[3]:5.1f} dB, last {r[4]}Z")
    msgs = db.execute("SELECT datetime(start,'unixepoch'), caller, called, message FROM transmissions "
                      "WHERE world = ? AND start > ? AND message != '' ORDER BY start", (w, since)).fetchall()
    if msgs:
        print("Messages (CMD / AMD):")
        for m in msgs:
            print(f"  {m[0]}Z {m[1] or '?'} -> {m[2] or '-'}: {m[3]}")
    n = db.execute("SELECT COUNT(*), SUM(words) FROM transmissions WHERE world = ? AND start > ?", (w, since)).fetchone()
    left = db.execute("SELECT COUNT(*) FROM transmissions WHERE world IS NULL").fetchone()[0]
    if left:
        print(f"({left} transmissions with no service are left out: run --migrate-service)")
    print(f"{n[0]} transmissions, {n[1] or 0} words")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", required=True)
    ap.add_argument("--words", help="word log (JSON lines) to ingest")
    ap.add_argument("--words-prefix", help="day word logs PREFIX-YYYYMMDD.jsonl to ingest")
    ap.add_argument("--merge-from", metavar="OTHER", help="add another LQA database's rows")
    ap.add_argument("--follow", action="store_true", help="keep reading new lines")
    ap.add_argument("--report", action="store_true", help="print a station summary")
    ap.add_argument("--hours", type=float, default=24)
    ap.add_argument("--service", "--world", dest="service", help="--report: this service's rows only")
    ap.add_argument("--migrate-service", action="store_true",
                    help="tag the rows with no service by the worked services' scan plans, after a copy")
    ap.add_argument("--station-dir", help="--migrate-service: the station directory the tables' scan plans are under")
    ap.add_argument("--services-dir", help="--migrate-service: the service tables (default the loader's)")
    a = ap.parse_args()
    if a.migrate_service:
        if not a.station_dir:
            ap.error("--migrate-service needs --station-dir")
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import scan_set
        tables = scan_set.services.load_all(a.services_dir, owner_uid=int(os.environ.get(
            "GREYBEARD_SERVICES_OWNER_UID", "0")), caller="lqa-db", quiet=True)
        print(json.dumps(migrate_service(a.db, scan_set.dial_services(tables, a.station_dir))))
    elif a.report:
        if not is_service(a.service):
            ap.error("--report needs --service S")
        report(a)
    elif a.merge_from:
        n = merge_from(a.db, a.merge_from)
        print(json.dumps(n))
        sys.exit(1 if n["missing"] else 0)
    elif a.words_prefix:
        run_days(a)
    elif a.words:
        run_ingest(a)
    else:
        sys.exit("give --words, --words-prefix, --merge-from or --report")


if __name__ == "__main__":
    main()
