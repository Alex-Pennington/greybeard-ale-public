#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the proofs report: what each test file decoded to, as one page with its audio.

  proofs_report.py [--out local/proofs] [--inbox DIR] [--m110d-rx BIN --m110d-set DIR]
                   [--m75-rx BIN --m75-set DIR] [--no-chain]

Writes OUT/index.html (the page, complete without scripts), OUT/audio/*.wav,
OUT/proofs.json (the same data) and OUT/files.json (published path -> source path
of every audio file, for publishing the page with its files).

Where the rows come from:
  - run here: the ale-core vectors and the joined-late vectors through build/ale-rx;
    the chain test (speech -> MELPe -> 110A -> noise -> receive -> MELPe), with its audio;
    the 110D Appendix D set through m110d_rx, when --m110d-rx and --m110d-set are given;
    MS-DMT's own 75S and 75L reference recordings (tx_75S_*.pcm, tx_75L_*.pcm: 48 kHz, 16-bit
    mono) through the modem repo's m75_wav_rx, when --m75-rx and --m75-set are given.
    Decoded text only: no audio of them goes on the page, and no file name.
  - onair.json in the inbox (tools/proofs_onair.py writes it): what the RSP2 receiver
    has proven on air, per stage, as counts only. It sets the "Proven on the RSP2" marks.
  - onair-110a.json in the inbox: the RSP2's on-air 110A result, written by hand from a
    measured decode (proofs_onair.py does not read 110A yet, and rewrites onair.json, so
    this lives in its own file). Its stages are laid over onair.json's. Shape:
      {"stages": {"110a": {"proven": true, "mark": "<pill text, optional>", "evidence": "..."}}}
    "mark" replaces the plain "Proven on the RSP2" text, to say what is and is not proven.
  - BENCH below: a stage proven on a bench, off the air (the transmitter into a dummy load),
    shown as its own mark and note. It never counts as proven on the RSP2.
    Date, mode and counts only: no time, frequency, host or payload.
  - asks.json in the inbox: what is needed from outside to go further (for example
    recordings from a radio), shown as its own section.
  - onair-other.json in the inbox: what a receiver other than the RSP2 has shown on air,
    per stage, written by hand from that receiver's result (no tool reads it yet). Shape:
      {"receiver": "<one sentence naming the kind of receiver, no model or host>",
       "stages": {"110a": {"state": "partial|pass", "mark": "<short pill text>", "evidence": "..."}}}
    Counts and modes only: no time, frequency, receiver model, host or payload.
  - REQUIREMENTS below: what the appliance must do beside the chain (5066, Appendix A, 3G,
    75 bps), shown as its own section. A requirement may carry numbered steps, each with a mark.
    A step may also carry a small table: (mark, text, (header, [(cells..., result mark)])).
  - the inbox (default ~/.local/share/greybeard-ale/proofs-inbox): one JSON file per
    test set, dropped there by whoever owns that decoder. Shape:
      {"id": "T7", "order": 50, "title": "...", "what": "...", "decoder": "...", "note": "...",
       "items": [{"name": "...", "mode": "...", "status": "pass|partial|fail|none",
                  "decoded": "...", "expected": "...", "detail": "...",
                  "audio": [{"label": "...", "file": "relative/or/absolute.wav"}]}]}
    Audio paths are relative to the JSON file. A set from the inbox replaces a set
    with the same id made here.

No frequencies, hosts or on-air traffic go into the report: test files only.

Signalogic's samples (set T13) carry no right to copy, so no audio from them ever reaches
the page, whatever an inbox JSON says: a set from that source (id T13, or naming
Signalogic) loses every audio entry, and any other set loses audio whose file lies in the
Signalogic test-data folder (--signalogic-dir). Each dropped entry is reported on stderr.
"""
import argparse
import concurrent.futures
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
# The page's dated notes, word for word as published: the line of what is new, the bench notes
# after a stage's BENCH note, and the notes after a requirement's own. They name services, so
# they are kept as text beside the documents, not in code (tests/test_no_service_names.py).
NOTES = json.loads((HERE.parent / "docs" / "proofs-report-notes.json").read_text(encoding="utf-8"))
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "tests"))
from score_vectors import lcs  # noqa: E402

TYPES = ["DATA", "THRU", "TO", "TWAS", "FROM", "TIS", "CMD", "REP"]
LABEL = {"pass": "Decoded", "partial": "Partly decoded", "fail": "Decoded wrong", "none": "Not decoded yet"}
STAGE_LABEL = {"pass": "Proven on files", "partial": "Partly proven on files", "none": "Not proven on files",
               "fail": "Failing on files"}
# The chain in signal order: key, name, the test sets that prove it on files, a note.
STAGES = [("radio", "Radio in", ["T12"], "Made wideband I/Q replayed through the scanner. No recorded-radio file is held yet. "
           "One channel carrying an ALE call, 110A voice and 110D, end to end: every check passes. "
           "The scanner reconnects to the decoder with no words lost or doubled. "
           "If the link drops during a net window, the scanner now returns to the decoder, "
           "so the whole window is recorded (measured). "
           "A restart of the recorder no longer loses the end of a net recording. "
           "That was tested on a replay, not on air (measured)."),
          ("clock", "Clock from WWV", [], "No recorded WWV block is held as a test file yet. "
           "On air, the radio's sample counter now holds when the scanner retunes. "
           "Over one 8.4 h run, three WWV fixes fit one clock rate to within 3.8 ms (measured). "
           "That rate is 0.857 ppm, the same as the day before (measured). "
           "Each counter check alone, over about 4 h, varies more."),
          ("ale", "2G ALE", ["T1", "T2", "T3"], "Calls, soundings and messages, clean and in noise. "
           "Soft-decision decoding (off by default): 94 % of words at -8 dB, against 21 % without it. "
           "0 false words at every level of made noise. "
           "On 54 recordings from the air, soft finds 620 words and the default finds 548 (measured). "
           "But soft adds 7 false words there, so it stays off (measured). "
           "A fault that reported an empty word is fixed. It is gone with soft on and with soft off (measured)."),
          ("110a", "110A data and voice", ["T10", "T13", "T7"], "Our own signals decode to speech. A Harris radio's 1200 bps voice decodes to speech. "
           "Its 600 bps voice decodes to bits only: Harris's codebooks are not published. "
           "Our voice test passes 3 of 3 through the scanner's channel cutter (was 1 of 3). "
           "Every coded mode now decodes with the signal up to 75 Hz off tune, either way (was about 28 Hz). "
           "That holds clean and in noise, on a simulated channel. "
           "Our 110A channel simulator shifted frequency wrongly until a recent fix. "
           "Its offset results from before the fix are not valid. "
           "The receiver now finds a signal that starts late in a recording. "
           "The Harris set was run again on this receiver: the same results (measured). "
           "The receiver now stops where the signal stops, reports only whole interleaver blocks, "
           "and refuses a forced mode the preamble contradicts (measured). "
           "It also follows a sudden timing jump, tested on made signals only, "
           "and a new byte check tests a decode against the signal. "
           "The byte check now says \"not verifiable\" when a one-byte error could not show at that signal level, "
           "instead of passing it. "
           "It now follows the drift of the sender's clock. "
           "Senders we measured run 25 to 38 parts per million fast (measured). "
           "Its equaliser now also looks ahead of the current symbol. "
           "Before, it could not cancel an echo that arrives ahead of the symbol (measured). "
           "On simulated fading channels the receiver now finds the preamble through echoes, "
           "and its equaliser follows the fades. "
           "Moderate and poor fading at 5 and 10 dB: 140 of 180 test messages decode exactly (was 111), "
           "with 1 wrong success (was 3) (measured). "
           "On test runs kept back from tuning: 84 of 108 exact (was 68), 0 wrong (was 1) (measured). "
           "The wider preamble search took 0 false preambles in 30 minutes of noise "
           "and in the 110D, 110B, 2G and 3G ALE test sets (measured). "
           "A fade no longer cuts off the end of a message. "
           "On the second receiver's net recording, three of the four bursts decode to their end of message "
           "and pass the byte check (measured). "
           "At their signal level that check rules out errors of about 8 or more bits per block, "
           "but it cannot rule out a few wrong bytes, so they are not counted as exact. "
           "The fourth burst has two blocks that fail the check (measured). "
           "After an independent review, the equaliser's start of data was fixed. "
           "Symbol errors at the start of data fell from 0.60 % to 0.00 % (measured). "
           "Exact decodes at low signal-to-noise, lost in an earlier change, are back (measured). "
           "When the first frames of a preamble are faded, the receiver now takes the preamble at a later frame. "
           "On the moderate and poor fading set at 5 and 10 dB, 9 more of the 180 test messages decode exactly, "
           "none is lost, and no wrong success is added (measured). "
           "The runs kept back from tuning give the same results. "
           "No new signals are found in noise or in the 110D and 2G ALE test sets (measured). "
           "A preamble taken by the multipath search or at a later frame, whose countdown was not read, "
           "now needs the end of message to pass. Its bytes are still output. "
           "In noise at 150 to 600 bps, messages passed with every byte wrong fell from 6 to 0 in the tuning runs, "
           "and from 1 to 0 in 1503 test messages kept back from tuning (measured). "
           "The cost falls on messages cut short, without their end of message: "
           "in the runs kept back, 188 right partial messages pass, against 230 before (measured). "
           "At the lowest signal level where 600 and 1200 bps decode in noise (0 dB and 3 dB), "
           "3.0 to 6.7 % of test messages still pass with 1 to 3 bytes wrong (measured). "
           "Two further checks inside the receiver were tried and do not separate them (measured). "
           "75 bps (75S and 75L) now decodes too: see the 75 bps section below."),
          ("110d", "110D Appendix D", ["T5", "T6"], "All 60 clean files decode, and 60 of 60 through the channel cutter. "
           "Waveform 0 decodes at the standard's -6 dB: 10 of 10. "
           "Waveforms 1 to 13: the end-of-signal checks are now set from measured noise. "
           "Waveform 1 at -6 dB, 3 dB below the standard's figure, now decodes 9 of 10 (measured). "
           "It was 0 of 10, then 5 of 10. Its timing loop is now set from the measured noise. "
           "All 60 files still decode, at 48,000 and at 8,000 samples per second (measured). "
           "The channel test set gives the same results as before: 109 of 110 (measured). "
           "Frequency drift: 105 of 105. Fading: 367 of 400. "
           "A live feed of all 60 files gives all 60, none extra. "
           "Through a radio's audio filter, waveforms 0 to 10 pass every filter tried. 256QAM fails on the narrower ones. "
           "Noise, fading and filters are simulated. "
           "New, now in the main code: the receiver uses the second echo of a fading channel. "
           "Waveform 0 adds the echoes together. Waveforms 1 to 13 choose their probe more carefully when the first path fades. "
           "The channel test set, before and after (measured): "
           "default 109 of 110, now 110 of 110. Noise 121 of 150, the same. Frequency offset 240 of 240, the same. "
           "Drift 105 of 105, the same. Clock error 270 of 270, the same. Static echoes 36 of 45, the same. "
           "Fading, seeds 1 to 10: 367 of 400, now 389 of 400. "
           "Fading, seeds 11 to 30, kept back from tuning: 623 of 800, now 769 of 800. "
           "With this change the 60 files of the interop set still give 60 of 60. "
           "Waveform 0 at -6 dB in noise is still 10 of 10. "
           "False detections did not rise across 1 hour of noise (measured). "
           "Still short: waveform 0 on the ITU Poor fading channel at -1 dB decodes 2 of 10, and 7 of 20 in the runs kept back (measured)."),
          ("appc", "110B Appendix C", ["T8"], "Our receiver now decodes both 3200 bps recordings clean, "
           "to their end of message: every block re-encodes with 0 bit errors (measured). It was 1 of 2. "
           "The long-interleaver recording has a gap in it. The receiver now finds the frame timing again "
           "after the gap and runs to the end (measured). "
           "The waveform has no checksum. \"Clean\" is the receiver's own quality check. "
           "On simulated channels it passed 0 wrong messages in 20,000 trials not used for tuning (measured). "
           "The standard leaves a few points open, so the receiver can try each reading in turn. "
           "It now picks one only when a block clearly shows which was sent. "
           "Until then it keeps the standard as read. In 1860 simulated bursts not used for tuning, "
           "none settled on a wrong reading, and none passed wrong (measured). "
           "A weak signal under the sync threshold is now taken when its probe symbols are there. "
           "Weak simulated bursts through a narrow radio audio filter: 6 of 6 found (was 4 of 6) (measured). "
           "A weak copy of a burst from a second receiver is now found too, but it is too weak to decode. "
           "No bursts were found in 1 hour of white noise or in 1 hour of noise through that filter (measured). "
           "No extra bursts were found in the two recordings (measured)."),
          ("3g", "3G ALE", ["T9"], "12 recordings held, with 39 bursts. "
           "Our receiver finds all 39 bursts and names their type, with 0 false (measured). "
           "It finds 0 false bursts in 30 minutes of noise, in 42 2G ALE files and in 154 archived recordings (measured). "
           "19 of the 39 bursts decode with every check passing (measured). "
           "The burst waveform 2 test file: 22 of 24 packets pass (measured). "
           "Our 3G transmitter now writes bursts. Bursts it re-makes from the recordings' decoded fields "
           "agree with them on 124,787 of 125,696 data symbols (measured). "
           "Its own bursts on a simulated fading channel (CCIR good, 20 dB): 107 of 110 decode (was 85), "
           "0 with wrong fields (measured). "
           "218 of its bursts hidden in 30 minutes of noise: 218 found (was 215), 187 decoded (was 160), "
           "0 of the wrong type (was 1), 0 false (measured)."),
          ("tx", "Transmit", [], "Our transmitter makes every standard 110A mode. "
           "Its pulses are now shaped by default, at the same level as before. "
           "It ends each message with the standard's end word and flush. "
           "The mode code now goes in the probes, as the standard says. "
           "In a loopback test our own receiver reads every mode back bit for bit, clean and in noise. "
           "4800 bps is uncoded, so it is tested in noise at 18 dB. "
           "Its bit errors are within about 0.7 dB of theory. "
           "gale-tx turns a payload into a sound file: 54 of 54 loopback checks pass, 75S and 75L among them (measured). "
           "Our transmitter also makes the Harris 600, 1200 and 2400 bps modes, in the radio's own framing. "
           "Each reads back byte for byte. The noise in these tests is simulated. "
           "Harris messages re-made by us match the radio's symbols, except the last few. "
           "The 2400 bps message matches 17250 of 17280 symbols. "
           "The misses are where the radio's signal stops, or in the recording's noise. "
           "No Harris radio has played our files yet. "
           "Into a dummy load, our transmitter is proven: see below. "
           "Nothing has been sent on air. On air waits for the authority to operate.")]
SET_STAGE = {sid: key for key, _, ids, _ in STAGES for sid in ids}
# Test sets that are not a radio measure at all (a coder against published samples): no RSP2 mark,
# whatever their stage has shown on air. A set may also say so itself with "on_air": false.
NOT_ON_AIR = {"T13"}
VERSION = 28
# The line after the version line: what is new in this version (replaced at each bump).
NEW_IN = NOTES["new_in"]
# Stages proven on a bench, off the air: key -> (pill text, note). Shown beside the on-air mark,
# never counted as proven on the RSP2.
BENCH = {"tx": ("Into a dummy load: proven",
                "Into a dummy load, no antenna: an HF transceiver keyed our transmitter's 110A bursts into a dummy load. "
                "The RSP2 received them and our receiver decoded them. "
                "In run 3, all four bursts decoded exactly, with the end of message found (measured). "
                "They were 2400S twice, 600S and 1200S. "
                "Signal quality was 10.5 to 11.1 dB (measured). "
                "In runs 4 and 5, every 2400S burst at normal drive also decoded exactly (measured). "
                "One burst was lost because the signal was too strong at the receiver (measured). "
                "Two fixes made this work. "
                "The transceiver's data mode was set to the upper sideband. It had been on the lower sideband with an offset. "
                "And our receiver's equaliser now looks ahead of the current symbol. "
                "Before, it could not cancel an echo that arrives ahead of the symbol. "
                "Nothing was sent on air.")}
# More bench notes for a stage, after its BENCH note: key -> [note, ...].
BENCH_EXTRA = NOTES["bench_extra"]
# On-air marks for stages not yet on air, where the plain "Not yet on the RSP2" would not say why.
AIR_WAIT = {"tx": "Not on air yet: waits for the authority to operate"}
# What the appliance must do beyond the chain above: name, state, notes. A state is one of
# REQ_LABEL. "(measured)" marks a result that was run and counted.
REQ_LABEL = {"pass": "Proven in a test", "partial": "Partly proven in a test", "none": "Not started"}
# More notes for a requirement, after its own: name -> [note, ...].
REQ_EXTRA = NOTES["req_extra"]
# Requirements that run on a radio, off the air (into dummy loads): name -> pill text. Others show "Not on a radio yet".
REQ_ON_RADIO = {"STANAG 5066 with ARQ": "On two stations, dummy loads",
                "110D Appendix A: the modem's network interface": "On two stations, dummy loads"}
REQUIREMENTS = [
    ("STANAG 5066 with ARQ", "partial",
     "The data link the message engine sends through. Built here as a 5066 node. "
     "Its client interface passes 41 of 41 code checks (measured). "
     "Two nodes pass data with ARQ over a simulated two-way radio channel at 600 bps. "
     "A 2048-byte message arrives exact with 0 %, 10 % and 30 % of frames lost (measured). "
     "It also arrives exact at a bit error rate of 1 in 10,000 (measured). "
     "Wireshark decodes the frames with 0 malformed (measured). "
     "Link set-up and tear-down, recovery after a restart, and fades on the simulated channel now work (measured). "
     "It now runs over our own 110A modem, through the modem's network interface (Appendix A, below). "
     "Two nodes and two modems: 2048 bytes arrive exact at 600S, clean, at 10 dB and at 6 dB (measured). "
     "Each transfer takes about 63 s. Simulated noise, no fading. "
     "When a burst is lost, the link now recovers in 52.6 s (was 84.9) (measured). "
     "Since 2 Dec it runs on two of our stations, over our own ALE link, into dummy loads (below). Not on air yet."),
    ("110D Appendix A: the modem's network interface", "pass",
     "The standard's way for a computer to drive the modem over a network, by TCP and by UDP. "
     "One computer at a time, as the standard says. "
     "Its conformance test passes 78 of 78 checks (measured). "
     "The modem behind it is our 110A modem. "
     "75S and 75L now pass through it too (75 bps, below). 110D is not behind it yet. "
     "It never drops receive audio now. It raises carrier detect as soon as the preamble is found. "
     "Our 5066 node runs over it (above). "
     "Since 2 Dec it is in the station's send path: on two of our stations the 5066 node sends its frames "
     "through our Appendix A transmitter, into dummy loads. Not on air yet."),
    ("3G ALE", "partial",
     "Our receiver now finds 3G ALE bursts and names their type: 39 of 39, 0 false (measured). "
     "It decodes 19 of the 39 bursts with every check passing (measured). See the 3G ALE recordings below. "
     "Not done yet: making and answering 3G calls, and no radio."),
    ("75 bps: MIL-STD-188-110A and STANAG 4415", "partial",
     "Transmit and receive at 75 bps, the slowest and most robust 110A rate. "
     "See MS-DMT's 75 bps recordings below.",
     [("done", "75S and 75L, transmit and receive. "
       "Our receiver decodes MS-DMT's own 75S and 75L reference recordings exactly, with the end of message (measured). "
       "On simulated channels, every 64-byte test message decodes exactly at -8 dB in noise and above, "
       "75S and 75L (measured). "
       "The success flag is now checked on long messages too: in a run not used for tuning, "
       "it passed 1 wrong message in 4800 decodes of 64- and 450-byte messages at -9 to -7 dB (measured). "
       "In moderate and in poor fading, every test case decoded exactly at -2 dB (75S) and -4 dB (75L) and above. "
       "That was measured before the stricter success check, and is not yet re-measured. "
       "For comparison, 150S and 300S need 0 dB in noise. "
       "A public off-air 75L test recording, decoded by our receiver, matches the published text "
       "except about 10 characters in one faded block (measured). "
       "In automatic mode, a decode as 75 bps is now refused when the preamble, read over its whole countdown, "
       "says another mode. In runs kept back from tuning, other modes passed wrongly as 75S in 9 of 500 test messages; "
       "now 0, and no 75 bps message was lost or changed (measured)."),
      ("open", "STANAG 4415. Descriptions of it (an FFI report and others) say its waveform is the 110A 75 bps waveform. "
       "That is the waveform built here. "
       "Every target below is from public descriptions of the STANAG "
       "(RapidM's 4415 page, an SWL blog post and the MARS Data Modem Primer), not from the STANAG text. "
       "The voice and co-channel test signals are our own design, because the STANAG's test conditions are not held. "
       "Results are on simulated channels (measured).",
       (("Test", "Target: bit errors", "Result", "State"),
        [("Noise at -9 dB", "Under 1 in 1000", "About 1 in 7700 (75L) and 1 in 8300 (75S). Every message synced. "
          "With the stricter success check, 30 of 48 test messages pass, 0 wrong (75L, 450 bytes)", "met"),
         ("Two equal paths 10 ms apart, fading 0.5 to 50 Hz, at -1 and 0 dB", "Under 1 in 10,000",
          "No errors at any point", "met"),
         ("0 dB, with 2 Hz and with 20 Hz fading", "Sync, and under 1 in 100,000",
          "No errors. Every message synced", "met"),
         ("Swept carrier, FSK, and up to 4 steady tones, each 40 dB stronger than the signal", "Under 1 in 10,000",
          "No errors (tone removal added)", "met"),
         ("A second 4415 signal, only 6 dB weaker", "Under 1 in 10,000", "4 of 72 test messages lost", "notmet"),
         ("Voice-like interference, 25 dB stronger", "Under 1 in 10,000",
          "About 1 in 12,000, but too few errors were counted to show it is under 1 in 10,000", "notshown")])),
      ("done", "75 bps over the modem's network interface (110D Appendix A, above), which the MARS core uses. "
       "A client sends and receives 75S and 75L through it: exact, clean and at -6 dB (measured). "
       "The modem is set to 75 bps when it is started. The interface itself has no rate choice."),
      ("done", "gale-tx writes 75S and 75L. Our receiver decodes them exactly, clean and at -5 dB (measured)."),
      ("open", "Into a dummy load: not yet. On the air: only after the authority to operate.")],
     "Limits: removal of steady tones and sweeps is built. "
     "A second 4415 signal 6 dB weaker than ours still costs some messages. "
     "At -9 dB the success check now refuses many long messages that are right. Their bytes are still delivered, "
     "marked as not passed. In a run not used for tuning, 1 of 1600 decodes at -9 dB passed wrong (measured). "
     "Finding a signal without its preamble is not built. "
     "MS-DMT decoding our 75 bps audio has not been tried."),
]
STEP_LABEL = {"done": "Done", "open": "Not yet"}
# A step table's result marks: key -> (pill class, pill text).
RESULT_LABEL = {"met": ("pass", "Met"), "notmet": ("fail", "Not met yet"), "notshown": ("partial", "Not shown yet")}
SIGNALOGIC_ID = "T13"
SIGNALOGIC_DIR = os.path.expanduser("~/.local/share/greybeard-ale/testdata/signalogic")


def from_signalogic(s):
    """A set built from Signalogic's samples: by its id, or by naming the source anywhere."""
    if str(s.get("id", "")).strip().upper() == SIGNALOGIC_ID:
        return True
    return "signalogic" in json.dumps({k: v for k, v in s.items() if k != "items"}).lower()


def drop_signalogic_audio(sets, sig_dir=SIGNALOGIC_DIR):
    """Remove every audio entry that would put Signalogic's recordings on the page.
    Returns the number of entries removed."""
    root = os.path.realpath(sig_dir)
    dropped = 0
    for s in sets:
        whole = from_signalogic(s)
        for it in s.get("items", []):
            keep = []
            for au in it.get("audio") or []:
                f = os.path.realpath(str(au.get("file", "")))
                if whole or f == root or f.startswith(root + os.sep):
                    print(f"proofs_report: {s.get('id', '?')} {it.get('name', '?')}: audio dropped "
                          "(Signalogic samples carry no right to copy)", file=sys.stderr)
                    dropped += 1
                else:
                    keep.append(au)
            if "audio" in it:
                if keep:
                    it["audio"] = keep
                else:
                    del it["audio"]
    return dropped


def relabel_unproven_speech(sets):
    """An item that is not "pass" has not been shown to decode to speech, so no audio of it
    may be labelled as speech. Its "Decoded speech" audio is renamed for what it is: the
    standard MELPe decode of its bits. Returns the number of labels changed."""
    changed = 0
    for s in sets:
        for it in s.get("items", []):
            if it.get("status") == "pass":
                continue
            m = re.search(r"(\d+) bps\s*$", str(it.get("mode", "")))
            rate = f" {m.group(1)}" if m else ""
            for au in it.get("audio") or []:
                if "speech" in str(au.get("label", "")).lower() and "not shown" not in str(au.get("label", "")):
                    au["label"] = f"Standard MELPe{rate} decode of the bits: not shown to be speech"
                    changed += 1
    return changed


def other_pill(other, key):
    """A mark for what another receiver than the RSP2 has shown on air (onair-other.json)."""
    st = other.get("stages", {}).get(key)
    if not st or not st.get("mark"):
        return ""
    return f'<span class="pill other-{esc(st.get("state", "partial"))}">{esc(st["mark"])}</span>'


def set_air_pill(onair, s):
    """The RSP2 mark for a test set, or nothing when the set is not a radio measure."""
    if s["id"] in NOT_ON_AIR or s.get("on_air") is False:
        return ""
    return air_pill(onair, SET_STAGE.get(s["id"], ""))


def air_pill(onair, key):
    st = onair.get(key, {})
    yes = st.get("proven")
    text = (st.get("mark") or "Proven on the RSP2") if yes else AIR_WAIT.get(key, "Not yet on the RSP2")
    return f'<span class="pill air-{"yes" if yes else "no"}">{esc(text)}</span>'


def word_text(hexw):
    v = int(hexw, 16)
    t = TYPES[v >> 21]
    if t == "CMD":
        return f"CMD {hexw[-6:]}"
    chars = "".join(chr(c) if 32 < c < 127 else "·" for c in ((v >> 14) & 0x7F, (v >> 7) & 0x7F, v & 0x7F))
    return f"{t} {chars}"


def words_text(hexes):
    out, i = [], 0
    while i < len(hexes):
        j = i
        while j < len(hexes) and hexes[j] == hexes[i]:
            j += 1
        out.append(word_text(hexes[i]) + (f" ×{j - i}" if j - i > 1 else ""))
        i = j
    return "  ".join(out) if out else "(nothing)"


def ale_rx(binary, wav):
    out = subprocess.run([binary, str(wav)], capture_output=True, text=True, check=True).stdout
    return [json.loads(l)["word"] for l in out.splitlines() if l.strip()]


def ale_item(name, mode, expected, got):
    found = lcs(expected, got)
    false = sum(1 for w in got if w not in expected)
    status = "pass" if found == len(expected) and not false else "partial" if found else "fail"
    it = {"name": name, "mode": mode, "status": status, "decoded": words_text(got),
          "detail": f"{found} of {len(expected)} words found, {false} false", "found": found, "sent": len(expected)}
    if status != "pass":
        it["expected"] = words_text(expected)
    return it


def set_ale_vectors(rx, vdir):
    seqs = {}
    for line in (vdir / "tx_sequences.txt").read_text().splitlines():
        p = line.split()
        if p:
            seqs[p[0]] = p[1:]
    items = []
    for v in json.loads((vdir / "manifest.json").read_text())["vectors"]:
        exp = [w for s in v["words"] for w in seqs[s]]
        items.append(ale_item(v["name"], v.get("description", ""), exp, ale_rx(rx, vdir / f"{v['name']}.wav")))
    f, s = sum(i["found"] for i in items), sum(i["sent"] for i in items)
    return {"id": "T1", "order": 10, "title": "2G ALE reference recordings",
            "what": "42 recordings of ALE calls, soundings and messages from the ale-core project, clean and in noise.",
            "decoder": "ale-rx (this repo)", "note": f"{f} of {s} words found across the set.", "items": items}


def set_join(rx, vdir, tmp):
    d = Path(tmp) / "join"
    subprocess.run([sys.executable, "-I", str(ROOT / "tests" / "make_join_vectors.py"), str(vdir), str(d)],
                   check=True, capture_output=True)
    items = []
    for line in (d / "expected.txt").read_text().splitlines():
        name, *exp = line.split()
        items.append(ale_item(name, "joined after the call began", exp, ale_rx(rx, d / f"{name}.wav")))
    return {"id": "T2", "order": 20, "title": "2G ALE, joined late",
            "what": "The same calls cut so they start mid-call, as a scanning receiver hears them.",
            "decoder": "ale-rx (this repo)", "items": items}


def set_chain(tmp):
    items = []
    for mode, rate, snr in (("2400L", 2400, 10), ("1200L", 1200, 6), ("600L", 600, 0)):
        keep = Path(tmp) / f"chain{rate}"
        r = subprocess.run([sys.executable, "-I", str(ROOT / "tests" / "chain_test.py"), "--mode", mode, "--rate", str(rate),
                            "--snr-db", str(snr), "--keep", str(keep)], capture_output=True, text=True)
        lines = [l for l in r.stdout.splitlines() if l.strip()]
        ok = r.returncode == 0 and any("MELPe bits identical" in l for l in lines)
        it = {"name": f"MELPe {rate} bps voice over 110A {mode}", "mode": f"{snr} dB signal-to-noise in 3 kHz",
              "status": "pass" if ok else "fail", "decoded": "\n".join(lines) or r.stderr.strip()[-300:], "audio": []}
        for label, f in (("Speech in", "speech_in.wav"), ("On the channel", "channel.wav"), ("Speech out", "speech_out.wav")):
            if (keep / f).exists():
                it["audio"].append({"label": label, "file": str(keep / f)})
        items.append(it)
    return {"id": "T10", "order": 40, "title": "Voice through our own 110A modem",
            "what": "Made speech is coded with MELPe, sent as a 110A signal, buried in noise, received and decoded back to speech.",
            "decoder": "m110a_rx (modem repo) and the MELPe reference coder",
            "note": "Our own transmitter and receiver: this proves the chain agrees with itself, not with another maker's radio.",
            "items": items}


def set_110d(rx, sdir):
    rows = []
    for line in (Path(sdir) / "README.md").read_text(encoding="utf-8").splitlines():
        if not line.startswith("| ") or "`" not in line:
            continue
        c = [x.strip() for x in line.strip().strip("|").split("|")]
        m = re.search(r"`([^`]*)`\s*\|\s*$", line)
        if len(c) < 12 or not c[0].isdigit() or not m:
            continue
        rows.append({"file": c[1].strip("`"), "wid": int(c[2]), "rate": c[3], "mod": c[4], "il": c[5], "variant": c[9],
                     "text": m.group(1)})

    def one(row):
        r = subprocess.run([rx, str(Path(sdir) / row["file"])], capture_output=True, text=True)
        kv = dict(l.split("=", 1) for l in r.stdout.splitlines() if "=" in l)
        text = kv.get("text", "")
        pad = len(re.findall(r"\\x00", text))
        shown = re.sub(r"(\\x00)+$", "", text) + (f"  [+ {pad} padding bytes]" if pad else "")
        right = kv.get("wid") == str(row["wid"]) and kv.get("interleaver") == row["il"]
        ok = right and text.startswith(row["text"])
        it = {"name": row["file"].rsplit(".", 1)[0],
              "mode": f"{row['rate']} bps {row['mod']}, {row['il']} interleaver" + (f", {row['variant']}" if row["variant"] else ""),
              "status": "pass" if ok else "partial" if right else "fail", "decoded": shown or "(nothing)",
              "detail": f"waveform {kv.get('wid', '?')}, {kv.get('interleaver', '?')} interleaver, end of message "
                        f"{'seen' if kv.get('eom') == '1' else 'not seen'}, {kv.get('bytes', '0')} bytes"}
        if not ok:
            it["expected"] = row["text"]
        return it

    with concurrent.futures.ThreadPoolExecutor(4) as ex:
        items = list(ex.map(one, rows))
    return {"id": "T5", "order": 60, "title": "110D Appendix D interop set",
            "what": "60 recordings from another transmitter: every 3 kHz waveform from 75 to 16000 bps, each with a known message.",
            "decoder": "m110d_rx (modem repo)", "note": "Clean audio. Noise, fading and frequency offset are being worked on.",
            "items": items}


M75_TEXT = "THE QUICK BROWN FOX JUMPS OVER THE LAZY DOG 1234567890"


def set_m75(rx, sdir, tmp):
    """MS-DMT's own 75S and 75L reference recordings, decoded by our receiver (m75_wav_rx)."""
    import wave
    items = []
    for mode in ("75S", "75L"):
        found = sorted(Path(sdir).glob(f"tx_{mode}_*.pcm"))
        if not found:
            continue
        wav = Path(tmp) / f"ms_{mode}.wav"
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(48000)
            w.writeframes(found[0].read_bytes())
        r = subprocess.run([rx, "--mode", "AUTO", str(wav)], capture_output=True, text=True)
        lines = r.stdout.splitlines()
        kv = dict(x.split("=", 1) for x in (lines[0].split() if lines else []) if "=" in x)
        hexs = next((x.strip()[4:] for x in lines if x.strip().startswith("hex=")), "")
        text = bytes.fromhex(hexs).decode("latin-1") if hexs else ""
        ok = kv.get("mode") == mode and kv.get("success") == "1" and kv.get("eom") == "1" and text == M75_TEXT
        it = {"name": f"MS-DMT {mode} reference", "mode": f"110A {mode}, 75 bps, clean",
              "status": "pass" if ok else "partial" if text else "fail", "decoded": text or "(nothing)",
              "detail": f"mode read as {kv.get('mode', '?')}, end of message "
                        f"{'seen' if kv.get('eom') == '1' else 'not seen'}, {kv.get('bytes', '0')} bytes, "
                        f"success {'reported' if kv.get('success') == '1' else 'not reported'}"}
        if not ok:
            it["expected"] = M75_TEXT
        items.append(it)
    return {"id": "T14", "order": 55, "title": "MS-DMT's 75 bps reference recordings",
            "what": "MS-DMT's own recordings of its 75S and 75L transmissions, each with a known message. "
                    "MS-DMT is another maker's 110A modem.",
            "decoder": "m75_wav_rx: our 110A receiver, 75 bps path (modem repo)",
            "note": "Recordings of a modem's output, not from a radio. Not yet heard on air.",
            "items": items}


def load_inbox(inbox):
    sets = []
    for p in sorted(Path(inbox).glob("*.json")) if Path(inbox).is_dir() else []:
        if p.name in ("onair.json", "asks.json", "onair-other.json", "onair-110a.json"):
            continue
        s = json.loads(p.read_text())
        for it in s.get("items", []):
            for a in it.get("audio", []):
                a["file"] = str((p.parent / a["file"]).resolve())
        sets.append(s)
    return sets


def esc(s):
    return html.escape(str(s), quote=True)


def set_state(s):
    st = [i["status"] for i in s["items"]]
    return "pass" if st and all(x == "pass" for x in st) else "partial" if any(x in ("pass", "partial") for x in st) else "none"


# The end of a note's first sentence: a full stop (or ! or ?), an optional closing quote or
# bracket, then a space. A decimal point ("0.857") has no space after it, so it never splits.
FIRST_SENTENCE_END = re.compile(r'[.!?]["\u201d)]?(?=\s+\S)')


def split_first(text):
    """A note as (its first sentence, the rest). The rest is "" for a one-sentence note.
    The words are not changed: first + " " + rest is the note."""
    text = str(text)
    m = FIRST_SENTENCE_END.search(text)
    if not m:
        return text, ""
    return text[:m.end()], text[m.end():].lstrip()


def note(text, cls="stage-note", tag="span", label="Notes", more=""):
    """A note that starts collapsed: a native <details>, closed by default, so it opens on a click
    without scripts. Its first sentence is the summary line and the rest opens below it. A note of
    one sentence is shown under a plain label instead, so the summary never is the whole note.
    "more" is HTML that follows the note inside the same <details> (a test set's second paragraph)."""
    head, rest = split_first(text)
    if not rest and not more:
        head, rest = label, text
    body = f'<{tag} class="{cls}">{esc(rest)}</{tag}>' if rest else ""
    return f'<details class="note"><summary>{esc(head)}</summary>{body}{more}</details>'


def render_asks(asks):
    """What is needed from outside to go further (asks.json in the inbox):
    {"title": "...", "intro": "...", "groups": [{"title": "...", "text": "...", "items": ["...", ...]}]}"""
    if not asks:
        return ""
    h = [f'<section class="asks" id="needs"><h2>{esc(asks["title"])}</h2><p class="what">{esc(asks.get("intro", ""))}</p>']
    for g in asks.get("groups", []):
        h.append(f'<h3>{esc(g["title"])}</h3>' + (f'<p>{esc(g["text"])}</p>' if g.get("text") else ""))
        if g.get("items"):
            h.append("<ol>" + "".join(f"<li>{esc(i)}</li>" for i in g["items"]) + "</ol>")
    return "".join(h) + "</section>"


def render_step_table(table):
    """A step's small table: a header row, then one row per test with its result mark (RESULT_LABEL)."""
    head, rows = table
    return ('<div class="tablebox step-table"><table><thead><tr>' + "".join(f"<th>{esc(x)}</th>" for x in head)
            + '</tr></thead><tbody>' + "".join(
                '<tr>' + "".join(f"<td>{esc(c)}</td>" for c in cells)
                + f'<td><span class="pill {RESULT_LABEL[r][0]}">{RESULT_LABEL[r][1]}</span></td></tr>'
                for *cells, r in rows) + '</tbody></table></div>')


def render_steps(steps):
    """A requirement's numbered steps, each with its mark (STEP_LABEL), and a table when it has one."""
    return '<ol class="steps">' + "".join(
        f'<li class="step {"pass" if mark == "done" else "none"}"><span class="pill">{STEP_LABEL[mark]}</span> '
        + note(text)
        + (render_step_table(t[0]) if t else "") + '</li>' for mark, text, *t in steps) + '</ol>'


def render_requirements():
    items = "".join(
        f'<li class="stage {st}{" wide" if rest else ""}"><span class="stage-name">{esc(name)}</span>'
        f'<span class="marks"><span class="pill">{REQ_LABEL[st]}</span>'
        + (f'<span class="pill bench">{esc(REQ_ON_RADIO[name])}</span>' if name in REQ_ON_RADIO
           else '<span class="pill air-no">Not on a radio yet</span>') + '</span>'
        + note(text)
        + (render_steps(rest[0]) if rest else "")
        + (note(rest[1]) if len(rest) > 1 else "")
        + "".join(note(t) for t in REQ_EXTRA.get(name, []))
        + '</li>' for name, st, text, *rest in REQUIREMENTS)
    return ('<section id="appliance"><h2>What the appliance must also do</h2>'
            '<p class="legend">These sit beside the chain. Only STANAG 5066 with ARQ and 110D Appendix A run on a radio yet, into dummy loads.</p>'
            f'<ol class="stages">{items}</ol></section>')


def render(sets, updated, onair, asks=None, suite_rows=0, other=None):
    other = other or {}
    total = sum(len(s["items"]) for s in sets)
    done = sum(1 for s in sets for i in s["items"] if i["status"] == "pass")
    by = {s["id"]: s for s in sets}

    def stage(key, name, ids, text):
        st = ("none" if not any(i in by for i in ids) else
              "pass" if all(set_state(by[i]) == "pass" for i in ids if i in by) else
              "partial" if any(set_state(by[i]) != "none" for i in ids if i in by) else "none")
        ev = onair.get(key, {}).get("evidence")
        oev = other.get("stages", {}).get(key, {}).get("evidence")
        return (f'<li class="stage {st}"><span class="stage-name">{esc(name)}</span>'
                f'<span class="marks"><span class="pill">{STAGE_LABEL[st]}</span>{air_pill(onair, key)}'
                f'{other_pill(other, key)}'
                + (f'<span class="pill bench">{esc(BENCH[key][0])}</span>' if key in BENCH else "")
                + '</span>' + note(text)
                + (note(BENCH[key][1]) if key in BENCH else "")
                + "".join(note(t) for t in BENCH_EXTRA.get(key, []))
                + (note(f"On air: {ev}", label="On air") if ev else "")
                + (note(f"On air, second receiver: {oev}", label="On air, second receiver") if oev else "") + '</li>')

    on_rsp2 = sum(1 for k, *_ in STAGES if onair.get(k, {}).get("proven"))

    h = [f'<header><h1>Skywave to Bit Proofs</h1>'
         f'<p class="lede">What each stage of the chain has decoded from the test files we hold: the text, or the audio to play.</p>'
         f'<p class="meta">Version {VERSION}. Updated {esc(updated)}. {done} of {total} files decoded. '
         f'{on_rsp2} of {len(STAGES)} stages proven on the RSP2 receiver.</p>'
         + f'<p class="meta">{esc(NEW_IN)}</p>'
         + (f'<p class="meta">One command re-runs {suite_rows} measures across the chain. '
            'It flags any that get worse.</p>' if suite_rows else '') + '</header>']
    h.append('<section><h2>The chain, in signal order</h2>'
             '<p class="legend">Each stage carries two marks: what the test files prove, and whether the RSP2 receiver '
             'has proven it on air, from the antenna. '
             + (f'{esc(other["receiver"])} ' if other.get("receiver") else "")
             + '"(measured)" marks a result we ran and counted.</p><ol class="stages">'
             + "".join(stage(*s) for s in STAGES) + '</ol></section>')
    h.append(render_requirements())
    rows = "".join(
        f'<tr class="{set_state(s)}"><td><a href="#{esc(s["id"].lower())}">{esc(s["title"])}</a></td>'
        f'<td class="num">{sum(1 for i in s["items"] if i["status"] == "pass")} of {len(s["items"])}</td>'
        f'<td><span class="pill">{STAGE_LABEL[set_state(s)]}</span></td>'
        f'<td>{set_air_pill(onair, s) or "Not a radio test"}</td></tr>' for s in sets)
    h.append('<section><h2>Test sets</h2><div class="tablebox"><table><thead><tr><th>Set</th><th>Files decoded</th>'
             f'<th>On files</th><th>On the RSP2</th></tr></thead><tbody>{rows}</tbody></table></div>'
             '<p class="controls"><label for="only-open"><input type="checkbox" id="only-open"> '
             'Show only what is not decoded yet</label></p></section>')
    h.append(render_asks(asks))
    for s in sets:
        n = len(s["items"])
        ok = sum(1 for i in s["items"] if i["status"] == "pass")
        has_audio = any(i.get("audio") for i in s["items"])
        body = []
        for i in s["items"]:
            r = [f'<article class="row {esc(i["status"])}" data-status="{esc(i["status"])}"><div class="row-head">'
                 f'<h3>{esc(i["name"])}</h3><span class="mode">{esc(i.get("mode", ""))}</span>'
                 f'<span class="pill">{LABEL[i["status"]]}</span></div>']
            if i.get("decoded"):
                r.append(f'<pre class="decoded">{esc(i["decoded"])}</pre>')
            if i.get("expected"):
                r.append(f'<p class="expected">Expected: <code>{esc(i["expected"])}</code></p>')
            if i.get("audio"):
                r.append('<div class="audios">' + "".join(
                    f'<figure class="audio"><figcaption>{esc(a["label"])}</figcaption>'
                    f'<audio controls preload="none" src="{esc(a["src"])}"></audio></figure>' for a in i["audio"]) + '</div>')
            if i.get("detail"):
                r.append(f'<p class="detail">{esc(i["detail"])}</p>')
            body.append("".join(r) + "</article>")
        opened = " open" if (has_audio or n <= 12) else ""
        h.append(f'<section class="set" id="{esc(s["id"].lower())}"><div class="set-head"><h2>{esc(s["title"])}</h2>'
                 f'<span class="score">{ok} of {n} decoded</span>{set_air_pill(onair, s)}</div>'
                 + (note(s.get("what", ""), "what", "p",
                         more=f'<p class="what">{esc(s["note"])}</p>' if s.get("note") else "")
                    if s.get("what") or s.get("note") else "")
                 + f'<p class="decoder">Decoder: {esc(s.get("decoder", "none"))}</p>'
                 f'<details class="files"{opened}><summary>{"The" if n > 1 else "The one"} {n if n > 1 else ""} file{"s" if n > 1 else ""}</summary>'
                 f'<div class="rows">{"".join(body)}</div></details></section>')
    h.append('<footer>The rows are test files only. What the receivers have heard on air is shown as counts: '
             'the traffic itself carries channel and station data that stays off this page.</footer>')
    return "\n".join(h)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "local" / "proofs"))
    ap.add_argument("--inbox", default=os.path.expanduser("~/.local/share/greybeard-ale/proofs-inbox"))
    ap.add_argument("--ale-rx", default=str(ROOT / "build" / "ale-rx"))
    ap.add_argument("--vectors", default=str(ROOT / "sources" / "external" / "wave-owl__ale-core" / "vectors"))
    ap.add_argument("--m110d-rx")
    ap.add_argument("--m110d-set")
    ap.add_argument("--m75-rx")
    ap.add_argument("--m75-set")
    ap.add_argument("--no-chain", action="store_true")
    ap.add_argument("--signalogic-dir", default=SIGNALOGIC_DIR,
                    help="Signalogic's test data: no audio from here goes on the page")
    a = ap.parse_args()
    if not Path(a.vectors).exists() and not (ROOT / "sources").exists():
        raise SystemExit("proofs_report: sources/ not present: pass --vectors DIR (the wave-owl vectors)")
    out = Path(a.out)
    (out / "audio").mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        sets = [set_ale_vectors(a.ale_rx, Path(a.vectors)), set_join(a.ale_rx, Path(a.vectors), tmp)]
        if not a.no_chain:
            sets.append(set_chain(tmp))
        if a.m110d_rx and a.m110d_set:
            sets.append(set_110d(a.m110d_rx, a.m110d_set))
        if a.m75_rx and a.m75_set:
            sets.append(set_m75(a.m75_rx, a.m75_set, tmp))
        inbox = load_inbox(a.inbox)
        sets = [s for s in sets if s["id"] not in {x["id"] for x in inbox}] + inbox
        sets.sort(key=lambda s: s.get("order", 999))
        drop_signalogic_audio(sets, a.signalogic_dir)
        relabel_unproven_speech(sets)
        files = {}
        for s in sets:
            for i in s["items"]:
                for k, au in enumerate(i.get("audio", [])):
                    slug = re.sub(r"[^a-z0-9]+", "-", f"{s['id']}-{i['name']}-{au['label']}".lower()).strip("-")
                    dst = out / "audio" / f"{slug}.wav"
                    shutil.copyfile(au["file"], dst)
                    au["src"] = f"audio/{slug}.wav"
                    files[au["src"]] = str(dst)
                    del au["file"]
    updated = time.strftime("%d %b %Y", time.gmtime())
    onair_path = Path(a.inbox) / "onair.json"
    onair = json.loads(onair_path.read_text()).get("stages", {}) if onair_path.exists() else {}
    a110_path = Path(a.inbox) / "onair-110a.json"
    if a110_path.exists():
        onair.update(json.loads(a110_path.read_text()).get("stages", {}))
    asks_path = Path(a.inbox) / "asks.json"
    asks = json.loads(asks_path.read_text()) if asks_path.exists() else None
    other_path = Path(a.inbox) / "onair-other.json"
    other = json.loads(other_path.read_text()) if other_path.exists() else {}
    base = ROOT / "tests" / "baseline.json"
    suite_rows = len(json.loads(base.read_text()).get("rows", {})) if base.exists() else 0
    page = (HERE / "proofs_page.html").read_text().replace("{{CONTENT}}", render(sets, updated, onair, asks, suite_rows, other))
    (out / "index.html").write_text(page)
    (out / "proofs.json").write_text(json.dumps({"version": VERSION, "updated": updated, "onair": onair, "onair_other": other,
                                             "bench": {k: {"mark": m, "note": t} for k, (m, t) in BENCH.items()},
                                             "requirements": [{"name": n, "state": st, "note": t,
                                                               "steps": [{"mark": m, "text": x, **({"table": {"head": list(t[0][0]), "rows": [
                                                                   {"cells": list(c), "result": RESULT_LABEL[rr][1]}
                                                                   for *c, rr in t[0][1]]}} if t else {})}
                                                                         for m, x, *t in r[0]] if r else [],
                                                               "limits": r[1] if len(r) > 1 else ""}
                                                              for n, st, t, *r in REQUIREMENTS],
                                             "sets": sets}, indent=1))
    (out / "files.json").write_text(json.dumps(files, indent=1))
    for s in sets:
        print(f"{s['id']:4s} {sum(1 for i in s['items'] if i['status'] == 'pass'):3d} of {len(s['items']):3d}  {s['title']}")
    print(f"page {out / 'index.html'} ({len(page) // 1024} KB), {len(files)} audio file(s)")


if __name__ == "__main__":
    main()
