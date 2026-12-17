#!/bin/bash
set -eu
n=$1
i=$2
do-compute push "$n" "$TMPDIR/proof/" /scratch/final/
do-compute run "$n" "cd final && bash proof.sh $i"
do-compute pull "$n" /scratch/final/results/ ./
