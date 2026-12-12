// RADIO, The scanner (appliance-core 80f5721 scanner_status and the four orders; gale-term's
// Incoming/Scanning panel, Signal strip CH, and the scanner orders h/H/R/C/P). A Station screen.
//
// It reads scanner_status every 2 s: what the scanner is doing (INCOMING, SCANNING, HOLD,
// RECORDING, WWV, NO SCANNER), the plan, the window and its channels by name, the hold, an order
// still pending, the engine and the clock. When the scanner stops answering the last reply stays,
// greyed, and the screen says so.
//
// Above it, one row per radio the station controller's radio table holds, from receivers_status
// `radios[]` (RadioRows.tsx): channel label, service, mode (or why there is none), state, since,
// the claim and keyed; stale and greyed, with the reason, when the controller stops answering.
// Under it, only when the core has no radios[] (a core before it, one release), the older
// receivers[] rows. Labels only, never a frequency.
//
// The scanner's own part (its state, plan, window, hold, and the keys h H r c T) is drawn only where
// the station has a scanner: the radio table has a scanner-driven row, and the core does not say
// `fitted: false` (frame/fit.ts scannerFit). Otherwise RADIO says why there is none and has no keys
// but g and Esc. Which radio is fitted is the core's to say; nothing here names one.
//
// Keys: h holds the window shown for 600 s and r releases, at once (direct.ts); H holds a window
// typed, with seconds. c records a channel typed by name,
// after one question (acts.ts). None of them transmits.

import { useCallback, useEffect, useRef, useState } from 'react';
import { useActions, useFrame, type Action } from '../../state/context';
import { readAgain } from '../../frame/read-again';
import css from '../../frame/frame.module.css';
import { agoText, channelText, clockText, noReply, notServed, notServedText, storeLine, usePolled } from './common';
import { doHold, doRelease, HOLD_DEFAULT_S, parseHold } from './direct';
import { askRecord, parseRecord } from './acts';
import { hidePaths } from '../../core/paths';
import { receiverRows, stateWord } from '../rxlog/rx';
import { radioFacts, scannerFit } from '../../frame/fit';
import own from '../rxlog/rxlog.module.css';
import { useBackoffPolled } from '../rxlog/poll';
import { RadioRows } from './RadioRows';
import { AudioRows } from './AudioRows';
import { AUDIO_STEP, audioRadios, doAudio, pickLevels } from './audio';
import { recordLabel, windowLabels } from '../../core/scanner';
import { askTrim, trimLine } from './trim';
import { useEngineering, useStationServices } from './engineering';
import { clockLine } from './Health';
import type { CoreReply } from '../../core/types';
import { sheet, t, tt } from '../../sheet';
import { keyed } from './words';

export const RADIO_POLL_MS = 2000;

type Panel = { kind: 'hold' | 'record'; text: string } | null;

/** The view in words, as the guide page names it (the sheet's radio.viewword.<view>); undefined for a view it has no words for. */
export const viewWord = (view: string): string | undefined => {
  const tag = `radio.viewword.${view.replace(/ /g, '-')}`;
  return Object.hasOwn(sheet().text, tag) ? t(tag) : undefined;
};

export interface ScannerBlock {
  state?: string;
  plan?: string;
  windows?: number;
  window?: number;
  /** A count in Tyr's status (the labels are channel_labels); a list of names from an older scanner. */
  channels?: unknown;
  visit?: number;
  visits?: number;
  hold?: { window?: number; left_s?: number; record_label?: string } | null;
  order_pending?: boolean;
  plan_pending?: boolean;
  engine?: string;
  clock?: string;
  wwv_blocks?: number;
  last_wwv_unix?: number;
  note?: string;
}

export function scannerOf(r: Record<string, unknown> | null): ScannerBlock | null {
  return r?.scanner && typeof r.scanner === 'object' ? (r.scanner as ScannerBlock) : null;
}

/**
 * RADIO's clock row (walk defect 15). The clock's age comes from station_health, the same reply
 * HEALTH and the status strip read (the clock fix's own time), so the screens agree. The
 * scanner's last_wwv_unix is another moment: the end of its last WWV block, confirmed or not
 * (src/ale_scan.cpp), so it is named as that and never as the clock's age.
 */
export function radioClockText(clock: unknown, lastWwv: unknown, health: CoreReply | null, now: number): string {
  if (clock === 'host') return t('radio.clock.host');
  if (clock !== 'wwv') return String(clock ?? '-');
  const hc = health?.ok && health.clock && typeof health.clock === 'object' ? (health.clock as Record<string, unknown>) : null;
  const set = hc && hc.set_by === 'wwv' ? clockLine(hc) : t('radio.clock.wwv-set');
  return typeof lastWwv === 'number' && lastWwv > 0 ? t('radio.clock.with-block', { set, ago: agoText(now - lastWwv) }) : set;
}

export function Radio() {
  const { api, ask, dispatch, state, say, runKey } = useFrame();
  const read = useCallback(() => api.scanner_status(), [api]);
  const { reply, last, load } = usePolled(read, RADIO_POLL_MS);
  const readReceivers = useCallback(() => api.receivers_status(), [api]);
  // Every 60 s instead while the core has no receivers_status (rxlog/poll.ts).
  const receivers = useBackoffPolled(readReceivers, RADIO_POLL_MS);
  // The sound cards and their levels (issues #122, #123): read from the live system by the controller.
  const readAudio = useCallback(() => api.audio_status(), [api]);
  const audio = useBackoffPolled(readAudio, RADIO_POLL_MS);
  const audioShown = audio.reply?.ok ? audio.reply : audio.last;
  const audioRows = audioRadios(audioShown);
  const levels = pickLevels(audioRows);
  const [pickAt, setPickAt] = useState(0);
  const pick = levels.length ? levels[Math.min(pickAt, levels.length - 1)] : null;
  const audioActions: Action[] = pick
    ? [
      { ...keyed('radio-RADIO', 'audio-next'), run: () => setPickAt((Math.min(pickAt, levels.length - 1) + 1) % levels.length) },
      { ...keyed('radio-RADIO', 'audio-up', { n: AUDIO_STEP }), changes: true, run: (k) => void doAudio(api, k, pick, AUDIO_STEP, say, () => void audio.load()) },
      { ...keyed('radio-RADIO', 'audio-down', { n: AUDIO_STEP }), changes: true, run: (k) => void doAudio(api, k, pick, -AUDIO_STEP, say, () => void audio.load()) },
    ]
    : [];
  const [panel, setPanel] = useState<Panel>(null);
  const after = () => void load();
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (panel) inputRef.current?.focus();
  }, [panel?.kind]);

  const shown = reply?.ok ? reply : last;
  const rcv = receivers.reply?.ok ? receivers.reply : receivers.last ?? receivers.reply;
  const fit = scannerFit(rcv, state.radio.health, shown);
  /** receivers[] is drawn only when radios[] is absent: radios[] has every radio, the scanner's own part below has its window. */
  const older = radioFacts(rcv) === null;
  const sc = scannerOf(shown);
  const stale = fit.fitted && reply !== null && (!reply.ok || shown?.scanner_stale === true || shown?.reachable === false);
  const view = String(shown?.view ?? '');
  const served = !notServed(reply);
  const windows = typeof sc?.windows === 'number' ? sc.windows : null;
  const store = storeLine(shown);
  const trim = trimLine(shown, useStationServices());
  const engineering = useEngineering();

  const holdShown = (k: Parameters<Action['run']>[0]) => {
    if (!sc || typeof sc.window !== 'number' || sc.window < 1) return say(t('radio.hold.no-window'), true);
    void doHold(api, k, sc.window, undefined, say, after);
  };

  const submit = (k: Parameters<Action['run']>[0]) => {
    if (!panel) return;
    if (panel.kind === 'hold') {
      const p = parseHold(panel.text, windows);
      if (!p.ok) return say(t('radio.order.refused', { refused: t('radio.hold.refused'), why: p.why }), true);
      setPanel(null);
      void doHold(api, k, p.window, p.seconds, say, after);
    } else {
      const p = parseRecord(panel.text);
      if (!p.ok) return say(t('radio.order.refused', { refused: t('radio.record.refused'), why: p.why }), true);
      setPanel(null);
      askRecord(ask, api, p.channel, p.seconds, after);
    }
  };

  const back: Action = { ...keyed('radio-RADIO', panel ? 'close' : 'back'), ...(panel ? { closesBox: true as const } : {}), run: () => (panel ? setPanel(null) : dispatch({ type: 'back' })) };
  const actions: Action[] = panel
    ? [{ ...keyed('radio-RADIO', panel.kind === 'hold' ? 'submit-hold' : 'submit-record'), changes: true, run: submit }, back]
    : served && fit.fitted
      ? [
        { ...keyed('radio-RADIO', 'hold', { s: HOLD_DEFAULT_S }), changes: true, run: holdShown },
        { ...keyed('radio-RADIO', 'hold-window'), changes: true, run: () => setPanel({ kind: 'hold', text: '' }) },
        { ...keyed('radio-RADIO', 'release'), changes: true, run: (k) => void doRelease(api, k, say, after) },
        { ...keyed('radio-RADIO', 'record'), changes: true, run: () => setPanel({ kind: 'record', text: '' }) },
        ...(trim ? [{ ...keyed('radio-RADIO', trim.active ? 'trim-off' : 'trim', { help: trim.help }), changes: true, run: () => askTrim(ask, api, !trim.active, after) }] : []),
        ...audioActions,
        { ...keyed('radio-RADIO', 'again-scanner'), run: () => void readAgain(say, t('radio.again.scanner'), [load(), audio.load()]) },
        back,
      ]
      : [...audioActions, { ...keyed('radio-RADIO', 'again-table'), run: () => void readAgain(say, t('radio.again.table'), [receivers.load(), audio.load()]) }, back];
  useActions(actions);

  const enterRuns = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.ctrlKey) {
      e.preventDefault();
      runKey('Ctrl+Enter');
    }
  };
  const inc = shown?.incoming && typeof shown.incoming === 'object' ? (shown.incoming as Record<string, unknown>) : null;
  const now = Date.now() / 1000;
  // Labels only, from scanner status (v1.9; core/scanner.ts windowLabels): never channels_khz.
  const channels = windowLabels(shown).map(channelText);
  const recLabel = recordLabel(shown);

  return (
    <section className={state.link === 'up' && !stale ? css.screen : `${css.screen} ${css.stale}`} data-testid="screen-RADIO">
      <h1 data-testid="radio-title" className={css.h1} {...tt('radio-title')} />
      {store && <p className={css.errorText} data-testid="radio-store">{store}</p>}
      {!served && fit.fitted && <p className={css.errorText} data-testid="radio-not-served">{notServedText()}</p>}
      <RadioRows reply={rcv} now={now} />
      {audioShown && audioRows.length > 0 && (
        <>
          <p className={css.panelTitle} data-testid="radio-audio-title" {...tt('radio-audio-title')} />
          <AudioRows rows={audioRows} picked={pick ? { radio: pick.radio, direction: pick.direction } : null} stale={!audio.reply?.ok} />
          {levels.length > 0 && <p data-testid="radio-audio-keys-hint" className={css.dim} {...tt('radio-audio-keys-hint', { n: AUDIO_STEP })} />}
        </>
      )}
      {audio.reply && !audio.reply.ok && !notServed(audio.reply) && (
        <p className={css.errorText} data-testid="radio-audio-error" {...tt(audio.last ? 'radio-audio-error.last' : 'radio-audio-error', { why: hidePaths(audio.reply.error ?? noReply()) })} />
      )}
      {!fit.fitted && <p className={css.dim} data-testid="radio-no-scanner" {...tt('radio-no-scanner', { why: fit.why })} />}
      {fit.fitted && older && receiverRows(rcv).length > 0 && <table className={`${css.list} ${own.fillWhy}`} data-testid="radio-receivers">
        <thead><tr><th data-testid="radio-receivers-head-receiver" {...tt('radio-receivers-head-receiver')} /><th data-testid="radio-receivers-head-state" {...tt('radio-receivers-head-state')} /><th data-testid="radio-receivers-head-plan-window" {...tt('radio-receivers-head-plan-window')} /><th data-testid="radio-receivers-head-why" {...tt('radio-receivers-head-why')} /><th data-testid="radio-receivers-head-since" {...tt('radio-receivers-head-since')} /></tr></thead>
        <tbody>
          {receiverRows(rcv).map((r) => (
            <tr key={r.radio} data-testid={`radio-receiver-${r.radio}`} className={r.available ? undefined : css.dim}>
              <td><b>{r.radio.toUpperCase()}</b></td>
              <td data-testid={`radio-receiver-${r.radio}-state`}>{r.available ? stateWord(r.state) ?? (r.state.toUpperCase() || '-') : '-'}</td>
              <td data-testid={`radio-receiver-${r.radio}-label`}>{r.available ? r.label || '-' : '-'}</td>
              <td data-testid={`radio-receiver-${r.radio}-why`} title={r.why || undefined}>{r.why || '-'}</td>
              <td data-testid={`radio-receiver-${r.radio}-since`}>{r.available && r.since !== null ? agoText(now - r.since) : '-'}</td>
            </tr>
          ))}
        </tbody>
      </table>}
      {fit.fitted && reply === null && <p data-testid="radio-reading" className={css.dim} {...tt('radio-reading')} />}
      {fit.fitted && reply && !reply.ok && served && <p className={css.errorText} data-testid="radio-error" {...tt(last ? 'radio-error.last' : 'radio-error', { why: hidePaths(reply.error ?? noReply()) })} />}
      {fit.fitted && shown?.scanner_stale === true && <p className={css.errorText} data-testid="radio-stale" {...tt(shown.error ? 'radio-stale.why' : 'radio-stale', { ago: agoText(now - Number(shown.last_ok_at)), why: shown.error ? hidePaths(shown.error) : '' })} />}
      {fit.fitted && shown && (
        <>
          <p className={view === 'incoming' ? `${css.panelTitle} ${css.tNew}` : css.panelTitle} data-testid="radio-view">{viewWord(view) ?? view.toUpperCase()}</p>
          {inc && (
            <p className={css.tNew} data-testid="radio-incoming" {...tt('radio-incoming', { caller: String(inc.caller ?? '?'), channel: channelText(inc.channel), ago: agoText(now - Number(inc.end)), clock: clockText(inc.end) })} />
          )}
          {trim && <p className={trim.offer ? css.tNew : css.panelTitle} data-testid="radio-trim">{trim.text}</p>}
          {view === 'no scanner' && shown.why !== undefined && <p data-testid="radio-why" className={css.dim}>{hidePaths(shown.why)}</p>}
          {sc && (
            <table className={css.shown} data-testid="radio-state">
              <tbody>
                <tr><th data-testid="radio-state-head-plan" {...tt('radio-state-head-plan')} /><td data-testid="radio-plan">{sc.plan_pending ? t('radio-plan.loading', { plan: String(sc.plan ?? '-') }) : String(sc.plan ?? '-')}</td></tr>
                <tr><th data-testid="radio-state-head-window" {...tt('radio-state-head-window')} /><td data-testid="radio-window" {...tt('radio-window', { window: sc.window ?? '-', windows: sc.windows ?? '-' })} /></tr>
                <tr><th data-testid="radio-state-head-channels" {...tt('radio-state-head-channels')} /><td data-testid="radio-channels">{channels.length ? channels.join(', ') : '-'}</td></tr>
                <tr><th data-testid="radio-state-head-hold" {...tt('radio-state-head-hold')} /><td data-testid="radio-hold" {...(sc.hold ? tt(recLabel ? 'radio-hold.recording' : 'radio-hold', { window: sc.hold.window ?? '?', left: Math.round(Number(sc.hold.left_s ?? 0)), label: recLabel ?? '' }) : tt('radio-hold.none'))} /></tr>
                <tr><th data-testid="radio-state-head-order" {...tt('radio-state-head-order')} /><td data-testid="radio-order" {...tt(sc.order_pending ? 'radio-order.pending' : 'radio-order.none')} /></tr>
                {engineering && <tr data-testid="radio-eng-decoder"><th data-testid="radio-eng-decoder-label" {...tt('radio-eng-decoder-label')} /><td data-testid="radio-eng-decoder-value">{sc.engine === 'remote' ? t('radio-eng-decoder-value.remote') : sc.engine === 'local' ? t('radio-eng-decoder-value.local') : String(sc.engine ?? '-')}</td></tr>}
                <tr><th data-testid="radio-state-head-clock" {...tt('radio-state-head-clock')} /><td data-testid="radio-clock">{radioClockText(sc.clock, sc.last_wwv_unix, state.radio.health, now)}</td></tr>
                {engineering && <tr data-testid="radio-eng-visits"><th data-testid="radio-eng-visits-label" {...tt('radio-eng-visits-label')} /><td data-testid="radio-eng-visits-value">{String(sc.visits ?? '-')}</td></tr>}
                {sc.note ? <tr><th data-testid="radio-state-head-note" {...tt('radio-state-head-note')} /><td data-testid="radio-state-cell-note">{String(sc.note)}</td></tr> : null}
              </tbody>
            </table>
          )}
        </>
      )}
      {panel && (
        <div className={css.panel} data-testid={`panel-radio-${panel.kind}`}>
          <div data-testid="radio-panel-title" className={css.panelTitle}>
            {panel.kind === 'hold' && t('radio-panel-title.hold', { s: HOLD_DEFAULT_S })}
            {panel.kind === 'record' && t('radio-panel-title.record', { example: channels[0] ?? t('radio.record.name-word') })}
          </div>
          <input ref={inputRef} className={css.input} style={{ width: '24ch' }} data-testid="f-radio" value={panel.text} spellCheck={false} autoComplete="off" maxLength={80}
            onChange={(e) => setPanel({ ...panel, text: e.target.value })} onKeyDown={enterRuns} />
        </div>
      )}
      {fit.fitted && <p data-testid="radio-keys-hint" className={css.dim} {...tt('radio-keys-hint')} />}
    </section>
  );
}
