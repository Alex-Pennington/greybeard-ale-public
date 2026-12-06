"""Write the proofs set T13 from the saved comparison table: our MELPe coder's output against
an independent maker's published decodes of the same speech. Measurements only, no audio."""
import csv
import json
import os

SRC = os.path.expanduser("~/.local/share/greybeard-ale/testdata/signalogic/cmp.tsv")
INBOX = os.path.expanduser("~/.local/share/greybeard-ale/proofs-inbox")
NAMES = {"eng_m": "English, male", "eng_f": "English, female", "eng1_m": "English, male (long)",
         "eng1_f": "English, female (long)", "fr_m": "French, male", "fr_f": "French, female",
         "ch_m": "Chinese, male", "ch_f": "Chinese, female", "nsa_m": "NSA test vector, male",
         "nsa_m_short": "NSA test vector, male (short cut)", "nsa_f": "NSA test vector, female",
         "car": "English in car noise", "white": "English in white noise", "wbn": "Speech in wideband noise",
         "street": "Speech in street noise"}


def near(value, limit, places):
    """Digits enough that the shown value and its verdict agree: one more place when the value
    would round onto its limit."""
    while places < 3 and round(value, places) == round(limit, places) and value != limit:
        places += 1
    return places


PAIRS = [("ours2400.nonpp~their MELPe2400", "MELPe 2400 bps", 4.0),
         ("ours2400.npp~their MELPe2400+NPP", "MELPe 2400 bps with noise preprocessor", 4.0),
         ("ours1200.nonpp~their MELPe1200", "MELPe 1200 bps", 4.5)]

rows = list(csv.DictReader(open(SRC), delimiter="\t"))
items = []
for suffix, mode, limit in PAIRS:
    for r in rows:
        sample, _, pair = r["label"].partition("|")
        if pair != suffix:
            continue
        ident = float(r["identical"]) >= 0.999999
        len_diff = int(float(r["len_diff"]))
        lag = float(r["env_lag_ms"])
        sd = float(r["band_sd_db"])
        pitch = float(r["f0_within5pct"])
        n = int(float(r["len_b"]))
        if ident:
            status, text = "pass", f"Identical to their file, sample for sample ({n} samples)."
        else:
            ok = len_diff == 0 and abs(lag) <= 5 and sd <= limit
            status = "pass" if ok else "partial"
            sdp = near(sd, limit, 1)
            lagp = near(abs(lag), 5, 0)
            text = (("Same length as their file. " if len_diff == 0 else
                     f"Length differs by {abs(len_diff)} samples (their published original looks cut differently "
                     f"from the one they coded). ")
                    + f"Delay between the two: {lag:+.{lagp}f} ms. "
                    + f"Spectral distance {sd:.{sdp}f} dB (limit {limit:.{sdp}f}). "
                    + f"Pitch agrees on {100 * pitch:.0f} % of frames.")
        items.append({"name": NAMES.get(sample, sample), "mode": mode, "status": status, "decoded": text})

out = {"id": "T13", "order": 45, "title": "MELPe coder against an independent maker's samples",
       "what": "Signalogic publishes speech samples with their own MELPe decodes. Each of their inputs goes through "
               "our MELPe coder, and our decoded speech is compared with theirs.",
       "decoder": "MELPe reference coder (private build)",
       "note": "This set shows measurements, not audio: their page gives no right to copy the recordings. "
               "A pass means the same length, a delay of 5 ms or less, and a spectral distance within the "
               "limit. Different builds of the "
               "coder are not expected to match sample for sample; one file does.",
       "items": items}
os.makedirs(INBOX, exist_ok=True)
tmp = os.path.join(INBOX, "t13.json.tmp")
json.dump(out, open(tmp, "w"), indent=1)
os.replace(tmp, os.path.join(INBOX, "t13.json"))
print(len(items), "items;", sum(i["status"] == "pass" for i in items), "pass;",
      sorted({r["label"].partition("|")[0] for r in rows}))
for i in items:
    if i["status"] != "pass" or "Identical" in i["decoded"]:
        print(" ", i["name"], "|", i["mode"], "|", i["status"], "|", i["decoded"][:110])
