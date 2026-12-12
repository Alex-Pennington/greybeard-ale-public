// RADIO's audio levels (issues #122 and #123): the sound card that carries each radio's audio, from
// the core's audio_status, and the one change the screen makes, audio_set (calls.ts DIRECT): ]
// raises the picked level by 5 and [ lowers it. A level moves the sound card's mixer only: it
// transmits nothing, queues nothing and deletes nothing, the station controller refuses it while the
// radio is keyed, the other key puts it back, and the controller keeps it across a restart. This is
// the only file allowed to make audio_set outside ask(), and calls.guard.ts checks it.
//
// The store: it goes through confirm/store.ts inStore with the frame's keypress, as direct.ts's
// orders do. In training the core refuses it and says why.

import type { Api } from '../../core/api';
import type { CoreReply } from '../../core/types';
import type { AudioLevel, AudioRadio } from '../../core/core-api.gen';
import { inStore } from '../../confirm/store';
import type { Keypress } from '../../state/context';
import { hidePaths } from '../../core/paths';
import { t } from '../../sheet';
import { noReply } from './common';
import type { Say } from './direct';

export const AUDIO_STEP = 5;

export type Direction = 'capture' | 'playback';

/** One level a radio's card shows: what ] and [ move. */
export interface PickLevel {
  radio: string;
  direction: Direction;
  level: AudioLevel;
}

/** The radios of an audio_status reply; none when the core has no such call or the reply is not one. */
export function audioRadios(r: CoreReply | null): AudioRadio[] {
  const rows = r?.ok ? (r as { radios?: unknown }).radios : undefined;
  return Array.isArray(rows) ? (rows as AudioRadio[]) : [];
}

/** Every level the radios show, in the core's order: capture before playback. */
export function pickLevels(rows: AudioRadio[]): PickLevel[] {
  const out: PickLevel[] = [];
  for (const r of rows) {
    if (r.capture) out.push({ radio: r.radio, direction: 'capture', level: r.capture });
    if (r.playback) out.push({ radio: r.radio, direction: 'playback', level: r.playback });
  }
  return out;
}

export const clampPercent = (n: number): number => Math.max(0, Math.min(100, Math.round(n)));

/** ] and [: move the picked level by AUDIO_STEP, and say what the card read back. */
export async function doAudio(api: Api, k: Keypress, pick: PickLevel, by: number, say: Say, after: () => void): Promise<void> {
  const percent = clampPercent(pick.level.percent + by);
  const r = await inStore(api, k.training, () => api.audio_set({ radio: pick.radio, direction: pick.direction, percent, control: pick.level.control }));
  after();
  if (r.ok) {
    say(t('radio.audio.done', { radio: pick.radio.toUpperCase(), dir: t(`radio.audio.dir.${pick.direction}`), percent: String(r.percent ?? percent) }), false);
  } else {
    say(t('radio.audio.refused', { why: hidePaths(r.error ?? noReply()) }), true);
  }
}
