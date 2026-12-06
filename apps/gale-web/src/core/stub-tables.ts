// The stub core's practice service tables (dev and tests only), read from stub-services.json:
// data, as the station's tables are, so the stub's code names no service. Each table is the
// core's services_list entry less what the stub works out, plus `practice` (its scan plans, the
// channels marked auto, its first calls, its word log and its practice channel).

import data from './stub-services.json';

export interface PracticeTx {
  age: number;
  len: number;
  channel: string;
  caller: string;
  called: string[];
  kind: 'sounding' | 'call' | 'call-partial' | 'call-end' | 'unknown';
  sinad: number;
  amd: string[];
}

export interface StubTable {
  service: string;
  display_name: string;
  can_turn_on: boolean;
  transmit: boolean;
  listen_only_without_call: boolean;
  identity: boolean;
  station_id: boolean;
  id: Record<string, unknown> | null;
  formats: string[];
  encryption: boolean;
  acks: string;
  automatic_modes: string[];
  waveforms: string[];
  trim: string | null;
  park_channel: string | null;
  reference_old_s: number;
  names_private: boolean;
  practice: {
    plans: Record<string, string[][]>;
    auto: string[];
    /** The calls its identity file starts with; null: it keys with the station's own address. */
    calls: string[] | null;
    /** `station`: its words are in the station's own log; `own`: it keeps a log of its own. */
    log: 'station' | 'own';
    /** The channel the station controller chooses for a send of it (a label). */
    channel: string;
    /** The practice traffic's originator words before the call (the FM and MSGID lines). */
    originator?: string;
    words?: PracticeTx[];
  };
}

/** Every practice table, in the order the core lists them. */
export const TABLES: readonly StubTable[] = (data as unknown as { services: StubTable[] }).services;

/** A table by name, or undefined (no table: refused, never a default). */
export function tableOf(service: string): StubTable | undefined {
  return TABLES.find((t) => t.service === service);
}

/** The service whose plans hold a channel label, or ''. */
export function serviceOfChannel(label: string): string {
  return TABLES.find((t) => Object.values(t.practice.plans).some((p) => p.some((w) => w.includes(label))))?.service ?? '';
}

/** The service whose plans hold a plan name, or undefined. */
export function tableOfPlan(name: string): StubTable | undefined {
  return TABLES.find((t) => name in t.practice.plans);
}

/** The first table with each property: what a test or a practice path asks for by rule, never by name. */
export const firstTable = (p: (t: StubTable) => boolean): StubTable => {
  const t = TABLES.find(p);
  if (!t) throw new Error('stub-services.json has no table for this rule');
  return t;
};
/** The practice table whose traffic is in the station's own word log (the station's first service). */
export const STATION_LOG = firstTable((t) => t.practice.log === 'station');
/** The practice table with an identity file of its own (calls, LISTEN ONLY). */
export const WITH_CALLS = firstTable((t) => t.identity);
