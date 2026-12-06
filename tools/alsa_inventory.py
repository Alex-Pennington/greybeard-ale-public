#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read ALSA PCM capabilities without opening audio devices."""

import json
import os
import re


def audio_inventory(proc="/proc"):
    """Read local PCM capabilities without opening a sound device."""
    asound = os.path.join(proc, "asound")
    try:
        entries = os.listdir(asound)
    except FileNotFoundError:
        return []

    endpoints = {}
    for entry in entries:
        if not re.fullmatch(r"card[0-9]+", entry):
            continue
        directory = os.path.join(asound, entry)
        try:
            with open(os.path.join(directory, "id"), encoding="ascii", errors="replace") as ident:
                card = ident.read().strip()
        except FileNotFoundError:
            continue
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,31}", card):
            continue
        if os.path.realpath(os.path.join(asound, card)) != directory:
            continue
        try:
            streams = os.listdir(directory)
        except FileNotFoundError:
            continue
        for stream in streams:
            match = re.fullmatch(r"pcm([0-9]+)([cp])", stream)
            if not match or not os.path.isdir(os.path.join(directory, stream)):
                continue
            device = int(match[1])
            endpoint = endpoints.setdefault((card, device), {
                "card": card, "device": device, "capture": False, "playback": False,
            })
            endpoint["capture" if match[2] == "c" else "playback"] = True
    return [endpoints[key] for key in sorted(endpoints)]


if __name__ == "__main__":
    print(json.dumps({"audio": audio_inventory()}))
