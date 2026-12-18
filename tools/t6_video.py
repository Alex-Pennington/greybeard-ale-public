#!/usr/bin/env python3 -I
# SPDX-License-Identifier: GPL-3.0-or-later
"""T6 video: from one recorded run (tools/t6_record.sh) to subtitles and one side-by-side MP4.

    t6_video.py stamp                 stdin to stdout, each line stamped with this host's clock (the record script's)
    t6_video.py audio RUN OUTDIR      OUTDIR/audio-<station>.wav from the taps' RTP records, on the run's clock
    t6_video.py align RUN OUTDIR      the stations' clock error from the audio itself (offsets.json); run after audio
    t6_video.py subs RUN OUTDIR       OUTDIR/<station>.vtt and video.ass from leg.log, the state taps and the key log
    t6_video.py build RUN OUTDIR [LEG.log]   audio, subs, then the video: both kiosks side by side, audio of Gangleri on the left
                                      and Har on the right, subtitles burned in under each half, a t + mm:ss clock

Every time is on the host that ran the recorder: a station's own clock minus the offset t6_record.sh measured over ssh
(the mean of the offsets before and after the run). The stage line under a station is the menu's own step or section
name from leg.log; the lines below it are states from the core's ale_calls and list, the key service's key log, with
MIL-STD-188-141B's names for the ALE stages. No text here is made up about a station: a state it never reported is not shown.
"""
import bisect
import json
import os
import re
import struct
import subprocess
import sys
import time

STATIONS = ('gangleri', 'har')
RATE = 48000
FPS = 2
PANEL_W, PANEL_H, HEAD_H, BAND_H = 960, 720, 60, 240
CANVAS_W, CANVAS_H = 2 * PANEL_W, HEAD_H + PANEL_H + BAND_H
DISPLAY = {(1280, 1024): 'gangleri', (1920, 1080): 'har'}
GAP_S = 10.0       # a kiosk with no new picture for this long is marked on its panel
HOLD_S = 8.0       # how long a reported state stays on screen
FONT = 'DejaVu Sans'


def stamp():
    for line in sys.stdin:
        sys.stdout.write(f'{time.time():.3f} {line}')
        sys.stdout.flush()


# ---- the run ------------------------------------------------------------------------------------------------

def load_meta(run):
    m = json.load(open(os.path.join(run, 'meta.json')))
    off = {}
    for st in STATIONS:
        xs = [m[k][st]['offset_s'] for k in ('clock_before', 'clock_after') if st in m.get(k, {})]
        off[st] = sum(xs) / len(xs) if xs else 0.0
    m['offset'] = off
    return m


# ---- audio --------------------------------------------------------------------------------------------------

def read_rtp(path):
    """[(wall, ts, seq, payload)] from rtp_tap.py's records."""
    out = []
    data = open(path, 'rb').read()
    i, n = 0, len(data)
    while i + 16 <= n:
        wall, ts, seq, ln = struct.unpack('>dIHH', data[i:i + 16])
        if i + 16 + ln > n:
            break
        out.append((wall, ts, seq, data[i + 16:i + 16 + ln]))
        i += 16 + ln
    return out


def build_wav(run, st, meta, seconds, out=None):
    """RUN/audio-<st>.wav: the receive audio on the run's clock, silence where the stream had none."""
    import numpy as np
    pk = read_rtp(os.path.join(run, f'audio-{st}.rtp'))
    total = int(seconds * RATE)
    buf = np.zeros(total, dtype=np.int16)
    off, start = meta['offset'][st], meta['start']
    # segments: a timestamp step the sequence numbers do not explain starts a new one (a stream restart)
    segs, cur, prev = [], [], None
    seen = set()
    for wall, ts, seq, pay in pk:
        if (seq, ts) in seen:
            continue
        seen.add((seq, ts))
        if prev is not None:
            dseq = (seq - prev[2]) & 0xFFFF
            dts = (ts - prev[1]) & 0xFFFFFFFF
            if dseq > 2000 or abs(dts - dseq * (len(prev[3]) // 2)) > 2 * RATE // 100:
                segs.append(cur)
                cur = []
        cur.append((wall, ts, pay))
        prev = (wall, ts, seq, pay)
    if cur:
        segs.append(cur)
    placed = 0
    for seg in segs:
        if len(seg) < 5:
            continue
        ts0 = seg[0][1]
        rel = [((ts - ts0) & 0xFFFFFFFF) / RATE for _, ts, _ in seg]
        anchors = sorted((wall - off - start) - r for (wall, _, _), r in zip(seg, rel))
        base = anchors[len(anchors) // 20]       # the 5th percentile: the least delayed packets
        for (wall, ts, pay), r in zip(seg, rel):
            a = np.frombuffer(pay[:len(pay) // 2 * 2], dtype='>i2')
            p = int(round((base + r) * RATE))
            if p < 0 or p + len(a) > total:
                continue
            buf[p:p + len(a)] = a
            placed += len(a)
    path = os.path.join(out or run, f'audio-{st}.wav')
    with open(path, 'wb') as f:
        f.write(b'RIFF' + struct.pack('<I', 36 + buf.nbytes) + b'WAVEfmt ' + struct.pack('<IHHIIHH', 16, 1, 1, RATE, RATE * 2, 2, 16)
                + b'data' + struct.pack('<I', buf.nbytes) + buf.tobytes())
    return path, placed / RATE


# ---- subtitles ------------------------------------------------------------------------------------------------

# The menu's own step names (scripts/test-menu.sh, "== step NAME") with the menu's words for them.
STEP_WORDS = {
    'fresh-gangleri': '--fresh: station software deployed, then the pre-key T2 check (Gangleri)',
    'fresh-har': '--fresh: station software deployed, then the pre-key T2 check (Har)',
    'scan-cleanup': 'scan cleanup',
    't2-both': 'T2 on both stations',
    'frontend': 'front end ready on both kiosks',
    't3': 'T3: the round trip, both ways, from the kiosks',
    'ale': 'ALE leg',
    'collective': 'ALE leg, collective call',
    'standing': 'station-runs-itself step (stage 5)',
    'emcon': 'EMCON step (stage 5)',
    'rlsu': 'RLSU step (stage 6)',
    'voice': 'station voice step',
    'follow-on': 'follow-on step',
    'scan-services': 'scan of the services',
    'word-label': 'word label step',
    'lqa-service': 'LQA service step',
    'payload-modes': 'payload modes step',
    'tx-read': 'transmit read step',
    'key-order': 'key order step',
    'air-steps': 'air steps',
    'lqa-poll': 'LQA poll step',
    'prekey': 'both stations checked before any setup (read only)',
}
ALE_WORDS = {
    'calling': 'ALE: calling (the call, MIL-STD-188-141B A.5.5.3.1)',
    'waiting': 'ALE: waiting for the response (A.5.5.3.3)',
    'linked': 'ALE: linked (call, response and acknowledgment done, A.5.5.3.4)',
    'ended': 'ALE: link ended (termination, A.5.5.3.5)',
    'failed': 'ALE: call failed',
    'polled': 'ALE: LQA poll done',
    'moving': 'ALE: moving to another channel',
    'refused': 'ALE: call refused (TWAS in the response, A.5.5.3.3)',
}
OUT_WORDS = {
    'queued': 'message queued to send', 'sending': 'message sending', 'written': 'burst written, waiting for the key',
    'sent': 'message sent on the air', 'acked': 'frame ACK received (the link\'s own answer)', 'failed': 'send failed',
    'unacked': 'no ACK yet, goes again when heard', 'held': 'message held', 'cancelled': 'message cancelled',
    'expired': 'message expired', 'delivered': 'message delivered',
}
IN_WORDS = {'received': 'message received', 'overheard': 'traffic for another station heard', 'garbled': 'garbled copy heard'}


def parse_leg(run, meta, log=None):
    """[(rel_s, 'stage', station-or-None, text)] and the run's notes from leg.log's stamped lines."""
    ev = []
    for line in open(log or os.path.join(run, 'leg.log'), errors='replace'):
        m = re.match(r'(\d+\.\d+) (.*)', line.rstrip('\n'))
        if not m:
            continue
        t, text = float(m.group(1)) - meta['start'], m.group(2)
        s = re.match(r'== step (\S+)', text)
        if s:
            name = s.group(1)
            ev.append((t, 'stage', None, STEP_WORDS.get(name, name)))
            continue
        h = re.match(r'== (.*)', text)
        if h:
            body = re.sub(r'\s*\([^)]*\)\s*$', '', h.group(1)).strip()
            # "== gangleri: ..." is that station's own line; every other header is the run's, shown under both
            who = re.match(r'(gangleri|har): (.*)', body)
            if who:
                ev.append((t, 'stage', who.group(1), who.group(2)))
            elif not body.startswith(('link quality', 'harness faults', 'steps')):   # the end-of-run summary, not a stage
                ev.append((t, 'stage', None, body))
    return ev


def parse_states(run, st, meta):
    """[(rel_s, text, hold_s)] for one station: ale_calls and message states, key-ups."""
    off, start = meta['offset'][st], meta['start']
    out = []
    p = os.path.join(run, f'state-{st}.jsonl')
    if not os.path.exists(p):
        return out
    from datetime import datetime, timezone
    for line in open(p, errors='replace'):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        t = r['t'] - off - start
        src = r.get('src')
        if t < 0:
            continue        # the first poll: what was there before the run
        if src == 'ale_call':
            why = r.get('why') or ''
            if 'no longer holds it' in why:
                continue    # the core closing a record whose controller restarted: bookkeeping, not a link ending
            state = r.get('state')
            if state == 'ended' and not (why == 'released' or why.startswith('operator released')):
                w = f'ALE: call ended: {why}' if why else 'ALE: call ended'
            else:
                w = ALE_WORDS.get(state, f'ALE call: {state}')
                if state in ('failed', 'refused') and why:
                    w += f': {why}'
            out.append((t, w, 'ale'))
        elif src == 'msg':
            if str(r.get('id', '')).startswith('DEC-'):
                continue
            words = OUT_WORDS if r.get('dir') == 'out' else IN_WORDS
            if r.get('state') in words:
                out.append((t, ('Outgoing: ' if r.get('dir') == 'out' else 'Incoming: ') + words[r['state']], HOLD_S))
        elif src == 'keylog' and r.get('event') == 'key-up' and r.get('utc'):
            try:
                u = datetime.strptime(r['utc'][:19], '%Y-%m-%dT%H:%M:%S').replace(tzinfo=timezone.utc).timestamp()
                u += float(r['utc'][19:]) if len(r['utc']) > 19 and r['utc'][19] == '.' else 0.0
            except ValueError:
                continue
            secs = float(r.get('seconds') or 0)
            tk = u - off - start
            out.append((max(0.0, tk - secs), f'transmitting: key down {secs:.1f} s', secs + 1.0))
    out.sort(key=lambda e: e[0])
    # an ALE state stays until the next ALE state (an hour at most): a link is "linked" for as long as it is
    ale_t = [e[0] for e in out if e[2] == 'ale']
    res = []
    for t, w, hold in out:
        if hold == 'ale':
            i = ale_t.index(t) if t in ale_t else 0
            hold = min((ale_t[i + 1] - t) if i + 1 < len(ale_t) else 600.0, 3600.0)
            hold = max(hold, 1.0)
        res.append((t, w, hold))
    return res


def cues_for(st, run, meta, total, log=None):
    """The station's cues: [(start, end, [lines])]. Line 1 the stage; then up to two live states, newest last."""
    leg = [e for e in parse_leg(run, meta, log)]
    raw = sorted(((t, txt) for t, _, who, txt in leg if who in (None, st)), key=lambda e: e[0])
    # headers the menu printed at one instant (one flush of its output) are one stage with its parts
    stages = []
    for t, txt in raw:
        if stages and t - stages[-1][2] < 0.05:
            stages[-1] = (stages[-1][0], stages[-1][1] + ' | ' + txt, t)
        else:
            stages.append((t, txt, t))
    stages = [(t, txt) for t, txt, _ in stages]
    # a header that names the other station shows here as what this station waits through
    other = [t for t, _, who, txt in leg if who not in (None, st)]
    states = parse_states(run, st, meta)
    bounds = {0.0, total}
    bounds.update(t for t, _ in stages)
    for t, _, hold in states:
        bounds.update((t, t + hold))
    b = sorted(x for x in bounds if 0 <= x <= total)
    cues = []
    st_times = [t for t, _ in stages]
    for lo, hi in zip(b, b[1:]):
        if hi - lo < 0.05:
            continue
        i = bisect.bisect_right(st_times, lo + 1e-6) - 1
        lines = [f'Stage: {stages[i][1]}' if i >= 0 else 'Stage: starting (the menu checks the stations)']
        live = [txt for t, txt, hold in states if t <= lo + 1e-6 < t + hold]
        # the newest two states are enough to read
        lines += live[-2:]
        if cues and cues[-1][2] == lines and abs(cues[-1][1] - lo) < 1e-6:
            cues[-1] = (cues[-1][0], hi, lines)
        else:
            cues.append((lo, hi, lines))
    del other
    return cues


def vtt_time(t):
    ms = int(round(t * 1000))
    return f'{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d}.{ms % 1000:03d}'


def ass_time(t):
    cs = int(round(t * 100))
    return f'{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}'


def write_vtt(path, cues, label):
    with open(path, 'w') as f:
        f.write('WEBVTT\n\n')
        for i, (a, b, lines) in enumerate(cues, 1):
            f.write(f'{i}\n{vtt_time(a)} --> {vtt_time(b)}\n{label}: ' + '\n'.join(lines).replace('-->', '->') + '\n\n')


def clock(t):
    s = int(t)
    return f't + {s // 60:02d}:{s % 60:02d}'


def write_ass(path, cues_by_station, total, gaps=None):
    head = (f'[Script Info]\nScriptType: v4.00+\nPlayResX: {CANVAS_W}\nPlayResY: {CANVAS_H}\nWrapStyle: 0\nScaledBorderAndShadow: yes\n\n'
            '[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, '
            'Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n'
            f'Style: L,{FONT},28,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,24,{PANEL_W + 24},{HEAD_H + PANEL_H + 14},1\n'
            f'Style: R,{FONT},28,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,{PANEL_W + 24},24,{HEAD_H + PANEL_H + 14},1\n'
            f'Style: H,{FONT},34,&H0000FFFF,&H000000FF,&H00000000,&H00000000,1,0,0,0,100,100,0,0,1,0,0,9,0,24,12,1\n'
            f'Style: N,{FONT},34,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,1,0,0,0,100,100,0,0,1,0,0,7,24,{PANEL_W + 24},12,1\n'
            f'Style: N2,{FONT},34,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,1,0,0,0,100,100,0,0,1,0,0,7,{PANEL_W + 24},24,12,1\n\n'
            '[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n')
    ev = [f'Dialogue: 0,{ass_time(0)},{ass_time(total)},N,,0,0,0,,Gangleri', f'Dialogue: 0,{ass_time(0)},{ass_time(total)},N2,,0,0,0,,Har']
    for k in range(int(total) + 1):
        ev.append(f'Dialogue: 2,{ass_time(k)},{ass_time(min(k + 1, total))},H,,0,0,0,,{clock(k)}')
    for st, style in zip(STATIONS, ('L', 'R')):
        for a, b, lines in cues_by_station[st]:
            txt = '\\N'.join(l.replace('{', '(').replace('}', ')') for l in lines)
            ev.append(f'Dialogue: 1,{ass_time(a)},{ass_time(b)},{style},,0,0,0,,{txt}')
    for st, cx in zip(STATIONS, (PANEL_W // 2, PANEL_W + PANEL_W // 2)):
        for a, b in (gaps or {}).get(st, []):
            ev.append(f'Dialogue: 3,{ass_time(a)},{ass_time(b)},H,,0,0,0,,{{\\an5\\pos({cx},{HEAD_H + PANEL_H // 2})\\c&H00FFFFFF&\\fs30}}'
                      + ('The test walk is not attached to this kiosk yet' if a <= GAP_S + 0.01 else
                         'The test walk is not attached to this kiosk now:\\Nthe picture is the last one taken'))
    open(path, 'w').write(head + '\n'.join(ev) + '\n')


def subs(run, meta=None, total=None, out=None, log=None, gaps=None):
    out = out or run
    meta = meta or load_meta(run)
    total = total or (meta['end'] - meta['start'] + 3.0)
    by = {}
    for st in STATIONS:
        by[st] = cues_for(st, run, meta, total, log)
        write_vtt(os.path.join(out, f'{st}.vtt'), by[st], st.capitalize())
    write_ass(os.path.join(out, 'video.ass'), by, total, gaps)
    return by


# ---- video ------------------------------------------------------------------------------------------------

def frame_list(run, st, meta, total, out=None):
    out_dir = out or run
    """ffconcat text holding each frame until the next; black before the first."""
    from PIL import Image
    start = meta['start']
    rows = []
    for line in open(os.path.join(run, 'frames', 'frames.jsonl')):
        r = json.loads(line)
        if 'file' not in r:
            continue
        path = os.path.join(run, 'frames', r['file'])
        # The walk's A and B are not one station for the whole run (the sender is first), and the recorder named a frame
        # after the relay it came from, so a frame's tag can be the other station's. Each kiosk has its own display:
        # Gangleri's picture is 1280x1024, Har's 1920x1080 (tools/kiosk_screenshots.sh pictures). The size decides.
        try:
            who = DISPLAY.get(Image.open(path).size, r.get('station'))
        except OSError:
            continue
        if who == st:
            rows.append((r['at'] / 1000.0 - start, path))
    rows.sort()
    black = os.path.join(out_dir, f'black-{st}.jpg')
    # the size of this kiosk's pictures: a change of size in the middle of a stream makes ffmpeg drop the black lead-in
    Image.new('RGB', next(sz for sz, who in DISPLAY.items() if who == st)).save(black)
    seq = [(0.0, black)] + [(t if t > 0 else 0.0, p) for t, p in rows if t < total]
    out = ['ffconcat version 1.0']
    for (t, p), nxt in zip(seq, seq[1:] + [(total, None)]):
        d = max(nxt[0] - t, 0.001)
        out += [f"file '{p}'", f'duration {d:.3f}']
    out.append(f"file '{seq[-1][1]}'")
    path = os.path.join(out_dir, f'frames-{st}.ffconcat')
    open(path, 'w').write('\n'.join(out) + '\n')
    # where the walk did not hold this kiosk, the picture is the last one taken (or black): say so on the panel
    gaps = [(t + GAP_S, nxt[0]) for (t, _), nxt in zip(seq, seq[1:] + [(total, None)]) if nxt[0] - t > GAP_S + 2]
    return path, len(rows), gaps


def build(run, outdir, log=None):
    """Everything goes to outdir; RUN is only read. offsets.json in outdir (from `align`) refines the ssh-measured offsets."""
    os.makedirs(outdir, exist_ok=True)
    meta = load_meta(run)
    ofile = os.path.join(outdir, 'offsets.json')
    if os.path.exists(ofile):
        meta['offset'].update(json.load(open(ofile)))
    total = meta['end'] - meta['start'] + 3.0
    out = os.path.join(outdir, 't6-gangleri-har.mp4')
    for st in STATIONS:
        if not os.path.exists(os.path.join(outdir, f'audio-{st}.wav')) or os.path.exists(ofile) and \
                os.path.getmtime(ofile) > os.path.getmtime(os.path.join(outdir, f'audio-{st}.wav')):
            print('audio', st, build_wav(run, st, meta, total, outdir), flush=True)
    lists, gaps = {}, {}
    for st in STATIONS:
        lists[st], n, gaps[st] = frame_list(run, st, meta, total, outdir)
        print('frames', st, n, 'gaps over', GAP_S, 's:', len(gaps[st]), flush=True)
    subs(run, meta, total, outdir, log, gaps)
    fit = (f'scale={PANEL_W}:{PANEL_H}:force_original_aspect_ratio=decrease,'
           f'pad={PANEL_W}:{PANEL_H}:(ow-iw)/2:(oh-ih)/2:black,setsar=1,fps={FPS}')
    ass = os.path.join(outdir, 'video.ass')
    fc = (f'[0:v]{fit}[a];[1:v]{fit}[b];[a][b]hstack=inputs=2,pad={CANVAS_W}:{CANVAS_H}:0:{HEAD_H}:black,'
          f"subtitles=filename='{ass}',format=yuv420p[v];"
          '[2:a]aformat=channel_layouts=mono[l];[3:a]aformat=channel_layouts=mono[r];'
          '[l][r]join=inputs=2:channel_layout=stereo:map=0.0-FL|1.0-FR[a]')
    cmd = ['nice', '-n', '19', 'ffmpeg', '-y', '-hide_banner', '-loglevel', 'warning', '-threads', '3',
           '-f', 'concat', '-safe', '0', '-i', lists['gangleri'], '-f', 'concat', '-safe', '0', '-i', lists['har'],
           '-i', os.path.join(outdir, 'audio-gangleri.wav'), '-i', os.path.join(outdir, 'audio-har.wav'),
           '-filter_complex', fc, '-map', '[v]', '-map', '[a]', '-t', f'{total:.2f}',
           '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '27', '-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart', out]
    subprocess.run(cmd, check=True)
    return out


def align(run, outdir, write=False):
    """Check the stations' clocks against each other from the run's own data. A station's `sent` row ends when its
    transmission ends, and that transmission is a burst in the other station's receive audio, so
    d_G = (Gangleri's sent time) - (end of the burst in Har's audio) = L + e_G - e_H, and d_H likewise = L + e_H - e_G,
    with L the delay between the burst's end and the row, the same both ways, and e each station's clock error left
    after the ssh offsets. So e_G - e_H = (d_G - d_H) / 2. Prints that and the counts. With write=True it is applied to
    Har's offset in outdir/offsets.json; by default it is only reported, because its spread (IQR) is wider than the
    ssh measurement's own error."""
    import numpy as np
    import wave
    meta = load_meta(run)
    ofile = os.path.join(outdir, 'offsets.json')
    if os.path.exists(ofile):
        meta['offset'].update(json.load(open(ofile)))
    env = {}
    for st in STATIONS:
        w = wave.open(os.path.join(outdir, f'audio-{st}.wav'))
        x = np.frombuffer(w.readframes(w.getnframes()), dtype='<i2').astype(float)
        n = len(x) // 480 * 480
        env[st] = np.sqrt((x[:n].reshape(-1, 480) ** 2).mean(axis=1))   # 10 ms blocks
    d = {}
    for tx, rx, thr in (('gangleri', 'har', 1000.0), ('har', 'gangleri', 2500.0)):
        ds = []
        for r in parse_raw(run, tx):
            if r.get('src') != 'msg' or r.get('state') != 'sent' or r.get('dir') != 'out' or str(r.get('id', '')).startswith('DEC-'):
                continue
            T = r['t'] - meta['offset'][tx] - meta['start']
            lo, hi = int((T - 4.0) * 100), int((T + 1.0) * 100)
            idx = np.nonzero(env[rx][lo:hi] > thr)[0]
            if len(idx) >= 30:
                ds.append(T - (lo + idx[-1] + 1) / 100)
        d[tx] = ds
    res = {'n_gangleri': len(d['gangleri']), 'n_har': len(d['har'])}
    if d['gangleri'] and d['har']:
        dg, dh = float(np.median(d['gangleri'])), float(np.median(d['har']))
        res.update(d_gangleri_s=dg, d_har_s=dh, e_gangleri_minus_e_har_s=(dg - dh) / 2,
                   iqr_gangleri=[float(v) for v in np.percentile(d['gangleri'], [25, 75])],
                   iqr_har=[float(v) for v in np.percentile(d['har'], [25, 75])])
        if write:
            json.dump({'har': meta['offset']['har'] + (dg - dh) / 2}, open(ofile, 'w'))
    print(json.dumps(res))
    return res


def parse_raw(run, st):
    p = os.path.join(run, f'state-{st}.jsonl')
    for line in open(p, errors='replace'):
        try:
            yield json.loads(line)
        except ValueError:
            continue


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] == ['stamp']:
        stamp()
    elif a[:1] == ['audio'] and len(a) == 3:
        m = load_meta(a[1])
        os.makedirs(a[2], exist_ok=True)
        for s_ in STATIONS:
            print(build_wav(a[1], s_, m, m['end'] - m['start'] + 3.0, a[2]))
    elif a[:1] == ['align'] and len(a) == 3:
        align(a[1], a[2])
    elif a[:1] == ['subs'] and len(a) == 3:
        for s_, c in subs(a[1], out=a[2]).items():
            print(s_, len(c), 'cues')
    elif a[:1] == ['build'] and len(a) >= 3:
        print(build(a[1], a[2], a[3] if len(a) > 3 else None))
    else:
        print(__doc__)
        sys.exit(2)
