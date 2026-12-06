// Training mode (W4; docs/guide.md, Training mode; docs/api.md, Training). While training is
// on, the core's practice station answers every call but the two training calls, and each of
// those replies carries "training": true (api_server.cpp mark_training). training and
// training_status are always answered by the real station and say `on` instead. So every reply
// tells which store answered it, and the frame follows the latest word: the banner, and the
// screens reading again from the store now in use, change on the reply that shows the flip,
// not a status poll later. The core 80f5721 also puts `store_mode` on every reply, read first.

import type { CoreReply, CoreRequest, LinkState, Transport } from './types';

/**
 * Which store answered this reply: true the practice station, false the real one, null when
 * the reply can't tell (the client made it: not sent, or no reply came; or a training call the
 * core refused, which may have left training either way).
 */
export function trainingOf(cmd: string, r: CoreReply): boolean | null {
  if (r.delivery) return null;
  if (cmd === 'training' || cmd === 'training_status') return r.ok && typeof r.on === 'boolean' ? r.on : null;
  // In setup mode there is no practice station; the core's setup replies carry no flag.
  if (r.setup_needed === true) return false;
  // 80f5721: every reply names the store that answered it, a store_mismatch refusal included
  // (which carries no "training" flag). An older core says only "training": true.
  if (r.store_mode === 'training') return true;
  if (r.store_mode === 'real') return false;
  return r.training === true;
}

/**
 * A transport that reports the store each reply came from. `seen` is called with every reply's
 * word (trainingOf), in the order the replies arrive; the frame keeps the last one.
 */
export class TrainingWatch implements Transport {
  constructor(private readonly inner: Transport, private readonly seen: (on: boolean) => void) {}

  get state(): LinkState {
    return this.inner.state;
  }

  onState(listener: (s: LinkState) => void): () => void {
    return this.inner.onState(listener);
  }

  async request(req: CoreRequest, timeoutMs?: number): Promise<CoreReply> {
    const r = await this.inner.request(req, timeoutMs);
    const on = trainingOf(req.cmd, r);
    if (on !== null) this.seen(on);
    return r;
  }

  close(): void {
    this.inner.close();
  }
}
