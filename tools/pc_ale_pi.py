#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Install and operate receive-only PC-ALE on an arm64 tester Pi."""
import argparse
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tester_scan as ts  # noqa: E402

sc = ts.sc
Refused = ts.Refused
CORE = "ale-engine.service ale-scan.service pcale-host.service"
SNAP = "pcale-snapshot.service"
ALL = CORE + " " + SNAP
SYSTEM = "sudo -n systemctl "
ROOT = '"$HOME/pc-ale-2"'


def receiver(profile):
    if profile["radio"]["family"] != ts.PCR_FAMILY:
        raise Refused("a cat-audio receiver (icom-pcr) is required")
    data = profile["radio"]["data_file"]
    spec = ts.radio_spec(data)
    port = ts.known(profile, "cat.port", ts.CAT_PORT_RE)
    device = ts.known(profile, "sound_card.device", ts.AUDIO_DEVICE_RE)
    if not ts.CAT_PORT_RE.fullmatch(port) or not ts.AUDIO_DEVICE_RE.fullmatch(device):
        raise Refused("invalid CAT port or audio device")
    # No extra_sets(profile) here, even when the tester used private groups.
    lines, *_ = ts.pcr_plan(spec)
    files = {"scan/hfn-amateur": ("\n".join(lines) + "\n").encode(),
             "scan/" + data: (Path(sc.RADIOS_DIR) / data).read_bytes()}
    for mod in sorted(sc.tool_closure(ts.PCR_HELPER, deep=True)):
        files[f"scan/{mod}.py"] = (Path(ts.HERE) / f"{mod}.py").read_bytes()
    return files, f"--data-file {data} --cat-port {port} --audio-device {device}"


def binary(name):
    directory = os.environ.get("GALE_PI_OUT") or Path(ts.REPO) / ".t/pi-scan"
    try:
        data = (Path(directory) / name).read_bytes()
    except OSError:
        data = b""
    if data[:6] != b"\x7fELF\x02\x01" or data[18:20] != b"\xb7\x00":
        raise Refused(f"need an AArch64 ELF for {name}, run tools/build_pi_scan.sh")
    return data


def checked(host, command, step, data=""):
    rc, line = ts.remote_input(host, command, data, step)
    if rc:
        raise ts.unreachable(rc, step)
    return line


def paths(host, source):
    info = checked(host, 'printf "%s %s %s\\n" "$(uname -m)" "$(id -un)" "$HOME"', "checking Pi")
    match = re.fullmatch(r"aarch64 ([A-Za-z_][\w-]*) (/[A-Za-z0-9_./-]+)", info, re.ASCII)
    if not match:
        raise Refused("expected an AArch64 station with a plain user and home path")
    user, home = match.groups()
    if source.startswith("~/"):
        source = home + source[1:]
    if not re.fullmatch(r"/[A-Za-z0-9_./+-]+", source):
        raise Refused("--pcale-src needs an absolute or ~/ station path")
    rc, _ = ts.remote_input(host, 'read -r src && test -x "$src/build/host/pcale-host"',
                            source + "\n", "checking host")
    if rc == 1:
        raise Refused("missing executable build/host/pcale-host, run scripts/build-host.sh on the Pi")
    if rc:
        raise ts.unreachable(rc, "checking host")
    return user, home + "/pc-ale-2", source.rstrip("/")


def units(user, root, src, radio):
    local = root + "/run/local"
    scan = root + "/scan"
    etc = root + "/etc"

    def unit(description, ordering, settings):
        return (f"[Unit]\nDescription={description}\n{ordering}\n\n[Service]\nUser={user}\n"
                f"{settings}\n[Install]\nWantedBy=multi-user.target\n").encode()

    return {
        "ale-engine.service": unit("PC-ALE decode engine", "After=network.target", f"""WorkingDirectory={local}
ExecStart={root}/bin/ale-engine --listen 127.0.0.1:7373 --status {local}/engine_status.json --captures {local}/captures
StandardOutput=null
Restart=on-failure
RestartSec=10
Nice=5
"""),
        "ale-scan.service": unit("PC-ALE receive-only scanner", "Wants=ale-engine.service\nAfter=ale-engine.service",
                                 f"""WorkingDirectory={scan}
ExecStart={scan}/ale-scan --source cat-audio --plan hfn-amateur {radio} --cat-helper ./radio_cat.py --engine 127.0.0.1:7373 --control {root}/run/ale-scan.sock -v
StandardOutput=append:{local}/words.jsonl
StandardError=append:{local}/ale-scan.log
KillMode=control-group
TimeoutStopSec=12
Restart=on-failure
RestartSec=30
"""),
        "pcale-host.service": unit("PC-ALE host and loopback screen", "After=ale-scan.service",
                                   f"""WorkingDirectory={local}
ExecStart={src}/build/host/pcale-host --station {etc}/station.conf --port 4101 --screen-dir {src}/screen
Restart=always
RestartSec=3
NoNewPrivileges=yes
"""),
        SNAP: unit("PC-ALE snapshot publisher", "After=pcale-host.service", f"""EnvironmentFile={etc}/snapshot.env
ExecStart=/usr/bin/node {src}/tools/pcale-snapshot.mjs --url ${{SNAPSHOT_URL}}
Restart=always
RestartSec=10
NoNewPrivileges=yes
"""),
    }


def payload(host, profile, args):
    if not re.fullmatch(r"[A-Za-z0-9@?/-]+", args.station_address):
        raise Refused("invalid station address")
    files, radio = receiver(profile)
    files["bin/ale-engine"] = binary("ale-engine")
    files["scan/ale-scan"] = binary("ale-scan")
    if args.snapshot_url is not None:
        if not re.fullmatch(r"https?://[^\s'\\\x00-\x1f]+", args.snapshot_url):
            raise Refused("invalid snapshot URL")
        files["etc/snapshot.env"] = f"SNAPSHOT_URL='{args.snapshot_url}'\n".encode()
    user, root, src = paths(host, args.pcale_src)
    local = root + "/run/local"
    conf = f"""station = {args.station_address}
emcon = on
db-dir = {local}
gale-dir = {local}
words = {local}/words.jsonl
link-socket = {root}/run/ale-scan.sock
"""
    for key, path in (("favourites", args.favourites), ("exclude-addresses", args.exclude_addresses)):
        if path:
            files[f"etc/{key}.txt"] = Path(path).read_bytes()
            conf += f"{key} = {root}/etc/{key}.txt\n"
    files["etc/station.conf"] = (conf + f"spectrum = {args.spectrum}\n").encode()
    files.update(units(user, root, src, radio))
    return files


# Only remove tester_scan's exact entry. Never replace a crontab on a failed read.
UNCRON = f"""
export LC_ALL=C
current=$(crontab -l 2>&1) || {{
    [ "$current" = "no crontab for $(id -un)" ] && exit 0
    exit 1
}}
line={shlex.quote(ts.CRON_LINE)}
if printf '%s\\n' "$current" | grep -Fxq "$line"; then
    printf '%s\\n' "$current" | grep -Fxv "$line" | crontab -
fi
"""


def upload(host, name, data):
    # All names are constants or validated radio basenames. Rename over old executables.
    command = f'cd {ROOT} && umask 077 && tmp=$(mktemp .upload.XXXXXXXX) || exit 1; trap \'rm -f "$tmp"\' EXIT; cat > "$tmp" && '
    if name.endswith(".service"):
        command += f'sudo -n install -m 0600 "$tmp" /etc/systemd/system/{name}'
    else:
        if name in ("scan/ale-scan", "bin/ale-engine", "scan/radio_cat.py"):
            command += 'chmod 0700 "$tmp" && '
        command += f'mv -fT "$tmp" {shlex.quote(name)}'
    try:
        result = subprocess.run(ts.ssh_argv(host, command), input=data, timeout=sc.SSH_STEP_TIMEOUT_S,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        raise Refused(f"could not upload {name}") from None
    if result.returncode:
        raise ts.unreachable(result.returncode, "uploading " + name)


def install(host, profile, args, out):
    files = payload(host, profile, args)
    enabled = ALL if args.snapshot_url else CORE
    if args.dry_run:
        for name, data in files.items():
            out("would write " + name)
            if name.endswith(".service") or name in ("etc/station.conf", "scan/hfn-amateur"):
                text = data.decode()
                text = text.replace("station = " + args.station_address, "station = <STATION>")
                out(re.sub(r"--(cat-port|audio-device) \S+", r"--\1 <private>", text))
        out("would stop tester scanner, remove its @reboot line and enable --now " + enabled)
        return
    checked(host, f'umask 077; cd "$HOME" && mkdir -p pc-ale-2/bin pc-ale-2/scan pc-ale-2/run/local '
            'pc-ale-2/etc && sudo -n systemctl show --property=Version', "preparing Pi")
    ts.stop(host)
    checked(host, UNCRON, "removing tester crontab entry")
    # Include units waiting to auto-restart. A first install has no units.
    checked(host, f'for unit in {ALL}; do '
            'state=$(systemctl show -p LoadState --value "$unit") || [ "$state" = not-found ] || exit 1; '
            f'[ "$state" = not-found ] || {SYSTEM}stop "$unit" || exit 1; done',
            "stopping previous services")
    for name, data in files.items():
        upload(host, name, data)
    checked(host, SYSTEM + "daemon-reload", "reloading units")
    if not args.snapshot_url:
        checked(host, SYSTEM + f"disable --now {SNAP} && rm -f {ROOT}/etc/snapshot.env", "disabling snapshots")
    checked(host, SYSTEM + "enable --now " + enabled, "enabling services")
    out("enabled and started " + enabled)


# Filter on the Pi. Never print a raw socket response or service logs.
STATUS = r"""
import json, socket
from pathlib import Path
run = Path.home() / "pc-ale-2/run"
plan, count = "unavailable", "-"
try:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(3)
        sock.connect(str(run / "ale-scan.sock"))
        sock.sendall(b"status\n")
        reply = json.loads(sock.makefile("rb").readline(65536))
        if reply["ok"] and type(reply["windows"]) is int:
            plan = "hfn-amateur" if reply["plan"] == "hfn-amateur" else "other"
            count = reply["windows"]
except (OSError, ValueError, KeyError, TypeError):
    pass
try:
    with (run / "local/words.jsonl").open("rb") as f:
        words = sum(chunk.count(b"\n") for chunk in iter(lambda: f.read(65536), b""))
except OSError:
    words = "-"
print("plan", plan, "windows", count, "word lines", words)
"""


def status(host, out):
    for unit in ALL.split():
        rc, state = ts.remote(host, "systemctl is-active " + unit, "status")
        if rc not in (0, 3, 4):
            raise ts.unreachable(rc, "reading unit state")
        out(unit + " " + (state if re.fullmatch("[a-z-]+", state) else "unknown"))
    summary = checked(host, "python3 -I -", "reading scanner status", STATUS)
    if not re.fullmatch(r"plan (hfn-amateur|other|unavailable) windows (\d+|-) word lines (\d+|-)", summary):
        raise Refused("unexpected status response")
    out(summary)


def main(argv=None, out=print):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-root")
    parser.add_argument("--testers-root")
    commands = parser.add_subparsers(dest="cmd", required=True)
    for cmd in ("start", "stop", "status"):
        commands.add_parser(cmd).add_argument("label")
    sub = commands.add_parser("install")
    sub.add_argument("label")
    sub.add_argument("--station-address", required=True)
    sub.add_argument("--pcale-src", default="~/pc-ale-2/src")
    sub.add_argument("--favourites")
    sub.add_argument("--exclude-addresses")
    sub.add_argument("--snapshot-url")
    sub.add_argument("--spectrum", choices=("on", "off"), default="off")
    sub.add_argument("--dry-run", action="store_true")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return exc.code
    try:
        root = sc.station_root(args.label, args.private_root, args.testers_root)
        host, profile = ts.station(root, args.label)
        if args.cmd == "install":
            install(host, profile, args, out)
        elif args.cmd == "status":
            status(host, out)
        else:
            units_to_run = ALL
            if args.cmd == "start":
                enabled = checked(host, f'if test -f {ROOT}/etc/snapshot.env; then echo yes; else echo no; fi',
                                  "checking snapshot configuration")
                if enabled == "no":
                    units_to_run = CORE
                elif enabled != "yes":
                    raise Refused("unknown snapshot configuration")
            checked(host, SYSTEM + args.cmd + " " + units_to_run, args.cmd)
            out(args.cmd + " " + units_to_run)
    except Refused as exc:
        out(f"refused: {exc}")
        return 2
    except OSError as exc:
        out(f"refused: file operation failed ({exc.strerror})")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
