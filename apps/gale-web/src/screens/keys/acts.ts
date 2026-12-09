// KEYS' rows and its three asked changes (gale_term.py:3532-3583; docs/api.md "Choosing
// keymasters", "Other stations' cards"). Each is one question with a keyboard y; none is traffic.

import type { Api } from '../../core/api';
import type { ConfirmSpec } from '../../confirm/controller';
import type { CoreReply } from '../../core/types';
import { hidePaths } from '../../core/paths';
import { t } from '../../sheet';

export type Ask = (spec: ConfirmSpec) => void;

export interface KeyRow {
  id: string;
  kind: 'undecided' | 'accepted' | 'refused' | 'card';
  heading: string;
  station: string;
  fingerprint: string;
  note: string;
}

/** A key row's list heading (keys.head.<kind>). */
const heading = (kind: KeyRow['kind']): string => t(`keys.head.${kind}`);

/** How a fingerprint was checked, in words ('by voice' and 'in person' are what the core is sent). */
export const howText = (how: 'by voice' | 'in person'): string => t(how === 'by voice' ? 'keys.how-voice' : 'keys.how-person');

/** keymaster_list's entries (undecided, accepted, refused) then cards_list's cards. */
export function keyRows(km: Record<string, unknown> | null, cards: Record<string, unknown> | null): KeyRow[] {
  const rows: KeyRow[] = [];
  for (const kind of ['undecided', 'accepted', 'refused'] as const) {
    const v = km?.[kind];
    if (!Array.isArray(v)) continue;
    for (const e of v) {
      if (!e || typeof e !== 'object') continue;
      const o = e as Record<string, unknown>;
      if (!o.station) continue;
      const note = [o.from_handout_by ? t('keys.handout-by', { who: String(o.from_handout_by) }) : '', o.source ? hidePaths(o.source) : '', o.question ? hidePaths(o.question) : ''].filter(Boolean).join('; ');
      rows.push({ id: `${kind}-${String(o.station)}`, kind, heading: heading(kind), station: String(o.station), fingerprint: String(o.fingerprint ?? ''), note });
    }
  }
  const cs = cards?.cards;
  if (Array.isArray(cs)) {
    for (const c of cs) {
      if (!c || typeof c !== 'object') continue;
      const o = c as Record<string, unknown>;
      if (!o.station) continue;
      rows.push({
        id: `card-${String(o.station)}`, kind: 'card', heading: heading('card'), station: String(o.station), fingerprint: String(o.fingerprint ?? ''),
        note: t('keys.card-note', { checked: t(o.checked === true ? 'keys.checked' : 'keys.not-checked'), keymaster: o.keymaster === true ? t('keys.keymaster') : '', from: o.source ? t('keys.from', { source: hidePaths(o.source) }) : '' }),
      });
    }
  }
  return rows;
}

const err = (r: CoreReply) => hidePaths(r.error ?? t('bbs.no-reply'));
const lost = (r: CoreReply, what: string) => (r.delivery === 'unknown' ? t('keys-acts.lost', { what: t(what), why: err(r) }) : null);

/** a: accept `station` as keymaster, with the fingerprint typed and how it was checked. */
export function askAccept(ask: Ask, api: Api, station: string, fingerprint: string, how: 'by voice' | 'in person', after: (ok: boolean) => void): void {
  ask({
    title: t('keys-acts.title-keymaster', { station }),
    lines: () => [
      t('keys-acts.accept-line', { station }),
      t('keys-acts.fp-line', { fingerprint }),
      t('keys-acts.checked-line', { how: howText(how) }),
      t('keys-acts.accept-only', { station }),
    ],
    question: t('keys-acts.accept-question', { station }),
    refused: t('keys-acts.not-accepted'),
    act: async () => {
      const r = await api.keymaster_accept({ station, fingerprint, how });
      after(r.ok);
      if (r.ok) return { text: t('keys-acts.accepted', { station, handouts: Array.isArray(r.handouts) && r.handouts.length ? t('keys-acts.handouts-loaded', { n: r.handouts.length }) : '' }) };
      return { text: lost(r, 'keys-acts.did-accept') ?? t('keys-acts.accept-failed', { why: err(r) }), error: true };
    },
  });
}

/** x: refuse `station` as keymaster. */
export function askRefuse(ask: Ask, api: Api, station: string, after: () => void): void {
  ask({
    title: t('keys-acts.title-keymaster', { station }),
    lines: () => [t('keys-acts.refuse-line', { station }), t('keys-acts.refuse-kept')],
    question: t('keys-acts.refuse-question', { station }),
    refused: t('keys-acts.not-refused'),
    act: async () => {
      const r = await api.keymaster_refuse(station);
      after();
      if (r.ok) return { text: t('keys-acts.refused', { station, dropped: typeof r.handouts_dropped === 'number' ? t('keys-acts.handouts-dropped', { n: r.handouts_dropped }) : '' }) };
      return { text: lost(r, 'keys-acts.did-refuse') ?? t('keys-acts.refuse-failed', { why: err(r) }), error: true };
    },
  });
}

/** c: mark `station`'s card checked by the fingerprint read by voice (never an acceptance). */
export function askCardCheck(ask: Ask, api: Api, station: string, fingerprint: string, after: (ok: boolean) => void): void {
  ask({
    title: t('keys-acts.title-card', { station }),
    lines: () => [
      t('keys-acts.check-line', { station }),
      t('keys-acts.fp-line', { fingerprint }),
      t('keys-acts.check-only'),
    ],
    question: t('keys-acts.check-question', { station }),
    refused: t('keys-acts.not-checked'),
    act: async () => {
      const r = await api.card_check({ station, fingerprint });
      after(r.ok);
      if (r.ok) return { text: t('keys-acts.checked', { station }) };
      return { text: lost(r, 'keys-acts.did-check') ?? t('keys-acts.check-failed', { why: err(r) }), error: true };
    },
  });
}
