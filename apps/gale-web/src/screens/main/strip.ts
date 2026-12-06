// MAIN's receiver strip (Application layer): one line per receiving radio in the controller's radio
// table (receivers_status `receivers[]`, keyed by `radio`), the newest receive-log line the core says
// is that radio's (`radio` on the line). No radio and no stream is named here: the names come from
// the core's rows and from the lines' own words. A radio whose rx_log has no stream says "no decoder writes receive lines for
// this receiver" (the receive log carries what the decoders wrote and only that: the scanner's
// lines come with the verdict hook's events on, GALE_RX_EVENTS=1).

import { useCallback, useEffect, useRef, useState } from 'react';
import type { CoreReply } from '../../core/types';
import type { Api } from '../../core/api';
import { RX_BACKOFF_MS } from '../rxlog/poll';
import { rxRows, safeText, streamHead, unknownCmd, type RxRow } from '../rxlog/rx';
import { t } from '../../sheet';

type O = Record<string, unknown>;
const obj = (v: unknown): O | null => (v && typeof v === 'object' && !Array.isArray(v) ? (v as O) : null);

/** What a receiver's line says when its rx_log has no stream: no decoder writes for it. */
export const noDecoder = (): string => t('main-rx-none.no-decoder');
export const STRIP_LOG_LIMIT = 100;

export interface StripSlot {
  /** The row's key and test id: the radio's name as the controller gives it, else the stream head. */
  key: string;
  /** What the line is headed with: the name, upper case. */
  label: string;
  /** The radio it is for, by its name in the controller's radio table; null for a head no radio took. */
  radio: string | null;
  /** The stream heads of the decoders that write for it (the core's `streams`, or the head a line shows). */
  heads: string[];
}

/** The radios that receive, in the controller's order: receivers_status `receivers[]` keyed by `radio`, else `radios[]` that receive. */
export function radioNames(status: CoreReply | null): string[] {
  if (!status?.ok) return [];
  const named = (v: unknown, key: string): string[] => (Array.isArray(v)
    ? v.map((x) => obj(x)?.[key]).filter((n): n is string => typeof n === 'string' && n !== '').map(safeText) : []);
  const rcv = named(status.receivers, 'radio');
  if (rcv.length) return rcv;
  return Array.isArray(status.radios)
    ? status.radios.map(obj).filter((o): o is O => o !== null && typeof o.radio === 'string' && o.radio !== '' && o.receive !== false && !(Array.isArray(o.roles) && !o.roles.includes('receive'))).map((o) => safeText(o.radio))
    : [];
}

/** The stream heads receivers[] says each radio's recordings carry (`streams`; an older core's `receiver` and `radio`). */
function declaredHeads(status: CoreReply | null): Map<string, string[]> {
  const out = new Map<string, string[]>();
  if (!status?.ok || !Array.isArray(status.receivers)) return out;
  for (const o of status.receivers.map(obj)) {
    if (!o) continue;
    const radio = typeof o.radio === 'string' ? safeText(o.radio) : '';
    if (!radio) continue;
    const heads = Array.isArray(o.streams) ? o.streams.filter((x): x is string => typeof x === 'string' && x !== '').map(safeText)
      : typeof o.receiver === 'string' && o.receiver !== radio ? [safeText(o.receiver)] : [];
    out.set(radio, [...(out.get(radio) ?? []), ...heads.filter((h) => !(out.get(radio) ?? []).includes(h))]);
  }
  return out;
}

/** Whether a line is the slot's: the core's `radio` on it, else (a line the core could not place) its stream head. */
export function slotHas(slot: Pick<StripSlot, 'radio' | 'heads'>, l: Pick<RxRow, 'radio' | 'stream'>): boolean {
  if (l.radio) return slot.radio === l.radio;
  return slot.heads.includes(streamHead(l.stream));
}

/**
 * One slot per receiving radio, keyed by the radio's name, then one per radio or stream head the log
 * shows that no radio took. A radio's lines are those the core says are its own (`radio`); a line the
 * core left unplaced goes to the radio whose `streams` carry its head, else to the radio whose name is
 * the head or a prefix of it or extends it (a head that is the radio's name with a letter more).
 */
export function stripSlots(status: CoreReply | null, lines: RxRow[]): StripSlot[] {
  const names = radioNames(status);
  const decl = declaredHeads(status);
  const unplaced = [...new Set(lines.filter((l) => !l.radio).map((l) => streamHead(l.stream)))];
  const taken = new Set<string>();
  const slots: StripSlot[] = names.map((n) => {
    const lower = n.toLowerCase();
    const said = decl.get(n) ?? [];
    const guessed = said.length ? [] : unplaced.filter((h) => !taken.has(h) && (h.toLowerCase() === lower || lower.startsWith(h.toLowerCase()) || h.toLowerCase().startsWith(lower))).slice(0, 1);
    const heads = [...said, ...guessed];
    heads.forEach((h) => taken.add(h));
    return { key: n, label: n.toUpperCase(), radio: n, heads };
  });
  // A radio or head the log shows (not one only declared) that no slot took still gets its line.
  for (const l of lines) {
    if (slots.some((sl) => slotHas(sl, l))) continue;
    const key = safeText(l.radio || streamHead(l.stream));
    slots.push({ key, label: key.toUpperCase(), radio: l.radio ? safeText(l.radio) : null, heads: l.radio ? [] : [streamHead(l.stream)] });
  }
  return slots;
}

export interface StripState {
  status: CoreReply | null;
  /** The whole-log read (newest lines of every stream), the last good one. */
  log: CoreReply | null;
  /** The newest line of a slot the whole read did not reach (keyed by the slot's key): one read each. */
  extra: Record<string, CoreReply>;
  /** The newest answer, good or not (an "unknown cmd" or a failed read says why). */
  last: CoreReply | null;
}

/**
 * Reads receivers_status and the receive log every `everyMs`, and a head's own newest line when
 * the whole read did not reach it. A core without rx_log is asked again every RX_BACKOFF_MS.
 */
export function useReceiverStrip(api: Api, everyMs: number, link: unknown): StripState {
  const [st, setSt] = useState<StripState>({ status: null, log: null, extra: {}, last: null });
  const busy = useRef(false);
  const load = useCallback(async (): Promise<CoreReply | null> => {
    if (busy.current) return null;
    busy.current = true;
    try {
      const [status, log] = await Promise.all([api.receivers_status(), api.rx_log({ limit: STRIP_LOG_LIMIT })]);
      const extra: Record<string, CoreReply> = {};
      if (log.ok && log.available !== false) {
        const lines = rxRows(log);
        for (const s of stripSlots(status, lines)) {
          const stream = s.radio ?? s.heads[0];
          // A radio the whole read did not reach: its own read, filtered by the radio (the core's rx_log stream filter takes a radio's name).
          if (stream && !lines.some((l) => slotHas(s, l))) extra[s.key] = await api.rx_log({ stream, limit: 1 });
        }
      }
      setSt((p) => ({ status: status.ok ? status : p.status ?? status, log: log.ok ? log : p.log, extra: log.ok ? extra : p.extra, last: log }));
      return log;
    } finally {
      busy.current = false;
    }
  }, [api]);
  useEffect(() => {
    let live = true;
    let t: ReturnType<typeof setTimeout> | null = null;
    const tick = async () => {
      const r = await load();
      if (live) t = setTimeout(() => void tick(), unknownCmd(r) ? RX_BACKOFF_MS : everyMs);
    };
    void tick();
    return () => {
      live = false;
      if (t) clearTimeout(t);
    };
  }, [load, everyMs, link]);
  return st;
}

/** The newest line for a slot: from the whole read and its own read, whichever is newer. */
export function newestOfSlot(st: StripState, slot: StripSlot, newest: (rows: RxRow[]) => RxRow[]): RxRow | null {
  const own = (r: CoreReply | null | undefined) => (r?.ok ? rxRows(r).filter((l) => slotHas(slot, l)) : []);
  return newest([...own(st.log), ...own(st.extra[slot.key])])[0] ?? null;
}
