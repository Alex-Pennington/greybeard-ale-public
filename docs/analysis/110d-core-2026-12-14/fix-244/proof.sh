set -eu
i=$1
mkdir -p results
bash build.sh >build.log 2>&1
if [ "$i" = 0 ]; then
    (
        set +e
        cmake --build build -j8 --target m110d_rx test_appd_preamble m110_lan
        build/bin/m110d_rx --selftest
        echo "rx status $?"
        build/bin/m110d_chan --selftest
        echo "chan status $?"
        for test in sweep turn; do
            python3 -I -B modem/test/110d/long.py build/bin/m110d_tx build/bin/m110d_chan ./base "$test"
            echo "base $test status $?"
        done
        ctest --test-dir build -L 110d
        echo "ctest status $?"
    ) >results/tests.log 2>&1
fi
if [ "$i" = 1 ]; then
    python3 run.py 0 1 6 hour random length offset limit >results/sweep.jsonl 2>results/markers.log
fi
python3 run.py "$i" 10 8 poor white pair >results/bursts$i.jsonl 2>results/audit$i.log
python3 traffic.py matrix "$i" 10 >results/traffic$i.jsonl
wc -l results/*.jsonl
