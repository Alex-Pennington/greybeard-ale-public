#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/tester_card.py and deploy/tester-card/vendor-data.in: the alpha tester's SD-card file.

  python3 -I tests/test_tester_card.py [-v]

Every input is made here: an ed25519 key from ssh-keygen, WireGuard keys from os.urandom, a client
config for NOCALL with addresses from 192.0.2.0/24 and 198.51.100.0/24, in the shape the site writes
(greybeard-marscomap alphaapp/vpn.py): Address a /32, AllowedIPs the server's /32, PersistentKeepalive
25. The rendered script runs as
the user running the test, against a scratch root (TESTER_CARD_ROOT), with systemctl, useradd,
usermod, getent, apt-get, chown and sleep replaced by stubs that only log their arguments, and visudo by
one that logs, then runs this host's own visudo -cf on the drop-in when there is one. Nothing
touches this host's users, services or packages. Scratch goes to a new directory under TMPDIR and
is left there.
"""
import base64
import contextlib
import hashlib
import io
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import tester_card as tc  # noqa: E402

TOOL = os.path.join(ROOT, "tools", "tester_card.py")
WORK = tempfile.mkdtemp(prefix="test_tester_card.")
# No test reaches this host's testers checkout or private root: both are scratch, for the tool's own runs too.
os.environ["GALE_TESTERS_ROOT"] = os.path.join(WORK, "no-testers-root", "stations")
STUBS = ("systemctl", "useradd", "usermod", "groupadd", "getent", "apt-get", "chown", "sleep", "shutdown",
         "visudo")
SHELL_EXTRA = "echo \"$(basename \"$0\") $*\" >>\"$STUB_LOG\"\n"
STUB_BODY = {
    # getent: a marscom exists with STUB_USER_EXISTS, its GECOS STUB_GECOS (unset: ours); plugdev's members are
    # STUB_PLUGDEV_MEMBERS; the groups named in STUB_NO_GROUPS (space-separated) are missing
    "getent": ("if [ \"$1\" = group ]; then case \" ${STUB_NO_GROUPS:-} \" in *\" $2 \"*) exit 2 ;; esac\n"
               "echo \"plugdev:x:46:${STUB_PLUGDEV_MEMBERS-}\"; exit 0; fi\n"
               "if [ \"$1\" = passwd ] && [ -n \"${STUB_USER_EXISTS:-}\" ]; then\n"
               "echo \"marscom:x:1001:1001:${STUB_GECOS-MARSCOM tester access}:/home/marscom:/bin/bash\"; exit 0; fi\n"
               "exit 2\n"),
    "useradd": "mkdir -p \"$TESTER_CARD_ROOT/home/marscom\"\n",
    "apt-get": ("[ \"$1\" = update ] && [ -n \"${STUB_APT_FAIL:-}\" ] && exit 100\n"
                "[ \"$1\" = install ] && [ -n \"${STUB_INSTALL_FAIL:-}\" ] && exit 100\nexit 0\n"),
    # visudo: says whether the drop-in was already in place when it was asked, keeps a copy of what it checked, and
    # fails with STUB_VISUDO_FAIL; else it is this host's own visudo -cf, when there is one.
    "visudo": ("[ -e \"$TESTER_CARD_ROOT/etc/sudoers.d/marscom\" ] && echo \"visudo: drop-in already in place\" >>\"$STUB_LOG\"\n"
               "cp \"$2\" \"$STUB_LOG.checked\"\n"
               "[ -n \"${STUB_VISUDO_FAIL:-}\" ] && exit 1\n"
               "[ -x /usr/sbin/visudo ] && exec /usr/sbin/visudo -cf \"$2\"\nexit 0\n"),
}
SUDOERS_LINE = "marscom ALL=(ALL) NOPASSWD:ALL\n"
SUDOERS_TMP_RE = re.compile(r"/etc/sudoers\.d/\.marscom\.[A-Za-z0-9]{6}$")
CLOUD_COPY = "var/lib/cloud/instances/iid-test/scripts/vendor/vendor-data"  # where scripts_vendor runs it from
RETRY_COPY = "var/lib/marscom-setup/setup.sh"
RETRY_UNIT = "etc/systemd/system/marscom-setup.service"
INSTALL = "apt-get install -y -q openssh-server wireguard-tools rtl-sdr"


def wg_key():
    return base64.b64encode(os.urandom(32)).decode()


PRIV, PEER_PUB, PSK = wg_key(), wg_key(), wg_key()
WG_GOOD = """# NOCALL alpha tunnel
[Interface]
PrivateKey = {priv}
Address = 192.0.2.17/32

[Peer]
# droplet
PublicKey = {pub}
PresharedKey = {psk}
Endpoint = 198.51.100.7:51820
AllowedIPs = 192.0.2.1/32
PersistentKeepalive = 25
""".format(priv=PRIV, pub=PEER_PUB, psk=PSK)
WG_NORMAL = """[Interface]
PrivateKey = {priv}
Address = 192.0.2.17/32

[Peer]
PublicKey = {pub}
PresharedKey = {psk}
Endpoint = 198.51.100.7:51820
AllowedIPs = 192.0.2.1/32
PersistentKeepalive = 25""".format(priv=PRIV, pub=PEER_PUB, psk=PSK)


def write(path, text, mode=0o600):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    os.chmod(path, mode)
    return path


def make_ssh_key(name):
    base = os.path.join(WORK, "keys", name)
    os.makedirs(os.path.dirname(base), exist_ok=True)
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "saga-tester-test", "-f", base],
                   check=True)
    with open(base + ".pub") as f:
        return base, f.read().strip()


KEY, PUB = make_ssh_key("saga_tester")
_, OTHER_PUB = make_ssh_key("other")


def run_tool(*args):
    p = subprocess.run([sys.executable, "-I", TOOL] + list(args), capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr


_n = [0]


def scratch(name):
    _n[0] += 1
    d = os.path.join(WORK, "%s.%d" % (name, _n[0]))
    os.makedirs(d)
    return d


def render_good(label="NOCALL", wg=WG_GOOD, pub=PUB):
    d = scratch("render")
    wgf = write(os.path.join(d, "in", "wg.conf"), wg)
    pkf = write(os.path.join(d, "in", "key.pub"), pub + "\n", 0o644)
    out = os.path.join(d, "out")
    rc, so, se = run_tool("render", label, "--wg-conf", wgf, "--pubkey", pkf, "--out", out)
    return rc, so, se, os.path.join(out, "vendor-data")


def pi_setup(card):
    """A scratch Pi as run_card makes one, for a test to change before the run: d with root/ and stubs/."""
    d = scratch("run")
    root = os.path.join(d, "root")
    os.makedirs(os.path.join(root, "boot", "firmware"))
    os.makedirs(os.path.join(root, "var", "lib"))
    shutil.copyfile(card, os.path.join(root, "boot", "firmware", "vendor-data"))
    stubs = os.path.join(d, "stubs")
    os.makedirs(stubs)
    for name in STUBS:
        write(os.path.join(stubs, name), "#!/bin/sh\n" + SHELL_EXTRA + STUB_BODY.get(name, "exit 0\n"), 0o755)
    return d


def run_card(card, how="hand", d=None, **env_extra):
    """Run the rendered card against a scratch root with stubbed system commands. how: "hand" runs the boot
    partition's copy by its path, as sudo bash would; "cloud-init" runs cloud-init's own copy, as scripts_vendor
    does at first boot (the boot partition's copy is there too); "retry" runs the retry unit's copy in the root of
    an earlier run, d. The calls are this run's only."""
    if d is None:
        d = scratch("run")
        root = os.path.join(d, "root")
        os.makedirs(os.path.join(root, "boot", "firmware"))
        os.makedirs(os.path.join(root, "var", "lib"))
        shutil.copyfile(card, os.path.join(root, "boot", "firmware", "vendor-data"))
        stubs = os.path.join(d, "stubs")
        os.makedirs(stubs)
        for name in STUBS:
            write(os.path.join(stubs, name), "#!/bin/sh\n" + SHELL_EXTRA + STUB_BODY.get(name, "exit 0\n"), 0o755)
    root, stubs = os.path.join(d, "root"), os.path.join(d, "stubs")
    if how == "hand":
        script = os.path.join(root, "boot", "firmware", "vendor-data")
    elif how == "cloud-init":
        script = os.path.join(root, CLOUD_COPY)
        os.makedirs(os.path.dirname(script), exist_ok=True)
        shutil.copyfile(card, script)
        os.chmod(script, 0o700)
    else:
        script = os.path.join(root, RETRY_COPY)
    log = os.path.join(d, "calls.log")
    open(log, "w").close()
    env = {"PATH": stubs + ":/usr/bin:/bin", "TESTER_CARD_ROOT": root, "STUB_LOG": log, "HOME": d,
           "LANG": "C"}
    env.update(env_extra)
    p = subprocess.run(["bash", script], env=env, capture_output=True, text=True, cwd=d)
    with open(log) as f:
        calls = f.read().splitlines()
    return p, root, calls


def tree(root):
    found = set()
    for dirpath, dirnames, filenames in os.walk(root):
        for n in dirnames + filenames:
            found.add(os.path.relpath(os.path.join(dirpath, n), root))
    return found


def mode(path):
    return stat.S_IMODE(os.stat(path).st_mode)


class Render(unittest.TestCase):
    def test_renders_one_file_0600_and_prints_only_path_and_sha(self):
        rc, so, se, card = render_good()
        self.assertEqual(rc, 0, se)
        self.assertEqual(sorted(os.listdir(os.path.dirname(card))), ["vendor-data"])
        self.assertEqual(mode(card), 0o600)
        self.assertEqual(mode(os.path.dirname(card)), 0o700)
        with open(card, "rb") as f:
            digest = hashlib.sha256(f.read()).hexdigest()
        self.assertEqual(so.splitlines(), ["wrote %s" % card, "sha256 %s" % digest])
        self.assertEqual(se, "")
        for secret in (PRIV, PSK, PEER_PUB, PUB.split()[1]):
            self.assertNotIn(secret, so + se)

    def test_holds_the_inputs_and_nothing_left_of_the_template(self):
        rc, _, se, card = render_good()
        self.assertEqual(rc, 0, se)
        with open(card) as f:
            body = f.read()
        self.assertNotIn("@@", body)
        self.assertIn("station NOCALL.", body)
        self.assertEqual(body.count(PRIV), 1)
        self.assertIn(WG_NORMAL, body)
        self.assertNotIn("# droplet", body)
        self.assertNotIn("\r", body)

    def test_accepts_the_sites_shape_exactly(self):
        # greybeard-marscomap alphaapp/vpn.py: [Interface] PrivateKey, Address <addr>/32;
        # [Peer] PublicKey, Endpoint <host>:<port>, AllowedIPs <server addr>/32, PersistentKeepalive 25.
        priv, pub = wg_key(), wg_key()
        site = ("[Interface]\nPrivateKey = %s\nAddress = 192.0.2.17/32\n\n"
                "[Peer]\nPublicKey = %s\nEndpoint = vpn.example.net:51820\n"
                "AllowedIPs = 192.0.2.1/32\nPersistentKeepalive = 25\n" % (priv, pub))
        rc, so, se, card = render_good(wg=site)
        self.assertEqual(rc, 0, se)
        with open(card) as f:
            self.assertIn(site.rstrip("\n"), f.read())
        self.assertNotIn(priv, so + se)

    def test_accepts_host_routes_and_the_pool(self):
        for address, allowed in (("192.0.2.17/32", "192.0.2.1/32, 198.51.100.7/32"),
                                 ("192.0.2.17/24", "192.0.2.0/24"),
                                 ("192.0.2.17/24", "192.0.2.0/25, 198.51.100.7/32"),
                                 ("192.0.2.17/32, 2001:db8::11/64", "2001:db8::/64, 2001:db8:1::1/128")):
            wg = (WG_GOOD.replace("Address = 192.0.2.17/32", "Address = " + address)
                  .replace("AllowedIPs = 192.0.2.1/32", "AllowedIPs = " + allowed))
            rc, _, se, _ = render_good(wg=wg)
            self.assertEqual(rc, 0, "%s / %s: %s" % (address, allowed, se))

    def test_refuses_an_existing_card_and_leaves_it(self):
        rc, _, se, card = render_good()
        self.assertEqual(rc, 0, se)
        with open(card, "rb") as f:
            before = f.read()
        d = os.path.dirname(os.path.dirname(card))
        rc, so, se = run_tool("render", "NOCALL", "--wg-conf", os.path.join(d, "in", "wg.conf"),
                              "--pubkey", os.path.join(d, "in", "key.pub"), "--out", os.path.dirname(card))
        self.assertEqual(rc, 2)
        self.assertIn("already there", se)
        self.assertEqual(so, "")
        with open(card, "rb") as f:
            self.assertEqual(f.read(), before)


class Where(unittest.TestCase):
    """With no --out the card goes in card-<UTC>/ in the station's instance, found by station_char's resolver; an
    --out in the testers root must be a card-* directory."""

    def setUp(self):
        self.d = scratch("where")
        self.wgf = write(os.path.join(self.d, "in", "wg.conf"), WG_GOOD)
        self.pkf = write(os.path.join(self.d, "in", "key.pub"), PUB + "\n", 0o644)
        os.makedirs(os.path.join(self.d, "checkout"))
        self.troot = os.path.join(self.d, "checkout", "stations")
        self.private = os.path.join(self.d, "private")
        st = os.path.join(ROOT, "tools", "station_char.py")
        for argv in (["--testers-root", self.troot, "new", "tester-one", "--tester"],
                     ["--private-root", self.private, "new", "gangleri"]):
            p = subprocess.run([sys.executable, "-I", st] + argv, capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def render(self, *opts, label="tester-one", out=None):
        tail = ["--out", out] if out else []
        return run_tool(*opts, "render", label, "--wg-conf", self.wgf, "--pubkey", self.pkf, *tail)

    def test_default_out_is_a_card_dir_in_the_tester_station(self):
        rc, so, se = self.render("--testers-root", self.troot)
        self.assertEqual(rc, 0, se)
        path = so.splitlines()[0][len("wrote "):]
        station = os.path.join(self.troot, "tester-one")
        self.assertEqual(os.path.dirname(os.path.dirname(path)), station)
        self.assertRegex(os.path.basename(os.path.dirname(path)), r"^card-\d{8}T\d{6}Z$")
        self.assertEqual(mode(path), 0o600)
        self.assertEqual(mode(os.path.dirname(path)), 0o700)

    def test_default_out_by_the_env_and_for_a_private_station(self):
        p = subprocess.run([sys.executable, "-I", TOOL, "render", "tester-one", "--wg-conf", self.wgf, "--pubkey",
                            self.pkf], capture_output=True, text=True,
                           env=dict(os.environ, GALE_TESTERS_ROOT=self.troot))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn(os.path.join(self.troot, "tester-one", "card-"), p.stdout)
        rc, so, se = self.render("--private-root", self.private, label="gangleri")
        self.assertEqual(rc, 0, se)
        self.assertIn(os.path.join(self.private, "gangleri", "card-"), so)

    def test_default_out_needs_an_instance(self):
        rc, so, se = self.render("--testers-root", self.troot, label="tester-two")
        self.assertEqual(rc, 2)
        self.assertIn("has no instance", se)
        rc, so, se = self.render("--testers-root", self.troot, label="NOCALL")  # not a station_char label
        self.assertEqual(rc, 2)
        self.assertIn("cannot be found", se)

    def test_out_in_the_testers_root_must_be_a_card_dir(self):
        station = os.path.join(self.troot, "tester-one")
        for bad in (station, os.path.join(station, "keys"), self.troot):
            rc, so, se = self.render("--testers-root", self.troot, out=bad)
            self.assertEqual(rc, 2, bad)
            self.assertIn("card-* directory", se)
            self.assertFalse(os.path.exists(os.path.join(bad, "vendor-data")))
        rc, so, se = self.render("--testers-root", self.troot, out=os.path.join(station, "card-by-hand"))
        self.assertEqual(rc, 0, se)
        rc, so, se = self.render("--testers-root", self.troot, out=os.path.join(self.d, "elsewhere"))
        self.assertEqual(rc, 0, se)  # outside the testers root, as before


class Card(unittest.TestCase):
    """The rendered file, parsed and checked, then run against a scratch root."""

    @classmethod
    def setUpClass(cls):
        rc, _, se, cls.card = render_good()
        assert rc == 0, se

    def test_bash_parses_it(self):
        p = subprocess.run(["bash", "-n", self.card], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_shellcheck_is_clean(self):
        p = subprocess.run(["shellcheck", "-s", "bash", self.card], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_template_shellcheck_is_clean(self):
        p = subprocess.run(["shellcheck", "-s", "bash", tc.TEMPLATE], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_cloud_init_takes_it_as_a_vendor_shell_script(self):
        from cloudinit import handlers  # the part-type test cloud-init applies to vendor-data
        with open(self.card) as f:
            body = f.read()
        self.assertEqual(handlers.type_from_starts_with(body), "text/x-shellscript")

    def test_first_run_sets_up_exactly_the_six_things(self):
        p, root, calls = run_card(self.card)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual([SUDOERS_TMP_RE.sub("/etc/sudoers.d/.marscom.XXXXXX", c) for c in calls], [
            "getent passwd marscom",
            "systemctl mask ModemManager.service",
            "systemctl stop ModemManager.service",
            "useradd --create-home --shell /bin/bash --user-group --comment MARSCOM tester access marscom",
            "usermod --lock --comment MARSCOM tester access marscom",
            "getent group plugdev",
            "getent group dialout",
            "getent group audio",
            "usermod --append --groups plugdev,dialout,audio marscom",
            "chown -R marscom:marscom %s/home/marscom/.ssh" % root,
            "visudo -cf %s/etc/sudoers.d/.marscom.XXXXXX" % root,
            "apt-get update -q",
            INSTALL,
            "systemctl enable ssh.service",
            "systemctl restart ssh.service",
            "systemctl enable wg-quick@marscom.service",
            "systemctl restart wg-quick@marscom.service",
        ])
        self.assertEqual(tree(root), {
            "boot", "boot/firmware", "var", "var/lib",
            "home", "home/marscom", "home/marscom/.ssh", "home/marscom/.ssh/authorized_keys",
            "etc", "etc/ssh", "etc/ssh/sshd_config.d", "etc/ssh/sshd_config.d/00-marscom.conf",
            "etc/wireguard", "etc/wireguard/marscom.conf", "etc/sudoers.d", "etc/sudoers.d/marscom",
        })

    def test_sudoers_drop_in_checked_by_visudo_then_moved_in(self):
        p, root, calls = run_card(self.card)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        drop = os.path.join(root, "etc/sudoers.d/marscom")
        with open(drop) as f:
            self.assertEqual(f.read(), SUDOERS_LINE)
        self.assertEqual(mode(drop), 0o440)
        self.assertEqual(os.listdir(os.path.dirname(drop)), ["marscom"])  # no checked copy left behind
        checks = [c for c in calls if c.startswith("visudo")]
        self.assertEqual(len(checks), 1)
        checked = checks[0].split()[-1]
        self.assertEqual(checks[0].split()[:2], ["visudo", "-cf"])
        self.assertRegex(checked, SUDOERS_TMP_RE)  # beside its place, under a name sudo skips (it holds a dot)
        self.assertEqual(os.path.dirname(checked), os.path.dirname(drop))
        self.assertNotIn("visudo: drop-in already in place", calls)  # checked before it was moved in
        with open(os.path.dirname(root) + "/calls.log.checked") as f:
            self.assertEqual(f.read(), SUDOERS_LINE)  # what visudo checked is what went in
        self.assertIn("marscom-card: sudo for marscom set up", p.stdout.splitlines())
        self.assertFalse([c for c in calls if c.startswith(("usermod", "useradd")) and "sudo" in c])

    def test_sudoers_drop_in_passes_this_hosts_visudo(self):
        if not os.access("/usr/sbin/visudo", os.X_OK):
            self.skipTest("visudo not installed")
        _, root, _ = run_card(self.card)
        r = subprocess.run(["/usr/sbin/visudo", "-cf", os.path.join(root, "etc/sudoers.d/marscom")],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_a_drop_in_that_fails_visudo_never_lands_and_the_card_goes_on(self):
        p, root, calls = run_card(self.card, STUB_VISUDO_FAIL="1")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(os.listdir(os.path.join(root, "etc/sudoers.d")), [])  # neither the drop-in nor its copy
        self.assertIn("marscom-card: sudo for marscom NOT set up: its drop-in failed visudo's check, so it was left out",
                      p.stdout.splitlines())
        self.assertTrue(os.path.exists(os.path.join(root, "etc/wireguard/marscom.conf")))  # the tunnel still comes up
        self.assertFalse(os.path.exists(os.path.join(root, "boot/firmware/vendor-data")))  # and the key leaves the card
        self.assertEqual(p.stdout.splitlines()[-1], "marscom-card: done")
        self.assertFalse([c for c in calls if c.startswith(("usermod", "useradd")) and "sudo" in c])

    def test_a_drop_in_that_fails_visudo_leaves_an_earlier_one_as_it_was(self):
        d = pi_setup(self.card)
        write(os.path.join(d, "root", "etc/sudoers.d/marscom"), SUDOERS_LINE, 0o440)
        p, root, _ = run_card(self.card, d=d, STUB_VISUDO_FAIL="1")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(os.listdir(os.path.join(root, "etc/sudoers.d")), ["marscom"])
        with open(os.path.join(root, "etc/sudoers.d/marscom")) as f:
            self.assertEqual(f.read(), SUDOERS_LINE)

    def test_a_second_run_leaves_one_drop_in_the_same(self):
        d = pi_setup(self.card)
        p1, root, _ = run_card(self.card, d=d)
        self.assertEqual(p1.returncode, 0, p1.stdout + p1.stderr)
        p2, root, calls = run_card(self.card, "cloud-init", d=d, STUB_USER_EXISTS="1")
        self.assertEqual(p2.returncode, 0, p2.stdout + p2.stderr)
        drop = os.path.join(root, "etc/sudoers.d/marscom")
        self.assertEqual(os.listdir(os.path.dirname(drop)), ["marscom"])
        with open(drop) as f:
            self.assertEqual(f.read(), SUDOERS_LINE)
        self.assertEqual(mode(drop), 0o440)
        self.assertIn("visudo: drop-in already in place", calls)  # the new one was checked beside the old one
        self.assertIn("usermod --append --groups plugdev,dialout,audio marscom", calls)
        self.assertFalse([c for c in calls if c.startswith("groupadd")])

    def test_marscom_gets_only_the_given_key(self):
        _, root, _ = run_card(self.card)
        ak = os.path.join(root, "home/marscom/.ssh/authorized_keys")
        with open(ak) as f:
            self.assertEqual(f.read(), PUB + "\n")
        self.assertEqual(mode(ak), 0o600)
        self.assertEqual(mode(os.path.dirname(ak)), 0o700)

    def test_wg_file_is_the_config_0600_in_a_0700_dir(self):
        _, root, _ = run_card(self.card)
        wg = os.path.join(root, "etc/wireguard/marscom.conf")
        with open(wg) as f:
            self.assertEqual(f.read(), WG_NORMAL + "\n")
        self.assertEqual(mode(wg), 0o600)
        self.assertEqual(mode(os.path.dirname(wg)), 0o700)

    def sshd_reads(self, root, main_auth, user):
        """sshd -T for one connecting user, with the card's drop-in Included as Debian does."""
        sshd = shutil.which("sshd") or "/usr/sbin/sshd"
        if not os.path.exists(sshd):
            self.skipTest("sshd not installed")
        d = scratch("sshd")
        hk = os.path.join(d, "hostkey")
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", hk], check=True)
        # Debian's own order: the drop-in directory first, then the main file's settings.
        cfg = write(os.path.join(d, "sshd_config"),
                    "Include %s/etc/ssh/sshd_config.d/*.conf\n"
                    "PasswordAuthentication %s\nKbdInteractiveAuthentication %s\nUsePAM yes\n"
                    % (root, main_auth, main_auth))
        p = subprocess.run([sshd, "-T", "-f", cfg, "-h", hk,
                            "-C", "user=%s,host=station.test,addr=192.0.2.5" % user],
                           capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        got = dict(ln.split(" ", 1) for ln in p.stdout.splitlines() if " " in ln)
        return got["passwordauthentication"], got["kbdinteractiveauthentication"], got["pubkeyauthentication"]

    def test_sshd_marscom_is_key_only(self):
        _, root, _ = run_card(self.card)
        for main_auth in ("yes", "no"):
            self.assertEqual(self.sshd_reads(root, main_auth, "marscom"), ("no", "no", "yes"))

    def test_sshd_other_users_keep_their_setting(self):
        _, root, _ = run_card(self.card)
        for main_auth in ("yes", "no"):
            self.assertEqual(self.sshd_reads(root, main_auth, "tester"), (main_auth, main_auth, "yes"))

    def test_it_deletes_itself_from_the_boot_partition(self):
        p, root, _ = run_card(self.card)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertFalse(os.path.exists(os.path.join(root, "boot/firmware/vendor-data")))

    def test_a_failing_setup_step_removes_the_boot_copy(self):
        d = pi_setup(self.card)
        write(os.path.join(d, "stubs", "systemctl"), "#!/bin/sh\n" + SHELL_EXTRA + "exit 42\n", 0o755)
        p, root, calls = run_card(self.card, "cloud-init", d=d)
        self.assertEqual(p.returncode, 42)
        self.assertIn("systemctl mask ModemManager.service", calls)
        self.assertFalse(os.path.exists(os.path.join(root, "boot/firmware/vendor-data")))
        self.assertRegex(p.stderr, r"marscom-card: setup failed at line \d+ \(exit 42\)")

    def test_it_prints_no_secret(self):
        p, _, _ = run_card(self.card)
        for secret in (PRIV, PSK, PUB.split()[1]):
            self.assertNotIn(secret, p.stdout + p.stderr)

    def test_no_network_stops_before_the_tunnel_and_removes_the_boot_copy(self):
        p, root, calls = run_card(self.card, STUB_APT_FAIL="1")
        self.assertEqual(p.returncode, 1)
        self.assertIn("no network after 15 minutes", p.stdout)
        self.assertIn("rerun setup from a private copy", p.stdout)
        self.assertEqual(calls.count("apt-get update -q"), 90)
        self.assertNotIn(INSTALL, calls)
        self.assertFalse(any(c.startswith("shutdown") for c in calls))
        self.assertFalse(os.path.exists(os.path.join(root, RETRY_COPY)))
        self.assertFalse(os.path.exists(os.path.join(root, RETRY_UNIT)))
        self.assertFalse(os.path.exists(os.path.join(root, "etc/wireguard")))
        self.assertFalse(os.path.exists(os.path.join(root, "boot/firmware/vendor-data")))

    def test_second_run_keeps_the_user(self):
        p, _, calls = run_card(self.card, STUB_USER_EXISTS="1")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertFalse(any(c.startswith("useradd") for c in calls))
        self.assertIn("usermod --lock --comment MARSCOM tester access marscom", calls)

    def pi_with_marscom(self, gecos, members, key):
        d = pi_setup(self.card)
        if key is not None:
            write(os.path.join(d, "root", "home/marscom/.ssh/authorized_keys"), key + "\n")
        before = contents(os.path.join(d, "root"))
        p, root, calls = run_card(self.card, d=d, STUB_USER_EXISTS="1", STUB_GECOS=gecos,
                                  STUB_PLUGDEV_MEMBERS=members)
        return p, root, calls, before

    def test_a_marscom_this_card_did_not_make_is_refused(self):
        for gecos, members, key in (("Someone Else,,,", "marscom", PUB),  # another GECOS
                                    ("", "pi,video", PUB),                # not in plugdev
                                    ("", "marscom", OTHER_PUB),           # another key
                                    ("", "marscom", None)):               # no key
            p, root, calls, before = self.pi_with_marscom(gecos, members, key)
            self.assertEqual(p.returncode, 3, (gecos, members, p.stdout + p.stderr))
            self.assertFalse(os.path.exists(os.path.join(root, "boot/firmware/vendor-data")))
            self.assertEqual(p.stdout.splitlines()[-1], "marscom-card: refused: a user named marscom is already here, "
                             "and this setup did not make it; it was left as it is. Setup did not proceed")
            self.assertTrue(all(c.startswith("getent ") for c in calls), calls)
            del before["boot/firmware/vendor-data"]
            self.assertEqual(contents(root), before)

    def test_the_earlier_cards_marscom_is_adopted_and_marked(self):
        p, root, calls, _ = self.pi_with_marscom("", "lp,marscom,netdev", PUB)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(p.stdout.splitlines()[-1], "marscom-card: done")
        self.assertFalse(any(c.startswith("useradd") for c in calls))
        self.assertIn("usermod --lock --comment MARSCOM tester access marscom", calls)

    def test_refuses_without_root_on_a_real_system(self):
        if os.geteuid() == 0:
            self.skipTest("running as root; this check needs a non-root user")
        d = scratch("noroot")
        copy = os.path.join(d, "card.sh")
        shutil.copyfile(self.card, copy)
        env = {k: v for k, v in os.environ.items() if k != "TESTER_CARD_ROOT"}
        p = subprocess.run(["bash", copy], env=env, capture_output=True, text=True)
        self.assertEqual(p.returncode, 2)
        self.assertIn("run it as root", p.stderr)


class FirstBoot(unittest.TestCase):
    """The SDR's packages and group, the one reboot, and the retry of a first boot that failed."""

    @classmethod
    def setUpClass(cls):
        rc, _, se, cls.card = render_good()
        assert rc == 0, se
        with open(cls.card, "rb") as f:
            cls.body = f.read()

    def assert_set_up(self, p, root):
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue(os.path.exists(os.path.join(root, "etc/wireguard/marscom.conf")))
        self.assertFalse(os.path.exists(os.path.join(root, "boot/firmware/vendor-data")))
        self.assertEqual(p.stdout.splitlines()[-1], "marscom-card: done")

    def test_plugdev_is_made_when_missing(self):
        p, _, calls = run_card(self.card, STUB_NO_GROUPS="plugdev")
        self.assertEqual(p.returncode, 0, p.stderr)
        i = calls.index("groupadd --system plugdev")
        self.assertEqual(calls[i - 1], "getent group plugdev")
        self.assertEqual(calls[i + 1:i + 4], ["getent group dialout", "getent group audio",
                                              "usermod --append --groups plugdev,dialout,audio marscom"])
        self.assertEqual([c for c in calls if c.startswith("groupadd")], ["groupadd --system plugdev"])

    def test_dialout_and_audio_are_made_when_missing(self):
        p, _, calls = run_card(self.card, STUB_NO_GROUPS="dialout audio")
        self.assertEqual(p.returncode, 0, p.stderr)
        i = calls.index("getent group plugdev")
        self.assertEqual(calls[i:i + 6], ["getent group plugdev",
                                          "getent group dialout", "groupadd --system dialout",
                                          "getent group audio", "groupadd --system audio",
                                          "usermod --append --groups plugdev,dialout,audio marscom"])

    def test_by_hand_it_never_reboots_and_says_to(self):
        p, root, calls = run_card(self.card)
        self.assert_set_up(p, root)
        self.assertFalse(any(c.startswith("shutdown") for c in calls))
        self.assertEqual(p.stdout.splitlines()[-2:], ["marscom-card: reboot once to finish", "marscom-card: done"])
        self.assertFalse(os.path.exists(os.path.join(root, "var/lib/marscom-setup.rebooted")))

    def test_by_hand_the_message_names_the_folder_it_ran_from(self):
        d = scratch("downloads")
        p0, root, _ = run_card(self.card)  # a root and stubs to borrow
        own = os.path.join(d, "home", "tester", "Downloads")
        os.makedirs(own)
        shutil.copyfile(self.card, os.path.join(own, "vendor-data"))
        env = {"PATH": os.path.join(os.path.dirname(root), "stubs") + ":/usr/bin:/bin", "TESTER_CARD_ROOT": root,
               "STUB_LOG": os.path.join(d, "log"), "HOME": d, "LANG": "C", "STUB_APT_FAIL": "1"}
        p = subprocess.run(["bash", "vendor-data"], env=env, capture_output=True, text=True, cwd=own)
        self.assertEqual(p.returncode, 1)
        self.assertIn("run: sudo bash %s\n" % os.path.realpath(os.path.join(own, "vendor-data")), p.stdout)
        self.assertNotIn("/boot/firmware", p.stdout)
        self.assertTrue(os.path.exists(os.path.join(own, "vendor-data")))

    def test_from_cloud_init_it_reboots_once_after_everything(self):
        p, root, calls = run_card(self.card, "cloud-init")
        self.assert_set_up(p, root)
        self.assertFalse(os.path.exists(os.path.join(root, CLOUD_COPY)))
        self.assertEqual([c for c in calls if c.startswith("shutdown")],
                         ["shutdown -r +1 marscom-card: one reboot to finish the setup"])
        self.assertEqual(calls[-1], "shutdown -r +1 marscom-card: one reboot to finish the setup")
        self.assertTrue(os.path.exists(os.path.join(root, "var/lib/marscom-setup.rebooted")))
        self.assertFalse(os.path.exists(os.path.join(root, RETRY_COPY)))
        self.assertFalse(os.path.exists(os.path.join(root, RETRY_UNIT)))
        # run again (cloud-init's semaphore lost): no second reboot
        p, root, calls = run_card(self.card, "cloud-init", d=os.path.dirname(root))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertFalse(any(c.startswith("shutdown") for c in calls))

    def assert_retry_left(self, p, root, calls):
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("turn it off and on again: setup runs again at every start until it works", p.stdout)
        copy = os.path.join(root, RETRY_COPY)
        with open(copy, "rb") as f:
            self.assertEqual(f.read(), self.body)
        self.assertEqual(mode(copy), 0o700)
        self.assertEqual(mode(os.path.dirname(copy)), 0o700)
        unit = os.path.join(root, RETRY_UNIT)
        self.assertEqual(mode(unit), 0o644)
        with open(unit) as f:
            text = f.read().splitlines()
        for line in ("After=network-online.target", "Wants=network-online.target",
                     "ConditionPathExists=/var/lib/marscom-setup/setup.sh", "Type=oneshot",
                     "ExecStart=/bin/bash /var/lib/marscom-setup/setup.sh", "WantedBy=multi-user.target"):
            self.assertIn(line, text)
        self.assertFalse(os.path.exists(os.path.join(root, "boot/firmware/vendor-data")))  # the key stays root's
        self.assertFalse(os.path.exists(os.path.join(root, "etc/wireguard")))
        self.assertFalse(any(c.startswith("shutdown") for c in calls))
        for secret in (PRIV, PSK, PUB.split()[1]):
            self.assertNotIn(secret, p.stdout + p.stderr)

    def test_no_network_at_first_boot_is_retried_at_every_boot_until_it_works(self):
        p, root, calls = run_card(self.card, "cloud-init", STUB_APT_FAIL="1")
        self.assert_retry_left(p, root, calls)
        self.assertEqual(calls[-2:], ["systemctl daemon-reload", "systemctl enable marscom-setup.service"])
        d = os.path.dirname(root)
        # the next boot, still no network: the unit fails and stays, for the boot after
        p, root, calls = run_card(self.card, "retry", d=d, STUB_APT_FAIL="1")
        self.assertEqual(p.returncode, 1)
        self.assertIn("turn it off and on again", p.stdout)
        self.assertTrue(os.path.exists(os.path.join(root, RETRY_COPY)))
        self.assertTrue(os.path.exists(os.path.join(root, RETRY_UNIT)))
        self.assertNotIn("systemctl enable marscom-setup.service", calls)
        # the boot after, the network is up: it finishes, removes the unit and its copy, and reboots once
        p, root, calls = run_card(self.card, "retry", d=d)
        self.assert_set_up(p, root)
        self.assertIn(INSTALL, calls)
        for c in ("systemctl disable marscom-setup.service", "systemctl daemon-reload"):
            self.assertIn(c, calls)
        self.assertFalse(os.path.exists(os.path.join(root, RETRY_UNIT)))
        self.assertFalse(os.path.exists(os.path.join(root, "var/lib/marscom-setup")))
        self.assertEqual(calls[-1], "shutdown -r +1 marscom-card: one reboot to finish the setup")
        self.assertLess(calls.index("systemctl disable marscom-setup.service"), len(calls) - 1)
        self.assertEqual(tree(root) - {"var", "var/lib", "var/lib/cloud"} - {x for x in tree(root)
                                                                             if x.startswith("var/lib/cloud/")},
                         {"boot", "boot/firmware", "home", "home/marscom", "home/marscom/.ssh",
                          "home/marscom/.ssh/authorized_keys", "etc", "etc/ssh", "etc/ssh/sshd_config.d",
                          "etc/ssh/sshd_config.d/00-marscom.conf", "etc/wireguard", "etc/wireguard/marscom.conf",
                          "etc/sudoers.d", "etc/sudoers.d/marscom",
                          "etc/systemd", "etc/systemd/system", "var/lib/marscom-setup.rebooted"})

    def test_a_failed_install_at_first_boot_is_retried_too(self):
        p, root, calls = run_card(self.card, "cloud-init", STUB_INSTALL_FAIL="1")
        self.assert_retry_left(p, root, calls)
        self.assertIn("the software did not install", p.stdout)
        p, root, calls = run_card(self.card, "retry", d=os.path.dirname(root))
        self.assert_set_up(p, root)

    def test_a_failed_install_by_hand_removes_the_boot_copy(self):
        p, root, calls = run_card(self.card, STUB_INSTALL_FAIL="1")
        self.assertEqual(p.returncode, 1)
        self.assertIn("the software did not install. Connect the Pi to the internet and rerun setup from a private copy",
                      p.stdout)
        self.assertFalse(os.path.exists(os.path.join(root, "boot/firmware/vendor-data")))
        self.assertFalse(os.path.exists(os.path.join(root, RETRY_UNIT)))


class Refuses(unittest.TestCase):
    def refused(self, wg=WG_GOOD, pub=PUB, label="NOCALL", needle=None):
        rc, so, se, card = render_good(label=label, wg=wg, pub=pub)
        self.assertEqual(rc, 2, se)
        self.assertEqual(so, "")
        self.assertTrue(se.startswith("tester_card.py: refused: "), se)
        self.assertFalse(os.path.exists(card))
        for secret in (PRIV, PSK, PEER_PUB, PUB.split()[1], OTHER_PUB.split()[1]):
            self.assertNotIn(secret, se)
        if needle:
            self.assertIn(needle, se)

    def test_two_peers(self):
        self.refused(wg=WG_GOOD + "\n[Peer]\nPublicKey = %s\nEndpoint = 198.51.100.8:51820\n"
                     "AllowedIPs = 192.0.2.2/32\n" % wg_key(), needle="exactly one [Peer]")

    def test_no_peer(self):
        self.refused(wg=WG_GOOD.split("[Peer]")[0], needle="exactly one [Peer]")

    def test_two_interfaces(self):
        self.refused(wg="[Interface]\nPrivateKey = %s\nAddress = 192.0.2.18/32\n" % wg_key() + WG_GOOD,
                     needle="exactly one [Interface]")

    def test_hooks(self):
        for hook in ("PostUp", "PreUp", "PostDown", "PreDown"):
            self.refused(wg=WG_GOOD.replace("Address =", "%s = touch /x\nAddress =" % hook),
                         needle="hooks run as root")

    def test_dns(self):
        self.refused(wg=WG_GOOD.replace("Address =", "DNS = 192.0.2.1\nAddress ="), needle="resolvconf")

    def test_listen_port(self):
        self.refused(wg=WG_GOOD.replace("Address =", "ListenPort = 51820\nAddress ="), needle="ListenPort")

    def test_full_tunnel_and_wide_allowed_ips(self):
        # The site's Address is a /32, so the pool is one host and only host routes pass.
        for wide in ("0.0.0.0/0", "::/0", "192.0.2.0/24", "198.51.100.0/24", "192.0.2.1/32, 0.0.0.0/0",
                     "192.0.2.1/32, 198.51.100.0/25", "2001:db8::/64"):
            self.refused(wg=WG_GOOD.replace("AllowedIPs = 192.0.2.1/32", "AllowedIPs = " + wide),
                         needle="AllowedIPs entry")

    def test_wider_than_the_pool(self):
        pooled = WG_GOOD.replace("Address = 192.0.2.17/32", "Address = 192.0.2.17/24")
        for wide in ("192.0.2.0/23", "0.0.0.0/0", "198.51.100.0/24"):
            self.refused(wg=pooled.replace("AllowedIPs = 192.0.2.1/32", "AllowedIPs = " + wide),
                         needle="AllowedIPs entry")

    def test_unknown_key(self):
        self.refused(wg=WG_GOOD.replace("Address =", "Table = off\nAddress ="), needle="Table")

    def test_missing_required(self):
        self.refused(wg=WG_GOOD.replace("Endpoint = 198.51.100.7:51820\n", ""), needle="no Endpoint")
        self.refused(wg=WG_GOOD.replace("PrivateKey = %s\n" % PRIV, ""), needle="no PrivateKey")

    def test_bad_values_never_echoed(self):
        self.refused(wg=WG_GOOD.replace(PRIV, PRIV[:-2] + "!="), needle="PrivateKey value is not")
        self.refused(wg=WG_GOOD.replace("198.51.100.7:51820", "198.51.100.7"), needle="Endpoint value")
        self.refused(wg=WG_GOOD.replace("192.0.2.17/32", "192.0.2.300/32"), needle="Address value")

    def test_heredoc_delimiter_cannot_ride_in(self):
        self.refused(wg=WG_GOOD + "MARSCOM_WG_EOF\nrm -rf /\n", needle="not key = value")

    def test_not_a_wg_config(self):
        self.refused(wg="hello\n", needle="not key = value")
        self.refused(wg="", needle="no section")

    def test_two_pubkeys(self):
        self.refused(pub=PUB + "\n" + OTHER_PUB, needle="exactly one ssh public key")

    def test_private_key_as_pubkey(self):
        with open(KEY) as f:
            self.refused(pub=f.read(), needle="private key")

    def test_pubkey_with_options(self):
        self.refused(pub='command="/bin/sh" ' + PUB, needle="options")

    def test_pubkey_body_mismatch(self):
        t, b, c = PUB.split()
        self.refused(pub="ssh-rsa %s %s" % (b, c), needle="does not match")
        self.refused(pub="%s AAAA%s %s" % (t, b[4:-4], c), needle="pubkey")

    def test_pubkey_comment_with_quote(self):
        self.refused(pub=PUB + "'x", needle="comment")

    def test_bad_label(self):
        self.refused(label="no/slash", needle="LABEL")
        self.refused(label="a" * 33, needle="LABEL")


class Unit(unittest.TestCase):
    def test_check_wg_conf_normalises(self):
        self.assertEqual(tc.check_wg_conf(WG_GOOD.replace("\n", "\r\n")), WG_NORMAL)

    def test_endpoint_forms(self):
        self.assertTrue(tc._endpoint("vpn.example.net:51820"))
        self.assertTrue(tc._endpoint("[2001:db8::1]:51820"))
        self.assertFalse(tc._endpoint("vpn.example.net:0"))
        self.assertFalse(tc._endpoint("bad host:51820"))

    def test_main_returns_2_on_refusal(self):
        d = scratch("unit")
        wgf = write(os.path.join(d, "wg.conf"), "nope\n")
        pkf = write(os.path.join(d, "k.pub"), PUB)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            rc = tc.main(["render", "NOCALL", "--wg-conf", wgf, "--pubkey", pkf, "--out", os.path.join(d, "o")])
        self.assertEqual(rc, 2)
        self.assertFalse(os.path.exists(os.path.join(d, "o", "vendor-data")))


# ---------------------------------------------------------------- the PC's marscom-setup.sh (render --pc)

PC_STUBS = ("systemctl", "useradd", "usermod", "groupadd", "getent", "apt-get", "chown", "visudo", "dpkg-query", "ss")
PC_STUB_BODY = {
    # state that a real system keeps lives in $STUB_STATE, beside the scratch root, never in it
    # the user marscom is $STUB_STATE/user, which holds its GECOS; $STUB_STATE/in-plugdev, its membership
    "getent": ("if [ \"$1\" = group ]; then [ -n \"${STUB_NO_PLUGDEV:-}\" ] && exit 2\n"
               "m=; [ -e \"$STUB_STATE/in-plugdev\" ] && m=marscom; echo \"plugdev:x:46:$m\"; exit 0; fi\n"
               "if [ \"$1\" = passwd ] && [ -e \"$STUB_STATE/user\" ]; then\n"
               "echo \"marscom:x:1001:1001:$(cat \"$STUB_STATE/user\"):/home/marscom:/bin/bash\"; exit 0; fi\n"
               "exit 2\n"),
    "useradd": ("mkdir -p \"$TESTER_CARD_ROOT/home/marscom\"; : >\"$STUB_STATE/user\"\n"
                "while [ $# -gt 0 ]; do [ \"$1\" = --comment ] && printf '%s' \"$2\" >\"$STUB_STATE/user\"; shift; done\n"),
    "usermod": ("while [ $# -gt 0 ]; do [ \"$1\" = --comment ] && printf '%s' \"$2\" >\"$STUB_STATE/user\"\n"
                "[ \"$1\" = --groups ] && case \",$2,\" in *,plugdev,*) : >\"$STUB_STATE/in-plugdev\" ;; esac; shift; done\n"),
    "apt-get": ("[ \"$1\" = update ] && [ -n \"${STUB_APT_FAIL:-}\" ] && exit 100\n"
                "[ \"$1\" = install ] && [ -n \"${STUB_INSTALL_FAIL:-}\" ] && exit 100\n"
                "[ \"$1\" = install ] && : >\"$STUB_STATE/openssh-installed\"\nexit 0\n"),
    "visudo": ("[ -n \"${STUB_VISUDO_FAIL:-}\" ] && exit 1\n"
               "[ -x /usr/sbin/visudo ] && exec /usr/sbin/visudo -cf \"$2\"\nexit 0\n"),
    "systemctl": ("[ -n \"${STUB_SYSTEMCTL_FAIL:-}\" ] && [ \"$1\" = \"$STUB_SYSTEMCTL_FAIL\" ] && exit 1\n"
                  "case \"$1\" in\n"
                  "is-enabled) [ -n \"${STUB_SSH_SOCKET:-}\" ] && exit 0; exit 1 ;;\n"
                  "is-active) [ -e \"$STUB_STATE/wg-up\" ] && exit 0; exit 3 ;;\n"
                  "restart) [ \"$2\" = wg-quick@marscom.service ] && : >\"$STUB_STATE/wg-up\" ;;\n"
                  "esac\nexit 0\n"),
    "dpkg-query": ("if [ \"$3\" = openssh-server ] && { [ -e \"$STUB_STATE/openssh-installed\" ] || "
                   "[ -n \"${STUB_OPENSSH:-}\" ]; }; then printf 'install ok installed'; exit 0; fi\n"
                   "if [ -n \"${STUB_PKG:-}\" ] && [ \"$3\" = \"$STUB_PKG\" ]; then printf 'install ok installed'; exit 0; fi\n"
                   "exit 1\n"),
    "ss": "[ -n \"${STUB_SS22:-}\" ] && echo 'LISTEN 0 128 0.0.0.0:22 0.0.0.0:*'\nexit 0\n",
    "ufw": "[ \"$1\" = status ] && echo \"Status: $STUB_UFW\"\nexit 0\n",
}
OS_MINT = 'NAME="Linux Mint"\nVERSION="22 (Wilma)"\nID=linuxmint\nID_LIKE="ubuntu debian"\nPRETTY_NAME="Linux Mint 22"\n'
OS_UBUNTU = 'PRETTY_NAME="Ubuntu 24.04.1 LTS"\nNAME="Ubuntu"\nID=ubuntu\nID_LIKE=debian\n'
OS_DEBIAN = 'PRETTY_NAME="Debian GNU/Linux 12 (bookworm)"\nNAME="Debian GNU/Linux"\nID=debian\n'
OS_FEDORA = 'NAME="Fedora Linux"\nID=fedora\nPRETTY_NAME="Fedora Linux 40"\n'
OS_ARCH = 'NAME="Arch Linux"\nID=arch\nPRETTY_NAME="Arch Linux"\n'
OS_DEBIAN10 = 'PRETTY_NAME="Debian GNU/Linux 10 (buster)"\nID=debian\nVERSION_ID="10"\n'
OS_DEBIAN11 = 'PRETTY_NAME="Debian GNU/Linux 11 (bullseye)"\nID=debian\nVERSION_ID="11"\n'
OS_UBUNTU1804 = 'PRETTY_NAME="Ubuntu 18.04.6 LTS"\nID=ubuntu\nID_LIKE=debian\nVERSION_ID="18.04"\n'
OS_MINT19 = ('PRETTY_NAME="Linux Mint 19.3"\nID=linuxmint\nID_LIKE="ubuntu debian"\nVERSION_ID="19.3"\n'
             'UBUNTU_CODENAME=bionic\n')
OS_LMDE4 = ('PRETTY_NAME="LMDE 4 (debbie)"\nID=linuxmint\nID_LIKE=debian\nVERSION_ID="4"\n'
            'DEBIAN_CODENAME=buster\n')
OS_MINT21 = ('PRETTY_NAME="Linux Mint 21.3"\nID=linuxmint\nID_LIKE="ubuntu debian"\nVERSION_ID="21.3"\n'
             'UBUNTU_CODENAME=jammy\n')
DEBIAN_SSHD = "Include /etc/ssh/sshd_config.d/*.conf\n\n#Port 22\nKbdInteractiveAuthentication no\nUsePAM yes\n"
NOPW = "etc/ssh/sshd_config.d/00-marscom-no-passwords.conf"
OS_SUSE = 'NAME="openSUSE Tumbleweed"\nID="opensuse-tumbleweed"\nID_LIKE="opensuse suse"\n'
WG_MARK = "# marscom-setup: the MARSCOM tester tunnel. Written by marscom-setup.sh; run that again to change it."
UFW_RULE = "ufw allow in on marscom to any port 22 proto tcp comment marscom-setup"
PC_READS = ("dpkg-query", "ss", "ufw status", "systemctl is-", "getent")  # calls that change nothing
PI_ONLY = ("cloud-init", "/var/lib/cloud", "/boot/firmware", "marscom-setup.service", "daemon-reload", "shutdown",
           "reboot", "rm -f -- \"$0\"", "REBOOTED", "RETRY")


def render_pc(label="NOCALL", wg=WG_GOOD, pub=PUB):
    d = scratch("render-pc")
    wgf = write(os.path.join(d, "in", "wg.conf"), wg)
    pkf = write(os.path.join(d, "in", "key.pub"), pub + "\n", 0o644)
    out = os.path.join(d, "out")
    rc, so, se = run_tool("render", label, "--pc", "--wg-conf", wgf, "--pubkey", pkf, "--out", out)
    return rc, so, se, os.path.join(out, "marscom-setup.sh")


def pc_setup(os_release=OS_MINT, ufw=None):
    """A scratch PC: root/ with etc/os-release, stubs/ (ufw only when ufw is a state), state/."""
    d = scratch("pc")
    root = os.path.join(d, "root")
    if os_release is not None:
        write(os.path.join(root, "etc", "os-release"), os_release, 0o644)
    else:
        os.makedirs(os.path.join(root, "etc"))
    os.makedirs(os.path.join(d, "state"))
    stubs = os.path.join(d, "stubs")
    for name in PC_STUBS + (("ufw",) if ufw else ()):
        write(os.path.join(stubs, name), "#!/bin/sh\n" + SHELL_EXTRA + PC_STUB_BODY.get(name, "exit 0\n"), 0o755)
    return d


def run_pc(script, d, name="marscom-setup.sh", ufw=None, shell="bash", **env_extra):
    """Run the rendered PC script, copied as name into d/Downloads, by hand (shell name), against d's root."""
    dl = os.path.join(d, "Downloads")
    os.makedirs(dl, exist_ok=True)
    shutil.copyfile(script, os.path.join(dl, name))
    log = os.path.join(d, "calls.log")
    open(log, "w").close()
    root = os.path.join(d, "root")
    env = {"PATH": os.path.join(d, "stubs") + ":/usr/bin:/bin", "TESTER_CARD_ROOT": root, "STUB_LOG": log,
           "STUB_STATE": os.path.join(d, "state"), "HOME": d, "LANG": "C"}
    if ufw:
        env["STUB_UFW"] = ufw
    env.update(env_extra)
    p = subprocess.run([shell, name], env=env, capture_output=True, text=True, cwd=dl)
    with open(log) as f:
        calls = f.read().splitlines()
    return p, root, [SUDOERS_TMP_RE.sub("/etc/sudoers.d/.marscom.XXXXXX", c) for c in calls]


def contents(root):
    got = {}
    for rel in sorted(tree(root)):
        path = os.path.join(root, rel)
        got[rel] = (mode(path), None if os.path.isdir(path) else open(path, "rb").read())
    return got


PC_FIRST_CALLS = [
    "dpkg-query -W -f=${Status} openssh-server",
    "dpkg-query -W -f=${Status} dropbear",
    "dpkg-query -W -f=${Status} dropbear-bin",
    "dpkg-query -W -f=${Status} tinysshd",
    "dpkg-query -W -f=${Status} lsh-server",
    "ss -Hltn sport = :22",
    "getent passwd marscom",
    "systemctl mask ModemManager.service",
    "systemctl stop ModemManager.service",
    "useradd --create-home --shell /bin/bash --user-group --comment MARSCOM tester access marscom",
    "usermod --lock --comment MARSCOM tester access marscom",
    "getent group plugdev",
    "getent group dialout",
    "getent group audio",
    "usermod --append --groups plugdev,dialout,audio marscom",
    "chown -R marscom:marscom {root}/home/marscom/.ssh",
    "visudo -cf {root}/etc/sudoers.d/.marscom.XXXXXX",
    "apt-get update -q",
    INSTALL,
    "systemctl is-enabled --quiet ssh.socket",
    "systemctl enable ssh.service",
    "systemctl reload-or-restart ssh.service",
    "systemctl enable wg-quick@marscom.service",
    "systemctl restart wg-quick@marscom.service",
]
PC_TREE = {"etc", "etc/os-release", "home", "home/marscom", "home/marscom/.ssh", "home/marscom/.ssh/authorized_keys",
           "etc/ssh", "etc/ssh/sshd_config.d", "etc/ssh/sshd_config.d/00-marscom.conf",
           "etc/ssh/sshd_config.d/00-marscom-no-passwords.conf", "etc/wireguard",
           "etc/wireguard/marscom.conf", "etc/sudoers.d", "etc/sudoers.d/marscom"}


class PcRender(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rc, cls.so, cls.se, cls.script = render_pc()
        assert cls.rc == 0, cls.se
        with open(cls.script) as f:
            cls.body = f.read()

    def test_writes_marscom_setup_sh_0600_and_prints_only_path_and_sha(self):
        self.assertEqual(sorted(os.listdir(os.path.dirname(self.script))), ["marscom-setup.sh"])
        self.assertEqual(mode(self.script), 0o600)
        with open(self.script, "rb") as f:
            digest = hashlib.sha256(f.read()).hexdigest()
        self.assertEqual(self.so.splitlines(), ["wrote %s" % self.script, "sha256 %s" % digest])
        self.assertEqual(self.se, "")
        for secret in (PRIV, PSK, PEER_PUB, PUB.split()[1]):
            self.assertNotIn(secret, self.so + self.se)

    def test_holds_the_inputs_the_common_steps_and_nothing_left_of_the_templates(self):
        self.assertNotIn("@@", self.body)
        self.assertNotIn("# ---- common body ----", self.body)
        self.assertIn("station NOCALL.", self.body)
        self.assertEqual(self.body.count(PRIV), 1)
        self.assertIn(WG_NORMAL, self.body)
        self.assertEqual(self.body.count("MARSCOM_KEY='" + PUB + "'"), 1)
        with open(tc.COMMON) as f:
            common = f.read().split(tc.COMMON_CUT, 1)[1].replace("@@PUBKEY@@", PUB)
        self.assertIn(common, self.body)
        _, _, _, card = render_good()
        with open(card) as f:
            self.assertIn(common, f.read())  # the Pi card carries the same steps

    def test_no_pi_only_steps(self):
        for word in PI_ONLY:
            self.assertNotIn(word, self.body)
        self.assertNotIn("not_yet", self.body)

    def test_bash_parses_it(self):
        p = subprocess.run(["bash", "-n", self.script], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_shellcheck_is_clean_rendered_template_and_common(self):
        for path in (self.script, tc.TEMPLATE_PC, tc.COMMON):
            p = subprocess.run(["shellcheck", "-s", "bash", path], capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, path + "\n" + p.stdout + p.stderr)

    def test_refuses_an_existing_file(self):
        d = os.path.dirname(os.path.dirname(self.script))
        rc, so, se = run_tool("render", "NOCALL", "--pc", "--wg-conf", os.path.join(d, "in", "wg.conf"),
                              "--pubkey", os.path.join(d, "in", "key.pub"), "--out", os.path.dirname(self.script))
        self.assertEqual(rc, 2)
        self.assertIn("already there", se)

    def test_the_same_refusals_as_the_card(self):
        rc, so, se, path = render_pc(wg=WG_GOOD.replace("Address =", "PostUp = touch /x\nAddress ="))
        self.assertEqual((rc, so), (2, ""))
        self.assertIn("hooks run as root", se)
        self.assertFalse(os.path.exists(path))


class Pc(unittest.TestCase):
    """The rendered PC script, run by hand against a scratch root with stubbed system commands."""

    @classmethod
    def setUpClass(cls):
        rc, _, se, cls.script = render_pc()
        assert rc == 0, se

    def first_calls(self, root):
        return [c.replace("{root}", root) for c in PC_FIRST_CALLS]

    def assert_done(self, p):
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(p.stdout.splitlines()[-1], "marscom-setup: done")
        for secret in (PRIV, PSK, PUB.split()[1]):
            self.assertNotIn(secret, p.stdout + p.stderr)

    def assert_refused(self, p, calls, root, code, needle, before):
        self.assertEqual(p.returncode, code, p.stdout + p.stderr)
        last = p.stdout.splitlines()[-1]
        self.assertTrue(last.startswith("marscom-setup: refused: "), last)
        self.assertTrue(last.endswith("Nothing was changed"), last)
        self.assertIn(needle, last)
        self.assertFalse([c for c in calls if not c.startswith(PC_READS)], calls)
        self.assertEqual(contents(root), before)

    def test_first_run_sets_up_exactly_the_six_things(self):
        d = pc_setup()
        p, root, calls = run_pc(self.script, d)
        self.assert_done(p)
        self.assertEqual(calls, self.first_calls(root))
        self.assertEqual(tree(root), PC_TREE)
        out = p.stdout.splitlines()
        self.assertEqual(out[0], "marscom-setup: this PC: Linux Mint 22; apt-based, supported")
        self.assertIn("marscom-setup: ssh: no ssh server yet; OpenSSH will be installed, taking keys only", out)
        self.assertIn("marscom-setup: firewall: no ufw; no rule will be added", out)
        self.assertIn("marscom-setup: tunnel marscom up, and up at every start", out)
        self.assertIn("marscom-setup: saga reaches marscom by ssh over the marscom tunnel, with saga's key only", out)

    def test_files_are_the_pis_plus_the_tunnels_mark(self):
        d = pc_setup()
        _, root, _ = run_pc(self.script, d)
        with open(os.path.join(root, "etc/wireguard/marscom.conf")) as f:
            self.assertEqual(f.read(), WG_MARK + "\n" + WG_NORMAL + "\n")
        self.assertEqual(mode(os.path.join(root, "etc/wireguard/marscom.conf")), 0o600)
        self.assertEqual(mode(os.path.join(root, "etc/wireguard")), 0o700)
        self.assertEqual(os.listdir(os.path.join(root, "etc/wireguard")), ["marscom.conf"])
        with open(os.path.join(root, "home/marscom/.ssh/authorized_keys")) as f:
            self.assertEqual(f.read(), PUB + "\n")
        drop = os.path.join(root, "etc/sudoers.d/marscom")
        with open(drop) as f:
            self.assertEqual(f.read(), SUDOERS_LINE)
        self.assertEqual(mode(drop), 0o440)
        _, _, _, card = render_good()
        pp, proot, _ = run_card(card)
        self.assertEqual(pp.returncode, 0, pp.stderr)
        for rel in ("etc/ssh/sshd_config.d/00-marscom.conf", "etc/sudoers.d/marscom",
                    "home/marscom/.ssh/authorized_keys"):
            with open(os.path.join(root, rel), "rb") as a, open(os.path.join(proot, rel), "rb") as b:
                self.assertEqual(a.read(), b.read(), rel)

    def test_the_mark_is_a_comment_line(self):
        # wg-quick strips everything from a # to the end of each line before it reads the config (parse_options:
        # stripped="${line%%\#*}"): the mark, one line starting "# ", is nothing to it.
        self.assertTrue(WG_MARK.startswith("# "))
        self.assertNotIn("\n", WG_MARK)

    def test_supported_systems(self):
        for name, text in (("mint", OS_MINT), ("ubuntu", OS_UBUNTU), ("debian", OS_DEBIAN)):
            d = pc_setup(os_release=text)
            p, root, calls = run_pc(self.script, d)
            self.assert_done(p)
            self.assertEqual(calls, self.first_calls(root), name)

    def test_usr_lib_os_release_is_read_when_etc_has_none(self):
        d = pc_setup(os_release=None)
        write(os.path.join(d, "root", "usr", "lib", "os-release"), OS_UBUNTU, 0o644)
        p, _, _ = run_pc(self.script, d)
        self.assert_done(p)

    def test_other_systems_are_refused_with_exit_2_changing_nothing(self):
        for text, shown in ((OS_FEDORA, "Fedora Linux 40"), (OS_ARCH, "Arch Linux"),
                            (OS_SUSE, "an unknown system")):
            d = pc_setup(os_release=text)
            before = contents(os.path.join(d, "root"))
            p, root, calls = run_pc(self.script, d)
            self.assert_refused(p, calls, root, 2, "this setup is for Linux Mint, Ubuntu or Debian (apt-based); "
                                                   "this PC runs " + shown, before)
            self.assertEqual(calls, [])
        d = pc_setup(os_release=None)
        before = contents(os.path.join(d, "root"))
        p, root, calls = run_pc(self.script, d)
        self.assert_refused(p, calls, root, 2, "no /etc/os-release", before)

    def test_not_bash_is_refused_with_exit_2(self):
        if not os.path.exists("/bin/sh") or os.path.realpath("/bin/sh").endswith("bash"):
            self.skipTest("/bin/sh is bash here")
        d = pc_setup()
        before = contents(os.path.join(d, "root"))
        p, root, calls = run_pc(self.script, d, shell="/bin/sh")
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn("refused: run it with bash", p.stdout)
        self.assertEqual((calls, contents(root)), ([], before))

    def test_refuses_without_root_on_a_real_system(self):
        if os.geteuid() == 0:
            self.skipTest("running as root; this check needs a non-root user")
        d = scratch("pc-noroot")
        copy = os.path.join(d, "marscom-setup.sh")
        shutil.copyfile(self.script, copy)
        env = {k: v for k, v in os.environ.items() if k != "TESTER_CARD_ROOT"}
        p = subprocess.run(["bash", copy], env=env, capture_output=True, text=True)
        self.assertEqual(p.returncode, 2)
        self.assertIn("refused: run it as root: sudo bash", p.stdout)

    def refuses_3(self, needle, prepare=None, **env):
        d = pc_setup()
        root = os.path.join(d, "root")
        if prepare:
            prepare(root)
        before = contents(root)
        p, root, calls = run_pc(self.script, d, **env)
        self.assert_refused(p, calls, root, 3, needle, before)
        return p, calls

    def test_a_foreign_marscom_config_is_refused(self):
        def foreign(root):
            write(os.path.join(root, "etc/wireguard/marscom.conf"), "[Interface]\nPrivateKey = x\n")
        self.refuses_3("/etc/wireguard/marscom.conf) that this setup did not make", foreign)
        self.refuses_3("/usr/local/etc/wireguard/marscom.conf",
                       lambda r: write(os.path.join(r, "usr/local/etc/wireguard/marscom.conf"), "[Interface]\n"))

    def test_a_foreign_marscom_interface_is_refused(self):
        self.refuses_3("a network interface named marscom",
                       lambda r: os.makedirs(os.path.join(r, "sys/class/net/marscom")))
        self.refuses_3("a NetworkManager connection",
                       lambda r: write(os.path.join(r, "etc/NetworkManager/system-connections/wg.nmconnection"),
                                       "[connection]\nid=wg\ntype=wireguard\ninterface-name=marscom\n"))

    def test_our_own_interface_is_not_refused(self):
        d = pc_setup()
        p, root, _ = run_pc(self.script, d)
        self.assert_done(p)
        os.makedirs(os.path.join(root, "sys/class/net/marscom"))  # the tunnel is up
        p, _, _ = run_pc(self.script, d)
        self.assert_done(p)
        self.assertIn("marscom-setup: the marscom tunnel is this setup's own, from an earlier run: running again",
                      p.stdout.splitlines())

    def test_an_ssh_server_that_is_not_openssh_is_refused(self):
        for pkg in ("dropbear", "dropbear-bin", "tinysshd"):
            self.refuses_3("this PC's ssh server is %s, not OpenSSH" % pkg, STUB_PKG=pkg)
        self.refuses_3("something that is not OpenSSH already listens for ssh (port 22)", STUB_SS22="1")

    def test_an_installed_openssh_is_kept(self):
        d = pc_setup()
        p, root, calls = run_pc(self.script, d, STUB_OPENSSH="1", STUB_SS22="1", STUB_PKG="dropbear")
        self.assert_done(p)
        self.assertFalse(os.path.exists(os.path.join(root, NOPW)))
        self.assertNotIn("keys only, for every account", p.stdout)
        self.assertEqual(calls[0], "dpkg-query -W -f=${Status} openssh-server")
        self.assertFalse([c for c in calls if c.startswith("ss ") or "dropbear" in c])
        self.assertIn("marscom-setup: ssh: OpenSSH is installed; kept, with its settings", p.stdout.splitlines())

    def test_a_fresh_openssh_takes_keys_only_for_every_account(self):
        d = pc_setup()
        p, root, calls = run_pc(self.script, d)
        self.assert_done(p)
        with open(os.path.join(root, NOPW)) as f:
            self.assertEqual(f.read(), "# marscom-setup: this PC had no ssh server, and the one it installed takes "
                             "keys only, for every account.\nPasswordAuthentication no\nKbdInteractiveAuthentication no\n")
        self.assertEqual(mode(os.path.join(root, NOPW)), 0o644)
        self.assertIn("marscom-setup: ssh: new on this PC, so remote login takes keys only, for every account",
                      p.stdout.splitlines())
        self.assertLess(p.stdout.index("keys only, for every account"), p.stdout.index("installing openssh-server"))
        # sshd itself, with Debian's main file saying yes: every account is key only, marscom too
        for user in ("marscom", "tester"):
            self.assertEqual(Card.sshd_reads(self, root, "yes", user), ("no", "no", "yes"), user)
        # a rerun finds OpenSSH installed and leaves the drop-in as it is
        p, root2, _ = run_pc(self.script, d)
        self.assert_done(p)
        self.assertTrue(os.path.exists(os.path.join(root2, NOPW)))
        self.assertIn("marscom-setup: ssh: OpenSSH is installed; kept, with its settings", p.stdout.splitlines())

    def test_an_installed_openssh_keeps_other_accounts_as_they_were(self):
        d = pc_setup()
        p, root, _ = run_pc(self.script, d, STUB_OPENSSH="1")
        self.assert_done(p)
        for main_auth in ("yes", "no"):
            self.assertEqual(Card.sshd_reads(self, root, main_auth, "tester"), (main_auth, main_auth, "yes"))
            self.assertEqual(Card.sshd_reads(self, root, main_auth, "marscom"), ("no", "no", "yes"))

    def pc_with_marscom(self, gecos, in_plugdev, key):
        d = pc_setup()
        state = os.path.join(d, "state")
        write(os.path.join(state, "user"), gecos)
        if in_plugdev:
            write(os.path.join(state, "in-plugdev"), "")
        if key is not None:
            write(os.path.join(d, "root", "home/marscom/.ssh/authorized_keys"), key + "\n")
        return d

    def test_a_marscom_this_setup_did_not_make_is_refused_with_exit_3(self):
        for gecos, in_plugdev, key in (("Someone Else,,,", True, PUB), ("", False, PUB), ("", True, OTHER_PUB),
                                       ("", True, None)):
            d = self.pc_with_marscom(gecos, in_plugdev, key)
            root = os.path.join(d, "root")
            before = contents(root)
            p, root, calls = run_pc(self.script, d)
            self.assert_refused(p, calls, root, 3, "a user named marscom is already here, and this setup did not "
                                                   "make it; it was left as it is", before)
            with open(os.path.join(d, "state", "user")) as f:
                self.assertEqual(f.read(), gecos)  # not marked

    def test_the_earlier_cards_marscom_is_adopted_and_marked(self):
        d = self.pc_with_marscom("", True, PUB)
        p, root, calls = run_pc(self.script, d, STUB_OPENSSH="1")
        self.assert_done(p)
        self.assertFalse(any(c.startswith("useradd") for c in calls))
        self.assertIn("usermod --lock --comment MARSCOM tester access marscom", calls)
        with open(os.path.join(d, "state", "user")) as f:
            self.assertEqual(f.read(), "MARSCOM tester access")
        p, _, calls = run_pc(self.script, d, STUB_OPENSSH="1")  # and is ours by its mark from then on
        self.assert_done(p)
        self.assertNotIn("getent group plugdev", calls[:calls.index("systemctl mask ModemManager.service")])

    def test_old_releases_are_refused_with_exit_2(self):
        for text, shown in ((OS_DEBIAN10, "Debian GNU/Linux 10 (buster)"), (OS_UBUNTU1804, "Ubuntu 18.04.6 LTS"),
                            (OS_MINT19, "Linux Mint 19.3"), (OS_LMDE4, "LMDE 4 (debbie)")):
            d = pc_setup(os_release=text)
            before = contents(os.path.join(d, "root"))
            p, root, calls = run_pc(self.script, d)
            self.assert_refused(p, calls, root, 2, "this setup needs Debian 11, Ubuntu 20.04, Linux Mint 20 or "
                                                   "newer; this PC runs " + shown, before)
            self.assertEqual(calls, [])
        for text in (OS_DEBIAN11, OS_MINT21):
            d = pc_setup(os_release=text)
            p, _, _ = run_pc(self.script, d)
            self.assert_done(p)

    def test_an_sshd_config_without_the_include_is_refused_with_exit_2(self):
        for body in ("#Port 22\nUsePAM yes\n", "#Include /etc/ssh/sshd_config.d/*.conf\nUsePAM yes\n"):
            d = pc_setup()
            write(os.path.join(d, "root", "etc/ssh/sshd_config"), body, 0o644)
            before = contents(os.path.join(d, "root"))
            p, root, calls = run_pc(self.script, d, STUB_OPENSSH="1")
            self.assert_refused(p, calls, root, 2, "/etc/ssh/sshd_config does not read /etc/ssh/sshd_config.d", before)
            self.assertEqual(calls, [])
        for body in (DEBIAN_SSHD, "include sshd_config.d/*.conf\n"):
            d = pc_setup()
            write(os.path.join(d, "root", "etc/ssh/sshd_config"), body, 0o644)
            p, _, _ = run_pc(self.script, d, STUB_OPENSSH="1")
            self.assert_done(p)

    def test_rerun_is_idempotent(self):
        d = pc_setup(ufw="active")
        p1, root, calls1 = run_pc(self.script, d, ufw="active")
        self.assert_done(p1)
        first = contents(root)
        p2, root, calls2 = run_pc(self.script, d, ufw="active")
        self.assert_done(p2)
        self.assertEqual(contents(root), first)
        self.assertEqual(calls2, [
            "dpkg-query -W -f=${Status} openssh-server",
            "ufw status",
            "getent passwd marscom",
            "systemctl mask ModemManager.service",
            "systemctl stop ModemManager.service",
            "usermod --lock --comment MARSCOM tester access marscom",
            "getent group plugdev",
            "getent group dialout",
            "getent group audio",
            "usermod --append --groups plugdev,dialout,audio marscom",
            "chown -R marscom:marscom %s/home/marscom/.ssh" % root,
            "visudo -cf %s/etc/sudoers.d/.marscom.XXXXXX" % root,
            "apt-get update -q",
            INSTALL,
            "systemctl is-enabled --quiet ssh.socket",
            "systemctl enable ssh.service",
            "systemctl reload-or-restart ssh.service",
            "systemctl enable wg-quick@marscom.service",
            "systemctl is-active --quiet wg-quick@marscom.service",
            UFW_RULE,
        ])
        out = p2.stdout.splitlines()
        self.assertIn("marscom-setup: tunnel marscom unchanged and up", out)
        self.assertIn("marscom-setup: the marscom tunnel is this setup's own, from an earlier run: running again", out)
        # a third run, the tunnel down: it is brought up again, and nothing else changes
        os.remove(os.path.join(d, "state", "wg-up"))
        p3, root, calls3 = run_pc(self.script, d, ufw="active")
        self.assert_done(p3)
        self.assertEqual(contents(root), first)
        self.assertEqual(calls3[-2:], ["systemctl restart wg-quick@marscom.service", UFW_RULE])

    def test_a_new_tunnel_config_replaces_ours_on_a_rerun(self):
        d = pc_setup()
        p, root, _ = run_pc(self.script, d)
        self.assert_done(p)
        priv2 = wg_key()
        rc, _, se, script2 = render_pc(wg=WG_GOOD.replace(PRIV, priv2))
        self.assertEqual(rc, 0, se)
        p, root, calls = run_pc(script2, d)
        self.assert_done(p)
        with open(os.path.join(root, "etc/wireguard/marscom.conf")) as f:
            self.assertIn(priv2, f.read())
        self.assertEqual(calls[-1], "systemctl restart wg-quick@marscom.service")
        self.assertNotIn(priv2, p.stdout + p.stderr)

    def test_ufw_active_gets_one_rule_on_the_tunnel_only(self):
        d = pc_setup(ufw="active")
        p, root, calls = run_pc(self.script, d, ufw="active")
        self.assert_done(p)
        self.assertEqual([c for c in calls if c.startswith("ufw")], ["ufw status", UFW_RULE])
        out = p.stdout.splitlines()
        self.assertIn("marscom-setup: firewall: ufw is active; one rule will be added, ssh in on the marscom tunnel "
                      "only", out)
        self.assertIn("marscom-setup: firewall: ufw is active: allowed ssh (tcp port 22) in on the marscom tunnel "
                      "only; nothing else was opened", out)

    def test_ufw_inactive_or_absent_gets_nothing(self):
        d = pc_setup(ufw="inactive")
        p, _, calls = run_pc(self.script, d, ufw="inactive")
        self.assert_done(p)
        self.assertEqual([c for c in calls if c.startswith("ufw")], ["ufw status"])
        self.assertIn("marscom-setup: firewall: ufw is not active: no rule added; ssh reaches marscom over the tunnel",
                      p.stdout.splitlines())
        d = pc_setup()
        p, _, calls = run_pc(self.script, d)
        self.assertFalse([c for c in calls if c.startswith("ufw")])
        self.assertIn("marscom-setup: firewall: no ufw: no rule added; ssh reaches marscom over the tunnel",
                      p.stdout.splitlines())

    def test_socket_activated_ssh_is_left_as_it_is(self):
        d = pc_setup()
        p, _, calls = run_pc(self.script, d, STUB_SSH_SOCKET="1")
        self.assert_done(p)
        self.assertIn("systemctl try-reload-or-restart ssh.service", calls)
        self.assertNotIn("systemctl enable ssh.service", calls)
        self.assertNotIn("systemctl reload-or-restart ssh.service", calls)

    def test_it_works_under_any_name_and_keeps_itself(self):
        for name in ("vendor-data", "marscom-setup (1).sh", "setup"):
            d = pc_setup()
            p, root, calls = run_pc(self.script, d, name=name)
            self.assert_done(p)
            self.assertEqual(calls, self.first_calls(root), name)
            self.assertTrue(os.path.exists(os.path.join(d, "Downloads", name)))

    def test_no_network_fails_plainly_before_the_tunnel(self):
        d = pc_setup()
        p, root, calls = run_pc(self.script, d, STUB_APT_FAIL="1")
        self.assertEqual(p.returncode, 1)
        self.assertEqual(p.stdout.splitlines()[-1], "marscom-setup: FAILED: the package lists did not download; check "
                         "that this PC is on the internet. What was done is kept; fix that and run this file again "
                         "(it is safe to)")
        self.assertEqual(calls.count("apt-get update -q"), 1)
        self.assertNotIn(INSTALL, calls)
        self.assertFalse(os.path.exists(os.path.join(root, "etc/wireguard")))
        p, root, calls = run_pc(self.script, d, STUB_INSTALL_FAIL="1")
        self.assertEqual(p.returncode, 1)
        self.assertIn("FAILED: the software did not install", p.stdout.splitlines()[-1])
        p, root, _ = run_pc(self.script, d)  # the network is back: a rerun finishes
        self.assert_done(p)

    def test_a_failing_command_names_the_step_it_followed(self):
        d = pc_setup()
        p, root, calls = run_pc(self.script, d, STUB_SYSTEMCTL_FAIL="enable")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertEqual(p.stdout.splitlines()[-1], "marscom-setup: FAILED (exit 1) after: openssh-server, "
                         "wireguard-tools and rtl-sdr installed. What was done is kept; run this file again (it is "
                         "safe to)")
        self.assertFalse(os.path.exists(os.path.join(root, "etc/wireguard")))

    def test_a_drop_in_that_fails_visudo_is_left_out_and_said(self):
        d = pc_setup()
        p, root, _ = run_pc(self.script, d, STUB_VISUDO_FAIL="1")
        self.assert_done(p)
        self.assertEqual(os.listdir(os.path.join(root, "etc/sudoers.d")), [])
        self.assertIn("marscom-setup: sudo for marscom NOT set up: its drop-in failed visudo's check, so it was left "
                      "out", p.stdout.splitlines())

    def test_it_ends_saying_to_restart_and_to_keep_the_file_private(self):
        d = pc_setup()
        p, _, _ = run_pc(self.script, d)
        self.assertEqual(p.stdout.splitlines()[-3:], [
            "marscom-setup: restart the PC once to finish: the RTL-SDR's driver change takes effect then",
            "marscom-setup: this file holds your station's tunnel key: keep it private, or delete it now",
            "marscom-setup: done"])


if __name__ == "__main__":
    unittest.main()
