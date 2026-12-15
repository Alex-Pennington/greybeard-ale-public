// The mechanical guard: no screen or frame file makes a change-making core call outside an
// `act` passed to ask(). W1 screens fall under it as they land in src/screens/.
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative } from 'node:path';
import { setImmediate } from 'node:timers/promises';
import { afterEach, describe, expect, it } from 'vitest';
import { CHANGING, CORE_CALLS, DIRECT, PROTECTED, PROTECTED_WHEN, READ_ONLY, READ_ONLY_UNLESS, RADIO_CHANGES, RADIO_READS, READ_WHEN_TRUE, SETTINGS_CHANGES, SETTINGS_READS, TRAFFIC_UNLESS_SAID, TRAFFIC, TRAFFIC_UNLESS_TRUE, TRAFFIC_WHEN, UNASKED, W2_READS, W3_CHANGES, W3_READS, W4_CHANGES, W4_READS } from './calls';
import { checkSource, checkSourceFile, guardProgram } from './calls.guard';
import { makeApi } from './api';
import { StubTransport } from './stub';
import { SCREENS } from '../screens';

const SRC = join(import.meta.dirname, '..');
const GUARDED = ['screens', 'frame', 'confirm', 'state'];

function sources(dir: string): string[] {
  return readdirSync(dir).flatMap((n) => {
    const p = join(dir, n);
    if (statSync(p).isDirectory()) return sources(p);
    return /\.tsx?$/.test(n) && !/\.test\.tsx?$/.test(n) ? [p] : [];
  });
}

describe('the call lists (src/core/calls.ts)', () => {
  it('every core call is read-only or changing, never both, never neither', () => {
    // READ_ONLY is every read the core's contract declares; count the ones gale-web makes.
    const calls = new Set<string>(CORE_CALLS);
    const read = new Set<string>([...READ_ONLY, ...Object.keys(READ_ONLY_UNLESS)].filter((c) => calls.has(c)));
    const change = new Set<string>(CHANGING);
    for (const c of CORE_CALLS) expect(read.has(c) !== change.has(c), c).toBe(true);
    expect(read.size + change.size).toBe(CORE_CALLS.length);
  });
  it('traffic calls are change-making calls (W1)', () => {
    for (const c of [...TRAFFIC, ...Object.keys(TRAFFIC_WHEN)]) expect(CHANGING as readonly string[], c).toContain(c);
    // roundtrip_start: the round-trip test keys both radios into their dummy loads (ROADMAP 4.1 rule 9).
    expect([...TRAFFIC].sort()).toEqual(['compose_send', 'net_callup', 'parts_queue_send', 'release', 'requeue', 'retransmit', 'roundtrip_start', 'send_chat', 'send_voice', 'tuner_tune']);
    expect(TRAFFIC_WHEN).toEqual({ qsl: 'send' });
  });
  it('the one change made without a question is get read, with its reason (W1)', () => {
    expect(Object.keys(UNASKED)).toEqual(['get']);
    expect(UNASKED.get.field).toBe(READ_ONLY_UNLESS.get);
    expect(UNASKED.get.only).toBe('markReadOnOpen');
    expect(UNASKED.get.why).toMatch(/queues, keys and deletes nothing/);
  });
  it('DIRECT holds only change-making calls, none of them traffic or all-at-once', () => {
    for (const c of Object.keys(DIRECT)) {
      expect(CHANGING as readonly string[], c).toContain(c);
      expect(TRAFFIC as readonly string[], c).not.toContain(c);
    }
    for (const c of ['cancel', 'mark_all', 'purge', 'setup_station', 'form_submit', 'release', 'requeue', 'retransmit', 'compose_send']) {
      expect(Object.keys(DIRECT), c).not.toContain(c);
    }
  });
  it('W2: the resend send is traffic, the drop is asked, and every W2 read says why it writes nothing', () => {
    expect(TRAFFIC as readonly string[]).toContain('parts_queue_send');
    expect(CHANGING as readonly string[]).toContain('parts_queue_drop');
    expect(TRAFFIC as readonly string[]).not.toContain('parts_queue_drop');
    for (const c of ['parts_queue_send', 'parts_queue_drop', 'report']) expect(Object.keys(DIRECT), c).not.toContain(c);
    expect(Object.keys(W2_READS).sort()).toEqual(['activity_counters', 'log', 'parts_queue', 'report', 'search']);
    for (const [c, why] of Object.entries(W2_READS)) {
      expect(READ_ONLY as readonly string[], c).toContain(c);
      expect(why, c).toMatch(/nothing/);
    }
    // export stays DIRECT only because it writes inside the core's own export folder.
    expect(DIRECT.export.why).toMatch(/core's own export folder/);
    // 80f5721: report_export writes in the same folder, so it is DIRECT by the same rule.
    expect(DIRECT.report_export.why).toMatch(/core's own export folder/);
    expect(DIRECT.report_export.files).toEqual(['screens/msg/direct.ts']);
  });
  it('the radio side (80f5721): five reads and reply_draft, hold and release DIRECT, record asked; no plan order (retired)', () => {
    expect(Object.keys(RADIO_READS).sort()).toEqual(['captures_list', 'heard_stations', 'reply_draft', 'scanner_status', 'station_health', 'word_feed']);
    for (const [c, why] of Object.entries(RADIO_READS)) {
      expect(READ_ONLY as readonly string[], c).toContain(c);
      expect(why, c).toMatch(/nothing/);
    }
    expect(Object.keys(RADIO_CHANGES).sort()).toEqual(['audio_set', 'report_export', 'scanner_hold', 'scanner_record', 'scanner_release']);
    for (const c of Object.keys(RADIO_CHANGES)) {
      expect(CHANGING as readonly string[], c).toContain(c);
      expect(TRAFFIC as readonly string[], c).not.toContain(c);
    }
    expect(DIRECT.scanner_hold.files).toEqual(['screens/radio/direct.ts']);
    expect(DIRECT.scanner_release.files).toEqual(['screens/radio/direct.ts']);
    expect(Object.keys(DIRECT)).not.toContain('scanner_record');
    expect(CHANGING as readonly string[]).not.toContain('scanner_plan');
  });
  it('W3: the BBS and TUNER classifications', () => {
    expect(PROTECTED_WHEN).toEqual({ bbs_set: ['machine_mode', 'routing'] });
    expect([...PROTECTED]).toEqual(['purge']);
    expect(READ_WHEN_TRUE).toEqual({ route_rerun: 'dry_run', purge: 'dry_run' });
    expect(TRAFFIC_UNLESS_TRUE).toEqual({ route_rerun: 'dry_run' });
    for (const c of ['bbs_set', 'purge', 'guard_set', 'alias_set', 'alias_del', 'route_set', 'route_del', 'route_move', 'route_rerun', 'tuner_store', 'tuner_tune', 'tuner_set']) {
      expect(CHANGING as readonly string[], c).toContain(c);
      expect(W3_CHANGES, c).toHaveProperty(c);
    }
    // Coordinator ruling on W3, point 2: OFF and the rule move are DIRECT, owned by the BBS direct file.
    expect(Object.keys(DIRECT).filter((c) => (DIRECT as Record<string, { files: readonly string[] }>)[c].files.includes('screens/bbs/direct.ts')).sort()).toEqual(['bbs_set', 'route_move']);
    expect(DIRECT.bbs_set.onlyOff).toEqual(['machine_mode', 'routing']);
    for (const c of ['purge', 'guard_set', 'alias_set', 'alias_del', 'route_set', 'route_del', 'route_rerun', 'tuner_store', 'tuner_tune', 'tuner_set']) expect(Object.keys(DIRECT), c).not.toContain(c);
    // Ruling point 3: parts_list is a read, with its reason.
    expect(READ_ONLY as readonly string[]).toContain('parts_list');
    expect(Object.keys(W3_READS).sort()).toEqual(['parts_list', 'tuner_status']);
    expect(Object.keys(DIRECT).filter((c) => c.startsWith('tuner_')).sort()).toEqual(['tuner_antenna', 'tuner_bypass', 'tuner_recall']);
    for (const c of ['tuner_antenna', 'tuner_bypass', 'tuner_recall'] as const) {
      expect(DIRECT[c].files).toEqual(['screens/tuner/direct.ts']);
      expect(DIRECT[c].why).toMatch(/refuses a relay change while keyed/);
    }
    expect(READ_ONLY as readonly string[]).toContain('tuner_status');
  });
  it('W4: the guide reads anywhere; a page edit, a put-back and training are asked changes, never direct or traffic', () => {
    expect(Object.keys(W4_READS).sort()).toEqual(['guide_get', 'guide_help', 'guide_list', 'guide_page_get', 'guide_start', 'help_ask']);
    for (const c of Object.keys(W4_READS)) expect(READ_ONLY as readonly string[], c).toContain(c);
    expect(Object.keys(W4_CHANGES).sort()).toEqual(['guide_page_put', 'guide_page_reset', 'training']);
    for (const c of Object.keys(W4_CHANGES)) {
      expect(CHANGING as readonly string[], c).toContain(c);
      expect(Object.keys(DIRECT), c).not.toContain(c);
      expect(TRAFFIC as readonly string[], c).not.toContain(c);
    }
  });
  it('station settings control (asks 24-31): four reads, every change asked, none direct; settings_set says traffic or why not', () => {
    expect(Object.keys(SETTINGS_READS).sort()).toEqual(['book_list', 'channels_list', 'cipher_status', 'identity_get', 'keying_settings', 'sched_list', 'settings_list']);
    for (const [c, why] of Object.entries(SETTINGS_READS)) {
      expect(READ_ONLY as readonly string[], c).toContain(c);
      expect(why, c).toMatch(/nothing is written/);
    }
    expect(Object.keys(SETTINGS_CHANGES).sort()).toEqual(['book_put', 'book_remove', 'channel_put', 'channel_remove', 'channels_reload', 'cipher_install', 'cipher_remove', 'identity_set', 'key_import', 'key_open', 'key_zeroize', 'sched_put', 'sched_remove', 'settings_reset', 'settings_set']);
    for (const c of Object.keys(SETTINGS_CHANGES)) {
      expect(CHANGING as readonly string[], c).toContain(c);
      expect(TRAFFIC as readonly string[], c).not.toContain(c);
      expect(Object.keys(DIRECT), c).not.toContain(c);
    }
    expect(TRAFFIC_UNLESS_SAID.settings_set).toBe('notTraffic');
  });
  it('no core call reads a frequency: channels_get_full is gone, and channels_list is read only in screens/channels/ and in BOOK\'s pick of channel (labels and services only)', () => {
    expect(CORE_CALLS as readonly string[]).not.toContain('channels_get_full');
    const users = [...sources(join(SRC, 'screens')), ...sources(join(SRC, 'frame')), join(SRC, 'App.tsx')]
      // The guard above holds every core call to api.name(...), so this finds every read of it.
      .filter((f) => /\.\s*channels_(get_full|list)\s*\(/.test(readFileSync(f, 'utf8')))
      .map((f) => relative(SRC, f));
    // BOOK l's pick of channel (BOOK picks the channel; Alex, 2026-12-01) reads each row's label and service and
    // nothing else (Book.tsx pickRows: safeText and freqLike on the label).
    expect(users.sort()).toEqual(['screens/channels/Channels.tsx', 'screens/settings/Book.tsx']);
  });
  it('every function api.ts offers is a listed core call', () => {
    const api = makeApi(new StubTransport());
    for (const k of Object.keys(api)) {
      if (k === 'transport' || k === 'call') continue;
      expect(CORE_CALLS as readonly string[], k).toContain(k);
    }
  });
});

describe('screens and the frame make changes only through ask()', () => {
  // App.tsx is the frame's root: guarded with the frame.
  const files = [...GUARDED.flatMap((d) => sources(join(SRC, d))), join(SRC, 'App.tsx')];

  it('finds the files it guards', () => {
    expect(files.map((f) => relative(SRC, f))).toEqual(expect.arrayContaining(['screens/Compose.tsx', 'screens/DevConfirm.tsx', 'frame/parts.tsx', 'App.tsx']));
  });

  // One program over every guarded file, so the checker resolves the calls between them.
  const g = guardProgram(files);
  for (const file of files) {
    const name = relative(SRC, file);
    // With three busy processes on one CPU, Compose's 1,000 lines still took 6.1s
    // after sharing checker setup (down from 8.1s). Keep the default for other files.
    it(name, () => {
      const sf = g.program.getSourceFile(file);
      expect(sf, file).toBeDefined();
      expect(checkSourceFile(g, sf!, file)).toEqual([]);
    }, name === 'screens/Compose.tsx' ? 8_000 : undefined);
  }

  it('finds the W1 screens and the asks they make', () => {
    expect(files.map((f) => relative(SRC, f))).toEqual(expect.arrayContaining([
      'screens/msg/Inbox.tsx', 'screens/msg/View.tsx', 'screens/msg/Pending.tsx', 'screens/msg/Outbox.tsx', 'screens/msg/acts.ts', 'screens/msg/direct.ts',
    ]));
  });

  it('finds the W2 screens and the asks they make', () => {
    expect(files.map((f) => relative(SRC, f))).toEqual(expect.arrayContaining([
      'screens/msg/Search.tsx', 'screens/msg/Activity.tsx', 'screens/msg/Reports.tsx', 'screens/resends/Resends.tsx', 'screens/resends/acts.ts',
    ]));
    const src = (f: string) => readFileSync(join(SRC, f), 'utf8');
    // Search, Activity and Reports only read: no change-making call at all.
    for (const f of ['screens/msg/Search.tsx', 'screens/msg/Activity.tsx', 'screens/msg/Reports.tsx']) {
      const calls = [...src(f).matchAll(/api\.([a-z_]+)\(/g)].map((m) => m[1]);
      expect(calls.length, f).toBeGreaterThan(0);
      for (const c of calls) expect(READ_ONLY as readonly string[], `${f}: ${c}`).toContain(c);
    }
    // RESENDS: two traffic sends (s, A), one drop, all inside ask().
    expect([...src('screens/resends/acts.ts').matchAll(/api\.parts_queue_send\(/g)]).toHaveLength(2);
    expect([...src('screens/resends/acts.ts').matchAll(/api\.parts_queue_drop\(/g)]).toHaveLength(1);
    expect(src('screens/resends/Resends.tsx')).not.toMatch(/api\.parts_queue_(send|drop)\(/);
  });

  it('finds the W3 BBS screens; their changes sit in bbs/acts.ts only, and BBS-ROUTES makes no link, ALE or tuner call', () => {
    expect(files.map((f) => relative(SRC, f))).toEqual(expect.arrayContaining([
      'screens/bbs/BbsSetup.tsx', 'screens/bbs/BbsGuard.tsx', 'screens/bbs/BbsRoutes.tsx', 'screens/bbs/acts.ts',
    ]));
    const src = (f: string) => readFileSync(join(SRC, f), 'utf8');
    const callsIn = (f: string) => [...src(f).matchAll(/api\.([a-z_]+)\(/g)].map((m) => m[1]);
    for (const f of ['screens/bbs/BbsSetup.tsx', 'screens/bbs/BbsGuard.tsx', 'screens/bbs/BbsRoutes.tsx']) {
      for (const c of callsIn(f)) expect(READ_ONLY as readonly string[], `${f}: ${c}`).toContain(c);
    }
    const acts = callsIn('screens/bbs/acts.ts');
    expect([...new Set(acts)].sort()).toEqual(['alias_del', 'alias_set', 'bbs_get', 'bbs_set', 'guard_list', 'guard_set', 'purge', 'route_del', 'route_rerun', 'route_set']);
    // The direct lane: two OFF writes, each a single literal false, and the move (and its undo).
    expect(src('screens/bbs/direct.ts').match(/api\.bbs_set\([^)]*\)/g)).toEqual(['api.bbs_set({ machine_mode: false })', 'api.bbs_set({ routing: false })']);
    expect([...new Set(callsIn('screens/bbs/direct.ts'))].sort()).toEqual(['bbs_set', 'route_move']);
    // BBS-ROUTES reads the address book and the services list too: a rule's service is its ALE addresses'.
    expect(callsIn('screens/bbs/BbsRoutes.tsx').sort()).toEqual(['book_list', 'keys_list', 'route_list', 'services_list']);
    // The two protected turn-ons, and the protected purge, are where they should be.
    expect(src('screens/bbs/acts.ts')).toMatch(/api\.bbs_set\(\{ \.\.\.plain, machine_mode: true \}\)/);
    expect(src('screens/bbs/acts.ts')).toMatch(/api\.bbs_set\(\{ routing: true \}\)/);
    expect(src('screens/bbs/acts.ts')).not.toMatch(/routing: false|machine_mode: false/);
    // W3 review N3: the real purge goes at the age the question showed, never the setting re-read.
    expect(src('screens/bbs/acts.ts')).toMatch(/api\.purge\(\{ dry_run: false, days: shownDays \}\)/);
    expect(src('screens/bbs/acts.ts')).toMatch(/api\.route_rerun\(\{ dry_run: false \}\)/);
  });

  it('W4: training is turned on and off only in screens/training/acts.ts, and a guide page changed only in screens/guide/acts.ts', () => {
    const at = (call: string) => files.filter((f) => new RegExp(`api\\.${call}\\(|api\\.call\\(['"]${call}['"]`).test(readFileSync(f, 'utf8'))).map((f) => relative(SRC, f));
    expect(at('training')).toEqual(['screens/training/acts.ts']);
    expect(at('guide_page_put')).toEqual(['screens/guide/acts.ts']);
    expect(at('guide_page_reset')).toEqual(['screens/guide/acts.ts']);
    // The TRAINING screen is a Station screen: training is entered and left from that layer only.
    expect(SCREENS.find((x) => x.id === 'TRAINING')?.layer).toBe('station');
  });

  it('exactly one function is named for the unasked change, in MSG-VIEW, and it is the only get read', () => {
    const named = files.filter((f) => /\bfunction markReadOnOpen\b|\bmarkReadOnOpen\s*=/.test(readFileSync(f, 'utf8')));
    expect(named.map((f) => relative(SRC, f))).toEqual(['screens/msg/View.tsx']);
    const reads = files.flatMap((f) => [...readFileSync(f, 'utf8').matchAll(/\.get\(\{[^}]*\bread\b/g)].map(() => relative(SRC, f)));
    expect(reads).toEqual(['screens/msg/View.tsx']);
  });

  it('every traffic call in the screens sits in an ask() that says gate: traffic', () => {
    // The guard above passing is the proof; this counts that there is something to prove.
    const src = files.map((f) => readFileSync(f, 'utf8')).join('\n');
    for (const c of ['compose_send', 'retransmit', 'release', 'requeue', 'parts_queue_send']) expect(src, c).toMatch(new RegExp(`api\\.${c}\\(`));
    expect(src).toMatch(/api\.qsl\(\{ id: m\.id, send: true \}\)/);
  });
});

describe('the checker catches what it should (planted sources)', () => {
  // These synchronous TypeScript checks can run for over a minute together.
  // Let the worker read Vitest's onTaskUpdate replies between checks.
  afterEach(() => setImmediate());

  const bad = (src: string) => checkSource('x.tsx', src).map((v) => v.what);
  /** W4 re-check: a change made at once, as it must be made: inside inStore, with the keypress's training. */
  const viaStore = (expr: string, from = '../../confirm/store', fn = 'f', params = '') => {
    const ctx = from.replace(/confirm\/store$/, 'state/context');
    return `import { inStore } from '${from}';\nimport type { Keypress } from '${ctx}';\nexport function ${fn}(${params}k: Keypress) { return inStore(api, k.training, () => ${expr}); }`;
  };
  const STORE = /goes through inStore/;

  it('W2: the resend send and drop are refused outside ask(), even in the RESENDS files', () => {
    for (const f of ['src/screens/resends/acts.ts', 'src/screens/resends/Resends.tsx', 'src/screens/msg/direct.ts']) {
      expect(checkSource(f, 'api.parts_queue_send({ request: r, when: "NOW" });').map((v) => v.what), f).toHaveLength(1);
      expect(checkSource(f, 'api.parts_queue_drop(r);').map((v) => v.what), f).toHaveLength(1);
    }
  });
  it('a change-making call outside ask()', () => {
    expect(bad('api.mark_all({ list: "pending", state: "processed" });')).toHaveLength(1);
    expect(bad('const go = async () => { await api.compose_send(req); };')).toHaveLength(1);
  });
  it('inside ask() but not in its act (check, lines, or the call around it)', () => {
    expect(bad('ask({ check: async () => { await api.compose_send(r); return { ok: true }; }, act: async () => ({ text: "" }) });')).toHaveLength(1);
    expect(bad('ask({ title: String(api.mark({ id, state: "processed" })), act: async () => ({ text: "" }) });')).toHaveLength(1);
  });
  it('inside an act that is not ask()\'s', () => {
    expect(bad('other({ act: async () => { await api.mark_all(x); return { text: "" }; } });')).toHaveLength(1);
  });
  it('get with read is a change; get without it is a read', () => {
    expect(bad('api.get({ id, read: true });')).toHaveLength(1);
    expect(bad('api.get({ ...f });')).toHaveLength(1);
    expect(bad('api.get({ id });')).toEqual([]);
  });
  it('api.call by name, a non-literal name, request() and the transport', () => {
    expect(bad('api.call("hold", { id });')).toHaveLength(1);
    expect(bad('api.call(name, { id });')).toHaveLength(1);
    expect(bad('api.call("status");')).toEqual([]);
    expect(bad('transport.request({ cmd: "mark_all" });')).toHaveLength(1);
    expect(bad('api.transport.state;')).toHaveLength(1);
  });
  it('only calls on api count: confirmer.cancel() or a list.hold() is not a core call', () => {
    expect(bad('confirmer.cancel("closed"); queue.hold(x); timer.release();')).toEqual([]);
    expect(bad('useFrame().api.hold(id);')).toHaveLength(1);
    expect(bad('ctx.api.mark({ id, state: "processed" });')).toHaveLength(1);
  });
  it('destructuring api, indexing it, or an unknown api function is refused', () => {
    expect(bad('const { mark_all } = api;')).toHaveLength(1);
    expect(bad('api["mark_all"](x);')).toHaveLength(1);
    expect(bad('api.wipe_everything();')).toHaveLength(1);
  });
  it('a traffic call needs gate: traffic on its ask() (W1)', () => {
    const act = (call: string, gate = '') => `ask({ title: "t", ${gate} act: async () => { await api.${call}; return { text: "" }; } });`;
    for (const call of ['compose_send(req)', 'retransmit({ id, to, confirm: "Y" })', 'release(id)', 'requeue(id)', 'qsl({ id, send: true })', 'qsl({ id, send })', 'qsl({ ...f })', 'qsl(f)',
      'parts_queue_send({ request: r, when: "NOW" })', 'parts_queue_send({ when: "NET" })']) {
      expect(bad(act(call)), call).toEqual([expect.stringMatching(/queues traffic/)]);
      expect(bad(act(call, "gate: 'traffic',")), call).toEqual([]);
      expect(bad(act(call, 'gate: g,')), `${call}: gate must be the literal`).toHaveLength(1);
      expect(bad(act(call, "gate: 'other',")), call).toHaveLength(1);
    }
    expect(bad('ask({ act: async () => { await api.call("release", { id }); return { text: "" }; } });')).toHaveLength(1);
  });
  it('a change that queues nothing needs no gate (W1)', () => {
    for (const call of ['qsl({ id })', 'qsl({ id, send: false })', 'hold(id)', 'cancel(id)', 'mark({ id, state: "processed" })', 'mark_all(x)', 'tag({ id, text })', 'parts_queue_drop(r)']) {
      expect(bad(`ask({ title: "t", act: async () => { await api.${call}; return { text: "" }; } });`), call).toEqual([]);
    }
  });
  it('get read without a question only in the function UNASKED names (W1)', () => {
    expect(bad(viaStore('api.get({ id: "a", read: true })', './src/confirm/store', 'markReadOnOpen'))).toEqual([]);
    // W4 re-check: even there, only through inStore.
    expect(bad('function markReadOnOpen(api, id) { return api.get({ id, read: true }); }')).toEqual([expect.stringMatching(STORE)]);
    expect(bad(viaStore('api.get({ id: "a", read: true })', './src/confirm/store', 'openIt'))).toHaveLength(1);
    expect(bad('function openIt(api, id) { return api.get({ id, read: true }); }')).toHaveLength(1);
    expect(bad('function markReadOnOpen(api, id) { return [1].map(() => api.get({ id, read: true })); }')).toHaveLength(1);
    expect(bad('function markReadOnOpen(api, id) { return api.call("get", { id, read: true }); }')).toHaveLength(1);
    expect(bad('function markReadOnOpen(api, id) { return api.mark({ id, state: "processed" }); }')).toHaveLength(1);
    expect(bad('api.get({ id, read: true });')).toHaveLength(1);
  });
  it('DIRECT calls act outside ask() only in the file that owns them (coordinator ruling, point 1)', () => {
    const at = (file: string, src: string) => checkSource(file, src).map((v) => v.what);
    const owner = '/w/apps/gale-web/src/screens/msg/direct.ts';
    for (const c of ['qsl({ id })', 'qsl({ id, send: false })', 'mark({ id, state })', 'tag({ id, text })', 'correct({ id, body })', 'hold(id)', 'export(id)']) {
      expect(at('src/screens/msg/direct.ts', viaStore(`api.${c}`)), c).toEqual([]);
      // W4 re-check: in the owner, but not through inStore.
      expect(at(owner, `async function f() { await api.${c}; }`), c).toEqual([expect.stringMatching(STORE)]);
      expect(at('src/screens/msg/direct.ts', `api.${c};`), c).toEqual([expect.stringMatching(STORE)]);
      expect(at('/w/apps/gale-web/src/screens/msg/Inbox.tsx', `api.${c};`), `${c} elsewhere`).toHaveLength(1);
      expect(at('/w/apps/gale-web/src/screens/msg/xdirect.ts', `api.${c};`), `${c} in a look-alike file`).toHaveLength(1);
      expect(at('/w/other/src/screens/msg/direct.ts.bak', `api.${c};`), `${c} in a look-alike file`).toHaveLength(1);
      expect(at('/w/apps/gale-web/src/old/screens/msg/direct.ts', `api.${c};`), `${c} in a direct.ts outside src/screens/msg`).toHaveLength(1);
    }
    // Only those calls: the rest of CHANGING is still asked, even in the owner.
    for (const c of ['qsl({ id, send: true })', 'qsl({ id, send })', 'qsl({ ...f })', 'qsl(f)', 'mark_all(x)', 'cancel(id)', 'release(id)', 'requeue(id)',
      'retransmit({ id, to, confirm: "Y" })', 'compose_send(r)', 'setup_station(c)', 'form_submit({ form })', 'purge({ dry_run: false })']) {
      expect(at(owner, `api.${c};`), c).toHaveLength(1);
    }
    expect(at(owner, 'api.call("mark", { id, state });')).toHaveLength(1);
  });
  it('review N1: property keys are normalised: send, "send", ["send"] and computed keys all count', () => {
    const owner = 'src/screens/msg/direct.ts';
    const at = (src: string) => checkSource(owner, src).map((v) => v.what);
    for (const arg of ["{ id, 'send': true }", '{ id, ["send"]: true }', '{ id, [k]: true }', '{ id, send: true as boolean }', '({ id, send: true })']) {
      expect(at(`api.qsl(${arg});`), arg).toHaveLength(1);
      expect(bad(`ask({ title: "t", act: async () => { await api.qsl(${arg}); return { text: "" }; } });`), `${arg} without the gate`).toHaveLength(1);
    }
    expect(at(viaStore("api.qsl({ id, 'send': false })"))).toEqual([]);
    expect(bad('api.get({ id, "read": true });')).toHaveLength(1);
    expect(bad('api.get({ id, [r]: true });')).toHaveLength(1);
    expect(bad('ask({ title: "t", "gate": "traffic", "act": async () => { await api.release(id); return { text: "" }; } });')).toEqual([]);
    expect(bad('ask({ title: "t", gate: "traffic" as const, act: async () => { await api.release(id); return { text: "" }; } });')).toEqual([]);
  });
  it('review N1: aliases of api are followed or refused', () => {
    // Followed: (), !, as and satisfies around api.
    for (const a of ['(api)', 'api!', '(api as Api)', '(api satisfies Api)', 'ctx["api"]']) {
      expect(bad(`${a}.mark_all(x);`), a).toHaveLength(1);
    }
    // Refused: a second name, a renamed destructuring, a spread, an Api parameter by another name.
    expect(bad('const a = api; a.mark_all(x);')).not.toEqual([]);
    expect(bad('let a; a = api;')).toHaveLength(1);
    expect(bad('const { api: a } = useFrame();')).toHaveLength(1);
    expect(bad('const o = { ...api };')).toHaveLength(1);
    expect(bad('function f(x: Api) { return x.mark_all(y); }')).toHaveLength(1);
    expect(bad('const f = (core: Api) => core.hold(id);')).toHaveLength(1);
    // .call, .apply, a parenthesised callee or passing api.x on: refused.
    for (const c of ['api.mark_all.call(null, x);', 'api.mark_all.apply(null, [x]);', '(api.mark_all)(x);', 'run(api.mark_all);', 'const f = api.hold;', 'api.status.bind(api);']) {
      expect(bad(c), c).not.toEqual([]);
    }
    // Still fine: the usual forms.
    expect(bad('const { api, ask } = useFrame(); api.status();')).toEqual([]);
    expect(bad('function g(api: Api) { return api.status(); }')).toEqual([]);
    expect(bad('function doMark(api: Api, m: string) { return api.status(); } doMark(api, m);')).toEqual([]);
  });
  it('W1 leftover 1: api anywhere but a direct api.name(...) call is refused, each way it could hide', () => {
    const hidden: [string, string][] = [
      ['Reflect.get', 'Reflect.get(api, "mark_all")(x);'],
      ['Reflect.apply', 'Reflect.apply(api.mark_all, api, [x]);'],
      ['Object.values', 'Object.values(api)[0](x);'],
      ['Object.entries', 'for (const [, f] of Object.entries(api)) f(x);'],
      ['Object.assign', 'const o = Object.assign({}, api); o.mark_all(x);'],
      ['an array', '[api][0].mark_all(x);'],
      ['an object under another key', '({ a: api }).a.mark_all(x);'],
      ['an object under the key api, outside App.tsx', '({ api }).api.mark_all(x);'],
      ['an object under the key api, written out', '({ api: api }).api.mark_all(x);'],
      ['an arrow body', 'const get = () => api; get().mark_all(x);'],
      ['a return', 'function get() { return api; } get().mark_all(x);'],
      ['a comma', '(0, api).mark_all(x);'],
      ['a conditional, true side', 'const a = c ? api : other; a.mark_all(x);'],
      ['a conditional, both sides', '(c ? api : api).mark_all(x);'],
      ['an or', '(api || other).mark_all(x);'],
      ['a nullish default', '(api ?? other).mark_all(x);'],
      ['a template', 'String(`${api}`);'],
      ['await', 'async function f() { (await api).mark_all(x); }'],
      ['new', 'new api.mark_all(x);'],
      ['a tagged template', 'api.mark_all`x`;'],
      ['a parameter by another name', 'function f(core) { return core.mark_all(x); } f(api);'],
      ['a parameter by another name, typed', 'function f(core: object) { return core; } f(api);'],
      ['a parameter typed any', 'function f(x: any) { return x.mark_all(y); } f(api);'],
      ['a rest parameter', 'function f(...xs: unknown[]) { return xs; } f(api);'],
      ['a function the check cannot resolve', 'doMark(api, m);'],
      ['a callback whose type names api', 'function each(cb: (api: Api) => void, api: Api) { cb(api); } each((x) => x.mark_all(y), api);'],
      ['.call with api', 'function f(api: Api) { return api.status(); } f.call(null, api);'],
      ['.bind with api', 'function f(api: Api) { return api.status(); } f.bind(null, api)();'],
      ['the string api', 'Reflect.get(useFrame(), "api").mark_all(x);'],
      ['the string api, in an array', 'const k = ["api"]; useFrame()[k[0]].mark_all(x);'],
      ['an import under another name', 'import { api as core } from "./elsewhere"; core.mark_all(x);'],
      ['a default of another name', 'function f(core = api) { return core.mark_all(x); }'],
      ['a hook from somewhere else', 'function useMemo(f: unknown, d: unknown[]) { return d; } useMemo(() => 1, [api])[0].mark_all(x);'],
      ['a hook not imported from react', 'useEffect(() => {}, [api]);'],
      ['a JSX attribute', 'const e = <Thing api={api} />;'],
    ];
    for (const [what, src] of hidden) expect(bad(src), what).not.toEqual([]);
    // A parameter typed any is refused on its own, wherever api is.
    expect(bad('function f(x: any) { return x; }')).toEqual([expect.stringMatching(/typed any/)]);
  });
  it('W1 leftover 1: the forms that can be followed still pass', () => {
    const at = (file: string, src: string) => checkSource(file, src).map((v) => v.what);
    expect(bad('import { useEffect, useMemo } from "react"; useEffect(() => { void api.status(); }, [api, x]); useMemo(() => 1, [api]);')).toEqual([]);
    expect(bad('function run(api: Api, n: number) { return api.status(); } run(api, 1);')).toEqual([]);
    expect(bad('const run = (api: Api) => api.status(); run(useFrame().api);')).toEqual([]);
    expect(bad('class C { constructor(api: Api) { void api.status(); } } new C(api);')).toEqual([]);
    expect(bad('const { api } = useFrame(); const ctxApi = 1; api.status();')).toEqual([]);
    expect(bad('let api = make(); api = make(); api.status();')).toEqual([]);
    expect(bad('const x = ctx["api"].status();')).toEqual([]);
    // The frame root builds the context and the Confirmer's deps with api in them; nothing else may.
    expect(at('src/App.tsx', 'const ctx = { state, api, ask }; const c = new Confirmer({ api: api, say });')).toEqual([]);
    expect(at('src/screens/msg/Inbox.tsx', 'const ctx = { state, api, ask };')).toHaveLength(1);
  });
  it('W1 leftover 1: with the real Api type, a parameter or value that holds api by another name is refused', () => {
    const at = (src: string) => checkSource('src/screens/planted.tsx', `import type { Api } from '../core/api';\nimport type { FrameCtx } from '../state/context';\n${src}`).map((v) => v.what);
    expect(at('type A = Api; export function f(core: A) { return core.mark_all({ list: "pending", state: "processed" }); }')).not.toEqual([]);
    expect(at("export function f(core: FrameCtx['api']) { return core.status(); }")).not.toEqual([]);
    expect(at('export function f(ctx: FrameCtx) { const k = ctx; return k.api.status(); }')).toEqual([]);
    expect(at('export function f(ctx: FrameCtx) { return [ctx.api][0].status(); }')).not.toEqual([]);
    expect(at('export function f(api: Api) { return api.status(); }')).toEqual([]);
    // Each rule on its own (mutation check): a parameter typed Api by an alias, with no use;
    // a value of type Api from a call; the same inside a union.
    expect(at('type A = Api; export function f(core: A) { void 0; }')).toEqual([expect.stringMatching(/takes api must be named api/)]);
    expect(at('declare function get(): Api; export const s = get().status();')).toEqual([expect.stringMatching(/holds api under a form/)]);
    expect(at('declare function get(): Api | null; export const s = get()!.status();')).toEqual([expect.stringMatching(/holds api under a form/)]);
  });
  it('W1 leftover 1: api goes only to a parameter named api, in a function the guard also reads', () => {
    // A rest parameter named api takes a list, not api.
    expect(bad('function f(...api: unknown[]) { void 0; } f(api);')).toEqual([expect.stringMatching(/parameter not named api/)]);
    // A function outside the guarded folders is not read, whatever its parameter is called.
    const helper = { 'src/core/planted-helper.ts': 'export function use(api: { mark_all: (x: object) => void }) { api.mark_all({}); }' };
    expect(checkSource('src/screens/planted.tsx', 'import { use } from "../core/planted-helper"; declare const api: never; use(api);', helper).map((v) => v.what))
      .toEqual([expect.stringMatching(/not one declared in a guarded file/)]);
    const screenHelper = { 'src/screens/planted-helper.ts': 'export function use(api: { status: () => void }) { api.status(); }' };
    expect(checkSource('src/screens/planted.tsx', 'import { use } from "./planted-helper"; declare const api: never; use(api);', screenHelper)).toEqual([]);
  });
  it('a change inside the act passed to ask() is allowed, and reads are allowed anywhere', () => {
    expect(bad('ask({ title: "t", act: async () => { const r = await api.mark_all(x); return { text: String(r.ok) }; } });')).toEqual([]);
    expect(bad('ask({ act: async function () { await api.hold(id); return { text: "" }; } });')).toEqual([]);
    expect(bad('api.status(); api.list({ dir: "in" }); api.compose_check(r); api.guide_help({ screen: "MAIN" });')).toEqual([]);
  });

  // ---- W3: the BBS and TUNER rules ----
  it('W3: bbs_set turning machine mode or routing ON needs the traffic gate; other fields are asked without it', () => {
    const act = (arg: string, gate = '') => `ask({ title: "t", ${gate} act: async () => { await api.bbs_set(${arg}); return { text: "" }; } });`;
    for (const arg of ['{ machine_mode: true }', '{ routing: true }', '{ machine_mode: on }', '{ ...changes }', 'changes', '{ machine_mode: false, ...changes }',
      '{ ...plain, machine_mode: undefined, [k]: true }', '{ "routing": true }', '{ ["machine_mode"]: true }', '{ routing: c ? true : false }']) {
      expect(bad(act(arg)), arg).toEqual([expect.stringMatching(/ON is protected/)]);
      expect(bad(act(arg, "gate: 'traffic',")), arg).toEqual([]);
    }
    for (const arg of ['{ purge_days: 31 }', '{ machine_mode: false }', '{ routing: false }', '{ ...plain, machine_mode: undefined, routing: undefined }',
      '{ ...plain, machine_mode: off ? false : undefined, routing: void 0 }', '{ broadcast_ri: ri }']) {
      expect(bad(act(arg)), arg).toEqual([]);
    }
    expect(bad('api.bbs_set({ purge_days: 31 });')).toHaveLength(1);
  });
  it('W3: route_rerun reads with dry_run true; otherwise it is traffic, in ask() with the gate', () => {
    expect(bad('api.route_rerun({ dry_run: true });')).toEqual([]);
    for (const arg of ['{ dry_run: false }', '{ dry_run: d }', '{ dry_run: true, ...o }', '{}', 'o', '{ dry_run: !0 }']) {
      expect(bad(`api.route_rerun(${arg});`), arg).toHaveLength(1);
      expect(bad(`ask({ title: "t", act: async () => { await api.route_rerun(${arg}); return { text: "" }; } });`), arg).toEqual([expect.stringMatching(/queues traffic/)]);
      expect(bad(`ask({ title: "t", gate: 'traffic', act: async () => { await api.route_rerun(${arg}); return { text: "" }; } });`), arg).toEqual([]);
    }
  });
  it('W3: purge reads with dry_run true; the real purge is protected: in ask() with a check', () => {
    expect(bad('api.purge({ dry_run: true, limit: 200 });')).toEqual([]);
    expect(bad('api.purge({ dry_run: false });')).toHaveLength(1);
    expect(bad('ask({ title: "t", act: async () => { await api.purge({ dry_run: false }); return { text: "" }; } });')).toEqual([expect.stringMatching(/protected/)]);
    expect(bad('ask({ title: "t", check: async () => ({ ok: true }), act: async () => { await api.purge({ dry_run: false }); return { text: "" }; } });')).toEqual([]);
    expect(bad('ask({ title: "t", check: async () => ({ ok: true }), ...o, act: async () => { await api.purge({ dry_run: false }); return { text: "" }; } });')).toEqual([expect.stringMatching(/protected/)]);
    expect(bad('ask({ title: "t", check: undefined, act: async () => { await api.purge({ dry_run: false }); return { text: "" }; } });')).toEqual([expect.stringMatching(/protected/)]);
  });
  it('W3: the guard, alias and route edits are asked', () => {
    for (const c of ['guard_set(items)', 'alias_set({ ri, members })', 'alias_del(ri)', 'route_set(rule)', 'route_del(id)', 'route_move({ id, dir: "up" })', 'tuner_store()', 'tuner_set({ L: 1, C: 2, hilo: "lo" })']) {
      expect(bad(`api.${c};`), c).toHaveLength(1);
      expect(bad(`ask({ title: "t", act: async () => { await api.${c}; return { text: "" }; } });`), c).toEqual([]);
    }
  });
  it('W3: a tune is traffic; the relays act at once only in screens/tuner/direct.ts', () => {
    expect(bad('ask({ title: "t", act: async () => { await api.tuner_tune({ kind: "full", confirm: "Y" }); return { text: "" }; } });')).toEqual([expect.stringMatching(/queues traffic/)]);
    expect(bad('ask({ title: "t", gate: "traffic", act: async () => { await api.tuner_tune({ kind: "full", confirm: "Y" }); return { text: "" }; } });')).toEqual([]);
    const at = (file: string, src: string) => checkSource(file, src).map((v) => v.what);
    for (const c of ['tuner_bypass()', 'tuner_antenna({ port: 2 })', 'tuner_recall({ channel: name })']) {
      expect(at('src/screens/tuner/direct.ts', viaStore(`api.${c}`)), c).toEqual([]);
      expect(at('src/screens/tuner/direct.ts', `api.${c};`), c).toEqual([expect.stringMatching(STORE)]);
      expect(at('src/screens/tuner/Tuner.tsx', `api.${c};`), c).toHaveLength(1);
      expect(at('src/screens/msg/direct.ts', `api.${c};`), c).toHaveLength(1);
    }
    for (const c of ['tuner_tune({ kind: "full", confirm: "Y" })', 'tuner_store()', 'tuner_set({ L: 1, C: 1, hilo: "hi" })']) {
      expect(at('src/screens/tuner/direct.ts', `api.${c};`), c).toHaveLength(1);
    }
  });

  it('ruling 2: the OFF lane in screens/bbs/direct.ts carries only machine_mode and routing, each the literal false', () => {
    const at = (file: string, src: string) => checkSource(file, src).map((v) => v.what);
    const owner = 'src/screens/bbs/direct.ts';
    for (const arg of ['{ machine_mode: false }', '{ routing: false }', '{ machine_mode: false, routing: false }', '{ "routing": false }', '{ routing: false as const }']) {
      expect(at(owner, viaStore(`api.bbs_set(${arg})`)), arg).toEqual([]);
      expect(at(owner, `api.bbs_set(${arg});`), arg).toEqual([expect.stringMatching(STORE)]);
    }
    // Never ON, never anything else, never a value or a shape it can't read.
    for (const arg of ['{ machine_mode: true }', '{ routing: true }', '{ routing: on }', '{ routing: !1 }', '{ machine_mode: undefined }', '{ routing: void 0 }',
      '{ routing: c ? false : true }', '{ routing: false, machine_mode: true }', '{ routing: false, purge_days: 3 }', '{ routing: false, ...o }', '{ ...o, routing: false }',
      '{ [k]: false }', '{ routing }', '{}', 'o', '', '{ routing: false, broadcast_ri: "" }']) {
      expect(at(owner, `api.bbs_set(${arg});`), arg).toEqual([expect.stringMatching(/may only turn machine_mode or routing OFF/)]);
    }
    expect(at(owner, 'api.call("bbs_set", { routing: false });')).toHaveLength(1);
    // Outside the owner, even the OFF write is asked.
    for (const f of ['src/screens/bbs/BbsRoutes.tsx', 'src/screens/bbs/acts.ts', 'src/screens/msg/direct.ts', 'src/screens/tuner/direct.ts']) {
      expect(at(f, 'api.bbs_set({ routing: false });'), f).toHaveLength(1);
      expect(at(f, 'api.route_move({ id, dir: "up" });'), f).toHaveLength(1);
    }
    // The move is direct in the owner; the other BBS changes are not.
    expect(at(owner, viaStore('api.route_move({ id: "1", dir: "up" })'))).toEqual([]);
    for (const c of ['route_set(r)', 'route_del(id)', 'route_rerun({ dry_run: false })', 'guard_set(x)', 'purge({ dry_run: false })']) expect(at(owner, `api.${c};`), c).toHaveLength(1);
    // Inside an ask, ON still needs the gate: the OFF lane changes nothing there.
    expect(bad('ask({ title: "t", act: async () => { await api.bbs_set({ routing: true }); return { text: "" }; } });')).toEqual([expect.stringMatching(/ON is protected/)]);
  });

  // ---- N1 (W2 review): ask comes only from the frame context ----
  const planted = (src: string) => checkSource('src/screens/planted.tsx', `import { useFrame } from '../state/context';\nimport type { Api } from '../core/api';\nimport type { ConfirmSpec } from '../confirm/controller';\n${src}`).map((v) => v.what);
  const ACT = '{ title: "t", question: "q", lines: [], act: async () => { await api.mark_all({ list: "pending", state: "processed" }); return { text: "" }; } }';
  it('N1: the frame\'s ask, from useFrame() or a parameter fed it by name, still passes', () => {
    expect(planted(`export function S() { const { api, ask } = useFrame(); ask(${ACT}); }`)).toEqual([]);
    expect(planted(`function go(ask: (s: ConfirmSpec) => void, api: Api) { ask(${ACT}); }\nexport function S() { const { api, ask } = useFrame(); go(ask, api); }`)).toEqual([]);
  });
  it('N1: a screen may not define or accept its own ask', () => {
    const own: [string, string][] = [
      ['a const', `export function S() { const { api } = useFrame(); const ask = (s: ConfirmSpec) => void s.act(); ask(${ACT}); }`],
      ['a function', `function ask(s: ConfirmSpec) { void s.act(); }\nexport function S() { const { api } = useFrame(); ask(${ACT}); }`],
      ['a let', `export function S() { const { api } = useFrame(); let ask = (s: ConfirmSpec) => void s.act(); ask = ask; ask(${ACT}); }`],
      ['props', `export function S({ ask }: { ask: (s: ConfirmSpec) => void }) { const { api } = useFrame(); ask(${ACT}); }`],
      ['a renamed part of something else', `export function S(o: { go: (s: ConfirmSpec) => void }) { const { api } = useFrame(); const { go: ask } = o; ask(${ACT}); }`],
      ['a parameter with a default', `export function S(ask = (s: ConfirmSpec) => void s.act()) { const { api } = useFrame(); ask(${ACT}); }`],
      ['a fake passed to a parameter named ask', `function go(ask: (s: ConfirmSpec) => void, api: Api) { ask(${ACT}); }\nexport function S() { const { api } = useFrame(); go((s) => void s.act(), api); }`],
      ['another name passed to a parameter named ask', `function go(ask: (s: ConfirmSpec) => void, api: Api) { ask(${ACT}); }\nexport function S() { const { api, ask: q } = useFrame(); go(q, api); }`],
      ['the function that asks passed on', `function go(ask: (s: ConfirmSpec) => void, api: Api) { ask(${ACT}); }\nexport function S() { const { api } = useFrame(); const f = go; f((s) => void s.act(), api); }`],
      ['the function that asks called through .call', `function go(ask: (s: ConfirmSpec) => void, api: Api) { ask(${ACT}); }\nexport function S() { const { api } = useFrame(); go.call(null, (s: ConfirmSpec) => void s.act(), api); }`],
      ['ask with a default from useFrame', `export function S() { const { api, ask = (s: ConfirmSpec) => void s.act() } = useFrame(); ask(${ACT}); }`],
      ['ask taken from an object, not useFrame()', `const o = { ask: (s: ConfirmSpec) => void s.act() };\nexport function S() { const { api } = useFrame(); const { ask } = o; ask(${ACT}); }`],
    ];
    for (const [what, src] of own) expect(planted(src), what).not.toEqual([]);
    expect(checkSource('src/screens/planted.tsx', 'import { ask } from "../confirm/planted-ask";\nask({ act: async () => ({ text: "" }) });', { 'src/confirm/planted-ask.ts': 'export function ask(s: { act: () => unknown }) { void s.act(); }' }).map((v) => v.what)).not.toEqual([]);
  });
  it('N1: defining an ask is refused on its own, called or not', () => {
    expect(planted('export const ask = (s: ConfirmSpec) => void s.act();')).toEqual([expect.stringMatching(/may not define its own ask/)]);
    expect(planted('export function ask(s: ConfirmSpec) { void s.act(); }')).toEqual([expect.stringMatching(/may not define its own ask/)]);
    expect(planted('export function S({ ask }: { ask: (s: ConfirmSpec) => void }) { void ask; }')).toEqual([expect.stringMatching(/other than useFrame/)]);
  });
  it('N1: a function that asks may only be called directly (no api in the arguments to hide it)', () => {
    const go = `function go(ask: (s: ConfirmSpec) => void) { const { api } = useFrame(); ask(${ACT}); }\n`;
    expect(planted(`${go}export function S() { const { ask } = useFrame(); go(ask); }`)).toEqual([]);
    expect(planted(`${go}export function S() { go.call(null, (s: ConfirmSpec) => void s.act()); }`)).toEqual([expect.stringMatching(/may only be called directly/)]);
    expect(planted(`${go}export function S() { [go][0]((s: ConfirmSpec) => void s.act()); }`)).not.toEqual([]);
    expect(planted(`${go}export const later = go;`)).toEqual([expect.stringMatching(/may only be called directly/)]);
  });
  it('N1: the frame context passed to a function declared in a guarded file is followed', () => {
    expect(planted("function read(ctx: import('../state/context').FrameCtx) { return ctx.say; }\nexport function S() { const ctx = useFrame(); void read(ctx); }")).toEqual([]);
    expect(planted("function read(ctx: import('../state/context').FrameCtx) { return ctx.say; }\nexport function S() { void read(useFrame()); }")).toEqual([]);
  });
  it('N1: a traffic gate followed by a spread does not count', () => {
    const act = (pre: string) => `ask({ title: "t", ${pre} act: async () => { await api.release(id); return { text: "" }; } });`;
    expect(bad(act("gate: 'traffic',"))).toEqual([]);
    for (const pre of ["gate: 'traffic', ...o,", "gate: 'traffic', ...{ gate: undefined },", "gate: 'traffic', [k]: 1,", "gate: 'traffic', gate: g,", "...o, gate: 'traffic', ...p,"]) {
      expect(bad(act(pre)), pre).toEqual([expect.stringMatching(/queues traffic/)]);
    }
    expect(bad(act("...o, gate: 'traffic',"))).toEqual([]);
  });
  it('N1: no change call inside a timer or the microtask queue in an act', () => {
    for (const body of [
      'setTimeout(() => { void api.mark_all(x); }, 10);',
      'queueMicrotask(() => { void api.mark_all(x); });',
      'window.setTimeout(() => void api.mark_all(x), 0);',
      'globalThis["queueMicrotask"](() => void api.mark_all(x));',
      'setInterval(() => void api.mark_all(x), 1000);',
      'requestAnimationFrame(() => void api.mark_all(x));',
      'await new Promise((r) => setTimeout(r, 1000)); await api.mark_all(x);',
      'const later = setTimeout; later(() => void api.mark_all(x), 0);',
    ]) expect(bad(`ask({ title: "t", act: async () => { ${body} return { text: "" }; } });`), body).not.toEqual([]);
    // A timer outside an act is not a question's business.
    expect(bad('setTimeout(() => say("x"), 10);')).toEqual([]);
  });
  // ---- W3 review N1: nothing started in an act or a check runs after it ----
  const inPart = (part: 'act' | 'check', body: string) => part === 'act'
    ? `ask({ title: "t", question: "q", lines: [], act: async () => { ${body} return { text: "" }; } });`
    : `ask({ title: "t", question: "q", lines: [], check: async () => { ${body} return { ok: true as const }; }, act: async () => ({ text: "" }) });`;
  const TIMER = /timer or the microtask queue inside an? (act|check)/;
  const PROP = (n: string) => new RegExp(`\\.${n} inside an act or check`);
  const UNAWAITED = /promise is not awaited inside an act or check/;
  const ASYNC = /an async function inside an act or check/;
  const NEWP = /new Promise inside an act or check/;
  const DEFERRED: [string, string, RegExp][] = [
    ['setTimeout', 'setTimeout(() => undefined, 0);', TIMER],
    ['setInterval', 'setInterval(() => undefined, 10);', TIMER],
    ['window.setTimeout', 'window.setTimeout(() => undefined, 0);', TIMER],
    ["globalThis['setInterval']", "globalThis['setInterval'](() => undefined, 0);", TIMER],
    ['addEventListener', "window.addEventListener('focus', () => undefined);", PROP('addEventListener')],
    ['.then', 'await api.status().then(() => undefined);', PROP('then')],
    ['.catch', 'await api.status().catch(() => undefined);', PROP('catch')],
    ['.finally', 'await api.status().finally(() => undefined);', PROP('finally')],
    ["['then']", "void api.status()['then'];", PROP('then')],
    ['queueMicrotask', 'queueMicrotask(() => undefined);', TIMER],
    ['requestAnimationFrame', 'requestAnimationFrame(() => undefined);', TIMER],
    ['an async function called and not awaited', 'const go = async () => { await api.status(); }; void go;', ASYNC],
    ['a promise not awaited (void)', 'void api.status();', UNAWAITED],
    ['a promise not awaited (bare)', 'api.status();', UNAWAITED],
    ['a promise kept to await later', 'const p = api.status(); await p;', UNAWAITED],
    ['a promise in an array', 'await Promise.all([api.status()]);', UNAWAITED],
    ['an async callback', 'await Promise.all([1].map(async () => { await api.status(); }));', ASYNC],
    ['new Promise', 'await new Promise<void>((r) => r());', NEWP],
    ['new globalThis.Promise', 'await new globalThis.Promise<void>((r) => r());', NEWP],
  ];
  it('W3 N1: deferred work inside an act is refused, each way it could be started', () => {
    for (const [what, body, re] of DEFERRED) expect(planted(`export function S() { const { api, ask } = useFrame(); ${inPart('act', body)} }`), what).toEqual(expect.arrayContaining([expect.stringMatching(re)]));
  });
  it('W3 N1: deferred work inside a check is refused too', () => {
    for (const [what, body, re] of DEFERRED) expect(planted(`export function S() { const { api, ask } = useFrame(); ${inPart('check', body)} }`), what).toEqual(expect.arrayContaining([expect.stringMatching(re)]));
  });
  it('W3 N1: an act or check that awaits each call, or hands its promise back, still passes', () => {
    for (const body of ['await api.status();', 'const r = await api.status(); void r;', 'for (const x of [1, 2]) { void x; await api.status(); }']) {
      expect(planted(`export function S() { const { api, ask } = useFrame(); ${inPart('act', body)} }`), body).toEqual([]);
      expect(planted(`export function S() { const { api, ask } = useFrame(); ${inPart('check', body)} }`), body).toEqual([]);
    }
    expect(planted('export function S() { const { api, ask } = useFrame(); ask({ title: "t", question: "q", lines: [], act: () => api.status().then ? Promise.resolve({ text: "" }) : Promise.resolve({ text: "" }) }); }')).not.toEqual([]);
    expect(planted('function done() { return Promise.resolve({ text: "" }); }\nexport function S() { const { ask } = useFrame(); ask({ title: "t", question: "q", lines: [], act: () => done() }); }')).toEqual([]);
    // Outside an act or check, the screen may use promises as it likes.
    expect(planted('export function S() { const { api } = useFrame(); void api.status().then(() => undefined); }')).toEqual([]);
  });
  it('W3 N1: a timer is never put under another name, anywhere in a screen or frame file', () => {
    for (const [what, src] of [
      ['const', 'export const later = setTimeout;'],
      ['window.', 'export const later = window.setTimeout;'],
      ['element', "export const later = globalThis['setInterval'];"],
      ['destructured', 'const { setTimeout: later } = window;\nexport { later };'],
      ['destructured by name', 'const { queueMicrotask } = window;\nexport { queueMicrotask };'],
      ['passed on', 'export function S(f: (x: unknown) => void) { f(setTimeout); }'],
    ] as [string, string][]) expect(planted(src), what).toEqual(expect.arrayContaining([expect.stringMatching(/timer (under|taken out under) another name/)]));
    expect(planted('export function S() { const t = setTimeout(() => undefined, 5); clearTimeout(t); }')).toEqual([]);
  });
  it('W3 N1: no WebSocket of its own and no raw request, anywhere in a screen or frame file', () => {
    for (const [what, src] of [
      ['new WebSocket', "export const s = new WebSocket('ws://127.0.0.1:4101/ws');"],
      ['new window.WebSocket', "export const s = new window.WebSocket('ws://127.0.0.1:4101/ws');"],
      ['WebSocket under another name', 'const W = WebSocket;\nexport const s = new W("x");'],
      ["globalThis['WebSocket']", "export const W = globalThis['WebSocket'];"],
    ] as [string, string][]) expect(planted(src), what).toEqual(expect.arrayContaining([expect.stringMatching(/WebSocket of its own/)]));
    const t = 'const t = { request: (r: { cmd: string }) => Promise.resolve(r) };\n';
    for (const [what, src] of [
      ['x.request(...)', `${t}export function S() { void t.request({ cmd: 'mark_all' }); }`],
      ["x['request'](...)", `${t}export function S() { void t['request']({ cmd: 'mark_all' }); }`],
      ['x.request read', `${t}export const r = t.request;`],
      ["x['request'] read", `${t}export const r = t['request'];`],
      ['destructured', `${t}const { request } = t;\nexport { request };`],
      ['renamed', `${t}const { request: go } = t;\nexport { go };`],
      ['an untyped request', 'export function S(o: { [k: string]: unknown }) { void o.request; }'],
    ] as [string, string][]) expect(planted(src), what).toEqual(expect.arrayContaining([expect.stringMatching(/raw request\(\)/)]));
    // A RESENDS row's request id is data, not a call.
    expect(planted("export function S(row: { request: string }, f: { request?: string | number }) { void row.request; void row['request']; void f?.request; }")).toEqual([]);
  });
  // ---- W4 review N1: what the W3 rules missed ----
  const inAct = (body: string, pre = '') => planted(`${pre}export function S() { const { api, ask } = useFrame(); ask({ title: "t", question: "q", lines: [], act: async () => { ${body} return { text: "" }; } }); }`);
  const inCheck = (body: string, pre = '') => planted(`${pre}export function S() { const { api, ask } = useFrame(); ask({ title: "t", question: "q", lines: [], check: async () => { ${body} return { ok: true as const }; }, act: async () => { void api; return { text: "" }; } }); }`);
  it('W4 N1: deferral through a helper declared outside the act is followed and refused', () => {
    const HELPER = /calls a function that starts work running later/;
    for (const [what, pre, body] of [
      ['a timer in a helper', 'function later(f: () => void) { setTimeout(f, 0); }\n', 'later(() => undefined);'],
      ['a helper calling a helper with a timer', 'function deep(f: () => void) { setInterval(f, 5); }\nfunction later(f: () => void) { deep(f); }\n', 'later(() => undefined);'],
      ['an arrow helper with then', 'const later = (p: Promise<unknown>) => { void p.then(() => undefined); };\n', 'later(Promise.resolve());'],
      ['a helper with a listener', 'function later() { window.addEventListener("focus", () => undefined); }\n', 'later();'],
      ['a helper with an observer', 'function later() { return new MutationObserver(() => undefined); }\n', 'later();'],
      ['a helper with an on* handler', 'function later(w: { onmessage: unknown }) { w.onmessage = () => undefined; }\n', 'later({ onmessage: null });'],
    ] as [string, string, string][]) {
      expect(inAct(body, pre), what).toEqual(expect.arrayContaining([expect.stringMatching(HELPER)]));
      expect(inCheck(body, pre), what).toEqual(expect.arrayContaining([expect.stringMatching(HELPER)]));
    }
    // A helper that only computes still passes.
    expect(inAct('const n = twice(2); void n;', 'function twice(x: number) { return x * 2; }\n')).toEqual([]);
  });
  it('W4 N1: a change made in a callback inside an act is refused; at the act\'s own level it passes', () => {
    const CB = /inside a callback in an act/;
    for (const body of [
      '[1, 2].forEach(() => { void api.mark_all({ list: "pending", state: "processed" }); });',
      'await Promise.all(["a"].map((id) => api.mark({ id, state: "processed" })));',
      '["a"].filter((id) => !!api.mark({ id, state: "processed" }));',
      '["a"].reduce((p, id) => p.then(() => api.mark({ id, state: "processed" })), Promise.resolve({ ok: true }) as Promise<unknown>);',
      'const each = (id: string) => api.mark({ id, state: "processed" }); await each("a");',
    ]) expect(inAct(body), body).toEqual(expect.arrayContaining([expect.stringMatching(CB)]));
    expect(inAct('for (const id of ["a", "b"]) await api.mark({ id, state: "processed" });')).toEqual([]);
  });
  it('W4 N1: on* handlers and observers made inside an act or check are refused', () => {
    for (const [body, re] of [
      ['const ws = { onmessage: null as unknown }; ws.onmessage = () => undefined;', /on\* handler set inside/],
      ['document.body.onclick = () => undefined;', /on\* handler set inside/],
      ['new MutationObserver(() => undefined);', /observer made inside/],
      ['new IntersectionObserver(() => undefined);', /observer made inside/],
      ['new ResizeObserver(() => undefined);', /observer made inside/],
    ] as [string, RegExp][]) {
      expect(inAct(body), body).toEqual(expect.arrayContaining([expect.stringMatching(re)]));
      expect(inCheck(body), body).toEqual(expect.arrayContaining([expect.stringMatching(re)]));
    }
    // .on, a data field, is not a handler.
    expect(inAct('const r = await api.status(); const on = r.on === true; void on;')).toEqual([]);
  });
  it('W4 N1: WebSocket by any name the guard can\'t read, anywhere', () => {
    for (const [what, src, re] of [
      ['globalThis[k]', 'const k = "Web" + "Socket";\nexport const W = (globalThis as unknown as Record<string, unknown>)[k];', /computed name hides what it reads/],
      ['window[k]', 'export function S(k: string) { return (window as unknown as Record<string, unknown>)[k]; }', /computed name hides what it reads/],
      ['self[k]', 'export function S(k: string) { return (self as unknown as Record<string, unknown>)[k]; }', /computed name hides what it reads/],
      ['Reflect.get', 'export const W = Reflect.get(globalThis, "Web" + "Socket");', /Reflect\.get reads by a name/],
      ['getOwnPropertyDescriptor', 'export const W = Object.getOwnPropertyDescriptor(globalThis, "Web" + "Socket");', /Object\.getOwnPropertyDescriptor reads by a name/],
      ['Reflect.construct', 'export const W = (C: new () => object) => Reflect.construct(C, []);', /Reflect\.construct reads by a name/],
    ] as [string, string, RegExp][]) expect(planted(src), what).toEqual(expect.arrayContaining([expect.stringMatching(re)]));
  });
  it('W4 N1: request by reflection, by a computed name, or through a cast', () => {
    const t = 'const t = { request: (r: { cmd: string }) => Promise.resolve(r) };\n';
    for (const [what, src, re] of [
      ["Reflect.get(t, 'request')", `${t}export const r = Reflect.get(t, 'request');`, /Reflect\.get reads by a name/],
      ['a computed name', `${t}export function S(k: 'request') { void t[k]({ cmd: 'mark_all' }); }`, /raw request\(\)|computed name hides what it calls/],
      ['a built name', `${t}export function S() { void (t as Record<string, any>)['req' + 'uest']({ cmd: 'mark_all' }); }`, /computed name hides what it calls/],
      ['as any', `${t}export function S(x: unknown) { void (x as any).request({ cmd: 'mark_all' }); }`, /raw request\(\)/],
      ['as a typed shape', `${t}export function S(x: unknown) { void (x as { request: (r: object) => void }).request({ cmd: 'mark_all' }); }`, /raw request\(\)/],
    ] as [string, string, RegExp][]) expect(planted(src), what).toEqual(expect.arrayContaining([expect.stringMatching(re)]));
  });
  it('W4 N1: fetch, XMLHttpRequest, EventSource and sendBeacon, anywhere', () => {
    for (const [what, src] of [
      ['fetch', "export const p = fetch('/x');"],
      ['window.fetch', "export const p = window.fetch('/x');"],
      ['fetch as a value', 'export const f = fetch;'],
      ['XMLHttpRequest', 'export const x = new XMLHttpRequest();'],
      ['window.XMLHttpRequest', 'export const x = new window.XMLHttpRequest();'],
      ['EventSource', "export const e = new EventSource('/x');"],
      ['sendBeacon', "export const b = navigator.sendBeacon('/x', 'y');"],
      ["navigator['sendBeacon']", "export const b = navigator['sendBeacon']('/x', 'y');"],
    ] as [string, string][]) expect(planted(src), what).toEqual(expect.arrayContaining([expect.stringMatching(/reaches outside the call list/)]));
  });
  // ---- W4 re-check: every change made at once goes through inStore; code from text; casts ----
  it('W4 re-check: a DIRECT change is made only as the body of the arrow handed to inStore, with the keypress\'s training', () => {
    const at = (src: string) => checkSource('src/screens/msg/direct.ts', src).map((v) => v.what);
    const imp = "import { inStore } from '../../confirm/store';\nimport type { Keypress } from '../../state/context';\n";
    const M = "api.mark({ id: 'a', state: 'processed' })";
    expect(at(`${imp}export function f(k: Keypress) { return inStore(api, k.training, () => ${M}); }`)).toEqual([]);
    for (const [what, src] of [
      ['bare', `export function f() { return ${M}; }`],
      ['after the arrow, not its body', `${imp}export function f(k: Keypress) { return inStore(api, k.training, async () => { await api.status(); return ${M}; }); }`],
      ['a look-alike inStore', `import type { Keypress } from '../../state/context';\nfunction inStore(api: unknown, t: boolean, f: () => unknown) { return f(); }\nexport function f(k: Keypress) { return inStore(api, k.training, () => ${M}); }`],
      ['inStore under another name', `import { inStore as go } from '../../confirm/store';\nimport type { Keypress } from '../../state/context';\nexport function f(k: Keypress) { return go(api, k.training, () => ${M}); }`],
      ['the change beside inStore', `${imp}export async function f(k: Keypress) { await inStore(api, k.training, () => api.status()); return ${M}; }`],
    ] as [string, string][]) expect(at(src), what).toEqual(expect.arrayContaining([expect.stringMatching(STORE)]));
  });
  it('W4 re-check: the training handed to inStore is exactly the frame\'s keypress (the reviewer\'s five bypasses, and more)', () => {
    const at = (src: string) => checkSource('src/screens/msg/direct.ts', src).map((v) => v.what);
    const imp = "import { inStore } from '../../confirm/store';\nimport type { Keypress } from '../../state/context';\nimport type { Api } from '../../core/api';\n";
    const M = "api.mark({ id: 'a', state: 'processed' })";
    for (const [what, src] of [
      // The reviewer's five (w4re2-evidence/zz-re.test.ts).
      ['1. training read fresh from the status', `${imp}export async function f(api: Api) { const training = (await api.status()).training === true; return inStore(api, training, () => ${M}); }`],
      ['2. a local const true', `${imp}export async function f(api: Api) { const training = true; return inStore(api, training, () => ${M}); }`],
      ['3. x.training of a status reply, through a choice', `${imp}export async function f(api: Api) { const s = await api.status(); return inStore(api, s.training === true ? true : false, () => ${M}); }`],
      ['4. x.training of a status reply, through a cast', `${imp}export async function f(api: Api) { const s = await api.status(); return inStore(api, s.training as boolean, () => ${M}); }`],
      ['5. a module training that can be set', `${imp}let training = false;\nexport function set(v: boolean) { training = v; }\nexport async function f(api: Api) { return inStore(api, training, () => ${M}); }`],
      // More of the same kind.
      ['shadowed by a callback parameter', `${imp}export async function f(api: Api) { return [true].map((training) => inStore(api, training, () => ${M}))[0]; }`],
      ['a literal', `${imp}export async function f(api: Api) { return inStore(api, false, () => ${M}); }`],
      ['a boolean parameter named training', `${imp}export async function f(api: Api, training: boolean) { return inStore(api, training, () => ${M}); }`],
      ['a status reply cast to a keypress', `${imp}export async function f(api: Api) { const s = await api.status(); return inStore(api, (s as unknown as Keypress).training, () => ${M}); }`],
      ['a keypress made here', `${imp}export async function f(api: Api) { const k: Keypress = { training: true }; return inStore(api, k.training, () => ${M}); }`],
      ['a keypress parameter with a default', `${imp}export async function f(api: Api, k: Keypress = { training: true }) { return inStore(api, k.training, () => ${M}); }`],
      ['a keypress parameter reassigned', `${imp}export async function f(api: Api, k: Keypress) { k = { training: false }; return inStore(api, k.training, () => ${M}); }`],
      ['k.training in a paren', `${imp}export async function f(api: Api, k: Keypress) { return inStore(api, (k.training), () => ${M}); }`],
      ['k.training cast', `${imp}export async function f(api: Api, k: Keypress) { return inStore(api, k.training as boolean, () => ${M}); }`],
    ] as [string, string][]) expect(at(src), what).toEqual(expect.arrayContaining([expect.stringMatching(STORE)]));
  });
  it('W4 re-check: a Keypress parameter is fed only the frame\'s keypress; only the frame makes one', () => {
    const imp = "import { useFrame, type Keypress } from '../state/context';\n";
    const take = 'function take(k: Keypress) { return k.training; }\n';
    const KP = /a keypress is the frame's, handed on by name|a keypress is made only by the frame|training assigned/;
    const p = (src: string) => checkSource('src/screens/planted.tsx', imp + take + src).map((v) => v.what);
    // Handed on by name from an action's run, or this showing's: passes.
    expect(p("export const a = { key: 'x', label: 'x', help: 'x', run: (k: Keypress) => void take(k) };")).toEqual([]);
    expect(p('export function S() { const { shown } = useFrame(); return take(shown); }')).toEqual([]);
    for (const [what, src] of [
      ['a literal', 'export function S() { return take({ training: true }); }'],
      ['a cast', 'export function S(x: unknown) { return take(x as Keypress); }'],
      ['satisfies', 'export function S() { return take({ training: false } satisfies Keypress); }'],
      ['a local keypress', 'export function S() { const k: Keypress = { training: true }; return take(k); }'],
      ['a status reply', 'export async function S() { const { api } = useFrame(); const s = await api.status(); return take({ training: s.training === true }); }'],
      ['shown by another name', 'export function S() { const { shown: k } = useFrame(); return take(k); }'],
      ['a keypress written', 'export function S(k: Keypress) { (k as { training: boolean }).training = true; return take(k); }'],
    ] as [string, string][]) expect(p(src), what).toEqual(expect.arrayContaining([expect.stringMatching(KP)]));
  });
  it('W4 re-check: innerHTML, outerHTML, insertAdjacentHTML, document.write and window.open are refused anywhere', () => {
    const RE = /markup as text, or a new window|open\(\): a new window/;
    for (const [what, src] of [
      ['innerHTML', 'export function S(d: HTMLElement) { d.innerHTML = "<img src=x onerror=1>"; }'],
      ['innerHTML read', 'export function S(d: HTMLElement) { return d.innerHTML; }'],
      ['outerHTML', 'export function S(d: HTMLElement) { d.outerHTML = "<b>x</b>"; }'],
      ['insertAdjacentHTML', 'export function S(d: HTMLElement) { d.insertAdjacentHTML("beforeend", "<b>x</b>"); }'],
      ["['innerHTML']", "export function S(d: HTMLElement) { d['innerHTML'] = 'x'; }"],
      ['document.write', 'export function S() { document.write("<b>x</b>"); }'],
      ['window.open', 'export function S() { window.open("/x"); }'],
      ['globalThis.open', 'export function S() { globalThis.open("/x"); }'],
      ['open()', 'export function S() { open("/x"); }'],
    ] as [string, string][]) expect(planted(src), what).toEqual(expect.arrayContaining([expect.stringMatching(RE)]));
    // A method named open on something of its own is not a window.
    expect(planted('const o = { open: () => 1 };\nexport const v = o.open();')).toEqual([]);
  });
  it('W4 re-check: eval, Function, .constructor, workers, dynamic import and loads by src are refused anywhere', () => {
    const CODE = /code made from text, another thread or a load/;
    for (const [what, src, re] of [
      ['eval', 'export function S() { eval("1"); }', CODE],
      ['indirect eval', 'export function S() { (0, eval)("1"); }', CODE],
      ['window.eval', 'export function S() { window.eval("1"); }', CODE],
      ['new Function', 'export function S() { new Function("return 1")(); }', CODE],
      ['Function()', 'export function S() { Function("return 1")(); }', CODE],
      ['constructor.constructor', 'export function S() { ({}).constructor.constructor("return 1")(); }', CODE],
      ["['constructor']", "export function S() { return ({})['constructor']; }", CODE],
      ['Worker', 'export function S() { new Worker("x.js"); }', CODE],
      ['SharedWorker', 'export function S() { new SharedWorker("x.js"); }', CODE],
      ['new Image', 'export function S() { return new Image(); }', CODE],
      ['import() of a URL', 'export async function S() { await import("http://x/y.js"); }', /import\(\) of anything but a literal relative path/],
      ['import() of a name', 'export async function S(m: string) { await import(m); }', /import\(\) of anything but a literal relative path/],
      ['.src assigned', 'export function S(i: HTMLImageElement) { i.src = "/x"; }', /\.src assigned/],
      ['.href assigned', 'export function S(a: HTMLAnchorElement) { a.href = "/x"; }', /\.href assigned/],
      ["setAttribute('src')", 'export function S(i: HTMLElement) { i.setAttribute("src", "/x"); }', /setAttribute of a src/],
      ['setAttribute by a name', 'export function S(i: HTMLElement, k: string) { i.setAttribute(k, "/x"); }', /setAttribute of a src/],
    ] as [string, string, RegExp][]) expect(planted(src), what).toEqual(expect.arrayContaining([expect.stringMatching(re)]));
    // The dev-only lazy screen's import of a literal relative path passes; so does a class constructor.
    expect(planted('export const L = () => import("./DevConfirm");')).toEqual([]);
    expect(planted('export class K { constructor(readonly n: number) {} }')).toEqual([]);
  });
  it('W4 re-check: anything named request, called after a cast, is refused whatever its type', () => {
    for (const [what, src] of [
      ['a string cast to a function', 'export function S(t: { request: string }) { void (t.request as unknown as (r: unknown) => Promise<unknown>)({ cmd: "mark_all" }); }'],
      ['a non-null', 'export function S(t: { request?: (r: unknown) => void }) { t.request!({ cmd: "mark_all" }); }'],
      ['parenthesised', 'export function S(t: { request: (r: unknown) => void }) { (t.request)({ cmd: "mark_all" }); }'],
      ['a function named request', 'function request(r: unknown) { return r; }\nexport function S() { request({ cmd: "mark_all" }); }'],
    ] as [string, string][]) expect(planted(src), what).toEqual(expect.arrayContaining([expect.stringMatching(/raw request\(\)|named request/)]));
  });
  it('W4 re-check: .call, .apply and .bind on a function inside an act or check are refused', () => {
    const fn = 'function help(n: number) { return n; }\n';
    for (const body of ['help.call(null, 1);', 'help.apply(null, [1]);', 'const h = help.bind(null); void h;']) {
      expect(inAct(body, fn), body).toEqual(expect.arrayContaining([expect.stringMatching(/on a function inside an act or check: call it by name/)]));
      expect(inCheck(body, fn), body).toEqual(expect.arrayContaining([expect.stringMatching(/on a function inside an act or check: call it by name/)]));
    }
    // api.call by its literal name is the call list's own route, and is not this rule.
    expect(inAct('await api.call("status");')).toEqual([]);
    expect(inAct('void help(1);', fn)).toEqual([]);
  });
  it('W4 re-check: postMessage and Atomics.waitAsync inside an act defer work', () => {
    expect(inAct('window.postMessage(1, "*");')).toEqual(expect.arrayContaining([expect.stringMatching(/\.postMessage inside an act or check/)]));
    expect(inAct('void Atomics.waitAsync(new Int32Array(new SharedArrayBuffer(4)), 0, 0);')).toEqual(expect.arrayContaining([expect.stringMatching(/\.waitAsync inside an act or check/)]));
  });
  // ---- W3 review N2: the guard's "plainly off" words always mean the globals ----
  it('W3 N2: undefined, NaN and Infinity may not be declared or bound in a guarded file', () => {
    for (const src of [
      'const undefined = true;\nexport const x = undefined;',
      'export function S(undefined: boolean) { return undefined; }',
      'export function S() { let NaN = 1; return NaN; }',
      'const { a: undefined } = { a: true };\nexport const x = undefined;',
      'const [Infinity] = [1];\nexport const x = Infinity;',
      'export function undefined() { return true; }',
      'try { void 0; } catch (undefined) { void undefined; }',
    ]) expect(planted(src), src).toEqual(expect.arrayContaining([expect.stringMatching(/declared here: the guard reads it as the global/)]));
    // The OFF lane can't be fooled by a shadowed undefined either: the file is refused.
    expect(checkSource('src/screens/bbs/direct.ts', `const undefined = true;\n${viaStore('api.bbs_set({ routing: false })')}\nexport function g() { return undefined; }`).map((v) => v.what))
      .toEqual([expect.stringMatching(/declared here/)]);
    expect(bad('const undefined = true;\nask({ title: "t", act: async () => { await api.bbs_set({ routing: undefined }); return { text: "" }; } });'))
      .toEqual([expect.stringMatching(/declared here/)]);
    // Using them, or naming a property after them, is fine.
    expect(planted('export const o = { undefined: 1, NaN: 2 }; export const v = [undefined, NaN, Infinity, o.undefined];')).toEqual([]);
  });
  it('N1: computed access to the frame context is refused', () => {
    const ctx: [string, string][] = [
      ["ctx['a'+'pi']", `export function S() { const ctx = useFrame(); void ctx['a' + 'pi'].mark_all({ list: 'pending', state: 'processed' }); }`],
      ['useFrame()[k]', `export function S(k: 'api') { void useFrame()[k].status(); }`],
      ['Object.values(useFrame())', `export function S() { for (const v of Object.values(useFrame())) void v; }`],
      ['Object.entries(ctx)', `export function S() { const ctx = useFrame(); void Object.entries(ctx); }`],
      ['Reflect.get on the context', `export function S() { const ctx = useFrame(); void Reflect.get(ctx, 'a' + 'pi'); }`],
      ['Reflect.get on useFrame()', `export function S() { void Reflect.get(useFrame(), 'ask'); }`],
      ['a spread', `export function S() { const o = { ...useFrame() }; void o; }`],
      ['a rest element', `export function S() { const { say, ...rest } = useFrame(); void say; void rest; }`],
      ['a computed key in the destructuring', `export function S(k: 'api') { const { [k]: a } = useFrame(); void a; }`],
      ['returned', `export function useMine() { return useFrame(); }`],
      ['for in', `export function S() { const ctx = useFrame(); for (const k in ctx) void k; }`],
    ];
    for (const [what, src] of ctx) expect(planted(src), what).not.toEqual([]);
    // Reading it by name still passes.
    expect(planted(`export function S() { const ctx = useFrame(); void ctx.api.status(); void ctx['say']; const { api, say } = useFrame(); void api.status(); say('x'); }`)).toEqual([]);
  });
});
