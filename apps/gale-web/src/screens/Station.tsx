// STATION, This station (review N6): the station's call and fingerprint, from the core's
// station_card (a read: without `out` it writes nothing). Right after first start it opens by
// itself and keeps the fingerprint on screen until the operator moves on (Enter); after that it
// is on the rail and on `i` from the start screen. The card text is never drawn.
//
// Station settings control (core asks 25 and 30; station design v1.9, "Only host plumbing"): the
// station group's rows from settings_list follow the card, the call among them, each set with
// Enter by its gate (the call: confirm, typed). A row the core says is locked is shown and never
// sent. Then each service's own calls (v1.9; the core's services list): one row per service whose
// table names an identity file, LISTEN ONLY while it has none, its file's error, and `a` to set
// one (identity_set {service}).

import { useCallback, useEffect, useRef, useState } from 'react';
import { useActions, useFrame, type Action } from '../state/context';
import { keyWords, t, textIdOf, tt } from '../sheet';
import { act } from './settings/keytab';
import css from '../frame/frame.module.css';
import { moveActions } from './msg/common';
import { askSet } from './settings/acts';
import { SETTINGS_POLL_MS, SettingDetail, SettingEditor, SettingTable, useSettingsList } from './settings/parts';
import { availability, canonKey, lockedWhy, settingsOf, type Setting } from './settings/rows';
import { CallPrompt, identityServices, listenUnknown } from './settings/Identity';
import { stationServices } from '../core/services';
import { useBackoffPolled } from './rxlog/poll';
import { safeText } from './rxlog/rx';
import { dayTimeText } from './radio/common';
import type { CoreReply } from '../core/types';
import { keyingFit, keyingWords } from '../frame/fit';

/** The call's own row in the settings table (the core's key, docs/api.md 6397d05). */
export const CALL_KEY = 'station';

/**
 * keying_settings' object (ask 36) as lines: what gale-key reads. Every value through safeText; the
 * object carries no frequency, and a value that looked like one would not be drawn.
 */
export function keyingLines(r: CoreReply | null): { key: string; label: string; value: string }[] {
  const k = r?.ok && r.keying && typeof r.keying === 'object' ? (r.keying as Record<string, unknown>) : null;
  if (!k) return [];
  const yn = (v: unknown) => (v === true ? t('keying-yn.yes') : v === false ? t('keying-yn.no') : '?');
  return [
    { key: 'ptt_line', label: t('keying-label.ptt-line'), value: k.ptt_line === null || k.ptt_line === undefined || k.ptt_line === '' ? t('keying-value.ptt-unset') : safeText(k.ptt_line) },
    { key: 'cat_ptt', label: t('keying-label.cat-ptt'), value: yn(k.cat_ptt) },
    { key: 'engineering_readouts', label: t('keying-label.readouts'), value: yn(k.engineering_readouts) },
    { key: 'station', label: t('keying-label.station'), value: safeText(k.station ?? '?') },
    { key: 'updated_at', label: t('keying-label.written'), value: dayTimeText(k.updated_at) },
  ];
}

/** What STATION g says after its three reads: settings, services (their calls), keying file (walk defect 14). */
export function readAgainText(got: (CoreReply | null)[]): string {
  const names = [t('station-read.settings'), t('station-read.services'), t('station-read.keying')];
  const bad = got.map((r, i) => (r !== null && !r.ok ? t('station-read.bad', { name: names[i], err: String(r.error ?? t('settings.no-reply')) }) : null)).filter(Boolean);
  if (!bad.length) return t('station-read.ok');
  return t('station-read.some', { bad: bad.join(', ') });
}

export function Station() {
  const { api, ask, dispatch, say, state } = useFrame();
  const fresh = state.firstStart;
  const [card, setCard] = useState<{ station: string; fingerprint: string } | null>(null);
  const [error, setError] = useState('');
  const live = useRef(true);

  useEffect(() => {
    live.current = true;
    api.station_card().then((r) => {
      if (!live.current) return;
      if (r.ok) setCard({ station: String(r.station ?? ''), fingerprint: String(r.fingerprint ?? '') });
      else setError(t('station-error', { err: String(r.error ?? t('settings.no-reply')) }));
    });
    return () => {
      live.current = false;
    };
  }, [api]);

  const sets = useSettingsList(api, 'station', state.link);
  const setReply = sets.reply?.ok ? sets.reply : sets.last;
  const all = settingsOf(setReply);
  const callRow = all.find((r) => canonKey(r.key) === CALL_KEY);
  const rows = all;
  // The pick by the row's key, never its place: a row added or dropped by the core moves nothing.
  const [selKey, setSelKey] = useState<string | null>(null);
  const sel = selKey === null ? -1 : rows.findIndex((r) => r.key === selKey);
  const setSel = (i: number) => setSelKey(rows[i]?.key ?? null);
  const [calls, setCalls] = useState(false);
  const sv = stationServices(state.radio.services);
  const ids = identityServices(sv);
  const keying = useBackoffPolled(useCallback(() => api.keying_settings(), [api]), SETTINGS_POLL_MS, state.link);
  const keyRows = keyingLines(keying.reply?.ok ? keying.reply : keying.last);
  const keyAvail = availability(keying.reply, 'keying_settings');
  // Where the station keys some other way than through gale-key, the radio table says how (frame/fit.ts).
  const keyFit = keyingFit(state.radio.receivers, state.status);
  const [edit, setEdit] = useState<{ s: Setting; value: string } | null>(null);
  useEffect(() => {
    if (edit) document.querySelector<HTMLElement>('[data-first="1"]')?.focus();
  }, [edit?.s.key]);
  const open = (r: Setting | undefined) => {
    if (!r) return say(t('station-say.pick'), true);
    if (r.locked) return say(t('book-say.locked', { label: r.label, why: r.why || lockedWhy() }), true);
    // A row with `call` is set by that call (docs/api.md, 6397d05).
    if (r.type === 'action') {
      if (/identity_set/.test(r.call)) return setCalls(true);
      if (/cipher_/.test(r.call)) {
        dispatch({ type: 'open', screen: 'KEYS' });
        return say(t('station-say.cipher'));
      }
      return say(t('station-say.set-with', { label: r.label, call: r.call || t('settings.its-own-call') }), true);
    }
    setEdit({ s: r, value: r.value });
  };
  const save = () => {
    if (!edit) return;
    const v = edit.s.type === 'call' ? edit.value.trim().toUpperCase() : edit.value.trim();
    if (v === edit.s.value) return say(t('station-say.already', { label: edit.s.label, value: v || t('station-say.empty') }));
    setEdit(null);
    askSet(ask, api, edit.s, v, () => void sets.load(), say);
  };

  // Walk defect 14: g says what it read, and what it could not, as the other screens' g does.
  const readAgain = async () => {
    say(t('station-say.reading'));
    const got = await Promise.all([sets.load(), api.services_list().then((r) => { dispatch({ type: 'radio', services: r }); return r; }), keying.load()]);
    say(readAgainText(got), got.some((r) => r !== null && !r.ok));
  };
  const moveOn = () => {
    dispatch({ type: 'firstStart', done: null });
    dispatch({ type: 'main' });
  };
  const actions: Action[] = fresh
    ? [act('station', 'done', moveOn)]
    : calls ? [
      act('station', 'close', () => setCalls(false)),
    ] : edit ? [
      act('station', 'set', save, { changes: true }),
      act('station', 'close', () => setEdit(null)),
    ] : [
      act('station', 'change', () => open(rows[sel]), { changes: true }),
      act('station', 'service-call', () => setCalls(true), { changes: true }),
      act('station', 'reread', () => void readAgain()),
      act('station', 'back', () => dispatch({ type: 'back' })),
      ...moveActions(sel, rows.length, setSel),
    ];
  useActions(actions);
  const avail = availability(sets.reply ?? setReply, 'settings_list');

  const fp = card?.fingerprint || fresh?.fingerprint || '';
  return (
    <section className={state.link === 'up' ? css.screen : `${css.screen} ${css.stale}`} data-testid="screen-STATION">
      <h1 data-testid="station-title" className={css.h1} {...tt('station-title')} />
      {fresh && <p data-testid="station-fresh">{t('station-fresh.pre')}<b>{fresh.call}</b>{t('station-fresh.post')}</p>}
      {error && <p data-testid="station-error" className={css.errorText}>{error}</p>}
      <table className={css.shown}>
        <tbody>
          <tr><th data-testid="station-call-label" {...tt('station-call-label')} /><td><span data-testid="station-call">{card?.station || fresh?.call || state.status?.station || '?'}</span>
            {callRow?.locked && <span className={css.dim} data-testid="station-call-locked" {...tt('station-call-locked', { why: callRow.why ? t('station-call-locked.why', { why: callRow.why }) : '' })} />}</td></tr>
          {!sv.known && <tr><th data-testid="station-service-calls-label" {...tt('station-service-calls-label')} /><td data-testid="station-service-calls" {...tt('station-service-calls', { unknown: listenUnknown(), why: sv.why })} /></tr>}
          {ids.map((x) => (
            <tr key={x.service}><th data-testid="station-service-call-label" {...tt('station-service-call-label', { name: x.name })} /><td data-testid="station-service-call" data-service={x.service}>{x.listenOnly ? t('station-service-call.listen-only') : x.addresses.join(', ') || t('act.none')}</td></tr>
          ))}
          <tr><th data-testid="station-fingerprint-label" {...tt('station-fingerprint-label')} /><td data-testid="station-fingerprint">{fp || '?'}</td></tr>
        </tbody>
      </table>
      <p data-testid="station-fingerprint-hint" {...tt('station-fingerprint-hint')} />
      {fresh?.next && <p className={css.dim} data-testid="station-next" {...tt('act.core-says', { warning: fresh.next })} />}
      {fresh && <p data-testid="station-enter-hint">{t('station-enter-hint.pre')}<b>{keyWords('screens', 'STATION').key}</b>{t('station-enter-hint.post')}</p>}
      {!fresh && (calls ? <CallPrompt focusFirst={false} onDone={() => setCalls(false)} /> : ids.filter((x) => x.ownError).map((x) => <p key={x.service} className={css.errorText} data-testid="own-error" {...tt('own-error', { name: x.name, error: x.ownError })} />))}
      {!fresh && edit && <SettingEditor s={edit.s} value={edit.value} onChange={(value) => setEdit({ ...edit, value })} onEnter={save} />}
      {!fresh && !avail.ok && !setReply && <p className={css.dim} data-testid="station-why">{avail.why}</p>}
      {!fresh && rows.length > 0 && (
        <SettingTable testid="station-rows" rows={rows} sel={sel} withGroup={false} groupLabel={(g) => g}
          onSelect={setSel} onOpen={(i) => { setSel(i); open(rows[i]); }} empty={t('station-rows.empty')} />
      )}
      {!fresh && <SettingDetail s={sel >= 0 ? rows[sel] : undefined} />}
      {!fresh && !keyFit.viaGaleKey && (
        <div data-testid="station-keying-how">
          <h2 data-testid="station-keying-how-title" className={css.panelTitle} {...tt('station-keying-how-title')} />
          <p data-testid="station-keying-words" data-text-id={textIdOf(keyingWords(keyFit))}>{keyingWords(keyFit)}</p>
        </div>
      )}
      {!fresh && keyFit.viaGaleKey && (
        <div data-testid="station-keying">
          <h2 data-testid="station-keying-title" className={css.panelTitle} {...tt('station-keying-title')} />
          {keyRows.length ? (
            <table className={css.shown}>
              <tbody>
                {keyRows.map((k) => <tr key={k.key} data-testid={`keying-${k.key}`}><th data-testid="keying-label">{k.label}</th><td data-testid="keying-value">{k.value}</td></tr>)}
              </tbody>
            </table>
          ) : <p data-testid="station-keying-why" className={css.dim}>{keyAvail.why || t('settings.reading')}</p>}
          <p data-testid="station-keying-note" className={css.dim} {...tt('station-keying-note')} />
        </div>
      )}
    </section>
  );
}
