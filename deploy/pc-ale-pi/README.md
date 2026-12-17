# Receive-only PC-ALE on a Pi

Run the installer from saga against a Raspberry Pi OS trixie arm64 station.
It uses the same private profile and SSH alias as `tools/tester_scan.py`.
The system services run as the SSH user and start at boot.

| Unit | Role |
| --- | --- |
| `ale-engine` | Decodes on `127.0.0.1:7373`. |
| `ale-scan` | Tunes the CAT receiver, captures ALSA audio and writes decoded words. |
| `pcale-host` | Reads the words and serves the screen on `127.0.0.1:4101`. EMCON stays on. |
| `pcale-snapshot` | Optionally publishes snapshots to the supplied URL using Node.js. |

The installer uses the amateur HFN channels in `plans/amateur/hfn-rtlsdr`
with `merge_plan.py --audio-receiver`. It ignores all extra scan groups.

## Prepare once

* On saga, run `tools/build_pi_scan.sh` to cross-build and check the binaries.
  The output defaults to `.t/pi-scan`. Use the same absolute `GALE_PI_OUT`
  for build and install if overriding it.
* Set the profile's `access.ssh_host`, `radio.family` (`icom-pcr`),
  `radio.data_file` (for example `pcr2500.json`), `cat.port` and
  `sound_card.device` with `tools/station_char.py`. The radio definition
  needs measured CAT timing. Keep station values in the private profile.
* The Pi needs batch SSH, noninteractive sudo for systemctl and install,
  crontab, Python 3 with pyserial, arecord, the arm64 runtime libraries
  including librtlsdr.so.0, and access to the serial and audio devices
  for the SSH user. Snapshots also need `/usr/bin/node`.
* Check out the separate pc-ale-2 repository on the Pi. In that checkout
  (default `~/pc-ale-2/src`) run `scripts/build-host.sh`. The installer
  checks for an executable `build/host/pcale-host` before stopping anything.

## Install from saga

Replace the placeholders with the profile label and the ALE address the
host should display.

```sh
python3 -I tools/pc_ale_pi.py install LABEL --station-address '<STATION>'
```

Append `--dry-run` for a read-only SSH preflight and payload preview.
It masks station values and omits list contents and the snapshot URL.
Use `--pcale-src '~/other/checkout'` for another checkout on the Pi.
Quote the tilde so saga leaves it alone. Optional `--favourites FILE` and
`--exclude-addresses FILE` copy local lists from saga. Spectrum defaults
to off. Use `--spectrum on` to enable it.

Supply `--snapshot-url URL` only to publish snapshots. Use an endpoint
without embedded credentials since the URL appears in process arguments.
Reinstalling without this option stops and disables the publisher and
removes its environment file.

Installation stops the tester scanner, removes its exact reboot entry and
replaces the four system units in `/etc/systemd/system`. Keep other scanners
off this radio. A failed install can leave services stopped. Correct the
reported problem and repeat the install with the same options.

## Station layout under ~/pc-ale-2

* `bin/ale-engine` and `scan/ale-scan` are the checked Pi binaries.
* `scan/` also holds `hfn-amateur`, the radio data file and CAT helper modules.
* `etc/` holds `station.conf`, optional lists and optional `snapshot.env`.
* `run/ale-scan.sock` is the control socket. `run/local/` holds host data,
  `engine_status.json`, captures, `words.jsonl` and `ale-scan.log`.
  Keep these files private and monitor disk use.
* `src/` is the default host checkout, maintained separately.

## Operate from saga

```sh
python3 -I tools/pc_ale_pi.py status LABEL
python3 -I tools/pc_ale_pi.py stop LABEL
python3 -I tools/pc_ale_pi.py start LABEL
```

Status shows unit states, the scanner plan and window count, and the word
line count. Stop and start leave boot settings unchanged.

From the computer running your browser, use the station's SSH alias to
forward loopback only. Keep this session open.

```sh
ssh -N -L 127.0.0.1:4101:127.0.0.1:4101 SSH_ALIAS
```

Open <http://127.0.0.1:4101/> locally. Keep port 4101 off external interfaces.
