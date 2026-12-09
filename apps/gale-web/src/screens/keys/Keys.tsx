// KEYS, Keymasters and cards: the member's choice of whose key tapes this box takes, as gale-term's
// keymaster screen (tools/gale_term.py keymasters_open, keymaster_lines, keymaster_accept_start,
// keymaster_refuse_start; 3532-3583, 3862-3892) and docs/api.md "Choosing keymasters". The core's
// guide page for it is KEYS ("Cards, keymasters and key tapes"), so `?` opens that page.
//  - rally_status's summary, then the keymasters: undecided first, then accepted, then refused,
//    each with its fingerprint (keymaster_list); then the cards held (cards_list).
//  - a: accept the picked station. The fingerprint read to the member is typed here, never filled
//    in from the list, and how it was checked is picked (by voice, in person); then one question
//    naming the one station; then keymaster_accept.
//  - x: refuse the picked station, after one question (keymaster_refuse).
//  - c: check the picked card by the fingerprint read by voice, after one question (card_check,
//    keymaster N: never an acceptance).
// Nothing here is traffic; nothing is sent.
//
// The key tape and the cipher slot (core ask 31; station design v1.9, "Only host plumbing": both
// are operator, behind a typed confirm; screens/settings/acts.ts). The core's own calls, in its
// docs/api.md shapes ("Net keys", "The cipher slot"):
//  - L loads a tape from its text (key_import), pasted in a box that never shows it;
//  - O opens a sealed tape from a stored message's id, or its pasted text (key_open);
//  - Z wipes one key (its indicator) or a whole tape (key_zeroize), the indicator typed again;
//  - I installs a cipher module from a folder (cipher_install); R takes it out (cipher_remove).
// The keys held come from keys_list, the slot from cipher_status.
// Each key held (keys_list) and each key now (rally_status keys_now) shows the core's CNSA 2.0
// label beside it, `compliance` as the core words it (docs/api.md "Net keys"). It blocks nothing.

import { useCallback, useEffect, useRef, useState } from 'react';
import { useActions, useFrame, type Action } from '../../state/context';
import css from '../../frame/frame.module.css';
import { MsgList, type Column } from '../msg/MsgList';
import { moveActions } from '../msg/common';
import { askAccept, askCardCheck, askRefuse, howText, keyRows, type KeyRow } from './acts';
import type { CoreReply } from '../../core/types';
import { fingerprintProblem, typedOnly } from './fingerprint';
import { hidePaths } from '../../core/paths';
import { askCipherInstall, askCipherRemove, askKeyImport, askKeyOpen, askKeyZeroize } from '../settings/acts';
import { safeText } from '../rxlog/rx';
import { keyDef } from '../bbs/keydef';
import { layoutOf, t, tt } from '../../sheet';

/** A key in words: its indicator, then its net and the core's CNSA 2.0 label, as given. */
export function keyText(k: Record<string, unknown> | null | undefined): string {
  const beside = [k?.net, k?.compliance].filter((x) => x !== undefined && x !== null && x !== '').map(safeText).join(', ');
  return `${safeText(k?.indicator ?? k?.name)}${beside ? t('keys.key-beside', { beside }) : ''}`;
}

type TapeMode = 'load' | 'open' | 'zeroize' | 'install';
/** A box that never shows what is typed in it: key tape text is key material. */
const MASKED = { WebkitTextSecurity: 'disc' } as React.CSSProperties;

type Typing = { mode: 'accept' | 'check'; station: string; fingerprint: string; how: 'by voice' | 'in person' };

export function Keys() {
  const { api, ask, dispatch, say, state } = useFrame();
  const [km, setKm] = useState<CoreReply | null>(null);
  const [cards, setCards] = useState<CoreReply | null>(null);
  const [rally, setRally] = useState<CoreReply | null>(null);
  const [sel, setSel] = useState(-1);
  const [typing, setTyping] = useState<Typing | null>(null);
  const live = useRef(true);
  const fpBox = useRef<HTMLInputElement>(null);
  const [tape, setTape] = useState<{ mode: TapeMode; text: string; id: string } | null>(null);
  const [held, setHeld] = useState<CoreReply | null>(null);
  const [slot, setSlot] = useState<CoreReply | null>(null);
  const tapeBox = useRef<HTMLTextAreaElement & HTMLInputElement>(null);

  const load = useCallback(async () => {
    const [a, b, c, d, e] = [await api.keymaster_list(), await api.cards_list(), await api.rally_status(), await api.keys_list(), await api.cipher_status()];
    if (!live.current) return;
    setHeld(d);
    setSlot(e);
    setKm(a);
    setCards(b);
    setRally(c);
  }, [api]);
  useEffect(() => {
    live.current = true;
    void load();
    return () => {
      live.current = false;
    };
  }, [load]);
  useEffect(() => {
    if (typing) fpBox.current?.focus();
  }, [typing?.mode, typing?.station]);
  useEffect(() => {
    if (tape) tapeBox.current?.focus();
  }, [tape?.mode]);

  const rows = keyRows(km?.ok ? km : null, cards?.ok ? cards : null);
  const cur: KeyRow | null = sel >= 0 && sel < rows.length ? rows[sel] : null;
  const after = () => {
    setTyping(null);
    void load();
  };
  const start = (mode: Typing['mode']) => {
    if (!cur) return say(t('keys.pick-station'), true);
    if (mode === 'check' && cur.kind !== 'card') return say(t('keys.pick-card'), true);
    setTyping({ mode, station: cur.station, fingerprint: '', how: 'by voice' });
  };
  const go = () => {
    if (!typing) return;
    const fp = typing.fingerprint.trim().toUpperCase();
    const why = fingerprintProblem(fp);
    if (why) return say(t(typing.mode === 'accept' ? 'keys.go-not-accepted' : 'keys.go-not-checked', { why }), true);
    const afterTyping = (ok: boolean) => {
      setTyping((current) => !ok || current === typing ? null : current);
      void load();
    };
    if (typing.mode === 'accept') askAccept(ask, api, typing.station, fp, typing.how, afterTyping);
    else askCardCheck(ask, api, typing.station, fp, afterTyping);
  };
  const refuse = () => {
    if (!cur) return say(t('keys.pick-station'), true);
    askRefuse(ask, api, cur.station, after);
  };

  const slotName = slot?.ok ? `${safeText(slot.name ?? '?')}${slot.builtin === true ? t('keys.built-in') : ''}` : '';
  const tapeGo = () => {
    if (!tape) return;
    const text = tape.text.trim();
    const id = tape.id.trim();
    if (tape.mode === 'load') {
      if (!text) return say(t('keys.tape-load-empty'), true);
      setTape(null);
      return askKeyImport(ask, api, text, after);
    }
    if (tape.mode === 'open') {
      if (!text && !id) return say(t('keys.tape-open-empty'), true);
      if (text && id) return say(t('keys.tape-open-both'), true);
      setTape(null);
      return askKeyOpen(ask, api, id ? { id } : { text }, after);
    }
    if (!text) return say(t(tape.mode === 'zeroize' ? 'keys.tape-zeroize-empty' : 'keys.tape-install-empty'), true);
    setTape(null);
    if (tape.mode === 'zeroize') return askKeyZeroize(ask, api, text.toUpperCase(), after);
    return askCipherInstall(ask, api, text, after);
  };
  const actions: Action[] = tape ? [
    { ...keyDef('keys', `tape-${tape.mode}`), changes: true, run: tapeGo },
    { ...keyDef('keys', 'tape-close'), run: () => setTape(null) },
  ] : typing ? [
    { ...keyDef('keys', typing.mode === 'accept' ? 'accept-go' : 'check-go'), changes: true, run: go },
    { ...keyDef('keys', 'typing-close'), run: () => setTyping(null) },
  ] : [
    { ...keyDef('keys', 'accept'), changes: true, run: () => start('accept') },
    { ...keyDef('keys', 'refuse'), changes: true, run: refuse },
    { ...keyDef('keys', 'check'), changes: true, run: () => start('check') },
    { ...keyDef('keys', 'load'), changes: true, run: () => setTape({ mode: 'load', text: '', id: '' }) },
    { ...keyDef('keys', 'open'), changes: true, run: () => setTape({ mode: 'open', text: '', id: '' }) },
    { ...keyDef('keys', 'zeroize'), changes: true, run: () => setTape({ mode: 'zeroize', text: '', id: '' }) },
    { ...keyDef('keys', 'install'), changes: true, run: () => setTape({ mode: 'install', text: '', id: '' }) },
    { ...keyDef('keys', 'remove'), changes: true,
      run: () => (slot?.ok && slot.builtin === true ? say(t('keys.nothing-to-remove'), true) : askCipherRemove(ask, api, slotName, after)) },
    { ...keyDef('keys', 'again'), run: () => void load() },
    { ...keyDef('keys', 'back'), run: () => dispatch({ type: 'back' }) },
    ...moveActions(sel, rows.length, setSel),
  ];
  useActions(actions);

  const cells = [
    { id: 'heading', cell: (r: KeyRow) => r.heading }, { id: 'station', cell: (r: KeyRow) => r.station },
    { id: 'fingerprint', cell: (r: KeyRow) => r.fingerprint || t('bbs-value.none') }, { id: 'note', cell: (r: KeyRow) => r.note },
  ];
  const cols: Column<KeyRow>[] = layoutOf('keys.columns').map((c) => ({ head: t(`keys.col.${c}`), cell: cells.find((x) => x.id === c)!.cell }));
  const und = Array.isArray(rally?.undecided) ? rally!.undecided.length : 0;
  return (
    <section className={state.link === 'up' ? css.screen : `${css.screen} ${css.stale}`} data-testid="screen-KEYS">
      <h1 data-testid="keys-title" className={css.h1} {...tt('keys-title')} />
      {rally?.ok ? (
        <p data-testid="keys-rally">
          {t('keys-rally', { station: String(rally.station ?? '?'), fingerprint: String(rally.fingerprint ?? ''), keys: Array.isArray(rally.keys_now) ? rally.keys_now.length : 0, cards: String(rally.cards ?? '?') })}
          {und ? <b className={css.errorText} {...tt('keys-rally.waiting', { n: und })} /> : null}
          {rally.next ? <span data-testid="keys-rally-next" className={css.dim} {...tt('keys-rally-next', { next: hidePaths(rally.next) })} /> : null}
        </p>
      ) : rally && <p data-testid="keys-rally-error" className={css.dim} {...tt('keys-rally-error', { why: hidePaths(rally.error ?? t('bbs.no-reply')) })} />}
      {rally?.ok && Array.isArray(rally.keys_now) && rally.keys_now.length ? (
        <p data-testid="keys-now" {...tt('keys-now', { keys: (rally.keys_now as Record<string, unknown>[]).map(keyText).join(', ') })} />
      ) : null}
      <p data-text-id="keys-tape" data-testid="keys-tape">
        {t('keys-tape', { held: held?.ok && Array.isArray(held.keys) ? (held.keys.length ? (held.keys as Record<string, unknown>[]).map((k) => `${keyText(k)}${k?.usable === false ? t('keys-tape.not-usable') : ''}`).join(', ') : t('keys-tape.none')) : held ? safeText(held.error ?? t('keys-tape.not-read')) : t('keys-tape.reading') })}
        <span data-testid="keys-cipher" {...tt('keys-cipher', { slot: slot?.ok ? `${slotName}${slot.version ? t('keys-cipher.version', { version: safeText(slot.version) }) : ''}${slot.usable === false ? t('keys-cipher.not-usable', { why: slot.why ? t('keys-cipher.why', { why: safeText(slot.why) }) : '' }) : ''}` : slot ? safeText(slot.error ?? t('keys-tape.not-read')) : t('keys-tape.reading') })} />
      </p>
      {tape && (
        <div className={css.panel} data-testid="keys-tape-typing">
          <div data-testid="keys-tape-typing-title" className={css.panelTitle} {...tt(`keys-tape-typing-title.${tape.mode}`)} />
          {tape.mode === 'open' && (
            <input ref={tape.mode === 'open' ? tapeBox : undefined} data-testid="f-tape-id" className={css.input} style={{ width: '30ch' }} value={tape.id} spellCheck={false} autoComplete="off"
              placeholder={t('f-tape-id.placeholder')} onChange={(e) => setTape({ ...tape, id: e.target.value })} />
          )}
          {tape.mode === 'load' || tape.mode === 'open' ? (
            <textarea ref={tape.mode === 'load' ? tapeBox : undefined} data-testid="f-tape" className={css.input} style={{ ...MASKED, width: '60ch', height: '5em', display: 'block' }} value={tape.text}
              spellCheck={false} autoComplete="off" onChange={(e) => setTape({ ...tape, text: e.target.value })} />
          ) : (
            <input ref={tapeBox} data-testid="f-tape" className={css.input} style={{ width: '40ch' }} value={tape.text} spellCheck={false} autoComplete="off"
              onChange={(e) => setTape({ ...tape, text: e.target.value })}
              onKeyDown={(e) => { if (e.key === 'Enter' && !e.ctrlKey) { e.preventDefault(); tapeGo(); } }} />
          )}
        </div>
      )}
      {km && !km.ok && <p data-testid="keys-error" className={css.errorText} {...tt('keys-error', { why: hidePaths(km.error ?? t('bbs.no-reply')) })} />}
      <MsgList rows={rows} columns={cols} sel={sel} onSelect={setSel} onOpen={setSel} testid="keys-list" empty={t(km ? 'keys.empty' : 'keys.reading')} />
      {typing && (
        <div className={css.panel} data-testid="keys-typing">
          <div data-testid="keys-typing-title" className={css.panelTitle} {...tt(typing.mode === 'accept' ? 'keys-typing-title.accept' : 'keys-typing-title.check', { station: typing.station })} />
          <label data-testid="keys-typing-fp-label" className={css.fieldLabel} htmlFor="f-fp" {...tt('keys-typing-fp-label')} />
          <input id="f-fp" ref={fpBox} data-testid="f-fingerprint" className={css.input} {...typedOnly(say)}
            value={typing.fingerprint} onChange={(e) => setTyping({ ...typing, fingerprint: e.target.value.toUpperCase() })} />
          {typing.mode === 'accept' && (
            <>
              <label data-testid="keys-typing-how-label" className={css.fieldLabel} htmlFor="f-how" {...tt('keys-typing-how-label')} />
              <select id="f-how" data-testid="f-how" className={css.input} value={typing.how}
                onChange={(e) => setTyping({ ...typing, how: e.target.value === 'in person' ? 'in person' : 'by voice' })}>
                <option value="by voice">{howText('by voice')}</option>
                <option value="in person">{howText('in person')}</option>
              </select>
            </>
          )}
          <div data-testid="keys-typing-hint" className={css.dim} {...tt('keys-typing-hint')} />
        </div>
      )}
    </section>
  );
}
