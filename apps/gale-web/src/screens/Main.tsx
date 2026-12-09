// MAIN, the start screen. The layer's letter keys, as buttons, and gale-term's main view
// (tools/gale_term.py draw_main 1916-1936) from what the core serves:
//  - the Incoming panel, titled Scanning while the scanner is up (draw_incoming 1641-1690): the
//    call to this station with its SINAD and the caller's favourite name, else the scanner's
//    window, No radio or Idle and why;
//  - Received: the short messages (AMD) from the word log merged with the core's in box, AMD
//    marked as AMD (gale_term.py:1432-1446);
//  - the core's newest log line (gale_term.py:1698-1700);
//  - Contacts, on the right (docs/terminal-plan.md "Main grid", docs/gale-term.md "Contacts"):
//    the stations heard, the most recent first, last heard and best SINAD, favourites starred,
//    a favourite not heard yet last with -, from heard_stations (draw_contacts 1754-1780). It is
//    where the start screen shows the calls heard that were not to this station;
//  - Call, under Contacts (#11, draw_call): inactive, "no call in progress", until stage 6; under it
//    the ALE link line (stage 4, main/link.ts; docs/ale-link.md "MAIN's link line"): a link up, placed
//    here or answered, with its peer, channel, service and time, and its end with the reason, from
//    ale_calls (MIL-STD-188-141B A.5.5.3.4: alert the operator on the link; A.5.5.3.5, its end);
//  - the signal strip: CH, SINAD, SYNC (draw_signal 1801-1822);
//  - the receiver strip (station design v0.2, item 4), above the panels so the Station layer's
//    longer action bar never pushes it off a 1280x720 screen: the newest RX LOG line for each
//    radio the controller's table lists, coloured as RX LOG colours it (rx_log, a core ask).
// It reads only: word_feed every 2 s, rx_log every 2 s for each receiver (one line each; every
// 60 s while the core has no rx_log), heard_stations every 10 s for Contacts and the favourite
// names, ale_calls every 2 s for the ALE link line (every 60 s while the core has none), the in box
// when the core's received count moves, and the core log tailed with `after`.
// The scanner and health come from the frame's own reads (App.tsx), as the header's state word
// does.

import { useStationServices } from './radio/engineering';
import { Fragment, useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import { useFrame, useActions, type Action } from '../state/context';
import { inLayer, SCREENS } from '../screens';
import { radioState } from '../frame/radio-state';
import { usePolled, clockText, agoText } from './radio/common';
import { decodeSource, NO_HEADER } from './check';
import { contactRows, contactText, contactTitle, incomingPanel, logLineText, receivedRows, signalParts, type PanelRow } from './main/panels';
import css from '../frame/frame.module.css';
import own from './rxlog/rxlog.module.css';
import { availability, emptyWhy, lineText, listWhy, newestFirst, rxRows } from './rxlog/rx';
import { newestOfSlot, noDecoder, stripSlots, useReceiverStrip } from './main/strip';
import { toneClass } from './rxlog/RxLog';
import { CallPrompt } from './settings/Identity';
import { serviceName, worked } from '../core/services';
import { heardSlots, namesDecode, popupLines } from './decode';
import { whenText } from './msg/rows';
import { askTrim, trimLine } from './radio/trim';
import { useBackoffPolled } from './rxlog/poll';
import { aleView } from '../core/ale';
import { callRows, lastCallLayout, linkRows, type LinkRow, type LinkTone } from './main/link';
import { sheetKey, maybe } from './compose/keys';
import { layoutOf, t, textIdOf, tt } from '../sheet';

export const MAIN_FEED_MS = 2000;
export const MAIN_HEARD_MS = 10_000;
export const MAIN_LOG_MS = 2000;
export const MAIN_RX_MS = 2000;
/** A receiver's newest line older than this is old news: dim, with its age, never in its result's
 * colour, so a day-old failure does not read as the receiver failing now (a quiet park writes no line). */
export const MAIN_RX_OLD_S = 6 * 3600;
/** How often MAIN reads ale_calls for the ALE link line (a link comes up or drops within seconds; BOOK's rate). */
export const MAIN_ALE_MS = 2000;
/** The core log is read in pages of this many lines until the newest. */
export const LOG_PAGE = 500;

const TONE: Record<NonNullable<PanelRow['tone']>, string | undefined> = {
  incoming: css.failed, accent: css.screenId, error: css.errorText, dim: css.dim, idle: css.dim,
};

/** The newest core log line: the plain log, tailed with `after` (docs/api.md, log). */
function useNewestLog(read: (after: number) => Promise<{ ok: boolean; events?: unknown; last?: unknown }>, link: string) {
  const [line, setLine] = useState<unknown>(null);
  const after = useRef(0);
  const busy = useRef(false);
  useEffect(() => {
    let live = true;
    const tail = async () => {
      if (busy.current) return;
      busy.current = true;
      try {
        // Page through to the newest line; the log is oldest first.
        for (let n = 0; n < 50 && live; n++) {
          const r = await read(after.current);
          if (!r.ok || !Array.isArray(r.events)) return;
          const ev = r.events as unknown[];
          if (ev.length) setLine(ev[ev.length - 1]);
          const last = Number(r.last);
          if (Number.isFinite(last) && last > after.current) after.current = last;
          if (ev.length < LOG_PAGE) return;
        }
      } finally {
        busy.current = false;
      }
    };
    void tail();
    const t = setInterval(() => void tail(), MAIN_LOG_MS);
    return () => {
      live = false;
      clearInterval(t);
    };
  }, [read, link]);
  return line;
}

const LINK_TONE: Record<LinkTone, string | undefined> = {
  up: css.screenId, calling: undefined, ended: undefined, failed: css.errorText, none: css.dim,
};

/**
 * The Call panel (#11), gale-term's draw_call (tools/gale_term.py:1798) in its inactive shape:
 * `[ Call ]` inactive and "no call in progress" until stage 6. Stage 6 turns it into Active Call
 * (who, an MM:SS timer, quality, End Call); nothing feeds that yet. Under it, the ALE link line
 * (main/link.ts): a link up and its end, read from ale_calls; "no call in progress" is not drawn
 * while a link is up.
 */
export function CallPanel({ link = [] }: { link?: LinkRow[] }) {
  const up = link.some((r) => r.tone === 'up');
  // The layout that keeps the link on the strip: the route, then the calling lines or the last call (main/link.ts callRows).
  const stripLink = lastCallLayout();
  return (
    <div className={css.panel} data-testid="main-call" data-title={t('main-call-title')}>
      <div data-testid="main-call-title" className={css.panelTitle} {...tt('main-call-title')} />
      <div><span className={css.dim} data-testid="call-inactive" aria-disabled="true" {...tt('call-inactive')} /> <span data-testid="main-call-stage" className={css.dim} {...tt('main-call-stage')} /></div>
      {!up && !stripLink && <div className={css.dim} data-testid="call-none" {...tt('call-none')} />}
      <div data-testid="main-ale">
        {link.map((r, i) => <div key={i} className={LINK_TONE[r.tone]} data-testid={r.testid} data-text-id={textIdOf(r.text)}>{r.text}</div>)}
      </div>
    </div>
  );
}

export function Main() {
  const { api, ask, state, dispatch } = useFrame();
  const entries = SCREENS.filter((s) => s.key && inLayer(s, state.layer));
  const actions: Action[] = entries.map((s) => ({
    key: s.key!,
    // #9: the bar carries the plain words only; the rail keeps the code, and hovering shows both.
    // The Station layer's bar is long: with the codes it wrapped to five lines at 1280 px and
    // pushed the Received panel and the signal strip off the screen.
    label: s.label.replace(/\s*\(.*\)$/, ''),
    help: t('main-action-help', { label: s.label, help: s.help }),
    run: () => dispatch({ type: 'open', screen: s.id }),
  }));
  actions.push({ ...sheetKey('main', 'guide'), run: () => dispatch({ type: 'guide' }) });
  // The 15 s trim (v1.9 section 7): the line offers it, T asks.
  const station = useStationServices();
  const trim = trimLine(state.radio.scanner, station);
  if (trim) actions.push({ ...sheetKey('main', trim.active ? 'trim-off' : 'trim-on', { changes: true }), help: trim.help, run: () => askTrim(ask, api, !trim.active, () => undefined) });
  // Received: the picked row (by id, so a row arriving above never moves the pick) and the open decode.
  const [pickId, setPickId] = useState<string | null>(null);
  const [popupId, setPopupId] = useState<string | null>(null);
  // The trim is offered (the line below and T), and asked only on a key press, never by itself
  // (independent review nit: a question never opens on its own).

  const readFeed = useCallback(() => api.word_feed({ limit: 50 }), [api]);
  const readHeard = useCallback(() => api.heard_stations(200), [api]);
  const readInbox = useCallback(() => api.list({ dir: 'in', limit: 8 }), [api]);
  const readLog = useCallback((after: number) => api.log({ after, limit: LOG_PAGE }), [api]);
  // Each read starts again when the link comes up: the start screen is shown before the socket
  // opens, and a read sent then fails at once (not sent) instead of waiting for its next turn.
  const feed = usePolled(readFeed, MAIN_FEED_MS, state.link);
  const heard = usePolled(readHeard, MAIN_HEARD_MS, state.link);
  const inbox = usePolled(readInbox, 0, `${state.status?.received ?? ''}|${state.link}`);
  const log = useNewestLog(readLog, state.link);
  // One line per radio of the controller's table (strip.ts); a head the whole read did not reach is read on its own.
  const rx = useReceiverStrip(api, MAIN_RX_MS, state.link);
  // The ALE link line: a failed read keeps the last good one, as BOOK's panel reads it.
  const ale = useBackoffPolled(useCallback(() => api.ale_calls(), [api]), MAIN_ALE_MS, state.link);
  const aleSeen = aleView(ale.reply?.ok ? ale.reply : ale.last ?? ale.reply);
  const link = lastCallLayout() ? callRows(aleSeen) : linkRows(aleSeen);

  const now = Math.floor(Date.now() / 1000);
  const fd = feed.reply?.ok ? feed.reply : feed.last;
  const hd = heard.reply?.ok ? heard.reply : heard.last;
  const ib = inbox.reply?.ok ? inbox.reply : inbox.last;
  const rs = radioState(state.radio.scanner, state.radio.health);
  const panel = incomingPanel(rs, state.radio.scanner, fd, hd, now);
  const recv = receivedRows(fd, ib, now);
  const openRow = (r: (typeof recv)[number]) => {
    setPickId(r.id);
    if (r.source === decodeSource()) setPopupId(r.id);
    else if (r.source === 'MSG') dispatch({ type: 'open', screen: 'MSG-VIEW', msg: r.id });
  };
  const movePick = (by: number) => {
    if (!recv.length) return;
    const at = recv.findIndex((r) => r.id === pickId);
    setPickId(recv[at < 0 ? (by > 0 ? 0 : recv.length - 1) : Math.min(recv.length - 1, Math.max(0, at + by))].id);
  };
  const pickedRow = recv.find((r) => r.id === pickId);
  const popupRow = recv.find((r) => r.id === popupId && r.source === decodeSource());
  // With the details open Esc closes them and Enter opens the decode in MSG-VIEW; nothing else takes keys.
  useActions(popupRow ? [
    { ...sheetKey('main', 'decode-close'), closesBox: true, run: () => setPopupId(null) },
    { ...sheetKey('main', 'decode-view'), run: () => dispatch({ type: 'open', screen: 'MSG-VIEW', msg: popupRow.id }) },
  ] : [
    ...actions,
    { ...sheetKey('main', 'received-down'), bar: false, run: () => movePick(1) },
    { ...sheetKey('main', 'received-up'), bar: false, run: () => movePick(-1) },
    { ...sheetKey('main', 'received-open'), bar: false, run: () => { if (pickedRow) openRow(pickedRow); } },
  ]);
  const contacts = contactRows(hd);
  const sig = signalParts(state.radio.scanner, fd, state.radio.health);
  // A failed read keeps the last line; a core without rx_log says why.
  const rxAvail = availability(rx.last?.ok ? rx.last : rx.log ?? rx.last, 'rx_log');
  const slots = stripSlots(rx.status, rx.log?.ok ? rxRows(rx.log) : []);

  // The panels, by the id the sheet's layout names (main-left, main-right).
  const panels: Record<string, ReactNode> = {
    incoming: (
      <div className={css.panel} data-testid="main-incoming" data-title={panel.title}>
        <div data-testid="main-incoming-title" className={css.panelTitle} data-text-id={textIdOf(panel.title)}>{panel.title}</div>
        {panel.rows.map((r, i) => <div key={i} className={r.tone ? TONE[r.tone] : undefined} data-testid={r.testid} data-text-id={textIdOf(r.text)} title={r.title}>{r.text}</div>)}
      </div>
    ),
    received: (
      <div className={css.panel} data-testid="main-received">
        <div data-testid="main-received-title" className={css.panelTitle}>{t('main-received-title')}{recv.length ? t('main-received-title.count', { n: recv.length }) : ''}</div>
        {recv.length === 0 && <div data-testid="main-received-none" className={css.dim} {...tt('main-received-none')} />}
        {recv.length > 0 && <div className={css.dim} data-testid="main-received-hint" {...tt('main-received-hint')} />}
        {recv.map((r) => {
          const decode = r.source === decodeSource();
          // The new profile names a decode on its line: time, waveform, channel label, size (decode.ts).
          const heardLine = decode && r.heard && namesDecode() ? heardSlots(r.heard, { time: clockText(r.t).slice(0, 5) }) : null;
          return (
            <div key={r.id} data-testid={`recv-${r.source}`} data-id={r.id} data-selected={r.id === pickId ? 'true' : 'false'} aria-selected={r.id === pickId}
              className={r.id === pickId ? css.selRow : undefined} onClick={() => setPickId(r.id)} onDoubleClick={() => openRow(r)}>
              {heardLine !== null ? <span data-testid="main-received-heard" {...tt('main-received-heard', heardLine)} /> : (
                <>
                  {t('main-received-time', { time: clockText(r.t).slice(0, 5) })} {decode && r.from.toUpperCase() === 'UNKNOWN' ? <span className={css.dim} data-testid="no-header">{NO_HEADER.mark}</span> : r.from.slice(0, 12)} <b>{maybe(`main-received-source.${r.source}`) ?? r.source}</b>{' '}
                  {decode
                    ? <button data-testid="main-received-chip" type="button" className={css.chip} onClick={() => dispatch({ type: 'open', screen: 'MSG-VIEW', msg: r.id })}>{r.what}</button>
                    : r.what}
                </>
              )}
            </div>
          );
        })}
        {popupRow && (
          <div role="dialog" className={css.panel} data-testid="main-decode" data-id={popupRow.id}>
            {popupLines(popupRow.id, popupRow.heard, popupRow.service ? serviceName(station, popupRow.service) : '', whenText(popupRow.t)).map((l) => (
              <div key={l.key} data-testid={`main-decode-${l.key}`} data-text-id={textIdOf(l.text)} className={l.key === 'title' ? css.panelTitle : undefined}>{l.text}</div>
            ))}
            <div data-testid="main-decode-buttons">
              <button type="button" data-testid="main-decode-view" className={css.chip} onClick={() => dispatch({ type: 'open', screen: 'MSG-VIEW', msg: popupRow.id })}>{sheetKey('main', 'decode-view').label}</button>{' '}
              <button type="button" data-testid="main-decode-close" className={css.chip} onClick={() => setPopupId(null)}>{sheetKey('main', 'decode-close').label}</button>
            </div>
          </div>
        )}
        <div className={css.dim} data-testid="main-log" {...tt('main-log', { line: log ? logLineText(log) : t('compose-dash') })} />
      </div>
    ),
    contacts: (
      <div className={css.panel} data-testid="main-contacts">
        <div data-testid="main-contacts-title" className={css.panelTitle}>{t('main-contacts-title')}{hd?.source ? t('main-contacts-title.source', { source: String(hd.source) }) : ''}{contacts.length > 0 && t('main-contacts-title.sinad')}</div>
        {contacts.length === 0 && <div data-testid="main-contacts-none" className={css.dim} {...(hd ? tt('main-contacts-none') : tt('main-contacts-none.reading'))} />}
        {contacts.map((c) => (
          <div key={c.address} data-testid="contact" title={contactTitle(c, now)}>
            {c.favourite ? t('main-contact.star') : t('main-contact.no-star')}<b>{c.address.slice(0, 12)}</b> {contactText(c, now)}{c.name ? t('main-contact.name', { name: c.name }) : ''}
          </div>
        ))}
      </div>
    ),
    call: <CallPanel link={link} />,
  };

  return (
    <section className={`${css.screen} ${css.tight}${state.link === 'up' ? '' : ` ${css.stale}`}`} data-testid="screen-MAIN">
      <h1 data-testid="main-title" className={css.h1} {...tt(state.layer === 'operate' ? 'main-title.operate' : 'main-title.station')} />
      {/* Station design v1.9: LISTEN ONLY, and a service's call asked for at startup. */}
      {/* The services worked beside it (services_list); LISTEN ONLY and the identity error are CallPrompt's. */}
      {station.known && (
        <p data-text-id="main-services" className={css.inline} data-testid="main-services">{t('main-services')}<b>{worked(station).map((x) => x.name).join(', ') || t('main-services.none')}</b></p>
      )}
      <CallPrompt focusFirst />
      {state.layer === 'operate' ? (
        <p data-testid="main-hint-operate">{t('main-hint-operate.send')}<b {...tt('main-hint-operate.compose-key')} />{t('main-hint-operate.or')}<b {...tt('main-hint-operate.compose-fkey')} />{t('main-hint-operate.received')}<b {...tt('main-hint-operate.received-key')} />{t('main-hint-operate.outbox')}<b {...tt('main-hint-operate.outbox-key')} />{t('main-hint-operate.details')}<b {...tt('main-hint-operate.details-key')} />{t('main-hint-operate.end')}</p>
      ) : (
        <p data-testid="main-hint-station">{t('main-hint-station.lead')}<b {...tt('main-hint-station.key')} />{t('main-hint-station.tail')}</p>
      )}
      {trim && <p data-testid="main-trim" className={trim.offer ? css.tNew : undefined}>{trim.text}</p>}
      <div className={own.strip} data-testid="main-rx">
        {slots.length === 0 && rxAvail.ok && <div className={css.dim} data-testid="main-rx-none">{emptyWhy(rx.log) || noDecoder()}</div>}
        {slots.length === 0 && !rxAvail.ok && <div className={css.dim} data-testid="main-rx-none" {...tt('main-rx-none.unavailable', { why: rxAvail.why })} />}
        {slots.map((sl) => {
          const l = rxAvail.ok ? newestOfSlot(rx, sl, newestFirst) : null;
          const age = l ? now - Date.parse(l.t) / 1000 : NaN;
          const old = Number.isFinite(age) && age > MAIN_RX_OLD_S;
          const text = !rxAvail.ok ? t('main-rx-none.unavailable', { why: rxAvail.why })
            // A receiver whose rx_log has no stream has no decoder writing for it: said so, never by name.
            : l ? `${old ? t('main-rx-old', { ago: agoText(age).replace(/ ago$/, '') }) : ''}${lineText(l)}${listWhy(l) ? t('main-rx-why', { why: listWhy(l) }) : ''}`
              : emptyWhy(rx.log) || noDecoder();
          return (
            <div key={sl.key} data-testid={`main-rx-${sl.key}`} className={rxAvail.ok && l && !old ? toneClass(l) : css.dim}>
              <b>{sl.label}</b> {text}
            </div>
          );
        })}
      </div>
      <div className={css.panes}>
        {/* The left column: Incoming, then Received (the design's Messages). The columns' order is the sheet's. */}
        <div>{layoutOf('main-left').map((id) => <Fragment key={id}>{panels[id]}</Fragment>)}</div>
        {/* The right column: Contacts, then Call (docs/gale-term.md "Call / Active Call"). */}
        <div>{layoutOf('main-right').map((id) => <Fragment key={id}>{panels[id]}</Fragment>)}</div>
      </div>
      <div className={css.signal} data-testid="main-signal">
        {layoutOf('main-signal').map((id) => sig.find((p) => p.testid === id)).filter((p): p is (typeof sig)[number] => p !== undefined).map((p) => <span key={p.testid} data-testid={p.testid} data-text-id={textIdOf(p.text)} title={p.title} className={p.tone ? TONE[p.tone === 'accent' ? 'accent' : p.tone] : undefined}>{p.text}</span>)}
      </div>
    </section>
  );
}
