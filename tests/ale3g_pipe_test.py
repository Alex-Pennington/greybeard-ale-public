#!/usr/bin/env python3
"""Exercise the real 3G decoder on a bounded WAV received over a pipe."""
import argparse
import json
import select
from pathlib import Path
import struct
import subprocess
import tempfile
import wave


def stream_call(decoder_path, pcm, rate):
    with subprocess.Popen([decoder_path, "--bw0-stream", str(rate)],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as decoder:
        try:
            decoder.stdin.write(pcm)
            decoder.stdin.flush()
            assert select.select([decoder.stdout], [], [], 2)[0], "no live BW0 decode before EOF"
            line = decoder.stdout.readline()
            assert line, "live BW0 decoder closed before returning a verdict"
            decoded = json.loads(line)
            decoder.stdin.close()
            assert decoder.wait(timeout=2) == 0
            assert not decoder.stdout.read(), "duplicate verdict for an overlapping window"
            return decoded
        finally:
            if decoder.poll() is None:
                decoder.kill()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("generator", type=Path)
    parser.add_argument("decoder", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="ale3g-pipe-") as directory:
        path = Path(directory) / "burst.wav"
        subprocess.run([args.generator, "BW1", "pdu=eot", "case=eom", "--out", path], check=True)
        audio = path.read_bytes()
        # A padded ancillary chunk before fmt requires a reader that cannot seek.
        chunk = b"JUNK" + struct.pack("<I", 3) + b"xyz\x00"
        audio = audio[:4] + struct.pack("<I", len(audio) + len(chunk) - 8) + audio[8:12] + chunk + audio[12:]
        path.write_bytes(audio)
        expected = subprocess.check_output([args.decoder, path], timeout=15)
        records = [json.loads(line) for line in expected.splitlines()]
        assert len(records) == 1 and records[0]["mode"] == "BW1" and records[0]["verdict"] == "pass"
        with subprocess.Popen([args.decoder, "-"], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as decoder:
            try:
                decoder.stdin.write(audio)
                decoder.stdin.flush()
                # Keep the pipe open. The declared WAV length, rather than EOF,
                # must delimit the captured burst and let the decode finish.
                assert decoder.wait(timeout=15) == 0
                assert decoder.stdout.read() == expected
            finally:
                if decoder.poll() is None:
                    decoder.kill()
        partial = subprocess.run([args.decoder, "-"], input=audio[:-400], capture_output=True, timeout=15)
        assert partial.returncode == 2 and not partial.stdout
        # The final call PDU in an asynchronous RLSU call omits TLC
        # (141B Notice 1 §C.5.2.4.2.2).
        burst = json.loads(subprocess.check_output([
            args.generator, "BW0", "pdu=call", "call_type=1", "--no-tlc", "--out", path,
        ], timeout=15))
        assert burst["symbols_n"] == 1216
        result = subprocess.run([args.decoder, "--bw0-no-tlc", "-"], input=path.read_bytes(),
                                capture_output=True, check=True, timeout=15)
        call, = [json.loads(line) for line in result.stdout.splitlines()]
        assert call["verdict"] == "pass" and call["pdu"]["pdu"] == "RLSU_Call"
        assert call["pdu"]["call_type"] == 1
        with wave.open(str(path), "rb") as wav:
            pcm = wav.readframes(wav.getnframes())
        streamed = stream_call(args.decoder, pcm, 8000)
        assert streamed["pdu"] == call["pdu"]
        assert abs(streamed["end_s"] - call["end_s"]) <= 0.01

        guarded = json.loads(subprocess.check_output([
            args.generator, "BW0", "pdu=handshake", "command=1", "--out", path,
        ], timeout=15))
        with wave.open(str(path), "rb") as wav:
            pcm = wav.readframes(wav.getnframes())
        # Six samples per fixture sample model the 48 kHz PCM pipe. The
        # decoder's normal receive filter removes the replicated images.
        pcm48 = b"".join(pcm[i:i + 2] * 6 for i in range(0, len(pcm), 2))
        reply = stream_call(args.decoder, pcm48, 48000)
        assert reply["verdict"] == "pass" and reply["pdu"]["pdu"] == "RLSU_Handshake"
        assert abs(reply["start_sample"] / 48000 - guarded["start_s"]) <= 0.002
        assert abs(reply["end_sample"] - reply["start_sample"] - 1472 * 20) <= 48
        assert abs(reply["start_s"] - guarded["start_s"]) <= 0.01
        assert abs(reply["end_s"] - guarded["start_s"] - 1472 / 2400) <= 0.01
        # One scanned channel requires ceil(1.3) scanning PDUs, then
        # the final call. Only the first scanning PDU carries TLC.
        compound = json.loads(subprocess.check_output([
            args.generator, "BW0", "pdu=call", "call_type=1", "channels=1",
            "called_member=7", "called_group=17", "--out", path,
        ], timeout=15))
        assert compound["symbols_n"] == 256 + 3 * 1216
        with wave.open(str(path), "rb") as wav:
            pcm = wav.readframes(wav.getnframes())
        result = subprocess.run([args.decoder, "--bw0-stream", "8000"], input=pcm,
                                capture_output=True, check=True, timeout=5)
        first, second, final = [json.loads(line) for line in result.stdout.splitlines()]
        for scanning in (first, second):
            assert scanning["pdu"]["pdu"] == "RLSU_Scanning_Call"
            assert scanning["pdu"]["called_address"] == 7 * 32 + 17
        assert final["pdu"]["pdu"] == "RLSU_Call" and final["pdu"]["called_member"] == 7
        assert abs(first["end_s"] - second["start_s"]) <= 0.01
        assert abs(second["end_s"] - final["start_s"]) <= 0.01
    print("3G burst over non-seekable WAV input: PASS")


if __name__ == "__main__":
    main()
