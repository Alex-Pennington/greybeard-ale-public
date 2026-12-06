// RADIO's asked order (appliance-core 80f5721 scanner_record): one question, answered by a
// keyboard y, with no traffic gate because it does not transmit. The scan plan is not the
// kiosk's: it comes from the service tables and the services worked, and the core refuses
// scanner_plan ("the scan plan comes from the service tables"), so RADIO has no plan order.
//  - c (askRecord): hold a channel's window and record it for SECONDS (at most 900). A recording
//    is written to the store, so it is asked. The check reads scanner_status inside the
//    question's own flight, so the question names the plan in use now.
// Hold and release are made at once (direct.ts).

import type { Api } from '../../core/api';
import type { ConfirmSpec } from '../../confirm/controller';
import type { CoreReply } from '../../core/types';
import { HOLD_MAX_S } from './direct';
import { hidePaths } from '../../core/paths';
import { t } from '../../sheet';
import { noReply } from './common';

export type Ask = (spec: ConfirmSpec) => void;

const err = (r: CoreReply) => hidePaths(r.error ?? noReply());
const NAME = /^[A-Za-z0-9._+-]{1,64}$/;

/** c's typed text: "CHANNEL SECONDS", the channel by its name (a label or designator). */
export function parseRecord(text: string): { ok: true; channel: string; seconds: number } | { ok: false; why: string } {
  const parts = text.trim().split(/\s+/).filter(Boolean);
  if (parts.length !== 2) return { ok: false, why: t('radio.record.why.args') };
  const [channel, sec] = parts;
  // A dial is never typed here: channels go by name (80f5721 docs/api.md, scanner_record).
  if (/^\d+([.,]\d+)?$/.test(channel)) return { ok: false, why: t('radio.record.why.number') };
  if (!NAME.test(channel) || channel.startsWith('.')) return { ok: false, why: t('radio.record.why.name') };
  const s = Number(sec);
  if (!/^\d+(\.\d+)?$/.test(sec) || !(s > 0) || s > HOLD_MAX_S) return { ok: false, why: t('radio.why.seconds', { max: HOLD_MAX_S }) };
  return { ok: true, channel, seconds: s };
}

/** p's typed text: a plan file name, no path. */
/** The scanner's plan in use, from scanner_status, for the question's lines. */
function planNow(r: CoreReply): string {
  const sc = r.scanner && typeof r.scanner === 'object' ? (r.scanner as Record<string, unknown>) : null;
  return sc ? String(sc.plan ?? '?') : '?';
}

function refusedByStatus(r: CoreReply, refused: string): string | null {
  if (!r.ok) return t('radio.record.status-unreadable', { refused, why: err(r) });
  if (r.source === false || r.view === 'no scanner') return t('radio.record.no-scanner', { refused, why: hidePaths(r.why ?? r.error ?? t('radio.record.no-socket')) });
  return null;
}

/** c: record CHANNEL for SECONDS. */
export function askRecord(ask: Ask, api: Api, channel: string, seconds: number, after: () => void): void {
  let plan = '?';
  const refused = t('radio.record.refused');
  ask({
    title: t('radio.record.title', { channel, seconds }),
    check: async () => {
      const r = await api.scanner_status();
      const no = refusedByStatus(r, refused);
      if (no) return { ok: false, text: no };
      plan = planNow(r);
      return { ok: true };
    },
    lines: () => [
      t('radio.record.line1', { channel, plan, seconds }),
      t('radio.record.line2'),
      t('radio.record.line3'),
    ],
    question: t('radio.record.question'),
    refused,
    act: async () => {
      const r = await api.scanner_record({ channel, seconds });
      after();
      if (r.ok) return { text: t('radio.record.done', { channel, seconds, window: String(r.window ?? '?') }) };
      if (r.delivery === 'unknown') return { text: t('radio.order.unknown', { why: err(r) }), error: true };
      return { text: t('radio.order.refused', { refused, why: err(r) }), error: true };
    },
  });
}
