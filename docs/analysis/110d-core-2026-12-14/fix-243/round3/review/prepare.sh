set -eu
(cd .. && bash prepare.sh)
dst=$TMPDIR/proof
git show 60e0f7e4:third_party/m110-modem/src/m110d/appd_rx.h > "$dst/one.h"
cp jobs.py proof.sh "$dst/"
sed -i '/^    snr=/a\    if group=="below": snr-=3
/^        variants=/a\        if group=="below": variants.extend(["base","one"])
' "$dst/run.py"
cat >>"$dst/build.sh" <<'BUILD'
cp one.h modem/src/m110d/appd_rx.h
cmake --build build -j8 --target m110d_rx
cp build/bin/m110d_rx one
cp fix.h modem/src/m110d/appd_rx.h
BUILD
