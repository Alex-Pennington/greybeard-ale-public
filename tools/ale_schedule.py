#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pick the ale-scan plan for now from a net schedule (tools/checkerboard.py output).

Schedule lines: "DAY HHMM PLAN MODE  # comment", DAY one of SUN..SAT, HHMM in UTC.
A slot runs from its time until the next slot's time (wrapping round the week).

  ale_schedule.py SCHEDULE now    -> prints "PLAN MODE STOP_UNIX" for the current slot
  ale_schedule.py SCHEDULE week   -> the week's slots, in order (no frequencies)
"""
import datetime
import sys

DAYS = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]  # Python weekday() order


def load(path):
    slots = []
    for line in open(path):
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        day, hhmm, plan, mode = line.split()[:4]
        minute = DAYS.index(day) * 1440 + int(hhmm[:2]) * 60 + int(hhmm[2:])
        slots.append((minute, plan, mode, f"{day} {hhmm}Z"))
    slots.sort()
    return slots


def current(slots, now):
    week_min = now.weekday() * 1440 + now.hour * 60 + now.minute
    idx = max((i for i, s in enumerate(slots) if s[0] <= week_min), default=len(slots) - 1)
    nxt = slots[(idx + 1) % len(slots)]
    delta = (nxt[0] - week_min) % (7 * 1440) or 7 * 1440
    stop = now.replace(second=0, microsecond=0) + datetime.timedelta(minutes=delta)
    return slots[idx], stop


def main():
    if len(sys.argv) != 3 or sys.argv[2] not in ("now", "week"):
        sys.exit(__doc__)
    slots = load(sys.argv[1])
    if sys.argv[2] == "week":
        for m, plan, mode, label in slots:
            print(f"{label} {mode:4s} {plan.rsplit('/', 1)[-1]}")
        return
    now = datetime.datetime.now(datetime.timezone.utc)
    (m, plan, mode, label), stop = current(slots, now)
    print(f"{plan} {mode} {stop.timestamp():.0f}")


if __name__ == "__main__":
    main()
