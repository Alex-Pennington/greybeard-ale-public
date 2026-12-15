# Yaesu FT-817/857D/897D: undocumented CAT opcodes

For later inclusion. Given by Alex on 2026-11-29, to be added to the repo as it stands. The
opcodes this repo sends from it are BB, the EEPROM read, for the front end (the section "The front
end" after the paste), and BD, the TX metering read, for the drive level (the section "The TX
meters"). Everything in the paste is unverified on Gangleri's FT-897D and Har's
FT-857D until tested (opcode 10 and BD are read on the FT-897D in "Opcode 10 and BD on the FT-897D"), as the text itself says. The text between the rules is his paste, unchanged.

Related in this repo: `docs/cat-hamlib.md` (Hamlib already sends `BB`, the EEPROM read, when it opens
the FT-897D) and `docs/m8-dummy-load.md:43` (the documented `F7` read).

---

These are the undocumented opcodes from this conversation. All were reverse-engineered on the FT-817; the 857D and 897D share the same five-byte CAT protocol, but only the meter-select address at the bottom was confirmed on an 857. Treat the rest as unverified on your radios until tested.

Frame format is four parameter bytes then the opcode, all hex. "xx" means don't-care.

| Opcode | Frame | Function | Returns |
|---|---|---|---|
| 10 | xx xx xx xx 10 | Read TX keyed state | 00 unkeyed, F0 keyed |
| A7 | xx xx xx xx A7 | Radio configuration dump | Nine bytes, including the hardware jumper configuration |
| BA | xx xx xx xx BA | Unknown status | One byte, always 00 in testing |
| BB | MSB LSB xx xx BB | Read EEPROM | Two bytes: the addressed location and the next one |
| BC | MSB LSB D1 D2 BC | Write EEPROM (D1 to address, D2 to address+1) | Nothing |
| BD | xx xx xx xx BD | Read TX metering | Two bytes on transmit, one 00 byte on receive |
| BE | xx xx xx xx BE | Factory reset. Do not send. | Wipes calibration and all memories |

**BD reply layout (transmit only)**

| Byte | Upper nibble | Lower nibble |
|---|---|---|
| 1 | PWR | VSWR |
| 2 | MOD | ALC |

**Confirmed on the FT-857: external meter (TX) select**

YO3GGX located this setting at EEPROM address 0095, bits 7 to 5:

| Bits 7-5 | Meter |
|---|---|
| 000 | PWR |
| 001 | ALC |
| 010 | MOD |
| 011 | SWR |
| 100 | VOLT |
| 101 | N/A |
| 110 | OFF |

He writes it through address 0094 so the pair stays on an even boundary, changing only the second byte. I'd expect the 897D to match since the two radios share firmware lineage, but confirm with a read before and after changing menu 061.

**Related documented command, for comparison**

F7 (Read Transmitter Status) is in the manual: one byte, with the power meter in the low four bits and the high-SWR flag in bit 6.

**Rules for BC**

- Read both bytes first and write the neighbour back unchanged; there is no checksum.
- Never touch addresses 0000 to 0003, since a disturbed value there makes the CPU reinitialise the EEPROM.
- Dump the full EEPROM with BB and record the soft-calibration values before any write.
- Hard-code BD as a constant, because BE is one value away.

KY4OLB / AAM402

---

## The front end: IPO, ATT, AGC and NB in the EEPROM (issue #116)

What the station reads, with Read EEPROM (BB), and sets, with the radio's EEPROM write (BC), at the
addresses below only ("Setting the front end"). BE is in no allow-list. The map comes from three sources. They agree on IPO, ATT, NB and the VFO, and
disagree on the AGC codes. Every reading below was confirmed on both stations' radios only where
the text says so.

### Addresses

CHIRP's FT-857/897 driver [3] lays out the radio's memory image. That image is the EEPROM from
address 0066 on: image offset 0 is EEPROM 0066. Four of its fields land on YO3GGX's addresses [1]
at that offset (`vfo_ab` on 0068 bit 0, `nb` on 006A bit 5, `mtr_atx_sel` on 0095 bits 7-5,
`rf_power_hf` on 009B), and its band records land on YO3GGX's IPO and ATT addresses below. So the
two sources agree on the band records: with the offset, CHIRP's records are not 2 bytes away from
YO3GGX's, as the comment on #116 had it.

| Setting | Address, bits | Values | Scope | Sources |
|---|---|---|---|---|
| VFO A or B | 0068 bit 0 | 0 A, 1 B | global | [1], [3] `vfo_ab` |
| VFO or memory | 0068 bit 7 | 1 VFO, 0 memory | global | [2] (FT-817's 0055 bit 7, the same byte); [3] names bits 7-6 `mem_vfo` and does not decode them |
| Band in use | 006C bits 3-0 (VFO A), bits 7-4 (VFO B) | band record index, 0-15 | per VFO | [3] `vfo_a_freq_range`, `vfo_b_freq_range` |
| NB | 006A bit 5 | 1 on | global | [1], [2] (FT-817's 0057), [3] `nb` |
| AGC mode | 006A bits 1-0 | [1]: 00 SLOW, 10 FAST, 01 AUTO. [2] (FT-817's 0057) and [3]: 00 AUTO, 01 FAST, 10 SLOW, 11 OFF | global | **the sources disagree** |
| AGC on/off | 00A8 bit 5 | 1 on | global | [1] only; [3] leaves the byte unnamed |
| DIG GAIN (menu 037) | 007D bits 6-0 | unsigned 0 to 100, step 1 | global | [3] `dig_mic` (both models), [1] address anchor |
| DIG MODE | 0078 bits 7-5 | 5 USER-U | global | [4] (Hamlib reads it for the DIG submode) |
| IPO | band record + 2, bit 5 | 1 IPO on (preamp bypassed) | **per band, per VFO** | [1], [2], [3] `ipo` |
| ATT | band record + 2, bit 4 | 1 on | **per band, per VFO** | [1], [2], [3] `att` |

**DIG GAIN (#231).** For both the FT-897D and FT-857D, the shared
[CHIRP FT857Radio layout](https://github.com/kk7ds/chirp/blob/master/chirp/drivers/ft857.py#L172-L191)
puts `dig_mic` five bytes after `dig_mode`, which [YO3GGX](https://www.yo3ggx.ro/ft8x7ee/eeprom.html)
places at 0078. That gives 007D (image offset 0017). CHIRP's
[menu setting](https://github.com/kk7ds/chirp/blob/master/chirp/drivers/ft857.py#L724-L727)
uses the field directly. This is a map calculation, confirmed on Gangleri's FT-897D, Alex 2026-12-14 (panel 037 = 15, EEPROM 007D = 0F); FT-857D by shared layout.
BB and BC use the even pair 007C. Preserve 007C (FM mic and its high bit) and bit 7 of 007D.
In the engineering take-over, use `frontend_set.py --dig-gain-read` or `--dig-gain N` with
`--cat` or `--draws-unit UPSTREAM_ENV`. A change must read back as the entire expected pair.
The 08 and BE exclusions below still apply. See [the ALC procedure](m8-dummy-load.md).

**Band records.** VFO A's 16 records start at 00BA and VFO B's at 027A, 28 bytes each, in the order
1.8, 3.5, 5, 7, 10, 14, 18, 21, 24, 28 and 50 MHz, FM broadcast, air, 144 MHz, 430 MHz and the
general-coverage HF record [3]. VFO A's IPO and ATT bytes are 00BC, 00D8, 00F4, 0110, 012C, 0148,
0164, 0180, 019C, 01B8, 01D4, 01F0, 020C, 0228, 0244 and 0260. [1] lists the same addresses for
160 m to 6 m. [1] calls 0260 the 60 m record and lists nothing at 00F4, while [3] calls 00F4 the
5 MHz record and 0260 the general-coverage one. A record's first byte holds its mode in bits 2-0,
where 6 is DIG [3]. Memory channels have records of their own, from 0545 [3], and are not read
here.

**What the radio uses.** The IPO and ATT in effect are those of the band record that 006C names for
the VFO that 0068 names, when 0068 says VFO and not memory.

### How it is read

- **Gangleri's FT-897D:** in the engineering take-over, with gale-rx stopped, `radio_frontend.py
  --cat` opens the CAT port itself (`tools/eng_direct.py` open_cat) and reads through the family
  driver (test-menu e5). The 5-byte family's
  allow-list (`tools/radio_drivers.py`) takes BB only at an even address from 0004 to 1FFE, with
  P3 and P4 zero and no byte 08 or BE in the frame, as Hamlib's backends read [4].
- **Har's FT-857D:** rigctld on the 857Draws Pi holds the CAT port. `radio_head.DrawsUnit.read_eeprom`
  sends one `\send_raw 2 0xMSB:0xLSB:0x00:0x00:0xBB` per address to rigctld, over the unit's ssh.
  It runs under the transmit lock that draws-txwav takes, and the Pi checks the addresses again.
  rigctld's `w` and `W` were not used. They print a reply whose bytes are all below 0x80 as raw
  text, and a 00 byte cuts that text short [5]. `\send_raw` prints every byte as hex. Hamlib's
  `read_string` drops a leading 3B from the reply [5], and `parse_send_raw` handles that case.
- `tools/radio_frontend.py --cat | --draws-unit UPSTREAM_ENV` reads the global bytes,
  the VFO's 16 band records and the active record's mode byte. It prints every pair as hex and the
  decode, and prints no frequency.

**Checked on both radios (2026-12-04):** 0078 read A0 on both, which is USER-U, the DIG MODE both
stations run. Each active record's mode byte decodes as DIG, the mode both stations run. Both
checks match the layout above.

### Setting the front end

Alex, 2026-12-03 (#116): "Read, and set by BC". `tools/frontend_set.py` reads the pairs below, writes only
the pair that differs, with just the front-end bits changed and the neighbour byte as read (no checksum),
and reads every written pair again. A pair that is writable and still differs after the re-read fails
the run. BC is allowed at 006A, the 007C pair for DIG GAIN, 00A8 and the IPO/ATT byte of each band record of VFO A and VFO B, and
nowhere else (`radio_drivers.FRONTEND_MASKS`). BE is in no frame.

**The no-08 rule stays.** No frame carries byte 08 (PTT on) in any position, so a pair is safe to send
even if the radio and the controller lose frame alignment (`radio_drivers.PTT_ON`). A pair whose
neighbour byte is 08 cannot be written: Har's 7 MHz record holds one. The set does not write it, prints a WARN naming the
band, the setting and the panel key (`WARN 7M IPO (0110): ... set it with the radio's panel IPO key`),
and the run passes and the schedule goes on.

**Whether the radio applies a BC write live (measured 2026-12-09).** Gangleri's FT-897D, on the dummy
load, in the engineering take-over, receive only. The witness is the receive audio's level from the
sound card, in dBFS, because the S-meter reads 0 on a dummy load. The protocol repeats its baseline and
alternates, so a floor that drifts cannot pass for a result: three baselines on the 14 MHz record's
band; three hops away and back with no write; three times ATT written into that record while the radio
sat on the band, then the original written back; three times a hop away, ATT written into that record
while the radio was off the band, a hop back, then the same with the original. The first run of this
measurement (the same day) moved the floor by 4 dB with no way to tell the write from the drift, which
is why the controls exist.

| Phase (three each) | Level, dBFS |
|---|---|
| baseline, no write | -33.5, -33.5, -33.5 |
| hop away and back, no write | -33.3, -33.4, -33.5 |
| ATT written, radio on the band | -38.1, -38.1, -38.0 |
| original written back, radio on the band | -33.2, -33.3, -33.2 |
| ATT written while off the band, hop back | -33.5, -33.3, -33.6 |
| original written while off the band, hop back | -33.3, -33.4, -33.6 |

The no-write noise is 0.24 dB; the write moves the floor by 4.6 dB, and the original brings it back.
**Result: the radio applies a BC write live, to the band it sits on, and does not load a record it was
written off-band when it is tuned there by CAT.** The route is "live". A record written
off-band is held in the EEPROM; whether the radio uses it when a panel band key loads that record was not measured. Neither route was
witnessed on Har's FT-857D: the S-meter reads 0 on its dummy load, and the take-over session on Har has no
audio group (`tools/eng_takeover.py` AUDIO_GROUPS names Gangleri's only), so its receive audio cannot be
recorded there. Har's write path was exercised for the acknowledgement byte (below) and its EEPROM compared
before and after.

**The FT-857D acknowledges a BC with one byte (0x00),** read on Har through rigctld on the Pi. Sent as
`\send_raw 0`, the byte stays in the line and the next BB read comes back one byte off (a pair read as 0048
came back 0000, then 4800) until a read takes the byte. Sent as `\send_raw 1`, rigctld reads it and the
reads after are aligned (0048 three times). The unit's write (`radio_head.EEPROM_WRITE_PI_PROG`) sends `\send_raw 1` and
fails if the acknowledgement is not read. The direct CAT driver reads and drops the byte.

**The values, the same on both radios (`frontend_set.FRONT_END`).** IPO 0 (preamp in), ATT 0, NB 0 and AGC
on (00A8 bit 5). ATT off, because an attenuator costs sensitivity on weak data signals, and NB off, because a noise
blanker distorts data modems. On 2026-12-09 both radios already held these in every pair BC may write (the check
listed no write), so the set wrote nothing; Har's 7 MHz pair is the WARN above. AGC mode (006A bits 1-0) is read only
and reported: the sources disagree on its codes (the table above), and 141B 5.4.3.3 asks, for data
service, an attack time of at most 10 ms and a release time of at most 25 ms, which FAST is the nearest of
the radio's settings to. Nothing shows that FAST meets those times, and which code is FAST is
open until a panel look settles it, so the station does not write it. IPO was not chosen by a band-noise
measurement: that needs ANT2 in a receive-only step with IPO on and off on each band the channels use,
and the dummy load measures no band noise.

### The receive filters

The radios choose the IF filter on Multi Function Row "n": CFIL (the 2.4 kHz ceramic), or the optional
filter in slot FIL-1 or FIL-2 [6]. Menu 086 TX IF FILTER picks the filter for transmit (CFIL, FIL1 or
FIL2). Menu 064 OP FILTER 1 reads "Not available at this time" in both manuals [6]. The DSP bandpass
(DBF, on row "p") cuts the audio between menu 046's HPF and menu 047's LPF cutoffs.

| Setting | Address, bits | Values | Sources |
|---|---|---|---|
| DSP bandpass (DBF) | 00A8 bits 3-2 | 00 off, 11 on | [1] |
| DSP NR, DSP notch | 00A8 bit 1, bit 0 | 1 on | [1] (DNR, DNF) |
| DSP NR level, CW BPF width | 0093 bits 7-4, bits 3-2 | level - 1; 60, 120, 240 Hz | [3] `dsp_nr`, `dsp_bpf` |
| DSP LPF cutoff | 0094 bits 4-0 | 1000 to 6000 Hz, 32 steps | [3] `dsp_lpf` |
| DSP HPF cutoff | 0095 bits 3-0 | 100 to 1000 Hz, 16 steps | [3] `dsp_hpf` (the byte of [1]'s meter select) |
| OP FILTER 1 (menu 064) | 00A3 bit 0 | 1 on | [3] `op_filter1` only |
| TX IF filter (menu 086) | 00A4 bits 1-0 | 0 CFIL, 1 FIL1, 2 FIL2 | [3] `tx_if_filter` |
| Slot names | 1CE3-1CE6, 1CE7-1CEA | 4 characters each | [3] `op_filter1_name`, `op_filter2_name`; the offset is unproven this far out |
| CW/DIG narrow | band record + 1, bit 4 | 1 on | [3] `is_cwdig_narrow`; [2] (FT-817's NAR in CW and DIG) |
| FM narrow | band record + 1, bit 3 | 1 FM-N | [1], [3] `is_fm_narrow` |

**No source names the receive filter (CFIL, FIL1 or FIL2) that row "n" selects.** `radio_frontend.py
--raw` prints the settings block and the active record, so two radios can be compared on bits that no
source names.

**Read on both radios 2026-12-04, VFO A, 14 MHz record, DIG.** DBF, DNR and DNF are off on both, so the
DSP cutoffs do not apply. CW/DIG narrow and FM narrow are off on both. The FT-897D reads TX IF FIL1
(00A4 = 11) and OP FILTER 1 on (00A3 = 61). The FT-857D, which has no optional filter, reads CFIL
(00A4 = 00) and OP FILTER 1 off (00A3 = 60). Among the bits no source names, two are set on the FT-897D
only: 00A4 bit 4, and bit 5 of the active record's first byte (0146 = 66, against 46). Either could
be the receive filter selection. A read before and after a press on row "n" settles it. The slot
names read close to "FIL1" and "FIL2" in CHIRP's charset on the FT-857D, and decode to nothing on the
FT-897D.

**Not yet checked:**
- Which AGC table is right.
- Where the receive filter selection is held.
- Whether a panel change reaches the EEPROM at once, or only at power-off. Alex's IPO toggle while
  the byte is read (#116) settles that.
- Whether the radio picks up an EEPROM write live.

## The TX meters: F7 and BD

What the station reads, read only, for the drive-level cross-check (`tools/drive_level.py`). The
FT-857 and FT-897 only: the 5-byte family's allow-list (`tools/radio_drivers.py`) takes the two
frames below, exactly, only when the radio's data file names one of them, and never for the FT-817.
Both are literals in the code. BE, the factory reset, is BD + 1, and guard() refuses it first.

| Frame | Function | Source | Reply |
|---|---|---|---|
| `00 00 00 00 F7` | Read TX Status | Documented: FT-857D OM chart p.117, Note 4 p.118 [7]; FT-897D OM chart and Note 4 p.64 [8] | One byte: bits 3-0 PO, bit 5 SPLIT, bit 6 HI SWR, bit 7 PTT |
| `00 00 00 00 BD` | Read TX metering | Undocumented: the paste above; [2]; Hamlib sends it to the FT-817 and FT-897, not the FT-857 [9] | Two bytes of nibbles while transmitting, one byte otherwise |

**F7's PTT bit.** The FT-857D's Note 4 gives 0 = PTT ON (TX) and 1 = PTT OFF (RX) [7]. The FT-897D's
page gives no legend that could be extracted (`docs/m8-dummy-load.md`). So `drive_level.py` proves
the polarity on each radio before it reads the meter: F7 must read not transmitting before the key,
and transmitting within 3 s of the y. If it does not, the meter is not read for that run.

**F7 when not transmitting.** On Har's FT-857D, F7 read `ff` unkeyed [10]: every bit set, HI SWR
included. So HI SWR counts only while the PTT bit reads transmitting (`radio_drivers.decode_tx_status`
gives `hi_swr` as null otherwise).

**BD's reply length.** The reply is two bytes while the radio transmits and one otherwise, and the
count must be fixed before the read. So BD is sent only after F7 has read transmitting, as Hamlib
reads the FT-817 and draws-txmeter reads the FT-857D [9], [10]. The paste above gives the one-byte
answer as `00`. Har's FT-857D answered `ff` [10].

**BD's layout: the sources disagree.**

| Source | Byte 1 high | Byte 1 low | Byte 2 high | Byte 2 low |
|---|---|---|---|---|
| The paste above (KA7OEI's FT-817 work) | PWR | VSWR | MOD | ALC |
| Hamlib 4.6.2 `rigs/yaesu/ft897.c:969-973`, as draws-txmeter cites it [9], [10] | PWR | ALC | SWR | MOD |

On Har's FT-857D into the dummy load [10], byte 1 high followed F7's PO in every sample, and byte 2
high read 0 in every keyed two-byte sample while the other nibbles moved with the DIG gain. That fits
Hamlib's layout, with SWR at 0 on a dummy load. Under the paste's layout, SWR would have swung 0-6
with the drive, with HI SWR off. The station reads Hamlib's layout (`radio_drivers.decode_tx_meter`).
BD has not been read on Gangleri's FT-897D. Its first keyed read on the dummy load checks the layout
the same way, and SWR should read 0.

**The numbers are bar counts.** No source gives a table to watts or to an SWR ratio for these radios.
Hamlib's tables are for the 5 W FT-817 [10].

## Opcode 10 and BD on the FT-897D (issue #88)

Read on Gangleri's FT-897D into the dummy load, through gale-rx's `tx_read` request (the only CAT
writer: no serial port was opened beside it), under the station lock. The request reads 10, F7 and BD
in that order, each on its own, so a silent opcode does not hide the others
(`radio_drivers.Yaesu5.read_tx_probe`). Frames are `00 00 00 00 10`, `00 00 00 00 F7` and
`00 00 00 00 BD`, literals in `tools/radio_drivers.py`; the 0xBE guard (`tools/cat_guard.py`) refuses
a frame holding 0xBE in any position before the allow-list sees it, and BC and BE are in no allow-list.
The keyed reads came from the bench key (`tools/bench_steps.py bench`): the 1000 Hz tone for 5 s into
the dummy load at the radio's own power setting, which no step here changed. 5 reads on receive, 13
across one bench key (4 of them keyed).

| Read | Receive | Keyed |
|---|---|---|
| `10` (TX keyed state) | no byte, in every read | no byte, in every read |
| `F7` (TX status) | `ff` | `02`: transmitting (bit 7 clear), PO 2, HI SWR off |
| `BD` (TX metering) | one byte, `ff` | two bytes, `20 00` |

- **Opcode 10 is not answered by the FT-897D.** The read timed out with no byte, receive and keyed,
  and nothing was left on the port behind it. The paste gives `00` and `F0` for the FT-817. It is not
  usable here, and `tx_read` answers `keyed: null` with an empty `keyed_hex`.
- **F7's PTT bit works on the FT-897D** as the FT-857D's Note 4 gives it: `ff` (every bit set)
  unkeyed, bit 7 clear while transmitting. The polarity is read here, not assumed. PO 2 on a
  1000 Hz DIG tone into the dummy load, HI SWR off.
- **BD reads `ff` on receive, one byte**, not the `00` the paste gives. Har's FT-857D read `ff` too.
  Keyed it is two bytes, `20 00`: byte 1's high nibble is 2, equal to F7's PO, and every other nibble
  is 0. This matches the FT-857D's recording (byte 1 high follows PO).
- **The BD layout is not settled by this recording.** SWR (Hamlib's byte 2 high, the paste's byte 1
  low), ALC and MOD all read 0 in the four keyed reads, so both layouts decode alike. A read at a
  drive that moves ALC would tell them apart. SWR 0 on a dummy load is as either layout expects.
- Each `tx_read` takes about 1 s, almost all of it the wait on opcode 10's silence.

### Proposal: the radio's own keyed state (not built)

Nothing here is built into the station's timing or its checks. Issue #88 asks for a proposal if
opcode 10 proves reliable. It did not: it never answered. What the recording supports instead:

- **Own-TX timing and the clear-channel check could use F7's PTT bit in place of opcode 10.** F7 is
  documented, answered every read, and its bit 7 went from set to clear at the key and back at the
  unkey. Its edges are the radio's own view of its transmitter, which is what a reading from decoder
  stamps and audio start-up estimates. The limit is the poll: a read is one short CAT exchange, and it has to share the port with the controller's
  other reads. A usable edge needs an F7-only request, so opcode 10's timeout is not paid on every
  read, and an accuracy measurement against gale-key's own key and unkey stamps before any timing
  figure is trusted. Neither is built.
- **BD and F7 power could feed T2's dummy-load check.** F7's PO (a bar count, 0 to 15) and BD's
  PWR nibble agreed (2 and 2) on the keyed reads, and SWR read 0 into the dummy load. They are bar
  counts with no table to watts (above), so the check they allow is "the radio reports power and no
  high SWR while keyed into the load", not a measurement. That is a check of the dummy load's
  presence by the radio itself, beside the confirmation the operator gives. It needs the BD layout
  settled (above) before its SWR nibble is used. Neither is built.

### References

[1] YO3GGX, FT-857/FT-897 EEPROM address table (untitled page, latest change Jul 11, 2016),
yo3ggx.ro. [Online]. Available: http://www.yo3ggx.ro/ft8x7ee/eeprom.html

[2] C. Turner (KA7OEI), "The KA7OEI FT-817 pages - CAT (tm) interface programming using the FT-817
(Using the serial interface)," ka7oei.com. [Online]. Available: http://www.ka7oei.com/ft817_meow.html

[3] CHIRP project, `chirp/drivers/ft857.py` (class FT857Radio, "FT-857/897") and
`chirp/drivers/ft817.py`, GPL-3.0-or-later. https://github.com/kk7ds/chirp

[4] Hamlib project, *Hamlib*, tags 4.5.5 and 4.6.2: `rigs/yaesu/ft857.c` (`ft857_read_eeprom`,
`ft857_get_status`, `enum ft857_digi`) and `rigs/yaesu/ft897.c` (`ft897_read_eeprom`).
LGPL-2.1-or-later. https://github.com/Hamlib/Hamlib

[5] Hamlib project, *Hamlib*, tag 4.6.2: `tests/rigctl_parse.c` (`send_cmd`, `send_raw`,
`hasbinary`), `src/rig.c` (`rig_send_raw`), `src/iofunc.c` (`read_string_generic`).
LGPL-2.1-or-later. https://github.com/Hamlib/Hamlib/tree/4.6.2

[6] Yaesu, *FT-897D Operating Manual* and *FT-857D Operating Manual*: Multi Function Rows "n"
(CFIL, FIL-1, FIL-2) and "p" (DNR, DNF, DBF); Menu Mode 045-047, 064 [OP FILTER 1] and 086
[TX IF FILTER]; the optional filter installation (YF-122S, YF-122C, YF-122CN).

[7] Yaesu, *FT-857D Operating Manual*: CAT Operation Command Chart, printed p.117, and Note 4,
printed p.118 (PDF p.119 and 120).

[8] Yaesu, *FT-897D Operating Manual*: CAT Operation Command Chart and Note 4, printed p.64 (PDF
p.66).

[9] Hamlib project, *Hamlib*, tag 4.6.2: `rigs/yaesu/ft817.c` (BD sent; the reply count from F7's PTT
bit), `rigs/yaesu/ft897.c` (BD sent; the nibble layout) and `rigs/yaesu/ft857.c` (no BD), as cited
in [10]. LGPL-2.1-or-later. https://github.com/Hamlib/Hamlib/tree/4.6.2

[10] A. Pennington, *phoenix_nest_mars*, branch `feat/draws-station`:
`stations/draws-pi/bin/draws-txmeter` (header) and `stations/draws-pi/CHECKLIST.md`, "TX meters (step
16)" (the FT-857D read on the dummy load). https://github.com/Alex-Pennington/phoenix_nest_mars
