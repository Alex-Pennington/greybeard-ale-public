"""Appendix D Long regressions for #243, #244 and #250, using generated signals only."""
import random
import re
import subprocess
import sys
import tempfile
import wave
from pathlib import Path


def decode(record):
    fields = dict(line.split(b'=', 1) for line in record.splitlines() if b'=' in line)
    data = re.sub(rb'\\x([0-9a-fA-F]{2})', lambda m: bytes([int(m[1], 16)]), fields[b'text'])
    return data, fields[b'eom']


def check(tx, chan, rx, case, work):
    stream = case in ("stream", "resume")
    wid, snr, seed = (2, 5, 6140) if stream else (3, 7, 102)
    if case == "resume":
        wid, snr, seed = 1, 3, 20102
    sweep = case in ('sweep', 'turn')
    if sweep:
        wid, snr, seed = 10, 24, 8501 if case == 'sweep' else 8502
    source, faded = work / 'source.wav', work / 'poor.wav'
    command = [tx, '--wid', str(wid), '--interleaver', 'long', '--superframes', '20',
               '--rate', '9600', '-o', source]
    if stream:
        parts = [random.Random(243000000 + seed * 2 + i).randbytes(200) for i in range(2)]
        audio = []
        for part in parts:
            subprocess.run(command + ['--no-eom', '--lead', '0', '--tail', '0'],
                           input=part, check=True)
            with wave.open(str(source)) as wav:
                audio.append(wav.readframes(wav.getnframes()))
        with wave.open(str(source), 'wb') as wav:
            wav.setparams((1, 2, 9600, 0, 'NONE', 'NONE'))
            wav.writeframes(bytes(19200) + bytes(3840).join(audio) + bytes(19200 * 20))
        expected = [(part + bytes(184), b'0') for part in parts]
    else:
        payload = random.Random(seed if sweep else 10402).randbytes(45000)
        subprocess.run(command + ['--lead', '1', '--tail', '1'], input=payload, check=True)
        expected = [(payload, b'1')]
    channel = ['--preset', 'poor']
    if sweep:
        # With one second of lead, 64.5 Hz turns two seconds into the 4.8 s preamble.
        start = 64.5 if case == 'turn' else 0
        channel = ['--preset', 'awgn', '--sweep', f'75:3.5:{start}']
    subprocess.run([chan, *channel, '--snr', str(snr), '--seed', str(seed),
                    source, faded], check=True)
    if stream:
        with faded.open('rb') as feed:
            records = re.split(rb'(?m)^message=\d+\n',
                               subprocess.check_output([rx, '--stream'], stdin=feed))[1:]
    else:
        records = [subprocess.check_output([rx, str(faded)])]
    actual = [decode(record) for record in records]
    print('Received bytes and EOM', [(len(data), marker) for data, marker in actual])
    if actual != expected:
        raise SystemExit('Long payload, record count or EOM mismatch')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as directory:
        check(*sys.argv[1:], Path(directory))
        if sys.argv[-1] == "stream":
            check(*sys.argv[1:4], "resume", Path(directory))
