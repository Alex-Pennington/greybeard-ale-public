// The Message Machine changes that still ask one question through ask() (src/core/
// calls.guard.test.ts checks it): cancel (it drops traffic), mark all and discard all
// (protected), and the traffic acts, which carry gate: 'traffic' (calls.ts TRAFFIC; the guard
// checks that too): qsl with send, retransmit, release, requeue. compose_send asks in
// Compose.tsx. The reversible changes that send nothing act at once, in direct.ts.
//
// One decision per panel (spec section 8): each ask is one question with the act in plain words
// first and the procedure term second. Every act tells the screen to read its list again (after).

import { errText, qslTitle, receiptQuestion, unknown } from './text';
import { t } from '../../sheet';
import { stationProblem } from '../../core/addresses';
import type { Api } from '../../core/api';
import type { ConfirmSpec } from '../../confirm/controller';
import { sendNote, writtenIds } from '../../confirm/controller';
import { keyingLine } from '../../confirm/gate';
import type { CoreReply } from '../../core/types';

export type Ask = (spec: ConfirmSpec) => void;

interface Msg {
  id: string;
  from?: string;
  to?: string;
  /** Its service (`service`; `world` for one release): the traffic gate refuses a send across services. */
  service?: string;
  world?: string;
  /** Its state, when the list gave one (the core's word: unacked, failed, ...). */
  core_state?: string;
  /** Its station receipt came back. */
  receipted?: boolean;
  state?: string;
}

const err = (r: CoreReply) => errText(r);


/** Rows one question may mark at once: the most `pending` lists in one read (limit 1000). */
export const MARK_ALL_MAX = 1000;

/**
 * X / D: every message in a list at once. Protected (spec section 4). B1: the real core's
 * mark_all takes no ids (76390b1 ignores an `ids` field and marks whatever is pending at the
 * time), so a message that arrives between the question and the y would be marked unseen.
 * Instead the question reads the list inside its own flight, names exactly those ids, and the
 * act marks each of them with `mark`: nothing that arrives after the question is touched.
 *
 * appliance-core 80f5721 has mark_all return `ids`, the ids it marked, but it still takes none:
 * it marks whatever is pending when it runs. Its ids would only show afterwards that a message
 * nobody was asked about was marked. Marking exactly the asked ids prevents that, so the act
 * keeps doing so and does not send mark_all.
 */
export function askMarkAll(ask: Ask, api: Api, list: 'pending' | 'errors', after: () => void): void {
  const pending = list === 'pending';
  const state = pending ? 'processed' : 'discarded';
  let ids: string[] = [];
  ask({
    title: t(pending ? 'ask-mark-all.title-pending' : 'ask-mark-all.title-errors'),
    check: async () => {
      const r = await api.pending({ limit: MARK_ALL_MAX });
      if (!r.ok) return { ok: false, text: t('ask-mark-all.not-done', { error: err(r) }) };
      const rows = Array.isArray(r[list]) ? (r[list] as { id?: unknown }[]).map((x) => String(x?.id ?? '')).filter(Boolean) : [];
      const total = Number(r[pending ? 'pending_count' : 'errors_count'] ?? rows.length);
      if (rows.length === 0) return { ok: false, text: t(pending ? 'ask-mark-all.none-pending' : 'ask-mark-all.none-errors'), error: false };
      if (total > rows.length) return { ok: false, text: t('ask-mark-all.too-many', { total, max: MARK_ALL_MAX }) };
      ids = rows;
      return { ok: true };
    },
    lines: () => [
      t('ask-mark-all.lines', { n: ids.length, list: t(pending ? 'ask-mark-all.list-pending' : 'ask-mark-all.list-errors'), state: t(`ask-mark-all.state-${state}`) }),
      ids.length > 8 ? t('ask-mark-all.ids-more', { ids: ids.slice(0, 8).join(', '), more: ids.length - 8 }) : t('ask-mark-all.ids', { ids: ids.join(', ') }),
      t('ask-mark-all.untouched'),
    ],
    question: t(pending ? 'ask-mark-all.question-pending' : 'ask-mark-all.question-errors'),
    refused: t('ask-mark-all.refused'),
    act: async () => {
      let done = 0;
      const failed: string[] = [];
      for (const id of ids) {
        const r = await api.mark({ id, state });
        if (r.ok) done++;
        else failed.push(t('ask-mark-all.failed-item', { id, error: err(r) }));
      }
      after();
      return failed.length
        ? { text: t('ask-mark-all.partial', { done, total: ids.length, state: t(`ask-mark-all.state-${state}`), failed: failed.join(', ') }), error: true }
        : { text: t('ask-mark-all.done', { done, state: t(`ask-mark-all.state-${state}`) }) };
    },
  });
}

/** K: QSL and queue the receipt to the sender (`qsl` send Y). Traffic. */
export function askQslReceipt(ask: Ask, api: Api, m: Msg, after: () => void): void {
  ask({
    title: qslTitle(m.id),
    gate: 'traffic',
    service: { items: [m], what: `${m.id}`, text: () => `QSL ${m.id} ${m.from ?? ''}` },
    lines: (modem) => [
      keyingLine(modem ?? ''),
      t('ask-qsl.mark', { id: m.id, from: m.from ?? unknown() }),
      t('ask-qsl.cancel', { id: m.id }),
      t('ask-route', { modem: String(modem) }),
    ],
    question: receiptQuestion(),
    refused: t('ask.refused-not-sent'),
    // n: the core cancels the receipt and clears the QSL mark this K set (e582a25).
    undoes: 'receipt',
    // A burst send (gale-key): it writes the receipt; the question keys it (confirm/controller.ts).
    write: async () => {
      const r = await api.qsl({ id: m.id, send: true });
      after();
      // A message that takes no receipt (fix/s3-core-qsl-noreceipt): the core marks nothing and says
      // why (marked false); k marks it QSL alone.
      if (r.ok && r.sent !== true && r.marked === false) return { text: t('ask-qsl.no-receipt', { why: String(r.not_sent || t('ask-qsl.core-said-no')), id: m.id }), ids: [] };
      if (r.ok && r.sent !== true) return { text: t('ask-qsl.marked-no-receipt', { id: m.id, why: String(r.not_sent || t('ask-qsl.core-said-no')) }), ids: [] };
      return { ...sendNote(r, t(r.emcon ? 'ask-qsl.queued-held' : 'ask-qsl.queued', { id: m.id, out: String(r.out_id ?? '') })), ids: writtenIds(r, 'out_id') };
    },
  });
}

export interface RetransmitValues {
  to: string;
  de: string;
  ale: string;
  key: string;
  compress: boolean;
  lines: string;
}

/** T: send a message on again (`retransmit`, confirm Y only here, after the y). Traffic. */
/** What T sends: the core's retransmit uses the corrected copy when there is one (docs/api.md correct). */
export function sendsText(corrected: boolean): string {
  return t(corrected ? 'view-sends.corrected' : 'view-sends.received');
}

export function askRetransmit(ask: Ask, api: Api, m: Msg, v: RetransmitValues, after: () => void, corrected = false): void {
  const to = v.to.trim().toUpperCase();
  const de = v.de.trim().toUpperCase();
  const ale = v.ale.trim().toUpperCase();
  const key = v.key.trim();
  const lines = v.lines.trim();
  ask({
    title: t('ask-retransmit.title', { id: m.id, to }),
    gate: 'traffic',
    service: { items: [m], what: `${m.id}`, text: () => [to, de, ale, lines].join(' ') },
    lines: (modem) => [
      keyingLine(modem ?? ''),
      sendsText(corrected),
      t('ask-retransmit.route', { modem: String(modem), to, de: de || t('ask-retransmit.this-station') }),
      t('ask-retransmit.values', {
        ale: ale || t('msg.none'), key: key || t('msg.none'), compressed: t(v.compress ? 'msg.yes' : 'msg.no'),
        lines: lines ? t('ask-retransmit.lines', { lines }) : t('ask-retransmit.whole'),
      }),
    ],
    question: t('ask-retransmit.question'),
    refused: t('ask.refused-not-sent'),
    // The core's station address rule (core/addresses.ts) on To and, when given, DE.
    check: async () => {
      if (!to) return { ok: false, text: t('ask-retransmit.no-recipient') };
      const bad = stationProblem(to, t('ask-retransmit.field-to')) ?? (de ? stationProblem(de, t('ask-retransmit.field-de')) : null);
      return bad ? { ok: false, text: t('ask.not-sent', { why: bad }) } : { ok: true };
    },
    write: async () => {
      const r = await api.retransmit({
        id: m.id, to, de: de || undefined, ale: ale || undefined, key: key || undefined, compress: v.compress, lines: lines || undefined, confirm: 'Y',
      });
      after();
      return { ...sendNote(r, t(r.emcon ? 'ask-retransmit.queued-held' : 'ask-retransmit.queued', { out: String(r.out_id ?? ''), to })), ids: writtenIds(r, 'out_id') };
    },
  });
}

/** x: cancel it (`cancel`). It never goes; R puts it back. */
export function askCancel(ask: Ask, api: Api, m: Msg, after: () => void): void {
  ask({
    title: t('ask-cancel.title', { id: m.id }),
    lines: [t('ask-cancel.line', { id: m.id, to: m.to ?? unknown() })],
    question: t('ask-cancel.question'),
    refused: t('ask-cancel.refused'),
    act: async () => {
      const r = await api.cancel(m.id);
      after();
      return r.ok ? { text: t('ask-cancel.done', { id: m.id, state: String(r.state ?? t('ask-cancel.state')) }) } : { text: t('ask-cancel.not-cancelled', { error: err(r) }), error: true };
    },
  });
}

/** l: release a held message (`release`): it goes back in the queue to be sent. Traffic. */
export function askRelease(ask: Ask, api: Api, m: Msg, after: () => void): void {
  ask({
    title: t('ask-release.title', { id: m.id }),
    gate: 'traffic',
    service: { items: [m], what: `${m.id}` },
    lines: (modem) => [keyingLine(modem ?? ''), t('ask-release.line', { id: m.id, to: m.to ?? unknown() }), t('ask-route', { modem: String(modem) })],
    question: t('ask-release.question'),
    refused: t('ask-release.refused'),
    // n: the core holds it again (e582a25).
    undoes: 'held',
    standingMayKey: true,
    write: async () => {
      const r = await api.release(m.id);
      after();
      return { ...sendNote(r, t('ask-release.done', { id: m.id, state: String(r.state ?? t('ask-release.state')) }), t('ask-release.refused')), ids: r.ok ? [m.id] : [] };
    },
  });
}

/**
 * A message left `written` with no question (a write the screen stopped waiting for, a question
 * closed): the y question for it again. It writes nothing: the message is written already, so the
 * key step takes it from here (prepare, then the y).
 */
export function askKeyWritten(ask: Ask, m: Msg, after: () => void): void {
  ask({
    title: t('ask-keywritten.title', { id: m.id }),
    gate: 'traffic',
    service: { items: [m], what: `${m.id}` },
    lines: (modem) => [keyingLine(modem ?? ''), t('ask-keywritten.line', { id: m.id, to: m.to ?? unknown() }), t('ask-route', { modem: String(modem) })],
    question: t('ask-keywritten.question'),
    refused: t('ask-keywritten.refused'),
    standingMayKey: true,
    write: async () => {
      after();
      return { text: t('ask-keywritten.done', { id: m.id }), ids: [m.id] };
    },
  });
}

/**
 * R: put an unacked, failed, cancelled or held message back in the queue (`requeue`). Traffic. An unacked
 * one went out and no frame ACK came: the core leaves it until the operator sends it again, and the question says so.
 */
export function askRequeue(ask: Ask, api: Api, m: Msg, after: () => void): void {
  ask({
    title: t('ask-requeue.title', { id: m.id }),
    gate: 'traffic',
    service: { items: [m], what: `${m.id}` },
    lines: (modem) => [keyingLine(modem ?? ''),
      ...(String(m.core_state ?? m.state ?? '').toLowerCase() === 'unacked' && !m.receipted ? [t('ask-requeue.unacked', { id: m.id })] : []),
      t(String(m.core_state ?? m.state ?? '').toLowerCase() === 'held' ? 'ask-requeue.line-held' : 'ask-requeue.line', { id: m.id, to: m.to ?? unknown() }), t('ask-route', { modem: String(modem) })],
    question: t('ask-requeue.question'),
    refused: t('ask-requeue.refused'),
    // n: the core holds it again when it was held (e582a25); from any other state it stays written.
    undoes: String(m.core_state ?? m.state ?? '').toLowerCase() === 'held' ? 'held' : undefined,
    standingMayKey: true,
    write: async () => {
      const r = await api.requeue(m.id);
      after();
      return { ...sendNote(r, t('ask-requeue.done', { id: m.id, state: String(r.state ?? t('ask-requeue.state')) }), t('ask-requeue.refused')), ids: r.ok ? [m.id] : [] };
    },
  });
}
