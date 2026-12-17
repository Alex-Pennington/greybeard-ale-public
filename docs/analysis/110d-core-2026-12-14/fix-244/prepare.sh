set -eu
dst=${TMPDIR:?}/proof
mkdir -p "$dst"
git -C "$(git rev-parse --show-toplevel)" archive --format=tar.gz HEAD:third_party/m110-modem > "$dst/fix.tgz"
git show a7a9d866:third_party/m110-modem/src/m110d/appd_rx.h > "$dst/base.h"
cp build.sh jobs.py run.py traffic.py proof.sh replay.sh "$dst/"
