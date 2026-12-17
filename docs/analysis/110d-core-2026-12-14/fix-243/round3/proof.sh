#!/bin/bash
set -eu
i=$1
mkdir -p results
bash build.sh >build.log 2>&1
if [ "$i" = 0 ]; then
    (
        set +e
        cmake --build build -j8 --target m110d_rx test_appd_preamble m110_lan
        build/bin/m110d_rx --selftest
        build/bin/m110d_chan --selftest
        time python3 -I -B modem/test/110d/long.py build/bin/m110d_tx build/bin/m110d_chan ./base poor
        ctest --test-dir build -L 110d
    ) >results/tests.log 2>&1 || echo "Check test log"
fi
python3 audit.py "$i" 5 2>results/audit$i.log
python3 stream.py "$i" 5 >results/stream$i.jsonl
python3 run.py "$i" 5 8 poor white hour offset pair sweep >results/bursts$i.jsonl 2>>results/audit$i.log
wc -l results/*.jsonl
