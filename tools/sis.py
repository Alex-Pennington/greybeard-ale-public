# SPDX-License-Identifier: GPL-3.0-or-later
"""The station controller's STANAG 5066 SIS server (docs/station-controller.md, "The interface to
the networking controller", decision D11 "lean SIS"): the codec for the primitives the controller
uses, and the Unix-socket server that takes them from the core.

Every layout is from STANAG 5066 Annex A, version 1.2 [A]; section and figure numbers are cited at
each one. The byte vectors of the C++ codec (src/s5066_sis.h, tests/s5066_sis_test.cpp) are the
test vectors (tests/test_sis.py). Every multi-byte field is sent most significant byte first
(A.2.2.1, A.2.2.2 Figure A-1(c)).

The server answers bind, unbind and keep-alive itself, rejects what SIS rules out (an unbound
client, a SAP other than the two client SAPs, a U_PDU over the MTU, a mode other than non-ARQ),
and hands each other S_UNIDATA_REQUEST to the controller, which answers it once: a result after the
key, or reject.

The server never waits on a client. It runs in the controller's loop, beside the recording, so
every socket is non-blocking: an answer the socket does not take at once is held for its
connection and written when the socket can take it (wfds), and a client with more than OUT_MAX
bytes held is dropped.

[A] STANAG 5066: Profile for HF Data Communication, Annex A, "Subnetwork Interface Sublayer",
    version 1.2, NATO. Held at msc-handoff/standards/stanag-5066/annexA_v1_2.pdf.
"""
import hashlib
import os
import re
import socket
import stat
import struct
import subprocess
from collections import deque

# ---- the codec ---------------------------------------------------------------------------------

# A.2.2.2, Figures A-1(a) to A-1(c): preamble 0x90 0xEB (the Maury-Styles sequence 0xEB90, low
# byte first), version 0x00, two-byte size of the primitive that follows.
SYNC = b"\x90\xeb"
VERSION = 0x00
HEADER = 5
MAX_BODY = 0xFFFF

# Type numbers: the first byte of each primitive (A.2.2.3 to A.2.2.23).
S_BIND_REQUEST = 1            # A.2.2.3, Figure A-2
S_UNBIND_REQUEST = 2          # A.2.2.4, Figure A-4
S_BIND_ACCEPTED = 3           # A.2.2.5, Figure A-5
S_BIND_REJECTED = 4           # A.2.2.6, Figure A-6
S_UNBIND_INDICATION = 5       # A.2.2.7, Figure A-7
S_MANAGEMENT_MSG_INDICATION = 19  # A.2.2.19, Figure A-19
LOCAL_SENT = 1                 # appliance-local message type
S_KEEP_ALIVE = 17             # A.2.2.18, Figure A-18
S_UNIDATA_REQUEST = 20        # A.2.2.20, Figure A-20
S_UNIDATA_INDICATION = 21     # A.2.2.21, Figure A-21
S_UNIDATA_REQUEST_CONFIRM = 22   # A.2.2.22, Figure A-22
S_UNIDATA_REQUEST_REJECTED = 23  # A.2.2.23, Figure A-23

# S_BIND_REJECTED reasons, A.2.1.4. 0 is not in the table: it stands for "unknown", as the C++
# codec has it.
BIND_REJ_UNKNOWN, BIND_REJ_NO_RESOURCES, BIND_REJ_INVALID_SAP, BIND_REJ_SAP_ALLOCATED = 0, 1, 2, 3
# S_UNIDATA_REQUEST_REJECTED reasons, A.2.1.8 (4 bits). 0: not keyed, for any other reason.
UD_REJ_UNKNOWN, UD_REJ_TTL_EXPIRED, UD_REJ_TOO_LARGE = 0, 1, 4
# 2 and 3, for ARQ (the controller's 5066 node, tools/arq_ctl.py): the far client is not bound on its SAP; the
# far node did not respond.
UD_REJ_DEST_SAP_NOT_BOUND, UD_REJ_NODE_NOT_RESPONDING = 2, 3

# Transmission mode, A.2.2.3 Figure A-3 and A.2.2.28.2 Figure A-29: 0 is "default" (the bind's
# service type) in a U_PDU, 1 ARQ, 2 non-ARQ (broadcast).
TX_DEFAULT, TX_ARQ, TX_NON_ARQ = 0, 1, 2

# A.2.2.28.1: the 4-byte address field. The core writes the size (7) in bits 31-29, the group flag
# in bit 28 and the 28-bit address below it (phoenix_nest_mars src/appliance-core/src/s5066.cpp
# put_address), and reads the group flag and the low 28 bits. ALL_STATIONS is the all-stations
# address, 15.255.255.255.
ALL_STATIONS = 0x0FFFFFFF


def address_field(addr, group=False):
    """The raw 4-byte address field (A.2.2.28.1), in the core's form."""
    return (7 << 29) | (1 << 28 if group else 0) | (addr & 0x0FFFFFFF)


# A.2.1.3: "For general-purpose nodes, the MTU value shall (7) be 2048 bytes."
MTU = 2048
# A.2.2.20 Figure A-20: the TTL's least significant bit is 2 seconds.
TTL_UNIT_S = 2


class SisError(ValueError):
    """A primitive whose bytes do not fit its layout, or of a type this server does not take."""


def frame(body):
    """A.2.2.2: the preamble, the version and the size, then the primitive."""
    if not 1 <= len(body) <= MAX_BODY:
        raise SisError("a primitive is 1 to 65535 bytes")
    return SYNC + bytes([VERSION]) + struct.pack(">H", len(body)) + bytes(body)


def _service_type(st):
    """A.2.2.3 Figure A-3, and A.2.2.28.2 Figure A-29: transmission mode in bits 7-4, delivery
    confirmation in 3-2, delivery order in 1, extended field (not used in a U_PDU) in 0."""
    return ((st.get("tx_mode", 0) & 0x0F) << 4 | (st.get("confirm", 0) & 3) << 2 | (st.get("order", 0) & 1) << 1
            | (st.get("extended", 0) & 1))


def _service_type_from(b, retx_byte):
    """The inverse of _service_type; the minimum number of retransmissions is bits 7-4 of the
    next byte (Figures A-3 and A-29)."""
    return {"tx_mode": b >> 4, "confirm": (b >> 2) & 3, "order": (b >> 1) & 1, "extended": b & 1,
            "retx": retx_byte >> 4}


def bind_request(sap, rank=0, st=None):
    """A.2.2.3 Figure A-2: [SAP ID 7-4 | rank 3-0] [service type] [min. retransmissions 7-4 | not used]."""
    st = st or {}
    return frame(bytes([S_BIND_REQUEST, (sap & 0x0F) << 4 | (rank & 0x0F), _service_type(st),
                        (st.get("retx", 0) & 0x0F) << 4]))


def unbind_request():
    return frame(bytes([S_UNBIND_REQUEST]))  # A.2.2.4 Figure A-4: the type alone


def bind_accepted(sap, mtu=MTU):
    """A.2.2.5 Figure A-5: [SAP ID 7-4 | not used] [MTU, two bytes]."""
    return frame(bytes([S_BIND_ACCEPTED, (sap & 0x0F) << 4]) + struct.pack(">H", mtu))


def bind_rejected(reason):
    return frame(bytes([S_BIND_REJECTED, reason & 0xFF]))  # A.2.2.6 Figure A-6: [reason]


def unbind_indication(reason):
    return frame(bytes([S_UNBIND_INDICATION, reason & 0xFF]))  # A.2.2.7 Figure A-7: [reason]


def keep_alive():
    return frame(bytes([S_KEEP_ALIVE]))  # A.2.2.18 Figure A-18: the type alone


def unidata_request(priority, dest_sap, dest_addr, st, ttl, updu):
    """A.2.2.20 Figure A-20: [priority 7-4 | destination SAP 3-0] [destination address, 4 bytes,
    A.2.2.28.1] [delivery mode, A.2.2.28.2] [min. retransmissions 7-4 | TTL bits 19-16]
    [TTL bits 15-0] [size of U_PDU, two bytes] [U_PDU]. Built by the tests, as the core sends it."""
    return frame(bytes([S_UNIDATA_REQUEST, (priority & 0x0F) << 4 | (dest_sap & 0x0F)])
                 + struct.pack(">I", dest_addr & 0xFFFFFFFF)
                 + bytes([_service_type(st), (st.get("retx", 0) & 0x0F) << 4 | (ttl >> 16) & 0x0F])
                 + struct.pack(">HH", ttl & 0xFFFF, len(updu)) + bytes(updu))


def unidata_indication(priority, dest_sap, dest_addr, tx_mode, src_sap, src_addr, updu):
    """A.2.2.21 Figure A-21: [priority 7-4 | destination SAP 3-0] [destination address, 4 bytes,
    A.2.2.28.1] [transmission mode 7-4 | source SAP 3-0] [source address, 4 bytes] [size of
    U_PDU, two bytes] [U_PDU]. Transmission mode 3 (non-ARQ with errors) would add the error and
    non-received block lists; this server never sends it. The addresses are the raw fields."""
    if tx_mode == 3:
        raise SisError("transmission mode 3 (block lists) is not sent here")
    return frame(bytes([S_UNIDATA_INDICATION, (priority & 0x0F) << 4 | (dest_sap & 0x0F)])
                 + struct.pack(">I", dest_addr & 0xFFFFFFFF)
                 + bytes([(tx_mode & 0x0F) << 4 | (src_sap & 0x0F)])
                 + struct.pack(">IH", src_addr & 0xFFFFFFFF, len(updu)) + bytes(updu))


def _answer(t, high, dest_sap, dest_addr, data):
    return frame(bytes([t, (high & 0x0F) << 4 | (dest_sap & 0x0F)]) + struct.pack(">IH", dest_addr & 0xFFFFFFFF,
                                                                               len(data)) + bytes(data))


def local_sent(updu):
    """Local non-ARQ transmission result. The U_PDU identifies the request."""
    return frame(bytes((S_MANAGEMENT_MSG_INDICATION, LOCAL_SENT)) + updu)


def unidata_confirm(dest_sap, dest_addr, data):
    """A.2.2.22 Figure A-22: [not used 7-4 | destination SAP 3-0] [destination address, 4 bytes]
    [size of the confirmed U_PDU or part, two bytes] [that U_PDU or part]."""
    return _answer(S_UNIDATA_REQUEST_CONFIRM, 0, dest_sap, dest_addr, data)


def unidata_rejected(reason, dest_sap, dest_addr, data):
    """A.2.2.23 Figure A-23: as the confirm, with the reason (A.2.1.8) in bits 7-4 of byte 6."""
    return _answer(S_UNIDATA_REQUEST_REJECTED, reason, dest_sap, dest_addr, data)


def decode(body):
    """One primitive (type byte first) as a dict with its "type"; SisError for a length that does
    not fit the layout, or a type this server does not take."""
    if not body:
        raise SisError("empty primitive")
    t, f = body[0], body[1:]

    def size(n):
        if len(f) != n:
            raise SisError(f"type {t}: length is not {n + 1}")

    if t == S_BIND_REQUEST:
        size(3)
        return {"type": t, "sap": f[0] >> 4, "rank": f[0] & 0x0F, "st": _service_type_from(f[1], f[2])}
    if t in (S_UNBIND_REQUEST, S_KEEP_ALIVE):
        size(0)
        return {"type": t}
    if t == S_BIND_ACCEPTED:
        size(3)
        return {"type": t, "sap": f[0] >> 4, "mtu": struct.unpack(">H", f[1:3])[0]}
    if t in (S_BIND_REJECTED, S_UNBIND_INDICATION):
        size(1)
        return {"type": t, "reason": f[0]}
    if t == S_UNIDATA_REQUEST:
        if len(f) < 11:
            raise SisError("S_UNIDATA_REQUEST: shorter than its 12-byte header")
        n = struct.unpack(">H", f[9:11])[0]
        if n != len(f) - 11:
            raise SisError("S_UNIDATA_REQUEST: the U_PDU size disagrees with the primitive's size")
        return {"type": t, "priority": f[0] >> 4, "dest_sap": f[0] & 0x0F, "dest_addr": struct.unpack(">I", f[1:5])[0],
                "st": _service_type_from(f[5], f[6]), "ttl": (f[6] & 0x0F) << 16 | struct.unpack(">H", f[7:9])[0],
                "updu": bytes(f[11:])}
    if t == S_UNIDATA_INDICATION:
        if len(f) < 12:
            raise SisError("S_UNIDATA_INDICATION: shorter than its 13-byte header")
        if f[5] >> 4 == 3:
            raise SisError("S_UNIDATA_INDICATION: transmission mode 3 (block lists) is not taken here")
        n = struct.unpack(">H", f[10:12])[0]
        if n != len(f) - 12:
            raise SisError("S_UNIDATA_INDICATION: the U_PDU size disagrees with the primitive's size")
        return {"type": t, "priority": f[0] >> 4, "dest_sap": f[0] & 0x0F,
                "dest_addr": struct.unpack(">I", f[1:5])[0], "tx_mode": f[5] >> 4, "src_sap": f[5] & 0x0F,
                "src_addr": struct.unpack(">I", f[6:10])[0], "updu": bytes(f[12:])}
    if t == S_MANAGEMENT_MSG_INDICATION:
        if len(f) < 2 or f[0] != LOCAL_SENT:
            raise SisError("unknown management indication")
        return {"type": t, "data": bytes(f[1:])}
    if t in (S_UNIDATA_REQUEST_CONFIRM, S_UNIDATA_REQUEST_REJECTED):
        if len(f) < 7:
            raise SisError("unidata confirm or reject: shorter than its 8-byte header")
        n = struct.unpack(">H", f[5:7])[0]
        if n != len(f) - 7:
            raise SisError("unidata confirm or reject: the data size disagrees with the primitive's size")
        out = {"type": t, "dest_sap": f[0] & 0x0F, "dest_addr": struct.unpack(">I", f[1:5])[0], "data": bytes(f[7:])}
        if t == S_UNIDATA_REQUEST_REJECTED:
            out["reason"] = f[0] >> 4
        return out
    raise SisError(f"primitive type {t} is not taken here")


class FrameReader:
    """Splits a byte stream into primitive bodies (A.2.2.2). Bytes before a preamble and version,
    and a header whose size is 0, are skipped and counted, as the C++ FrameReader does."""

    def __init__(self):
        self.buf = bytearray()
        self.skipped = 0

    def feed(self, data):
        self.buf += data

    def _header_at(self, i):
        want = SYNC + bytes([VERSION])
        return all(self.buf[i + k] == want[k] for k in range(3) if i + k < len(self.buf))

    def next(self):
        while True:
            i = 0
            while i < len(self.buf) and not self._header_at(i):
                i += 1
            if i:
                self.skipped += i
                del self.buf[:i]
            if len(self.buf) < HEADER:
                return None
            n = self.buf[3] << 8 | self.buf[4]
            if n == 0:
                self.skipped += 1
                del self.buf[:1]
                continue
            if len(self.buf) < HEADER + n:
                return None
            body = bytes(self.buf[HEADER:HEADER + n])
            del self.buf[:HEADER + n]
            return body


# ---- the peer check ----------------------------------------------------------------------------

def peer_pid(conn):
    """The connecting process's pid by SO_PEERCRED (struct ucred: pid, uid, gid), or None."""
    try:
        pid, _, _ = struct.unpack("3i", conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i")))
    except OSError:
        return None
    return pid if pid > 0 else None


# A systemd service unit's name, as core-unit gives it: whole, with its ".service".
UNIT_RE = re.compile(r"^[A-Za-z0-9_@][A-Za-z0-9_.@-]{0,63}\.service$")
SYSTEMCTL_TIMEOUT_S = 10.0


def cgroup_path(data):
    """The cgroup v2 path in the bytes of a /proc/<pid>/cgroup: what follows "0::" on its one such
    line, or None. No v1 hierarchy line is read. A line ends at "\n" and nowhere else: the kernel
    refuses "\n" in a cgroup's name, and no other byte, so "\r" or a form feed may be in a name."""
    if not isinstance(data, bytes):
        return None
    paths = [ln[3:] for ln in data.split(b"\n")[:-1] if ln.startswith(b"0::")]
    return paths[0] if len(paths) == 1 and paths[0].startswith(b"/") else None


def valid_cgroup(path):
    """True for a control group path a unit can have: absolute, below the root, of whole parts."""
    return (isinstance(path, str) and path.startswith("/") and "\n" not in path
            and all(part not in ("", ".", "..") for part in path[1:].split("/")))


def unit_cgroup(unit, systemctl="systemctl", timeout=SYSTEMCTL_TIMEOUT_S):
    """(path, None): the control group systemd runs the service unit in, asked of the system
    manager and, only when that has no such unit, of this user's. (None, why) when there is none
    to trust. A unit the system manager knows is never looked for in the user's, running or not:
    any process of the user can start a user unit of the same name."""
    if not isinstance(unit, str) or not UNIT_RE.match(unit):
        return None, "core-unit is not a systemd service unit's name (NAME.service)"
    for flags in ([], ["--user"]):
        try:
            p = subprocess.run([systemctl, *flags, "show", "-p", "LoadState", "-p", "ControlGroup", "--", unit],
                               stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout)
            kv = dict(ln.split("=", 1) for ln in p.stdout.split("\n") if "=" in ln)
            how = None if p.returncode == 0 and kv.get("LoadState") else f"exit {p.returncode}"
        except (OSError, subprocess.TimeoutExpired, UnicodeDecodeError) as e:
            how = type(e).__name__
        if how and flags:
            return None, (f"core-unit {unit} is not a unit of the system manager, and this user's manager could "
                          f"not be asked ({how})")
        if how:
            return None, f"systemd could not be asked for core-unit's control group ({how})"
        if kv["LoadState"] == "not-found":
            continue
        path = kv.get("ControlGroup", "")
        if not path:
            return None, f"core-unit {unit} is not running: it has no control group yet"
        if not valid_cgroup(path):
            return None, f"systemd's control group for core-unit {unit} is not a path"
        return path, None
    return None, f"core-unit {unit} is not a unit of the system manager or of this user's"


def peer_refusal(conn, cgroup, proc="/proc"):
    """None when the peer's control group is cgroup, the whole path and exactly; else why it is
    refused."""
    if not cgroup:
        return "core-unit's control group is not known: SIS is served to no one"
    pid = peer_pid(conn)
    if pid is None:
        return "the peer's pid cannot be read"
    try:
        with open(os.path.join(proc, str(pid), "cgroup"), "rb") as f:
            data = f.read(65536)
    except OSError:
        return "the peer's cgroup cannot be read"
    if cgroup_path(data) != os.fsencode(cgroup):
        return "the peer does not run in core-unit"
    return None


# ---- the server --------------------------------------------------------------------------------

MAX_CLIENTS = 4  # per service socket: the core binds two SAPs, one connection each
READ_BYTES = 65536
# The most bytes of answers held for one connection whose socket is full. The largest answer is
# 2061 bytes (a confirm or reject with its copy of a 2048-byte U_PDU), so this is some thirty of
# them beyond what the socket itself holds. A client over it is not reading: it is dropped.
OUT_MAX = 65536


class Client:
    def __init__(self, cid, sock, service):
        self.cid, self.sock, self.service = cid, sock, service
        self.reader = FrameReader()
        self.out = bytearray()  # answers the socket has not taken yet
        self.sap = None  # bound SAP, once S_BIND_ACCEPTED is sent
        self.st = None  # the bind's service type
        self.payload_metadata = deque()  # one entry per upcoming U_PDU on this connection


class Server:
    """One listening Unix socket per service, served to the processes in the control group cgroup
    alone (the core's unit: unit_cgroup). With cgroup None every client is refused, and why says
    why. saps maps each client SAP to its kind (operator or
    automatic). submit(cid, service, kind, req) takes a S_UNIDATA_REQUEST the server did not reject:
    it returns None when the controller has taken it (it answers later through answer()), or
    (reason, why) to reject it now. note(service, req, result, why) is told each reject made here
    or on submit's word, for status. dropped(cid) is told when a client unbinds or its connection closes. log(event, **kw).

    The caller's loop selects fds() for reading and wfds() for writing, and gives handle() what
    select returned. Nothing here waits."""

    def __init__(self, cgroup, saps, submit, note, dropped, log, proc="/proc", why=None):
        self.saps, self.proc = dict(saps), proc
        self.set_peer(cgroup, why)
        self.submit, self.note, self.dropped, self.log = submit, note, dropped, log
        self.listeners = {}  # fd: (socket, service, path)
        self.clients = {}  # fd: Client
        self.seq = 0

    def set_peer(self, cgroup, why=None):
        """The one control group served, or None with why no client is served."""
        ok = valid_cgroup(cgroup)
        self.cgroup = cgroup if ok else None
        self.why = None if ok else (why or "core-unit's control group is not known: SIS is served to no one")

    def open(self, service, path):
        """Listen on path (mode 0600). A stale socket file is replaced; anything else at the path
        is left and the service gets no socket."""
        try:
            if os.path.lexists(path):
                if not stat.S_ISSOCK(os.lstat(path).st_mode):
                    self.log("sis-socket", ok=False, service=service, why="the path is not a socket: left as it is")
                    return False
                os.unlink(path)
            srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            old = os.umask(0o177)
            try:
                srv.bind(path)
            finally:
                os.umask(old)
            os.chmod(path, 0o600)
            srv.listen(MAX_CLIENTS)
            srv.setblocking(False)
        except OSError as e:
            self.log("sis-socket", ok=False, service=service, error=type(e).__name__)
            return False
        self.listeners[srv.fileno()] = (srv, service, path)
        self.log("sis-socket", ok=True, service=service)
        return True

    def fds(self):
        return list(self.listeners) + list(self.clients)

    def services(self):
        return sorted(s for _, s, _ in self.listeners.values())

    def wfds(self):
        """The clients with answers held: to select for writing."""
        return [fd for fd, c in self.clients.items() if c.out]

    def handle(self, readable, writable=()):
        for fd in writable:
            if fd in self.clients:
                self._flush(self.clients[fd])
        for fd in readable:
            if fd in self.listeners:
                self._accept(*self.listeners[fd][:2])
            elif fd in self.clients:
                self._read(self.clients[fd])

    def _accept(self, srv, service):
        try:
            conn, _ = srv.accept()
        except OSError:
            return
        why = self.why or peer_refusal(conn, self.cgroup, self.proc)
        if why is None and sum(c.service == service for c in self.clients.values()) >= MAX_CLIENTS:
            why = f"{MAX_CLIENTS} clients are connected already"
        if why:
            self.log("sis-refused", service=service, why=why)
            conn.close()
            return
        conn.setblocking(False)
        self.seq += 1
        self.clients[conn.fileno()] = Client(f"S-{self.seq}", conn, service)
        self.log("sis-connected", service=service)

    def _send(self, c, data):
        """Hold data for the client and write what its socket takes now. True when it is written
        or held; False when the client is gone, or is dropped here."""
        if self.clients.get(c.sock.fileno()) is not c:
            return False
        if len(c.out) + len(data) > OUT_MAX:
            self._close(c, "the client does not read its answers")
            return False
        c.out += data
        return self._flush(c)

    def _flush(self, c):
        """Write what the socket takes, without waiting; the rest stays held."""
        while c.out:
            try:
                n = c.sock.send(c.out)
            except (BlockingIOError, InterruptedError):
                return True
            except OSError:
                self._close(c, "the answer could not be sent")
                return False
            del c.out[:n]
        return True

    def _close(self, c, why):
        if self.clients.pop(c.sock.fileno(), None) is None:
            return
        try:
            c.sock.close()
        except OSError:
            pass
        self.log("sis-closed", service=c.service, why=why)
        self.dropped(c.cid)

    def _read(self, c):
        try:
            data = c.sock.recv(READ_BYTES)
        except (BlockingIOError, InterruptedError):
            return
        except OSError:
            data = b""
        if not data:
            self._close(c, "the client closed the connection")
            return
        c.reader.feed(data)
        while c.sock.fileno() in self.clients:
            body = c.reader.next()
            if body is None:
                return
            try:
                p = decode(body)
            except SisError as e:
                self.log("sis-ignored", service=c.service, why=str(e))
                continue
            self._primitive(c, p)

    def _primitive(self, c, p):
        t = p["type"]
        if t == S_KEEP_ALIVE:  # answered with S_KEEP_ALIVE (A.2.1.17)
            self._send(c, keep_alive())
        elif t == S_BIND_REQUEST:
            self._bind(c, p)
        elif t == S_UNBIND_REQUEST:  # every message held and not yet keyed is dropped
            self._close(c, "unbound")
        elif t == S_UNIDATA_REQUEST:
            self._unidata(c, p)
        else:
            self.log("sis-ignored", service=c.service, why=f"primitive type {t} from a client")

    def _bind(self, c, p):
        sap = p["sap"]
        if c.sap is not None:  # A.2.2.3: a client changes its bind only by unbinding first
            reason = BIND_REJ_UNKNOWN
        elif sap not in self.saps:
            reason = BIND_REJ_INVALID_SAP
        elif any(o.sap == sap and o.service == c.service for o in self.clients.values()):
            reason = BIND_REJ_SAP_ALLOCATED
        else:
            c.sap, c.st = sap, p["st"]
            self.log("sis-bound", service=c.service, kind=self.saps[sap])
            self._send(c, bind_accepted(sap, MTU))
            return
        self.log("sis-bind-rejected", service=c.service, why_code=reason)
        self._send(c, bind_rejected(reason))

    def _unidata(self, c, p):
        metadata = c.payload_metadata.popleft() if c.payload_metadata else None
        req = dict(p, sha256=hashlib.sha256(p["updu"]).hexdigest(), payload_metadata=metadata)
        mode = p["st"]["tx_mode"] or (c.st or {}).get("tx_mode", 0)
        if c.sap is None:
            self._reject(c, req, UD_REJ_UNKNOWN, "the client is not bound: bind SAP "
                         + " or ".join(str(s) for s in sorted(self.saps)) + " first")
        elif len(p["updu"]) > MTU:
            self._reject(c, req, UD_REJ_TOO_LARGE, f"the U_PDU is {len(p['updu'])} bytes, over the MTU of {MTU}")
        elif mode not in (TX_NON_ARQ, TX_ARQ):
            self._reject(c, req, UD_REJ_UNKNOWN, "a U_PDU is ARQ (transmission mode 1) or non-ARQ (2)")
        else:
            # ARQ goes to the controller's 5066 node, to the station the ALE link reaches (tools/arq_ctl.py)
            req["tx_mode"] = mode
            out = self.submit(c.cid, c.service, self.saps[c.sap], req)
            if out is not None:
                self._reject(c, req, *out)

    def _reject(self, c, req, reason, why):
        self.note(c.service, req, "refused", why)
        self._send(c, unidata_rejected(reason, req["dest_sap"], req["dest_addr"], req["updu"][:MTU]))

    def client(self, cid):
        return next((c for c in self.clients.values() if c.cid == cid), None)

    def answer(self, cid, req, reject=None):
        """The result of a request taken by the controller. ARQ success is an Annex A delivery
        confirm. Non-ARQ success reports local transmission using a management indication."""
        c = self.client(cid)
        if c is None:
            return False
        if reject is not None:
            data = unidata_rejected(reject[0], req["dest_sap"], req["dest_addr"], req["updu"])
        elif req["tx_mode"] == TX_ARQ:
            data = unidata_confirm(req["dest_sap"], req["dest_addr"], req["updu"])
        else:
            data = local_sent(req["updu"])
        return self._send(c, data)

    def indicate(self, service, sap, updu, priority=0, dest_addr=None, src_addr=None, src_sap=0,
                 tx_mode=TX_NON_ARQ):
        """Received traffic up as S_UNIDATA_INDICATION (A.2.2.21) to the client bound on
        sap on service's socket. Defaults: to the all-stations address as a group address, from
        address 0 and source SAP 0 (not known: a bare burst carries no 5066 header), non-ARQ
        (docs/live-110a.md, "The indication's fields"). updu over the MTU is not sent. The number of clients written is returned (0: none
        bound on that SAP), and a log line says each."""
        if len(updu) > MTU:
            self.log("sis-indication", ok=False, service=service, sap=sap, bytes=len(updu),
                     why=f"the U_PDU is over the MTU of {MTU}")
            return 0
        data = unidata_indication(priority, sap, address_field(ALL_STATIONS, True) if dest_addr is None else dest_addr,
                                  tx_mode, src_sap,
                                  address_field(0) if src_addr is None else src_addr, updu)
        n = 0
        for c in list(self.clients.values()):
            if c.service == service and c.sap == sap and self._send(c, data):
                n += 1
        self.log("sis-indication", ok=n > 0, service=service, sap=sap, bytes=len(updu), clients=n,
                 **({} if n else {"why": "no client is bound on that SAP"}))
        return n

    def close_all(self):
        for c in list(self.clients.values()):
            self._close(c, "the station controller stopped")
        for srv, _, path in self.listeners.values():
            srv.close()
            try:
                os.unlink(path)
            except OSError:
                pass
        self.listeners = {}
