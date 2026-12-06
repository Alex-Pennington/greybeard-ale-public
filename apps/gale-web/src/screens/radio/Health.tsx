// HEALTH, Station health (appliance-core 80f5721 station_health; gale-term's Details view: Clock,
// GPS and Health, and its status line). A Station screen. It only reads, every 5 s.
//
// Clock: what set the time (WWV, then GPS, else none), the WWV fix and its age (stale past 8 h),
// offset, sigma, TCXO rate, a reading in progress and the last fix; the GPS fix, satellites and
// offset. Then the health check and its problems, the engine (the decoder), the scanner log's
// counts since its last start (running or stopped, link, overloads, restarts), the radio, and the
// words heard in the last hour. A part with no file says why, in the core's words.

import { notFitted, scannerFit } from '../../frame/fit';
import { useEngineering } from './engineering';
import { useCallback } from 'react';
import { useActions, useFrame, type Action } from '../../state/context';
import { readAgain } from '../../frame/read-again';
import css from '../../frame/frame.module.css';
import { agoText, missing, noReply, notServed, notServedText, spanText, storeLine, usePolled } from './common';
import { hidePaths } from '../../core/paths';
import { RadioRows } from './RadioRows';
import { t, tt } from '../../sheet';
import { keyed } from './words';

export const HEALTH_POLL_MS = 5000;

type O = Record<string, unknown>;
const obj = (v: unknown): O | null => (v && typeof v === 'object' ? (v as O) : null);
const yes = (v: unknown) => v === true;

/** The clock in one line, as gale-term's status line: "set by WWV 10 min ago" and the rest. */
export function clockLine(clock: O | null): string {
  if (!clock) return t('radio.no-data');
  const by = String(clock.set_by ?? 'none');
  const wwv = obj(clock.wwv);
  const gps = obj(clock.gps);
  if (by === 'wwv' && wwv) return t(yes(wwv.stale) ? 'radio.clock.set-wwv.stale' : 'radio.clock.set-wwv', { ago: agoText(wwv.age_s) });
  if (by === 'gps' && gps) return t('radio.clock.set-gps', { source: String(gps.source ?? '?') });
  return t('radio.clock.not-set');
}

export function wwvLines(wwv: O | null): string[] {
  if (!wwv) return [t('radio.no-data')];
  const out: string[] = [];
  if (yes(wwv.fix)) {
    out.push(t(yes(wwv.stale) ? 'radio.wwv.fix.stale' : 'radio.wwv.fix', { ago: agoText(wwv.age_s) }));
    const parts = [t('radio.wwv.offset', { ms: String(wwv.offset_ms ?? '-') })];
    if (wwv.sigma_ms !== undefined) parts.push(t('radio.wwv.sigma', { ms: String(wwv.sigma_ms) }));
    if (wwv.tcxo_ppm !== undefined) parts.push(t('radio.wwv.tcxo', { ppm: String(wwv.tcxo_ppm) }));
    out.push(parts.join(', '));
  } else {
    out.push(t('radio.wwv.no-fix', { why: hidePaths(wwv.why ?? t('radio.wwv.not-confirmed')) }));
  }
  if (yes(wwv.sync_running)) out.push(t('radio.wwv.running', { min: String(wwv.sync_min ?? 0) }));
  const lf = obj(wwv.last_fix);
  if (lf) out.push(t('radio.wwv.last-fix', { block: String(lf.block ?? '-') }) + (lf.count_err_ms !== undefined ? t('radio.wwv.count-err', { ms: String(lf.count_err_ms) }) : '') + (lf.count_hours !== undefined ? t('radio.wwv.count-hours', { h: String(lf.count_hours) }) : ''));
  return out;
}

export function gpsLines(gps: O | null): string[] {
  if (!gps) return [t('radio.no-data')];
  const m = missing(gps);
  if (m) return [m];
  const out = [t('radio.gps.line', { fix: t(yes(gps.fix) ? 'radio.gps.fix' : 'radio.gps.nofix'), sats: gps.sats === null || gps.sats === undefined ? '?' : String(gps.sats), source: String(gps.source || '?'), stale: yes(gps.fresh) ? '' : t('radio.gps.stale', { ago: agoText(gps.age_s) }) })];
  if (gps.host_minus_utc_ms !== undefined) out.push(t('radio.gps.offset', { ms: String(gps.host_minus_utc_ms), unc: gps.uncertainty_ms !== undefined ? t('radio.gps.unc', { ms: String(gps.uncertainty_ms) }) : '' }));
  if (gps.pps_age_s !== undefined) out.push(t('radio.gps.pps', { s: String(gps.pps_age_s) }));
  if (gps.device_connected === false) out.push(t('radio.gps.disconnected'));
  return out;
}

export function Health() {
  const { api, dispatch, state, say } = useFrame();
  const engineering = useEngineering();
  const read = useCallback(() => api.station_health(), [api]);
  const { reply, last, load } = usePolled(read, HEALTH_POLL_MS);
  const actions: Action[] = [
    { ...keyed('radio-HEALTH', 'again'), run: () => void readAgain(say, t('radio.again.health'), [load()]) },
    { ...keyed('radio-HEALTH', 'back'), run: () => dispatch({ type: 'back' }) },
  ];
  useActions(actions);

  const shown = reply?.ok ? reply : last;
  const served = !notServed(reply);
  const clock = obj(shown?.clock);
  const health = obj(shown?.health);
  const engine = obj(shown?.engine);
  const slog = obj(shown?.scanner_log);
  const radio = obj(shown?.radio);
  // The controller's radio table, one row per radio (never one radio). `radio {...}` is the
  // core's one-release fallback, used only when the reply has no radio_table.
  const table = obj(shown?.radio_table);
  const words = obj(shown?.words_last_hour);
  const scanner = shown && 'scanner' in shown ? obj(shown.scanner) : null;
  const store = storeLine(shown);
  // A part the core says is not fitted, or a scanner the radio table does not have, draws no row of its own (frame/fit.ts).
  const scan = scannerFit(state.radio.receivers, shown, state.radio.scanner);
  const clockFitted = notFitted(clock) === null;

  const row = (th: string, lines: string[], testid: string, bad = false) => (
    <tr data-testid={testid}><th data-testid="health-row-label">{th}</th><td className={bad ? css.errorText : undefined}>{lines.map((l, i) => <div data-testid="health-row-line" key={i}>{l}</div>)}</td></tr>
  );
  const healthLines = (): string[] => {
    const m = missing(health);
    if (m) return [m];
    const p = Array.isArray(health!.problems) ? (health!.problems as unknown[]).map(String) : [];
    return [t(yes(health!.stale) ? 'radio.health.line.stale' : 'radio.health.line', { state: String(health!.state ?? '?'), ago: agoText(health!.age_s) }), ...(p.length ? p.map((x) => t('radio.health.problem', { problem: x })) : [t('radio.health.none')])];
  };
  const engineLines = (): string[] => {
    const m = missing(engine);
    if (m) return [m];
    const e = engine!;
    return [
      t('radio.engine.line', { link: t(yes(e.connected) ? 'radio.engine.connected' : 'radio.engine.disconnected'), ago: agoText(e.age_s), stale: yes(e.stale) ? t('radio.engine.stale') : '' }),
      // An engineering readout (v1.9): shown only with the engineering_readouts setting on.
      ...(engineering ? [t('radio.engine.eng', { frame: e.last_frame_age_s === undefined ? '-' : agoText(e.last_frame_age_s), overloads: String(e.overloads_total ?? '-'), gaps: String(e.gap_visits ?? '-'), local: String(e.local_visits ?? '-') })] : []),
    ];
  };
  const scanLogLines = (): string[] => {
    const m = missing(slog);
    if (m) return [m];
    const s = slog!;
    return [
      t('radio.slog.line', { state: String(s.state ?? '?').toUpperCase(), since: String(s.since || '-'), ago: agoText(s.age_s) }),
      ...(engineering ? [t('radio.slog.eng', { link: s.link === null || s.link === undefined ? '-' : String(s.link).toUpperCase(), visit: s.last_visit === 'engine' ? t('radio.slog.visit-engine') : s.last_visit === 'local' ? t('radio.slog.visit-local') : '-' })] : []),
      t('radio.slog.counts', { overloads: String(s.overloads ?? 0), restarts: String(s.restarts ?? 0) }),
    ];
  };
  const radioLines = (): string[] => {
    const m = missing(radio);
    if (m) return [m];
    return [radio!.why ? t('radio.radio.why', { radio: String(radio!.radio || '?'), why: hidePaths(radio!.why) }) : String(radio!.radio || '?')];
  };
  const wordLines = (): string[] => {
    const m = missing(words);
    if (m) return [m];
    return [t(yes(words!.partial) ? 'radio.words.line.partial' : 'radio.words.line', { words: String(words!.words ?? 0), gaps: String(words!.gaps ?? 0), local: String(words!.local ?? 0) })];
  };
  const scannerLines = (): string[] => {
    if (!scanner) return [t('radio.scanner.none')];
    return [t('radio.scanner.line', { answer: yes(scanner.reachable) ? t('radio.scanner.answering') : scanner.why ? t('radio.scanner.not-answering.why', { why: hidePaths(scanner.why) }) : t('radio.scanner.not-answering'), state: String(scanner.state ?? '-'), engine: String(scanner.engine ?? '-'), clock: String(scanner.clock ?? '-') })];
  };

  return (
    <section className={state.link === 'up' && (reply === null || reply.ok) ? css.screen : `${css.screen} ${css.stale}`} data-testid="screen-HEALTH">
      <h1 data-testid="health-title" className={css.h1} {...tt('health-title')} />
      {store && <p className={css.errorText} data-testid="health-store">{store}</p>}
      {!served && <p className={css.errorText} data-testid="health-not-served">{notServedText()}</p>}
      {reply === null && <p data-testid="health-reading" className={css.dim} {...tt('health-reading')} />}
      {reply && !reply.ok && served && <p data-testid="health-error" className={css.errorText} {...tt('health-error', { why: hidePaths(reply.error ?? noReply()) })} />}
      {shown?.ok && (
        <table className={css.shown} data-testid="health-table">
          <tbody data-testid="health-table-body">
            {clockFitted && row(t('health-clock.label'), [clockLine(clock)], 'health-clock', !clock || clock.set_by === 'none' || yes(obj(clock.wwv)?.stale))}
            {clockFitted && notFitted(obj(clock?.wwv)) === null && row(t('health-wwv.label'), wwvLines(obj(clock?.wwv)), 'health-wwv')}
            {clockFitted && notFitted(obj(clock?.gps)) === null && row(t('health-gps.label'), gpsLines(obj(clock?.gps)), 'health-gps')}
            {row(t('health-check.label'), healthLines(), 'health-check', !!health && health.available === true && String(health.state) !== 'ok')}
            {scan.fitted && notFitted(engine) === null && row(t('health-engine.label'), engineLines(), 'health-engine', !!engine && engine.available === true && !yes(engine.connected))}
            {scan.fitted && notFitted(slog) === null && row(t('health-scanlog.label'), scanLogLines(), 'health-scanlog', !!slog && slog.available === true && slog.state !== 'running')}
            {scan.fitted && row(t('health-scanner.label'), scannerLines(), 'health-scanner', !!scanner && !yes(scanner.reachable))}
            {!scan.fitted && <tr data-testid="health-no-scanner"><th data-testid="health-no-scanner-label" {...tt('health-no-scanner-label')} /><td data-testid="health-no-scanner-value" className={css.dim}>{scan.why}</td></tr>}
            {table ? null : row(t('health-radio.label'), radioLines(), 'health-radio')}
            {row(t('health-words.label'), wordLines(), 'health-words')}
          </tbody>
        </table>
      )}
      {shown?.ok && table && (
        <div data-testid="health-radios">
          <h2 data-testid="health-radios-title" className={css.panelTitle} {...tt('health-radios-title')} />
          <RadioRows reply={{ ok: true, ...table }} now={Math.floor(Date.now() / 1000)} />
        </div>
      )}
      <p data-testid="health-poll" className={css.dim} {...tt('health-poll', { every: spanText(HEALTH_POLL_MS / 1000) })} />
    </section>
  );
}
