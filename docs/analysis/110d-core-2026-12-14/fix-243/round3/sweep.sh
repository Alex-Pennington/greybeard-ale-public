#!/bin/bash
# Separate the D.6.5 SNR from WID 10's Table D-LXIV SNR.
set -eu
sed 's/snr=30 if offset/snr=24 if group=="sweep" else 30 if offset/' run.py > sweep.py
python3 sweep.py 0 1 6 sweep >results/d65.jsonl 2>results/d65.log
wc -l results/d65.jsonl
