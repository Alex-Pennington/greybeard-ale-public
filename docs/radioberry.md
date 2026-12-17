# Standalone RadioBerry radio head

The [example station table](../examples/plans/radios-radioberry.json) uses
`driver = radioberry` and `ptt = radioberry-ptt`. It follows the draws857
controller sequence with its own SSH transport, CAT, audio, keyer and Pi files.
No DRAWS HAT, DRAWS scripts, host loopback card or external PTT helper is required.
The example keeps the RSP2 as a separate scanner.

The Pi runs [DL1YCF piHPSDR](https://github.com/dl1ycf/pihpsdr) with its
[CAT server](https://github.com/dl1ycf/pihpsdr/blob/master/src/rigctl.c).
ALE, RLSU, data and encoded voice use the same upper-sideband digital path.
The modem selects the waveform. Keep the station's 3 kHz channel limits.

## Pi installation

1. With power off, fit the RadioBerry and connect a rated dummy load. Install the
   [RadioBerry driver and FPGA firmware](https://github.com/pa3gsb/Radioberry-2.x)
   for the board revision, Pi and kernel. Follow the upstream instructions for
   that combination and install piHPSDR with RadioBerry support. Confirm it
   discovers the intended board and receives an independent test signal before
   configuring the controller. CAT alone cannot identify the hardware.
2. Use a dedicated unprivileged Pi account (here `radio`) with SSH key login.
   From the repo root on the Pi, using Raspberry Pi OS with Python 3.10 or newer,
   install the head files and enable ALSA loopback.

```sh
sudo apt update
sudo apt install python3 alsa-utils openssh-server sudo
sudo systemctl enable --now ssh
sudo usermod -aG audio radio
echo snd-aloop | sudo tee /etc/modules-load.d/greybeard.conf
sudo modprobe snd-aloop
echo 'f /run/lock/greybeard-radioberry.lock 0660 root audio -' | sudo tee /etc/tmpfiles.d/greybeard-radioberry.conf
sudo systemd-tmpfiles --create /etc/tmpfiles.d/greybeard-radioberry.conf
lib=/usr/local/lib/greybeard-ale
sudo install -d -m 0755 "$lib" /etc/greybeard-ale/radioberry
sudo install -m 0644 tools/radioberry.py tools/radio_drivers.py tools/radio_mode.py tools/cat_guard.py tools/rtp_send.py plans/heads/radioberry.json "$lib/"
```

3. Reconnect after changing groups. Use `sudo visudo -f /etc/sudoers.d/greybeard-radioberry`
   to allow these exact administration commands. Keep the installed code and
   configuration directories root-owned. All CAT, playback and PTT run unprivileged.

```text
radio ALL=(root) NOPASSWD: /usr/bin/python3 -I /usr/local/lib/greybeard-ale/radioberry.py channels
radio ALL=(root) NOPASSWD: /usr/bin/python3 -I /usr/local/lib/greybeard-ale/radioberry.py gate-write
radio ALL=(root) NOPASSWD: /usr/bin/python3 -I /usr/local/lib/greybeard-ale/radioberry.py gate-remove
```

For sites using Har coordinated shutdown, the optional remote power-off step
also needs permission for `sudo -n /usr/bin/systemctl poweroff`. Leave it disabled
if the Pi has a separate shutdown procedure.

4. In piHPSDR use RX1, VFO A, simplex, DIGU. Disable RIT, XIT, split, VOX,
   auto-reporting, automatic mic gain and speech processing. Enable CAT on
   TCP 19090 and restrict it to loopback with the Pi firewall. Exclude other CAT
   clients and key sources. Set a short MOX release delay and an independent
   transmitter timeout. The software watchdog cannot release a hung CAT server.
   Start with a 300–3300 Hz receive filter. The driver verifies RX1 covers
   600–3000 Hz. Verify the transmit passband and drive separately at low power.
5. Use two separate `snd-aloop` pairs. Start the capture endpoints first.
   Use ALSA plug conversion or equivalent audio routing in the piHPSDR build.
   Keep desktop audio off both pairs.

| Signal | Playback | Capture |
|---|---|---|
| Receive | piHPSDR RX1 to `plughw:Loopback,1,0` | RTP sender on `hw:Loopback,0,0`, mono S16_LE 48 kHz |
| Transmit | Pi helper to `plughw:Loopback,0,1` | piHPSDR local mic on `hw:Loopback,1,1`, 48 kHz |

Run the following as `radio` while the station is active. Choose an unused
multicast group and the Pi's LAN interface. Restrict RTP and RTCP to the station LAN.

```sh
python3 -I /usr/local/lib/greybeard-ale/rtp_send.py --card Loopback --subdevice 0 --group 239.192.85.9 --port 5008 --iface eth0 --ttl 1
```

## Controller

Install the example as the station's trusted radio table, adapting the antenna
and scanner entries. Configure a verified OpenSSH alias `berry-pi` for
`radio` under the controller service account. Use a private runtime directory
for the shared SSH control socket. In `gale-rx.conf` use the controller's own
interface name in the last field of `audio-source`.

```ini
radioberry-host = berry-pi
radioberry-dry-run = yes
audio-source = rtp:239.192.85.9:5008:eth0
channels = 1
```

Set `dig-sideband = usb` in the controller’s `/etc/greybeard-ale/gale-key.conf`.
Run `python3 -I tools/channels.py radioberry-install berry-pi` to install the
authorized 10 Hz dials from the trusted channel and service tables. Repeat
after policy changes. Run `python3 -I tools/radio_identify.py` in DIGU.
Verify recorded audio direction, levels and RTP continuity. Dry run is the
default and stops before transfer or keying. Only for authorized bench tests,
confirm the dummy load through the station's dummy-load step and set
`radioberry-dry-run = no` at restart. Clear the confirmation after testing.

## Keying and timing

The controller retains claim, EMCON, grant, tuner and timing checks. The Pi
serializes tune and send, verifies the WAV digest, mono 16-bit PCM at 8 or
48 kHz and the −6 dBFS peak limit, then checks the channel list, root-owned
dummy-load marker, host, radio, antenna hash and CAT state. It waits up to
1.5 s for release and repeats the interlock and dial checks before MOX.
A withdrawn ARQ release or late RLSU release blocks keying.

The Pi requests TX, checks IF, waits 100 ms, starts aplay, allows a 100 ms
tail and verifies RX. A separate watchdog requests RX on helper death or
timeout. An uncertain outcome requires inspection before retrying. The
controller's 30 ms go-to-PTT allowance is inherited from draws857. Measure
it on the actual Pi. The play timestamp records process launch, not RF onset.

## Measure RF and timing

Keep the transmitter on a rated dummy load and protect the independent
receiver input with appropriate coupling and attenuation. Leave sends disabled
until routing, release and interlock checks pass. Use the existing engineering
procedure for authorized bench keys. Record the Pi image, firmware, gain,
filter settings and audio routing with each measurement.

| Evidence | Check |
|---|---|
| `gale-rx.log` tune event | Compare `cat_tune_ms` on the Pi with `head_tune_ms` for the whole SSH order. Both use monotonic elapsed time. Neither measures RF onset. |
| `python3 -I tools/rx_passband.py --since UTC` | Use closed recordings since the setup change. Check measured edges, contrast and clipping. |
| `python3 -I tools/tx_passband.py sweep SWEEP.wav` | Analyze an independently received 20 s exponential 300–3000 Hz sweep. Inspect the upper edge and loss across 2600–3000 Hz. |
| `python3 -I tools/ptt_timing.py analyse TONE.wav` | Analyze the independent 1 kHz capture. Compare RF rise, tone lead, tail and RF release with the Pi's PTT-on, play-start and PTT-off times. Treat missing edges as inconclusive. |

Repeat across bands and after cold starts. Check frequency error, occupied
bandwidth, unwanted sideband, spurious emissions, burst truncation and
turnaround against the applicable RF specification with calibrated equipment.
Exercise each applicable [mode-table](mode-table.md) row in both directions.
The simulated tests (`python3 -I tests/test_radioberry.py`) cover control and
handoff. No physical RF or timing conformance is claimed.
