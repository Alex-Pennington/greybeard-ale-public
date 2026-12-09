// B1 and the link checks (review M10, M11), on the Confirmer itself.
import { t as expectedSheetText } from '../sheet';
import { withYes } from '../core/yes';
import { describe, expect, it, vi } from 'vitest';
import { makeApi } from '../core/api';
import { StubCore, StubTransport } from '../core/stub';
import type { LinkState } from '../core/types';
import { Confirmer, droppedText, oneAtATime, sendNote, summaryLines, unknownSend, type ConfirmSpec, type OpenConfirm } from './controller';
import { CONTROLLER_ROUTE } from './gate';
import { t } from '../sheet';

function rig(latencyMs = 0) {
  const core = new StubCore();
  const t = new StubTransport(core, latencyMs);
  let link: LinkState = 'up';
  let where = 'DEV-CONFIRM|operate';
  const shown: (OpenConfirm | null)[] = [];
  const notes: string[] = [];
  const c = new Confirmer({
    api: makeApi(t),
    link: () => link,
    show: (x) => shown.push(x),
    say: (text) => notes.push(text),
    where: () => where,
  });
  return {
    core, t, c, shown, notes,
    setLink: (l: LinkState) => { link = l; },
    setWhere: (w: string) => { where = w; },
  };
}

const spec = (over: Partial<ConfirmSpec> = {}): ConfirmSpec & { act: ReturnType<typeof vi.fn> } => {
  const act = vi.fn(async () => ({ text: 'done' }));
  return { title: 't', lines: ['l'], question: 'q?', refused: 'not done', act, ...over } as ConfirmSpec & { act: ReturnType<typeof vi.fn> };
};

describe('B1: one question at a time', () => {
  it('a second ask while the first waits on the core is refused, and never replaces it', async () => {
    const r = rig(30);
    const transmit = spec({ gate: 'traffic', title: 'transmit' });
    const markAll = spec({ title: 'mark all' });
    const p = r.c.ask(transmit);
    await r.c.ask(markAll);
    expect(r.notes.at(-1)).toBe(`not done: ${oneAtATime()}`);
    await p;
    expect(r.shown.map((x) => x?.spec.title)).toEqual(['transmit']);
    await r.c.yes(r.c.open!);
    expect(transmit.act).toHaveBeenCalledTimes(1);
    expect(markAll.act).not.toHaveBeenCalled();
  });

  it('a second ask while one is open is refused', async () => {
    const r = rig();
    await r.c.ask(spec({ title: 'first' }));
    await r.c.ask(spec({ title: 'second' }));
    expect(r.c.open?.spec.title).toBe('first');
    expect(r.notes.at(-1)).toContain(oneAtATime());
  });

  it('a second ask while the first act runs is refused', async () => {
    const r = rig();
    let finish: () => void = () => undefined;
    const slow = spec({ act: vi.fn(() => new Promise<{ text: string }>((res) => { finish = () => res({ text: 'ok' }); })) });
    await r.c.ask(slow);
    const done = r.c.yes(r.c.open!);
    await r.c.ask(spec({ title: 'during' }));
    expect(r.notes.at(-1)).toContain(oneAtATime());
    // B1: the act starts once the store is read again after the y.
    await vi.waitFor(() => expect(slow.act).toHaveBeenCalled());
    finish();
    await done;
    expect(r.c.busy).toBe(false);
  });

  it('a stale ask (the screen or layer changed while it waited) is dropped', async () => {
    const r = rig(20);
    const p = r.c.ask(spec({ gate: 'traffic' }));
    r.setWhere('MAIN|operate');
    await p;
    expect(r.shown).toEqual([]);
    expect(r.notes.at(-1)).toBe(droppedText());
    expect(r.c.busy).toBe(false);
  });

  it('every question shown gets its own seq (the panel re-arms on it)', async () => {
    const r = rig();
    await r.c.ask(spec());
    r.c.no();
    await r.c.ask(spec());
    const seqs = r.shown.filter(Boolean).map((x) => x!.seq);
    expect(new Set(seqs).size).toBe(2);
  });

  it('yes on a question that is not the one shown does nothing', async () => {
    const r = rig();
    const s = spec();
    await r.c.ask(s);
    const old = r.c.open!;
    r.c.no();
    await r.c.yes(old);
    expect(s.act).not.toHaveBeenCalled();
  });
});

describe('link checks (M10 at the question, M11 after the y)', () => {
  it('nothing opens while the core is down, gated or not', async () => {
    const r = rig();
    r.setLink('down');
    await r.c.ask(spec());
    await r.c.ask(spec({ gate: 'traffic' }));
    expect(r.shown).toEqual([]);
    expect(r.notes.every((n) => /core is down/.test(n))).toBe(true);
  });

  it('a link lost while a gated ask waits refuses it', async () => {
    const r = rig(20);
    const p = r.c.ask(spec({ gate: 'traffic' }));
    r.setLink('down');
    await p;
    expect(r.shown).toEqual([]);
  });

  it('a link lost between the question and the y does nothing', async () => {
    const r = rig();
    const s = spec();
    await r.c.ask(s);
    r.setLink('down');
    await r.c.yes(r.c.open!);
    expect(s.act).not.toHaveBeenCalled();
    expect(r.notes.at(-1)).toMatch(/core is down/);
  });
});

describe('N1: a send whose reply never came is unknown, not "not sent"', () => {
  it('delivery unknown says check the outbox', () => {
    expect(sendNote({ ok: false, error: 'no reply', delivery: 'unknown' }, 'ok').text).toMatch(new RegExp(`^${unknownSend().replace(/[()]/g, '\\$&')}`));
    expect(unknownSend()).toBe(expectedSheetText('confirm.unknown-send'));
  });
  it('a refusal or a request that never left is "not sent"', () => {
    expect(sendNote({ ok: false, error: 'To is empty.' }, 'ok').text).toBe(t('confirm.refused', { refused: t('ask.refused-not-sent'), why: 'To is empty.' }));
    expect(sendNote({ ok: false, error: 'core down', delivery: 'not-sent' }, 'ok').text).toBe(t('confirm.refused', { refused: t('ask.refused-not-sent'), why: 'core down' }));
    expect(sendNote({ ok: true }, 'queued')).toEqual({ text: 'queued' });
  });
  it('the stub core queues a send whose reply it withholds', async () => {
    const r = rig();
    r.t.muteReplies = true;
    r.t.muteMs = 10;
    const reply = await withYes(() => makeApi(r.t).compose_send({ template: 'GENADMIN_SIMPLE', service: 'mars', routing: 'AAM492', to: 'AAM492', subj: 'S', remarks: 'T' }));
    expect(reply.delivery).toBe('unknown');
    expect(r.core.outbox.length).toBe(1);
  });
});

describe('B1 residue: a check-then-ask flow is one question from its first wait (Q5, Q6)', () => {
  const slowCheck = (ms: number, ok = true) => vi.fn(() => new Promise<{ ok: true } | { ok: false; text: string }>((res) => setTimeout(() => res(ok ? { ok: true } : { ok: false, text: 'To is empty.' }), ms)));

  it('busy from the start of the check: a second ask during it is refused', async () => {
    const r = rig();
    const p = r.c.ask(spec({ check: slowCheck(20), title: 'send' }));
    expect(r.c.busy).toBe(true);
    await r.c.ask(spec({ title: 'other' }));
    expect(r.notes.at(-1)).toContain(oneAtATime());
    await p;
    expect(r.c.open?.spec.title).toBe('send');
  });

  it('Q5: leaving the screen (or changing layer) during the check drops the question', async () => {
    const r = rig();
    const s = spec({ check: slowCheck(20), gate: 'traffic' });
    const p = r.c.ask(s);
    r.setWhere('MAIN|station|7|false');
    await p;
    expect(r.shown).toEqual([]);
    expect(r.notes.at(-1)).toBe(droppedText());
    expect(r.c.busy).toBe(false);
  });

  it('Q6: the same screen shown again (a new showing) drops it too', async () => {
    const r = rig();
    r.setWhere('MSG-COMPOSE|operate|3|false');
    const p = r.c.ask(spec({ check: slowCheck(20) }));
    r.setWhere('MSG-COMPOSE|operate|5|false');
    await p;
    expect(r.shown).toEqual([]);
  });

  it('a failed check shows its line and opens nothing', async () => {
    const r = rig();
    await r.c.ask(spec({ check: slowCheck(1, false) }));
    expect(r.shown).toEqual([]);
    expect(r.notes.at(-1)).toBe('To is empty.');
    expect(r.c.busy).toBe(false);
  });

  it('the core going down during the check refuses it', async () => {
    const r = rig();
    const p = r.c.ask(spec({ check: slowCheck(20) }));
    r.setLink('down');
    await p;
    expect(r.shown).toEqual([]);
  });
});

describe('cancel (S2)', () => {
  it('closes an open question, saying so', async () => {
    const r = rig();
    await r.c.ask(spec());
    r.c.cancel('closed for first start');
    expect(r.c.open).toBeNull();
    expect(r.shown.at(-1)).toBeNull();
    expect(r.notes.at(-1)).toBe('closed for first start');
  });
  it('abandons a question still being asked: it never opens', async () => {
    const r = rig(20);
    const p = r.c.ask(spec({ gate: 'traffic' }));
    r.c.cancel('closed');
    await p;
    expect(r.shown).toEqual([]);
    expect(r.c.busy).toBe(false);
  });
  it('says nothing when nothing was asked', () => {
    const r = rig();
    r.c.cancel('closed');
    expect(r.notes).toEqual([]);
  });
});

describe('W4: training flipping closes a question, never a running act', () => {
  it('an open question closes with the reason; an act already running is left to finish, still the one in flight', async () => {
    const r = rig();
    await r.c.ask(spec({ title: 'open one' }));
    expect(r.c.open).not.toBeNull();
    r.c.storeChanged(true);
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(t('confirm.closed-training-on'));
    let finish: () => void = () => undefined;
    const slow = spec({ act: vi.fn(() => new Promise<{ text: string }>((res) => { finish = () => res({ text: 'act done' }); })) });
    await r.c.ask(slow);
    const done = r.c.yes(r.c.open!);
    await vi.waitFor(() => expect(slow.act).toHaveBeenCalled());
    const notes = r.notes.length;
    r.c.storeChanged(false);
    expect(r.notes.length).toBe(notes);
    expect(r.c.busy).toBe(true);
    await r.c.ask(spec({ title: 'during' }));
    expect(r.notes.at(-1)).toContain(oneAtATime());
    finish();
    await done;
    expect(r.notes.at(-1)).toBe('act done');
  });
});

describe('summaryLines with no summary from the core (coordinator item a)', () => {
  it('names the station controller on the controller route, gale-key elsewhere', () => {
    expect(summaryLines({ ok: true, prepare_id: 'p1', expires_s: 120 }, CONTROLLER_ROUTE)).toEqual([t('confirm.prepared-controller', { exp: ` ${t('confirm.answer-within', { s: 120 })}` })]);
    expect(summaryLines({ ok: true, prepare_id: 'p1' }, 'greybeard-ale 110a 600S via gale-tx')).toEqual([t('confirm.prepared-gale-key', { exp: '' })]);
    expect(summaryLines({ ok: true, prepare_id: 'p1' })).toEqual([t('confirm.prepared-gale-key', { exp: '' })]);
  });
});
