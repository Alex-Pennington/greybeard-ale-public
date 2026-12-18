#!/usr/bin/env python3 -I
# SPDX-License-Identifier: GPL-3.0-or-later
"""A read-only tap on one station's own records, for the T6 video's subtitles (tools/t6_record.sh).

    python3 -I - [SECONDS] < tools/state_tap.py        (run on the station, over ssh; it writes no file there)

Each second it asks the core's line API (127.0.0.1:4100) for ale_calls and list, and reads what the key service has
added to its key log. It writes one JSON line to stdout for each change: {"t": this host's clock, "src": "ale_call" |
"msg" | "keylog", ...}. Only the read commands ale_calls and list are sent. It stops at SECONDS or when stdout closes.
"""
import json
import os
import socket
import sys
import time

API = ('127.0.0.1', 4100)
KEYLOG = '/var/lib/gale-key/keylog.jsonl'


def call(req):
    with socket.create_connection(API, 4) as s:
        s.sendall(json.dumps(req).encode() + b'\n')
        return json.loads(s.makefile().readline())


def emit(**kw):
    sys.stdout.write(json.dumps({'t': time.time(), **kw}, separators=(',', ':')) + '\n')
    sys.stdout.flush()


def main(argv):
    end = time.time() + float(argv[1]) if len(argv) > 1 else None
    calls, msgs, pos = {}, {}, None
    while end is None or time.time() < end:
        try:
            for c in call({'cmd': 'ale_calls'}).get('calls') or []:
                k = (c.get('claim'), c.get('placed'))
                sig = (c.get('state'), c.get('why'), c.get('channel'))
                if calls.get(k) != sig:
                    calls[k] = sig
                    emit(src='ale_call', claim=c.get('claim'), state=c.get('state'), why=c.get('why'), service=c.get('service'),
                         channel=c.get('channel'), placed=c.get('placed'), at=c.get('at'))
            for m in call({'cmd': 'list', 'limit': 50}).get('messages') or []:
                sig = (m.get('state'), m.get('sends'))
                if msgs.get(m.get('id')) != sig:
                    msgs[m.get('id')] = sig
                    emit(src='msg', id=m.get('id'), dir=m.get('direction'), state=m.get('state'), sends=m.get('sends'),
                         prec=m.get('prec'), body_len=len(m.get('body') or ''))
        except (OSError, ValueError):
            pass
        try:
            size = os.path.getsize(KEYLOG)
            if pos is None:
                pos = size   # the records of earlier runs are not this run's
            elif size > pos:
                with open(KEYLOG, 'rb') as f:
                    f.seek(pos)
                    data = f.read(size - pos)
                pos = size
                for line in data.decode(errors='replace').splitlines():
                    try:
                        r = json.loads(line)
                    except ValueError:
                        continue
                    emit(src='keylog', event=r.get('event'), utc=r.get('utc'), seconds=r.get('seconds'), by=r.get('by'))
        except OSError:
            pass
        time.sleep(1.0)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(['-'] + sys.argv[1:]))
    except BrokenPipeError:
        sys.exit(0)
