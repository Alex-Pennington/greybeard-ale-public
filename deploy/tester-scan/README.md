# The tester's long-running scanner and page

A receive-only tester station with an RTL-SDR scans HFN, logs all the time,
and shows its owner what it is doing on a page he opens from his home network. Use
`deploy/tester-card/` for a Raspberry Pi or `deploy/tester-pc/` for an x86-64 PC.
Alex, 2026-12-05: *"leave his pi scanning and logging on hfn"*, and *"offer him a browser on
127.0.0.1 and we will show him what we want there"*. Alex, 2026-12-07: *"open up the log page on the
tester's Pi to his LAN so he can see it; his Pi is headless."*

## On the station

Everything is in `~/ale-scan/` of the station's `marscom` user:

- `ale-scan`: the scanner built for the station's CPU and runtime.
- `hfn-rtlsdr`: the plan, `plans/amateur/hfn-rtlsdr`.
- `run.sh`: the runner. Cron starts it at boot. It holds `run.lock`, so only one copy runs. It runs
  `ale-scan --source rtlsdr --plan hfn-rtlsdr`, appends its output to `ale-scan.log`, and restarts it
  30 s after it exits. Under the same lock it runs the page, restarted 10 s after it stops. It runs as
  its own process group, and every process it starts holds `run.lock`. A TERM ends them all and logs
  `run.sh: stopped`.
- `rotate_log.py`: the log writer, Python standard library only. It rotates the active log before
  writing past 50 MiB and keeps one previous generation in `ale-scan.log.1`. It carries the latest
  runner status into the new log so the page can still show when scanning started.
- `view.py`: the page, Python standard library only.

ale-scan also writes `local/wwv/` under `~/ale-scan/`.

## The page

From any machine on the tester's home network, open `http://<the Pi's LAN address>:8731/` or
`http://<hostname>.local:8731/`. On the Pi itself, open `http://127.0.0.1:8731/`. `view.py` takes no
arguments. Port 8731 is not used by any greybeard-ale or gale-web service: `git grep -w 8731` finds it
only in numbers in `third_party/m110-modem/extern/codec2` data, and nothing under `apps/`, `deploy/`,
`scripts/`, `tools/`, `tests/` or `docs/` uses an 87xx port.

- It listens on `0.0.0.0:8731`, every IPv4 address of the station, so a new DHCP lease on the LAN
  needs no restart.
- It serves only clients on loopback (`127.0.0.0/8`), a private LAN (`10.0.0.0/8`, `172.16.0.0/12`,
  `192.168.0.0/16`) or link-local (`169.254.0.0/16`). Every other client, including the `marscom`
  WireGuard tunnel's `100.64.0.0/10`, has its connection closed before its request is read.
- The `Host` header must be `<name>:8731`, where `<name>` is `127.0.0.1`, `localhost`, the station's
  hostname, `<hostname>.local`, or one of the station's own IPv4 addresses (case-insensitive). The
  hostname and the addresses (from `/proc/net/fib_trie`) are read again on every request. Any other
  `Host` gets 404, which keeps a page from another site out through DNS rebinding.

It serves `GET /` and `GET /healthz` (`ok`), and 404 for anything else. The page has no forms, no script and nothing
loaded from elsewhere. A meta refresh reloads it every 10 s. It shows:

- "Your station is scanning HFN" when run.sh's newest line is `ale-scan starting`, else "Your
  station's scanner is stopped", and the time of that line;
- the newest line ale-scan wrote about WWV or the clock;
- the log's last 40 lines, HTML-escaped.

## Scanner builds

| Target `uname -m` | Build command | Default output |
| --- | --- | --- |
| `aarch64` | `tools/build_pi_scan.sh` | `.t/pi-scan/ale-scan` |
| `x86_64` | `tools/build_x86_scan.sh` | `.t/x86-scan/ale-scan` |

For x86-64, build in a Debian 11 or Ubuntu 20.04 environment with a C++17
toolchain, Make, CMake, binutils and `librtlsdr-dev`. The target needs
`librtlsdr.so.0` and its distribution dependencies. The check requires
glibc 2.31 or earlier in the scanner's ELF requirements and confirms that
the builder's runtime resolves the shared libraries. To recheck a built
binary, run `tools/build_x86_scan.sh --check-only` in the build environment.

Set `GALE_PI_OUT` or `GALE_X86_OUT` to an absolute build output directory
when the default does not apply. Both install and scan recording use a
read-only SSH architecture probe. If the expected binary is absent or
its ELF architecture differs, the command refuses before changing the
remote scanner.

## From saga

    python3 -I tools/tester_scan.py install LABEL
    python3 -I tools/tester_scan.py status LABEL
    python3 -I tools/tester_scan.py stop LABEL
    python3 -I tools/tester_scan.py start LABEL

The station is the profile's `access.ssh_host`, read from its private instance by
`tools/station_char.py`'s own loader. `install` stops a running scanner, copies the scanner files, sets
one crontab line, `@reboot $HOME/ale-scan/run.sh >/dev/null 2>&1`, and starts `run.sh`. `stop` ends
every process that holds `run.lock`. `status` prints no log line, because the log holds calls.

`station_char.py record LABEL rx --ssh` and `record LABEL scan --ssh` need the dongle. They stop the
scanner first when it runs, start it again afterwards whatever happens, and say both in their output.

Tests: `tests/test_tester_scan.py`.
