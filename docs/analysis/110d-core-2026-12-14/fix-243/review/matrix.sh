set -eu
python3 bench.py > details.jsonl
for v in base fix; do
    python3 modem/test/110d/channel.py --matrix all --jobs 8 --rx "./$v" --chan build/bin/m110d_chan --set ref --csv "$v.csv" > "$v.log"
done
