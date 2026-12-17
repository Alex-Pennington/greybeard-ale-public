# RadioBerry radio head

The [example station table](../examples/plans/radios-radioberry.json) replaces
`draws857` in [Bravo](../examples/plans/radios-bravo.json) and keeps the RSP2 for
independent measurements. The `draws-unit` driver selects `RadioBerryUnit` when
`head_model` is `radioberry`. Omitting the field keeps the FT-857D behavior.

The Pi runs [DL1YCF piHPSDR](https://github.com/dl1ycf/pihpsdr). Its
[radio code](https://github.com/dl1ycf/pihpsdr/blob/master/src/radio.c) recognizes
RadioBerry and its [CAT server](https://github.com/dl1ycf/pihpsdr/blob/master/src/rigctl.c)
exposes DIGU, dial, offset, transmit state and RX1 filter readback. Greybeard uses
one upper-sideband digital path for ALE, RLSU, data and encoded voice. The modem
selects each waveform and interleaver. Keep the station's existing 3 kHz channel
limits. The driver does not add wideband operation.

## Pi setup

Start with a working [draws857 head transport](station-controller.md#a-radio-head-the-857draws-unit-physical).
This requires the station's external `draws-send`, `draws-txwav`, channel loader,
PTT and RTP helpers. They live in the station deployment, outside this public repo.
A bare RadioBerry and piHPSDR alone cannot send through this driver.

1. Run the RadioBerry device driver and piHPSDR on the same Pi. Confirm that the
   selected device is the intended RadioBerry. Select RX1, VFO A, simplex, DIGU,
   with RIT, XIT, split, VOX, CAT auto-reporting and speech processing off.
   Enable the CAT server on port 19090. Restrict access to loopback on the Pi.
   The driver uses the Kenwood commands and the extended ZZ filter queries.
2. Set the DIGU receive and transmit passbands to cover the waveform. Start
   with 300–3300 Hz on receive and check the authorized emission bandwidth
   before configuring transmit. The driver refuses a DIGU readback if the
   reported RX1 filter cuts into 600–3000 Hz. It cannot verify TX response
   from those settings.
3. Route RX1 audio to the source of the Pi's RTP sender and the guarded WAV
   player's output to piHPSDR's local microphone input. For ALSA Loopback use
   separate subdevices for each direction, playback on device 0 and capture
   on device 1 of each pair. Keep the station's 48 kHz PCM path and disable
   desktop sounds and automatic gain. Verify the received audio at the host
   loopback before trying to send.
4. Connect the station PTT helper to an isolated external PTT input recognized
   by this RadioBerry installation. Verify inactive polarity and independent
   release on timeout. Keep the same `/run/lock/draws-tx.lock` for the player
   and CAT helper. A Pi with only the FT-857D's physical PTT wiring needs a
   compatible PTT interface before use. Never enable VOX as a fallback.
5. From the checkout on the Pi, install the helper and its imports together.

```sh
sudo install -d /usr/local/lib/greybeard-ale
sudo install -m 0644 tools/radioberry.py tools/radio_drivers.py tools/radio_mode.py \
  tools/cat_guard.py plans/heads/radioberry.json /usr/local/lib/greybeard-ale/
```

## Station setup and checks

Use the example as the station's root-owned `radios.json`, updating its antenna
and patch entries to match the bench. Keep the existing `draws-upstream-env`,
`draws-send` and `draws-rtp-env` settings pointed at this Pi. Use
`draws-ssh-hold = yes`, `audio-card = RadioBerry` for the named host loopback,
and initially `draws-dry-run = yes`. Confirm `dig-sideband = usb` in the host
configuration. The new head ignores `draws-setfreq`. Changing head model
invalidates a previous dummy-load confirmation.

Run `python3 -I tools/channels.py draws-install` to refresh the Pi's
`/etc/draws-station/channels` from station policy. Only listed 10 Hz dials
are eligible. Run `python3 -I tools/radio_identify.py` with the head already
in DIGU. A successful check confirms the selected CAT interface responds.
The server does not supply a unique hardware identity.

On each tune the controller sends the dial on SSH stdin. The Pi locks out
concurrent playback, checks the channel list and reads IF and FR before
writing FA, MD9 and FA. It reads back frequency, mode and receiver state,
then checks ZZFL and ZZFH. A dial or mode mismatch goes through the normal
CAT-DESYNC path. After the antenna tuner follows a send claim, the controller
queries the Pi again. A changed dial, wrong mode or failed check blocks the send.
The Pi uses no Yaesu EEPROM commands or CAT keying.
The station retains the existing dummy-load, EMCON, file verification,
timed go, cancellation and uncertain-send handling.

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
