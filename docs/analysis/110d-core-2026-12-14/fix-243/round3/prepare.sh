#!/bin/bash
# Run from round3. Reuse the review's scoring and marker audit.
set -eu
dst="${TMPDIR:?}/proof"
mkdir -p "$dst"
git -C "$(git rev-parse --show-toplevel)" archive --format=tar.gz HEAD:third_party/m110-modem > "$dst/fix.tgz"
git show a8380346:third_party/m110-modem/src/m110d/appd_rx.h > "$dst/base.h"
cp ../review/build.sh jobs.py proof.sh "$dst/"
sed '/^def jobs():/,/^def run(/{ /^def run(/!d; }
     /^def run(/i from jobs import jobs
     /if group.startswith/d; s/^        data=clear_marker/    data=clear_marker/
     /sp.run(.*m110d_chan/s/,src,td/]+(["--sweep","75:3.5"] if group=="sweep" else [])+[src,td/
' ../review/run.py > "$dst/run.py"
sed 's/::3/::int(sys.argv[2])/; /        run(/d' ../review/audit.py > "$dst/audit.py"
sed -e '/^if sys.argv/,$d' -e 's/\[-1,.2,.6,2\]/([.1,.2,.3,.4] if seed>=7000 else [-1,.2,.6,2])/' ../review/stream.py > "$dst/stream.py"
cat >> "$dst/stream.py" <<'PY'
todo=todo[1:]+[(2,200,False,True,s) for s in range(7501,7509)]
with ThreadPoolExecutor(8) as pool:
    list(pool.map(case,todo[int(sys.argv[1])::int(sys.argv[2])]))
PY
