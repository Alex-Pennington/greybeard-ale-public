set -eu
cmake --build build -j8 --target test_appd_preamble m110_lan
for t in sweep turn; do
    rc=0
    python3 -I -B modem/test/110d/long.py build/bin/m110d_tx build/bin/m110d_chan ./base "$t" || rc=$?
    echo "base $t status $rc"
done
ctest --test-dir build -L 110d
