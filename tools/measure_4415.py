"""Opt-in 75L interference tests. Run with the Release build's bin directory."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import random
import re
import subprocess
import sys
import tempfile

import numpy as np
from scipy.fft import next_fast_len
from scipy.io import wavfile
from scipy.signal import hilbert
from scipy.stats import beta

sys.path.insert(0, str(Path(__file__).resolve().parent))
from m110a_check import parse

CASES = {'T4': ('--cochannel', '-6'), 'T5': ('--voice', '-25'),
         'plus6': ('--cochannel', '6'), 'control': ()}
TRIALS = {'control': 2, 'T4': 24, 'T5': 72, 'plus6': 24}
BITS = 450 * 8


def capture(bindir, case, seed):
    payload = b'DE AAM402 ' + random.Random(seed).randbytes(440)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / 'data').write_bytes(payload)
        subprocess.run([bindir / 'm110a_tx', '--mode', '75L', '--bytes', 'data',
                        '--lead', '0', '--tail', '0', 'tx.wav'], cwd=work,
                       stdout=subprocess.DEVNULL, check=True)
        rate, samples = wavfile.read(work / 'tx.wav')
        if rate != 48000 or samples.dtype != np.int16 or samples.ndim != 1:
            raise ValueError('expected 48 kHz mono PCM16')
        (samples.astype(np.float32) / 32768).tofile(work / 'tx.f32')
        subprocess.run([bindir / 'm75_ber', '--mode', '75L', '--bytes', '450',
                        '--seeds', str(seed), '--snr', '10', *CASES[case],
                        '--mix-f32', 'tx.f32', '--save', f'{seed}:mix.f32'],
                       cwd=work, check=True)
        audio = np.fromfile(work / 'mix.f32', np.float32)
        iq = hilbert(audio, next_fast_len(len(audio)))[:len(audio)]
        iq.astype('<c8').tofile(work / 'rx.cf32')
        rx = subprocess.run([bindir / 'm110a_rx', '--mode', '75L', '--format', 'cf32',
                             '--rate', '48000', '--offset', '0', 'rx.cf32'],
                            cwd=work, capture_output=True, text=True, timeout=1800)
        if rx.returncode not in (0, 1) or not re.search(
                r'm110a_rx: \d+ preamble\(s\) found, \d+ decoded with success\s*$', rx.stderr):
            raise RuntimeError(rx.stderr)
        return payload, parse(rx.stdout), rx.returncode


def check_eom(bindir):
    """Seed 127 used to pass the quality gate without a message end."""
    for case in ('T4', 'T5'):
        payload, messages, status = capture(bindir, case, 127)
        if not messages or messages[0]['eom'] or not messages[0]['bytes']:
            raise AssertionError(f'{case} did not reproduce a nonempty decode without EOM')
        msg = messages[0]
        if case == 'T5' and bytes.fromhex(msg['hex']) != payload[:89]:
            raise AssertionError('T5 did not reproduce the 89-byte prefix')
        if status != 1 or msg['success'] or 'Missing 75 bps EOM' not in msg['err']:
            raise AssertionError(f"{case} seed 127: exit={status} success={msg['success']} bytes={msg['bytes']}")


def trial(bindir, case, seed):
    payload, messages, _ = capture(bindir, case, seed)
    # One wanted preamble. Never select a decode by comparing it with truth.
    if not messages:
        print(f'{case} seed={seed} no message reported')
        return BITS, False, False
    msg = messages[0]
    got = bytes.fromhex(msg['hex'])
    if len(got) != msg['bytes']:
        raise ValueError('incomplete receiver output')
    bit_errors = sum((a ^ b).bit_count() for a, b in zip(payload, got))
    errors = bit_errors + 8 * max(0, len(payload) - len(got))
    exact = bool(msg['success'] and msg['eom'] and msg['mode'] == '75L' and got == payload)
    if not exact:
        print(f"{case} seed={seed} bytes={len(got)} eom={msg['eom']} success={msg['success']} "
              f"bit_errors={bit_errors} {msg.get('err', '')}")
    return errors, exact, bool(msg['success'] and errors)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bin', type=Path)
    parser.add_argument('case', choices=[*CASES, 'eom'])
    parser.add_argument('--jobs', type=int, default=6)
    args = parser.parse_args()
    if args.case == 'eom':
        check_eom(args.bin.resolve())
        print('PASS')
        return 0
    seeds = range(125, 125 + TRIALS[args.case])
    with ThreadPoolExecutor(args.jobs) as pool:
        rows = list(pool.map(lambda seed: trial(args.bin.resolve(), args.case, seed), seeds))
    errors = sum(row[0] for row in rows)
    exact = sum(row[1] for row in rows)
    false_ok = sum(row[2] for row in rows)
    bits = len(rows) * BITS
    lo = beta.ppf(.025, errors, bits - errors + 1) if errors else 0
    hi = beta.ppf(.975, errors + 1, bits - errors) if errors < bits else 1
    print(args.case, f'seeds={seeds[0]}:{seeds[-1]} errors={errors}/{bits} BER={errors/bits:.6g}',
          f'95% CP (independent bits)=[{lo:.6g}, {hi:.6g}]',
          f'exact={exact}/{len(rows)} false_success={false_ok}')
    print('Errors by seed:', {s: r[0] for s, r in zip(seeds, rows) if r[0]})
    passed = exact == len(rows) if args.case == 'control' else hi < 1e-4 and not false_ok
    print('PASS' if passed else 'FAIL')
    return 0 if passed else 1


if __name__ == '__main__':
    sys.exit(main())
