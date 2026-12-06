// A message's routing, as route_list gives it (appliance-core 6397d05, "Routing rules"; audit A):
// `routed` holds the last 20 routed messages, each with its rule, its state (due, queued, refused
// or failed), why, and ale_pos, which of the rule's ALE addresses it is on (0: the first). When
// one address fails the core calls the rule's next; when none is left the message is failed with
// why. MSG-VIEW shows both, read only. gale-web never retries or picks another station itself.

import type { CoreReply } from '../../core/types';
import { coreText } from '../../core/scanner';
import { t } from '../../sheet';
import { unknown } from './text';

type O = Record<string, unknown>;

export interface RoutedLine {
  rule: string;
  state: string;
  why: string;
  /** "ALE address 2 of 3", or "" when the core gives no ale_pos. */
  pos: string;
  failed: boolean;
}

/** The routed entry for message `id`, the newest when there are several, or null. */
export function routedFor(r: CoreReply | null, id: string): RoutedLine | null {
  if (!r?.ok || !Array.isArray(r.routed)) return null;
  const hits = (r.routed as unknown[]).filter((x): x is O => !!x && typeof x === 'object' && (x as O).msg_id === id);
  const e = hits.at(-1);
  if (!e) return null;
  const rules = Array.isArray(r.rules) ? (r.rules as O[]) : [];
  const rule = rules.find((x) => x && String(x.id) === String(e.rule));
  const n = Array.isArray(rule?.ale) ? (rule!.ale as unknown[]).length : 0;
  const p = typeof e.ale_pos === 'number' && Number.isInteger(e.ale_pos) && e.ale_pos >= 0 ? e.ale_pos : null;
  const state = coreText(e.state);
  return {
    rule: coreText(e.rule),
    state,
    why: coreText(e.why),
    pos: p === null ? '' : t(n ? 'routed.pos-of' : 'routed.pos', { n: p + 1, of: n }),
    failed: state === 'failed' || state === 'refused',
  };
}

/** The line MSG-VIEW draws. */
export function routedText(l: RoutedLine): string {
  return [t('routed.rule', { rule: l.rule || unknown() }), l.state.toUpperCase() || unknown(), l.pos, l.why ? t('routed.why', { why: l.why }) : ''].filter(Boolean).join(', ');
}
