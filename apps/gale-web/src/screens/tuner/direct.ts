// TUNER relays (W3): r, b, 1 and 2 act at once, with no question (calls.ts DIRECT; this is the
// only file that may make tuner_bypass, tuner_antenna and tuner_recall outside ask()). The tuner
// daemon refuses every relay command while the radio is keyed, while it reads forward power, or
// while it cannot tell, checked again before each frame (docs/ldg-tuner.md rule 2), and a relay
// change puts no RF on the antenna. Each one:
//  - reads the core's status first and refuses in training (ldg-tuner/1 cannot tell a simulated
//    tuner from the real one, so the screen changes nothing then);
//  - shows the daemon's refusal as it gives it (refused-keyed, tuner-absent);
//  - goes through confirm/store.ts inStore with the frame's keypress (W4 re-check): a key pressed
//    while the frame showed training is refused if training went off before it is sent. A flip
//    by another client in the milliseconds between that check and the relay command can still
//    reach the real tuner, until the core can refuse a request for the wrong store
//    (confirm/store.ts CORE_STORE_GAP).
// r (recall) needs the channel the transmit radio is on, which gale-web does not know: it is refused
// with the reason, as gale-term's is.

import type { Api } from '../../core/api';
import { inStore } from '../../confirm/store';
import type { Keypress } from '../../state/context';
import { txRadioLabel } from '../rxlog/rx';
import { checked, rule7, tunerNoChannel, tunerNotAvailable, tunerTraining, type Block } from './common';
import { t } from '../../sheet';

export type Say = (text: string, error?: boolean) => void;
export type Seen = (served: boolean, block: Block | null) => void;

/** Training and the link, read fresh: null to go on, or the words of the refusal. */
async function ready(api: Api, what: string): Promise<string | null> {
  const st = await api.status();
  if (!st.ok) return t('tuner.status-unreadable', { what, why: String(st.error ?? t('radio.no-reply')) });
  if (st.training === true) return t('tuner.what-why', { what, why: tunerTraining() });
  return null;
}

async function relay(api: Api, what: string, go: () => ReturnType<Api['tuner_bypass']>, say: Say, seen: Seen, done: (b: Block | null) => string = () => t('tuner.done', { what })): Promise<void> {
  const no = await ready(api, what);
  if (no) return say(no, true);
  const r = await go();
  if (r.store) return say(t('tuner.what-why', { what, why: String(r.error) }), true);
  const c = checked(r);
  seen(c.served, c.block);
  if (!c.served) return say(tunerNotAvailable(), true);
  if (!c.ok) return say(t('tuner.what-refused', { what, why: c.why }), true);
  say(done(c.block));
}

/** b: bypass. */
export function doBypass(api: Api, k: Keypress, say: Say, seen: Seen): Promise<void> {
  return relay(api, t('tuner.what.bypass'), () => inStore(api, k.training, () => api.tuner_bypass()), say, seen);
}

/**
 * 1, 2: antenna port. Under a channel (rule 7) it is the operator's override: it does not change
 * the channel's ant_rx or ant_tx, and the next channel change puts ant_rx back. The line says so.
 */
export function doAntenna(api: Api, k: Keypress, port: 1 | 2, say: Say, seen: Seen): Promise<void> {
  const what = t('tuner.what.antenna', { port });
  return relay(api, what, () => inStore(api, k.training, () => api.tuner_antenna({ port })), say, seen, (b) => {
    const ch = rule7(b).channel;
    return ch && ch.ant_rx !== null && port !== ch.ant_rx
      ? t('tuner.antenna.override', { what, rx: ch.ant_rx })
      : t('tuner.done', { what });
  });
}

/**
 * r: recall the relays held for the channel the transmit radio is on. gale-web never holds that channel's
 * value, so it recalls nothing and says why. The why names the transmit radio and its label from
 * receivers_status (station design v0.2, item 5; core ask 19) when the core gives one, and is
 * TUNER_NO_CHANNEL when it doesn't. If a channel is ever passed, the recall goes as section 5.3
 * gives it; the value is never drawn.
 */
export function noChannelWhy(label: { radio: string; label: string; state: string } | null): string {
  if (!label) return tunerNoChannel();
  return t(label.state ? 'tuner.no-channel.label.state' : 'tuner.no-channel.label', { radio: label.radio || t('tuner.transmit-radio'), label: label.label, state: label.state });
}

export async function doRecall(api: Api, k: Keypress, channel: string | null, say: Say, seen: Seen): Promise<void> {
  const what = t('tuner.what.recall');
  const no = await ready(api, what);
  if (no) return say(no, true);
  if (channel === null) return say(t('tuner.what-why', { what, why: noChannelWhy(txRadioLabel(await api.receivers_status())) }), true);
  const rr = await inStore(api, k.training, () => api.tuner_recall({ channel }));
  if (rr.store) return say(t('tuner.what-why', { what, why: String(rr.error) }), true);
  const c = checked(rr);
  seen(c.served, c.block);
  if (!c.served) return say(tunerNotAvailable(), true);
  if (!c.ok) return say(t('tuner.what-refused', { what, why: c.why }), true);
  const res = (c.reply.result ?? {}) as Record<string, unknown>;
  if (res.applied === true) {
    const src = res.source === 'tuner' ? t('tuner.recall.src.tuner') : res.source === 'memories' ? t('tuner.recall.src.memories') : '?';
    return say(t('tuner.recall.applied', { what, src, L: String(res.L ?? '?'), C: String(res.C ?? '?'), hilo: String(res.hilo ?? '?') }));
  }
  say(t('tuner.recall.nothing', { what }));
}
