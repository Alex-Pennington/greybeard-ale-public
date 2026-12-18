// SPDX-License-Identifier: GPL-3.0-or-later
// Frames from inside a walk. The kiosk's walk relay serves one client and the harness's own walk holds it through T3
// and the ALE leg, so no second client can take pictures then. This file is loaded into the walk's node processes by
//
//   NODE_OPTIONS="--import /path/to/frames-tap.mjs" GALE_FRAMES_DIR=DIR
//
// and, when a walk connects to a relay socket named in GALE_A_RELAY or GALE_B_RELAY, takes Page.captureScreenshot on
// that same connection (and the page session the walk attached) while the walk runs. The walk never sees the extra
// answers: its relay client drops an id it did not send, and ours start at FIRST_ID, far from its own and below the
// relay's own range. The relay allows Page.captureScreenshot. Nothing else is sent.
//
//   GALE_FRAMES_DIR   where frames.jsonl and <station>/<ms>.jpg go (unset: this file does nothing)
//   GALE_FRAMES_NAMES station names for A and B when the socket's name has none, "gangleri,har" by default. A leg run ON a
//                     station reaches its own kiosk by the bare walk.sock: that is the station this host is (as StationIO.local
//                     decides), whichever of A and B it is, so a swapped pair is named right. It prints one stderr line per attach.
//   GALE_FRAMES_MS    the pace, 1000 ms by default
import net from 'node:net';
import os from 'node:os';
import { FrameRecorder } from './frames.mjs';

const dir = process.env.GALE_FRAMES_DIR;
const FIRST_ID = 400_000_000;
if (dir) {
  const names = (process.env.GALE_FRAMES_NAMES ?? 'gangleri,har').split(',');
  const byPath = new Map();
  if (process.env.GALE_A_RELAY) byPath.set(process.env.GALE_A_RELAY, names[0]);
  if (process.env.GALE_B_RELAY) byPath.set(process.env.GALE_B_RELAY, names[1]);
  const connect = net.connect;
  net.connect = function (...args) {
    const s = connect.apply(this, args);
    const p = typeof args[0] === 'string' ? args[0] : args[0]?.path;
    // the walk names its sockets <station>-kiosk.sock (agent_walk.py), and A and B are not one station all run
    // (the sender is first), so the file name decides; GALE_FRAMES_NAMES only names a socket that has no station in it
    const here = os.hostname().split('.')[0];
    const station = p && (/(gangleri|har)-kiosk\.sock$/.exec(p)?.[1]
      ?? (/\/walk\.sock$/.test(p) && names.includes(here) ? here : undefined) ?? byPath.get(p));
    if (station) tap(s, station, p);
    return s;
  };

  function tap(sock, station, sockPath) {
    const write = sock.write.bind(sock);
    const attach = new Set();
    const pending = new Map();
    let nid = FIRST_ID;
    let session = null;
    let rec = null;
    let rbuf = '';
    let wbuf = '';
    const send = (method, params) => new Promise((resolve, reject) => {
      const id = ++nid;
      const t = setTimeout(() => { pending.delete(id); reject(new Error('no answer in 15 s')); }, 15_000);
      pending.set(id, (m) => { clearTimeout(t); m.error ? reject(new Error(m.error.message ?? 'error')) : resolve(m.result ?? {}); });
      write(JSON.stringify({ id, method, params, sessionId: session }) + '\0');
    });
    const stop = () => { const r = rec; rec = null; session = null; if (r) r.stop().catch(() => {}); };

    // what the walk sends: find its attach, and see it detach
    sock.write = function (chunk, ...rest) {
      try {
        wbuf += typeof chunk === 'string' ? chunk : Buffer.from(chunk).toString();
        for (let i = wbuf.indexOf('\0'); i >= 0; i = wbuf.indexOf('\0')) {
          const m = JSON.parse(wbuf.slice(0, i));
          wbuf = wbuf.slice(i + 1);
          if (m.method === 'Target.attachToTarget') attach.add(m.id);
          if (m.method === 'Target.detachFromTarget') stop();
        }
      } catch { wbuf = ''; }
      return write(chunk, ...rest);
    };
    // what the relay answers: the attach's session starts the recorder, our own ids go to us
    sock.on('data', (d) => {
      rbuf += d.toString();
      for (let i = rbuf.indexOf('\0'); i >= 0; i = rbuf.indexOf('\0')) {
        const raw = rbuf.slice(0, i);
        rbuf = rbuf.slice(i + 1);
        let m;
        try { m = JSON.parse(raw); } catch { continue; }
        if (typeof m.id !== 'number') continue;
        if (m.id >= FIRST_ID) { const f = pending.get(m.id); if (f) { pending.delete(m.id); f(m); } continue; }
        if (attach.delete(m.id) && m.result?.sessionId && !rec) {
          session = m.result.sessionId;
          rec = new FrameRecorder({ send, dir, station, intervalMs: Number(process.env.GALE_FRAMES_MS) || 1000 });
          rec.start();
          process.stderr.write(`frames-tap: ${station} attached on ${sockPath}, frames to ${dir}\n`);
        }
      }
    });
    sock.on('close', stop);
  }
}
