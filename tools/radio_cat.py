#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""radio_cat: a two-way CAT line helper for ale-scan --source cat-audio (issue #172, route (b)).

  python3 -I tools/radio_cat.py serve --data-file radios/pcr2500.json --port /dev/serial/by-id/...

ROUTE (b) TEST PATH, A DEPARTURE FROM THE STATION'S DESIGN. docs/cat-hamlib.md says only the station controller
writes CAT. On this route ale-scan becomes a second CAT writer: it tunes a receive-only radio (the IC-PCR2500)
through this helper while it decodes the radio's audio. This helper exists for that test, on a receive-only row only, and does not change the rule
for any other radio or station. docs/cat-hamlib.md, "Route (b) test path", says the same.

The radio is driven only by tools/radio_drivers.py (open_driver on the data file): the family's guard and allow-list
apply to every frame, and the PCR family stays one copy, in Python. The data file is parsed as a receive-only row's
(transmit=False). Nothing here keys; no family has a keying command in its allow-list.

On start: the data file is parsed and the port opened; a set-only radio is identified (radio_drivers IcomPCR.identify:
G300 from either auto update state, H101, G300, G0? and J4100, the squelch opened). For icom-pcr, --filter 2.8|6 selects the
filter in kHz for every K0 (default 2.8). After identification the main receiver options are applied once in this order:
--volume 0-255 (AF volume, J40), --if-shift -1270..1270 (Hz in steps of 10, J43), --att on|off (attenuator, J47)
and --agc on|off (J45). Each requires G000. Omitted options leave their settings unchanged. Then one line on stdout:

  ready set-only cat_p95_ms=N after_set_ms=M     the data file's measured CAT p95 and settle (settle_s.cat, after_set)
  ready set-only not-measured after_set_ms=M     settle_s.cat is null: the walk has not measured the radio yet
  ready read-back after_set_ms=M                 a family that reads back (tune() sets and reads back)
  fail WHY                                       and exit 2: nothing more is read

Then one request a line on stdin, one answer a line on stdout, in order:

  set HZ    a set-only radio: one set (radio_drivers set(hz, "DIG"), confirmed by the radio's G000):
                ok set-only cat_ms=N
            any other: tune(hz, "DIG") and the read back compared:   ok read-back cat_ms=N
            cat_ms is the set alone: the K0 write to G000 (what the walk's measure step times), or the tune and its
            read back. With --volume-map instead of --volume, the default is applied at startup
            if supplied. A change in mapped AF volume requires a G000-confirmed J40 before K0.
            Failure:   fail WHY   (and the helper goes on: the next request is answered)
  quit      the port closed, exit 0. End of stdin does the same.

The settle (settle_s.after_set) is not slept here: ale-scan discards the audio of it. WHY never carries a frequency,
the port or the data file's path. Exit: 0 after quit or end of stdin; 2 refused at start.
"""
import argparse
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import radio_drivers  # noqa: E402

EXIT_OK, EXIT_REFUSED = 0, 2


def say(out, line):
    out.write(line + "\n")
    out.flush()


def ms(s):
    return int(round(s * 1000))


def private(text, port, data_file):
    for v, name in ((port, "the CAT port"), (data_file, "the data file")):
        if v:
            text = text.replace(v, name)
    return text


def read_volume_map(path):
    volumes = {}
    try:
        with open(path, encoding="utf-8") as f:
            for number, line in enumerate(f, 1):
                fields = line.partition("#")[0].split()
                if not fields:
                    continue
                if len(fields) != 2:
                    raise radio_drivers.Refused(f"volume map line {number}: expected HZ or default and volume")
                dial, value = fields
                if dial != "default":
                    if not dial.isascii() or not dial.isdigit() or len(dial) > 9:
                        raise radio_drivers.Refused(f"volume map line {number}: expected whole Hz")
                    dial = int(dial)
                    radio_drivers.check_hz(dial)
                if dial in volumes:
                    raise radio_drivers.Refused(f"volume map line {number}: duplicate entry")
                if not value.isascii() or not value.isdigit() or len(value) > 3 or int(value) > 255:
                    raise radio_drivers.Refused(f"volume map line {number}: expected volume 0-255")
                volumes[dial] = int(value)
    except (OSError, UnicodeError):
        raise radio_drivers.Refused("cannot read volume map as UTF-8")
    return volumes


def open_radio(data_file, port, opener=None, *, volume=None, mapped=False, if_shift=None, att=None, agc=None):
    """(driver, spec, ready line). Refused or CatError when the file, the port or the identify fails."""
    try:
        with open(data_file, "rb") as f:
            spec = radio_drivers.parse_radio_file(f.read(), os.path.basename(data_file), transmit=False)
    except OSError as e:
        raise radio_drivers.Refused(f"the data file cannot be read ({e.strerror})")
    if mapped and spec["family"] != "icom-pcr":
        raise radio_drivers.Refused("--volume-map requires icom-pcr")
    drv = (opener or (lambda s, p: radio_drivers.open_driver(s, p)))(spec, port)
    try:
        drv.after_set_s = 0  # ale-scan discards the settle's audio; nothing sleeps here
        settle = spec["settle_s"]
        after = f"after_set_ms={ms(settle['after_set'])}"
        if radio_drivers.is_set_only(spec):
            drv.identify()
            if volume is not None:
                drv.set_volume(volume)
            if if_shift is not None:
                drv.set_if_shift(if_shift)
            if att is not None:
                drv.set_att(att)
            if agc is not None:
                drv.set_agc(agc)
            cat = settle.get("cat")
            ready = f"ready set-only {'not-measured' if cat is None else f'cat_p95_ms={ms(cat)}'} {after}"
        else:
            ready = f"ready read-back {after}"
    except Exception:
        drv.close()
        raise
    return drv, spec, ready


def answer(drv, spec, hz, filter_khz="2.8"):
    """The answer line to one set request."""
    if radio_drivers.is_set_only(spec):
        return f"ok set-only cat_ms={ms(drv.set(hz, 'DIG', filter_khz=filter_khz))}"
    t0 = time.monotonic()
    got = drv.tune(hz, "DIG")
    took = time.monotonic() - t0
    if got != (hz, "DIG"):
        raise radio_drivers.CatError("the dial read back differs" if got[0] != hz else f"the mode read back {got[1]}")
    return f"ok read-back cat_ms={ms(took)}"


def serve(data_file, port, stdin=None, out=None, opener=None, *,
          filter_khz="2.8", volume=None, volume_map=None, if_shift=None, att=None, agc=None):
    stdin, out = stdin or sys.stdin, out or sys.stdout
    try:
        if volume_map is not None and volume is not None:
            raise radio_drivers.Refused("--volume and --volume-map cannot be combined")
        volumes = read_volume_map(volume_map) if volume_map is not None else {}
        default = volumes.get("default")
        last_volume = volume if volume_map is None else default
        drv, spec, ready = open_radio(data_file, port, opener, volume=last_volume, mapped=volume_map is not None,
                                      if_shift=if_shift, att=att, agc=agc)
    except (radio_drivers.Refused, radio_drivers.CatError) as e:
        say(out, "fail " + private(str(e), port, data_file))
        return EXIT_REFUSED
    except ImportError:
        say(out, "fail pyserial is not installed (python3 -c 'import serial' fails)")
        return EXIT_REFUSED
    try:
        say(out, ready)
        for line in stdin:
            words = line.split()
            if words == ["quit"]:
                break
            if len(words) != 2 or words[0] != "set" or not words[1].isdigit() or len(words[1]) > 9:
                say(out, "fail the request is set HZ or quit")
                continue
            try:
                hz = int(words[1])
                if volumes:
                    radio_drivers.check_hz(hz)
                    target = volumes.get(hz, default)
                    if target is not None and target != last_volume:
                        drv.set_volume(target)
                        last_volume = target
                say(out, answer(drv, spec, hz, filter_khz))
            except (radio_drivers.Refused, radio_drivers.CatError) as e:
                say(out, "fail " + private(str(e), port, data_file))
    finally:
        drv.close()
    return EXIT_OK


def main(argv=None, stdin=None, out=None):
    ap = argparse.ArgumentParser(prog="radio_cat.py", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve")
    s.add_argument("--data-file", required=True)
    s.add_argument("--port", required=True)
    s.add_argument("--filter", dest="filter_khz", choices=radio_drivers.PCR_FILTERS, default="2.8",
                   help="PCR filter in kHz (default 2.8)")
    s.add_argument("--volume", type=int, choices=range(256), metavar="0-255", help="PCR main AF volume")
    s.add_argument("--volume-map", metavar="FILE", help="PCR AF volume by dial in Hz, instead of --volume")
    s.add_argument("--if-shift", type=int, choices=radio_drivers.PCR_IF_SHIFTS, metavar="HZ",
                   help="PCR main IF shift in Hz (-1270 to 1270 in steps of 10)")
    s.add_argument("--att", choices=radio_drivers.PCR_SWITCHES, help="PCR main attenuator")
    s.add_argument("--agc", choices=radio_drivers.PCR_SWITCHES, help="PCR main AGC")
    try:
        a = ap.parse_args(argv)
    except SystemExit as x:
        return EXIT_OK if x.code == 0 else EXIT_REFUSED
    return serve(a.data_file, a.port, stdin, out, filter_khz=a.filter_khz, volume=a.volume,
                 volume_map=a.volume_map, if_shift=a.if_shift, att=a.att, agc=a.agc)


if __name__ == "__main__":
    sys.exit(main())
