// The frame on every screen (spec section 2), top to bottom: title bar; key-map rail and the
// screen; action bar; help line; status strip; F-key bar. Nothing covers them.

import { useCallback, useEffect, useState } from 'react';
import { useFrame, type Action } from '../state/context';
import { fkeyBar, inLayer, screenDef } from '../screens';
import { trainingOn } from '../state/frame';
import type { Cap, NextNet } from '../core/types';
import css from './frame.module.css';
import { radioState, stateWordText, stripParts, type StateWord } from './radio-state';
import { keyingOf, coreText } from '../core/scanner';
import { serviceStrip, stationServices } from '../core/services';
import { keyingFit, notFitted, scannerFit, tunerFit } from './fit';
import type { CoreReply } from '../core/types';
import { fmt, layoutOf, t, textIdOf, tt } from '../sheet';
import { aleView } from '../core/ale';
import { useBackoffPolled } from '../screens/rxlog/poll';

const STATE_CLASS: Record<StateWord, string> = {
  Incoming: css.stIncoming, Hold: css.stHold, Scanning: css.stScanning, 'No data': css.stBad, 'No radio': css.stBad, Idle: css.stIdle,
};

export function utcClock(d: Date): string {
  const p = (n: number) => String(n).padStart(2, '0');
  return fmt('clock', { hh: p(d.getUTCHours()), mm: p(d.getUTCMinutes()), ss: p(d.getUTCSeconds()) });
}

/** The same instant to the minute, as the strip and the net lines say it: 21:00Z. */
export function utcHm(d: Date): string {
  const p = (n: number) => String(n).padStart(2, '0');
  return fmt('clock-hm', { hh: p(d.getUTCHours()), mm: p(d.getUTCMinutes()) });
}

/** Hover and focus put an item's help on the help line (spec sections 2 and 3). */
function useHelp(help: string) {
  const { dispatch } = useFrame();
  return {
    onMouseEnter: () => dispatch({ type: 'hover', help }),
    onMouseLeave: () => dispatch({ type: 'hover', help: null }),
  };
}

/** A screen's label without its code in parentheses: "Received (INBOX)" is "Received". */
export const plainName = (label: string): string => label.replace(/\s*\(.*\)$/, '');

export function TitleBar() {
  const { state } = useFrame();
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(t);
  }, []);
  const { dispatch, questionOpen } = useFrame();
  const def = screenDef(state.screen);
  const station = state.status?.station;
  // gale-term's header (gale_term.py:1597-1612): the state word, then the keys that reach help.
  const rs = radioState(state.radio.scanner, state.radio.health);
  const stateHelp = t('state-word.help', { word: rs.word ? stateWordText(rs.word) : t('state-word.unread'), why: rs.why });
  const stateHover = useHelp(stateHelp);
  const keysHover = useHelp(t('head-keys.help'));
  return (
    <header className={css.title} data-testid="title-bar">
      {layoutOf('title-bar').map((n) => (n === 'screen-id' ? <span key={n} className={layoutOf('title-bar').includes('screen-name') ? css.screenIdQuiet : css.screenId} data-testid="screen-id">{def.id}</span>
        // screen-name: the plain name, the label without its code in parentheses, drawn bright and bold (PLAN.md, Task 5.8, choice A).
        : n === 'screen-name' ? <span key={n} data-testid="screen-label" className={css.screenNameLead}>{plainName(def.label)}</span>
          : <span key={n} data-testid="screen-label" className={css.screenLabel}>{def.label}</span>))}
      <span className={css.layerBadge} data-testid="layer" {...tt(state.layer === 'operate' ? 'layer.operate' : 'layer.station')} />
      <span className={css.spacer} />
      {!state.setup && rs.word && (
        <button type="button" className={`${css.stateWord} ${STATE_CLASS[rs.word]}`} data-testid="state-word" data-state={rs.word} title={rs.why}
          disabled={questionOpen} onClick={() => dispatch({ type: 'open', screen: 'DETAILS' })} {...stateHover} {...tt('state-word', { word: stateWordText(rs.word).toUpperCase() })} />
      )}
      {!state.setup && (
        <button type="button" className={css.headKey} data-testid="head-keys" disabled={questionOpen}
          onClick={() => dispatch({ type: 'keys', keysFor: { screen: state.screen === 'HELP' ? (state.keysFor?.screen ?? 'MAIN') : state.screen, actions: state.screen === 'HELP' ? (state.keysFor?.actions ?? []) : [] } })} {...keysHover} {...tt('head-keys')} />
      )}
      {trainingOn(state) && <span className={css.training} data-testid="training" {...tt('training')} />}
      <span className={css.station} data-testid="station" data-text-id={station ? 'core' : 'station.none'}>{station ?? t('station.none')}</span>
      <span className={css.clock} data-testid="clock">{utcClock(now)}</span>
    </header>
  );
}

function RailEntry({ id }: { id: string }) {
  const { state, dispatch, questionOpen } = useFrame();
  const s = screenDef(id);
  const hover = useHelp(s.help);
  const current = state.screen === id;
  return (
    <li>
      <button
        type="button"
        className={current ? `${css.railItem} ${css.current}` : css.railItem}
        aria-current={current ? 'page' : undefined}
        aria-disabled={questionOpen || undefined}
        tabIndex={questionOpen ? -1 : undefined}
        data-testid={`rail-${id}`}
        onClick={() => (id === 'MAIN' ? dispatch({ type: 'main' }) : dispatch({ type: 'open', screen: id }))}
        {...hover}
      >
        <span data-testid="rail-entry-key" className={css.railKey}>{s.key ?? s.fkey ?? ''}</span>
        <span data-testid="rail-entry-label">{s.label}</span>
      </button>
    </li>
  );
}

/** The screens that draw the rail: the sheet's rail-screens; "*" is every screen (classic). */
export function railShownOn(screen: string): boolean {
  const only = layoutOf('rail-screens');
  return only.includes('*') || only.includes(screen);
}

export function KeyRail() {
  const { state, questionOpen } = useFrame();
  if (!state.setup && !railShownOn(state.screen)) return null;
  if (state.setup) {
    return (
      <nav className={css.rail} data-testid="rail" aria-label={t('rail.aria-label')}>
        <div data-testid="rail-head-first-start" className={css.railHead} {...tt('rail-head-first-start')} />
        <div data-testid="rail-foot-first-start" className={css.railFoot} {...tt('rail-foot-first-start')} />
      </nav>
    );
  }
  // TUNER is on the rail only where the core reports a tuner (frame/fit.ts); the rest follow the layer.
  const tuner = tunerFit(state.radio.tuner, state.status);
  // The rail's entries and their order are the sheet's (layout "rail").
  const entries = layoutOf('rail').map(screenDef).filter((s) => inLayer(s, state.layer) && (s.id !== 'TUNER' || tuner.fitted));
  const operate = entries.filter((s) => s.layer !== 'station');
  const station = entries.filter((s) => s.layer === 'station');
  return (
    <nav className={questionOpen ? `${css.rail} ${css.inert}` : css.rail} data-testid="rail" aria-label={t('rail.aria-label')} data-inert={questionOpen || undefined}>
      <div data-testid="rail-head-operate" className={css.railHead} {...tt('rail-head-operate')} />
      <ul>{operate.map((s) => <RailEntry key={s.id} id={s.id} />)}</ul>
      {station.length > 0 && (
        <>
          <div data-testid="rail-head-station" className={css.railHead} {...tt('rail-head-station')} />
          <ul>{station.map((s) => <RailEntry key={s.id} id={s.id} />)}</ul>
        </>
      )}
      {state.layer === 'operate' && <div data-testid="rail-foot-operate" className={css.railFoot} {...tt('rail-foot-operate')} />}
    </nav>
  );
}

/** An action as the bar shows it: the frame's wrapper runs it, and makes the keypress itself (App.tsx runAction). */
type BarAction = Omit<Action, 'run'> & { run: () => void };

function ActionButton({ a }: { a: BarAction }) {
  const hover = useHelp(a.help);
  return (
    <button type="button" className={a.unavailable ? `${css.action} ${css.actionOff}` : css.action} data-testid={`action-${a.key}`}
      aria-disabled={a.unavailable ? true : undefined} title={a.unavailable} onClick={() => a.run()} {...hover}>
      <b>{a.show ?? a.key}</b> {a.unavailable ? t('actionbar.label-unavailable', { label: a.label, why: a.unavailable }) : a.label}
    </button>
  );
}

export function ActionBar({ actions }: { actions: BarAction[] }) {
  return (
    <div className={css.actions} data-testid="action-bar">
      {actions.filter((a) => a.bar !== false).map((a) => <ActionButton key={a.key} a={a} />)}
    </div>
  );
}

export function HelpLine() {
  const { state } = useFrame();
  const text = state.note?.text ?? state.hover ?? screenDef(state.screen).help;
  const error = state.note?.error ?? false;
  // A result's hover is the core's own text (the core's note after a send): data-detail-id="core".
  const detail = state.note?.detail;
  return (
    <div className={error ? `${css.help} ${css.error}` : css.help} data-testid="help-line" data-text-id={textIdOf(text)} role="status"
      title={detail} data-detail-id={detail ? 'core' : undefined}>
      {text}
    </div>
  );
}

export function capText(core: Cap | undefined, controller?: Cap): { text: string; full: boolean } {
  let cap = core;
  if (controller && (!core || core.room === -1 || controller.room <= core.room)) cap = controller;
  if (!cap) return { text: t('strip.cap-unknown'), full: false };
  const label = t(controller ? 'strip.cap-label-controller' : 'strip.cap-label-auto');
  if (cap.room === -1) return { text: t('strip.cap-no-cap', { label }), full: false };
  const text = t('strip.cap', { label, room: cap.room, per_hour: cap.per_hour });
  const resets = controller?.room === 0 && core?.room === 0
    ? (controller.resets_at && core.resets_at ? Math.max(controller.resets_at, core.resets_at) : 0)
    : cap.resets_at;
  if (cap.room === 0 && resets) return { text: t('strip.cap-full', { text, at: utcHm(new Date(resets * 1000)) }), full: true };
  return { text, full: cap.room === 0 };
}

/**
 * The net, as gale-term's header says it (tools/gale_term.py, the core's `net` and `next_net`):
 * `net NET-3 open`, or a scheduled one `due NAME HH:MMZ` / `next NAME HH:MMZ`; null when the
 * core names none (the station book off, or no schedule).
 */
export function netText(net: unknown, next: NextNet | null | undefined): string | null {
  if (typeof net === 'string' && net !== '') return t('strip.net-open', { net });
  if (!next || typeof next !== 'object' || !next.name) return null;
  const at = typeof next.start === 'number' && next.start > 0 ? utcHm(new Date(next.start * 1000)) : '';
  if (next.state === 'open') return t('strip.net-open', { net: next.net || next.name });
  if (next.state === 'due') return at ? t('strip.net-due-at', { name: next.name, at }) : t('strip.net-due', { name: next.name });
  return at ? t('strip.net-next-at', { name: next.name, at }) : t('strip.net-next', { name: next.name });
}

/**
 * The traffic counts the core keeps (status): in, acknowledged, still waiting for a receipt, and
 * (appliance-core 18d33ed) written: bursts in the outbox that gale-key has not keyed yet.
 */
// No count of modem decodes with no check (Alex, 2026-11-26: "unverified" is ambiguous and takes
// space; screens/check.ts).
export function countsText(st: { received?: number; acked?: number; unacked?: number; unacked_not_receipted?: number; receipted?: number; written?: number } | null | undefined): string {
  const n = (v: unknown) => (typeof v === 'number' ? v : 0);
  // No frame ACK counts the ones the operator acts on: those with no receipt back (unacked_not_receipted;
  // an older core gives only `unacked`). Receipted N is the traffic the far station's QSL came back for.
  const noAck = typeof st?.unacked_not_receipted === 'number' ? st.unacked_not_receipted : n(st?.unacked);
  return [
    t('strip.counts-in', { n: n(st?.received) }), t('strip.counts-acked', { n: n(st?.acked) }), t('strip.counts-no-ack', { n: noAck }),
    ...(n(st?.receipted) ? [t('strip.counts-receipted', { n: n(st?.receipted) })] : []),
    ...(n(st?.written) ? [t('strip.counts-written', { n: n(st?.written) })] : []),
  ].join(t('strip.counts-sep'));
}

/** How often the open net's record is read (net_status). */
export const NET_POLL_MS = 30_000;

/**
 * The open net's channel and the end of its sitting (appliance-core 18d33ed, Nets: "The net shows
 * `channel` and `sitting_end` (0: none)"), from net_status: " on M037, sitting ends 21:00Z", or "".
 * The net is `net` in the reply: a one-element list of the net's row, as the core answers
 * (docs/api.md, "Nets": "one-element array of net detail rows"); an object there is read as the row,
 * and no `net` reads the reply itself. The channel is a designator, through safeText.
 */
export function netWhere(r: CoreReply | null): string {
  if (!r?.ok) return '';
  const row = Array.isArray(r.net) ? r.net[0] : r.net;
  const n = row && typeof row === 'object' ? (row as Record<string, unknown>) : (r as Record<string, unknown>);
  const ch = n.channel ? coreText(n.channel) : '';
  const end = typeof n.sitting_end === 'number' && n.sitting_end > 0 ? utcHm(new Date(n.sitting_end * 1000)) : '';
  return `${ch ? t('strip.net-on', { channel: ch }) : ''}${end ? t('strip.net-sitting', { end }) : ''}`;
}

/** net_status for the open net, every NET_POLL_MS; null while no net is open or the core has no call. */
function useOpenNet(net: unknown): CoreReply | null {
  const { api } = useFrame();
  const [r, setR] = useState<CoreReply | null>(null);
  useEffect(() => {
    if (typeof net !== 'string' || net === '') {
      setR(null);
      return undefined;
    }
    let live = true;
    const read = () => void api.net_status(net).then((x) => { if (live) setR(x); });
    read();
    const t = setInterval(read, NET_POLL_MS);
    return () => {
      live = false;
      clearInterval(t);
    };
  }, [api, net]);
  return r;
}

/**
 * What the strip says for the scanner in training (walk defect 11). The core answers every read
 * from the practice station then (api_server.cpp, handle_call on the training core), status
 * included, and the practice station has no scanner, so its link says not reachable while the
 * station's own scanner keeps receiving underneath. The strip says it can't be read in training,
 * never NOT ANSWERING.
 */
export const scannerInTraining = (): string => t('strip.scanner-training');

/** The scanner, in a word, from status.link (the core reads it from the scanner's socket). */
export function scannerText(link: { reachable?: boolean; scanner?: string; hold_window?: number } | undefined, training = false): string | null {
  if (!link || link.scanner === undefined) return training ? scannerInTraining() : null;
  if (training) return scannerInTraining();
  if (link.reachable === false) return t('strip.scanner-not-answering');
  const s = String(link.scanner || t('rstate.unknown'));
  if (s === 'held' || s === 'hold') return t('strip.scanner-hold', { window: link.hold_window ?? t('rstate.unknown') });
  if (s === 'scan') return t('strip.scanning');
  return t('strip.scanner', { state: s });
}

/** The tuner's block (docs/ldg-tuner.md 5.4) in a few words for the status strip (W3). */
export function tunerText(tn: NonNullable<import('../core/types').Status['tuner']>): string {
  if (typeof tn.present !== 'boolean') return t('strip.tuner', { state: tn.state ?? t('rstate.unknown') });
  if (!tn.present) return t('strip.tuner-absent');
  const locked = tn.tx_locked !== false;
  return t(tn.keyed === false ? (locked ? 'strip.tuner-ready-locked' : 'strip.tuner-ready') : (locked ? 'strip.tuner-keyed-locked' : 'strip.tuner-keyed'));
}

function Counter({ testid, text, help, cls, screen }: { testid: string; text: string; help: string; cls?: string; screen?: string }) {
  const { dispatch, questionOpen } = useFrame();
  const hover = useHelp(help);
  // The item names the entry it shows when its words are one sheet entry (src/sheet.ts textIdOf).
  if (!screen || questionOpen) return <span className={cls ? `${css.counter} ${cls}` : css.counter} data-testid={testid} data-text-id={textIdOf(text)} {...hover}>{text}</span>;
  return (
    <button type="button" className={cls ? `${css.counter} ${cls}` : css.counter} data-testid={testid} data-text-id={textIdOf(text)}
      onClick={() => dispatch({ type: 'open', screen })} {...hover}>
      {text}
    </button>
  );
}

/** What each radio part of the status strip says (gale_term.py status_segs). */
const STRIP_HELP = (key: string): string => t(key === 'clock' ? 'strip.clock.help' : key === 'wwvsync' ? 'strip.wwvsync.help' : key === 'gps' ? 'strip.gps.help'
  : key === 'idle-cpu' ? 'strip.idle-cpu.help' : key === 'health' ? 'strip.health.help' : key === 'overloads' ? 'strip.overloads.help' : 'strip.gaps.help');

/** How often the strip reads ale_calls for the link (MAIN's own rate: a link comes up or drops within seconds). */
export const STRIP_LINK_MS = 2000;

/** True where the sheet says the strip's link is the station controller's view (ale_calls), not status.link. */
export const linkFromAleCalls = (): boolean => layoutOf('strip-link-source').includes('ale_calls');

/**
 * The stations linked now, from ale_calls (MIL-STD-188-141B A.3.1, the linked state is the station controller's;
 * A.5.5.3.4, it alerts the operator): the last good read stands while a read fails; null before the first good one,
 * and where the sheet keeps status.link.
 */
function useAleLinked(on: boolean): string[] | null {
  const { api, state } = useFrame();
  const read = useCallback(async () => {
    if (!on) return null;
    try { return await api.ale_calls(); } catch { return null; }
  }, [api, on]);
  const ale = useBackoffPolled(read, STRIP_LINK_MS, state.link);
  const v = aleView(ale.reply?.ok ? ale.reply : ale.last ?? ale.reply);
  return on && v.ok ? v.linked.map((l) => l.to) : null;
}

export function StatusStrip() {
  const { state } = useFrame();
  const st = state.status;
  const down = state.link !== 'up';
  const fromAle = linkFromAleCalls();
  const aleLinked = useAleLinked(fromAle);
  const linked = fromAle ? aleLinked ?? [] : (st?.link?.stations ?? []).filter((x) => x.state === 'linked').map((x) => x.station);
  // Before the first good ale_calls read the strip says it has not read the link, never "no link".
  const linkText = fromAle && aleLinked === null ? t('strip.link-not-read') : linked.length ? t('strip.linked', { stations: linked.join(', ') }) : t('strip.no-link');
  const cap = capText(st?.cap, st?.keying?.key_cap);
  // The services worked and LISTEN ONLY, from the core's services list (core/services.ts).
  const services = serviceStrip(stationServices(state.radio.services));
  const openNet = useOpenNet(st?.net);
  // gale-key's state (270063f status.keying); left out where the core has no gale-key (none).
  const keying = keyingOf(st);
  // Only what is fitted draws an item: no scanner, no gale-key, no clock source means no item, and never a red one (frame/fit.ts).
  const scanFit = scannerFit(state.radio.receivers, state.radio.health, state.radio.scanner, st);
  const viaGaleKey = keyingFit(state.radio.receivers, st).viaGaleKey && notFitted(st?.keying) === null;
  const training = trainingOn(state);
  return (
    <div className={down ? `${css.strip} ${css.stale}` : css.strip} data-testid="status-strip">
      {/* Waiting to go: queued, and written but not yet keyed by gale-key (written, 18d33ed). */}
      <Counter testid="st-queued" text={t('strip.waiting', { n: (st?.queued ?? 0) + (st?.written ?? 0) })} help={t('strip.waiting.help')} screen="MSG-OUTBOX" />
      <Counter testid="st-onair" text={st?.sending ? t('strip.on-air', { id: st.sending }) : t('strip.on-air-none')}
        cls={st?.sending ? css.onAir : undefined} help={t('strip.on-air.help')} screen="MSG-OUTBOX" />
      <Counter testid="st-failed" text={t('strip.failed', { n: st?.failed ?? 0 })} cls={st?.failed ? css.failed : undefined}
        help={t('strip.failed.help')} screen="MSG-OUTBOX" />
      <Counter testid="st-link" text={linkText} help={t('strip.link.help')} />
      <Counter testid="st-emcon" text={t(st?.emcon ? 'strip.emcon-on' : 'strip.emcon-off')} cls={st?.emcon ? css.failed : undefined}
        help={t('strip.emcon.help')} />
      {keying && keying.state !== 'none' && viaGaleKey && <Counter testid="st-gale-key" text={keying.held ? t('strip.gale-key-held', { state: keying.state, held: keying.held }) : t('strip.gale-key', { state: keying.state })}
        cls={keying.state === 'not answering' || keying.state === 'busy' ? css.failed : undefined}
        help={keying.why ? t('strip.gale-key-why.help', { state: keying.state, why: keying.why, grants: keying.standing.join(', ') || t('strip.grants-none') }) : t('strip.gale-key.help', { state: keying.state, grants: keying.standing.join(', ') || t('strip.grants-none') })} />}
      {services && <Counter testid="st-services" text={services.text} cls={services.bad ? css.failed : undefined}
        help={t('strip.services.help')} screen={state.layer === 'station' ? 'SETTINGS' : undefined} />}
      <Counter testid="st-cap" text={cap.text} cls={cap.full ? css.failed : undefined}
        help={t(st?.keying?.key_cap ? 'strip.cap.help' : 'strip.cap-auto.help')}
        screen={state.layer === 'station' ? 'RESENDS' : undefined} />
      <Counter testid="st-counts" text={countsText(st)} help={t('strip.counts.help')} screen="MSG-INBOX" />
      {netText(st?.net, st?.next_net) && <Counter testid="st-net" text={`${netText(st?.net, st?.next_net)!}${netWhere(openNet)}`} cls={st?.next_net?.state === 'due' ? css.failed : undefined}
        help={t('strip.net.help')} />}
      {scanFit.fitted && scannerText(st?.link, training) && <Counter testid="st-scanner" text={scannerText(st?.link, training)!} cls={!training && st?.link?.reachable === false ? css.failed : undefined}
        help={t(training ? 'strip.scanner.help-training' : 'strip.scanner.help')}
        screen={state.layer === 'station' && !training ? 'RADIO' : undefined} />}
      {stripParts(state.radio.health, radioState(state.radio.scanner, state.radio.health), scanFit.fitted, st?.clock).map((p) => (
        <Counter key={p.key} testid={`st-${p.key}`} text={p.text} cls={p.bad ? css.failed : undefined}
          help={STRIP_HELP(p.key)} screen="DETAILS" />
      ))}
      {st?.tuner && <Counter testid="st-tuner" text={tunerText(st.tuner)} cls={st.tuner.present === false ? css.failed : undefined}
        help={t('strip.tuner.help')} screen={state.layer === 'station' ? 'TUNER' : undefined} />}
      <span className={css.spacer} />
      <Counter testid="st-core" text={down ? t(state.link === 'connecting' ? 'strip.core-connecting' : 'strip.core-down') : t('strip.core-up')}
        cls={down ? css.failed : undefined} help={t('strip.core.help')} />
    </div>
  );
}

export function FKeyBar({ onFKey }: { onFKey: (fkey: string) => void }) {
  const { state } = useFrame();
  return (
    <div className={css.fkeys} data-testid="fkey-bar">
      {fkeyBar(state.layer).map((k) => <FKeyButton key={k.fkey} fkey={k.fkey} label={k.label} help={k.help} onFKey={onFKey} />)}
    </div>
  );
}

function FKeyButton({ fkey, label, help, onFKey }: { fkey: string; label: string; help: string; onFKey: (f: string) => void }) {
  const hover = useHelp(help);
  const { questionOpen } = useFrame();
  return (
    <button type="button" className={css.fkey} disabled={questionOpen} data-testid={`fkey-${fkey}`} onClick={() => onFKey(fkey)} {...hover}>
      <b>{fkey}</b> {label}
    </button>
  );
}
