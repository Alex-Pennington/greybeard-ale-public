set -eu
i=$1
python3 run.py "$i" 3 8 white > white.jsonl
python3 run.py "$i" 3 6 hour > hour.jsonl
if [ "$i" = 0 ]; then bash matrix.sh; fi
python3 stream.py "$i" > stream.jsonl
python3 drop.py
python3 run.py "$i" 3 8 D > drops.jsonl
python3 audit.py "$i" > controls.jsonl 2> audit.log
