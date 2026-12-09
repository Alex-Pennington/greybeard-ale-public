#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""The 110A content check: one verdict, in the same words, for every 110A burst from either radio.

m110a_rx's success=1 comes from probe quality, not from the bytes (110A has no CRC). This module
runs the modem's re-encode check (test/rx/reencode_check.py) over the copy m110a_rx decoded and
says whether the bytes are the ones sent. Two callers use it, and nothing else decides a 110A
verdict:

  tools/gale_rx.py        the FT-897D's recordings (gale-rx's decoder)
  tools/modem_verdict.py  the RSP2's captures (ale-engine's capture hook)
  tools/live_110a.py      each burst the live decoder delivers, over the burst's own audio, as it
                          ends (gale-rx writes its verdict to the RX event log)

  run_content_check(conf, x, a0, end, offset_hz)  the check over x[a0, end) s, parsed
  content_check(conf, x, rec, payload, a0, end)   the content verdict on one message
  is_real(content)                                True only when every byte is verified
  burst_result(success, content)                  (result, why) in the station's words

conf names the directory that holds reencode_check.py, modem_tx_wav and m110a_rx ("bin-dir").

burst_result's words are the ones the RX event log (tools/rx_events.py, docs/rx-events.md) and
every view of a burst use:

  real           the check verified every byte
  content wrong  a checked block fails: the bytes are not the ones sent; stored and marked,
                 never sent on
  UNVERIFIED     decoded, and not every byte verified (no check, or it vouched for only part)
  no decode      found, and not decoded
  not checked    nothing to judge (an event that is not about one decoded burst)
"""
import hashlib
import os
import re
import subprocess
import sys

# The words of a burst's result (burst_result), and of the RX event log's "result" field.
REAL = "real"
UNVERIFIED = "UNVERIFIED"
CONTENT_WRONG = "content wrong"
NO_DECODE = "no decode"
NOT_CHECKED = "not checked"
RESULTS = (REAL, UNVERIFIED, CONTENT_WRONG, NO_DECODE, NOT_CHECKED)


def errno_name(e):
    import errno as _errno
    return _errno.errorcode.get(getattr(e, "errno", None) or 0, type(e).__name__)


def bin_path(conf, name):
    return os.path.join(conf["bin-dir"], name)


# The modem's old yardstick: right bytes give data agreement within this of the probes'. It judges
# only a check that prints no window verdicts; where the check prints them, they decide.
CONTENT_FIT = 0.03
BLOCK_RE = re.compile(r"block \d+: probe agreement ([0-9.]+), data agreement ([0-9.]+)")
HEAD_RE = re.compile(r": (\S+) start (\S+) s success=(\d) bytes=(\d+)(?: sha256 ([0-9a-f]+))?")
# A message the check reports this close to gale-rx's start is the same message (gale-rx keeps one
# message per second, so two are never this close).
CONTENT_MATCH_S = 0.5
# The window check, when the check prints it (modem fix/reencode-check-fade): per block and per tail
# block, "  block N window check: ...; verdict real" or "...; verdict NOT REAL: <why>". Tail blocks
# (eom=1: the data's last partial block, the EOM, the coder flush and zero padding) are numbered on
# from the whole blocks; under one whole block their own "  tail check" line comes first.
# Any verdict text is read here; one that is not "real", "NOT REAL: ..." or "NOT VERIFIABLE: ..."
# fails the message (check failed), never passes it.
WINDOW_VERDICT_RE = re.compile(r"  block (\d+) window check: .*; verdict (.*)$")
WINDOW_VERDICT_OK = re.compile(r"real$|NOT REAL: .+$|NOT VERIFIABLE: .+$")
TAIL_BLOCK_RE = re.compile(r"  tail block (\d+) \([^)]*\): probe agreement ([0-9.]+), data agreement ([0-9.]+)")
TAIL_CHECK = "  tail check ("
# With eom=1, when the block lines already reach the message's last block (a 300S block counted as
# 22 B where it holds 22.5), one "tail check" line says they cover the data end, EOM and flush.
TAIL_COVERED = "): the block lines cover the data end"
TAIL_NOT_CHECKED = "  tail not checked ("
CONTENT_PREFIX = "content ok on a prefix"
# Every whole block fits, but a last block that is not whole was never compared: only checked_bytes
# of the payload are verified, so the message is not real.
CONTENT_PART = "content ok on the whole blocks only"
# Every block fits and none shows wrong bytes, but in some block the check could not have seen a
# small error (its window check says NOT VERIFIABLE): not real, and not wrong either.
CONTENT_UNVERIFIABLE = "content not verifiable"
OTHER_BYTES = "the check decoded other bytes than gale-rx did"
CHECK_FAILED = "check failed"
CONTENT_TIMEOUT_S = 3600


def block_bytes(mode):
    """Bytes per interleaver block of a standard 110A mode, as the check counts them (a block lasts
    as long as the preamble: 4.8 s long, 0.6 s short); None for any other mode."""
    rate, il = mode[:-1], mode[-1:]
    if rate not in ("150", "300", "600", "1200", "2400") or il not in ("L", "S"):
        return None
    return int(int(rate) * (4.8 if il == "L" else 0.6) / 8)


def _lower_priority(n):
    """A preexec_fn that lowers the child's priority by n (os.nice), or None for n 0."""
    if not n:
        return None

    def lower():
        try:
            os.nice(n)
        except OSError:
            pass
    return lower


def run_content_check(conf, x, a0, end, offset_hz, sr=8000, nice=0, work_dir=None):
    """The modem's re-encode check (test/rx/reencode_check.py) over x[a0, end) s, the very copy
    gale-rx's m110a_rx decoded, at its offset. m110a_rx ends a message without EOM where the signal
    drops, against a level it sets from the audio before the preamble, so a copy that starts
    elsewhere can end the message elsewhere and decode fewer blocks. On the same samples the check's
    m110a_rx decodes what gale-rx's did. None when the tool is missing, else (exit, failed, messages):
    failed is why the run as a whole failed (it crashed, timed out or could not start) or None; each
    message {start_s in the recording's seconds, mode, bytes, sha (12 hex or None), skipped (the
    check said "not checked"), blocks [(probe, data)], garbled (its lines do not add up)}. A crash
    leaves the messages printed before it whole: the check prints a message only once it is done.
    nice: how much lower than the caller the check runs (the live decoder's, so the stream it feeds
    the modem never waits on a check). work_dir: where its files go (default: tempfile's directory)."""
    rc, tx, rx = (bin_path(conf, n) for n in ("reencode_check.py", "modem_tx_wav", "m110a_rx"))
    if not (os.path.isfile(rc) and os.access(tx, os.X_OK) and os.access(rx, os.X_OK)):
        return None
    from scipy.io import wavfile
    import tempfile
    work = tempfile.mkdtemp(prefix="gale-rx-rc-", dir=work_dir)  # in the work dir (decode() points tempfile there)
    code, failed, stdout = None, None, ""
    try:
        cut = os.path.join(work, "cut.wav")
        wavfile.write(cut, sr, x[int(a0 * sr):int(end * sr)])  # decode_cut's own slice
        p = subprocess.run([sys.executable, "-I", rc, cut, "--rx", rx, "--tx", tx,
                            "--offset-hz", str(offset_hz), "--work", work],
                           capture_output=True, text=True, timeout=CONTENT_TIMEOUT_S, preexec_fn=_lower_priority(nice))
        code, stdout = p.returncode, p.stdout
        if code != 0:
            failed = f"the check exited {code}"
    except subprocess.TimeoutExpired as e:
        failed = f"the check ran past {CONTENT_TIMEOUT_S} s"
        stdout = e.stdout.decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
    except OSError as e:
        failed = f"the check did not run ({errno_name(e)})"
    finally:
        for f in os.listdir(work):  # files made for this check, removed by exact path
            os.unlink(os.path.join(work, f))
        os.rmdir(work)
    msgs = []
    for ln in stdout.splitlines():
        # The window check (modem fix/reencode-check-fade): new lines after the block lines, never
        # matched by BLOCK_RE or HEAD_RE. Each belongs to the message above it.
        w = WINDOW_VERDICT_RE.match(ln) or TAIL_BLOCK_RE.match(ln)
        if w or ln.startswith((TAIL_CHECK, TAIL_NOT_CHECKED)):
            if msgs:
                m = msgs[-1]
                if ln.startswith(TAIL_NOT_CHECKED):
                    m["tail"] = "not checked"
                elif ln.startswith(TAIL_CHECK) and TAIL_COVERED in ln:
                    m["tail_covered"] = True
                elif ln.startswith(TAIL_CHECK):
                    m["tail_head"] = True
                elif w.re is WINDOW_VERDICT_RE:
                    if int(w.group(1)) in m["window"] or not WINDOW_VERDICT_OK.match(w.group(2)):
                        m["garbled"] = True  # a verdict twice, or one gale-rx does not know
                    m["window"][int(w.group(1))] = w.group(2)
                else:
                    try:
                        m["tail_blocks"].append((int(w.group(1)), float(w.group(2)), float(w.group(3))))
                    except ValueError:
                        m["garbled"] = True
            continue
        b = BLOCK_RE.search(ln)
        if b:
            if msgs:
                try:
                    msgs[-1]["blocks"].append((float(b.group(1)), float(b.group(2))))
                except ValueError:
                    msgs[-1]["garbled"] = True
            continue
        h = HEAD_RE.search(ln)
        if h:
            try:
                start = float(h.group(2)) + a0
            except ValueError:
                if msgs:
                    msgs[-1]["garbled"] = True  # a head that does not parse: the message before is in doubt too
                continue
            msgs.append({"start_s": start, "mode": h.group(1), "bytes": int(h.group(4)), "sha": h.group(5),
                         "skipped": ": not checked (" in ln, "blocks": [], "garbled": False,
                         "window": {}, "tail_blocks": [], "tail": None})
    for m in msgs:  # the check prints one row per whole block of its bytes, or none when it skips
        bb = block_bytes(m["mode"])
        want = 0 if m["skipped"] else (m["bytes"] // bb if bb else None)
        if want is None or len(m["blocks"]) != want:
            m["garbled"] = True
            continue
        # Tail blocks follow the whole blocks in number, and under no whole block come only after
        # their own "tail check" line. A check that prints window verdicts prints one per block.
        nums = [n for n, _, _ in m["tail_blocks"]]
        if nums:
            if (nums != list(range(want + 1, want + 1 + len(nums))) or m["tail"]
                    or (want == 0) != bool(m.get("tail_head"))):
                m["garbled"] = True
                continue
            m["tail"] = "checked"
        elif m.get("tail_head"):
            m["garbled"] = True  # a tail check with no tail block
            continue
        if m.get("tail_covered"):
            if nums or m["tail"] or want == 0:
                m["garbled"] = True  # covered by the block lines, yet tail blocks or none to cover it
                continue
            m["tail"] = "covered by the blocks"
        if m["window"] and sorted(m["window"]) != list(range(1, want + 1 + len(nums))):
            m["garbled"] = True
    return code, failed, msgs


def content_check(conf, x, rec, payload, a0, end, cache=None, sr=8000, nice=0, work_dir=None):
    """The content verdict on one gale-rx message: its payload bytes, decoded from the copy
    [a0, end) s. The check runs once per copy and offset (cache). rec["start_s"] picks the
    check's message by its start; a live burst (tools/live_110a.py) has no start of the check's
    decoder to give, so with start_s None the check's message is the one whose bytes are these
    (or a prefix of them), in rec's mode, else the first it decoded (whose other bytes then say
    so). Verdicts:
      "content ok": the check decoded the same bytes, every byte lies in a whole block, and every
        block passes (its window verdict is real; from a check with no window lines, its data
        agreement is within CONTENT_FIT of the probe agreement, or above);
      CONTENT_PART: the same, except that a last block is not whole and was never compared;
      CONTENT_PREFIX: the check decoded a strict prefix of gale-rx's bytes and every checked block
        passes (the rest is not verified);
      "content wrong": a checked block fails, on the whole payload or on a prefix;
      "not checked": the tool is missing, the check failed (crashed, timed out, or printed lines
        that do not add up for this message), it found no message at gale-rx's start, it checked no
        block, or it decoded other bytes (different at some position, or longer, or another mode).
    The check compares whole interleaver blocks only, so the coverage is kept beside every verdict
    it reached: checked_bytes (whole blocks x block bytes) of payload_bytes, checked_blocks of
    payload_blocks, and partial_last_block_bytes, the bytes of a last block that is not whole and
    is never compared, unless the check prints its tail blocks (eom=1: the last partial block, the
    EOM, the flush and padding), and then checked_bytes is all of its bytes. A check that prints
    window verdicts is judged on them alone, never on CONTENT_FIT: a message is "content wrong"
    when any block or tail block's verdict is NOT REAL ("why" names the blocks); with no NOT REAL, a NOT VERIFIABLE block makes it
    CONTENT_UNVERIFIABLE, with the whole blocks before the first such block verified; a verdict
    word gale-rx does not know fails the message; "tail not checked" leaves the tail unchecked. verified_bytes is
    how many bytes from the first the check vouches for: all
    on "content ok", checked_bytes on CONTENT_PART and CONTENT_PREFIX, 0 on "content wrong". Only
    lengths and hashes are kept."""
    key = (a0, end, rec.get("offset_hz", 0.0))
    if cache is None or key not in cache:
        r = run_content_check(conf, x, a0, end, rec.get("offset_hz", 0.0), sr, nice, work_dir)
        if cache is not None:
            cache[key] = r
    else:
        r = cache[key]
    if r is None:
        return {"verdict": "not checked", "why": "re-encode check not installed"}
    code, failed, msgs = r
    out = {"exit": code, "cut_s": [round(a0, 3), round(end, 3)], "blocks": []}
    if rec.get("start_s") is None:
        def ours(m):
            n = m["bytes"]
            return (m["mode"] == rec.get("mode") and bool(m["sha"]) and 0 < n <= len(payload)
                    and hashlib.sha256(payload[:n]).hexdigest().startswith(m["sha"]))
        near = sorted((m for m in msgs if ours(m)), key=lambda m: -m["bytes"]) or msgs[:1]
        missing = "the check found no message in the burst's audio"
    else:
        near = [m for m in msgs if abs(m["start_s"] - rec["start_s"]) <= CONTENT_MATCH_S]
        missing = "the check found no message at gale-rx's start"
    if not near:
        # A run that failed may have stopped before this message: that is no evidence of no message.
        out.update(verdict="not checked", why=f"{CHECK_FAILED}: {failed}" if failed else missing)
        return out
    m = near[0] if rec.get("start_s") is None else min(near, key=lambda m: abs(m["start_s"] - rec["start_s"]))
    if m["garbled"]:
        out.update(verdict="not checked", why=f"{CHECK_FAILED}: its output for this message does not add up"
                   + (f" ({failed})" if failed else ""))
        return out
    out["blocks"] = [{"probe_agreement": pa, "data_agreement": da} for pa, da in m["blocks"]]
    n = m["bytes"]
    mode_ok = m["mode"] == rec.get("mode")
    same = (mode_ok and bool(m["sha"]) and n == len(payload)
            and hashlib.sha256(payload).hexdigest().startswith(m["sha"]))
    prefix = (mode_ok and bool(m["sha"]) and 0 < n < len(payload)
              and hashlib.sha256(payload[:n]).hexdigest().startswith(m["sha"]))
    if not (same or prefix):
        out.update(verdict="not checked", why=OTHER_BYTES, check_bytes=n)
        return out
    tail = m.get("tail_blocks", [])
    if m.get("tail"):
        out["tail"] = m["tail"]
    if tail:
        out["tail_blocks"] = [{"block": b, "probe_agreement": pa, "data_agreement": da} for b, pa, da in tail]
    if m.get("window"):
        out["window_verdicts"] = {str(k): v for k, v in sorted(m["window"].items())}
    if not m["blocks"] and not tail:
        out.update(verdict="not checked", why="no block checked (a mode without probes, or no whole block)"
                   + ("; the tail was not checked" if m.get("tail") == "not checked" else ""))
        return out
    rows = m["blocks"] + [(pa, da) for _, pa, da in tail]
    gap = min(da - pa for pa, da in rows)
    out["data_minus_probe"] = round(gap, 3)
    bb = block_bytes(m["mode"])  # known: a message with rows and an unknown mode is garbled
    # The tail blocks (eom=1) cover the bytes after the whole blocks, through the EOM.
    checked = n if tail or m.get("tail") == "covered by the blocks" else len(m["blocks"]) * bb
    out.update(checked_bytes=checked, payload_bytes=len(payload), checked_blocks=len(m["blocks"]),
               payload_blocks=-(-len(payload) // bb))
    if len(payload) % bb:
        out["partial_last_block_bytes"] = len(payload) % bb
    win = m.get("window", {})
    not_real = sorted(k for k, v in win.items() if v.startswith("NOT REAL"))
    unverifiable = sorted(k for k, v in win.items() if v.startswith("NOT VERIFIABLE"))
    # A check that prints window verdicts prints one for every block and tail block (the parse
    # fails the message otherwise), and that verdict decides: it scales the fit to each block's
    # SNR, where the flat CONTENT_FIT calls right bytes wrong. CONTENT_FIT decides only on output
    # from an older check, with no window lines.
    flat_wrong = not win and gap < -CONTENT_FIT
    if flat_wrong or not_real:
        out["verdict"] = "content wrong"
        if not_real:
            out["why"] = f"window check NOT REAL in block {', '.join(map(str, not_real))}"
    elif unverifiable:
        # No block shows wrong bytes, but at some block's SNR a small error would not have shown:
        # the bytes may well be right, and they are not verified. The whole blocks before the
        # first such block are.
        out["verdict"] = CONTENT_UNVERIFIABLE
        out["why"] = f"window check NOT VERIFIABLE in block {', '.join(map(str, unverifiable))}"
    elif not same:
        out["verdict"] = CONTENT_PREFIX
    elif checked < len(payload):
        out["verdict"] = CONTENT_PART
    else:
        out["verdict"] = "content ok"
    # The bytes the check vouches for, from the first: all of them only on "content ok"; the whole
    # blocks on a pass that leaves bytes unchecked; none when a block fails.
    out["verified_bytes"] = (len(payload) if out["verdict"] == "content ok" else
                             checked if out["verdict"] in (CONTENT_PREFIX, CONTENT_PART) else
                             min(checked, (min(unverifiable) - 1) * bb) if out["verdict"] == CONTENT_UNVERIFIABLE
                             else 0)
    return out


def is_real(c):
    """A 110A decode is real only when the re-encode check verified every byte of it ("content ok"
    with verified_bytes equal to payload_bytes). A pass that leaves bytes unchecked
    (CONTENT_PART, CONTENT_PREFIX) is not real."""
    return bool(c.get("verdict") == "content ok" and c.get("payload_bytes")
                and c.get("verified_bytes") == c.get("payload_bytes"))


def burst_result(success, content=None):
    """(result, why) of one burst: success is the decoder's own success flag, content the
    content_check verdict on its bytes, or None when the waveform has no content check. why is
    plain words, never payload or frequency."""
    if not success:
        return NO_DECODE, "found, not decoded"
    if content is None:
        return UNVERIFIED, "modem quality only: no content check for this waveform"
    v = content.get("verdict")
    if is_real(content):
        return REAL, "content check verified every byte"
    if v == "content wrong":
        return CONTENT_WRONG, "content check: " + (content.get("why") or "a checked block does not fit the signal")
    why = content.get("why")
    return UNVERIFIED, f"content check: {v}" + (f" ({why})" if why else "")
