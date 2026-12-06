#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""gale-msg: talk to the message core (appliance-core) on this machine.

The terminal's Messages code, kept apart from the screen layout as gale_ctl.py is.
The core keeps the message store, the precedence queue (Z, O, P, R) and the acks;
it listens on 127.0.0.1 only and takes one flat JSON object per line, answering
each with one JSON line:

  {"cmd":"status"} | {"cmd":"list","limit":N} | {"cmd":"get","id":ID}
  {"cmd":"send","to":STATION,"prec":"Z|O|P|R","body":TEXT}

and the guided compose calls (the core's docs/api.md, in the core repo's
src/appliance-core): compose_templates, compose_form, compose_check, compose_send,
compose_advise, queue and log. A draft is the template, an optional procedure and the
field values by key, sent as flat keys of the one request.

The level-zero forms (the core's docs/forms.md): form_list, form_get, form_check,
form_submit, form_template_get, form_template_put and form_template_reset; first start
(setup_status); and the member's keymaster choice (keymaster_list, keymaster_accept,
keymaster_refuse, rally_status). gale_term.py decides when each is sent.

This module never touches the radio, the scanner or the engine. Standard library only.

  python3 -I tools/gale_msg.py --core-port 4100 status
  python3 -I tools/gale_msg.py --core-port 4100 list 10
  python3 -I tools/gale_msg.py --core-port 4100 send B R "TEST MESSAGE"
"""
import argparse
import json
import os
import re
import socket
import sys

HOST = "127.0.0.1"       # the core listens on loopback only; so does this client
TIMEOUT_S = 1.0          # the terminal polls once a second: a slow core must not hold the screen
ADVISE_TIMEOUT_S = 12.0  # compose_advise waits up to 10 s for a --advisor helper (docs/api.md)
DRAFT_SKIP = ("cmd", "template", "procedure")  # what the core does not read as a field value
MAX_REPLY = 1024 * 1024
MAX_BODY = 8192          # the core's own limit (kMaxBody)
PRECS = {"Z": "FLASH", "O": "IMMEDIATE", "P": "PRIORITY", "R": "ROUTINE"}
# ---- addresses: the core's rules, the one place these tools check them -------------------
# A station (an ALE address): 1-16 characters of A-Z, 0-9 and '-'. An RI (routing indicator):
# 3-12 characters of A-Z, 0-9 and '-', at least one letter, no leading or trailing '-'.
# scripts/install_core.sh checks --own-address by the same station rule.
STATION = re.compile(r"^[A-Z0-9-]{1,16}$")
RI = re.compile(r"^(?=[A-Z0-9-]*[A-Z])[A-Z0-9](?:[A-Z0-9-]{1,10})[A-Z0-9]$")


def is_station(s):
    """True when s is a station (ALE) address as the core takes it: 1-16 of A-Z, 0-9, '-'.
    Exact: no case folding, no trimming."""
    return isinstance(s, str) and STATION.fullmatch(s) is not None


def is_ri(s):
    """True when s is a routing indicator as the core takes it: 3-12 of A-Z, 0-9, '-', at
    least one letter, not starting or ending with '-'. Exact: no case folding, no trimming."""
    return isinstance(s, str) and RI.fullmatch(s) is not None


# ---- services (#18 section 2) -------------------------------------------------------------
# There is no station transmit world: a send carries its own service, and the core's routing
# is the only guard between services. A send names its service with `service`, or takes its
# destination's from the core's address book (the core's docs/api.md, "Services"). The tables
# are read by the one loader, tools/services.py; nothing here names a service.


def request(port, req, timeout=TIMEOUT_S):
    """Send one request; return the reply as a dict. Never raises: a failure is
    {"ok": False, "error": ...}."""
    if not port:
        return {"ok": False, "error": "no message core (no --core-port)"}
    line = json.dumps(req, separators=(",", ":"), ensure_ascii=True)
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    buf = b""
    try:
        s.connect((HOST, int(port)))
        s.sendall(line.encode("ascii") + b"\n")
        while b"\n" not in buf and len(buf) < MAX_REPLY:
            chunk = s.recv(65536)
            if not chunk:
                break
            buf += chunk
    except ConnectionRefusedError:
        return {"ok": False, "error": "message core not running on that port"}
    except (OSError, socket.timeout, ValueError) as e:
        return {"ok": False, "error": f"message core: {type(e).__name__}"}
    finally:
        s.close()
    if b"\n" not in buf:
        return {"ok": False, "error": "no reply from message core"}
    try:
        r = json.loads(buf.split(b"\n", 1)[0].decode("utf-8", "replace"))
    except ValueError:
        return {"ok": False, "error": "message core sent a bad reply"}
    return r if isinstance(r, dict) else {"ok": False, "error": "message core sent a bad reply"}


def status(port):
    return request(port, {"cmd": "status"})


def listing(port, n):
    return request(port, {"cmd": "list", "limit": int(n)})


def send(port, to, prec, body, service=None):
    """send; service, when given, is the message's (else the core takes the destination's)."""
    req = {"cmd": "send", "to": to, "prec": prec, "body": body}
    if service:
        req["service"] = service
    return request(port, req)


def compose_templates(port):
    """The templates and procedures for a "new message" picker."""
    return request(port, {"cmd": "compose_templates"})


def compose_form(port, template, procedure=None):
    """The fields of one template (in its usual procedure, or the one given)."""
    req = {"cmd": "compose_form", "template": template}
    if procedure:
        req["procedure"] = procedure
    return request(port, req)


def draft(cmd, template, procedure, values, **extra):
    """One flat request: cmd, template, procedure when given, then every field value.
    A value under cmd, template or procedure is not a field and is left out."""
    req = {"cmd": cmd, "template": template}
    if procedure:
        req["procedure"] = procedure
    for k, v in (values or {}).items():
        if k not in DRAFT_SKIP and k not in extra:
            req[str(k)] = str(v)
    req.update({k: str(v) for k, v in extra.items() if v is not None})
    return req


def compose_check(port, template, values, procedure=None):
    """The issues for a draft; with no errors, ready and the whole message as preview."""
    return request(port, draft("compose_check", template, procedure, values))


def compose_send(port, template, values, procedure=None):
    """Queue a draft. The core refuses it, with the issues, while any error stands."""
    return request(port, draft("compose_send", template, procedure, values))


def compose_advise(port, template, values, field=None, procedure=None, kind="explain", question=None,
                   timeout=ADVISE_TIMEOUT_S):
    """Plain-word help on one field, or on the whole draft when field is empty."""
    return request(port, draft("compose_advise", template, procedure, values, kind=kind, field=field or None,
                               question=question or None), timeout)


def queue(port, n=100):
    """Outgoing messages not yet sent, in the order they will go."""
    return request(port, {"cmd": "queue", "limit": int(n)})


def log(port, after=0, n=100):
    """The activity log after event `after`, oldest first; pass the reply's last next time."""
    return request(port, {"cmd": "log", "after": int(after), "limit": int(n)})


# ---- level-zero forms, first start, keymasters (the core's docs/api.md, docs/forms.md) ----
# A form's field values go at the top level of the request, beside cmd and form. These
# functions never log, print or keep a value: a secret field (a frequency, a passphrase)
# passes through the request and nowhere else.

FORM_SKIP = ("cmd", "form")  # what the core does not read as a field value


def form_request(cmd, form, values=None, **extra):
    """One flat form request: cmd, form, then every field value as a string."""
    req = {"cmd": cmd, "form": str(form)}
    for k, v in (values or {}).items():
        if k not in FORM_SKIP and v is not None:
            req[str(k)] = str(v)
    req.update({k: str(v) for k, v in extra.items() if v is not None})
    return req


def setup_status(port):
    """First start: setup_needed (true until the call is set), call, next. A box past
    setup answers this with an error (an unknown call), which means no setup is needed."""
    return request(port, {"cmd": "setup_status"})


def form_list(port, level=None):
    req = {"cmd": "form_list"}
    if level:
        req["level"] = level
    return request(port, req)


def form_get(port, form, values=None):
    """The form to draw; values may carry the form's prefill key (name=P1 for CHANNEL)."""
    return request(port, form_request("form_get", form, values))


def form_check(port, form, values):
    """ready, and problems (each field and problem). Changes nothing."""
    return request(port, form_request("form_check", form, values))


def form_submit(port, form, values):
    """Checks, then runs the form's call. The call's own reply is under result."""
    return request(port, form_request("form_submit", form, values), ADVISE_TIMEOUT_S)


def form_template_get(port, form):
    return request(port, {"cmd": "form_template_get", "form": str(form)})


def form_template_put(port, form, text):
    return request(port, {"cmd": "form_template_put", "form": str(form), "text": str(text)})


def form_template_reset(port, form):
    return request(port, {"cmd": "form_template_reset", "form": str(form)})


def keymaster_list(port):
    """accepted, refused and undecided keymasters."""
    return request(port, {"cmd": "keymaster_list"})


def keymaster_accept(port, station, fingerprint, how):
    """The member's own acceptance of one keymaster. Sent only after the member's
    keystroke for that keymaster (gale_term: keymaster screen, y at its question)."""
    return request(port, {"cmd": "keymaster_accept", "station": str(station), "fingerprint": str(fingerprint),
                          "how": str(how)}, ADVISE_TIMEOUT_S)


def keymaster_refuse(port, station):
    return request(port, {"cmd": "keymaster_refuse", "station": str(station)}, ADVISE_TIMEOUT_S)


def rally_status(port):
    """station, fingerprint, keymasters, cards, keys_now, undecided and next."""
    return request(port, {"cmd": "rally_status"})


def parse_send(text):
    """What the operator typed after `m`: TO [PREC] TEXT. Returns (to, prec, body, None)
    or (None, None, None, why). Checked here so a typo never reaches the core."""
    parts = text.strip().split(None, 2)
    if len(parts) < 2:
        return None, None, None, "type: TO [Z|O|P|R] TEXT"
    to = parts[0].upper()
    if not is_station(to):
        return None, None, None, "station: letters, digits and -, at most 16"
    prec, rest = "R", parts[1:]
    if rest[0].upper() in PRECS and len(rest) == 2:
        prec, rest = rest[0].upper(), rest[1:]
    body = " ".join(rest)
    if not body:
        return None, None, None, "no text"
    if len(body.encode("utf-8")) > MAX_BODY:
        return None, None, None, f"text over {MAX_BODY} bytes"
    return to, prec, body, None


def describe(st):
    """One line for the panel head: station, modem, queue counts; or why not."""
    if not st.get("ok"):
        return str(st.get("error", "no reply"))
    modem = "modem ready" if st.get("modem_ready") else "modem not ready"
    if st.get("modem_busy"):
        modem = "modem sending"
    return (f"{st.get('station', '?')}  {modem}  queued {st.get('queued', 0)}  "
            f"sent {st.get('sent', 0)}  acked {st.get('acked', 0)}  failed {st.get('failed', 0)}  "
            f"in {st.get('received', 0)}")


def message_line(m, now):
    """One message on one line: direction, precedence, station, state, age, text."""
    out = m.get("direction") == "out"
    who = ("to " + str(m.get("to", "?"))) if out else ("fr " + str(m.get("from", "?")))
    state = str(m.get("state", "?"))
    try:
        age = max(0, int(now - float(m.get("updated_at", now))))
    except (TypeError, ValueError):
        age = 0
    ago = f"{age}s" if age < 120 else f"{age // 60}m" if age < 7200 else f"{age // 3600}h"
    body = " ".join(str(m.get("body", "")).split())  # one line: no control characters
    body = "".join(c if c.isprintable() else "?" for c in body)
    return f"{str(m.get('prec', '?'))[:1]} {who:<20} {state:<8} {ago:>4}  {body}"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--core-port", type=int, default=4100)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    p = sub.add_parser("list")
    p.add_argument("n", nargs="?", type=int, default=20)
    p = sub.add_parser("send")
    p.add_argument("--service", metavar="S",
                   help="the message's service (default: the core takes its destination's from the book)")
    p.add_argument("to")
    p.add_argument("prec", choices=sorted(PRECS))
    p.add_argument("text")
    a = ap.parse_args(argv)
    if a.cmd == "status":
        r = status(a.core_port)
    elif a.cmd == "list":
        r = listing(a.core_port, a.n)
    else:
        r = send(a.core_port, a.to.upper(), a.prec, a.text, a.service)
    print(json.dumps(r))
    return 0 if r.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
