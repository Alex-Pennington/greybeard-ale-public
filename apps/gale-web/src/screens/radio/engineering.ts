// Engineering and dev readouts (station design v1.9, TRANSMIT / LIVE KEYING: "Engineering/dev
// readouts (RSP2 TX monitor etc.) stay off in the operator view unless turned on").
//
// The switch is the settings row `engineering-readouts` (settings_list; the core's key, matched
// with - or _; core/stub-optable.ts). Off unless the row says on: a core without settings_list,
// a row not there yet, or a value that is not on all keep the readouts hidden. Read every 10 s, and
// every 60 s while the core has no settings_list (rxlog/poll.ts).
//
// What is gated today: RADIO's Decoder and Visits rows, and HEALTH's engine counters and the
// scanner log's decoder-link line. gale-web draws no RSP2 TX monitor yet; any such readout goes
// behind useEngineering() too.

import { useCallback } from 'react';
import { useFrame } from '../../state/context';
import type { CoreReply } from '../../core/types';
import { useBackoffPolled } from '../rxlog/poll';
import { settingValue } from '../../core/scanner';
import { stationServices, type StationServices } from '../../core/services';

export const ENGINEERING_KEY = 'engineering_readouts';
export const ENGINEERING_POLL_MS = 10_000;
const ON = new Set(['on', 'y', 'yes', 'true', '1']);

/** The setting from a settings_list reply: true only when its row is there and says on. */
export function engineeringOn(r: CoreReply | null): boolean {
  const v = settingValue(r, ENGINEERING_KEY);
  return v !== undefined && ON.has(v.trim().toLowerCase());
}

/** The settings rows, read every 10 s (every 60 s while the core has no settings_list). */
export function useSettingsRows(): CoreReply | null {
  const { api, state } = useFrame();
  const read = useCallback(() => api.settings_list(), [api]);
  const p = useBackoffPolled(read, ENGINEERING_POLL_MS, state.link);
  return p.reply?.ok ? p.reply : p.last;
}

export function useEngineering(): boolean {
  return engineeringOn(useSettingsRows());
}

/**
 * The services this station works, as the frame last read them (services_list; core/services.ts
 * stationServices). No setting says which service transmits: a send carries its own.
 */
export function useStationServices(): StationServices {
  const { state } = useFrame();
  return stationServices(state.radio.services);
}
