#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""The operator's words for a sheet entry, as gale-web's t() draws them, for a harness that reads a kiosk's screen.

  from gale_sheet import words
  words("bbs-field.machine_mode")                  # the default profile's words
  words("bbs-acts.mm-refused", profile="classic")  # one profile's words
  words("some.tag", {"call": "QQ9AAA"})            # {slots} filled in

The profile is the one a kiosk draws until the core's screen-profile row names one: DEFAULT_PROFILE in
apps/gale-web/src/sheet.ts, read from that file, never copied here. The entry is the `text` table of
apps/gale-web/sheets/<profile>/*.json; fill() is sheet.ts's: a {slot} the slots name is filled in, any other
{word} stays as it is.
"""
import glob
import json
import os
import re

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(REPO, "apps", "gale-web")
DEFAULT_RE = re.compile(r"^export const DEFAULT_PROFILE: Profile = '(\w+)';$", re.M)
_TEXT = {}


def default_profile(web=WEB):
    """DEFAULT_PROFILE from <web>/src/sheet.ts; raises when the line is not there."""
    with open(os.path.join(web, "src", "sheet.ts"), encoding="utf-8") as f:
        m = DEFAULT_RE.search(f.read())
    if not m:
        raise ValueError(f"no DEFAULT_PROFILE line in {os.path.join(web, 'src', 'sheet.ts')}")
    return m.group(1)


def text_table(profile, web=WEB):
    """Every `text` entry of sheets/<profile>/*.json, one table (the sheet's files hold disjoint tags)."""
    key = (web, profile)
    if key not in _TEXT:
        files = sorted(glob.glob(os.path.join(web, "sheets", profile, "*.json")))
        if not files:
            raise ValueError(f"no sheet files for profile {profile!r} under {os.path.join(web, 'sheets')}")
        table = {}
        for path in files:
            with open(path, encoding="utf-8") as f:
                table.update(json.load(f).get("text", {}))
        _TEXT[key] = table
    return _TEXT[key]


def fill(s, slots=None):
    """sheet.ts fill(): each {slot} the slots name is put in; a {word} they do not name stays."""
    if not slots:
        return s
    return re.sub(r"\{(\w+)\}", lambda m: str(slots[m.group(1)]) if m.group(1) in slots else m.group(0), s)


def words(tag, slots=None, profile=None, web=WEB):
    """The words of text entry `tag` in `profile` (default: the kiosk's DEFAULT_PROFILE), slots filled in."""
    p = profile or default_profile(web)
    table = text_table(p, web)
    if tag not in table:
        raise KeyError(f"sheet {p}: no text '{tag}'")
    return fill(table[tag], slots)
