set -eu
sed -e "s/('base','fix')/('base','one','fix')/" \
    -e "s/else \['--stream'\]/else ['-v','--stream']/" \
    -e '/raw=sp.check_output/c\                with open(f"results/trace{s}-{v}.log","wb") as log:\n                    raw=sp.check_output(cmd,stdin=feed,stderr=log)' \
    -e "/^if __name__/,$ d" ends.py >replay.py
cat >>replay.py <<'PY'
with ThreadPoolExecutor(8) as pool:
    list(pool.map(case,[(s,1,False,'poor',200,.2) for s in range(20100,20108)]))
PY
python3 replay.py >results/replay.jsonl
