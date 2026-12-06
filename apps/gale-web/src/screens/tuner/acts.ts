// TUNER acts that ask (W3; docs/ldg-tuner.md section 3; gale-term tuner_store_start,
// tuner_tune_start and tuner_tune_now as built). Each is one question, answered only by a
// keyboard y (confirm/protected.ts).
//  - s (askStore): the tuner writes its relays into its memory for the channel it is on, over
//    what it held there. Nothing goes on the air. An asked change; no gate.
//  - t (askTune): a tune puts RF on the antenna: it is a transmit (rule 3). tuner_tune is TRAFFIC
//    (calls.ts), so the ask says gate: 'traffic': the pinned route, never in training, the route
//    asked again after the y. Its check reads the tuner's block fresh and refuses while the TX
//    gate is shut (refused-tx-locked: transmit is pinned to gale-tx/WAV) or the tuner is absent;
//    the act reads it again after the y, then sends confirm "Y", the operator's y, and nothing
//    else ever does.
// Training refuses both (ldg-tuner/1 cannot tell a simulated tuner from the real one): the tune
// by its gate, the store by its check.

import type { Api } from '../../core/api';
import type { ConfirmSpec } from '../../confirm/controller';
import { checked, rule7, tuneBlocked, tunerNotAvailable, tunerTraining, type Block } from './common';
import { t } from '../../sheet';

export type Ask = (spec: ConfirmSpec) => void;
export type Seen = (served: boolean, block: Block | null) => void;

/** s: store the relays as they are into the tuner's memory for its channel. */
export function askStore(ask: Ask, api: Api, seen: Seen): void {
  // The channel's ant_tx, from the check's fresh block (rule 7): memories are per port, and a
  // store goes on ant_tx only. The core may have named a channel since the screen was drawn.
  let antTx: number | null = null;
  ask({
    title: t('tuner.store.title'),
    check: async () => {
      const st = await api.status();
      if (!st.ok) return { ok: false, text: t('tuner.store.status-unreadable', { why: String(st.error ?? t('radio.no-reply')) }) };
      if (st.training === true) return { ok: false, text: t('tuner.store.training', { why: tunerTraining() }) };
      const c = checked(await api.tuner_status());
      seen(c.served, c.block);
      if (!c.served) return { ok: false, text: tunerNotAvailable() };
      if (!c.ok) return { ok: false, text: t('tuner.store.not-stored', { why: c.why }) };
      if (c.block?.present !== true) return { ok: false, text: t('tuner.store.absent', { why: String(c.block?.port_error || c.block?.port || t('tuner.blocked.absent.default')) }) };
      antTx = rule7(c.block).channel?.ant_tx ?? null;
      return { ok: true };
    },
    lines: () => [
      t('tuner.store.line1'),
      t('tuner.store.line2'),
      t('tuner.store.line3'),
      ...(antTx === null ? [] : [t('tuner.store.line4', { tx: antTx })]),
    ],
    question: t('tuner.store.question'),
    refused: t('tuner.store.refused'),
    act: async () => {
      const c = checked(await api.tuner_store());
      seen(c.served, c.block);
      if (!c.served) return { text: tunerNotAvailable(), error: true };
      return c.ok ? { text: t('tuner.store.done') } : { text: t('tuner.store.refused-why', { why: c.why }), error: true };
    },
  });
}

/** t: a memory or full tune. A transmit: protected, refused while TX is locked and in training. */
export function askTune(ask: Ask, api: Api, kind: 'memory' | 'full', seen: Seen): void {
  ask({
    title: t(kind === 'memory' ? 'tuner.tune.title.memory' : 'tuner.tune.title.full'),
    gate: 'traffic',
    // No traffic item: refused only when no service the station works may key.
    service: 'none',
    check: async () => {
      // Training first, in its own words (the gate refuses it too, before the question and after the y).
      const st = await api.status();
      if (st.ok && st.training === true) return { ok: false, text: t('tuner.tune.training', { why: tunerTraining() }) };
      const c = checked(await api.tuner_status());
      seen(c.served, c.block);
      if (!c.served) return { ok: false, text: tunerNotAvailable() };
      if (!c.ok) return { ok: false, text: t('tuner.tune.refused-why', { why: c.why }) };
      const no = tuneBlocked(c.block);
      return no ? { ok: false, text: t('tuner.tune.refused-why', { why: no }) } : { ok: true };
    },
    lines: (modem) => [
      t('tuner.tune.line1', { kind: t(kind === 'memory' ? 'tuner.kind.memory' : 'tuner.kind.full') }),
      t('tuner.tune.line2'),
      t('tuner.tune.line3'),
      t('tuner.tune.line4', { modem: String(modem) }),
    ],
    question: t('tuner.tune.question', { kind: t(kind === 'memory' ? 'tuner.kind.memory' : 'tuner.kind.full') }),
    refused: t('tuner.tune.refused'),
    act: async () => {
      // After the y (the Confirmer has asked the route and training again): the TX gate again.
      const g = checked(await api.tuner_status());
      seen(g.served, g.block);
      if (!g.served) return { text: tunerNotAvailable(), error: true };
      const no = g.ok ? tuneBlocked(g.block) : g.why;
      if (no) return { text: t('tuner.tune.refused-why', { why: no }), error: true };
      const c = checked(await api.tuner_tune({ kind, confirm: 'Y' }));
      seen(c.served, c.block);
      if (!c.served) return { text: tunerNotAvailable(), error: true };
      const kindWord = t(kind === 'memory' ? 'tuner.kind.memory' : 'tuner.kind.full');
      if (c.reply.delivery === 'unknown') return { text: t('tuner.tune.unknown', { why: c.why }), error: true };
      return c.ok ? { text: t('tuner.tune.ok', { kind: kindWord }) } : { text: t('tuner.tune.kind-refused', { kind: kindWord, why: c.why }), error: true };
    },
  });
}
