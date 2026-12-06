// Another service's word log beside MSG-COMPOSE, as a read-only reference (station design v1.9,
// "Dual-use compose": the operator writes a message in one service by hand, with another service's
// log beside the compose screen as a read-only reference; operator types or pastes; reference
// items carry an "old" mark).
//
// Read only: word_feed {service} (the core's docs/api.md, "word_feed": each service keeps its own
// log, and no reply mixes two). Nothing here fills a field, opens a draft or sends: the pane has no
// keys and no actions. The "old" mark's age is the service's table column `reference_old_s`
// (services_list), never a number here.

import type { CoreReply } from '../../core/types';
import { unknownCmd } from '../rxlog/rx';
import { coreText } from '../../core/scanner';
import { itemService, serviceKey, type ServiceRow } from '../../core/services';
import { fmt, t } from '../../sheet';

export interface ReferenceRow {
  key: string;
  /** Unix seconds, the end of the transmission. */
  end: number;
  caller: string;
  called: string[];
  channel: string;
  kind: string;
  /** The short messages (AMD) it carried. */
  amd: string[];
  old: boolean;
}

type O = Record<string, unknown>;

export interface ReferenceLog {
  ok: boolean;
  why: string;
  missing: boolean;
  rows: ReferenceRow[];
}

/** One service's log from its word_feed reply; rows of any other service are never shown. */
export function referenceLog(r: CoreReply | null, svc: ServiceRow, now: number): ReferenceLog {
  if (r === null) return { ok: false, why: t('reference-log-reading'), missing: false, rows: [] };
  if (unknownCmd(r)) return { ok: false, why: t('reference-log-no-call'), missing: true, rows: [] };
  if (!r.ok) return { ok: false, why: t('reference-log-unavailable', { why: coreText(r.error ?? t('compose-no-reply')) }), missing: false, rows: [] };
  if (r.available === false) return { ok: false, why: t('reference-log-unavailable', { why: coreText(r.why ?? t('reference-log-no-word-log', { name: svc.name })) }), missing: false, rows: [] };
  const said = serviceKey(r.service) || serviceKey(r.world);
  if (said && said !== svc.service) return { ok: false, why: t('reference-log-other-service'), missing: false, rows: [] };
  const all = Array.isArray(r.transmissions) ? (r.transmissions as unknown[]).filter((x): x is O => !!x && typeof x === 'object') : [];
  // Only rows of this service: another service's word never shows here, whatever the core sent.
  const mine = all.filter((x) => itemService(x) === svc.service);
  const rows = mine.map((x, i) => {
    const end = Number(x.end);
    return {
      key: `${String(x.end)}-${i}`,
      end: Number.isFinite(end) ? end : 0,
      caller: coreText(x.caller) || t('compose-unknown'),
      called: Array.isArray(x.called) ? x.called.map(coreText).filter(Boolean) : [],
      channel: coreText(x.channel) || t('compose-dash'),
      kind: coreText(x.kind),
      amd: Array.isArray(x.amd) ? x.amd.map(coreText).filter(Boolean) : [],
      old: svc.referenceOldS !== null && Number.isFinite(end) && now - end > svc.referenceOldS,
    };
  }).sort((a, b) => b.end - a.end);
  return { ok: true, why: '', missing: false, rows };
}

/**
 * The services whose logs show beside compose: every worked service but the message's own. Before
 * the message's service is settled, every worked service, when the station works more than one.
 */
export function referenceServices(on: readonly ServiceRow[], service: string): ServiceRow[] {
  if (service) return on.filter((x) => x.service !== service);
  return on.length > 1 ? [...on] : [];
}

/** dd-hhmmZ (UTC), as RX LOG's list shows time. */
export function shortUtc(at: number): string {
  if (!at) return t('compose-dash');
  const d = new Date(at * 1000).toISOString();
  return fmt('short-utc', { dd: d.slice(8, 10), hh: d.slice(11, 13), mm: d.slice(14, 16) });
}
