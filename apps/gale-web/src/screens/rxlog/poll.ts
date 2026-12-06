// Polling for the receive side's calls (rx_log, receivers_status; core asks 18 and 19). Like
// radio/common.ts usePolled, but a core without the call ("unknown cmd") is asked again only every
// RX_BACKOFF_MS, not every few seconds; the normal rate comes back with the first reply that is
// not "unknown cmd". One read in flight at a time; the last good reply stays while a read fails.

import { useCallback, useEffect, useRef, useState } from 'react';
import type { CoreReply } from '../../core/types';
import { unknownCmd } from './rx';

/** How often a call the core doesn't have is asked again. */
export const RX_BACKOFF_MS = 60_000;

/** The wait before the next read: RX_BACKOFF_MS after "unknown cmd", else `everyMs`. */
export function nextWait(r: CoreReply | null, everyMs: number): number {
  return unknownCmd(r) ? RX_BACKOFF_MS : everyMs;
}

export function useBackoffPolled(read: () => Promise<CoreReply | null>, everyMs: number, key: unknown = null) {
  const [reply, setReply] = useState<CoreReply | null>(null);
  const [last, setLast] = useState<CoreReply | null>(null);
  const inFlight = useRef(false);
  const live = useRef(true);
  const load = useCallback(async () => {
    if (inFlight.current) return null;
    inFlight.current = true;
    try {
      const r = await read();
      if (live.current) {
        setReply(r);
        if (r?.ok) setLast(r);
      }
      return r;
    } finally {
      inFlight.current = false;
    }
  }, [read]);
  useEffect(() => {
    live.current = true;
    // One timer chain per live effect, even if a read finishes after cleanup.
    let active = true;
    let t: ReturnType<typeof setTimeout> | null = null;
    const tick = async () => {
      const r = await load();
      if (active) t = setTimeout(() => void tick(), nextWait(r, everyMs));
    };
    void tick();
    return () => {
      active = false;
      live.current = false;
      if (t) clearTimeout(t);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [load, everyMs, key]);
  return { reply, last, load };
}
