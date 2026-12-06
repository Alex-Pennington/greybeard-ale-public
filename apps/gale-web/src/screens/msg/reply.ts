// r (Reply) on MSG-INBOX and MSG-VIEW: the core fills the reply in (appliance-core 80f5721
// reply_draft: template, procedure, To, Subject and precedence from the message, nothing sent or
// stored), and MSG-COMPOSE opens with it. A core without reply_draft answers "unknown cmd": the
// reply then opens as before, with To set to the sender. A modem decode has no known sender
// (from UNKNOWN), so there is no one to reply to.

import type { Api } from '../../core/api';
import type { CoreReply } from '../../core/types';
import type { Draft, FrameAction } from '../../state/frame';
import { isUnverified } from './rows';
import { itemService, type StationServices } from '../../core/services';
import { t } from '../../sheet';
import { errText } from './text';

type Say = (text: string, error?: boolean) => void;

/** The draft MSG-COMPOSE opens with, from reply_draft's reply. */
export function draftOf(r: CoreReply, id: string): Draft {
  const vals = r.values && typeof r.values === 'object' ? (r.values as Record<string, unknown>) : {};
  const values: Record<string, string> = {};
  for (const [k, v] of Object.entries(vals)) if (v !== null && v !== undefined && typeof v !== 'object') values[k] = String(v);
  const template = String(r.template ?? '') || undefined;
  // The member's To fills the heading-line addressees on an ACP 127 form (the original FM line),
  // and the over-the-air call on FREE_FORM.
  const to = template === 'FREE_FORM' ? String(r.to_station ?? r.to ?? '') : String(r.to ?? r.to_station ?? '');
  return {
    to,
    subject: String(r.subject ?? ''),
    prec: r.prec ? String(r.prec) : undefined,
    template,
    procedure: r.procedure ? String(r.procedure) : undefined,
    values,
    replyTo: id,
  };
}

/**
 * A reply carries the service of the message it answers (the core's docs/api.md, "Services"), so
 * it is drafted only where this station works that service now: nothing auto-copies traffic
 * between services (v1.9 HARD RULE). `station` is the services list as the frame last read it
 * (core/services.ts stationServices).
 */
export function crossReply(m: { id: string; service?: string; world?: string }, station: StationServices): string | null {
  if (!station.known) return t('reply.unreadable');
  const k = itemService(m);
  if (!k) return t('reply.no-service', { id: m.id });
  const row = station.list.find((x) => x.service === k);
  if (!row) return t('reply.no-table', { id: m.id });
  if (row.worked) return null;
  return t(row.canTurnOn ? 'reply.service-off' : 'reply.service-not-worked', { id: m.id, name: row.name });
}

export async function openReply(api: Api, dispatch: (a: FrameAction) => void, say: Say, m: { id: string; from?: string; unverified?: boolean; core_state?: string; service?: string; world?: string }, station: StationServices): Promise<void> {
  if (isUnverified(m)) return say(t('reply.decode'), true);
  const cross = crossReply(m, station);
  if (cross) return say(cross, true);
  const service = itemService(m);
  const r = await api.reply_draft(m.id);
  if (r.ok) {
    dispatch({ type: 'open', screen: 'MSG-COMPOSE', draft: { ...draftOf(r, m.id), service: itemService(r) || service } });
    return;
  }
  if (/^unknown (cmd|command)/i.test(String(r.error ?? ''))) {
    dispatch({ type: 'open', screen: 'MSG-COMPOSE', draft: { to: m.from, replyTo: m.id, service } });
    return;
  }
  say(t('reply.failed', { error: errText(r) }), true);
}
