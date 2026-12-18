#!/usr/bin/env python3
"""agent_walk: the round-trip test's tiers, T0 to T3 (ROADMAP 4.1 rule 9; docs/gale-web-walk.md).

The round trip itself is apps/gale-web/e2e-roundtrip (Playwright): two stations behind Station { ui,
api }, each screen read and driven through Playwright or through a kiosk's relay. This runner starts
each tier, checks the stations, and writes one summary. Everything it
prints, logs or writes is masked: frequencies, calls and serials. Before T2 or T3 shows anything it
reads each station's own call and every address its core holds, with read-only calls, and masks those
exact strings too. If it cannot read them, it stops.

The tiers (ROADMAP 4.1 rule 9, the appliance test protocol). The round trip is apps/gale-web/e2e-roundtrip:

    agent_walk.py t0 [--only ID[,ID...] | --list] [--summary-dir DIR] [--slot gate|worker]
        --list prints each check's id; --only runs those checks alone (unit-tests takes build with it), its summary in
        local/test-results/T0-only, never standing in for T0 (tools/harness.py names these as targets)
        the static checks: core-api.json, testids, tsc, vite build, vitest, this runner's tests and the
        no-service-names check (npm ci first when apps/gale-web has no node_modules); then the stub e2e specs
        (apps/gale-web/e2e, playwright.config.ts: the dev server's stub core and the built app), with the
        Playwright browser T1 uses (tools/t1_inputs.py: .t/pw, installed there when it is not)
    agent_walk.py t1 [--skip-station-tables] [--payload-modes | --standing-routing | --emcon | --frontend | --idle-cpu | --aqc | --lqa | --power | --tuner | --wwv-clock | --groundzero | --appa-tx | --wid0-poor | --channel-gate | --channel-full | --station-tables | --pair | --stand] [--core BIN] [--services-from DIR] [--modem-bin DIR] [--use-running] [--no-build]
                     [--summary-dir DIR] [--slot gate|worker|choice6]
        --slot choice6 is for the local --station-tables half of remote T1 only.
        no flag needed: first it finds or makes every input (tools/t1_inputs.py): gale-web's
        node_modules, the Playwright browser (.t/pw), the appliance-core binary and its services
        fixtures (built from saga/feat/appliance-core, the core tests/ci.sh tests, kept in
        .t/t1/core/<commit>), the modem programs (kept in .t/t1/modem/<key>). Any it cannot make:
        exit 2, every one named in one message, nothing run. The flags and GALE_CORE_BIN,
        GALE_CORE_SERVICES, GALE_MODEM_BIN (DIR or DIR/bin), GALE_CHROME override one input each.
        On the modem programs: the Appendix A transmit loopback (tests/test_appa_tx.py), then 110D WID 0 on
        ITU Poor at its Table D-LXIV value, -1 dB, Long interleaver, every bit right (tests/test_m110d_wid0_poor.py).
        Then three phases, each the round trip both ways on both stations' real screens. First a core
        --loopback-pair here, sent by the line API. Then the controller stand (tests/rt_stand.py):
        two stations of the real core, gale-rx, gale-tx and live-110a (A with gale-key; B a radio head on a fake Pi)
        in units of this user's systemd manager, only the air faked (channel-aware), sent and receipted from the
        screens; then its ALE case (run_ale_case): B's scanning call to A refused without A's grant, A's ALE ANSWER
        granted through its core's step (SETTINGS > STEPS), the link up with A's answer inside Twr + Tdrw on the stand's
        air records and its reply start within Twr on B's BOOK, a message on it, the link up on both MAINs, the release,
        and the end on both MAINs. Then the reply-windows stand: the same stations with the 5066 air on the Appendix A
        transmitters' simulated audio, its round trip, then the live ALE and 5066 reply windows, A calls B and
        B calls A. --use-running runs neither stand: the reply-windows stand is then a failed step, and T1 exits 1.
        Then the payload-mode case (run_payload_mode_phase) on its own self-receive stand; --use-running skips it.
        --payload-modes runs the payload-mode case alone instead of the phases.
        GALE_T1_RLSU=1 runs the fixed-channel RLSU and ARQ case on the simulated audio stand.
        --standing-routing runs the standing-grant and automatic traffic cases on the simulated-air stand.
        --lqa runs the LQA case (run_lqa_case) alone on the controller stand: A and B poll each other, and B's call
        with the best channel by LQA goes on the channel its LQA store ranks best (docs/test-procedure.md). Without
        it, the controller stand runs the LQA case after its ARQ case.
        --emcon runs choice 6's EMCON step (tools/emcon_leg.py) alone on the controller stand: each station's
        grants given on its page with their own y, F11, every grant gone in the core, at the station
        controller and at gale-key, and on screen; a refused call, F11 again and y, none back, then SETTINGS e and y
        both ways. It runs after the stage 5 step.
        --frontend runs choice 6's front-end step (tools/frontend_leg.py, issue #116) alone on the controller stand, on its
        simulated FT-897D with an EEPROM: set at start, a right radio not written, a panel change set again, a write the
        radio does not take fails, a read that fails refuses. The controller stand runs it after its other cases.
        SIGINT and SIGTERM stop the pair and every stand unit
    agent_walk.py t2 [--station gangleri|har] [--preflight-only] [--set NAME=VALUE]... [--summary-dir DIR] [--stem last|preflight]
        --preflight-only: only the checks T3's own PREFLIGHT makes (no grant, dummy-load, time, front-end or store reading),
        which hold at rest: tools/prekey_check.py runs it before choice 6 sets anything up (#228).
        Gangleri and Har: deploy verify (deploy_station.sh --verify) and the named
        preflight checks, recovering front-end drift and missing ALE grants. --station: that station's checks alone, and
        the other station is not reached (a single-station --fresh runs it so). Needs GANGLERI_ADDR and HAR_ADDR
        (GALE_RT_<NAME> in the environment, or --set). The service: GALE_RT_SERVICE, or else the one
        service both stations' cores list as worked and able to send (their tables); else refused.
        Among the checks, "identity conforms to the core" (ROADMAP 4.1 rule 11), through each core's
        API only: every worked service resolves an address by the core's rule, no two to one address,
        and the run's address is its service's
    agent_walk.py t3 [--set NAME=VALUE]... [--summary-dir DIR]
        on the air, into the dummy loads, only as gale-roundtrip.service: the preflight, the
        dummy-load check on each station (read only; exit 2 "dummy load not confirmed"), both kiosks
        home, then the round trip's T3 test through both kiosks' relays (GALE_A_RELAY, GALE_B_RELAY
        set here); RESTORE always runs, through a failure, SIGINT and SIGTERM
    T0, T1 and menu choice 6 take the same host slot for the whole run. Choice 6 has first priority,
    --slot gate is next, and a bare T0 or T1 queues as a worker. Inspect both holder and waiters with
    python3 -I tools/test_slot.py status. To hold the slot across both gate commands, use
    python3 -I tools/test_slot.py run gate 'landing gate' bash -c '<T0 command> && <T1 command>'.
    Each writes DIR/last.json and last.txt (default local/test-results/T0 .. T3; t3 under its unit
    /var/lib/gale-roundtrip), the one before kept as prev.json; t2 --stem preflight writes
    preflight.json and preflight.txt instead, as the core's roundtrip_status reads them.
    Exit 0 pass, 1 fail, 2 the command line is wrong or the run refused, 3 driver error.
"""
import calendar
import contextlib
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import types
from pathlib import Path

_HERE = os.path.dirname(os.path.abspath(__file__))  # python3 -I leaves the script's directory off sys.path
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import appa_tx
import mode_table

WEB_PORT = 4101       # gale-web's own origin and ws://127.0.0.1:4101/ws: the local end must be this port
CORE_PORT = 4100      # the core's line API, on the station's loopback
CTL_SOCK = '/run/gale-rx/control.sock'
GALE_WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'apps', 'gale-web')

# ---- masking -------------------------------------------------------------------------------
def _mode_names():
    service_modes = set()
    for path in (Path(_HERE).parent / 'plans' / 'services').glob('*.json'):
        with path.open(encoding='utf-8') as stream:
            service_modes.update(json.load(stream).get('radio', {}).get('payload_modes', ()))

    # 110D uses D<wid><interleaver> on transmit and WID<n> in gale_rx.py's decode log.
    # The modem's interop log also prints the WID with two digits.
    wids = {int(mode[1:-1]) for mode in service_modes if re.fullmatch(r'D\d+[USML]', mode)}
    wid_names = {name for wid in wids for name in (f'WID{wid}', f'WID{wid:02d}')}
    # The service's C-prefixed names wrap the backend's mode_name (m110b-appc/src/tables.cpp).
    appc_names = {mode[1:] for mode in service_modes if re.fullmatch(r'C\d+[A-Z]+', mode)}
    # arq_ctl.tx_mode_error uses appa_tx.MODES for the 5066 transmit setting.
    return frozenset(service_modes | wid_names | appc_names | appa_tx.MODES.keys())


_MODE_NAMES = _mode_names()


def _mask_call(match):
    word = match.group()
    return word if word in _MODE_NAMES else '<call>'


_MASKS = [
    (re.compile(r'/dev/serial/by-id/\S+'), '<serial-dev>'),
    # A bare frequency is digits, a point, three or more digits: not a number inside a list or a
    # date ("10,30,180,360", "12.12.2026"), and not a duration or a time ("1.500 s", "2.250 min").
    # One with a unit goes by the next rule.
    (re.compile(r'(?<![\d.,:])\d{1,2}\.\d{3,}(?!\d|[.,]\d)(?!\s*(?:ms|s|sec|secs|min|mins|h|hr|hrs)\b)(?:\s*(?:MHz|mhz)\b)?'), '<freq>'),
    (re.compile(r'\b\d{1,5}(?:[.,]\d+)?\s*(?:MHz|kHz|KHz|khz|mhz|Hz)\b'), '<freq>'),
    (re.compile(r'\b\d{7,8}\b'), '<freq>'),
    (re.compile(r'\b(?=[A-Z0-9]*\d)[A-Z]{1,4}\d{1,2}[A-Z]{1,4}\b'), _mask_call),
    # Calls of the letters-then-digits form: two to four letters, then two to four digits, with
    # letters after or none (the form above needs letters after one or two digits). A standard's
    # or protocol's number (ACP 127, SAP 13, RFC, ISO, UTF), or a radio's model (FT-897D as
    # FT897D), is not a call and stays.
    (re.compile(r'\b(?!(?:ACP|SAP|RFC|ISO|UTF|FT)\d)[A-Z]{2,4}\d{2,4}[A-Z]{0,4}\b'), _mask_call),
    # And a digit first: a digit, letters, digits, letters or none. A channel label of digits then
    # letters alone (14BALE) is a label, not a call, and stays.
    (re.compile(r'\b\d[A-Z]{1,4}\d{1,4}[A-Z]{0,4}\b'), _mask_call),
    # A partial call: a prefix of three characters, two letters then a digit (QQ9) or a digit then
    # two letters (9QQ). A bandwidth label (BW3), a radio's model (FT8), a standard's number and an
    # ordinal (3RD) stay.
    (re.compile(r'\b(?!(?:BW|FT|ACP|SAP|RFC|ISO|UTF)\d)[A-Z]{2}\d\b'), _mask_call),
    (re.compile(r'\b\d(?!(?:ST|ND|RD|TH)\b)[A-Z]{2}\b'), _mask_call),
]


# The station's own call and every address the core holds are learned as exact strings (learn_json,
# learn_station) and masked first, whatever their form: the regexes below only back them up.
_LEARN_LOCK = threading.Lock()
_LEARNED = set()
_LEARNED_RX = None
# An ALE address or call, as the core sends it: the Basic 38 ASCII subset, capital A-Z, 0-9, "@"
# and "?" (MIL-STD-188-141B, A.5.2.4.2), at most five words of three, 15 characters (A.5.2.4.4.2).
# Anything else, such as a command name a settings row carries ("identity_set"), is not learned.
# Three characters at least, and not only digits, so a count or a short word is never masked.
_VALUE = re.compile(r'[A-Z0-9@?]{3,15}')


# What the core puts where a row has no address: never an address, so never learned (a learned one
# masks the word everywhere, "unknown cmd" included). UNKNOWN is a modem decode's from and to
# (apps/gale-web/README.md:106, the core 80f5721; the client reads it so: src/screens/msg/rows.ts:46,
# src/screens/Main.tsx:198; the stub's decodeRow, src/core/stub.ts:146).
NO_ADDRESS = frozenset(('UNKNOWN',))


def learn_values(values):
    """Add exact strings to mask; returns how many were new. Only a value with an address's form,
    taken as the core sent it (no change of case), is learned."""
    global _LEARNED_RX
    new = set()
    for v in values:
        v = str(v).strip()
        if _VALUE.fullmatch(v) and not v.isdigit() and v.upper() not in NO_ADDRESS and v not in _LEARNED:
            new.add(v)
    if new:
        with _LEARN_LOCK:
            _LEARNED.update(new)
            alts = '|'.join(re.escape(v) for v in sorted(_LEARNED, key=len, reverse=True))
            _LEARNED_RX = re.compile(r'(?<![A-Za-z0-9])(?:' + alts + r')(?![A-Za-z0-9])', re.I)
    return len(new)


def learned_count():
    return len(_LEARNED)


def forget_learned():
    global _LEARNED_RX
    with _LEARN_LOCK:
        _LEARNED.clear()
        _LEARNED_RX = None


def mask_forms(s):
    """The regexes alone: the forms of a call, a frequency and a serial."""
    for rx, rep in _MASKS:
        s = rx.sub(rep, s)
    return s


def mask(s):
    rx = _LEARNED_RX
    if rx is not None:
        s = rx.sub('<call>', s)
    return mask_forms(s)


# A reply from the core or gale-rx goes through the same mask, field by field. A value under a key
# that names a frequency, a dial or a serial is withheld whole, number or text; text under a key that
# names a call or an address is withheld too. tone_hz is an audio tone, not a frequency, and stays.


# Reply fields that hold a call or an address: one value, or a list, or several in one string.
# by: who sent a receipt back (the out row's receipt.by, the receiver's service address; the planned
# receipt-back fix).
_ID_KEYS = frozenset(('station', 'call', 'calls', 'caller', 'called', 'address', 'addresses', 'own_address',
                      'ale', 'ri', 'members', 'from', 'to', 'to_station', 'alias', 'aliases', 'by'))


def learn_json(o, cmd=None, key=''):
    """Learn every call and address in a core reply (guard_list's items are calls too)."""
    if isinstance(o, dict):
        for k, v in o.items():
            learn_json(v, cmd, str(k).lower())
    elif isinstance(o, list):
        for v in o:
            learn_json(v, cmd, key)
    elif isinstance(o, str) and (key in _ID_KEYS or (cmd == 'guard_list' and key == 'items')):
        # A hyphen is not in the Basic 38 subset: "QQ9ZZ-1" teaches its address part, QQ9ZZ.
        learn_values(re.split(r'[\s,;>-]+', o))


# Read-only calls whose replies hold the station's call and the addresses gale-web shows: SETTINGS
# and STATION (status, identity_get), the book, the guard list and RIs, the heard stations, and each
# service's word log (COMPOSE's "<service> log (read only)").
LEARN_READS = ({'cmd': 'status'}, {'cmd': 'identity_get'}, {'cmd': 'book_list'}, {'cmd': 'guard_list'},
               {'cmd': 'alias_list'}, {'cmd': 'heard_stations', 'limit': 1000}, {'cmd': 'word_feed', 'limit': 500},
               {'cmd': 'services_list'})


class LearnError(Exception):
    """The station's calls and addresses could not be read: nothing may be shown unmasked."""


def learn_station(call):
    """Read the station's calls and addresses through call(req) -> reply, and learn them. Fails
    closed: raises LearnError when the core does not answer, or status is not ok."""
    def ask(req):
        try:
            r = call(dict(req))
        except Exception as e:
            raise LearnError(f'{req["cmd"]}: {type(e).__name__}') from None
        if not isinstance(r, dict):
            raise LearnError(f'{req["cmd"]}: no reply object')
        learn_json(r, req['cmd'])
        return r
    refused = 0
    st = ask({'cmd': 'status'})
    if st.get('ok') is not True:
        raise LearnError('status did not answer ok')
    services = []
    for req in LEARN_READS[1:]:
        r = ask(req)
        refused += r.get('ok') is False
        if req['cmd'] == 'services_list' and r.get('ok'):
            services = [x.get('service') for x in r.get('services') or [] if isinstance(x, dict) and x.get('service')]
    for sv in services:
        r = ask({'cmd': 'word_feed', 'service': sv, 'limit': 500})
        refused += r.get('ok') is False
    return {'reads': len(LEARN_READS) + len(services), 'refused': refused, 'learned': learned_count()}


# ---- keys ----------------------------------------------------------------------------------
_NAMED = {
    'Enter': ('Enter', 'Enter', 13, '\r'), 'Escape': ('Escape', 'Escape', 27, None),
    'Tab': ('Tab', 'Tab', 9, None), 'Backspace': ('Backspace', 'Backspace', 8, None),
    'Delete': ('Delete', 'Delete', 46, None), 'Space': (' ', 'Space', 32, ' '),
    'ArrowUp': ('ArrowUp', 'ArrowUp', 38, None), 'ArrowDown': ('ArrowDown', 'ArrowDown', 40, None),
    'ArrowLeft': ('ArrowLeft', 'ArrowLeft', 37, None), 'ArrowRight': ('ArrowRight', 'ArrowRight', 39, None),
    'Home': ('Home', 'Home', 36, None), 'End': ('End', 'End', 35, None),
    'PageUp': ('PageUp', 'PageUp', 33, None), 'PageDown': ('PageDown', 'PageDown', 34, None),
}
for _i in range(1, 13):
    _NAMED[f'F{_i}'] = (f'F{_i}', f'F{_i}', 111 + _i, None)
_MODS = {'Alt': 1, 'Ctrl': 2, 'Meta': 4, 'Shift': 8}
_SHIFTED = '~!@#$%^&*()_+{}|:"<>?'
_SHIFT_BASE = '`1234567890-=[]\\;\',./'


def _char_event(ch, mods=0):
    if ch.isalpha():
        code, vk = f'Key{ch.upper()}', ord(ch.upper())
    elif ch.isdigit():
        code, vk = f'Digit{ch}', ord(ch)
    elif ch == ' ':
        code, vk = 'Space', 32
    else:
        code, vk = '', 0
    if ch.isupper() or ch in _SHIFTED:
        mods |= 8
    text = ch if not (mods & (1 | 2 | 4)) else None
    return ch, code, vk, text, mods


def key_events(token):
    """CDP Input.dispatchKeyEvent parameter sets for one token."""
    if token.startswith('text:'):
        out = []
        for ch in token[5:]:
            out += key_events(ch)
        return out
    mods = 0
    name = token
    if len(token) > 1 and '+' in token:
        parts = token.split('+')
        if parts[-1] == '':  # "Ctrl++"
            parts = parts[:-2] + ['+']
        for m in parts[:-1]:
            mods |= _MODS[m]
        name = parts[-1]
        if len(name) == 1 and name.isalpha() and not mods & 8:
            name = name.lower()  # Alt+T on a keyboard is key t; Shift makes it T
    if name in _NAMED:
        key, code, vk, text = _NAMED[name]
        if mods & (1 | 2 | 4):
            text = None
    elif len(name) == 1:
        key, code, vk, text, mods = _char_event(name, mods)
    else:
        raise ValueError(f'unknown key {token!r}')
    down = {'type': 'keyDown' if text else 'rawKeyDown', 'key': key, 'code': code,
            'windowsVirtualKeyCode': vk, 'nativeVirtualKeyCode': vk, 'modifiers': mods}
    if text:
        down['text'] = text
        down['unmodifiedText'] = text
    up = {'type': 'keyUp', 'key': key, 'code': code, 'windowsVirtualKeyCode': vk,
          'nativeVirtualKeyCode': vk, 'modifiers': mods}
    return [down, up]


# ---- DevTools: the kiosk's relay ------------------------------------------------------------


class DevTools:
    """One DevTools connection: messages ended by \0, as gale-kiosk-walk-relay frames them. A subclass
    gives _send and _recv; calls wait for their answer, events go to handlers."""

    def _read(self):
        buf = b''
        while True:
            try:
                chunk = self._recv()
            except OSError:
                chunk = b''
            if not chunk:
                # The connection is gone: every call waiting on it fails now, not at its timeout.
                self.closed = True
                for slot in list(self.waiting.values()):
                    slot[1] = {'error': 'the DevTools connection closed'}
                    slot[0].set()
                self.waiting.clear()
                return
            buf += chunk
            self.heard = True  # the other end answered at least once: not a relay that turned the walk away
            while b'\0' in buf:
                raw, buf = buf.split(b'\0', 1)
                msg = json.loads(raw)
                if 'id' in msg and msg['id'] in self.waiting:
                    slot = self.waiting.pop(msg['id'])
                    slot[1] = msg
                    slot[0].set()
                else:
                    for h in self.handlers:
                        try:
                            h(msg)
                        except Exception:
                            pass

    def call(self, method, params=None, session=True, timeout=15):
        with self.lock:
            self.nid += 1
            mid = self.nid
        msg = {'id': mid, 'method': method, 'params': params or {}}
        if session and self.session:
            msg['sessionId'] = self.session
        slot = [threading.Event(), None]
        if getattr(self, 'closed', False):
            raise RuntimeError(f'{method}: the DevTools connection closed')
        self.waiting[mid] = slot
        self._send(json.dumps(msg).encode() + b'\0')
        if not slot[0].wait(timeout):
            raise TimeoutError(method)
        if 'error' in slot[1]:
            raise RuntimeError(f"{method}: {slot[1]['error']}")
        return slot[1].get('result', {})

    def eval(self, expr, await_promise=False, timeout=15):
        r = self.call('Runtime.evaluate', {'expression': expr, 'returnByValue': True,
                                           'awaitPromise': await_promise}, timeout=timeout)
        if 'exceptionDetails' in r:
            raise RuntimeError('page: ' + mask(str(r['exceptionDetails'].get('exception', {})
                                                   .get('description', r['exceptionDetails'].get('text', '')))[:300]))
        return r.get('result', {}).get('value')


KIOSK_SOCK = '/run/gale-kiosk-walk/walk.sock'   # gale-kiosk-walk-relay's, on the station
KIOSK_ORIGIN = f'http://127.0.0.1:{WEB_PORT}/'
# The relay serves one walk at a time, and turns a second client away by closing its connection at once
# (gale-kiosk-walk-relay accept_loop). Choice 6, 2026-12-01: a walk on Gangleri, over the ssh forward from saga,
# connected before the relay had let the walk before it go, and was turned away. So a walk's close waits, at most
# RELAY_LET_GO_S, for the relay to close its own end: the relay frees itself before it closes (serve_one), and that
# close is what comes back through the ssh forward. A walk turned away anyway is tried again for RELAY_BUSY_S.
RELAY_LET_GO_S = 5.0
RELAY_BUSY_S = 6.0
RELAY_BUSY_STEP_S = 0.5
RELAY_BUSY_WHY = ("the kiosk relay closed the walk's connection before any answer: one walk at a time (the walk "
                  "before it is still attached)")
RELAY_REFUSAL = 'walk relay:'   # the relay's own error answer starts so (gale-kiosk-walk-relay watch: chromium busy or hung)
# T2's display check (run_check 'kiosk') opens one walk on the relay and lets it go. A relay refusal, busy (RelayBusy)
# or its own error answer (RelayRefused), can clear on its own: the check tries KIOSK_CHECK_TRIES times in all, waiting
# KIOSK_CHECK_BACKOFF_S after the first refusal and twice as long after each next one, then fails naming the refusal.
# Any other failure fails the check at once.
KIOSK_CHECK_TRIES = 4
KIOSK_CHECK_BACKOFF_S = 1.0



class KioskCDP(DevTools):
    """The station's own kiosk chromium, through gale-kiosk-walk-relay's socket (forwarded over
    ssh): attach to the page the operator sees. No new tab, no navigation, no emulation and no
    script added to the page: when the walk detaches, nothing of it stays in the kiosk."""

    def __init__(self, path, timeout=10):
        self.proc = None
        self.own_tmp = None
        self.closed = False
        self.nid = 0
        self.lock = threading.Lock()
        self.waiting = {}
        self.handlers = []
        self.session = None
        self.url = None
        self.target_id = None
        self.heard = False
        self.path = path
        self.frames = None
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(timeout)
        try:
            self.sock.connect(path)
        except OSError as e:
            self.sock.close()
            raise DriverError(f"the kiosk's walk socket did not answer ({type(e).__name__})") from None
        self.sock.settimeout(None)
        threading.Thread(target=self._read, daemon=True).start()

    def _send(self, data):
        # One send at a time: the walk's calls and the run recorder's frames tap (tools/frames_tap.py) both send here, and
        # sendall may write in pieces. call() holds self.lock only to take an id, never across a send.
        with self.lock:
            self.sock.sendall(data)

    def _recv(self):
        return self.sock.recv(65536)

    def open(self):
        try:
            # Longer than the relay's own ANSWER_S, so its answer with why arrives first.
            targets = self.call('Target.getTargets', session=False, timeout=15)['targetInfos']
        except RuntimeError as e:
            if self.closed and not self.heard:
                raise RelayBusy(RELAY_BUSY_WHY) from None
            why = f'the kiosk did not let the walk in: {mask(str(e))[:300]}'
            raise (RelayRefused if RELAY_REFUSAL in str(e) else DriverError)(why) from None
        except TimeoutError:
            raise DriverError("the kiosk relay did not answer in 15 s (an older relay with no answer of its own?)") from None
        except OSError as e:
            # The relay closed a walk it turned away before the walk's first call was written (a broken pipe).
            if not self.heard:
                raise RelayBusy(RELAY_BUSY_WHY) from None
            raise DriverError(f'the kiosk relay connection failed: {type(e).__name__}') from None
        pages = [t for t in targets if t.get('type') == 'page']
        mine = [t for t in pages if str(t.get('url', '')).startswith(KIOSK_ORIGIN)]
        if not mine:
            raise DriverError(f'the kiosk shows no gale-web page ({len(pages)} page target(s); '
                              'is it on the wait page because the core is down?)')
        page = mine[0]
        self.target_id, self.url = page['targetId'], page.get('url', '')
        self.session = self.call('Target.attachToTarget', {'targetId': self.target_id, 'flatten': True},
                                 session=False)['sessionId']
        for m in ('Page.enable', 'Runtime.enable', 'Network.enable'):
            self.call(m)
        # The run recorder's frames (tools/frames_tap.py, docs/t6-video.md): with GALE_FRAMES_DIR unset nothing is imported or run.
        if os.environ.get('GALE_FRAMES_DIR'):
            try:
                import frames_tap
                self.frames = frames_tap.attach(self, self.path)
            except Exception:
                self.frames = None

    def close(self, let_go_s=None):
        """Detach, send the relay this walk's end (EOF), and wait at most let_go_s (RELAY_LET_GO_S) for the relay to
        close its own end, which it does only once it has let the walk go and can take the next one. True when it did."""
        let_go_s = RELAY_LET_GO_S if let_go_s is None else let_go_s
        if getattr(self, "frames", None):
            self.frames.stop()
        if self.session and not self.closed:
            try:
                self.call('Target.detachFromTarget', {'sessionId': self.session}, session=False, timeout=3)
            except Exception:
                pass
        # shutdown, not close() alone: close() while the reader thread sits in recv leaves the connection open, so the
        # relay (one walk at a time) never sees this walk go and refuses the next one (T3 run 20261130T101755Z). The
        # write side first: the relay sees the EOF, lets the walk go, and closes its end, which ends the reader.
        try:
            self.sock.shutdown(socket.SHUT_WR)
        except OSError:
            pass
        end = time.monotonic() + let_go_s
        while not self.closed and time.monotonic() < end:
            time.sleep(0.02)
        let_go = bool(self.closed)
        for f in (lambda: self.sock.shutdown(socket.SHUT_RDWR), self.sock.close):
            try:
                f()
            except OSError:
                pass
        return let_go


def kiosk_connect(path, busy_s=None, timeout=10):
    """A walk on the kiosk relay at path, opened (KioskCDP.open). A walk the relay turns away (RelayBusy: the walk
    before it not yet let go) is tried again every RELAY_BUSY_STEP_S for busy_s (RELAY_BUSY_S); past that it fails,
    naming the refusal and how long it lasted."""
    busy_s = RELAY_BUSY_S if busy_s is None else busy_s
    end, tries = time.monotonic() + busy_s, 0
    while True:
        tries += 1
        c = KioskCDP(path, timeout=timeout)
        try:
            c.open()
            return c
        except RelayBusy:
            c.close(let_go_s=0)
            if time.monotonic() >= end:
                raise DriverError(f'{RELAY_BUSY_WHY}: still turned away after {busy_s:g} s ({tries} tries)') from None
            time.sleep(RELAY_BUSY_STEP_S)
        except BaseException:
            c.close(let_go_s=0)
            raise


def kiosk_check_open(path, tries=None, backoff_s=None, timeout=8, sleep=time.sleep):
    """T2's display check's walk on the kiosk relay at path, opened: (client, seconds the open that passed took,
    tries). A relay refusal (RelayBusy, RelayRefused) is tried again, up to tries (KIOSK_CHECK_TRIES) in all, after
    backoff_s (KIOSK_CHECK_BACKOFF_S), then twice that, and so on; past that a DriverError names the refusals. Any
    other failure is raised at once."""
    tries = KIOSK_CHECK_TRIES if tries is None else tries
    backoff_s = KIOSK_CHECK_BACKOFF_S if backoff_s is None else backoff_s
    first = time.monotonic()
    for n in range(1, tries + 1):
        c = KioskCDP(path, timeout=timeout)
        t0 = time.monotonic()
        try:
            c.open()
            return c, time.monotonic() - t0, n
        except (RelayBusy, RelayRefused) as e:
            # A walk the relay answered is attached: wait for the relay to let it go, or the next try is turned away.
            c.close(let_go_s=0 if isinstance(e, RelayBusy) else None)
            if n >= tries:
                raise DriverError(f'the relay refused the walk {n} times in {time.monotonic() - first:.0f} s; '
                                  f'the last: {e}') from None
            sleep(backoff_s * 2 ** (n - 1))
        except BaseException:
            c.close(let_go_s=0)
            raise


# ---- the kiosk's screen, by tag (docs/ui-review/PLAN.md, design point 9) ---------------------------------------
# A walk finds an element by its data-testid, checks what it shows by its data-text-id (the sheet entry it draws, or
# "core" for the core's own text) and reads values from the entry's slots and from the core's API, never from the
# visible words: a wording change in a sheet then breaks no walk. Where an element draws no one entry (a line joined
# from several, or words that two entries share), its words are read by the entry's own words in the sheet, in any
# profile (tools/gale_sheet.py), never from words written here. The core's own text is read as the core sent it.
import link_quality as lq  # noqa: E402  (tools/link_quality.py: the one link quality rule, #190)
import test_slot
import harness_preflight as preflight
import gale_sheet as _sheet  # noqa: E402  (tools/gale_sheet.py: the words a kiosk draws, per profile)

TAGS_HEAD = '[tags]'


def screen_tags(text):
    """The tagged elements TEXT_JS lists under [tags], in the page's order: each a dict with 'tid' (data-testid, or
    ''), 'id' (data-text-id, or ''), 'in' (the nearest testid around it), 'row' and 'rid' (the testid and data-id of
    the list row it is in, or ''), 'sel' (in the selected row), 'st' (its data-state: a code the screen sets for
    agents, such as the state word's or a row's core state, or '') and 'text' (its words, white space as drawn)."""
    lines = text.split('\n')
    if TAGS_HEAD not in lines:
        return []
    out = []
    for x in lines[lines.index(TAGS_HEAD) + 1:]:
        if not x.startswith('  {'):
            break
        try:
            e = json.loads(x[2:])
        except ValueError:
            continue
        out.append({'tid': e.get('t') or '', 'id': e.get('x') or '', 'in': e.get('in') or '', 'row': e.get('row') or '',
                    'rid': e.get('rid') if isinstance(e.get('rid'), str) else '', 'sel': e.get('sel') is True,
                    'st': e.get('st') or '', 'text': e.get('s') or ''})
    return out


def tags_text(elements):
    """The [tags] section as TEXT_JS writes it, for elements given as screen_tags returns them (a key left out is
    empty): what a stand-in for a screen appends to its text."""
    out = [TAGS_HEAD]
    for e in elements:
        out.append('  ' + json.dumps({'t': e.get('tid', ''), 'x': e.get('id', ''), 'in': e.get('in', ''),
                                      'row': e.get('row', ''), 'rid': e.get('rid'), 'st': e.get('st'),
                                      'sel': bool(e.get('sel')), 's': e.get('text', '')}))
    return '\n'.join(out) + '\n'


def tagged(text, tid=None, inside=None, row=None):
    """The tagged elements of the screen with that testid (a str, or a tuple of them), inside that testid, in that
    row's testid."""
    want = (tid,) if isinstance(tid, str) else tid
    return [e for e in screen_tags(text) if (want is None or e['tid'] in want) and (inside is None or e['in'] == inside)
            and (row is None or e['row'] == row)]


def first_text(text, tid):
    """The words of the first element with that testid, or None."""
    return next((e['text'] for e in tagged(text, tid)), None)


def shows(el, tag, slots=None, full=True, search=False):
    """The slots of sheet entry `tag` an element shows: a dict (never empty), or None when it shows another. An element
    that names no entry (data-text-id) shows it when its words are the entry's in some profile, with the slots given
    (a regex source each, as gale_sheet.regex takes them). An element that names the entry shows it when its words
    are, too; when its words are no profile's words for it at all (a sheet newer than this tree's), it shows it by
    its tag alone, and the slots are unread: {'_by_tag': True}. An element that names another entry does not."""
    if el is None:
        return None
    if el['id'] and el['id'] != tag:
        return None
    text = el['text'].strip()
    got = _sheet.match(tag, text, slots, full=full, search=search)
    if got is not None:
        return got
    if el['id'] == tag and (not slots or _sheet.match(tag, text, None, full=full, search=search) is None):
        return {'_by_tag': True}
    return None


def shows_any(el, tags, **kw):
    """(tag, slots) of the first of `tags` the element shows (shows), or (None, None)."""
    for tag in tags:
        got = shows(el, tag, **kw)
        if got is not None:
            return tag, got
    return None, None


def find_shown(text, tag, tid=None, slots=None, **kw):
    """(element, slots) of the first element of the screen (with testid tid, when given) that shows `tag`, or
    (None, None)."""
    for e in tagged(text, tid):
        got = shows(e, tag, slots, **kw)
        if got is not None:
            return e, got
    return None, None


def sheet_words(tag, slots=None):
    """The words of entry `tag` in each profile, slots filled: for a step that types or names them."""
    return _sheet.words_all(tag, slots)


def is_words(s, tag, slots=None):
    """Whether `s` is entry `tag`'s words in some profile, its slots filled as given."""
    return (s or '').strip() in sheet_words(tag, slots)


LAYERS = {'layer.operate': 'Operate', 'layer.station': 'Station setup'}  # this walker's names for the two layers


def kiosk_state(text):
    """(screen id, layer) of a gale-web screen: the frame's screen-id, and 'Operate' or 'Station setup' by the entry
    the layer badge draws (frame/parts.tsx TitleBar: layer.operate, layer.station); '?' when neither."""
    sid = (first_text(text, 'screen-id') or '').strip()
    badge = next(iter(tagged(text, 'layer')), None)
    layer = next((name for tag, name in LAYERS.items() if shows(badge, tag) is not None), '?')
    return sid, layer


def on_screen(sid, layer=None):
    """A wait's test: the kiosk shows screen `sid` (its screen-id), in `layer` when given."""
    return lambda t: kiosk_state(t)[0] == sid and (layer is None or kiosk_state(t)[1] == layer)


def in_layer(layer):
    """A wait's test: the layer badge reads `layer` ('Operate' or 'Station setup')."""
    return lambda t: kiosk_state(t)[1] == layer


def question_open(text):
    """Whether a question is open: the question's No (confirm/ConfirmPanel.tsx confirm-no) is on the screen."""
    return bool(tagged(text, 'confirm-no'))


def question_shows(text, asks):
    """Whether the open question is `asks`: a (tag, slots) pair, its confirm-question showing that entry with those
    slots; or a str, the core's own question (a step's, as the core words it), held in the question's words."""
    if not question_open(text):
        return False
    q = next(iter(tagged(text, 'confirm-question')), None)
    if q is None:
        return False
    if isinstance(asks, str):
        return asks in q['text']
    tag, slots = asks
    return shows(q, tag, {k: re.escape(str(v)) for k, v in (slots or {}).items()}) is not None


def question_lines(text):
    """The open question's lines (confirm-line elements)."""
    return tagged(text, 'confirm-line')


HOME_CAP_S = 60


def go_home(drv, cap_s=HOME_CAP_S):
    """T3's home step, before the round trip and in RESTORE: the kiosk on MAIN in the Operate layer, from
    wherever the operator left it (T3 run 20261130T102148Z found it on STEPS). It presses only:
      Escape  while a question is open: a question takes every key but y as No (confirm/protected.ts
              judgeKey, judgeTyping), so Escape answers No and never confirms or keys;
      F10     off MAIN: Start (MAIN) from every screen of both layers (screens.ts, frame/guards.ts
              fkeyCommand); under a question F-keys do nothing, so a question is answered first;
      F8      on MAIN in Station setup: the layer key, to Operate.
    Never y, Enter or a letter. Returns the keys pressed; a screen that does not come home in cap_s
    is a DriverError naming where it stayed."""
    keys, end = [], time.time() + cap_s
    text = drv.do({'op': 'peek'})['text']
    while True:
        sid, layer = kiosk_state(text)
        if question_open(text):
            k = 'Escape'
        elif sid != 'MAIN':
            k = 'F10'
        elif layer == 'Station setup':
            k = 'F8'
        else:
            return keys
        if time.time() > end or len(keys) >= 12:
            raise DriverError(f'the kiosk did not come home to MAIN, Operate in {cap_s} s: it stayed on {mask(sid)} '
                              f'({layer}), pressed {" ".join(keys) or "nothing"}')
        drv.do({'op': 'keys', 'keys': [k]})
        keys.append(k)
        text = drv.do({'op': 'text', 'wait': 2})['text']


# ---- the kiosk's screen as text ----------------------------------------------------------------
# The page's text, then each visible field's value (innerText leaves field values out), the selected rows, and
# under [tags] each tagged element on the screen, one JSON line each (screen_tags): its data-testid (t), its
# data-text-id (x), the testid around it (in), the list row it is in (row, rid: its testid and data-id), its
# data-state (st), whether that row is selected (sel), and its words (s). An element is listed when it names an entry, when it has a testid and no
# tagged element inside it, and when it is a list row.
TEXT_JS = '''(() => { const R = document.querySelector(__SCOPE__); if (!R) return "";
  let t = R.innerText;
  const f = [...R.querySelectorAll("input, textarea, select")].filter(e => e.offsetParent !== null);
  if (f.length) t += "\\n[fields]\\n" + f.map(e => {
    const n = e.getAttribute("aria-label") || e.name || e.id || e.placeholder || e.tagName.toLowerCase();
    const v = e.type === "checkbox" ? (e.checked ? "[x]" : "[ ]") : e.value;
    return "  " + n + (e === document.activeElement ? " *" : "") + " = " + v; }).join("\\n");
  const sel = [...R.querySelectorAll('[aria-selected="true"], tr, li')].filter(e =>
    e.getAttribute("aria-selected") === "true" || /sel/i.test(String(e.className)));
  if (sel.length) t += "\\n[selected]\\n" + sel.map(e => "  " + e.innerText.replace(/\\s+/g, " ").slice(0, 140)).join("\\n");
  const T = "[data-testid], [data-text-id]";
  const tags = [...R.querySelectorAll(T)].filter(e => e.getClientRects().length > 0
    && (e.hasAttribute("data-text-id") || e.hasAttribute("data-id") || !e.querySelector(T))).map(e => {
    const up = e.parentElement && e.parentElement.closest("[data-testid]");
    const row = e.closest("tr[data-testid], li[data-testid], [role=row][data-testid]");
    return "  " + JSON.stringify({ t: e.getAttribute("data-testid") || "", x: e.getAttribute("data-text-id") || "",
      in: up ? up.getAttribute("data-testid") : "", row: row ? row.getAttribute("data-testid") : "",
      rid: row && row.hasAttribute("data-id") ? row.getAttribute("data-id") : null,
      st: e.getAttribute("data-state"), sel: !!e.closest('[aria-selected="true"]'), s: e.innerText }); });
  if (tags.length) t += "\\n[tags]\\n" + tags.join("\\n");
  return t; })()'''


class WalkError(Exception):
    """The command line is wrong, or the run is refused before its first step (exit 2)."""


class DriverError(Exception):
    """The tunnel, the kiosk's relay, the core or a process the run needs could not be run (exit 3)."""


class RelayBusy(DriverError):
    """The relay turned the walk away: its connection closed before any answer came (one walk at a time)."""


class RelayRefused(DriverError):
    """The relay answered the walk's call with its own error (RELAY_REFUSAL): chromium busy or hung past its wait."""


# ---- the line API and the control socket ----------------------------------------------------
def line_call(addr, req, timeout=20):
    """One JSON request line to a TCP (host, port) or a Unix socket path; the reply object."""
    fam = socket.AF_UNIX if isinstance(addr, str) else socket.AF_INET
    s = socket.socket(fam, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect(addr)
        s.sendall(json.dumps(req, separators=(',', ':')).encode() + b'\n')
        buf = b''
        while not buf.endswith(b'\n'):
            chunk = s.recv(1 << 20)
            if not chunk:
                break
            buf += chunk
    finally:
        s.close()
    return json.loads(buf)


# ---- processes and tunnels ----------------------------------------------------------------------


def _free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    p = s.getsockname()[1]
    s.close()
    return p


def _wait_connect(port, proc, timeout, what):
    end = time.time() + timeout
    while time.time() < end:
        if proc.poll() is not None:
            return False
        try:
            socket.create_connection(('127.0.0.1', port), timeout=1).close()
            return True
        except OSError:
            time.sleep(0.2)
    raise DriverError(f'{what} did not come up in {timeout} s')


# The local end of an ssh -L socket forward is a Unix socket path, and it holds at most SOCKET_PATH_MAX bytes. Under a
# run's directory in a deep worktree it does not fit: ssh refused "Bad local forwarding specification" at 108 bytes (the
# ALE leg, choice 6, 2026-12-04). So a run's forwarded sockets go in a private directory of their own, made by
# tunnel_dir() in the first root that fits, never under /tmp, /var/tmp or /dev/shm, and removed when the run closes;
# its logs stay in its run directory.
TUNNEL_SOCK_NAME_MAX = 40   # the longest socket name tunnel_dir() makes room for: '<station>-kiosk.sock'


def tunnel_roots(env=None):
    """Where a run's tunnel socket directory may be made, in order: XDG_RUNTIME_DIR, /run/user/<uid>, ~/.cache, ~."""
    env = os.environ if env is None else env
    home = env.get('HOME') or os.path.expanduser('~')
    return [r for r in (env.get('XDG_RUNTIME_DIR'), f'/run/user/{os.getuid()}', os.path.join(home, '.cache'), home) if r]


def tunnel_dir(roots=None):
    """A new private directory (0700) for a run's ssh -L local sockets, in the first of roots that is a writable
    directory outside SCRATCH_REFUSED and short enough that a socket name of TUNNEL_SOCK_NAME_MAX bytes fits
    SOCKET_PATH_MAX. The caller removes it. DriverError when none fits."""
    for root in tunnel_roots() if roots is None else roots:
        real = os.path.realpath(root)
        if any(real == r or real.startswith(r + '/') for r in SCRATCH_REFUSED) or not os.path.isdir(real) \
                or not os.access(real, os.W_OK):
            continue
        if len(os.fsencode(os.path.join(real, 'gws-XXXXXXXX', 'x' * TUNNEL_SOCK_NAME_MAX))) > SOCKET_PATH_MAX:
            continue
        return tempfile.mkdtemp(prefix='gws-', dir=real)
    raise DriverError('no short private directory for the ssh tunnel sockets (a socket path must fit '
                      f'{SOCKET_PATH_MAX} bytes, outside {", ".join(SCRATCH_REFUSED)})')


def check_sock_path(path):
    """path, or DriverError when it is longer than a Unix socket path may be: said before ssh is called."""
    n = len(os.fsencode(path))
    if n > SOCKET_PATH_MAX:
        raise DriverError(f'the local socket path {path} is {n} bytes, over the {SOCKET_PATH_MAX}-byte limit for a '
                          'Unix socket path: refusing to call ssh')
    return path


def open_tunnel(host, web, api_port, ctl_path, logdir, kiosk_path=None):
    """ssh -L to the station's loopback: 4101 (gale-web), the core's 4100 on api_port, gale-rx's
    control socket on ctl_path, the kiosk's walk socket on kiosk_path. Owned by the caller. A local socket path over
    SOCKET_PATH_MAX bytes is refused (DriverError) before ssh is called."""
    for p in (ctl_path, kiosk_path):
        p and check_sock_path(p)
    args = ['ssh', '-N', '-o', 'BatchMode=yes', '-o', 'ExitOnForwardFailure=yes', '-o', 'ConnectTimeout=10',
            '-o', 'ServerAliveInterval=15']
    if web:
        args += ['-L', f'{WEB_PORT}:127.0.0.1:{WEB_PORT}']
    if api_port:
        args += ['-L', f'{api_port}:127.0.0.1:{CORE_PORT}']
    if ctl_path or kiosk_path:
        args += ['-o', 'StreamLocalBindUnlink=yes']
    if ctl_path:
        args += ['-L', f'{ctl_path}:{CTL_SOCK}']
    if kiosk_path:
        args += ['-L', f'{kiosk_path}:{KIOSK_SOCK}']
    with open(os.path.join(logdir, 'ssh.log'), 'wb') as err:
        proc = subprocess.Popen(args + [host], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=err)
    probe = WEB_PORT if web else api_port
    if probe:
        up = _wait_connect(probe, proc, 20, f'the ssh tunnel to {host}')
    else:
        end = time.time() + 20
        while proc.poll() is None and not os.path.exists(ctl_path) and time.time() < end:
            time.sleep(0.2)
        up = proc.poll() is None and os.path.exists(ctl_path)
    if not up:
        proc.poll() is None and proc.terminate()
        with open(os.path.join(logdir, 'ssh.log'), errors='replace') as f:
            why = f.read().strip().splitlines()[-1:] or ['no reason given']
        raise DriverError(f'the ssh tunnel to {host} failed: {mask(why[0])}')
    end = time.time() + 10
    while kiosk_path and not os.path.exists(kiosk_path) and proc.poll() is None and time.time() < end:
        time.sleep(0.1)
    return proc


def _stop(proc, group=False):
    if proc is None or proc.poll() is not None:
        return
    try:
        if group:
            os.killpg(proc.pid, signal.SIGTERM)
        else:
            proc.terminate()
        proc.wait(5)
    except (subprocess.TimeoutExpired, ProcessLookupError):
        try:
            os.killpg(proc.pid, signal.SIGKILL) if group else proc.kill()
        except ProcessLookupError:
            pass


def learn_or_fail(call, out=print):
    """Learn the station's calls and addresses, or stop: a DriverError, never an unmasked screen."""
    try:
        got = learn_station(call)
    except LearnError as e:
        raise DriverError(f"the station's calls and addresses could not be read ({e}): refusing to run unmasked") from None
    out(f'masking {got["learned"]} calls and addresses learned from {got["reads"]} read-only core calls'
        + (f' ({got["refused"]} answered not ok)' if got['refused'] else ''))
    return got


def mask_deep(o):
    """Every string in a result masked again, with all that was learned by the end of the run."""
    if isinstance(o, dict):
        return {mask(str(k)): mask_deep(v) for k, v in o.items()}
    if isinstance(o, list):
        return [mask_deep(v) for v in o]
    return mask(o) if isinstance(o, str) else o


# ---- the stations' named checks (T2 and T3) ------------------------------------------------------
# The run's setup values come from the environment as GALE_RT_<NAME> (the unit's root env file, ROADMAP 4.1
# rule 9: "Setup choices go in a root env file, not mid-run questions"); --set gives them on saga.
SUITE_ENV_PREFIX = 'GALE_RT_'
SUITE_UNIT = 'gale-roundtrip.service'
# The dummy load (Alex, 2026-11-30): the operator confirms it once on each station's kiosk, SETTINGS >
# STEPS, and it holds until cleared. t3 only reads it (run_check 'dummy'); it never renews it,
# never asks for it, and nobody supplies it. Not confirmed on a station: the run is refused (exit 2).
DUMMY_REFUSED = 'dummy load not confirmed'


def under_unit():
    """True when this process runs in gale-roundtrip.service's own cgroup, started by systemd."""
    try:
        with open('/proc/self/cgroup', encoding='utf-8') as f:
            cg = f.read()
    except OSError:
        return False
    return bool(os.environ.get('INVOCATION_ID')) and re.search(r'/' + re.escape(SUITE_UNIT) + r'(/|$)', cg, re.M) is not None
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

HOST_SCRIPT_TIMEOUT_S = 60
# The restart script includes both the controller restart and readiness checks.
HOST_SCRIPT_TIMEOUTS = {'restart-controller': 180}

# The host side of the named checks: each one fixed, run over the runner's own ssh, its
# output masked. The core's --check runs the running core's own arguments with --check, as its launcher
# does (scripts/install_core.sh:766); each running greybeard-ale program's loader runs
# `services.py check` beside its own script, with that program's GREYBEARD_SERVICES_DIR and
# GREYBEARD_SERVICES_UNLOCKED (tools/services.py main, trusted_uid; docs/services.md, The loader).
HOST_SCRIPTS = {
    # Both station maps deploy this checkout here. Use the same restart and readiness waits as --fresh.
    'restart-controller': f"""python3 -I - <<'PYTHON'
import os, sys
sys.path.insert(0, os.path.expanduser('~/greybeard-ale/tools'))
import fresh_station as fresh
fresh.restart_controller(fresh.Sys(), {CORE_PORT}, print)
PYTHON
""",
    'drm': "cat /sys/class/drm/card*-*/status 2>/dev/null",
    # The station's time (timesync_verdict): chrony's state, the server its bare file prefers (the Pi), tracking and
    # sources as CSV, and what the preferred server says of itself (ntpdata needs chronyc's root socket: sudo -n).
    'timesync': r'''set -u
command -v chronyc >/dev/null 2>&1 || { echo "nochrony"; exit 0; }
echo "active $(systemctl is-active chrony.service 2>/dev/null)"
A=$(awk '$1 == "server" && / prefer( |$)/ {print $2}' /etc/chrony/conf.d/greybeard-timesync.conf 2>/dev/null)
for a in $A; do echo "prefer $a"; done
echo "tracking $(chronyc -n -c tracking 2>/dev/null)"
chronyc -n -c sources 2>/dev/null | sed 's/^/source /'
[ "$(echo "$A" | grep -c .)" = 1 ] && sudo -n chronyc -n ntpdata "$A" 2>/dev/null | sed 's/^/ntp /'
true
''',
    'live110a': "cat /run/gale-live-110a*/status.json 2>/dev/null",
    'tables': r'''set -u
P=$(pgrep -x appliance-core | head -1)
if [ -z "$P" ]; then echo "core: not running"; else
  U=$(ps -o user= -p "$P" | tr -d ' ')
  sudo -n -u "$U" bash -c 'cd "$(readlink /proc/'"$P"'/cwd)" && mapfile -d "" -t A < /proc/'"$P"'/cmdline && "${A[@]}" --check' >/dev/null 2>&1
  echo "core --check: exit $?"
fi
for prog in gale_rx.py gale_key.py; do
  for P in $(pgrep -f "/$prog( |$)"); do
    S=$(tr '\0' '\n' < /proc/$P/cmdline | grep -m1 "/$prog$")
    [ -n "$S" ] || continue
    U=$(ps -o user= -p "$P" | tr -d ' ')
    E=$(sudo -n tr '\0' '\n' < /proc/$P/environ | grep -E '^GREYBEARD_SERVICES_(DIR|UNLOCKED)=' | tr '\n' ' ')
    OUT=$(sudo -n -u "$U" env $E python3 -I "$(dirname "$S")/services.py" check 2>&1); RC=$?
    echo "$prog loader ($(dirname "$S")): exit $RC: $(echo "$OUT" | tr '\n' ';')"
  done
done
''',
    # The store the recorded-decode worker would read (store_verdict; issue #115, docs/recorded-decode-worker.md):
    # the store root a mount, and gale-rx's recordings folder (gale_rx.recordings_dir under gale-rx's own conf, its
    # unit's GALE_RX_* settings and --private) under it and readable by the user gale-rx.service runs as. Read only:
    # findmnt, realpath, test -r. It prints tokens only, never a path, a name or a listing.
    'store': r'''set -u
S=/srv/greybeard-store
if command -v findmnt >/dev/null 2>&1; then findmnt -rn --mountpoint "$S" >/dev/null 2>&1; else mountpoint -q "$S"; fi \
  && echo "mount yes" || echo "mount no"
P=$(systemctl show -p MainPID --value gale-rx.service 2>/dev/null)
if [ -z "$P" ] || [ "$P" = 0 ]; then echo "unit none"; exit 0; fi
U=$(ps -o user= -p "$P" | tr -d ' ')
G=$(tr '\0' '\n' < /proc/$P/cmdline | grep -m1 "/gale_rx\.py$")
V=$(tr '\0' '\n' < /proc/$P/cmdline | awk 'f {print; exit} $0 == "--private" {f=1} /^--private=/ {sub(/^--private=/, ""); print; exit}')
if [ -z "$U" ] || [ -z "$G" ]; then echo "unit none"; exit 0; fi
sudo -n -u "$U" true 2>/dev/null || { echo "sudo no"; exit 0; }
E=$(sudo -n cat /proc/$P/environ 2>/dev/null | tr '\0' '\n' | grep -E '^(GALE_RX_|GREYBEARD_SERVICES_)[A-Z_]*=' | tr '\n' ' ')
D=$(sudo -n -u "$U" -H env $E python3 -I -c 'import sys; sys.path.insert(0, sys.argv[1]); import gale_rx as g
print(g.recordings_dir(g.load_conf(g.private_dir(sys.argv[2] or None))))' "$(dirname "$G")" "$V" 2>/dev/null)
if [ $? != 0 ] || [ -z "$D" ]; then echo "folder unknown"; exit 0; fi
R=$(sudo -n -u "$U" -H realpath -e -- "$D" 2>/dev/null) || { echo "exists no"; exit 0; }
case "$R" in "$S"/*) echo "under yes" ;; *) echo "under no" ;; esac
sudo -n -u "$U" -H test -r "$R" -a -x "$R" && echo "readable yes" || echo "readable no"
''',
    # The recorded-decode worker on a station (recorded_verdict; issue #115, docs/recorded-decode-worker.md), read as the
    # user gale-rx.service runs as: the worker switch in gale-rx's conf, then, over the last two day folders of its
    # recordings, how many went to the store undecoded (decode_pending), how many carry munin's listing for exactly that
    # digest and profile, how many wait over 3 h with no listing, how many listings or FLACs do not match the digest, and
    # how many were decoded on the station anyway. Tokens only: no path, name or listing.
    'recorded': r'''set -u
P=$(systemctl show -p MainPID --value gale-rx.service 2>/dev/null)
if [ -z "$P" ] || [ "$P" = 0 ]; then echo "unit none"; exit 0; fi
U=$(ps -o user= -p "$P" | tr -d ' ')
G=$(tr '\0' '\n' < /proc/$P/cmdline | grep -m1 "/gale_rx\.py$")
V=$(tr '\0' '\n' < /proc/$P/cmdline | awk 'f {print; exit} $0 == "--private" {f=1} /^--private=/ {sub(/^--private=/, ""); print; exit}')
if [ -z "$U" ] || [ -z "$G" ]; then echo "unit none"; exit 0; fi
sudo -n -u "$U" true 2>/dev/null || { echo "sudo no"; exit 0; }
E=$(sudo -n cat /proc/$P/environ 2>/dev/null | tr '\0' '\n' | grep -E '^(GALE_RX_|GREYBEARD_SERVICES_)[A-Z_]*=' | tr '\n' ' ')
sudo -n -u "$U" -H env $E python3 -I -c '
import json, os, sys, time
sys.path.insert(0, sys.argv[1])
import gale_rx as g
import recorded_decode as r
c = g.load_conf(g.private_dir(sys.argv[2] or None))
print("worker", c.get("recorded-decode-worker", "no"))
base, now = g.recordings_dir(c), time.time()
t = dict(pending=0, done=0, stuck=0, mismatch=0, local=0)
rec = os.path.join(base, "rec")
for day in sorted(x for x in os.listdir(rec) if g.DAY_RE.fullmatch(x))[-2:]:
    for n in sorted(os.listdir(os.path.join(rec, day))):
        if not n.endswith(".flac"):
            continue
        p = os.path.join(rec, day, n[:-5])
        pend = g.read_side(p).get("decode_pending")
        if not pend:
            continue
        t["pending"] += 1
        t["local"] += os.path.exists(p + ".results.json")
        lp = os.path.join(base, "captures", n[:-5] + ".modems.json")
        if os.path.exists(lp):
            with open(lp) as f:
                L = json.load(f)
            ok = L.get("recording_sha256") == pend and L.get("profile") in (r.PROFILE, r.PREVIOUS_PROFILE)
            if ok and t["done"] < 3:  # the digest of the file itself, for the first three listed
                ok = g.sha256_file(p + ".flac")[0] == pend
            t["done" if ok else "mismatch"] += 1
        elif now - os.path.getmtime(p + ".flac") > 10800:
            t["stuck"] += 1
for k, v in t.items():
    print(k, v)
' "$(dirname "$G")" "$V" 2>/dev/null || echo "folder unknown"
''',
    # munin's side of the same worker (munin_verdict): the timer, the nice and CPU cap on the unit, each terminal's store
    # mounted and readable, the last run's result, and the scratch folder empty unless a job is running. From saga only.
    'munin-decode': r'''set -u
B=0
while read -r name radio rest || [ -n "$name" ]; do
  case "$name" in ''|'#'*) continue ;; esac
  unit=gale-recorded-decode@$name
  timer=$(systemctl --user is-active "$unit.timer" 2>/dev/null)
  result=$(systemctl --user show "$unit.service" -p Result --value 2>/dev/null)
  N=$(systemctl --user show "$unit.service" -p Nice --value 2>/dev/null)
  Q=$(systemctl --user show "$unit.service" -p CPUQuotaPerSecUSec --value 2>/dev/null)
  T=$(systemctl --user show "$unit.service" -p TimeoutStartUSec --value 2>/dev/null)
  limits=no
  if [ "$N" = 19 ] && [ -n "$Q" ] && [ "$Q" != infinity ] && [ -n "$T" ] && [ "$T" != infinity ]; then
    limits=yes
  fi
  echo "store $name ${timer:-unknown} $limits ${result:-unknown}"
  [ -d "/mnt/greybeard-store/$name/$radio/rec" ] || B=$((B + 1))
done < ~/recorded-decode/stores.list
echo "unmounted $B"
if [ "$(find -L ~/recorded-decode/scratch -mindepth 1 -name 'decode-*' 2>/dev/null | wc -l)" = 0 ] || pgrep -f "recorded_decode[.]py" >/dev/null; then echo "scratch ok"; else echo "scratch left"; fi
''',
}

# T2's store check (issue #115; Alex, 2026-12-03): what the recorded-decode worker would see on the station, read
# whether or not the worker is on. The munin compute account's own mount is not checked here.
STORE_MOUNT = '/srv/greybeard-store'
STORE_PASS = "the station's store is mounted and its recordings folder readable"
STORE_WHY = {
    ('mount', 'no'): f'{STORE_MOUNT} is not a mount point (an empty folder on the root file system, or nothing there)',
    ('unit', 'none'): 'gale-rx.service is not running: its user and its recordings folder are not known',
    ('sudo', 'no'): "sudo -n cannot run as gale-rx.service's user: its recordings folder was not read",
    ('folder', 'unknown'): "gale_rx.py did not name its recordings folder under its own conf (terminal or radio table refused)",
    ('exists', 'no'): "the recordings folder is not there, or gale-rx.service's user cannot reach it",
    ('under', 'no'): f'the recordings folder is not under {STORE_MOUNT}',
    ('readable', 'no'): "gale-rx.service's user cannot read the recordings folder",
}


def store_verdict(text):
    """(result, evidence) from HOST_SCRIPTS['store']'s tokens: pass only with the store a mount and the recordings
    folder under it and readable; a fail names every part that is missing. No station value is ever in the evidence."""
    got = {}
    for ln in text.splitlines():
        k, _, v = ln.strip().partition(' ')
        if k:
            got[k] = v.strip()
    miss = [why for (k, v), why in STORE_WHY.items() if got.get(k) == v]
    if not miss and not (got.get('mount') == 'yes' and got.get('under') == 'yes' and got.get('readable') == 'yes'):
        miss = ['the store check did not finish (no verdict read from the station)']
    if miss:
        return 'fail', ['; '.join(miss)]
    return 'pass', [STORE_PASS + " (as the user gale-rx.service runs as; the munin compute account's mount is not checked)"]


# T2's recorded-decode checks (issue #115; Alex, 2026-12-09: turn the split to munin on and prove it). 'recorded' reads each
# station's side and 'munin-decode' munin's, both read only. A recording the station sent to the store undecoded must come
# back as munin's listing for its exact digest and the worker's profile within RECORDED_STUCK_H hours; none is decoded on the
# station; the worker's unit is capped (nice, CPU, timeout) and its scratch folder is empty between jobs.
RECORDED_STUCK_H = 3
RECORDED_WHY = {
    ('unit', 'none'): 'gale-rx.service is not running: its conf and recordings folder are not known',
    ('sudo', 'no'): "sudo -n cannot run as gale-rx.service's user: its recordings were not read",
    ('folder', 'unknown'): "gale_rx.py did not read its recordings folder under its own conf",
}


def recorded_verdict(text):
    """(result, evidence) from HOST_SCRIPTS['recorded']'s tokens: pass with the worker on, no recording waiting over
    RECORDED_STUCK_H hours for munin's listing, none whose listing or file does not match its digest, none decoded on the
    station. Counts only in the evidence."""
    got = {}
    for ln in text.splitlines():
        k, _, v = ln.strip().partition(' ')
        if k:
            got[k] = v.strip()
    miss = [why for (k, v), why in RECORDED_WHY.items() if got.get(k) == v]
    if not miss:
        n = {k: int(got[k]) if got.get(k, '').isdigit() else None for k in ('pending', 'done', 'stuck', 'mismatch', 'local')}
        if got.get('worker') is None or None in n.values():
            miss = ['the recorded-decode check did not finish (no verdict read from the station)']
        else:
            if got['worker'] != 'yes':
                miss.append('recorded-decode-worker is not yes in gale-rx.conf: the recordings are decoded on the station')
            if n['mismatch']:
                miss.append(f'{n["mismatch"]} recording(s) whose listing or file does not match the digest the mover stamped')
            if n['local']:
                miss.append(f'{n["local"]} recording(s) sent to the worker were decoded on the station too')
    if miss:
        return 'fail', ['; '.join(miss)]
    # A backlog on munin is reported, never waited on (Alex, 2026-12-11: "do not wait on the recording drain we would
    # never do that in real world").
    wait = (f'{n["stuck"]} wait over {RECORDED_STUCK_H} h for munin\'s listing (munin\'s backlog: reported, not waited on)'
            if n['stuck'] else f'none waits over {RECORDED_STUCK_H} h')
    return 'pass', [f'the recorded-decode worker is on: of the last two days, {n["pending"]} recording(s) went to the store '
                    f'undecoded, {n["done"]} came back from munin for their exact digest and profile, {wait}, '
                    'none was decoded here']


def munin_verdict(text):
    """Check each store's timer, service limits and last run, plus mounts and scratch."""
    if text is None:
        return 'skip', ['the runner is on the station: its ssh link to munin carries the engine port only']
    got = {}
    stores = 0
    miss = []
    backlog = []
    for ln in text.splitlines():
        k, _, v = ln.strip().partition(' ')
        if k != 'store':
            got[k] = v
            continue
        fields = v.split()
        if len(fields) != 4:
            miss.append('incomplete store status on munin')
            continue
        name, timer, limits, result = fields
        stores += 1
        if timer != 'active':
            miss.append(f'{mask(name)}: recorded-decode timer is not active on munin')
        if limits != 'yes':
            miss.append(f'{mask(name)}: recorded-decode service has no nice 19, CPU quota or timeout on munin')
        if result in ('timeout', 'signal'):
            backlog.append(f'{mask(name)}: last pass ended {result} (backlog)')
        elif result != 'success':
            miss.append(f'{mask(name)}: last run of the worker ended {mask(result)}')
    if not stores:
        miss.append('munin lists no store for the worker')
    if got.get('unmounted', '0') != '0':
        miss.append(f'{got.get("unmounted")} store(s) are not mounted and readable on munin')
    if got.get('scratch') != 'ok':
        miss.append("the worker's scratch folder holds files and no job is running")
    if miss:
        return 'fail', ['; '.join(miss + backlog)]
    return 'pass', [f'munin runs {stores} store worker(s) on individual timers under nice 19, a CPU cap and a timeout; '
                    'stores are mounted and readable; scratch is empty between jobs', *backlog]


# gale_voice.decoder_problem's words for a MELPe profile whose streaming library is not there (tools/voice_leg.py
# MELPE_ABSENT): the voice-decoders check reads them as MELPe not installed
MELPE_ABSENT = 'MELPe streaming library not found or unreadable'


class StationIO:
    """A station's links for the named checks: the core's API, gale-rx's control socket, the
    kiosk's walk socket, over one ssh tunnel of the runner's own."""

    def __init__(self, station, logdir=None, ctl=True):
        self.station, self.logdir = station, logdir
        self.tunnel = self.sockdir = None
        # ctl=False: no forward of gale-rx's control socket, only the core's API and the kiosk (tools/ale_leg.py:
        # a walk keys the kiosk and reads the core's API only to confirm a screen, ROADMAP 4.1 rule 7)
        self.with_ctl = ctl
        # On the station itself (the unit on Gangleri): its own sockets, no ssh to itself.
        self.local = socket.gethostname().split('.')[0] == station

    def open(self):
        if self.tunnel or getattr(self, 'port', None):
            return
        if self.local:
            self.port = CORE_PORT
            self.ctl, self.kiosk = (CTL_SOCK if self.with_ctl else None), KIOSK_SOCK
            return
        self.port = _free_port()
        # the forwarded sockets in a short private directory of their own (tunnel_dir); ssh.log stays in logdir
        self.sockdir = tunnel_dir()
        self.ctl = os.path.join(self.sockdir, f'{self.station}-ctl.sock') if self.with_ctl else None
        self.kiosk = os.path.join(self.sockdir, f'{self.station}-kiosk.sock')
        self.tunnel = open_tunnel(self.station, False, self.port, self.ctl, self.logdir, self.kiosk)

    def api(self, req):
        self.open()
        r = line_call(('127.0.0.1', self.port), req)
        learn_json(r, req.get('cmd'))
        return r

    def ctl_status(self):
        return self.ctl_call({'cmd': 'status'})

    def ctl_call(self, req):
        self.open()
        if not self.ctl:
            raise DriverError(f'{self.station}: opened with no control socket (ctl=False)')
        return line_call(self.ctl, req)

    def host(self, name):
        argv = ['bash', '-s'] if self.local else ['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10', self.station, 'bash', '-s']
        p = subprocess.run(argv, input=HOST_SCRIPTS[name], capture_output=True, text=True,
                           timeout=HOST_SCRIPT_TIMEOUTS.get(name, HOST_SCRIPT_TIMEOUT_S))
        return p.returncode, p.stdout

    def munin(self, name):
        """A host script on munin (the recorded-decode worker's side), over the runner's own ssh from saga. None on the
        station itself: its link to munin carries the engine's port only."""
        if self.local:
            return None
        import deploy_station as ds
        try:
            host = ds.setting(ds.station_config(REPO), 'worker_host')
        except ds.MapError as ex:
            raise DriverError(str(ex)) from ex
        p = subprocess.run(['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10', host, 'bash', '-s'],
                           input=HOST_SCRIPTS[name], capture_output=True, text=True,
                           timeout=HOST_SCRIPT_TIMEOUTS.get(name, HOST_SCRIPT_TIMEOUT_S))
        return p.stdout

    def manifest(self, *, early=False):
        """scripts/deploy_station.sh --verify (docs/deploy-station.md): every running file against the
        station's deploy manifest and its checkout. From saga over ssh, on the station itself without."""
        argv = [os.path.join(REPO, 'scripts', 'deploy_station.sh')] + ([] if self.local else ['--ssh', self.station]) + \
               ['--verify', '--host', self.station]
        p = subprocess.run(argv, capture_output=True, text=True, timeout=10 if early else 300,
                           stdin=subprocess.DEVNULL)
        return p.returncode, p.stdout + p.stderr

    def close(self):
        _stop(self.tunnel)
        self.tunnel = None
        self.port = None   # open() looks at the port: a closed station opens again (the LQA step closes it across a restart)
        if self.sockdir:
            shutil.rmtree(self.sockdir, ignore_errors=True)
            self.sockdir = None


# The station's time (Alex, 2026-12-01: "The station Pi should be disciplined by gpsd with PPS, and both stations should
# take their time from it"). T2 reads chrony on each station: its selected source must be the Pi (the one server its
# bare file /etc/chrony/conf.d/greybeard-timesync.conf marks prefer), the Pi must say it is stratum 1 on PPS, and the
# station's offset to it must be within TIMESYNC_BOUND_S.
#
# The bound, 1 ms. What it can hold: the Pi is within about 0.1 us of UTC on its PPS (its chrony, read 2026-12-01: RMS
# offset 42 ns), and NTP over the station LAN errs by at most half the path asymmetry, under half the 0.26 ms round trip
# measured Har to Pi, so a locked station sits within tens of us and never near 0.13 ms on a quiet LAN. What it must
# resolve: MIL-STD-188-141B ALE sends 8 ms tones (125 baud) and words of Tw 130.67 ms, each sent as Trw 392 ms (Table
# A-XV; docs/ale-link.md), and the question it serves is whether one station's clear-channel grant came while the other's
# burst was on the air, which two plain NTP clocks blur by tens of ms. At 1 ms two stations disagree by at most 2 ms: a
# quarter of one tone, under a sixtieth of a word. Tighter would fail a station that is still slewing in the first minute after --fresh restarts
# chrony; looser would let the clocks drift back toward the disagreement the check exists to rule out.
TIMESYNC_BOUND_S = 0.001
TIMESYNC_WAIT_S = 60       # rule 5: every wait is capped at 60 s; chrony with iburst selects a LAN server in ~10 s
TIMESYNC_POLL_S = 4
PPS_REFID = '50505300'     # "PPS" as chrony's reference ID: the Pi's chrony selects its PPS refclock


def timesync_verdict(text, bound=TIMESYNC_BOUND_S):
    """(result, evidence, final) from HOST_SCRIPTS['timesync']'s output. final False: the Pi is not selected or the
    offset is over the bound yet, which a restarted chrony settles on its own, so the check reads again. No address is
    ever put in the evidence: the Pi is "the Pi", any other source "another source"."""
    lines = text.splitlines()
    if not lines or lines[0].strip() == 'nochrony':
        return 'fail', ['chrony is not installed (--fresh installs it: the map\'s package line)'], True
    kv = {}
    sources, ntp, prefer = [], {}, []
    for ln in lines:
        head, _, rest = ln.partition(' ')
        if head == 'prefer':
            prefer.append(rest.strip())
        elif head == 'source':
            sources.append(rest.strip().split(','))
        elif head == 'ntp':
            k, _, v = rest.partition(':')
            ntp[k.strip()] = v.strip()
        else:
            kv[head] = rest.strip()
    if kv.get('active') != 'active':
        return 'fail', [f'chrony.service is {kv.get("active") or "unknown"}, not active'], True
    if len(prefer) != 1:
        return 'fail', [f'/etc/chrony/conf.d/greybeard-timesync.conf marks {len(prefer)} servers prefer, not one '
                        '(the Pi; --fresh writes it from the bare files)'], True
    pi = prefer[0]
    tr = kv.get('tracking', '').split(',')
    sel = next((x for x in sources if len(x) >= 10 and x[1] == '*'), None)
    try:
        system = float(tr[4]) if len(tr) >= 7 else None
        rms = float(tr[6]) if len(tr) >= 7 else None
        offset = float(sel[7]) if sel else None
    except ValueError:
        return 'fail', ['chronyc tracking or sources did not parse'], True
    if sel is None:
        return 'fail', ['chrony has no selected source (the Pi is not selected)'], False
    if sel[2] != pi:
        what = 'its PPS refclock' if sel[0] == '#' else 'another source (not the Pi)'
        return 'fail', [f'chrony\'s selected source is {what}, offset {offset * 1e6:+.1f} us; the Pi is not selected'], False
    stratum = ntp.get('Stratum', '?')
    refid = ntp.get('Reference ID', '?').split(' ')[0]
    if stratum != '1' or refid != PPS_REFID:
        return 'fail', [f'the Pi is selected, and it says stratum {stratum}, reference {refid}: it is not on its PPS '
                        f'(stratum 1, {PPS_REFID})'], False
    ev = (f'selected source: the Pi (stratum 1, on its PPS); offset to the Pi {offset * 1e6:+.1f} us, system time '
          f'{system * 1e6:+.1f} us, RMS offset {rms * 1e6:.1f} us; bound {bound * 1e6:.0f} us')
    if abs(offset) > bound or abs(system) > bound:
        return 'fail', [f'over the bound: {ev}'], False
    return 'pass', [ev], True


def timesync_check(io, wait=TIMESYNC_WAIT_S, poll=TIMESYNC_POLL_S, sleep=time.sleep, clock=time.monotonic):
    """T2's timesync check: read until it passes, it fails for good, or `wait` seconds have gone."""
    end = clock() + wait
    while True:
        _rc, outp = io.host('timesync')
        res, ev, final = timesync_verdict(outp)
        if final or clock() + poll > end:
            return res, ev
        sleep(poll)


def run_check(io, name, arg):
    """(result, evidence): result 'pass', 'fail' or 'skip'. Every value read is masked."""
    if name == 'timesync':
        return timesync_check(io)
    if name == 'store':
        return store_verdict(io.host('store')[1])
    if name == 'recorded':
        return recorded_verdict(io.host('recorded')[1])
    if name == 'munin-decode':
        return munin_verdict(io.munin('munin-decode'))
    if name == 'core':
        st = io.api({'cmd': 'status'})
        ok = st.get('ok') is True and (st.get('keying') or {}).get('controller') == 'answering'
        return ('pass' if ok else 'fail'), [f'status ok {st.get("ok")}, controller {mask(str((st.get("keying") or {}).get("controller")))}']
    if name == 'dummy':
        r = io.api({'cmd': 'steps'})
        d = ((r.get('steps') or {}).get('dummy_load') or {}) if r.get('ok') else {}
        if d.get('ok') is True:
            return 'pass', [f'the dummy load is confirmed (attested {mask(str(d.get("attested")))}, written {mask(str(d.get("written")))})']
        why = d.get('why') or r.get('error') or 'no steps reply'
        return 'fail', [f'{DUMMY_REFUSED} on {io.station}: {mask(str(why))}; confirm it on its kiosk, SETTINGS > STEPS']
    if name == 'ale':
        walked = []
        for attempt in range(2):
            try:
                d = ale_row(io)
            except (DriverError, OSError, ValueError, RuntimeError) as e:
                return 'fail', [mask(str(e))] + walked
            if d.get('ok') is True:
                return 'pass', walked + [f'ALE ANSWER granted ({", ".join(d.get("granted") or [])})']
            if d.get('applies') is False:
                return 'skip', [f'ALE ANSWER on {io.station}: {mask(str(d.get("why")))}'] + walked
            if attempt or d.get('ok') is not False:
                why = d.get('why') or 'no ale_answer row in steps'
                return 'fail', [f'ALE ANSWER not granted on {io.station}: {mask(str(why))}'] + walked
            walked.append(f'WALK {io.station} SETTINGS > STEPS > ALE ANSWER')
            try:
                on_kiosk(io, lambda drv: ale_steps_walk(io, drv))
            except (DriverError, NotApplicable, OSError, ValueError, RuntimeError) as e:
                # A lost screen acknowledgement need not mean the grant failed. Read steps again.
                walked.append(mask(str(e)))
    if name == 'voice-decoders':
        status = io.ctl_status()
        decoders = status.get('voice_decoders')
        if status.get('ok') is not True or not isinstance(decoders, dict):
            return 'fail', ['the controller did not report voice decoder readiness']
        if not decoders:
            return 'skip', ['no voice profile is configured']
        # MELPe is side-loaded by MARS members (Alex, 2026-12-05): its library absent is "not installed", a skip;
        # any other MELPe problem still fails
        absent = [p for p, why in decoders.items() if p.startswith('melpe-') and why == MELPE_ABSENT]
        problems = [mask(f'{profile}: {why}') for profile, why in decoders.items()
                    if why is not None and profile not in absent]
        if problems:
            return 'fail', problems
        present = len(decoders) - len(absent)
        if absent:
            return 'skip', [f'MELPe not installed: {", ".join(absent)}'] + \
                ([f'{present} other configured voice decoder(s) present'] if present else [])
        return 'pass', [f'{len(decoders)} configured voice decoder(s) present']
    if name == 'frontend':
        # #116: only gale-rx at startup sets the pairs. Preserve the first read as a finding.
        findings = []
        for attempt in range(2):
            try:
                rep = io.ctl_call({'cmd': 'frontend', 'check': True})
                if rep.get('ok') is not True:
                    return 'fail', [mask(f'the front end was not read on {io.station}: {rep.get("reason") or "no reason given"}')] + findings
                w = rep.get('written') or []
                warns = [mask(x) for x in rep.get('blocked') or []]
                if not w:
                    detail = f'{rep.get("checked")} pairs read, VFO {rep.get("vfo")}'
                    return 'pass', findings + [f'the front end is as the station sets it ({detail})'] + warns
                diff = mask(f'{io.station}: the front end differs on {len(w)} pair(s): ' +
                            ', '.join(f"{x['addr']} {x['what']}" for x in w))
                if attempt:
                    return 'fail', [diff + ' after restarting gale-rx'] + findings
                findings.append(f'FINDING {diff}; restarting gale-rx')
                rc, _ = io.host('restart-controller')
                if rc:
                    return 'fail', [f'{io.station}: gale-rx restart failed (exit {rc})'] + findings
            except (DriverError, OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as e:
                return 'fail', [mask(f'{io.station}: {e}')] + findings
    if name == 'audio':
        # #122, #123: each radio the controller drives is on a sound card read from the system, with both levels read.
        r = io.api({'cmd': 'audio_status'})
        if not r.get('ok'):
            return 'fail', [f'audio_status on {io.station}: {mask(str(r.get("error") or "no reply"))}']
        rows = r.get('radios') or []
        bad, seen = [], []
        for x in rows:
            name = mask(str(x.get('radio')))
            if x.get('kind') == 'none':
                seen.append(f'{name}: no sound card ({mask(str(x.get("why") or ""))})')
                continue
            cap, play = x.get('capture') or {}, x.get('playback') or {}
            if not x.get('card') or x.get('ok') is not True:
                bad.append(f'{name}: no sound card ({mask(str(x.get("why") or ""))})')
            elif not cap and not play:
                bad.append(f'{name}: card {mask(str(x.get("card")))} shows no level control ({mask(str(x.get("why") or ""))})')
            else:
                # a card may have one control only (a USB codec with a speaker volume and no microphone gain): the
                # direction with none is said, not failed
                seen.append(f'{name}: {mask(str(x.get("card")))} on {x.get("where")}, '
                            + ', '.join(f'{word} {lv["percent"]}%' if lv else f'no {word} control'
                                        for word, lv in (('receive', cap), ('transmit', play)))
                            + (f' (not the configured card: {mask(str(x.get("why")))})' if x.get('differs') else ''))
        if bad:
            return 'fail', bad + seen
        return ('pass', seen) if seen else ('fail', ['audio_status lists no radio'])
    if name == 'arqdrop':
        # The 5066 test drop (Alex, 2026-12-01): only choice 6's ARQ leg sets it, at run time, and clears it after; a
        # deployed station with it on fails T2.
        a = io.ctl_status().get('arq')
        if a is None:
            return 'pass', ['the controller runs no 5066 node: no test drop']
        on = (a.get('test_drop') or {}).get('setting')
        if on:
            return 'fail', [f'the 5066 test drop is on in gale-rx ({mask(str(on))}): only choice 6\'s ARQ leg sets it; '
                            'restart gale-rx or send arq_test_drop with an empty spec']
        # The T1 stand's hold (arq_test_hold, a --test-fakes request; issue #95): a station that has one set, or a
        # frame held by it, is running test code.
        hold = a.get('test_hold') or {}
        if hold.get('setting') or hold.get('held'):
            return 'fail', [f'the 5066 test hold is on in gale-rx (setting {mask(str(hold.get("setting")))}, a frame '
                            f'held: {bool(hold.get("held"))}): only the T1 stand sets it; gale-rx runs with --test-fakes']
        return 'pass', ['the 5066 test drop and test hold are off']
    if name == 'book':
        # ARG: ADDR SERVICE: a row of the run's service holds the address.
        addr, _, service = arg.partition(' ')
        service = service.strip()
        if not service:
            return 'fail', [f'book {mask(addr)}: no service named']
        rows = io.api({'cmd': 'book_list'}).get('entries') or []
        hit = [r for r in rows if addr in (r.get('call'), r.get('ale'), r.get('ri')) and r.get('service') == service]
        return ('pass' if hit else 'fail'), [f'{len(hit)} {service} book row(s) hold {mask(addr)}, of {len(rows)}']
    if name == 'plan':
        # Every worked service's park channel (its table, services_list) and send channel (the controller) is in
        # the core's channel plan: a send on a channel the plan lacks is refused (T3, 2026-11-30).
        svcs = [x for x in io.api({'cmd': 'services_list'}).get('services') or [] if x.get('worked') is True]
        send = io.ctl_status().get('send_channel') or {}
        plan = io.api({'cmd': 'channels_list'}).get('channels') or []
        held = {((r.get('name') or '').upper(), r.get('service')) for r in plan if r.get('held') is not False}
        miss, n = [], 0
        for x in svcs:
            for what, ch in (('park', x.get('park_channel')), ('send', send.get(x['service']))):
                if ch:
                    n += 1
                    if (ch.upper(), x['service']) not in held:
                        miss.append(f'{x["service"]} {what} channel {mask(ch)}')
        if not svcs:
            return 'fail', ['no service is worked']
        return ('fail' if miss else 'pass'), ([f'not in the core\'s channel plan: {", ".join(miss)}'] if miss else []) + \
            [f'{n} park and send channel(s) of {len(svcs)} worked service(s), in a plan of {len(held)} channel(s)']
    if name == 'ptt':
        # The PTT line the core and kiosk read (keying_settings ptt_line) is the one the PTT gate keys (steps ptt,
        # gale-key's). A radio head that keys itself has no gale-key and no PTT line here.
        st = io.api({'cmd': 'steps'})
        gk = (st.get('steps') or {}).get('ptt') if st.get('ok') else None
        core = (io.api({'cmd': 'keying_settings'}).get('keying') or {}).get('ptt_line')
        if not gk:
            return 'pass', [f'no PTT line from the controller (a radio head keys itself); the core\'s is {core}']
        ok = bool(core) and core.upper() == str(gk).upper()
        return ('pass' if ok else 'fail'), [f'the core\'s ptt_line {core}, the PTT gate\'s {gk}']
    if name == 'kiosk':
        rc, outp = io.host('drm')
        states = outp.split()
        if 'connected' not in states:
            return 'fail', [f'no display output is connected ({len(states)} connectors read {", ".join(sorted(set(states))) or "nothing"})']
        io.open()
        c = None
        try:
            c, took, tries = kiosk_check_open(io.kiosk)
        except DriverError as e:
            return 'fail', [f'a display is connected; the relay did not let a walk in: {mask(str(e))[:200]}']
        finally:
            if c is not None:
                c.close()   # the relay serves one walk at a time: free it for the next check or T3
        if took > 8:
            return 'fail', [f'the relay answered in {took:.1f} s, over 8 s']
        again = f' (after {tries - 1} refusal(s))' if tries > 1 else ''
        return 'pass', [f'{states.count("connected")} display output(s) connected; the relay answered in {took:.1f} s{again}']
    if name in ('sis', 'park'):
        c = io.ctl_status()
        if name == 'sis':
            sis = c.get('sis') or {}
            ok = arg in (sis.get('sockets') or []) and not sis.get('why')
            return ('pass' if ok else 'fail'), [f'SIS sockets {sis.get("sockets")}, why {mask(str(sis.get("why")))!r}']
        want = (c.get('send_channel') or {}).get(arg)
        tx = [r for r in c.get('radios') or [] if r.get('transmit')]
        on = [r for r in tx if r.get('radioChannel') == want and want]
        return ('pass' if on else 'fail'), [f'{arg} send channel {mask(str(want))}; transmitters on ' +
                                            ', '.join(f'{r.get("radio")} {mask(str(r.get("radioChannel")))}' for r in tx)]
    if name == 'live110a':
        rc, outp = io.host('live110a')
        try:
            st = json.loads(outp)
        except ValueError:
            return 'fail', ['no live-110a status file (/run/gale-live-110a*/status.json)']
        age = time.time() - float(st.get('utc') or 0)
        ok = st.get('dte_up') is True and st.get('lost') == 0 and age < 30
        return ('pass' if ok else 'fail'), [f'dte_up {st.get("dte_up")}, lost {st.get("lost")}, written {age:.0f} s ago']
    if name == 'manifest':
        rc, outp = io.manifest()
        lines = [x for x in outp.splitlines() if x.strip()]
        mid = re.search(r'manifest_id ([0-9a-f]{64})', outp)
        if mid:
            io.manifest_id = mid.group(1)
        diffs = [mask(x) for x in lines if x.startswith('DIFF ')]
        tail = mask(lines[-1]) if lines else 'no output'
        if rc == 0 and mid:
            return 'pass', [tail]
        return 'fail', (diffs[:8] + ([f'... {len(diffs) - 8} more'] if len(diffs) > 8 else []) + [f'exit {rc}: {tail}'])
    if name == 'tables':
        rc, outp = io.host('tables')
        lines = [mask(x) for x in outp.splitlines() if x.strip()]
        bad = [x for x in lines if 'exit 0' not in x]
        return ('pass' if lines and not bad else 'fail'), lines or ['nothing ran']
    raise WalkError(name)


def summary_text(s):
    """last.txt: the summary in at most 40 lines."""
    lines = [f'{s["result"].upper()} {s["suite"]} {s["tier"]} run {s["run_id"]} ({s.get("seconds", 0):.0f} s)']
    keep = set()  # a measurement's lines (kind 'measure') always show, and the cap never drops them
    for x in s.get('link_quality') or []:   # a miss that is link quality (tools/link_quality.py): logged, not failed
        keep.add(len(lines))
        lines.append(x)
    if s.get('link_quality_reason'):
        keep.add(len(lines))
        lines.append(f'  reason: {s["link_quality_reason"]}')
    ff = s.get('first_failure')
    if ff:
        lines.append(f'first failure: {ff.get("phase")} / {ff.get("walk")}: {ff.get("step") or ""}')
        lines.append(f'  reason: {ff.get("reason")}')
        if ff.get('last_event'):
            lines.append(f'  last event: {ff["last_event"]}')
    # Over 40 lines, a phase that passed is its one line, so every phase shows (rule 9); the .json has all.
    long = len(lines) + sum(1 + len(p['steps']) for p in s['phases']) > 40
    for p in s['phases']:
        lines.append(f'{p["result"].upper():4} {p["name"]} ({p["seconds"]:.0f} s)')
        if any(st['kind'] == 'measure' for st in p['steps']):
            keep.add(len(lines) - 1)
            for st in p['steps']:
                keep.add(len(lines))
                lines.append(f'  {st.get("label") or ""}')
            continue
        trip = s['tier'] == 'T3' and (p['name'].startswith('both ways, both kiosks through their relays') or p['name'] == 'playwright')
        if trip:
            keep.add(len(lines) - 1)
        for st in ([] if long and not trip and p['result'] in ('pass', 'skip') else p['steps']):
            if trip:
                keep.add(len(lines))
            if st['kind'] == 'timing':
                v = s.get('timings', {}).get(st['name'])
                lines.append(f'  timing {st["name"]}: ' + (f'{v} s' if v is not None else 'not measured'))
                continue
            what = st.get('label') or st.get('name') or ''
            lines.append(f'  {st["result"].upper():4} {st["kind"]} {st.get("station", "")} {what} ({st["seconds"]:.0f} s)'.rstrip())
    r = s.get('restore') or {}
    if r.get('result'):
        lines.append(f'restore: {r["result"]}, before {r.get("before")}, after {r.get("after")}')
    if len(lines) > 40:
        room, kept, dropped = 39 - len(keep), [], 0
        for i, x in enumerate(lines):
            if i in keep or room > 0:
                room -= i not in keep
                kept.append(x)
            else:
                dropped += 1
        lines = kept + [f'... {dropped} more lines in the .json']
    return '\n'.join(mask(x) for x in lines) + '\n'


def write_summary(s, d, stem):
    """<stem>.json and <stem>.txt in d; the one before kept as prev.json."""
    os.makedirs(d, exist_ok=True)
    j = os.path.join(d, f'{stem}.json')
    if os.path.exists(j):
        os.replace(j, os.path.join(d, 'prev.json' if stem == 'last' else f'{stem}.prev.json'))
    with open(j + '.new', 'w', encoding='utf-8') as f:
        json.dump(mask_deep(s), f, indent=1, ensure_ascii=False)
        f.write('\n')
    os.replace(j + '.new', j)
    with open(os.path.join(d, f'{stem}.txt'), 'w', encoding='utf-8') as f:
        f.write(summary_text(s))


# ---- T0 and T1: the round-trip tests (apps/gale-web/e2e-roundtrip), with this file's summary ----------
# T0 reads the code: the core's contract in gale-web, the testids, the types, the unit tests and this
# runner's own tests. T1 starts one appliance-core --loopback-pair here and runs the round trip
# (playwright.roundtrip.config.ts) on it: both stations' real screens, served by their own core,
# each step checked on the screen against the core's reply, and every reply against core-api.json.
# Before the round trip, T1 runs the Appendix A transmitter's loopback gate on its modem programs
# (docs/appa-tx.md); T0 runs that test's DTE cases, which need no modem. Then the 110D WID 0 Poor gate
# (tests/test_m110d_wid0_poor.py, #23) on m110d_rx, the receiver gale-rx runs on recordings.
# Both write <summary dir>/last.json and last.txt, the one before kept as prev.json, as T2 and T3 do.

UI_AUDITS = ('vocab', 'naming', 'editable', 'keymap', 'simplecase')
UI_AUDIT_TESTS = ('tests/test_ui_audit_vocab.py', 'tests/test_ui_audit_naming.py', 'tests/test_ui_audit_editable.py',
                  'tests/test_ui_keymap.py', 'tools/ui_audit/test_simplecase.py')

T0_STE_LABEL = 'STE check (warnings only): tools/ste_check.py'
T0_CHECKS = (
    ('mode table: every offered mode has a row', [sys.executable, '-I', 'tools/mode_table.py', 'check'], REPO),
    ('core-api.json: gale-web\'s copy and its .gen.ts', ['node', 'scripts/core-api.mjs', 'check'], GALE_WEB),
    ('testids: testid.gen.ts current, every test names an id the app draws', ['node', 'scripts/gen-testids.mjs', 'check'], GALE_WEB),
    ('types: tsc -b (app, e2e, e2e-roundtrip)', ['npx', 'tsc', '-b'], GALE_WEB),
    # vitest's check-offline test reads the built dist/ (scripts/check-offline.test.mjs), so build it first.
    ('build: vite build (the dist/ vitest\'s offline check reads)', ['npx', 'vite', 'build'], GALE_WEB),
    ('unit tests: vitest', ['npx', 'vitest', 'run'], GALE_WEB),
    ('runner tests: tests/test_agent_walk_run.py', [sys.executable, '-I', 'tests/test_agent_walk_run.py'], REPO),
    ('T2 and T3 tests: tests/test_agent_walk_tiers.py', [sys.executable, '-I', 'tests/test_agent_walk_tiers.py'], REPO),
    ('ALE leg tests: tests/test_ale_leg.py', [sys.executable, '-I', 'tests/test_ale_leg.py'], REPO),
    # The one link quality rule choice 6's steps share (#190).
    ('link quality tests: tests/test_link_quality.py', [sys.executable, '-I', 'tests/test_link_quality.py'], REPO),
    # Choice 6's step order against scripts/test-menu.sh (fake legs, no station); without it a step added to the menu
    # leaves these call lists stale unseen.
    ('test menu tests: tests/test_test_menu.py', [sys.executable, '-I', 'tests/test_test_menu.py'], REPO),
    # The harness's targets against what they name (T0 checks, test files, T1 flags, the menu's station steps) and
    # its runner with every command faked (tools/harness.py, docs/harness.md).
    ('harness waits: tests/test_harness_waits.py', [sys.executable, '-I', 'tests/test_harness_waits.py'], REPO),
    ('JITC coverage: tests/test_jitc_coverage.py', [sys.executable, '-I', 'tests/test_jitc_coverage.py'], REPO),
    ('path map: every tracked file is covered', [sys.executable, '-I', 'tools/harness.py', 'check-path-map'], REPO),
    ('harness tests: tests/test_harness.py', [sys.executable, '-I', 'tests/test_harness.py'], REPO),
    # The station maps' file lists against git ls-files, so a spec added to e2e-roundtrip/ cannot drift out of one.
    ('deploy station tests: tests/test_deploy_station.py', [sys.executable, '-I', 'tests/test_deploy_station.py'], REPO),
    # The station store is guarded in the deploy code (Alex, 2026-12-10, "Guard the code"): a write outside the db-dir,
    # its backup and lost+found fails here.
    ('store guard: tests/test_store_guard.py', [sys.executable, '-I', 'tests/test_store_guard.py'], REPO),
    # The Appendix A transmit DTE against a fake modem; T1 runs it again with the loopback (docs/appa-tx.md).
    ('Appendix A transmit: tests/test_appa_tx.py (the DTE, no modem)', [sys.executable, '-I', 'tests/test_appa_tx.py'], REPO),
    # The keyer makes no disk sync between the order and PTT on (#99), and gale-rx never passes a burst the modem did
    # not verify up to the core or the ARQ node (#103). Only those gates, not the whole suites.
    ('key path: no disk sync before PTT on (#99): tests/test_gale_key.py -k no_disk_sync -k blocked_key_up',
     [sys.executable, '-I', 'tests/test_gale_key.py', '-k', 'no_disk_sync', '-k', 'blocked_key_up'], REPO),
    ('untrusted burst: never to the core (#103): tests/test_gale_rx.py -k untrusted_modem_result',
     [sys.executable, '-I', 'tests/test_gale_rx.py', '-k', 'untrusted_modem_result'], REPO),
    # New code names no service: a service's name and rules live in its table (docs/services.md).
    ('service names: tests/test_no_service_names.py', [sys.executable, '-I', 'tests/test_no_service_names.py'], REPO),
    ('guide coverage: tests/test_guide_coverage.py', [sys.executable, '-I', 'tests/test_guide_coverage.py'], REPO),
    # The UI review's audits: each one's committed docs/ui-review output against a fresh run (offline, deterministic;
    # the core spec is read at the ref the committed output records). The walk's record is checked by the stub e2e step.
    *[(f'ui audit: tools/ui_audit/{n}.py --check', [sys.executable, '-I', f'tools/ui_audit/{n}.py', '--check'], REPO)
      for n in UI_AUDITS],
    ('ui audit tests: tests/test_ui_audit_*.py, tests/test_ui_keymap.py, tools/ui_audit/test_simplecase.py',
     ['bash', '-c', 'set -e; for t in "$@"; do "$0" -I "$t"; done', sys.executable, *UI_AUDIT_TESTS], REPO),
    # The STE words (#165): the checker's own tests, then the check itself. It reports warnings and never fails T0
    # (tools/ste_check.py); its summary lines go in the step's evidence.
    ('STE check tests: tests/test_ste_check.py', [sys.executable, '-I', 'tests/test_ste_check.py'], REPO),
    (T0_STE_LABEL, [sys.executable, '-I', 'tools/ste_check.py'], REPO),
)
# After T0_CHECKS: the stub e2e specs (apps/gale-web/e2e, playwright.config.ts), with T1's browser (t1_inputs, use_running:
# the gale-web dependencies and the Playwright browser only). Its two web servers take ports 5173 and 4173.
T0_E2E = 'stub e2e: playwright test (apps/gale-web/e2e)'
T0_E2E_TIMEOUT_S = 1200
T1_APPA_TX = 'Appendix A transmit loopback: tests/test_appa_tx.py --modem-bin'
T1_WID0_POOR = '110D WID 0 on ITU Poor at -1 dB: tests/test_m110d_wid0_poor.py --modem-bin'
RT_A, RT_B = 'AAM491', 'AAM492'        # made-up calls of the pair (the core's own test fixtures use them)
RT_PORTS = {'a_web': 4101, 'b_web': 4102, 'a_api': 4110, 'b_api': 4111}


def _tier_summary(tier, name):
    run_id = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())
    return {'run_id': run_id, 'tier': tier, 'suite': name, 'started': run_id, 'ended': None, 'result': 'pass',
            'first_failure': None, 'versions': {'commits': {}, 'manifest': {}}, 'phases': [], 'timings': {},
            'restore': {'result': None, 'before': None, 'after': None}, 'logs': []}


def _tier_end(summary, summary_dir, started, out):
    if 'tested_commit' in summary and (not summary['tested_commit'] or
                                       summary['tested_commit'] != test_slot.clean_commit(REPO)):
        summary.pop('tested_commit', None)
    failed = any(p['result'] == 'fail' for p in summary['phases'])
    summary['result'] = 'fail' if failed or summary['first_failure'] else 'pass'
    summary['ended'] = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())
    summary['seconds'] = round(time.time() - started, 1)
    try:
        summary['versions']['commits']['runner'] = subprocess.run(['git', '-C', REPO, 'rev-parse', '--short', 'HEAD'],
                                                                  capture_output=True, text=True).stdout.strip()
    except OSError:
        pass
    if mode_table.active and os.getenv('GALE_REMOTE_MODE_ROWS'):
        summary['mode_rows'] = mode_table.active.rows
    write_summary(summary, summary_dir, 'last')
    test_slot.publish_pass(REPO, summary['tier'].lower(), summary)
    out(f'{summary["result"].upper()} {summary["suite"]} ({summary["tier"]}) in {summary["seconds"]:.0f} s: '
        f'{os.path.join(summary_dir, "last.txt")}')
    return 1 if summary['result'] == 'fail' else 0


def _run_group(argv, cwd, env=None, timeout=1800, cancel=None):
    """(exit code, output) of argv run in a process group of its own. On a timeout, an interrupt or any
    other exception the whole group is stopped before this returns or raises: npx's node and Playwright's
    workers with it, so nothing it started still holds a kiosk relay (one walk at a time) afterwards."""
    p = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, start_new_session=True)
    try:
        deadline = time.monotonic() + timeout
        while True:
            if cancel is not None and cancel.is_set():
                raise _Interrupted('T0 checks cancelled')
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise subprocess.TimeoutExpired(argv, timeout)
            try:
                out, _ = p.communicate(timeout=min(remaining, 0.25) if cancel is not None else remaining)
                return p.returncode, out
            except subprocess.TimeoutExpired:
                if cancel is None:
                    raise
    except BaseException:
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(p.pid, sig)
            except ProcessLookupError:
                break
            try:
                p.wait(5)
                break
            except subprocess.TimeoutExpired:
                continue
        raise


def _check(label, argv, cwd, rundir, env=None, timeout=1800, cancel=None):
    """One command as one step: pass on exit 0; its whole output in the run's directory."""
    t0 = time.time()
    log_label = label if label.startswith('ui audit:') else label.split(':')[0]
    log = os.path.join(rundir, re.sub(r'[^a-z0-9]+', '-', log_label.lower()).strip('-') + '.log')
    try:
        code, text_ = _run_group(argv, cwd, env, timeout, cancel)
    except (OSError, subprocess.TimeoutExpired) as e:
        code, text_ = -1, f'{type(e).__name__}: {e}'
    with open(log, 'w', encoding='utf-8') as f:
        f.write(mask(text_))
    lines = [x.rstrip() for x in re.sub(r'\x1b\[[0-9;]*m', '', text_).splitlines() if re.search(r'[A-Za-z0-9]', x)]
    # The first line that names what failed (vitest's FAIL, a test's FAIL:, an error), else the last line.
    first = next((x.strip() for x in lines if re.match(r'\s*(FAIL\b|×|ERROR|Error|error[: ]|AssertionError|Traceback)', x)), None)
    tail = [mask(x) for x in ([first] if first else []) + lines[-12:]] if code else []
    if label == T0_STE_LABEL and code == 0:
        tail = [mask(x) for x in lines if x.startswith('ste check')]    # the warning counts of each language and profile
    return {'line': None, 'kind': 'check', 'label': label, 'result': 'pass' if code == 0 else 'fail',
            'seconds': round(time.time() - t0, 1), 'evidence': tail + [f'log: {log}']}


T0_NPM_CI = ('dependencies: npm ci (gale-web has no node_modules; install from package-lock.json)', ['npm', 'ci'])


# Each T0 check's id: its log file's stem (_check), so `t0 --only ID` and tools/harness.py name a check by the file its
# output goes to. The stub e2e step's id is T0_E2E_ID. The vitest step reads the built dist/, so --only unit-tests runs
# the build first (T0_ONLY_NEEDS).
T0_E2E_ID = 'stub-e2e'
T0_ONLY_NEEDS = {'unit-tests': ('build',)}


def t0_check_id(label):
    """The id of the T0 check named label: the stem of the log _check writes for it."""
    if label == T0_E2E:
        return T0_E2E_ID
    log_label = label if label.startswith('ui audit:') else label.split(':')[0]
    return re.sub(r'[^a-z0-9]+', '-', log_label.lower()).strip('-')


def t0_ids():
    """Every T0 check's id, in T0's order, the stub e2e last."""
    return [t0_check_id(c[0]) for c in T0_CHECKS] + [T0_E2E_ID]


def t0_only(only):
    """The T0 check ids to run for --only ONLY (ids, any order), in T0's order, with what each needs first
    (T0_ONLY_NEEDS). An id T0 does not have: WalkError, naming every known id."""
    known = t0_ids()
    bad = [x for x in only if x not in known]
    if bad:
        raise WalkError(f't0 --only: no check {", ".join(bad)}; the checks are: {", ".join(known)}')
    want = set(only)
    for x in only:
        want.update(T0_ONLY_NEEDS.get(x, ()))
    return [x for x in known if x in want]


def t0_plan(web=GALE_WEB, only=None):
    """T0's steps: npm ci first when web has no node_modules (a fresh tree), then T0_CHECKS (only those whose id is in
    only, when only is given)."""
    if (only and set(only) <= preflight.NO_WEB) or os.path.isdir(os.path.join(web, 'node_modules')):
        first = []
    else:
        first = [(T0_NPM_CI[0], T0_NPM_CI[1], web)]
    checks = [c for c in T0_CHECKS if only is None or t0_check_id(c[0]) in only]
    return first + checks


class T0Settings:
    """One set of launch settings and one wait timer for the whole T0 run."""
    def __init__(self, out=print):
        self.workers = 4
        self.guard = None
        if 'GALE_UNIT_WORKERS' in os.environ or 'GALE_LOAD_LIMIT' in os.environ:
            import load_guard
            try:
                self.workers = load_guard.unit_workers(os.environ.get('GALE_UNIT_WORKERS', self.workers))
                report = (lambda line: print(line, flush=True)) if out is print else out
                self.guard = load_guard.LoadGuard(os.environ, report)
            except load_guard.UsageError as exc:
                raise WalkError(str(exc)) from exc

    def wait(self, cancel=None):
        while self.guard and not (cancel and cancel.is_set()) and not self.guard.ready():
            time.sleep(1)


def t0_checks(plan, rundir, settings=None):
    """Run independent checks concurrently, yielding results in plan order."""
    settings = settings or T0Settings()
    cancel = threading.Event()

    def check_batch(batch):
        results = []
        for spec in batch:
            settings.wait(cancel)
            if cancel.is_set():
                break
            results.append(_check(*spec, rundir, cancel=cancel))
        return results

    # The vite build and vitest share dist/. Give them one worker in that order.
    batches = []
    for spec in plan:
        if (spec[0].startswith('unit tests: vitest') and batches
                and batches[-1][-1][0].startswith('build: vite build')):
            batches[-1].append(spec)
        else:
            batches.append([spec])

    with ThreadPoolExecutor(max_workers=settings.workers) as pool:
        try:
            for batch in pool.map(check_batch, batches):
                yield from batch
        finally:
            cancel.set()


def run_t0(summary_dir=None, out=print, only=None):
    """T0: the static checks, each one step of one phase. 0 pass, 1 fail. only: the ids of the checks to run
    (t0_only); the rest are not run, and the summary goes to local/test-results/T0-only unless summary_dir is given,
    so a part never stands in for the whole T0 (it records no tested_commit)."""
    only = t0_only(only) if only else None
    # Direct callers have no CLI preflight. Revalidate after a potentially long slot wait.
    try:
        preflight.t0(only)
    except preflight.Refusal as exc:
        out(str(exc))
        return 2
    summary_dir = summary_dir or os.path.join(REPO, 'local', 'test-results', 'T0-only' if only else 'T0')
    summary = _tier_summary('T0', f'T0 static checks (only {", ".join(only)})' if only else 'T0 static checks')
    if not only:
        summary['tested_commit'] = test_slot.clean_commit(REPO)
    rundir = os.path.join(summary_dir, 'runs', summary['run_id'])
    os.makedirs(rundir, exist_ok=True)
    summary['logs'] = [rundir]
    started = time.time()
    steps = []

    def record(st):
        steps.append(st)
        label = st['label']
        out(f'{st["result"].upper():4} {label} ({st["seconds"]:.0f} s)')
        if st['result'] == 'fail' and not summary['first_failure']:
            summary['first_failure'] = {'phase': 'T0', 'walk': None, 'step': label,
                                        'reason': (st['evidence'][0] if len(st['evidence']) > 1 else 'failed'),
                                        'last_event': st['evidence'][-1]}

    settings = T0Settings(out)
    plan = t0_plan(only=only)
    if plan and plan[0][0] == T0_NPM_CI[0]:
        label, argv, cwd = plan.pop(0)
        settings.wait()
        record(_check(label, argv, cwd, rundir))
    if not summary['first_failure']:
        for step in t0_checks(plan, rundir, settings):
            record(step)
        if only is None or T0_E2E_ID in only:
            settings.wait()
            record(run_t0_e2e(rundir, out))
    steps.append({'line': None, 'kind': 'check', 'label': 'lint: gale-web has no lint config (no eslint), so none runs',
                  'result': 'skip', 'seconds': 0, 'evidence': []})
    summary['phases'].append({'name': 'T0', 'result': 'fail' if any(x['result'] == 'fail' for x in steps) else 'pass',
                              'seconds': round(time.time() - started, 1), 'steps': steps})
    return _tier_end(summary, summary_dir, started, out)


def run_t0_e2e(rundir, out=print):
    """T0's stub e2e step: the browser T1 uses (t1_inputs.resolve, use_running: no core, no modem), then every spec of
    apps/gale-web/e2e. A browser that cannot be had fails the step, naming why."""
    import t1_inputs
    t0 = time.time()
    try:
        got = t1_inputs.resolve(use_running=True, logdir=rundir, out=lambda *_: None)
    except t1_inputs.InputsMissing as e:
        return {'line': None, 'kind': 'check', 'label': T0_E2E, 'result': 'fail', 'seconds': round(time.time() - t0, 1),
                'evidence': [mask(f'no Playwright browser: {e}'), f'log: {rundir}']}
    # GALE_TASK_WALK_CHECK: the task walk writes its record under local/ui-audit/walk/ and fails on any byte that differs
    # from docs/ui-review/walk-tasks.*; TMPDIR keeps the browser's scratch under local/, never /tmp.
    tmp = os.path.join(REPO, 'local', 'tmp')
    os.makedirs(tmp, exist_ok=True)
    env = dict(os.environ, **got['env'], GALE_TASK_WALK_CHECK='1', TMPDIR=tmp)
    with t0_e2e_ports_lock(out):   # the fixed ports 5173 and 4173: another T0 run on this host waits its turn
        return _check(T0_E2E, ['npx', 'playwright', 'test', '--output', os.path.join(rundir, 'e2e')], GALE_WEB, rundir,
                      env=env, timeout=T0_E2E_TIMEOUT_S)


def _api_up(port, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        try:
            with socket.create_connection(('127.0.0.1', port), timeout=2) as c:
                c.sendall(b'{"cmd":"status"}\n')
                buf = b''
                while b'\n' not in buf:
                    chunk = c.recv(65536)
                    if not chunk:
                        break
                    buf += chunk
                if json.loads(buf.split(b'\n')[0]).get('ok'):
                    return True
        except (OSError, ValueError):
            pass
        time.sleep(0.3)
    return False


def _port_free(port):
    with socket.socket() as s:
        return s.connect_ex(('127.0.0.1', port)) != 0


def pair_service(services_from):
    """The one service of the pair's tables (the core's tests/fixtures/services) that is worked, sends and
    needs no identity file (keying.identity_file null). A service with one makes MAIN ask for its call,
    and that box takes the keys, so the pair works only a service without one. Read from the tables:
    no service is named here."""
    fit = []
    for f in sorted(os.listdir(services_from)):
        if not f.endswith('.json'):
            continue
        with open(os.path.join(services_from, f), encoding='utf-8') as fh:
            t = json.load(fh)
        if t.get('worked') is True and t.get('transmit') is True and (t.get('keying') or {}).get('identity_file') is None:
            fit.append(t.get('service'))
    if len(fit) != 1:
        raise WalkError(f'{services_from}: {len(fit)} tables are worked, send and need no identity file '
                        f'({", ".join(map(str, fit)) or "none"}); the pair needs exactly one')
    return fit[0]


def start_pair(core_bin, services_from, rundir, service):
    """One appliance-core --loopback-pair (A on 4101/4110, B on 4102/4111) in a fresh scratch dir."""
    busy = [p for p in RT_PORTS.values() if not _port_free(p)]
    if busy:
        raise DriverError(f'port(s) {busy} already in use: stop what holds them, or give --use-running')
    scratch = tempfile.mkdtemp(prefix='gale-rt-')
    svc = os.path.join(scratch, 'svc')
    os.makedirs(svc)
    for f in sorted(os.listdir(services_from)):
        if f.endswith('.json'):
            shutil.copy(os.path.join(services_from, f), svc)
            os.chmod(os.path.join(svc, f), 0o644)
    argv = [core_bin, '--loopback-pair', f'{RT_A},{RT_B}', '--loopback-bps', '0', '--db-dir', os.path.join(scratch, 'db'),
            '--api-port', str(RT_PORTS['a_api']), '--web-port', str(RT_PORTS['a_web']),
            '--web-root', os.path.join(GALE_WEB, 'dist'), '--services-dir', svc, '--services-unlocked',
            # pair_service's service alone: with a service that has an identity file worked, MAIN asks for its call.
            '--services', service, '--rx-service', service]
    log = open(os.path.join(rundir, 'core.log'), 'wb')
    # cwd: the core writes keying.json where it runs; keep it in the scratch, out of the checkout.
    proc = subprocess.Popen(argv, cwd=scratch, stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
    if not (_api_up(RT_PORTS['a_api']) and _api_up(RT_PORTS['b_api'])):
        _stop(proc, group=True)
        shutil.rmtree(scratch, ignore_errors=True)
        raise DriverError(f'the loopback pair did not answer status on {RT_PORTS["a_api"]} and {RT_PORTS["b_api"]} '
                          f'(see {rundir}/core.log)')
    return proc, scratch


class _Interrupted(BaseException):
    """SIGINT or SIGTERM during a tier: raised where the run is, so its finally stops what it started."""


class interrupts_raise:
    """SIGINT and SIGTERM raise _Interrupted for the length of the block (the handlers before are put
    back after), so a run killed by systemd or ^C still runs its finally: no core, unit or stand is
    left behind (the old core pair was, when killed)."""

    def __enter__(self):
        def raise_it(signum, _frame):
            raise _Interrupted(signal.Signals(signum).name)
        self.prev = {s: signal.signal(s, raise_it) for s in (signal.SIGINT, signal.SIGTERM)}
        return self

    def __exit__(self, *exc):
        for s, h in self.prev.items():
            signal.signal(s, h)
        return False


T1_LOCK = os.path.join(os.path.expanduser('~'), '.local', 'state', 'greybeard-ale', 't1-ports.lock')


# T0's stub e2e (apps/gale-web/playwright.config.ts) serves on the fixed ports 5173 and 4173 (--strictPort): two T0 runs
# on one host take turns there as T1's stands do (2026-12-10: two T0 runs on saga collided on 5173 and choice 6 stopped
# at its T0 step). T1 serves on 4100 and 4101, so the two locks are apart.
T0_E2E_LOCK = os.path.join(os.path.expanduser('~'), '.local', 'state', 'greybeard-ale', 't0-e2e-ports.lock')


class t1_ports_lock:
    """An exclusive flock on T1_LOCK for the length of the block: the stands use fixed ports, so two T1 runs
    on one host take turns. Reports elapsed time while waiting. The lock goes when the block ends, however it
    ends, and with the process if it dies."""
    WHAT = 'the T1 ports lock'
    WHO = 'another T1 run holds the stand'

    def __init__(self, out=print):
        self.out = out
        self.fd = None

    def path(self):
        return T1_LOCK

    def __enter__(self):
        path = self.path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o644)
        try:
            test_slot.wait_lock(self.fd, f'{self.WHAT} ({path}): {self.WHO}', self.out)
        except BaseException:
            os.close(self.fd)
            self.fd = None
            raise
        return self

    def __exit__(self, *exc):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None
        return False


class t0_e2e_ports_lock(t1_ports_lock):
    """The same turn-taking on T0_E2E_LOCK, around T0's stub e2e step (ports 5173 and 4173)."""
    WHAT = "the T0 stub e2e ports lock"
    WHO = "another T0 run's stub e2e holds ports 5173 and 4173"

    def path(self):
        return T0_E2E_LOCK


# T1's second phase: the controller stand (tests/rt_stand.py), two stations of the station's own
# modules with only the air faked, where the screens send (Ctrl+Enter, y) and receipt (K, y) and
# MSG-VIEW shows how a message was heard. The round trip is the same test as the loopback phase's,
# both ways, driven from both screens.
STAND_TEST = 'T1: the round trip both ways'
STANDING_TEST = 'T1: a kiosk standing grant'
RELAY_TEST = 'T1: standing routing'
STAND_PW_TIMEOUT_MS = 30 * 60 * 1000                # the test's cap on the stand: the air runs at real time
STAND_WAIT_MS = 60_000                              # each wait's cap there (ROADMAP 4.1 rule 5)


def _step_rec(label, ok, seconds, evidence):
    return {'line': None, 'kind': 'check', 'label': label, 'result': 'pass' if ok else 'fail',
            'seconds': round(seconds, 1), 'evidence': evidence}


T1_RW_STAND = 'reply-windows stand'     # T1's third phase: the live ALE and 5066 reply windows, both ways


def _failed_since(summary, n):
    """True when a phase appended from index n on failed."""
    return any(p['result'] == 'fail' for p in summary['phases'][n:])


def run_reply_windows_not_run(summary, why):
    """The reply-windows stand, recorded as a failed step when T1 cannot run it: T1 never passes without it."""
    label = f'{T1_RW_STAND}: not run, {why}'
    summary['phases'].append({'name': T1_RW_STAND, 'result': 'fail', 'seconds': 0,
                              'steps': [_step_rec(label, False, 0, [why])]})
    if not summary['first_failure']:
        summary['first_failure'] = {'phase': T1_RW_STAND, 'walk': None, 'step': label, 'reason': why, 'last_event': None}


def finish_relay(station, service, dest):
    """Only the routing walk sends to C on this disposable stand. Never cancel A/B traffic."""
    import emcon_leg
    queue = station.api(cmd='queue', limit=1000)
    if queue.get('ok') is not True:
        raise RuntimeError("A's relay queue could not be read")
    cancelled = []
    for row in queue.get('messages') or []:
        if (row.get('direction') == 'out' and row.get('service') == service and row.get('to') == dest
                and row.get('state') in ('queued', 'written')):
            if station.api(cmd='cancel', id=row['id']).get('ok') is not True:
                raise RuntimeError(f"could not cancel relay submission {row['id']}")
            cancelled.append(row['id'])
    status = station.api(cmd='status')
    keying = status.get('keying') or {}
    if status.get('ok') is not True or status.get('written') != 0 or status.get('queued') != 0:
        raise RuntimeError(f"A's relay handoff: written={status.get('written')}, queued={status.get('queued')}")
    if emcon_leg.core_grants(status) or emcon_leg.grant_modes(keying.get('grants')) != set():
        raise RuntimeError("A's relay grants did not read back clear")
    return cancelled


def run_stand_phase(summary, rundir, core_bin, modem_bin, out=print, extra_env=None, reply_windows=False,
                    standing_only=False, emcon_only=False, frontend_only=False, lqa_only=False):
    """The controller stand up, the round trip both ways on it from the screens, the stand down.
    Every unit it started is stopped in its finally (rt_stand.Stand.close), checked after. The controller stand runs
    with LQA polling and choice by LQA on (rt_stand.LQA_STAND); lqa_only: its LQA case alone, no round trip.
    reply_windows: the reply-windows stand instead. Its 5066 air is the Appendix A transmitters' simulated audio,
    not s5066-channel; after its round trip, the live ALE and 5066 reply windows, A calls B then B calls A. Its
    cases are gated on this stand's own steps, never on an earlier phase's failure."""
    # Routing adds C to A's book. Dispose of all three cores before starting the pair,
    # even when --standing-routing skips the round trip and live windows.
    if reply_windows and (extra_env or {}).get('GALE_T1_RLSU') != '1':
        n = len(summary['phases'])
        relay_dir = os.path.join(rundir, 'relay')
        os.makedirs(relay_dir, exist_ok=True)
        _run_stand_phase(summary, relay_dir, core_bin, modem_bin, out, extra_env, reply_windows=True, relay=True)
        if _failed_since(summary, n):
            return
    _run_stand_phase(summary, rundir, core_bin, modem_bin, out, extra_env, reply_windows,
                     standing_only, emcon_only, frontend_only, lqa_only)


def _run_stand_phase(summary, rundir, core_bin, modem_bin, out, extra_env, reply_windows,
                     standing_only=False, emcon_only=False, frontend_only=False, lqa_only=False, relay=False):
    sys.path.insert(0, os.path.join(REPO, 'tests'))
    import rt_stand
    started = time.time()
    steps = []
    title = ('standing routing stand' if relay else T1_RW_STAND if reply_windows else
             'EMCON stand' if emcon_only else 'front-end stand' if frontend_only else 'LQA stand' if lqa_only else 'controller stand')
    phase = {'name': (f'{title} (real core, gale-rx, gale-key, gale-tx, live-110a, Appendix A transmitters; '
                      'the air simulated audio)') if reply_windows else
                     'controller stand (real core, gale-rx, gale-key, gale-tx, live-110a; the air faked)',
             'result': 'pass', 'seconds': 0, 'steps': steps}
    summary['phases'].append(phase)
    n0 = len(summary['phases'])

    def fail(label, why, t0):
        steps.append(_step_rec(label, False, time.time() - t0, [mask(why)[-1500:]]))
        if not summary['first_failure']:
            summary['first_failure'] = {'phase': title, 'walk': None, 'step': label,
                                        'reason': mask(why).splitlines()[0][:300], 'last_event': None}
    stand, ran = None, False
    t0 = time.time()
    try:
        if not modem_bin:
            fail('stand up', 'no modem programs: --modem-bin DIR or GALE_MODEM_BIN, DIR holding m110_lan and '
                 'm110a_tx_file or DIR/bin holding them (t1 makes them itself when neither is given)', t0)
            return
        try:
            stand = rt_stand.Stand(core_bin, modem_bin, os.path.join(GALE_WEB, 'dist'), out=out,
                                   relay=relay, arq_audio=reply_windows, lqa=not reply_windows,
                                   rlsu_modems=os.environ.get('GALE_T1_RLSU_MODEMS', modem_bin)
                                   if (extra_env or {}).get('GALE_T1_RLSU') == '1' else None)
            stand.check_gain = not (reply_windows or emcon_only or frontend_only or lqa_only or relay)
            stand.up()
        except rt_stand.StandError as e:
            fail('stand up', str(e), t0)
            return
        steps.append(_step_rec('stand up', True, time.time() - t0, [f'stand {stand.root}, units {stand.units.prefix}*']))
        a, b = rt_stand.STATIONS
        # Each station's address in the run's service, read from its core as T3's SETUP reads it, against
        # the one the stand gave it (the other's book holds that one).
        addr = {}
        for x in (a, b):
            step, _, addr[x['key']] = address_step(lambda req, x=x: rt_stand.api_call(x['api'], req), rt_stand.SERVICE,
                                                   rt_stand.address(x), f"the stand's {x['key'].upper()} address")
            step['label'] = f"station {x['key'].upper()} address"
            steps.append(step)
            if step['result'] == 'fail' and not summary['first_failure']:
                summary['first_failure'] = {'phase': title, 'walk': None, 'step': step['label'],
                                            'reason': step['evidence'][0], 'last_event': None}
        if any(st_['result'] == 'fail' for st_ in steps):
            return
        rt_out = os.path.join(rundir, 'stand')
        env = dict(os.environ, **(extra_env or {}), GALE_RT_OUT=rt_out, GALE_RT_JSON=os.path.join(rundir, 'report-stand.json'),
                   GALE_A=a['call'], GALE_B=b['call'], GALE_A_ADDR=addr['a'], GALE_B_ADDR=addr['b'],
                   GALE_A_URL=f'http://127.0.0.1:{a["web"]}',
                   GALE_B_URL=f'http://127.0.0.1:{b["web"]}', GALE_A_API=str(a['api']), GALE_B_API=str(b['api']),
                   GALE_RT_SEND='ui', GALE_RT_RECEIPT='ui', GALE_RT_BOOK='1', GALE_RT_SERVICE=rt_stand.SERVICE,
                   GALE_RT_WAIT_MS=str(STAND_WAIT_MS))
        for k in ('GALE_A_RELAY', 'GALE_B_RELAY', 'GALE_C_ADDR', 'GALE_C_API', 'GALE_C_URL'):
            env.pop(k, None)
        if emcon_only:   # t1 --emcon: choice 6's EMCON step alone, on this stand
            run_emcon_step_case(summary, rundir, stand, env, out)
            ran = True
            return
        if frontend_only:   # t1 --frontend: choice 6's front-end step alone, on this stand
            run_frontend_case(summary, rundir, stand, env, out)
            ran = True
            return
        if lqa_only:     # t1 --lqa: the LQA case alone, on this stand
            run_lqa_case(summary, rundir, stand, env, out)
            ran = True
            return
        rlsu = reply_windows and env.get('GALE_T1_RLSU') == '1'
        if rlsu or standing_only:  # No round trip to populate this pair's books.
            for x, peer in ((a, b), (b, a)):
                peer_addr = addr[peer['key']]
                rep = rt_stand.api_call(x['api'], {'cmd': 'book_put', 'name': peer_addr,
                                                  'call': peer_addr, 'kind': 'station', 'service': rt_stand.SERVICE})
                if not rep.get('ok'):
                    fail('add the peer to the stand BOOK', str(rep.get('error') or 'core refused'), t0)
                    return
        if rlsu:
            for reverse in (False, True):
                n = len(summary['phases'])
                run_arq_case(summary, rundir, stand, env, out, reply_windows=True, reverse=reverse)
                if _failed_since(summary, n):
                    break
            import rlsu_leg
            for x in stand.st:   # the step's end: ALE answers off on both, read back (rlsu_leg.ale_off_verify)
                t0 = time.time()
                io = types.SimpleNamespace(api=lambda req, x=x: rt_stand.api_call(x.s['api'], req))
                ok, said = rlsu_leg.ale_off_verify(io)
                if ok:
                    steps.append(_step_rec(f'station {x.k.upper()}: ALE answers off, read back', True, time.time() - t0, [said]))
                else:
                    fail(f'station {x.k.upper()}: ALE answers off, read back', said, t0)
            ran = True
            return
        pattern = STAND_TEST
        if relay:
            c = rt_stand.RELAY_DEST
            env.update(GALE_C_ADDR=rt_stand.address(c), GALE_C_API=str(c['api']),
                       GALE_C_URL=f'http://127.0.0.1:{c["web"]}')
            pattern = RELAY_TEST
        elif reply_windows:
            pattern = STANDING_TEST if standing_only else f'{STAND_TEST}|{STANDING_TEST}'
        pw = _check('playwright stand: e2e-roundtrip on the controller stand',
                    ['npx', 'playwright', 'test', '-c', 'playwright.roundtrip.config.ts', '--grep', pattern,
                     '--workers', '1', '--timeout', str(STAND_PW_TIMEOUT_MS)], GALE_WEB, rundir, env=env, timeout=STAND_PW_TIMEOUT_MS // 1000 + 120)
        _fold_roundtrip(summary, rt_out, ('playwright',), pw, prefix=f'{title}: ')
        if stand.check_gain and pw['result'] == 'pass':
            t0 = time.time()
            label = 'A plays the 110A payload at its saved -4 dB gain'
            try:
                rate, samples = rt_stand.gale_key.load_wav(stand.st[0].p('played-sis.wav'))
                peak = rt_stand.gale_key.peak_dbfs(samples)
                if rate != 48000 or peak is None or abs(peak + 10) > 0.05:
                    fail(label, f'played {rate} Hz, peak {peak} dBFS', t0)
                else:
                    steps.append(_step_rec(label, True, time.time() - t0, [f'played peak {peak} dBFS']))
            except rt_stand.gale_key.Refused as error:
                fail(label, str(error), t0)
        if relay and pw['result'] == 'pass':
            # Read the real gale-key record after Playwright has observed both received copies.
            # A received copy alone cannot distinguish its own standing mode from another grant.
            key_log = stand.st[0].p(f'gk/state/{rt_stand.gale_key.LOG_NAME}')
            t0 = time.time()
            try:
                with open(key_log, encoding='utf-8') as source:
                    keyed = [json.loads(line) for line in source]
                modes = {event.get('standing') for event in keyed
                         if event.get('event') == 'key-up' and event.get('service') == rt_stand.SERVICE}
                missing = {'routing', 'auto_qsl', 'ale'} - modes
                if missing:
                    fail('automatic key used its exact standing grant', f"missing keyed modes: {', '.join(sorted(missing))}", t0)
                else:
                    steps.append(_step_rec('automatic key used its exact standing grant', True,
                                           time.time() - t0, ['routing, auto_qsl and ale']))
            except (OSError, ValueError) as error:
                fail('automatic key used its exact standing grant', str(error), t0)
            t0 = time.time()
            label = 'relay: A has no queued or written messages and no standing grants'
            try:
                cancelled = finish_relay(stand.st[0], rt_stand.SERVICE, env['GALE_C_ADDR'])
                steps.append(_step_rec(label, True, time.time() - t0, [f'cancelled relay submissions: {cancelled}']))
            except (OSError, ValueError, KeyError, RuntimeError) as error:
                fail(label, str(error), t0)
        if relay:
            ran = True
            return
        if not reply_windows:
            run_ale_case(summary, rundir, stand, env, rt_out, out)
            run_arq_case(summary, rundir, stand, env, out)
            run_multi_service_case(summary, rundir, stand, env, out)
            run_frontend_case(summary, rundir, stand, env, out)
            run_lqa_case(summary, rundir, stand, env, out)
            run_audio_case(summary, rundir, stand, env, out)
            run_unit_cue_case(summary, stand, out)
            run_operator_amd_case(summary, stand, out)
        elif not any(step['result'] == 'fail' for step in steps) and not _failed_since(summary, n0):
            if not standing_only:
                for reverse in (False, True):
                    n = len(summary['phases'])
                    run_arq_case(summary, rundir, stand, env, out, reply_windows=True, reverse=reverse)
                    if _failed_since(summary, n):
                        break
            if not _failed_since(summary, n0):
                run_standing_step_case(summary, rundir, stand, env, out)
            if not _failed_since(summary, n0):
                run_emcon_step_case(summary, rundir, stand, env, out)
        ran = True
    finally:
        if stand:
            t1 = time.time()
            stand.close()
            left = stand.units.active()
            steps.append(_step_rec('stand down: every unit stopped', not left, time.time() - t1,
                                   [f'still active: {", ".join(left)}'] if left else [f'none of {stand.units.prefix}* active']))
            try:
                shutil.copytree(stand.logdir, os.path.join(rundir, 'stand-logs'), dirs_exist_ok=True)
                for x in stand.st:
                    for f in ('priv/gale-rx.log', 'live/events.jsonl', 'aplay.jsonl', f'gk/state/{rt_stand.gale_key.LOG_NAME}'):
                        if os.path.exists(x.p(f)):
                            shutil.copy(x.p(f), os.path.join(rundir, 'stand-logs', f'{x.k}-{os.path.basename(f)}'))
            except OSError:
                pass
            # Kept for reading when anything failed; its logs are copied into the run either way.
            if ran and not left and not any(st['result'] == 'fail' for st in steps) and not _failed_since(summary, n0):
                stand.remove()
        phase['seconds'] = round(time.time() - started, 1)
        phase['result'] = 'fail' if any(st['result'] == 'fail' for st in steps) else 'pass'
        out(f'{title} phase: {phase["result"].upper()} in {phase["seconds"]:.0f} s (wall)')


# T1's ALE case, on the controller stand after its round trip (docs/station-controller.md, "ALE link control";
# Alex, 2026-11-30). A walk on each stand station's own gale-web page (StandIO: a headless page of its core's
# web port, keyed as the kiosk is), with the walks the ALE leg runs on the stations' kiosks: every act is a key,
# every result is read from the screen's text. The cores' steps and ale_calls are read only to confirm what a
# screen showed, and the stand's air records (each station's aplay record and gale-rx log) only to time and count
# what was keyed. No API call and no controller socket for any act. Since 2026-12-01 the call goes the ALE leg's
# way (Alex: Har calls, Gangleri scans): B, the radio head shaped as Har (tests/rt_stand.py, its fake Pi), calls
# with a scanning call through draws-send; A, keyed through gale-key, answers under ale. The stand has no scanner,
# so A is parked on the channel (docs/test-procedure.md, 4a). In order:
#   1. A's ALE answers off: B places the call from BOOK; B's BOOK reads it failed (no response), A's BOOK shows the
#      call it did not answer and why (no standing grant for ale), and nothing of A's was keyed;
#   2. A's ALE ANSWER granted in SETTINGS > STEPS by keys, as --fresh walks DUMMY LOAD;
#   3. B places the call again: B's BOOK reads it linked, A's BOOK shows the link, and A's answer started within
#      Twr + Tdrw of B's call, keyed under ale; and B's BOOK line shows where A's reply started, within Twr (read from
#      the screen; ale_calls confirms it; the stand's air records give the start beside it);
#   4. A's kiosk sends to B on the link (Playwright), and it rode A's answer claim; while it rides, MAIN on both pages
#      shows the link up, B's "this station called" and A's "it called this station" (docs/ale-link.md, "MAIN's link
#      line"; MIL-STD-188-141B A.5.5.3.4), each with the channel and service ale_calls confirms;
#   5. B ends the link from BOOK (r): its TWAS keyed, and neither BOOK shows the link;
#   6. MAIN on both pages shows the link ended, with when and why (A.5.5.3.5); ale_calls confirms each.
ALE_TWR_S = 10 * 0.392 / 3          # Twr, 10 Tw, Annex B's slowest (MIL-STD-188-141B Appendix A, Table A-XV)
ALE_TDRW_S = 0.784                  # Tdrw, the detect redundant word period
ALE_SEND_TEST = 'T1 ALE: A sends to B on the link'
ALE_WAIT_S = 60                     # each wait's cap (ROADMAP 4.1 rule 5)
ALE_FAIL_S = 60                     # a call to a station that does not answer: ale-link's calls run out first


def ale_frames(aplay_jsonl, since):
    """Each ALE frame a stand station keyed after since (time.time()): [(start, end)], from its aplay record
    (tests/rt_stand.py AIR_APLAY). gale-key plays a 48 kHz copy named from the frame's WAV, ale-<pid>-<n>. gale-key
    kills the player at the audio's end (MIL-STD-188-141B 5.3.5.2), often before it writes "end": a start with no end
    ends at its start plus the seconds it carries."""
    out, cur = [], None
    try:
        lines = open(aplay_jsonl, encoding='utf-8').read().splitlines()
    except OSError:
        return out

    def close(end):
        if cur is not None and cur[0] >= since and end is not None:
            out.append((cur[0], end))

    for ln in lines:
        try:
            r = json.loads(ln)
        except ValueError:
            continue
        if 'start' in r:
            close(cur[0] + cur[1] if cur and cur[1] is not None else None)
            args = r.get('args') or []
            secs = r.get('seconds')
            cur = ((r['start'], secs if isinstance(secs, (int, float)) else None)
                   if args and re.search(r'(^|/)[^/]*ale-\d+-\d+', str(args[-1])) else None)
        elif 'end' in r and cur is not None:
            close(r['end'])
            cur = None
    close(cur[0] + cur[1] if cur and cur[1] is not None else None)
    return out


def ale_turnaround(a_frames, b_frames):
    """(A's call end, B's answer start, seconds between) from each station's frames: B's first frame, and the
    end of A's last frame before it. None when either is missing."""
    if not b_frames:
        return None
    start = b_frames[0][0]
    before = [f for f in a_frames if f[1] <= start]
    if not before:
        return None
    end = before[-1][1]
    return end, start, start - end


def _log_events(path, skip):
    """The events of a stand gale-rx log (JSON lines) after its first skip lines."""
    out = []
    try:
        lines = open(path, encoding='utf-8').read().splitlines()
    except OSError:
        return out
    for ln in lines[skip:]:
        try:
            out.append(json.loads(ln))
        except ValueError:
            pass
    return out


def _log_len(path):
    try:
        return len(open(path, encoding='utf-8').read().splitlines())
    except OSError:
        return 0


def run_ale_case(summary, rundir, stand, env, rt_out, out=print):
    """The ALE case (above), as one phase, walked on the stand stations' own pages. A call still up when it ends
    is ended from B's BOOK (the caller's) (r), as the operator ends it; the pages are closed."""
    import rt_stand
    # B, the radio head shaped as Har, calls; A, keyed through gale-key and parked on the channel, answers under its
    # ale grant (Alex, 2026-12-01: Har calls, Gangleri scans). a is the caller, b the called station, as the ALE leg
    # names them; the stand has no scanner yet (docs/test-procedure.md, 4a), so A is parked, not scanning.
    b, a = stand.st
    a_addr, b_addr = rt_stand.address(a.s), rt_stand.address(b.s)
    steps, started = [], time.time()
    phase = {'name': 'controller stand: ALE link, walked on the stations\' pages (STEPS > ALE ANSWER, BOOK l and r)',
             'result': 'pass', 'seconds': 0, 'steps': steps}
    summary['phases'].append(phase)
    go = os.path.join(rundir, 'ale-go')
    pw_env = dict(env, GALE_RT_ALE_GO=go)
    pages, up = {}, []

    def record(label, ok, t0, evidence):
        steps.append(_step_rec(label, ok, time.time() - t0, [mask(str(x)) for x in evidence]))
        if not ok and not summary['first_failure']:
            summary['first_failure'] = {'phase': phase['name'], 'walk': None, 'step': label,
                                        'reason': mask(str(evidence[0]) if evidence else 'failed')[:300], 'last_event': None}
        return ok

    def walked(label, t0, fn):
        """fn() (a walk); its result, or None with the failure recorded under label, and the screen the walk last
        read written to the run dir (agent_walk.keep_screen)."""
        try:
            return fn()
        except (DriverError, NotApplicable, RuntimeError, TimeoutError, OSError, ValueError) as e:
            ev = [f'{type(e).__name__}: {e}']
            if getattr(e, 'screen', None) is not None:
                path = os.path.join(rundir, f'ale-screen-{len(steps) + 1}.txt')
                with open(path, 'w', encoding='utf-8') as fh:
                    fh.write(mask(e.screen) + '\n')
                ev.append(f'screen: {path}')
            record(label, False, t0, ev)
            return None

    def settings_read(label, want):
        """SETTINGS on each page, read only, as the ALE leg's step 1 reads a station's kiosk (ale_answers_walk): its
        ALE answers line must read want[key]. False (recorded) when it does not, or the line is not drawn."""
        t0, seen = time.time(), {}
        for key in sorted(want):
            p = pages[key]
            got = walked(label, t0, lambda p=p: p.walk(lambda d: ale_answers_walk(p, d)))
            if got is None:
                return False
            seen[key] = got
        return record(label, all(seen[k][0] == want[k] for k in want), t0,
                      [f"{k}'s SETTINGS: ALE answers {seen[k][0]} (want {want[k]}; pressed {' '.join(seen[k][1])})" for k in sorted(want)])

    def link_read(when):
        """UI review Phase 3, Task 3.1 (E2): at each station, status.link and ale_calls read back to back (link_sources).
        Measured, never a gate: only a read that fails is a failure."""
        t0, ev, ok = time.time(), [], True
        label = f"{when}: status.link and ale_calls read at the same moment on both stations (measured; never a gate)"
        for key in ('B', 'A'):
            got = walked(label, t0, lambda key=key: link_sources(pages[key]))
            if got is None:
                return False
            ev += [f"{key}: {x}" for x in got[1]]
        return record(label, ok, t0, ev)

    def main_reads(label, state):
        """MAIN on B and on A, read only (main_link_check): the link to the other station reads `state`. False
        (recorded) when either does not."""
        t0, ev, ok = time.time(), [], True
        for key, peer, role, cap in (('B', b_addr, 'this station called', MAIN_LINK_S),
                                     ('A', a_addr, 'it called this station', MAIN_END_S if state != 'up' else MAIN_LINK_S)):
            p = pages[key]
            got = walked(label, t0, lambda p=p, peer=peer, role=role, cap=cap: p.walk(
                lambda d: main_link_check(p, d, state, peer, role, cap)))
            if got is None:
                return False
            ok = ok and got[0]
            ev.append(f"{key}'s {got[1]}")
        return record(label, ok, t0, ev)

    pw = lambda grep, tag: _check(f'playwright stand ALE: {tag}', ['npx', 'playwright', 'test', '-c', 'playwright.roundtrip.config.ts',
                                                                  '--grep', grep, '--timeout', str(STAND_PW_TIMEOUT_MS)],
                                  GALE_WEB, rundir, env=pw_env, timeout=STAND_PW_TIMEOUT_MS // 1000 + 120)
    try:
        t0 = time.time()
        chrome = stand_chrome(env)
        if not record("the stand's pages: a headless page of each station's gale-web", bool(chrome), t0,
                      ['GALE_CHROME, or the browser tools/t1_inputs.py found or installed (GALE_T1_BROWSER)' if not chrome else chrome]):
            return
        for key, x in (('B', a), ('A', b)):
            p = walked("the stand's pages: a headless page of each station's gale-web", t0,
                       lambda x=x, key=key: StandIO(key, x.s['api'], x.s['web'], chrome, rundir, env))
            if p is None:
                return
            pages[key] = p
        B, A = pages['B'], pages['A']
        # 0. SETTINGS draws the ALE answers line on both pages, off before any grant: the line the ALE leg reads first
        # (choice 6, 2026-12-01: Gangleri's kiosk drew none, and no walk had read it end to end).
        if not settings_read("SETTINGS reads ALE answers off on B and on A (the ALE leg's first read)", {'B': 'off', 'A': 'off'}):
            return
        # 0b. UI review Phase 3, Task 3.2 (E5): a made-up key tape current today, loaded at A, then rally_status.keys_now and
        # keys_list read, then the tape wiped. Measured, never a gate (the answer decides the KEYS screen's fix).
        t0 = time.time()
        got = walked("a made-up key tape current today, loaded at A: rally_status.keys_now and keys_list read (measured; "
                     "never a gate)", t0, lambda: key_tape_reads(A))
        if got is None:
            return
        if not record("a made-up key tape current today, loaded at A: rally_status.keys_now and keys_list read (measured; "
                      "never a gate)", got[0], t0, got[1]):
            return
        # 1. A's ALE answers off: B's call fails, A's BOOK shows the call it did not answer and why, A keyed nothing.
        t0 = time.time()
        b_log = b.p('priv', 'gale-rx.log')
        n0 = _log_len(b_log)
        label = "ALE answers off at A: B's call from BOOK fails; A's BOOK shows it not answered (no grant); nothing of A keyed"
        got = walked(label, t0, lambda: B.walk(lambda d: ale_call_walk(B, d, b_addr, cap_s=ALE_FAIL_S)))
        if got is None:
            return
        (state, line), keys = got
        read = walked(label, t0, lambda: A.walk(lambda d: ale_book_read(A, d)))
        if read is None:
            return
        b_lines = read[0]
        # A's line for the call it did not answer (ale.answer-refused), with the controller's why as the core words it.
        shown = [x for x in book_answers(b_lines, a_addr, ('refused',)) if 'no standing grant for ale' in str(x.slots.get('why'))]
        refused = [e for e in _log_events(b_log, n0) if e.get('event') == 'ale-frame-refused'
                   and 'no standing grant for ale' in str(e.get('why'))]
        b_keyed = ale_frames(b.p('aplay.jsonl'), t0)
        ok = state == 'failed' and 'no response' in line and bool(shown) and bool(refused) and not b_keyed
        if not record(label, ok, t0, [f"B's BOOK: {line} (pressed {' '.join(keys)})",
                                      f"A's BOOK: {shown[0] if shown else 'no line for the call it did not answer: ' + ('; '.join(b_lines) or 'no ALE line')}",
                                      f"A's controller refused {len(refused)} answer(s) (no standing grant for ale); A keyed {len(b_keyed)} ALE frame(s)"]):
            return
        # 2. A's ALE ANSWER, granted in STEPS by keys, as --fresh walks DUMMY LOAD (Alex, 2026-11-30).
        t0 = time.time()
        label = "A's ALE ANSWER granted in SETTINGS > STEPS by keys (Enter, ALE ANSWER typed, y); steps confirms it"
        got = walked(label, t0, lambda: A.walk(lambda d: ale_steps_walk(A, d)))
        if got is None:
            return
        row = ale_row(A)
        if not record(label, got[0] == 'granted' and row.get('ok') is True, t0,
                      [f"STEPS: {got[0]} (pressed {' '.join(got[1])})",
                       f"steps' ale_answer: ok {row.get('ok')}, granted {row.get('granted')}"]):
            return
        if not settings_read("SETTINGS reads ALE answers ON at A after its grant, and still off at B", {'B': 'off', 'A': 'ON'}):
            return
        # 3. The call linked: B's BOOK reads it linked, A's BOOK shows the link; A's send test waits for it meanwhile.
        box = {}
        sender = threading.Thread(target=lambda: box.update(pw=pw(ALE_SEND_TEST, 'A sends to B on the link')), daemon=True)
        sender.start()
        t0 = time.time()
        a_log = a.p('priv', 'gale-rx.log')
        na = _log_len(a_log)
        nb = _log_len(b_log)
        label = "the link: B's BOOK reads the call linked, A's BOOK shows the link from B"
        got = walked(label, t0, lambda: B.walk(lambda d: ale_call_walk(B, d, b_addr)))
        if got is None:
            return
        (state, line), keys = got
        if state == 'linked':
            up.append(b_addr)
        t_link = time.time()
        read = walked(label, t0, lambda: A.walk(lambda d: ale_book_read(A, d)))
        if read is None:
            return
        linked_b = book_links(read[0], to=a_addr, role='called')
        mode_table.record('ale', a.k, state == 'linked' and linked_b, f"{line}, peer links {linked_b}")
        if not record(label, state == 'linked' and bool(linked_b), t0,
                      [f"B's BOOK: {line} (pressed {' '.join(keys)})",
                       f"A's BOOK: {linked_b[0] if linked_b else 'no link to B: ' + ('; '.join(read[0]) or 'no ALE line')}"]):
            return
        # A's answer, phase by phase, as A's BOOK shows it (docs/ale-link.md, "The answer's timing"): measured, never a gate.
        answer_b = next(iter(book_answers(read[0], a_addr, ('linked', 'failed'))), '')
        record("A's answer, phase by phase, as A's BOOK shows it (measured; never a gate)", True, t0,
               [f"A's BOOK: {x}" for x in answer_measure_lines(answer_b)])
        answered = [e for e in _log_events(b_log, nb) if e.get('event') == 'ale-frame-done' and e.get('state') == 'responding'
                    and e.get('ok')]
        ta = ale_turnaround(ale_frames(a.p('aplay.jsonl'), t0), ale_frames(b.p('aplay.jsonl'), t0))
        limit = ALE_TWR_S + ALE_TDRW_S
        record("A's answer keyed under ale, starting within Twr + Tdrw of B's call", bool(ta) and ta[2] <= limit and bool(answered), t0,
               [f"B's call ended to A's answer started: {ta[2] * 1000:.0f} ms (Twr {ALE_TWR_S * 1000:.0f} ms, Twr + Tdrw "
                f"{limit * 1000:.0f} ms)" if ta else "no answer frame of A's after a frame of B's in the stand's air records",
                f"A's controller keyed {len(answered)} answer frame(s) under ale"])
        # The reply window, from B's BOOK line (docs/ale-link.md, "The reply's start"): within Twr, or it fails.
        ok, said = reply_verdict(line)
        try:
            differs = reply_confirmed(B, b_addr, line)
        except (DriverError, RuntimeError, TimeoutError, OSError, ValueError) as e:
            differs = f'ale_calls could not confirm it: {type(e).__name__}: {e}'
        record("A's reply started within Twr, as B's BOOK shows it; ale_calls confirms it", ok and not differs, t0,
               [f"B's BOOK: {differs or said}"])
        # The BOOK value against the stand's air records, within the stand's tolerance: B's call's played_end (its
        # gale-rx log, ale-frame-done) gives the start-up of B's player, the one late term the stand measures.
        shown = reply_start(line)
        ends = [e.get('played_end') for e in _log_events(a_log, na) if e.get('event') == 'ale-frame-done'
                and e.get('state') == 'calling' and isinstance(e.get('played_end'), (int, float))]
        ends = [x for x in ends if ta and x <= ta[0] + 0.5]
        if shown and ta and ends:
            ok, said = stand_reply_check(shown['ms'], ta[2] * 1000, (ta[0] - max(ends)) * 1000,
                                         shown['measured'].get('rx_path'))
        else:
            ok, said = False, ('no reply start on B\'s BOOK' if not shown else 'no answer frame in the air records'
                               if not ta else 'no played_end for B\'s call in its gale-rx log')
        record("B's BOOK reply start agrees with the stand's air records, within the stand's tolerance", ok, t0, [said])
        # 4. A's kiosk, the called station's, sends to B on the link; B receives it and receipts it.
        with open(go, 'w') as f:
            f.write(f'{time.time()}\n')
        # 3b. MAIN on both pages shows the link up, read while the send rides it (so the reads cost the link none of its
        # Twa before the send): B's "this station called", A's "it called this station", with the channel and service
        # ale_calls confirms (docs/ale-link.md, "MAIN's link line"; MIL-STD-188-141B A.5.5.3.4; JITC Subtest 35).
        link_read("link up")
        main_reads("MAIN shows the link up on both: B's reads A (this station called), A's reads B (it called this "
                   "station); ale_calls confirms each", 'up')
        sender.join(STAND_PW_TIMEOUT_MS / 1000 + 180)
        _fold_roundtrip(summary, rt_out, ('ale-link',), box.get('pw') or {'result': 'fail', 'seconds': 0, 'evidence': ['did not end']},
                        prefix='controller stand: ')
        # the sender is stand A, the called station: its message rides its answer claim's link
        rode = [e for e in _log_events(b_log, nb) if e.get('event') == 'send-rides-link']
        record("A's message went on the link (it rode its answer claim's link)", bool(rode), t0,
               [f"A's controller logged {len(rode)} message(s) riding the link"])
        # 5. B ends the link from BOOK: its TWAS keyed under the claim; neither BOOK shows the link.
        t0 = time.time()
        label = "the end: B's BOOK r, y; B's TWAS keyed; neither BOOK shows the link; ale_calls confirms"
        got = walked(label, t0, lambda: B.walk(lambda d: ale_end_walk(B, d, b_addr)))
        if got is None:
            return
        up.clear()
        t_end = time.time()
        read = walked(label, t0, lambda: A.walk(lambda d: ale_book_read(A, d)))
        if read is None:
            return
        twas = ale_frames(a.p('aplay.jsonl'), t0)
        still = book_links(read[0])
        cores = [ale_calls_read(x).get('linked') for x in (B, A)]
        record(label, not still and bool(twas) and cores == [[], []], t0,
               [f"B's BOOK: {got[0]} (pressed {' '.join(got[1])})", f"B keyed {len(twas)} frame(s) after the end",
                f"A's BOOK: {'; '.join(still) or 'no link'}", f"ale_calls' links: B {cores[0]}, A {cores[1]}"])
        # 5b. The link outlived its claims' hold_s (Alex, 2026-12-01: a link ends only on Twa, the end key or the peer's
        # TWAS): the stand's claim-max-s is rt_stand.CLAIM_MAX_S, and the link was up past it at B's r, with neither
        # controller releasing a claim for hold_s on the way.
        cut = [e for lg, n0 in ((a_log, na), (b_log, nb)) for e in _log_events(lg, n0)
               if e.get('event') in ('claim-released', 'ale-release') and 'hold_s' in str(e.get('why'))]
        lived = t_end - t_link
        record(f"the link outlived its claims' hold_s (the stand's claim-max-s, {rt_stand.CLAIM_MAX_S} s) while traffic "
               "flowed, and B's r ended it", lived > rt_stand.CLAIM_MAX_S and not cut, t0,
               [f"up {lived:.0f} s from B's BOOK reading it linked to B's r",
                f"claims released for hold_s: {len(cut)}" + (f" ({cut[0].get('event')}: {cut[0].get('why')})" if cut else "")])
        link_read("link ended")
        # 6. MAIN on both pages shows the end: B's TWAS ended it at both (MIL-STD-188-141B A.5.5.3.5; JITC Subtest 35).
        main_reads("MAIN shows the link ended on both: B's reads A (this station called), A's reads B (it called this "
                   "station); ale_calls confirms each", 'ended')
    finally:
        # B call still up is ended as the operator ends it: from B's BOOK.
        if up and 'B' in pages:
            try:
                pages['B'].walk(lambda d: ale_end_walk(pages['B'], d, up[0]))
            except (DriverError, RuntimeError, TimeoutError, OSError, ValueError):
                pass
        for p in pages.values():
            p.close()
        phase['seconds'] = round(time.time() - started, 1)
        phase['result'] = 'fail' if any(x['result'] == 'fail' for x in steps) or not steps else 'pass'
        out(f'controller stand ALE case: {phase["result"].upper()} in {phase["seconds"]:.0f} s (wall)')


# T1's LQA case, on the controller stand after its ARQ case (greybeard-ale #147; docs/ale-link.md, "Individual LQA
# polling" and the LQA store; MIL-STD-188-141B A.5.4.5, A.5.6.3.4; MIL-STD-187-721D 5.4.3.1). Both controllers run with
# polling and choice by LQA on (tests/rt_stand.py LQA_STAND). The stand has no scanner, so the called station is parked
# where the caller calls (docs/test-procedure.md, 4a): A's park is moved between P, the service's park channel, and X,
# another channel of the service where the answer may key (rt_stand.Station.set_park). The stand's air makes P noisy
# (rt_stand.Stand.set_noise) and leaves X clean, so the two channels measure apart. Every act is a key on a station's
# own page (BOOK l with the pick, y); the controllers' LQA store and the cores' ale_calls are read only to confirm. No
# transmitter is keyed: the stand's air is files and RTP on this host. In order:
#   1. both cores advertise polling and choice by LQA (ale_calls); ALE ANSWER granted on both (SETTINGS > STEPS);
#   2. A polls B on P: A's question says it measures and ends; BOOK's line is the poll's (ale.call-polled, by its tag)
#      on P, its measurement both ways (ale.lqa) is A's stored LQA for B on P, and ale_calls reads it polled; A's
#      store holds B on P measured both ways, and B's store A on P (the called side's). Each later poll checks the
#      same of the caller's BOOK and store;
#   3. A parked on X; B polls A on X: B's store holds A on X, A's store B on X;
#   4. A parked on P; B polls A on P: B's newest measurement is P's;
#   5. A parked on X; B calls A from BOOK with the best channel by LQA: the core's prepare and B's question name X, the
#      ranked line is shown, X ranks best in B's store and is neither B's send channel nor its newest measurement, the
#      call links on X (BOOK and ale_calls), and B ends it (r). B's pick offers the best channel by LQA and a poll on
#      each named channel, by the sheet's words, and no poll on the radio's channel as now or on the best channel by
#      LQA; beside P and X it shows the LQA B's controller held for A there (ale.lqa, by each cell's tag).
# Each check fails if polling or the choice breaks. At its end the air is quiet and A parks on P again.
T1_LQA_CASE = 'controller stand: ALE LQA, polled both ways, and the channel chosen by it (BOOK l)'
LQA_NOISE_PEAK = 4000          # P's noise on the stand's air: the burst's RMS is 7000 (ale-link --amplitude 9900)


def lqa_entry(station, to, channel):
    """The controller's LQA store entry (status.ale.lqa) for `to` on `channel` in the stand's service, or None."""
    import rt_stand
    for e in (station.ctl({'cmd': 'status'}).get('ale') or {}).get('lqa') or []:
        if e.get('service') == rt_stand.SERVICE and e.get('to') == to and e.get('channel') == channel:
            return e
    return None


def lqa_measured(e):
    """Whether a store entry holds both directions measured (Table A-XIII codes, 31 being no value)."""
    return bool(e) and not e.get('failed') and all(isinstance(e.get(d), dict) and e[d].get('ber', 31) < 31
                                                    and e[d].get('sinad', 31) < 31 for d in ('rx', 'tx'))


def lqa_score(e):
    """A store entry's rank, lower better: both directions' BER, the worse BER, both SINADs, the worse SINAD
    (MIL-STD-188-141B A.5.4.5.1, as docs/ale-link.md gives the order)."""
    rx, tx = e['rx'], e['tx']
    return (rx['ber'] + tx['ber'], max(rx['ber'], tx['ber']), -(rx['sinad'] + tx['sinad']), -min(rx['sinad'], tx['sinad']))


def lqa_text(e):
    if not e:
        return 'none stored'
    if e.get('failed'):
        return 'no response'
    return f"rx BER {e['rx']['ber']} SINAD {e['rx']['sinad']}, tx BER {e['tx']['ber']} SINAD {e['tx']['sinad']}, {e.get('age_s')} s old"


def lqa_other_channel(service, park):
    """X: the first channel of the service, after its park, where an answer under ale may key (the table's automatic
    data segments), read from the tables of record. None when there is none."""
    import rt_stand
    import services as svc_tables
    table = json.load(open(rt_stand.SERVICE_FILES[service][0], encoding='utf-8'))
    for r in json.load(open(rt_stand.SERVICE_FILES[service][1], encoding='utf-8'))['channels']:
        if r['label'] != park and not svc_tables.key_refusal(table, r['dial_hz'], data=True, automatic=True):
            return r['label']
    return None


def lines_show(lines, tag, slots=None):
    """The slots of the first of the question's lines that shows sheet entry `tag`, or None."""
    return next((got for got in (shows(e, tag, slots) for e in lines) if got is not None), None)


def run_lqa_case(summary, rundir, stand, env, out=print):
    """The LQA case (above), as one phase, walked on the stand stations' own pages."""
    import rt_stand
    key_st, head_st = stand.st            # A: keyed through gale-key, the called station; B: the radio head
    a_addr, b_addr = rt_stand.address(key_st.s), rt_stand.address(head_st.s)
    svc = rt_stand.SERVICE
    P = rt_stand.park_channel()
    X = lqa_other_channel(svc, P)
    steps, started = [], time.time()
    phase = {'name': T1_LQA_CASE, 'result': 'pass', 'seconds': 0, 'steps': steps}
    summary['phases'].append(phase)
    pages, parked, noisy = {}, [P], False
    stations = {'A': key_st, 'B': head_st}

    def record(label, ok, t0, evidence):
        steps.append(_step_rec(label, ok, time.time() - t0, [mask(str(x)) for x in evidence]))
        if not ok and not summary['first_failure']:
            summary['first_failure'] = {'phase': phase['name'], 'walk': None, 'step': label,
                                        'reason': mask(str(evidence[0]) if evidence else 'failed')[:300], 'last_event': None}
        return ok

    def walked(label, t0, fn):
        try:
            return fn()
        except (DriverError, NotApplicable, RuntimeError, TimeoutError, OSError, ValueError, KeyError) as e:
            ev = [f'{type(e).__name__}: {e}']
            if getattr(e, 'screen', None) is not None:
                path = os.path.join(rundir, f'lqa-screen-{len(steps) + 1}.txt')
                with open(path, 'w', encoding='utf-8') as fh:
                    fh.write(mask(e.screen) + '\n')
                ev.append(f'screen: {path}')
            record(label, False, t0, ev)
            return None

    def park(label):
        """A parked on `label` (its controller restarted), and its ALE ANSWER read granted, or granted, in STEPS."""
        t0 = time.time()
        what = f"A parked on {label}, its controller restarted; ALE ANSWER granted on A after it (STEPS)"
        if walked(what, t0, lambda: key_st.set_park(label) or True) is None:
            return False
        parked[0] = label
        got = walked(what, t0, lambda: pages['A'].walk(lambda d: ale_steps_walk(pages['A'], d)))
        if got is None:
            return False
        at = (key_st.ctl({'cmd': 'status'}).get('send_channel') or {}).get(svc)
        return record(what, at == label and ale_row(pages['A']).get('ok') is True, t0,
                      [f"A's controller: send channel {at}", f"A's STEPS: ALE ANSWER {got[0]}"])

    def poll(caller, callee_addr, channel, label):
        """`caller` (a page key) polls callee_addr on channel from BOOK: its question says it measures and ends; BOOK's
        line for it is the poll's (ale.call-polled, by the element's tag) on that channel, and the measurement it shows
        both ways (ale.lqa) is the caller's controller's stored LQA for callee_addr there; ale_calls reads it polled.
        Whether it passed, recorded."""
        t0 = time.time()
        asked = []
        got = walked(label, t0, lambda: pages[caller].walk(lambda d: ale_call_walk(
            pages[caller], d, callee_addr, channel='poll:' + channel, asked=asked, polled=True)))
        if got is None:
            return None
        (state, line), keys = got
        call = next((c for c in ale_calls_read(pages[caller]).get('calls') or [] if c.get('to') == callee_addr), {})
        shown = book_lqa(line.slots.get('lqa'))
        where = _sheet.match('ale.call-where', line.slots.get('where') or '')
        kept = lqa_entry(stations[caller], callee_addr, channel)
        same = (shown is not None and lqa_measured(kept) and shown['to'] == callee_addr
                and shown['rx'] == kept['rx'] and shown['tx'] == kept['tx'])
        ok = (state == 'polled' and line.slots.get('_id') == 'ale.call-polled' and (where or {}).get('channel') == channel
              and same and call.get('state') == 'polled' and call.get('channel') == channel
              and lines_show(asked, 'ale.confirm-poll') is not None
              and (lines_show(asked, 'ale.confirm-line') or {}).get('channel') == channel)
        mode_table.record('ale', caller.lower(), ok, line)
        record(label, ok, t0, [f"{caller}'s question: {' | '.join(e['text'] for e in asked) or 'no lines'}",
                               f"{caller}'s BOOK: {line} (pressed {' '.join(keys)}; tag {line.slots.get('_id') or 'none'})",
                               f"{caller}'s BOOK reads {lqa_text(dict(shown, age_s='-')) if shown else 'no measurement'}; "
                               f"{caller}'s store: {lqa_text(kept)}",
                               f"ale_calls: {call.get('state')} on {call.get('channel')}"])
        return ok

    def stored(label, t0, want):
        """want: [(station, its name, peer address, channel)]; each must hold that peer on that channel measured
        both ways. The entries, or None (recorded)."""
        got = [lqa_entry(x, to, ch) for x, _, to, ch in want]
        ok = all(lqa_measured(e) for e in got)
        record(label, ok, t0, [f"{n}'s store, {to} on {ch}: {lqa_text(e)}" for (_, n, to, ch), e in zip(want, got)])
        return got if ok else None

    try:
        t0 = time.time()
        if not record('the stand has a second channel X where the answer may key, besides the park P', bool(X), t0,
                      [f'P {P}, X {X}' if X else f'P {P}, and no other channel of {svc} allows an automatic answer']):
            return
        chrome = stand_chrome(env)
        if not record("the stand's pages: a headless page of each station's gale-web", bool(chrome), t0,
                      [chrome or 'GALE_CHROME, or the browser tools/t1_inputs.py found or installed (GALE_T1_BROWSER)']):
            return
        for key, x in (('A', key_st), ('B', head_st)):
            p = walked("the stand's pages: a headless page of each station's gale-web", t0,
                       lambda x=x, key=key: StandIO(key, x.s['api'], x.s['web'], chrome, rundir, env))
            if p is None:
                return
            pages[key] = p
        A, B = pages['A'], pages['B']
        # Each station in the other's BOOK, as the round trip leaves them (t1 --lqa runs no round trip): put only when
        # the book has no entry for that address, as the stand's RLSU case puts them.
        t0 = time.time()
        put = []
        for x, peer in ((key_st, b_addr), (head_st, a_addr)):
            have = x.api(cmd='book_list')
            if any(peer in (e.get('call'), e.get('ale'), e.get('name')) for e in have.get('entries') or have.get('book') or []):
                continue
            rep = x.api(cmd='book_put', name=peer, call=peer, kind='station', service=svc)
            put.append(f"{x.k.upper()}'s book: {peer} {'put' if rep.get('ok') else 'refused: ' + str(rep.get('error'))}")
            if not rep.get('ok'):
                record("each station in the other's BOOK", False, t0, put)
                return
        record("each station in the other's BOOK", True, t0, put or ['both there (the round trip put them)'])
        # 1. Advertised by both cores; ALE ANSWER on both.
        t0 = time.time()
        adv = {k: (ale_calls_read(p).get('ale') or {}) for k, p in pages.items()}
        if not record('both cores advertise LQA polling and choice by LQA (ale_calls)',
                      all(v.get('lqa_poll') is True and v.get('lqa_select') is True for v in adv.values()), t0,
                      [f"{k}: lqa_poll {v.get('lqa_poll')}, lqa_select {v.get('lqa_select')}" for k, v in sorted(adv.items())]):
            return
        t0 = time.time()
        label = 'ALE ANSWER granted on A and on B (SETTINGS > STEPS by keys)'
        said = []
        for k in ('A', 'B'):
            got = walked(label, t0, lambda k=k: pages[k].walk(lambda d: ale_steps_walk(pages[k], d)))
            if got is None:
                return
            said.append(f"{k}'s STEPS: ALE ANSWER {got[0]} (pressed {' '.join(got[1]) or 'nothing'})")
        if not record(label, all(ale_row(p).get('ok') is True for p in pages.values()), t0, said):
            return
        stand.set_noise([P], LQA_NOISE_PEAK)
        noisy = True
        # 2. A polls B on P.
        if not poll('A', b_addr, P, f"A polls B on {P} from BOOK (the pick's poll row, y): its question says it "
                                    "measures and ends; BOOK shows the poll with A's stored LQA for B there, ale_calls polled on "
                                    "that channel"):
            return
        if stored(f"A's store holds B on {P}, and B's store A on {P}, each measured both ways", time.time(),
                  [(key_st, 'A', b_addr, P), (head_st, 'B', a_addr, P)]) is None:
            return
        # 3. A parked on X; B polls A on X.
        if not park(X):
            return
        if not poll('B', a_addr, X, f"B polls A on {X} from BOOK: its question says it measures and ends; BOOK shows "
                                    "the poll with B's stored LQA for A there, ale_calls polled on that channel"):
            return
        if stored(f"B's store holds A on {X}, and A's store B on {X}, each measured both ways", time.time(),
                  [(head_st, 'B', a_addr, X), (key_st, 'A', b_addr, X)]) is None:
            return
        # 4. A parked on P; B polls A on P: B's newest measurement is P's.
        if not park(P):
            return
        if not poll('B', a_addr, P, f"B polls A on {P} again from BOOK, so B's newest measurement is {P}'s"):
            return
        t0 = time.time()
        got = stored(f"B's store holds A on {P} and on {X}, {P} the newer, and the air made them measure apart "
                     f"({P} noisy, {X} clean)", t0, [(head_st, 'B', a_addr, P), (head_st, 'B', a_addr, X)])
        if got is None:
            return
        on_p, on_x = got
        if not record(f"B's store ranks {X} above {P} (141B A.5.4.5.1), and {P} is the newer", lqa_score(on_x) < lqa_score(on_p)
                      and on_p['age_s'] < on_x['age_s'], t0, [f'{P}: {lqa_text(on_p)}', f'{X}: {lqa_text(on_x)}']):
            return
        # 5. A parked on X; B calls A with the best channel by LQA.
        if not park(X):
            return
        t0 = time.time()
        label = (f"B calls A from BOOK with the best channel by LQA: the pick offers it and a poll on each channel; the "
                 f"core's prepare and B's question name {X}, ranked; the call links on {X} (BOOK and ale_calls)")
        rows, asked, cells = [], [], []
        # B's send channel before the call: the channel the call would go on without LQA (its radio's, else the park)
        b_send = (head_st.ctl({'cmd': 'status'}).get('send_channel') or {}).get(svc)
        # B's store for A before the call, as the pick shows it (the call itself measures again when it links)
        kept = {ch: lqa_entry(head_st, a_addr, ch) for ch in (P, X)}
        got = walked(label, t0, lambda: B.walk(lambda d: ale_call_walk(B, d, a_addr, channel='lqa-ranked', rows=rows,
                                                                        asked=asked, cells=cells)))
        if got is None:
            return
        (state, line), keys = got
        call = next((c for c in ale_calls_read(B).get('calls') or [] if c.get('to') == a_addr), {})
        up = state == 'linked'
        ranked_row = any(rid == 'lqa-ranked' and is_words(text, 'book-ale-pick.ranked') for rid, text in rows)
        poll_rows = {rid[5:] for rid, text in rows if rid.startswith('poll:') and rid[5:]
                     and is_words(text, 'book-ale-pick.poll', {'channel': rid[5:]})}
        where = (lines_show(asked, 'ale.confirm-line') or {}).get('channel')
        best = min((e for e in (lqa_entry(head_st, a_addr, ch) for ch in rt_stand.channel_labels(svc)) if lqa_measured(e)),
                   key=lqa_score, default=None)
        ok = (ranked_row and {P, X} <= poll_rows and lines_show(asked, 'ale.confirm-ranked') is not None
              and where == X and best is not None and best['channel'] == X and b_send != X
              and state == 'linked' and call.get('state') == 'linked' and call.get('channel') == X)
        mode_table.record('ale', 'b', ok, line)
        record(label, ok, t0, [f"B's pick: {' | '.join(text for _, text in rows) or 'no rows read'}",
                               f"B's question: {' | '.join(e['text'] for e in asked) or 'no lines'}",
                               f"B's BOOK: {line} (pressed {' '.join(keys)})",
                               f"ale_calls: {call.get('state')} on {call.get('channel')}",
                               f"B's store, best for A: {best['channel'] if best else 'none'}; B's send channel before the call {b_send}"])
        # The pick, read on the same screen: a poll only on a named channel (no poll on the radio's channel as now, nor
        # on the best channel by LQA: neither names a channel before the y), and beside P and X the stored LQA with A
        # (ale.lqa, by each cell's tag), the values B's controller held for A there before the call.
        t0 = time.time()
        unnamed = [w for tag in ('book-ale-pick.default', 'book-ale-pick.ranked') for w in sheet_words(tag)]
        dropped = [f'{rid}: {text}' for rid, text in rows
                   if rid in ('poll:', 'poll:lqa-ranked') or any(is_words(text, 'book-ale-pick.poll', {'channel': w}) for w in unnamed)]
        seen, said = {}, []
        for ch in (P, X):
            cell = next((e for e in cells if e['rid'] == ch and e['id'] == 'ale.lqa'), None)
            seen[ch] = book_lqa(cell['text']) if cell else None
            said.append(f"{ch}: the pick reads {cell['text'] if cell else 'no stored LQA cell (ale.lqa)'}; B's store held {lqa_text(kept[ch])}")
        agree = all(seen[ch] is not None and lqa_measured(kept[ch]) and seen[ch]['to'] == a_addr
                    and seen[ch]['rx'] == kept[ch]['rx'] and seen[ch]['tx'] == kept[ch]['tx'] for ch in (P, X))
        record(f"B's pick offers no poll without a named channel, and shows beside {P} and {X} the LQA B's controller "
               "stored with A (by tag)", bool(rows) and not dropped and agree, t0,
               [f"poll rows: {', '.join(dict.fromkeys(rid for rid, _ in rows if rid.startswith('poll:'))) or 'none'}",
                f"rows with no named channel polled: {', '.join(dropped) or 'none'}", *said])
        if up:
            t0 = time.time()
            got = walked(f'B ends the link on {X} from BOOK (r, y)', t0, lambda: B.walk(lambda d: ale_end_walk(B, d, a_addr)))
            if got is not None:
                record(f'B ends the link on {X} from BOOK (r, y)', True, t0, [f"B's BOOK: {got[0]} (pressed {' '.join(got[1])})"])
    finally:
        if noisy:
            stand.set_noise([], 0)
        if parked[0] != P:
            t0 = time.time()
            try:
                key_st.set_park(P)
                record(f'A parked on {P} again (the stand as it was)', True, t0, [])
            except (rt_stand.StandError, OSError, ValueError) as e:
                record(f'A parked on {P} again (the stand as it was)', False, t0, [f'{type(e).__name__}: {e}'])
        for p in pages.values():
            p.close()
        phase['seconds'] = round(time.time() - started, 1)
        phase['result'] = 'fail' if any(x['result'] == 'fail' for x in steps) or not steps else 'pass'
        out(f'controller stand LQA case: {phase["result"].upper()} in {phase["seconds"]:.0f} s (wall)')


# T1's ARQ case, on the controller stand after its ALE case (Alex, 2026-12-01: STANAG 5066 ARQ behind the station
# controller, step 1 on the T1 stand; tools/arq_ctl.py; docs/station-controller.md, "The 5066 node"). Each station's
# gale-rx runs its 5066 node on the stand's s5066-channel, and every frame goes through gale-rx's gate. The caller is
# the radio head shaped as Har; the called station, shaped as Gangleri, answers under its ale grant (the ALE case gave
# it). The calls and the end are walked on the caller's page, the messages are sent and receipted from both pages
# (Playwright), and the test drop is set on gale-rx's control socket, as choice 6 sets it. What each node did is read
# from status.arq. In order:
#   1. no link means no key: frames from the caller's node, heard at the called station with no link up, never reach
#      its node, and it keys nothing;
#   2. the forced drop: the called station drops the 3rd data frame of the first message (data3); the caller calls
#      from BOOK and sends a message of at least 3 data frames with ARQ; its node resends that frame, the called
#      station takes it on the second try, the message arrives whole and in order (Playwright reads it), and the
#      caller's controller answers its core delivered; the receipt (K, y, the operator's act) goes back with ARQ on the
#      5066 link the caller's node made, with no link of the called station's own, and is delivered;
#   3. lost ACKs: the caller drops the first two bursts of ACKs it hears (ack1x2); the next message is still delivered;
#   4. repeated losses: the called station drops the 3rd data frame twice (data3x2); delivered on the third try;
#   5. a frame from a third station gets no key: frames from a third node, heard at the called station while linked,
#      never reach its node, and it keys nothing for them;
#   6. the end key (r) stops keying at once: a message the called station keeps dropping (data3x9) is under way when
#      the caller ends the link from BOOK (r). The caller's PHYSICAL LINK BREAK (reason 1) and the called station's
#      BREAK CONFIRM are the only frames after it, before the TWAS; then nothing. Each node idle within 1 s of its own
#      ALE end, and nothing refused (issue #90);
#   7. Twa: a message, then no traffic; Twa ends the ALE link at both stations. No BREAK on the air, each node idle
#      within 1 s of its own ALE end (the link broken locally), nothing refused;
#   8. the far TWAS: the end key's BREAK lost at the called station (break1); the caller's TWAS goes one link wait
#      after it, and the called station's node breaks at its own ALE end, within 1 s; nothing refused;
#   9. a new link after an end: its first frame is the caller's new PHYSICAL LINK REQUEST, nothing is refused, and no
#      turnaround reaches back across the end or past the ACK wait (issue #91);
#  10. the link ends while a frame is held (issue #95): on a new link, the called station's hold set (arq_test_hold,
#      as a PTT owner holds an order), a PHYSICAL LINK REQUEST from the caller's node heard there, so its node's
#      ACCEPTED passes the gate and is held; the caller's BOOK ends the link. The held frame is cancelled at the called
#      station's ALE end, never keyed; no ARQ key at either station starts after its own link's end; nothing refused;
#      each node idle within 1 s of its own end; the hold is spent.
# Each of 3 to 5 starts once neither station has keyed for ARQ_QUIET_S (the exchange before it over), so it reads only
# its own frames, and 3 and 4 wait for the second loss they make before they read it.
# The called station never starts anything: every frame it keyed answered the caller, under ale, or was its operator's
# own. A natural collision on the air is logged, never counted.
ARQ_PW_TEST = ALE_SEND_TEST                         # the stand's send on the link: A sends to B, B receipts it
ARQ_QUIET_S = 4                                     # how long a station is watched for a key it must not make
ARQ_SETTLE_S = 60                                   # the most a case waits for the exchange before it to be over
STAND_ACK_WAIT_MS = 3000                            # the stand's ACK wait (tests/rt_stand.py S5066_STAND)
ARQ_HOLD_S = 40                                     # case 10's hold: well past the end key's walk and its TWAS


T1_STANDING_STEP = "T1 the station runs itself (choice 6's stage 5 step)"


def run_standing_step_case(summary, rundir, stand, env, out=print):
    """Choice 6's stage 5 step (tools/standing_leg.py direction) on the reply-windows stand, toward its gale-key
    station only (never toward its radio head), as one phase:
    the far page grants machine mode and auto-QSL in BBS-SETUP, the sending page sends through a stand-in relay
    (standing.spec.ts, "T1 standing"), the far core receipts it by itself, and everything is put back and read back.
    Each PASS or FAIL line of the step is a step here."""
    import rt_stand
    import standing_leg
    steps, started = [], time.time()
    phase = {'name': T1_STANDING_STEP, 'result': 'pass', 'seconds': 0, 'steps': steps}
    summary['phases'].append(phase)
    pages = {}

    def line(text):
        text = mask(str(text))
        out(text)
        for word, ok in (('PASS ', True), ('FAIL ', False)):
            if text.startswith(word):
                steps.append(_step_rec(text[len(word):][:200], ok, 0, [text]))
                if not ok and not summary['first_failure']:
                    summary['first_failure'] = {'phase': phase['name'], 'walk': None, 'step': text[len(word):][:200],
                                                'reason': text[:300], 'last_event': None}
    try:
        chrome = stand_chrome(env)
        if not chrome:
            line('FAIL the far pages: no browser for the stand (GALE_CHROME or t1_inputs)')
            return
        by = {x.k: x for x in stand.st}
        addrs = {k: rt_stand.address(x.s) for k, x in by.items()}
        for k, x in by.items():
            pages[k] = StandIO(k, x.s['api'], x.s['web'], chrome, rundir, env)

        def spec(sender, receiver):
            run = os.path.join(rundir, f'standing-{sender}-to-{receiver}')
            os.makedirs(run, exist_ok=True)
            e = dict(env, GALE_RT_OUT=run, GALE_RT_STANDING_STEP='1')
            for n, k in (('A', sender), ('B', receiver)):
                x = by[k]
                e.update({f'GALE_{n}': x.s['call'], f'GALE_{n}_ADDR': addrs[k], f'GALE_{n}_URL': f"http://127.0.0.1:{x.s['web']}",
                          f'GALE_{n}_API': str(x.s['api'])})
            for k in ('GALE_A_RELAY', 'GALE_B_RELAY'):
                e.pop(k, None)
            code, log = standing_leg.run_spec(e, GALE_WEB, run, standing_leg.SPEC_T1)
            return standing_leg.read_result(os.path.join(run, f'{standing_leg.RESULT_T1}.json')), code, log
        for sender, receiver in (('a', 'b'), ('b', 'a')):
            line(f'== {sender.upper()} sends, {receiver.upper()} receipts by itself')
            if standing_leg.direction(sender, receiver, pages, addrs, rt_stand.SERVICE, spec, line):
                return
    except (DriverError, RuntimeError, TimeoutError, OSError, ValueError) as e:
        line(f'FAIL the stage 5 step on the stand: {type(e).__name__}: {e}')
    finally:
        for p in pages.values():
            p.close()
        if any(st_['result'] == 'fail' for st_ in steps):
            phase['result'] = 'fail'
        phase['seconds'] = round(time.time() - started, 1)


T1_FRONTEND_STEP = "T1 radio front end read, set by BC and read again (choice 6's front-end step)"


def run_frontend_case(summary, rundir, stand, env, out=print):
    """Choice 6's front-end step (tools/frontend_leg.py, issue #116) on the controller stand's station whose radio is on a
    CAT port: the simulated FT-897D holds an EEPROM image (tests/rt_stand.py front_end_image) with IPO and ATT on, NB on
    and AGC off. The radio head's fake Pi holds no EEPROM; the unit's write is tested against a fake rigctld
    (tests/test_frontend_set.py). As one phase: gale-rx set it at its start, a radio that is right is not written, a panel
    change is set again, a radio that does not take the write fails (exit 1), and a read that fails refuses (exit 2)."""
    import rt_stand
    import frontend_leg
    import frontend_set
    steps, started = [], time.time()
    phase = {'name': T1_FRONTEND_STEP, 'result': 'pass', 'seconds': 0, 'steps': steps}
    summary['phases'].append(phase)

    def step(label, ok, evidence, t0):
        steps.append(_step_rec(label, ok, time.time() - t0, [mask(str(e))[:300] for e in evidence]))
        out(mask(f'{"PASS" if ok else "FAIL"} {label}'))
        if not ok and not summary['first_failure']:
            summary['first_failure'] = {'phase': phase['name'], 'walk': None, 'step': label,
                                        'reason': mask(str(evidence[0]))[:300], 'last_event': None}
        return ok

    def want(img):
        """Every front-end pair of the image as the station sets it, the neighbour bytes as the radio held them."""
        bad = []
        for a, (name, bits) in frontend_set.GLOBAL_BITS.items():
            for n, k in bits.items():
                if (img[a] >> n & 1) != frontend_set.FRONT_END[k]:
                    bad.append(f'{a:04X} {name}')
        for i in frontend_set.HF_RECORDS:
            a = frontend_set.rf.ipo_addr('A', i)
            for n, k in frontend_set.RECORD_BITS.items():
                if (img[a] >> n & 1) != frontend_set.FRONT_END[k]:
                    bad.append(f'{a:04X} {frontend_set.rf.BANDS[i]}')
        return bad

    def ask(x, **kw):
        return rt_stand.ask_unix(x.ctl_sock, dict({'cmd': 'frontend'}, **kw))
    try:
        xs = [x for x in stand.st if not x.head and getattr(x.radio, 'eeprom', None) is not None]
        if not xs:
            step('a station with a simulated radio on a CAT port', False, ['the stand has none'], started)
            return
        x = xs[0]
        r = x.radio
        before = bytes(r.eeprom)
        t0 = time.time()
        end = time.time() + 60
        while time.time() < end and want(r.eeprom):
            time.sleep(0.3)
        bad = want(r.eeprom)
        step('gale-rx set the front end at its start', not bad, [f'still wrong: {", ".join(bad)}'] if bad else
             ['IPO and ATT off in every HF record, NB off, AGC on'], t0)
        if bad:
            return
        for a in range(len(before)):   # only the front-end bits moved
            moved = bytes(r.eeprom)[a] ^ before[a]
            if moved and a not in frontend_set.FRONTEND_MASKS:
                step('the set changed no byte outside the front end', False, [f'{a:04X} changed'], t0)
                return
        step('the set changed no byte outside the front end, and kept every neighbour byte', all(
            r.eeprom[a + 1] == before[a + 1] for a in frontend_set.FRONTEND_MASKS if a + 1 < len(before)), ['0x41 + record'], t0)
        t0 = time.time()
        n = len([f for f in r.frames if f[4] == 0xBC])
        rep = ask(x)
        ok = rep.get('ok') is True and rep.get('written') == [] and len([f for f in r.frames if f[4] == 0xBC]) == n
        step('a radio that is right is not written again', ok, [json.dumps({k: rep.get(k) for k in ('ok', 'written', 'code')})], t0)
        t0 = time.time()
        a14 = frontend_set.rf.ipo_addr('A', 5)
        r.eeprom[a14] |= 0x30
        rep = ask(x)
        lines = []
        rc = frontend_leg.judge('stand', rep, lines.append)
        step('a panel change is set again, and read again', rc == 0 and [w['addr'] for w in rep.get('written', [])] == [f'{a14:04X}']
             and not want(r.eeprom), lines or [str(rep)], t0)
        t0 = time.time()
        r.eeprom_stuck = True
        r.eeprom[a14] |= 0x20
        lines = []
        rc = frontend_leg.judge('stand', ask(x), lines.append)
        r.eeprom_stuck = False
        step('a radio that does not take the write fails (exit 1)', rc == 1, lines, t0)
        rep = ask(x)
        step('and takes it when it does', rep.get('ok') is True and not want(r.eeprom), [str(rep.get('written'))], t0)
        t0 = time.time()
        r.eeprom[a14] |= 0x20
        r.eeprom_silent = True
        lines = []
        rc = frontend_leg.judge('stand', ask(x), lines.append)
        r.eeprom_silent = False
        step('a read that fails refuses (exit 2) and writes nothing', rc == 2 and bool(r.eeprom[a14] & 0x20), lines, t0)
        rep = ask(x)
        step('and sets it again when the radio answers', rep.get('ok') is True and not want(r.eeprom), [str(rep.get('written'))], t0)
    except (OSError, ValueError, KeyError, RuntimeError, TimeoutError) as e:
        step('the front-end step on the stand', False, [f'{type(e).__name__}: {e}'], started)
    finally:
        if any(st_['result'] == 'fail' for st_ in steps):
            phase['result'] = 'fail'
        phase['seconds'] = round(time.time() - started, 1)


T1_EMCON_STEP = "T1 EMCON revokes every grant (choice 6's EMCON step)"


def run_emcon_step_case(summary, rundir, stand, env, out=print):
    """Choice 6's EMCON step (tools/emcon_leg.py station_check) on the stand, on each station's page, as one phase:
    the grants its table allows given with their own y, F11, every grant gone in the core, at the station
    controller and at gale-key (A's, read on its own socket) and on screen, a refused call, F11 again and y with
    no grant back, SETTINGS e and y both ways, then everything put back and read back.
    Each PASS or FAIL line of the step is a step here."""
    import rt_stand
    import emcon_leg
    from test_gale_rx import ask_unix
    steps, started = [], time.time()
    phase = {'name': T1_EMCON_STEP, 'result': 'pass', 'seconds': 0, 'steps': steps}
    summary['phases'].append(phase)
    pages = {}

    def line(text):
        text = mask(str(text))
        out(text)
        for word, ok in (('PASS ', True), ('FAIL ', False)):
            if text.startswith(word):
                steps.append(_step_rec(text[len(word):][:200], ok, 0, [text]))
                if not ok and not summary['first_failure']:
                    summary['first_failure'] = {'phase': phase['name'], 'walk': None, 'step': text[len(word):][:200],
                                                'reason': text[:300], 'last_event': None}

    def gale_key(x):
        def read():
            try:
                return ask_unix(x.key_sock, {'cmd': 'status'})
            except (OSError, ValueError):
                return False
        return read
    try:
        chrome = stand_chrome(env)
        if not chrome:
            line('FAIL the EMCON step on the stand: no browser for the stand (GALE_CHROME or t1_inputs)')
            return
        for x in stand.st:
            pages[x.k] = StandIO(x.k, x.s['api'], x.s['web'], chrome, rundir, env)
        for x in stand.st:
            head = " (the stand's radio head)" if x.head else ""
            line(f'== {x.k.upper()}: EMCON revokes every grant{head}')
            try:
                other = next(page for k, page in pages.items() if k != x.k)
                peer = service_address(other.api, rt_stand.SERVICE)[0]
                rc = emcon_leg.station_check(pages[x.k], rt_stand.SERVICE, line, peer,
                                             gk=None if x.head else gale_key(x))
            except emcon_leg.Refused as e:
                line(f'FAIL {x.k.upper()}: refused: {e}')
                return
            if rc:
                return
    except (DriverError, RuntimeError, TimeoutError, OSError, ValueError) as e:
        line(f'FAIL the EMCON step on the stand: {type(e).__name__}: {e}')
    finally:
        for p in pages.values():
            p.close()
        if any(st_['result'] == 'fail' for st_ in steps):
            phase['result'] = 'fail'
        phase['seconds'] = round(time.time() - started, 1)


# The stand's multi-service case (tests/rt_stand.py SERVICES), its name the tables' display_names.
T1_MULTI_SERVICE_CASE = 'T1 {names}: each service sends and receipts from its own address, and a send crossing services is refused'


def run_multi_service_case(summary, rundir, stand, env, out=print):
    """T1's multi-service case (tests/rt_stand.py multi_service_case) on the controller stand, last, as one phase:
    each PASS or FAIL line a step. The services and their names come from the stand's tables."""
    import rt_stand
    steps, started = [], time.time()
    phase = {'name': T1_MULTI_SERVICE_CASE.format(names=', '.join(rt_stand.display_name(sv) for sv in rt_stand.SERVICES)),
             'result': 'pass', 'seconds': 0, 'steps': steps}
    summary['phases'].append(phase)

    def line(text):
        text = mask(str(text))
        out(text)
        for word, ok in (('PASS ', True), ('FAIL ', False)):
            if text.startswith(word):
                steps.append(_step_rec(text[len(word):][:200], ok, 0, [text]))
                if not ok and not summary['first_failure']:
                    summary['first_failure'] = {'phase': phase['name'], 'walk': None, 'step': text[len(word):][:200],
                                                'reason': text[:300], 'last_event': None}
    try:
        rt_stand.multi_service_case(stand, env, rundir, GALE_WEB, line,
                                    lambda x, sv: service_address(lambda req: x.api(**req), sv)[0] or None)
    except (RuntimeError, OSError, ValueError, KeyError) as e:
        line(f"FAIL the multi-service case on the stand: {type(e).__name__}: {e}")
    finally:
        phase['result'] = 'fail' if any(st_['result'] == 'fail' for st_ in steps) or not steps else 'pass'
        phase['seconds'] = round(time.time() - started, 1)


T1_AUDIO_CASE = 'T1 audio: each radio\'s sound card is read from the system, its levels are read, set and kept across a restart, and RADIO shows them'


def run_audio_case(summary, rundir, stand, env, out=print):
    """T1's audio case (tests/rt_audio.py; issues #122, #123) on the controller stand, last, as one phase: each PASS or
    FAIL line a step."""
    import rt_audio
    steps, started = [], time.time()
    phase = {'name': T1_AUDIO_CASE, 'result': 'pass', 'seconds': 0, 'steps': steps}
    summary['phases'].append(phase)

    def line(text):
        text = mask(str(text))
        out(text)
        for word, ok in (('PASS ', True), ('FAIL ', False)):
            if text.startswith(word):
                steps.append(_step_rec(text[len(word):][:200], ok, 0, [text]))
                if not ok and not summary['first_failure']:
                    summary['first_failure'] = {'phase': phase['name'], 'walk': None, 'step': text[len(word):][:200],
                                                'reason': text[:300], 'last_event': None}
    try:
        rt_audio.run_case(stand, env, rundir, GALE_WEB, line)
    except (RuntimeError, OSError, ValueError, KeyError) as e:
        line(f"FAIL the audio case on the stand: {type(e).__name__}: {e}")
    finally:
        phase['result'] = 'fail' if any(st_['result'] == 'fail' for st_ in steps) or not steps else 'pass'
        phase['seconds'] = round(time.time() - started, 1)


def run_arq_case(summary, rundir, stand, env, out=print, reply_windows=False, reverse=False):
    """The ARQ case (above), as one phase. A link still up when it ends is ended from the caller's BOOK (r)."""
    import rt_stand
    called, caller = reversed(stand.st) if reverse else stand.st
    called_addr, caller_addr = rt_stand.address(called.s), rt_stand.address(caller.s)
    rlsu = reply_windows and env.get('GALE_T1_RLSU') == '1'
    steps, started = [], time.time()
    name = (f"T1 RLSU and ARQ, {caller.k.upper()} calls {called.k.upper()}" if rlsu else
            f"T1 live reply windows, {caller.k.upper()} calls {called.k.upper()}" if reply_windows else
            "controller stand: 5066 ARQ on the ALE link, through each controller's gate (s5066-channel)")
    phase = {'name': name,
             'result': 'pass', 'seconds': 0, 'steps': steps}
    summary['phases'].append(phase)
    pages, up = {}, []

    def record(label, ok, t0, evidence):
        steps.append(_step_rec(label, ok, time.time() - t0, [mask(str(x)) for x in evidence]))
        if not ok and not summary['first_failure']:
            summary['first_failure'] = {'phase': phase['name'], 'walk': None, 'step': label,
                                        'reason': mask(str(evidence[0]) if evidence else 'failed')[:300], 'last_event': None}
        return ok

    def arq(x):  # with its records (arq history): the plain status leaves them out
        return x.ctl({'cmd': 'status', 'arq': 'history'}).get('arq') or {}

    def now():
        import arq_ctl
        return arq_ctl.now_text()  # status.arq's own stamps (UTC, ms), on this host's clock as the stand's

    def linked_arq():
        return any(e.get('arq') for e in caller.ctl({'cmd': 'status'}).get('linked') or [])

    def wait_for(fn, cap_s):
        end = time.time() + cap_s
        while time.time() < end:
            try:
                if fn():
                    return True
            except (OSError, ValueError, KeyError, TypeError):
                pass
            time.sleep(0.5)
        return False

    def drop(x, spec):
        return x.ctl({'cmd': 'arq_test_drop', 'spec': spec}).get('ok') is True

    def hold(x, spec):
        return x.ctl({'cmd': 'arq_test_hold', 'spec': spec}).get('ok') is True

    def inject(x, frames):
        import arq_ctl
        raw = b''.join(arq_ctl.encode(*f[0], **f[1]) for f in frames)
        return x.ctl({'cmd': 'arq_air_inject', 'hex': raw.hex()})

    def tx_since(x, t, st=None):
        """x's transmissions from the stamp t on (status.arq keeps the last 60: read by stamp, never by index)."""
        return [e for e in ((st or arq(x)).get('tx') or []) if e.get('at', '') >= t]

    def keyed_since(x, t):
        return [e for e in tx_since(x, t) if e.get('result') == 'sent']

    def refused_since(x, t):
        return [e for e in arq(x).get('refused') or [] if e.get('at', '') >= t]

    def ale_end(x, t):
        """x's ALE link's end from the stamp t on (status.ale.last, newest first): released or failed; None yet."""
        for e in (x.ctl({'cmd': 'status'}).get('ale') or {}).get('last') or []:
            if e.get('result') in ('released', 'failed') and e.get('at', '') >= t:
                return e
        return None

    def node_idle_by_end(x, t):
        """(ok, why): x's node holds no physical link, and went idle no later than 1 s after x's ALE end since t."""
        import datetime as _dt
        e = ale_end(x, t)
        if e is None:
            return False, 'no ALE end read'
        phys = arq(x).get('physical') or []
        late = (_dt.datetime.strptime(e['at'][:23], '%Y-%m-%dT%H:%M:%S.%f') + _dt.timedelta(seconds=1)) \
            .strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'
        bad = [p for p in phys if p.get('state') != 'idle' or p.get('since', '') > late]
        return not bad, (f"idle, ALE end {e['at'][11:23]}" if not bad else
                         f"{[(p.get('state'), p.get('since', '')[11:23]) for p in bad]} against ALE end {e['at'][11:23]}")

    def quiet(cap_s=ARQ_SETTLE_S):
        """Wait until neither station has keyed for ARQ_QUIET_S, so a case reads only its own frames: the exchange
        before it (its last ACKs, its receipt's) is over. True when quiet within cap_s."""
        import datetime as _dt

        def ago(s_):
            t = _dt.datetime.now(_dt.timezone.utc) - _dt.timedelta(seconds=s_)
            return t.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
        return wait_for(lambda: not keyed_since(called, ago(ARQ_QUIET_S)) and not keyed_since(caller, ago(ARQ_QUIET_S)),
                        cap_s)

    def link(label):
        """The caller's call from BOOK, walked on its page, until its controller offers ARQ on the link."""
        t0 = time.time()
        try:
            (state, line), keys = pages['caller'].walk(lambda d: ale_call_walk(pages['caller'], d, called_addr))
        except (DriverError, NotApplicable, RuntimeError, TimeoutError, OSError, ValueError) as e:
            return record(label, False, t0, [f'{type(e).__name__}: {e}'])
        if state == 'linked':
            up.append(called_addr)
        ok = state == 'linked' and wait_for(linked_arq, 20)
        if not rlsu:
            mode_table.record('ale', caller.k, ok, line)
        return record(label, ok, t0, [f"the caller's BOOK: {line} (pressed {' '.join(keys)})",
                                      f"the caller's controller offers ARQ on the link: {linked_arq()}"])

    arq_start = None

    def send(tag, link_gone=False, non_arq=False):
        """The caller sends to the called station and it receipts, both from their pages (Playwright); its phase."""
        d = os.path.join(rundir, f'arq-{tag}')
        go = os.path.join(rundir, f'arq-go-{tag}')
        with open(go, 'w') as f:
            f.write('go\n' if reply_windows else f'{time.time()}\n')
        pw_env = dict(env, GALE_RT_OUT=d, GALE_RT_ALE_GO=go, GALE_A=caller.call, GALE_A_ADDR=caller_addr,
                      GALE_A_URL=f'http://127.0.0.1:{caller.s["web"]}', GALE_A_API=str(caller.s['api']),
                      GALE_B=called.call, GALE_B_ADDR=called_addr, GALE_B_URL=f'http://127.0.0.1:{called.s["web"]}',
                      GALE_B_API=str(called.s['api']))
        pattern = ARQ_PW_TEST
        if reply_windows:
            from ale_leg import LEG_ARQ_TEST
            pattern = LEG_ARQ_TEST
            pw_env.update(GALE_RT_LEG_ARQ_GO=go, GALE_RT_ARQ_BENCH='1', GALE_RT_SIS_DELIVERY='1',
                          GALE_RT_ARQ_LINK_GONE='1' if link_gone else '',
                          GALE_RT_NON_ARQ='1' if non_arq else '')
        pw = _check(f'playwright stand ARQ: {tag}', ['npx', 'playwright', 'test', '-c', 'playwright.roundtrip.config.ts',
                                                     '--grep', pattern, '--timeout', str(STAND_PW_TIMEOUT_MS)],
                    GALE_WEB, rundir, env=pw_env, timeout=STAND_PW_TIMEOUT_MS // 1000 + 120)
        return d, pw

    def delivered(n0):
        return [r for r in (arq(caller).get('requests') or [])[n0:] if r.get('state') == 'delivered']

    try:
        t0 = time.time()
        a0, b0 = arq(called), arq(caller)
        air = "radio" if reply_windows else "channel"
        ready = all(st.get('ready') and (st.get('air') or {}).get('ready')
                    and st['air'].get('kind') == air for st in (a0, b0))
        if not record(f"both controllers run their 5066 node on {air}", ready, t0, [f"called: ready {a0.get('ready')}, air {a0.get('air')}, why {a0.get('why')!r}",
                     f"caller: ready {b0.get('ready')}, air {b0.get('air')}, why {b0.get('why')!r}"]):
            return
        chrome = stand_chrome(env)
        if not record("the caller's page: a headless page of its gale-web", bool(chrome), t0, [chrome or 'no browser']):
            return
        try:
            pages['caller'] = StandIO(caller.k.upper(), caller.s['api'], caller.s['web'], chrome, rundir, env)
        except (DriverError, RuntimeError, TimeoutError, OSError, ValueError) as e:
            record("the caller's page: a headless page of its gale-web", False, t0, [f'{type(e).__name__}: {e}'])
            return
        node = {x.k: x.s['node'] for x in (called, caller)}
        import arq_ctl as aq
        if reply_windows:
            pages['called'] = StandIO(called.k.upper(), called.s['api'], called.s['web'], chrome, rundir, env)
            p = pages['called']
            state, _ = p.walk(lambda d: ale_steps_walk(p, d))
            if not record("the called station grants ALE answers from STEPS",
                          state in ('granted', 'already granted') or ale_row(p).get('ok') is True,
                          t0, [state]):
                return
        else:
            # 1. no link means no key
            t0 = time.time()
            n = now()
            got = inject(called, [((aq.EXP_NON_ARQ_DATA, node[called.k], node[caller.k]), {'segment': bytes([aq.CAS_REQUEST << 4])}),
                                  ((aq.ACK_ONLY, node[called.k], node[caller.k]), {})])
            time.sleep(ARQ_QUIET_S)
            heard = [e.get('result') for e in got.get('heard') or []]
            record("no link means no key: the caller's node's frames, heard at the called station with no link, never "
                   "reach its node, and it keys nothing", bool(heard) and all(h.startswith('dropped: no ALE link') for h in heard)
                   and not keyed_since(called, n), t0,
                   [f"the called station's receive filter: {heard}", f"it keyed {len(keyed_since(called, n))} transmission(s)"])
        if reply_windows:
            link_since = now()
            setup_start = len(steps)
            if not link("the ARQ link comes up before the operator sends"):
                if rlsu:
                    mode_table.phase('rlsu', caller.k, steps[setup_start:])
                return
            if rlsu:
                # Choice 6's stage 6 step's own verdict (tools/rlsu_leg.py): a new linked outcome at both, protocol
                # rlsu, the responder's reply_ms inside 141B Notice 1 C.5.2.4.2.10's 920 ms +-10%.
                import rlsu_leg
                t0 = time.time()
                histories = [(station.ctl({'cmd': 'status'}).get('ale') or {}).get('last') or []
                             for station in (caller, called)]
                ok, evidence = rlsu_leg.rlsu_verdict(histories[0], histories[1], link_since)
                mode_table.record(rlsu_leg.PROTOCOL, caller.k, ok, "; ".join(evidence))
                if not record("both controllers establish the link using RLSU within its reply window", ok, t0, evidence):
                    return
                from ale_leg import LEG_ARQ_RESULT, SIS_STEP_DELIVERED
                t0 = time.time()
                arq_start = len(steps)
                d, pw = send(f'rlsu-{caller.k}')
                _fold_roundtrip(summary, d, ('leg-arq',), pw, prefix='RLSU ARQ delivery: ')
                if not record("the message and receipt both reach delivered in the kiosk",
                              pw['result'] == 'pass' and _roundtrip_step(d, LEG_ARQ_RESULT, SIS_STEP_DELIVERED),
                              t0, [d]):
                    return
                t0 = time.time()
                try:
                    pages['caller'].walk(lambda d: ale_end_walk(pages['caller'], d, called_addr))
                except (DriverError, NotApplicable, RuntimeError, TimeoutError, OSError, ValueError) as e:
                    record("the caller's BOOK r ends the RLSU link", False, t0, [str(e)])
                    return
                cleared = wait_for(lambda: not caller.ctl({'cmd': 'status'}).get('linked')
                                   and not called.ctl({'cmd': 'status'}).get('linked'), rlsu_leg.CLEAR_S)
                if record(f"the caller's BOOK r ends the RLSU link and both controllers' links clear within "
                          f"{rlsu_leg.CLEAR_S} s", cleared, t0,
                          ["both controllers list no link" if cleared else "a controller still lists a link"]):
                    up.clear()
                return
            ended_since, ended_at = now(), time.time()
            try:
                pages['caller'].walk(lambda d: ale_end_walk(pages['caller'], d, called_addr))
            except (DriverError, NotApplicable, RuntimeError, TimeoutError, OSError, ValueError) as e:
                record("both stations lose the ALE link before the ARQ send", False, ended_at, [str(e)])
                return
            ended = wait_for(lambda: not linked_arq() and ale_end(caller, ended_since)
                             and ale_end(called, ended_since), 60)
            if not record("both stations lose the ALE link before the ARQ send", ended, ended_at,
                          ["both controller logs report the ALE link ended" if ended else "missing ALE link end"]):
                return
            up.clear()
            from ale_leg import LEG_ARQ_RESULT, SIS_STEP_LINK_GONE, SIS_STEP_SENT
            before, t0 = len(summary['phases']), time.time()
            d, pw = send(f'link-gone-{caller.k}', link_gone=True)
            _fold_roundtrip(summary, d, ('leg-arq',), pw, prefix='ARQ link gone: ')
            if _failed_since(summary, before) or not record(
                    f"ARQ link gone (#108): the kiosk walk passed its step: {SIS_STEP_LINK_GONE}",
                    _roundtrip_step(d, LEG_ARQ_RESULT, SIS_STEP_LINK_GONE), t0, [d]):
                return
            before, t0 = len(summary['phases']), time.time()
            d, pw = send(f'non-arq-{caller.k}', non_arq=True)
            _fold_roundtrip(summary, d, ('leg-arq',), pw, prefix='SIS local transmission: ')
            mode_table.phase('600S', caller.k, [pw])
            if _failed_since(summary, before) or not record(
                    f"SIS local transmission: the kiosk walk passed its step: {SIS_STEP_SENT}",
                    _roundtrip_step(d, LEG_ARQ_RESULT, SIS_STEP_SENT), t0, [d]):
                return

        # 2. the forced drop and its resend
        t0 = time.time()
        if not record("the called station's test drop set to data3 (arq_test_drop, as choice 6 sets it)", drop(called, 'data3'),
                      t0, [f"its status: {arq(called).get('test_drop')}"]):
            return
        call_started = time.time()
        if not link("the link: the caller's BOOK places the call and reads it linked; its controller offers ARQ"):
            return
        if reply_windows:
            from ale_leg import ale_reply_window
            def ale_state(station):
                return station.ctl({'cmd': 'status'}).get('ale') or {}
            ok, evidence = ale_reply_window(ale_state(caller), ale_state(called), caller_addr, called_addr, call_started)
            if not record(f"{caller.k.upper()} to {called.k.upper()}: live ALE reply window", ok, call_started, evidence):
                return
        rq, tx_c = len(arq(caller).get('requests') or []), now()
        tx_a = tx_c
        rq_a = len(arq(called).get('requests') or [])
        since = now()  # status.arq's own stamps: the receive log and the drops are read from here on
        t0 = time.time()
        if reply_windows:
            arq_start = len(steps)
        d, pw = send(f'windows-{caller.k}' if reply_windows else '1')
        _fold_roundtrip(summary, d, ('leg-arq',) if reply_windows else ('ale-link',), pw,
                        prefix='controller stand ARQ, the forced drop: ')
        if reply_windows and pw['result'] != 'pass':
            record("the live ARQ message and receipt walk", False, t0, pw['evidence'])
            return
        if reply_windows:
            from ale_leg import LEG_ARQ_RESULT, SIS_STEP_DELIVERED
            if not record(f"the live ARQ message: the kiosk walk passed its step: {SIS_STEP_DELIVERED}",
                          _roundtrip_step(d, LEG_ARQ_RESULT, SIS_STEP_DELIVERED), t0, [d]):
                return
        ca, cb = arq(called), arq(caller)
        dropped = [x for x in (ca.get('test_drop') or {}).get('dropped') or [] if x.get('at', '') >= since]
        fsn = dropped[0]['fsn'] if dropped else None
        resent = [x for x in cb.get('resent') or [] if x.get('fsn') == fsn and x.get('again_at', '') >= since]
        rx = [e['result'] for e in ca.get('rx') or [] if e.get('at', '') >= since and e.get('fsn') == fsn and str(e.get('type')).startswith('DATA')]
        sent = [e for e in tx_since(caller, tx_c, cb) if e.get('result') == 'sent']
        fsns = {f['fsn'] for e in sent for f in e['frames'] if f['type'] in ('DATA-ONLY', 'DATA-ACK') and f['kind'] == 'operator data'}
        ok = len(dropped) == 1 and bool(resent) and rx[:2] == ['dropped: the test drop (arq-test-drop)', 'to the node'] \
            and len(fsns) >= 3 and bool(delivered(rq))
        record("the forced drop: the 3rd data frame dropped once at the called station, resent by the caller's node, "
               "taken on the second try; the message delivered whole (the caller's core told delivered)", ok, t0,
               [f"data frames of the message: {len(fsns)}", f"dropped at the called station: {len(dropped)} (sequence {fsn})",
                f"the caller's node resent it: {resent[:1] or 'no'}", f"the called station heard that frame: {rx}",
                f"the caller's requests delivered: {len(delivered(rq))}"])
        back = [r for r in (ca.get('requests') or [])[rq_a:] if r.get('state') == 'delivered' and r.get('kind') == 'operator']
        if reply_windows:
            # choice 6's gate both ways: the receipt back by ARQ and confirmed (A's outbox showing it is the walk's
            # step, folded above), then the reply windows of the message's data and of the receipt's
            from ale_leg import arq_reply_windows
            record(f"{called.k.upper()}: the receipt went back by ARQ and was confirmed delivered", bool(back), t0,
                   [f"the called station's operator requests delivered: {len(back)}"])
            ok, evidence = arq_reply_windows(cb, ca, since)
            record(f"{caller.k.upper()} to {called.k.upper()}: live 5066 reply window", ok, t0, evidence)
            ok, evidence = arq_reply_windows(ca, cb, since)
            record(f"{called.k.upper()} to {caller.k.upper()}: live 5066 reply window, the receipt", ok, t0, evidence)
            return
        mine = [f for e in tx_since(called, tx_a, ca) for f in e['frames']]
        record("the receipt (K, y) went back with ARQ on the caller's 5066 link and was delivered; the called station "
               "opened no link of its own", bool(back) and 'PHYSICAL LINK REQUEST' not in [f['type'] for f in mine]
               and any(f['kind'] == 'operator data' for f in mine), t0,
               [f"the called station's requests delivered: {len(back)}",
                f"its PHYSICAL LINK REQUESTs: {[f['type'] for f in mine].count('PHYSICAL LINK REQUEST')}",
                f"its operator data frames keyed: {sum(f['kind'] == 'operator data' for f in mine)}"])
        bad = [e for e in tx_since(called, tx_a, ca) if e.get('result') == 'sent'
               and not (e.get('standing') == 'ale' or e.get('control') == 'local')]
        record("the called station keyed only answers under ale, or its operator's own data", not bad, t0,
               [f"{len([e for e in tx_since(called, tx_a, ca) if e.get('result') == 'sent'])} transmission(s) keyed; "
                f"{len(bad)} not under ale or local control" + (f": {bad[0].get('frames')}" if bad else '')])
        # 3. lost ACKs, 4. repeated losses
        for tag, who, spec, label in (('2', caller, 'ack1x2', "lost ACKs: the caller drops the first two bursts of ACKs it "
                                                             "hears; the next message is still delivered"),
                                      ('3', called, 'data3x2', "repeated losses: the called station drops the 3rd data "
                                                               "frame twice; the message is delivered on the third try")):
            t0 = time.time()
            drop(called, '')
            settled = quiet()  # the drop counts only this case's bursts, not the last ACKs of the case before
            if not drop(who, spec):
                record(label, False, t0, ['arq_test_drop was refused'])
                continue
            if not linked_arq() and not link(f"the link again, before case {tag}"):
                return
            rq = len(arq(caller).get('requests') or [])
            g0 = now()
            d, pw = send(tag)
            _fold_roundtrip(summary, d, ('ale-link',), pw, prefix=f'controller stand ARQ, {spec}: ')

            def gone_now():
                return [x for x in (arq(who).get('test_drop') or {}).get('dropped') or [] if x.get('at', '') >= g0]
            # The round trip's last step can end before the second burst the drop takes is heard (the ACK bursts
            # came about 9 s apart on the stand): wait for it, capped, before reading, and only then clear the drop.
            wait_for(lambda: len(gone_now()) >= 2, ARQ_SETTLE_S)
            gone = gone_now()
            record(label, len(gone) == 2 and bool(delivered(rq)), t0,
                   [f"dropped by the test drop: {len(gone)} ({[g.get('type') for g in gone]})",
                    f"quiet before the drop was set: {'yes' if settled else f'no, within {ARQ_SETTLE_S} s'}",
                    f"the caller's requests delivered: {len(delivered(rq))}"])
            drop(who, '')
        # 5. a frame from a third station gets no key
        t0 = time.time()
        if not linked_arq() and not link("the link again, before the third station's frames"):
            return
        # The exchange before it over first: an ACK of its receipt keyed in the window is that case's, not an answer
        # to the third station (T1 20261202T004704Z: one came 0.4 s after the receipt's confirm, inside the window).
        settled = quiet()
        n = now()
        got = inject(called, [((aq.EXP_NON_ARQ_DATA, node[called.k], rt_stand.THIRD_NODE), {'segment': bytes([aq.CAS_REQUEST << 4])}),
                              ((aq.DATA_ONLY, node[called.k], rt_stand.THIRD_NODE), {'fsn': 0, 'start': True, 'end': True,
                                                                                    'segment': bytes([0, 0, 0xDD, 0x80]) + b'x'})])
        time.sleep(ARQ_QUIET_S)
        heard = [e.get('result') for e in got.get('heard') or []]
        third = [e for e in keyed_since(called, n) if any(f['type'] in ('PHYSICAL LINK ACCEPTED', 'ACK-ONLY', 'DATA-ACK')
                                                          for f in e['frames'])]
        record("a frame from a third station gets no key: heard at the called station while linked, it never reaches its "
               "node, and nothing answers it", len(heard) == 2 and all('third station' in h for h in heard) and not third, t0,
               [f"the called station's receive filter: {heard}", f"answers keyed after them: {len(third)}",
                f"quiet before they were heard: {'yes' if settled else f'no, within {ARQ_SETTLE_S} s'}"])
        # 6. the end key (r) stops keying at once: the BREAK and its CONFIRM, then nothing
        t0 = time.time()
        drop(called, 'data3x9')
        nc = now()
        box = {}
        sender = threading.Thread(target=lambda: box.update(r=send('4')), daemon=True)
        sender.start()
        stuck = wait_for(lambda: any(e.get('fsn') is not None for e in (arq(caller).get('resent') or [])[-3:])
                         and bool(tx_since(caller, nc)), 60)
        na = nb = now()
        try:
            pages['caller'].walk(lambda d: ale_end_walk(pages['caller'], d, called_addr))
            up.clear()
            ended = True
        except (DriverError, RuntimeError, TimeoutError, OSError, ValueError) as e:
            ended = False
            why = f'{type(e).__name__}: {e}'
        ends = wait_for(lambda: ale_end(caller, na) and ale_end(called, na), ARQ_SETTLE_S)
        time.sleep(3 * ARQ_QUIET_S)
        # From the end key's BREAK on (its ask, status.arq.breaks): the caller keys that BREAK and nothing else, the
        # called station only answers (data it heard before the BREAK, the CONFIRM); nothing after either ALE end.
        brk = next((b for b in reversed(arq(caller).get('breaks') or []) if b.get('asked_at', '') >= na), {})
        asked = brk.get('asked_at') or (ale_end(caller, na) or {}).get('at') or na
        after_a, after_b = tx_since(called, asked), tx_since(caller, asked)
        frames_a = [f['type'] for e in after_a if e.get('result') == 'sent' and e.get('standing') != 'ale'
                    for f in e['frames']]
        frames_b = [f['type'] for e in after_b if e.get('result') == 'sent' for f in e['frames']]
        late = [e for x in (called, caller) for e in tx_since(x, (ale_end(x, na) or {}).get('at') or '~')
                if e.get('result') == 'sent']
        idle = {x.k: node_idle_by_end(x, na) for x in (called, caller)}
        refused = refused_since(called, na) + refused_since(caller, nb)
        record("the end key (r) stops keying at once: a message under way when the caller's BOOK ends the link; after "
               "it the caller's PHYSICAL LINK BREAK (reason 1) and the called station's BREAK CONFIRM go before the "
               "TWAS, then nothing; each node idle within 1 s of its own ALE end; nothing refused",
               stuck and ended and ends and set(frames_b) <= {'PHYSICAL LINK BREAK'} and frames_b.count(
                   'PHYSICAL LINK BREAK') <= 1 and not frames_a and not late
               and all(v[0] for v in idle.values()) and not refused, t0,
               [f"the message was being resent when the link ended: {stuck}",
                f"the link ended from the caller's BOOK: {ended}" + ('' if ended else f' ({why})'),
                f"both ALE ends read: {bool(ends)}",
                f"after the end key's BREAK was asked the caller keyed {frames_b}, the called station {frames_a} "
                f"not under ale; after the ALE ends {len(late)}",
                f"the end key's BREAK: {brk.get('result') or 'none asked (no physical link made)'}",
                f"nodes idle by their ALE end: {[f'{k}: {v[1]}' for k, v in idle.items()]}",
                f"refused: {[e.get('why') for e in refused][:2]}"])
        drop(called, '')
        sender.join(STAND_PW_TIMEOUT_MS / 1000 + 180)
        # 7. Twa: no BREAK on the air; each node broken locally at its own ALE end
        t0 = time.time()
        quiet()
        if not link("the link again, before the Twa case"):
            return
        d, pw = send('5')
        _fold_roundtrip(summary, d, ('ale-link',), pw, prefix='controller stand ARQ, before Twa: ')
        made = wait_for(lambda: all(p.get('state') == 'made' for x in (called, caller)
                                    for p in arq(x).get('physical') or []), 20)
        quiet()
        m7 = now()
        ends = wait_for(lambda: ale_end(caller, m7) and ale_end(called, m7), ARQ_SETTLE_S)
        up.clear()
        time.sleep(ARQ_QUIET_S)
        keyed = keyed_since(called, m7) + keyed_since(caller, m7)
        idle = {x.k: node_idle_by_end(x, m7) for x in (called, caller)}
        refused = refused_since(called, m7) + refused_since(caller, m7)
        whys = [(ale_end(x, m7) or {}).get('why') for x in (called, caller)]
        record("Twa: the ALE link ended on Twa at both stations with no BREAK on the air; each node's physical link "
               "broken at its own ALE end, within 1 s; nothing refused", bool(made and ends) and not keyed
               and all(v[0] for v in idle.values()) and not refused and all('Twa' in str(w) or 'TWAS' in str(w)
                                                                            for w in whys), t0,
               [f"both nodes made before the wait: {made}", f"the ALE ends: {whys}",
                f"keyed after the quiet: {[f['type'] for e in keyed for f in e['frames']]}",
                f"nodes idle by their ALE end: {[f'{k}: {v[1]}' for k, v in idle.items()]}",
                f"refused: {[e.get('why') for e in refused][:2]}"])
        # 8. the far TWAS: the BREAK lost, the called station's node breaks at its own ALE end
        t0 = time.time()
        if not drop(called, 'break1') or not link("the link again, before the far TWAS case"):
            record("the far TWAS: the called station's break1 drop and the link", False, t0, ['not set up'])
            return
        d, pw = send('6')
        _fold_roundtrip(summary, d, ('ale-link',), pw, prefix='controller stand ARQ, before the far TWAS: ')
        quiet()
        m8 = now()
        try:
            pages['caller'].walk(lambda d_: ale_end_walk(pages['caller'], d_, called_addr))
            up.clear()
        except (DriverError, RuntimeError, TimeoutError, OSError, ValueError):
            pass
        ends = wait_for(lambda: ale_end(caller, m8) and ale_end(called, m8), ARQ_SETTLE_S)
        time.sleep(ARQ_QUIET_S)
        lost = [x for x in (arq(called).get('test_drop') or {}).get('dropped') or [] if x.get('at', '') >= m8]
        brk = (arq(caller).get('breaks') or [{}])[-1]
        ends_b = [e for e in arq(called).get('link_ends') or [] if e.get('at', '') >= m8]
        idle = {x.k: node_idle_by_end(x, m8) for x in (called, caller)}
        refused = refused_since(called, m8) + refused_since(caller, m8)
        record("the far TWAS: the end key's BREAK lost at the called station; the caller's TWAS went one link wait "
               "after it; the called station's node broke its link at its own ALE end, within 1 s; nothing refused",
               bool(ends) and [x.get('type') for x in lost] == ['PHYSICAL LINK BREAK']
               and 'no BREAK CONFIRM' in str(brk.get('result')) and any(e.get('state') == 'made' for e in ends_b)
               and all(v[0] for v in idle.values()) and not refused, t0,
               [f"dropped at the called station: {[x.get('type') for x in lost]}",
                f"the end key's BREAK: {brk.get('result')} after {brk.get('seconds')} s",
                f"the called station's local breaks: {[(e.get('state'), e.get('why'), e.get('idle_s')) for e in ends_b]}",
                f"nodes idle by their ALE end: {[f'{k}: {v[1]}' for k, v in idle.items()]}",
                f"refused: {[e.get('why') for e in refused][:2]}"])
        drop(called, '')
        # 9. a new link after an end: no old-link frame on it, and no turnaround across the end
        t0 = time.time()
        quiet()
        m9 = now()
        if not link("the link again, after the ends"):
            return
        d, pw = send('7')
        _fold_roundtrip(summary, d, ('ale-link',), pw, prefix='controller stand ARQ, a new link: ')
        quiet()
        first = [f['type'] for e in keyed_since(caller, m9)[:1] for f in e['frames']]
        refused = refused_since(called, m9) + refused_since(caller, m9)
        spans = [t for x in (called, caller) for t in arq(x).get('turnarounds') or []
                 if t.get('at', '') >= m9 and ((t.get('key_end_at') or '') < m9 or t.get('ms', 0) > STAND_ACK_WAIT_MS)]
        record("a new link after an end: its first frame is the caller's PHYSICAL LINK REQUEST, nothing refused, and no "
               "turnaround reaches back across the end or past the ACK wait", first[:1] == ['PHYSICAL LINK REQUEST']
               and not refused and not spans, t0,
               [f"the caller's first frames on the new link: {first}",
                f"refused: {[e.get('why') for e in refused][:2]}",
                f"turnarounds across the end or past {STAND_ACK_WAIT_MS} ms: {spans[:2]}"])
        # 10. the link ends while a frame is held (issue #95)
        t0 = time.time()
        try:
            pages['caller'].walk(lambda d_: ale_end_walk(pages['caller'], d_, called_addr))
            up.clear()
        except (DriverError, RuntimeError, TimeoutError, OSError, ValueError):
            pass
        quiet()
        if not link("the link again, before the held frame's case"):
            return
        m10 = now()
        hold_set = hold(called, str(ARQ_HOLD_S))
        inject(called, [((aq.EXP_NON_ARQ_DATA, node[called.k], node[caller.k]), {'segment': bytes([aq.CAS_REQUEST << 4])})])
        holding = wait_for(lambda: (arq(called).get('test_hold') or {}).get('held') is True, 10)
        n10 = now()
        try:
            pages['caller'].walk(lambda d_: ale_end_walk(pages['caller'], d_, called_addr))
            up.clear()
            ended, why = True, ''
        except (DriverError, RuntimeError, TimeoutError, OSError, ValueError) as e:
            ended, why = False, f'{type(e).__name__}: {e}'
        ends = wait_for(lambda: ale_end(caller, n10) and ale_end(called, n10), ARQ_SETTLE_S)
        time.sleep(ARQ_QUIET_S)
        ca = arq(called)
        cancelled = [e for e in tx_since(called, m10, ca) if e.get('result') == 'cancelled']
        end_a = min((e['at'] for e in ca.get('ale_ends') or [] if e.get('at', '') > m10), default=None)
        late = []
        for x in (called, caller):
            st = arq(x)
            end = min((e['at'] for e in st.get('ale_ends') or [] if e.get('at', '') > m10), default=None)
            late += [(x.k, e.get('key_at')) for e in tx_since(x, m10, st)
                     if e.get('result') == 'sent' and end is not None and (e.get('key_at') or '') > end]
        refused = refused_since(called, m10) + refused_since(caller, m10)
        idle = {x.k: node_idle_by_end(x, n10) for x in (called, caller)}
        left = ca.get('test_hold') or {}
        types_c = [f['type'] for e in cancelled for f in e.get('frames') or []]
        record("the link ends while a frame is held: the called station's ACCEPTED held as a PTT owner holds an order; "
               "the caller's BOOK ends the link; the held frame is cancelled at the called station's own ALE end, never "
               "keyed; no ARQ key at either station starts after its link's end; nothing refused; each node idle within "
               "1 s of its own end", hold_set and holding and ended and bool(ends) and types_c == ['PHYSICAL LINK ACCEPTED']
               and end_a is not None and all((e.get('cancelled_at') or '') >= end_a for e in cancelled) and not late
               and not refused and all(v[0] for v in idle.values()) and not left.get('setting') and not left.get('held'),
               t0,
               [f"the hold set: {hold_set}; a frame held: {holding}",
                f"the link ended from the caller's BOOK: {ended}" + ('' if ended else f' ({why})'),
                f"both ALE ends read: {bool(ends)}; the called station's end {str(end_a)[11:23]}",
                f"cancelled at the called station: {types_c} at "
                f"{[str(e.get('cancelled_at'))[11:23] for e in cancelled]}, why {[e.get('why') for e in cancelled][:1]}",
                f"keys started after their link's end: {late[:3]}",
                f"refused: {[e.get('why') for e in refused][:2]}",
                f"nodes idle by their ALE end: {[f'{k}: {v[1]}' for k, v in idle.items()]}",
                f"the hold now: {left}"])
    finally:
        for x in (called, caller):
            try:
                drop(x, '')
                hold(x, '')
            except (OSError, ValueError, KeyError):
                pass
        if up and 'caller' in pages:
            try:
                pages['caller'].walk(lambda d: ale_end_walk(pages['caller'], d, up[0]))
            except (DriverError, RuntimeError, TimeoutError, OSError, ValueError):
                pass
        if rlsu and up:
            restored_at = time.time()
            # Fixed-channel asynchronous release is local. Let the peer age
            # out before the reverse call starts.
            restored = wait_for(lambda: all(not x.ctl({'cmd': 'status'}).get('linked')
                                           for x in (caller, called)), 45)
            record("both RLSU links are down before the next walk", restored, restored_at,
                   ["both controllers are idle" if restored else "a controller still holds a link"])
        for p in pages.values():
            p.close()
        phase['seconds'] = round(time.time() - started, 1)
        phase['result'] = 'fail' if any(x['result'] == 'fail' for x in steps) or not steps else 'pass'
        if arq_start is not None:
            mode_table.phase('ARQ 600S', caller.k, steps[arq_start:])
        out(f'controller stand ARQ case: {phase["result"].upper()} in {phase["seconds"]:.0f} s (wall)')


def run_appa_tx_phase(summary, rundir, modem_bin, out=print):
    """The Appendix A transmitter's gate (docs/appa-tx.md): its output through the existing Appendix A
    receiver must decode to exactly the bits sent. On T1's modem programs; skipped with --use-running,
    which makes none."""
    if not modem_bin:
        st = _step_rec(f'{T1_APPA_TX}: not run, --use-running makes no modem programs', True, 0, [])
        st['result'] = 'skip'
        summary['phases'].append({'name': 'Appendix A transmit', 'result': 'skip', 'seconds': 0, 'steps': [st]})
        return
    env = dict(os.environ, APPA_TX_WORK=os.path.join(rundir, 'appa-tx'),
               APPA_RESULTS=os.path.join(rundir, 'appa-results.jsonl'))
    st = _check(T1_APPA_TX, [sys.executable, '-I', 'tests/test_appa_tx.py', '--modem-bin', modem_bin], REPO, rundir,
                env=env, timeout=600)
    results = Path(env['APPA_RESULTS'])
    if results.exists():
        for line in results.read_text().splitlines():
            mode, error = json.loads(line)
            mode_table.record(mode, 'self', error is None, error, pair='modem loopback')
    summary['phases'].append({'name': 'Appendix A transmit', 'result': st['result'], 'seconds': st['seconds'], 'steps': [st]})
    out(f'{st["result"].upper():4} {T1_APPA_TX} ({st["seconds"]:.0f} s)')
    if st['result'] == 'fail' and not summary['first_failure']:
        summary['first_failure'] = {'phase': 'Appendix A transmit', 'walk': None, 'step': T1_APPA_TX,
                                    'reason': st['evidence'][0] if len(st['evidence']) > 1 else 'failed',
                                    'last_event': st['evidence'][-1]}


def run_m110d_wid0_phase(summary, rundir, modem_bin, out=print):
    """110D WID 0 (75 bit/s Walsh) on ITU Poor at its Table D-LXIV value, -1 dB (#23), in D.6.1's condition (Long
    interleaver, 20-super-frame preamble): four transmissions from m110d_tx through m110d_chan's Poor preset, every
    bit right from m110d_rx, the receiver gale-rx runs on recordings. On T1's modem programs; skipped with
    --use-running, which makes none."""
    name = '110D WID 0 on ITU Poor'
    if not modem_bin:
        st = _step_rec(f'{T1_WID0_POOR}: not run, --use-running makes no modem programs', True, 0, [])
        st['result'] = 'skip'
        summary['phases'].append({'name': name, 'result': 'skip', 'seconds': 0, 'steps': [st]})
        return
    st = _check(T1_WID0_POOR, [sys.executable, '-I', 'tests/test_m110d_wid0_poor.py', '--modem-bin', modem_bin,
                               '--work', os.path.join(rundir, 'wid0-poor')], REPO, rundir, timeout=900)
    summary['phases'].append({'name': name, 'result': st['result'], 'seconds': st['seconds'], 'steps': [st]})
    mode_table.phase(mode_table.payload('D0L'), 'self', [st], pair='modem loopback')
    out(f'{st["result"].upper():4} {T1_WID0_POOR} ({st["seconds"]:.0f} s)')
    if st['result'] == 'fail' and not summary['first_failure']:
        summary['first_failure'] = {'phase': name, 'walk': None, 'step': T1_WID0_POOR,
                                    'reason': st['evidence'][0] if len(st['evidence']) > 1 else 'failed',
                                    'last_event': st['evidence'][-1]}


def run_channel_phase(summary, rundir, modem_bin, out, full=False):
    name = '110D channel measurement'
    argv = [sys.executable, '-I', 'tests/m110d_channel.py', '--modem-bin', modem_bin]
    env = None
    if full:
        argv.append('--full')
        env = dict(os.environ, GALE_ALE_COMMIT=test_slot.clean_commit(REPO) or 'uncommitted')
    # Allow twice the original three hours with half the decode workers.
    st = _check(name, argv, REPO, rundir, env=env, timeout=21600 if full else 900)
    summary['phases'].append({'name': name, 'result': st['result'], 'seconds': st['seconds'], 'steps': [st]})
    report = Path(rundir, '110d-channel-measurement.log')
    if report.exists():
        summary['channel_report'] = report.read_text()
        out(summary['channel_report'])
    if st['result'] == 'fail' and not summary['first_failure']:
        summary['first_failure'] = {'phase': name, 'walk': None, 'step': name,
                                    'reason': st['evidence'][0], 'last_event': st['evidence'][-1]}


def run_payload_mode_phase(summary, rundir, core_bin, modem_bin, out, extra_env):
    """Run the kiosk against a fresh self-receive controller stand."""
    sys.path.insert(0, os.path.join(REPO, 'tests'))
    import rt_stand
    start = time.monotonic()
    phase = {'name': 'T1 payload modes', 'result': 'fail', 'seconds': 0, 'steps': []}
    summary['phases'].append(phase)
    stand = None
    label = 'start self-receive controller stand'
    try:
        stand = rt_stand.Stand(core_bin, modem_bin, os.path.join(GALE_WEB, 'dist'), out=lambda _: None,
                               self_copy=True)
        stand.up()
        a, b = stand.st
        phase['steps'].append(_step_rec(label, True, time.monotonic() - start, []))
        label = 'key and verify every configured Compose payload mode'
        env = dict(os.environ, **extra_env, GALE_T1_PAYLOAD_MODES='1',
                   GALE_A_URL=f'http://127.0.0.1:{a.s["web"]}', GALE_A_API=str(a.s['api']),
                   GALE_B_ADDR=rt_stand.address(b.s), GALE_RT_SERVICE=rt_stand.SERVICE,
                   GALE_RT_JSON=os.path.join(rundir, 'payload-modes.json'))
        result = _check(label, ['npx', 'playwright', 'test', '-c', 'playwright.roundtrip.config.ts',
                                'payload-modes.spec.ts', '--output', os.path.join(rundir, 'playwright')],
                        GALE_WEB, rundir, env=env, timeout=300)
        mode_table.compose_report(Path(env['GALE_RT_JSON']))
        phase['steps'].append(result)
        phase['result'] = result['result']
    except rt_stand.StandError as e:
        phase['steps'].append(_step_rec(label, False, time.monotonic() - start, [mask(str(e))]))
    finally:
        if stand:
            stand.close()
            left = stand.units.active()
            phase['steps'].append(_step_rec('stop self-receive stand', not left, 0, []))
            if left:
                phase['result'] = 'fail'
            elif phase['result'] == 'pass':
                stand.remove()
            else:
                out(f'payload-mode stand logs: {stand.logdir}')
        phase['seconds'] = round(time.monotonic() - start, 1)
    if phase['result'] == 'fail' and not summary['first_failure']:
        bad = next((step for step in phase['steps'] if step['result'] == 'fail'), {})
        summary['first_failure'] = {'phase': phase['name'], 'walk': None, 'step': bad.get('label'),
                                    'reason': next(iter(bad.get('evidence', [])), 'failed'), 'last_event': None}


def run_power_phase(summary, rundir, out=print):
    """Run the reading checks and the guarded stub station with a recorded poweroff."""
    sys.path.insert(0, os.path.join(REPO, 'tools'))
    import power_primitive
    label = 'power: mains, battery, restore, low, unkey and ordered stop'
    workdir = os.path.join(rundir, 'power')
    os.makedirs(workdir, exist_ok=True)
    t0 = time.time()
    lines = []
    try:
        fails = power_primitive.walk(workdir, out=lines.append)
    except (OSError, ValueError, power_primitive.PowerReadError) as e:
        fails = [f'{type(e).__name__}: {e}']
    st = _step_rec(label, not fails, time.time() - t0, [mask(x) for x in fails or lines])
    station = _check('power: guarded stub station', [sys.executable, '-I', os.path.join(REPO, 'tests', 'power_station.py')],
                     REPO, rundir, timeout=60)
    summary['phases'].append({'name': 'T1 power primitive', 'result': 'fail' if fails else station['result'],
                              'seconds': st['seconds'] + station['seconds'], 'steps': [st, station]})
    if station['result'] == 'fail':
        fails.extend(station['evidence'] or ['power station failed'])
    st = summary['phases'][-1]
    out(f'{st["result"].upper():4} {label}')
    if fails and not summary['first_failure']:
        summary['first_failure'] = {'phase': 'T1 power primitive', 'walk': None, 'step': label,
                                    'reason': mask(fails[0]), 'last_event': None}


def run_station_tables_phase(summary, rundir, core_bin, out=print):
    """Each station's installed service tables, read only, through the core's own loader (tools/station_tables.py,
    run as its own program, #229). The stand's tables are the repo's, edited; these are the ones the stations run. A
    table the core refuses fails T1 and names the station and the file."""
    label = "station tables: each station's installed service tables through the core's --check-services"
    st = _check(label, [sys.executable, '-I', os.path.join(REPO, 'tools', 'station_tables.py'), '--core', core_bin],
                REPO, rundir, timeout=180)
    summary['phases'].append({'name': 'T1 station tables', 'result': st['result'], 'seconds': st['seconds'], 'steps': [st]})
    out(f'{st["result"].upper():4} {label}')
    for x in st['evidence']:
        out(mask(f'     {x}'))
    if st['result'] == 'fail' and not summary['first_failure']:
        summary['first_failure'] = {'phase': 'T1 station tables', 'walk': None, 'step': label,
                                    'reason': st['evidence'][0] if st['evidence'] else 'failed',
                                    'last_event': st['evidence'][-1] if st['evidence'] else None}


def run_tuner_phase(summary, rundir, out=print):
    """The tuner primitive (#111): the simulator provider through every operation, the RF-off and gate refusals,
    and the scan-plan tune-time check answered both ways (tools/tuner_primitive.py sim-walk, run as its own
    program). No core, no station, nothing keyed."""
    st = _check('tuner primitive: simulator provider, RF-off refusals, scan-plan check both ways',
                [sys.executable, '-I', os.path.join(REPO, 'tools', 'tuner_primitive.py'), 'sim-walk'],
                REPO, rundir, timeout=60)
    summary['phases'].append({'name': 'T1 tuner primitive', 'result': st['result'], 'seconds': st['seconds'], 'steps': [st]})
    out(f'{st["result"].upper():4} {st["label"]}')
    if st['result'] == 'fail' and not summary['first_failure']:
        summary['first_failure'] = {'phase': 'T1 tuner primitive', 'walk': None, 'step': st['label'],
                                    'reason': next(iter(st['evidence']), 'failed'), 'last_event': None}


def run_idle_cpu_phase(summary, rundir, core_bin, modem_bin, extra_env):
    """The real controller, minute sampler, core and kiosk on local bench hardware."""
    sys.path.insert(0, os.path.join(REPO, 'tests'))
    import rt_stand
    import health_sample
    phase = {'name': 'T1 idle CPU notice', 'result': 'fail', 'seconds': 0, 'steps': []}
    summary['phases'].append(phase)
    started = time.monotonic()
    stand = None
    try:
        stand = rt_stand.Stand(core_bin, modem_bin, os.path.join(GALE_WEB, 'dist'), out=lambda _: None)
        a = stand.st[0]
        output = os.path.join(rundir, 'idle-cpu.json')
        config = os.path.join(rundir, 'idle-cpu-settings.json')
        a.extra_core_args = ['--idle-cpu-file', output]
        stand.up()
        roots = health_sample.Roots()
        expected = sorted({health_sample.proc_name(roots, pid, comm)
                           for pid, (_, _, _, comm) in health_sample.procs(roots).items()})
        with open(config, 'w', encoding='utf-8') as f:
            json.dump({'quiet_cpu_pct': 99, 'excess_cpu_pct': 1, 'process_cpu_pct': 65,
                       'hold_s': 3, 'clear_s': 2, 'expected_units': [], 'expected_names': expected, 'test_units': [],
                       'controller_socket': a.ctl_sock, 'key_socket': a.key_sock}, f)
        phase['steps'].append(_step_rec('start controller and kiosk', True, time.monotonic() - started, []))
        sample = [sys.executable, '-I', os.path.join(REPO, 'tools', 'health_sample.py'), 'sample',
                  '--dir', os.path.join(rundir, 'health'), '--idle-cpu-settings', config,
                  '--idle-cpu-output', output]
        env = dict(os.environ, **extra_env, GALE_T1_IDLE_CPU='1',
                   GALE_A_URL=f'http://127.0.0.1:{a.s["web"]}', GALE_A_API=str(a.s['api']),
                   GALE_IDLE_SAMPLE_COMMAND=json.dumps(sample), GALE_IDLE_SAMPLE_OUTPUT=output,
                   GALE_RT_JSON=os.path.join(rundir, 'idle-cpu-report.json'))
        result = _check('raise and clear the named CPU notice',
                        ['npx', 'playwright', 'test', '-c', 'playwright.roundtrip.config.ts',
                         'idle-cpu.spec.ts', '--output', os.path.join(rundir, 'playwright')],
                        GALE_WEB, rundir, env=env, timeout=60)
        phase['steps'].append(result)
        phase['result'] = result['result']
    except rt_stand.StandError as e:
        phase['steps'].append(_step_rec('start controller and kiosk', False, time.monotonic() - started, [mask(str(e))]))
    finally:
        if stand:
            stand.close()
            left = stand.units.active()
            phase['steps'].append(_step_rec('stop controller stand', not left, 0, []))
            if left:
                phase['result'] = 'fail'
            if phase['result'] == 'pass':
                stand.remove()
        phase['seconds'] = round(time.monotonic() - started, 1)


# T1's WWV clock phase (ROADMAP landing order item 9), off the air: the scanner takes a WWV fix and says so (the real
# ale-scan with a stand-in wwv_live that prints one confirmed CLOCK line: tests/wwv_clock_leg.py), and the real core,
# given the scanner's WWV folder (--wwv-dir), reports the clock as set by WWV in station_health, the data the kiosk's
# status line reads (apps/gale-web/src/frame/radio-state.ts, stripParts). The core's fix is never stale and never
# older than the leg's own start.
T1_WWV_CLOCK = 'T1 WWV clock'


def run_wwv_clock_phase(summary, rundir, core_bin, modem_bin, out=print, extra_env=None):
    """The scanner leg, then a core stand reading the fix it left, then the stand down."""
    sys.path.insert(0, os.path.join(REPO, 'tests'))
    import rt_stand
    phase = {'name': T1_WWV_CLOCK, 'result': 'fail', 'seconds': 0, 'steps': []}
    summary['phases'].append(phase)
    started = time.monotonic()
    build_dir = os.path.join(REPO, 'build')
    steps = phase['steps']

    def done():
        phase['result'] = 'pass' if steps and all(x['result'] == 'pass' for x in steps) else 'fail'
        phase['seconds'] = round(time.monotonic() - started, 1)
        if phase['result'] == 'fail' and not summary['first_failure']:
            bad = next((x for x in steps if x['result'] == 'fail'), {})
            summary['first_failure'] = {'phase': T1_WWV_CLOCK, 'walk': None, 'step': bad.get('label'),
                                        'reason': next(iter(bad.get('evidence', [])), 'failed'), 'last_event': None}

    cm = _check('build: ale-scan', ['sh', '-c', f'cmake -S {REPO} -B {build_dir} >/dev/null && '
                                                  f'cmake --build {build_dir} --target ale-scan ale-engine -j4'],
                REPO, rundir, timeout=900)
    steps.append(cm)
    if cm['result'] == 'fail':
        return done()
    env = dict(os.environ, **(extra_env or {}))
    leg = _check('ale-scan takes a WWV fix and its status reads clock wwv',
                 [sys.executable, '-I', os.path.join(REPO, 'tests', 'wwv_clock_leg.py'), build_dir, rundir],
                 REPO, rundir, env=env, timeout=120)
    steps.append(leg)
    if leg['result'] == 'fail':
        return done()
    stand = None
    t0 = time.monotonic()
    try:
        stand = rt_stand.Stand(core_bin, modem_bin, os.path.join(GALE_WEB, 'dist'), out=lambda _: None)
        a = stand.st[0]
        a.extra_core_args = ['--wwv-dir', os.path.join(rundir, 'wwv')]
        stand.up()
        h = rt_stand.api_call(a.s['api'], {'cmd': 'station_health'})
        clk = h.get('clock') or {}
        wwv = clk.get('wwv') or {}
        ok = (clk.get('set_by') == 'wwv' and wwv.get('fix') is True and wwv.get('stale') is False
              and isinstance(wwv.get('age_s'), (int, float)) and wwv['age_s'] < 600)
        steps.append(_step_rec('the core reads the clock as set by WWV (station_health)', ok, time.monotonic() - t0,
                               [json.dumps({'set_by': clk.get('set_by'), 'wwv': wwv})[:600]]))
    except (rt_stand.StandError, OSError, ValueError) as e:
        steps.append(_step_rec('the core reads the clock as set by WWV (station_health)', False, time.monotonic() - t0,
                               [mask(str(e))]))
    finally:
        if stand:
            stand.close()
            left = stand.units.active()
            steps.append(_step_rec('stop controller stand', not left, 0, []))
            if not left and all(x['result'] == 'pass' for x in steps):
                stand.remove()
    return done()


T1_GZ_STAND = 'Ground Zero'


def run_groundzero_phase(summary, rundir, core_bin, modem_bin, out=print):
    """The Ground Zero stand (issue #125; tests/rt_groundzero.py): the controller stand with its stations' calls their test
    addresses and the test service's encryption on; four legs, each with a member station at level 0 brought
    into the test service by the other as keymaster, by air and by stick, then the roles swapped. Its keys are saved first
    and put back after every leg. One phase, a step for each thing the walk proves; the exit code is the gate."""
    sys.path.insert(0, os.path.join(REPO, 'tests'))
    import rt_stand
    import rt_groundzero
    started = time.time()
    steps = []
    phase = {'name': f'{T1_GZ_STAND} (the real core, controller, gale-key and live-110a on both stations; test service with '
                     'encryption; level 0 by the station key files; the air simulated audio)',
             'result': 'fail', 'seconds': 0, 'steps': steps}
    summary['phases'].append(phase)
    stand = None
    try:
        if not modem_bin:
            steps.append(_step_rec('stand up', False, 0, ['no modem programs']))
            return
        t0 = time.time()
        try:
            stand = rt_stand.Stand(core_bin, modem_bin, os.path.join(GALE_WEB, 'dist'), out=out, groundzero=True)
            stand.up()
            steps.append(_step_rec('stand up', True, time.time() - t0, [f'stand {stand.root}, units {stand.units.prefix}*']))
        except rt_stand.StandError as e:
            steps.append(_step_rec('stand up', False, time.time() - t0, [mask(str(e))[-1500:]]))
            return
        got, ok = rt_groundzero.run_case(stand, os.path.join(rundir, 'groundzero'), out)
        for label, good, secs, ev in got:
            steps.append(_step_rec(label, good, secs, [mask(x)[-1500:] for x in ev]))
        phase['result'] = 'pass' if ok else 'fail'
    except Exception as e:      # noqa: BLE001 - a walk defect is a failed phase with its text, never a silent pass
        steps.append(_step_rec('Ground Zero walk', False, time.time() - started, [mask(f'{type(e).__name__}: {e}')[-1500:]]))
    finally:
        if stand:
            t1 = time.time()
            stand.close()
            left = stand.units.active()
            steps.append(_step_rec('stand down: every unit stopped', not left, time.time() - t1,
                                   [f'still active: {", ".join(left)}'] if left else [f'none of {stand.units.prefix}* active']))
            logs = os.path.join(rundir, 'groundzero-logs')
            try:
                shutil.copytree(stand.logdir, logs, dirs_exist_ok=True)
            except OSError:
                pass
            if left:
                phase['result'] = 'fail'
            if phase['result'] == 'pass':
                stand.remove()
            else:
                out(f'{T1_GZ_STAND} stand logs: {stand.logdir}')
        if any(s['result'] == 'fail' for s in steps):
            phase['result'] = 'fail'
        if phase['result'] == 'fail' and not summary['first_failure']:
            bad = next((s for s in steps if s['result'] == 'fail'), {})
            summary['first_failure'] = {'phase': T1_GZ_STAND, 'walk': None, 'step': bad.get('label'),
                                        'reason': next(iter(bad.get('evidence', [])), 'failed')[:300], 'last_event': None}
        phase['seconds'] = round(time.time() - started, 1)
        out(f'{T1_GZ_STAND} phase: {phase["result"].upper()} in {phase["seconds"]:.0f} s (wall)')


# T1's AQC stand (issues #155 and #154): the controller stand again, its stations given AQC addresses (six characters,
# MIL-STD-188-141B Appendix A, A.4.5.2) and, in the stand's copies of the tables, a follow-on net (the park channel
# calls, an eligible data row carries the traffic; docs/ale-follow-on-channel.md, "Channel table") and the follow-on
# reply mode. B works the service with AQC from its start, A without it until the AQC case turns it on: AQC is the
# service table's option (aqc-ale beside ale among its waveforms, docs/ale-aqc.md), in each station's own copy.
# The operator's acts go by each core's line API (the y dialogs: step_prepare, standing_prepare, ale_call_prepare, each
# confirmed on its own connection); the message on the follow-on channel is sent and receipted from the pages
# (Playwright). What each station did is read from its controller's status: its links, its radio's channel, its claim,
# its grants; the radio's dial from the stand's dial file (the fake radio's, or the fake Pi's), which the stand's air
# keys by.
#   The AQC case (#155):
#   1. A, with no AQC, places a baseline 2G call to B, which works AQC: both ends link, with no AQC resource at
#      either (A.4.5.1: an AQC station "shall always be listening for the baseline ALE call"); A releases it;
#   2. A turned to AQC places an AQC call to B: both ends link, each with the AQC resource agreed; A releases it.
#   The follow-on case (#154), once each way: B (the radio head) calls A, then A calls B (the radio head called):
#   1. the called station holds ale and ale_follow_on, each granted by the operator's y;
#   2. the caller calls with follow_on data: the link goes through moving at the caller, and both controllers' links
#      then name the traffic channel;
#   3. each radio is on the traffic channel, as its controller holds it and as its dial reads; the called station's
#      by name (Codex's open item on #154: the called side's radio on the follow-on channel);
#   4. the caller's page sends to the called station on the link and it is receipted; each message rode the link on
#      the traffic channel;
#   5. the caller releases the link: neither controller holds a link or a claim, and each radio is back on the channel
#      it rested on before the call, as its controller holds it and as its dial reads.
T1_AQC_STAND = 'AQC stand'
AQC_LINK_S = 60          # a call's cap: from the y to both ends linked
AQC_END_S = 60            # a release's cap: from the release to both ends at rest
FOLLOW_ON_S = 60         # the follow-on exchange's cap: from the y to both ends linked on the traffic channel


def run_aqc_phase(summary, rundir, core_bin, modem_bin, out=print, extra_env=None):
    """The AQC stand up, its AQC case and its follow-on case both ways, the stand down (as run_stand_phase)."""
    sys.path.insert(0, os.path.join(REPO, 'tests'))
    import rt_stand
    started, steps = time.time(), []
    phase = {'name': f'{T1_AQC_STAND} (real core, gale-rx, gale-key, live-110a, ale-link with AQC, the 5066 node on '
                     'the Appendix A transmitters; the air simulated audio)',
             'result': 'pass', 'seconds': 0, 'steps': steps}
    summary['phases'].append(phase)
    n0 = len(summary['phases'])
    stand, ran = None, False

    def fail(label, why, t0):
        steps.append(_step_rec(label, False, time.time() - t0, [mask(why)[-1500:]]))
        if not summary['first_failure']:
            summary['first_failure'] = {'phase': T1_AQC_STAND, 'walk': None, 'step': label,
                                        'reason': mask(why).splitlines()[0][:300], 'last_event': None}
    t0 = time.time()
    try:
        if not modem_bin:
            fail('stand up', 'no modem programs', t0)
            return
        try:
            # arq_audio: the 5066 node's bursts go on the radio's own air, which is channel-aware, as the reply-windows
            # stand's do, so the traffic on the follow-on channel is heard only on its dial
            stand = rt_stand.Stand(core_bin, modem_bin, os.path.join(GALE_WEB, 'dist'), out=out, aqc=True, arq_audio=True)
            stand.up()
        except rt_stand.StandError as e:
            fail('stand up', str(e), t0)
            return
        calling, traffic = rt_stand.follow_on_labels()
        steps.append(_step_rec('stand up', True, time.time() - t0,
                               [f'stand {stand.root}, units {stand.units.prefix}*',
                                f'follow-on net {rt_stand.FOLLOW_ON_NET}: calling {calling}, {rt_stand.FOLLOW_ON_ROLE} {traffic}']))
        a, b = stand.st
        env = dict(os.environ, **(extra_env or {}), GALE_RT_SEND='ui', GALE_RT_RECEIPT='ui', GALE_RT_BOOK='1',
                   GALE_RT_SERVICE=rt_stand.SERVICE, GALE_RT_WAIT_MS=str(STAND_WAIT_MS))
        for k in ('GALE_A_RELAY', 'GALE_B_RELAY'):
            env.pop(k, None)
        run_aqc_case(summary, rundir, stand, out)
        for caller, called in ((b, a), (a, b)):
            run_follow_on_case(summary, rundir, stand, env, caller, called, calling, traffic, out)
        ran = True
    finally:
        if stand:
            t1 = time.time()
            stand.close()
            left = stand.units.active()
            steps.append(_step_rec('stand down: every unit stopped', not left, time.time() - t1,
                                   [f'still active: {", ".join(left)}'] if left else [f'none of {stand.units.prefix}* active']))
            logs = os.path.join(rundir, 'aqc-stand-logs')
            try:
                shutil.copytree(stand.logdir, logs, dirs_exist_ok=True)
                for x in stand.st:
                    for f in ('priv/gale-rx.log', 'aplay.jsonl', 'air-status.json'):
                        if os.path.exists(x.p(f)):
                            shutil.copy(x.p(f), os.path.join(logs, f'{x.k}-{os.path.basename(f)}'))
            except OSError:
                pass
            if ran and not left and not any(s['result'] == 'fail' for s in steps) and not _failed_since(summary, n0):
                stand.remove()
        phase['seconds'] = round(time.time() - started, 1)
        phase['result'] = 'fail' if any(s['result'] == 'fail' for s in steps) else 'pass'
        out(f'{T1_AQC_STAND} phase: {phase["result"].upper()} in {phase["seconds"]:.0f} s (wall)')


class _AqcCase:
    """One phase of the AQC stand: its steps, and the reads both of its cases make."""

    def __init__(self, summary, name, out, stand=None):
        import rt_stand
        self.rt, self.summary, self.out, self.stand = rt_stand, summary, out, stand
        self.service = rt_stand.SERVICE
        self.steps, self.started = [], time.time()
        self.phase = {'name': name, 'result': 'pass', 'seconds': 0, 'steps': self.steps}
        summary['phases'].append(self.phase)

    def record(self, label, ok, t0, evidence):
        self.steps.append(_step_rec(label, bool(ok), time.time() - t0, [mask(str(x)) for x in evidence]))
        if not ok and not self.summary['first_failure']:
            self.summary['first_failure'] = {'phase': self.phase['name'], 'walk': None, 'step': label,
                                             'reason': mask(str(evidence[0]) if evidence else 'failed')[:300],
                                             'last_event': None}
        return bool(ok)

    def end(self):
        self.phase['seconds'] = round(time.time() - self.started, 1)
        self.phase['result'] = 'fail' if any(s['result'] == 'fail' for s in self.steps) or not self.steps else 'pass'
        self.out(f'{self.phase["name"]}: {self.phase["result"].upper()} in {self.phase["seconds"]:.0f} s (wall)')

    @staticmethod
    def wait_for(fn, cap_s):
        end = time.time() + cap_s
        while time.time() < end:
            try:
                if fn():
                    return True
            except (OSError, ValueError, KeyError, TypeError):
                pass
            time.sleep(0.5)
        return False

    @staticmethod
    def status(x):
        return x.ctl({'cmd': 'status'})

    def radio(self, x):
        """x's ALE radio as its controller reports it: {radioChannel, service, claim, ...}."""
        st = self.status(x)
        name = (st.get('ale') or {}).get('radio')
        return next((r for r in st.get('radios') or [] if r.get('radio') == name), {})

    def links(self, x, peer):
        return [e for e in self.status(x).get('linked') or [] if e.get('to') == peer]

    def addr(self, x):
        return self.rt.address(x.s)

    def dial_on(self, x, label):
        """True when x's radio's dial (the stand's dial file) is the dial of x's channel row `label`; never says
        either dial."""
        with open(x.p('etc', 'channels', f'{self.service}.json'), encoding='utf-8') as f:
            rows = {r['label']: r['dial_hz'] for r in json.load(f)['channels']}
        with open(x.p('dial'), encoding='utf-8') as f:
            return int(f.read().strip()) == rows.get(label)

    def air(self, x, label, since, until):
        """What x keyed onto the stand's air between since and until (time.time()), from its air record
        (tests/rt_air.py: each burst named with the dial x's radio was on): (heard on label's dial, heard on another
        dial, not heard). Counts only, never a dial."""
        with open(x.p('etc', 'channels', f'{self.service}.json'), encoding='utf-8') as f:
            want = next(r['dial_hz'] for r in json.load(f)['channels'] if r['label'] == label)
        on = other = lost = 0
        for e in _log_events(os.path.join(self.stand.logdir, f'{x.k}-air.log'), 0):
            name = str(e.get('file') or '')
            if e.get('event') != 'rt-air-burst' or not name:
                continue
            stamp, _, dial = name[:-4].partition('-')
            if not stamp.isdigit() or not since <= int(stamp) / 1e9 <= until:
                continue
            if e.get('heard') is False:
                lost += 1
            elif dial.isdigit() and int(dial) == want:
                on += 1
            else:
                other += 1
        return on, other, lost

    def grants(self, x):
        return {g.get('mode') for g in self.status(x).get('grants') or [] if g.get('service') == self.service}

    def grant_ale(self, x):
        """ALE ANSWER granted at x by the operator's step (step_prepare, its typed answer, y). (ok, evidence)."""
        if 'ale' in self.grants(x):
            return True, 'already granted'
        line = self.rt.Line(x.s['api'])
        try:
            p = line(cmd='step_prepare', step='ale_answer', service=self.service)
            if not p.get('ok'):
                return False, f"step_prepare: {p.get('error')}"
            time.sleep(0.6)
            r = line(cmd='step_confirm', prepare_id=p['prepare_id'], answer=(p.get('confirm') or {}).get('phrase'),
                     confirm='Y')
        finally:
            line.close()
        ok = r.get('ok') and self.wait_for(lambda: 'ale' in self.grants(x), 15)
        return ok, f"step_confirm: {r.get('error') or 'ok'}; controller grants: {sorted(self.grants(x))}"

    def grant_follow_on(self, x):
        """The follow-on reply grant at x by the operator's y (standing_prepare, key_confirm). (ok, evidence)."""
        import services as service_rules
        mode = service_rules.ALE_FOLLOW_ON_MODE
        if mode in self.grants(x):
            return True, 'already granted'
        line = self.rt.Line(x.s['api'])
        try:
            p = line(cmd='standing_prepare', mode=mode, service=self.service)
            if not p.get('ok'):
                return False, f"standing_prepare {mode}: {p.get('error')}"
            time.sleep(0.6)
            r = line(cmd='key_confirm', prepare_id=p['prepare_id'], confirm='Y')
        finally:
            line.close()
        ok = r.get('ok') and self.wait_for(lambda: mode in self.grants(x), 15)
        return ok, f"key_confirm {mode}: {r.get('error') or 'ok'}; controller grants: {sorted(self.grants(x))}"

    def call(self, x, to, follow_on=None):
        """The operator's ALE call from x to `to` (ale_call_prepare, y). (claim or None, evidence)."""
        line = self.rt.Line(x.s['api'])
        try:
            req = {'cmd': 'ale_call_prepare', 'service': self.service, 'to': to}
            if follow_on:
                req['follow_on'] = follow_on
            p = line(**req)
            if not p.get('ok'):
                return None, f"ale_call_prepare: {p.get('error')}"
            time.sleep(0.6)
            r = line(cmd='ale_call_confirm', prepare_id=p['prepare_id'], confirm='Y')
        finally:
            line.close()
        if not r.get('ok'):
            return None, f"ale_call_confirm: {r.get('error')}"
        return r.get('claim'), f"claim {r.get('claim')} on {r.get('channel')}" + (f", follow_on {follow_on}" if follow_on else '')

    def release(self, x, claim):
        r = self.rt.api_call(x.s['api'], {'cmd': 'ale_call_release', 'claim': claim})
        return f"ale_call_release: {'ok' if r.get('ok') else r.get('error')}"

    def at_rest(self, x, rest):
        """x holds no link and no claim, and its radio is back on `rest`, as its controller holds it and its dial reads."""
        r = self.radio(x)
        return (not self.status(x).get('linked') and not r.get('claim') and r.get('radioChannel') == rest
                and self.dial_on(x, rest))

    def rest_text(self, x, rest):
        r = self.radio(x)
        return (f"{x.k.upper()}: links {[e.get('to') for e in self.status(x).get('linked') or []]}, claim "
                f"{(r.get('claim') or {}).get('claim') if r.get('claim') else None}, radio on {r.get('radioChannel')} "
                f"(rest {rest}), dial on {rest}: {self.dial_on(x, rest)}")


def run_unit_cue_case(summary, stand, out=print):
    """#238: B's scanner hears a call off park. Check the fake Pi's dial and release after Twce."""
    import scan_set
    from test_gale_rx import FakeScanner
    b = stand.st[1]
    case = _AqcCase(summary, 'controller stand: scanner cue on the radio head', out, stand)
    svc, park = case.service, case.rt.park_channel()
    t0 = time.time()
    try:
        ok, said = case.grant_ale(b)
        if not case.record('B grants ALE ANSWER', ok, t0, [said]):
            return
        label = lqa_other_channel(svc, park)
        rows = json.loads(Path(b.p('etc/channels', svc + '.json')).read_text())['channels']
        hz = next(r['dial_hz'] for r in rows if r['label'] == label)
        table = json.loads(Path(b.p('etc/services', svc + '.json')).read_text())
        plan = scan_set.build({svc: table}, b.p('st'), on=[svc])['plan']
        sock = os.path.join(b.run_dir, 'ale-scan.sock')
        with contextlib.closing(FakeScanner(sock, os.path.dirname(plan), plan)) as scanner:
            scanner.cycle_s = 2.0
            b.wait(lambda: svc in b.ctl({'cmd': 'scan_status'})['receivers'][0]['services']
                   and scanner.lines.count('cues 0') >= 2 and case.at_rest(b, park), 'B scanning and parked')
            scanner.cue(hz / 1000.0, svc, chars=case.addr(b)[:3])
            moved = case.wait_for(lambda: case.dial_on(b, label) and any(
                order.startswith('hold ') for order in scanner.orders()), 8)
            case.record('B tunes the unit to the cue and holds the scanner', moved, t0, [])
            released = case.wait_for(lambda: 'release' in scanner.orders() and case.at_rest(b, park), 12)
            case.record('B releases the scanner and returns to park after Twce', released, t0, [])
    except (RuntimeError, OSError, ValueError, KeyError, StopIteration, scan_set.ScanError) as e:
        case.record('scanner cue on the stand', False, t0, [str(e)])
    finally:
        case.end()


def run_operator_amd_case(summary, stand, out=print):
    """Last on the stand. A keeps its station settings but runs without the messaging core or outbox."""
    from test_gale_key import FakeCore
    a, b = stand.st
    case = _AqcCase(summary, 'controller stand: operator AMD without a messaging core', out, stand)
    t0 = time.time()
    # The terminal answers only the EMCON reads. The real gale-key still checks them before and during PTT.
    status = FakeCore(types.SimpleNamespace(core={'ok': True, 'emcon': False}))
    try:
        ok, said = case.grant_ale(b)
        if not case.record("B grants ALE ANSWER", ok, t0, [said]):
            return
        subprocess.run(['systemctl', '--user', 'stop', a.units.name(a.kind('core'))], check=True, timeout=60)
        conf = Path(a.p('gk/gale-key.conf'))
        lines = [line for line in conf.read_text().splitlines() if not line.startswith(('outbox =', 'core-api ='))]
        conf.write_text('\n'.join(lines + [f'core-api = 127.0.0.1:{status.port}', '']))
        for prog in ('rx', 'key'):
            a.units.restart(a.kind(prog))
            a.ready(prog)
        a.wait(lambda: case.status(a)['ale']['running'], 'terminal ale-link')
        log = Path(b.p('priv/ale-link.log'))
        offset = log.stat().st_size
        text = 'TEST AMD 235'
        rep = a.ctl({'cmd': 'claim', 'kind': 'operator', 'confirmed': True, 'service': case.rt.SERVICE,
                     'to': case.addr(b), 'amd': text, 'channel': case.rt.park_channel()})
        if not case.record('A grants the confirmed call', rep.get('granted'), t0, [rep.get('reason') or 'granted']):
            return
        linked = case.wait_for(lambda: case.links(a, case.addr(b)) and case.links(b, case.addr(a)), 45)
        received = any(line.endswith(f' AMD {case.addr(a)} {text}') for line in
                       log.read_bytes()[offset:].decode(errors='replace').splitlines())
        case.record('A and B linked over simulated air and B decoded the exact AMD', linked and received, t0,
                    [f'linked {linked}, AMD received {received}'])
        a.ctl({'cmd': 'release', 'claim': rep['claim']})
        case.record('both stations released', case.wait_for(lambda: not case.links(a, case.addr(b))
                                                          and not case.links(b, case.addr(a)), 15), t0, [])
    except (RuntimeError, OSError, ValueError, KeyError, subprocess.SubprocessError) as e:
        case.record('operator AMD on the stand', False, t0, [str(e)])
    finally:
        status.close()
        case.end()


def run_aqc_case(summary, rundir, stand, out=print):
    """A starts with baseline 2G. Once both offer AQC, exercise each as caller."""
    first, second = stand.st
    case = _AqcCase(summary, f'{T1_AQC_STAND}: AQC-ALE (#155), baseline 2G then AQC both ways', out)
    try:
        for a, b, aqc in ((first, second, False), (first, second, True), (second, first, True)):
            X, Y = a.k.upper(), b.k.upper()
            t0 = time.time()
            if aqc and a is first:
                try:
                    a.set_aqc(True)
                except case.rt.StandError as e:
                    case.record("A turned to AQC", False, t0, [str(e)])
                    return
                case.record("A turned to AQC", True, t0, ['ready'])
            if not aqc or b is first:
                ok, said = case.grant_ale(b)
                if not case.record(f"{Y}'s ALE ANSWER granted by the operator's step", ok, t0, [said]):
                    return
            rest = {x.k: case.radio(x).get('radioChannel') for x in (a, b)}
            t0 = time.time()
            kind = 'AQC' if aqc else 'baseline 2G'
            label = (f"{X} calls {Y} by {kind}: both ends linked, " +
                     ("each with the AQC resource agreed" if aqc else "with no AQC resource at either (A.4.5.1)"))
            mode = 'aqc-ale' if aqc else 'ale'
            start = len(case.steps)
            claim, said = case.call(a, case.addr(b))
            if claim is None:
                case.record(label, False, t0, [said])
                mode_table.phase(mode, a.k, case.steps[start:])
                return

            def linked():
                return case.links(a, case.addr(b)) and case.links(b, case.addr(a))
            up = case.wait_for(linked, AQC_LINK_S)
            la, lb = case.links(a, case.addr(b)), case.links(b, case.addr(a))
            res = [e.get('aqc_resource') for e in la + lb]
            want = bool(up) and [e.get('role') for e in la + lb] == ['caller', 'called'] and (
                all(isinstance(x, int) for x in res) and len(set(res)) == 1 if aqc else res == [None, None])
            ok = case.record(label, want, t0,
                             [said, f"{X}'s links to {Y}: {[(e.get('role'), e.get('aqc_resource')) for e in la]}",
                              f"{Y}'s links to {X}: {[(e.get('role'), e.get('aqc_resource')) for e in lb]}",
                              f"{Y}'s last outcomes: {[(e.get('role'), e.get('result'), e.get('why')) for e in (case.status(b).get('ale') or {}).get('last', [])[:3]]}"])
            t0 = time.time()
            said = case.release(a, claim)
            back = case.wait_for(lambda: all(case.at_rest(x, rest[x.k]) for x in (a, b)), AQC_END_S)
            released = case.record(f"{X} releases the {kind} link: neither end holds it, each radio at rest", back, t0,
                                   [said] + [case.rest_text(x, rest[x.k]) for x in (a, b)])
            mode_table.phase(mode, a.k, case.steps[start:])
            if not released or not ok:
                return
    except (OSError, ValueError, KeyError, TypeError) as e:
        case.record('the AQC case', False, time.time(), [f'{type(e).__name__}: {e}'])
    finally:
        case.end()


def run_follow_on_case(summary, rundir, stand, env, caller, called, calling, traffic, out=print):
    """The follow-on case (above), caller calling called."""
    x, y = caller, called
    X, Y = x.k.upper(), y.k.upper()
    head = 'the radio head' if y.head else 'gale-key'
    case = _AqcCase(summary, f'{T1_AQC_STAND}: follow-on channel (#154), {X} calls {Y} ({head} called)', out, stand)

    def configure():
        t0 = time.time()
        for z in (x, y):
            if not z.aqc:
                try:
                    z.set_aqc(True)
                except case.rt.StandError as e:
                    case.record(f'{z.k.upper()} works the service with AQC', False, t0, [str(e)])
                    return False
        return True

    def prepare():
        t0 = time.time()
        # The core sends only to a station in its BOOK under a service (the Send form: "pick its service under To
        # first"), and the follow-on exchange's message is the page's own send: each station books the other.
        booked = [(z.k.upper(), case.rt.api_call(z.s['api'], {'cmd': 'book_put', 'name': case.addr(w), 'call': case.addr(w),
                                                              'kind': 'station', 'service': case.service}))
                  for z, w in ((x, y), (y, x))]
        if not case.record("each station books the other under the service (book_put)", all(r.get('ok') for _, r in booked), t0,
                           [f"{k}: {'booked' if r.get('ok') else r.get('error') or 'core refused'}" for k, r in booked]):
            return
        go = os.path.join(rundir, f'follow-on-go-{x.k}')
        box = {}
        pw_env = dict(env, GALE_RT_OUT=os.path.join(rundir, f'follow-on-{x.k}'), GALE_RT_ALE_GO=go,
                      GALE_A=x.call, GALE_A_ADDR=case.addr(x), GALE_A_URL=f'http://127.0.0.1:{x.s["web"]}',
                      GALE_A_API=str(x.s['api']), GALE_B=y.call, GALE_B_ADDR=case.addr(y),
                      GALE_B_URL=f'http://127.0.0.1:{y.s["web"]}', GALE_B_API=str(y.s['api']))
        sender = threading.Thread(target=lambda: box.update(pw=_check(
            f'playwright AQC stand: {X} sends to {Y} on the follow-on channel',
            ['npx', 'playwright', 'test', '-c', 'playwright.roundtrip.config.ts', '--grep', ALE_SEND_TEST,
             '--timeout', str(STAND_PW_TIMEOUT_MS)], GALE_WEB, rundir, env=pw_env,
            timeout=STAND_PW_TIMEOUT_MS // 1000 + 120)), daemon=True)
        sender.start()
        logs = {z.k: (z.p('priv', 'gale-rx.log'), _log_len(z.p('priv', 'gale-rx.log'))) for z in (x, y)}

        def send(t0):
            with open(go, 'w') as f:
                f.write(f'{time.time()}\n')
            sender.join(STAND_PW_TIMEOUT_MS / 1000 + 180)
            t1 = time.time()
            pw = box.get('pw') or {'result': 'fail', 'seconds': 0, 'evidence': ['did not end']}
            air = {z.k: case.air(z, traffic, t0, t1) for z in (x, y)}
            how = {k: sorted({e.get('event') for e in _log_events(path, n)
                              if e.get('event') in ('send-rides-link', 'arq-submitted')}) for k, (path, n) in logs.items()}
            return pw['result'] == 'pass', air, [f"playwright: {pw['result']} ({(pw.get('evidence') or [''])[-1]})",
                                                f"controller events: {how}"], None
        return send

    follow_on_direction(case, x, y, calling, traffic, head, prepare, configure=configure)


def follow_on_reply_miss(window, caller, called, claim, moving, end):
    """Only a caller timeout can establish a missing reply. Exclude earlier handshake keys and late replies."""
    rows = [e for e in caller.get('last', []) if e.get('claim') == claim and e.get('role') == 'caller']
    failed = next((e for e in rows if e.get('result') == 'failed'), {})
    deadline = utc_seconds(failed.get('at'))
    if deadline is None or not window.t0 <= deadline <= end:
        return None
    why = failed.get('why') or ''
    if moving and why == 'follow-on channel offer failed: no reply':
        # A later verification offer on the traffic channel cannot use the first offer's reply.
        start = next((utc_seconds(e.get('at')) for e in rows if e.get('result') == 'moving'
                      and e.get('channel') == failed.get('channel')), None)
        if start is None or start < window.t0:
            return None
        frame = 'channel-reply'
    elif not moving and re.fullmatch(r'no response \([1-9]\d* calls?\)', why):
        start, frame = window.t0, 'responding'
    else:
        return None
    for e in called.get('last', []):
        if (e.get('role') == 'called' and e.get('result') in ('failed', 'refused')
                and start <= (utc_seconds(e.get('at')) or 0) <= end
                and e.get('why') not in ('no acknowledgment', 'follow-on channel exchange timed out')):
            return None
    keys = [e for e in called.get('key_leads', []) if e.get('what') == frame
            and type(e.get('ptt_on')) in (int, float) and start <= e['ptt_on'] < deadline]
    if not keys:
        return None
    return window.judge(f'follow-on: {len(keys)} keyed ALE {frame} burst(s) without a reply at the caller',
                        expected=len(keys), kind='ale', t1=deadline)


def follow_on_direction(case, x, y, calling, traffic, head, prepare, watch=None, configure=None):
    """Appendix A §A.5.8.3.2.2. The stand and station leg supply their own sender and burst evidence."""
    X, Y = x.k.upper(), y.k.upper()
    claim = start = None
    miss = None
    try:
        t0 = time.time()
        if configure and not configure():
            return
        rest = {z.k: case.radio(z).get('radioChannel') for z in (x, y)}
        oks = [case.grant_ale(y), case.grant_follow_on(y)]
        if not case.record(f"{Y}'s ALE ANSWER and follow-on reply grants, each by the operator's y", all(o for o, _ in oks), t0,
                           [s for _, s in oks]):
            return
        if not case.record(f'both rest on the calling channel {calling} before the call', all(case.at_rest(z, calling) for z in (x, y)),
                           t0, [f'{k.upper()} on {v}' for k, v in sorted(rest.items())]):
            return
        send = prepare()
        if send is None:
            return
        # 2. the call with follow_on data; the move; both links name the traffic channel
        t0 = time.time()
        role = case.rt.FOLLOW_ON_ROLE
        window = watch(x.k, y.k).begin() if watch else None
        reply = watch(y.k, x.k).begin() if watch else None
        label = f"{X} calls {Y} with follow_on {role}: both links move to {traffic}"
        start = len(case.steps)
        claim, said = case.call(x, case.addr(y), follow_on=role)
        if claim is None:
            case.record(label, False, t0, [said])
            return
        seen_moving = seen_link = False

        def moved():
            nonlocal seen_moving, seen_link
            last = (case.status(x).get('ale') or {}).get('last') or []
            if any(e.get('claim') == claim and e.get('result') == 'moving' and e.get('channel') == calling for e in last):
                seen_moving = True
            lx, ly = case.links(x, case.addr(y)), case.links(y, case.addr(x))
            seen_link |= bool(lx or ly)
            return (len(lx) == len(ly) == 1 and lx[0].get('claim') == claim
                    and isinstance(lx[0].get('aqc_resource'), int) and lx[0]['aqc_resource'] == ly[0].get('aqc_resource')
                    and all(e.get('channel') == traffic and e.get('service') == case.service for e in lx + ly))
        up = case.wait_for(moved, FOLLOW_ON_S)
        end = time.time()
        lx, ly = case.links(x, case.addr(y)), case.links(y, case.addr(x))
        last = lambda z: [(e.get('role'), e.get('result'), e.get('why')) for e in (case.status(z).get('ale') or {}).get('last', [])[:4]]
        if window and not (seen_link or lx or ly):
            if not seen_moving:
                miss = window.judge('the follow-on call did not link', kind='ale')
            if not miss:
                miss = follow_on_reply_miss(reply, case.status(x).get('ale') or {}, case.status(y).get('ale') or {},
                                            claim, seen_moving, end)
            if miss:
                case.out(miss)
                back = case.wait_for(lambda: all(case.at_rest(z, calling) for z in (x, y)), AQC_END_S)
                case.record(label + ' (link quality, both back at rest)', back, t0, [miss])
                if back:
                    claim = None
                return
        if not case.record(label, up and seen_moving, t0,
                           [said, f"{X}'s links: {[(e.get('role'), e.get('channel')) for e in lx]}",
                            f"{Y}'s links: {[(e.get('role'), e.get('channel')) for e in ly]}",
                            f"{X} went through moving: {bool(seen_moving)}",
                            f"{X}'s last outcomes: {last(x)}", f"{Y}'s last outcomes: {last(y)}"]):
            return
        # 3. both radios on the traffic channel, the called station's by name
        for z, who in ((y, f'the called station {Y} ({head})'), (x, f'the caller {X}')):
            t0 = time.time()
            r = case.radio(z)
            dial = case.dial_on(z, traffic)
            if not case.record(f"{who}: controller and dial on the follow-on channel {traffic}",
                               r.get('radioChannel') == traffic and r.get('service') == case.service and dial,
                               t0, [f"controller: radio on {r.get('radioChannel')} in {r.get('service')}",
                                    f"dial on {traffic}: {dial}"]):
                return
        # 4. The message and receipt must both ride the moved link. Wrong-channel evidence always fails.
        t0 = time.time()
        delivered, air, evidence, miss = send(t0)
        correct = all(not other and not lost for on, other, lost in air.values()) and air[x.k][0] > 0
        label = f"{X}'s message to {Y} and {Y}'s receipt, every burst on {traffic}"
        if miss and correct:
            case.out(miss)
            label += ' (link quality)'
        case.record(label, correct and (miss or (delivered and air[y.k][0] > 0)), t0,
                    evidence + [f"{k.upper()}: {on} burst(s) on {traffic}, {other} on another channel, {lost} unverified"
                                for k, (on, other, lost) in sorted(air.items())])
        mode_table.phase('600S', x.k, case.steps[-1:], miss=miss, channels=(calling, traffic))
        # 5. the release: both at rest on the channel each rested on
        t0 = time.time()
        said = case.release(x, claim)
        back = case.wait_for(lambda: all(case.at_rest(z, calling) for z in (x, y)), AQC_END_S)
        if back:
            claim = None
        case.record(f"{X} releases the link: neither holds a link or a claim, each radio back on {calling}", back, t0,
                    [said] + [case.rest_text(z, calling) for z in (x, y)])
    except (OSError, ValueError, KeyError, TypeError) as e:
        case.record('the follow-on case', False, time.time(), [f'{type(e).__name__}: {e}'])
    finally:
        if claim:
            try:
                case.release(x, claim)
                case.wait_for(lambda: not case.status(x).get('linked') and not case.status(y).get('linked'), AQC_END_S)
            except (OSError, ValueError, KeyError, TypeError):
                pass
        case.end()
        if start is not None:
            mode_table.phase('ale_follow_on', x.k, case.steps[start:], miss=miss, channels=(calling, traffic))


def t1_case(options):
    """Validate the CLI and programmatic T1 switches before taking the slot."""
    names = ('payload_modes', 'standing_routing', 'emcon', 'frontend', 'idle_cpu', 'aqc', 'lqa', 'power',
             'wwv_clock', 'groundzero', 'tuner', 'appa_tx', 'wid0_poor', 'channel_gate', 'channel_full', 'pair', 'stand', 'station_tables')
    selected = [name.replace('_', '-') for name in names if options[name]]
    if os.environ.get('GALE_T1_RLSU') == '1':
        selected.append('rlsu')
    if options['station_tables'] and options['skip_station_tables']:
        raise WalkError('--station-tables conflicts with --skip-station-tables')
    if len(selected) > 1:
        raise WalkError('choose one T1 case: ' + ', '.join(selected))
    if selected and not options['pair'] and options['use_running']:
        raise WalkError('the selected T1 case requires its own controller stand')
    return selected[0] if selected else None


def run_t1(core_bin=None, services_from=None, use_running=False, build=True, summary_dir=None, out=print,
           modem_bin=None, payload_modes=False, standing_routing=False, emcon=False, idle_cpu=False, aqc=False, lqa=False,
           frontend=False, power=False, wwv_clock=False, groundzero=False, tuner=False, appa_tx=False, wid0_poor=False,
           channel_gate=False, channel_full=False,
           pair=False, stand=False, station_tables=False, skip_station_tables=False, guard_core=False):
    """T1: the round trip on a real core --loopback-pair (screens read, sends by the line API), then on
    the controller stand (screens send and receipt), then the reply-windows stand (the live ALE and 5066
    reply windows, both ways), then the payload-mode case on its own self-receive stand. First every input is given, kept or made (tools/t1_inputs.py). With
    --use-running the two stands cannot run; the reply-windows stand is then a failed step, so T1 never passes
    without it. Then the AQC stand (run_aqc_phase; --aqc: it alone), and the power primitive step (run_power_phase; --power: it alone, with no core and no inputs), and the tuner primitive step (run_tuner_phase; --tuner: it alone). Then the WWV clock phase (run_wwv_clock_phase; --wwv-clock: it alone). 0 pass, 1 fail, 2 bad arguments or an input that cannot be made (all of them named at once),
    3 driver or interrupted. SIGINT and SIGTERM stop whatever it started before it returns.
    The phases the full T1 runs in series each run alone too (tools/harness.py names them as targets): --appa-tx and
    --wid0-poor on the modem programs only; --pair the round trip on the loopback pair; --stand the controller stand.
    The reply-windows stand is no flag: it runs in the full T1 (and alone with the RLSU case, GALE_T1_RLSU=1)."""
    rlsu = os.environ.get('GALE_T1_RLSU') == '1'
    case = t1_case(locals())
    modem_only = appa_tx or wid0_poor or channel_gate or channel_full
    try:
        preflight.t1(case, core_bin, services_from, modem_bin, use_running, build)
    except preflight.Refusal as exc:
        out(str(exc))
        return 2
    summary_dir = summary_dir or os.path.join(REPO, 'local', 'test-results', 'T1')
    summary = _tier_summary('T1', 'T1 standing routing' if standing_routing else 'T1 EMCON revokes every grant' if emcon
                            else 'T1 radio front end' if frontend
                            else 'T1 idle CPU notice' if idle_cpu else 'T1 AQC stand' if aqc
                            else 'T1 ALE LQA' if lqa
                            else 'T1 power primitive' if power else 'T1 tuner primitive' if tuner else 'T1 WWV clock' if wwv_clock else 'T1 Ground Zero' if groundzero
                            else 'T1 Appendix A transmit loopback' if appa_tx else 'T1 110D WID 0 on ITU Poor' if wid0_poor
                            else 'T1 110D channel measurement' if channel_gate or channel_full
                            else 'T1 station service tables' if station_tables
                            else 'T1 round trip on the loopback pair' if pair else 'T1 controller stand' if stand
                            else 'T1 round trip (e2e-roundtrip)')
    if skip_station_tables:
        summary['skip_station_tables'] = True
    if build and not (use_running or skip_station_tables or case):
        summary['tested_commit'] = test_slot.clean_commit(REPO)
    rundir = os.path.join(summary_dir, 'runs', summary['run_id'])
    os.makedirs(rundir, exist_ok=True)
    summary['logs'] = [rundir]
    started = time.time()
    if power:                  # the power primitive needs no core and no stand: its own simulator only
        run_power_phase(summary, rundir, out)
        return _tier_end(summary, summary_dir, started, out)
    if tuner:                  # the tuner primitive needs no core and no stand: its own simulator only
        run_tuner_phase(summary, rundir, out)
        return _tier_end(summary, summary_dir, started, out)
    # Every input, given, kept or made, before anything runs; all that cannot be had, in one refusal.
    import t1_inputs
    try:
        got = t1_inputs.resolve(core_bin, services_from, modem_bin, use_running, logdir=rundir, out=out,
                                modem_only=modem_only, core_only=station_tables,
                                ops=t1_inputs.Ops(out, guard_core=True) if guard_core else None)
    except t1_inputs.InputsMissing as e:
        raise WalkError(f'{e}\n  logs: {rundir}') from None
    core_bin, services_from, modem_bin = got['core_bin'], got['services_from'], got['modem_bin']
    pw_env = got['env']
    if mode_table.active and got['core_commit'] and not mode_table.active.core:
        mode_table.active.core = got['core_commit']
    if got['core_commit']:
        summary['versions']['commits']['core'] = got['core_commit'][:9]
    summary['phases'].append({'name': 'inputs', 'result': 'pass', 'seconds': round(time.time() - started, 1),
                              'steps': [_step_rec(f'{x["label"]}: {x["how"]}', True, x['seconds'], []) for x in got['steps']]})
    if not (use_running or modem_only or station_tables):
        service = pair_service(services_from)
    if station_tables:         # the core alone: each station's installed tables through its loader (#229)
        run_station_tables_phase(summary, rundir, core_bin, out)
        return _tier_end(summary, summary_dir, started, out)
    if modem_only:   # the modem programs alone: no build, no stand, no ports
        with interrupts_raise():
            try:
                if channel_gate or channel_full:
                    run_channel_phase(summary, rundir, modem_bin, out, full=channel_full)
                else:
                    (run_appa_tx_phase if appa_tx else run_m110d_wid0_phase)(summary, rundir, modem_bin, out)
            except _Interrupted as e:
                summary['first_failure'] = summary['first_failure'] or {
                    'phase': 'T1', 'walk': None, 'step': None, 'reason': f'interrupted ({e})', 'last_event': None}
                _tier_end(summary, summary_dir, started, out)
                return 3
        return _tier_end(summary, summary_dir, started, out)
    interrupted = None
    with interrupts_raise(), contextlib.ExitStack() as hold:
        try:
            if not (standing_routing or emcon or frontend or idle_cpu or aqc or lqa or wwv_clock or groundzero
                    or pair or stand):
                run_appa_tx_phase(summary, rundir, modem_bin, out)
                run_m110d_wid0_phase(summary, rundir, modem_bin, out)
                if modem_bin:
                    run_channel_phase(summary, rundir, modem_bin, out)
                run_power_phase(summary, rundir, out)
                run_tuner_phase(summary, rundir, out)
                if not use_running and not skip_station_tables:
                    run_station_tables_phase(summary, rundir, core_bin, out)
            if build:
                st = _check('build: npm run build (the dist the pair serves)', ['npm', 'run', 'build'], GALE_WEB, rundir)
                summary['phases'].append({'name': 'build', 'result': st['result'], 'seconds': st['seconds'], 'steps': [st]})
                if st['result'] == 'fail':
                    summary['first_failure'] = {'phase': 'build', 'walk': None, 'step': st['label'],
                                                'reason': 'the build failed', 'last_event': st['evidence'][-1]}
                    return _tier_end(summary, summary_dir, started, out)
            hold.enter_context(t1_ports_lock(out))     # the stand, not the build: builds run in parallel
            test_slot.stop_dead_rt_units(out)
            if idle_cpu:
                run_idle_cpu_phase(summary, rundir, core_bin, modem_bin, pw_env)
                return _tier_end(summary, summary_dir, started, out)
            if rlsu:
                run_stand_phase(summary, rundir, core_bin, modem_bin, out,
                                dict(pw_env, GALE_T1_RLSU='1'), reply_windows=True)
                return _tier_end(summary, summary_dir, started, out)
            if payload_modes:
                run_payload_mode_phase(summary, rundir, core_bin, modem_bin, out, pw_env)
                return _tier_end(summary, summary_dir, started, out)
            if standing_routing:
                run_stand_phase(summary, rundir, core_bin, modem_bin, out, pw_env,
                                reply_windows=True, standing_only=True)
                return _tier_end(summary, summary_dir, started, out)
            if emcon:
                run_stand_phase(summary, rundir, core_bin, modem_bin, out, pw_env, emcon_only=True)
                return _tier_end(summary, summary_dir, started, out)
            if frontend:
                run_stand_phase(summary, rundir, core_bin, modem_bin, out, pw_env, frontend_only=True)
                return _tier_end(summary, summary_dir, started, out)
            if aqc:
                run_aqc_phase(summary, rundir, core_bin, modem_bin, out, pw_env)
            if lqa:
                run_stand_phase(summary, rundir, core_bin, modem_bin, out, pw_env, lqa_only=True)
                return _tier_end(summary, summary_dir, started, out)
            if wwv_clock:
                run_wwv_clock_phase(summary, rundir, core_bin, modem_bin, out, pw_env)
                return _tier_end(summary, summary_dir, started, out)
            if groundzero:
                run_groundzero_phase(summary, rundir, core_bin, modem_bin, out)
                return _tier_end(summary, summary_dir, started, out)
            if stand:          # the controller stand alone (its round trip, ALE, ARQ and LQA cases)
                run_stand_phase(summary, rundir, core_bin, modem_bin, out, pw_env)
                return _tier_end(summary, summary_dir, started, out)
            proc, scratch = None, None
            try:
                if not use_running:
                    proc, scratch = start_pair(core_bin, services_from, rundir, service)
                    out(f'loopback pair up: web {RT_PORTS["a_web"]}/{RT_PORTS["b_web"]}, api {RT_PORTS["a_api"]}/{RT_PORTS["b_api"]}')
                rt_out = os.path.join(rundir, 'roundtrip')
                env = dict(os.environ, **pw_env, GALE_RT_OUT=rt_out, GALE_RT_JSON=os.path.join(rundir, 'report.json'),
                           GALE_A=RT_A, GALE_B=RT_B, GALE_A_URL=f'http://127.0.0.1:{RT_PORTS["a_web"]}',
                           GALE_B_URL=f'http://127.0.0.1:{RT_PORTS["b_web"]}', GALE_A_API=str(RT_PORTS['a_api']),
                           GALE_B_API=str(RT_PORTS['b_api']))
                if not use_running:
                    env['GALE_RT_SERVICE'] = service       # the round trip sends in the service the pair works
                for k in ('GALE_A_RELAY', 'GALE_B_RELAY'):   # the T3 test keys radios: never from t1, even if inherited
                    env.pop(k, None)
                pw = _check('playwright: e2e-roundtrip', ['npx', 'playwright', 'test', '-c', 'playwright.roundtrip.config.ts'],
                            GALE_WEB, rundir, env=env)
                _fold_roundtrip(summary, rt_out, ('playwright', 'relay', 'made-to-fail'), pw)
            finally:
                _stop(proc, group=True)
                if scratch:
                    shutil.rmtree(scratch, ignore_errors=True)
            if pair:           # the loopback pair's round trip alone
                return _tier_end(summary, summary_dir, started, out)
            if use_running:
                skip = _step_rec('not run: --use-running drives cores started elsewhere', True, 0, [])
                skip['result'] = 'skip'
                summary['phases'].append({'name': 'controller stand', 'result': 'skip', 'seconds': 0, 'steps': [skip]})
                run_reply_windows_not_run(summary, '--use-running drives cores started elsewhere, and the reply '
                                                   'windows need T1\'s own stand')
                skip = _step_rec('not run: --use-running drives cores started elsewhere', True, 0, [])
                skip['result'] = 'skip'
                summary['phases'].append({'name': 'T1 payload modes', 'result': 'skip', 'seconds': 0, 'steps': [skip]})
            else:
                run_stand_phase(summary, rundir, core_bin, modem_bin, out, pw_env)
                run_stand_phase(summary, rundir, core_bin, modem_bin, out, pw_env, reply_windows=True)
                run_aqc_phase(summary, rundir, core_bin, modem_bin, out, pw_env)
                run_groundzero_phase(summary, rundir, core_bin, modem_bin, out)
                run_payload_mode_phase(summary, rundir, core_bin, modem_bin, out, pw_env)
                run_wwv_clock_phase(summary, rundir, core_bin, modem_bin, out, pw_env)
        except _Interrupted as e:
            interrupted = str(e)
            summary['first_failure'] = summary['first_failure'] or {'phase': 'T1', 'walk': None, 'step': None,
                                                                    'reason': f'interrupted ({interrupted})', 'last_event': None}
    rc = _tier_end(summary, summary_dir, started, out)
    return 3 if interrupted else rc


# ---- T2 and T3: Gangleri and Har ---------------------------------------------------------------------
# T2 verifies deployment and recovers front-end drift and missing ALE grants.
# T3 runs the shared preflight, then SETUP: the read-only dummy-load check on
# each station, both kiosks home, and station A set to work the run's service alone, so its transmitter parks
# on that service's send channel (stage 3 item 14), with the park checked. Then the round trip's T3 test
# (roundtrip.spec.ts) both ways, A to B then B to A, on both kiosks through their relays, sent from the
# screens: it keys both radios into their dummy loads, so it runs only as gale-roundtrip.service.
# RESTORE always runs once T3 is past its refusals, through a failure, SIGINT and SIGTERM: both kiosks are
# brought home with go_home's three keys, and both stations' services are read and recorded. SETUP's services
# edit is not put back: the station setup stays as the run leaves it (ROADMAP 4.1 rule 12).
# A second signal during RESTORE stops it, and the summary names it.
# The values come from the environment as GALE_RT_<NAME> (the unit's root env file) or from --set.

RT_PAIR = ('gangleri', 'har')                 # A, B: Gangleri sends, Har answers with the receipt
RT_NEEDS = ('GANGLERI_ADDR', 'HAR_ADDR')       # the values the preflight's own checks name
T3_TEST = 'T3: both kiosks through their relays'   # roundtrip.spec.ts: the one test t3 runs (--grep)
T3_PW_TIMEOUT_MS = 45 * 60 * 1000              # one test's cap: under the unit's TimeoutStartSec=1h
STATE_DIR = '/var/lib/gale-roundtrip'          # the unit's StateDirectory; the core reads preflight.* and last.*


def rt_values(variables=None):
    """The run's values: GALE_RT_<NAME> from the environment, then --set."""
    v = {k[len(SUITE_ENV_PREFIX):]: x for k, x in os.environ.items() if k.startswith(SUITE_ENV_PREFIX) and x}
    v.update(variables or {})
    return v


class _NoService(Exception):
    """No one service for the run: refused before the first check (exit 2)."""


def rt_service(ios, v, stations=RT_PAIR):
    """The run's service: GALE_RT_SERVICE (the env file), or else the one service every station run's core
    lists (services_list: their tables) as worked and able to send. None, or more than one: _NoService.
    Read, never named: a service's name and rules are its table's (ROADMAP section 4, "Services, not
    worlds")."""
    if v.get('SERVICE'):
        return v['SERVICE']
    each = []
    for st in stations:
        r = ios[st].api({'cmd': 'services_list'})
        if not r.get('ok'):
            raise DriverError(f'{st}: services_list did not answer ok ({mask(str(r.get("error")))})')
        each.append({x['service'] for x in r.get('services') or []
                     if isinstance(x, dict) and x.get('service') and x.get('worked') is True and x.get('transmit') is True})
    both = sorted(set.intersection(*each))
    if len(both) != 1:
        raise _NoService(f'refused before the first check: {len(both)} services are worked and send on '
                         f'{"both stations" if len(stations) > 1 else stations[0]} '
                         f'({", ".join(both) or "none"}); name the run\'s with {SUITE_ENV_PREFIX}SERVICE in the env file')
    return both[0]


def preflight_checks(v, service, t2=False, stations=RT_PAIR):
    """The named checks, in the stage 3 round trip's preflight order: (station, check, arg); only
    those of the stations named (T2 after a single-station --fresh checks that station alone)."""
    return [c for c in _all_checks(v, service, t2) if c[0] in stations]


def _all_checks(v, service, t2):
    if t2:
        import deploy_station as ds
        try:
            terminal = ds.setting(ds.station_config(REPO), 'store').split(':')[0]
        except ds.MapError as ex:
            raise DriverError(str(ex)) from ex
    return [('gangleri', 'manifest', ''), ('har', 'manifest', ''),
            ('gangleri', 'kiosk', ''), ('har', 'kiosk', ''),
            ('gangleri', 'core', ''), ('har', 'core', ''),
            ('gangleri', 'sis', service), ('har', 'sis', service),
            ('gangleri', 'live110a', ''), ('har', 'live110a', ''),
            ('gangleri', 'tables', ''), ('har', 'tables', ''),
            ('gangleri', 'identity', f'{v["GANGLERI_ADDR"]} {service}'), ('har', 'identity', f'{v["HAR_ADDR"]} {service}'),
            ('gangleri', 'book', f'{v["HAR_ADDR"]} {service}'), ('har', 'book', f'{v["GANGLERI_ADDR"]} {service}'),
            ('gangleri', 'plan', ''), ('har', 'plan', ''),
            ('gangleri', 'ptt', ''), ('har', 'ptt', ''),
            ('gangleri', 'audio', ''), ('har', 'audio', ''),
            ('har', 'park', service)] + \
        ([('gangleri', 'dummy', ''), ('har', 'dummy', ''),  # T3 reads it in SETUP: refused, exit 2
          ('gangleri', 'timesync', ''), ('har', 'timesync', ''),
          ('gangleri', 'arqdrop', ''), ('har', 'arqdrop', ''),
          ('gangleri', 'voice-decoders', ''), ('har', 'voice-decoders', ''),
          ('gangleri', 'frontend', ''), ('har', 'frontend', ''),  # restart before checking grants: gale-rx loses them
          ('gangleri', 'ale', ''), ('har', 'ale', ''),
          (terminal, 'store', ''), (terminal, 'recorded', ''),
          (terminal, 'munin-decode', '')] if t2 else [])  # the 5066 test drop is off  # the station's time from the Pi


class KioskHome:
    """go_home's driver on a station's kiosk, through its relay: peek and text read the screen
    (Runtime.evaluate), keys press one key (Input.dispatchKeyEvent). Nothing else is sent."""

    def __init__(self, cdp):
        self.cdp = cdp

    def text(self):
        return self.cdp.eval(TEXT_JS.replace('__SCOPE__', json.dumps('body'))) or ''

    def do(self, req):
        op = req['op']
        if op == 'peek':
            return {'text': self.text()}
        if op == 'text':
            end, prev = time.time() + req.get('wait', 3), self.text()
            since = time.time()
            while time.time() < end:
                time.sleep(0.15)
                cur = self.text()
                if cur != prev:
                    prev, since = cur, time.time()
                elif time.time() - since >= 0.6:
                    break
            return {'text': prev}
        if op == 'keys':
            for tok in req['keys']:
                for ev in key_events(tok):
                    self.cdp.call('Input.dispatchKeyEvent', ev)
                time.sleep(0.08)
            return {}
        raise ValueError(op)


KIOSK_LINK_JS = '''(() => { const f = document.querySelector('[data-testid="frame"]'); return f ? f.getAttribute("data-link") : null; })()'''
KIOSK_READY_S = 25


def kiosk_ready(cdp, timeout=KIOSK_READY_S):
    """Wait for the kiosk page to show its core linked (the frame's data-link "up"), as a walk on the
    kiosk did before its first key; a page that is not linked is a DriverError, and no key is pressed."""
    end, link = time.time() + timeout, None
    while time.time() < end:
        try:
            link = cdp.eval(KIOSK_LINK_JS)
        except (RuntimeError, TimeoutError):
            link = None
        if link == 'up':
            return
        time.sleep(0.25)
    raise DriverError(f'the kiosk page is not linked to the core (link {link})')


def on_kiosk(io, fn):
    """fn(driver) on a station's kiosk, through its relay, once the page shows its core linked; the
    relay is let go again whatever happens (it serves one walk at a time), and the next walk does not race
    this one's going: close waits for the relay to let it go, and kiosk_connect tries a walk turned away again."""
    io.open()
    c = kiosk_connect(io.kiosk)
    try:
        kiosk_ready(c)
        return fn(KioskHome(c))
    except Exception as e:
        if c.session:
            keep_screen(e, KioskHome(c))
        raise
    finally:
        c.close()


def kiosk_home(io, out=print):
    """Bring a station's kiosk home (go_home), through its relay, and let the relay go again."""
    keys = on_kiosk(io, go_home)
    out(mask(f'     {io.station} home: pressed {" ".join(keys) or "nothing"}'))
    return keys


# ---- T3's SETUP and RESTORE on station A: the services it works, set as the operator does ------------
# The stage 3 suite's SETUP (tools/walks/stage3-services-*.walk at 8e50bab) set station A's services worked to the
# run's service alone, so its transmitter parks on that service's send channel (stage 3 item 14: the park
# holds until ALE, stage 4); its RESTORE (stage3-services-restore.walk) put back what SETUP read, and read it
# back. Both went from MAIN, Operate: F8 (Station setup), F10 (MAIN), x (SETTINGS), s (the services editor),
# Home and Space on each row to change, Ctrl+Enter, the question (act.set.ask) naming what turns off or on, a y
# after the question's arming time, then F10 and F8 back to MAIN, Operate. Nothing here names a service: the
# rows are the core's services_list, each found on the screen by its row's data-id, the service.
EDITOR_PICKED = 'services-col.picked'                     # Services.tsx: the editor's Picked column head
SET_ASKS = ('act.set.ask', {})                            # settings/acts.ts askServices: the question
TURNED = {'off': 'act.svc.turned-off', 'on': 'act.svc.turned-on'}  # askServices: its lines, {names}
PICKED, NOT_PICKED = 'service-pick.work', 'service-pick.off'       # Services.tsx: the Picked cell's entries
ARM_S = 0.6                                               # past confirm/protected.ts ARM_MS: a y sooner is dropped


def service_rows(io):
    """[(service, the name its row shows, worked)] in the core's order (services_list, read only)."""
    r = io.api({'cmd': 'services_list'})
    if not r.get('ok'):
        raise DriverError(f'{io.station}: services_list did not answer ok ({mask(str(r.get("error")))})')
    return [(x['service'], x.get('display_name') or x['service'], x.get('worked') is True)
            for x in r.get('services') or [] if isinstance(x, dict) and x.get('service')]


def selected_lines(text):
    """The selected rows TEXT_JS lists under [selected], each '  <its text, spaces collapsed>'."""
    lines = text.split('\n')
    if '[selected]' not in lines:
        return []
    out = []
    for x in lines[lines.index('[selected]') + 1:]:
        if not x.startswith('  '):
            break
        out.append(x)
    return out


def _wait_screen(drv, ok, cap_s, what):
    end = time.time() + cap_s
    while True:
        text = drv.do({'op': 'text', 'wait': 1})['text']
        if ok(text):
            return text
        if time.time() > end:
            sid, layer = kiosk_state(text)
            raise DriverError(mask(f'{what}: not within {cap_s} s; the screen shows {sid or "no screen id"} ({layer})'))


def editor_open(text):
    """The services editor is open: its Picked column head (services-col.picked) is on the screen."""
    return find_shown(text, EDITOR_PICKED, tid='msg-list-head')[0] is not None


def service_picked(text, service):
    """The Picked cell of the selected services row whose data-id is `service`: PICKED, NOT_PICKED, '' when it
    shows neither, or None when that row is not the selected one."""
    cells = [e for e in tagged(text, 'service-pick') if e['sel'] and e['rid'] == service]
    if not cells:
        return None
    return next((tag for tag in (PICKED, NOT_PICKED) if shows(cells[0], tag) is not None), '')


def _row_is(service, picked):
    return lambda t: service_picked(t, service) == picked if picked else service_picked(t, service) is not None


def told_names(text, which):
    """The names the open question's line TURNED[which] names, as its {names} slot lists them; [] when no line says."""
    for e in question_lines(text):
        got = shows(e, TURNED[which])
        if got:
            return [x for x in got['names'].split(', ') if x]
    return []


def pick_services(io, drv, want, only_off=False):
    """Set the services station io works to the set want, from its kiosk (drv on MAIN, Operate), as the
    stage 3 suite's walks did; then read the setting back. The keys pressed; none when it reads want
    already. only_off (SETUP): a service it would have to turn on is a failure, and nothing is pressed."""
    rows = service_rows(io)
    now = {s for s, _n, w in rows if w}
    if now == set(want):
        return []
    flips = [(s, n) for s, n, w in rows if (s in want) != w]
    off = [n for s, n in flips if s in now]
    on = [n for s, n in flips if s not in now]
    if only_off and on:
        raise DriverError(mask(f'{io.station} does not work {", ".join(on)}: SETUP only turns services off'))
    missing = set(want) - {s for s, _n, _w in rows}
    if missing:
        raise DriverError(mask(f'{io.station}: the core lists no service {", ".join(sorted(missing))}'))
    keys = []

    def press(k):
        drv.do({'op': 'keys', 'keys': [k]})
        keys.append(k)
    # As the walks began (wait 20 /^MAIN$/): from MAIN, Operate, or nothing is pressed.
    _wait_screen(drv, on_screen('MAIN', 'Operate'), 20, 'the kiosk on MAIN, Operate')
    for k, ok, what in (('F8', in_layer('Station setup'), 'Station setup'), ('F10', on_screen('MAIN'), 'MAIN'),
                        ('x', on_screen('SETTINGS'), 'SETTINGS'), ('s', editor_open, 'the services editor')):
        press(k)
        _wait_screen(drv, ok, 10, what)
    for s, n in flips:
        was, becomes = (PICKED, NOT_PICKED) if s in now else (NOT_PICKED, PICKED)
        press('Home')
        for _ in range(len(rows)):
            if _row_is(s, '')(drv.do({'op': 'peek'})['text']):
                break
            press('ArrowDown')
        _wait_screen(drv, _row_is(s, was), 5, mask(f'the row {n}, {was}'))
        press('Space')
        _wait_screen(drv, _row_is(s, becomes), 5, mask(f'the row {n}, {becomes}'))
    press('Ctrl+Enter')
    text = _wait_screen(drv, lambda t: question_shows(t, SET_ASKS), 15, f'the question {SET_ASKS[0]}')
    # The y only on the question that names exactly what this changes; anything else: no y, a failure.
    for k, names in (('off', off), ('on', on)):
        got = told_names(text, k)
        if sorted(got) != sorted(names):
            raise DriverError(mask(f'the question turns {k} {", ".join(got) or "nothing"}, not {", ".join(names) or "nothing"}: no y'))
    time.sleep(ARM_S)
    press('y')
    _wait_screen(drv, lambda t: not question_open(t), 15, 'the question to close after y')
    got = set((services_now(io) or '').split())
    if got != set(want):
        raise DriverError(mask(f'{io.station}: the services read back {" ".join(sorted(got))}, not {" ".join(sorted(want))}'))
    for k, ok, what in (('F10', on_screen('MAIN'), 'MAIN'), ('F8', in_layer('Operate'), 'Operate')):
        press(k)
        _wait_screen(drv, ok, 10, what)
    if question_open(drv.do({'op': 'peek'})['text']):
        raise DriverError('a question is still open on the kiosk')
    return keys


def kiosk_pick(io, want, only_off=False, out=print):
    """pick_services on a station's kiosk, through its relay. An edit that fails part way leaves no
    question open: the kiosk is brought home (go_home's Escape, F10, F8) before the failure is raised."""
    def edit(d):
        try:
            return pick_services(io, d, want, only_off)
        except DriverError:
            try:
                go_home(d)
            except (DriverError, RuntimeError, TimeoutError, OSError):
                pass
            raise
    keys = on_kiosk(io, edit)
    out(mask(f'     {io.station} services: pressed {" ".join(keys) or "nothing"}'))
    return keys


def services_now(io):
    """The services the station works, as SETTINGS reads them (settings_list, read only)."""
    r = io.api({'cmd': 'settings_list', 'group': 'Services'})
    rows = r.get('settings') or [] if r.get('ok') else []
    row = next((x for x in rows if x.get('key') == 'services'), None)
    if row is None:
        raise DriverError(f'{io.station}: settings_list has no services row ({mask(str(r.get("error")))})')
    return row.get('value')


# ---- the ALE walks (tools/ale_leg.py, and T1's ALE case on the stand) -------------------------------------------
# Alex, 2026-11-30: "The ALE leg is a walk, the same way --fresh walks SETTINGS > STEPS > DUMMY LOAD: the walk drives
# the gale-web kiosk keys to grant ALE ANSWER in STEPS, place the ALE call from the screen, and read the result
# from the screen text. No direct API or socket calls for the act under test; API reads only where a walk step
# checks what the screen showed." So every act below is a key, every result is read from the screen, by tag (the
# screen block above), and the core is read (never asked to act) only to confirm what a screen showed:
#   SETTINGS (F8, F10, x): its ALE answers line (settings-ale: settings-ale.on or .off), shown only where the ALE
#     ANSWER row applies (parity/Settings.tsx aleOffered);
#   SETTINGS > STEPS (p): the ALE ANSWER row (data-id ale_answer), Enter, the controller's question, its typed
#     answer ALE ANSWER, Enter, then y after the question's arming time (confirm/protected.ts);
#   SETTINGS > BOOK (b): the called station's row, l (the ALE call: one question, then y), and the ALE panel's
#     line for that call (book-ale-call: core/ale.ts callLine), read until it links or fails; r ends it (one
#     question, then y).
# Each walk starts from home and leaves the kiosk home whatever happens (_walk).
ALE_ROW = 'ale_answer'                                           # the STEPS row's data-id: the core's step
DUMMY_ROW = 'dummy_load'
# The core's own words for the ALE ANSWER step, as its station controller words them (gale_rx.py step_prepare): the
# question and the typed answer it asks. Core text, not the sheet's; a language change in gale-web leaves them.
ALE_ANSWER_TYPED = 'ALE ANSWER'                                  # the controller's typed answer
ALE_ANSWER_ASKS = "Answer ALE calls to this station's own address"  # the controller's question
# The ALE ANSWER step's result on the help line (core/steps.ts stepResult; Steps.tsx steps-say.*), by its entry:
# done, not done, or does not apply here. Each names the step by its label ({name} or {label}).
STEP_RESULTS = {'step.done': 'done', 'step.not-done-why': 'not done', 'steps-say.no-ale': 'not done',
                'steps-say.no-service': 'not done', 'steps-say.training': 'not done',
                'steps-say.no-apply': 'does not apply here'}
STEP_STATE_GRANTED, STEP_NOT_HERE, STATE_NEXT = 'step.state-granted', 'step.not-here', 'steps-col.state-next'
# The ALE call's result on the help line (core/ale.ts aleResult; BOOK's refusals), and the end's (Book.tsx askAleEnd).
PLACED_TAGS = ('ale.placed-calling', 'ale.placed-waiting')
NOT_PLACED_TAGS = ('ale.not-placed', 'book-ale-call.no-service', 'book-ale-call.refused-why', 'confirm.ale-not-placed-lost')
ENDED_TAGS = ('book-ale-end.ended', 'book-ale-end.ending')
NOT_ENDED_TAGS = ('book-ale-end.failed',)
# BOOK's line for a call placed here (core/ale.ts callLine), by its entry: the call's state.
CALL_STATES = (('ale.call-linked', 'linked'), ('ale.call-calling', 'calling'), ('ale.call-waiting-why', 'waiting'),
               ('ale.call-waiting', 'waiting'), ('ale.call-failed', 'failed'), ('ale.call-polled', 'polled'),
               ('ale.call-ended-why', 'ended'), ('ale.call-ended', 'ended'))
# BOOK's line for a call to this station (core/ale.ts answerLine), by its entry: what became of it.
ANSWER_RESULTS = (('ale.answer-refused', 'refused'), ('ale.answer-linked', 'linked'), ('ale.answer-failed', 'failed'),
                  ('ale.answer-polled', 'polled'), ('ale.answer-ended-why', 'ended'), ('ale.answer-ended', 'ended'))
# The late terms the controller measured, by the entry that names each on the call line (core/ale.ts measuredTxStart,
# measuredRxPath): the reply's start reads late by each, and the verdict takes off only these (docs/ale-link.md, "The
# reply's start").
MEASURED_TAGS = {'ale.measured-tx-start': 'tx_start', 'ale.measured-rx-path': 'rx_path'}
# This walker's own words for each measured term in what it writes (measured_text); not read from any screen.
MEASURED_WORDS = {'tx_start': "the call's player start-up", 'rx_path': 'the receive path'}
NUM = r'-?\d+(?:\.\d+)?'
# T1's stand: how far A's BOOK value may lie from the stand's air records, once the measured start-up of A's player
# (tx_start: its aplay record's end less gale-key's played_end) is taken off (docs/ale-link.md, "The reply's start",
# "On the T1 stand"). Early: the decoder's half-symbol alignment, the one early term. Late: the air's 10 ms blocks (a
# burst waits for the next), the decoder's 10 ms chunk, and the demodulator's 2 ms coarse step past its 8 ms commit.
STAND_EARLY_MS = 4.0
STAND_LATE_MS = 10.0 + 10.0 + 2.0
ALE_LINE_S = 10   # SETTINGS reads steps when it opens: the ALE answers line within this, or it is not offered
STEPS_ROWS_S = 10  # STEPS reads steps when it opens: its rows within this
ALE_STEP_S = 60    # the step's prepare, its question and its act: each wait's cap (ROADMAP 4.1 rule 5)
ALE_CALL_S = 60    # an ALE call's line in BOOK, from placed to linked or failed (rule 5)
ROW_PRESSES = 64   # ArrowDown presses at most, looking for a row
BOOK_READ_S = 2.5  # BOOK reads ale_calls every 2 s (settings/Book.tsx ALE_POLL_MS): one read past it
# MAIN's ALE link line (screens/main/link.ts linkRows; docs/ale-link.md, "MAIN's link line"): MIL-STD-188-141B Appendix A,
# A.5.5.3.4, the operator alerted on the link at both ends; A.5.5.3.5, its end. JITC's 141B conformance test procedure,
# Subtest 35 (Table C-35.1 steps 5 and 6, references 135 and 136). Each line is its own element: main-ale-up,
# main-ale-calling, main-ale-end, main-ale-none. The new profile keeps the link on the status strip only (st-link, read
# from ale_calls) and MAIN's Call panel shows the last call (main-last-call: the peer, the role, the channel and the end);
# docs/ui-review/PLAN.md, Phase 7, MAIN B. The strip's own link is the controller's view there; in classic it is
# status.link's, so classic's MAIN lines are read as before and the strip is read only beside a last-call line.
MAIN_LINK_TIDS = ('main-ale-up', 'main-ale-calling', 'main-ale-end', 'main-ale-none', 'main-last-call', 'st-link')
# The roles this walker names (main_link_walk's role), each by the entry MAIN's line draws for it (main-ale-role.*).
ROLES = {'this station called': 'main-ale-role.caller', 'it called this station': 'main-ale-role.called'}
MAIN_LINK_S = 15   # MAIN reads ale_calls every 2 s (Main.tsx MAIN_ALE_MS): a change shows within this
MAIN_END_S = 45    # the called end: the caller's TWAS ends it at once, else its own Twa (30 s, ale-link --twa-ms)


class Shown(str):
    """A line the screen shows, as its words, with what was read of it by tag: tid (its testid), tag (the sheet entry
    it shows, or None), what (the entry's meaning here: a call's state, an answer's result, 'link'), slots."""

    def __new__(cls, text, tid='', tag=None, what=None, slots=None):
        s = super().__new__(cls, text)
        s.tid, s.tag, s.what, s.slots = tid, tag, what, dict(slots or {})
        return s


class NoKeyPath(Exception):
    """The kiosk has no key path to an act the walk must take (Alex, 2026-11-30): the walk fails with it."""


class NotApplicable(Exception):
    """The station's kiosk offers no ALE answers, and its core's steps confirms the row does not apply."""


def ale_row(io):
    """The ALE ANSWER row of the core's steps (read only), to confirm what a screen showed; {} when none."""
    r = io.api({'cmd': 'steps'})
    if not r.get('ok'):
        raise DriverError(f'{io.station}: steps did not answer ok ({mask(str(r.get("error") or r.get("reason")))})')
    return (r.get('steps') or {}).get('ale_answer') or {}


def ale_calls_read(io):
    """The core's ale_calls (read only), to confirm what BOOK showed."""
    r = io.api({'cmd': 'ale_calls'})
    if not r.get('ok'):
        raise DriverError(f'{io.station}: ale_calls did not answer ok ({mask(str(r.get("error")))})')
    return r


def link_sources(io):
    """UI review Phase 3, Task 3.1 (E2): the core's three answers to "linked", read back to back, read only:
    status.link (greybeard-ale's scanner link state, from the core's --link-socket), status.linked (the controller's
    list as the core's status carries it, when it does) and ale_calls.linked (the station controller's own view).
    Returns (agree, lines): agree is whether the peers each names are the same set; lines are the evidence."""
    st = io.api({'cmd': 'status'})
    if not st.get('ok'):
        raise DriverError(f'{io.station}: status did not answer ok ({mask(str(st.get("error")))})')
    calls = ale_calls_read(io)
    link = st.get('link')
    link_up = None
    if isinstance(link, dict):
        link_up = sorted(str(x.get('station')) for x in link.get('stations') or [] if x.get('up'))
    top = st.get('linked')
    top_up = sorted(str(x.get('to') or x.get('station') or x) for x in top) if isinstance(top, list) else None
    ale_up = sorted(str(x.get('to')) for x in calls.get('linked') or [])
    lines = [f"status.link: {'null' if link is None else 'reachable ' + str(link.get('reachable')) + ', source ' + repr(link.get('source')) + ', links_reported ' + str(link.get('links_reported')) + ', up ' + str(link_up)}",
             f"status.linked: {'absent' if top is None else top_up}",
             f"ale_calls.linked: {ale_up} (roles {sorted(str(x.get('role')) for x in calls.get('linked') or [])})"]
    agree = link_up == ale_up
    lines.append(f"status.link and ale_calls.linked {'agree' if agree else 'DISAGREE'}")
    return agree, lines


def made_up_key_tape(net, tape, now):
    """A made-up plain key tape (pna-aes, version 1, the core's keys.cpp format_tape) current today: three daily keys
    from 00:00Z today. The secrets are hashes of a fixed phrase: no real key material, the same on every run."""
    def tt(t):
        return time.strftime('%Y%m%d%H%M', time.gmtime(t)) + 'Z'
    day = now - now % 86400
    body = ('PNA KEY TAPE 1\n# Key tape for one net. Handle it like the keys it holds: copy it only to the\n'
            '# stations of this net, and destroy every copy when its last key has ended.\n'
            f'net {net}\ntape {tape}\nmade {tt(now - now % 60)}\nperiod-hours 24\n# COMPLIANCE:CNSA 2.0 COMPLIANT\n')
    for i in range(3):
        ind = f'{tape}{i + 1:02d}'
        secret = hashlib.sha256(f'greybeard-ale T1 made-up key {ind}'.encode()).hexdigest()
        body += f'key {ind} {tt(day + i * 86400)} {tt(day + (i + 1) * 86400)} {secret}\n'
    return body + 'end ' + hashlib.sha256(body.encode()).hexdigest() + '\n'


def key_tape_reads(io, now=None):
    """UI review Phase 3, Task 3.2 (E5): load a made-up tape current today, read rally_status.keys_now and keys_list
    (no key material in either), then wipe the tape. Returns (ok, lines): ok is that the calls answered; whether the
    key came into keys_now is the measurement, never a gate."""
    now = int(now or time.time())
    tape = 'TQZ'
    imp = io.api({'cmd': 'key_import', 'text': made_up_key_tape('T1 MADE-UP NET', tape, now)})
    lines = [f"key_import: ok {imp.get('ok')}, added {imp.get('added')}, already {imp.get('already')}, expired "
             f"{imp.get('expired')}, compliance {imp.get('compliance')!r}" + ('' if imp.get('ok') else f", error {imp.get('error')}")]
    try:
        if not imp.get('ok'):
            return False, lines
        keys = io.api({'cmd': 'keys_list'})
        rally = io.api({'cmd': 'rally_status'})
        if not (keys.get('ok') and rally.get('ok')):
            return False, lines + [f"keys_list ok {keys.get('ok')}, rally_status ok {rally.get('ok')}"]
        for k in keys.get('keys') or []:
            lines.append(f"keys_list: {k.get('indicator')} net {k.get('net')!r} state {k.get('state')!r} from/until "
                         f"{k.get('from')}/{k.get('until')} usable {k.get('usable')}")
        now_ind = [k.get('indicator') for k in rally.get('keys_now') or []]
        lines.append(f"rally_status.keys_now: {now_ind} (at {time.strftime('%Y-%m-%d %H:%MZ', time.gmtime(now))}; the made-up "
                     f"tape's key for today is {tape}01)")
        lines.append(f"{tape}01 {'is' if tape + '01' in now_ind else 'is NOT'} in keys_now")
        return True, lines
    finally:
        z = io.api({'cmd': 'key_zeroize', 'which': tape})
        lines.append(f"key_zeroize {tape}: ok {z.get('ok')}, zeroized {z.get('zeroized')}")


def _to_settings(drv, press):
    """From MAIN, Operate to SETTINGS, as pick_services goes: F8, F10, x."""
    _wait_screen(drv, on_screen('MAIN', 'Operate'), 20, 'the kiosk on MAIN, Operate')
    for k, ok, what in (('F8', in_layer('Station setup'), 'Station setup'), ('F10', on_screen('MAIN'), 'MAIN'),
                        ('x', on_screen('SETTINGS'), 'SETTINGS')):
        press(k)
        _wait_screen(drv, ok, 10, what)


def _walk(drv, steps):
    """steps(press) on the kiosk from home, and home again whatever happens; (its result, the keys pressed)."""
    keys = []

    def press(k):
        drv.do({'op': 'keys', 'keys': [k]})
        keys.append(k)
    try:
        keys += go_home(drv)
        return steps(press), keys
    except Exception as e:
        keep_screen(e, drv)  # the screen as the step that failed left it, before going home
        raise
    finally:
        try:
            keys += go_home(drv)
        except (DriverError, RuntimeError, TimeoutError, OSError):
            pass


def keep_screen(e, drv):
    """The screen's text as it stands, kept on the exception as e.screen (once: the first holder wins), so the
    walk's caller can write it beside its log (tools/ale_leg.py). A screen that cannot be read leaves none."""
    if getattr(e, 'screen', None) is None:
        try:
            e.screen = drv.do({'op': 'peek'})['text']
        except Exception:
            pass




def help_line(text):
    """The help line's element (frame/parts.tsx HelpLine: help-line), or None while a question hides it."""
    return next(iter(tagged(text, 'help-line')), None)


_REFUSALS = {}


def refusal_tags():
    """The confirmer's refusal entries (confirm/controller.ts): every entry whose words open with its {refused} slot,
    the refused act's own words, in any profile."""
    key = _sheet.WEB
    if key not in _REFUSALS:
        _REFUSALS[key] = sorted({tag for p in _sheet.profiles() for tag, w in _sheet.text_table(p).items()
                                 if w.startswith('{refused}')})
    return _REFUSALS[key]


def refused_by(el, refused_tag, slots=None):
    """Whether the element shows the confirmer's refusal of an act whose refused words are entry `refused_tag`: one
    of refusal_tags() with that entry, its slots as given (a value, or a callable giving a regex source per profile),
    in its {refused} slot, read from the line's start."""
    sl = {k: (v if callable(v) else re.escape(str(v))) for k, v in (slots or {}).items()}
    sub = {'refused': lambda p: _sheet.regex(refused_tag, p, sl)}
    return any(shows(el, tag, sub, full=False) for tag in refusal_tags())


def _select_where(drv, press, ok, what):
    """Home, then ArrowDown until the selected row (a tagged element in the selected row) satisfies ok(element);
    the screen's text. None found: a DriverError."""
    press('Home')
    for _ in range(ROW_PRESSES):
        text = drv.do({'op': 'text', 'wait': 0.4})['text']
        if any(ok(e) for e in screen_tags(text) if e['sel']):
            return text
        press('ArrowDown')
    raise DriverError(mask(f'no row {what} on the screen after {ROW_PRESSES} rows'))


def _select_row(drv, press, has, what):
    """Home, then ArrowDown until a selected row's text (a value it holds: an id, an address) satisfies has(line);
    the line. None found: a DriverError."""
    press('Home')
    for _ in range(ROW_PRESSES):
        text = drv.do({'op': 'text', 'wait': 0.4})['text']
        hit = next((x for x in selected_lines(text) if has(x)), None)
        if hit:
            return hit
        press('ArrowDown')
    raise DriverError(mask(f'no row {what} on the screen after {ROW_PRESSES} rows'))


def _answer_y(drv, press, question):
    """The question open (question_shows: an entry and its slots, or the core's own words), then the keyboard y after
    the arming time."""
    what = question if isinstance(question, str) else question[0]
    _wait_screen(drv, lambda t: question_shows(t, question), ALE_STEP_S, mask(f'the question "{what}"'))
    time.sleep(ARM_S)
    press('y')


def ale_line(text):
    """SETTINGS' ALE answers line (parity/Settings.tsx settings-ale), by the entry its state word draws: 'ON'
    (settings-ale.on), 'off' (settings-ale.off), or None when the screen shows no such line."""
    for e in tagged(text, inside='settings-ale'):
        for tag, got in (('settings-ale.on', 'ON'), ('settings-ale.off', 'off')):
            if e['id'] == tag:
                return got
    return None


def ale_answers_walk(io, drv):
    """SETTINGS on one station's kiosk (drv), read only: its ALE answers line. Returns ('ON' or 'off', the keys
    pressed). No line: NotApplicable with the row's reason where steps confirms the row does not apply, else a
    DriverError. Where the line reads ON, steps must read the row granted."""
    def steps(press):
        _to_settings(drv, press)
        end = time.time() + ALE_LINE_S
        while True:
            text = drv.do({'op': 'text', 'wait': 1})['text']
            if ale_line(text) or time.time() > end:
                break
        got = ale_line(text)
        if not got:
            row = ale_row(io)
            if row.get('applies') is False:
                raise NotApplicable(mask(str(row.get('why') or 'not applicable')))
            raise DriverError(mask(f'{io.station}: SETTINGS shows no ALE answers line, and steps reads the ALE ANSWER '
                                   f'row as applying ({row.get("why") or "no reason"})'))
        if got == 'ON' and ale_row(io).get('ok') is not True:
            raise DriverError(mask(f'{io.station}: SETTINGS reads ALE answers ON, and steps does not read ALE ANSWER '
                                   f'as granted'))
        return got
    return _walk(drv, steps)


def has_row(text, rid):
    """Whether a list row whose data-id is rid is on the screen."""
    return any(e['rid'] == rid and e['row'] for e in screen_tags(text))


def step_state(text, rid):
    """The State a STEPS row (data-id rid) shows, by its entry (core/steps.ts stateText, Steps.tsx steps-col.state-next):
    'granted' (step.state-granted), 'not here' (step.not-here), 'other', or None when the row is not shown."""
    cells = [e for e in screen_tags(text) if e['rid'] == rid and e['row'] and e['tid'] == 'msg-list-cell']
    if not cells:
        return None
    for c in cells:
        for tag, got in ((STEP_STATE_GRANTED, 'granted'), (STEP_NOT_HERE, 'not here')):
            if shows(c, tag) is not None:
                return got
            nxt = shows(c, STATE_NEXT)
            if nxt and is_words(nxt.get('state'), tag):
                return got
    return 'other'


def step_label_re(step):
    """A regex source for {name}/{label}: the step's label as each profile draws it (step.label.<step>)."""
    return lambda p: re.escape(_sheet.words(f'step.label.{step}', profile=p))


def step_result(text, step=ALE_ROW):
    """The step's result on the help line, by its entry (STEP_RESULTS, or the confirmer's refusal of the step's
    question, steps-spec.refused), naming the step by its label: ('done' | 'not done' | 'does not apply here', the
    line), or None."""
    h = help_line(text)
    if h is None:
        return None
    label = step_label_re(step)
    for tag, got in STEP_RESULTS.items():
        if shows(h, tag, {'name': label, 'label': label}):
            return got, h['text']
    if refused_by(h, 'steps-spec.refused', {'label': label}):
        return 'not done', h['text']
    return None


def ale_steps_walk(io, drv):
    """ALE ANSWER granted in STEPS, as --fresh walks DUMMY LOAD (Alex, 2026-11-30: "it should grant ale like we
    grant dummy load"): SETTINGS > STEPS (p), the ALE ANSWER row (Home, ArrowDown to data-id ale_answer), Enter, the
    controller's question, the typed answer ALE ANSWER and Enter, then y; the screen's line says done, the row reads
    granted, and steps confirms it. A row already granted: nothing is pressed on it. Returns ('granted' or
    'already', the keys pressed). A row that does not apply: NotApplicable with the row's why. Any other failure,
    STEPS with no such row among them: a DriverError naming what the screen showed."""
    def steps(press):
        _to_settings(drv, press)
        press('p')
        _wait_screen(drv, on_screen('STEPS'), 10, 'STEPS')
        text = _wait_screen(drv, lambda t: has_row(t, DUMMY_ROW), STEPS_ROWS_S, 'the STEPS rows')
        if not has_row(text, ALE_ROW):
            raise DriverError('STEPS shows no ALE ANSWER row (a gale-web older than the row)')
        text = _select_where(drv, press, lambda e: e['rid'] == ALE_ROW, 'ALE ANSWER')
        state = step_state(text, ALE_ROW)
        if state == 'not here':
            raise NotApplicable(mask(str(ale_row(io).get('why') or 'not applicable')))
        if state == 'granted':
            if ale_row(io).get('ok') is not True:
                raise DriverError(mask(f'{io.station}: STEPS reads ALE ANSWER granted, and steps does not'))
            return 'already'
        press('Enter')
        _wait_screen(drv, lambda t: question_shows(t, ALE_ANSWER_ASKS) or step_result(t), ALE_STEP_S,
                     'the ALE ANSWER question')
        said = step_result(drv.do({'op': 'peek'})['text'])
        if said:  # refused before any question: the screen's line says why
            raise DriverError(mask(f'STEPS: {said[1]}'))
        press(f'text:{ALE_ANSWER_TYPED}')
        press('Enter')
        _answer_y(drv, press, ALE_ANSWER_ASKS)
        text = _wait_screen(drv, lambda t: step_result(t) and not question_open(t), ALE_STEP_S,
                            'the ALE ANSWER step\'s result line')
        said = step_result(text)
        if said[0] != 'done':
            raise DriverError(mask(f'STEPS: {said[1]}'))
        _wait_screen(drv, lambda t: step_state(t, ALE_ROW) == 'granted', 15, 'the ALE ANSWER row to read granted')
        if ale_row(io).get('ok') is not True:
            raise DriverError(mask(f'{io.station}: STEPS said ALE ANSWER done, and steps does not read it granted'))
        return 'granted'
    return _walk(drv, steps)


def ale_panel(text):
    """BOOK's ALE panel (Book.tsx book-ale): ('control', None) when it shows a station's ALE link control,
    ('none', why) when it shows none (book-ale-control.none), ('unread', the line) when the calls cannot be read
    (book-ale-why), or None while it shows nothing yet."""
    c = next(iter(tagged(text, 'book-ale-control')), None)
    if c is not None:
        none = shows(c, 'book-ale-control.none')
        if none is not None:
            return 'none', none.get('why') or c['text']
        return 'control', None
    w = next(iter(tagged(text, 'book-ale-why')), None)
    return ('unread', w['text']) if w is not None else None


def _to_book(drv, press):
    """From home to SETTINGS > BOOK (b), and its ALE panel read: (the screen's text, its why when no ALE link control)."""
    _to_settings(drv, press)
    press('b')
    _wait_screen(drv, on_screen('BOOK'), 10, 'BOOK')
    text = _wait_screen(drv, ale_panel, 15, 'BOOK\'s ALE panel')
    kind, why = ale_panel(text)
    if kind == 'unread':
        raise DriverError(mask(f'BOOK: {why}'))
    return text, why if kind == 'none' else None


def _head(to):
    """A call line's {head} (core/ale.ts callLine): ale.call-head-placed, to `to` (any address when None), its
    placed time a group, 'at'."""
    addr = re.escape(to) if to is not None else r'\S+'
    return lambda p: _sheet.regex('ale.call-head-placed', p, {'to': f'(?P<to>{addr})', 'at': r'(?P<at>\S+)'})


def call_line(el_or_text, to=None):
    """A BOOK call line (book-ale-call; core/ale.ts callLine) read by its entry: a Shown with what (the call's state:
    linked, calling, waiting, failed, polled or ended), slots (to, at: when it was placed, ...; _id: the entry the
    element names, its data-text-id, or ''), or None when it is not a line for a call to `to` placed here."""
    el = el_or_text if isinstance(el_or_text, dict) else {'id': '', 'text': el_or_text, 'tid': 'book-ale-call'}
    for tag, state in CALL_STATES:
        got = shows(el, tag, {'head': _head(to)})
        if got:
            return Shown(el['text'], el.get('tid', ''), tag, state, dict(got, _id=el.get('id', '')))
    return None


def _call_lines(text, to):
    """BOOK's lines for calls placed to `to`, newest first: [Shown] with .what its state and .slots['at'] when placed."""
    return [x for x in (call_line(e, to) for e in tagged(text, 'book-ale-call')) if x is not None]


def ale_placed(text, to):
    """The ALE call's result on the help line: ('placed', line) (ale.placed-calling, ale.placed-waiting), ('not
    placed', line) (ale.not-placed, BOOK's refusals and the confirmer's of the call), or None."""
    h = help_line(text)
    if h is None:
        return None
    slots = {'to': re.escape(to)}
    if any(shows(h, tag, slots) for tag in PLACED_TAGS):
        return 'placed', h['text']
    if any(shows(h, tag, slots) for tag in NOT_PLACED_TAGS) or refused_by(h, 'book-ale-call.not-placed', {'to': to}):
        return 'not placed', h['text']
    return None


def book_lqa(words):
    """An LQA measurement as BOOK shows it (ale.lqa; core/ale.ts lqaText), read by the sheet's entry: {'to', 'rx':
    {'ber', 'sinad'}, 'tx': {'ber', 'sinad'}}, each value an int, or None where the kiosk shows the unknown word; None
    when the words are not the entry's."""
    m = _sheet.match('ale.lqa', (words or '').strip())
    if m is None:
        return None
    code = lambda v: int(v) if re.fullmatch(r'\d{1,2}', v or '') else None  # noqa: E731
    return {'to': m['to'], 'rx': {'ber': code(m['rx_ber']), 'sinad': code(m['rx_sinad'])},
            'tx': {'ber': code(m['tx_ber']), 'sinad': code(m['tx_sinad'])}}


def ale_call_walk(io, drv, to, cap_s=None, channel=None, rows=None, asked=None, polled=False, cells=None, book_address=None,
                  call_view=None):
    """The ALE call to the address `to`, placed from this kiosk (drv): SETTINGS > BOOK (b), the row that holds
    `to` (Home, ArrowDown), l, the pick of channel (BOOK picks the channel: Home, then ArrowDown to the row of
    `channel`, or the first row, the radio's channel as now, when none is given; Enter), the question
    book-ale-call.ask naming `to`, then y; the screen says placed, and the ALE panel's line for this call is read
    until it is linked or failed (or cap_s passes). Returns (('linked' or 'failed', the screen's line), the keys
    pressed). The core's ale_calls is read to confirm the line. No ALE link control on this station: NotApplicable
    with the panel's why. Refused before or after the y: a DriverError with the screen's words. cap_s: ALE_CALL_S
    when not given. channel is the pick row's data-id: a channel's label, 'lqa-ranked' (the best channel by LQA) or
    'poll:<label>' (an LQA poll; Book.tsx pickRows). rows, a list: the pick's rows are put in it, (data-id, words);
    cells, a list: the pick's tagged cells, as screen_tags gives them (each with its row's data-id, rid, and its
    entry, id); asked, a list: the question's lines (confirm-line elements). polled: the call is an LQA poll, which
    BOOK reads polled (ale.call-polled) and ale_calls reads polled. With book_address, pick that station
    and enter the collective destination through the channel pick's address editor. Save the confirming
    ale_calls reply in call_view when the next walk needs the live link."""
    cap_s = cap_s or ALE_CALL_S
    question = ('book-ale-call.ask', {'to': to})

    def steps(press):
        text, none = _to_book(drv, press)
        if none is not None:
            raise NotApplicable(mask(none))
        before = {x.slots.get('at') for x in _call_lines(text, to)}
        entry = book_address or to
        _select_row(drv, press, lambda x: f' {entry} ' in f' {x} ', f'holding {entry}')
        press('l')
        text = _wait_screen(drv, lambda t: tagged(t, 'book-ale-pick-title') or question_shows(t, question)
                            or ale_placed(t, to), ALE_STEP_S, 'the pick of channel')
        if tagged(text, 'book-ale-pick-title'):   # the pick's panel (Book.tsx book-ale-pick) is open
            if book_address:
                press('t')
                press('text:' + to)
                press('Enter')
                text = _wait_screen(drv, lambda t: to in t, ALE_STEP_S, 'the collective destination')
            if rows is not None:
                rows.extend((e['rid'], e['text']) for e in screen_tags(text)
                            if e['row'].startswith('book-ale-pick-list-row-') and e['text'].strip())
            if cells is not None:
                cells.extend(e for e in screen_tags(text) if e['row'].startswith('book-ale-pick-list-row-'))
            want = channel or ''   # the first row, the radio's channel as now, has the data-id ''
            _select_where(drv, press, lambda e: e['row'].startswith('book-ale-pick-list-row-') and e['rid'] == want,
                          f'for the channel {channel or "as now"}')
            press('Enter')
        text = _wait_screen(drv, lambda t: question_shows(t, question) or ale_placed(t, to), ALE_STEP_S,
                            mask(f'the question {question[0]} ({to})'))
        if not question_shows(text, question):
            raise DriverError(mask(f'BOOK: {ale_placed(text, to)[1]}'))
        if asked is not None:
            asked.extend(question_lines(text))
        _answer_y(drv, press, question)
        text = _wait_screen(drv, lambda t: ale_placed(t, to) and not question_open(t), ALE_STEP_S,
                            'the ALE call\'s result line')
        said = ale_placed(text, to)
        if said[0] != 'placed':
            raise DriverError(mask(f'BOOK: {said[1]}'))

        def done(t):
            new = [x for x in _call_lines(t, to) if x.slots.get('at') not in before]
            return new and new[0].what in ('linked', 'failed', 'polled', 'ended')
        try:
            text = _wait_screen(drv, done, cap_s, mask(f'the call to {to} to link or fail'))
        except DriverError:
            last = [x for x in _call_lines(drv.do({'op': 'peek'})['text'], to) if x.slots.get('at') not in before]
            raise DriverError(mask(f'BOOK: the call to {to} did not link or fail in {cap_s} s: '
                                   f'{last[0] if last else "no line for it"}')) from None
        line = next(x for x in _call_lines(text, to) if x.slots.get('at') not in before)
        state = line.what
        # The core's read, to confirm what the screen showed.
        view = ale_calls_read(io)
        if call_view is not None:
            call_view.update(view)
        got = next((c for c in view.get('calls') or [] if c.get('to') == to), {})
        if got.get('state') != state:
            raise DriverError(mask(f'BOOK reads the call {state}, and ale_calls reads it {got.get("state")}'))
        return state, line
    return _walk(drv, steps)


def _reply_slots():
    """ale.reply's slots as regex sources, each profile's own (core/ale.ts replyText): ms, twr (None for '?'),
    early (None for a start that may read early unbounded), late (the measured late terms), not (the terms not
    counted)."""
    def opt(tag, slots):
        return lambda p: '(?:%s)?' % _sheet.regex(tag, p, slots)
    return {
        'ms': f'(?P<ms>{NUM})',
        'twr': lambda p: '(?:%s|%s)' % (_sheet.regex('ale.ms', p, {'ms': f'(?P<twr>{NUM})'}), _sheet.regex('ale.unknown', p)),
        'early': lambda p: '(?:%s|%s)' % (_sheet.regex('ale.early-by', p, {'ms': f'(?P<early>{NUM})'}),
                                          _sheet.regex('ale.early-unbounded', p)),
        'late': opt('ale.measured-late', {'late': r'(?P<late>[^;)]*)'}),
        'not': opt('ale.not-counted', {'not': r'(?P<not>[^)]*)'}),
    }


def reply_start(line):
    """The reply's start a BOOK call line shows (its ale.reply part): {'ms', 'twr' (None when the line shows the
    unknown word), 'early', 'measured' ({term: ms} for the late terms the controller measured, MEASURED_TAGS), 'not'
    (the words of the terms not counted)}, or None when the line shows none."""
    m = _sheet.match('ale.reply', line or '', _reply_slots(), full=False, search=True)
    if not m:
        return None
    p = m['_profile']
    measured = {}
    for item in (m.get('late') or '').split(', '):
        x = _sheet.match('ale.measured-term', item.strip(), {'ms': f'(?P<ms>{NUM})'})
        if not x:
            continue
        for tag, key in MEASURED_TAGS.items():
            if x['words'] == _sheet.words(tag, profile=p):
                measured[key] = float(x['ms'])
    return {'ms': float(m['ms']), 'twr': float(m['twr']) if m.get('twr') else None,
            'early': float(m['early']) if m.get('early') else None, 'measured': measured,
            'not': [x.strip() for x in (m.get('not') or '').split(',') if x.strip()]}


def measured_text(measured):
    """The measured late terms in words: "the call's player start-up 45.2 ms, the receive path 12.3 ms"."""
    return ', '.join(f'{MEASURED_WORDS[k]} {v:.1f} ms' for k, v in measured.items())


def reply_verdict(line):
    """(ok, words) for the reply's start on the caller's BOOK line (MIL-STD-188-141B Appendix A: the reply starts
    within Twr of the call's end). Conservative: ok only when the line shows a start, Twr and the most the start can
    read early, and the start plus that bound is within Twr. A start with no bound on reading early is unproven and
    fails; a line that shows none fails, naming what is missing."""
    r = reply_start(line)
    if r is None:
        said = next((w for w in sheet_words('ale.no-reply-start') if w in (line or '')), 'no reply start on the line')
        return False, f'the call line shows no reply start ({said}), so the reply window (Twr) is not proven'
    if r['twr'] is None:
        return False, f"the call line shows the reply start, {r['ms']:.1f} ms, and no Twr beside it"
    not_counted = f"; not counted: {', '.join(r['not'])}" if r['not'] else ''
    if r['ms'] < 0:
        return False, f"the call line shows a reply start of {r['ms']:.1f} ms, before the call ended{not_counted}"
    if r['early'] is None:
        return False, (f"unproven: the reply started {r['ms']:.1f} ms after the call, and it may read early by an "
                       f"amount not bounded, so it is not shown inside Twr {r['twr']:.1f} ms{not_counted}")
    # Only the late terms the controller measured come off; a term not measured is never taken off.
    late = sum(r['measured'].values())
    start = r['ms'] - late
    less = (f"; less the measured late terms ({measured_text(r['measured'])}), {start:.1f} ms" if r['measured'] else '')
    if start < 0:
        return False, (f"the reply started {r['ms']:.1f} ms after the call{less}, before the call ended: the measured "
                       f"terms are more than the start{not_counted}")
    worst = start + r['early']
    if worst > r['twr']:
        return False, (f"the reply started {r['ms']:.1f} ms after the call{less}; with the {r['early']:.1f} ms it can "
                       f"read early, as late as {worst:.1f} ms, over Twr {r['twr']:.1f} ms by {worst - r['twr']:.1f} ms"
                       f"{not_counted}")
    return True, (f"the reply started {r['ms']:.1f} ms after the call{less}; with the {r['early']:.1f} ms it can read "
                  f"early, by {worst:.1f} ms at the latest, within Twr {r['twr']:.1f} ms ({r['twr'] - worst:.1f} ms to "
                  f"spare){not_counted}")



def _answer_tail(line):
    """The {tail} of a BOOK answer line (core/ale.ts answerLine), its answer's timing after the code's '; ', or ''."""
    el = {'id': '', 'text': line or '', 'tid': 'book-ale-answer'}
    for tag, _what in ANSWER_RESULTS:
        got = shows(el, tag)
        if got and got.get('tail'):
            return got['tail'][2:] if got['tail'].startswith('; ') else got['tail']
    return ''


def answer_timing(line):
    """The called station's answer as its BOOK line shows it (core/ale.ts answerTiming), read by the sheet's entries:
    {'phases': [(words, ms)], each from the phase before, 'sum_ms', 'sum_to', 'rx_ms', 'not'}, or None when the line
    shows none."""
    tail = _answer_tail(line)
    parts = tail.split('; ') if tail else []
    head = _sheet.match('ale.answer', parts[0]) if parts else None
    if head is None:
        return None
    out = {'phases': [], 'sum_ms': None, 'sum_to': None, 'rx_ms': None, 'not': None}
    for item in head['phases'].split(', '):
        m = _sheet.match('ale.phase', item, {'ms': f'(?P<ms>{NUM})'})
        if m:
            out['phases'].append((m['words'], float(m['ms'])))
    for part in parts[1:]:
        m = _sheet.match('ale.answer-sum', part, {'ms': f'(?P<ms>{NUM})'})
        if m:
            out['sum_ms'], out['sum_to'] = float(m['ms']), m['to']
        m = _sheet.match('ale.answer-rx', part, {'ms': f'(?P<ms>{NUM})'})
        if m:
            out['rx_ms'] = float(m['ms'])
        m = _sheet.match('ale.answer-not-counted', part)
        if m:
            out['not'] = m['what']
    return out


def answer_measure_lines(line):
    """The called station's answer, phase by phase, as measurement lines (never a gate): one per phase, its sum, the
    receive path, and what is not counted; one line saying so when the line shows none."""
    a = answer_timing(line)
    if a is None or not (a['phases'] or a['sum_ms'] is not None):
        return ["the answer's timing: not shown on BOOK (the station controller gave none)"]
    first = "from the call's decoded end"
    out = [f"the answer, {w}: +{ms:.1f} ms {first if k == 0 else 'after the phase before'}"
           for k, (w, ms) in enumerate(a['phases'])]
    if a['sum_ms'] is not None:
        out.append(f"the answer in all: {a['sum_ms']:.1f} ms from the call's decoded end to {a['sum_to']}")
    out.append(f"the call's end decoded late by the receive path: at least {a['rx_ms']:.1f} ms (the sender's clock)"
               if a['rx_ms'] is not None else "the call's end decoded late by the receive path: not measured")
    if a['not']:
        out.append(f"not measured: {a['not']}")
    return out


def stand_reply_check(book_ms, air_ms, tx_start_ms, rx_path_ms=None):
    """T1's stand: (ok, words) for A's BOOK reply start against the stand's air records (B's answer's aplay start
    less A's call's aplay end), less tx_start_ms, the start-up of A's player as the stand measured it, and less
    rx_path_ms, the receive path A's BOOK shows measured (so a measured term that is too large reads early and
    fails). ok when the rest lies within -STAND_EARLY_MS to +STAND_LATE_MS."""
    rest = book_ms - air_ms - tx_start_ms - (rx_path_ms or 0.0)
    ok = -STAND_EARLY_MS <= rest <= STAND_LATE_MS
    rx = f", the receive path as A's BOOK measured it {rx_path_ms:.1f} ms" if rx_path_ms is not None else ''
    return ok, (f"A's BOOK {book_ms:.1f} ms, the air records {air_ms:.1f} ms, A's player start-up {tx_start_ms:.1f} ms"
                f"{rx}: {rest:+.1f} ms left, {'within' if ok else 'outside'} -{STAND_EARLY_MS:.0f} to "
                f"+{STAND_LATE_MS:.0f} ms")


def reply_confirmed(io, to, line):
    """The core's ale_calls, read only to confirm the reply start the caller's BOOK line showed for its call to `to`:
    None when it agrees (or the line shows none), else why not."""
    shown = reply_start(line)
    if shown is None:
        return None
    got = next((c for c in ale_calls_read(io).get('calls') or [] if c.get('to') == to), {})
    if isinstance(got.get('reply_ms'), (int, float)) and abs(got['reply_ms'] - shown['ms']) <= 0.051:
        return None
    return f"BOOK shows the reply start {shown['ms']:.1f} ms, and ale_calls reads {got.get('reply_ms')}"



def book_line(el):
    """One line of BOOK's ALE panel read by its entry: a Shown with what 'call' (a call placed here: .slots['state']
    its state; core/ale.ts callLine), 'link' (book-ale-link: .slots to, role 'called' or 'placed', channel, service)
    or 'answer' (a call to this station: .slots result, from, why; core/ale.ts answerLine); None for another line."""
    if el['tid'] == 'book-ale-call':
        c = call_line(el)
        return Shown(el['text'], el['tid'], c.tag, 'call', dict(c.slots, state=c.what)) if c else None
    if el['tid'] == 'book-ale-link':
        got = shows(el, 'book-ale-link', {'to': r'(?P<to>\S+)', 'channel': r'(?P<channel>\S+)', 'service': r'(?P<service>\S+)'})
        if got is None:
            return None
        role = next((r for r, tag in (('called', 'book-ale-link.called'), ('placed', 'book-ale-link.placed'))
                     if is_words(got.get('role'), tag)), None)
        return Shown(el['text'], el['tid'], 'book-ale-link', 'link', dict(got, role=role))
    if el['tid'] == 'book-ale-answer':
        for tag, result in ANSWER_RESULTS:
            got = shows(el, tag, {'from': r'(?P<from>\S+)'})
            if got:
                return Shown(el['text'], el['tid'], tag, 'answer', dict(got, result=result))
    return None


def link_peer(io, peer, label, service):
    """Live rows use the peer map's book label. Calls and answers keep the wire address."""
    addresses = getattr(io, 'peer_addresses', {}).get(service, ())
    return label == peer or (peer in addresses and label in addresses)


def book_links(lines, to=None, role=None, io=None):
    """BOOK's link lines among lines (ale_book_read), to `to` and in `role` ('called' or 'placed') when given."""
    return [x for x in lines if getattr(x, 'what', None) == 'link' and (to is None or link_peer(io, to, x.slots.get('to'), x.slots.get('service')))
            and (role is None or x.slots.get('role') == role)]


def book_answers(lines, frm=None, results=None):
    """BOOK's lines for calls to this station among lines, from `frm` and with a result in `results` when given."""
    return [x for x in lines if getattr(x, 'what', None) == 'answer' and (frm is None or x.slots.get('from') == frm)
            and (results is None or x.slots.get('result') in results)]


def ale_book_read(io, drv, caller=None):
    """BOOK's ALE panel on this kiosk, read only: (its lines, the keys pressed). The lines are each call, link and
    answer line the panel shows (book-ale-call, book-ale-link, book-ale-answer), as Shown (book_line)."""
    def steps(press):
        text, none = _to_book(drv, press)
        if none is not None:
            raise NotApplicable(mask(none))
        tags = ('book-ale-call', 'book-ale-link', 'book-ale-answer')
        lines = [book_line(e) for e in tagged(text, tags)]
        # A newly opened BOOK may already have the expected live link.
        if not caller or not book_links(lines, to=caller, role='called', io=io):
            time.sleep(BOOK_READ_S)  # one fresh poll
            text = drv.do({'op': 'text', 'wait': 1})['text']
            lines = [book_line(e) for e in tagged(text, tags)]
        return [x for x in lines if x is not None]
    return _walk(drv, steps)


def ale_end_said(text, to):
    """The end's result on the help line: ('ended', line) (book-ale-end.ended or .ending), ('not ended', line)
    (book-ale-end.failed, or the confirmer's refusal of the end), or None."""
    h = help_line(text)
    if h is None:
        return None
    slots = {'to': re.escape(to)}
    if any(shows(h, tag, slots) for tag in ENDED_TAGS):
        return 'ended', h['text']
    if any(shows(h, tag, slots) for tag in NOT_ENDED_TAGS) or refused_by(h, 'book-ale-end.not-ended', {'to': to}):
        return 'not ended', h['text']
    return None


def collective_link(io, destination, view):
    """Find our caller link in ale_calls, identifying the responder on the BOOK panel."""
    for link in view.get('linked') or []:
        if (link.get('role') == 'caller' and link.get('to') and
                link_peer(io, destination, link['to'], link.get('service'))):
            return link
    raise DriverError('BOOK: no live caller link to the collective responder')


def ale_end_walk(io, drv, to, *, link_to=None, mark=None, call_view=None):
    """The call placed here to `to` ended from BOOK: r, the question book-ale-end.ask naming `to`, then y; the
    screen says ended (or ending, the TWAS under way), and the panel shows no link to the responder (`link_to` or `to`).
    Returns (the screen's line, the keys pressed)."""
    link_to = link_to or to
    question = ('book-ale-end.ask', {'to': to})

    def steps(press):
        _to_book(drv, press)
        remaining = mark('r') if mark else ALE_STEP_S
        press('r')
        last = ''

        def answered(t):
            nonlocal last
            last = t
            return question_shows(t, question) or shows(help_line(t), 'book-say.no-call')

        try:
            text = _wait_screen(drv, answered, min(ALE_STEP_S, remaining), mask(f'the question {question[0]} ({to})'))
        except DriverError as e:
            # Keep the last visible words before _walk goes home. Omit field values and tag metadata.
            screen = re.split(r'\n\[(?:fields|selected|tags)\]', last, maxsplit=1)[0]
            for key in ('linked', 'calls', 'answers'):
                for row in (call_view or {}).get(key) or []:
                    if row.get('channel'):
                        screen = screen.replace(row['channel'], '<channel>')
            prompt = first_text(last, 'confirm-question') or ''
            matches = bool(prompt and to in prompt)
            raise DriverError(mask(f'{e}; expected to={to}; name present={matches}; screen: {screen}')) from e
        if not question_shows(text, question):
            raise DriverError(mask(f'BOOK: {help_line(text)["text"]}'))
        if mark:
            mark('question')
        _answer_y(drv, press, question)
        text = _wait_screen(drv, lambda t: ale_end_said(t, to) and not question_open(t), ALE_STEP_S,
                            'the end of the link\'s result line')
        said = ale_end_said(text, to)
        if said[0] != 'ended':
            raise DriverError(mask(f'BOOK: {said[1]}'))
        _wait_screen(drv, lambda t: not book_links([book_line(e) for e in tagged(t, 'book-ale-link')], to=link_to, io=io),
                     ALE_CALL_S, mask(f'the link to {link_to} to end'))
        return said[1]
    return _walk(drv, steps)


def main_link_lines(text):
    """MAIN's ALE link lines (screens/main/link.ts linkRows): the words of each main-ale-up, main-ale-calling,
    main-ale-end and main-ale-none element."""
    return [e['text'] for e in tagged(text, MAIN_LINK_TIDS)]


def _one_of(tags, name):
    """A regex source for a slot that is one of `tags`' words in that profile, as the named group `name`."""
    return lambda p: '(?P<%s>%s)' % (name, '|'.join(re.escape(_sheet.words(t, profile=p)) for t in tags))


def _opt(tag, slots):
    return lambda p: '(?:%s)?' % _sheet.regex(tag, p, slots)


def main_link(el):
    """One MAIN link line read by its entry (screens/main/link.ts): {'state' ('up', 'ended' or 'failed'), 'peer',
    'role' (this walker's name of it, ROLES), 'channel', 'service', 'time', 'why'}, or None for another line."""
    where = lambda p: _sheet.regex('main-ale-where', p, {'channel': r'(?P<channel>\S+)', 'service': r'(?P<service>\S+)'})  # noqa: E731
    role = _one_of(list(ROLES.values()), 'role')
    if el['tid'] == 'main-ale-up':
        tag, state_of = 'main-ale-up', None
        got = shows(el, tag, {'lead': _one_of(['main-ale-up.lead'], 'lead'), 'peer': r'(?P<peer>\S+)', 'role': role,
                              'where': where, 'since': _opt('main-ale-up.since', {'time': r'(?P<time>\S+)'})})
    elif el['tid'] == 'main-ale-end':
        tag = 'main-ale-end'
        got = shows(el, tag, {'lead': _one_of(['main-ale-end.lead-ended', 'main-ale-end.lead-failed'], 'lead'),
                              'peer': r'(?P<peer>\S+)', 'role': role, 'where': where,
                              'at': _opt('main-ale-end.at', {'time': r'(?P<time>\S+)'}),
                              'why': _opt('main-ale-why', {'why': r'(?P<why>.*)'})})
        state_of = 'main-ale-end.lead-ended'
    elif el['tid'] == 'main-last-call':
        # MAIN B: "Last call: <peer> (<role>) <where> at <time>: <why>". The line does not say whether the call ended or
        # failed (ale_calls does: main_link_confirmed), so its state is 'last'.
        got = shows(el, 'main-last-call', {'peer': r'(?P<peer>\S+)', 'role': role, 'where': where,
                                           'at': _opt('main-ale-end.at', {'time': r'(?P<time>\S+)'}),
                                           'why': _opt('main-ale-why', {'why': r'(?P<why>.*)'})})
        if not got or 'peer' not in got:
            return None
        p = got['_profile']
        who = next((name for name, t in ROLES.items() if got['role'] == _sheet.words(t, profile=p)), None)
        return {'state': 'last', 'peer': got['peer'], 'role': who, 'channel': got['channel'], 'service': got['service'],
                'time': got.get('time') or '', 'why': got.get('why') or ''}
    elif el['tid'] == 'st-link':
        # MAIN B's strip: "linked <peer>, <peer>". It names no role, channel or service.
        got = shows(el, 'strip.linked', {'stations': r'(?P<stations>.+)'})
        if not got or 'stations' not in got:
            return None
        return {'state': 'up', 'peer': None, 'peers': [x.strip() for x in got['stations'].split(',')], 'role': None,
                'channel': None, 'service': None, 'time': '', 'why': ''}
    else:
        return None
    if not got or 'peer' not in got:
        return None
    p = got['_profile']
    state = 'up' if state_of is None else 'ended' if got['lead'] == _sheet.words(state_of, profile=p) else 'failed'
    who = next((name for name, t in ROLES.items() if got['role'] == _sheet.words(t, profile=p)), None)
    return {'state': state, 'peer': got['peer'], 'role': who, 'channel': got['channel'], 'service': got['service'],
            'time': got.get('time') or '', 'why': got.get('why') or ''}


def main_link_walk(io, drv, state, peer, role, cap_s=MAIN_LINK_S):
    """MAIN on this kiosk, read only: its ALE link line for `peer`, waited on until it reads `state` ('up', 'ended' or
    'failed') with `role` ('this station called' or 'it called this station': ROLES). Returns ({'state', 'peer',
    'role', 'channel', 'service', 'time', 'why'} as MAIN showed it, the line, the keys pressed). Not shown within
    cap_s: a DriverError naming the link lines MAIN shows."""
    def find(text):
        links = [(main_link(e), e['text']) for e in tagged(text, MAIN_LINK_TIDS)]
        links = [(g, x) for g, x in links if g]
        # The Call panel can list a live row alongside an older last call.
        # Prefer its role and channel, and never use that history as a current end.
        for got, x in links:
            if got['state'] == 'up' and link_peer(io, peer, got['peer'], got['service']):
                return (got, x) if state == 'up' and got['role'] == role else None
        if any(g['state'] == 'last' for g, _ in links):
            # MAIN B: the strip answers "linked" (from ale_calls); the last-call line gives the call's end, once the strip
            # no longer lists the peer.
            on_strip = any(peer in g['peers'] for g, _ in links if g['state'] == 'up' and g['role'] is None)
            if state == 'up':
                return next(((dict(g, peer=peer, role=role), x) for g, x in links if g['state'] == 'up' and g['role'] is None and peer in g['peers']), None)
            return next(((dict(g, state=state), x) for g, x in links if g['state'] == 'last' and g['peer'] == peer and g['role'] == role and not on_strip), None)
        for got, x in links:
            if got['state'] == state and got['peer'] == peer and got['role'] == role and got['role'] is not None:
                return got, x
        return None

    def steps(press):
        # _walk has just brought the kiosk home. Read a live alert now
        # when visible, without waiting twice for the screen to settle.
        if state == 'up':
            text = drv.do({'op': 'peek'})['text']
            if on_screen('MAIN', 'Operate')(text):
                live = find(text)
                if live:
                    return live
        _wait_screen(drv, on_screen('MAIN', 'Operate'), 20, 'the kiosk on MAIN, Operate')
        try:
            text = _wait_screen(drv, lambda t: find(t) is not None, cap_s, mask(f'MAIN: ALE link {state}: {peer} ({role})'))
        except DriverError:
            shown = main_link_lines(drv.do({'op': 'peek'})['text'])
            raise DriverError(mask(f'MAIN: no "ALE link {state}: {peer} ({role})" line within {cap_s} s; MAIN shows '
                                   f'{"; ".join(shown) or "no ALE link line"}')) from None
        return find(text)
    got, keys = _walk(drv, steps)
    return got[0], got[1], keys


def main_link_confirmed(io, shown):
    """The core's ale_calls, read only to confirm what MAIN showed (main_link_walk): None when it agrees, else why not.
    Up: a link to the peer in that role, on the channel and service MAIN showed. Ended or failed: the newest end of a
    call placed here (calls) or answered (answers) to the peer, with that channel, service and outcome, and no link to
    it now."""
    r = ale_calls_read(io)
    role = 'caller' if shown['role'] == 'this station called' else 'called'
    linked = [x for x in r.get('linked') or [] if link_peer(io, shown['peer'], x.get('to'), x.get('service')) and x.get('role') == role]
    if shown['state'] == 'up':
        # MAIN B's strip names the peer only: the link is then confirmed by the peer and the role, not a channel.
        if shown['channel'] is None:
            return None if linked else f"the strip shows {shown['peer']} linked, and ale_calls' links read {r.get('linked') or []}"
        if not any(x.get('channel') == shown['channel'] and x.get('service') == shown['service'] for x in linked):
            return f"MAIN shows the link up on {shown['channel']} ({shown['service']}), and ale_calls' links read {linked}"
        return None
    if linked:
        return f"MAIN shows the link {shown['state']}, and ale_calls still lists it: {linked}"
    want = {'ended': ('ended', 'released', 'ended'), 'failed': ('failed', 'failed', 'failed')}[shown['state']]
    if role == 'caller':
        row = next((c for c in r.get('calls') or [] if c.get('to') == shown['peer']), {})
        got = (row.get('state'), row.get('channel'), row.get('service'))
        ok = row.get('state') == want[0]
    else:
        row = next((x for x in r.get('answers') or [] if x.get('from') == shown['peer'] and x.get('result') != 'linked'), {})
        got = (row.get('result'), row.get('channel'), row.get('service'))
        ok = row.get('result') in want[1:]
    if not ok or got[1:] != (shown['channel'], shown['service']):
        return f"MAIN shows the link {shown['state']} on {shown['channel']} ({shown['service']}), and ale_calls reads {got}"
    return None


def main_link_check(io, drv, state, peer, role, cap_s=MAIN_LINK_S):
    """main_link_walk, then main_link_confirmed: (ok, the evidence line)."""
    shown, line, keys = main_link_walk(io, drv, state, peer, role, cap_s)
    differs = main_link_confirmed(io, shown)
    return differs is None, f"MAIN: {line}{f'; {differs}' if differs else '; ale_calls confirms it'} (pressed {' '.join(keys) or 'nothing'})"


# ---- T1's stand: a page of the station's own gale-web, driven as the kiosk is -----------------------------------
class BrowserCDP(DevTools):
    """A headless chromium of the T1 stand's own (--remote-debugging-pipe, \0-framed as the walk relay frames it),
    with one page on a station's gale-web, served by its core. The walks above drive it through KioskHome with the
    two calls a kiosk walk uses, Runtime.evaluate and Input.dispatchKeyEvent; nothing else touches the page."""

    def __init__(self, chrome, url, profile, log):
        self.scratch = short_scratch()  # its TMPDIR: the singleton socket's path must fit sun_path
        self.closed = False
        self.nid = 0
        self.lock = threading.Lock()
        self.waiting = {}
        self.handlers = []
        self.session = None
        import fcntl
        r_in, self.w_in = os.pipe()     # we write, chromium reads on its fd 3
        self.r_out, w_out = os.pipe()   # chromium writes on its fd 4, we read
        # Its ends above 9, so the shell's 3<& and 4>& never overwrite one before it is read.
        hi = []
        for fd in (r_in, w_out):
            hi.append(fcntl.fcntl(fd, fcntl.F_DUPFD_CLOEXEC, 10))
            os.close(fd)
        r_in, w_out = hi
        argv = ['bash', '-c', f'exec "$0" "$@" 3<&{r_in} 4>&{w_out} {r_in}<&- {w_out}>&-', chrome, '--headless=new',
                '--remote-debugging-pipe', f'--user-data-dir={profile}', '--no-first-run', '--no-default-browser-check',
                '--disable-gpu', '--window-size=1280,1024',
                # As Playwright launches it for T1's other tests (chromiumSandbox false): this host gives the
                # sandbox no user namespace, and the page is the stand's own gale-web on 127.0.0.1.
                '--no-sandbox', 'about:blank']
        try:
            self.proc = subprocess.Popen(argv, pass_fds=(r_in, w_out), stdin=subprocess.DEVNULL, stdout=log,
                                         stderr=subprocess.STDOUT, start_new_session=True,
                                         env=dict(os.environ, TMPDIR=self.scratch))
        except OSError:
            shutil.rmtree(self.scratch, ignore_errors=True)
            raise
        os.close(r_in)
        os.close(w_out)
        threading.Thread(target=self._read, daemon=True).start()
        self.url = url

    def _send(self, data):
        os.write(self.w_in, data)

    def _recv(self):
        return os.read(self.r_out, 65536)

    # gale-web's build talks to the core at one fixed address (src/core/client.ts CORE_WS_URL); a stand station
    # serves its page on its own web port, so the page's socket goes to that port, as the round trip's
    # PlaywrightUI.open routes it (e2e-roundtrip/station.ts). Nothing else of the page is changed.
    WS_ROUTE_JS = """(() => { const W = window.WebSocket; const own = 'ws://' + location.host + '/ws';
      window.WebSocket = function (u, p) { return new W(/^ws:\\/\\/127\\.0\\.0\\.1:\\d+\\/ws$/.test(String(u)) ? own : u, p); };
      window.WebSocket.prototype = W.prototype; Object.assign(window.WebSocket, { CONNECTING: 0, OPEN: 1, CLOSING: 2, CLOSED: 3 }); })();"""

    def open(self):
        tid = self.call('Target.createTarget', {'url': 'about:blank'}, session=False, timeout=30)['targetId']
        self.session = self.call('Target.attachToTarget', {'targetId': tid, 'flatten': True}, session=False)['sessionId']
        for m in ('Page.enable', 'Runtime.enable'):
            self.call(m)
        self.call('Emulation.setFocusEmulationEnabled', {'enabled': True})
        # The built page's CSP allows only that fixed address (vite.config.ts CSP connect-src); Playwright's
        # route is not held to it, and this stand page is not either. A station's kiosk keeps it whole.
        self.call('Page.setBypassCSP', {'enabled': True})
        self.call('Page.addScriptToEvaluateOnNewDocument', {'source': self.WS_ROUTE_JS})
        self.call('Page.navigate', {'url': self.url}, timeout=30)

    def close(self):
        _stop(self.proc, group=True)
        for fd in (self.w_in, self.r_out):
            try:
                os.close(fd)
            except OSError:
                pass
        shutil.rmtree(self.scratch, ignore_errors=True)


def stand_chrome(env):
    """The browser binary for the stand's pages: GALE_CHROME, else the program of the browser tools/t1_inputs.py
    found or installed (t1_inputs.BROWSER, its program in env's T1_BROWSER_ENV), the one the Playwright legs launch.
    '' when neither is there."""
    import t1_inputs
    path = env.get('GALE_CHROME') or env.get(t1_inputs.T1_BROWSER_ENV) or ''
    return path if os.path.isfile(path) and os.access(path, os.X_OK) else ''


# A stand Chromium makes its singleton socket at TMPDIR/org.chromium.Chromium.XXXXXX/SingletonSocket, and a Unix socket's
# path holds at most 107 bytes (sun_path is 108, the NUL included). Under a worktree's .t/tmp it does not fit: Chromium
# stopped with "Socket path too long" (T1, 2026-12-01). So the child gets a short TMPDIR of its own, made in the first of
# these that fits, never under /tmp, /var/tmp or /dev/shm, and removed when the page closes.
SOCKET_PATH_MAX = 107
CHROME_SOCKET = os.path.join('org.chromium.Chromium.XXXXXX', 'SingletonSocket')
SCRATCH_REFUSED = ('/tmp', '/var/tmp', '/dev/shm', '/run/shm')


def scratch_roots(env=None):
    """Where a stand Chromium's TMPDIR may be made, in order: XDG_RUNTIME_DIR, ~/.cache, ~."""
    env = os.environ if env is None else env
    home = env.get('HOME') or os.path.expanduser('~')
    return [r for r in (env.get('XDG_RUNTIME_DIR'), os.path.join(home, '.cache'), home) if r]


def short_scratch(roots=None):
    """A new directory for a stand Chromium's TMPDIR whose singleton socket path fits SOCKET_PATH_MAX, in the first of
    roots that is a writable directory outside SCRATCH_REFUSED. The caller removes it. RuntimeError when none fits."""
    for root in scratch_roots() if roots is None else roots:
        real = os.path.realpath(root)
        if any(real == r or real.startswith(r + '/') for r in SCRATCH_REFUSED) or not os.path.isdir(real) \
                or not os.access(real, os.W_OK):
            continue
        if len(os.path.join(real, 'gw-XXXXXXXX', CHROME_SOCKET)) > SOCKET_PATH_MAX:
            continue
        return tempfile.mkdtemp(prefix='gw-', dir=real)
    raise RuntimeError("no short scratch directory for the stand's Chromium (its singleton socket path must fit "
                       f"{SOCKET_PATH_MAX} bytes, outside {', '.join(SCRATCH_REFUSED)})")


class StandIO:
    """A stand station as the walks see it: its name, its core's line API (read only, to confirm a screen), and
    its page (on_kiosk's place: fn(driver) on that page once it shows its core linked)."""

    def __init__(self, station, api_port, web_port, chrome, rundir, env):
        import rt_stand
        self.station = station
        self.api = lambda req: rt_stand.api_call(api_port, req)
        d = os.path.join(rundir, f'page-{station}')
        os.makedirs(d, exist_ok=True)
        self.log = open(os.path.join(d, 'chromium.log'), 'ab')
        self.cdp = BrowserCDP(chrome, f'http://127.0.0.1:{web_port}/', os.path.join(d, 'profile'), self.log)
        self.cdp.open()

    def walk(self, fn):
        kiosk_ready(self.cdp, 60)
        return fn(KioskHome(self.cdp))

    def close(self):
        self.cdp.close()
        self.log.close()


def _step(label, result, seconds, evidence, station=None, kind='check'):
    st = {'line': None, 'kind': kind, 'label': label, 'result': result, 'seconds': round(seconds, 1), 'evidence': evidence}
    if station:
        st['station'] = station
    return st


def _rt_phase(summary, name, out):
    p = {'name': name, 'result': 'pass', 'seconds': 0, 'steps': [], 't0': time.time()}
    summary['phases'].append(p)
    out(f'==== {name}')
    return p


def _rt_close(p, summary, reason=None):
    p['seconds'] = round(time.time() - p.pop('t0', time.time()), 1)
    bad = next((s for s in p['steps'] if s['result'] == 'fail'), None)
    if bad:
        p['result'] = 'fail'
        if summary['first_failure'] is None:
            summary['first_failure'] = {'phase': p['name'], 'walk': None, 'step': bad['label'],
                                        'reason': reason or (bad['evidence'][0] if bad['evidence'] else 'failed'),
                                        'last_event': None}
    return bad is None


def run_preflight(ios, v, service, summary, out, t2=False, stations=RT_PAIR):
    """PREFLIGHT: each named check once, in order; the first failure stops it. True when all passed."""
    p = _rt_phase(summary, 'PREFLIGHT', out)
    for station, name, arg in preflight_checks(v, service, t2, stations):
        t0 = time.time()
        try:
            if name == 'identity':                   # the core's API only: no step on the station's host
                want, svc = arg.split(' ', 1)
                arg = f'{len(want)} chars {svc}'
                res, ev = identity_check(ios[station].api, svc, want)
            else:
                res, ev = run_check(ios[station], name, arg)
        except (OSError, ValueError, RuntimeError, TimeoutError) as e:
            res, ev = 'fail', [mask(f'{type(e).__name__}: {e}')[:300]]
        mid = getattr(ios[station], 'manifest_id', None)
        if mid:
            summary['versions']['manifest'][station] = mid
        p['steps'].append(_step(f'{name} {arg}'.strip(), res, time.time() - t0, ev, station))
        out(mask(f'{res.upper():4} check {station} {name} {arg}'.rstrip()))
        for e in ev:
            out(mask(f'        | {e}'))
        if res == 'fail':
            break
    return _rt_close(p, summary)


def _rt_start(tier, name, summary_dir):
    summary = _tier_summary(tier, name)
    rundir = os.path.join(summary_dir, 'runs', summary['run_id'])
    os.makedirs(rundir, exist_ok=True)
    summary['logs'] = [rundir]
    return summary, rundir


def _rt_refuse(summary, summary_dir, stem, reason):
    summary.update(result='fail', ended=summary['run_id'], seconds=0,
                   first_failure={'phase': None, 'walk': None, 'step': None, 'reason': reason, 'last_event': None})
    write_summary(summary, summary_dir, stem)
    raise WalkError(reason)


def _rt_end(summary, summary_dir, stem, started, out):
    for p in summary['phases']:
        if 't0' in p:                 # a phase an interrupt or a driver error left open
            _rt_close(p, summary)
    failed = summary['first_failure'] is not None or any(p['result'] == 'fail' for p in summary['phases'])
    summary['result'] = 'fail' if failed else 'pass'
    summary['ended'] = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())
    summary['seconds'] = round(time.time() - started, 1)
    try:
        summary['versions']['commits']['runner'] = subprocess.run(['git', '-C', REPO, 'rev-parse', '--short', 'HEAD'],
                                                                  capture_output=True, text=True).stdout.strip()
    except OSError:
        pass
    write_summary(summary, summary_dir, stem)
    out(f'{summary["result"].upper()} {summary["suite"]} ({summary["tier"]}) in {summary["seconds"]:.0f} s: '
        f'{os.path.join(summary_dir, stem + ".txt")}')
    return failed


def _rt_logdir():
    # The tunnels' ssh.log, removed when the run ends; their sockets go in StationIO's tunnel_dir().
    d = os.path.join(os.path.expanduser('~/.cache/agent-walk'), f'rt{os.getpid()}')
    os.makedirs(d, mode=0o700, exist_ok=True)
    return d


def _learn_all(ios, out, stations=RT_PAIR):
    for st in stations:
        learn_or_fail(ios[st].api, out=out)


def station_preflight(tier, stations, summary, summary_dir, stem):
    import station_read
    lines = []
    if station_read.deploy_check([], lines.append, tier, stations):
        _rt_refuse(summary, summary_dir, stem, lines[0])
    if tier == 'T3' and (not shutil.which('npx') or not os.access(
            os.path.join(GALE_WEB, 'node_modules/.bin/playwright'), os.X_OK)):
        _rt_refuse(summary, summary_dir, stem, 'REFUSED: T3: Playwright or npx missing: install gale-web dependencies')


def station_refusal(tier, summary, out):
    failure = summary['first_failure'] or {}
    reason = failure.get('step') or failure.get('reason') or 'station state unavailable'
    for phase in summary['phases']:
        for step in phase['steps']:
            if step['result'] == 'fail' and step.get('station'):
                reason = f"{step['station']} failed {reason}"
                break
    out(mask(f'REFUSED: {tier}: {reason}: correct station state and retry T2'))
    return 2


def run_t2(variables=None, summary_dir=None, stem='last', out=print, station=None, preflight_only=False):
    """T2: deploy verify and the named preflight checks on both stations, or on station alone (the other one
    is not reached). Only full T2 recovers drift and grants. 0 pass, 2 refused, 3 driver error."""
    summary_dir = summary_dir or os.path.join(REPO, 'local', 'test-results', 'T2')
    if station is not None and station not in RT_PAIR:
        raise WalkError(f'--station is one of {", ".join(RT_PAIR)}')
    stations = RT_PAIR if station is None else (station,)
    summary, rundir = _rt_start('T2', 'T2 deploy verify and preflight' + (f' ({station} only)' if station else ''),
                                summary_dir)
    v = rt_values(variables)
    missing = [n for n in RT_NEEDS if n not in v]
    if missing:
        _rt_refuse(summary, summary_dir, stem, f'refused before the first step: {", ".join(missing)} not given '
                                               f'(--set NAME=..., or {SUITE_ENV_PREFIX}NAME in the environment)')
    station_preflight('T2', stations, summary, summary_dir, stem)
    # the addresses the checks name: masked even when the station holding one is not read
    learn_values(v[n] for n in RT_NEEDS)
    started, logdir = time.time(), _rt_logdir()
    ios = {st: StationIO(st, logdir=logdir) for st in stations}
    driver_error = refused = False
    lines = []
    try:
        _learn_all(ios, lines.append, stations)
        run_preflight(ios, v, rt_service(ios, v, stations), summary, lines.append, t2=not preflight_only, stations=stations)
    except _NoService as e:
        refused = True
        summary['first_failure'] = {'phase': 'PREFLIGHT', 'walk': None, 'step': None, 'reason': str(e), 'last_event': None}
    except DriverError as e:
        driver_error = True
        summary['first_failure'] = summary['first_failure'] or {'phase': 'PREFLIGHT', 'walk': None, 'step': None,
                                                                'reason': mask(f'driver error: {e}')[:300], 'last_event': None}
    finally:
        for x in ios.values():
            x.close()
        shutil.rmtree(logdir, ignore_errors=True)
    failed = _rt_end(summary, summary_dir, stem, started, lines.append)
    if not driver_error and (refused or failed):
        # Keep recovery evidence visible even when a later check refuses the run.
        for phase in summary['phases']:
            for step in phase['steps']:
                for line in step['evidence']:
                    if line.startswith(('FINDING ', 'WALK ')):
                        out(mask(line))
        if summary['first_failure'].get('step') in ('ale', 'frontend'):
            out(mask(summary['first_failure']['reason']))
        return station_refusal('T2', summary, out)
    for line in lines:
        out(line)
    return 3 if driver_error else 0


def mask_tree(d):
    """Every text file the round trip wrote under d, rewritten through the mask (it writes the stations'
    names); a picture cannot be masked, so none is kept. Returns how many files it masked."""
    n = 0
    for root, _dirs, files in os.walk(d):
        for f in files:
            p = os.path.join(root, f)
            if f.endswith(('.png', '.jpg', '.jpeg', '.webm', '.zip')):
                os.remove(p)
                continue
            try:
                with open(p, encoding='utf-8') as fh:
                    text_ = fh.read()
            except (UnicodeDecodeError, OSError):
                os.remove(p)
                continue
            with open(p, 'w', encoding='utf-8') as fh:
                fh.write(mask(text_))
            n += 1
    return n


def t3_argv():
    return ['npx', 'playwright', 'test', '-c', 'playwright.roundtrip.config.ts', '--grep', T3_TEST,
            '--timeout', str(T3_PW_TIMEOUT_MS)]


_ADDR_OK = re.compile(r'[A-Z0-9-]{1,16}')


def _file_addresses(entry):
    """An identity_get entry's addresses as the core reads them: @ taken off, upper case, valid
    station names only, no repeats (core.cpp identity_addresses)."""
    out = []
    for a in entry.get('addresses') or []:
        a = str(a).replace('@', '').upper()
        if _ADDR_OK.fullmatch(a) and a not in out:
            out.append(a)
    return out


def resolve_addresses(ask):
    """Each service's address as the core resolves it (phoenix_nest_mars core.cpp:305-327,
    service_address): ({service: (address, others, from_file)}, call), for every service identity_get
    names plus, by the caller, any other through `call`. A service whose table names an identity file
    sends from that file's first valid address ('' when the file is not there or holds none: the core
    refuses to send); a service whose table names none sends from the station's call."""
    call = str(ask({'cmd': 'status'}).get('station') or '')
    r = ask({'cmd': 'identity_get'})
    if r.get('ok') is not True:
        raise DriverError(f'identity_get: {r.get("error") or "no answer"}')
    files = {}
    for e in r.get('identities') or []:
        sv = e.get('service') or e.get('world')
        addrs = _file_addresses(e)
        ok = e.get('file_found', True) and addrs
        files[sv] = (addrs[0] if ok else '', addrs[1:] if ok else addrs, True)
    return files, call


def service_address(ask, service):
    """The address a station's core sends from in one service, read from the core: (address, others, call).

    A station has a call and, in each service it works, an address of its own, possibly several
    (MIL-STD-188-141B Appendix A, A.4.3.2 "Self address memory", p. 59: a station stores and employs
    its own self address(es); A.5.5.4.3.8, p. 137: a station may be called by different addresses).
    The core sends a service's traffic from that service's address: the first address of the identity
    file its table names, with any @ taken off, else the station's call for a table that names none
    (phoenix_nest_mars core.cpp service_address; docs/api.md, Services, "Each service's address on a
    send"). identity_get {} lists every service that has an identity file. status.station is the
    call (the frame's name and its message ids), never an address in a service that has a file.
    `others` are the service's further addresses, which the core does not send from. address is ''
    when the core would refuse to send (no file there, or no address in it)."""
    files, call = resolve_addresses(ask)
    addr, others, _ = files.get(service, (call, [], False))
    return addr, others, call


def identity_check(ask, service, want):
    """T2's "identity conforms to the core" (ROADMAP 4.1 rule 11), read through the core's API only (status, services_list,
    identity_get): (a) every worked service resolves an address by the core's rule (core.cpp:305-327),
    (b) no two worked services resolve to the same address, (c) the address the run uses for its
    service, `want`, is one of that service's addresses. A service whose table names no identity file
    sends from the station call; that is the core's rule, reported, not a failure. (result, evidence)."""
    try:
        files, call = resolve_addresses(ask)
        sl = ask({'cmd': 'services_list'})
    except (DriverError, OSError, ValueError, RuntimeError, TimeoutError) as e:
        return 'fail', [mask(f'{type(e).__name__}: {e}')[:300]]
    if sl.get('ok') is not True:
        return 'fail', [mask(f'services_list: {sl.get("error") or "no answer"}')]
    worked = [x.get('service') or x.get('world') for x in sl.get('services') or [] if x.get('worked') is True]
    ev, bad, got = [], [], {}
    for sv in worked:
        if sv in files:
            addr, others, _ = files[sv]
            if not addr:
                bad.append(f'{sv}: its table names an identity file, and it resolves no address (the core refuses to send)')
                continue
            lengths = ', '.join(str(len(a)) for a in [addr, *others])
            ev.append(f'{sv}: identity address lengths (send first): {lengths}')
        else:
            addr = call
            if not addr:
                bad.append(f'{sv}: its table names no identity file, and the station has no call')
                continue
            ev.append(f'{sv}: sends from the station call ({len(addr)} chars) (table names no identity file)')
        got.setdefault(addr, []).append(sv)
    for addr, svs in got.items():
        if len(svs) > 1:
            bad.append(f'{" and ".join(svs)} resolve to one address ({len(addr)} chars)')
    if service not in worked:
        bad.append(f'{service}, the run\'s service, is not worked here')
    elif service in [x for svs in got.values() for x in svs]:
        mine = next(a for a, svs in got.items() if service in svs)
        if mine != want and (service not in files or want not in files[service][1]):
            bad.append(f'{service} does not hold the address the run uses ({len(want)} chars)')
    return ('fail' if bad else 'pass'), [mask(x) for x in bad + ev]


def address_step(ask, service, want, var, station=None):
    """SETUP's check that a station sends from the address the other's book holds for it, in the
    run's service: (step, call, address)."""
    t0 = time.time()
    addr, others, call = service_address(ask, service)
    same = bool(addr) and addr == want
    also = f' (its other {service} address(es), not sent from: {" ".join(others)})' if others else ''
    ev = [mask(f'{service} address {addr or "none: the core would refuse to send"}{also}: '
               f'{"the same as" if same else "not"} {var}, the address the preflight found in the other\'s book; '
               f'station call {call or "none"}')]
    return _step('station address', 'pass' if same else 'fail', time.time() - t0, ev, station), call, addr


def t3_env(ios, names, service, rundir, addrs=None, pair=RT_PAIR):
    """The T3 test's environment: each station's line API and kiosk relay, as this run reaches them
    (its own sockets on the station it runs on, an ssh forward to the other); the kiosk origin, which
    the relay attaches to; each station's call as its core reports it, which the frame shows and its
    message ids start with (GALE_A, GALE_B); and its address in the run's service, which the other
    types in To and the receipt names (GALE_A_ADDR, GALE_B_ADDR). pair: (A, B), the sender first; T3's
    is RT_PAIR, and the ALE leg's is its caller and the called station (tools/ale_leg.py)."""
    a, b = (ios[st] for st in pair)
    addrs = addrs or names
    origin = KIOSK_ORIGIN.rstrip('/')
    return dict(os.environ, GALE_RT_OUT=os.path.join(rundir, 'roundtrip'), GALE_RT_JSON=os.path.join(rundir, 'report.json'),
                GALE_A=names[pair[0]], GALE_B=names[pair[1]], GALE_A_ADDR=addrs[pair[0]],
                GALE_B_ADDR=addrs[pair[1]], GALE_A_URL=origin, GALE_B_URL=origin,
                GALE_A_API=str(a.port), GALE_B_API=str(b.port), GALE_A_RELAY=a.kiosk, GALE_B_RELAY=b.kiosk,
                GALE_RT_SERVICE=service)


class _Stop(Exception):
    """T3 stops before the round trip: a phase failed or a station refused (its record says which)."""


# ---- T3: Har's order to air, measured (docs/test-procedure.md, section 4) ---------------------------
# Each send the run made through the 857Draws unit carries its phase times on Har's gale-rx status.last
# (unit_times: docs/station-controller.md, "What the controller does in gale-key's place"). T3 reads them
# after the round trip, from its own frames: no extra key and no extra ssh to the Pi. It measures and
# passes, always: it is never a gate.
ORDER_TO_AIR = "Har's order to air (measured; never a gate)"
UNIT_STATION = RT_PAIR[1]          # Har: its radio is the 857Draws unit
# draws-txwav's player (its tx line, carried on unit_times): the held-open device says when its first frame reached
# the DAC; aplay's play_start is when aplay was started, before its device open and buffer fill
PLAYER_WORDS = {'held': "the held player's first frame at the DAC", 'aplay': 'aplay started'}
_UTC_MS = re.compile(r'(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})\.(\d{3})Z')


def utc_seconds(text):
    """A UTC time to the millisecond (YYYY-MM-DDTHH:MM:SS.mmmZ, gale-rx's and draws-txwav's form) as
    seconds since the epoch; None for anything else."""
    m = _UTC_MS.fullmatch(text) if isinstance(text, str) else None
    if not m:
        return None
    try:
        return calendar.timegm(time.strptime(m.group(1), '%Y-%m-%dT%H:%M:%S')) + int(m.group(2)) / 1000
    except ValueError:
        return None


def unit_sends(status):
    """The unit_times of each send in a gale-rx status's last (newest first), oldest first."""
    last = (status or {}).get('last') if isinstance(status, dict) else None
    return [e['unit_times'] for e in reversed(last or [])
            if isinstance(e, dict) and isinstance(e.get('unit_times'), dict) and e['unit_times'].get('order')]


def order_to_air(ut):
    """One send's phases, in milliseconds from its order on Har: (numbers, lines). The Pi's times are on
    the Pi's clock and the rest on Har's, so a phase that crosses the two carries their offset."""
    o = utc_seconds(ut.get('order'))

    def ms(key):
        v = utc_seconds(ut.get(key))
        return None if v is None or o is None else round((v - o) * 1000)
    n = {k: ms(k) for k in ('gate_end', 'send_start', 'copy_end', 'ptt_order', 'ptt_on', 'play_start', 'ptt_off', 'send_end')}
    n['off_to_end'] = None if n['ptt_off'] is None or n['send_end'] is None else n['send_end'] - n['ptt_off']
    n['ptt_to_audio'] = None if n['ptt_on'] is None or n['play_start'] is None else n['play_start'] - n['ptt_on']
    n['player'] = ut.get('player') if ut.get('player') in PLAYER_WORDS else None
    n['audio_s'] = ut.get('audio_s') if isinstance(ut.get('audio_s'), (int, float)) else None

    def at(k, what, none):
        return f'{what}: +{n[k]} ms' if n[k] is not None else f'{what}: {none}'
    ssh = {'held': ', held-open ssh', 'plain': ', plain ssh'}.get(ut.get('ssh'), '')
    who = PLAYER_WORDS.get(n['player'], 'the player not named')
    if n['play_start'] is None:
        play = 'play start: not in the tx line (a draws-txwav before the play stamp)'
    else:
        play = f"play start (the Pi, {who}): +{n['play_start']} ms" + \
            (f"; PTT on to audio: {n['ptt_to_audio']} ms" if n['ptt_to_audio'] is not None else '')
    ptt = f'{n["ptt_on"]} ms' if n['ptt_on'] is not None else 'not known'
    aud = f'{n["play_start"]} ms' if n['play_start'] is not None else 'not in the tx line'
    lines = [f'send ordered {ut.get("order")} (Har)' + (f', {n["audio_s"]:.2f} s of audio' if n['audio_s'] is not None else '') + ssh,
             at('gate_end', "DUMMY LOAD attestation read back (gale-rx gate_sync's end, Har)", 'not read (a dry run, or refused)'),
             at('send_start', 'draws-send started (Har)', 'not run'),
             at('copy_end', "draws-send copy's end (Har)", 'not logged') if n['copy_end'] is not None else
             "draws-send copy's end: not logged",
             at('ptt_order', 'PTT order (the Pi)', 'not in the tx line'),
             at('ptt_on', 'PTT on (the Pi)', 'not in the tx line'),
             play,
             at('send_end', 'mv and draws-txwav order ended, after PTT off (draws-send exit, Har)', 'not known'),
             (f"the Pi's PTT off to draws-send's end: {n['off_to_end']} ms (negative: the Pi's clock runs ahead of Har's)"
              if n['off_to_end'] is not None else "the Pi's PTT off to draws-send's end: not known"),
             f'total, order to PTT on: {ptt}; order to audio start: {aud}']
    return n, lines


def unit_answers(status):
    """The unit_times of each ALE answer frame the radio head sent, from a gale-rx status's ale.last (newest first;
    each answer's outcomes carry the same times, taken once), oldest first."""
    last = ((status or {}).get('ale') or {}).get('last') if isinstance(status, dict) else None
    out, seen = [], set()
    for e in reversed(last or []):
        ut = e.get('unit_times') if isinstance(e, dict) and e.get('role') == 'called' else None
        if isinstance(ut, dict) and ut.get('order') and ut['order'] not in seen:
            seen.add(ut['order'])
            out.append(ut)
    return out


def answer_line(ut, when=''):
    """One ALE answer frame's phases on one line, in milliseconds from its order on Har (order_to_air's numbers)."""
    n, _ = order_to_air(ut)

    def at(k, none):
        return f'+{n[k]} ms' if n[k] is not None else none
    ssh = {'held': ', held-open ssh', 'plain': ', plain ssh'}.get(ut.get('ssh'), '')
    player = f', {n["player"]}' if n['player'] else ''
    audio = (f', play start (the Pi{player}) {at("play_start", "")}, PTT on to audio {n["ptt_to_audio"]} ms'
             if n['ptt_to_audio'] is not None else '')
    stages = ''.join(f'{label} +{n[k]} ms, ' for k, label in (('copy_end', 'copy end'), ('ptt_order', 'PTT order'))
                     if n[k] is not None)
    return (f'ALE answer frame ordered {ut.get("order")} (Har){when}{ssh}: attestation read back '
            f'{at("gate_end", "not read")}, draws-send started {at("send_start", "not run")}, '
            f'{stages}PTT on (the Pi) '
            f'{at("ptt_on", "not in the tx line")}{audio}, draws-send ended {at("send_end", "not known")}; the Pi\'s PTT '
            f'off to draws-send\'s end {n["off_to_end"] if n["off_to_end"] is not None else "not known"} ms')


def unit_orders_now(io):
    """The orders already in a station's gale-rx status.last and its ALE answers, or None when it cannot be read."""
    try:
        st = io.ctl_status()
        return {u['order'] for u in unit_sends(st) + unit_answers(st)}
    except (DriverError, OSError, ValueError, RuntimeError, TimeoutError):
        return None


def record_order_to_air(summary, io, before, since, out=print):
    """ORDER_TO_AIR, one phase that always passes: each send of this run (an order not in `before`, the
    orders read before the round trip; with none read, an order at or after `since`) as its lines."""
    p = {'name': ORDER_TO_AIR, 'result': 'pass', 'seconds': 0, 'steps': []}
    summary['phases'].append(p)
    summary['order_to_air'] = []
    out(f'==== {ORDER_TO_AIR}')
    answers = []
    try:
        st = io.ctl_status()
        sends, answers = unit_sends(st), unit_answers(st)
    except (DriverError, OSError, ValueError, RuntimeError, TimeoutError) as e:
        sends, why = None, mask(f'{type(e).__name__}: {e}')[:200]

    def this_run(u):
        return u['order'] not in before if before is not None else (utc_seconds(u['order']) or 0) >= since
    if sends is not None:
        sends = [u for u in sends if this_run(u)]
    lines = [f'not read: {UNIT_STATION} gale-rx status ({why})'] if sends is None else \
        ['no send through the 857Draws unit in this run'] if not sends else []
    for u in sends or []:
        n, ls = order_to_air(u)
        summary['order_to_air'].append(dict(n, order=u.get('order')))
        lines += ls
    # Har's ALE answer frames, as far as its status shows them (the ale grant's one frame; docs/station-controller.md,
    # "The called station's answer on a radio head"): this run's, one line each; with none, the newest before it.
    if sends is not None:
        mine = [u for u in answers if this_run(u)]
        summary['order_to_air_answers'] = [dict(order_to_air(u)[0], order=u.get('order')) for u in mine]
        lines += [answer_line(u) for u in mine]
        if not mine:
            lines.append('no ALE answer frame through the 857Draws unit in this run')
            if answers:
                lines.append(answer_line(answers[-1], ', before this run'))
    for x in lines:
        p['steps'].append(_step(x, 'pass', 0, [], UNIT_STATION, kind='measure'))
        out(mask(f'     {x}'))
    return p


def run_t3(variables=None, summary_dir=None, out=print):
    """T3: on the air, into the dummy loads, only as gale-roundtrip.service. RESTORE always runs once
    past the refusals. 0 pass, 1 fail, 2 refused (outside the unit, a value missing, dummy load not
    confirmed), 3 driver error or interrupted."""
    summary_dir = summary_dir or (STATE_DIR if under_unit() else os.path.join(REPO, 'local', 'test-results', 'T3'))
    summary, rundir = _rt_start('T3', 'T3 round trip on the air (e2e-roundtrip)', summary_dir)
    if not under_unit():
        _rt_refuse(summary, summary_dir, 'last',
                   f'refused before the first step: an on-air run starts only as {SUITE_UNIT} (systemctl start, or the '
                   f'kiosk Run test entry); run t2 --preflight-only here for the read-only preflight (ROADMAP 4.1 rule 9)')
    v = rt_values(variables)
    missing = [n for n in RT_NEEDS if n not in v]
    if missing:
        _rt_refuse(summary, summary_dir, 'last', f'refused before the first step: {", ".join(missing)} not given '
                                                 f'({SUITE_ENV_PREFIX}NAME in the unit\'s env file)')
    station_preflight('T3', RT_PAIR, summary, summary_dir, 'last')
    lines = []
    report, out = out, lines.append
    started, logdir = time.time(), _rt_logdir()
    ios = {st: StationIO(st, logdir=logdir) for st in RT_PAIR}
    before, refused, interrupted, driver_error = {}, [], [], False

    def on_signal(signum, _frame):
        interrupted.append(signum)
        raise KeyboardInterrupt
    prev = {s: signal.signal(s, on_signal) for s in (signal.SIGINT, signal.SIGTERM)}

    def fail_driver(e, phase):
        nonlocal driver_error
        driver_error = True
        summary['first_failure'] = summary['first_failure'] or {'phase': phase, 'walk': None, 'step': None,
                                                                'reason': mask(f'driver error: {e}')[:300], 'last_event': None}
    phase = 'PREFLIGHT'
    try:
        try:
            _learn_all(ios, out)
            try:
                service = rt_service(ios, v)
            except _NoService as e:
                refused.append('service')
                summary['first_failure'] = {'phase': 'PREFLIGHT', 'walk': None, 'step': None, 'reason': str(e), 'last_event': None}
                raise _Stop from None
            if not run_preflight(ios, v, service, summary, out):
                refused.append('preflight')
                raise _Stop
            phase = 'SETUP'
            p = _rt_phase(summary, 'SETUP', out)
            for st in RT_PAIR:                       # the dummy load: read only, never renewed or supplied
                t0 = time.time()
                res, ev = run_check(ios[st], 'dummy', '')
                p['steps'].append(_step('dummy', res, time.time() - t0, ev, st))
                out(mask(f'{res.upper():4} check {st} dummy'))
                if res == 'fail':
                    refused.append(st)
            if refused:
                _rt_close(p, summary, reason=f'{DUMMY_REFUSED}: {", ".join(refused)}')
                raise _Stop
            out = report
            for line in lines:
                out(line)
            lines.clear()
            for st in RT_PAIR:
                t0 = time.time()
                before[st] = services_now(ios[st])
                p['steps'].append(_step('services read', 'pass', time.time() - t0, [mask(f'services {before[st]}')], st))
                t0 = time.time()
                keys = kiosk_home(ios[st], out)
                p['steps'].append(_step('home', 'pass', time.time() - t0, [f'pressed {" ".join(keys) or "nothing"}'], st))
            # Station A works the run's service alone, so its transmitter parks on that service's send
            # channel (the stage 3 suite's SETUP); it stays so after the run (rule 12: RESTORE puts nothing back).
            a = RT_PAIR[0]
            t0 = time.time()
            try:
                keys = kiosk_pick(ios[a], {service}, only_off=True, out=out)
                p['steps'].append(_step('services set to the run\'s service alone', 'pass', time.time() - t0,
                                        [f'pressed {" ".join(keys) or "nothing: already so"}'], a))
            except DriverError as e:
                p['steps'].append(_step('services set to the run\'s service alone', 'fail', time.time() - t0, [mask(str(e))[:300]], a))
                _rt_close(p, summary)
                raise _Stop from None
            t0 = time.time()
            res, ev = run_check(ios[a], 'park', service)
            p['steps'].append(_step(f'park {service}', res, time.time() - t0, ev, a))
            out(mask(f'{res.upper():4} check {a} park {service}'))
            if res == 'fail':
                _rt_close(p, summary)
                raise _Stop
            names, addrs = {}, {}
            for st in RT_PAIR:                       # read after SETUP: each address is what the other types
                step, names[st], addrs[st] = address_step(ios[st].api, service, v[f'{st.upper()}_ADDR'],
                                                          f'{SUITE_ENV_PREFIX}{st.upper()}_ADDR', st)
                p['steps'].append(step)
            if not _rt_close(p, summary):
                raise _Stop
            phase = 'ROUND TRIP'
            env = t3_env(ios, names, service, rundir, addrs)
            unit_before, unit_since = unit_orders_now(ios[UNIT_STATION]), time.time()
            pw = _check('playwright: e2e-roundtrip, T3', t3_argv(), GALE_WEB, rundir, env=env,
                        timeout=T3_PW_TIMEOUT_MS // 1000 + 120)
            _fold_roundtrip(summary, os.path.join(rundir, 'roundtrip'), ('t3',), pw)
            t3_link_quality(summary, os.path.join(rundir, 'roundtrip', 't3.json'), out)
            record_order_to_air(summary, ios[UNIT_STATION], unit_before, unit_since, out)
        except _Stop:
            pass
        except KeyboardInterrupt:
            interrupted.append('interrupt')
            summary['first_failure'] = summary['first_failure'] or {'phase': phase, 'walk': None, 'step': None,
                                                                    'reason': 'interrupted', 'last_event': None}
        except DriverError as e:
            fail_driver(e, phase)
        except (OSError, ValueError, RuntimeError, TimeoutError) as e:
            fail_driver(f'{type(e).__name__}: {e}', phase)
        finally:
            # RESTORE, always: both kiosks home, and the services each works read and recorded.
            after, p = {}, None
            try:
                p = _rt_phase(summary, 'RESTORE', out)
                # No screen was touched on a preflight refusal. Do not wait for kiosk recovery.
                for st in (() if refused else RT_PAIR):
                    t0 = time.time()
                    try:
                        keys = kiosk_home(ios[st], out)
                        p['steps'].append(_step('home', 'pass', time.time() - t0, [f'pressed {" ".join(keys) or "nothing"}'], st))
                    except (DriverError, OSError, RuntimeError, TimeoutError) as e:
                        p['steps'].append(_step('home', 'fail', time.time() - t0, [mask(str(e))[:300]], st))
                    if st not in before:
                        continue
                    # ROADMAP 4.1 rule 12: the station setup stays as the run leaves it, until Alex says
                    # otherwise. SETUP's services edit is not put back; what each station works is recorded.
                    t0 = time.time()
                    try:
                        after[st] = services_now(ios[st])
                        ok, ev = True, [mask(f'services before {before[st]}, after {after[st]} (kept: rule 12)')]
                    except (DriverError, OSError, RuntimeError, TimeoutError) as e:
                        ok, ev = False, [mask(str(e))[:300]]
                    p['steps'].append(_step('services read', 'pass' if ok else 'fail', time.time() - t0, ev, st))
                ok = _rt_close(p, summary)
            except KeyboardInterrupt:
                interrupted.append('interrupt')
                p = p or _rt_phase(summary, 'RESTORE', out)
                p['steps'].append(_step('restore', 'fail', 0, ['interrupted']))
                ok = _rt_close(p, summary)
            summary['restore'] = {'result': 'pass' if ok else 'fail', 'before': mask(json.dumps(before)) if before else None,
                                  'after': mask(json.dumps(after)) if before else None}
    finally:
        for x in ios.values():
            x.close()
        for s, h in prev.items():
            signal.signal(s, h)
        shutil.rmtree(logdir, ignore_errors=True)
        mask_tree(rundir)
    failed = _rt_end(summary, summary_dir, 'last', started, out)
    if refused and not (interrupted or driver_error):
        return station_refusal('T3', summary, report)
    for line in lines:
        report(line)
    if interrupted or driver_error:
        return 3
    return 1 if failed else 0


# Only the core arrival timeout is an air miss. These same steps also check screen and receipt contents.
T3_AIR_STEPS = {
    "B's inbox shows it": ('message', 'A sends to B', "A's outbox follows the core", r"the core has \S+ in"),
    "A's outbox shows the receipt": ('receipt', 'B sends the receipt', "B's core has the receipt out", r"the core has the receipt for \S+"),
}


def t3_link_quality(summary, result_file, out=print, pair=RT_PAIR):
    """Judge only the failed leg's own send and keep its timing and reason in last.txt."""
    try:
        with open(result_file, encoding='utf-8') as fh:
            r = json.load(fh)
    except (OSError, ValueError):
        return None
    bad = next((x for x in r.get('steps') or [] if isinstance(x, dict) and not x.get('ok')), None)
    m = re.fullmatch(r"leg ([12]): (.+)", str((bad or {}).get('name') or ''))
    if not m or m.group(2) not in T3_AIR_STEPS or sum(1 for x in r['steps'] if not x.get('ok')) != 1:
        return None
    leg = int(m.group(1))
    kind, send, sent, wait = T3_AIR_STEPS[m.group(2)]
    ff = summary.get('first_failure') or {}
    if ff.get('step') != bad['name'] or not re.search(rf": {wait}: not within \d+ ms(?:;|$)", bad.get('error') or ''):
        return None
    a, b = pair if leg == 1 else pair[::-1]
    sender, receiver = (a, b) if kind == 'message' else (b, a)
    steps = {x['name']: x for x in r['steps'] if x['ok']}
    what = f"T3 leg {leg}: the {kind} did not arrive ({m.group(2)})"
    got, why = lq.judge_send(sender, receiver, what, steps.get(f'leg {leg}: {send}', {}),
                             steps.get(f'leg {leg}: {sent}', {}), bad.get('end_ms'))
    if not got:
        ff['reason'] += f"; {why}"
        return None
    summary['link_quality_reason'] = ff['reason']
    summary['first_failure'] = None
    for p in summary['phases']:
        if p['name'].startswith('both ways, both kiosks through their relays') or p['name'] == 'playwright':
            p['result'] = 'pass'
            for st in p['steps']:
                if st['result'] == 'fail':
                    st['result'] = 'pass'
                    st['label'] += ' (LINK QUALITY, to test on air, #190)'
    summary.setdefault('link_quality', []).append(got)
    out(got)
    return got


def _roundtrip_step(rt_out, name, step):
    """True when the round-trip result rt_out/<name>.json (roundtrip.spec.ts save()) holds the step named step,
    passed. A walk that never ran the step, or wrote no result, is False."""
    try:
        with open(os.path.join(rt_out, f'{name}.json'), encoding='utf-8') as fh:
            r = json.load(fh)
    except (OSError, ValueError):
        return False
    return any(isinstance(x, dict) and x.get('name') == step and x.get('ok') is True for x in r.get('steps') or [])


def _fold_roundtrip(summary, rt_out, names, pw, prefix=''):
    """Each round-trip result file (e2e-roundtrip/roundtrip.spec.ts save()) as one phase, then the
    Playwright run as its own; the first failed step is the run's first failure."""
    found = False
    titles = {'leg-arq': 'live ARQ data transfer', 'ale-link': 'A to B on the ALE link', 'playwright': 'both ways, both stations on Playwright', 'relay': "A through the kiosk relay's calls",
              'made-to-fail': 'self-check: a step made to fail leaves captures', 't3': 'both ways, both kiosks through their relays'}
    for name in names:
        f = os.path.join(rt_out, f'{name}.json')
        if not os.path.exists(f):
            continue
        found = True
        with open(f, encoding='utf-8') as fh:
            r = json.load(fh)
        self_check = name == 'made-to-fail'
        steps = [{'line': n + 1, 'kind': 'step',
                  'label': x['name'] + (f': {x["note"]}' if x.get('note') else '') + (' (failed on purpose)' if self_check and not x['ok'] else ''),
                  'result': 'pass' if x['ok'] or self_check else 'fail', 'seconds': round(x['ms'] / 1000, 1),
                  'evidence': ([x['error']] if x.get('error') else []) + x.get('captures', [])}
                 for n, x in enumerate(r['steps'])]
        if name == 'ale-link' and prefix == 'controller stand: ':
            mode_table.phase('600S', 'a', steps)
        if name == 'playwright' and prefix:
            mode_table.roundtrip(steps)
        title = prefix + titles[name]
        ok = (not r['ok'] and any(x.get('captures') for x in r['steps'])) if self_check else r['ok']
        summary['phases'].append({'name': f'{title} ({r["adapters"]["a"]} -> {r["adapters"]["b"]})',
                                  'result': 'pass' if ok else 'fail', 'seconds': round(sum(x['ms'] for x in r['steps']) / 1000, 1),
                                  'steps': steps})
        bad = next((x for x in r['steps'] if not x['ok']), None)
        if not ok and bad and not summary['first_failure']:
            summary['first_failure'] = {'phase': title, 'walk': None, 'step': bad['name'], 'reason': mask(bad.get('error') or ''),
                                        'last_event': ', '.join(bad.get('captures', []))}
    if pw['result'] == 'fail' and not summary['first_failure']:
        summary['first_failure'] = {'phase': 'playwright', 'walk': None, 'step': None,
                                    'reason': 'the round-trip spec failed' + ('' if found else ' before any round trip ran'),
                                    'last_event': pw['evidence'][-1]}
    summary['phases'].append({'name': prefix + 'playwright', 'result': pw['result'], 'seconds': pw['seconds'], 'steps': [pw]})


def main_tier(tier, rest):
    core_bin, services_from, use_running, build, summary_dir, stem, variables = None, None, False, True, None, 'last', {}
    station = None
    preflight_only = False
    slot_kind = 'worker'
    modem_bin = None
    payload_modes = standing_routing = emcon = frontend = idle_cpu = aqc = lqa = power = wwv_clock = groundzero = tuner = False
    appa_tx = wid0_poor = channel_gate = channel_full = pair = stand = station_tables = skip_station_tables = False
    only = None
    while rest:
        a = rest.pop(0)
        try:
            if a == '--slot' and tier in ('t0', 't1'):
                slot_kind = rest.pop(0)
                if slot_kind not in ('gate', 'worker', 'choice6'):
                    raise WalkError('--slot takes gate, worker or choice6 (station tables only)')
            elif a == '--core' and tier == 't1':
                core_bin = rest.pop(0)
            elif a == '--services-from' and tier == 't1':
                services_from = rest.pop(0)
            elif a == '--use-running' and tier == 't1':
                use_running = True
            elif a == '--no-build' and tier == 't1':
                build = False
            elif a == '--payload-modes' and tier == 't1':
                payload_modes = True
            elif a == '--standing-routing' and tier == 't1':
                standing_routing = True
            elif a == '--emcon' and tier == 't1':
                emcon = True
            elif a == '--frontend' and tier == 't1':
                frontend = True
            elif a == '--idle-cpu' and tier == 't1':
                idle_cpu = True
            elif a == '--wwv-clock' and tier == 't1':
                wwv_clock = True
            elif a == '--aqc' and tier == 't1':
                aqc = True
            elif a == '--lqa' and tier == 't1':
                lqa = True
            elif a == '--power' and tier == 't1':
                power = True
            elif a == '--tuner' and tier == 't1':
                tuner = True
            elif a == '--groundzero' and tier == 't1':
                groundzero = True
            elif a == '--appa-tx' and tier == 't1':
                appa_tx = True
            elif a == '--wid0-poor' and tier == 't1':
                wid0_poor = True
            elif a == '--channel-gate' and tier == 't1':
                channel_gate = True
            elif a == '--channel-full' and tier == 't1':
                channel_full = True
            elif a == '--station-tables' and tier == 't1':
                station_tables = True
            elif a == '--skip-station-tables' and tier == 't1':
                skip_station_tables = True
            elif a == '--pair' and tier == 't1':
                pair = True
            elif a == '--stand' and tier == 't1':
                stand = True
            elif a == '--only' and tier == 't0':
                only = [x for x in rest.pop(0).split(',') if x]
            elif a == '--list' and tier == 't0':
                print('\n'.join(t0_ids()))
                return 0
            elif a == '--modem-bin' and tier == 't1':
                modem_bin = rest.pop(0)
            elif a == '--set' and tier in ('t2', 't3'):
                k, sep, v = rest.pop(0).partition('=')
                if not sep or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', k):
                    raise WalkError('--set takes NAME=VALUE')
                variables[k] = v
            elif a == '--station' and tier == 't2':
                station = rest.pop(0)
                if station not in RT_PAIR:
                    raise WalkError(f'--station is one of {", ".join(RT_PAIR)}')
            elif a == '--preflight-only' and tier == 't2':
                preflight_only = True
            elif a == '--stem' and tier == 't2':
                stem = rest.pop(0)
                if stem not in ('last', 'preflight'):
                    raise WalkError('--stem is last or preflight')
            elif a == '--summary-dir':
                # Absolute here: Playwright runs from apps/gale-web and would resolve a relative one from there (#93).
                summary_dir = os.path.abspath(rest.pop(0))
            else:
                raise WalkError(f'unknown option {a}')
        except IndexError:
            raise WalkError(f'{a} needs a value') from None
    if tier == 't2':
        return run_t2(variables, summary_dir, stem, station=station, preflight_only=preflight_only)
    if tier == 't3':
        return run_t3(variables, summary_dir)
    if slot_kind == 'choice6' and not station_tables:
        raise WalkError('choice6 slot mode requires --station-tables')
    if tier == 't0':
        preflight.t0(t0_only(only) if only else None)
    else:
        case = t1_case(locals())
        preflight.t1(case, core_bin, services_from, modem_bin, use_running, build)
    if slot_kind != 'choice6':
        preflight.slot(tier.upper())
    with (contextlib.nullcontext() if slot_kind == 'choice6' else
          test_slot.acquire(slot_kind, tier.upper(), out=lambda line: print(line, flush=True))):
        if tier == 't0':
            try:
                with interrupts_raise():
                    return run_t0(summary_dir, only=only)
            except _Interrupted as e:
                print(f'T0 interrupted: {e}', file=sys.stderr)
                return 3
        return run_t1(core_bin, services_from, use_running, build, summary_dir, modem_bin=modem_bin,
                      payload_modes=payload_modes, standing_routing=standing_routing, emcon=emcon, frontend=frontend,
                      idle_cpu=idle_cpu, aqc=aqc, lqa=lqa, power=power, wwv_clock=wwv_clock, groundzero=groundzero,
                      tuner=tuner, appa_tx=appa_tx, wid0_poor=wid0_poor,
                      channel_gate=channel_gate, channel_full=channel_full, pair=pair, stand=stand,
                      station_tables=station_tables, skip_station_tables=skip_station_tables,
                      guard_core=slot_kind == 'choice6')


def main(argv):
    if not argv or argv[0] not in ('t0', 't1', 't2', 't3'):
        print(__doc__)
        return 2
    op, rest = argv[0], argv[1:]
    try:
        return main_tier(op, rest)
    except preflight.Refusal as e:
        print(str(e), file=sys.stderr)
        return 2
    except WalkError as e:
        message = ' '.join(str(e).splitlines())
        if not message.startswith('REFUSED:'):
            message = f'REFUSED: {op.upper()}: {message}: check tier arguments and inputs'
        print(mask(message), file=sys.stderr)
        return 2
    except DriverError as e:
        print(mask(f'driver error: {e}'), file=sys.stderr)
        return 3


if __name__ == '__main__':
    with mode_table.recording(mask) if sys.argv[1:2] == ['t1'] else contextlib.nullcontext():
        sys.exit(main(sys.argv[1:]))
