// BBS changes made at once, with no question (coordinator ruling on W3, point 2; calls.ts DIRECT).
// This is the only file that may make them outside ask().
//  - Machine mode OFF and routing OFF reduce risk: they stop automatic sends, and send, key and
//    delete nothing, as gale-term's routing OFF does. The guard lets a bbs_set here carry only
//    machine_mode and routing, each the literal false, so this lane can never turn anything ON
//    or change another setting. ON again is the protected question (acts.ts).
//  - A rule moves one place per press (+ and -), first match wins. It sends nothing (a re-run
//    does, and asks). The result is one line, and u moves it back.
//  - The store (W4 re-check): each change goes through confirm/store.ts inStore with the frame's
//    keypress. It refuses when training changed before the change is sent (both stores number
//    rules from 1). A flip by another client in the milliseconds between that check and the
//    change can still land it in the other store, until the core can refuse a request for the
//    wrong store (confirm/store.ts CORE_STORE_GAP).

import type { Api } from '../../core/api';
import type { Undo } from '../msg/direct';
import { practice } from './acts';
import { inStore } from '../../confirm/store';
import type { Keypress } from '../../state/context';
import { t } from '../../sheet';

export type Say = (text: string, error?: boolean) => void;

const err = (r: { error?: unknown }) => String(r.error ?? t('bbs.no-reply'));

/** BBS-SETUP Enter on Machine mode while it is ON: OFF at once. */
export async function doMachineOff(api: Api, k: Keypress, say: Say, after: () => void): Promise<void> {
  const r = await inStore(api, k.training, () => api.bbs_set({ machine_mode: false }));
  after();
  say(r.ok ? t('bbs-direct.machine-off', { practice: practice(r) }) : t('bbs-direct.not-changed', { why: err(r) }), !r.ok);
}

/** BBS-ROUTES o while routing is ON: OFF at once. The rules are kept. */
export async function doRoutingOff(api: Api, k: Keypress, say: Say, after: () => void): Promise<void> {
  const r = await inStore(api, k.training, () => api.bbs_set({ routing: false }));
  after();
  say(r.ok ? t('bbs-direct.routing-off', { practice: practice(r) }) : t('bbs-direct.not-changed', { why: err(r) }), !r.ok);
}

/**
 * BBS-ROUTES + and -: move rule `id` one place. Resolves to the undo (move it back the other
 * way), or null when the core refused.
 */
export async function doRouteMove(api: Api, k: Keypress, rule: { id: string; match: string }, dir: 'up' | 'down', say: Say, after: (moved: boolean) => void): Promise<Undo | null> {
  const r = await inStore(api, k.training, () => api.route_move({ id: rule.id, dir }));
  after(r.ok);
  if (!r.ok) {
    say(t('bbs-direct.not-moved', { why: err(r) }), true);
    return null;
  }
  say(t('bbs-direct.moved', { match: rule.match, dir: t(`bbs-direct.dir-${dir}`), practice: practice(r) }));
  const back = dir === 'up' ? 'down' : 'up';
  return {
    label: t('bbs-direct.undo-label', { match: rule.match, back: t(`bbs-direct.dir-${back}`) }),
    run: async (k: Keypress) => {
      const u = await inStore(api, k.training, () => api.route_move({ id: rule.id, dir: back }));
      after(u.ok);
      say(u.ok ? t('bbs-direct.moved-back', { match: rule.match, back: t(`bbs-direct.dir-${back}`), practice: practice(u) }) : t('bbs-direct.not-moved-back', { why: err(u) }), !u.ok);
    },
  };
}
