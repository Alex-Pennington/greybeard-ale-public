set -eu
bash build.sh >build.log 2>&1
sed -i '/r.end_sym = recs.back().pos + K;/a\        std::fprintf(stderr,"frames=%d block=%d end_sym=%ld input=%d\\n", nframes, ip->frames, (long)r.end_sym, (int)r.end_by_input);
 /int first_low = 0;/a\        for (int i=kMinSupport-12; i<M && i<kMinSupport+48; ++i) if(i>0) std::fprintf(stderr,"M=%d j=%d fit=%.6f cutoff=%.6f need=%d\\n",M,i,qfit[i],fit_end,low_fits);
 /eq.nprobes = first_low +/a\                std::fprintf(stderr,"first_low=%d confirmed=%d retained=%d\\n",first_low,j,eq.nprobes);
' modem/src/m110d/appd_rx.h
sed -i '/floor_ = scan_ = std::min(std::max(stop/a\        std::fprintf(stderr,"ds=%lld es=%lld resume=%lld\\n",ds,es,(long long)floor_);' modem/src/m110d/appd_stream.h
cmake --build build -j8 --target m110d_rx >>build.log 2>&1
cp build/bin/m110d_rx trace
sed -e '/^todo=/,$d' -e 's/\[-1,.2,.6,2\]/[.2]/' -e 's/stderr=sp.DEVNULL/stderr=None/' stream.py >one.py
echo 'variants=["trace"]; case((2,200,False,True,6140))' >>one.py
python3 one.py >trace.jsonl 2>trace.log
