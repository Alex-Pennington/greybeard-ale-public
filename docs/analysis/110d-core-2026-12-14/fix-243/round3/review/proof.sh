set -eu
i=$1
mkdir -p results
bash build.sh >build.log 2>&1
if [ "$i" = 0 ]; then
    (
        cmake --build build -j8 --target m110d_rx test_appd_preamble m110_lan
        for test in poor stream; do
            python3 -I -B modem/test/110d/long.py build/bin/m110d_tx build/bin/m110d_chan ./base "$test" || echo "base $test failed"
        done
        ctest --test-dir build -L 110d --output-on-failure
    ) >results/tests.log 2>&1 || echo "Check tests"
fi
python3 audit.py "$i" 8 2>results/audit$i.log
python3 run.py "$i" 8 8 poor hour below >results/bursts$i.jsonl 2>>results/audit$i.log
wc -l results/*.jsonl
