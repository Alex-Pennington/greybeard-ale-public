// The core's line API, carried one JSON object per WebSocket text frame (spec section 5).

export type CoreValue = string | number | boolean | null | undefined;

export interface CoreRequest {
  cmd: string;
  [field: string]: unknown;
}

export interface CoreReply {
  ok: boolean;
  error?: string;
  /** Set on every reply while training mode is on (gale-term-calls.md, "How to call"). */
  training?: boolean;
  /**
   * The store that answered (appliance-core 80f5721 docs/api.md, top): "real", or "training"
   * when the practice station answered. Every reply the core makes carries it.
   */
  store_mode?: 'real' | 'training';
  /**
   * The request said which store it was meant for (`expect_store`) and the other one is in
   * force: the core did nothing (80f5721 api_server.cpp ApiServer::handle).
   */
  store_mismatch?: boolean;
  /**
   * Set by the client, never by the core, when ok is false for want of a reply:
   * 'not-sent' when the request never left (not connected); 'unknown' when it went out and
   * no reply came (timeout, link lost), so the core may have acted on it.
   */
  delivery?: 'unknown' | 'not-sent';
  [field: string]: unknown;
}

/** up: replies are flowing. connecting: first try or a reconnect. down: CORE DOWN. */
export type LinkState = 'connecting' | 'up' | 'down';

/** Anything that can answer a core request: the WebSocket client or the stub core. */
export interface Transport {
  request(req: CoreRequest, timeoutMs?: number): Promise<CoreReply>;
  /** The core's read-only UPS endpoint, absent on transports without station hardware. */
  powerStatus?(): Promise<Power | undefined>;
  readonly state: LinkState;
  onState(listener: (s: LinkState) => void): () => void;
  close(): void;
}

export interface CapSource {
  source: string;
  active: boolean;
  per_hour: number;
  used: number;
  room: number;
  resets_at: number;
}

export interface Cap {
  per_hour: number;
  used: number;
  /** -1: no cap. */
  room: number;
  resets_at: number;
  sources?: CapSource[];
}

export interface LinkStation {
  station: string;
  state: string;
}

/** A scheduled net's sitting (docs/api.md, Net schedules): `status.next_net`. */
export interface NextNet {
  name?: string;
  /** upcoming, due (started and not opened) or open. */
  state?: string;
  start?: number;
  end?: number;
  /** The open net's id, when it is open. */
  net?: string;
}

export interface Power {
  state: string;
  charge_pct?: number | null;
  minutes_left?: number | null;
  shutdown_in_s?: number;
}

export interface Status extends CoreReply {
  station?: string;
  modem?: string;
  queued?: number;
  /** Bursts written to the outbox and not yet keyed by gale-key (appliance-core 18d33ed). */
  written?: number;
  sending?: string;
  sent?: number;
  delivered?: number;
  acked?: number;
  received?: number;
  failed?: number;
  /** Went out, no frame ACK (the link's state); a receipted one is still counted here. */
  unacked?: number;
  /** Traffic out whose QSL receipt came back (core branch fix/s3-core-receipt-back). */
  receipted?: number;
  /** The unacked ones with no receipt: the count the operator acts on (R sends them again). */
  unacked_not_receipted?: number;
  held?: number;
  /** Modem decodes in the inbox, flagged UNVERIFIED (80f5721, Modem decodes). */
  unverified?: number;
  emcon?: boolean;
  cap?: Cap;
  keying?: { key_cap?: Cap; [key: string]: unknown };
  /** The open net's id, with the station book on; empty or absent when none is open. */
  net?: string;
  /** The scheduled net that matters now, or null (docs/api.md, status). */
  next_net?: NextNet | null;
  /**
   * greybeard-ale's link state, read from the scanner's control socket. `scanner`, `plan`,
   * `clock` and `hold_window` are the scanner's own words; no channel list is carried.
   */
  link?: {
    gate?: boolean;
    stations?: LinkStation[];
    reachable?: boolean;
    scanner?: string;
    plan?: string;
    clock?: string;
    clock_note?: string;
    hold_window?: number;
    /** false: no scanner is fitted to this station; `why` says so (core 23c80d4). Not a fault. */
    fitted?: boolean;
    why?: string;
  };
  /** Whether the station has a clock source (core 23c80d4): `fitted` false, with `why`, is the station as built. */
  clock?: { fitted?: boolean; why?: string };
  /**
   * The tuner's status block (docs/ldg-tuner.md 5.4), carried by a core that forwards the tuner
   * calls, and absent when the tuner's socket is not there (W3). `state` is W0's placeholder.
   */
  tuner?: { state?: string; present?: boolean; keyed?: boolean; tx_locked?: boolean; [k: string]: unknown };
  setup_needed?: boolean;
}
