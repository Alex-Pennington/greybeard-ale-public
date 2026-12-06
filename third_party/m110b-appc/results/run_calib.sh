#!/bin/sh
# Calibration set for the clean flag: tuning seeds 1-30 only (final numbers use other seeds).
B=$(dirname "$0")/../build
for ch in awgn good moderate poor; do
  $B/appc_sim --modes 3200S,4800S,6400S,8000S,9600S,3200L,4800L,6400L,8000L,9600L --channels $ch \
    --snr 3,6,9,12,15,18,21,24,27,30,33 --trials 30 --seed 1 --threads 4 --records 2>>results/calib_records.jsonl \
    >>results/calib_points.jsonl
done
