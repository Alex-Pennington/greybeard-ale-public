#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""UI audit 5: editable versus read-only.

Lists every row in the operator interface (apps/gale-web/src) that looks like a setting and cannot be changed
on that screen, how the screen signals that, where the value IS changed (another screen, a core step, a
station file, or nowhere) and the standard basis for it being read-only, each with file:line citations. Reads
source only: it runs nothing, opens no socket, and writes only under --out.

  python3 -I tools/ui_audit/editable.py                  write docs/ui-review/editable.md and .json
  python3 -I tools/ui_audit/editable.py --check          exit 1 if those files differ from a fresh run
  python3 -I tools/ui_audit/editable.py --out DIR         write somewhere else
  python3 -I tools/ui_audit/editable.py --core-ref SHA    the phoenix_nest_mars commit whose appliance-core is
                                                          read, with git show (default: the core_ref the
                                                          committed editable.json records; tools/ui_audit/coreref.py)
  python3 -I tools/ui_audit/editable.py --core-repo DIR   the phoenix_nest_mars repository (default
                                                          ~/phoenix_nest_mars); --no-core or no repository: the
                                                          core facts say NOT DETERMINABLE
  python3 -I tools/ui_audit/editable.py --verify-standards DIR
                                                          check every STANDARDS quote against the PDF page it
                                                          cites (needs pdftotext and the library, e.g.
                                                          ~/msc-handoff/standards); prints, writes nothing

The screen style sheet (apps/gale-web/sheets/<profile>/*.json) is read once per profile where the code reads
it (tools/ui_audit/sheet.py): each t() call is read as the words it draws, at its file:line, so a row whose
label moved into the sheet is found as it was. Code not yet converted is read as written. A locked box's tag
kind comes from src/testid.gen.ts (TESTID_SITES); readOnly and disabled are still read from the source,
because a sheet holds no behaviour.

Same source in, same bytes out: no clock, no absolute path and no file-system ordering is written. Python 3
standard library only.

The rules live in this file. RULES says what counts as a row that looks like a setting. SIGNAL_RULES says how a
screen tells the operator "not here". WHERE says where each row IS changed, and STANDARDS what a standard says
about it. Every WHERE anchor is searched again in the source on each run; one that no longer matches is
reported as lost, never carried forward. A row no WHERE rule names is listed as UNMAPPED, so a UI change that
adds a row shows up.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from untag import untag  # noqa: E402  (the shared normalisation: matching ignores data-testid)
import coreref  # noqa: E402  (the core, pinned to one commit and read with git show)
import sheet as sheetmod  # noqa: E402  (the screen style sheet, put back where the code reads it)

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
UI = "apps/gale-web/src"
S = UI + "/screens/"
DEFAULT_OUT = os.path.join(REPO, "docs", "ui-review")

# ----------------------------------------------------------------------------------------------------------
# Detection rules
# ----------------------------------------------------------------------------------------------------------
RULES = [
    ("TH_TD", "a table row <th>Label</th><td>value</td>",
     "label and value side by side is the shape of a setting; live readings share it, so the label is judged below"),
    ("ROW_CALL", "a helper call row('Label', ...) that builds a table row (HEALTH)", "the same shape, built by a helper"),
    ("COLON", "JSX text 'Label: <b>value</b>' or 'Label: {value}' on one line", "a label, a colon and a value"),
    ("FIELD_FIXED", "an entry of BBS-SETUP's field list with kind 'fixed'",
     "a row in the same table as editable rows, shown but refused"),
    ("INPUT_LOCKED", "an <input>/<select> with readOnly= or disabled= that is not just 'a question is open'",
     "a form control drawn and not changeable"),
    ("SETTINGS_BOX", "a row of SETTINGS' 'What this box runs with' table (settingRows in parity/Settings.tsx)",
     "named like a setting, drawn like one, never editable on that screen"),
    ("INERT_CONTROL", "text drawn like a button with nothing behind it ([ Call ], [ Answer ] [ Decline ])",
     "a control look-alike with no action"),
]

# The label names something configured: it is judged a setting. A label of a live reading is judged a reading.
SETTING_LABEL_RE = re.compile(
    r"\b(call|mode|route|cap|store|socket|file|folder|queue|service|key|cipher|ptt|channel|schedule|address|"
    r"favourite|silence|answer|training|practice traffic|antenna|port|path|limit|stale|read every|label|designator|machine|accept|"
    r"acknowledge|duplicates|sync|server|database|log|recordings|rate|duty|incoming)\b", re.I)
READING_LABEL_RE = re.compile(
    r"^(clock|wwv|gps|health( check)?|engine( \(decoder\))?|scanner( log)?|radio|last hour|window|its channels|hold|order|note|"
    r"since|visits|decoder|state|time|plan|the core says|sample messages|keys now|last turnover|last done|needs action|"
    r"format errors|stream|result|roster|missing|channel|called|direction|page|title|kind|date-time group)$", re.I)

# Sites whose label's words read like a setting but whose value is a live reading: (path suffix, label).
# CALLS' INCOMING line is the incoming call the scanner heard now (caller, called, channel, signal and
# age, Calls.tsx tt('calls-incoming')); "incoming" in SETTING_LABEL_RE is there for SETTINGS' Incoming row.
READING_SITES = [
    ("screens/radio/Calls.tsx", "INCOMING"),
]

# How a screen says "you cannot change this here", strongest first.
SIGNAL_RULES = [
    ("row text", re.compile(r"not served by the core|pinned by the core|set, not shown|shown, not (set|typed|asked)|read only", re.I),
     "the row's own words say it"),
    ("caption", re.compile(r"<caption>[^<]*(shown, not|read only)", re.I), "the table's caption says it"),
    ("adjacent note", re.compile(r"read[ -]only|nothing (here )?(can be )?(change|is typed)|nothing is typed|cannot change|can't be changed|shown, not", re.I),
     "a sentence within three lines of the table says it"),
    ("colour only", re.compile(r"css\.dim"), "the row is drawn dim, with no words"),
]
WEAK_SIGNALS = ("none", "colour only", "attribute only", "conditional text")
POINTER_RE = re.compile(r"\b(change|set|turn|edit)[^.<>{}]*\b(on|in|with|at)\s+(SETTINGS|KEYS|STEPS|CHANNELS|BOOK|SCHEDULE|STATION|appliance\.conf)\b", re.I)

SCAN_DIRS = ["screens", "frame", "confirm"]
SCAN_EXTRA = ["App.tsx"]
SEV_ORDER = {"high": 0, "medium": 1, "low": 2, "info": 3}


# ----------------------------------------------------------------------------------------------------------
# Standards (read from the library on saga with pdftotext; --verify-standards checks each quote again).
# path is under the library root; pdf is the 1-based PDF page; printed is the page number printed on it.
# ----------------------------------------------------------------------------------------------------------
STANDARDS = {
    # The AM 6 set first, ahead of the generic ACPs. library 'munin' = read in place on
    # munin ~/claude/references (not re-verifiable by --verify-standards). Marked FOUO ones are cited by locator only (title, annex,
    # section and page) after the public source for the point, with no text quoted, and carry no frequency or call sign.
    "AM6-ADDR": dict(
        doc="AM 6 Net Plan (final, 4 Jan 2021)", library="munin", path="AM 6 Net Plan final 4 Jan 2021.pdf",
        section="2.1.4 Automatic Link Establishment (ALE) in the HF WAN", pdf=6, printed="2",
        quote="unique ALE addresses assigned to their role"),
    "AM6-CALL": dict(
        doc="AM 6 Net Plan (final, 4 Jan 2021)", library="munin", path="AM 6 Net Plan final 4 Jan 2021.pdf",
        section="4.1.1 Assigned Call Signs", pdf=10, printed="6",
        quote="call sign by the Chief Army MARS"),
    "AM6-TRUNK": dict(
        doc="AM 6 Net Plan (final, 4 Jan 2021)", library="munin", path="AM 6 Net Plan final 4 Jan 2021.pdf",
        section="4.2.3 ALE Trunk Frequencies and Configuration (with its Figure 6, ALE System Configuration)", pdf=11, printed="7",
        quote="Stations only scan the frequency trunk associated with their area"),
    "AM6-ALEREQ": dict(
        doc="AM 6 Net Plan (final, 4 Jan 2021); Annex C Technical Standards for MARS Stations (Dec 2017) C.4, p.C-2", library="munin",
        path="AM 6 Net Plan final 4 Jan 2021.pdf",
        section="3.1.6 Requirements for ALE Stations", pdf=8, printed="4",
        quote="all assigned ALE Trunk frequencies"),
    "AM6-ANNEXG": dict(
        doc="AM 6 Annex G, MARS Global Address Book JM 2-203 (11 Feb 2020; distribution statement D, entries not reproduced here)", library="munin",
        path="AM 6 Net Plan Annex G MARS Global Address Book 11 FEB 2020.pdf",
        section="the address table: columns RI, ALE address, call sign", pdf=1, printed="1", quote=""),
    "AM6-SERIAL": dict(
        doc="AM 6 Net Plan Annex J, Message Procedures (Mar 2016; FOUO, locator only: the public basis is ACP 127(G) para 129)", library="munin",
        path="AM 6 FOUO Net Plan Annex J Message  Procedures MAR2016.pdf",
        section="J.1.5 Multiple Page Messages", pdf=5, printed="J-4",
        quote=""),
    "NTIA-ADDR": dict(
        doc="NTIA HF ALE Radio Application Handbook", path="n2ckh-library/NTIA_HIGH_FREQUENCY_ALE_RADIO_APPLICATION_HANDBOOK.pdf",
        section="6.2.2 Network Implementation, 'Station and network addresses'", pdf=120, printed="117",
        quote="The network manager must establish and maintain the individual and net addresses of the network."),
    "NTIA-FREQ": dict(
        doc="NTIA HF ALE Radio Application Handbook", path="n2ckh-library/NTIA_HIGH_FREQUENCY_ALE_RADIO_APPLICATION_HANDBOOK.pdf",
        section="6.2.2 Network Implementation, 'Frequency sets and frequency assignments'", pdf=119, printed="116",
        quote="The network manager must establish and maintain the frequency sets and frequency assignments necessary for network operation."),
    "NTIA-PARAM": dict(
        doc="NTIA HF ALE Radio Application Handbook", path="n2ckh-library/NTIA_HIGH_FREQUENCY_ALE_RADIO_APPLICATION_HANDBOOK.pdf",
        section="6.2.2 Network Implementation, items 3 and 5 (configuration and operational parameters)", pdf=124, printed="121",
        quote="slot wait time, maximum slot used, net wait time, maximum wait before ACK, scan minimum dwell"),
    "ACP121-CALL": dict(
        doc="ACP 121(I) General Communications Instructions", path="acp/ACP 121 (I) General Communications Instructions.pdf",
        section="Chapter 5 Section IV, para 551 (assignments and requests)", pdf=77, printed="5-9",
        quote="Call signs and address groups are assigned by national, service or command authorities"),
    "ACP127-SERIAL": dict(
        doc="ACP 127(G) Tape Relay Procedures", path="acp/ACP 127 (G) Tape Relay Procedures.pdf",
        section="para 129 Station serial number", pdf=16, printed="1-4",
        quote="A message reference number assigned within a communication/signal center"),
    "ACP127-RI": dict(
        doc="ACP 127(G) Tape Relay Procedures", path="acp/ACP 127 (G) Tape Relay Procedures.pdf",
        section="para 123 Routing indicator", pdf=15, printed="1-4",
        quote="A group of letters assigned to identify a station within a tape relay network"),
    "ACP127-DTG": dict(
        doc="ACP 127(G) Tape Relay Procedures", path="acp/ACP 127 (G) Tape Relay Procedures.pdf",
        section="para 113 Date-time-group (DTG)", pdf=14, printed="1-3",
        quote="the date and time when the message was handed into a communications facility for transmission"),
    "141B-C526": dict(
        doc="MIL-STD-188-141B", path="MIL-STD-188-141B.pdf",
        section="Appendix C, C.5.2.6.3 Acquisition of operating data (3G-ALE)", pdf=354, printed="349",
        quote="the network management protocol of Appendix D should be used to transfer the following network operating data to the entering station"),
    "NISP-5066": dict(
        doc="NISP Baseline 16 catalogue (5 Sep 2024)", path="acp/NISP_Baseline_16_Catalogue_5SEP2024_enclosure_only.pdf",
        section="STD-00944 AComP-5066 Ed A Ver 2 (STANAG 5066 Ed 4), listed as mandatory", pdf=262, printed="",
        quote="STANAG 5066 Ed 4"),
    "NISP-ACP127": dict(
        doc="NISP Baseline 16 catalogue (5 Sep 2024)", path="acp/NISP_Baseline_16_Catalogue_5SEP2024_enclosure_only.pdf",
        section="STD-00022 CCEB ACP 127(G), mandatory in the message-based access services profile", pdf=185, printed="",
        quote="Communications Instructions Tape Relay Procedures"),
}

# Predecessor-software context (UserManual.pdf, the Message Machine manual, GRSS 2020). Never a basis.
PREDECESSOR = {
    "Allow remote sync": "the manual lists 'Allow Remote Sync' as a machine-mode setting (UserManual.pdf p.14); messagemachine.ini has AllowRemoteSync=false (line 72)",
    "Machine call": "the manual's machine-mode commands go to a call written '<CALL>-CM' (UserManual.pdf p.14)",
    "Machine call sign": "the manual's machine-mode commands go to a call written '<CALL>-CM' (UserManual.pdf p.14)",
    "Machine mode": "the manual has a 'Machine Mode' section (UserManual.pdf p.13)",
}

# ----------------------------------------------------------------------------------------------------------
# Where a row IS changed. kind: other-screen | same-screen | core-step | station-file | not-at-all.
# std: STANDARDS ids; std_effect: 'fixed' (the standard makes it fixed or manager-set), 'context' (the standard
# governs the topic but does not say who sets it), or 'none' ("none found").
# ----------------------------------------------------------------------------------------------------------
# SETTINGS' 'What this box runs with' rows -> the core's locked table key (settings.cpp). 'stated': the row's
# own source says so; 'inference': the match is this audit's reading.
LOCKED_MAP = {
    "Own address file": ("own-address", "stated", ["AM6-ADDR", "AM6-ANNEXG", "NTIA-ADDR"], "context"),
    "Own addresses": ("own-address", "stated", ["AM6-ADDR", "AM6-ANNEXG", "NTIA-ADDR", "ACP121-CALL"], "fixed"),
    "Favourites file": ("favourites", "stated", [], "none"),
    "Scanner socket": ("link-socket", "stated", [], "none"),
    "Send route": ("tx-cmd", "inference", [], "none"),
    "Send queue folder": ("outbox", "inference", [], "none"),
    "Word log": ("words", "stated", [], "none"),
    "WWV clock": ("wwv-dir", "stated", [], "none"),
    "GPS": ("gps-status", "stated", [], "none"),
    "LQA database": ("lqa-db", "stated", [], "none"),
    "Health": ("health-file", "stated", [], "none"),
    "Engine status": ("engine-status", "stated", [], "none"),
    "Scanner log": ("scan-log", "stated", [], "none"),
    "Radio state": ("radio-file", "stated", [], "none"),
    "Scan plan": ("scan-plan", "stated", ["AM6-TRUNK", "AM6-ALEREQ", "NTIA-FREQ"], "fixed"),
    "Scan plan labels": ("scan-plan", "inference", ["AM6-TRUNK", "NTIA-FREQ"], "context"),
    "Recordings folder": ("captures", "stated", [], "none"),
    "Data store": ("store-root", "stated", [], "none"),
}

WHERE = [
    dict(screen="SETTINGS", label=r"^Station call$", kind="same-screen",
         where="the 'Station call' row of the settings table higher on this screen (Enter, one typed question) sets it; STATION (i) does the same",
         anchors=[(S + "parity/Settings.tsx", r"key: 'station', label: 'Station call'"), (S + "Station.tsx", r"label: 'Change', help: \"Change the picked setting: the call"), ("core:src/settings.h", r"Only host plumbing")],
         std=["AM6-CALL", "ACP121-CALL"], std_effect="fixed",
         purpose="shows the call this box answers to beside the other facts of what this box runs with",
         suggestion="the same label appears twice on SETTINGS, once editable (settings table) and once under 'Read only: they come with the unit': the second is a copy, not a different setting; the read-only note is wrong for this row"),
    dict(screen="SETTINGS", label=r"^(Radio silence \(EMCON\)|ALE answers)$", kind="same-screen",
         where="e turns radio silence on or off; a turns ALE answers on or off (this screen's keys, each asks first)",
         anchors=[(S + "parity/Settings.tsx", r"key: 'e', label: emconOn"), (S + "parity/Settings.tsx", r"key: 'a', label: aleOn")],
         std=[], std_effect="none",
         purpose="shows the state of a switch next to the key that flips it", suggestion=""),
    dict(screen="SETTINGS", label=r"^(Incoming|Message core|Read every|Stale after|Airtime cap|Favourites)$", kind="not-at-all",
         where="not changeable anywhere: Incoming is the core's fixed rule (a call to our own address in the last 60 s); Message core is a fixed sentence; Read every is gale-web's own constants (frame/polls.ts); Stale after is station_health's limits; Airtime cap is status.cap, with no row in the operator settings table; Favourites is a count of starred stations",
         anchors=[(S + "parity/Settings.tsx", r"key: 'poll', label: 'Read every'"), (UI + "/frame/polls.ts", r"STATUS_POLL_MS"), (S + "parity/Settings.tsx", r"function staleRow"), (S + "parity/Settings.tsx", r"label: 'Airtime cap'")],
         std=[], std_effect="none",
         purpose="documentation rows: they state a rule or a rate so a tester can check the screen against the design; no operator decision hangs on them",
         suggestion="candidates to move to the guide page or Details; remove only after the guide page carries the same sentence"),
    dict(screen="STATION", label=r"^Call$", kind="same-screen",
         where="the Station call row of the SETTINGS table on this screen (Enter) sets it; the Call row at the top is its read-only copy",
         anchors=[(S + "Station.tsx", r"<tr><th>Call</th>"), (S + "Station.tsx", r"label: 'Change'")],
         std=["AM6-CALL", "ACP121-CALL"], std_effect="fixed",
         purpose="the call and fingerprint to read to a keymaster by voice (Station.tsx header comment)", suggestion=""),
    dict(screen="STATION", label=r"calls?$", kind="same-screen",
         where="a (Service call), or Enter on the 'Service calls' row, opens the calls box for the service",
         anchors=[(S + "Station.tsx", r"label: 'Service call'")],
         std=["AM6-ADDR", "AM6-CALL", "NTIA-ADDR"], std_effect="fixed",
         purpose="shows each service's own call, or LISTEN ONLY until one is set", suggestion=""),
    dict(screen="STATION", label=r"^Fingerprint$", kind="not-at-all",
         where="derived from the station's key; it changes only when the call changes (a new call makes new keys), per the warning on the Station call row",
         anchors=[(UI + "/core/stub-optable.ts", r"New station keys are made for it")],
         std=[], std_effect="none",
         purpose="the string the operator reads to a keymaster by voice", suggestion=""),
    dict(screen="STATION", label=r"^\(dynamic: k\.label\)$", kind="other-screen",
         where="SETTINGS rows 'PTT line' and 'Key by CAT command' (Enter); the screen's own note says 'Change these on SETTINGS'",
         anchors=[(S + "Station.tsx", r"Change these on SETTINGS"), (UI + "/core/stub-optable.ts", r"'ptt-line'")],
         std=[], std_effect="none",
         purpose="shows what gale-key reads from the keying file the core writes", suggestion=""),
    dict(screen="TRAINING", label=r"^(Practice traffic|Since|Sample messages|Practice net control|The station's own store)$", kind="same-screen",
         where="t turns Practice traffic on or off and R starts the practice over (this screen's keys); the other rows are the core's facts about the practice store",
         anchors=[(S + "training/Training.tsx", r"key: 't', label: on \? 'Leave Practice traffic'")],
         std=[], std_effect="none",
         purpose="shows whether the station is on its real store or the practice one", suggestion=""),
    dict(screen="RADIO", label=r"^(Plan|Its channels|Window)$", kind="station-file",
         where="the scan plan comes from the service tables and the services worked; SETTINGS 'Services worked' (s) turns services off or on; the plan file is the core's",
         anchors=[(S + "radio/Radio.tsx", r"The scan plan comes from the service tables"), (S + "parity/Settings.tsx", r"key: 's', label: 'Services'")],
         std=["AM6-TRUNK", "AM6-ALEREQ", "NTIA-FREQ"], std_effect="fixed",
         purpose="what the scanner is doing now", suggestion=""),
    # "Machine call sign" in the new profile (Task 1.14: "call sign" is two words), "Machine call" in classic.
    dict(screen="BBS-SETUP", label=r"^Machine call( sign)?$", kind="other-screen",
         where="the address is the station call with -CM: change the call on STATION (Station call row); nothing on BBS-SETUP changes it",
         anchors=[(S + "bbs/fields.ts", r"(?:key: |\bfield\()'machine_call'"), (S + "bbs/BbsSetup.tsx", r"shown, not set here")],
         std=[], std_effect="none",
         purpose="the address other stations send machine-mode commands to, so the operator can tell a distant station what to call",
         suggestion="the dim value is the only mark; say 'set by the station call' in the row"),
    dict(screen="BBS-SETUP", label=r"^ZEE size used now$", kind="not-at-all",
         where="no screen changes it: it is the size the core uses now, which follows the 'ZEE: max size', 'data rate' and 'duty' rows (fields.ts help text, inference for the exact rule)",
         anchors=[(S + "bbs/fields.ts", r"(?:key: |\bfield\()'zee_limit'"), (S + "bbs/fields.ts", r"(?:key: |\bfield\()'zee_max_bytes'"), (S + "bbs/BbsSetup.tsx", r"shown, not set here")],
         std=[], std_effect="none",
         purpose="shows what the three editable rows above and below it add up to", suggestion="the row sits between editable rows and differs only by dim text"),
    dict(screen="BBS-SETUP", label=r"^Allow remote sync$", kind="not-at-all",
         where="no screen changes it: the core refuses remote sync either way for now (fields.ts help text)",
         anchors=[(S + "bbs/fields.ts", r"(?:key: |\bfield\()'remote_sync'"), (S + "bbs/BbsSetup.tsx", r"shown, not set here")],
         std=[], std_effect="none",
         purpose="says the core will not let a distant station start a sync, so the operator does not wait for one",
         suggestion="a row that is always 'no' and cannot change is a candidate to hide or fold into the guide page; it is there to state the core's refusal"),
    dict(screen="BBS-SETUP", label=r"^Duplicates$", kind="not-at-all",
         where="no screen changes it: it is the duplicate rule as the core gives it (fields.ts help text)",
         anchors=[(S + "bbs/fields.ts", r"(?:key: |\bfield\()'duplicates'"), (S + "bbs/BbsSetup.tsx", r"shown, not set here")],
         std=[], std_effect="none",
         purpose="states how the core treats a message received twice", suggestion=""),
    dict(screen="MSG-COMPOSE", label=r"^Serial$", kind="core-step",
         where="assigned by the core when the message is sent (the row says 'the next one, taken when it is sent')",
         anchors=[(S + "Compose.tsx", r'data-testid="shown-serial"'), (S + "Compose.tsx", r"Filled in for you \(shown, not asked\)")],
         std=["ACP127-SERIAL", "AM6-SERIAL"], std_effect="fixed",
         purpose="shows the operator what the core will fill in, so they do not type it", suggestion=""),
    dict(screen="MSG-COMPOSE", label=r"^(Date-time group)$", kind="core-step",
         where="stamped by the core when the message is sent (row: 'stamped by the core when it is sent')",
         anchors=[(S + "Compose.tsx", r'data-testid="shown-dtg"')],
         std=["ACP127-DTG"], std_effect="fixed",
         purpose="shows the operator the DTG is not typed", suggestion=""),
    dict(screen="MSG-COMPOSE", label=r"^Route$", kind="core-step",
         where="pinned by the core: the send route is host plumbing (SETTINGS 'Send route' shows it; the core's locked 'tx-cmd' programs)",
         anchors=[(S + "Compose.tsx", r'data-testid="shown-route"'), ("core:src/settings.cpp", r'"tx-cmd"')],
         std=["AM6-ANNEXG", "ACP127-RI"], std_effect="context",
         purpose="shows how the message will leave this station",
         suggestion="the row is the transmission route, not an ACP 127 routing indicator; the ACP's RI is the address field, which the operator does fill in"),
    dict(screen="MSG-COMPOSE", label=r"^(From|Service|Key|Classification)$", kind="core-step",
         where="From is the station call (STATION); Service is picked above when the address book does not say; Key is chosen on KEYS or by the template; Classification is set by the form",
         anchors=[(S + "Compose.tsx", r'data-testid="shown-from"'), (S + "Compose.tsx", r'data-testid="shown-class"'), (S + "Compose.tsx", r'data-testid="shown-key"')],
         std=["AM6-CALL", "ACP121-CALL"], std_effect="context",
         purpose="shows the operator what the core fills in", suggestion=""),
    dict(screen="MSG-COMPOSE", label=r"^\(dynamic: f\.label\)$", kind="core-step",
         where="fields the template fixes or the core fills in (shown, not asked); typed fields are the boxes above",
         anchors=[(S + "Compose.tsx", r"Filled in for you \(shown, not asked\)")],
         std=[], std_effect="none",
         purpose="shows the operator what the core will fill in", suggestion=""),
    dict(screen="MSG-COMPOSE", label=r"^Practice traffic$", kind="same-screen",
         where="TRAINING (t): Practice traffic is turned on there",
         anchors=[(S + "training/Training.tsx", r"key: 't', label: on \? 'Leave Practice traffic'")],
         std=[], std_effect="none", purpose="says nothing will be sent for the air", suggestion=""),
    dict(screen="MSG-VIEW", label=r"^Route$", kind="core-step",
         where="pinned by the core: the send route is host plumbing (SETTINGS 'Send route' shows it; the core's locked 'tx-cmd' programs)",
         anchors=[(S + "msg/View.tsx", r"pinned by the core"), ("core:src/settings.cpp", r'"tx-cmd"')],
         std=["AM6-ANNEXG", "ACP127-RI"], std_effect="context",
         purpose="shows how a resend will leave this station, beside the key choice", suggestion="the row is the transmission route, not an ACP 127 routing indicator"),
    dict(screen="BBS-ROUTES", label=r"^Service$", kind="same-screen",
         where="the rule's service is chosen in the 'Service of the rule' box when the rule is edited; the row is its current value",
         anchors=[(S + "bbs/BbsRoutes.tsx", r"Service of the rule")],
         std=[], std_effect="none", purpose="shows which service the rule belongs to", suggestion=""),
    dict(screen="FORM-EDIT", label=r"^Service$", kind="same-screen",
         where="the 'Service to send in' box beside it, when the address book does not say; otherwise the address book entry decides",
         anchors=[(S + "forms/FormEdit.tsx", r"Service to send in")],
         std=[], std_effect="none", purpose="shows which service the form sends in", suggestion=""),
    dict(screen="KEYS", label=r"^Cipher slot$", kind="same-screen",
         where="I installs a cipher module and R removes it (this screen's keys)",
         anchors=[(S + "keys/Keys.tsx", r"key: 'I'|key: 'R'")],
         std=[], std_effect="none", purpose="shows whether a cipher module is installed", suggestion=""),
    dict(screen="FORM-EDIT", label=r".*", kind="core-step",
         where="fixed by the form's own definition in the core; not a setting",
         anchors=[(S + "forms/FormEdit.tsx", r"Set by the form \(shown, not asked\)")],
         std=[], std_effect="none", purpose="shows what the form sets itself", suggestion=""),
    dict(screen="first-run", label=r".*", kind="core-step",
         where="fixed by the SETUP form in the core; not a setting",
         anchors=[(S + "Setup.tsx", r"Set by the form \(shown, not asked\)")],
         std=[], std_effect="none", purpose="shows what the first-start form sets itself", suggestion=""),
    dict(screen="CHANNELS", label=r".*", kind="station-file",
         where="a channel's frequency and mode are the controller's channel table of record, shipped and locked; no screen asks for or shows them",
         anchors=[(S + "channels/Channels.tsx", r"shipped and locked")],
         std=["AM6-TRUNK", "NTIA-FREQ"], std_effect="fixed",
         purpose="keeps frequencies out of the operator screens by design (Channels.tsx header)", suggestion=""),
]


# ----------------------------------------------------------------------------------------------------------
# Source reading
# ----------------------------------------------------------------------------------------------------------
def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read().split("\n")


def rel(p):
    return os.path.relpath(p, REPO).replace(os.sep, "/")


def ui_files():
    out = []
    root = os.path.join(REPO, UI)
    for d in SCAN_DIRS:
        for dp, dn, fn in os.walk(os.path.join(root, d)):
            dn.sort()
            for n in sorted(fn):
                if n.endswith((".tsx", ".ts")) and ".test." not in n:
                    out.append(os.path.join(dp, n))
    for n in SCAN_EXTRA:
        out.append(os.path.join(root, n))
    for extra in ("core/stub-optable.ts",):
        out.append(os.path.join(root, extra))
    return sorted(set(out))


class Src:
    """The scanned files, as the profile's sheet puts them back (sheet.py); raw keeps them as written."""

    def __init__(self, profile=None):
        S = sheetmod.Source(os.path.join(REPO, UI), profile)
        self.sheet = S.sheet
        pre = UI + "/"
        self.raw = {rel(p): read(p) for p in ui_files()}
        self.files = {k: S.text(k[len(pre):], "\n".join(v)).split("\n") for k, v in self.raw.items()}
        self.cssfile = UI + "/frame/frame.module.css"
        self.css = "\n".join(read(os.path.join(REPO, self.cssfile)))
        self.sites = {}
        for site in sheetmod.testid_sites(os.path.join(REPO, UI)):
            self.sites.setdefault(pre + site["file"], []).append(site)
        self.sheet_files = []
        for p in sheetmod.profiles(os.path.join(REPO, UI)):
            self.sheet_files += sheetmod.load(os.path.join(REPO, UI), p).files if p else []

    def digest(self):
        """Over the files as written, every profile's sheet and the stylesheet: one digest for the tree."""
        h = hashlib.sha256()
        for k in sorted(self.raw):
            h.update(k.encode())
            h.update("\n".join(self.raw[k]).encode())
        for k, t in self.sheet_files:
            h.update(k.encode())
            h.update(t.encode())
        h.update(self.css.encode())
        return h.hexdigest()[:16]

    def sheet_text(self):
        """The profile's text section (tag -> words); empty in a tree with no sheet."""
        return self.sheet.text if self.sheet else {}

    def tag_at(self, path, line):
        """The tag testid.gen.ts records for the element at path:line (its opening tag may start up to
        three lines above), as (tag, kind), or (None, None)."""
        best = None
        for site in self.sites.get(path, []):
            if line - 3 <= site["line"] <= line and (best is None or site["line"] > best["line"]):
                best = site
        return (best["tag"], best["kind"]) if best else (None, None)

    def find(self, path, pattern):
        rx = re.compile(pattern)
        for i, ln in enumerate(self.files.get(path, []), 1):
            if rx.search(ln):
                return i
        return None


def screens_of(src, path):
    if path in FILE_SCREEN:
        return FILE_SCREEN[path]
    def own(lines):
        out = []
        for ln in lines:
            out += re.findall(r'data-testid="screen-([A-Z][A-Za-z-]*)"', ln)
        return out
    o = own(src.files[path])
    if o:
        return sorted(set(o))
    base = os.path.splitext(os.path.basename(path))[0]
    imp = re.compile(r"from '[./]+[\w/.-]*\b%s'" % re.escape(base))
    out = set()
    for p, lines in src.files.items():
        if p != path and any(imp.search(ln) for ln in lines):
            out.update(own(lines))
    return sorted(out) or ["(frame)"]


def table_span(lines, i):
    s = i
    while s >= 0 and "<table" not in lines[s]:
        s -= 1
    if s < 0:
        return (i, i)
    e = i
    while e < len(lines) and "</table>" not in lines[e]:
        e += 1
    return (s, min(e, len(lines) - 1))


def strip_jsx(t):
    t = t.replace("&apos;", "'").replace("&amp;", "&")
    t = re.sub(r"<[^>]+>", "", t)
    t = re.sub(r"\{[^{}]*\}", "{..}", t)
    return re.sub(r"\s+", " ", t).strip()


def label_of(t):
    t = t.strip()
    m = re.fullmatch(r"\{(?:`([^`$]*)`|'([^']*)'|\"([^\"]*)\")\}", t)
    if m:
        return next(g for g in m.groups() if g is not None)
    m = re.fullmatch(r"\{([\w.]+)\}", t)
    if m:
        return "(dynamic: %s)" % m.group(1)
    return strip_jsx(t)


def drawn_in(lines, i):
    """The line that draws row i when the row stands in a table of parts (const shownParts = { ... },
    drawn in its order from the sheet's layout as {shownParts[id]} inside a <table>), else i."""
    for k in range(i, -1, -1):
        m = re.match(r"\s*const (\w+)(?::[^=]*)?\s*=\s*\{\s*$", lines[k])
        if m:
            use = next((j for j, ln in enumerate(lines) if "{%s[" % m.group(1) in ln), None)
            return use if use is not None else i
        if re.match(r"\s*(?:export )?(?:function|const) \w+", lines[k]) and k != i:
            return i
    return i


def window_for(src, path, i, kind):
    lines = src.files[path]
    if kind in ("TH_TD", "ROW_CALL"):
        s, e = table_span(lines, i)
        if s == i == e:
            s, e = table_span(lines, drawn_in(lines, i))
        return untag("\n".join(lines[max(0, s - 3):min(len(lines), e + 4)]))
    return untag("\n".join(lines[max(0, i - 1):i + 2]))


# ----------------------------------------------------------------------------------------------------------
# Row extraction
# ----------------------------------------------------------------------------------------------------------
def has_own_screen(src, path):
    return any('data-testid="screen-' in ln for ln in src.files[path])


FILE_SCREEN = {S + "Setup.tsx": ["first-run"]}


def rows_in_file(src, path):
    lines = src.files[path]
    own = has_own_screen(src, path) or path in FILE_SCREEN
    out = []
    for i, raw in enumerate(lines):
        if raw.lstrip().startswith(("//", "*", "/*")):
            continue
        ln = untag(raw)
        for m in re.finditer(r"<th>(.*?)</th>\s*<td([^>]*)>(.*?)</td>", ln):
            out.append(("TH_TD", i, label_of(m.group(1)), m.group(3)))
        m = re.search(r"<th>(\{[\w.]+\}|[^<{]+)</th>\s*$", ln)
        if m and i + 1 < len(lines) and lines[i + 1].lstrip().startswith("<td"):
            out.append(("TH_TD", i, label_of(m.group(1)), untag(lines[i + 1])))
        for m in re.finditer(r"\brow\('([^']+)',", ln):
            if own:
                out.append(("ROW_CALL", i, m.group(1), ln))
        colon = list(re.finditer(r">\s*([A-Z][A-Za-z() /-]{2,38}): ?(<b>|\{)", ln))
        if not colon:
            # the sheet holds the whole sentence, one per case, drawn as a choice of two templates in the
            # element ({c ? `Last hour: ${..} (part)` : `Last hour: ${..}`}): a label both cases start with
            colon = [m for m in re.finditer(r">\{[^`{}]*\?\s*`([A-Z][A-Za-z() /-]{2,38}): ?(\$\{)", ln)
                     if re.search(r"`\s*:\s*`%s: ?\$\{" % re.escape(m.group(1)), ln[m.end():])][:1]
        for m in colon:
            if own:
                out.append(("COLON", i, m.group(1).strip(), ln[m.end() - 1:m.end() + 70]))
        for m in re.finditer(r"\b(readOnly|disabled)=\{([^}]*)\}", ln):
            expr = m.group(2).strip()
            if re.fullmatch(r"(questionOpen|[!\w ]*\|\| questionOpen|questionOpen \|\| [!\w]+|confirm !== null)", expr):
                continue
            if "<button" in ln or not path.startswith(S):
                continue
            # The box's own tag names it: read from the line as written (the input is the line's element).
            tid = re.search(r'data-testid=(?:"([^"]+)"|\{`([^`]+)`\})', raw)
            what = tid.group(1) or tid.group(2) if tid else "%s={%s}" % (m.group(1), expr)
            tag, kind = src.tag_at(path, i + 1)
            if kind == "output":
                continue  # testid.gen.ts: the element is an output, not a box the operator types in
            out.append(("INPUT_LOCKED", i, "locked box %s (%s=%s)" % (what, m.group(1), expr), raw.strip()[:100]))
        for m in re.finditer(r"\[ (Call|Answer|Decline) \](?:\s+\[ (?:Call|Answer|Decline) \])?", ln):
            out.append(("INERT_CONTROL", i, m.group(0), ""))
    return out


def fixed_fields(src):
    """BBS-SETUP's fixed fields: field('<key>', 'fixed') in bbs/fields.ts, its label and help the sheet's
    (bbs-field.<key>, bbs-field.<key>.help); or, in a tree before the sheet, the row's own literals."""
    p = S + "bbs/fields.ts"
    out = []
    text = src.sheet_text()
    for i, ln in enumerate(src.files.get(p, [])):
        # A string the sheet put back is in double quotes when it holds an apostrophe (sheet.py).
        m = re.search(r"\{ key: '(\w+)', label: (['\"])(.+?)\2, kind: 'fixed', help: (['\"])(.*?)\4 \}", ln)
        if m:
            out.append((p, i, m.group(3).strip(), m.group(5), m.group(1)))
            continue
        m = re.search(r"\bfield\('(\w+)', 'fixed'", ln)
        if m and "bbs-field.%s" % m.group(1) in text:
            out.append((p, i, text["bbs-field.%s" % m.group(1)].strip(), text.get("bbs-field.%s.help" % m.group(1), ""), m.group(1)))
    return out


def settings_box_rows(src):
    p = S + "parity/Settings.tsx"
    lines = src.files.get(p, [])
    text = src.sheet_text()
    start = next((i for i, l in enumerate(lines) if "export function settingRows" in l), None)
    if start is None:
        return p, []
    end = next((i for i in range(start, len(lines)) if lines[i].strip() == "return rows;"), len(lines) - 1)
    out, seen = [], set()
    for i in range(start, end + 1):
        l = lines[i]
        for m in re.finditer(r"(?:said|no|file)\('(\w+)',\s*'([^']+)'", l):
            if m.group(2) not in seen:
                seen.add(m.group(2))
                out.append((i, m.group(2)))
        # said('gps', ...) with its label the sheet's (set-<key>.label)
        for m in re.finditer(r"\b(?:said|no|file)\('(\w+)'(?=[,)])", l):
            lab = text.get("set-%s.label" % m.group(1))
            if lab and lab not in seen:
                seen.add(lab)
                out.append((i, lab))
        m = re.search(r"\{ key: '(\w+)', label: '([^']+)'", l)
        if m and m.group(2) not in seen:
            seen.add(m.group(2))
            out.append((i, m.group(2)))
        for fn, lab in (("ownRow(", "Own addresses"), ("sendQueueRow(", "Send queue folder"), ("staleRow(", "Stale after"),
                        ("planLabelsRow(", "Scan plan labels"), ("storeRow(", "Data store")):
            if fn in l and lab not in seen:
                seen.add(lab)
                out.append((i, lab))
    return p, out


def stub_setting_labels(src):
    p = UI + "/core/stub-optable.ts"
    labs = set()
    for ln in src.files.get(p, []):
        for m in re.finditer(r"\b(?:op|num|pick)\('([a-z0-9-]+)',\s*'[^']+',\s*(?:\"([^\"]+)\"|'([^']+)')", ln):
            labs.add((m.group(2) or m.group(3)).lower())
        m = re.search(r"\{ \.\.\.op\('([a-z0-9-]+)',\s*'[^']+',\s*'([^']+)'", ln)
        if m:
            labs.add(m.group(2).lower())
    return labs


def css_marks_locked(src):
    return bool(re.search(r":disabled|:read-only|\[readonly\]|\[disabled\]|aria-readonly", src.css))


# ----------------------------------------------------------------------------------------------------------
# Core facts (read only)
# ----------------------------------------------------------------------------------------------------------
def core_lines(core, name):
    return core.lines("src/" + name) if core else None


def core_locked_keys(core):
    ls = core_lines(core, "settings.cpp")
    if ls is None:
        return None
    txt = "\n".join(ls)
    keys = []
    for m in re.finditer(r"for \(auto k : \{([^}]*)\}\)\s*t\.push_back\(locked\(k, \"(\w+)\"", txt):
        keys += ["%s (%s)" % (k, m.group(2)) for k in re.findall(r'"([^"]+)"', m.group(1))]
    return sorted(keys)


def core_all_line(core):
    ls = core_lines(core, "settings.cpp")
    if ls is None:
        return None
    for i, ln in enumerate(ls, 1):
        if 'r.cls == "locked" && !all' in ln:
            return i
    return None


def ui_asks_all(src):
    return sorted("%s:%d" % (p, i) for p, ls in src.files.items() for i, l in enumerate(ls, 1)
                  if re.search(r"settings_list\(\{[^}]*\ball\s*:\s*true", l))


def ui_settings_calls(src):
    return sorted("%s:%d" % (p, i) for p in src.files for i, l in enumerate(src.files[p], 1) if "api.settings_list(" in l)


def resolve_anchor(src, core, a):
    path, rx = a
    if path.startswith("core:"):
        name = path[len("core:src/"):]
        if core is None:
            return dict(ref="phoenix_nest_mars:src/appliance-core/src/" + name, status="NOT DETERMINABLE (core not read)")
        ls = core_lines(core, name)
        if ls is None:
            return dict(ref="phoenix_nest_mars:src/appliance-core/src/" + name, status="NOT DETERMINABLE (core file absent)")
        for i, ln in enumerate(ls, 1):
            if re.search(rx, ln):
                return dict(ref="phoenix_nest_mars:src/appliance-core/src/%s:%d" % (name, i), status="found")
        return dict(ref="phoenix_nest_mars:src/appliance-core/src/" + name, status="ANCHOR LOST")
    i = src.find(path, rx)
    return dict(ref="%s:%d" % (path, i), status="found") if i else dict(ref=path, status="ANCHOR LOST")


# ----------------------------------------------------------------------------------------------------------
# Judging
# ----------------------------------------------------------------------------------------------------------
def classify(row, stub_labels):
    kind, label = row["kind"], row["label"].strip()
    if kind == "INERT_CONTROL":
        return "control"
    if kind in ("INPUT_LOCKED", "FIELD_FIXED", "SETTINGS_BOX"):
        return "setting"
    if any(row["path"].endswith(p) and label == l for p, l in READING_SITES):
        return "reading"
    if label.startswith("(dynamic:"):
        return "setting" if row["path"].endswith(("Station.tsx", "Compose.tsx", "FormEdit.tsx", "Setup.tsx")) else "reading"
    if label.lower() in stub_labels:
        return "setting"
    if READING_LABEL_RE.match(label):
        return "reading"
    return "setting" if SETTING_LABEL_RE.search(label) else "reading"


def signal(src, row):
    kind, path, i = row["kind"], row["path"], row["i"]
    if kind == "FIELD_FIXED":
        # The value cell's own words (bbs-field.<key>.value, the value in {value}): words beyond the
        # value say where it comes from, in the row itself.
        said = re.sub(r"\s+", " ", src.sheet_text().get("bbs-field.%s.value" % row.get("key"), "").replace("{value}", "")).strip(" :,;-")
        if said:
            return "row text", "the value cell says '%s' after the value (sheet bbs-field.%s.value); drawn dim" % (said, row["key"]), ""
        return "colour only", "css.dim on the value cell (BbsSetup.tsx); Enter says 'shown, not set here' in the message line only", ""
    if kind == "SETTINGS_BOX":
        j = src.find(S + "parity/Settings.tsx", r"Read only: they come with the unit")
        return "adjacent note", "'Read only: they come with the unit, and nothing is typed here' under the section heading (parity/Settings.tsx:%s); a row the core serves nothing for is dim" % j, ""
    if kind == "INPUT_LOCKED":
        if css_marks_locked(src):
            return "attribute only", "readOnly/disabled attribute with a stylesheet rule", ""
        return "attribute only", "readOnly/disabled attribute; frame.module.css has no :disabled or :read-only rule, so it is drawn like an editable box", ""
    if kind == "INERT_CONTROL":
        if row["label"].strip() == "[ Call ]":
            return "colour only", "drawn dim, with the route to the Station book's l beside it", ""
        return "colour only", "drawn dim, with 'not available' beside it", ""
    line = untag(src.files[path][i])
    win = window_for(src, path, i, kind)
    pm = POINTER_RE.search(win)
    pointer = strip_jsx(pm.group(0))[:100] if pm else ""
    for name, rx, _why in SIGNAL_RULES:
        if name == "colour only":
            continue
        hay = line if name == "row text" else win
        m = rx.search(hay)
        if m:
            return name, strip_jsx(m.group(0))[:90], pointer
    if re.search(r"\blocked\b", line) and re.search(r"locked\s*&&|locked\s*\?|\.locked", line):
        return "conditional text", "the row says 'locked' only when the core sends a locked row (see core facts: it does not)", pointer
    if "css.dim" in line or ("served" in line and "css.dim" in line):
        return "colour only", "css.dim", pointer
    return "none", "", pointer


def severity(row):
    if row["looks"] == "reading":
        return "info"
    if row["looks"] == "control":
        return "medium"
    if row["kind"] == "INPUT_LOCKED":
        return "low" if row["signal_text"].endswith("stylesheet rule") else "medium"
    if row["where_kind"] == "same-screen":
        return "low"
    weak = row["signal"] in WEAK_SIGNALS
    if weak:
        return "high"
    if row["signal"] == "adjacent note" and not row["pointer"] and row["where_kind"] in ("other-screen", "station-file"):
        return "medium"
    return "low"


def std_text(ids):
    if not ids:
        return "none found"
    parts = []
    for i in ids:
        s = STANDARDS[i]
        pg = "PDF p.%d" % s["pdf"] + (" (printed %s)" % s["printed"] if s["printed"] else "")
        parts.append("%s, %s, %s" % (s["doc"], s["section"], pg))
    return "; ".join(parts)


def where_for(screens, label):
    for sc in screens or ["(frame)"]:
        for w in WHERE:
            if w["screen"] == sc and w["label"] != ".*" and re.search(w["label"], label, re.I):
                return sc, w
        for w in WHERE:
            if w["screen"] == sc and w["label"] == ".*":
                return sc, w
    return (screens[0] if screens else "(frame)"), None


def build(src, core):
    stub = stub_setting_labels(src)
    raw = []
    for path in sorted(src.files):
        if not (path.startswith(S) or "/frame/" in path or path.endswith("App.tsx")):
            continue
        scr = screens_of(src, path)
        for kind, i, label, value in rows_in_file(src, path):
            if path.endswith("parity/Settings.tsx") and label == "(dynamic: r.label)":
                continue  # drawn by SETTINGS_BOX below
            raw.append(dict(kind=kind, path=path, line=i + 1, i=i, label=label, value=strip_jsx(value)[:80], screens=scr))
    for r in raw:
        if r["kind"] == "INPUT_LOCKED":
            r["tag"], r["tag_kind"] = src.tag_at(r["path"], r["line"])
    for p, i, label, help_, key in fixed_fields(src):
        raw.append(dict(kind="FIELD_FIXED", path=p, line=i + 1, i=i, label=label, value="(fixed) " + help_[:60], screens=["BBS-SETUP"], key=key))
    sp, box = settings_box_rows(src)
    for i, label in box:
        raw.append(dict(kind="SETTINGS_BOX", path=sp, line=i + 1, i=i, label=label, value="(read-only row)", screens=["SETTINGS"]))
    out, lost = [], []
    for r in raw:
        r["looks"] = classify(r, stub)
        r["signal"], r["signal_text"], r["pointer"] = signal(src, r)
        r["screen"], w = where_for(r["screens"], r["label"].strip())
        if r["kind"] == "INPUT_LOCKED":
            r["screen"] = "/".join(r["screens"])
        r["standard_basis"], r["standard_effect"] = "none found", "none"
        r["predecessor"] = PREDECESSOR.get(r["label"].strip(), "")
        r["citations"], r["purpose"], r["suggestion"] = [], "", ""
        if r["looks"] == "reading":
            r.update(where_kind="n/a", where="a live reading: nothing to change")
        elif r["kind"] == "INERT_CONTROL" and r["label"].strip() == "[ Call ]":
            r.update(where_kind="other-screen",
                     where="the core backs an ALE call from BOOK: l places it and r ends it (ale_call_prepare, confirm and release); MAIN has no call of its own",
                     purpose="shows on MAIN where a call is placed",
                     suggestion="")
            r["citations"] = [dict(ref="%s:%d" % (r["path"], r["line"]), status="found")]
        elif r["kind"] == "INERT_CONTROL":
            r.update(where_kind="not-at-all",
                     where="the core has no answer or decline command; answering is the standing ale_answer grant",
                     purpose="holds the place of the answer and decline buttons",
                     suggestion="label it 'not available' in words rather than a dim button")
            r["citations"] = [dict(ref="%s:%d" % (r["path"], r["line"]), status="found")]
        elif r["kind"] == "INPUT_LOCKED":
            r.update(where_kind="same-screen",
                     where="the control is locked by the record's state (%s): inference from the expression, a record's key or a field owned by the core's table of record cannot be edited once the record exists; remove the record and add it again" % r["label"],
                     purpose="the key is what other rows refer to by name, so it cannot change under them (inference)")
            r["citations"] = [dict(ref="%s:%d" % (r["path"], r["line"]), status="found")]
        elif r["kind"] == "SETTINGS_BOX" and r["label"] in LOCKED_MAP:
            key, how, ids, eff = LOCKED_MAP[r["label"]]
            r.update(where_kind="station-file",
                     where="host plumbing: the core's settings table marks '%s' locked (%s), so it stays in appliance.conf on the host and is not an operator setting. How an installer changes it is NOT DETERMINABLE from this source (the engineering kiosk is separate)" % (key, "the match is stated in the row's source" if how == "stated" else "inference: this audit matched the row to the key"),
                     purpose="the installer's check that each source the station reads from is wired (set, not set, not available), so a blank MAIN or HEALTH panel can be traced",
                     suggestion="")
            r["citations"] = [resolve_anchor(src, core, ("core:src/settings.cpp", r'"%s"' % re.escape(key))),
                              resolve_anchor(src, core, (S + "parity/Settings.tsx", r"Read only: they come with the unit"))]
            r["standard_basis"], r["standard_effect"] = std_text(ids), eff
        elif w:
            r.update(where_kind=w["kind"], where=w["where"], purpose=w["purpose"], suggestion=w["suggestion"])
            r["citations"] = [resolve_anchor(src, core, a) for a in w["anchors"]]
            r["standard_basis"], r["standard_effect"] = std_text(w["std"]), w["std_effect"]
        else:
            r.update(where_kind="unmapped", where="NOT DETERMINABLE: no WHERE rule names this row (add one in tools/ui_audit/editable.py)")
        if r["kind"] == "SETTINGS_BOX" and r["label"] not in LOCKED_MAP and w:
            pass
        for c in r["citations"]:
            if c["status"] == "ANCHOR LOST":
                lost.append("%s / %s: %s" % (r["screen"], r["label"], c["ref"]))
        r["severity"] = severity(r)
        if r["standard_effect"] == "fixed" and r["severity"] != "info":
            r["suggestion"] = ("The standard gives this value to the network manager or issuing authority, so the operator is not meant to choose it: change only how the screen signals that. " + r["suggestion"]).strip()
        out.append(r)
    for r in out:
        r.pop("i", None)
        r.pop("key", None)
    out.sort(key=lambda r: (SEV_ORDER[r["severity"]], r["screen"], r["path"], r["line"], r["label"], r["kind"]))
    return out, sorted(set(lost))


def core_facts(src, core):
    locked = core_locked_keys(core)
    f = dict(core_read=locked is not None, core_ref=core.sha if core else None, locked_keys=locked or [], core_hides_locked_unless_all_line=core_all_line(core),
             ui_asks_all=ui_asks_all(src), ui_settings_list_calls=ui_settings_calls(src),
             css_marks_readonly_or_disabled=css_marks_locked(src), css_file=src.cssfile)
    if locked is None:
        f["note"] = "NOT DETERMINABLE: the core checkout was not read, so whether the real core sends locked rows is unknown from this run"
    return f


# ----------------------------------------------------------------------------------------------------------
# Output
# ----------------------------------------------------------------------------------------------------------
def render_md(rep):
    L, a = [], None
    a = L.append
    f = rep["core_facts"]
    rows = rep["rows"]
    a("# UI audit 5: editable versus read-only")
    a("")
    a("Generated by `tools/ui_audit/editable.py`; rerun it after any UI change. Do not edit by hand.")
    a("")
    a("Source digest (apps/gale-web/src screens, frame, App.tsx, the stub settings table, frame.module.css): `%s`. Core read: %s." % (rep["source_digest"], ("yes, phoenix_nest_mars %s" % f["core_ref"]) if f["core_read"] else "NO (core facts NOT DETERMINABLE)"))
    a("")
    a("## What the script looks for")
    a("")
    for n, what, why in RULES:
        a("- **%s**: %s. Why it counts: %s." % (n, what, why))
    a("")
    a("A row is a **setting** when its label equals a label of the operator settings table (the UI's own stub of the core's table, `core/stub-optable.ts`), or names something configured (SETTING_LABEL_RE), or is a row of a form the screen shows; a label of a live reading (clock, GPS, window, ...) is a **reading** and gets no finding.")
    a("")
    a("How a screen signals read-only, strongest first: " + "; ".join("**%s** (%s)" % (n, w) for n, _r, w in SIGNAL_RULES) + ". **attribute only**: a readOnly/disabled control; **conditional text**: words that appear only when the core sends a locked row; **none**: nothing.")
    a("")
    a("Severity for a new operator: **high** = looks like a setting, nothing in words says it is read-only (none, colour only, attribute only, conditional text), and it is changed elsewhere or nowhere; **medium** = a note exists but does not say where to change it, or a control look-alike; **low** = the screen says so, or the value is changed on the same screen by another key; **info** = a reading.")
    a("")
    a("Standard basis: where a standard says the parameter is assigned by an authority or network manager, the operator is not meant to choose it, and only the signalling is recommended. A standard that governs a topic but is silent on who sets it is marked as such. Quotes and pages are in the Standards section. 'none found' means the passages searched (below) say nothing about who sets it.")
    a("")
    a("## Core facts these findings rest on")
    a("")
    a("- `%s` has a rule for a read-only or disabled control: **%s**. When False, a `readOnly` or `disabled` input is drawn exactly like an editable one." % (f["css_file"], f["css_marks_readonly_or_disabled"]))
    if f["core_read"]:
        a("- The core's `settings_list` leaves locked rows out unless the request carries `all` (phoenix_nest_mars src/appliance-core/src/settings.cpp:%s). The UI's calls (%s) pass no `all`; call sites that do: %s. **Inference:** against the real core the UI never receives a locked row, so its 'locked' marking (settings/rows.ts, settings/parts.tsx) does not run in production, and the host plumbing is absent from the SETTINGS table instead of shown as locked." % (f["core_hides_locked_unless_all_line"], ", ".join(f["ui_settings_list_calls"]), ", ".join(f["ui_asks_all"]) or "none"))
        a("- Locked in the core's table (%d): %s." % (len(f["locked_keys"]), ", ".join(f["locked_keys"])))
    else:
        a("- " + f["note"])
    a("")
    cnt = {s: sum(1 for r in rows if r["severity"] == s) for s in SEV_ORDER}
    unm = [r for r in rows if r["where_kind"] == "unmapped" and r["severity"] != "info"]
    a("## Summary")
    a("")
    a("Rows found: %d. High %d, medium %d, low %d, readings (no finding) %d. Unmapped: %d. Lost anchors: %d." % (len(rows), cnt["high"], cnt["medium"], cnt["low"], cnt["info"], len(unm), len(rep["lost_anchors"])))
    a("")
    for sev, title in (("high", "High: a new operator cannot tell"), ("medium", "Medium"), ("low", "Low: the screen says so, or it changes on the same screen")):
        sel = [r for r in rows if r["severity"] == sev]
        a("## %s (%d)" % (title, len(sel)))
        a("")
        if not sel:
            a("None.")
            a("")
            continue
        by = {}
        for r in sel:
            by.setdefault(r["screen"], []).append(r)
        for scr in sorted(by):
            a("### " + scr)
            a("")
            for r in by[scr]:
                a("- **%s** (%s) at `%s:%d`%s" % (r["label"], r["kind"], r["path"], r["line"], (", value `%s`" % r["value"]) if r["value"] else ""))
                a("  - Signal: **%s**%s. %s" % (r["signal"], (" (%s)" % r["signal_text"]) if r["signal_text"] else "", ("Pointer on screen: " + r["pointer"]) if r["pointer"] else "Pointer on screen to where it is changed: none"))
                a("  - Changeable: **%s**. %s" % (r["where_kind"], r["where"]))
                if r["citations"]:
                    a("  - Cited: " + "; ".join("`%s`%s" % (c["ref"], "" if c["status"] == "found" else " [%s]" % c["status"]) for c in r["citations"]))
                a("  - Standard basis: %s%s" % (r["standard_basis"], (" [%s]" % ("assigned by an authority or network manager, not chosen by the operator" if r["standard_effect"] == "fixed" else "governs the topic, does not say who sets it")) if r["standard_basis"] != "none found" else ""))
                if r["predecessor"]:
                    a("  - Predecessor software (context only): " + r["predecessor"])
                if r["purpose"]:
                    a("  - There for: " + r["purpose"])
                if r["suggestion"]:
                    a("  - Suggestion: " + r["suggestion"])
            a("")
    a("## Readings (rows that are not settings)")
    a("")
    by = {}
    for r in rows:
        if r["severity"] == "info":
            by.setdefault(r["screen"], []).append("%s (`%s:%d`)" % (r["label"], r["path"].replace(UI + "/", ""), r["line"]))
    for scr in sorted(by):
        a("- %s: %s" % (scr, ", ".join(by[scr])))
    a("")
    a("## Standards read")
    a("")
    for k in sorted(STANDARDS):
        s = STANDARDS[k]
        a("- **%s**: %s, %s, PDF p.%d%s.%s" % (k, s["doc"], s["section"], s["pdf"], (" (printed %s)" % s["printed"]) if s["printed"] else "", (' "%s"' % s["quote"]) if s["quote"] else " No text quoted."))
    a("")
    a("Searched with no result: AM 6 Annex C (Technical Standards for MARS Stations, C.4 and Annex pages C-1 to C-3) says ALE follows MIL-STD-188-141B and sets minimum scan and tune capabilities, and names no station parameter an operator may or may not set; STANAG 5066 Main v1.2, Annex C and Annex F, and STANAG_5066_v2 for who sets a node parameter (v1.2 Annex C PDF p.41 calls the maximum segment size 'configurable' and does not say by whom); MIL-STD-188-141B Appendix A for scan lists, self addresses and timing (A.4.3.1 to A.4.3.3, PDF pp.64-66: what the radio stores, not who loads it); MIL-STD-187-721D (the sounding rate parameters A and P are 'chosen by the network manager', PDF p.25: a sounding rate, not a row on any screen). The NISP entries only name which standard governs; the NISP holds no parameter rules. AM 6 Annex D (frequencies, FOUO) was not read, and no frequency or call sign from any AM 6 annex is in this file. The audit read the passages cited, not the whole library; Annex A (call signs), Annex B and the 60 m and Region 4 TTPs were not read for this audit.")
    a("")
    if rep["lost_anchors"]:
        a("## Lost anchors")
        a("")
        for x in rep["lost_anchors"]:
            a("- " + x)
        a("")
    a("## NOT DETERMINABLE")
    a("")
    if unm:
        for r in unm:
            a("- %s / %s at `%s:%d`: no WHERE rule" % (r["screen"], r["label"], r["path"], r["line"]))
    else:
        a("- No unmapped rows.")
    a("- How an installer changes the locked host plumbing (appliance.conf by hand, or a tool): the source read does not say, and the engineering kiosk is separate from the operator appliance.")
    a("- What a row looks like on screen at run time. This audit reads source; rows built from the core's reply (the SETTINGS table, the services table) are not listed here, because their editability comes from the reply's `class`, and the real core sends no locked row (see core facts).")
    a("- Colour is judged from the source (css.dim), not from the computed theme; the contrast of dim text against each theme is not measured.")
    a("")
    return "\n".join(L) + "\n"


def verify_standards(root):
    bad = 0
    for k in sorted(STANDARDS):
        s = STANDARDS[k]
        if s.get("library") == "munin":
            print("%s: read in place on munin (not re-verifiable from here)" % k)
            continue
        pdf = os.path.join(root, s["path"])
        try:
            txt = subprocess.run(["pdftotext", "-layout", "-f", str(s["pdf"]), "-l", str(s["pdf"]), pdf, "-"], capture_output=True, text=True, check=True).stdout
        except (OSError, subprocess.CalledProcessError) as e:
            print("%s: NOT DETERMINABLE (%s)" % (k, e))
            bad += 1
            continue
        norm = lambda t: re.sub(r"\s+", " ", t.replace("’", "'")).lower()
        ok = norm(s["quote"]) in norm(txt)
        print("%s: %s" % (k, "quote found on the cited page" if ok else "QUOTE NOT ON THE CITED PAGE"))
        bad += 0 if ok else 1
    return 1 if bad else 0


def _row_counts(rows):
    out = {}
    for r in rows:
        out[r["severity"]] = out.get(r["severity"], 0) + 1
    return dict(total=len(rows), by_severity=out)


# The per-row detail: editable.json keeps the counts, the rules, the core facts and the lost anchors; the rows go to
# local/ui-audit/editable.full.json.
DETAIL = {"rows": _row_counts}


def main(argv=None):
    ap = argparse.ArgumentParser(description="UI audit 5: editable versus read-only")
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--core-repo", default=coreref.DEFAULT_REPO)
    ap.add_argument("--core-ref", default=None, help="the phoenix_nest_mars commit to read (default: the one the committed output records)")
    ap.add_argument("--no-core", action="store_true")
    ap.add_argument("--full-out", default=None, help="where editable.full.json (every row, untracked) goes")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--verify-standards", metavar="DIR")
    a = ap.parse_args(argv)
    if a.verify_standards:
        return verify_standards(a.verify_standards)
    ref = a.core_ref or coreref.default_ref(os.path.join(a.out, "editable.json"), os.path.join(DEFAULT_OUT, "editable.json"))
    core = coreref.open_core(a.core_repo, ref, a.no_core)
    names = sheetmod.profiles(os.path.join(REPO, UI))
    results = {}
    for p in names:
        src = Src(p)
        rows, lost = build(src, core)
        r_ = dict(audit="editable-vs-readonly", source_digest=src.digest(), core_ref=core.sha if core else None,
                  rules=[dict(name=n, matches=w, why=y) for n, w, y in RULES],
                  standards=STANDARDS, core_facts=core_facts(src, core), rows=rows, lost_anchors=lost)
        results[p] = (render_md(r_), r_)
    t_md, rep = sheetmod.combine(names, results, insert_after=1)
    rows, lost = rep["rows"], rep["lost_anchors"]
    tracked, full = sheetmod.split_full(rep, DETAIL)
    t_js = json.dumps(tracked, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    if a.check:
        bad = [n for n, t in (("editable.md", t_md), ("editable.json", t_js))
               if not os.path.isfile(os.path.join(a.out, n)) or open(os.path.join(a.out, n), encoding="utf-8").read() != t]
        if bad:
            sys.stderr.write("out of date: " + ", ".join(bad) + "\n")
        return 1 if bad else 0
    os.makedirs(a.out, exist_ok=True)
    for n, t in (("editable.md", t_md), ("editable.json", t_js)):
        with open(os.path.join(a.out, n), "w", encoding="utf-8") as fh:
            fh.write(t)
    sheetmod.write_full(sheetmod.full_dir(a.full_out, a.out, DEFAULT_OUT), "editable", full, indent=2, sort_keys=True)
    cnt = {s: sum(1 for r in rows if r["severity"] == s) for s in SEV_ORDER}
    print("rows %d: high %d medium %d low %d readings %d; unmapped %d; lost anchors %d" % (
        len(rows), cnt["high"], cnt["medium"], cnt["low"], cnt["info"],
        sum(1 for r in rows if r["where_kind"] == "unmapped" and r["severity"] != "info"), len(lost)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
