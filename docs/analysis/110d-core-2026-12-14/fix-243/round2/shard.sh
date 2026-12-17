#!/bin/bash
set -eu
n=$1
i=$2
do-compute up "$n" --job "110D BER runs" --by fix-243-round2-1214 --size c-8 --ttl 3h
do-compute push "$n" "$TMPDIR/ablation/" /scratch/
do-compute run "$n" "bash build.sh > build.log 2>&1 && python3 drop.py >> build.log 2>&1 && python3 run.py $i 5 > poor.jsonl && python3 stream.py $i 5 > stream.jsonl"
