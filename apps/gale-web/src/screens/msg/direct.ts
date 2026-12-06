// The changes made at once, with no question (calls.ts DIRECT; coordinator ruling on W1,
// point 1): reversible changes that send nothing. This is the only file allowed to make them
// outside ask(), and calls.guard.ts checks it. Each says one line on the help line, and returns
// an undo where the core allows one (u on the screen). Hold is undone by release, which is
// traffic and asks first, so it returns none and says so.
//
// The store (W4 re-check): every change here goes through confirm/store.ts inStore with the
// frame's keypress (an undo with its own u keypress). It refuses when training changed before
// the change is sent, and the change itself carries expect_store, so the core refuses it if
// another client flipped training in between (confirm/store.ts CORE_STORE_GAP). calls.guard.ts
// refuses any other shape.

import type { Api } from '../../core/api';
import type { CoreReply } from '../../core/types';
import { sendRoute } from '../../confirm/gate';
import { inStore } from '../../confirm/store';
import type { Keypress } from '../../state/context';
import { t } from '../../sheet';
import { errText, unknown } from './text';

export type Say = (text: string, error?: boolean) => void;

export interface Undo {
  /** What u does, in plain words: "put AAM493-7 back as new". */
  label: string;
  /** k: the u keypress (confirm/store.ts). */
  run: (k: Keypress) => Promise<void>;
}

interface Msg {
  id: string;
  from?: string;
  to?: string;
  state?: string;
  read?: boolean;
  processed?: boolean;
  discarded?: boolean;
  tag?: string;
}

const err = (r: CoreReply) => errText(r);

/**
 * The marks that put a message back exactly as it was (review N3). On the real core (76390b1)
 * read, processed and discarded are separate flags, and only `new` clears them (it keeps the
 * QSL); `reviewed` sets read, `processed` and `discarded` set theirs. So: new, then each flag
 * the message had. Read stays read, PROC stays PROC.
 */
export function restoreMarks(m: Msg): ('new' | 'reviewed' | 'processed' | 'discarded')[] {
  const s = String(m.state ?? '').toUpperCase();
  // The row's flags when it has them (a QSL'd message need not be read); else the state.
  const read = m.read ?? s === 'READ';
  const out: ('new' | 'reviewed' | 'processed' | 'discarded')[] = ['new'];
  if (read) out.push('reviewed');
  if (m.processed ?? s === 'PROC') out.push('processed');
  if (m.discarded ?? s === 'DISC') out.push('discarded');
  return out;
}

/** k: mark it QSL by this station (qsl, no send). Nothing goes on the air. */
export async function doQsl(api: Api, k: Keypress, m: Msg, say: Say, after: () => void): Promise<Undo | null> {
  const r = await inStore(api, k.training, () => api.qsl({ id: m.id }));
  after();
  say(r.ok ? t('do-qsl.done', { id: m.id }) : t('do-qsl.failed', { error: err(r) }), !r.ok);
  return null; // the core keeps the QSL: it stays shown on the message
}

/** x / d: one message processed or discarded (mark). u puts it back. */
export async function doMark(api: Api, k: Keypress, m: Msg, state: 'processed' | 'discarded', say: Say, after: () => void): Promise<Undo | null> {
  const r = await inStore(api, k.training, () => api.mark({ id: m.id, state }));
  after();
  if (!r.ok) {
    say(t('do-mark.failed', { error: err(r) }), true);
    return null;
  }
  const marks = restoreMarks(m);
  const was = String(m.state ?? '').toUpperCase() || t('do-mark.as-it-was');
  say(t('do-mark.done', { id: m.id, state: t(`do-mark.state-${state}`) }));
  return {
    label: t('do-mark.undo-label', { id: m.id, was }),
    run: async (k: Keypress) => {
      let u: CoreReply = { ok: true };
      for (const st of marks) {
        u = await inStore(api, k.training, () => api.mark({ id: m.id, state: st }));
        if (!u.ok) break;
      }
      after();
      say(u.ok ? t('do-mark.back', { id: m.id, state: String(u.state ?? was) }) : t('do-mark.not-back', { error: err(u) }), !u.ok);
    },
  };
}

/** e: the core writes it to the station's export folder. The store is unchanged. */
export async function doExport(api: Api, k: Keypress, m: Msg, say: Say): Promise<Undo | null> {
  const r = await inStore(api, k.training, () => api.export(m.id));
  const files = Array.isArray(r.files) ? (r.files as unknown[]).map(String).join(', ') : '';
  say(r.ok ? t(r.folder ? 'do-export.done-in' : 'do-export.done', { id: m.id, files, folder: String(r.folder ?? '') }) : t('do-export.failed', { error: err(r) }), !r.ok);
  return null;
}

/** MSG-REPORTS e (80f5721 report_export): the report shown, written to the station's export folder. */
export async function doReportExport(api: Api, k: Keypress, rep: { kind: 'station_log' | 'comtrafstat' | 'comtrafsum'; from: string; to: string }, say: Say): Promise<Undo | null> {
  const r = await inStore(api, k.training, () => api.report_export({ kind: rep.kind, from: rep.from, to: rep.to }));
  if (!r.ok) {
    say(t(r.delivery === 'unknown' ? 'do-report-export.unknown' : 'do-export.failed', { error: err(r) }), true);
    return null;
  }
  const bytes = typeof r.bytes === 'number' ? t('do-report-export.bytes', { bytes: r.bytes }) : '';
  say(t('do-report-export.done', {
    file: String(r.file ?? unknown()), folder: r.folder ? t('do-report-export.in-folder', { folder: String(r.folder) }) : '', bytes,
    practice: k.training ? t('do-report-export.practice') : '',
  }));
  return null;
}

/** t: the operator tag, one line, 80 at most; empty clears it. u sets the old tag again. */
export async function doTag(api: Api, k: Keypress, m: Msg, text: string, say: Say, after: () => void): Promise<Undo | null> {
  const tag = text.trim().slice(0, 80);
  const old = m.tag ?? '';
  const r = await inStore(api, k.training, () => api.tag({ id: m.id, text: tag }));
  after();
  if (!r.ok) {
    say(t('do-tag.failed', { error: err(r) }), true);
    return null;
  }
  say(t(tag ? 'do-tag.set' : 'do-tag.cleared'));
  return {
    label: old ? t('do-tag.undo-label', { old }) : t('do-tag.undo-label-clear'),
    run: async (k: Keypress) => {
      const u = await inStore(api, k.training, () => api.tag({ id: m.id, text: old }));
      after();
      say(u.ok ? t('do-tag.back') : t('do-tag.not-back', { error: err(u) }), !u.ok);
    },
  };
}

/** E: a corrected copy; the original is kept. Empty removes the copy. u puts the old copy back. */
export async function doCorrect(api: Api, k: Keypress, m: Msg, body: string, oldCopy: string, say: Say, after: () => void): Promise<Undo | null> {
  const b = body.replace(/\s+$/, '');
  const r = await inStore(api, k.training, () => api.correct({ id: m.id, body: b }));
  after();
  if (!r.ok) {
    say(t('do-correct.failed', { error: err(r) }), true);
    return null;
  }
  say(t(b ? 'do-correct.saved' : 'do-correct.removed'));
  return {
    label: t(oldCopy ? 'do-correct.undo-label' : 'do-correct.undo-label-remove'),
    run: async (k: Keypress) => {
      const u = await inStore(api, k.training, () => api.correct({ id: m.id, body: oldCopy }));
      after();
      say(u.ok ? t('do-correct.back') : t('do-correct.not-back', { error: err(u) }), !u.ok);
    },
  };
}

/**
 * h: hold it in the queue. Nothing goes on the air. Release (l) asks: it is traffic, offered
 * only on the pinned route and never in training. So a hold is refused under the same
 * conditions (review N2): a hold must never be a trap that release then refuses to undo. Release is
 * a send through the y dialog, so the hold takes release's gate (gate.ts sendRoute).
 */
export async function doHold(api: Api, k: Keypress, m: Msg, say: Say, after: () => void): Promise<Undo | null> {
  const g = sendRoute(await api.status());
  if (!g.ok) {
    say(t('do-hold.refused', { why: g.why }), true);
    return null;
  }
  const r = await inStore(api, k.training, () => api.hold(m.id));
  after();
  say(r.ok ? t('do-hold.done', { id: m.id, state: String(r.state ?? t('do-hold.state')) }) : t('do-hold.failed', { error: err(r) }), !r.ok);
  return null;
}
