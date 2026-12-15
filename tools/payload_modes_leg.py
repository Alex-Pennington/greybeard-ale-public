#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Choice 6's payload mode step: each station's kiosk sends one short plain message to the other in each payload mode
of the run's service's table, each keyed into the dummy load, and the far station's core holds the decode in that mode,
every byte the one sent (docs/test-procedure.md, "Choice 6: payload modes on the air").

  python3 -I tools/payload_modes_leg.py [--bare-from DIR]
  python3 -I tools/payload_modes_leg.py step0       on a station: its Step 0 service and payload modes, one JSON line

T1 keys the payload modes on its self-receive stand only (apps/gale-web/e2e-roundtrip/payload-modes.spec.ts). This is
the two-station walk, e2e-roundtrip/payload-air.spec.ts's T3 test, Gangleri to Har, then Har to Gangleri:
  1. Read only, before anything is asked: the service is the one each station's tables opt in for Step 0
     (keying.step0_bench, tools/services.py step0_service), read on the station from its own checkout. No service
     opted in, more than one, one that does not transmit, the two stations opting in different services, or a table
     or a core's services_list with no payload mode for it: refused, exit 2. The code names no service: the tables
     choose it (docs/services.md).
  2. Both stations idle (tools/standing_leg.py wait_idle), and the sender's queued and written messages read.
  3. The walk, through both kiosks' relays: for each mode in the table's order, the sender's COMPOSE takes the PLAIN
     template, the far station's address, a short body and the mode, each by keys; the y question must name the mode,
     or no y is given. The body carries the run's tag, and the far core must not hold its decode before the send.
     Within RX_WAIT_MS the far core must hold DEC- and the sha256 of the body's bytes, its decode line giving that
     full sha256 and byte count, and its reception in that waveform and mode, once the controller's report is in (a live
     row reads report "none" until then): the content check is every byte against the bytes sent. The receive path decodes live (ROADMAP §3); its rx_log lines for a far station's burst (decoded,
     then the re-encode check's verdict, docs/rx-events.md) are not this step's check, and neither the modem's
     quality nor a recording decoded later stands for it. A FAIL stops the direction. After LINK QUALITY the walk resumes at the next mode.
     Each key goes into the dummy load its station's DUMMY
     LOAD step confirmed, as every send of choice 6 does. No key-room wait (Alex, 2026-12-07: "during dev there is no
     key limit on dummy loads").
  4. Whatever happened: both kiosks brought home, and a message of this walk's still waiting to go on the sender (one
     not there before step 2, its body the walk's) cancelled through the sender's kiosk (MSG-OUTBOX, x, y), logged.
Exit 0 pass, 1 fail, 2 refused before anything keyed, 3 driver error. It asks nothing (ROADMAP 4.1 rule 13); every
address is masked.
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import mode_table  # noqa: E402

import link_quality as lq  # noqa: E402

PAIR = ("gangleri", "har")
DEFAULT_MODES = ("600S", "75S", "75L", "1200S")
STEP_TITLE = "the payload mode step"
CHECKOUT = "~/greybeard-ale"   # each station's own checkout, where the station side runs
SPEC_T3 = "T3 payload modes"
RESULT = "payload-air"      # the spec's result file, $GALE_RT_OUT/payload-air.json
MARK = "PAYLOAD STEP "      # payload-air.ts body(): what the walk's own messages start with
LEFT_STATES = ("queued", "written")


class Refused(Exception):
    """Refused before anything keyed (exit 2)."""


class DriverError(Exception):
    """A station that could not be read (exit 3)."""


def step0_side(load=None):
    """On the station: the service its tables opt in for Step 0, and that table's payload modes. One JSON-able dict:
    {ok, service, payload_modes} or {ok: false, why}."""
    import services
    try:
        table = (load or services.step0_service)()
    except services.ServiceError as e:
        return {"ok": False, "why": str(e)}
    radio = table.get("radio") if isinstance(table.get("radio"), dict) else {}
    return {"ok": True, "service": table["service"],
            "payload_modes": [m for m in radio.get("payload_modes") or [] if isinstance(m, str) and m]}


def step0_on(station, run=subprocess.run):
    """A station's step0_side, over ssh from its own checkout."""
    argv = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", station,
            f"cd {CHECKOUT} && python3 -I tools/payload_modes_leg.py step0"]
    try:
        p = run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        raise DriverError(f"{station}: the station side did not answer within 60 s") from None
    try:
        return json.loads((p.stdout or "").strip().splitlines()[-1])
    except (IndexError, ValueError):
        tail = ((p.stderr or "").strip().splitlines() or ["no output"])[-1]
        raise DriverError(f"{station}: the station side gave no report (exit {p.returncode}: {tail[:200]})") from None


def opted_in(reports):
    """The one service both stations' tables opt in for Step 0, and each station's payload modes for it. Refused
    when a station opts in none, or more than one, or the two differ, or a table lists no payload mode."""
    for st in PAIR:
        r = reports.get(st) or {}
        if r.get("ok") is not True:
            raise Refused(f"{st}: {r.get('why') or 'no Step 0 service read'}")
        if not r.get("payload_modes"):
            raise Refused(f"{st}: its Step 0 service's table lists no payload mode")
    got = {reports[st]["service"] for st in PAIR}
    if len(got) != 1:
        raise Refused("the two stations opt in different services for Step 0")
    return got.pop(), {st: list(reports[st]["payload_modes"]) for st in PAIR}


def payload_modes(services_reply, service):
    """The payload modes the service's table lists (services_list payload_modes), in its order."""
    if services_reply.get("ok") is not True:
        raise Refused("services_list did not answer ok")
    row = next((x for x in services_reply.get("services") or [] if isinstance(x, dict) and x.get("service") == service),
               None)
    if row is None:
        raise Refused(f"no service {service} in its services_list")
    return [m for m in row.get("payload_modes") or [] if isinstance(m, str) and m]


def walk_rows_left(io):
    """The ids of the walk's own messages waiting to go on this station (the core's queue), in its order: an outgoing
    row, queued or written, whose body starts with MARK. A row without it is never named."""
    r = io.api({"cmd": "queue", "limit": 1000}) or {}
    if r.get("ok") is not True:
        raise RuntimeError(f"{io.station}: the core's queue did not answer ok")
    return [str(m["id"]) for m in r.get("messages") or []
            if isinstance(m, dict) and m.get("id") and m.get("direction", "out") == "out"
            and str(m.get("state") or "").lower() in LEFT_STATES and str(m.get("body") or "").lstrip().startswith(MARK)]


AIR_WAIT = "its core holds the {mode} decode of the bytes sent"   # payload-air.ts sendInMode: the far decode's wait
ROW_NONE = re.compile(r'last seen \{\s*"row"\s*:\s*"none"\s*\}')
NOT_RUN = "not run: an earlier mode failed"


def air_miss(result, watch):
    """The LINK QUALITY line when the walk's one failed mode is the wait for the far decode and the stations' records
    show the sender keyed and the far decoder missed or corrupted the payload (tools/link_quality.py), else
    None. A failed content check, a refusal, a y question that did not name the mode and every other step fail."""
    steps = [x for x in result.get("steps") or [] if isinstance(x, dict)]
    bad = [x for x in steps if not x.get("ok") and x.get("error") != NOT_RUN]
    if watch is None or len(bad) != 1 or result.get("ok") is True:
        return None
    err, mode = str(bad[0].get("error") or ""), str(bad[0].get("mode") or "")
    if not mode or AIR_WAIT.format(mode=mode) not in err or "not within" not in err or "content check" in err:
        return None
    sent = sum(1 for x in steps if x.get("ok")) + 1
    dec = re.search(re.escape(AIR_WAIT.format(mode=mode)) + r", DEC-([0-9a-f]{12}):", err)
    return watch.judge(f"{mode}: the far station's core never held the decode", expected=sent, kind="payload",
                       payload=dec.group(1) if dec else None, mode=mode,
                       row_missing=bool(ROW_NONE.search(err)))


def report(result, code, log, sender, receiver, out, watch=None):
    """The walk's steps as PASS and FAIL lines. 0 or 1. watch: this direction's link_quality.Watch."""
    if result is None:
        out(f"FAIL {sender} to {receiver}: the walk gave no result "
            f"({'it did not end in time' if code is None else f'exit {code}'}; log: {log})")
        return 1
    miss = air_miss(result, watch) if code == 1 else None
    for s in result.get("steps") or []:
        detail = getattr(watch, "payload_detail", None)
        if detail and not miss and not s.get("ok") and s.get("error") != NOT_RUN:
            s = dict(s, error=ROW_NONE.sub(detail, s["error"]))
        words = f"{s.get('name')}{': ' + s['note'] if s.get('note') else ''}{': ' + s['error'] if s.get('error') else ''}"
        if s.get("mode") and s.get("error") != NOT_RUN:
            mode_table.record(mode_table.payload(s["mode"]), sender, s.get("ok"), s.get("error") or words,
                              miss if not s.get("ok") else None,
                              silent=getattr(watch, "silent_proof", None) if code == 1 and not s.get("ok") else None)
        if miss and not s.get("ok"):
            if s.get("error") != NOT_RUN:
                out(miss)
            continue
        out(f"{'PASS' if s.get('ok') else 'FAIL'} {words}")
    if miss:
        return 0
    if result.get("ok") is True and code == 0:
        return 0
    if result.get("ok") is True:
        out(f"FAIL {sender} to {receiver}: every mode passed, and the walk exited {code} (log: {log})")
    return 1


def direction(sender, receiver, ios, spec, out, cancel=None, home=None, watch=None):
    """One direction: idle, the walk, then the kiosks home and this walk's messages left waiting cancelled. 0 or 1.
    spec(sender, receiver): (the walk's result or None, its exit code or None, its log)."""
    import standing_leg
    cancel = cancel or standing_leg.cancel_test_rows
    tx = ios[sender]
    if not standing_leg.wait_idle(ios, (sender, receiver), f"both stations idle before {sender} keys", out):
        if sender == PAIR[1]:
            defer_idle(out)
        return 1
    prior = set(walk_rows_left(tx))
    rc = 0
    w = watch(sender, receiver).begin() if watch else None
    try:
        result, code, log = spec(sender, receiver)
        rc = report(result, code, log, sender, receiver, out, w)
    finally:
        for st in (sender, receiver):
            try:
                (home or (lambda io: None))(ios[st])
            except Exception as e:  # noqa: BLE001 - named; the cancel still runs
                out(f"{st}: the kiosk did not go home: {type(e).__name__}")
        try:
            mine = [m for m in walk_rows_left(tx) if m not in prior]
        except Exception as e:  # noqa: BLE001
            out(f"FAIL {sender}: its queue could not be read for this walk's messages: {type(e).__name__}: {e}")
            mine, rc = [], 1
        rc = cancel(tx, mine, "this walk's message left waiting to go:", out) or rc
    # The reverse walk already waits after the forward one.
    if rc and sender == PAIR[1] and not settle(ios, out):
        defer_idle(out)
    return rc


def pending_idle():
    return Path(REPO) / "local" / "payload-modes-leg" / "pending-idle"


def defer_idle(out):
    marker = pending_idle()
    try:
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.touch()
    except OSError as exc:
        out(f"payload cleanup: could not save pending idle wait: {type(exc).__name__}")


def settle(ios, out):
    """A resumed walk waits for idle before sending. T2 also needs the controller answering after the last FAIL."""
    import agent_walk as aw
    import standing_leg
    try:
        if standing_leg.wait_idle(ios, PAIR, "both stations idle after failed payload walk", out):
            return all(aw.run_check(ios[st], "core", "")[0] == "pass" for st in PAIR)
    except (aw.DriverError, OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        out(f"payload cleanup: could not confirm idle: {type(exc).__name__}")
    return False


def finish_cleanup(out):
    """Before the next payload prekey, finish an interrupted idle wait without touching either kiosk."""
    marker = pending_idle()
    if not marker.exists():
        return
    import agent_walk as aw
    with tempfile.TemporaryDirectory() as logs:
        ios = {st: aw.StationIO(st, logs, ctl=False) for st in PAIR}
        try:
            if settle(ios, lambda line: out(aw.mask(line))):
                marker.unlink(missing_ok=True)
        finally:
            for io in ios.values():
                io.close()


def run(ios, reports, spec, out=print, cancel=None, home=None, watch=None, selected=DEFAULT_MODES):
    """Both directions in the service the stations' tables opt in for Step 0 (reports: step0_side per station); the
    exit code. Refused (exit 2) before anything keyed. spec(sender, receiver, service, selected) runs one direction's walk."""
    service, table_modes = opted_in(reports)
    for st in PAIR:
        modes = payload_modes(ios[st].api({"cmd": "services_list"}), service)
        if not modes:
            raise Refused(f"{st}: its core's services_list lists no payload mode for {service}")
        for mode in selected:
            if mode not in table_modes[st]:
                raise Refused(f"{st}: {service}'s table does not list payload mode {mode or '(empty)'}")
            if mode not in modes:
                raise Refused(f"{st}: its core's services_list does not list payload mode {mode} for {service}")
        out(f"{st}: {service} payload modes: {', '.join(modes)} (its table: {', '.join(table_modes[st])})")
    rc = 0
    for sender, receiver in (PAIR, PAIR[::-1]):
        out(f"== {sender} keys each payload mode to {receiver}, {receiver} decodes each")
        misses = []

        def emit(line):
            if lq.is_line(line):
                misses.append(line)
            out(line)

        remaining = selected

        def walk(s, r):
            nonlocal remaining
            response = spec(s, r, service, remaining)
            # The browser stops at the first unsuccessful mode. Only resume after
            # report confirms LINK QUALITY and direction finishes cleanup.
            steps = (response[0] or {}).get("steps") or []
            for index, step in enumerate(steps):
                if not step.get("ok"):
                    remaining = remaining[index + 1:]
                    break
            return response

        while True:
            misses.clear()
            result = direction(sender, receiver, ios, walk, emit, cancel, home, watch)
            if result or not misses or not remaining:
                break
        if len(selected) == 1:
            verdict = "FAIL" if result else "LINK QUALITY (#190)" if misses else "PASS"
            out(f"Payload {selected[0]} {sender} to {receiver}: {verdict}")
        rc = result or rc
    return rc


def step_line(value):
    """The menu's step line for this step's exit (scripts/test-menu.sh leg_step reads the same words)."""
    return {0: "exit 0", 1: "exit 1", 2: "refused (exit 2)", 3: "driver error (exit 3)"}.get(value, f"exit {value}")


def main(argv=None):
    import agent_walk as aw
    import fresh_station
    import standing_leg
    ap = argparse.ArgumentParser(prog="payload_modes_leg", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("where", nargs="?", choices=("step0",), help="on a station: its Step 0 service, one JSON line")
    ap.add_argument("--bare-from", default=fresh_station.DEFAULT_BARE)
    ap.add_argument("--modes", help="comma-separated payload modes in send order")
    ap.add_argument("--matrix-start", type=int)
    a = ap.parse_args(argv)
    selected = tuple(a.modes.split(",")) if a.modes is not None else DEFAULT_MODES
    if a.where == "step0":
        print(json.dumps(step0_side()))
        return 0
    try:
        env = fresh_station.t2_env(fresh_station.read_bare(a.bare_from))
    except fresh_station.Refused as e:
        print(f"refused: {e}")
        return 2
    addrs = {st: env.get(f"GALE_RT_{st.upper()}_ADDR") for st in PAIR}
    if not all(addrs.values()):
        print(f"refused: no address for {', '.join(st for st, v in addrs.items() if not v)} in the bare files' T2 env")
        return 2
    aw.learn_values([v for k, v in env.items() if k.endswith("_ADDR") and v])
    out = lambda s: print(aw.mask(str(s)))  # noqa: E731
    utc = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    base = os.path.join(REPO, "local", "payload-modes-leg", utc)
    os.makedirs(base, exist_ok=True)
    ios, rc = {}, 3
    try:
        for st in PAIR:
            d = os.path.join(base, st)
            os.makedirs(d, exist_ok=True)
            ios[st] = aw.StationIO(st, d, ctl=any(m.startswith(("C", "D")) for m in selected))
        names = {}
        for st in PAIR:
            ios[st].open()
            names[st] = str(ios[st].api({"cmd": "status"}).get("station") or "")
            if not names[st]:
                raise aw.DriverError(f"{st}: the core's status names no station call")
        reports = {st: step0_on(st) for st in PAIR}

        def spec(sender, receiver, service, modes):
            rundir = os.path.join(base, f"{sender}-to-{receiver}")
            if len(modes) < len(selected):
                rundir += f"-from-{len(selected) - len(modes) + 1}"
            os.makedirs(rundir, exist_ok=True)
            for st in (sender, receiver):
                aw.kiosk_home(ios[st], out=lambda s: None)
            e = aw.t3_env(ios, names, service, rundir, addrs, pair=(sender, receiver))
            if any(m.startswith(("C", "D")) for m in modes):
                e["GALE_RT_PAYLOAD_RX_CTL"] = ios[receiver].ctl
            e["GALE_RT_PAYLOAD_STEP"] = "1"
            e["GALE_RT_PAYLOAD_MODES"] = ",".join(modes)
            code, log = standing_leg.run_spec(e, aw.GALE_WEB, rundir, SPEC_T3, timeout_s=30 * 60)
            res = standing_leg.read_result(os.path.join(rundir, "roundtrip", f"{RESULT}.json"))
            aw.mask_tree(rundir)
            return res, code, log

        out(f"== payload modes on the air: {PAIR[0]} to {PAIR[1]}, then back, in the Step 0 service, into the dummy loads")
        def watch(sender, receiver):
            return lq.Watch(sender, receiver, matrix_start=a.matrix_start if len(selected) == 1 else None)

        rc = run(ios, reports, spec, out=out, home=lambda io: aw.kiosk_home(io, out=lambda s: None), watch=watch,
                 selected=selected)
    except Refused as e:
        out(f"refused: {e}")
        rc = 2
    except (DriverError, aw.DriverError, OSError, RuntimeError, ValueError, subprocess.SubprocessError) as e:
        out(f"driver error: {type(e).__name__}: {e}")
        rc = 3
    finally:
        for io in ios.values():
            io.close()
    out(f"{STEP_TITLE}: {step_line(rc)}")
    return rc


if __name__ == "__main__":
    import leg_stop
    leg_stop.install()
    import agent_walk
    with mode_table.recording(agent_walk.mask):
        sys.exit(main())
