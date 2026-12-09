#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""The operator's words for a sheet entry, as gale-web's t() draws them, for a harness that reads a kiosk's screen.

  from gale_sheet import words
  words("bbs-field.machine_mode")                  # the default profile's words, in the default language
  words("bbs-acts.mm-refused", profile="classic")  # one profile's words
  words("some.tag", {"call": "QQ9AAA"})            # {slots} filled in
  words("some.tag", lang="zz")                     # one language's words; an entry it lacks is the default's
  match("ale.call-head", "ALE call to QQ9AAA")     # {'to': 'QQ9AAA'}: the slots, read in any profile's words

The profile and the language are the ones a kiosk draws until the core's screen-profile row names them:
DEFAULT_PROFILE and DEFAULT_LANG in apps/gale-web/src/sheet.ts, read from that file, never copied here. The
entry is the `text` table of apps/gale-web/lang/<lang>/<profile>/*.json (#166); the profile's own sheets,
apps/gale-web/sheets/<profile>/, hold keys, layout and look, not words. fill() is sheet.ts's: a {slot} the
slots name is filled in, any other {word} stays as it is. A language that lacks an entry reads the default
language's, as sheet.ts does, and a language that does not word a profile is the default's throughout. The
test language (apps/gale-web/tests/test-lang, made by tests/make_test_lang.py) is found where the shipped
languages are not, and is never one of languages().

A harness that reads a screen and does not know the kiosk's profile reads an entry in every profile's words:
match() and words_all(). The tree is WEB, read when a function is called, so a test may point it elsewhere.
"""
import glob
import json
import os
import re

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(REPO, "apps", "gale-web")
DEFAULT_RE = re.compile(r"^export const DEFAULT_PROFILE: Profile = '(\w+)';$", re.M)
DEFAULT_LANG_RE = re.compile(r"^export const DEFAULT_LANG = '(\w+)';$", re.M)
SLOT_RE = re.compile(r"\{(\w+)\}")
_TEXT = {}


def _web(web):
    return WEB if web is None else web


def default_profile(web=None):
    """DEFAULT_PROFILE from <web>/src/sheet.ts; raises when the line is not there."""
    web = _web(web)
    with open(os.path.join(web, "src", "sheet.ts"), encoding="utf-8") as f:
        m = DEFAULT_RE.search(f.read())
    if not m:
        raise ValueError(f"no DEFAULT_PROFILE line in {os.path.join(web, 'src', 'sheet.ts')}")
    return m.group(1)


def default_lang(web=None):
    """DEFAULT_LANG from <web>/src/sheet.ts; raises when the line is not there."""
    web = _web(web)
    with open(os.path.join(web, "src", "sheet.ts"), encoding="utf-8") as f:
        m = DEFAULT_LANG_RE.search(f.read())
    if not m:
        raise ValueError(f"no DEFAULT_LANG line in {os.path.join(web, 'src', 'sheet.ts')}")
    return m.group(1)


def profiles(web=None):
    """Every profile with sheets: the directories under <web>/sheets, sorted."""
    root = os.path.join(_web(web), "sheets")
    return sorted(d for d in os.listdir(root) if os.path.isdir(os.path.join(root, d)))


def languages(web=None):
    """Every shipped language: the directories under <web>/lang, sorted (the test language is not one)."""
    root = os.path.join(_web(web), "lang")
    return sorted(d for d in os.listdir(root) if os.path.isdir(os.path.join(root, d)))


def _lang_dir(lang, profile, web):
    """The directory of a language's files for a profile: the shipped one, else the test language's; None if neither."""
    for base in ("lang", os.path.join("tests", "test-lang")):
        d = os.path.join(web, base, lang, profile)
        if os.path.isdir(d):
            return d
    return None


def _own_table(lang, profile, web):
    """The `text` entries a language's own files hold for a profile; {} when it does not word the profile."""
    d = _lang_dir(lang, profile, web)
    table = {}
    for path in sorted(glob.glob(os.path.join(d, "*.json"))) if d else []:
        with open(path, encoding="utf-8") as f:
            table.update(json.load(f).get("text", {}))
    return table


def text_table(profile, lang=None, web=None):
    """Every `text` entry of lang/<lang>/<profile>/*.json, one table (the files hold disjoint tags), the default
    language's under it: an entry the language lacks is the default's, as sheet.ts reads it."""
    web = _web(web)
    lang = lang or default_lang(web)
    key = (web, profile, lang)
    if key not in _TEXT:
        base_lang = default_lang(web)
        table = _own_table(base_lang, profile, web)
        if not table:
            raise ValueError(f"no word files for profile {profile!r} under {os.path.join(web, 'lang', base_lang)}")
        if lang != base_lang:
            if _lang_dir(lang, profile, web) is None and not any(_lang_dir(lang, p, web) for p in profiles(web)):
                raise ValueError(f"no language {lang!r} under {os.path.join(web, 'lang')}")
            table = {**table, **_own_table(lang, profile, web)}
        _TEXT[key] = table
    return _TEXT[key]


def fill(s, slots=None):
    """sheet.ts fill(): each {slot} the slots name is put in; a {word} they do not name stays."""
    if not slots:
        return s
    return SLOT_RE.sub(lambda m: str(slots[m.group(1)]) if m.group(1) in slots else m.group(0), s)


def words(tag, slots=None, profile=None, web=None, lang=None):
    """The words of text entry `tag` in `profile` (default: the kiosk's DEFAULT_PROFILE) and `lang` (default:
    DEFAULT_LANG), slots filled in."""
    p = profile or default_profile(web)
    table = text_table(p, lang, web)
    if tag not in table:
        raise KeyError(f"sheet {p}: no text '{tag}'")
    return fill(table[tag], slots)


def words_all(tag, slots=None, web=None, lang=None):
    """The words of entry `tag` in each profile that has it, slots filled in: a sorted list, one per wording."""
    out = {words(tag, slots, profile=p, web=web, lang=lang) for p in profiles(web) if tag in text_table(p, lang, web)}
    if not out:
        raise KeyError(f"no profile has text '{tag}'")
    return sorted(out)


def regex(tag, profile, slots=None, web=None, lang=None):
    """The words of entry `tag` in `profile` as a regular expression's source, not anchored. A slot named in `slots`
    is its value there: a str is a regex source, put in as it is (it may hold groups of its own); a callable is
    called with the profile and gives one. A slot not named is a named group of its own, (?P<slot>.*?), and the same
    slot again in the words is the same text."""
    table = text_table(profile, lang, web)
    if tag not in table:
        raise KeyError(f"sheet {profile}: no text '{tag}'")
    slots = slots or {}
    out, seen, at = [], set(), 0
    s = table[tag]
    for m in SLOT_RE.finditer(s):
        out.append(re.escape(s[at:m.start()]))
        name = m.group(1)
        if name in slots:
            v = slots[name]
            out.append("(?:%s)" % (v(profile) if callable(v) else v))
        elif name in seen:
            out.append("(?P=%s)" % name)
        else:
            seen.add(name)
            out.append("(?P<%s>.*?)" % name)
        at = m.end()
    out.append(re.escape(s[at:]))
    return "".join(out)


def match(tag, text, slots=None, web=None, full=True, search=False, lang=None):
    """The slots of entry `tag` read from `text`, in the first profile whose words it is: a dict of each named
    group, or None when it is no profile's words for the entry. full: the whole text; search: anywhere in it
    (else from its start). `slots` as regex() takes them."""
    if text is None:
        return None
    for p in profiles(web):
        if tag not in text_table(p, lang, web):
            continue
        rx = re.compile(regex(tag, p, slots, web, lang), re.S)
        m = rx.search(text) if search else rx.fullmatch(text) if full else rx.match(text)
        if m:
            got = m.groupdict()
            got["_profile"] = p
            return got
    return None


def matches_any(tags, text, web=None, **kw):
    """(tag, slots) of the first of `tags` whose words `text` is (match), or (None, None)."""
    for tag in tags:
        got = match(tag, text, web=web, **kw)
        if got is not None:
            return tag, got
    return None, None
