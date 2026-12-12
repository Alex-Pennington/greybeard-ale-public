// The stub core's audio setup (dev and tests only), in the shapes the core answers (docs/api.md
// "audio_status, audio_set"; greybeard-ale issues #122 and #123): one radio on a USB codec with a
// capture and a playback level, and the RSP2 with no sound card. The controller keeps a set level;
// the stub keeps it for the run. Card names are invented practice ones.

import type { CoreReply, CoreRequest } from './types';

interface Level { control: string; percent: number }

export class StubAudio {
  /** false: the core has no station controller (the core's own refusal). */
  controller = true;
  /** The radio is keyed: the controller refuses a set. */
  keyed = false;
  /** The ft897d row's levels: what the card holds. */
  levels: Record<'capture' | 'playback', Level> = { capture: { control: 'Mic', percent: 47 }, playback: { control: 'Speaker', percent: 49 } };
  /** The percent the controller keeps for a direction (null: none kept). */
  held: Record<'capture' | 'playback', number | null> = { capture: null, playback: null };
  sets: Array<{ direction: string; percent: number }> = [];

  private level(d: 'capture' | 'playback') {
    const l = this.levels[d];
    return { control: l.control, percent: l.percent, muted: false, balanced: true, controls: [l.control], held: this.held[d] };
  }

  handle(req: CoreRequest): CoreReply | undefined {
    if (req.cmd !== 'audio_status' && req.cmd !== 'audio_set') return undefined;
    if (!this.controller) return { ok: false, error: 'no station controller is set up for this station (controller-socket): no audio setup to read or set' };
    if (req.cmd === 'audio_status') {
      return {
        ok: true,
        radios: [
          { radio: 'ft897d', kind: 'card', where: 'local', card: 'CODEC', source: 'audio-card', stream: null, ok: true, why: '', differs: false, capture: this.level('capture'), playback: this.level('playback') },
          { radio: 'rsp2', kind: 'none', where: null, card: null, source: null, stream: null, ok: true, why: 'driven by ale-scan: it hands its samples to its own driver, not to a sound card', differs: false, capture: null, playback: null },
        ],
      };
    }
    const dir = String(req.direction ?? '');
    const pct = Number(req.percent);
    if (req.radio !== 'ft897d') return { ok: false, error: req.radio === 'rsp2' ? 'driven by ale-scan: it hands its samples to its own driver, not to a sound card' : 'radio: the radio\'s name (audio_status radios)' };
    if (dir !== 'capture' && dir !== 'playback') return { ok: false, error: 'direction: capture (the receive level) or playback (the transmit drive)' };
    if (!/^\d{1,3}$/.test(String(req.percent ?? '')) || pct > 100) return { ok: false, error: 'percent: a whole number from 0 to 100' };
    if (this.keyed) return { ok: false, error: 'the radio is keyed: its audio levels are not changed during a transmission' };
    this.levels[dir].percent = pct;
    this.held[dir] = pct;
    this.sets.push({ direction: dir, percent: pct });
    return { ok: true, radio: 'ft897d', direction: dir, control: this.levels[dir].control, percent: pct, card: 'CODEC' };
  }
}
