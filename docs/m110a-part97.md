# MIL-STD-188-110A under FCC Part 97: notes

For the roadmap and later work. Given by Alex on 2026-11-29, to be added to the roadmap and the repo.
The text below is his paste, unchanged.

**Read it as unverified.** It is a chat assistant's answer: its links carry `utm_source=chatgpt.com`.
None of its regulatory claims (rule numbers, band segments, the 2024 symbol-rate change, the 2026
60-metre segment) has been checked against 47 CFR or the Federal Register. Its section 5 is a
recommendation, not a ruling of Alex's. It covers the amateur service under Part 97 only, not MARS.

Related: `docs/amateur-world.md`, and `ROADMAP.md`, Later (the USB recovery and engineering tool).

---

**MIL-STD-188-110A (M110A) waveforms can be used legally under U.S. amateur radio regulations**, provided the particular waveform, bandwidth, operating frequency, and message content comply with FCC Part 97.

The FCC does not prohibit a digital waveform simply because it was originally developed for military communications.

An important regulatory change occurred in January 2024 when the FCC eliminated the 300-baud symbol rate restriction on most HF amateur bands and replaced it with a maximum 2.8 kHz bandwidth limitation for data emissions on those bands.

This is particularly relevant to M110A because its standard serial-tone waveform operates at 2,400 symbols per second, regardless of the selected user data rate.

## 1. Permissible M110A modes

The following applies to the conventional fixed-frequency, serial single-tone M110A waveform.

| M110A mode | User data rate | Symbol rate | Part 97 eligibility |
|---|---:|---:|---|
| M110A 75 Short | 75 bps | 2,400 baud | Permissible* |
| M110A 75 Long | 75 bps | 2,400 baud | Permissible* |
| M110A 150 Short | 150 bps | 2,400 baud | Permissible* |
| M110A 150 Long | 150 bps | 2,400 baud | Permissible* |
| M110A 300 Short | 300 bps | 2,400 baud | Permissible* |
| M110A 300 Long | 300 bps | 2,400 baud | Permissible* |
| M110A 600 Short | 600 bps | 2,400 baud | Permissible* |
| M110A 600 Long | 600 bps | 2,400 baud | Permissible* |
| M110A 1200 Short | 1,200 bps | 2,400 baud | Permissible* |
| M110A 1200 Long | 1,200 bps | 2,400 baud | Permissible* |
| M110A 2400 Short | 2,400 bps | 2,400 baud | Permissible* |
| M110A 2400 Long | 2,400 bps | 2,400 baud | Permissible* |
| M110A 4800 Uncoded | 4,800 bps | 2,400 baud | Permissible* |

\*Conditional upon actual emission bandwidth, authorized digital code, frequency privileges and message content. These are not individually FCC-certified modes. The publicly available military standard documents the serial-tone waveform and its supported data rates. [HFLINK](https://hflink.com/standards/MIL_STD_188_110B.pdf?utm_source=chatgpt.com)

There is no longer a regulatory reason to restrict M110A to 300 bps on most HF amateur bands.

## 2. Waveform features and legality

| Feature | Status |
|---|---|
| Fixed-frequency operation | Permitted |
| Short interleaving | Permitted |
| Long interleaving | Permitted |
| Forward error correction (FEC) | Permitted |
| Publicly documented data scrambling | Permitted when not intended to conceal meaning |
| Publicly documented synchronization sequences | Permitted |
| ASCII text transmission | Permitted |
| Unencrypted test patterns | Permitted |
| Unencrypted file transfer | Conditional |
| Publicly documented compression | Conditional |
| Encryption intended to conceal messages | Prohibited |
| Military COMSEC encryption | Prohibited |
| Frequency-hopping operation on HF | Not permitted as amateur spread-spectrum operation |
| Waveforms exceeding 2.8 kHz on HF | Prohibited |

One important distinction is that **waveform scrambling is not necessarily encryption**. M110A uses scrambling and other signal-processing techniques to improve modem performance. Their use for technical purposes does not inherently violate Part 97.

## 3. Authorized amateur frequency bands

The following are the general regulatory data segments, before applying individual license-class restrictions or voluntary band plans.

| Band | Frequency range | M110A eligibility |
|---|---|---|
| 2200 m | 135.7–137.8 kHz | No — symbol rate restriction |
| 630 m | 472–479 kHz | No — symbol rate restriction |
| 160 m | 1.800–2.000 MHz | Yes* |
| 80 m | 3.500–3.600 MHz | Yes* |
| 60 m | Authorized channels and band segment | Conditional |
| 40 m | 7.000–7.125 MHz | Yes* |
| 30 m | 10.100–10.150 MHz | Yes* |
| 20 m | 14.000–14.150 MHz | Yes* |
| 17 m | 18.068–18.110 MHz | Yes* |
| 15 m | 21.000–21.200 MHz | Yes* |
| 12 m | 24.890–24.930 MHz | Yes* |
| 10 m | 28.000–28.300 MHz | Yes* |

\*Subject to the control operator's license privileges and compliance with the applicable emission requirements. [Legal Information Institute](https://www.law.cornell.edu/cfr/text/47/97.307?utm_source=chatgpt.com)

### Special consideration for 60 meters

Effective February 13, 2026, the FCC authorized a new continuous 15 kHz segment on 60 meters.

- Frequency range: 5.3515–5.3665 MHz.
- Maximum bandwidth: 2.8 kHz.
- Maximum power within the new segment: 15 W EIRP (approximately 9.15 W ERP).
- Protection of primary government users remains mandatory.

M110A can potentially operate within this allocation when compliant with all applicable requirements. [GovInfo](https://www.govinfo.gov/content/pkg/FR-2026-01-14/html/2026-00587.htm?utm_source=chatgpt.com)

## 4. Relevant FCC regulations

| Regulation | Application |
|---|---|
| §97.113(a)(4) | Prohibits messages encoded to conceal their meaning, with limited exceptions |
| §97.119 | Station identification requirements |
| §97.301 | Authorized frequency privileges |
| §97.305 | Authorized emission types |
| §97.307(a) | Minimum necessary emission bandwidth |
| §97.307(f)(3) | HF data bandwidth and digital code requirements |
| §97.307(f)(14) | 60-meter emission requirements |
| §97.309(a)(4) | Publicly documented digital communication techniques |
| §97.309(b) | Conditions governing unspecified digital codes |
| §97.311 | Spread-spectrum operation |
| §97.313 | Transmitter power standards |

The particularly relevant regulation for M110A is **§97.309(a)(4)**. A publicly documented modem technique carrying ASCII data provides a straightforward basis for compliance under the specified digital code provisions. Merely publishing a waveform specification does not automatically authorize every possible payload or application protocol. [Legal Information Institute](https://www.law.cornell.edu/cfr/text/47/97.309?utm_source=chatgpt.com)

## 5. Recommended configuration for your USB RF engineering workstation

For the bootable RF recovery and engineering workstation you are developing, I would include the complete M110A fixed-frequency modem capability, subject to establishing actual transmitter compliance.

| Configuration parameter | Recommended setting |
|---|---|
| Profile name | US Amateur — Part 97 |
| Waveform | MIL-STD-188-110A serial tone |
| Data rates | 75–4800 bps |
| Short interleaver | Enabled where supported |
| Long interleaver | Enabled where supported |
| Uncoded 4800 bps | Enabled |
| Modulation | Standard serial-tone PSK |
| Audio center frequency | 1,800 Hz |
| Sideband | USB |
| Maximum transmitted bandwidth | 2,800 Hz |
| Payload format | Plain ASCII by default |
| Encryption | Disabled |
| Frequency hopping | Disabled |
| FEC | Enabled where applicable |
| Waveform scrambling | Standard documented implementation |
| PTT | Manual operator control |
| Automatic transmissions | Disabled |
| Automatic retransmissions | Disabled |
| Message recording | Disabled by default |
| Test pattern generator | Enabled |
| Dummy load testing | Supported |
| Spectrum analysis | Enabled |
| Occupied bandwidth measurement | Enabled |
| BER measurement | Enabled |
| Station identification | Operator-controlled |

### Bandwidth verification

The modem's nominal 3 kHz channel designation does not necessarily mean it occupies 3 kHz of RF spectrum. However, neither does it guarantee compliance with the 2.8 kHz limit.

Your workstation should provide measurement capabilities for:

- 99% occupied bandwidth.
- Transmit spectrum.
- Adjacent-channel energy.
- Transmitter spectral regrowth.
- Audio clipping and overdrive.
- EVM (error vector magnitude).
- Bit error rate.
- Signal-to-noise ratio.

The 99% occupied bandwidth measurement is a useful engineering indicator, but should not be treated as the sole proof of regulatory compliance.

## 6. Primary reference documents

- [47 CFR §97.305 — Authorized emission types](https://www.law.cornell.edu/cfr/text/47/97.305?utm_source=chatgpt.com)
- [47 CFR §97.307 — Emission standards](https://www.law.cornell.edu/cfr/text/47/97.307?utm_source=chatgpt.com)
- [47 CFR §97.309 — RTTY and data emission codes](https://www.law.cornell.edu/cfr/text/47/97.309?utm_source=chatgpt.com)
- [MIL-STD-188-110B Technical Specification](https://hflink.com/standards/MIL_STD_188_110B.pdf?utm_source=chatgpt.com)
- [2026 FCC 60-meter regulatory changes](https://www.govinfo.gov/content/pkg/FR-2026-01-14/html/2026-00587.htm?utm_source=chatgpt.com)

**Conclusion:** All seven conventional M110A data rates, from 75 through 4800 bps, are potentially usable for US amateur HF operation. Both short and long interleaving can be supported where applicable.

I would therefore include the entire fixed-frequency M110A waveform family in your workstation rather than artificially limiting its capabilities to 300 bps.

The remaining engineering task is verifying the specific modem implementation and transmitter emission characteristics. I have not measured your intended hardware or software implementation, so actual bandwidth compliance remains unverified.
