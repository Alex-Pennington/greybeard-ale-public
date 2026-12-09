// A service's own calls (station design v1.9; the core's docs/api.md, "identity_get,
// identity_set"). Each service whose table names an identity file has its own calls; while one
// is LISTEN ONLY (its table's listen_only_without_call, and no call in its file), the kiosk says
// so and asks for that service's call: on MAIN at startup, its box takes the keys at once (Esc
// leaves it, and MAIN's letters work again); on STATION and SETTINGS, `a` opens it. Which
// services have a file, their calls, LISTEN ONLY and the file's error all come from the core's
// services list (services_list `identity`, `addresses`, `listen_only`, `own_error`), never a name
// here. The call is saved through identity_set {service}, behind a typed confirm.

import { useEffect, useRef, useState } from 'react';
import { useFrame } from '../../state/context';
import css from '../../frame/frame.module.css';
import { t, tt } from '../../sheet';
import { askIdentitySet, callsOf } from './acts';
import { stationServices, worked, type ServiceRow, type StationServices } from '../../core/services';

export const listenOnly = () => t('listen-only.word');

export const listenUnknown = () => t('listen-only.unknown');
/** How long after the page loads the box may take the keys: "at startup", never mid-session. */
export const STARTUP_MS = 20_000;

/** The box takes the keys once per page load, at startup only, not on every return to MAIN. */
let tookKeys = false;
let loadedAt = Date.now();
/** Tests: a fresh page load. */
export function forgetCallPrompt(): void {
  tookKeys = false;
  loadedAt = Date.now();
}

/** The services worked whose table names an identity file: the ones with calls of their own. */
export function identityServices(s: StationServices): ServiceRow[] {
  return worked(s).filter((x) => x.identity);
}

/**
 * The LISTEN ONLY lines and, while one holds, the call box. `focusFirst`: take the keys when it
 * first shows. `onDone`: opened by a key (STATION, SETTINGS a), with a pick of the service.
 */
export function CallPrompt({ focusFirst, open = true, onDone }: { focusFirst: boolean; open?: boolean; onDone?: () => void }) {
  const { api, ask, say, state, dispatch } = useFrame();
  const sv = stationServices(state.radio.services);
  const ids = identityServices(sv);
  const lo = ids.filter((x) => x.listenOnly);
  const bad = ids.filter((x) => x.ownError);
  // The service the box sets: picked, else the first listen-only one, else the first with a file.
  const [pick, setPick] = useState('');
  const svc = ids.find((x) => x.service === pick) ?? lo[0] ?? ids[0];
  const [draft, setDraft] = useState<{ service: string; text: string } | null>(null);
  const revision = useRef(0);
  const box = useRef<HTMLInputElement>(null);
  const editing = draft !== null && draft.service === svc?.service;
  const showBox = open && !!svc && (lo.length > 0 || !!onDone || editing);
  const ownNow = svc && !svc.listenOnly ? svc.addresses.join(', ') : '';
  // A manually opened editor starts with the current identity until the operator enters a draft.
  const text = editing ? draft.text : onDone ? ownNow : '';
  useEffect(() => {
    if (showBox && focusFirst && !tookKeys) {
      // Only at startup: a service that turns listen only mid-session shows the box, and the
      // operator's keys stay where they are.
      tookKeys = true;
      if (Date.now() - loadedAt < STARTUP_MS) box.current?.focus();
    } else if (showBox && !focusFirst) box.current?.focus();
  }, [showBox, focusFirst]);
  // The services list failed: never nothing (independent review, item 5).
  if (!sv.known && !onDone) {
    return (
      <div className={css.panel} data-testid="call-prompt">
        <div className={`${css.panelTitle} ${css.errorText}`} data-testid="listen-only" {...tt('listen-only.unknown-why', { unknown: listenUnknown(), why: sv.why })} />
      </div>
    );
  }
  if (onDone && !svc) {
    return <div className={css.panel} data-testid="call-prompt"><div data-testid="call-prompt-none" className={css.dim} {...tt('call-prompt-none')} /></div>;
  }
  if (!lo.length && !bad.length && !onDone && !editing) return null;
  const reload = () => void api.services_list().then((r) => dispatch({ type: 'radio', services: r }));
  const go = () => {
    if (!svc) return;
    const calls = callsOf(text, svc.name);
    if (typeof calls === 'string') return say(t('call-prompt.not-set', { why: calls }), true);
    if (ownNow && calls.join(', ') === ownNow) return say(t('call-prompt.already', { name: svc.name, call: ownNow }));
    box.current?.blur();
    const savedRevision = revision.current;
    askIdentitySet(ask, api, svc, calls, (written) => {
      // Once the question closes, input can change while the core writes the identity.
      if (!written || revision.current === savedRevision) {
        setDraft(null);
        onDone?.();
      }
      reload();
    });
  };
  return (
    <div className={css.panel} data-testid="call-prompt">
      {lo.map((x) => (
        <div key={x.service} className={`${css.panelTitle} ${css.errorText}`} data-testid="listen-only" data-service={x.service} {...tt('listen-only', { word: listenOnly(), name: x.name })} />
      ))}
      {bad.map((x) => <div key={x.service} className={css.errorText} data-testid="own-error" {...tt('own-error', { name: x.name, error: x.ownError })} />)}
      {showBox && svc && (
        <>
          {ids.length > 1 && (
            <label data-text-id="call-prompt-service-label" data-testid="call-prompt-service-label" className={css.fieldLabel}>{t('call-prompt-service-label')}{' '}
              <select data-testid="f-call-service" aria-label={t('f-call-service.aria-label')} name="call_service" className={css.input} value={svc.service} onChange={(e) => {
                ++revision.current;
                setDraft(null);
                setPick(e.target.value);
              }}>
                {ids.map((x) => <option key={x.service} value={x.service}>{x.name}{x.listenOnly ? t('f-call-service.listen-only', { word: listenOnly() }) : ''}</option>)}
              </select>
            </label>
          )}
          <label data-text-id="call-prompt-call-label" data-testid="call-prompt-call-label" className={css.fieldLabel}>{t('call-prompt-call-label', { name: svc.name })}{' '}
            <input ref={box} data-testid="f-service-call" aria-label={t('f-service-call.aria-label', { name: svc.name })} name="service_call" className={css.input} style={{ width: '24ch' }} value={text} spellCheck={false} autoComplete="off"
              onChange={(e) => {
                ++revision.current;
                setPick(svc.service);
                setDraft({ service: svc.service, text: e.target.value.toUpperCase() });
              }}
              onKeyDown={(e) => { if (e.key === 'Enter' && !e.ctrlKey) { e.preventDefault(); go(); } }} />
          </label>
        </>
      )}
    </div>
  );
}
