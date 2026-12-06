#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""The alpha tester's setup file: vendor-data for a Raspberry Pi OS card, or marscom-setup.sh for a Linux PC.

  tester_card.py [--private-root DIR | --testers-root DIR] render LABEL [--pc] --wg-conf FILE --pubkey FILE [--out DIR]

Run on saga. It fills deploy/tester-card/vendor-data.in with the station's label, saga's tester ssh
public key and the station's WireGuard client config, and writes DIR/vendor-data, mode 0600, in a DIR
it makes 0700. With no --out, DIR is card-YYYYMMDDTHHMMSSZ/ (UTC) in the station's instance, found as
tools/station_char.py finds it (station_root: --private-root when given, else the testers root when it
holds LABEL, else the private root); LABEL is then a station_char label. An --out inside the testers root
must be a card-* directory there: the testers repo's .gitignore keeps card-*/ out, and the file holds the
tunnel key. The tool never runs git. The
tester copies that file, named exactly vendor-data, onto the card's boot partition after Imager has
written it (deploy/tester-card/README.md). cloud-init runs it once at first boot as a vendor-data
shell script, which no cloud-config of Imager's can override or drop.

--pc fills deploy/tester-pc/marscom-setup.sh.in instead and writes DIR/marscom-setup.sh, mode 0600: the
same setup for an apt-based Linux PC (Linux Mint, Ubuntu, Debian), which its owner downloads from the
status page and runs once by hand, sudo bash marscom-setup.sh (deploy/tester-pc/README.md). It works
under any file name.

Both templates take the steps they share from deploy/tester-card/common.sh.in, in place of their
"# @@COMMON@@" line.

It prints only the path and sha256 of what it wrote, never a value from either input, and refuses:
  - a wg config that is not a single-peer client config: exactly one [Interface] (PrivateKey,
    Address, optional MTU) then exactly one [Peer] (PublicKey, Endpoint, AllowedIPs, optional
    PresharedKey and PersistentKeepalive). Anything else is refused, among it PostUp and the other
    hooks, which wg-quick runs as root, and DNS, which wg-quick hands to resolvconf, and Raspberry
    Pi OS does not ship resolvconf; and any AllowedIPs entry wider than a host route (/32, /128)
    unless it lies inside the Address prefix, the VPN pool: no full tunnel, no 0.0.0.0/0 or ::/0;
  - a pubkey file that is not exactly one ssh public key, with no options in front of it;
  - a LABEL outside [A-Za-z0-9_-]{1,32};
  - a DIR/vendor-data (DIR/marscom-setup.sh) that is already there;
  - with no --out, a station that has no instance; an --out in the testers root not named card-*.
The tunnel config is the only secret that goes in.

Exit: 0 written; 2 refused, with nothing written.
"""
import argparse
import base64
import binascii
import hashlib
import ipaddress
import os
import re
import struct
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)  # station_char sits beside this file (python -I adds nothing)
import station_char as sc  # noqa: E402

ROOT = os.path.dirname(HERE)
TEMPLATE = os.path.join(ROOT, "deploy", "tester-card", "vendor-data.in")
TEMPLATE_PC = os.path.join(ROOT, "deploy", "tester-pc", "marscom-setup.sh.in")
COMMON = os.path.join(ROOT, "deploy", "tester-card", "common.sh.in")
COMMON_LINE = "# @@COMMON@@\n"
COMMON_CUT = "# ---- common body ----\n"
CARD_NAME = "vendor-data"
PC_NAME = "marscom-setup.sh"

LABEL_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
HOST_RE = re.compile(r"^(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
                     r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$")
COMMENT_RE = re.compile(r"^[A-Za-z0-9@._+:-]{1,128}$")
SSH_TYPES = {
    "ssh-ed25519", "ssh-rsa",
    "ecdsa-sha2-nistp256", "ecdsa-sha2-nistp384", "ecdsa-sha2-nistp521",
    "sk-ssh-ed25519@openssh.com", "sk-ecdsa-sha2-nistp256@openssh.com",
}

# Canonical key names, by section. The value is (required, may repeat).
WG_KEYS = {
    "Interface": {"PrivateKey": (True, False), "Address": (True, True), "MTU": (False, False)},
    "Peer": {"PublicKey": (True, False), "Endpoint": (True, False), "AllowedIPs": (True, True),
             "PresharedKey": (False, False), "PersistentKeepalive": (False, False)},
}
WG_WHY = {
    "dns": "DNS needs resolvconf, which Raspberry Pi OS does not ship; the tunnel carries ssh by address",
    "preup": "hooks run as root on the station", "postup": "hooks run as root on the station",
    "predown": "hooks run as root on the station", "postdown": "hooks run as root on the station",
    "saveconfig": "it lets wg-quick rewrite the config",
    "listenport": "a client config has no listening port",
}


class Refused(Exception):
    """An input is refused. The message never carries a value from the input."""


def check_label(label):
    if not LABEL_RE.match(label):
        raise Refused("LABEL must be 1-32 characters from A-Z a-z 0-9 _ -")
    return label


def _wg_key(value):
    if len(value) != 44:
        return False
    try:
        return len(base64.b64decode(value, validate=True)) == 32
    except (binascii.Error, ValueError):
        return False


def _cidrs(value):
    parts = [p.strip() for p in value.split(",")]
    if not parts or any(not p for p in parts):
        return False
    try:
        for p in parts:
            ipaddress.ip_interface(p)
    except ValueError:
        return False
    return True


def _endpoint(value):
    m = re.match(r"^\[([0-9A-Fa-f:.]+)\]:(\d{1,5})$", value) or re.match(r"^([^:\[\]]+):(\d{1,5})$", value)
    if not m:
        return False
    host, port = m.group(1), int(m.group(2))
    if not 1 <= port <= 65535:
        return False
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return bool(HOST_RE.match(host))


def _int_in(lo, hi, also=()):
    def check(value):
        if value in also:
            return True
        return value.isdigit() and lo <= int(value) <= hi
    return check


WG_VALUE = {
    "PrivateKey": (_wg_key, "is not a WireGuard key"),
    "PublicKey": (_wg_key, "is not a WireGuard key"),
    "PresharedKey": (_wg_key, "is not a WireGuard key"),
    "Address": (_cidrs, "is not a list of addresses"),
    "AllowedIPs": (_cidrs, "is not a list of networks"),
    "Endpoint": (_endpoint, "is not host:port"),
    "MTU": (_int_in(576, 65535), "is not an MTU"),
    "PersistentKeepalive": (_int_in(0, 65535, also=("off",)), "is not a keepalive"),
}


def check_wg_conf(text):
    """The normalised client config: canonical keys, no comments, LF only. Raises Refused."""
    sections = []  # [(name, [(key, value)])]
    for n, raw in enumerate(text.replace("\r\n", "\n").split("\n"), 1):
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith(";"):
            continue
        if line.startswith("["):
            name = {"[interface]": "Interface", "[peer]": "Peer"}.get(line.lower())
            if name is None:
                raise Refused("wg config line %d: a section other than [Interface] or [Peer]" % n)
            sections.append((name, []))
            continue
        if "=" not in line:
            raise Refused("wg config line %d: not key = value" % n)
        if not sections:
            raise Refused("wg config line %d: a key before [Interface]" % n)
        key, value = (s.strip() for s in line.split("=", 1))
        name = sections[-1][0]
        canon = {k.lower(): k for k in WG_KEYS[name]}.get(key.lower())
        if canon is None:
            why = WG_WHY.get(key.lower(), "not a key of a single-peer client config")
            if not re.match(r"^[A-Za-z]{1,32}$", key):
                raise Refused("wg config line %d: not a WireGuard key name" % n)
            raise Refused("wg config line %d: %s is refused in [%s]: %s" % (n, key, name, why))
        check, what = WG_VALUE[canon]
        if not check(value):
            raise Refused("wg config line %d: the %s value %s" % (n, canon, what))
        sections[-1][1].append((canon, value))

    names = [s[0] for s in sections]
    if names != ["Interface", "Peer"]:
        raise Refused("wg config must be exactly one [Interface] then exactly one [Peer]; it has %s"
                      % (", ".join("[%s]" % s for s in names) or "no section"))
    for name, items in sections:
        keys = [k for k, _ in items]
        for key, (required, repeats) in WG_KEYS[name].items():
            if required and key not in keys:
                raise Refused("wg config [%s] has no %s" % (name, key))
            if not repeats and keys.count(key) > 1:
                raise Refused("wg config [%s] has %s more than once" % (name, key))

    check_allowed_ips(sections)

    out = []
    for name, items in sections:
        if out:
            out.append("")
        out.append("[%s]" % name)
        out.extend("%s = %s" % kv for kv in items)
    return "\n".join(out)


def check_allowed_ips(sections):
    """The tester VPN reaches the droplet and nothing else: host routes, or the pool's own prefix.

    The pool is the prefix of the [Interface] Address (the site gives a /32, so host routes only).
    An AllowedIPs entry passes when it is a host route (/32, /128) or lies inside that prefix.
    """
    pools = [ipaddress.ip_interface(a.strip()).network
             for k, v in sections[0][1] if k == "Address" for a in v.split(",")]
    entries = [e.strip() for k, v in sections[1][1] if k == "AllowedIPs" for e in v.split(",")]
    for i, entry in enumerate(entries, 1):
        net = ipaddress.ip_network(entry, strict=False)
        if net.prefixlen == net.max_prefixlen:
            continue
        if any(net.version == p.version and net.subnet_of(p) for p in pools):
            continue
        raise Refused("wg config [Peer] AllowedIPs entry %d is wider than a host route and outside the"
                      " pool (the Address prefix); the tester VPN reaches the droplet only" % i)


def check_pubkey(text):
    """The one ssh public key line. Raises Refused."""
    if "PRIVATE KEY" in text:
        raise Refused("pubkey file holds a private key")
    lines = [ln.strip() for ln in text.replace("\r\n", "\n").split("\n")]
    lines = [ln for ln in lines if ln and not ln.startswith("#")]
    if len(lines) != 1:
        raise Refused("pubkey file must hold exactly one ssh public key; it holds %d lines" % len(lines))
    fields = lines[0].split()
    if fields[0] not in SSH_TYPES:
        raise Refused("pubkey is not a single ssh public key: it starts with neither a key type nor"
                      " one this card takes (options in front of a key are refused)")
    if len(fields) not in (2, 3):
        raise Refused("pubkey has %d fields; a key is TYPE BASE64 [COMMENT]" % len(fields))
    try:
        blob = base64.b64decode(fields[1], validate=True)
        parts, i = [], 0
        while i < len(blob):
            (n,) = struct.unpack(">I", blob[i:i + 4])
            if i + 4 + n > len(blob):
                raise ValueError("short")
            parts.append(blob[i + 4:i + 4 + n])
            i += 4 + n
        inner = parts[0].decode("ascii")
    except (binascii.Error, ValueError, struct.error, UnicodeDecodeError, IndexError):
        raise Refused("pubkey body is not an ssh key blob") from None
    if inner != fields[0] or len(parts) < 2:
        raise Refused("pubkey body does not match its key type")
    if inner == "ssh-ed25519" and (len(parts) != 2 or len(parts[1]) != 32):
        raise Refused("pubkey body is not a whole ed25519 key")
    if len(fields) == 3 and not COMMENT_RE.match(fields[2]):
        raise Refused("pubkey comment must be 1-128 characters from A-Z a-z 0-9 @ . _ + : -")
    return " ".join(fields)


def splice_common(template, common):
    """The template with its one "# @@COMMON@@" line replaced by the common body (below its cut line)."""
    if template.count(COMMON_LINE) != 1:
        raise Refused("template must hold the line %s exactly once" % COMMON_LINE.strip())
    if common.count(COMMON_CUT) != 1:
        raise Refused("common body must hold the line %s exactly once" % COMMON_CUT.strip())
    return template.replace(COMMON_LINE, common.split(COMMON_CUT, 1)[1])


def render(template, label, wg, pubkey, common=None):
    if common is not None:
        template = splice_common(template, common)
    for mark in ("@@LABEL@@", "@@PUBKEY@@", "@@WG_CONF@@"):
        if template.count(mark) != 1:
            raise Refused("template must hold %s exactly once" % mark)
    return (template.replace("@@LABEL@@", label)
            .replace("@@PUBKEY@@", pubkey)
            .replace("@@WG_CONF@@", wg))


def read_input(path, what):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read(65536)
    except (OSError, UnicodeDecodeError) as e:
        raise Refused("%s file cannot be read (%s)" % (what, e.__class__.__name__)) from None


def write_card(out_dir, body, name=CARD_NAME):
    os.makedirs(out_dir, mode=0o700, exist_ok=True)
    path = os.path.join(out_dir, name)
    data = body.encode("utf-8")
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise Refused("%s is already there; move it away first" % path) from None
    with os.fdopen(fd, "wb") as f:
        os.fchmod(f.fileno(), 0o600)
        f.write(data)
    return path, hashlib.sha256(data).hexdigest()


CARD_DIR_RE = re.compile(r"^card-[^/]*$")


def card_dir(a, now=None):
    """Where the card goes: --out, which in the testers root must be a card-* directory; else card-<UTC>/ in the
    station's instance, by station_char's resolver. Raises Refused."""
    troot = os.path.realpath(sc.testers_root(a.testers_root))
    if a.out is None:
        try:
            root = sc.station_root(a.label, a.private_root, a.testers_root)
            station = sc.instance_dir(root, a.label)
        except sc.Refused as e:
            raise Refused("no --out, and the station cannot be found: %s" % e) from None
        if not os.path.isdir(station):
            raise Refused("no --out, and %s has no instance; make it with tools/station_char.py new" % a.label)
        stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(now))
        return os.path.join(station, "card-" + stamp)
    out = os.path.realpath(a.out)
    if os.path.commonpath([out, troot]) == troot and not any(
            CARD_DIR_RE.match(part) for part in os.path.relpath(out, troot).split(os.sep)):
        raise Refused("--out is in the testers root but not in a card-* directory, which its .gitignore keeps out")
    return a.out


def cmd_render(a):
    label = check_label(a.label)
    wg = check_wg_conf(read_input(a.wg_conf, "wg config"))
    pubkey = check_pubkey(read_input(a.pubkey, "pubkey"))
    template = a.template or (TEMPLATE_PC if a.pc else TEMPLATE)
    body = render(read_input(template, "template"), label, wg, pubkey, read_input(COMMON, "common body"))
    path, digest = write_card(card_dir(a), body, PC_NAME if a.pc else CARD_NAME)
    print("wrote %s" % path)
    print("sha256 %s" % digest)
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="tester_card.py", description=__doc__.split("\n")[0])
    p.add_argument("--private-root", default=None)
    p.add_argument("--testers-root", default=None)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("render", help="write DIR/vendor-data (or with --pc DIR/marscom-setup.sh) for one station")
    r.add_argument("label")
    r.add_argument("--pc", action="store_true", help="the Linux PC's marscom-setup.sh instead of the Pi's vendor-data")
    r.add_argument("--wg-conf", required=True)
    r.add_argument("--pubkey", required=True)
    r.add_argument("--out", default=None)
    r.add_argument("--template", default=None)
    a = p.parse_args(argv)
    try:
        return cmd_render(a)
    except Refused as e:
        print("tester_card.py: refused: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
