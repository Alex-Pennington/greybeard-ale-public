#!/bin/bash
# From round2, stage only the review scripts and the two source versions.
set -eu
dst="${TMPDIR:?}/ablation"
mkdir -p "$dst"
git -C "$(git rev-parse --show-toplevel)" archive --format=tar.gz 90530e05:third_party/m110-modem > "$dst/fix.tgz"
git show a8380346:third_party/m110-modem/src/m110d/appd_rx.h > "$dst/base.h"
cp ../review/build.sh "$dst/"
sed '/for i,blocks in enumerate/a\        if i not in (4,5): continue' ../review/drop.py > "$dst/drop.py"
sed -e '/^def jobs():/,/^def run(/{ /^def run(/!d; }' \
    -e 's/24300000+w\*10000+s/10000+100*w+s/' \
    -e 's/range(1,7)/(4,5)/' \
    -e '/^if __name__/,$d' ../review/run.py > "$dst/run.py"
cat >> "$dst/run.py" <<'PY'
if __name__=='__main__':
    part,count=map(int,sys.argv[1:])
    jobs=[('control-D',w,s,600) for s in [*range(201,231),*range(6501,6531)]
          for w in (1,2,3,4,6,8)]
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda j:run(*j),jobs[part::count]))
PY
sed -e 's/variants=\["base","fix"\]/variants=["base","fix","drop4","drop5"]/' \
    -e 's/todo\[int(sys.argv\[1\])::3\]/todo[1+int(sys.argv[1])::int(sys.argv[2])]/' \
    -e 's/payload=\[random.Random(243000000+seed\*2+i).randbytes(n)/payload=[clear_marker(random.Random(243000000+seed*2+i).randbytes(n))/' \
    ../review/stream.py > "$dst/stream.py"
sed -e "s/('base','fix')/('base','fix','drop4','drop5')/" \
    -e 's/fields\[1\]/fields[-1]/g;s/out\["changed"\]/    out[rx+"_changed"]/' ../review/bench.py > "$dst/bench.py"
