#!/bin/sh
# Final numbers: held-out seeds 200001-200100 (second held-out set, after the gate margin was added) (never used for tuning), 100 trials per point.
B=$(dirname "$0")/../build
for ch in awgn good moderate poor; do
  $B/appc_sim --modes 3200S,4800S,6400S,8000S,9600S,3200L,4800L,6400L,8000L,9600L --channels $ch \
    --snr 9,15,21,27,33 --trials 100 --seed 200001 --threads 4 --records 2>>results/heldout2_records.jsonl \
    >>results/heldout2_points.jsonl
done
