set -eu
sed -e '/^if sys.argv/,$d' -e 's/else \[-1,.2,.6,2\]/else [-1,.6]/' -e "s/\['--stream'\]/['--stream','-v']/" -e 's/stderr=sp.DEVNULL/stderr=None/' -e '/rx=re.sub/i\                    print(v, gap, i, {k:v for k,v in out.items() if k in (b"acquired",b"wid",b"wid_checksum",b"eom",b"blocks",b"probe_quality",b"reencode_agree")},file=sys.stderr)' traffic.py >one.py
echo 'case(next(j for j in todo if j[-1]==15392))' >>one.py
python3 one.py >replay.jsonl 2>trace.log
