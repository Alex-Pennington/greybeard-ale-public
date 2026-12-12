// The direct lane (calls.ts DIRECT): reversible changes that send nothing act at once, say one
// line, queue nothing, and undo where the core allows.
import { withYes } from '../../core/yes';
import { describe, expect, it } from 'vitest';
import { makeApi } from '../../core/api';
import { StubCore, StubTransport } from '../../core/stub';
import { DIRECT } from '../../core/calls';
import { doCorrect, doExport, doHold, doMark, doQsl, doTag, restoreMarks } from './direct';
import { t as sheetT } from '../../sheet';

function rig() {
  const core = new StubCore();
  const api = makeApi(new StubTransport(core, 0));
  const notes: string[] = [];
  const say = (t: string) => notes.push(t);
  let refreshed = 0;
  const after = () => void refreshed++;
  return { core, api, notes, say, after, refreshed: () => refreshed, calls: (c: string) => core.calls.filter((x) => x.cmd === c) };
}
const row = (core: StubCore, id: string) => core.inbox.find((r) => r.id === id)!;

describe('DIRECT in calls.ts', () => {
  it('names exactly the rulings list, each with its reason, owned by direct.ts only', () => {
    // W3 adds the TUNER relays, owned by screens/tuner/direct.ts (core/calls.guard.test.ts checks them).
    const msg = Object.entries(DIRECT).filter(([, v]) => v.files.includes('screens/msg/direct.ts' as never));
    // 80f5721: report_export (MSG-REPORTS e) joins export; the scanner's hold and release are RADIO's.
    expect(msg.map(([k]) => k).sort()).toEqual(['correct', 'export', 'hold', 'mark', 'qsl', 'report_export', 'tag']);
    expect(Object.keys(DIRECT).filter((k) => !msg.some(([m]) => m === k)).sort()).toEqual(['audio_set', 'bbs_set', 'route_move', 'scanner_hold', 'scanner_release', 'tuner_antenna', 'tuner_bypass', 'tuner_recall']);
    for (const [k, v] of msg) {
      expect(v.why, k).toMatch(/^queues, keys and deletes nothing; reversible/);
      expect(v.files, k).toEqual(['screens/msg/direct.ts']);
    }
  });
});

describe('each direct act acts at once and sends nothing', () => {
  it('k: QSL without send; no receipt is queued', async () => {
    const r = rig();
    expect(await doQsl(r.api, { training: r.core.training }, { id: 'AAM493-7', from: 'AAM493' }, r.say, r.after)).toBeNull();
    expect(r.calls('qsl')).toEqual([{ cmd: 'qsl', id: 'AAM493-7' }]);
    expect(row(r.core, 'AAM493-7').state).toBe('QSL');
    expect(r.core.outbox).toHaveLength(0);
    expect(r.notes).toEqual([sheetT('do-qsl.done', { id: 'AAM493-7' })]);
  });

  it('x: done, and u puts it back exactly as it was: new stays new, read stays read, done stays done (N3)', async () => {
    const r = rig();
    const u = await doMark(r.api, { training: r.core.training }, { id: 'AAM493-7', state: 'NEW', read: false }, 'processed', r.say, r.after);
    expect(row(r.core, 'AAM493-7').processed).toBe(true);
    expect(r.notes.at(-1)).toBe(sheetT('do-mark.done', { id: "AAM493-7", state: "processed" }));
    expect(u!.label).toBe(sheetT('do-mark.undo-label', { id: "AAM493-7", was: "NEW" }));
    await u!.run({ training: r.core.training });
    expect(row(r.core, 'AAM493-7')).toMatchObject({ state: 'NEW', read: false, processed: false });
    // Read: new, then reviewed, so it stays read.
    const u2 = await doMark(r.api, { training: r.core.training }, { id: 'AAM494-2', state: 'READ', read: true }, 'discarded', r.say, r.after);
    await u2!.run({ training: r.core.training });
    expect(row(r.core, 'AAM494-2')).toMatchObject({ state: 'READ', read: true, discarded: false });
    // Done, then discarded (P shows it): undo of the discard puts it back done.
    await r.api.mark({ id: 'AAM494-2', state: 'processed' });
    const u3 = await doMark(r.api, { training: r.core.training }, { id: 'AAM494-2', state: 'PROC', read: true, processed: true, discarded: false }, 'discarded', r.say, r.after);
    expect(row(r.core, 'AAM494-2').state).toBe('DISC');
    await u3!.run({ training: r.core.training });
    expect(row(r.core, 'AAM494-2')).toMatchObject({ state: 'PROC', read: true, processed: true, discarded: false });
    // A QSL'd message that was never read: the QSL stays, and it does not become read.
    await r.api.qsl({ id: 'AAM495-11' });
    row(r.core, 'AAM495-11').read = false;
    const u4 = await doMark(r.api, { training: r.core.training }, { id: 'AAM495-11', state: 'QSL', read: false }, 'processed', r.say, r.after);
    await u4!.run({ training: r.core.training });
    expect(row(r.core, 'AAM495-11')).toMatchObject({ state: 'QSL', read: false, processed: false });
  });

  it('restoreMarks: new, then each flag the message had', () => {
    expect(restoreMarks({ id: 'x', state: 'NEW', read: false })).toEqual(['new']);
    expect(restoreMarks({ id: 'x', state: 'READ', read: true })).toEqual(['new', 'reviewed']);
    expect(restoreMarks({ id: 'x', state: 'PROC', read: true, processed: true })).toEqual(['new', 'reviewed', 'processed']);
    expect(restoreMarks({ id: 'x', state: 'QSL', read: false })).toEqual(['new']);
    expect(restoreMarks({ id: 'x', state: 'DISC' })).toEqual(['new', 'discarded']);
  });

  it('h is refused where release would be (N2): off the pinned route and in training', async () => {
    const r = rig();
    r.core.writes = false; // it stays queued: the stub's write tick (stub.ts writeTick) would make it written
    const q = await withYes(() => r.api.compose_send({ template: 'GENADMIN_SIMPLE', service: 'mars', routing: 'AAM492', to: 'AAM492', subj: 'S', remarks: 'T' }));
    r.core.modem = 'STANAG 5066 node';
    await doHold(r.api, { training: r.core.training }, { id: String(q.id) }, r.say, r.after);
    expect(r.notes.at(-1)).toBe(sheetT('do-hold.refused', { why: sheetT('gate.route-not-wav', { route: 'STANAG 5066 node' }) }));
    r.core.modem = 'loopback';
    r.core.training = true;
    await doHold(r.api, { training: r.core.training }, { id: String(q.id) }, r.say, r.after);
    expect(r.notes.at(-1)).toBe(sheetT('do-hold.refused', { why: sheetT('gate.training-refused') }));
    expect(r.calls('hold')).toHaveLength(0);
    expect(r.core.outbox[0].core_state).toBe('queued');
  });

  it('t: tag, and u sets the old tag again', async () => {
    const r = rig();
    row(r.core, 'AAM493-7').tag = 'OLD TAG';
    const u = await doTag(r.api, { training: r.core.training }, { id: 'AAM493-7', tag: 'OLD TAG' }, ' NEW TAG ', r.say, r.after);
    expect(row(r.core, 'AAM493-7').tag).toBe('NEW TAG');
    await u!.run({ training: r.core.training });
    expect(row(r.core, 'AAM493-7').tag).toBe('OLD TAG');
  });

  it('E: corrected copy, and u puts the old copy back (none: removes it)', async () => {
    const r = rig();
    const u = await doCorrect(r.api, { training: r.core.training }, { id: 'AAM493-7' }, 'PRACTICE FIX\n\n', '', r.say, r.after);
    expect(row(r.core, 'AAM493-7')).toMatchObject({ corrected: true, corrected_text: 'PRACTICE FIX' });
    expect(u!.label).toBe(sheetT('do-correct.undo-label-remove'));
    await u!.run({ training: r.core.training });
    expect(row(r.core, 'AAM493-7').corrected).toBe(false);
  });

  it('h: hold, and the line says l releases it (asks first: it is traffic)', async () => {
    const r = rig();
    r.core.writes = false; // it stays queued until the hold: the stub's write tick (stub.ts writeTick) would make it written
    const q = await withYes(() => r.api.compose_send({ template: 'GENADMIN_SIMPLE', service: 'mars', routing: 'AAM492', to: 'AAM492', subj: 'S', remarks: 'T' }));
    expect(await doHold(r.api, { training: r.core.training }, { id: String(q.id) }, r.say, r.after)).toBeNull();
    expect(r.core.outbox[0].core_state).toBe('held');
    expect(r.notes.at(-1)).toBe(sheetT('do-hold.done', { id: "AAM491-17", state: "held" }));
  });

  it('e: export says the files', async () => {
    const r = rig();
    await doExport(r.api, { training: r.core.training }, { id: 'AAM493-7' }, r.say);
    expect(r.notes.at(-1)).toBe(sheetT('do-export.done-in', { id: "AAM493-7", files: "AAM493-7.txt", folder: "export" }));
  });

  it('a refusal says so on one line and gives no undo', async () => {
    const r = rig();
    expect(await doMark(r.api, { training: r.core.training }, { id: 'AAM499-1' }, 'processed', r.say, r.after)).toBeNull();
    expect(r.notes.at(-1)).toBe(sheetT('do-mark.failed', { error: 'no message with that id' }));
  });
});

describe('W4 re-check: the message keys made at once check the store first', () => {
  it('mark, tag, correct, QSL, export and hold, pressed in training, refused when training went off first; nothing changes', async () => {
    const r = rig();
    r.core.handle({ cmd: 'training', on: 'Y' });
    const id = String((r.core.handle({ cmd: 'list', dir: 'in' }).messages as { id: string }[])[0].id);
    r.core.handle({ cmd: 'training', on: 'N' });
    const before = JSON.stringify([r.core.inbox, r.core.practice!.inbox]);
    const m = { id, state: 'NEW', read: false };
    expect(await doMark(r.api, { training: true }, m, 'processed', r.say, r.after)).toBeNull();
    expect(await doTag(r.api, { training: true }, m, 'X', r.say, r.after)).toBeNull();
    expect(await doCorrect(r.api, { training: true }, m, 'X', '', r.say, r.after)).toBeNull();
    expect(await doQsl(r.api, { training: true }, m, r.say, r.after)).toBeNull();
    await doExport(r.api, { training: true }, m, r.say);
    const error = sheetT('store.moved-off', { store: sheetT('store.practice') });
    expect(r.notes).toEqual(['do-mark.failed', 'do-tag.failed', 'do-correct.failed', 'do-qsl.failed', 'do-export.failed']
      .map((tag) => sheetT(tag, { error })));
    expect(JSON.stringify([r.core.inbox, r.core.practice!.inbox])).toBe(before);
    for (const c of ['mark', 'tag', 'correct', 'qsl', 'export']) expect(r.calls(c), c).toEqual([]);
  });
});
