# Run from the assigned worktree. Start only with 3, 4 and 6 free.
set -eu
r=docs/analysis/110d-core-2026-12-14/fix-243/review
do-compute budget
git archive --format=tar.gz 60e0f7e4:third_party/m110-modem > "$TMPDIR/fix.tgz"
git show a8380346:third_party/m110-modem/src/m110d/appd_rx.h > "$TMPDIR/base.h"
host() (
    set -eu
    n=$1
    i=$2
    do-compute up "$n" --job "110D BER runs" --by review-243-fix-1214 --size c-8 --ttl 12h
    trap 'do-compute down "$n"' EXIT
    for p in "$TMPDIR/fix.tgz" "$TMPDIR/base.h" "$r"/{build.sh,run.py,stream.py,bench.py,matrix.sh,drop.py,next.sh,audit.py}; do
        do-compute push "$n" "$p" /scratch/
    done
    do-compute run "$n" 'bash build.sh'
    if [ "$n" = 3 ]; then
        do-compute push 3 ~/claude/interop-110D-AppD-2026-09-08/ /scratch/ref/
        do-compute run 3 'python3 bench.py > bench.jsonl && wc -l bench.jsonl'
    fi
    do-compute run "$n" "python3 run.py $i 3 8 A E clean pair static > first.jsonl"
    do-compute run "$n" "bash next.sh $i"
    if [ "$n" = 4 ]; then
        do-compute run 4 'python3 stream.py replay > replay.jsonl'
        do-compute pull 4 /scratch/replay.jsonl "$r/"
    fi
    for t in first hour white stream drops controls; do
        do-compute pull "$n" "/scratch/$t.jsonl" "$r/$t$n.jsonl"
    done
    do-compute pull "$n" /scratch/audit.log "$r/audit$n.log"
    if [ "$n" = 3 ]; then
        for t in bench.jsonl details.jsonl base.csv fix.csv; do
            do-compute pull 3 "/scratch/$t" "$r/"
        done
    fi
)
host 3 0 & a=$!
host 4 1 & b=$!
host 6 2 & c=$!
rc=0
for pid in "$a" "$b" "$c"; do wait "$pid" || rc=1; done
do-compute report | grep review-243-fix-1214
[ "$rc" = 0 ]
cd "$r"
sed -i 's/\r$//' base.csv fix.csv
cmp base.csv fix.csv
python3 -B tables.py > tables.md
