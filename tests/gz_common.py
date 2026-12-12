#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Ground Zero (issue #125): the walk's steps, shared by every leg that runs it (the T1 case, tests/rt_groundzero.py,
and the live leg, tools/groundzero_leg.py). Nothing here knows how a station is reached or how its keys are saved: a leg
gives each station as a Node (its core's line API and the operator's y) and the Hooks that put a station at level 0 and
give it its own keys back. Then run_leg walks one route (docs/crypto.md, "Ground zero: the box from the can"):

  1. the member M is at level 0 (its keys saved first, by the leg's hooks): no card held, no key, no keymaster;
  2. M works amateur at once, on the public service's table, both ways (public_service; plain traffic needs no key);
  3. the keymaster K and M exchange cards in the MARS service (a station's card is sent from the address that is its own
     keypair's name: the core refuses a card from any other address, "per-service keys are not built yet"; the card is
     plain text, no key needed; the CARD_SEND, CARD_LOAD and CARD_CHECK forms), each
     station checking the other's fingerprint as read to it by the other's own core (the voice check);
  4. the route puts K's key tape in M's hands:
       air:   M accepts K as keymaster (the KEYMASTER form), K issues the net's tape sealed to M and sends it
              (the NET_TAPE form, send=Y; each copy keyed by the operator's y), M opens it (KEY_OPEN);
       stick: K makes M's handout on a stick (NET_TAPE, handouts=Y, out=DIR), M loads it (HANDOUT_LOAD), which waits
              on M's choice; M accepts K as keymaster (KEYMASTER), which opens the tape;
  5. codress MARS traffic (the MARS service, ACP127_CODRESS, the key both hold) goes both ways, each deciphered, signed
     and checked at the receiving end;
  6. both stations' own keys are back (the hooks), each with the fingerprint it had.

Every call is the one the kiosk's form or screen sends (apps/gale-web/src/screens/forms/gates.ts), so what the walk
proves is what an operator's hands do. A step that does not hold raises GzFail with what was seen.
"""
import os
import time


# A tape goes in one message while it fits the controller's SIS unit (2048 bytes: a one-day tape is about 1.75 kB, a week's
# about 4 kB, which a station sends in numbered parts when it is over 6000 bytes and the unit allows it).
TAPE_DAYS = "1"


class GzFail(Exception):
    pass


def wait_for(fn, cap_s, what, every=0.5):
    """fn() true within cap_s seconds, else GzFail naming what was waited for."""
    end = time.monotonic() + cap_s
    last = None
    while time.monotonic() < end:
        try:
            got = fn()
            if got:
                return got
        except (OSError, ValueError, KeyError, TypeError, IndexError) as e:
            last = e
        time.sleep(every)
    raise GzFail(f"timed out after {cap_s:.0f} s waiting for {what}{f' ({last})' if last else ''}")


class Node:
    """One station as the walk reaches it. A leg subclasses this: call(**req) is one request to the station's core line
    API (its reply dict); y(msg_id) is the operator's y on a written burst (key_prepare, then key_confirm on the same
    connection at least 0.6 s later), and returns the key_confirm reply; address(service) is the station's address in a
    service (what a message is sent to); name is its alpha name for the report."""
    name = "?"
    call_sign = "?"          # the station's call: the name its card and tapes carry

    def call(self, **req):
        raise NotImplementedError

    def y(self, msg_id):
        raise NotImplementedError

    def address(self, service):
        raise NotImplementedError

    def work(self, service):
        """The operator turns the services worked to `service` alone (SETTINGS), and the station's radio is parked on its
        channel, so what is sent there is heard there. Returns when it is."""
        raise NotImplementedError


class Hooks:
    """What a leg does to a station's keys. level0(node): keys saved already, the station's own taken away, the station
    running at level 0 (a new box: its own new station keys, no card, no tape, no keymaster). restore(node): the station's
    own keys back, running, and what the walk made kept aside (never deleted). own_fingerprint(node): the fingerprint
    the station had before the walk. sticks(): a directory the stick route writes to and reads from."""

    def save(self, node):
        raise NotImplementedError

    def level0(self, node):
        raise NotImplementedError

    def restore(self, node):
        raise NotImplementedError

    def own_fingerprint(self, node):
        raise NotImplementedError

    def stick_dir(self):
        raise NotImplementedError


class Rec:
    """The steps of a walk, each a (label, ok, seconds, evidence) tuple, in order."""

    def __init__(self, out=print):
        self.steps, self.out = [], out

    def step(self, label, fn):
        t0 = time.monotonic()
        try:
            ev = fn()
            ev = [str(x) for x in (ev if isinstance(ev, (list, tuple)) else [ev] if ev else [])]
            self.steps.append((label, True, time.monotonic() - t0, ev))
            self.out(f"  PASS {label}")
            return True
        except GzFail as e:
            self.steps.append((label, False, time.monotonic() - t0, [str(e)]))
            self.out(f"  FAIL {label}: {e}")
            raise
        except Exception as e:      # a defect of the walk or the station: still a failed step, named
            self.steps.append((label, False, time.monotonic() - t0, [f"{type(e).__name__}: {e}"]))
            self.out(f"  FAIL {label}: {type(e).__name__}: {e}")
            raise GzFail(f"{type(e).__name__}: {e}") from e


def need_ok(rep, what):
    if not isinstance(rep, dict) or not rep.get("ok"):
        raise GzFail(f"{what}: {(rep or {}).get('error') or (rep or {}).get('problems') or rep}")
    return rep


def form(node, name, **fields):
    """The kiosk's form_submit: the form checked, then its call run. The reply's `result` is the call's own reply."""
    rep = node.call(cmd="form_submit", form=name, **fields)
    if not rep.get("ok") or rep.get("problems"):
        raise GzFail(f"{node.name}: {name} refused: {rep.get('error') or rep.get('problems') or rep}")
    return rep.get("result") or {}


def key_it(node, msg_id):
    """The operator's y on a written burst: keyed or GzFail."""
    rep = node.y(msg_id)
    if not rep or not rep.get("ok"):
        raise GzFail(f"{node.name}: the y on {msg_id}: {(rep or {}).get('error') or rep}")
    return rep


def get_msg(node, msg_id):
    rep = node.call(cmd="get", id=msg_id)
    rows = rep.get("messages") if rep.get("ok") else None
    return rows[0] if rows else None


def arrives(node, msg_id, cap_s=120):
    return wait_for(lambda: get_msg(node, msg_id), cap_s, f"{msg_id} at {node.name}")


def sent_ok(sender, msg_id, cap_s=180):
    """Key a queued message with the operator's y, and wait until the sender's core holds it sent."""
    def written():
        m = get_msg(sender, msg_id) or {}
        if m.get("state") in ("failed", "refused"):
            raise GzFail(f"{sender.name}: {msg_id} {m.get('state')}: {m.get('last_error') or m.get('error') or m.get('reason')}")
        return m.get("state") == "written"
    wait_for(written, 120, f"{msg_id} written to {sender.name}'s outbox")
    key_it(sender, msg_id)

    def done():
        m = get_msg(sender, msg_id) or {}
        if m.get("state") in ("failed", "refused"):
            raise GzFail(f"{sender.name}: {msg_id} {m.get('state')}: {m.get('last_error') or m.get('error') or m.get('reason')}")
        return m.get("state") in ("sent", "receipted", "delivered", "acked", "done")
    wait_for(done, cap_s, f"{msg_id} sent by {sender.name}")


def send_text(sender, receiver, service, text, procedure="16L_P2P_FULL", key=None, routing=None):
    """A message by the compose call, keyed, and arrived. The default form is 16L, the amateur's plain traffic (no key, no
    cipher). Returns the id."""
    to = receiver.address(service)
    req = dict(cmd="compose_send", service=service, template="FREE_FORM", procedure=procedure, prec="R",
               routing=routing or to, originator=sender.address(service), to=to, to_station=to, text=text,
               **{"from": sender.address(service)})
    if key:
        req["key"] = key
    rep = need_ok(sender.call(**req), f"{sender.name} compose_send in {service}")
    mid = rep.get("id")
    if not mid:
        raise GzFail(f"{sender.name}: compose_send gave no id: {rep}")
    sent_ok(sender, mid)
    arrives(receiver, mid)
    return mid


def fingerprint(node):
    return need_ok(node.call(cmd="station_card"), f"{node.name} station_card").get("fingerprint")


def at_level_zero(node):
    """What level 0 means at node: no card held, and no key it can send with."""
    rep = need_ok(node.call(cmd="rally_status"), f"{node.name} rally_status")
    cards = need_ok(node.call(cmd="cards_list"), f"{node.name} cards_list").get("cards") or []
    return rep, cards


def codress(sender, receiver, service, text, indicator):
    """Codress traffic from sender to receiver with the key `indicator`: arrived, deciphered, signed by the sender and
    the sender's card checked at the receiver, with the text the sender wrote."""
    mid = send_text(sender, receiver, service, text, procedure="ACP127_CODRESS", key=indicator)
    rep = need_ok(receiver.call(cmd="parse_traffic", id=mid), f"{receiver.name} parse_traffic")
    bad = []
    if not rep.get("deciphered"):
        bad.append("not deciphered")
    if rep.get("signature") != "good":
        bad.append(f"signature {rep.get('signature')!r}")
    if not rep.get("signer_checked"):
        bad.append("signer not checked")
    if bad:
        raise GzFail(f"{receiver.name} got {mid} from {sender.name}: {', '.join(bad)}")
    body = " ".join(str(rep.get(k) or "") for k in ("text", "body", "plain", "message"))
    if text.split()[0] not in body:
        raise GzFail(f"{receiver.name}: {mid} deciphered but the text is not there: {sorted(rep)}")
    return mid


def common_indicator(a, b):
    """An indicator of a key both stations can send with now, and the check word each reads (equal at both)."""
    ka = need_ok(a.call(cmd="keys_list"), f"{a.name} keys_list").get("keys") or []
    kb = need_ok(b.call(cmd="keys_list"), f"{b.name} keys_list").get("keys") or []
    by = {k.get("indicator"): k for k in kb if k.get("usable", True)}
    for k in ka:
        o = by.get(k.get("indicator"))
        if o and k.get("usable", True) and k.get("state") in (None, "now", "current", "usable") and k.get("check") == o.get("check"):
            return k["indicator"]
    for k in ka:
        o = by.get(k.get("indicator"))
        if o and k.get("check") == o.get("check") and k.get("state") not in ("expired", "future", "ended"):
            return k["indicator"]
    raise GzFail(f"no key both {a.name} and {b.name} hold now: {a.name} {[(k.get('indicator'), k.get('state')) for k in ka]}, "
                 f"{b.name} {[(k.get('indicator'), k.get('state')) for k in kb]}")


def exchange_cards(k, m, service, rec):
    """Cards both ways in `service` (the MARS one), each checked by the fingerprint the other's core reads."""
    for src, dst in ((m, k), (k, m)):
        fp = fingerprint(src)
        sent = form(src, "CARD_SEND", to=dst.address(service), service=service)
        cid = sent.get("id")
        if not cid:
            raise GzFail(f"{src.name}: CARD_SEND gave no id: {sent}")
        sent_ok(src, cid)
        arrives(dst, cid)
        form(dst, "CARD_LOAD", id=cid, replace="Y")
        form(dst, "CARD_CHECK", station=src.call_sign, fingerprint=fp)
    return [f"{k.name} and {m.name} each hold the other's card, checked against the fingerprint the other's core gave"]


def tape_by_air(k, m, mars, rec):
    """The over-the-air route from the accept to the open tape."""
    fpk = fingerprint(k)
    rep = form(m, "KEYMASTER", station=k.call_sign, answer="ACCEPT", fingerprint=fpk, how="BY VOICE")
    if not (rep.get("keymaster") is True or rep.get("ok") is True):
        raise GzFail(f"{m.name}: accepting {k.name}: {rep}")
    tape = form(k, "NET_TAPE", net="GZ NET", members=m.call_sign, days=TAPE_DAYS, send="Y", service=mars)
    sealed = tape.get("sealed") or []
    ids = [i for s in sealed for i in ([s.get("id")] if s.get("id") else s.get("ids") or [])]
    if not ids:
        raise GzFail(f"{k.name}: NET_TAPE sealed nothing for {m.name}: {tape}")
    for i in ids:
        sent_ok(k, i)
        arrives(m, i)
    opened = form(m, "KEY_OPEN", id=ids[0])
    if not (opened.get("added") or opened.get("already")):
        raise GzFail(f"{m.name}: KEY_OPEN opened no key: {opened}")
    return [f"{k.name}'s tape reached {m.name} in {len(ids)} message(s); {m.name} opened {opened.get('added')} keys"]


def tape_by_stick(k, m, mars, stick, rec):
    """The stick route: a handout written to the stick, loaded, the keymaster accepted, the tape opened."""
    os.makedirs(stick, exist_ok=True)
    tape = form(k, "NET_TAPE", net="GZ STICK", members=m.call_sign, days=TAPE_DAYS, send="N", out=stick, service=mars)
    fname = os.path.join(stick, f"HANDOUT-{m.call_sign}.TXT")
    if not os.path.isfile(fname):
        raise GzFail(f"{k.name}: NET_TAPE wrote no {fname}: {tape}")
    hand = form(m, "HANDOUT_LOAD", file=fname)
    if not hand.get("waiting_on_member") or hand.get("tape_opened"):
        raise GzFail(f"{m.name}: the handout did not wait on the keymaster choice: {hand}")
    fpk = fingerprint(k)
    acc = form(m, "KEYMASTER", station=k.call_sign, answer="ACCEPT", fingerprint=fpk, how="IN PERSON")
    hs = (acc.get("handouts") or [{}])
    if not any(h.get("tape_opened") for h in hs):
        raise GzFail(f"{m.name}: accepting {k.name} opened no tape: {acc}")
    return [f"{m.name} loaded {os.path.basename(fname)} from the stick, accepted {k.name}, and the tape opened ({hs[0].get('added')} keys)"]


def run_leg(rec, route, k, m, hooks, public, mars, text_k="NET OPENS AT 1900Z", text_m="STATION IS UP ON THE NET"):
    """One route: member m brought from level 0 into the MARS service by keymaster k, route 'air' or 'stick'. Raises
    GzFail at the first step that does not hold."""
    tag = f"{route}: {k.name} keymaster, {m.name} member"
    own_fp = {n.name: hooks.own_fingerprint(n) for n in (k, m)}

    def lvl0():
        hooks.level0(m)
        rally, cards = at_level_zero(m)
        if cards:
            raise GzFail(f"{m.name} holds cards at level 0: {cards}")
        if rally.get("keys_now"):
            raise GzFail(f"{m.name} holds keys at level 0: {rally.get('keys_now')}")
        fp = fingerprint(m)
        if fp == own_fp[m.name]:
            raise GzFail(f"{m.name}'s level 0 fingerprint is its own")
        return [f"{m.name}: no card, no key; new station fingerprint {fp} (its own is kept aside)"]
    rec.step(f"{tag}: member at level 0", lvl0)

    def turn(service):
        def go():
            for n in (k, m):
                n.work(service)
            return [f"both stations work {service} alone, parked on its channel"]
        return go
    rec.step(f"{tag}: both stations work {public}", turn(public))

    def amateur():
        a = send_text(m, k, public, "AMATEUR TRAFFIC FROM LEVEL ZERO")
        b = send_text(k, m, public, "AMATEUR REPLY TO LEVEL ZERO")
        return [f"{m.name} to {k.name} {a}, and back {b}, in {public}, no key held"]
    rec.step(f"{tag}: amateur works at level 0, both ways", amateur)
    rec.step(f"{tag}: both stations work {mars}", turn(mars))
    rec.step(f"{tag}: card exchange and fingerprint check", lambda: exchange_cards(k, m, mars, rec))
    if route == "air":
        rec.step(f"{tag}: accept keymaster, tape over the air, open", lambda: tape_by_air(k, m, mars, rec))
    else:
        rec.step(f"{tag}: stick handout, accept keymaster, open", lambda: tape_by_stick(k, m, mars, hooks.stick_dir(), rec))

    def mars_both():
        ind = common_indicator(k, m)
        a = codress(k, m, mars, text_k, ind)
        b = codress(m, k, mars, text_m, ind)
        return [f"codress with key {ind}: {k.name} to {m.name} {a}, {m.name} to {k.name} {b}"]
    rec.step(f"{tag}: codress MARS traffic both ways", mars_both)

    def back():
        out = []
        for n in (m, k):
            hooks.restore(n)
            fp = fingerprint(n)
            if fp != own_fp[n.name]:
                raise GzFail(f"{n.name}: after restore its fingerprint is {fp}, not its own {own_fp[n.name]}")
            out.append(f"{n.name}: own keys back, fingerprint {fp}")
        return out
    rec.step(f"{tag}: each station's own keys back", back)
