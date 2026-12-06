# Carrier point steps: FT-897D (Gangleri) and FT-857D (Har)

Issue #131. Alex, 2026-12-04: *"Prepare a step list per radio (setting, value, which script
measures after) and leave the knob turning to the station operator."* *"The modem band stays to
standard; the fix is in the radios."* *"record every factory value before any change."* *"measure
tx with the RSP2 into the dummy load after each change."*

The operator turns the knobs at the panel. The agent reads and measures, and changes nothing on
the radio.

## What the plan changes

**039 DIG SHIFT, and nothing else.** Alex, 2026-12-04: *"what did the manual say try that first"*.
The manuals give 039 DIG SHIFT as USER-U's carrier offset: *"Defines the carrier frequency offset
during DIG (USER-L or USER-U) mode operation"*, -3000 to +3000 Hz, default 0 Hz [1, p. 105],
[2, p. 58]. They also call it *"the desired BFO offset. (a center frequency for the receiver
response)"* [1, p. 67], [2, p. 39]. USER-U is *"User-programmed custom operation based on USB
mode"* [1, p. 105], [2, p. 58]. 015-018 (CAR LSB/USB R/T) are not in the plan.

**How far: centre the receive window on the modem band.** Alex, 2026-12-04: *"both should center
right?"* The modem band is rx_passband's MODEM_BAND_HZ, 600-3000 Hz, centre 1800 Hz
(tools/rx_passband.py). The measured -6 dB edges and the arithmetic:

| Radio | -6 dB edges (measured) | Window centre | Shift to 1800 Hz | Width | Edges once centred |
|---|---|---|---|---|---|
| Gangleri, FT-897D | 207-2694 Hz | 1450.5 Hz | +349.5 Hz | 2487 Hz | 556.5-3043.5 Hz |
| Har, FT-857D | 297-2469 Hz | 1383 Hz | +417 Hz | 2172 Hz | 714-2886 Hz |

These are arithmetic on the figures, to be confirmed by measurement. "Shift" means the receive
window moves up in audio by that much. Which sign of 039 does that is found in step 4.

**Where 039 sits in the EEPROM.** CHIRP's FT-857/897 layout puts DIG SHIFT at 0080-0081, a signed
16-bit count of 10 Hz, and DIG MODE at 0078 bits 7-5 (5 = USER-U) [3]. Both radios read 0 at
0080-0087 and A0 at 0078. No before-and-after read has proven the address yet. Whether a panel
change reaches the EEPROM at once, or only at power-off, is not yet checked [4, "Not yet checked"].

**The menu.** Enter it by holding [FUNC] (FT-857D) or [F] (FT-897D) for 1 s, and exit and save
with the same key held 1 s [1, p. 95], [2, p. 20]. A menu item marked with a dot is masked from
the menu list while 001 EXT MENU is OFF [1, p. 96], [2, p. 54]. 001 defaults to OFF [1, p. 99],
[2, p. 56].

## Gangleri, FT-897D

1. **Record** (agent, read only, keys nothing):
   - `sudo -n python3 -I tools/eng_takeover.py enter -- python3 -I tools/radio_frontend.py --cat --raw` (test-menu e5). Keep
     0078-0087 as the recorded values.
   - `sudo -n python3 -I tools/eng_takeover.py enter -- python3 -I tools/radio_frontend.py --cat --dump
     ~/.local/share/greybeard-ale/private/`. This writes `radio-eeprom-<UTC>.json` and prints only
     a count and a checksum. The file holds the station's own values and stays on the station.
2. **Open the menu item** (operator at the panel): if 039 DIG SHIFT is not in the menu list, set
   001 EXT MENU to ON, then exit and save.
3. **Direction-finding change** (operator at the panel): 039 DIG SHIFT to the recorded value
   +100 Hz, then exit and save. Note the UTC time. +100 Hz is 10 EEPROM counts, well above
   rx_passband's bins of about 12 Hz and inside the menu's -3000 to +3000 Hz.
4. **Measure** (agent):
   - Re-read with test-menu e5 (`radio_frontend.py --cat --raw`, read only).
     CHIRP's layout expects 0080-0081 to move by 10 counts.
   - Receive: `python3 -I tools/rx_passband.py --since <the UTC time of step 3>` (read only).
     Report which way the -6 dB edges moved. That gives the sign of 039 that moves the window up.
   - Transmit: test-menu e8 (1 key, a 300-3000 Hz sweep, into the dummy load, measured on
     Gangleri's RSP2).
   - Leak check: waits for #132.
5. **Centring shift** (operator at the panel): 039 DIG SHIFT to the recorded value plus 350 Hz,
   with the sign step 4 found. That is +349.5 Hz rounded to the 10 Hz count. Exit and save, and
   note the UTC time.
6. **Measure** (agent): the re-read, `rx_passband.py --since <the UTC time of step 5>` and
   test-menu e8 (1 key), as in step 4. The leak check waits for #132.
7. **Stop condition** (agent): if the leak check shows opposite-sideband or carrier leak, stop.
   Make no further change, and report. This waits for #132.
8. **Put back** (operator at the panel, when asked): 039 DIG SHIFT to the value recorded in step 1,
   and 001 EXT MENU back to its recorded setting if step 2 changed it. Then the agent re-reads
   0078-0087 and checks they equal the record.

## Har, FT-857D

1. **Record** (agent, read only, keys nothing, under the unit's transmit lock):
   - `python3 -I tools/radio_frontend.py --draws-unit ~/.config/draws-station/upstream.env --raw`.
     Keep 0078-0087 as the recorded values.
   - `python3 -I tools/radio_frontend.py --draws-unit ~/.config/draws-station/upstream.env --dump
     ~/.local/share/greybeard-ale/private/`. This prints only a count and a checksum, and the file
     stays on the station.
2. **Open the menu item** (operator at the panel): as Gangleri step 2.
3. **Direction-finding change** (operator at the panel): 039 DIG SHIFT to the recorded value
   +100 Hz, then exit and save. Note the UTC time.
4. **Measure** (agent):
   - Re-read with `radio_frontend.py --draws-unit ~/.config/draws-station/upstream.env --raw`
     (read only).
   - Receive: `python3 -I tools/rx_passband.py --since <the UTC time of step 3>` on Har (read
     only). Report the sign, as in Gangleri step 4.
   - Transmit: Har's sweep measured on Gangleri's RSP2 waits for #133.
   - Leak check: waits for #132.
5. **Centring shift** (operator at the panel): 039 DIG SHIFT to the recorded value plus 420 Hz,
   with the sign step 4 found. That is +417 Hz rounded to the 10 Hz count. Exit and save, and note
   the UTC time.
6. **Measure** (agent): the re-read and `rx_passband.py --since <the UTC time of step 5>`. The
   transmit measurement waits for #133, and the leak check for #132.
7. **Stop condition**: as Gangleri step 7. This waits for #132.
8. **Put back**: as Gangleri step 8, through the `--draws-unit` read.

## Service menu 67 LSB-CP and 68 USB-CP (both radios): record only

No change. These are recorded only through step 1's `--dump`, because no cited source gives their
EEPROM addresses. Entry is by holding [A], [B] and [C] while switching the radio on [5, p. 19],
[6, p. 17]. Both service manuals describe them as transmit alignments made keyed into a dummy load
with a wattmeter [5, p. 23], [6, p. 21].

## Width

The width changes only with hardware (INRAD #724, Murata CFWS455). That is a purchase decision,
not a step.

## References

[1] Yaesu, *FT-857D Operating Manual*. `~/msc-handoff/manuals/yaesu_ft-857d_operating-manual.pdf`
    on saga (printed page numbers).

[2] Yaesu, *FT-897D Operating Manual*. `~/msc-handoff/manuals/yaesu_ft-897d_operating-manual.pdf`
    on saga (printed page numbers).

[3] CHIRP project, `chirp/drivers/ft857.py` (the `settings` struct; image offset 0 is EEPROM
    0066), GPL-3.0, https://github.com/kk7ds/chirp.

[4] greybeard-ale, `docs/yaesu-cat-undocumented.md`.

[5] Yaesu, *FT-857D Technical Supplement (service manual)*.
    `~/msc-handoff/manuals/yaesu_ft-857d_service-manual.pdf` on saga.

[6] Yaesu, *FT-897D Technical Supplement (service manual)*.
    `~/msc-handoff/manuals/yaesu_ft-897d_service-manual.pdf` on saga.
