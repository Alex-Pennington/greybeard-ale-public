// MSG-REPORTS, Reports (spec gale-term-mm-bbs-screens.md v1.2 section 3; gale-term reports_key
// as built; docs/api.md report). A Station screen (spec section 8). `report` reads only
// (calls.ts W2_READS).
//
// Pick the first and last day (UTC) and the lines per page, then 1 station log, 2 COMTRAFSTAT or
// 3 COMTRAFICSUM. A date is typed as YYYY-MM-DD or moved in place: Up a day earlier, Down a day
// later, PgUp and PgDn a month, the wheel one day per notch (up earlier, as gale-term's), or a
// click on the month grid beside it. COMTRAFICSUM opens the core's draft in MSG-COMPOSE, to be
// checked and sent like any message after its own question: nothing is sent from here.
//
// e (export) writes the report shown to the station's export folder, through the core's
// report_export (appliance-core 80f5721), at once: it writes only inside the core's own export
// area and changes nothing in the store (calls.ts DIRECT, screens/msg/direct.ts).

import { useEffect, useRef, useState } from 'react';
import { useActions, useFrame, type Action } from '../../state/context';
import css from '../../frame/frame.module.css';
import { doReportExport } from './direct';
import { REPORTS_KEYS } from './keys';
import { keysOf, t, tt } from '../../sheet';
import { errText } from './text';
import { useRemembered } from './MsgList';

/** The three reports; each key is the key table's (msg-reports) and each label the sheet's (report-<kind>). */
export const REPORT_KINDS = [
  { get key() { return keysOf('msg-reports').station_log.key as string; }, kind: 'station_log', get label() { return t('report-station_log'); } },
  { get key() { return keysOf('msg-reports').comtrafstat.key as string; }, kind: 'comtrafstat', get label() { return t('report-comtrafstat'); } },
  { get key() { return keysOf('msg-reports').comtrafsum.key as string; }, kind: 'comtrafsum', get label() { return t('report-comtrafsum'); } },
] as const;
type Kind = (typeof REPORT_KINDS)[number]['kind'];

/** The core takes 10 to 200 lines per page (docs/api.md report). */
export const LINES_MIN = 10;
export const LINES_MAX = 200;

/**
 * What COMTRAFICSUM's RECEIVED leaves out (walk defect 7, by design in the core): it counts in-box
 * messages the core read as traffic (state received, src/api_inbox.cpp comtrafsum). Modem decodes,
 * stored whole with no content check, are not traffic yet, so they are in no count; INBOX lists
 * them. The screen says so rather than changing what the core counts.
 */
export const comtrafsumNote = (): string => t('report-note');

export const nothingToExport = (): string => t('reports-nothing-to-export');

const DAY = /^\d{4}-\d{2}-\d{2}$/;

/** A real UTC day as YYYY-MM-DD, or null. */
export function parseDay(v: string): Date | null {
  if (!DAY.test(v)) return null;
  const d = new Date(`${v}T00:00:00Z`);
  return Number.isNaN(d.getTime()) || d.toISOString().slice(0, 10) !== v ? null : d;
}

const ymd = (d: Date) => d.toISOString().slice(0, 10);

/** The day moved by days, or by months (the day kept, or the month's last). An unreadable day moves from today. */
export function shiftDay(v: string, days: number, months = 0): string {
  const d = parseDay(v) ?? new Date(`${ymd(new Date())}T00:00:00Z`);
  if (months) {
    const y = d.getUTCFullYear();
    const m = d.getUTCMonth() + months;
    const last = new Date(Date.UTC(y, m + 1, 0)).getUTCDate();
    return ymd(new Date(Date.UTC(y, m, Math.min(d.getUTCDate(), last))));
  }
  return ymd(new Date(d.getTime() + days * 86_400_000));
}

/** The month of a day as weeks of day numbers, Monday first; 0 is outside the month. */
export function monthGrid(v: string): number[][] {
  const d = parseDay(v);
  if (!d) return [];
  const y = d.getUTCFullYear();
  const m = d.getUTCMonth();
  const lead = (new Date(Date.UTC(y, m, 1)).getUTCDay() + 6) % 7;
  const n = new Date(Date.UTC(y, m + 1, 0)).getUTCDate();
  const cells = [...Array(lead).fill(0), ...Array.from({ length: n }, (_, i) => i + 1)];
  while (cells.length % 7) cells.push(0);
  return Array.from({ length: cells.length / 7 }, (_, i) => cells.slice(i * 7, i * 7 + 7));
}

interface Shown {
  kind: Kind;
  title: string;
  from: string;
  to: string;
  pages: string[];
}

export function Reports() {
  const { api, dispatch, state, say } = useFrame();
  const today = ymd(new Date());
  const [from, setFrom] = useRemembered('reports.from', `${today.slice(0, 8)}01`);
  const [to, setTo] = useRemembered('reports.to', today);
  const [per, setPer] = useRemembered('reports.per', '60');
  const [shown, setShown] = useRemembered<Shown | null>('reports.shown', null);
  const [focus, setFocus] = useState<'from' | 'to' | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const live = useRef(true);
  const out = useRef<HTMLPreElement>(null);
  const fromRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    live.current = true;
    return () => {
      live.current = false;
    };
  }, []);

  const run = async (k: (typeof REPORT_KINDS)[number]) => {
    const f = parseDay(from.trim());
    const l = parseDay(to.trim());
    const n = Number(per.trim());
    const why = !f ? t('reports-why.first') : !l ? t('reports-why.last')
      : from.trim() > to.trim() ? t('reports-why.order')
        : !Number.isInteger(n) || n < LINES_MIN || n > LINES_MAX ? t('reports-why.lines', { min: LINES_MIN, max: LINES_MAX }) : '';
    if (why) {
      setError(why);
      say(t('reports-say-problem', { label: k.label, why }), true);
      return;
    }
    setBusy(true);
    const r = await api.report({ kind: k.kind, from: from.trim(), to: to.trim(), lines_per_page: n });
    if (!live.current) return;
    setBusy(false);
    if (!r.ok) {
      setError(t('reports-say-problem', { label: k.label, why: errText(r) }));
      say(t('reports-say-problem', { label: k.label, why: errText(r) }), true);
      return;
    }
    setError('');
    const text = String(r.text ?? '');
    if (k.kind === 'comtrafsum') {
      // The core's draft opens in MSG-COMPOSE; nothing is sent from here.
      const d = r.draft && typeof r.draft === 'object' ? (r.draft as Record<string, unknown>) : { text };
      dispatch({
        type: 'open', screen: 'MSG-COMPOSE',
        draft: {
          template: String(d.template ?? 'FREE_FORM') || 'FREE_FORM',
          prec: d.prec ? String(d.prec) : undefined,
          subject: d.subject ? String(d.subject) : '',
          text: String(d.text ?? text).replace(/\r/g, ''),
        },
      });
      say(t('reports-say-draft', { note: comtrafsumNote() }));
      return;
    }
    const pages = Array.isArray(r.pages) && r.pages.length ? (r.pages as unknown[]).map((p) => String(p ?? '')) : [text];
    setShown({ kind: k.kind, title: k.label, from: String(r.from ?? from), to: String(r.to ?? to), pages });
    out.current?.scrollTo?.({ top: 0 });
  };

  const scroll = (pages: number) => {
    const p = out.current;
    if (p) p.scrollTop += pages * Math.max(1, p.clientHeight - 20);
  };

  const actions: Action[] = [
    ...REPORT_KINDS.map((k): Action => ({ key: k.key, label: k.label, help: t(`reports-help-${k.kind}`, { label: k.label, note: comtrafsumNote().replace(/\.$/, '') }), run: () => void run(k) })),
    {
      ...REPORTS_KEYS.export,
      run: (k) => (shown ? void doReportExport(api, k, { kind: shown.kind, from: shown.from, to: shown.to }, say) : say(nothingToExport(), true)),
    },
    { ...REPORTS_KEYS.days, run: () => fromRef.current?.focus() },
    { ...REPORTS_KEYS.pageDown, bar: false, run: () => scroll(1) },
    { ...REPORTS_KEYS.pageUp, bar: false, run: () => scroll(-1) },
    { ...REPORTS_KEYS.back, run: () => dispatch({ type: 'back' }) },
  ];
  useActions(actions);

  const hover = (help: string | null) => dispatch({ type: 'hover', help });
  const dayField = (which: 'from' | 'to', label: string, value: string, set: (v: string) => void) => {
    const move = (days: number, months = 0) => set(shiftDay(value.trim(), days, months));
    return (
      <label style={{ display: 'contents' }}>
        <span data-testid="reports-day-label" className={css.fieldLabel}>{label}</span>
        <input ref={which === 'from' ? fromRef : undefined} className={css.input} style={{ width: '12ch' }} data-testid={`r-${which}`} aria-label={label} name={which} value={value}
          spellCheck={false} autoComplete="off" maxLength={10} aria-invalid={parseDay(value.trim()) === null}
          onChange={(e) => set(e.target.value)}
          onFocus={() => { setFocus(which); hover(t('reports-day-help', { label })); }}
          onBlur={() => hover(null)}
          onKeyDown={(e) => {
            const step = { ArrowUp: [-1, 0], ArrowDown: [1, 0], PageUp: [0, -1], PageDown: [0, 1] }[e.key];
            if (step && !e.ctrlKey && !e.altKey && !e.metaKey) {
              e.preventDefault();
              move(step[0], step[1]);
            } else if (e.key === 'Enter') {
              e.preventDefault();
              e.currentTarget.blur();
            }
          }}
          onWheel={(e) => {
            if (e.ctrlKey || e.deltaY === 0) return;
            move(e.deltaY < 0 ? -1 : 1);
          }} />
      </label>
    );
  };
  const gridDay = focus === 'to' ? to : from;
  const grid = focus ? monthGrid(gridDay.trim()) : [];
  const gd = parseDay(gridDay.trim());

  return (
    <section className={state.link === 'up' ? css.screen : `${css.screen} ${css.stale}`} data-testid="screen-MSG-REPORTS">
      <h1 data-testid="reports-title" className={css.h1} {...tt('reports-title')} />
      <div style={{ display: 'flex', gap: '4ch', alignItems: 'flex-start' }}>
        <div data-testid="reports-form" className={css.form} style={{ gridTemplateColumns: '18ch auto' }}>
          {dayField('from', t('r-from'), from, setFrom)}
          {dayField('to', t('r-to'), to, setTo)}
          <label style={{ display: 'contents' }}>
            <span data-testid="reports-lines-label" className={css.fieldLabel} {...tt('r-per')} />
            <input className={css.input} style={{ width: '6ch' }} data-testid="r-per" aria-label={t('r-per')} name="lines_per_page" value={per} inputMode="numeric" maxLength={3}
              onChange={(e) => setPer(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && (e.preventDefault(), e.currentTarget.blur())}
              onFocus={() => { setFocus(null); hover(t('r-per.help', { min: LINES_MIN, max: LINES_MAX })); }} onBlur={() => hover(null)} />
          </label>
        </div>
        {grid.length > 0 && gd && (
          <table className={css.list} style={{ width: 'auto' }} data-testid="r-grid" onMouseDown={(e) => e.preventDefault()}>
            <caption data-testid="r-grid-caption" className={css.dim} {...tt('r-grid-caption', { month: gd.toLocaleString('en-GB', { month: 'long', year: 'numeric', timeZone: 'UTC' }), which: t(focus === 'to' ? 'r-grid-caption.last' : 'r-grid-caption.first') })} />
            <thead><tr>{[0, 1, 2, 3, 4, 5, 6].map((d) => <th data-testid="r-grid-head-day" key={d} {...tt(`r-grid-day-${d}`)} />)}</tr></thead>
            <tbody>
              {grid.map((w, i) => (
                <tr key={i}>
                  {w.map((n, j) => (
                    <td key={j} className={n === gd.getUTCDate() ? css.selRow : undefined} data-testid={n ? `r-day-${n}` : undefined}
                      onClick={() => n && (focus === 'to' ? setTo : setFrom)(`${gridDay.trim().slice(0, 8)}${String(n).padStart(2, '0')}`)}>
                      {n ? String(n).padStart(2, ' ') : ''}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
      <p className={css.dim} data-testid="report-note" data-text-id="report-note">{comtrafsumNote()}</p>
      {error && <p className={css.errorText} data-testid="report-error" data-text-id="reports-error">{error}</p>}
      {busy && <p data-testid="reports-asking" className={css.dim} {...tt('msg.asking')} />}
      {shown && (
        <>
          <p className={css.panelTitle} data-testid="report-title" {...tt('report-title', { title: shown.title, span: shown.kind === 'comtrafstat' ? t('report-title.now') : t('report-title.span', { from: shown.from, to: shown.to }), pages: shown.pages.length })} />
          <pre ref={out} className={css.pane} data-testid="report-out" data-text-id="core">
            {shown.pages.map((p, i) => (i ? `\n${t('report-page-break', { n: i + 1, of: shown.pages.length })}\n` : '') + p.replace(/\r/g, '').replace(/\n+$/, '')).join('')}
          </pre>
        </>
      )}
    </section>
  );
}
