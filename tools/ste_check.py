#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""The STE check (#165): the operator words of gale-web against the writing rules of ASD-STE100. Warnings only.

  python3 -I tools/ste_check.py                  every language and profile, summary; exit 0
  python3 -I tools/ste_check.py --details        also each warning, with its file and entry
  python3 -I tools/ste_check.py --lang ste       one language

What it reads: each `text` entry of lang/<lang>/<profile>/*.json, and the label and help of each key action (the
profile's own words for en; the language's, else the profile's, for another language). A {slot} counts as one
technical name. It checks:

  long          an instruction (a sentence that starts with a command verb) of more than 20 words, any other sentence of
                more than 25;
  multi         one sentence with more than one instruction;
  passive       a form of "be" and a past participle (a candidate: a person reads it);
  ing           a word that ends in -ing (a candidate: a noun or a name is allowed);
  not-approved  a word on tools/ste/not-approved.txt, with the word to use;
  semicolon     a semicolon, which STE does not use.

It never fails: the exit code is 0 whatever it finds (the owner decides when a finding stops T0). What it does not
check, because the ASD-STE100 dictionary is copyrighted and is not here: whether a word is in the dictionary, whether
a word is used in its one approved meaning and part of speech, the approved forms of a verb, and the rules for
noun clusters, paragraphs and sentence structure. tools/ste/not-approved.txt holds only the project's own list of
words the Specification is known to refuse; tools/ste/technical-names.txt holds the names kept as they are.
"""
import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
WEB = os.path.join(REPO, "apps", "gale-web")
DEFAULT_LANG = "en"
INSTRUCTION_MAX = 20
DESCRIPTION_MAX = 25
SLOT = re.compile(r"\{\w+\}")
WORD = re.compile(r"[A-Za-z][A-Za-z'-]*")
# Verbs that start an instruction in the operator words.
IMPERATIVES = frozenset("""add answer ask enter press choose type use select open set send read wait check make clear close start stop show
hide mark save move go find pick turn change fix try look do give say write tell keep leave let put hold cut copy paste
connect disconnect cancel confirm delete remove edit fill get help join list load log name note plan print queue receive
record repeat reset restore return run scan search see sign skip split store take test tune update view wake work pass
call key tap click scroll switch toggle accept allow apply assign attach build clean clean complete create drop export
import insert install lock make mount point refresh release replace review rename resend retry reply revert rotate
supply swap unlock upload verify visit watch""".split())
JOIN = re.compile(r"\b(?:and|then|or)\s+(\w+)|[,;]\s+(?:and\s+|then\s+)?(\w+)")
BE = re.compile(r"\b(?:is|are|was|were|be|been|being)\s+(?:(?:not|never|also|then|still|only|first|always|already)\s+)*([A-Za-z]+)")
IRREGULAR = frozenset("sent made done shown given taken held kept known written chosen hidden seen found built left lost heard "
                      "begun brought bought caught cut dealt drawn driven eaten fallen felt forgotten gone grown hit hurt "
                      "led let meant met paid put read run set shut sold spent split stood struck thought told understood "
                      "won worn".split())
NOT_PARTICIPLE = frozenset("need speed feed seed bleed indeed embed red bed hundred shared sacred".split())
# Words ending in -ing that are not an -ing form of a verb.
ING_OK = frozenset("string during nothing something anything everything thing things bring ping wing spring king ring evening morning "
                   "sibling ceiling darling".split())


def read_list(name):
    out = {}
    path = os.path.join(HERE, "ste", name)
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.split("#", 1)[0].strip()
            if line:
                word, _, use = line.partition(" ")
                out[word.lower()] = use.strip()
    return out


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def entries(lang, profile, web=WEB):
    """[(where, words)] of a language in a profile: its text entries and each key action's label and help."""
    out = []
    base = os.path.join(web, "lang", lang, profile)
    if not os.path.isdir(base):
        return out
    for fn in sorted(os.listdir(base)):
        d = load_json(os.path.join(base, fn))
        rel = f"lang/{lang}/{profile}/{fn}"
        for tag, w in sorted(d.get("text", {}).items()):
            out.append((f"{rel} text.{tag}", w))
        if lang != DEFAULT_LANG:
            for table, acts in sorted(d.get("keys", {}).items()):
                for a, e in sorted(acts.items()):
                    for k in ("label", "help"):
                        if k in e:
                            out.append((f"{rel} keys.{table}.{a}.{k}", e[k]))
    if lang == DEFAULT_LANG:
        sheets = os.path.join(web, "sheets", profile)
        for fn in sorted(os.listdir(sheets)):
            d = load_json(os.path.join(sheets, fn))
            for table, acts in sorted(d.get("keys", {}).items()):
                for a, e in sorted(acts.items()):
                    for k in ("label", "help"):
                        if k in e:
                            out.append((f"sheets/{profile}/{fn} keys.{table}.{a}.{k}", e[k]))
    return out


def sentences(words):
    """The sentences of an entry, each with its {slots} made one word. A full stop inside a name (1.3, e.g.) does not end one."""
    s = SLOT.sub("SLOT", words)
    parts = re.split(r"(?<=[.!?:])\s+(?=[A-Za-z\"'(\[\\])", s.strip())
    return [p.strip() for p in parts if p.strip()]


def tokens(s):
    return WORD.findall(s)


def is_instruction(sentence):
    t = tokens(sentence)
    return bool(t) and t[0].lower() in IMPERATIVES and not t[0].isupper()


def check_entry(words, names, banned):
    """[(kind, detail)] for one entry."""
    out = []
    if re.search(r"\w;\s", words):
        out.append(("semicolon", "a semicolon joins two sentences"))
    for sent in sentences(words):
        n = len(re.findall(r"[^\s]+", re.sub(r"[\[\]()]", " ", sent)))
        ins = is_instruction(sent)
        if ins and n > INSTRUCTION_MAX:
            out.append(("long", f"instruction of {n} words: {sent}"))
        elif not ins and n > DESCRIPTION_MAX:
            out.append(("long", f"sentence of {n} words: {sent}"))
        if ins:
            later = [m.group(1) or m.group(2) for m in JOIN.finditer(sent[len(tokens(sent)[0]):])]
            if any(x and x.lower() in IMPERATIVES and not x.isupper() for x in later):
                out.append(("multi", f"more than one instruction: {sent}"))
        for m in BE.finditer(sent):
            w = m.group(1).lower()
            if w in NOT_PARTICIPLE:
                continue
            if w in IRREGULAR or (w.endswith("ed") and len(w) > 4):
                out.append(("passive", f"{m.group(0)}: {sent}"))
                break
        for w in tokens(sent):
            lw = w.lower()
            if w.isupper() or lw in names:
                continue
            if lw.endswith("ing") and len(lw) > 4 and lw not in ING_OK:
                out.append(("ing", f"{w}: {sent}"))
            if lw in banned:
                out.append(("not-approved", f"{w}, use {banned[lw] or 'another word'}: {sent}"))
    return out


def run(langs, details, web=WEB, out=print):
    names = read_list("technical-names.txt")
    banned = read_list("not-approved.txt")
    profiles = sorted(d for d in os.listdir(os.path.join(web, "sheets")))
    total = {}
    for lang in langs:
        for p in profiles:
            es = entries(lang, p, web)
            if not es:
                out(f"ste check {lang}/{p}: no words (the screens draw {DEFAULT_LANG})")
                continue
            kinds = {}
            vocab = set()
            lines = []
            for where, words in es:
                for w in tokens(SLOT.sub(" ", words)):
                    if not w.isupper() and w.lower() not in names:
                        vocab.add(w.lower())
                for kind, detail in check_entry(words, names, banned):
                    kinds[kind] = kinds.get(kind, 0) + 1
                    lines.append(f"  {kind:12} {where}: {detail}")
            total[(lang, p)] = sum(kinds.values())
            ks = ", ".join(f"{k} {kinds[k]}" for k in sorted(kinds)) or "none"
            out(f"ste check {lang}/{p}: {len(es)} entries, {len(vocab)} distinct words outside the names list (not checked against the dictionary); warnings {sum(kinds.values())}: {ks}")
            if details:
                for ln in lines:
                    out(ln)
    return total


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--lang", action="append", help="a language (default: every shipped one)")
    ap.add_argument("--details", action="store_true")
    ap.add_argument("--web", default=WEB)
    a = ap.parse_args(argv)
    langs = a.lang or sorted(d for d in os.listdir(os.path.join(a.web, "lang")))
    run(langs, a.details, a.web)
    print("ste check: warnings only, exit 0 (the ASD-STE100 dictionary is not here: dictionary membership, one meaning per word and verb forms are not checked)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
