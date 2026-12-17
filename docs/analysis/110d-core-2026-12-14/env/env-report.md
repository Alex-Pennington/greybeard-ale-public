# 110D residual: envelope-coupling test

Results: `env/results/` (`table_txframe.txt`, `table_rxframe.txt`, `host_res2/env*/<leg>.json`, residual PSD and g CSVs, `scripts/`).
Linear stage: `dist.align`, `dist.detrack` and `dist.cv_fit`, reused unchanged from the dist worker. The new code is
`scripts/env.py`. Every model is fitted on one contiguous half of the burst and scored on the other half, then the
halves swap. "Explained" means 1 - P(residual after) / P(residual before) on the held-out half, over 0-4 kHz audio at 8 kHz.
Chance is the mean coherence against the same driver circularly shifted by a random 20-80% of the burst, over 6 shifts.

## Frames
- **Transmit frame:** the residual is turned back into real audio with the carrier-frequency offset left removed.
  The offset is the one the linear stage measured and took out (h2 0.75 Hz). This is the frame of the transmit audio.
  A term added before the RF frequency offset appears here as it was added.
- **Receive frame:** the same, with the offset put back. A term added in the receiver's audio appears here as recorded.

Inference: a term made at the receiver would stay coherent with a fixed filter only in the receive frame. A term made
at or before the transmitter's RF stage shifts with the signal, so it stays coherent only in the transmit frame.

## Validation (synthetic, D7U clean TX, 300-2700 Hz band-pass, 24 dB noise)
- **Planted** term (g * |y|^2, g = 400 Hz low-pass with 1 ms delay, at -11 dB):
  - coherence with |y|^2 is 0.52 / 0.76 / 0.84 / 0.77 / 0.50 in the bands 0-150 / 150-300 / 300-600 / 600-1200 / 1200-2400 Hz;
  - chance is 0.04-0.06;
  - |y|^2 at 65 taps explains 86% held out.
- **No term:** coherence is 0.016-0.022 against 0.018-0.026 chance. Every driver explains 0% or less (-1% to -9%).
  The method does not invent the term.

## Real legs, transmit frame
Coherence of |y|^2 with the residual, by band, chance in brackets:

| leg | 0-150 | 150-300 | 300-600 | 600-1200 | 1200-2400 | 2400-3400 |
|---|---|---|---|---|---|---|
| h2 A>B D7U | 0.18 (0.05) | 0.25 (0.05) | 0.32 (0.05) | 0.36 (0.04) | 0.16 (0.03) | 0.03 (0.03) |
| h3 A>B D8U | 0.21 (0.06) | 0.21 (0.04) | 0.34 (0.04) | 0.31 (0.04) | 0.18 (0.03) | 0.03 (0.03) |
| h1 A>B D6L | 0.16 (0.04) | 0.29 (0.03) | 0.28 (0.03) | 0.29 (0.03) | 0.15 (0.02) | 0.01 (0.01) |
| h6 A>B D8U pre | 0.20 (0.04) | 0.20 (0.04) | 0.34 (0.04) | 0.31 (0.04) | 0.19 (0.03) | 0.04 (0.03) |
| g2 B>A D7U | 0.12 (0.05) | 0.18 (0.03) | 0.21 (0.03) | 0.16 (0.03) | 0.04 (0.02) | 0.03 (0.02) |
| g3 B>A D8U | 0.08 (0.04) | 0.18 (0.03) | 0.22 (0.03) | 0.17 (0.03) | 0.05 (0.02) | 0.04 (0.02) |

Held-out fraction of the residual explained:

| leg | \|y\|^2 N17 | \|y\|^2 N65 | \|y\|^2 N257 | \|y\| N65 | \|y\|^2+\|y\|+\|y\|^4 N65 | Volterra ±8 |
|---|---|---|---|---|---|---|
| h2 | 0% | 31% | 30% | 31% | 31% | -131% |
| h3 | 0% | 28% | 25% | 27% | 28% | -43% |
| h1 | 0% | 26% | 33% | 28% | 34% | -6% |
| h6 | 0% | 25% | 25% | 25% | 22% | -140% |
| g2 | -1% | 7% | 2% | 8% | 6% | -456% |
| g3 | 1% | 10% | 3% | 9% | 6% | -3133% |

- Signal-to-residual before and after |y|^2 N65:
  - h2 10.4 to 12.0 dB;
  - h3 10.4 to 11.9 dB;
  - h1 11.3 to 12.7 dB;
  - h6 10.5 to 11.8 dB;
  - g2 16.1 to 16.4 dB;
  - g3 15.8 to 16.3 dB.
- N17 spans only ±1 ms. The fitted g peaks 29-30 samples late on every leg, which is 3.6-3.75 ms after the envelope
  of the fitted signal. So a filter needs at least 65 taps to reach the term.
- Fitted g (`<leg>_g_y2.csv`, |y|^2, 65 taps): its magnitude rises with frequency, about 30-35 dB from 200 Hz to 2 kHz on h2 and h3.
  Term level in-sample: -15.2 to -17.0 dB relative to the signal on A>B, and -25 dB on B>A.
- Volterra on the fitted audio fails held out on every leg, from -6% to -3133%.
- Residual location: 0-300 Hz holds 1.7-2.3% of the residual power, and above 3.4 kHz holds under 0.1%. The residual sits in 300-3400 Hz.
- Noise is 12-16 dB below the residual on A>B below 2.4 kHz. On B>A it is only 2.5-5.4 dB below, so B>A has less to find.
- y-based against x-based: the coherence of |y|^2 is higher than that of |x|^2 below 600 Hz on every leg. On h2:
  0.18 / 0.25 / 0.32 against 0.10 / 0.12 / 0.22. They are similar at 600-1200 Hz.
  Inference: the term follows the envelope after the transmit filter, so it is created after the filter.
- Controls:
  - a_fit^2 gives the same coherence as |y|^2. It is the same information at these bands.
  - The fitted audio itself, the "control:a_fit" row, sits at chance in the mid band. It is above chance at 0-150 Hz
    (0.08-0.20) and at 3.4-4 kHz on B>A (0.15-0.24), where the linear fit leaves some edge error.

## Receive frame
In the receive frame, |y|^2 explains 0% or less on every leg held out (N65 from -45% to +0.3%; `table_rxframe.txt`).
On h2 the coherence falls to 0.04-0.08 (`host_res2/env_rxframe`). With the offset sign flipped it is 0.05-0.10 (`env_cfoneg`).
Inference: the term is created before the RF frequency offset, on the transmit side (the transmitter's audio, modulator
or RF stage), not as an audio term in the receiver.

## Not valid
The "+H" rows in the tables add each driver's Hilbert pair, to allow an unknown carrier-phase rotation. They are invalid:
the least-squares solve failed (fractions near -1e15). They are not used here.

## Verdict
Partly supported. An envelope-driven term, delayed about 3.7 ms and high-pass shaped, explains 25-34% of the residual on A>B.
It explains 7-10% on B>A. It exists only in the transmit frame and follows the post-filter envelope better than the
pre-filter one. Two thirds of the A>B residual is still unexplained. Coherence of 0.3 or less in every band means no
linear function of the envelope accounts for the rest.

## Handling
- The six recordings were copied from the stores read-only and checked by sha256 against the store at copy
  (`results/copy_sha_start.txt`) and again before deletion (`results/copy_sha_end.txt`).
- The Saga copies were deleted with `/bin/rm`.
- Host ondemand-6 was cleared and deleted.
