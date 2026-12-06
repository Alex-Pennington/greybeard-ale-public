// TRAINING acts (W4; docs/guide.md, Training mode; docs/api.md, Training; gale-term
// training_start and training_answer as built). Both ask one question, answered only by a
// keyboard y, and only from the Station layer (the TRAINING screen lives there):
//  - t (askTraining): training on or off. The check reads training_status and the question says
//    what changes. If training moved after the question, the Confirmer refuses the y before the
//    act (confirm/controller.ts, B1), as it does for every act.
//  - R (askReload): training {reload: Y}, the practice store emptied and filled again, as new.
//    With training off the core turns it on as well (api_server.cpp ApiServer::handle), and the
//    question says so. A reload that fails leaves training off (the core drops the practice
//    station), and the result line says which.
// Both calls are always answered by the real station. Training sends nothing: the traffic gate
// (confirm/gate.ts) refuses every traffic question while the core says training.

import type { Api } from '../../core/api';
import type { ConfirmSpec } from '../../confirm/controller';
import type { CoreReply } from '../../core/types';
import { t } from '../../sheet';

export type Ask = (spec: ConfirmSpec) => void;

export const notServed = () => t('training-not-served');

const err = (r: CoreReply) => String(r.error ?? t('settings.no-reply'));
/** A core without the training calls answers "unknown cmd". */
const served = (r: CoreReply) => !/^unknown (cmd|command)/i.test(err(r));

/**
 * The real station's traffic, from training_status `real`: what waits outside training.
 * Walk defect 10: the core's `real` block is its status counts (api_server.cpp training_status):
 * `received` counts messages read as traffic, not modem decodes, and it carries no `written`, so a
 * message waiting for the key is in no count. The line says what it leaves out. A core that adds
 * `written` to `real` has it counted under waiting to send, as the status strip counts it.
 */
export function realText(r: CoreReply): string {
  const real = (r.real && typeof r.real === 'object' ? r.real : {}) as Record<string, unknown>;
  const n = (k: string) => Number(real[k] ?? 0) || 0;
  const hasWritten = typeof real.written === 'number';
  const w = hasWritten ? n('written') : 0;
  const counts = t('training-real.counts', {
    received: n('received'), waiting: n('queued') + w, key: w ? t('training-real.key', { n: w }) : '', unacked: n('unacked'),
    again: n('unacked') ? t('training-real.again') : '', emcon: real.emcon === true ? t('training-real.emcon') : '',
  });
  return `${counts}${hasWritten ? realLeavesOutDecodes() : realLeavesOut()}`;
}

/** What the core's `real` counts leave out (walk defect 10). */
export const realLeavesOutDecodes = () => t('training-real.leaves-decodes');
export const realLeavesOut = () => t('training-real.leaves');

/** Why a training_status read can't go on, or null. */
function refusal(r: CoreReply, refused: string): string | null {
  if (r.ok) return null;
  return served(r) ? t('training-refusal.unread', { refused, err: err(r) }) : t('training-refusal.not-served', { refused, why: notServed() });
}

/** t: training on (on true) or off. */
export function askTraining(ask: Ask, api: Api, on: boolean, after: () => void): void {
  let real = '';
  const refused = on ? t('training-ask.refused-on') : t('training-ask.refused-off');
  ask({
    title: on ? t('training-ask.title-on') : t('training-ask.title-off'),
    check: async () => {
      const r = await api.training_status();
      const no = refusal(r, refused);
      if (no) return { ok: false, text: no };
      if (r.on === on) return { ok: false, text: t(on ? 'training-ask.already-on' : 'training-ask.already-off'), error: false };
      real = realText(r);
      return { ok: true };
    },
    lines: () => on
      ? [t('training-ask.on.l1'), t('training-ask.on.l2'), t('training-ask.on.l3')]
      : [t('training-ask.off.l1'), t('training-ask.off.l2'), t('training-ask.off.l3', { real })],
    question: on ? t('training-ask.on.ask') : t('training-ask.off.ask'),
    refused,
    act: async () => {
      // Training moving after the question is refused before any act, by the Confirmer (B1).
      const r = await api.training({ on });
      after();
      if (!r.ok) {
        if (r.delivery === 'unknown') return { text: t(on ? 'training-ask.unknown-on' : 'training-ask.unknown-off', { err: err(r) }), error: true };
        return { text: t('training-ask.failed', { refused, why: served(r) ? err(r) : notServed() }), error: true };
      }
      if (r.on !== on) return { text: t(r.on === true ? 'training-ask.still-on' : 'training-ask.still-off', { refused }), error: true };
      return { text: on ? t('training-ask.done-on', { n: String(r.samples ?? 0) }) : t('training-ask.done-off') };
    },
  });
}

/** R: start the practice over (training reload). */
export function askReload(ask: Ask, api: Api, after: () => void): void {
  let wasOn = false;
  const refused = t('training-reload.refused');
  ask({
    title: t('training-reload.title'),
    check: async () => {
      const r = await api.training_status();
      const no = refusal(r, refused);
      if (no) return { ok: false, text: no };
      wasOn = r.on === true;
      return { ok: true };
    },
    lines: () => [
      t('training-reload.l1'),
      t('training-reload.l2'),
      ...(wasOn ? [] : [t('training-reload.l3')]),
    ],
    question: t('training-reload.ask'),
    refused,
    act: async () => {
      // Training moving after the question is refused before any act, by the Confirmer (B1).
      const r = await api.training({ reload: true });
      if (!r.ok) {
        if (r.delivery === 'unknown') {
          after();
          return { text: t('training-reload.unknown', { err: err(r) }), error: true };
        }
        // A reload that fails drops the practice station: say where training stands now.
        const after2 = await api.training_status();
        after();
        const where = after2.ok ? t(after2.on === true ? 'training-reload.where-on' : 'training-reload.where-off') : '';
        return { text: t('training-reload.failed', { refused, why: served(r) ? err(r) : notServed(), where }), error: true };
      }
      after();
      return { text: t('training-reload.done', { n: String(r.samples ?? 0), on: wasOn ? '' : t('training-reload.done-on') }) };
    },
  });
}
