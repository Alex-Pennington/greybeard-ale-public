#!/usr/bin/env python3
"""Stage 7 voice checks through the real controller stand and core line API."""
import argparse
import base64
import hashlib
import json
import math
import os
import re
import socket
import subprocess
import struct
import sys
import tempfile
import time

from rt_stand import SERVICE, Stand, address
from pathlib import Path
from melpe_stream_test import run as stream_codec

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import voice_leg  # noqa: E402


def confirm(sender, message_id):
    with socket.create_connection(("127.0.0.1", sender.s["api"]), timeout=15) as conn:
        with conn.makefile("rwb") as stream:
            def ask(**request):
                stream.write(json.dumps(request).encode("ascii") + b"\n")
                stream.flush()
                reply = json.loads(stream.readline())
                if not reply.get("ok"):
                    raise AssertionError(str(reply.get("error", "key request failed")))
                return reply

            prepared = ask(cmd="key_prepare", msg_id=message_id)
            time.sleep(0.7)
            ask(cmd="key_confirm", prepare_id=prepared["prepare_id"], confirm="Y")


def check_direction(sender, receiver, clip, profile):
    sent = sender.api(cmd="send_voice", profile=profile, service=SERVICE,
                      to=address(receiver.s), clip_b64=base64.b64encode(clip).decode("ascii"))
    if not sent.get("ok"):
        raise AssertionError(str(sent.get("error", "voice submission failed")))
    message_id = sent["id"]
    sender.wait(lambda: sender.api(cmd="get", id=message_id).get("messages", [{}])[0].get("state") == "written",
                "voice written for a key", timeout=25)
    confirm(sender, message_id)
    sender.wait(lambda: sender.api(cmd="get", id=message_id).get("messages", [{}])[0].get("state") == "sent",
                "local voice send result", timeout=25)


def check_audio(receiver, clip, expected, expected_mode, profile=None):
    decoded_id = "DEC-" + hashlib.sha256(clip).hexdigest()[:12]
    request = dict(cmd="voice_audio", id=decoded_id, from_sample=0, max_samples=16000)
    receiver.wait(lambda: receiver.api(**request).get("ok"), "the far station's voice playback", timeout=35)
    pcm = bytearray()
    while len(pcm) < len(expected):
        audio = receiver.api(**request)
        if not audio.get("ok") or audio.get("rate") != 8000 or audio.get("channels") != 1:
            raise AssertionError("the far station did not return mono 8 kHz speech")
        chunk = base64.b64decode(audio["pcm"], validate=True)
        if not chunk or audio["next_sample"] != (len(pcm) + len(chunk)) // 2:
            raise AssertionError("speech chunks did not advance through the clip")
        pcm.extend(chunk)
        if audio["done"]:
            break
        request["from_sample"] = audio["next_sample"]
    if not audio["done"] or pcm != expected:
        raise AssertionError("live speech differs from direct decode of the source clip")
    transcript = Path(receiver.p("live", "modem.log")).read_text(errors="replace")
    modes = re.findall(r"rx: carrier detected, (\S+)", transcript)
    if not modes or modes[-1] != expected_mode:
        raise AssertionError(f"live receiver did not report {expected_mode}")
    if profile:
        # the station voice step's pass (tools/voice_leg.py verdict): the far core's reception names the profile's
        # burst, and its speech is the direct decode
        got = receiver.api(cmd="get", id=decoded_id)
        ok, bad = voice_leg.verdict(profile, got.get("reception") if got.get("ok") else None,
                                    voice_leg.far_speech(lambda r: receiver.api(**r), decoded_id), bytes(expected))
        if not ok:
            raise AssertionError("; ".join(bad))
        print(f"Reception {got['reception']['mode']} {profile}: the station step's verdict passes")
    print(f"Live mode {modes[-1]}, {len(pcm) // 2} samples match")



def run_kiosks(args, stand, clip, profile):
    """The station voice step's walk (e2e-roundtrip/voice.ts) both ways on the stand, each station's page behind a
    stand-in relay: voice.spec.ts's T1 voice test."""
    p = voice_leg.PROFILES[profile]
    plan = Path(stand.root) / "voice-plan.json"
    plan.write_text(json.dumps({"cases": [
        {"direction": d, "profile": profile, "name": p["name"], "mode": p["send"],
         "clip": str(Path(args.clip).resolve()), "decoded": voice_leg.decoded_id(clip)} for d in (0, 1)]}))
    out = Path(stand.root) / "roundtrip"
    env = dict(os.environ, GALE_RT_SERVICE=SERVICE, GALE_RT_VOICE_PLAN=str(plan), GALE_RT_OUT=str(out),
               GALE_RT_JSON=str(Path(stand.root) / "voice-kiosk.json"))
    for name, station in zip(("A", "B"), stand.st):
        env[f"GALE_{name}_URL"] = f"http://127.0.0.1:{station.s['web']}"
        env[f"GALE_{name}_API"] = str(station.s["api"])
        env[f"GALE_{name}_ADDR"] = address(station.s)
    for k in ("GALE_A_RELAY", "GALE_B_RELAY"):
        env.pop(k, None)
    run = subprocess.run(["node", "node_modules/@playwright/test/cli.js", "test",
                          "-c", "playwright.roundtrip.config.ts", "--grep", "T1 voice", "--output",
                          str(Path(stand.root) / "playwright")], cwd=args.kiosk, env=env, timeout=600)
    result = json.loads((out / "voice-t1.json").read_text()) if (out / "voice-t1.json").exists() else None
    for c in (result or {}).get("cases", []):
        print(f"Kiosk walk direction {c['direction'] + 1} {profile}: {'PASS' if c['ok'] else 'FAIL'}; "
              f"y to playback-ready {c['ready_ms']} ms")
    if run.returncode != 0 or not result or not result.get("ok"):
        raise AssertionError(f"the kiosk voice walk did not pass (playwright exit {run.returncode})")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--core", required=True)
    parser.add_argument("--modem-bin", required=True)
    parser.add_argument("--web-root", required=True)
    parser.add_argument("--clip", help="Codec2 700C clip for the bidirectional audio case")
    parser.add_argument("--loss", action="store_true", help="drop one complete burst per direction and check recovery")
    parser.add_argument("--kiosk", help="built kiosk source directory with Playwright dependencies")
    parser.add_argument("--decoder", help="real c2dec executable for the bidirectional case")
    parser.add_argument("--melpe-library", type=Path)
    parser.add_argument("--melpe-rate", type=int, choices=(600, 1200, 2400))
    parser.add_argument("--source", type=Path, help="a speech WAV, encoded for the profile through the station voice "
                        "step's encode path (tools/voice_leg.py encode_profile): with --decoder for Codec2 700C, "
                        "or with --melpe-rate")
    args = parser.parse_args()
    melpe = bool(args.melpe_rate)
    if melpe and not (args.melpe_library and args.melpe_library.is_file()) and \
            not (Path(__file__).resolve().parents[1] / "third_party" / "melpe" / "CMakeLists.txt").is_file():
        # MARS members side-load MELPe (Alex, 2026-12-05): no library and no source here is not installed
        print("MELPe not installed: skipped (no MELPe streaming library and no third_party/melpe)")
        return
    if melpe and (not args.melpe_library or args.clip or args.decoder):
        parser.error("provide --melpe-library with --melpe-rate, without Codec2 inputs")
    if args.source and args.clip:
        parser.error("give --source or --clip, not both")
    if args.source and not (melpe or args.decoder):
        parser.error("--source requires --decoder (Codec2 700C) or --melpe-rate")
    if args.loss and not (args.clip or args.source or melpe):
        parser.error("--loss requires a voice clip")
    if (args.clip or (args.source and not melpe)) and not args.decoder:
        parser.error("--clip requires --decoder")
    if args.decoder:
        os.environ["GALE_C2DEC"] = args.decoder
    if melpe:
        os.environ["GALE_MELPE_STREAM"] = str(args.melpe_library.resolve())
    scratch = os.environ.get("TMPDIR") or str(Path(__file__).resolve().parents[1] / ".t")
    os.makedirs(scratch, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="galevoice-", dir=scratch) as root:
        w = Path(root)
        if melpe:
            rate = args.melpe_rate
            number = (600, 1200, 2400).index(rate)
            frame, size = ((720, 7), (540, 11), (180, 7))[number]
            profile, name, header = f"melpe-{rate}", f"MELPe {rate}", 6
            expected_mode = ("600H", "1200H", "2400V")[number]
            library = args.melpe_library.resolve()
            if args.source:
                clip, used, trimmed = voice_leg.encode_profile(str(args.source), profile, str(w))
                print(voice_leg.used_words(profile, used, trimmed))
            else:
                pcm = b"".join(struct.pack("<h", round(7000 * math.sin(i * 2 * math.pi * 177 / 8000)))
                               for i in range(48 * frame))
                clip = b"MELP" + bytes((1, number)) + stream_codec(library, "encoder", rate, 73, pcm)
            args.clip = str(w / "voice.melpe")
            Path(args.clip).write_bytes(clip)

            def direct(data):
                return stream_codec(library, "decoder", rate, 3, data[header:])
        else:
            profile, name, header, size = "codec2-700c", "Codec2 700C", 7, 4
            expected_mode = "1200S"
            if args.source:
                clip, used, trimmed = voice_leg.encode_profile(str(args.source), profile, str(w))
                print(voice_leg.used_words(profile, used, trimmed))
                args.clip = str(w / "voice.c2")
                Path(args.clip).write_bytes(clip)
            else:
                clip = Path(args.clip).read_bytes() if args.clip else None

            def direct(data):
                source, output = w / "direct.c2", w / "direct.raw"
                source.write_bytes(data)
                subprocess.run([args.decoder, "700C", str(source), str(output)], check=True)
                return output.read_bytes()

        stand = Stand(args.core, args.modem_bin, args.web_root, root=root)
        try:
            if clip:
                for station in stand.st:
                    station.voice_modes = (profile,)
            stand.up()
            sender, receiver = stand.st
            if clip:
                expected = direct(clip)
                if args.kiosk:
                    run_kiosks(args, stand, clip, profile)
                    check_audio(receiver, clip, expected, expected_mode, profile)
                    check_audio(sender, clip, expected, expected_mode, profile)
                else:
                    for tx, rx in ((sender, receiver), (receiver, sender)):
                        check_direction(tx, rx, clip, profile)
                        check_audio(rx, clip, expected, expected_mode, profile)
                if args.loss:
                    frames = (len(clip) - header) // size
                    if frames < 4:
                        parser.error("--loss requires at least four complete frames")
                    dropped = clip[:header + size * (frames // 2)]
                    recovery = clip[:header + size * (frames - 1)]
                    recovery_pcm = direct(recovery)
                    for tx, rx in ((sender, receiver), (receiver, sender)):
                        marker = Path(tx.p("air", ".drop-next"))
                        marker.touch()
                        check_direction(tx, rx, dropped, profile)
                        if marker.exists():
                            raise AssertionError("the air did not consume the intentional drop")
                        check_direction(tx, rx, recovery, profile)
                        check_audio(rx, recovery, recovery_pcm, expected_mode)
                        dropped_id = "DEC-" + hashlib.sha256(dropped).hexdigest()[:12]
                        if rx.api(cmd="get", id=dropped_id).get("ok"):
                            raise AssertionError("the intentionally dropped voice clip was decoded")
                    print("Bidirectional voice loss and recovery: PASS")
                print("Bidirectional voice audio: PASS")
                return
            request = {"cmd": "send_voice", "profile": "codec2-700c",
                       "clip_b64": "", "service": SERVICE,
                       "to": address(receiver.s)}
            reply = sender.api(**request)
            if reply.get("ok") is not False or "voice profile is not offered" not in str(reply):
                raise AssertionError("core did not refuse the unconfigured voice profile")
        finally:
            stand.close()
    print("Voice profile authorization: PASS")


if __name__ == "__main__":
    main()
