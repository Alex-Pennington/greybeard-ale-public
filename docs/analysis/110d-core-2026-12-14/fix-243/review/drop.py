from pathlib import Path
import subprocess as sp
import shutil

src=Path('modem/src/m110d/appd_rx.h')
fix=Path('fix.h').read_text().splitlines(True)
base=Path('base.h').read_text().splitlines(True)
# Inclusive ranges in the two versions. Keep is_long for the remaining changes.
ranges=[[(911,912,911,912)],[(1312,1313,1312,1313)],
        [(1332,1338,1332,1335),(1355,1357,1352,1354)],
        [(1476,1476,1470,1470)],[(1666,1666,1660,1660)],
        [(1695,1711,1689,1702)]]
try:
    for i,blocks in enumerate(ranges,1):
        lines=fix.copy()
        for a,b,c,d in reversed(blocks):
            lines[a-1:b]=base[c-1:d]
        src.write_text(''.join(lines))
        sp.run(['cmake','--build','build','-j8','--target','m110d_rx'],check=True)
        shutil.copy('build/bin/m110d_rx','drop'+str(i))
finally:
    src.write_text(''.join(fix))
