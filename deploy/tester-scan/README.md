# The tester's long-running scanner and page

A receive-only tester station (a Raspberry Pi with an RTL-SDR, set up by `deploy/tester-card/`) scans
HFN and logs all the time, and shows its owner what it is doing on a page in the Pi's own browser.
Alex, 2026-12-05: *"leave his pi scanning and logging on hfn"*, and *"offer him a browser on
127.0.0.1 and we will show him what we want there"*.

## On the station

Everything is in `~/ale-scan/` of the station's `marscom` user:

- `ale-scan`: the aarch64 scanner `tools/build_pi_scan.sh` builds (`.t/pi-scan/ale-scan`).
- `hfn-rtlsdr`: the plan, `plans/amateur/hfn-rtlsdr`.
- `run.sh`: the runner. Cron starts it at boot. It holds `run.lock`, so only one copy runs. It runs
  `ale-scan --source rtlsdr --plan hfn-rtlsdr`, appends its output to `ale-scan.log`, and restarts it
  30 s after it exits. When the scanner (re)starts and the log is over 50 MB, the log moves to
  `ale-scan.log.1`. Under the same lock it runs the page, restarted 10 s after it stops. It runs as
  its own process group, and every process it starts holds `run.lock`. A TERM ends them all and logs
  `run.sh: stopped`.
- `view.py`: the page, Python standard library only.

ale-scan also writes `local/wwv/` under `~/ale-scan/`.

## The page

`http://127.0.0.1:8731/`, opened in the Pi's own browser. `view.py` binds 127.0.0.1 only, refuses
any other address and takes no arguments. Port 8731 is not used by any greybeard-ale or gale-web
service: `git grep -w 8731` finds it only in numbers in `third_party/m110-modem/extern/codec2` data,
and nothing under `apps/`, `deploy/`, `scripts/`, `tools/`, `tests/` or `docs/` uses an 87xx port.

It serves `GET /` and `GET /healthz` (`ok`), and 404 for anything else, including a request whose
`Host` is not `127.0.0.1:8731` or `localhost:8731`. The page has no forms, no script and nothing
loaded from elsewhere. A meta refresh reloads it every 10 s. It shows:

- "Your station is scanning HFN" when run.sh's newest line is `ale-scan starting`, else "Your
  station's scanner is stopped", and the time of that line;
- the newest line ale-scan wrote about WWV or the clock;
- the log's last 40 lines, HTML-escaped.

## From saga

    python3 -I tools/tester_scan.py install LABEL
    python3 -I tools/tester_scan.py status LABEL
    python3 -I tools/tester_scan.py stop LABEL
    python3 -I tools/tester_scan.py start LABEL

The station is the profile's `access.ssh_host`, read from its private instance by
`tools/station_char.py`'s own loader. `install` stops a running scanner, copies the four files, sets
one crontab line, `@reboot $HOME/ale-scan/run.sh >/dev/null 2>&1`, and starts `run.sh`. `stop` ends
every process that holds `run.lock`. `status` prints no log line, because the log holds calls.

`station_char.py record LABEL rx --ssh` and `record LABEL scan --ssh` need the dongle. They stop the
scanner first when it runs, start it again afterwards whatever happens, and say both in their output.

Tests: `tests/test_tester_scan.py`.
