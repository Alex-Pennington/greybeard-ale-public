#!/usr/bin/python3 -I
# SPDX-License-Identifier: GPL-3.0-or-later
"""Counted-boot assessment for a downstream factory image."""
import http.client
import os
import subprocess
import sys
import time
from urllib.parse import urlsplit


def sample(url, units):
    for target in ("emergency.target", "rescue.target"):
        if subprocess.check_output(["systemctl", "show", "-P", "ActiveState", target],
                                   text=True).strip() != "inactive":
            raise ValueError(f"{target} is not inactive")
    identities = []
    for unit in units:
        output = subprocess.check_output(
            ["systemctl", "show", "-p", "ActiveState,SubState,MainPID,NRestarts", unit], text=True)
        props = dict(line.split("=", 1) for line in output.splitlines())
        if (props["ActiveState"], props["SubState"]) != ("active", "running") or int(props["MainPID"]) <= 0:
            raise ValueError(f"{unit} is not running")
        identities.append((props["MainPID"], props["NRestarts"]))
    # Cage can remain active with a stalled backend and no browser. Match
    # the browser command itself, not its arguments on Cage's command line.
    if subprocess.run(["pgrep", "-u", "gale-kiosk", "-x", "chromium"],
                      stdout=subprocess.DEVNULL).returncode:
        raise ValueError("no chromium running as gale-kiosk")
    endpoint = urlsplit(url)
    connection = http.client.HTTPConnection(endpoint.hostname, endpoint.port, timeout=2)
    try:
        connection.request("GET", endpoint.path)
        status = connection.getresponse().status
        if status != 200:
            raise ValueError(f"status returned HTTP {status}")
    finally:
        connection.close()
    return identities


def main(url, *units):
    deadline = time.monotonic() + int(os.environ.get("GALE_BOOT_CHECK_WAIT", 90))
    stable = int(os.environ.get("GALE_BOOT_CHECK_STABLE", 10))
    seen = None
    while True:
        try:
            current = sample(url, units)
            if current != seen:
                seen, since = current, time.monotonic()
            if time.monotonic() - since >= stable:
                print("GALE-BOOT-CHECK OK", *units, url)
                return 0
            reason = "waiting for stable services"
        except (OSError, ValueError, KeyError, subprocess.CalledProcessError, http.client.HTTPException) as error:
            seen, reason = None, str(error)
        if time.monotonic() >= deadline:
            print("GALE-BOOT-CHECK FAIL", reason, flush=True)
            assessment = subprocess.run(["/usr/lib/systemd/systemd-bless-boot", "status"],
                                        capture_output=True, text=True)
            if assessment.stdout.strip() == "indeterminate":
                subprocess.run(["systemctl", "--no-block", "reboot"], check=True)
            return 1
        time.sleep(1)


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
