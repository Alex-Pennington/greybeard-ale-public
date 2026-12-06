#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""core-channels: load the message core's channel labels from the station's channel table.

Layer: Network management (the data fill of the core's Network-layer channel plan). The core
keeps channel labels only (the core's docs/api.md, "Services": name, label, service, use,
ant_rx, ant_tx; never a frequency or a mode). Frequencies and modes are the station
controller's channel table of record (docs/station-controller.md, "The channel table";
tools/channels.py). The core names every channel it shows by the designator in its plan, and
an empty plan makes gale-web show "unlisted" for every channel the scanner visits. This tool
fills the plan with channel_put, one designator at a time: name, label, service, and use,
ant_rx and ant_tx when the table of record gives them. It never sends a frequency or a mode.

Sources, read from the station's private copies only (never from the repo):
  *.plan             the record and voice lines' HZ:LABEL tokens (ale-scan plans,
                     tools/checkerboard.py output), and the chan lines (chan HZ LABEL
                     SERVICE ..., each a channel of the service it names). A label that is
                     not a designator
                     (1 to 12 letters, digits or -, with a letter) is left out.
  checkerboard.json  its "designators" table, designator -> dial Hz (tools/checkerboard.py)
  DIR                every *.plan and checkerboard.json in DIR and in DIR/net_plans

Each row's service (docs/services.md; the core's docs/api.md, "Services": channel_put needs
service, and the core refuses one that names no table):
  - a chan line names its own;
  - a plan's "service NAME" line (or "world NAME", read as it for one release) is the
    service of that plan's record and voice rows; "both" is never a service;
  - any other row takes --service S.
A row's own service is never replaced by --service. A row with none is not loaded, and is
named. A designator the sources put in two services is refused and named. No service's
name is in this code: the tables say which there are.

A row the core already holds in another service is not moved. The service decides the
transmit rules (bands, station ID, caps, automatic modes), and the core answers a move with
"replaced" and nothing more. So --apply compares each row's service with the one the core
holds (channels_list gives it): a row held in another service is not sent, and is named with
the service it is held in. --move-service sends it, and the output then says "service
changed from what the core held". A row the core holds with no service is given its own. A
core whose rows carry no `service` at all does not say what it holds: its rows are not sent
either, and nothing is read from `world`.

A service's park channel (--park FILE, with --service S): the label S's table names as
receive.park_channel (read through the one loader, tools/services.py; --services-dir) is
loaded as a row of S, when gale-rx's park.txt (hz = N) holds a dial. With no table for S, no
park_channel in it, or no dial in FILE, nothing is sent.

The dials the plan sources carry never leave this tool. They are read only to check that the
sources agree: a designator the sources give two frequencies more than 50 Hz apart is refused
and named, and two designators within 50 Hz are named as sharing one.

Frequencies are CUI. This tool never prints or sends one: its output names designators,
services and counts only, and the core never returns a frequency (channel_put,
channels_list). A refusal of the core's whose text holds a number is not shown.

  core_channels.py SOURCE... [--service S]           what would load (names and counts)
  core_channels.py SOURCE... --check                 which designators the core lacks, and
                                                     which it holds with no service or in
                                                     another service (read only; exit 3 on
                                                     any of them)
  core_channels.py SOURCE... --service S --apply     load them with channel_put
  core_channels.py SOURCE... --service S --apply --move-service
                                                     and move the rows held in another service
  core_channels.py --service S --park FILE --apply   load S's park dial
  core_channels.py --channels-dir DIR --apply        load the channel table of record (tools/channels.py):
                                                     every row with its own service, the stage 2 source

--apply sends use and the tuner ports only for a row of the table of record that carries
them; otherwise the core keeps the ones it holds. A designator already held with the same
label, service, use and ports comes back "same" from the core.
Standard library only.
"""
import argparse
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gale_msg  # noqa: E402
import services  # noqa: E402  (the one loader of the service tables)

MATCH_HZ = 50  # the core's ChannelPlan::designator_for tolerance
DESIGNATOR = re.compile(r"^[A-Z0-9-]{1,12}$")
LOW_HZ, HIGH_HZ = 100_000, 3_000_000_000  # a dial a plan source may carry
EXTRAS = ("use", "ant_rx", "ant_tx")  # what a row of the table of record may add to channel_put


FREQ_SHAPE = re.compile(r"(?<![A-Z0-9.])\d+(MHZ|KHZ|HZ|MC|KC)(?![A-Z])")


def is_designator(s):
    """The core's valid_designator (channels.cpp): 1 to 12 letters, digits or -, with a
    letter, and not shaped like a frequency (compose.cpp looks_like_frequency: with no
    '.' allowed, only its unit rule can apply, e.g. 7MHZ or 5KC)."""
    return bool(DESIGNATOR.match(s)) and any(c.isalpha() for c in s) and not FREQ_SHAPE.search(s)


def is_service(s):
    """A service's name by the tables' rule (docs/services.md): never "both"."""
    return isinstance(s, str) and bool(services.NAME_RE.match(s)) and s not in services.NOT_NAMES


def plan_rows(path):
    """((designator, hz, service or None), ...) and how many chan lines were left out for a
    service that is not a service name. From a plan's record and voice lines, whose service is
    the plan's own "service NAME" (or "world NAME") line when it has one, and from its chan
    lines, which name their own. Label case is folded up."""
    rows, bad = [], 0
    with open(path, encoding="utf-8", errors="replace") as f:
        lines = [line.split("#", 1)[0].split() for line in f]
    # A plan that carries service and world lines with different values names none
    # (docs/services.md, "The loader", rule 5).
    said = {t[1] for t in lines if len(t) == 2 and t[0] in ("service", "world") and is_service(t[1])}
    own = said.pop() if len(said) == 1 else None
    for t in lines:
        if not t:
            continue
        if t[0] == "chan" and len(t) >= 4:
            try:
                h = int(t[1])
            except ValueError:
                continue
            if is_service(t[3]):
                rows.append((t[2].strip().upper(), h, t[3]))
            else:
                bad += 1
        elif t[0] in ("record", "voice"):
            for tok in t[1:]:
                hz, sep, label = tok.partition(":")
                if not sep:
                    continue
                try:
                    h = int(hz)
                except ValueError:
                    continue
                rows.append((label.strip().upper(), h, own))
    return rows, bad


def checkerboard_rows(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    d = data.get("designators") if isinstance(data, dict) else None
    if not isinstance(d, dict):
        raise ValueError("no designators table")
    out = []
    for name, hz in d.items():
        if isinstance(hz, (int, float)) and not isinstance(hz, bool):
            out.append((str(name).strip().upper(), int(round(hz)), None))
    return out, 0


class ParkError(Exception):
    """Why the park dial cannot be loaded. Never holds a frequency."""


def park_row(path, service, directory=None, owner_uid=0):
    """(label, hz, service): the park dial in gale-rx's park.txt (hz = N, as tools/gale_rx.py
    read_park reads it) as a channel row of `service`, under the label the service's table
    names as receive.park_channel. Raises ParkError."""
    services.load_all(directory, owner_uid=owner_uid, caller="core-channels", quiet=True)
    try:
        table = services.get(service)
    except services.ServiceError as e:
        raise ParkError(str(e)) from None
    label = table["receive"]["park_channel"]
    if not label:
        raise ParkError(f"service {service} names no park channel (receive.park_channel): the park dial is not loaded")
    label = label.strip().upper()
    if not is_designator(label):
        raise ParkError(f"service {service}'s park channel is not a designator the core takes "
                        "(1 to 12 letters, digits or -, with a letter)")
    name = os.path.basename(path)
    hz = None
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                k, sep, v = line.split("#", 1)[0].partition("=")
                if sep and k.strip().lower() == "hz":
                    hz = v.strip()
    except OSError:
        raise ParkError(f"{name}: cannot be read") from None
    if hz is None or not re.fullmatch(r"[0-9]{6,9}", hz) or not LOW_HZ <= int(hz) <= HIGH_HZ:
        raise ParkError(f"{name}: no dial (hz = N, whole Hz)")
    return label, int(hz), service


def source_files(sources):
    files = []
    for s in sources:
        if os.path.isdir(s):
            for d in (s, os.path.join(s, "net_plans")):
                files += sorted(glob.glob(os.path.join(d, "*.plan")))
                cb = os.path.join(d, "checkerboard.json")
                if os.path.isfile(cb):
                    files.append(cb)
        else:
            files.append(s)
    seen, out = set(), []
    for f in files:
        k = os.path.realpath(f)
        if k not in seen:
            seen.add(k)
            out.append(f)
    return out


def build(sources, service=None, park=None, table_rows=(), extras=None):
    """The table to load. service: the service of every row whose source names none. park: a
    (label, hz, service) row from park_row, or None. extras: designator -> {use, ant_rx,
    ant_tx} from the table of record. Returns a dict:
      channels     designator -> hz (never printed, never sent)
      services     designator -> service, for every row that has one
      extras       designator -> what channel_put also carries for it
      unserved     designators with no service: not loaded
      files        how many files were read
      unreadable   [file name, ...] (the base name, and why, never a value)
      skipped      labels left out (not a designator, out of range, or a chan line whose
                   service is not a service name): count
      refused      designators given two frequencies more than MATCH_HZ apart
      two_services designators the sources put in two services
      shared       [(designator, designator), ...] within MATCH_HZ of each other
      park         the park row's designator, or None
    """
    seen, svc = {}, {}
    unreadable, skipped, n = [], 0, 0
    found = []
    for f in source_files(sources):
        try:
            rows, bad = checkerboard_rows(f) if f.endswith(".json") else plan_rows(f)
        except (OSError, ValueError) as e:
            unreadable.append(f"{os.path.basename(f)}: {type(e).__name__}")
            continue
        n += 1
        skipped += bad
        found += rows
    if park:
        n += 1
        found.append(park)
    found += list(table_rows)
    for name, hz, own in found:
        if not is_designator(name) or not LOW_HZ <= hz <= HIGH_HZ:
            skipped += 1
            continue
        seen.setdefault(name, set()).add(hz)
        svc.setdefault(name, set()).add(own)
    # A row's service: the one its sources name, else the command line's. A source that names
    # none does not contradict one that does; two different names do.
    channels, refused, two, of = {}, [], [], {}
    for name, hzs in sorted(seen.items()):
        own = svc[name] - {None}
        if max(hzs) - min(hzs) > MATCH_HZ:
            refused.append(name)
        elif len(own) > 1:
            two.append(name)
        else:
            channels[name] = min(hzs)
            of[name] = own.pop() if own else service
    names = sorted(channels)
    shared = [(a, b) for i, a in enumerate(names) for b in names[i + 1:]
              if abs(channels[a] - channels[b]) <= MATCH_HZ]
    extras = {str(k).upper(): dict(v) for k, v in (extras or {}).items() if str(k).upper() in channels}
    return {"channels": channels, "services": {k: v for k, v in of.items() if v}, "extras": extras,
            "unserved": [k for k in names if not of[k]], "files": n, "unreadable": unreadable,
            "skipped": skipped, "refused": refused, "two_services": two, "shared": shared,
            "park": park[0] if park else None}


NO_SERVICE = "no service, not loaded (give --service S): "


def summary(t):
    lines = [f"{len(t['channels'])} designators from {t['files']} files: {' '.join(sorted(t['channels'])) or '-'}"]
    for svc in sorted(set(t["services"].values())):
        lines.append(f"service {svc}: " + " ".join(sorted(k for k, v in t["services"].items() if v == svc)))
    if t["unserved"]:
        lines.append(NO_SERVICE + " ".join(t["unserved"]))
    if t["skipped"]:
        lines.append("labels left out (not a designator, out of range, or a chan line whose service is "
                     f"not a service name): {t['skipped']}")
    if t["refused"]:
        lines.append(f"refused, two frequencies more than {MATCH_HZ} Hz apart: {' '.join(t['refused'])}")
    if t["two_services"]:
        lines.append(f"refused, named in two services: {' '.join(t['two_services'])}")
    if t["shared"]:
        lines.append("share a dial (one channel under two designators): "
                     + " ".join(f"{a}={b}" for a, b in t["shared"]))
    also = sorted({b if a == t["park"] else a for a, b in t["shared"] if t["park"] in (a, b)})
    if also:
        lines.append(f"the park dial is also {' '.join(also)}: the controller tunes a park only when one row "
                     "holds its dial (name that channel as the service's park_channel)")
    for u in t["unreadable"]:
        lines.append(f"unreadable: {u}")
    return lines


def core_rows(port):
    """({designator: its channels_list row}, "") or (None, why)."""
    r = gale_msg.request(port, {"cmd": "channels_list"})
    if not r.get("ok"):
        return None, str(r.get("error") or "channels_list failed")
    return {str(c.get("name", "")).upper(): c for c in r.get("channels") or [] if isinstance(c, dict)}, ""


def held_service(row):
    """The service the core holds a row in: its name; "" when it holds the row with none; None
    when the core does not say (a channels_list row with no `service`: a core from before its
    rows carried one). Never read from `world`, which such a core mapped."""
    if not isinstance(row, dict) or "service" not in row:
        return None
    return str(row.get("service") or "").strip()


def service_shown(name):
    """A held service's name for the output: only a name the tables' rule takes."""
    return name if is_service(name) else "not a service's name"


def why_shown(error):
    """The core's reason for a refusal, for the output: never one that holds a number of four
    digits or more, which could be a frequency."""
    text = " ".join(str(error or "").split())[:120]
    if not text:
        return "no reason given"
    return "the core's reason named a number; not shown" if re.search(r"\d{4}", text) else text


def check(t, port):
    held, err = core_rows(port)
    if held is None:
        return [f"core: {err}"], 1
    want = set(t["channels"])
    missing = sorted(want - set(held))
    both = sorted(want & set(held))
    # The service the core holds each row in. A row's own (t["services"]) is compared with it;
    # a row whose source names none, with no --service, has nothing to compare.
    unsaid = [n for n in both if held_service(held[n]) is None]
    no_service = [n for n in both if held_service(held[n]) == ""]
    differs = [n for n in both if held_service(held[n]) and t["services"].get(n)
               and held_service(held[n]) != t["services"][n]]
    lines = [f"core holds {len(held)} channels; {len(both)} of {len(want)} from the plan",
             f"missing from the core: {' '.join(missing) or 'none'}"]
    if no_service:
        lines.append(f"no service in the core: {' '.join(no_service)} (the controller tunes no such row; --apply "
                     "gives each its service)")
    if unsaid:
        lines.append(f"the core does not say the service of: {' '.join(unsaid)} (its channels_list rows carry "
                     "none: a core from before they did)")
    if differs:
        lines.append(f"service differs from what the core holds: {' '.join(differs)} (--apply does not move them "
                     "without --move-service)")
    return lines, 0 if not (missing or no_service or unsaid or differs) else 3


def apply(t, port, move=False):
    """move: also send a row the core holds in another service (--move-service). Without it
    such a row is not sent: its service decides its transmit rules."""
    held, err = core_rows(port)
    if held is None:
        return [f"core: {err}", "nothing sent"], 1
    counts, failed, ignored = {}, {}, []
    other, unsaid, changed = {}, [], []
    for name in sorted(t["services"]):
        # The core's label entry only (its docs/api.md, channel_put): never a frequency or a mode.
        # Every designator fits the core's everyday-label rule, so the label is the designator.
        req = {"cmd": "channel_put", "name": name, "label": name, "service": t["services"][name]}
        req.update({k: v for k, v in t.get("extras", {}).get(name, {}).items() if k in EXTRAS})
        if name in held:
            has_service = held_service(held[name])
            if has_service is None and not move:
                unsaid.append(name)
                continue
            if has_service and has_service != req["service"]:
                if not move:
                    other.setdefault(service_shown(has_service), []).append(name)
                    continue
                changed.append(name)
        r = gale_msg.request(port, req)
        if not r.get("ok"):
            failed.setdefault(why_shown(r.get("error")), []).append(name)
            continue
        res = str(r.get("result") or "?")
        counts[res] = counts.get(res, 0) + 1
        if r.get("ignored"):
            ignored.append(name)
    lines = [f"channel_put: {', '.join(f'{k} {v}' for k, v in sorted(counts.items())) or 'nothing sent'}"]
    if ignored:
        lines.append(f"the core ignored fields of: {' '.join(ignored)} (nothing here sends a frequency or a mode)")
    sent = [n for n in changed if not any(n in names for names in failed.values())]
    if sent:
        lines.append(f"service changed from what the core held: {' '.join(sent)}")
    for has_service, names in sorted(other.items()):
        lines.append(f"refused, service differs from what the core holds ({has_service}): {' '.join(names)}")
    if unsaid:
        lines.append(f"refused, the core does not say which service it holds: {' '.join(unsaid)}")
    if other or unsaid:
        lines.append("those rows were not sent: a row's service decides its transmit rules (--move-service "
                     "sends them, each into the service this run gives it)")
    for why, names in sorted(failed.items()):
        lines.append(f"refused by the core: {' '.join(names)} ({why})")
    return lines, 0 if not (failed or t["unserved"] or other or unsaid) else 1


def main(argv=None, owner_uid=0):
    """owner_uid: who must own the service tables (root; the tests pass their own)."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("sources", nargs="*", help="plan files, checkerboard.json, or a directory holding them")
    ap.add_argument("--core-port", type=int, default=4100)
    ap.add_argument("--service", metavar="S", help="the service of every row whose source names none")
    ap.add_argument("--park", metavar="FILE",
                    help="gale-rx's park.txt: its dial is loaded as --service's park channel (receive.park_channel)")
    ap.add_argument("--services-dir", metavar="DIR", help=f"the service tables, for --park (default "
                    f"${services.DIR_ENV}, else {services.DEFAULT_DIR})")
    ap.add_argument("--channels-dir", metavar="DIR",
                    help="the channel table of record (tools/channels.py): each row with its file's service")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--check", action="store_true", help="compare with the core's table (read only)")
    g.add_argument("--apply", action="store_true", help="load the table into the core (channel_put)")
    ap.add_argument("--move-service", action="store_true",
                    help="with --apply: also send a row the core holds in another service (without it such a "
                         "row is not sent, since its service decides its transmit rules)")
    a = ap.parse_args(argv)
    if a.move_service and not a.apply:
        ap.error("--move-service is for --apply")
    if a.service is not None and not is_service(a.service):
        ap.error("--service: a service's name (a-z, 0-9 and -, starting with a letter, at most 16; never both)")
    if a.park and not a.service:
        ap.error("--park needs --service S: the park dial is a channel of one service")
    if not a.sources and not a.park and not a.channels_dir:
        ap.error("give a SOURCE, --channels-dir DIR, or --park FILE with --service S")
    table_rows, extras = [], {}
    if a.channels_dir:
        import channels
        tables = channels.load_all(a.channels_dir, owner_uid=owner_uid)
        for name, why in channels.refused():
            print(f"channel table {name} refused: {why}")
        table_rows = [(r["label"].upper(), r["dial_hz"], r["service"]) for rows in tables.values() for r in rows]
        extras = {r["label"].upper(): {k: r[k] for k in EXTRAS if k in r} for rows in tables.values() for r in rows}
    park = None
    if a.park:
        try:
            park = park_row(a.park, a.service, a.services_dir, owner_uid)
        except ParkError as e:
            print(f"park: {e}\nnothing sent")
            return 2
    t = build(a.sources, a.service, park, table_rows, extras)
    out = summary(t)
    if park:
        if park[0] in t["channels"]:
            out.append(f"park: {park[0]}, a channel of service {a.service} ({os.path.basename(a.park)})")
        else:
            out.append(f"park: {park[0]} is not loaded (refused above)")
    rc = 0
    if not t["channels"]:
        out.append("nothing to load")
        rc = 2
    elif a.check:
        more, rc = check(t, a.core_port)
        out += more
    elif a.apply:
        more, rc = apply(t, a.core_port, a.move_service)
        out += more
    if park and park[0] not in t["channels"]:
        rc = rc or 1  # the park dial was asked for and is not in the table
    print("\n".join(out))
    return rc


if __name__ == "__main__":
    sys.exit(main())
